"""Solar eclipses (Moon tab "Solar eclipses", `pysyzygos moon --eclipses`): the Sun as a target of moonbodies.py's
solver: type, C1-C4, maximum, magnitude and obscuration at a site; the central line and the limits of totality or
annularity; a world map and a picture of the phases.

Sizes (the usual ones of published predictions, so that the times compare): the Sun's radius is a setting
(`sun_radius_arcsec` at 1 AU; 959.63" = 696,000 km); the Moon has two radii, as in NASA's tables: OUTER_KM (k =
0.272508, mean limb) for C1 and C4, INNER_KM (k = 0.272281) for C2, C3 and the path: totality lasts only while the
deepest valleys cover the Sun as well. The real limb (valleys and mountains at the event's libration) is a later step:
C2 and C3 can differ by a few seconds.

The path is computed from each ground point itself (light times from there), not on the map's grid: a path of totality is
only 100-250 km wide.

Import-safe: SPICE is passed in.
"""
import math
import os

import numpy as np

from pysyzygos import lunar, moonbodies as B

TARGET, SUN = "S:Sun", "SUN"
from pysyzygos.constants import MOON_K_INNER, MOON_K_OUTER
from pysyzygos.earth import A_KM as EARTH_EQ_KM   # WGS84 equatorial radius, km (earth.py)
OUTER_KM = MOON_K_OUTER * EARTH_EQ_KM                # 1738.09
INNER_KM = MOON_K_INNER * EARTH_EQ_KM                # 1736.65
from pysyzygos.constants import SUN_RADIUS_ARCSEC   # (constants.py)
from pysyzygos.constants import SUN_MAG   # (constants.py)
SAFETY = "Never look at the Sun without a certified solar filter, also in front of optics; only totality itself is safe."


# Math: EC.1 (slide EC): the Sun's radius from its angular size at 1 AU.
def sun_radius_km(arcsec=SUN_RADIUS_ARCSEC):
    """The Sun's radius (km) from its angular radius at 1 AU.

    arcsec: float, arcsec, the angular radius at 1 AU (config sun_radius_arcsec)
    Returns: float, km
    """
    return B.AU_KM * math.sin(math.radians(float(arcsec) / 3600.0))


# ----------------------------------------------------------------------------------------------- at a site
# Math: EC.1, MB.2 (slides EC, MB): the contacts with the two lunar radii.
def solve(obs, et_guess, half_s=600.0, r_sun=None):
    """The eclipse's contacts at obs near et_guess (moonbodies.solve with the Sun behind and the two lunar radii).

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    et_guess: float, ET (TDB seconds past J2000)
    half_s: float, s, closest-approach search half width
    r_sun: float or None, km (None: sun_radius_km())
    Returns: dict of moonbodies.solve, or None (no eclipse there)
    """
    return B.solve(obs, SUN, r_sun or sun_radius_km(), et_guess, half_s, moon_km=OUTER_KM, inner_km=INNER_KM)


# Math: EC.2 (slide EC): the eclipse's magnitude.
def magnitude(sol):
    """Eclipse magnitude: the covered part of the Sun's diameter; total and annular: the ratio of the diameters
    (with the Moon's inner radius, as NASA's).

    sol: dict of solve (moonbodies.solve: et_ca, sep, rho_moon, rho_target, rho_inner, type, c1..c4, mid_d, mid_r)
    Returns: float
    """
    s, m, r = sol["sep"], sol["rho_moon"], sol["rho_target"]
    return sol["rho_inner"] / r if sol["type"] != "partial" else (m + r - s) / (2 * r)


def new_moons(spice, et0, et1):
    """Times of the geocentric approaches of Moon and Sun close enough for an eclipse somewhere on Earth.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the window
    Returns: list of float, ET (geocentric separation minima below 2 deg)
    """
    ets = np.arange(et0 - 8 * 3600.0, et1 + 8 * 3600.0, 3600.0)
    pos = lambda n: lunar.unit(np.array([np.asarray(spice.spkpos(n, float(t), "J2000", "CN", "EARTH")[0], float)
                                         for t in ets]))
    a = np.degrees(np.arccos(np.clip(np.sum(pos(lunar.MOON) * pos(SUN), axis=1), -1, 1)))
    k = np.flatnonzero((a[1:-1] <= a[:-2]) & (a[1:-1] < a[2:]) & (a[1:-1] < 2.0)) + 1
    return [float(ets[i]) for i in k]


# Math: EC.3 (slide EC): P from the Sun's north, V from its top.
def contact(obs, et):
    """The Sun at et, and where on its edge the Moon's centre lies: position angle p (from the Sun's north through east)
    and v (from the point nearest the zenith, the same way round).

    obs: observer.Site (alt_az, _rot, up_itrf)
    et: float, ET (TDB seconds past J2000)
    Returns: dict(pa deg, v deg, alt deg, az deg) (alt/az of the Sun)
    """
    M, S = obs.target(lunar.MOON, et), obs.target(SUN, et)
    u = lunar.unit(S)
    d = lunar.unit(M) - u
    p = lunar.position_angle(S, d - np.dot(d, u) * u)
    zen = obs._rot(et) @ obs.up_itrf
    q = lunar.position_angle(S, zen - np.dot(zen, u) * u)
    alt, az = obs.alt_az(et, S)
    return dict(pa=p % 360.0, v=(p - q) % 360.0, alt=alt, az=az)


def seen(obs, sol, r_sun, step_s=60.0):
    """(largest obscuration, its time) while the Sun's centre is above the horizon; (0, None) if it never is.

    obs: observer.Site
    sol: dict of solve (moonbodies.solve: et_ca, sep, rho_moon, rho_target, rho_inner, type, c1..c4, mid_d, mid_r)
    r_sun: float, km, the Sun's radius (sun_radius_km())
    step_s: float, s, sample step from C1 to C4
    Returns: (coverage float 0..1, et float ET or None)
    """
    best = (0.0, None)
    for t in [sol["et_ca"], *np.arange(sol["c1"], sol["c4"], step_s)]:
        if obs.alt_az(t, obs.target(SUN, t))[0] > 0:
            c = B.coverage(*B.state(obs, SUN, r_sun, t, OUTER_KM))
            if c > best[0] + 1e-9:
                best = (c, float(t))
    return best


def event(obs, spice, sol, r_sun):
    """The eclipse as an event of lunar.search's kind (D = C1, R = C4), ev['body'] as moonbodies', ev['eclipse'].

    obs: observer.Site
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    sol: dict of solve (moonbodies.solve: et_ca, sep, rho_moon, rho_target, rho_inner, type, c1..c4, mid_d, mid_r)
    r_sun: float, km, the Sun's radius (sun_radius_km())
    Returns: event dict (lunar.star_event's keys; 'body' as moonbodies.event's; 'eclipse' dict(magnitude, max_alt,
        max_az, seen_coverage, seen_utc, central_s); D/R contacts with pa, v)
    """
    utc = lambda t: "" if t is None else spice.et2utc(t, "ISOC", 2)
    cov, t_seen = seen(obs, sol, r_sun)
    ev = dict(star=0, name="Sun", g=SUN_MAG, kind=0, star_source="JPL", hip=0, star_sigma_mas=None, bp_rp=None,
              parallax_mas=0.0, corr_parallax_mas=0.0, corr_deflection_mas=0.0, et_ca=sol["et_ca"], profile="", s=None,
              graze=False, crossings=[], waxing=False,
              miss_km=lunar.miss_km(obs, sol["et_ca"], lunar.unit(obs.target(SUN, sol["et_ca"]))))
    ev["limb_dist_km"] = OUTER_KM - ev["miss_km"]
    ev["body"] = dict(target=TARGET, spice=SUN, type=sol["type"], diam_arcsec=2 * math.degrees(sol["rho_target"]) * 3600.0,
                      r_km=r_sun, coverage=B.coverage(sol["sep"], sol["rho_moon"], sol["rho_target"]),
                      max_utc=utc(sol["et_ca"]),
                      **{k: (sol[k], utc(sol[k])) for k in ("c1", "c2", "c3", "c4", "mid_d", "mid_r")})
    mx = contact(obs, sol["et_ca"])
    ev["eclipse"] = dict(magnitude=magnitude(sol), max_alt=mx["alt"], max_az=mx["az"], seen_coverage=cov,
                         seen_utc=utc(t_seen), central_s=sol["c3"] - sol["c2"] if sol["c2"] is not None else None)
    for tag, k in (("D", "c1"), ("R", "c4")):
        c = contact(obs, sol[k])
        miss = lambda t: lunar.miss_km(obs, t, lunar.unit(obs.target(SUN, t)))
        ev[tag] = dict(et=sol[k], utc=utc(sol[k]), pa=c["pa"], v=c["v"], alt=c["alt"], az=c["az"], sun_alt=c["alt"],
                       ca=0.0, cusp="", limb="", elong=0.0, illum=0.0, vn_kms=miss(sol[k] + 0.5) - miss(sol[k] - 0.5),
                       dist_km=float(np.linalg.norm(obs.target(lunar.MOON, sol[k]))), visible=c["alt"] > 0)
    B.set_place(ev, obs, SUN)
    return ev


def search(spice, obs, et0, et1, r_sun=None, keep_all=False, log=print):
    """Solar eclipses at obs in [et0, et1]; only those with some of it above the horizon unless keep_all.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer.Site
    et0, et1: float, ET (TDB seconds past J2000), the window
    r_sun: float or None, km
    keep_all: bool, also eclipses entirely below the horizon
    log: callable(str), progress lines
    Returns: list of event dicts (event())
    """
    r_sun = r_sun or sun_radius_km()
    out = []
    for et_geo in new_moons(spice, et0, et1):
        for t in B.approaches(obs, SUN, et_geo):
            sol = solve(obs, t, 1.5 * B.NEAR_STEP_S, r_sun)
            if sol is None or sol["c4"] < et0 or sol["c1"] > et1:
                continue
            ev = event(obs, spice, sol, r_sun)
            if keep_all or ev["eclipse"]["seen_coverage"] > 0:
                out.append(ev)
    log(f"Sun: {len(out)} eclipses at the site")
    return out


def record_fields(ev):
    """The extra record fields of an eclipse (after moonbodies.record_fields').

    ev: event dict
    Returns: dict (eclipse_mag, eclipse_max_alt, eclipse_max_az, eclipse_seen, eclipse_seen_utc, eclipse_central_s, d_v,
        r_v); {} without ev['eclipse']
    """
    e = ev.get("eclipse")
    if not e:
        return {}
    r = lambda v, n: None if v is None else round(v, n)
    return dict(eclipse_mag=r(e["magnitude"], 4), eclipse_max_alt=r(e["max_alt"], 2), eclipse_max_az=r(e["max_az"], 2),
                eclipse_seen=r(e["seen_coverage"], 4), eclipse_seen_utc=e["seen_utc"], eclipse_central_s=r(e["central_s"], 2),
                d_v=r(ev["D"]["v"], 1), r_v=r(ev["R"]["v"], 1))


# ----------------------------------------------------------------------------------------------- the path
# Math: EP.1 (slide EP): the central line, light times from the ground point.
def central_point(spice, et, passes=4):
    """(lat, lon) of the central line at et: where Moon and Sun are seen exactly in line (light times from that point);
    None when the shadow's axis misses the Earth.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    passes: int, light-time iterations
    Returns: (lat, lon) floats deg (WGS84 geodetic, east +), or None
    """
    from pysyzygos import earth
    R = np.asarray(spice.pxform("J2000", "ITRF93", float(et)), float)
    M = np.asarray(spice.spkpos(lunar.MOON, float(et), "J2000", "CN", "EARTH")[0], float)
    S = np.asarray(spice.spkpos(SUN, float(et), "J2000", "CN", "EARTH")[0], float)
    lonlat = None
    for _ in range(passes):
        w = lunar.unit(M - S)
        try:
            p = np.asarray(spice.surfpt(R @ M, R @ w, earth.A_KM, earth.A_KM, earth.C_KM), float)
        except Exception:                                # noqa: BLE001 (SpiceyPy: NotFoundError, the ray misses)
            return None
        lon, lat, _h = spice.recgeo(p, earth.A_KM, earth.F)
        lonlat = math.degrees(lat), math.degrees(lon)
        obs = lunar.SiteObserver(spice, *lonlat, 0.0)
        g = R.T @ p                                      # the bodies as this point sees them
        M, S = g + obs.target(lunar.MOON, et), g + obs.target(SUN, et)
    return lonlat


# Math: EP.2 (slide EP): the path's limit, where the inner phase vanishes.
def _limit(spice, lat, lon, north, east, et, r_sun, side, max_km=1200.0):
    """The path's limit on one side of a central point: (lat, lon) where the inner phase just vanishes, going side *
    (north, east) (unit vector on the ground); None if there is none within max_km (the path's ends).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    lat, lon: float, deg, the central point
    north, east: float, components of the unit vector across the track (pointing north)
    et: float, ET (TDB seconds past J2000) at the central point
    r_sun: float, km, the Sun's radius (sun_radius_km())
    side: +1 (north) or -1 (south)
    max_km: float, km, the farthest search
    Returns: (lat, lon) floats deg, or None
    """
    from scipy.optimize import brentq, minimize_scalar
    from pysyzygos import graze

    def depth(x):
        la, lo = graze._move(lat, lon, side * north * x, side * east * x)
        obs = lunar.SiteObserver(spice, la, lo, 0.0)

        def f(t):
            s, m, r = B.state(obs, SUN, r_sun, et + t, INNER_KM)
            return s - abs(m - r)
        return float(minimize_scalar(f, bounds=(-900.0, 900.0), method="bounded", options={"xatol": 0.05}).fun)
    a, b = 0.0, 40.0
    if depth(a) >= 0:
        return None
    while depth(b) < 0:
        a, b = b, 2 * b
        if b > max_km:
            return None
    return graze._move(lat, lon, *(side * np.array([north, east]) * brentq(depth, a, b, xtol=0.01)))


# Math: EP.1-EP.3 (slide EP): the central path with its limits and durations.
def path(spice, et_geo, r_sun=None, step_s=120.0, limits=True):
    """The central path of the eclipse around et_geo: [dict(et, lat, lon, alt, type, dur_s, north, south)] (limits as
    (lat, lon) or None), ends refined to the second; [] for an eclipse that is only partial on Earth.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et_geo: float, ET (TDB seconds past J2000) of the geocentric new Moon
    r_sun: float or None, km
    step_s: float, s, spacing of the path points
    limits: bool, also the northern and southern limits
    Returns: list of dict(et ET, lat, lon deg, alt deg (Sun), type str, dur_s float or None, north, south (lat, lon) or
        None)
    """
    r_sun = r_sun or sun_radius_km()
    ets = np.arange(et_geo - 5 * 3600.0, et_geo + 5 * 3600.0, 30.0)
    hit = [t for t in ets if central_point(spice, t, passes=1) is not None]
    if not hit:
        return []

    def edge(inside, outside):
        while abs(inside - outside) > 0.5:
            mid = 0.5 * (inside + outside)
            inside, outside = (mid, outside) if central_point(spice, mid) is not None else (inside, mid)
        return inside
    t0, t1 = edge(hit[0] + 1.0, hit[0] - 30.0), edge(hit[-1] - 1.0, hit[-1] + 30.0)
    # whole steps of UTC from the full hour (marks at 10 min must be among them; no leap second during an eclipse)
    hour = spice.str2et(spice.et2utc(t0, "ISOC", 3)[:13].replace("T", " ") + ":00 UTC")
    times = [t0] + [float(t) for t in np.arange(hour, t1, step_s) if t0 + 5 < t < t1 - 5] + [t1]
    out = []
    for t in times:
        c = central_point(spice, t)
        if c is None:
            continue
        obs = lunar.SiteObserver(spice, *c, 0.0)
        sol = solve(obs, t, 300.0, r_sun)
        row = dict(et=float(t), lat=c[0], lon=c[1], alt=obs.alt_az(t, obs.target(SUN, t))[0],
                   type=sol["type"] if sol else "partial",
                   dur_s=sol["c3"] - sol["c2"] if sol and sol["c2"] is not None else None, north=None, south=None)
        if limits and row["dur_s"] is not None:
            a, b = central_point(spice, t - 5.0), central_point(spice, t + 5.0)
            if a and b:                                  # across the track on the ground
                de = ((b[1] - a[1] + 180) % 360 - 180) * math.cos(math.radians(c[0]))
                dn = b[0] - a[0]
                n, e = np.array([de, -dn]) / math.hypot(de, dn)            # left or right of the motion ...
                if n < 0:
                    n, e = -n, -e                        # ... whichever points north
                row["north"] = _limit(spice, *c, n, e, t, r_sun, 1)
                row["south"] = _limit(spice, *c, n, e, t, r_sun, -1)
        out.append(row)
    return out


# ----------------------------------------------------------------------------------------------- world map
LEVELS = (0.2, 0.4, 0.6, 0.8)


def map_fields(spice, et_ref, r_sun, grid_deg=1.0):
    """The world-map fields of the eclipse (moonmap.fields with the Sun as the body, coverage on).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et_ref: float, ET (TDB seconds past J2000) near the eclipse
    r_sun: float, km, the Sun's radius (sun_radius_km())
    grid_deg: float, deg, the map grid
    Returns: dict of moonmap.fields (lat, lon, vis, cover, alt_ca, et_max, global, ...) or None
    """
    from pysyzygos import moonmap
    return moonmap.fields(spice, None, et_ref, OUTER_KM, grid_deg=grid_deg, body=(SUN, r_sun), cover=True)


def _dur(s):
    """A duration as 'M min SS s'.

    s: float, s
    Returns: str
    """
    return f"{int(round(s)) // 60} min {int(round(s)) % 60:02d} s"


def kml(F, P, title, utc, site=None):
    """KML of the eclipse: where it is seen at all, lines of equal coverage (the most seen with the Sun up), the maximum
    at whole times, and the path P (central line with time marks, limits, the zone between them). utc(et) -> ISO text.

    F: dict of map_fields
    P: list of path() rows
    title: str, the document's name
    utc: callable(ET) -> ISO UTC str
    site: dict(name, lat, lon) or None (no pin)
    Returns: str (KML)
    """
    from pysyzygos import moonmap as MM
    lat, lon, pm = F["lat"], F["lon"], []
    line = lambda name, col, w, pts: pm.append(
        f'<Placemark><name>{name}</name><Style><LineStyle><color>{col}</color><width>{w}</width></LineStyle></Style>'
        f'<LineString><tessellate>1</tessellate><coordinates>{MM._coords(pts)}</coordinates></LineString></Placemark>')
    area = lambda name, col, pts: pm.append(
        f'<Placemark><name>{name}</name><Style><LineStyle><width>0</width></LineStyle><PolyStyle><color>{col}</color>'
        f'</PolyStyle></Style><Polygon><outerBoundaryIs><LinearRing><coordinates>{MM._coords(pts)}</coordinates>'
        f'</LinearRing></outerBoundaryIs></Polygon></Placemark>')
    vis = np.where(np.abs(lat)[:, None] > 80.0, -1.0, F["vis"])          # (web maps end at 85 deg: else zoomed far out)
    pad = np.pad(vis, 1, constant_values=-1.0)
    plat = np.concatenate(([lat[0] - 1e-6], lat, [lat[-1] + 1e-6]))
    plon = np.concatenate(([lon[0] - 1e-6], lon, [lon[-1] + 1e-6]))
    for ring in MM.contours(pad, plat, plon, 0.0):
        if len(ring) >= 4:
            area("Eclipse visible (partial)", "400b9ef5", ring)
    central = [p for p in P if p["dur_s"] is not None]
    if central:
        kind = {"total": "totality", "annular": "annularity"}.get(
            max({p["type"] for p in central}, key=lambda k: sum(p["type"] == k for p in central)), "totality")
        n, s = [p["north"] for p in central if p["north"]], [p["south"] for p in central if p["south"]]
        if len(n) > 1 and len(s) > 1:
            area(f"Path of {kind}", "803b291e", n + s[::-1] + n[:1])
    for lv in LEVELS:
        for ln in MM.contours(F["cover"], lat, lon, lv):
            if len(ln) > 1:
                line(f"Covered {100 * lv:.0f}% of the Sun", "ff0c58ea", 2, ln)
    t0, t1 = F["global"]
    if t0 is not None:
        mx = np.where((F["vis"] > 0) & (F["alt_ca"] > 0), F["et_max"], np.nan)
        step = 1800.0
        base = t0 - (int(utc(t0)[14:16]) * 60 + float(utc(t0)[17:19])) % step
        for t in np.arange(base + step, t1, step):
            for ln in MM.contours(mx, lat, lon, float(t)):
                if len(ln) > 1:
                    line(f"Maximum at {utc(t + 0.5)[11:16]} UT", "ff8a8a8a", 1, ln)
    if central:
        for k, name in (("north", "northern"), ("south", "southern")):
            pts = [p[k] for p in central if p[k]]
            if len(pts) > 1:
                line(f"Path limit, {name}", "ff2626dc", 2, pts)
        line("Centre line", "ff3d8015", 3, [(p["lat"], p["lon"]) for p in P])
        for p in P[1:-1]:
            hm = utc(p["et"] + 0.5)[11:16]
            if int(hm[3:]) % 10 == 0 and p["dur_s"] is not None:
                pm.append(f'<Placemark><name>{hm} UT</name><description>{p["type"]}, {_dur(p["dur_s"])}, Sun '
                          f'{p["alt"]:.0f}° up</description><Point><coordinates>{p["lon"]:.5f},{p["lat"]:.5f},0'
                          f'</coordinates></Point></Placemark>')
    if site:
        pm.append(f'<Placemark><name>Observer</name><description>{site.get("name", "")}</description><Point>'
                  f'<coordinates>{site["lon"]:.5f},{site["lat"]:.5f},0</coordinates></Point></Placemark>')
    return ('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f'<name>{title}</name>' + "".join(pm) + "</Document></kml>")


def make_map(spice, et_ref, r_sun, path_out, site=None, grid_deg=1.0):
    """Write the eclipse's map; returns (start, end) anywhere on Earth (ISO UTC, '' if unknown) and the path's kind
    ('total', 'annular', 'hybrid' or 'partial').

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et_ref: float, ET (TDB seconds past J2000) near the eclipse
    r_sun: float, km, the Sun's radius (sun_radius_km())
    path_out: str, the KML file written
    site: dict(name, lat, lon) or None
    grid_deg: float, deg, the map grid
    Returns: ((start, end) str ISO UTC, kind str); raises LookupError
    """
    utc = lambda t: spice.et2utc(float(t), "ISOC", 0)
    F = map_fields(spice, et_ref, r_sun, grid_deg)
    if F is None:
        raise LookupError("the Moon's shadow does not reach the Earth near that time")
    P = path(spice, et_ref, r_sun)
    kinds = {p["type"] for p in P if p["dur_s"] is not None}
    kind = "partial" if not kinds else kinds.pop() if len(kinds) == 1 else "hybrid"
    g0, g1 = F["global"]
    text = kml(F, P, f"Solar eclipse ({kind}) {utc(et_ref)[:10]}", utc, site)
    os.makedirs(os.path.dirname(path_out) or ".", exist_ok=True)
    with open(path_out + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path_out + ".tmp", path_out)
    return (utc(g0) if g0 else "", utc(g1) if g1 else ""), kind


# ----------------------------------------------------------------------------------------------- the phases, drawn
MOON_SKETCH = ((-0.30, -0.35, 0.34, 0.26), (0.25, -0.30, 0.22, 0.30), (0.05, 0.20, 0.30, 0.20), (-0.45, 0.15, 0.16, 0.22),
               (0.50, 0.25, 0.12, 0.12), (-0.10, 0.62, 0.09, 0.09), (0.32, 0.62, 0.06, 0.06), (-0.60, -0.10, 0.07, 0.07),
               (0.62, -0.05, 0.05, 0.05))          # the phases picture's Moon: maria (ellipses) and craters, in lunar radii


MOON_ART_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "moon_sketch.svg")
MOON_ART_OPACITY = 0.5                     # the drawing half way to the background


def moon_art():
    """(defs, group) of the Moon drawing (data/moon_sketch.svg: its disk group, center 120,120, radius 80; sky, stars and
    glow left out; ids prefixed), or ('', '') without the file.

    Returns: (defs str, group str): SVG text
    """
    import re
    try:
        with open(MOON_ART_FILE, encoding="utf-8") as f:
            t = f.read()
    except OSError:
        return "", ""
    i = t.find('<g transform="translate(20, 20)">')
    if i < 0:
        return "", ""
    depth, j = 0, i                                  # the matching </g>
    for m in re.finditer(r"<g\b|</g>", t[i:]):
        depth += 1 if m.group() != "</g>" else -1
        if depth == 0:
            j = i + m.end()
            break
    defs = "".join(re.findall(r'<radialGradient id="moonHighlandBase".*?</radialGradient>|<clipPath id="moonClip">.*?</clipPath>',
                              t, re.S))
    ren = lambda x: x.replace("moonHighlandBase", "fmBase").replace("moonClip", "fmClip")
    return ren(defs), f'<g id="moonart" fill="none">{ren(t[i:j])}</g>'        # (the file's root: fill none)


def phases(obs, spice, ev, site_name=""):
    """Numbers for `phases_svg`: the disks at the contacts and the maximum, and the coverage over time.

    obs: observer.Site
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    ev: event dict of event() (body, eclipse, et_ca)
    site_name: str
    Returns: dict (axis deg, type, date, site, coverage, the 'eclipse' fields,
        views [dict(label, time, x, y, ratio, zen, alt[, pa, P, V])], t (n,), cov, alt lists, marks)
    """
    b, r_sun = ev["body"], ev["body"]["r_km"]
    hms = lambda t: spice.et2utc(t, "ISOC", 0)[11:]

    def view(label, t):
        M, S = obs.target(lunar.MOON, t), obs.target(SUN, t)
        n, e = lunar.sky_axes(S)
        u = lunar.unit(S)
        inner = label in ("C2", "C3")
        rs, rm = B.ang_radius(r_sun, S), B.ang_radius(INNER_KM if inner else OUTER_KM, M)
        d = lunar.unit(M) - u
        zen = obs._rot(t) @ obs.up_itrf
        x, y = float(d @ e) / rs, float(d @ n) / rs
        zen_pa = math.atan2(float(zen @ e), float(zen @ n))
        out = dict(label=label, time=hms(t), x=x, y=y, ratio=rm / rs, zen=zen_pa, alt=obs.alt_az(t, S)[0])
        if label != "maximum":                           # where the Moon touches the Sun's edge: C1/C4 and annular C2/C3 on
            k = -1.0 if inner and rm > rs else 1.0       # the Moon's side, total C2/C3 opposite (the Sun inside the Moon)
            out["pa"] = math.atan2(k * x, k * y)          # (east, north) -> position angle
            out["P"] = math.degrees(out["pa"]) % 360.0
            out["V"] = (out["P"] - math.degrees(zen_pa)) % 360.0
        return out
    keys = ["c1", "c2", "max", "c3", "c4"] if b["c2"][0] is not None else ["c1", "max", "c4"]
    ts = np.linspace(b["c1"][0], b["c4"][0], 121)
    axis = sun_axis(spice, ev["et_ca"], obs.target(SUN, ev["et_ca"]))
    return dict(axis=axis, type=b["type"], date=b["max_utc"][:10], site=site_name, coverage=b["coverage"], **ev["eclipse"],
                views=[view(k.upper() if k != "max" else "maximum", ev["et_ca"] if k == "max" else b[k][0]) for k in keys],
                t=(ts - ts[0]) / (ts[-1] - ts[0]), cov=[B.coverage(*B.state(obs, SUN, r_sun, t, OUTER_KM)) for t in ts],
                alt=[obs.alt_az(t, obs.target(SUN, t))[0] for t in ts],
                marks=[((ev["et_ca"] if k == "max" else b[k][0]) - ts[0]) / (ts[-1] - ts[0]) for k in keys])


# The corona of 2024 Apr 8, from 165 exposures by Percy Zahl: the Moon centred, the picture CORONA_R lunar radii to each
# side, turned so that the Sun's north pole is up (the photo's north from 7 of its stars, residuals < 0.5 px; the Sun's
# axis then at position angle -26.28 deg). Drawn at the event's own axis angle. A backdrop only: the corona looks
# different at every eclipse.
CORONA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "corona_2024.jpg")
CORONA_R = 2.55


def sun_axis(spice, et, S):
    """Position angle (deg, north through east) of the Sun's north pole, seen in the direction S.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    S: (3,) float, J2000 vector observer -> Sun
    Returns: float, deg
    """
    z = np.asarray(spice.pxform("IAU_SUN", "J2000", float(et)), float)[:, 2]
    return lunar.position_angle(S, z)


def corona_uri():
    """The corona photo as a data URI (the SVG stays one file), '' without the file.

    Returns: str
    """
    import base64
    try:
        with open(CORONA_FILE, "rb") as f:
            return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()
    except OSError:
        return ""


def phases_svg(d):
    """SVG of the eclipse at a site: the Sun at each contact and at the maximum (north up, east left, a tick towards the
    zenith; during totality a photographed corona as the backdrop), below them the covered part of the Sun and its altitude over time.

    d: dict of phases()
    Returns: str (SVG)
    """
    photo = corona_uri() if d["type"] == "total" else ""
    art_defs, art = moon_art()
    widths = [320 if photo and v["label"] == "maximum" else 190 for v in d["views"]]
    dy = 130 if photo else 0                             # room for the corona
    W, H = max(sum(widths), 600), 534 + dy
    R = 58.0
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;")
    sub = (f"{100 * d['coverage']:.1f}% of the Sun covered, magnitude {d['magnitude']:.3f}"
           + (f", {'totality' if d['type'] == 'total' else 'annularity'} {_dur(d['central_s'])}" if d["central_s"] else "")
           + f" · Sun {d['max_alt']:.0f}° up at the maximum")
    if 0 < d["seen_coverage"] < d["coverage"] - 0.005:
        sub += f" · at most {100 * d['seen_coverage']:.0f}% with the Sun above the horizon"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="system-ui,sans-serif"><defs><radialGradient id="bead"><stop offset="0" stop-color="#fff"/>'
         f'<stop offset="0.2" stop-color="#fff"/><stop offset="0.45" stop-color="#fef3c7" stop-opacity="0.85"/>'
         f'<stop offset="1" stop-color="#fde68a" stop-opacity="0"/></radialGradient>{art_defs}{art}<radialGradient id="cor"><stop offset="0.5" stop-color="#e5e7eb" '
         f'stop-opacity="0.75"/><stop offset="1" stop-color="#e5e7eb" stop-opacity="0"/></radialGradient>'
         + (f'<radialGradient id="fade"><stop offset="0.62" stop-color="#fff"/><stop offset="1" stop-color="#000"/>'
            f'</radialGradient><mask id="cm"><circle r="{CORONA_R}" fill="url(#fade)"/></mask><mask id="cn"><circle r="1.5" '
            f'fill="url(#fade)"/></mask><image id="photo" x="{-CORONA_R}" y="{-CORONA_R}" width="{2 * CORONA_R}" '
            f'height="{2 * CORONA_R}" href="{photo}"/><g id="corona" mask="url(#cm)"><use href="#photo"/></g>'
            f'<g id="corona2" mask="url(#cn)"><use href="#photo"/></g>' if photo else "") + '</defs>'
         f'<rect width="{W}" height="{H}" fill="#0b1020"/>',
         f'<text x="14" y="24" fill="#e5e7eb" font-size="15" font-weight="600">Solar eclipse ({d["type"]}) {d["date"]} · '
         f'{esc(d["site"])} · UT</text>',
         f'<text x="14" y="44" fill="#9ca3af" font-size="12">{esc(sub)}</text>',
         f'<text x="14" y="62" fill="#fbbf24" font-size="11">{SAFETY}</text>']
    x0 = (W - sum(widths)) / 2
    for i, v in enumerate(d["views"]):
        w = widths[i]
        cx, cy = x0 + sum(widths[:i]) + w / 2, 165.0 + dy / 2
        down = v["alt"] <= 0
        total = d["type"] == "total" and v["label"] in ("C2", "maximum", "C3")
        o.append(f'<clipPath id="p{i}"><rect x="{cx - w / 2 + 2}" y="78" width="{w - 4}" height="{174 + dy}"/></clipPath>'
                 f'<g clip-path="url(#p{i})" opacity="{0.35 if down else 1}">')
        if total and photo:                              # its Moon a little smaller than ours: no gap at the edge
            o.append(f'<use href="#{"corona" if w > 190 else "corona2"}" transform="translate({cx - v["x"] * R:.2f},{cy - v["y"] * R:.2f}) '
                     f'rotate({-d["axis"]:.2f}) scale({0.985 * v["ratio"] * R:.2f})"/>')
        elif total:
            o.append(f'<circle cx="{cx}" cy="{cy}" r="{1.45 * R}" fill="url(#cor)"/>')
        mx, my, mr = cx - v["x"] * R, cy - v["y"] * R, v["ratio"] * R
        o.append((f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="#fcd34d"/>' if not total else "") + f'<circle cx="{mx:.2f}" '
                 f'cy="{my:.2f}" r="{mr:.2f}" fill="{"#000" if total else "#1c2433"}" '
                 f'stroke="#94a3b8" stroke-width="{0 if total else 1.2}"/>')
        if not total and art:                            # the Moon drawing (it is new: half way to the background)
            o.append(f'<circle cx="{mx:.2f}" cy="{my:.2f}" r="{mr:.2f}" fill="#0b1020"/><use href="#moonart" '
                     f'opacity="{MOON_ART_OPACITY}" transform="translate({mx:.2f},{my:.2f}) scale({mr / 80:.4f}) translate(-120,-120)"/>')
        elif not total:                                  # (without the drawing: maria and craters as ellipses)
            o.append(f'<clipPath id="m{i}"><circle cx="{mx:.2f}" cy="{my:.2f}" r="{mr:.2f}"/></clipPath><g clip-path="url(#m{i})" '
                     f'fill="#2c3648" stroke="#3b4659" stroke-width="0.6">'
                     + "".join(f'<{"ellipse" if rx != ry else "circle"} cx="{mx + ux * mr:.1f}" cy="{my + uy * mr:.1f}" '
                               + (f'rx="{rx * mr:.1f}" ry="{ry * mr:.1f}"' if rx != ry else f'r="{rx * mr:.1f}"') + '/>'
                               for ux, uy, rx, ry in MOON_SKETCH) + '</g>')
        o.append('</g>')
        if "pa" in v:                                    # the contact: a white tick; total C2/C3: the last / first bead
            ux, uy = -math.sin(v["pa"]), -math.cos(v["pa"])
            o.append(f'<line x1="{cx + ux * (R + 3):.1f}" y1="{cy + uy * (R + 3):.1f}" x2="{cx + ux * (R + 12):.1f}" '
                     f'y2="{cy + uy * (R + 12):.1f}" stroke="#f8fafc" stroke-width="2"/>')
            if total:
                o.append(f'<circle cx="{cx + ux * R:.1f}" cy="{cy + uy * R:.1f}" r="9" fill="url(#bead)"/>')
        zx, zy = -math.sin(v["zen"]), -math.cos(v["zen"])
        o.append(f'<line x1="{cx + zx * (R + 3):.1f}" y1="{cy + zy * (R + 3):.1f}" x2="{cx + zx * (R + 13):.1f}" '
                 f'y2="{cy + zy * (R + 13):.1f}" stroke="#38bdf8" stroke-width="2"/>'
                 f'<text x="{cx}" y="{270 + dy}" fill="#e5e7eb" font-size="13" text-anchor="middle">{v["label"]} {v["time"]}</text>'
                 f'<text x="{cx}" y="{287 + dy}" fill="{"#f87171" if down else "#9ca3af"}" font-size="11" text-anchor="middle">'
                 f'{"below the horizon" if down else "Sun %.0f° up" % v["alt"]}</text>'
                 + (f'<text x="{cx}" y="{303 + dy}" fill="#9ca3af" font-size="11" text-anchor="middle">P {v["P"]:.0f}° · '
                    f'V {v["V"]:.0f}°</text>' if "P" in v else ""))
    gx, gy, gw, gh = 56, 336 + dy, W - 112, 140
    if photo:
        o.append(f'<text x="{W - 14}" y="24" fill="#6b7280" font-size="10.5" text-anchor="end">corona: photo of 2024 Apr 8 '
                 f'by Percy Zahl, turned to the Sun\'s axis; it looks different at every eclipse</text>')
    X, Y = lambda t: gx + t * gw, lambda c: gy + gh * (1 - c)
    top = max(10.0, 10.0 * math.ceil(max(d["alt"]) / 10.0))
    o.append(f'<rect x="{gx}" y="{gy}" width="{gw}" height="{gh}" fill="#05070f" stroke="#374151"/>')
    for c in (0, 0.5, 1.0):
        o.append(f'<text x="{gx - 6}" y="{Y(c) + 4:.1f}" fill="#fcd34d" font-size="10.5" text-anchor="end">{100 * c:.0f}%'
                 f'</text><text x="{gx + gw + 6}" y="{Y(c) + 4:.1f}" fill="#38bdf8" font-size="10.5">{c * top:.0f}°</text>')
    for m, v in zip(d["marks"], d["views"]):
        o.append(f'<line x1="{X(m):.1f}" y1="{gy}" x2="{X(m):.1f}" y2="{gy + gh}" stroke="#4b5563" stroke-dasharray="3 3"/>')
        if v["label"] not in ("C2", "C3"):
            o.append(f'<text x="{X(m):.1f}" y="{gy + gh + 15}" fill="#9ca3af" font-size="10.5" text-anchor="middle">'
                     f'{v["time"][:5]}</text>')
    pl = lambda ys, col, dash="": (f'<polyline points="{" ".join(f"{X(t):.1f},{Y(min(max(y, 0), 1)):.1f}" for t, y in zip(d["t"], ys))}" '
                                   f'fill="none" stroke="{col}" stroke-width="2"{dash}/>')
    o.append(pl(d["cov"], "#fcd34d") + pl([a / top for a in d["alt"]], "#38bdf8", ' stroke-dasharray="6 3"'))
    o.append(f'<text x="{gx}" y="{H - 20}" fill="#fcd34d" font-size="11">— part of the Sun covered</text><text x="{gx + 190}" '
             f'y="{H - 20}" fill="#38bdf8" font-size="11">- - Sun\'s altitude</text><text x="{W - 14}" y="{H - 20}" '
             f'fill="#9ca3af" font-size="11" text-anchor="end">north up, east left; blue tick: towards the zenith; white tick: where '
             f'the Moon touches (P from north, V from the top)</text></svg>')
    return "".join(o)
