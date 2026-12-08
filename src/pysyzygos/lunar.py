"""Lunar occultations of stars (the Moon tab, phase 1): for one observer and a time window, every star of the local
catalog the Moon's disk passes over, with the disappearance (D) and reappearance (R) times, position and cusp angles,
bright or dark limb, and the Moon, Sun and star data at each contact.

Geometry as for asteroids (the star at infinity, its shadow a cylinder): the Moon's astrometric position from the
observer (SPICE 'CN', DE440) against the star's astrometric direction (catalog place propagated, stellar parallax,
light deflection by Sun/Jupiter/Saturn as star minus Moon: astrometry.corrected_star_dir). Until the limb
profile (phase 2: LOLA heights per position angle) the limb is a sphere of LIMB_RADIUS_KM, the mean radius plus the
mean height of the observed limb. Stars: the local Gaia catalog plus the Hipparcos stars Gaia lacks or measures worse
(hipparcos.py, star_list).

The observer is an Observer object (position and local vertical over time), not a latitude/longitude: phase 4 (an
observer anywhere in space) only needs another kind of Observer.

Import-safe: SPICE is passed in (`spice`), the catalog too, so tests can use stand-ins.

CLI:  pysyzygos moon [--start YYYY-MM-DD] [--days N] [--site NAME] [--gmax G] [--all] [--csv FILE]
"""
import argparse
import math
import os
import sys
import time

import numpy as np

from pysyzygos.version import __version__

MOON_RADIUS_KM = 1737.4      # IAU mean radius = LOLA's reference sphere about the centre of mass
# Until the limb profile: the mean height of the observed limb above that sphere, measured on 377 video timings
# 2016-2021 of the Lunar Occultation Archive (VizieR VI/132C; docs/verification/lunar_archive_check.py): median
# 1.445, mean 1.421 km, spread 1.31 km (1 sigma). The limb seen is the highest terrain along each line of sight, so
# it lies above the mean radius; with the bare sphere the predicted times were ~2-3 s off on average.
MEAN_LIMB_KM = 1.42
LIMB_RADIUS_KM = MOON_RADIUS_KM + MEAN_LIMB_KM
STEP_S = 600.0               # scan grid of the Moon's track (s); the Moon moves < 0.15 deg in it
PAD_DEG = 0.05               # star selection beyond the disk: grid half-steps and proper motion since the catalog epoch
MOON = "MOON"                # SPICE name (never a number: see CLAUDE.md "never name a real body by a numeric string")

# Defaults of the limits (config keys moon_* override; see templates/pysyzygos_config.py)
DEFAULTS = dict(moon_gmax=10.0,           # faintest star (G) at a dark limb
                moon_bright_gmax=6.0,     # faintest star at a bright limb (glare)
                moon_min_alt=None,        # lowest Moon altitude (deg); None: the site's min_alt
                moon_max_sun_alt=None)    # highest Sun altitude (deg); None: the site's max_sun_alt


# ----------------------------------------------------------------------------------------------- observers
class SiteObserver:
    """An observer on the Earth: WGS84 geodetic latitude/longitude (deg, east positive) and height above the
    ellipsoid (m). Positions geocentric J2000 (km)."""
    kind = "site"

    def __init__(self, spice, lat_deg, lon_deg, h_m, name=""):
        from pysyzygos import earth                       # WGS84 (GPS) geodetic coordinates
        self.spice, self.name = spice, name
        self.lat, self.lon, self.h_m = float(lat_deg), float(lon_deg), float(h_m)
        lat, lon = math.radians(lat_deg), math.radians(lon_deg)
        self.itrf = np.asarray(spice.georec(lon, lat, h_m / 1000.0, earth.A_KM, earth.F), float)
        self.up_itrf = np.array([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])
        self.east_itrf = np.array([-math.sin(lon), math.cos(lon), 0.0])
        self.north_itrf = np.cross(self.up_itrf, self.east_itrf)

    def _rot(self, et):
        return np.asarray(self.spice.pxform("ITRF93", "J2000", float(et)), float)

    def pos(self, et):
        """Geocentric J2000 position (km)."""
        return self._rot(et) @ self.itrf

    def target(self, name, et):
        """Astrometric (light time 'CN') J2000 vector observer -> body (km), light time from the observer."""
        v, _ = self.spice.spkcpo(name, float(et), "J2000", "OBSERVER", "CN", self.itrf, "EARTH", "ITRF93")
        return np.asarray(v[:3], float)

    def alt_az(self, et, d):
        """Geometric altitude and azimuth (deg; north 0, east 90) of the J2000 direction d (no refraction)."""
        R = self._rot(et)
        d = np.asarray(d, float) / np.linalg.norm(d)
        alt = math.degrees(math.asin(max(-1.0, min(1.0, float(d @ (R @ self.up_itrf))))))
        az = math.degrees(math.atan2(float(d @ (R @ self.east_itrf)), float(d @ (R @ self.north_itrf)))) % 360.0
        return alt, az


# ----------------------------------------------------------------------------------------------- geometry
def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def limb_offset(M, s):
    """Perpendicular vector (km) from the line of sight toward the star s (unit) to the Moon's centre M (observer ->
    Moon): its length is the distance of the star's ray from the Moon's centre; < radius = occulted."""
    M = np.asarray(M, float)
    return M - np.dot(M, s) * s


def miss_km(obs, et, s):
    M = obs.target(MOON, et)
    return float(np.linalg.norm(limb_offset(M, s))) if np.dot(M, s) > 0 else float("inf")


def sky_axes(d):
    """North and east unit vectors on the sky at the J2000 direction d (east = z x d, north = d x east)."""
    d = unit(d)
    e = np.cross([0.0, 0.0, 1.0], d)
    e = e / np.linalg.norm(e)
    return np.cross(d, e), e


def position_angle(d, p):
    """Position angle (deg, north through east) of the direction p seen from the sky direction d."""
    n, e = sky_axes(d)
    return math.degrees(math.atan2(float(np.dot(p, e)), float(np.dot(p, n)))) % 360.0


def wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


def cusp_angle(pa, pa_bright):
    """(CA, cusp): the contact's angle from the nearer cusp (deg) and that cusp ('N' or 'S'). CA > 0 on the dark limb,
    < 0 on the bright limb (Occult's sign). The cusps are at pa_bright +- 90."""
    delta = wrap180(pa - pa_bright)
    ca = abs(delta) - 90.0
    cusps = ((pa_bright + 90.0) % 360.0, (pa_bright - 90.0) % 360.0)
    near = min(cusps, key=lambda c: abs(wrap180(pa - c)))
    return ca, ("N" if abs(wrap180(near)) < 90.0 else "S")


# ----------------------------------------------------------------------------------------------- scan
def track(obs, et0, et1, step_s=STEP_S):
    """Times and the Moon's vectors from the observer on the scan grid (one step beyond both ends)."""
    ets = np.arange(et0 - step_s, et1 + 2 * step_s, step_s)
    return ets, np.array([obs.target(MOON, t) for t in ets])


def candidate_rows(cat, U, w_deg, gmax):
    """Catalog row indices of the stars within w_deg of the Moon's path U (G <= gmax), plus the fast movers."""
    idx = cat._path_rows(U, w_deg, gmax)
    if len(getattr(cat, "hpm_rows", [])):
        from pysyzygos.starcat import _mag
        h = cat.hpm_rows[_mag(cat.core["g"][cat.hpm_rows]) <= gmax + 1e-9]
        idx = np.union1d(idx, h)
    return idx


def approach(U, a_rad, S, step_s, rate_max):
    """Every pass of the Moon over each star: (star index, grid index of the pass's smallest separation) pairs where
    that separation is below the Moon's angular radius + half a step's motion. A star can be passed several times
    in a long window (the Moon returns every ~27.3 days: the Pleiades ~13 times a year), each pass is a candidate."""
    from scipy.spatial import cKDTree
    pad = 0.5 * step_s * rate_max
    lim = float(np.max(a_rad)) + pad
    near = cKDTree(U).query_ball_point(S, 2.0 * math.sin(lim / 2.0))       # grid points within lim of each star
    out_i, out_k = [], []
    for i, ks in enumerate(near):
        if not ks:
            continue
        ks = np.sort(np.asarray(ks, int))
        for run in np.split(ks, np.flatnonzero(np.diff(ks) > 1) + 1):      # one run of grid points per pass
            c = U[run] @ S[i]
            j = int(run[int(np.argmax(c))])
            if math.acos(min(1.0, float(c.max()))) < a_rad[j] + pad:
                out_i.append(i)
                out_k.append(j)
    return np.asarray(out_i, int), np.asarray(out_k, int)


# ----------------------------------------------------------------------------------------------- exact solution
def closest(obs, s, et_guess, half_s):
    """(et, km): the closest approach of the star's ray to the Moon's centre near et_guess (+-half_s)."""
    from scipy.optimize import minimize_scalar
    f = lambda x: miss_km(obs, et_guess + x, s)           # offset from et_guess: minimize_scalar's tolerance is relative
    res = minimize_scalar(f, bounds=(-half_s, half_s), method="bounded", options={"xatol": 1e-3})
    return et_guess + float(res.x), float(res.fun)


def contacts(obs, s, et_ca, d_min, radius_km):
    """(et_d, et_r) where the ray's distance from the centre equals radius_km, or None (it stays outside)."""
    from scipy.optimize import brentq
    if not d_min < radius_km:
        return None
    v = abs(miss_km(obs, et_ca + 1.0, s) - miss_km(obs, et_ca - 1.0, s)) / 2.0 or 0.5
    v = max(v, 0.3)                                        # speed estimate is ~0 at the minimum: use a floor
    half = math.sqrt(radius_km ** 2 - d_min ** 2) / v
    g = lambda et: miss_km(obs, et, s) - radius_km
    out = []
    for sign in (-1, 1):
        step = max(half, 120.0)
        far = et_ca + sign * step
        for _ in range(12):                                # widen until the star is outside the disk
            if g(far) > 0:
                break
            far += sign * step
        else:
            return None
        a, b = (far, et_ca) if sign < 0 else (et_ca, far)
        out.append(brentq(g, a, b, xtol=1e-4))
    return tuple(out)


def solve(obs, s, et_guess, half_s, radius_km=LIMB_RADIUS_KM):
    """Closest approach of the star's ray to the Moon's centre near et_guess (+-half_s), then D and R where it
    equals the radius. dict(et_ca, miss_km[, et_d, et_r])."""
    et_ca, d_min = closest(obs, s, et_guess, half_s)
    out = dict(et_ca=et_ca, miss_km=d_min)
    c = contacts(obs, s, et_ca, d_min, radius_km)
    if c:
        out["et_d"], out["et_r"] = c
    return out


# ----------------------------------------------------------------------------------------------- limb profile
# The limb lies between these heights above LOLA's 1737.4 km sphere (the Moon's lowest and highest terrain, -9.1 and
# +10.8 km): the real contact lies between the contacts of the two spheres (a graze: the inner one is not reached).
LIMB_H_MIN_KM, LIMB_H_MAX_KM = -9.2, 10.9
GRID_S = 1.0                  # exact Moon positions every second inside the bracket, interpolated to ...
FINE_S = 0.25                 # ... this grid for the crossings (a graze's mountains are seconds apart)


def profile_crossings(spice, obs, s, t_lo, t_hi, H):
    """Every crossing of the LOLA limb by the star's ray between t_lo and t_hi: [dict(et, phase 'D' (outside ->
    behind) or 'R', limb_h_km)], sorted by time. The profile is computed once for the position angles the star
    passes in the bracket (the Moon's libration changes in days, not seconds)."""
    from scipy.optimize import brentq
    from pysyzygos import limb
    if t_hi <= t_lo:
        return []
    R = limb.orientation(spice, obs, 0.5 * (t_lo + t_hi))
    n, e = limb.sky_axes(s)

    def offset(t):
        d = -limb_offset(obs.target(MOON, t), s)                     # centre -> star ray, perpendicular to it
        return float(np.linalg.norm(d)), math.atan2(float(d @ e), float(d @ n))

    tc = np.linspace(t_lo, t_hi, max(3, int(math.ceil((t_hi - t_lo) / GRID_S)) + 1))
    rp = np.array([offset(t) for t in tc])
    pa_c = np.unwrap(rp[:, 1])
    tf = np.linspace(t_lo, t_hi, max(3, int(math.ceil((t_hi - t_lo) / FINE_S)) + 1))
    r_f, pa_f = np.interp(tf, tc, rp[:, 0]), np.degrees(np.interp(tf, tc, pa_c))
    step = 0.5 / H.sources[0].ppd                                   # half a grid pixel around the limb
    grid = np.arange(pa_f.min() - 2 * step, pa_f.max() + 2 * step + 1e-12, step)
    prof, _ = limb.profile(H, R, s, grid)
    lim = lambda p_deg: np.interp(p_deg, grid, prof)
    g = r_f - lim(pa_f)                                              # + outside, - behind the limb
    idx = np.flatnonzero(np.sign(g[:-1]) * np.sign(g[1:]) < 0)

    def f(t):
        r, p = offset(t)
        p = math.degrees(np.unwrap([math.radians(pa_f[0]), p])[1])
        return r - float(lim(p))
    out = []
    for i in idx:
        a, b = tf[i], tf[i + 1]
        fa, fb = f(a), f(b)
        if fa * fb > 0:                                  # interpolated samples vs exact at a near-tangent crossing:
            a, b = tf[max(i - 1, 0)], tf[min(i + 2, len(tf) - 1)]      # one step wider on each side
            fa, fb = f(a), f(b)
        if fa * fb <= 0:
            et = brentq(f, a, b, xtol=1e-4)
        else:                                            # still none: the interpolated crossing (< FINE_S off)
            et = tf[i] + (tf[i + 1] - tf[i]) * g[i] / (g[i] - g[i + 1])
        r, p = offset(et)
        out.append(dict(et=et, phase="D" if g[i] > 0 else "R", limb_h_km=r - limb.R0_KM))
    return out


def on_profile(spice, obs, s, et_ca, d_min, H):
    """D and R on the limb profile: (D crossing, R crossing, all crossings, graze) or None (not occulted: the ray
    passes above every mountain). Brackets: between the outer and inner spheres' contacts; a graze (the inner sphere
    not reached): the whole passage of the outer one."""
    from pysyzygos import limb
    outer = contacts(obs, s, et_ca, d_min, limb.R0_KM + LIMB_H_MAX_KM)
    if outer is None:
        return None
    inner = contacts(obs, s, et_ca, d_min, limb.R0_KM + LIMB_H_MIN_KM)
    if inner:
        xs = profile_crossings(spice, obs, s, outer[0], inner[0], H) + \
            profile_crossings(spice, obs, s, inner[1], outer[1], H)
    else:
        xs = profile_crossings(spice, obs, s, outer[0], outer[1], H)
    d = [x for x in xs if x["phase"] == "D"]
    r = [x for x in xs if x["phase"] == "R"]
    if not d or not r:
        return None
    return d[0], r[-1], xs, inner is None


def contact(obs, spice, et, s, radius_km=LIMB_RADIUS_KM):
    """The data of one contact (D or R) at et for the star direction s."""
    M = obs.target(MOON, et)
    n = -limb_offset(M, s)                                # Moon centre -> the limb point under the star (sky plane)
    n /= np.linalg.norm(n)
    sun = obs.target("SUN", et)
    sun_from_moon = unit(sun - M)
    pa = position_angle(M, n)
    pa_bright = position_angle(M, sun_from_moon - np.dot(sun_from_moon, unit(M)) * unit(M))
    ca, cusp = cusp_angle(pa, pa_bright)
    # limb point: is it lit? (its surface normal ~ n, tilted toward the observer by the Moon's angular radius)
    limb_pt = M + radius_km * n
    bright = float(np.dot(unit(limb_pt - M), unit(sun - limb_pt))) > 0.0
    # rate of the limb across the star, km/s (+: star moving outward = reappearing) and the contact angle
    d0, d1 = miss_km(obs, et - 0.5, s), miss_km(obs, et + 0.5, s)
    vn = d1 - d0
    alt, az = obs.alt_az(et, s)
    sun_alt, _ = obs.alt_az(et, sun)
    elong = math.degrees(math.acos(float(np.clip(np.dot(unit(M), unit(sun)), -1, 1))))
    phase = math.acos(float(np.clip(np.dot(unit(-M), unit(sun - M)), -1, 1)))      # Sun-Moon-observer angle
    return dict(pa=pa, ca=ca, cusp=cusp, limb="B" if bright else "D", vn_kms=vn, alt=alt, az=az, sun_alt=sun_alt,
                elong=elong, illum=100.0 * (1 + math.cos(phase)) / 2.0, dist_km=float(np.linalg.norm(M)))


def waxing(spice, et):
    """True while the Moon waxes (its ecliptic longitude minus the Sun's in 0..180)."""
    m = np.asarray(spice.spkpos(MOON, et, "ECLIPJ2000", "CN", "EARTH")[0], float)
    s = np.asarray(spice.spkpos("SUN", et, "ECLIPJ2000", "CN", "EARTH")[0], float)
    return (math.degrees(math.atan2(m[1], m[0]) - math.atan2(s[1], s[0])) % 360.0) < 180.0


# ----------------------------------------------------------------------------------------------- stars
GAIA_SOURCE = "Gaia"
MATCH_ARCSEC = 2.0           # a Hipparcos star and a Gaia star closer than this (at the date) ...
MATCH_DMAG = 1.0             # ... and this close in G are the same star


def _years(jyear, epoch):
    return np.asarray(jyear - np.asarray(epoch, float), float)


def linear_place(stars, jyear):
    """(ra, dec) in deg at jyear by the proper motion only (scan and matching; place() is the exact one)."""
    dt = _years(jyear, stars["epoch_jyear"].to_numpy(float))
    dec0 = stars["dec"].to_numpy(float)
    dec = dec0 + np.nan_to_num(stars["pmdec"].to_numpy(float)) * dt / 3.6e6
    ra = stars["ra"].to_numpy(float) + (np.nan_to_num(stars["pmra"].to_numpy(float)) * dt / 3.6e6
                                        / np.maximum(np.cos(np.radians(dec0)), 1e-6))
    return ra % 360.0, dec


def place(row, utc):
    """Exact (ra, dec) in deg at utc of a one-row frame: Gaia rows as the asteroid search (proper-motion bias,
    radial velocities of fast stars), Hipparcos rows from their epoch."""
    from pysyzygos import corridor, hipparcos
    r = row.iloc[0]
    if r["star_source"] == GAIA_SOURCE:
        p = corridor.propagate_exact(row[[c for c in row.columns if c not in ("epoch_jyear",)]], utc)
        tag = utc[:10].replace("-", "")
        return float(p[f"ra_{tag}"].iloc[0]), float(p[f"dec_{tag}"].iloc[0])
    return hipparcos.propagate(r["ra"], r["dec"], r["parallax"], r["pmra"], r["pmdec"], utc, r["epoch_jyear"])


def star_bp_rp(r):
    """BP-RP of a star of star_list (Gaia's extras columns; Hipparcos: from V-I), None if unknown (preview colour)."""
    def num(v):
        try:
            v = float(v)
            return v if math.isfinite(v) else None
        except (TypeError, ValueError):
            return None
    b, rr = num(r.get("phot_bp_mean_mag")), num(r.get("phot_rp_mean_mag"))
    if b is not None and rr is not None:                 # Gaia's own (also when Hipparcos' astrometry is used)
        return b - rr
    vi = num(r.get("vi"))
    return 1.2 * vi if vi is not None else None          # a Hipparcos-only star (moonpreview.bp_rp_from_vi)


def star_name(r):
    """'HIP 21421' for a star without a Gaia entry or with Hipparcos' astrometry, else its Gaia id (+ ' = HIP n')."""
    if int(r["source_id"]) < 0:
        return f"HIP {int(r['hip'])}"
    hip = int(r["hip"] or 0)
    return f"{int(r['source_id'])}" + (f" = HIP {hip}" if hip else "")


def star_list(cat, U, w_deg, gmax, jyear, home=".", log=print):
    """Stars near the Moon's path as one frame (Gaia rows and the Hipparcos stars Gaia lacks or measures worse):
    columns of StarCatalog.frame + epoch_jyear, hip, star_source, sigma_mas (1-sigma position error at jyear; NaN:
    Gaia's own, tiny)."""
    import pandas as pd
    from pysyzygos import corridor, gaia_local, hipparcos
    idx = candidate_rows(cat, U, w_deg, gmax)
    g = cat.frame(idx, full=True).drop_duplicates("source_id").reset_index(drop=True)
    g["epoch_jyear"] = float(corridor.GAIA_EPOCH_YEAR)
    g["star_source"] = GAIA_SOURCE
    g["hip"] = pd.to_numeric(g["hip"], errors="coerce").fillna(0).astype(np.int64) if "hip" in g else 0
    g["sigma_mas"] = [gaia_local.star_sigma_mas(k, rw, pe, pm, jyear - corridor.GAIA_EPOCH_YEAR) for k, rw, pe, pm
                      in zip(g["star_kind"], g["ruwe"], g.get("pos_err", np.nan), g.get("pm_err", np.nan))]
    g["sigma_mas"] = pd.to_numeric(g["sigma_mas"], errors="coerce")
    hip = hipparcos.load(home)
    if hip is None:
        log("Moon: no Hipparcos stars (pysyzygos hipparcos add): the brightest stars are missing")
        return g
    h = hipparcos.frame(hipparcos.near_path(hip, U, w_deg + 0.1, gmax, jyear))
    h["sigma_mas"] = [hipparcos.sigma_mas(pe, pm, jyear) for pe, pm in zip(h["pos_err"], h["pm_err"])]
    if not len(h):
        return g
    # match: the xref's HIP number, else the position at jyear and G
    gu = corridor._unit(*linear_place(g, jyear)) if len(g) else np.zeros((0, 3))
    hu = corridor._unit(*linear_place(h, jyear))
    by_hip = {int(x): i for i, x in enumerate(g["hip"]) if int(x) > 0}
    add, replaced, kept = [], 0, 0
    cos_m = math.cos(math.radians(MATCH_ARCSEC / 3600.0))
    for j in range(len(h)):
        i = by_hip.get(int(h["hip"].iat[j]))
        if i is None and len(g):
            c = gu @ hu[j]
            i0 = int(np.argmax(c))
            if c[i0] >= cos_m and abs(g["phot_g_mean_mag"].iat[i0] - h["phot_g_mean_mag"].iat[j]) <= MATCH_DMAG:
                i = i0
        if i is None:
            add.append(j)
            continue
        g.at[i, "hip"] = int(h["hip"].iat[j])
        sg, sh = g["sigma_mas"].iat[i], h["sigma_mas"].iat[j]
        if np.isfinite(sg) and sh < sg:                    # Gaia's solution is the weaker one: Hipparcos' astrometry
            for c in ("ra", "dec", "parallax", "pmra", "pmdec", "epoch_jyear", "sigma_mas"):
                g.at[i, c] = h[c].iat[j]
            g.at[i, "star_source"] = "Hipparcos-2"
            replaced += 1
        else:
            kept += 1
    log(f"Moon: {len(h)} Hipparcos stars near the path: {len(add)} not in Gaia (added), {replaced} with Hipparcos' "
        f"astrometry (Gaia's weaker), {kept} Gaia's")
    out = pd.concat([g, h.iloc[add]], ignore_index=True) if add else g
    return out


# ----------------------------------------------------------------------------------------------- driver
def search(spice, cat, obs, et0, et1, limits, step_s=STEP_S, log=print, keep_all=False, n_stars=None, heights=None):
    """Occultations of catalog stars by the Moon for obs in [et0, et1]: list of event dicts (sorted by time)."""
    import pandas as pd
    from pysyzygos import astrometry, corridor
    from pysyzygos import limb as limb_mod
    gmax = max(limits["moon_gmax"], limits["moon_bright_gmax"])
    ets, M = track(obs, et0, et1, step_s)
    U = unit(M)
    r_cand = limb_mod.R0_KM + LIMB_H_MAX_KM if heights is not None else LIMB_RADIUS_KM   # the largest disk
    a = np.arcsin(r_cand / np.linalg.norm(M, axis=1))
    rate = np.arccos(np.clip(np.sum(U[:-1] * U[1:], axis=1), -1, 1)).max() / step_s
    jyear = 2000.0 + (0.5 * (et0 + et1)) / (365.25 * 86400.0)
    stars = star_list(cat, U, math.degrees(a.max()) + PAD_DEG, gmax, jyear, log=log)
    log(f"Moon: {len(ets)} track points, {len(stars)} stars with G <= {gmax:g} near its path")
    if n_stars is not None:
        n_stars.append(len(stars))
    if not len(stars):
        return []
    S = corridor._unit(*linear_place(stars, jyear))
    cand_i, cand_k = approach(U, a, S, step_s, rate)
    log(f"Moon: {len(cand_i)} candidates")
    events = []
    for i, ki in zip(cand_i, cand_k):
        et_g = float(ets[ki])
        if et_g < et0 - step_s or et_g > et1 + step_s:
            continue
        row = stars.iloc[[i]]
        utc = spice.et2utc(et_g, "ISOC", 3)
        ra, dec = place(row, utc)
        u_bary = corridor._unit(ra, dec)
        s, corr = astrometry.corrected_star_dir(spice, u_bary, float(row["parallax"].fillna(0).iloc[0]), et_g, MOON)
        et_ca, d_min = closest(obs, s, et_g, 1.5 * step_s)
        sphere = contacts(obs, s, et_ca, d_min, LIMB_RADIUS_KM)          # the mean limb
        prof = None
        if heights is not None:                          # on the LOLA limb profile (else the sphere + mean limb)
            if sphere is None and d_min > limb_mod.R0_KM + LIMB_H_MAX_KM:
                continue
            if not keep_all and sphere is not None and not any(   # neither contact observable: no refinement
                    visible(dict(g=float(row["phot_g_mean_mag"].iloc[0])), contact(obs, spice, t_, s), limits)
                    for t_ in sphere):
                continue
            prof = on_profile(spice, obs, s, et_ca, d_min, heights)
            if prof is None:
                continue                                 # passes above every mountain (or no full D/R pair)
        elif sphere is None:
            continue
        sol = dict(et_ca=et_ca, miss_km=d_min, et_d=prof[0]["et"] if prof else sphere[0],
                   et_r=prof[1]["et"] if prof else sphere[1])
        r0 = row.iloc[0]
        ev = dict(star=int(r0["source_id"]), name=star_name(r0), g=float(r0["phot_g_mean_mag"]),
                  kind=int(r0["star_kind"]), star_source=r0["star_source"], hip=int(r0["hip"] or 0),
                  star_sigma_mas=r0["sigma_mas"], ra=ra, dec=dec, bp_rp=star_bp_rp(r0),
                  parallax_mas=float(row["parallax"].fillna(0).iloc[0]),
                  corr_parallax_mas=corr["parallax_mas"], corr_deflection_mas=corr["deflection_mas"],
                  et_ca=sol["et_ca"], miss_km=sol["miss_km"], limb_dist_km=LIMB_RADIUS_KM - sol["miss_km"],
                  waxing=waxing(spice, sol["et_ca"]))
        ev["profile"] = heights.name if heights is not None else ""
        ev["graze"] = bool(prof and prof[3])
        ev["crossings"] = [(x["phase"], x["et"], round(x["limb_h_km"], 3)) for x in prof[2]] if prof else []
        for key, tag2, k in (("et_d", "D", 0), ("et_r", "R", 1)):
            et_c = sol[key]
            extra = dict(limb_h_km=prof[k]["limb_h_km"] if prof else None,
                         sphere_et=sphere[k] if sphere else None)
            ev[tag2] = dict(et=et_c, utc=spice.et2utc(et_c, "ISOC", 2), **contact(obs, spice, et_c, s), **extra)
            ev[tag2]["visible"] = visible(ev, ev[tag2], limits)
        if keep_all or ev["D"]["visible"] or ev["R"]["visible"]:
            events.append(ev)
    events.sort(key=lambda e: e["D"]["et"])
    return events


def visible(ev, c, limits):
    """Can this contact be observed: Moon high enough, Sun low enough, star bright enough for its limb."""
    if c["alt"] < limits["moon_min_alt"] or c["sun_alt"] > limits["moon_max_sun_alt"]:
        return False
    return ev["g"] <= (limits["moon_bright_gmax"] if c["limb"] == "B" else limits["moon_gmax"])


# ----------------------------------------------------------------------------------------------- output
COLUMNS = ["utc", "ph", "star", "name", "g", "limb", "pa", "ca", "alt", "az", "sun_alt", "illum", "vn_kms", "limb_dist_km"]


def rows(events, both=False):
    """One row per visible contact (both: also the ones that cannot be observed), Occult's way: D and R apart."""
    out = []
    for e in events:
        for ph in ("D", "R"):
            c = e[ph]
            if not (both or c["visible"]):
                continue
            out.append(dict(utc=c["utc"], ph=ph, star=e["star"], name=e.get("name", str(e["star"])), g=round(e["g"], 2), limb=c["limb"],
                            pa=round(c["pa"], 1), ca=f"{c['ca']:+.0f}{c['cusp']}", alt=round(c["alt"], 1),
                            az=round(c["az"], 1), sun_alt=round(c["sun_alt"], 1),
                            illum=f"{c['illum']:.0f}{'+' if e['waxing'] else '-'}", vn_kms=round(c["vn_kms"], 3),
                            limb_dist_km=round(e["limb_dist_km"], 1)))
    out.sort(key=lambda r: r["utc"])
    return out


def print_table(rs, out=sys.stdout):
    head = (f"{'UTC':23s} {'Ph':2s} {'Star':>32s} {'G':>5s} {'L':1s} {'PA':>6s} {'CA':>5s} {'Alt':>5s} {'Az':>5s} "
            f"{'Sun':>5s} {'Ill%':>5s} {'vn km/s':>8s} {'in km':>7s}")
    print(head, file=out)
    for r in rs:
        print(f"{r['utc']:23s} {r['ph']:2s} {r['name']:>32s} {r['g']:5.2f} {r['limb']:1s} {r['pa']:6.1f} {r['ca']:>5s} "
              f"{r['alt']:5.1f} {r['az']:5.1f} {r['sun_alt']:5.1f} {r['illum']:>5s} {r['vn_kms']:8.3f} "
              f"{r['limb_dist_km']:7.1f}", file=out)


# ----------------------------------------------------------------------------------------------- results
TARGET = "L:Moon"                     # target id in the results database (bodies.py's prefix style)
LIST, CSV, HTML = "moon", "moon_log.csv", "moon_report.html"


def best_contact(ev):
    """The contact the event is listed by: D if it can be observed (or neither can), else R."""
    return "D" if ev["D"]["visible"] or not ev["R"]["visible"] else "R"


def record(ev, site_name, release):
    """The results-database record of one occultation (flat, like a hit-log line; D and R also as contacts)."""
    ph = best_contact(ev)
    b = ev[ph]
    rec = dict(target_id=TARGET, target_name="Moon", kind="moon", best_utc=b["utc"], best_et=b["et"], best_phase=ph,
               star=str(ev["star"]) if ev["star"] > 0 else "", star_name=ev["name"],
               star_hip=str(ev["hip"]) if ev["hip"] else "", star_source=ev["star_source"],
               star_release=release if ev["star"] > 0 else "", star_kind=ev["kind"], mag=round(ev["g"], 3),
               star_ra=ev["ra"], star_dec=ev["dec"],
               star_sigma_mas=(round(float(ev["star_sigma_mas"]), 2) if ev["star_sigma_mas"] is not None
                               and np.isfinite(float(ev["star_sigma_mas"])) else None),
               star_alt=round(b["alt"], 2), star_az=round(b["az"], 2), sun_alt=round(b["sun_alt"], 2),
               moon_illum_pct=round(b["illum"], 1), moon_waxing=bool(ev["waxing"]), moon_elong_deg=round(b["elong"], 2),
               moon_dist_km=round(b["dist_km"], 1), limb_dist_km=round(ev["limb_dist_km"], 2),
               d_utc=ev["D"]["utc"], r_utc=ev["R"]["utc"], duration_s=round(ev["R"]["et"] - ev["D"]["et"], 2),
               corr_parallax_mas=ev["corr_parallax_mas"], corr_deflection_mas=ev["corr_deflection_mas"],
               site_name=site_name, version=__version__,
               limb_profile=ev.get("profile", ""), graze=bool(ev.get("graze")),
               crossings=len(ev.get("crossings") or []))
    for p in ("D", "R"):
        c, k = ev[p], p.lower()
        rec.update({f"{k}_visible": bool(c["visible"]), f"{k}_limb": c["limb"], f"{k}_pa": round(c["pa"], 2),
                    f"{k}_ca": round(c["ca"], 2), f"{k}_cusp": c["cusp"], f"{k}_alt": round(c["alt"], 2),
                    f"{k}_az": round(c["az"], 2), f"{k}_sun_alt": round(c["sun_alt"], 2),
                    f"{k}_vn_kms": round(c["vn_kms"], 4),
                    f"{k}_limb_h_km": None if c.get("limb_h_km") is None else round(float(c["limb_h_km"]), 3),
                    f"{k}_preview": c.get("preview") or ""})
    return rec


def summary(C, lim, start, days, events, n_stars, warnings, t0, profile=""):
    s = C.site
    return dict(kind="moon", version=__version__, run_utc=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
                window_start=start, window_days=days, events=len(events),
                hits=len(events), limits=dict(lim, limb_radius_km=LIMB_RADIUS_KM, limb_profile=profile),
                site=dict(name=C.site_name, lat=C.LAT, lon=C.LON, ele=C.ELE_MSL, geoid_m=C.GEOID_M,
                          ele_wgs84=C.ELE, ele_ref=s.get("ele_ref", ""), mpc_code=s.get("mpc_code", ""),
                          desc=s.get("desc", "")),
                catalog=C.gaia_local_dir, stars=n_stars, warnings=warnings, total_s=round(time.time() - t0, 1))


def preview_stem(ev, phase, site_name):
    """<map_stem>_<D|R>_<star> (several stars can be occulted in the same minute)."""
    from pysyzygos import report
    star = ev["star"] if ev["star"] > 0 else f"HIP{ev['hip']}"
    return f"{report.map_stem(TARGET, ev[phase]['utc'], site_name)}_{phase}_{star}"


def write_previews(spice, obs, cat, events, heights, C):
    """The contact previews (moonpreview.py) of every observable D and R into C.map_dir; their paths go into the
    events (ev[phase]['preview']). Returns the number written."""
    from pysyzygos import moonpreview, preview
    os.makedirs(C.map_dir, exist_ok=True)
    fov = preview.camera_fov_arcmin(C.camera_focal_mm, C.camera_sensor_mm)
    n = 0
    for ev in events:
        for ph in ("D", "R"):
            if not ev[ph]["visible"]:
                continue
            try:
                d = moonpreview.data(spice, obs, cat, ev, ph, heights, fov_arcmin=fov,
                                     field_factor=getattr(C, "preview_field_factor", 3.0),
                                     scale=float(getattr(C, "moon_preview_scale", 1.0) or 1.0),
                                     mag_limit=min(float(getattr(C, "preview_mag_limit", 16.0)), 14.0),
                                     site_name=C.site_name)
                path = os.path.join(C.map_dir, preview_stem(ev, ph, C.site_name) + ".svg")
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    f.write(moonpreview.render_svg(d))
                os.replace(path + ".tmp", path)
                ev[ph]["preview"] = path
                n += 1
            except Exception as ex:                      # noqa: BLE001 (the event without its preview)
                print(f" --- no preview for {ev['name']} {ph}: {ex}")
    return n


def save(events, sm, release, db_path, new_series=False, lst=LIST, csv_path=CSV):
    """The events into the results database (list lst) and its export csv_path (+ .runs.jsonl)."""
    from pysyzygos import db
    con = db.connect(db_path)
    run_id, _ = db.start_run(con, "moon", new_series=new_series, lst=lst)
    for ev in events:
        rec = record(ev, sm["site"]["name"], release)
        db.add_event(con, run_id, rec, kind="moon", commit=False,
                     contacts=[(p, ev[p]["utc"], ev[p]["et"], {k: v for k, v in ev[p].items() if k not in ("et",)})
                               for p in ("D", "R")])
    con.commit()
    db.finish_run(con, run_id, sm)
    db.export(con, csv_path, lst=lst)
    con.close()


def limits_from_config(C):
    lim = {k: getattr(C, k, v) for k, v in DEFAULTS.items()}
    if lim["moon_min_alt"] is None:
        lim["moon_min_alt"] = getattr(C, "MIN_STAR_ALT_SITE", C.MIN_STAR_ALT)
    if lim["moon_max_sun_alt"] is None:
        lim["moon_max_sun_alt"] = C.MAX_SUN_ALT
    return lim


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pysyzygos moon", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("--start", help="window start, YYYY-MM-DD[THH:MM] UTC (default: now)")
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--site", help="site name in sites.py (default: the config's)")
    ap.add_argument("--gmax", type=float, help="faintest star at a dark limb (config moon_gmax)")
    ap.add_argument("--bright-gmax", type=float, help="faintest star at a bright limb (config moon_bright_gmax)")
    ap.add_argument("--all", action="store_true", help="also contacts that cannot be observed (Moon low, daylight)")
    ap.add_argument("--csv", help="also write the table's rows to this CSV file")
    ap.add_argument("--fresh", action="store_true", help="start a fresh Moon results list")
    ap.add_argument("--no-save", action="store_true", help="only print (not into the results database)")
    ap.add_argument("--no-profile", action="store_true",
                    help="the smooth limb (sphere + mean limb height) even when the LOLA profile is installed")
    a = ap.parse_args(argv)
    t0 = time.time()
    import warnings
    import erfa
    warnings.filterwarnings("ignore", category=erfa.ErfaWarning)       # pmsafe's "distance overridden" (no parallax)
    if a.site:
        os.environ["PYSYZYGOS_SITE"] = a.site
    from pysyzygos import config as C
    import spiceypy as spice
    from pysyzygos import screen
    from pysyzygos.starcat import StarCatalog
    screen.load_kernels(spice, ".")
    lim = limits_from_config(C)
    if a.gmax is not None:
        lim["moon_gmax"] = a.gmax
    if a.bright_gmax is not None:
        lim["moon_bright_gmax"] = a.bright_gmax
    start = a.start
    if not start:
        from datetime import datetime, timezone
        start = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    et0 = spice.str2et(start.replace("T", " ") + " UTC")
    et1 = et0 + a.days * 86400.0
    obs = SiteObserver(spice, C.LAT, C.LON, C.ELE, name=C.site_name)
    cat = StarCatalog(C.gaia_local_dir)
    from pysyzygos import hipparcos
    warnings_ = []
    if not hipparcos.installed("."):                     # small (8 MB, seconds): fetched at the first Moon search
        try:
            hipparcos.build(".")
        except Exception as e:                           # noqa: BLE001 (offline, VizieR down): Gaia only, said so
            w = (f"Hipparcos stars not available ({e}): the brightest stars (Aldebaran, Spica, Antares, Regulus, "
                 f"...) are missing (System tab, or pysyzygos hipparcos add)")
            print("WARNING: " + w)
            warnings_.append(w)
    from pysyzygos import limb
    heights = None
    if not a.no_profile and limb.installed("."):         # the LOLA limb profile (System tab, pysyzygos limb add)
        limb.load_kernels(spice, ".")
        heights = limb.heights(".")
    elif not a.no_profile:
        w = ("no lunar limb profile installed (System tab, or pysyzygos limb add): the limb is a smooth sphere, "
             "times uncertain by ~2 s")
        print("WARNING: " + w)
        warnings_.append(w)
    print(f"limb: {heights.name + ' profile' if heights else 'smooth sphere of %.2f km' % LIMB_RADIUS_KM}")
    print(f"PySyzygos {__version__} moon: site {C.site_name}, {start} + {a.days:g} d, dark limb G <= "
          f"{lim['moon_gmax']:g}, bright limb G <= {lim['moon_bright_gmax']:g}, Moon alt >= {lim['moon_min_alt']:g}, "
          f"Sun alt <= {lim['moon_max_sun_alt']:g}, catalog {C.gaia_local_dir}")
    n_stars = []
    events = search(spice, cat, obs, et0, et1, lim, keep_all=a.all, n_stars=n_stars, heights=heights)
    rs = rows(events, both=a.all)
    print_table(rs)
    print(f"{len(events)} occultations, {len(rs)} contacts listed")
    if a.csv:
        import csv
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rs)
        print(f"wrote {a.csv}")
    if not a.no_save and getattr(C, "moon_previews", True):   # D and R previews of the observable contacts
        t_p, n_p = time.time(), write_previews(spice, obs, cat, events, heights, C)
        print(f"previews: {n_p} written to {C.map_dir}/ ({time.time() - t_p:.1f} s)")
    if not a.no_save:
        sm = summary(C, lim, start, a.days, events, n_stars[0] if n_stars else 0, warnings_, t0,
                     profile=heights.name if heights else "")
        save(events, sm, cat.release, getattr(C, "results_db", "pysyzygos.db"), new_series=a.fresh)
        print(f"saved to the Moon results list ({CSV}); report: pysyzygos report {CSV} -o {HTML} --layout moon")
    return 0


if __name__ == "__main__":
    sys.exit(main())
