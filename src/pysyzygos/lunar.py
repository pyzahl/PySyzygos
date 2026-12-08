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
def solve(obs, s, et_guess, half_s, radius_km=LIMB_RADIUS_KM):
    """Closest approach of the star's ray to the Moon's centre near et_guess (+-half_s), then D and R where it
    equals the radius. dict(et_ca, miss_km, et_d, et_r) or None when the star is not occulted."""
    from scipy.optimize import brentq, minimize_scalar
    f = lambda x: miss_km(obs, et_guess + x, s)           # offset from et_guess: minimize_scalar's tolerance is relative
    res = minimize_scalar(f, bounds=(-half_s, half_s), method="bounded", options={"xatol": 1e-3})
    et_ca, d_min = et_guess + float(res.x), float(res.fun)
    out = dict(et_ca=et_ca, miss_km=d_min)
    if not d_min < radius_km:
        return out
    v = abs(f(res.x + 1.0) - f(res.x - 1.0)) / 2.0 or 0.5
    v = max(v, 0.3)                                        # speed estimate is ~0 at the minimum: use a floor
    half = math.sqrt(radius_km ** 2 - d_min ** 2) / v
    g = lambda et: miss_km(obs, et, s) - radius_km
    for key, sign in (("et_d", -1), ("et_r", 1)):
        step = max(half, 120.0)
        far = et_ca + sign * step
        for _ in range(12):                                # widen until the star is outside the disk
            if g(far) > 0:
                break
            far += sign * step
        else:
            return out
        a, b = (far, et_ca) if sign < 0 else (et_ca, far)
        out[key] = brentq(g, a, b, xtol=1e-4)
    return out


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
def search(spice, cat, obs, et0, et1, limits, step_s=STEP_S, log=print, keep_all=False, n_stars=None):
    """Occultations of catalog stars by the Moon for obs in [et0, et1]: list of event dicts (sorted by time)."""
    import pandas as pd
    from pysyzygos import astrometry, corridor
    gmax = max(limits["moon_gmax"], limits["moon_bright_gmax"])
    ets, M = track(obs, et0, et1, step_s)
    U = unit(M)
    a = np.arcsin(LIMB_RADIUS_KM / np.linalg.norm(M, axis=1))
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
        sol = solve(obs, s, et_g, 1.5 * step_s)
        if "et_d" not in sol or "et_r" not in sol:
            continue
        r0 = row.iloc[0]
        ev = dict(star=int(r0["source_id"]), name=star_name(r0), g=float(r0["phot_g_mean_mag"]),
                  kind=int(r0["star_kind"]), star_source=r0["star_source"], hip=int(r0["hip"] or 0),
                  star_sigma_mas=r0["sigma_mas"], ra=ra, dec=dec,
                  parallax_mas=float(row["parallax"].fillna(0).iloc[0]),
                  corr_parallax_mas=corr["parallax_mas"], corr_deflection_mas=corr["deflection_mas"],
                  et_ca=sol["et_ca"], miss_km=sol["miss_km"], limb_dist_km=LIMB_RADIUS_KM - sol["miss_km"],
                  waxing=waxing(spice, sol["et_ca"]))
        for key, tag2 in (("et_d", "D"), ("et_r", "R")):
            ev[tag2] = dict(et=sol[key], utc=spice.et2utc(sol[key], "ISOC", 2), **contact(obs, spice, sol[key], s))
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
               site_name=site_name, version=__version__)
    for p in ("D", "R"):
        c, k = ev[p], p.lower()
        rec.update({f"{k}_visible": bool(c["visible"]), f"{k}_limb": c["limb"], f"{k}_pa": round(c["pa"], 2),
                    f"{k}_ca": round(c["ca"], 2), f"{k}_cusp": c["cusp"], f"{k}_alt": round(c["alt"], 2),
                    f"{k}_az": round(c["az"], 2), f"{k}_sun_alt": round(c["sun_alt"], 2),
                    f"{k}_vn_kms": round(c["vn_kms"], 4)})
    return rec


def summary(C, lim, start, days, events, n_stars, warnings, t0):
    s = C.site
    return dict(kind="moon", version=__version__, run_utc=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
                window_start=start, window_days=days, events=len(events),
                hits=len(events), limits=dict(lim, limb_radius_km=LIMB_RADIUS_KM),
                site=dict(name=C.site_name, lat=C.LAT, lon=C.LON, ele=C.ELE_MSL, geoid_m=C.GEOID_M,
                          ele_wgs84=C.ELE, ele_ref=s.get("ele_ref", ""), mpc_code=s.get("mpc_code", ""),
                          desc=s.get("desc", "")),
                catalog=C.gaia_local_dir, stars=n_stars, warnings=warnings, total_s=round(time.time() - t0, 1))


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
    print(f"PySyzygos {__version__} moon: site {C.site_name}, {start} + {a.days:g} d, dark limb G <= "
          f"{lim['moon_gmax']:g}, bright limb G <= {lim['moon_bright_gmax']:g}, Moon alt >= {lim['moon_min_alt']:g}, "
          f"Sun alt <= {lim['moon_max_sun_alt']:g}, catalog {C.gaia_local_dir}")
    n_stars = []
    events = search(spice, cat, obs, et0, et1, lim, keep_all=a.all, n_stars=n_stars)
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
    if not a.no_save:
        sm = summary(C, lim, start, a.days, events, n_stars[0] if n_stars else 0, warnings_, t0)
        save(events, sm, cat.release, getattr(C, "results_db", "pysyzygos.db"), new_series=a.fresh)
        print(f"saved to the Moon results list ({CSV}); report: pysyzygos report {CSV} -o {HTML} --layout moon")
    return 0


if __name__ == "__main__":
    sys.exit(main())
