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

from pysyzygos.constants import MOON_RADIUS_KM   # (constants.py)
# Until the limb profile: the mean height of the observed limb above that sphere, measured on 377 video timings
# 2016-2021 of the Lunar Occultation Archive (VizieR VI/132C; docs/verification/lunar_archive_check.py): median
# 1.445, mean 1.421 km, spread 1.31 km (1 sigma). The limb seen is the highest terrain along each line of sight, so
# it lies above the mean radius; with the bare sphere the predicted times were ~2-3 s off on average.
from pysyzygos.constants import MOON_MEAN_LIMB_KM as MEAN_LIMB_KM   # (constants.py)
LIMB_RADIUS_KM = MOON_RADIUS_KM + MEAN_LIMB_KM
STEP_S = 600.0               # scan grid of the Moon's track (s); the Moon moves < 0.15 deg in it
from pysyzygos.constants import MOON_PAD_DEG as PAD_DEG   # (constants.py)
MOON = "MOON"                # SPICE name (never a number: see CLAUDE.md "never name a real body by a numeric string")

# Defaults of the limits (config keys moon_* override; see templates/pysyzygos_config.py)
DEFAULTS = dict(moon_gmax=10.0,           # faintest star (G) at a dark limb
                moon_bright_gmax=6.0,     # faintest star at a bright limb (glare)
                moon_min_alt=None,        # lowest Moon altitude (deg); None: the site's min_alt
                moon_max_sun_alt=None,    # highest Sun altitude (deg); None: the site's max_sun_alt
                moon_daylight_mag=-1.5,   # planets at least this bright also with the Sun up (None: never)
                sun_radius_arcsec=959.63)  # the Sun's radius at 1 AU (eclipse.py)


# ----------------------------------------------------------------------------------------------- observers
from pysyzygos.observer import Site as SiteObserver     # a site on the Earth (observer.py; WGS84, light time from it)


# ----------------------------------------------------------------------------------------------- geometry
def unit(v):
    """Unit vector(s) of v along its last axis.

    v: (3,) or (n, 3) array-like, any length
    Returns: ndarray of the same shape, each vector of length 1
    """
    v = np.asarray(v, float)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


# Math: MO.2 (slide MO): the line of sight's distance vector from the Moon's center.
def limb_offset(M, s):
    """Perpendicular vector (km) from the line of sight toward the star s (unit) to the Moon's centre M (observer ->
    Moon): its length is the distance of the star's ray from the Moon's centre; < radius = occulted.

    M: (3,) float, km, J2000 vector observer -> the Moon's center
    s: (3,) float, J2000 unit vector toward the star
    Returns: (3,) float, km, J2000: the part of M perpendicular to s (star's ray -> Moon's center)
    """
    M = np.asarray(M, float)
    return M - np.dot(M, s) * s


def miss_km(obs, et, s):
    """Distance (km) of the star's ray from the Moon's center at et; inf when the Moon is on the far side of
    the observer from the star.

    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    et: float, ET (TDB seconds past J2000)
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    Returns: float, km
    """
    M = obs.target(MOON, et)
    return float(np.linalg.norm(limb_offset(M, s))) if np.dot(M, s) > 0 else float("inf")


def sky_axes(d, pole=None):
    """North and east unit vectors on the sky at the J2000 direction d (east = z x d, north = d x east); pole: another
    north pole (J2000 unit vector; mars.py: Mars' own), default the celestial one.

    d: (3,) float, J2000 direction of the sky point (any length)
    pole: (3,) float J2000 unit vector of the north pole to use, or None (the celestial pole, J2000 z)
    Returns: (north, east): two (3,) float J2000 unit vectors, perpendicular to d
    """
    d = unit(d)
    e = np.cross([0.0, 0.0, 1.0] if pole is None else pole, d)
    e = e / np.linalg.norm(e)
    return np.cross(d, e), e


# Math: MO.5 (slide MO): position angle on the sky, north through east.
def position_angle(d, p, pole=None):
    """Position angle (deg, north through east) of the direction p seen from the sky direction d.

    d: (3,) float, J2000 direction of the sky point the angle is measured at (the Moon's center)
    p: (3,) float, J2000 vector of the direction on the sky (its part along d is ignored)
    pole: as sky_axes (None: celestial north)
    Returns: float, deg, 0..360
    """
    n, e = sky_axes(d, pole)
    return math.degrees(math.atan2(float(np.dot(p, e)), float(np.dot(p, n)))) % 360.0


def wrap180(a):
    """The angle a wrapped to -180..180.

    a: float or ndarray, deg
    Returns: the same type, deg in [-180, 180)
    """
    return (a + 180.0) % 360.0 - 180.0


# Math: MO.6 (slide MO): the angle from the nearer cusp, + dark, - bright limb.
def cusp_angle(pa, pa_bright):
    """(CA, cusp): the contact's angle from the nearer cusp (deg) and that cusp ('N' or 'S'). CA > 0 on the dark limb,
    < 0 on the bright limb (Occult's sign). The cusps are at pa_bright +- 90.

    pa: float, deg, position angle of the contact
    pa_bright: float, deg, position angle of the bright limb's middle (toward the Sun)
    Returns: (ca, cusp): float deg (-90..90), str 'N' or 'S'
    """
    delta = wrap180(pa - pa_bright)
    ca = abs(delta) - 90.0
    cusps = ((pa_bright + 90.0) % 360.0, (pa_bright - 90.0) % 360.0)
    near = min(cusps, key=lambda c: abs(wrap180(pa - c)))
    return ca, ("N" if abs(wrap180(near)) < 90.0 else "S")


# ----------------------------------------------------------------------------------------------- scan
# Math: MO.1, LT.1 (slides MO, LT): the Moon from the site, light time from the site (SiteObserver.target).
def track(obs, et0, et1, step_s=STEP_S):
    """Times and the Moon's vectors from the observer on the scan grid (one step beyond both ends).

    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    et0, et1: float, ET (TDB seconds past J2000), the window
    step_s: float, s, grid step (STEP_S)
    Returns: (ets, M): (n,) float ET; (n, 3) float km, J2000 vectors observer -> Moon
    """
    ets = np.arange(et0 - step_s, et1 + 2 * step_s, step_s)
    return ets, np.array([obs.target(MOON, t) for t in ets])


def candidate_rows(cat, U, w_deg, gmax):
    """Catalog row indices of the stars within w_deg of the Moon's path U (G <= gmax), plus the fast movers.

    cat: starcat.StarCatalog (local catalog, format 2: _path_rows, hpm_rows, core, frame)
    U: (n, 3) float, J2000 unit vectors observer -> Moon on the scan grid (track's M normalized)
    w_deg: float or (n,) float, deg, half width of the strip around the path
    gmax: float, G mag, faintest star
    Returns: (k,) int64, sorted catalog row indices
    """
    idx = cat._path_rows(U, w_deg, gmax)
    if len(getattr(cat, "hpm_rows", [])):
        from pysyzygos.starcat import _mag
        h = cat.hpm_rows[_mag(cat.core["g"][cat.hpm_rows]) <= gmax + 1e-9]
        idx = np.union1d(idx, h)
    return idx


# Math: MO.4 (slide MO): the candidates, every pass of the Moon over a star.
def approach(U, a_rad, S, step_s, rate_max):
    """Every pass of the Moon over each star: (star index, grid index of the pass's smallest separation) pairs where
    that separation is below the Moon's angular radius + half a step's motion. A star can be passed several times
    in a long window (the Moon returns every ~27.3 days: the Pleiades ~13 times a year), each pass is a candidate.

    U: (n, 3) float, J2000 unit vectors observer -> Moon on the scan grid
    a_rad: (n,) float, rad, the Moon's angular radius (candidate disk) at each grid point
    S: (m, 3) float, J2000 unit vectors toward the stars (linear_place at the window's middle)
    step_s: float, s, the grid step
    rate_max: float, rad/s, the Moon's largest motion on the sky
    Returns: (star_idx, grid_idx): two (k,) int arrays (indices into S and U), one pair per pass
    """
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
# Math: CA.1 (slide CA): the closest approach, solved for the offset from the guess.
def closest(obs, s, et_guess, half_s):
    """(et, km): the closest approach of the star's ray to the Moon's centre near et_guess (+-half_s).

    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    et_guess: float, ET (TDB seconds past J2000), the guess (scan grid point)
    half_s: float, s, half width of the search interval
    Returns: (et, km): float ET of the closest approach, float km distance of the ray from the Moon's center
    """
    from scipy.optimize import minimize_scalar
    f = lambda x: miss_km(obs, et_guess + x, s)           # offset from et_guess: minimize_scalar's tolerance is relative
    res = minimize_scalar(f, bounds=(-half_s, half_s), method="bounded", options={"xatol": 1e-3})
    return et_guess + float(res.x), float(res.fun)


# Math: MO.3 (slide MO): D and R where the distance equals the limb's radius.
def contacts(obs, s, et_ca, d_min, radius_km):
    """(et_d, et_r) where the ray's distance from the centre equals radius_km, or None (it stays outside).

    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    et_ca: float, ET (TDB seconds past J2000) of the ray's closest approach to the Moon's center (closest)
    d_min: float, km, that closest distance
    radius_km: float, km, the limb sphere tested (LIMB_RADIUS_KM, or a bracket sphere of on_profile)
    Returns: (et_d, et_r): two float ET (disappearance, reappearance), or None (d_min >= radius_km, or no crossing)
    """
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
    equals the radius. dict(et_ca, miss_km[, et_d, et_r]).

    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    et_guess: float, ET (TDB seconds past J2000), the guess
    half_s: float, s, half width of the search interval
    radius_km: float, km, the limb sphere
    Returns: dict(et_ca float ET, miss_km float km[, et_d, et_r float ET when occulted])
    """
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


def limb_R0():
    """LOLA's reference sphere (limb.R0_KM = MOON_RADIUS_KM).

    Returns: float, km
    """
    return MOON_RADIUS_KM
GRID_S = 1.0                  # exact Moon positions every second inside the bracket, interpolated to ...
FINE_S = 0.25                 # ... this grid for the crossings (a graze's mountains are seconds apart)


# Math: ML.3 (slide ML): the crossings of the real limb.
def profile_crossings(spice, obs, s, t_lo, t_hi, H):
    """Every crossing of the LOLA limb by the star's ray between t_lo and t_hi: [dict(et, phase 'D' (outside ->
    behind) or 'R', limb_h_km)], sorted by time. The profile is computed once for the position angles the star
    passes in the bracket (the Moon's libration changes in days, not seconds).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    t_lo, t_hi: float, ET (TDB seconds past J2000), the bracket
    H: limb.Heights, the LOLA limb profile
    Returns: list of dict(et float ET, phase 'D' or 'R', limb_h_km float km above limb.R0_KM), sorted by et
    """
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


# Math: ML.3 (slide ML): the bracket between the highest and the lowest terrain; a graze when the inner one is not reached.
def on_profile(spice, obs, s, et_ca, d_min, H):
    """D and R on the limb profile: (D crossing, R crossing, all crossings, graze) or None (not occulted: the ray
    passes above every mountain). Brackets: between the outer and inner spheres' contacts; a graze (the inner sphere
    not reached): the whole passage of the outer one.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    et_ca: float, ET (TDB seconds past J2000) of the closest approach (closest)
    d_min: float, km, the ray's closest distance from the Moon's center
    H: limb.Heights, the LOLA limb profile
    Returns: (d, r, xs, graze): d and r dicts of profile_crossings (first D, last R), xs all crossings (list),
        graze bool; or None
    """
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
    """The data of one contact (D or R) at et for the star direction s.

    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000) of the contact
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    radius_km: float, km, the limb radius (for the lit-limb test)
    Returns: dict(pa deg, ca deg, cusp 'N'|'S', limb 'B' bright | 'D' dark, vn_kms float km/s (+ outward), alt, az deg
        (the star's = the Moon's limb at the contact), sun_alt deg, elong deg (Moon-Sun), illum % lit,
        dist_km float km observer -> Moon)
    """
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
    """True while the Moon waxes (its ecliptic longitude minus the Sun's in 0..180).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    Returns: bool (geocentric)
    """
    m = np.asarray(spice.spkpos(MOON, et, "ECLIPJ2000", "CN", "EARTH")[0], float)
    s = np.asarray(spice.spkpos("SUN", et, "ECLIPJ2000", "CN", "EARTH")[0], float)
    return (math.degrees(math.atan2(m[1], m[0]) - math.atan2(s[1], s[0])) % 360.0) < 180.0


# ----------------------------------------------------------------------------------------------- stars
GAIA_SOURCE = "Gaia"
from pysyzygos.constants import HIP_MATCH_ARCSEC as MATCH_ARCSEC   # (constants.py)
from pysyzygos.constants import HIP_MATCH_DMAG as MATCH_DMAG   # (constants.py)


def _years(jyear, epoch):
    """Years from epoch to jyear.

    jyear: float, Julian year
    epoch: float or (n,) float, Julian years (the stars' catalog epochs)
    Returns: ndarray float, years
    """
    return np.asarray(jyear - np.asarray(epoch, float), float)


def linear_place(stars, jyear):
    """(ra, dec) in deg at jyear by the proper motion only (scan and matching; place() is the exact one).

    stars: pandas DataFrame with ra, dec (deg), pmra (mas/yr, times cos dec), pmdec (mas/yr), epoch_jyear
    jyear: float, Julian year
    Returns: (ra, dec): (n,) float deg (ra in 0..360)
    """
    dt = _years(jyear, stars["epoch_jyear"].to_numpy(float))
    dec0 = stars["dec"].to_numpy(float)
    dec = dec0 + np.nan_to_num(stars["pmdec"].to_numpy(float)) * dt / 3.6e6
    ra = stars["ra"].to_numpy(float) + (np.nan_to_num(stars["pmra"].to_numpy(float)) * dt / 3.6e6
                                        / np.maximum(np.cos(np.radians(dec0)), 1e-6))
    return ra % 360.0, dec


def place(row, utc):
    """Exact (ra, dec) in deg at utc of a one-row frame: Gaia rows as the asteroid search (proper-motion bias,
    radial velocities of fast stars), Hipparcos rows from their epoch.

    row: one-row pandas DataFrame of star_list (star_source picks the method)
    utc: str, ISO UTC 'YYYY-MM-DDTHH:MM:SS[.fff]'
    Returns: (ra, dec): float deg, ICRS barycentric direction at utc (before parallax and deflection)
    """
    from pysyzygos import corridor, hipparcos
    r = row.iloc[0]
    if r["star_source"] == GAIA_SOURCE:
        p = corridor.propagate_exact(row[[c for c in row.columns if c not in ("epoch_jyear",)]], utc)
        tag = utc[:10].replace("-", "")
        return float(p[f"ra_{tag}"].iloc[0]), float(p[f"dec_{tag}"].iloc[0])
    return hipparcos.propagate(r["ra"], r["dec"], r["parallax"], r["pmra"], r["pmdec"], utc, r["epoch_jyear"])


def star_bp_rp(r):
    """BP-RP of a star of star_list (Gaia's extras columns; Hipparcos: from V-I), None if unknown (preview colour).

    r: one row of star_list (pandas Series or dict)
    Returns: float mag, or None
    """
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
    """'HIP 21421' for a star without a Gaia entry or with Hipparcos' astrometry, else its Gaia id (+ ' = HIP n').

    r: one row of star_list (source_id: negative = -HIP for Hipparcos-only stars; hip: 0 or the HIP number)
    Returns: str
    """
    if int(r["source_id"]) < 0:
        return f"HIP {int(r['hip'])}"
    hip = int(r["hip"] or 0)
    return f"{int(r['source_id'])}" + (f" = HIP {hip}" if hip else "")


# Math: HS.2 (slide HS): Gaia's astrometry, or the bright-star add-on's (USNO, Hipparcos) where that is better.
def star_list(cat, U, w_deg, gmax, jyear, home=".", log=print):
    """Stars near the Moon's path as one frame (Gaia rows and the Hipparcos stars Gaia lacks or measures worse):
    columns of StarCatalog.frame + epoch_jyear, hip, star_source, sigma_mas (1-sigma position error at jyear; NaN:
    Gaia's own, tiny).

    cat: starcat.StarCatalog (local catalog, format 2: _path_rows, hpm_rows, core, frame)
    U: (n, 3) float, J2000 unit vectors observer -> Moon on the scan grid (track's M normalized)
    w_deg: float, deg, half width of the strip around the path
    gmax: float, G mag, faintest star
    jyear: float, Julian year of the window's middle (sigma_mas, Hipparcos matching)
    home: str, the data folder (hipparcos/)
    log: callable(str), progress lines
    Returns: pandas DataFrame, one row per star
    """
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
    from pysyzygos import brightstars                    # G <= 9: the add-on's choice and its better USNO positions
    ours = {int(b["hip"]): b for b in brightstars.load(getattr(cat, "release", "Gaia DR3"))}
    for j in range(len(h)):
        b = ours.get(int(h["hip"].iat[j]))
        if b is not None:
            for c in ("ra", "dec", "parallax", "pmra", "pmdec"):
                h.at[h.index[j], c] = float(b[c])
            h.at[h.index[j], "epoch_jyear"] = float(corridor.GAIA_EPOCH_YEAR)
            h.at[h.index[j], "sigma_mas"] = math.hypot(b["pos_err"], b["pm_err"] * (jyear - corridor.GAIA_EPOCH_YEAR))
            h.at[h.index[j], "star_source"] = brightstars.SOURCES[int(b["source"])]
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
        if int(h["hip"].iat[j]) in ours or (h["phot_g_mean_mag"].iat[j] > brightstars.GMAX and brightstars.replaces(
                int(g["star_kind"].iat[i]), 1, brightstars.REAL[1] * sh, sg)):       # Gaia's solution is the weaker one
            for c in ("ra", "dec", "parallax", "pmra", "pmdec", "epoch_jyear", "sigma_mas"):
                g.at[i, c] = h[c].iat[j]
            g.at[i, "star_source"] = h["star_source"].iat[j]
            replaced += 1
        else:
            kept += 1
    log(f"Moon: {len(h)} Hipparcos stars near the path: {len(add)} not in Gaia (added), {replaced} with Hipparcos' "
        f"astrometry (Gaia's weaker), {kept} Gaia's")
    out = pd.concat([g, h.iloc[add]], ignore_index=True) if add else g
    return out


# ----------------------------------------------------------------------------------------------- driver
COMPASS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


# Math: GZ.3 (slide GZ): the nearest point of the graze line, within the site's reach.
def graze_near(spice, obs, s, et_ca, reach_km):
    """The graze line nearest the site within reach_km (the star not covered at the site): dict(lat, lon, et,
    dist_km, bearing_deg, compass, side) of the nearest point of the smooth-limb limit line (graze.REF_RADIUS_KM), at
    the site's height; None when none is within reach (or the line is not found).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer.Site on the Earth (lat, lon deg, h_m m)
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    et_ca: float, ET (TDB seconds past J2000) of the closest approach at the site
    reach_km: float, km, the farthest line kept
    Returns: dict(lat, lon deg, et float ET, dist_km km, bearing_deg deg from the site (north 0, east 90), compass str
        (16 points), side 'N'|'S' (which limit of the zone)) or None
    """
    from pysyzygos import graze
    h = obs.h_m / 1000.0
    span = reach_km / graze.EARTH_KM_DEG + 0.5
    p1 = graze.limit_point(spice, s, obs.lon, obs.lat, et_ca, graze.REF_RADIUS_KM, h, span_deg=span)
    if p1 is None:
        return None
    dl = 0.2
    p2 = graze.limit_point(spice, s, obs.lon + dl, p1[0], p1[1], graze.REF_RADIUS_KM, h, span_deg=0.5)
    if p2 is None:
        return None
    k = graze.EARTH_KM_DEG
    cl = math.cos(math.radians(obs.lat))
    a = np.array([(p1[0] - obs.lat) * k, 0.0])                       # (north, east) km from the site
    b = np.array([(p2[0] - obs.lat) * k, dl * k * cl])
    u = (b - a) / np.linalg.norm(b - a)
    foot = a + (-(a @ u)) * u                                         # the perpendicular's foot on the line
    lon_f = obs.lon + foot[1] / (k * cl)
    p3 = graze.limit_point(spice, s, lon_f, obs.lat + foot[0] / k, p1[1], graze.REF_RADIUS_KM, h, span_deg=0.5)
    if p3 is None:
        return None
    north, east = (p3[0] - obs.lat) * k, (lon_f - obs.lon) * k * cl
    dist = math.hypot(north, east)
    if dist > reach_km:
        return None
    # which limit: the site is outside the zone, so a line south of it is the zone's NORTHERN limit (and v.v.)
    side = "N" if north < 0 else "S"
    bearing = math.degrees(math.atan2(east, north)) % 360.0
    return dict(lat=p3[0], lon=lon_f, et=p3[1], dist_km=dist, bearing_deg=bearing,
                compass=COMPASS[int((bearing + 11.25) // 22.5) % 16], side=side)


def _graze_event(spice, obs, s, et_ca, d_min, row, ra, dec, corr, limits, reach_km, heights):
    """A graze-only event (the star not covered at the site, its limit line within reach): the contact data at the
    line's nearest point (D = R = there, at the closest approach), or None.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer.Site on the Earth
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    et_ca: float, ET (TDB seconds past J2000) of the closest approach at the site
    d_min: float, km, the ray's closest distance from the Moon's center there
    row: one-row pandas DataFrame of star_list (source_id, phot_g_mean_mag, star_kind, star_source, hip, sigma_mas, ...)
    ra, dec: float, deg, the star's exact place (place)
    corr: dict of astrometry.corrected_star_dir (parallax_mas, deflection_mas)
    limits: dict of the Moon limits (DEFAULTS' keys, filled by limits_from_config): moon_gmax, moon_bright_gmax,
        moon_min_alt, moon_max_sun_alt (deg), ...
    reach_km: float, km, the farthest graze line kept
    heights: limb.Heights (LOLA limb profile) or None (the mean-limb sphere LIMB_RADIUS_KM)
    Returns: event dict as star_event's (graze_only True, graze_line = graze_near's dict, D and R the same
        contact) or None
    """
    from pysyzygos import graze
    if d_min - graze.REF_RADIUS_KM > reach_km:
        return None
    M = obs.target(MOON, et_ca)                          # a quick look at the site first: Moon and Sun near the limits
    if obs.alt_az(et_ca, M)[0] < limits["moon_min_alt"] - 3.0 or \
            obs.alt_az(et_ca, obs.target("SUN", et_ca))[0] > limits["moon_max_sun_alt"] + 3.0:
        return None
    gn = graze_near(spice, obs, s, et_ca, reach_km)
    if gn is None:
        return None
    pobs = SiteObserver(spice, gn["lat"], gn["lon"], obs.h_m)
    c = contact(pobs, spice, gn["et"], s, graze.REF_RADIUS_KM)
    r0 = row.iloc[0]
    ev = dict(star=int(r0["source_id"]), name=star_name(r0), g=float(r0["phot_g_mean_mag"]), kind=int(r0["star_kind"]),
              star_source=r0["star_source"], hip=int(r0["hip"] or 0), star_sigma_mas=r0["sigma_mas"], ra=ra, dec=dec,
              bp_rp=star_bp_rp(r0), parallax_mas=float(row["parallax"].fillna(0).iloc[0]),
              corr_parallax_mas=corr["parallax_mas"], corr_deflection_mas=corr["deflection_mas"], et_ca=et_ca,
              miss_km=d_min, limb_dist_km=LIMB_RADIUS_KM - d_min, waxing=waxing(spice, et_ca),
              profile=heights.name if heights is not None else "", graze=True, graze_only=True, crossings=[],
              s=[float(x) for x in s], graze_line=gn)
    cd = dict(et=gn["et"], utc=spice.et2utc(gn["et"], "ISOC", 2), **c, limb_h_km=None, sphere_et=None)
    cd["visible"] = visible(ev, cd, limits)
    ev["D"], ev["R"] = cd, dict(cd)
    return ev


def search(spice, cat, obs, et0, et1, limits, step_s=STEP_S, log=print, keep_all=False, n_stars=None, heights=None,
           graze_reach_km=None):
    """Occultations of catalog stars by the Moon for obs in [et0, et1]: list of event dicts (sorted by time).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    cat: starcat.StarCatalog (local catalog, format 2: _path_rows, hpm_rows, core, frame)
    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    et0, et1: float, ET (TDB seconds past J2000), the window
    limits: dict of the Moon limits (DEFAULTS' keys, filled by limits_from_config): moon_gmax, moon_bright_gmax,
        moon_min_alt, moon_max_sun_alt (deg), ...
    step_s: float, s, the scan grid step
    log: callable(str), progress lines
    keep_all: bool, also events whose contacts cannot be observed
    n_stars: list or None; the number of stars near the path is appended to it
    heights: limb.Heights (LOLA limb profile) or None (the mean-limb sphere LIMB_RADIUS_KM)
    graze_reach_km: float km or None; also graze lines within this distance of the site (graze_only events)
    Returns: list of event dicts (star_event's or _graze_event's), sorted by the D time
    """
    import pandas as pd
    from pysyzygos import astrometry, corridor
    from pysyzygos import limb as limb_mod
    gmax = max(limits["moon_gmax"], limits["moon_bright_gmax"])
    ets, M = track(obs, et0, et1, step_s)
    U = unit(M)
    r_cand = limb_mod.R0_KM + LIMB_H_MAX_KM if heights is not None else LIMB_RADIUS_KM   # the largest disk
    if graze_reach_km:                                   # grazes within reach: the ray within reach of the limb (in the
        r_cand += float(graze_reach_km)                  # sky plane at most the distance on the ground)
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
        if graze_reach_km and d_min > LIMB_RADIUS_KM and contacts(obs, s, et_ca, d_min, LIMB_RADIUS_KM) is None:
            gev = _graze_event(spice, obs, s, et_ca, d_min, row, ra, dec, corr, limits, graze_reach_km, heights)
            if gev is not None and (keep_all or gev["D"]["visible"]):   # not covered here: a graze line near?
                events.append(gev)
            continue
        ev = star_event(spice, obs, row, ra, dec, s, corr, et_ca, d_min, limits, heights, keep_all)
        if ev is not None:
            events.append(ev)
    events.sort(key=lambda e: e["D"]["et"])
    return events


def star_event(spice, obs, row, ra, dec, s, corr, et_ca, d_min, limits, heights=None, keep_all=False):
    """The occultation of one star (catalog row, corrected direction s) at obs near its closest approach et_ca, or None
    (not covered, or neither contact observable unless keep_all).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer
    row: one-row pandas DataFrame of star_list (source_id, phot_g_mean_mag, star_kind, star_source, hip, sigma_mas, ...)
    ra, dec: float, deg, the star's exact place (place)
    s: (3,) float, J2000 unit vector toward the star (its corrected direction: astrometry.corrected_star_dir)
    corr: dict of astrometry.corrected_star_dir (parallax_mas, deflection_mas)
    et_ca: float, ET (TDB seconds past J2000) of the closest approach (closest)
    d_min: float, km, the ray's closest distance from the Moon's center
    limits: dict of the Moon limits (DEFAULTS' keys, filled by limits_from_config): moon_gmax, moon_bright_gmax,
        moon_min_alt, moon_max_sun_alt (deg), ...
    heights: limb.Heights (LOLA limb profile) or None (the mean-limb sphere LIMB_RADIUS_KM)
    keep_all: bool, keep it even if neither contact can be observed
    Returns: dict(star int (source_id; -HIP), name, g, kind, star_source, hip, star_sigma_mas, ra, dec, bp_rp,
        parallax_mas, corr_parallax_mas, corr_deflection_mas, et_ca, miss_km, limb_dist_km (km inside the mean limb),
        waxing, profile (heights' name or ''), s (list of 3), graze bool, crossings [(phase, et, limb_h_km)],
        D and R: contact()'s dict + et, utc, limb_h_km, sphere_et, visible) or None
    """
    from pysyzygos import limb as limb_mod
    sphere = contacts(obs, s, et_ca, d_min, LIMB_RADIUS_KM)          # the mean limb
    prof = None
    if heights is not None:                              # on the LOLA limb profile (else the sphere + mean limb)
        if sphere is None and d_min > limb_mod.R0_KM + LIMB_H_MAX_KM:
            return None
        if not keep_all and sphere is not None and not any(   # neither contact observable: no refinement
                visible(dict(g=float(row["phot_g_mean_mag"].iloc[0])), contact(obs, spice, t_, s), limits)
                for t_ in sphere):
            return None
        prof = on_profile(spice, obs, s, et_ca, d_min, heights)
        if prof is None:
            return None                                  # passes above every mountain (or no full D/R pair)
    elif sphere is None:
        return None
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
    ev["s"] = [float(x) for x in s]                      # the star's corrected direction (grazes, maps)
    ev["graze"] = bool(prof and prof[3])
    ev["crossings"] = [(x["phase"], x["et"], round(x["limb_h_km"], 3)) for x in prof[2]] if prof else []
    for key, tag2, k in (("et_d", "D", 0), ("et_r", "R", 1)):
        et_c = sol[key]
        extra = dict(limb_h_km=prof[k]["limb_h_km"] if prof else None,
                     sphere_et=sphere[k] if sphere else None)
        ev[tag2] = dict(et=et_c, utc=spice.et2utc(et_c, "ISOC", 2), **contact(obs, spice, et_c, s), **extra)
        ev[tag2]["visible"] = visible(ev, ev[tag2], limits)
    return ev if keep_all or ev["D"]["visible"] or ev["R"]["visible"] else None


def visible(ev, c, limits):
    """Can this contact be observed: Moon high enough, Sun low enough, star bright enough for its limb.

    ev: event dict (uses 'g', G mag)
    c: contact dict (contact(): alt, sun_alt, limb)
    limits: dict of the Moon limits (DEFAULTS' keys, filled by limits_from_config): moon_gmax, moon_bright_gmax,
        moon_min_alt, moon_max_sun_alt (deg), ...
    Returns: bool
    """
    if c["alt"] < limits["moon_min_alt"] or c["sun_alt"] > limits["moon_max_sun_alt"]:
        return False
    return ev["g"] <= (limits["moon_bright_gmax"] if c["limb"] == "B" else limits["moon_gmax"])


# ----------------------------------------------------------------------------------------------- output
COLUMNS = ["utc", "ph", "star", "name", "g", "graze", "limb", "pa", "ca", "alt", "az", "sun_alt", "illum", "vn_kms", "limb_dist_km"]


def rows(events, both=False):
    """One row per visible contact (both: also the ones that cannot be observed), Occult's way: D and R apart.

    events: list of event dicts (search, moonbodies, eclipse, ...)
    both: bool, also contacts that cannot be observed
    Returns: list of dicts with the COLUMNS keys (str, float), sorted by utc
    """
    out = []
    for e in events:
        for ph in (("D",) if e.get("graze_only") else ("D", "R")):
            c = e[ph]
            if not (both or c["visible"]):
                continue
            out.append(dict(utc=c["utc"], ph="G" if e.get("graze_only") else ph, star=e["star"], name=e.get("name", str(e["star"])), g=round(e["g"], 2), limb=c["limb"],
                            pa=round(c["pa"], 1), ca=f"{c['ca']:+.0f}{c['cusp']}", alt=round(c["alt"], 1),
                            az=round(c["az"], 1), sun_alt=round(c["sun_alt"], 1),
                            illum=f"{c['illum']:.0f}{'+' if e['waxing'] else '-'}", vn_kms=round(c["vn_kms"], 3),
                            limb_dist_km=round(e["limb_dist_km"], 1),
                            graze=body_text(e, ph) if e.get("body") else (f"{e['graze_line']['dist_km']:.1f} km {e['graze_line']['compass']} "
                                   f"{e['graze_line']['side']} limit" if e.get("graze_only") else "")))
    out.sort(key=lambda r: r["utc"])
    return out


def body_text(e, ph):
    """The other contact of a planet or moon beside its C1 (D) or C4 (R): 'C1, C2 20:20:41.6'.

    e: event dict with 'body' (moonbodies: c1..c4 as (et, utc) pairs, coverage, type, max_utc) and maybe 'eclipse'
        or 'leclipse' (lunar eclipse: type, umag, times)
    ph: 'D' or 'R'
    Returns: str
    """
    b = e["body"]
    if e.get("leclipse"):
        L = e["leclipse"]
        return (f"{'P1' if ph == 'D' else 'P4'}, {L['type']} lunar eclipse, umbral mag {L['umag']:.3f}, greatest "
                f"{L['times']['max'][11:19]}" + (f", U2 {L['times']['u2'][11:19]}, U3 {L['times']['u3'][11:19]}"
                                                  if L["times"]["u2"] else ""))
    if e.get("eclipse"):
        return (f"{'C1' if ph == 'D' else 'C4'}, {b['type']} eclipse, {100 * b['coverage']:.0f} % covered, max "
                f"{b['max_utc'][11:19]}" + (f", C2 {b['c2'][1][11:21]}, C3 {b['c3'][1][11:21]}" if b["c2"][0] else ""))
    k, k2 = ("c1", "c2") if ph == "D" else ("c4", "c3")
    return f"{k.upper()}, " + (f"{k2.upper()} {b[k2][1][11:21]}" if b[k2][0] else f"partial, {100 * b['coverage']:.0f} % covered")


def print_table(rs, out=sys.stdout):
    """Print rows() as a fixed-width text table (the CLI's output).

    rs: list of rows() dicts
    out: file-like, default sys.stdout
    Returns: None
    """
    head = (f"{'UTC':23s} {'Ph':2s} {'Star':>32s} {'G':>5s} {'L':1s} {'PA':>6s} {'CA':>5s} {'Alt':>5s} {'Az':>5s} "
            f"{'Sun':>5s} {'Ill%':>5s} {'vn km/s':>8s} {'in km':>7s}  graze line / disk contacts")
    print(head, file=out)
    for r in rs:
        print(f"{r['utc']:23s} {r['ph']:2s} {r['name']:>32s} {r['g']:5.2f} {r['limb']:1s} {r['pa']:6.1f} {r['ca']:>5s} "
              f"{r['alt']:5.1f} {r['az']:5.1f} {r['sun_alt']:5.1f} {r['illum']:>5s} {r['vn_kms']:8.3f} "
              f"{r['limb_dist_km']:7.1f}  {r.get('graze', '')}", file=out)


# ----------------------------------------------------------------------------------------------- results
TARGET = "L:Moon"                     # target id in the results database (bodies.py's prefix style)
LIST, CSV, HTML = "moon", "moon_log.csv", "moon_report.html"
LIST_EARTH, CSV_EARTH, HTML_EARTH = "moon_earth", "moon_earth_log.csv", "moon_earth_report.html"   # anywhere on Earth


def best_contact(ev):
    """The contact the event is listed by: D if it can be observed (or neither can), else R.

    ev: event dict of search / star_event (or moonbodies/eclipse/transit events: 'body', 'eclipse', ...)
    Returns: 'D' or 'R'
    """
    return "D" if ev["D"]["visible"] or not ev["R"]["visible"] else "R"


def record(ev, site_name, release):
    """The results-database record of one occultation (flat, like a hit-log line; D and R also as contacts).

    ev: event dict of search / star_event (or moonbodies/eclipse/transit events: 'body', 'eclipse', ...)
    site_name: str, the run's site (an event's own site_name wins: anywhere on Earth)
    release: str, the star catalog's release ('Gaia DR3', 'Gaia DR4')
    Returns: dict, flat record (target_id 'L:Moon', best_*, star_*, d_*/r_* contact fields, then body/eclipse/transit/
        lunar-eclipse and anywhere-on-Earth fields when present)
    """
    site_name = ev.get("site_name") or site_name         # (anywhere on Earth: the event's own point)
    ph = best_contact(ev)
    b = ev[ph]
    gl = ev.get("graze_line") or {}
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
               d_utc="" if ev.get("graze_only") else ev["D"]["utc"], r_utc="" if ev.get("graze_only") else ev["R"]["utc"],
               duration_s=None if ev.get("graze_only") else round(ev["R"]["et"] - ev["D"]["et"], 2),
               corr_parallax_mas=ev["corr_parallax_mas"], corr_deflection_mas=ev["corr_deflection_mas"],
               site_name=site_name, version=__version__,
               limb_profile=ev.get("profile", ""), graze=bool(ev.get("graze")),
               crossings=len(ev.get("crossings") or []), map_kml=ev.get("map_kml", ""),
               star_dir=[round(x, 12) for x in ev["s"]] if ev.get("s") is not None else None,
               graze_only=bool(ev.get("graze_only")),
               graze_line_dist_km=round(gl["dist_km"], 2) if gl else None,
               graze_line_bearing=round(gl["bearing_deg"], 1) if gl else None, graze_line_dir=gl.get("compass", ""),
               graze_line_lat=round(gl["lat"], 5) if gl else None, graze_line_lon=round(gl["lon"], 5) if gl else None,
               graze_line_side=gl.get("side", ""),
               global_start_utc=(ev.get("global_utc") or ("", ""))[0], global_end_utc=(ev.get("global_utc") or ("", ""))[1])
    for p in ("D", "R"):
        c, k = ev[p], p.lower()
        rec.update({f"{k}_visible": bool(c["visible"]), f"{k}_limb": c["limb"], f"{k}_pa": round(c["pa"], 2),
                    f"{k}_ca": round(c["ca"], 2), f"{k}_cusp": c["cusp"], f"{k}_alt": round(c["alt"], 2),
                    f"{k}_az": round(c["az"], 2), f"{k}_sun_alt": round(c["sun_alt"], 2),
                    f"{k}_vn_kms": round(c["vn_kms"], 4),
                    f"{k}_limb_h_km": None if c.get("limb_h_km") is None else round(float(c["limb_h_km"]), 3),
                    f"{k}_preview": c.get("preview") or ""})
    if ev.get("body"):                                   # a planet or moon: its four contacts (D = C1, R = C4)
        from pysyzygos import moonbodies
        rec.update(moonbodies.record_fields(ev))
        if ev.get("eclipse"):
            from pysyzygos import eclipse
            rec.update(eclipse.record_fields(ev), path_type=ev.get("path_type", ""))
        if ev.get("transit"):                            # transit.py: Mercury or Venus on the Sun
            from pysyzygos import transit
            rec.update(transit.record_fields(ev))
        if ev.get("leclipse"):                           # lunareclipse.py: the Moon in the Earth's shadow
            from pysyzygos import lunareclipse
            rec.update(lunareclipse.record_fields(ev))
    if ev.get("earth"):                                  # anywhere on Earth (moonearth.py): the event's point
        E_ = ev["earth"]
        rec.update(scope="earth", ground_lat=round(E_["lat"], 5), ground_lon=round(E_["lon"], 5), geo_utc=E_["geo_utc"])
        if not rec.get("global_start_utc") and E_["span"][0]:
            rec["global_start_utc"], rec["global_end_utc"] = E_["span"]
    return rec


def summary(C, lim, start, days, events, n_stars, warnings, t0, profile=""):
    """The run summary of a Moon search (db runs table, report header).

    C: the loaded config module (pysyzygos.config: map_dir, site_name, LAT, LON, moon_* keys, ...)
    lim: dict, the limits used (limits_from_config)
    start: str, window start (UTC, as given)
    days: float, window length
    events: list of event dicts
    n_stars: int, stars near the Moon's path
    warnings: list of str, run warnings
    t0: float, time.time() at the start (total_s)
    profile: str, the limb profile's name ('' = mean-limb sphere)
    Returns: dict (kind 'moon', version, run_utc, window, limits, site, catalog, stars, warnings, total_s)
    """
    s = C.site
    return dict(kind="moon", version=__version__, run_utc=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
                window_start=start, window_days=days, events=len(events),
                hits=len(events), limits=dict(lim, limb_radius_km=LIMB_RADIUS_KM, limb_profile=profile),
                site=dict(name=C.site_name, lat=C.LAT, lon=C.LON, ele=C.ELE_MSL, geoid_m=C.GEOID_M,
                          ele_wgs84=C.ELE, ele_ref=s.get("ele_ref", ""), mpc_code=s.get("mpc_code", ""),
                          desc=s.get("desc", "")),
                catalog=C.gaia_local_dir, stars=n_stars, warnings=warnings, total_s=round(time.time() - t0, 1))


def file_tag(ev):
    """The star's (or planet's) part of a file name.

    ev: event dict of search / star_event (or moonbodies/eclipse/transit events: 'body', 'eclipse', ...)
    Returns: str (Gaia id, 'HIP<n>', a body's name, or 'lunar_eclipse')
    """
    if ev.get("leclipse"):
        return "lunar_eclipse"
    return ev["name"] if ev.get("body") else ev["star"] if ev["star"] > 0 else f"HIP{ev['hip']}"


def preview_stem(ev, phase, site_name):
    """<map_stem>_<D|R>_<star> (several stars can be occulted in the same minute).

    ev: event dict of search / star_event (or moonbodies/eclipse/transit events: 'body', 'eclipse', ...)
    phase: 'D' or 'R'
    site_name: str
    Returns: str, file name without folder and extension
    """
    from pysyzygos import report
    star = file_tag(ev)
    return f"{report.map_stem(TARGET, ev[phase]['utc'], site_name)}_{phase}_{star}"


def write_previews(spice, obs, cat, events, heights, C):
    """The contact previews (moonpreview.py) of every observable D and R into C.map_dir; their paths go into the
    events (ev[phase]['preview']). Returns the number written.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site on a body, or Centre/Space): obs.target(name, et) -> (3,) float km, J2000 vector
        observer -> body, light time 'CN' from the observer (events with their own 'obs' use it)
    cat: starcat.StarCatalog or None (field stars)
    events: list of event dicts; ev[phase]['preview'] set in place
    heights: limb.Heights (LOLA limb profile) or None (the mean-limb sphere LIMB_RADIUS_KM)
    C: the loaded config module (pysyzygos.config: map_dir, site_name, LAT, LON, moon_* keys, ...)
    Returns: int
    """
    from pysyzygos import moonpreview, preview
    os.makedirs(C.map_dir, exist_ok=True)
    fov = preview.camera_fov_arcmin(C.camera_focal_mm, C.camera_sensor_mm)
    n = 0
    for ev in events:
        o, sn = ev.get("obs") or obs, ev.get("site_name") or C.site_name     # (anywhere on Earth: each event's own point)
        if ev.get("leclipse"):                           # one picture: the shadow and the Moon at the contacts
            from pysyzygos import lunareclipse
            path = os.path.join(C.map_dir, preview_stem(ev, "D", sn) + ".svg")
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write(lunareclipse.diagram_svg(lunareclipse.diagram(o, spice, ev)))
            os.replace(path + ".tmp", path)
            ev["D"]["preview"], n = path, n + 1
            continue
        if ev.get("eclipse"):                            # one picture: the Sun at the contacts and the maximum
            from pysyzygos import eclipse
            path = os.path.join(C.map_dir, preview_stem(ev, "D", sn) + ".svg")
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write(eclipse.phases_svg(eclipse.phases(o, spice, ev, sn)))
            os.replace(path + ".tmp", path)
            ev["D"]["preview"], n = path, n + 1
            continue
        for ph in ("D", "R"):
            if not ev[ph]["visible"] or ev.get("graze_only"):    # (a graze elsewhere: the Graze diagram instead)
                continue
            try:
                d = moonpreview.data(spice, o, cat, ev, ph, heights, fov_arcmin=fov,
                                     field_factor=getattr(C, "preview_field_factor", 3.0),
                                     scale=float(getattr(C, "moon_preview_scale", 1.0) or 1.0),
                                     mag_limit=min(float(getattr(C, "preview_mag_limit", 16.0)), 14.0),
                                     site_name=sn)
                path = os.path.join(C.map_dir, preview_stem(ev, ph, sn) + ".svg")
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    f.write(moonpreview.render_svg(d))
                os.replace(path + ".tmp", path)
                ev[ph]["preview"] = path
                n += 1
            except Exception as ex:                      # noqa: BLE001 (the event without its preview)
                print(f" --- no preview for {ev['name']} {ph}: {ex}")
    return n


def write_maps(spice, events, C):
    """The visibility map (moonmap.py: KML of where on Earth the event is seen) of every observable event of a star
    brighter than moon_map_gmax into C.map_dir; the path goes into ev['map_kml']. Returns the number written.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    events: list of event dicts; ev['map_kml'], ev['global_utc'] (and path_type for eclipses) set in place
    C: the loaded config module (pysyzygos.config: map_dir, site_name, LAT, LON, moon_* keys, ...)
    Returns: int
    """
    from pysyzygos import corridor, moonmap, report
    gmax = float(getattr(C, "moon_map_gmax", 6.0))
    grid = float(getattr(C, "moon_map_grid_deg", moonmap.GRID_DEG))
    site0 = dict(name=C.site_name, lat=C.LAT, lon=C.LON)
    n = 0
    for ev in events:
        b = ev.get("body")
        sn = ev.get("site_name") or C.site_name                    # (anywhere on Earth: each event's own point)
        site = site0
        if ev.get("earth"):
            site = dict(name=sn, lat=ev["earth"]["lat"], lon=ev["earth"]["lon"])
        if ev.get("leclipse"):                           # where the Moon is up during the eclipse
            from pysyzygos import lunareclipse
            path = os.path.join(C.map_dir, f"{report.map_stem(TARGET, ev['D']['utc'], sn)}_map_lunar_eclipse.kml")
            try:
                text = lunareclipse.kml(spice, ev, site)
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    f.write(text)
                os.replace(path + ".tmp", path)
                ev["map_kml"], n = path, n + 1
                ev["global_utc"] = (ev["leclipse"]["times"]["p1"][:19], ev["leclipse"]["times"]["p4"][:19])
            except Exception as ex:                      # noqa: BLE001 (the eclipse without its map)
                print(f" --- no map of the lunar eclipse: {ex}")
            continue
        if ev.get("eclipse"):
            from pysyzygos import eclipse
            path = os.path.join(C.map_dir, f"{report.map_stem(TARGET, ev['D']['utc'], sn)}_map_Sun.kml")
            try:
                ev["global_utc"], ev["path_type"] = eclipse.make_map(spice, ev["et_ca"], b["r_km"], path, site, grid)
                ev["map_kml"], n = path, n + 1
            except Exception as ex:                      # noqa: BLE001 (the eclipse without its map)
                print(f" --- no map of the eclipse: {ex}")
            continue
        if ev["g"] > gmax or not (ev["D"]["visible"] or ev["R"]["visible"]) or (b and b["target"].startswith("M:")):
            continue                                     # (a planet's moons: nearly the planet's map, on request)
        try:
            F = moonmap.fields(spice, corridor._unit(ev["ra"], ev["dec"]), ev["et_ca"], LIMB_RADIUS_KM, grid_deg=grid,
                               body=(b["spice"], b["r_km"]) if b else None)
            if F is None:
                continue
            g0, g1 = F["global"]
            title = (f"Lunar occultation of {ev['name']} (G {ev['g']:.1f})"
                     + (f", anywhere {spice.et2utc(g0, 'ISOC', 0)[:16]} - {spice.et2utc(g1, 'ISOC', 0)[11:16]} UT"
                        if g0 and g1 else ""))
            star = file_tag(ev)
            path = os.path.join(C.map_dir, f"{report.map_stem(TARGET, ev['D']['utc'], sn)}_map_{star}.kml")
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write(moonmap.kml(F, title, spice=spice, site=site))
            os.replace(path + ".tmp", path)
            ev["map_kml"], ev["global_utc"] = path, (spice.et2utc(g0, "ISOC", 0) if g0 else "",
                                                     spice.et2utc(g1, "ISOC", 0) if g1 else "")
            n += 1
        except Exception as ex:                          # noqa: BLE001 (the event without its map)
            print(f" --- no visibility map for {ev['name']}: {ex}")
    return n


def _find_event(con, star_name, d_utc, lst=LIST, site=None):
    """(event id, record, run summary) of an event of the current Moon list by its star's name and D time (the
    newest such row: the one the report shows); site: only the rows of that site (the same event can be in the
    list for several sites).

    con: sqlite3 connection of the results database (db.connect: rows by name)
    star_name: str, the record's star_name (Gaia id text, 'HIP n', or a body's name)
    d_utc: str, ISO UTC of D (graze-only events: best_utc); compared to the second
    lst: str, results list name (LIST 'moon' or LIST_EARTH 'moon_earth')
    site: str or None, only the rows of this site name (the same event can be listed for several sites)
    Returns: (event id int, record dict, run summary dict); raises LookupError
    """
    import json as _json
    from pysyzygos import db
    series = db.current_series(con, lst)
    for row in con.execute("SELECT e.id, e.record, r.summary FROM events e LEFT JOIN runs r ON r.id = e.run_id "
                           "WHERE e.series=? AND e.target_id=? ORDER BY e.id DESC", (series, TARGET)).fetchall():
        rec = _json.loads(row["record"])
        if site and str(rec.get("site_name") or "") != site:
            continue
        if str(rec.get("star_name")) == star_name and (str(rec.get("d_utc") or rec.get("best_utc", "")))[:19] == d_utc[:19]:
            return row["id"], rec, _json.loads(row["summary"] or "{}")
    raise LookupError(f"event {star_name} {d_utc}{' at ' + site if site else ''} not in the current Moon list")


def _star_dir(rec):
    """The star's corrected J2000 direction of a record (star_dir), else from star_ra/star_dec (older
    records: without the corrections).

    rec: dict, a Moon record (star_dir: list of 3 or its JSON text)
    Returns: (3,) float, J2000 unit vector
    """
    from pysyzygos import corridor
    sd = rec.get("star_dir")
    if isinstance(sd, str):
        import json as _json
        try:
            sd = _json.loads(sd)
        except ValueError:
            sd = None
    if sd:
        return np.asarray(sd, float)
    return corridor._unit(float(rec["star_ra"]), float(rec["star_dec"]))   # (older records: without the corrections)


def graze_event(spice, C, star_name, d_utc, db_path, lst=LIST, csv_path=CSV, site=None):
    """The graze of one event of the current Moon list near the run's site, on request (the report's 'Graze…'):
    graze.analyse on the LOLA profile, the diagram (SVG) and the lines (KML) into C.map_dir, the record gets
    graze_svg, graze_kml, graze_dist_km, graze_side, graze_band. Returns (svg path, kml stem).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    C: the loaded config module (pysyzygos.config: map_dir, site_name, LAT, LON, moon_* keys, ...)
    star_name: str, the record's star_name (Gaia id text, 'HIP n', or a body's name)
    d_utc: str, ISO UTC of D (graze-only events: best_utc); compared to the second
    db_path: str, the results database
    lst: str, results list name (LIST 'moon' or LIST_EARTH 'moon_earth')
    csv_path: str, the list's CSV export, rewritten after the change
    site: str or None, only the rows of this site name (the same event can be listed for several sites)
    Returns: (svg path str, kml stem str); raises LookupError
    """
    from pysyzygos import db, graze, limb, report
    if not limb.installed("."):
        raise LookupError("no lunar limb profile installed (System tab, or pysyzygos limb add)")
    limb.load_kernels(spice, ".")
    con = db.connect(db_path)
    try:
        eid, rec, sm = _find_event(con, star_name, d_utc, lst, site)
        site = sm.get("site") or {}
        if "lat" not in site:
            raise LookupError("the run's site is unknown")
        s = _star_dir(rec)
        et_ref = spice.str2et((rec.get("d_utc") or rec["best_utc"]).replace("T", " ") + " UTC")
        h_km = float(site.get("ele_wgs84", site.get("ele", 0.0)) or 0.0) / 1000.0
        A = graze.analyse(spice, s, et_ref, dict(lat=site["lat"], lon=site["lon"], h_km=h_km), limb.heights("."))
        if A is None:
            raise LookupError("no limit line within a few degrees of the site")
        n = A["nearest"]
        side = {"N": "northern", "S": "southern"}[n["side"]]
        title = f"Graze of {star_name}, {(rec.get('d_utc') or rec['best_utc'])[:10]}, {side} limit"
        sub = (f"G {float(rec['mag']):.2f} · {site.get('name', '')} {n['dist_km']:+.2f} km from the line at "
               f"{abs(n['lat']):.4f}°{'N' if n['lat'] >= 0 else 'S'} {abs(n['lon']):.4f}°{'E' if n['lon'] >= 0 else 'W'}"
               f", {spice.et2utc(n['et'], 'ISOC', 0)[11:19]} UT · site height {h_km * 1000:.0f} m · "
               f"limb {'dark' if rec.get('d_limb') == 'D' else 'bright'}")
        star = rec.get("star") or f"HIP{rec.get('star_hip')}"
        stem = (f"{report.map_stem(TARGET, rec.get('d_utc') or rec['best_utc'], rec.get('site_name') or site.get('name', ''))}"
                f"_graze_{star}")
        os.makedirs(C.map_dir, exist_ok=True)
        svg_path, kml_path = os.path.join(C.map_dir, stem + ".svg"), os.path.join(C.map_dir, stem + ".kml")
        text = graze.svg(A, title, sub, lambda t: spice.et2utc(float(t), "ISOC", 1), site.get("name", ""))
        if text is None:
            raise LookupError("the star passes above every mountain near the site")
        for path, body in ((svg_path, text), (kml_path, graze.kml(A, title, dict(name=site.get("name", ""),
                                                                                  lat=site["lat"], lon=site["lon"])))):
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write(body)
            os.replace(path + ".tmp", path)
        rec.update(graze_svg=svg_path, graze_kml=kml_path, graze_dist_km=round(n["dist_km"], 3), graze_side=n["side"],
                   graze_band=list(A["band"]) if A["band"] else None)
        con.execute("UPDATE events SET record=? WHERE id=?", (db._json(rec), eid))
        con.commit()
        db.export(con, csv_path, lst=lst)
        return svg_path, stem
    finally:
        con.close()


def site_equipment(name):
    """(aperture_cm, focal_mm) of the sites.py site of that name, or (None, None).

    name: str, site name in sites.py
    Returns: (aperture_cm float or None, focal_mm float or None); focal_mm defaults to f/10
    """
    try:
        from pysyzygos.sitesfile import load_sites
        s = load_sites()[0].get(name) or {}
    except Exception:                                    # noqa: BLE001 (no sites.py, a broken one)
        return None, None
    ap = s.get("aperture_cm")
    fm = s.get("focal_mm") or (100.0 * float(ap) if ap else None)
    return (float(ap) if ap else None), (float(fm) if fm else None)


def beads_event(spice, C, star_name, d_utc, db_path, lst=LIST, csv_path=CSV, site=None):
    """Baily's beads of one solar eclipse of the current Moon list at its run's site, on request (the report's 'Beads…'):
    beads.analyse on the LOLA profile, frames around the real C2 and C3 and (total eclipses) the exposure table for the
    site's telescope; the record gets beads_svg, c2_real_utc, c3_real_utc. Returns the SVG's path.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    C: the loaded config module (pysyzygos.config: map_dir, site_name, LAT, LON, moon_* keys, ...)
    star_name: str, the record's star_name (Gaia id text, 'HIP n', or a body's name)
    d_utc: str, ISO UTC of D (graze-only events: best_utc); compared to the second
    db_path: str, the results database
    lst: str, results list name (LIST 'moon' or LIST_EARTH 'moon_earth')
    csv_path: str, the list's CSV export, rewritten after the change
    site: str or None, only the rows of this site name (the same event can be listed for several sites)
    Returns: str, the SVG's path; raises LookupError
    """
    from pysyzygos import beads, db, eclipse, limb, report
    if not limb.installed("."):
        raise LookupError("no lunar limb profile installed (System tab, or pysyzygos limb add)")
    limb.load_kernels(spice, ".")
    con = db.connect(db_path)
    try:
        eid, rec, sm = _find_event(con, star_name, d_utc, lst, site)
        if str(rec.get("body") or "") != "S:Sun":
            raise LookupError("not a solar eclipse")
        kind = str(rec.get("body_event") or "")
        if kind not in ("total", "annular") or not rec.get("c2_utc") or not rec.get("c3_utc"):
            raise LookupError("a partial eclipse at this site: no C2 and C3, no beads")
        site = sm.get("site") or {}
        if "lat" not in site:
            raise LookupError("the run's site is unknown")
        r_arc = (sm.get("limits") or {}).get("sun_radius_arcsec")
        if r_arc:
            eclipse.SUN_RADIUS_ARCSEC = float(r_arc)    # (beads.geometry takes the module's setting)
        obs = SiteObserver(spice, site["lat"], site["lon"], float(site.get("ele_wgs84", site.get("ele", 0.0)) or 0.0),
                           name=site.get("name", ""))
        et = lambda u: spice.str2et(str(u).replace("T", " ") + " UTC")
        ev_body = {k: (et(rec[k + "_utc"]), rec[k + "_utc"]) for k in ("c2", "c3")}
        et_ca = et(rec.get("max_utc") or rec["c2_utc"])
        A = beads.analyse(spice, obs, ev_body, et_ca, limb.heights("."), kind)
        utc = lambda t: spice.et2utc(float(t), "ISOC", 2)
        eq = dict(sun_alt=float(rec.get("eclipse_max_alt") or 60.0))
        ap, fm = site_equipment(rec.get("site_name") or site.get("name", ""))
        if ap and fm:                                    # the site's telescope: a column of its own
            eq["site"] = (f"{ap:g} cm f/{fm / (10.0 * ap):.1f}", fm / (10.0 * ap))
        title = f"Baily's beads, {'total' if kind == 'total' else 'annular'} solar eclipse {rec['c2_utc'][:10]}"
        sub = (f"{site.get('name', '')} · real lunar limb (LOLA) · C2 {utc(A['c2']['real'] or A['c2']['smooth'])[11:22]}, "
               f"C3 {utc(A['c3']['real'] or A['c3']['smooth'])[11:22]} UT")
        stem = report.map_stem(TARGET, rec["d_utc"], rec.get("site_name") or site.get("name", "")) + "_beads_Sun"
        os.makedirs(C.map_dir, exist_ok=True)
        path = os.path.join(C.map_dir, stem + ".svg")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(beads.svg(A, title, sub, utc, eq=eq))
        os.replace(path + ".tmp", path)
        real = lambda k: utc(A[k]["real"]) if A[k]["real"] else ""
        rec.update(beads_svg=path, c2_real_utc=real("c2"), c3_real_utc=real("c3"))
        con.execute("UPDATE events SET record=? WHERE id=?", (db._json(rec), eid))
        con.commit()
        db.export(con, csv_path, lst=lst)
        return path
    finally:
        con.close()


def map_event(spice, C, star_name, d_utc, db_path, lst=LIST, csv_path=CSV, site=None):
    """The visibility map of one event of the current Moon list, on request (the report's 'Map…' button via the
    GUI): the event by its star's name and D time; the map from its record (star direction, time), the run's site
    as the pin; the record gets map_kml and the global times, the list is exported again. Returns the map's stem
    (the report's map key) or raises LookupError.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    C: the loaded config module (pysyzygos.config: map_dir, site_name, LAT, LON, moon_* keys, ...)
    star_name: str, the record's star_name (Gaia id text, 'HIP n', or a body's name)
    d_utc: str, ISO UTC of D (graze-only events: best_utc); compared to the second
    db_path: str, the results database
    lst: str, results list name (LIST 'moon' or LIST_EARTH 'moon_earth')
    csv_path: str, the list's CSV export, rewritten after the change
    site: str or None, only the rows of this site name (the same event can be listed for several sites)
    Returns: str, the map's stem; raises LookupError
    """
    from pysyzygos import corridor, db, moonmap, report
    con = db.connect(db_path)
    try:
        eid, rec, sm = _find_event(con, star_name, d_utc, lst, site)
        site = sm.get("site") or {}
        et_ref = spice.str2et((rec.get("d_utc") or rec["best_utc"]).replace("T", " ") + " UTC")
        body, target = None, str(rec.get("body") or "").strip()
        if target == "S:Sun":                            # a solar eclipse: its own map
            from pysyzygos import eclipse
            stem = report.map_stem(TARGET, rec["d_utc"], rec.get("site_name") or site.get("name", "")) + "_map_Sun"
            path = os.path.join(C.map_dir, stem + ".kml")
            when, kind = eclipse.make_map(
                spice, spice.str2et(rec["max_utc"].replace("T", " ") + " UTC"),
                eclipse.sun_radius_km((sm.get("limits") or {}).get("sun_radius_arcsec") or eclipse.SUN_RADIUS_ARCSEC), path,
                dict(name=site.get("name", ""), lat=site["lat"], lon=site["lon"]) if "lat" in site else None,
                float(getattr(C, "moon_map_grid_deg", moonmap.GRID_DEG)))
            rec.update(map_kml=path, global_start_utc=when[0], global_end_utc=when[1], path_type=kind)
            con.execute("UPDATE events SET record=? WHERE id=?", (db._json(rec), eid))
            con.commit()
            db.export(con, csv_path, lst=lst)
            return stem
        if target:                                       # a planet or moon: its ephemeris and radius
            from pysyzygos import moonbodies
            try:
                body = (moonbodies.spice_name(spice, target, et_ref, C.cache_path, "."),
                        moonbodies.radius_km(spice, target))
            except Exception as ex:                      # noqa: BLE001 (JPL Horizons not reached)
                raise LookupError(f"no ephemeris for {star_name} ({ex})") from ex
        F = moonmap.fields(spice, None if body else _star_dir(rec), et_ref, LIMB_RADIUS_KM, body=body, grid_deg=float(getattr(C, "moon_map_grid_deg", moonmap.GRID_DEG)))
        if F is None:
            raise LookupError("the Moon's shadow does not reach the Earth near that time")
        g0, g1 = F["global"]
        title = (f"Lunar occultation of {star_name} (G {float(rec['mag']):.1f})"
                 + (f", anywhere {spice.et2utc(g0, 'ISOC', 0)[:16]} - {spice.et2utc(g1, 'ISOC', 0)[11:16]} UT"
                    if g0 and g1 else ""))
        star = star_name if body else rec.get("star") or f"HIP{rec.get('star_hip')}"
        stem = (f"{report.map_stem(TARGET, rec.get('d_utc') or rec['best_utc'], rec.get('site_name') or site.get('name', ''))}"
                f"_map_{star}")
        os.makedirs(C.map_dir, exist_ok=True)
        path = os.path.join(C.map_dir, stem + ".kml")
        pin = dict(name=site.get("name", ""), lat=site["lat"], lon=site["lon"]) if "lat" in site else None
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(moonmap.kml(F, title, spice=spice, site=pin))
        os.replace(path + ".tmp", path)
        rec.update(map_kml=path, global_start_utc=spice.et2utc(g0, "ISOC", 0) if g0 else "",
                   global_end_utc=spice.et2utc(g1, "ISOC", 0) if g1 else "")
        con.execute("UPDATE events SET record=? WHERE id=?", (db._json(rec), eid))
        con.commit()
        db.export(con, csv_path, lst=lst)
        return stem
    finally:
        con.close()


from pysyzygos.constants import MOON_KEEP_TOL_S as KEEP_TOL_S   # (constants.py)
KEEP_CARRY = ("map_kml", "global_start_utc", "global_end_utc", "graze_svg", "graze_kml", "graze_dist_km",
              "graze_side", "graze_band", "beads_svg", "c2_real_utc", "c3_real_utc")     # files made on request: a re-found kept event keeps them


def _is_kept(rec):
    """True if the record is starred (kept); also the CSV's text 'True'.

    rec: dict, a Moon record
    Returns: bool
    """
    return str(rec.get("kept")).lower() == "true"


def kept_events(con, lst=LIST):
    """[(event id, run id, record)] of the kept (starred) events of the list's current series.

    con: sqlite3 connection of the results database (db.connect: rows by name)
    lst: str, results list name (LIST 'moon' or LIST_EARTH 'moon_earth')
    Returns: list of (event id int, run id int, record dict)
    """
    import json as _json
    from pysyzygos import db
    series = db.current_series(con, lst)
    out = []
    for row in con.execute("SELECT id, run_id, record FROM events WHERE series=? AND target_id=? ORDER BY id",
                           (series, TARGET)).fetchall():
        rec = _json.loads(row["record"])
        if _is_kept(rec):
            out.append((row["id"], row["run_id"], rec))
    return out


def same_event(a, b, tol_s=KEEP_TOL_S):
    """The same lunar event: same star (or planet: those have no Gaia number, only the name), same site, best times
    within tol_s.

    a, b: dict, Moon records (star, star_name, site_name, best_et)
    tol_s: float, s
    Returns: bool
    """
    try:
        dt = abs(float(a.get("best_et") or 0) - float(b.get("best_et") or 0))
    except (TypeError, ValueError):
        return False
    return (str(a.get("star")) == str(b.get("star")) and
            (bool(a.get("star")) or str(a.get("star_name")) == str(b.get("star_name"))) and str(a.get("site_name") or "") == str(b.get("site_name") or "")
            and dt <= tol_s)


def set_kept(db_path, star_name, ref_utc, on=True, lst=LIST, csv_path=CSV, site=None):
    """Star (on) or unstar an event of the current Moon list (the report's ☆): kept events stay in the list when a
    run starts a fresh one, until they are unstarred. Returns the record.

    db_path: str, the results database
    star_name: str, the record's star_name
    ref_utc: str, ISO UTC of D (graze-only events: best_utc)
    on: bool, star (True) or unstar
    lst: str, results list name (LIST 'moon' or LIST_EARTH 'moon_earth')
    csv_path: str, the list's CSV export, rewritten after the change
    site: str or None, only the rows of this site name (the same event can be listed for several sites)
    Returns: dict, the record; raises LookupError
    """
    from pysyzygos import db
    con = db.connect(db_path)
    try:
        eid, rec, _ = _find_event(con, star_name, ref_utc, lst, site)
        rec["kept"] = bool(on)
        con.execute("UPDATE events SET record=? WHERE id=?", (db._json(rec), eid))
        if not on:                                       # older copies of it in the list too (added runs)
            for oid, _rid, k in kept_events(con, lst):
                if same_event(k, rec):
                    k["kept"] = False
                    con.execute("UPDATE events SET record=? WHERE id=?", (db._json(k), oid))
        con.commit()
        db.export(con, csv_path, lst=lst)
        return rec
    finally:
        con.close()


def _copy_event(con, eid, run_id, series):
    """A copy of event eid (record, contacts) in another series, under its own run (site and summary kept).

    con: sqlite3 connection of the results database (db.connect: rows by name)
    eid: int, the event's id
    run_id: int, the run the copy belongs to (the original's: site and summary kept)
    series: int, the target series
    Returns: None (not committed)
    """
    row = con.execute("SELECT kind, target_id, best_utc, best_et, star, record FROM events WHERE id=?", (eid,)).fetchone()
    cur = con.execute("INSERT INTO events (run_id, series, kind, target_id, best_utc, best_et, star, record) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (run_id, series, *tuple(row)))
    for c in con.execute("SELECT label, utc, et, data FROM contacts WHERE event_id=?", (eid,)).fetchall():
        con.execute("INSERT INTO contacts VALUES (?, ?, ?, ?, ?)", (cur.lastrowid, *tuple(c)))


def save(events, sm, release, db_path, new_series=False, lst=LIST, csv_path=CSV):
    """The events into the results database (list lst) and its export csv_path (+ .runs.jsonl). Kept (starred)
    events stay: a new event that is a kept one again takes over the star and its on-request files (the old row
    loses the star: the report shows the newer one); in a fresh list the kept ones not found again are copied over.

    events: list of event dicts
    sm: dict, the run summary (summary(); its site name goes into the records)
    release: str, the star catalog's release
    db_path: str, the results database
    new_series: bool, start a fresh list
    lst: str, results list name
    csv_path: str, the list's CSV export
    Returns: None
    """
    from pysyzygos import db
    con = db.connect(db_path)
    kept = kept_events(con, lst)
    old_series = db.current_series(con, lst)
    run_id, series = db.start_run(con, "moon", new_series=new_series, lst=lst)
    found = set()
    for ev in events:
        rec = record(ev, sm["site"]["name"], release)
        for i, (eid, _rid, k) in enumerate(kept):
            if i not in found and same_event(rec, k):
                found.add(i)
                rec["kept"] = True
                for f in KEEP_CARRY:
                    if k.get(f) not in (None, "") and rec.get(f) in (None, ""):
                        rec[f] = k[f]
                break
        db.add_event(con, run_id, rec, kind="moon", commit=False,
                     contacts=[(p, ev[p]["utc"], ev[p]["et"], {k: v for k, v in ev[p].items() if k not in ("et",)})
                               for p in ("D", "R")] +
                              [(k.upper(), ev["body"][k][1], ev["body"][k][0], {})
                               for k in ("c1", "c2", "c3", "c4") if ev.get("body") and ev["body"][k][0] is not None])
    for i, (eid, rid, k) in enumerate(kept):
        if series != old_series:
            if i not in found:
                _copy_event(con, eid, rid, series)
        elif i in found:
            k["kept"] = False
            con.execute("UPDATE events SET record=? WHERE id=?", (db._json(k), eid))
    con.commit()
    db.finish_run(con, run_id, sm)
    db.export(con, csv_path, lst=lst)
    con.close()


def limits_from_config(C):
    """The Moon limits: DEFAULTS overridden by the config's moon_* keys; None filled from the site's
    limits (MIN_STAR_ALT_SITE, MAX_SUN_ALT).

    C: the loaded config module (pysyzygos.config: map_dir, site_name, LAT, LON, moon_* keys, ...)
    Returns: dict (DEFAULTS' keys)
    """
    lim = {k: getattr(C, k, v) for k, v in DEFAULTS.items()}
    if lim["moon_min_alt"] is None:
        lim["moon_min_alt"] = getattr(C, "MIN_STAR_ALT_SITE", C.MIN_STAR_ALT)
    if lim["moon_max_sun_alt"] is None:
        lim["moon_max_sun_alt"] = C.MAX_SUN_ALT
    return lim


def main(argv=None):
    """pysyzygos moon: the command line (see the module docstring and --help).

    argv: list of str or None (sys.argv[1:])
    Returns: int exit code (0 ok, 1 failed request, 2 refused)
    """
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
    ap.add_argument("--map-gmax", type=float,
                    help="visibility maps for events of stars brighter than this (config moon_map_gmax; ~5 s each)")
    ap.add_argument("--map-event", nargs=2, metavar=("STAR_NAME", "D_UTC"),
                    help="only make the visibility map of this event of the current Moon list (the report's Map… "
                         "button)")
    ap.add_argument("--graze-event", nargs=2, metavar=("STAR_NAME", "D_UTC"),
                    help="only make the graze diagram and lines of this event near the run's site (report: Graze…)")
    ap.add_argument("--beads-event", nargs=2, metavar=("NAME", "D_UTC"),
                    help="only simulate the Baily's beads of this solar eclipse (name 'Sun') at the run's site, with "
                         "exposure suggestions for the site's telescope (report: Beads…)")
    ap.add_argument("--grazes", action="store_true",
                    help="also grazes within the site's reach (reach_km): the limit line passing near, the star not "
                         "covered at the site (their rows: the line's distance and direction, the nearest point)")
    ap.add_argument("--planets", action="store_true",
                    help="also occultations of the planets and their larger moons (moonbodies.py: the four contacts of "
                         "their disks, smooth limb); planets at least as bright as moon_daylight_mag also by day")
    ap.add_argument("--eclipses", action="store_true",
                    help="also solar eclipses (eclipse.py: contacts, maximum, coverage; map with the central path)")
    ap.add_argument("--lunar-eclipses", action="store_true",
                    help="also lunar eclipses (lunareclipse.py: P1-P4, U1-U4, magnitudes; picture of the shadow, map)")
    ap.add_argument("--no-penumbral", action="store_true", help="with --lunar-eclipses: not the penumbral-only ones")
    ap.add_argument("--no-stars", action="store_true", help="with --planets or --eclipses: no stars")
    ap.add_argument("--earth", action="store_true",
                    help="anywhere on Earth: every event seen somewhere, each at its own best point (no altitude or Sun "
                         f"limits; its own list {CSV_EARTH})")
    ap.add_argument("--graze-reach", type=float, metavar="KM", help="with --grazes: this reach instead of the site's")
    ap.add_argument("--no-profile", action="store_true",
                    help="the smooth limb (sphere + mean limb height) even when the LOLA profile is installed")
    ap.add_argument("--keep", nargs=2, metavar=("STAR_NAME", "UTC"),
                    help="star this event of the current Moon list: it stays when a run starts a fresh list")
    ap.add_argument("--unkeep", nargs=2, metavar=("STAR_NAME", "UTC"), help="unstar it again")
    ap.add_argument("--event-site", metavar="SITE_NAME",
                    help="with --map-event, --graze-event, --beads-event, --keep, --unkeep: the row of this site (a list can hold "
                         "the same event for several sites)")
    a = ap.parse_args(argv)
    if a.no_stars and not (a.planets or a.eclipses or a.lunar_eclipses):
        ap.error("--no-stars needs --planets, --eclipses or --lunar-eclipses (nothing to search otherwise)")
    stars = not a.no_stars
    if a.keep or a.unkeep:                               # no SPICE needed
        from pysyzygos import config as C
        star, utc = a.keep or a.unkeep
        try:
            set_kept(getattr(C, "results_db", "pysyzygos.db"), star, utc, on=bool(a.keep), site=a.event_site)
        except LookupError as ex:
            print(f"not found: {ex}")
            return 1
        print(("kept: " if a.keep else "no longer kept: ") + f"{star} {utc}")
        return 0
    t0 = time.time()
    import warnings
    import erfa
    warnings.filterwarnings("ignore", category=erfa.ErfaWarning)       # pmsafe's "distance overridden" (no parallax)
    if a.site:
        os.environ["PYSYZYGOS_SITE"] = a.site
    from pysyzygos import config as C
    from pysyzygos import mars
    mars.refuse(getattr(C, "site", {}), "The Moon search")
    import spiceypy as spice
    from pysyzygos import screen
    from pysyzygos.starcat import StarCatalog
    screen.load_kernels(spice, ".")
    if a.map_event:                                      # one map on request, then done
        try:
            stem = map_event(spice, C, a.map_event[0], a.map_event[1], getattr(C, "results_db", "pysyzygos.db"),
                             site=a.event_site)
        except LookupError as ex:
            print(f"no map: {ex}")
            return 1
        print(f"MAPKEY={stem}")
        return 0
    if a.graze_event:                                    # one graze analysis on request, then done
        try:
            svg_path, stem = graze_event(spice, C, a.graze_event[0], a.graze_event[1],
                                         getattr(C, "results_db", "pysyzygos.db"), site=a.event_site)
        except LookupError as ex:
            print(f"no graze: {ex}")
            return 1
        print(f"GRAZESVG={svg_path}")
        print(f"MAPKEY={stem}")
        return 0
    if a.beads_event:                                    # Baily's beads on request, then done
        try:
            svg_path = beads_event(spice, C, a.beads_event[0], a.beads_event[1],
                                   getattr(C, "results_db", "pysyzygos.db"), site=a.event_site)
        except LookupError as ex:
            print(f"no beads: {ex}")
            return 1
        print(f"BEADSSVG={svg_path}")
        return 0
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
    from pysyzygos import kernels
    ok, why = kernels.long_range_check(spice, ".", et0 - 86400.0, et1 + 86400.0)
    if not ok:
        print(f"Moon search: no Earth orientation for all of it: {why}")
        return 2
    obs = SiteObserver(spice, C.LAT, C.LON, C.ELE, name=C.site_name)
    cat = StarCatalog(C.gaia_local_dir) if stars else None
    from pysyzygos import hipparcos
    warnings_ = []
    if why:                                              # a window far ahead: the clock times rest on a forecast
        print("WARNING: " + why)
        warnings_.append(why)
    if stars and not hipparcos.installed("."):                     # small (8 MB, seconds): fetched at the first Moon search
        try:
            hipparcos.build(".")
        except Exception as e:                           # noqa: BLE001 (offline, VizieR down): Gaia only, said so
            w = (f"Hipparcos stars not available ({e}): the brightest stars (Aldebaran, Spica, Antares, Regulus, "
                 f"...) are missing (System tab, or pysyzygos hipparcos add)")
            print("WARNING: " + w)
            warnings_.append(w)
    from pysyzygos import limb
    heights = None
    if (stars or a.planets) and not a.no_profile and limb.installed("."):   # the LOLA limb profile (System tab, pysyzygos limb add)
        limb.load_kernels(spice, ".")
        heights = limb.heights(".")
    elif stars and not a.no_profile:
        w = ("no lunar limb profile installed (System tab, or pysyzygos limb add): the limb is a smooth sphere, "
             "times uncertain by ~2 s")
        print("WARNING: " + w)
        warnings_.append(w)
    print(f"limb: {heights.name + ' profile' if heights else 'smooth sphere of %.2f km' % LIMB_RADIUS_KM}")
    print(f"PySyzygos {__version__} moon: site {C.site_name}, {start} + {a.days:g} d, dark limb G <= "
          f"{lim['moon_gmax']:g}, bright limb G <= {lim['moon_bright_gmax']:g}, Moon alt >= {lim['moon_min_alt']:g}, "
          f"Sun alt <= {lim['moon_max_sun_alt']:g}, " + (f"catalog {C.gaia_local_dir}" if stars else "no stars"))
    n_stars = []
    a.grazes = a.grazes and not a.earth                  # (grazes within the site's reach: a site's)
    reach = (a.graze_reach if a.graze_reach else float(getattr(C, "max_shadow_dist", 0.0) or 0.0)) if a.grazes and stars else None
    if a.grazes and stars:
        print(f"grazes within the site's reach: {reach:g} km")
    if a.earth:                                          # anywhere on Earth (moonearth.py): each event at its own point
        from pysyzygos import eclipse, moonearth
        r_sun = eclipse.sun_radius_km(lim["sun_radius_arcsec"])
        events = moonearth.stars(spice, cat, et0, et1, lim, heights, n_stars=n_stars) if stars else []
        if a.planets:
            events += moonearth.planets(spice, et0, et1, lim, C.cache_path, ".", heights, warnings=warnings_)
        if a.eclipses:
            events += moonearth.solar_eclipses(spice, et0, et1, r_sun)
        if a.lunar_eclipses:
            events += moonearth.lunar_eclipses(spice, et0, et1, r_sun, penumbral=not a.no_penumbral)
        events.sort(key=lambda e: e["D"]["et"])
    else:
        events = search(spice, cat, obs, et0, et1, lim, keep_all=a.all, n_stars=n_stars, heights=heights,
                        graze_reach_km=reach if reach else None) if stars else []
    if a.planets and not a.earth:
        from pysyzygos import moonbodies
        t_b = time.time()
        found = moonbodies.search(spice, obs, et0, et1, lim, C.cache_path, ".", keep_all=a.all, warnings=warnings_,
                                  heights=heights)
        print(f"planets and their moons: {len(found)} occultations ({time.time() - t_b:.1f} s)")
        events = sorted(events + found, key=lambda e: e["D"]["et"])
    if a.eclipses and not a.earth:
        from pysyzygos import eclipse
        found = eclipse.search(spice, obs, et0, et1, eclipse.sun_radius_km(lim["sun_radius_arcsec"]), keep_all=a.all)
        if found:
            print(eclipse.SAFETY)
        events = sorted(events + found, key=lambda e: e["D"]["et"])
    if a.lunar_eclipses and not a.earth:
        from pysyzygos import eclipse, lunareclipse
        found = lunareclipse.search(spice, obs, et0, et1, eclipse.sun_radius_km(lim["sun_radius_arcsec"]),
                                    keep_all=a.all, penumbral=not a.no_penumbral)
        events = sorted(events + found, key=lambda e: e["D"]["et"])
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
    if not a.no_save and getattr(C, "moon_maps", True):        # world visibility maps of the bright stars' events
        if a.map_gmax is not None:
            C.moon_map_gmax = a.map_gmax
        t_m, n_m = time.time(), write_maps(spice, events, C)
        if n_m:
            print(f"visibility maps: {n_m} written to {C.map_dir}/ ({time.time() - t_m:.1f} s)")
    if cat is None and events and not a.no_save and getattr(C, "moon_previews", True):
        try:                                             # planets only: the field stars of the previews, if there
            cat = StarCatalog(C.gaia_local_dir)
        except Exception:                                # noqa: BLE001 (no catalog: previews without stars)
            cat = None
    if not a.no_save and getattr(C, "moon_previews", True):   # D and R previews of the observable contacts
        t_p, n_p = time.time(), write_previews(spice, obs, cat, events, heights, C)
        print(f"previews: {n_p} written to {C.map_dir}/ ({time.time() - t_p:.1f} s)")
    if not a.no_save:
        sm = summary(C, lim, start, a.days, events, n_stars[0] if n_stars else 0, warnings_, t0,
                     profile=heights.name if heights else "")
        sm["planets"], sm["star_search"], sm["eclipses"] = bool(a.planets), stars, bool(a.eclipses)
        sm["lunar_eclipses"] = bool(a.lunar_eclipses)
        lst, csv_p, html_p = (LIST_EARTH, CSV_EARTH, HTML_EARTH) if a.earth else (LIST, CSV, HTML)
        if a.earth:
            sm["scope"] = "earth"
        save(events, sm, cat.release if stars else "", getattr(C, "results_db", "pysyzygos.db"), new_series=a.fresh,
             lst=lst, csv_path=csv_p)
        print(f"saved to the Moon results list ({csv_p}); report: pysyzygos report {csv_p} -o {html_p} --layout moon")
    return 0


if __name__ == "__main__":
    sys.exit(main())
