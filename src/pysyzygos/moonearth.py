"""The Moon tab "Anywhere on Earth" (`pysyzygos moon --earth`): every lunar event seen somewhere on Earth, each described
at its own best point, as the asteroid search's search_scope "earth" does:

    stars, planets   the point under the Moon's centre as seen along the line to the target (the occultation is central
                     there, the longest); the Earth's point nearest that line when it misses the Earth
    solar eclipses   the same along the line Sun -> Moon (the central line's point at greatest eclipse)
    lunar eclipses   the point with the Moon overhead at greatest eclipse
    (transits        transit.py: the point with the Sun overhead at greatest transit)

Found from the Earth's centre with the Moon's disk widened by the Earth's radius (the shadow cylinder or cone touches the
Earth), then solved at that point with the site machinery, without the altitude and Sun limits (as the asteroid search's
earth scope): the D/R times, altitudes and the Sun there; the world map shows where else.

Import-safe: SPICE and the catalog are passed in.
"""
import math

import numpy as np

from pysyzygos import lunar

from pysyzygos.earth import A_KM as EARTH_R_KM   # WGS84 equatorial radius, km (earth.py)
WINDOW_S = 6 * 3600.0          # the site solve looks this far around the geocentric time


from pysyzygos.observer import Centre as GeoObserver     # the Earth's centre (observer.py)


# Math: ME.1 (slide ME): the event's best point on the Earth.
def ground_point(spice, P, w, et):
    """(lat, lon) WGS84 where the line through P (geocentric J2000, km) along -w (w: unit vector towards the background
    body) meets the Earth; where it misses, the Earth's point nearest it.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    P: (3,) float, km, a point on the line (geocentric J2000: the front body)
    w: (3,) float, J2000 unit vector toward the background body
    et: float, ET (TDB seconds past J2000)
    Returns: (lat, lon) floats, deg (WGS84 geodetic, east +)
    """
    from pysyzygos import earth
    R = np.asarray(spice.pxform("J2000", "ITRF93", float(et)), float)
    P, w = np.asarray(P, float), lunar.unit(w)
    try:
        p = np.asarray(spice.surfpt(R @ P, R @ -w, earth.A_KM, earth.A_KM, earth.C_KM), float)
    except Exception:                                    # noqa: BLE001 (SpiceyPy NotFoundError: the line misses)
        q = P - float(P @ w) * w                         # the line's point nearest the Earth's centre
        p = R @ q
    lon, lat, _ = spice.recgeo(p, earth.A_KM, earth.F)
    return math.degrees(lat), math.degrees(lon)


def site_at(spice, lat, lon):
    """An observer at a ground point, named by geo.earth_site ('lat N, lon E' + ' (ocean)').

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    lat, lon: float, deg
    Returns: (lunar.SiteObserver, site dict(name, lat, lon, ...))
    """
    from pysyzygos import geo
    s = geo.earth_site(lat, lon)
    return lunar.SiteObserver(spice, lat, lon, 0.0, name=s["name"]), s


def _mark(ev, obs, site, et_geo, span=None):
    """Tag an event as one seen anywhere on Earth: its observer, site name and point.

    ev: event dict (changed in place)
    obs: lunar.SiteObserver at the point
    site: dict(name, lat, lon)
    et_geo: float, ET (TDB seconds past J2000) of the geocentric event
    span: (start, end) ISO UTC str or None
    Returns: dict, ev
    """
    ev["obs"], ev["site_name"] = obs, site["name"]
    ev["earth"] = dict(lat=site["lat"], lon=site["lon"], geo_utc=obs.spice.et2utc(et_geo, "ISOC", 0),
                       span=span or ("", ""))
    return ev


def _no_limits(limits):
    """The limits without the site's altitude, Sun and daylight cuts (the point is chosen for the event).

    limits: dict of the Moon limits (lunar.limits_from_config)
    Returns: dict
    """
    return dict(limits, moon_min_alt=-90.0, moon_max_sun_alt=90.0, moon_daylight_mag=99.0)


# ----------------------------------------------------------------------------------------------- stars
def stars(spice, cat, et0, et1, limits, heights=None, log=print, n_stars=None):
    """Occultations of catalog stars (G <= the limits') seen anywhere on Earth.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    cat: starcat.StarCatalog
    et0, et1: float, ET (TDB seconds past J2000), the window
    limits: dict of the Moon limits (lunar.limits_from_config)
    heights: limb.Heights or None (smooth limb)
    log: callable(str), progress lines
    n_stars: list or None; gets the number of stars near the path
    Returns: list of event dicts (lunar.star_event's + _mark's fields)
    """
    from pysyzygos import astrometry, corridor
    geo = GeoObserver(spice)
    lim = _no_limits(limits)
    gmax = max(limits["moon_gmax"], limits["moon_bright_gmax"])
    ets, M = lunar.track(geo, et0, et1)
    U = lunar.unit(M)
    r_cand = lunar.LIMB_RADIUS_KM + 11.0 + EARTH_R_KM            # the shadow cylinder touching the Earth
    a = np.arcsin(r_cand / np.linalg.norm(M, axis=1))
    rate = np.arccos(np.clip(np.sum(U[:-1] * U[1:], axis=1), -1, 1)).max() / lunar.STEP_S
    jyear = 2000.0 + (0.5 * (et0 + et1)) / (365.25 * 86400.0)
    rows = lunar.star_list(cat, U, math.degrees(a.max()) + lunar.PAD_DEG, gmax, jyear, log=log)
    log(f"Moon anywhere on Earth: {len(rows)} stars with G <= {gmax:g} near its path")
    if n_stars is not None:
        n_stars.append(len(rows))
    if not len(rows):
        return []
    S = corridor._unit(*lunar.linear_place(rows, jyear))
    cand_i, cand_k = lunar.approach(U, a, S, lunar.STEP_S, rate)
    events = []
    for i, ki in zip(cand_i, cand_k):
        et_g = float(ets[ki])
        if et_g < et0 - lunar.STEP_S or et_g > et1 + lunar.STEP_S:
            continue
        row = rows.iloc[[i]]
        ra, dec = lunar.place(row, spice.et2utc(et_g, "ISOC", 3))
        s, corr = astrometry.corrected_star_dir(spice, corridor._unit(ra, dec),
                                                float(row["parallax"].fillna(0).iloc[0]), et_g, lunar.MOON)
        et_ca, d_min = lunar.closest(geo, s, et_g, 1.5 * lunar.STEP_S)
        if d_min > r_cand:
            continue
        span = lunar.contacts(geo, s, et_ca, d_min, r_cand)
        lat, lon = ground_point(spice, geo.target(lunar.MOON, et_ca), s, et_ca)
        obs, site = site_at(spice, lat, lon)
        et2, d2 = lunar.closest(obs, s, et_ca, WINDOW_S / 4)
        ev = lunar.star_event(spice, obs, row, ra, dec, s, corr, et2, d2, lim, heights, keep_all=True)
        if ev is None:                                   # (only near the Earth's edge: no full D/R at that point)
            continue
        utc = lambda t: spice.et2utc(t, "ISOC", 0) if t else ""
        events.append(_mark(ev, obs, site, et_ca, (utc(span[0]), utc(span[1])) if span else None))
    log(f"Moon anywhere on Earth: {len(events)} star occultations")
    return events


# ----------------------------------------------------------------------------------------------- planets
def planets(spice, et0, et1, limits, cache_dir, folder=".", heights=None, log=print, warnings=None):
    """Occultations of the planets and their larger moons seen anywhere on Earth.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the window
    limits: dict of the Moon limits (lunar.limits_from_config)
    cache_dir: str, the ephemeris cache folder
    folder: str, the kernel folder
    heights: limb.Heights or None
    log: callable(str), progress lines
    warnings: list or None
    Returns: list of event dicts
    """
    from pysyzygos import moonbodies as B
    geo = GeoObserver(spice)
    lim = _no_limits(limits)
    events = []
    for system, et_geo in B.scan(spice, et0, et1):
        centre = B.INNER[f"P:{system.capitalize()}"]["spice"] if system in ("mercury", "venus") else B.BARY[system]
        et_ca, sep = B.closest(geo, centre, et_geo, 3 * 3600.0)
        Mv = geo.target(lunar.MOON, et_ca)
        orbit = 0.0 if system in ("mercury", "venus", "mars") else 4.0e6
        dist = float(np.linalg.norm(geo.target(centre, et_ca)))
        if sep * float(np.linalg.norm(Mv)) > lunar.LIMB_RADIUS_KM + EARTH_R_KM + orbit * float(np.linalg.norm(Mv)) / dist:
            continue
        w = lunar.unit(geo.target(centre, et_ca) - Mv)
        lat, lon = ground_point(spice, Mv, w, et_ca)
        obs, site = site_at(spice, lat, lon)
        found = B.search(spice, obs, max(et0, et_ca - WINDOW_S), min(et1, et_ca + WINDOW_S), lim, cache_dir, folder,
                         log=lambda *a: None, keep_all=True, warnings=warnings, heights=heights)
        for ev in found:
            if not any(e["name"] == ev["name"] and abs(e["et_ca"] - ev["et_ca"]) < 3600 for e in events):
                events.append(_mark(ev, obs, site, et_ca))
    log(f"Moon anywhere on Earth: {len(events)} occultations of planets and their moons")
    return events


# ----------------------------------------------------------------------------------------------- eclipses
def solar_eclipses(spice, et0, et1, r_sun, log=print):
    """Solar eclipses (all of them: each is seen somewhere), at the point of greatest eclipse.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the window
    r_sun: float, km, the Sun's radius
    log: callable(str), progress lines
    Returns: list of event dicts
    """
    from scipy.optimize import minimize_scalar
    from pysyzygos import eclipse as E
    geo = GeoObserver(spice)
    events = []
    for et_g in E.new_moons(spice, et0, et1):
        def axis_dist(t):
            Mv, Sv = geo.target(lunar.MOON, t), geo.target(E.SUN, t)
            w = lunar.unit(Sv - Mv)
            return float(np.linalg.norm(Mv - float(Mv @ w) * w))
        r = minimize_scalar(axis_dist, bounds=(et_g - 4 * 3600.0, et_g + 4 * 3600.0), method="bounded",
                            options={"xatol": 1.0})
        t = float(r.x)
        if r.fun > EARTH_R_KM + 7000.0:                  # (the penumbra's radius at the Earth: ~3,600-3,700 km)
            continue
        Mv = geo.target(lunar.MOON, t)
        lat, lon = ground_point(spice, Mv, lunar.unit(geo.target(E.SUN, t) - Mv), t)
        obs, site = site_at(spice, lat, lon)
        for ev in E.search(spice, obs, t - WINDOW_S, t + WINDOW_S, r_sun, keep_all=True, log=lambda *a: None):
            events.append(_mark(ev, obs, site, t))
    log(f"Moon anywhere on Earth: {len(events)} solar eclipses")
    return events


def lunar_eclipses(spice, et0, et1, r_sun=None, penumbral=True, log=print):
    """Lunar eclipses, at the point with the Moon overhead at greatest eclipse.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the window
    r_sun: float or None, km
    penumbral: bool, include penumbral-only eclipses
    log: callable(str), progress lines
    Returns: list of event dicts
    """
    from pysyzygos import lunareclipse as LE
    geo = GeoObserver(spice)
    events = []
    for et_g in LE.full_moons(spice, et0, et1):
        sol = LE.solve(spice, et_g, r_sun)
        if sol is None or sol["p4"] < et0 or sol["p1"] > et1 or (not penumbral and sol["type"] == "penumbral"):
            continue
        Mv = geo.target(lunar.MOON, sol["max"])
        lat, lon = ground_point(spice, Mv, lunar.unit(Mv), sol["max"])
        obs, site = site_at(spice, lat, lon)
        ev = LE.event(obs, spice, sol)
        events.append(_mark(ev, obs, site, sol["max"], (ev["leclipse"]["times"]["p1"][:19], ev["leclipse"]["times"]["p4"][:19])))
    log(f"Moon anywhere on Earth: {len(events)} lunar eclipses")
    return events
