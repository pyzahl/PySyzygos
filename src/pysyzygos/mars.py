"""Sites on Mars (site key body "mars"): Phobos and Deimos crossing the Sun, seen from a lander or rover.

The Site tab's "Planet" choice marks a site as one on Mars; the Planets & Moons tab's "Transits of the Sun" (`pysyzygos
transits`) then lists the transits of Phobos and Deimos at it instead of Mercury's and Venus'. Curiosity and
Perseverance film these transits; their timings track Phobos' orbit, which slowly spirals inward by tidal decay.

Site: planetocentric latitude and east longitude (deg; as the rovers' positions are published, IAU Mars frame), height
in metres above the IAU reference ellipsoid (3396.19 x 3376.20 km, pck00010). Positions of Mars, Phobos and Deimos:
NAIF's mar099 (mar099s.bsp, 1995-2050, 64 MB, downloaded once; mar099.bsp, 1600-2600, used if present). Orientation:
IAU_MARS (pck00010). Light times from the site (spkcpo, as for Earth sites).

Phobos and Deimos are not round: each is taken as the circle of equal area to its triaxial ellipsoid's outline seen
from the site at greatest transit (edlimb; Phobos' long axis points at Mars, so it shows ~11 x 9 km). Their real,
cratered outlines (shape models) are not modelled: contact times carry ~0.5 s from that (Phobos).

The scan: the line from the site toward the Sun must pass the moon's orbit (an annulus around Mars' equator, sized
from the moon's positions over the window): a vectorized test on a 30-s grid with the Sun's direction and Mars'
rotation from hourly samples; only there the exact separation is followed (10 s) and moonbodies.solve finds the
contacts.

Times: everything about an event is given in Mars time (only the search window starts at an Earth UTC date): the site's
Mars Sol Date (MSD, a running sol count like the Julian Day; changes at local mean midnight), the mission's sol for
landers, local mean solar time (LMST) of each contact, and at greatest transit also local true solar time (LTST, the
Sun's hour angle) and Coordinated Mars Time (MTC, the mean solar time at the prime meridian): NASA's Mars24
definitions (Allison & McEwen 2000). The records keep the UTC instants too (SCET: the moment at Mars on Earth's
clock; seen on Earth one light time later).

Import-safe: SPICE is passed in.
"""
import math
import os

import numpy as np

from pysyzygos.constants import C_KM_S, SUN_RADIUS_KM

from pysyzygos import lunar, moonbodies as B, urls as U
from pysyzygos.observer import Site

BODY, FRAME, NAIF = "MARS", "IAU_MARS", 499
MOONS = {"M:Phobos": dict(name="Phobos", spice="PHOBOS", naif=401, frame="IAU_PHOBOS"),
         "M:Deimos": dict(name="Deimos", spice="DEIMOS", naif=402, frame="IAU_DEIMOS")}
KERNELS = (("mar099.bsp", "1.1 GB"), ("mar099s.bsp", "64 MB"))     # preferred first; the short one is downloaded
GRID_S = 30.0                    # the annulus test's grid
FINE_S = 10.0                    # the separation's grid inside the windows the test passes
from pysyzygos.constants import MARS_PAD_S as PAD_S   # (constants.py)
from pysyzygos.constants import MARS_ANNULUS_PAD_KM as ANNULUS_PAD_KM   # (constants.py)
from pysyzygos.constants import MARS_SUN_MIN_ALT as SUN_MIN_ALT   # (constants.py)
from pysyzygos.constants import MARS_MAX_TRANSIT_S as MAX_S   # (constants.py)
from pysyzygos.constants import MARS_MOON_MAX_RADIUS_KM as MOON_MAX_R_KM   # (constants.py)


def is_mars(site):
    """True for a sites.py entry on Mars (key body "mars"); anything else (other entries, names) is not.

    site: dict (a sites.py entry) or anything else
    Returns: bool
    """
    return isinstance(site, dict) and str(site.get("body", "earth")).lower() == "mars"


# ----------------------------------------------------------------------------------------------- kernels
def kernel(folder="."):
    """The Mars satellite kernel present in folder (mar099.bsp preferred), or None.

    folder: str, the kernel folder (the data folder)
    Returns: str path or None
    """
    for name, _ in KERNELS:
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            return p
    return None


def download(folder=".", log=print):
    """Download mar099s.bsp (64 MB) from NAIF into folder (.part, resumed); returns the path or None.

    folder: str, the kernel folder
    log: callable(str), progress lines
    Returns: str path or None (curl failed; the .part file kept)
    """
    import subprocess
    name, size = KERNELS[1]
    path, part = os.path.join(folder, name), os.path.join(folder, name + ".part")
    if os.path.isfile(path):
        return path
    log(f"   downloading {name} ({size}) from NAIF (Mars, Phobos, Deimos) ...")
    try:
        subprocess.run(["curl", "-f", "-L", "-C", "-", "-o", part, U.URL_NAIF_SATELLITES + name], check=True)
        os.replace(part, path)
        return path
    except (subprocess.CalledProcessError, OSError) as ex:
        log(f"   download failed ({ex}); rerun to resume (the .part file is kept)")
        return None


def load(spice, et0, et1, folder=".", log=print):
    """Load the Mars kernel covering [et0, et1] (downloading mar099s.bsp if none is there). Returns the path or None
    (with the reason logged).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the span needed
    folder: str, the kernel folder
    log: callable(str), progress lines
    Returns: str path or None
    """
    p = kernel(folder) or download(folder, log)
    if not p:
        return None
    cov = spice.spkcov(p, 401)
    a, b = spice.wnfetd(cov, 0)[0], spice.wnfetd(cov, spice.wncard(cov) - 1)[1]
    if et0 < a or et1 > b:
        log(f"Mars: {os.path.basename(p)} covers {spice.et2utc(a, 'ISOC', 0)[:10]} to {spice.et2utc(b, 'ISOC', 0)[:10]} "
            f"only (NAIF's mar099.bsp, 1.1 GB, covers 1600-2600: put it into the data folder)")
        return None
    spice.furnsh(p)
    return p


# ----------------------------------------------------------------------------------------------- the observer
class MarsObserver(Site):
    """An observer on Mars: planetocentric latitude, east longitude (deg) and height above the IAU ellipsoid (m)
    (observer.Site on the body 'mars': its body-fixed position 'itrf' in IAU_MARS, light times from it, pole = Mars'
    north for pictures and position angles)."""
    kind = "mars"

    def __init__(self, spice, lat_deg, lon_deg, h_m, name=""):
        """A site on Mars.

        spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
        lat_deg, lon_deg: float, deg, planetocentric latitude, east longitude
        h_m: float, m, height above the IAU ellipsoid
        name: str, the site's name
        """
        super().__init__(spice, lat_deg, lon_deg, h_m, name=name, body="mars")


# ----------------------------------------------------------------------------------------------- Mars time
# Math: MA.1 (slide MA): Mars Sol Date and local mean solar time (Allison & McEwen 2000; Mars24).
def msd(spice, et):
    """Mars Sol Date at et (TDB seconds; TT = TDB to 2 ms).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    Returns: float, sols
    """
    jd_tt = 2451545.0 + float(spice.unitim(float(et), "TDB", "TT")) / 86400.0
    return (jd_tt - 2405522.0028779) / 1.0274912517


from pysyzygos.constants import MARS_SECOND_S as MARS_S   # (constants.py)


def mtc_h(spice, et):
    """Coordinated Mars Time (hours): the mean solar time at Mars' prime meridian (Airy-0).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    Returns: float, hours 0..24
    """
    return (24.0 * msd(spice, et)) % 24.0


def sol_date(spice, et, lon_east):
    """The site's Mars Sol Date (whole sol, changing at local mean midnight).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    lon_east: float, deg, the site's east longitude
    Returns: int, sols
    """
    return int(math.floor(msd(spice, et) + lon_east / 360.0))


def lmst_h(spice, et, lon_east):
    """Local mean solar time (hours) at the east longitude lon_east (deg).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    lon_east: float, deg, the site's east longitude
    Returns: float, hours 0..24
    """
    return (24.0 * msd(spice, et) + lon_east / 15.0) % 24.0


def sol(spice, et, lon_east, landing_utc):
    """The mission's sol number at et (sol 0 = the landing's local sol), or None without a landing time.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    lon_east: float, deg, the site's east longitude
    landing_utc: str or None, ISO UTC of the landing (site key landing_utc)
    Returns: int or None
    """
    if not landing_utc:
        return None
    local = lambda t: msd(spice, t) + lon_east / 360.0
    return int(math.floor(local(et)) - math.floor(local(spice.str2et(str(landing_utc)))))


# Math: MA.2 (slide MA): local true solar time from the Sun's hour angle.
def ltst_h(obs, et, sun):
    """Local true solar time (hours): 12 h + the Sun's hour angle at the site (sun: J2000 vector site -> Sun).

    obs: MarsObserver (observer.Site on Mars: lon, itrf, up_itrf in IAU_MARS)
    et: float, ET (TDB seconds past J2000)
    sun: (3,) float, km, J2000 vector site -> Sun
    Returns: float, hours 0..24
    """
    b = obs._rot(et).T @ lunar.unit(sun)                         # IAU_MARS
    lon_sun = math.degrees(math.atan2(b[1], b[0]))
    return (12.0 + lunar.wrap180(obs.lon - lon_sun) / 15.0) % 24.0


def hms(h, decimals=0):
    """hh:mm:ss (decimals: of the second) of a time of day in hours.

    h: float, hours
    decimals: int, digits of the second
    Returns: str 'hh:mm:ss[.d]'
    """
    k = 10 ** decimals
    s = int(round(h * 3600.0 * k)) % (86400 * k)
    out = f"{s // (3600 * k):02d}:{s // (60 * k) % 60:02d}:{s // k % 60:02d}"
    return out + (f".{s % k:0{decimals}d}" if decimals else "")


def times(spice, obs, ev, landing_utc=None):
    """The event's Mars times (ev['mars']): the site's sol date, the mission's sol, LMST of each contact (0.1 s), and
    at greatest transit LMST, LTST, MTC and the Mars Sol Date.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: MarsObserver (observer.Site on Mars: lon, itrf, up_itrf in IAU_MARS)
    ev: event dict with body (c1..c4 as (ET, utc) pairs) and et_ca
    landing_utc: str or None, ISO UTC of the landing
    Returns: dict(msd float, sol_date int, sol int or None, lmst, ltst, mtc str, contacts {'c1'..'c4': LMST str})
    """
    b, et = ev["body"], ev["et_ca"]
    lon = obs.lon
    return dict(msd=msd(spice, et), sol_date=sol_date(spice, et, lon), sol=sol(spice, et, lon, landing_utc),
                lmst=hms(lmst_h(spice, et, lon), 1), ltst=hms(ltst_h(obs, et, obs.target("SUN", et)), 1),
                mtc=hms(mtc_h(spice, et), 1),
                contacts={k: hms(lmst_h(spice, b[k][0], lon), 1) for k in ("c1", "c2", "c3", "c4") if b[k][0] is not None})


# ----------------------------------------------------------------------------------------------- sizes
def ellipsoid(spice, target):
    """The moon's triaxial ellipsoid (pck RADII).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    target: str, 'M:Phobos' or 'M:Deimos' (keys of MOONS)
    Returns: (a, b, c) floats, km
    """
    return tuple(float(x) for x in spice.bodvcd(MOONS[target]["naif"], "RADII", 3)[1])


# Math: MA.3 (slide MA): the moon's outline seen from the site, as the circle of equal area.
def outline_km(spice, obs, target, et):
    """(radius of the circle of equal area, semi-major, semi-minor axis) of the moon's ellipsoid outline (km) seen
    from the site at et (the body's orientation at et - light time).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: MarsObserver (observer.Site on Mars: lon, itrf, up_itrf in IAU_MARS)
    target: str, 'M:Phobos' or 'M:Deimos' (keys of MOONS)
    et: float, ET (TDB seconds past J2000)
    Returns: (r_eq, a, b): floats, km
    """
    m = MOONS[target]
    T = obs.target(m["spice"], et)
    lt = float(np.linalg.norm(T)) / C_KM_S
    R = np.asarray(spice.pxform("J2000", m["frame"], float(et) - lt), float)
    a, b, c = ellipsoid(spice, target)
    ell = spice.edlimb(a, b, c, R @ (-T))
    _, smaj, smin = spice.el2cgv(ell)
    p, q = float(np.linalg.norm(smaj)), float(np.linalg.norm(smin))
    return math.sqrt(p * q), p, q


# ----------------------------------------------------------------------------------------------- the scan
def _rot3(a):
    """Rotation of the frame by a (rad) about z (SPICE's rotate(a, 3)) for arrays of angles: (n, 3, 3).

    a: (n,) float, rad
    Returns: (n, 3, 3) float
    """
    c, s = np.cos(a), np.sin(a)
    o, z = np.ones_like(a), np.zeros_like(a)
    return np.stack((np.stack((c, s, z), -1), np.stack((-s, c, z), -1), np.stack((z, z, o), -1)), -2)


def rate_rad_s(spice):
    """Mars' rotation rate (rad/s) from the planet constants (BODY499_PM[1], deg/day).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    Returns: float, rad/s
    """
    return math.radians(float(spice.bodvcd(NAIF, "PM", 3)[1][1])) / 86400.0


def annulus(spice, target, et0, et1, step_s=3600.0):
    """(r_lo, r_hi, z_max) km: the moon's distance from Mars' axis and height above its equator over the window
    (IAU_MARS; padded).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    target: str, 'M:Phobos' or 'M:Deimos' (keys of MOONS)
    et0, et1: float, ET (TDB seconds past J2000), the span sampled
    step_s: float, s, sample step
    Returns: (r_lo, r_hi, z_max): floats, km
    """
    ets = np.arange(et0, et1 + step_s, step_s)
    p = np.array([spice.spkpos(MOONS[target]["spice"], float(t), FRAME, "NONE", BODY)[0] for t in ets], float)
    r = np.hypot(p[:, 0], p[:, 1])
    return float(r.min() - ANNULUS_PAD_KM), float(r.max() + ANNULUS_PAD_KM), float(np.abs(p[:, 2]).max() + ANNULUS_PAD_KM)


# Math: MA.4 (slide MA): the line toward the Sun through the moon's orbit (annulus test).
def windows(spice, obs, et0, et1, rings, block_h=2000):
    """[(t0, t1)]: times when the line from the site toward the Sun passes any annulus of rings [(r_lo, r_hi, z_max)]
    with the Sun above SUN_MIN_ALT (vectorized: the Sun's IAU_MARS direction from hourly samples turned by Mars'
    rotation in between; block_h hours at a time).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: MarsObserver (observer.Site on Mars: lon, itrf, up_itrf in IAU_MARS)
    et0, et1: float, ET (TDB seconds past J2000), the window
    rings: list of (r_lo, r_hi, z_max) floats km (annulus())
    block_h: int, hours per vectorized block (memory)
    Returns: list of (t0, t1) floats, ET (padded by PAD_S, merged)
    """
    w = rate_rad_s(spice)
    t = np.arange(0.0, 3600.0, GRID_S)
    rot = _rot3(w * t)                                             # (m, 3, 3)
    hours = np.arange(et0, et1, 3600.0)
    p0 = obs.itrf
    hit = []
    for b0 in range(0, len(hours), block_h):
        hs = hours[b0:b0 + block_h]
        R0 = np.array([spice.pxform("J2000", FRAME, float(h)) for h in hs], float)                  # (n, 3, 3)
        S = lunar.unit(np.array([spice.spkpos("SUN", float(h), "J2000", "CN", BODY)[0]
                                 for h in np.append(hs, hs[-1] + 3600.0)], float))
        s = lunar.unit(S[:-1, None, :] + (S[1:] - S[:-1])[:, None, :] * (t / 3600.0)[None, :, None])  # (n, m, 3)
        u = np.einsum("mij,njk,nmk->nmi", rot, R0, s)              # the Sun's direction in IAU_MARS
        ok = np.zeros(u.shape[:2], bool)
        a2 = u[..., 0] ** 2 + u[..., 1] ** 2
        b2 = 2 * (p0[0] * u[..., 0] + p0[1] * u[..., 1])
        c2 = p0[0] ** 2 + p0[1] ** 2
        rr = lambda k: np.sqrt(np.maximum(a2 * k * k + b2 * k + c2, 0.0))
        uz = np.where(np.abs(u[..., 2]) < 1e-12, 1e-12, u[..., 2])
        for r_lo, r_hi, z_max in rings:
            # the ray p0 + k u (k > 0) inside the slab |z| <= z_max; its distance from the axis there is a quadratic
            # in k: the extremes are at the ends of [k_lo, k_hi] and at its minimum
            ka, kb = (-z_max - p0[2]) / uz, (z_max - p0[2]) / uz
            k_lo, k_hi = np.clip(np.minimum(ka, kb), 0.0, None), np.maximum(ka, kb)
            k_m = np.clip(-b2 / np.maximum(2 * a2, 1e-30), k_lo, np.maximum(k_hi, k_lo))
            e0, e1 = rr(k_lo), rr(np.maximum(k_hi, k_lo))
            lo, hi = np.minimum(np.minimum(e0, e1), rr(k_m)), np.maximum(e0, e1)
            ok |= (k_hi > k_lo) & (lo <= r_hi) & (hi >= r_lo)
        ok &= (u @ obs.up_itrf) > math.sin(math.radians(SUN_MIN_ALT - 1.0))
        n, m = np.nonzero(ok)
        hit.append(hs[n] + t[m])
    out = []
    for a in np.sort(np.concatenate(hit)) if hit else []:
        a = float(a)
        if out and a - out[-1][1] <= PAD_S:
            out[-1][1] = a + GRID_S
        else:
            out.append([a, a + GRID_S])
    return [(max(et0, a - PAD_S), min(et1, b + PAD_S)) for a, b in out]


def approaches(obs, target, t0, t1, slack_rad=math.radians(0.6)):
    """[(et, sep rad)] the moon's closest approaches to the Sun's centre from the site in [t0, t1]: a geometric pass on
    a FINE_S grid (positions from Mars' centre, the site turned with Mars, no light times: arcseconds), then the
    exact minimum (light times from the site) near each local minimum below the two radii + slack_rad.

    obs: MarsObserver (observer.Site on Mars: lon, itrf, up_itrf in IAU_MARS)
    target: str, 'M:Phobos' or 'M:Deimos' (keys of MOONS)
    t0, t1: float, ET (TDB seconds past J2000), one window of windows()
    slack_rad: float, rad, kept below the two angular radii + this
    Returns: list of (et float ET, sep float rad) of moonbodies.closest
    """
    spice, name = obs.spice, MOONS[target]["spice"]
    ts = np.arange(t0, t1 + FINE_S, FINE_S)
    if len(ts) < 3:
        return []
    P = np.array([spice.spkpos(name, float(t), "J2000", "NONE", BODY)[0] for t in ts], float)
    site = np.array([np.asarray(spice.pxform(FRAME, "J2000", float(t)), float) @ obs.itrf for t in ts])
    S0, S1 = (np.asarray(spice.spkpos("SUN", float(t), "J2000", "CN", BODY)[0], float) for t in (ts[0], ts[-1]))
    S = S0[None, :] + (S1 - S0)[None, :] * ((ts - ts[0]) / max(ts[-1] - ts[0], 1.0))[:, None]
    m, sv = lunar.unit(P - site), lunar.unit(S - site)
    sep = np.arctan2(np.linalg.norm(np.cross(m, sv), axis=1), np.sum(m * sv, axis=1))
    rho = np.arcsin(np.minimum(1.0, MOON_MAX_R_KM / np.linalg.norm(P - site, axis=1))) + math.asin(SUN_RADIUS_KM / float(np.linalg.norm(S0)))
    i = np.flatnonzero((sep[1:-1] <= sep[:-2]) & (sep[1:-1] < sep[2:]) & (sep[1:-1] < rho[1:-1] + slack_rad)) + 1
    return [B.closest(obs, "SUN", float(ts[k]), 2 * FINE_S, front=name) for k in i]


def search(spice, obs, et0, et1, r_sun, targets=tuple(MOONS), log=print, keep_all=False, landing_utc=None):
    """Transits of Phobos and Deimos across the Sun at a Mars site in [et0, et1], as transit.event's events (with
    ev['mars']: Mars Sol Date, LMST, LTST, sol), sorted by C1. Only those with the Sun up at some contact unless
    keep_all.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: MarsObserver (observer.Site on Mars: lon, itrf, up_itrf in IAU_MARS)
    et0, et1: float, ET (TDB seconds past J2000), the window
    r_sun: float, km, the Sun's radius
    targets: iterable of str, keys of MOONS
    log: callable(str), progress lines
    keep_all: bool, also transits with the Sun below the horizon
    landing_utc: str or None, ISO UTC of the landing (mission sols)
    Returns: list of event dicts (transit.event + ev['mars'] = times() + outline_km (a, b), r_eq_km)
    """
    from pysyzygos import transit
    out = []
    for target in targets:
        m = MOONS[target]
        ring = annulus(spice, target, et0 - 86400.0, et1 + 86400.0)
        wins = windows(spice, obs, et0, et1, [ring])
        r_mean = math.sqrt(ellipsoid(spice, target)[1] * ellipsoid(spice, target)[2])
        n0 = len(out)
        for t0, t1 in wins:
            for et_g, sep in approaches(obs, target, t0, t1):
                S = obs.target("SUN", et_g)
                if sep > 3 * B.ang_radius(r_sun, S):
                    continue
                sol_ = B.solve(obs, "SUN", r_sun, et_g, 2 * FINE_S, moon_km=r_mean, front=m["spice"], max_s=MAX_S)
                if sol_ is None:
                    continue
                r_eq, p, q = outline_km(spice, obs, target, sol_["et_ca"])
                sol_ = B.solve(obs, "SUN", r_sun, sol_["et_ca"], 2 * FINE_S, moon_km=r_eq, front=m["spice"], max_s=MAX_S)
                if sol_ is None or sol_["c4"] < et0 or sol_["c1"] > et1:
                    continue
                ev = transit.event(obs, spice, target, sol_, r_sun, r_eq)
                if not (keep_all or any(ev[k]["alt"] > 0 for k in ("D", "R")) or ev["transit"]["seen"] > 0):
                    continue
                if any(abs(e["et_ca"] - ev["et_ca"]) < 60.0 and e["body"]["target"] == target for e in out):
                    continue
                ev["mars"] = dict(times(spice, obs, ev, landing_utc), outline_km=(p, q), r_eq_km=r_eq)
                out.append(ev)
        log(f"{m['name']}: {len(out) - n0} transits ({len(wins)} windows scanned)")
    out.sort(key=lambda e: e["D"]["et"])
    return out


def record_fields(ev):
    """The extra record fields of a transit seen from Mars (at the end of the record).

    ev: event dict
    Returns: dict (site_body, mars_sol_date, mars_sol, mars_lmst, mars_ltst, mars_mtc, mars_msd, mars_c1..c4_lmst,
        body_outline_km); {} without ev['mars']
    """
    m = ev.get("mars")
    if not m:
        return {}
    c = m.get("contacts") or {}
    return dict(site_body="mars", mars_sol_date=m.get("sol_date"), mars_sol=m["sol"], mars_lmst=m["lmst"],
                mars_ltst=m["ltst"], mars_mtc=m.get("mtc", ""), mars_msd=round(m["msd"], 5),
                mars_c1_lmst=c.get("c1", ""), mars_c2_lmst=c.get("c2", ""), mars_c3_lmst=c.get("c3", ""),
                mars_c4_lmst=c.get("c4", ""), body_outline_km=[round(x, 2) for x in m["outline_km"]])


def refuse(site, what):
    """Leave a run that needs an Earth site (the Moon search) when the site is not on the Earth: exit 2 with a
    message.

    site: dict (sites.py entry) or anything else (taken as the Earth)
    what: str, the run's name for the message
    Returns: None on the Earth; else raises SystemExit(2)
    """
    body = str(site.get("body", "earth")).lower() if isinstance(site, dict) else "earth"
    if body != "earth":
        where = "in space" if body == "space" else f"on {body.capitalize()}"
        print(f"{what} needs a site on Earth; the site is {where}"
              + (" (Planets & Moons > Transits of the Sun: Phobos and Deimos)" if body == "mars" else "")
              + ". Choose another site at the top right.")
        raise SystemExit(2)
