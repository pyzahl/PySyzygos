"""Transits of Mercury and Venus across the Sun (Planets & Moons tab "Transits of the Sun", `pysyzygos transits`):
the planet's disk in front of the Sun's, solved as moonbodies.py's two disks with the planet in front:

    C1, C4  (the planet's disk first / last touches the Sun's)   sep = rho_sun + rho_planet
    C2, C3  (fully on the disk / starts to leave it)             sep = rho_sun - rho_planet

seen from the site (light times from there) and from the Earth's centre (the geocentric times of published tables).
Greatest transit: the smallest separation of the centres. Sun: the setting sun_radius_arcsec at 1 AU (959.63" as in
eclipse.py), the planets' equatorial radii (pck). Not modelled: the black drop, the planets' atmospheres (Venus' ring
of light at C1/C2), refraction.

A search over decades takes seconds: transits happen only near inferior conjunction while the planet is near its
node (Mercury in May and November, Venus in June and December, in pairs a century apart).

Import-safe: SPICE is passed in.
"""
import math
import os
import sys
import time

import numpy as np

from pysyzygos import eclipse as E, lunar, moonbodies as B
from pysyzygos.version import __version__

PLANETS = {"P:Mercury": dict(name="Mercury", spice="MERCURY", naif=199),
           "P:Venus": dict(name="Venus", spice="VENUS", naif=299)}
# seen from Mars also the Earth and its Moon (a pair crossing the Sun; next 2084 Nov 10)
MARS_PLANETS = {**PLANETS, "P:Earth": dict(name="Earth", spice="EARTH", naif=399),
                "L:Moon": dict(name="Moon", spice="MOON", naif=301)}
from pysyzygos.constants import TRANSIT_FROM_MARS_MAX_S as MARS_MAX_S   # (constants.py)
SUN = "SUN"
SCAN_STEP_S = 43200.0          # geocentric scan of the planet's distance from the Sun (Mercury: ~2 deg per step)
from pysyzygos.constants import TRANSIT_NEAR_DEG as NEAR_DEG   # (constants.py)
from pysyzygos.constants import TRANSIT_MAX_S as MAX_S   # (constants.py)
SEEN_STEP_S = 300.0            # the Sun's altitude during the transit is sampled this often
LIST, CSV, HTML = "transits", "transits_log.csv", "transits_report.html"
SAFETY = E.SAFETY


from pysyzygos.observer import Centre as GeoObserver     # the Earth's centre (published tables' times)


def front(target):
    """The body in front of the Sun: Mercury, Venus (PLANETS), from a Mars site also the Earth and the Moon
    (MARS_PLANETS) or Phobos and Deimos (mars.MOONS).

    target: str, the body in front ('P:Mercury', 'P:Venus', 'P:Earth', 'L:Moon', 'M:Phobos', 'M:Deimos')
    Returns: dict(name, spice, naif, ...)
    """
    if target in MARS_PLANETS:
        return MARS_PLANETS[target]
    from pysyzygos import mars
    return mars.MOONS[target]


def pole_of(obs, et):
    """The north pole of the observer's sky pictures and position angles: Mars' for a Mars site, else None (the
    celestial pole).

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    et: float, ET (TDB seconds past J2000)
    Returns: (3,) float J2000 unit vector, or None
    """
    return obs.pole(et) if hasattr(obs, "pole") else None


def radius_km(spice, target):
    """Equatorial radius (km) of the body in front (pck RADII).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    target: str, the body in front ('P:Mercury', 'P:Venus', 'P:Earth', 'L:Moon', 'M:Phobos', 'M:Deimos')
    Returns: float, km
    """
    return float(spice.bodvcd(front(target)["naif"], "RADII", 3)[1][0])


# Math: TR.1 (slide TR): the planet's closest geocentric approaches to the Sun's centre.
def conjunctions(spice, et0, et1, target, center="EARTH", max_s=MAX_S):
    """[(et, separation deg)]: the planet's closest approaches to the Sun's centre within NEAR_DEG, seen from the
    centre of the observer's body (the Earth, or Mars).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the window
    target: str, the body in front ('P:Mercury', 'P:Venus', 'P:Earth', 'L:Moon', 'M:Phobos', 'M:Deimos')
    center: str, SPICE name of the observer's body
    max_s: float, s, the longest transit (pads the window)
    Returns: list of (et float ET, separation float deg)
    """
    from scipy.optimize import minimize_scalar
    n = front(target)["spice"]
    ets = np.arange(et0 - 2 * SCAN_STEP_S - 0.5 * max_s, et1 + 2 * SCAN_STEP_S + 0.5 * max_s, SCAN_STEP_S)
    pos = lambda name: lunar.unit(np.array([np.asarray(spice.spkpos(name, float(t), "J2000", "CN", center)[0], float)
                                            for t in ets]))
    a = np.degrees(np.arccos(np.clip(np.sum(pos(n) * pos(SUN), axis=1), -1, 1)))
    out = []
    for i in np.flatnonzero((a[1:-1] <= a[:-2]) & (a[1:-1] < a[2:]) & (a[1:-1] < 6.0)) + 1:
        geo = GeoObserver(spice, center.lower())
        f = lambda t: B.separation(geo.target(n, t), geo.target(SUN, t))
        r = minimize_scalar(f, bounds=(float(ets[i - 1]), float(ets[i + 1])), method="bounded", options={"xatol": 1.0})
        in_front = np.linalg.norm(geo.target(n, r.x)) < np.linalg.norm(geo.target(SUN, r.x))   # (not behind the Sun)
        if math.degrees(r.fun) < NEAR_DEG and in_front:
            out.append((float(r.x), math.degrees(float(r.fun))))
    return out


# Math: TR.2 (slide TR): the four contacts with the planet in front.
def solve(obs, target, et_guess, r_sun, r_planet, max_s=MAX_S):
    """moonbodies.solve with the planet in front of the Sun: c1..c4, et_ca, sep, rho_moon (= the planet's),
    rho_target (= the Sun's); type 'annular' = a full transit (C2/C3), 'partial' = the planet only touches the edge.

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    target: str, the body in front ('P:Mercury', 'P:Venus', 'P:Earth', 'L:Moon', 'M:Phobos', 'M:Deimos')
    et_guess: float, ET (TDB seconds past J2000)
    r_sun: float, km, the Sun's radius
    r_planet: float, km, the front body's radius
    max_s: float, s, the farthest contact searched
    Returns: dict of moonbodies.solve, or None
    """
    return B.solve(obs, SUN, r_sun, et_guess, 3 * 3600.0, moon_km=r_planet, front=front(target)["spice"], max_s=max_s)


# Math: TR.3 (slide TR): where on the Sun's disk: P from its north, V from its top.
def on_disk(obs, target, et, r_sun):
    """The planet relative to the Sun's centre at et: x (east), y (north) in solar radii, P and V (deg), the Sun's
    altitude and azimuth.

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    target: str, the body in front ('P:Mercury', 'P:Venus', 'P:Earth', 'L:Moon', 'M:Phobos', 'M:Deimos')
    et: float, ET (TDB seconds past J2000)
    r_sun: float, km, the Sun's radius
    Returns: dict(x, y solar radii, P, V deg, alt, az deg)
    """
    T, S = obs.target(front(target)["spice"], et), obs.target(SUN, et)
    pole = pole_of(obs, et)
    n, e = lunar.sky_axes(S, pole)
    rs = B.ang_radius(r_sun, S)
    d = lunar.unit(T) - lunar.unit(S)
    x, y = float(d @ e) / rs, float(d @ n) / rs
    p = math.degrees(math.atan2(x, y)) % 360.0
    out = dict(x=x, y=y, pa=p)
    if hasattr(obs, "alt_az"):
        zen = obs._rot(et) @ obs.up_itrf
        u = lunar.unit(S)
        q = lunar.position_angle(S, zen - np.dot(zen, u) * u, pole)
        out["v"] = (p - q) % 360.0
        out["alt"], out["az"] = obs.alt_az(et, S)
    return out


def seen(obs, sol, step_s=SEEN_STEP_S):
    """(part of the transit with the Sun's centre above the horizon 0..1, the Sun's highest altitude then).

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    sol: dict of solve (moonbodies.solve's: et_ca, c1..c4, sep, rho_moon, rho_target, type)
    step_s: float, s, sample step
    Returns: (part float 0..1, highest altitude float deg)
    """
    ts = np.arange(sol["c1"], sol["c4"] + 1e-6, step_s)
    alts = np.array([obs.alt_az(t, obs.target(SUN, t))[0] for t in ts])
    return float((alts > 0).mean()), float(alts.max())


def event(obs, spice, target, sol, r_sun, r_planet, geo_sol=None):
    """The transit as an event of lunar.search's kind (D = C1, R = C4; for lunar.record and the Moon layout), with
    ev['body'] (moonbodies') and ev['transit'].

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    target: str, the body in front ('P:Mercury', 'P:Venus', 'P:Earth', 'L:Moon', 'M:Phobos', 'M:Deimos')
    sol: dict of solve (moonbodies.solve's: et_ca, c1..c4, sep, rho_moon, rho_target, type)
    r_sun: float, km, the Sun's radius
    r_planet: float, km
    geo_sol: dict of solve for the Earth's center, or None (the geocentric contacts of published tables)
    Returns: event dict (lunar.star_event's keys, 'body', 'transit')
    """
    utc = lambda t: "" if t is None else spice.et2utc(t, "ISOC", 2)
    sname = front(target)["spice"]
    part, top = seen(obs, sol)
    mx = on_disk(obs, target, sol["et_ca"], r_sun)
    ev = dict(star=0, name=front(target)["name"],
              g=(B.magnitude(spice, target, sol["et_ca"]) if target in PLANETS and getattr(obs, "body", "earth") == "earth"
                 else 0.0), kind=0,
              star_source="JPL", hip=0, star_sigma_mas=None, bp_rp=None, parallax_mas=0.0, corr_parallax_mas=0.0,
              corr_deflection_mas=0.0, et_ca=sol["et_ca"], profile="", s=None, graze=False, crossings=[], waxing=False,
              miss_km=0.0, limb_dist_km=0.0)
    ev["body"] = dict(target=target, spice=sname, type="transit" if sol["c2"] is not None else "partial",
                      diam_arcsec=2 * math.degrees(sol["rho_moon"]) * 3600.0, r_km=r_planet, coverage=0.0,
                      max_utc=utc(sol["et_ca"]),
                      **{k: (sol[k], utc(sol[k])) for k in ("c1", "c2", "c3", "c4", "mid_d", "mid_r")})
    ev["transit"] = dict(sep_arcsec=math.degrees(sol["sep"]) * 3600.0, sun_arcsec=math.degrees(sol["rho_target"]) * 3600.0,
                         seen=part, top_alt=top, max_alt=mx["alt"], max_az=mx["az"], r_sun=r_sun,
                         duration_s=sol["c4"] - sol["c1"],
                         geo={k: utc(geo_sol[k]) for k in ("c1", "c2", "et_ca", "c3", "c4")} if geo_sol else {},
                         geo_sep_arcsec=math.degrees(geo_sol["sep"]) * 3600.0 if geo_sol else None)
    for tag, k in (("D", "c1"), ("R", "c4")):
        c = on_disk(obs, target, sol[k], r_sun)
        T = obs.target(sname, sol[k])
        ev[tag] = dict(et=sol[k], utc=utc(sol[k]), pa=c["pa"], v=c["v"], alt=c["alt"], az=c["az"], sun_alt=c["alt"],
                       ca=0.0, cusp="", limb="", elong=0.0, illum=0.0, vn_kms=0.0,
                       dist_km=float(np.linalg.norm(T)), visible=c["alt"] > 0)
    B.set_place(ev, obs, sname)
    return ev


def search(spice, obs, et0, et1, r_sun=None, keep_all=False, targets=tuple(PLANETS), log=print, earth=False,
           center="EARTH", max_s=MAX_S):
    """Transits of Mercury and Venus at obs in [et0, et1]: only those with some of them above the horizon unless
    keep_all; sorted by C1. earth: every transit, each at the point with the Sun overhead at greatest transit
    (ev['obs'], ev['site_name'], ev['earth']; obs unused).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    et0, et1: float, ET (TDB seconds past J2000), the window
    r_sun: float or None, km (None: eclipse.sun_radius_km())
    keep_all: bool, also transits below the horizon
    targets: iterable of str, front bodies (PLANETS keys; Mars: MARS_PLANETS)
    log: callable(str), progress lines
    earth: bool, anywhere on Earth
    center: str, SPICE name of the observer's body
    max_s: float, s, the longest transit
    Returns: list of event dicts
    """
    r_sun = r_sun or E.sun_radius_km()
    geo = GeoObserver(spice, center.lower())            # the body's centre: the published tables' times
    out = []
    for target in targets:
        r_p = radius_km(spice, target)
        for et_g, _sep in conjunctions(spice, et0, et1, target, center, max_s):
            site = None
            if earth:                                    # the Sun overhead at the geocentric greatest transit
                from pysyzygos import moonearth
                g = solve(geo, target, et_g, r_sun, r_p)
                if g is None:
                    continue
                Sv = geo.target(SUN, g["et_ca"])
                obs, site = moonearth.site_at(spice, *moonearth.ground_point(spice, Sv, lunar.unit(Sv), g["et_ca"]))
            sol = solve(obs, target, et_g, r_sun, r_p, max_s)
            if sol is None or sol["c4"] < et0 or sol["c1"] > et1:
                continue
            ev = event(obs, spice, target, sol, r_sun, r_p, solve(geo, target, et_g, r_sun, r_p, max_s))
            if site:
                ev.update(obs=obs, site_name=site["name"], earth=dict(lat=site["lat"], lon=site["lon"],
                                                                      geo_utc=ev["transit"]["geo"].get("et_ca", "")[:19],
                                                                      span=(ev["transit"]["geo"].get("c1", "")[:19],
                                                                            ev["transit"]["geo"].get("c4", "")[:19])))
            if keep_all or earth or ev["transit"]["seen"] > 0:
                out.append(ev)
    out.sort(key=lambda e: e["D"]["et"])
    log(f"transits: {len(out)} " + ("anywhere on Earth" if earth else "at the site"))
    return out


def record_fields(ev):
    """The extra record fields of a transit (lunar.record adds them at the end; target and kind are the planet's).

    ev: event dict
    Returns: dict ({} without ev['transit'])
    """
    t = ev.get("transit")
    if not t:
        return {}
    r = lambda v, n: None if v is None else round(v, n)
    b = ev["body"]
    return dict(target_id=b["target"], target_name=ev["name"], kind="transit",
                transit_sep_arcsec=r(t["sep_arcsec"], 2), transit_sun_arcsec=r(t["sun_arcsec"], 2),
                transit_seen=r(t["seen"], 3), transit_top_alt=r(t["top_alt"], 2), transit_max_alt=r(t["max_alt"], 2),
                transit_max_az=r(t["max_az"], 2), transit_duration_s=r(t["duration_s"], 1),
                geo_c1_utc=t["geo"].get("c1", ""), geo_c2_utc=t["geo"].get("c2", ""), geo_max_utc=t["geo"].get("et_ca", ""),
                geo_c3_utc=t["geo"].get("c3", ""), geo_c4_utc=t["geo"].get("c4", ""),
                geo_sep_arcsec=r(t["geo_sep_arcsec"], 2), d_v=r(ev["D"]["v"], 1), r_v=r(ev["R"]["v"], 1),
                **_mars_fields(ev))


def _mars_fields(ev):
    """The Mars-time record fields of a transit seen from Mars (mars.record_fields), {} otherwise.

    ev: event dict
    Returns: dict
    """
    if not ev.get("mars"):
        return {}
    from pysyzygos import mars
    return mars.record_fields(ev)


# ----------------------------------------------------------------------------------------------- the picture
def track(obs, spice, ev, n=200):
    """Numbers for `track_svg`: the planet's path across the Sun (solar radii, x east, y north), the contacts, hour
    marks, the Sun's altitude along it.

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    ev: event dict of event()
    n: int, path points
    Returns: dict (name, date, site, x, y, alt lists, marks, views, companion, contacts table, ...)
    """
    b, t = ev["body"], ev["transit"]
    target, r_sun = b["target"], t["r_sun"]
    t0, t1 = b["c1"][0], b["c4"][0]
    ts = np.linspace(t0, t1, n)
    pts = [on_disk(obs, target, x, r_sun) for x in ts]
    step = next((x for x in (3600.0, 600.0, 60.0, 10.0, 5.0, 2.0, 1.0) if (t1 - t0) / x >= 3), 1.0)   # marks: >= 3
    if ev.get("mars"):                                   # Mars: whole seconds of the local mean solar time
        from pysyzygos import mars
        l0 = mars.lmst_h(spice, t0, obs.lon) * 3600.0
        first = math.ceil(l0 / step) * step
        tick = [(t0 + (x - l0) * mars.MARS_S, mars.hms(x / 3600.0)[:5 if step >= 60 else 8])
                for x in np.arange(first, first + (t1 - t0) / mars.MARS_S + step, step)]
    else:                                                # whole UTC steps (TAI-UTC is whole seconds)
        first = math.ceil(float(spice.unitim(t0, "TDB", "TAI")) / step) * step
        first = t0 + (first - float(spice.unitim(t0, "TDB", "TAI")))
        tick = [(h, spice.et2utc(h, "ISOC", 0)[11:16 if step >= 60 else 19]) for h in np.arange(first, t1, step)]
    marks = []
    contacts = [b[k][0] for k in ("c1", "c2", "c3", "c4") if b[k][0] is not None]
    for h, label in tick:
        if h >= t1 or min(abs(h - x) for x in contacts) < 0.25 * step:   # (its label would cover a contact's)
            continue
        c = on_disk(obs, target, h, r_sun)
        marks.append(dict(x=c["x"], y=c["y"], label=label))
    keys = [k for k in ("c1", "c2", "max", "c3", "c4") if k == "max" or b[k][0] is not None]
    views = []
    for k in keys:
        et = ev["et_ca"] if k == "max" else b[k][0]
        c = on_disk(obs, target, et, r_sun)
        mt = ev.get("mars")
        views.append(dict(label=k.upper() if k != "max" else "greatest",
                          time=(mt["lmst"] if k == "max" else mt["contacts"][k]) if mt else
                          spice.et2utc(et, "ISOC", 1 if t1 - t0 < 600 else 0)[11:],
                          **{q: c[q] for q in ("x", "y", "pa", "v", "alt")}))
    S = obs.target(SUN, ev["et_ca"])
    zen = obs._rot(ev["et_ca"]) @ obs.up_itrf
    pole = pole_of(obs, ev["et_ca"])
    n_, e_ = lunar.sky_axes(S, pole)
    sun_z = np.asarray(spice.pxform("IAU_SUN", "J2000", float(ev["et_ca"])), float)[:, 2]
    return dict(name=ev["name"], date=f"Mars Sol Date {ev['mars']['sol_date']}" if ev.get("mars") else b["c1"][1][:10], site=getattr(obs, "name", ""), ratio=t["sun_arcsec"] and
                b["diam_arcsec"] / 2 / t["sun_arcsec"], diam=b["diam_arcsec"], sep=t["sep_arcsec"],
                sun_arcsec=t["sun_arcsec"], type=b["type"], duration_s=t["duration_s"], seen=t["seen"],
                x=[p["x"] for p in pts], y=[p["y"] for p in pts], alt=[p["alt"] for p in pts], marks=marks, views=views,
                zen=math.atan2(float(zen @ e_), float(zen @ n_)), axis=lunar.position_angle(S, sun_z, pole),
                geo={} if ev.get("mars") else t["geo"],      # (from Mars: Mars time only, no UTC table)
                companion=_companion(obs, spice, target, ts, views, ev, r_sun),
                mars=ev.get("mars"))


PAIRS = {"P:Earth": "L:Moon", "L:Moon": "P:Earth"}      # seen from Mars the Earth and the Moon cross together


def _companion(obs, spice, target, ts, views, ev, r_sun):
    """The Earth's Moon beside the Earth (and the Earth beside the Moon) in the picture: its path over the same span
    (solar radii) where on or near the Sun, its disk at the contacts; None for other bodies.

    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    target: str, the body in front ('P:Mercury', 'P:Venus', 'P:Earth', 'L:Moon', 'M:Phobos', 'M:Deimos')
    ts: (n,) float, ET of the path points
    views: list of dict, track()'s contact views
    ev: event dict
    r_sun: float, km, the Sun's radius
    Returns: dict(name, ratio, x, y, at, ...) or None
    """
    other = PAIRS.get(target)
    if not other:
        return None
    pts = [on_disk(obs, other, x, r_sun) for x in ts]
    r = radius_km(spice, other)
    T = obs.target(front(other)["spice"], ev["et_ca"])
    ratio = math.asin(min(1.0, r / float(np.linalg.norm(T)))) / math.radians(ev["transit"]["sun_arcsec"] / 3600.0)
    b = ev["body"]
    at = [on_disk(obs, other, b[k][0] if k != "max" else ev["et_ca"], r_sun)
          for k in ("c1", "c2", "max", "c3", "c4") if k == "max" or b[k][0] is not None]
    return dict(name=front(other)["name"], ratio=ratio, x=[p["x"] for p in pts], y=[p["y"] for p in pts],
                at=[(p["x"], p["y"]) for p in at])


def _hm(s):
    """A duration as 'H h MM min'.

    s: int, s
    Returns: str
    """
    s = int(round(s))
    return f"{s // 3600} h {s % 3600 // 60:02d} min"


def track_svg(d):
    """SVG of a transit at a site: the Sun (north up, east left) with the planet's path, its disk at true size at the
    contacts and the greatest transit, hour marks; the part with the Sun below the horizon greyed; a table of the
    contacts (site and geocentric).

    d: dict of track()
    Returns: str (SVG)
    """
    W, H, R = 900, 590, 210.0
    cx, cy = 260.0, 330.0
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;")
    X, Y = lambda x: cx - x * R, lambda y: cy - y * R
    pr = max(d["ratio"] * R, 1.0)
    big = d["ratio"] > 0.15                                       # Phobos from Mars: about half the Sun
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="system-ui,sans-serif"><defs><radialGradient id="sun"><stop offset="0" stop-color="#fde68a"/>'
         f'<stop offset="0.75" stop-color="#fbbf24"/><stop offset="1" stop-color="#d97706"/></radialGradient></defs>'
         f'<rect width="{W}" height="{H}" fill="#0b1020"/>',
         f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#sun)"/>']
    halo = 'stroke="#0b1020" stroke-width="3" stroke-linejoin="round" paint-order="stroke"'   # (readable over the disks)
    top = [f'<text x="14" y="24" fill="#e5e7eb" font-size="15" font-weight="600" {halo}>Transit of {esc(d["name"])} {d["date"]} · '
         f'{esc(d["site"])} · ' + ('local mean solar time' if d.get("mars") else 'UT') + '</text>',
         f'<text x="14" y="44" fill="#9ca3af" font-size="12" {halo}>{esc(d["name"])} {d["diam"]:.1f}″ on the Sun\'s '
         f'{2 * d["sun_arcsec"]:.0f}″ · {_hm(d["duration_s"]) if d["duration_s"] >= 600 else "%.1f s" % d["duration_s"]} from C1 to C4 · closest {d["sep"]:.0f}″ from the centre'
         + (f" · {100 * d['seen']:.0f}% of it with the Sun up" if d["seen"] < 0.999 else "") + '</text>',
         (f'<text x="14" y="62" fill="#9ca3af" font-size="11" {halo}>Greatest transit: LMST {d["mars"]["lmst"]}, LTST '
          f'{d["mars"]["ltst"]}, MTC {d["mars"]["mtc"]}'
          + (f' · mission sol {d["mars"]["sol"]}' if d["mars"].get("sol") is not None else '')
          + '</text>' if d.get("mars") else
          f'<text x="14" y="62" fill="#fbbf24" font-size="11" {halo}>{SAFETY}</text>')]   # drawn last: on top
    ax = math.radians(d["axis"])                                    # the Sun's rotation axis, dotted
    o.append(f'<line x1="{cx + math.sin(ax) * R * 1.06:.1f}" y1="{cy - math.cos(ax) * R * 1.06:.1f}" '
             f'x2="{cx - math.sin(ax) * R * 1.06:.1f}" y2="{cy + math.cos(ax) * R * 1.06:.1f}" stroke="#92400e" '
             f'stroke-dasharray="2 4" opacity="0.8"/>')
    up = [a > 0 for a in d["alt"]]
    for i in range(len(d["x"]) - 1):                                 # the path: solid with the Sun up, faint below
        o.append(f'<line x1="{X(d["x"][i]):.1f}" y1="{Y(d["y"][i]):.1f}" x2="{X(d["x"][i + 1]):.1f}" '
                 f'y2="{Y(d["y"][i + 1]):.1f}" stroke="#1f2937" stroke-width="{1.6 if up[i] else 1}" '
                 f'opacity="{0.85 if up[i] else 0.3}"/>')
    cp = d.get("companion")
    if cp:                                                           # the Moon beside the Earth (seen from Mars)
        pts_ = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in zip(cp["x"], cp["y"]) if math.hypot(x, y) < 1.6)
        if pts_:
            o.append(f'<polyline points="{pts_}" fill="none" stroke="#64748b" stroke-width="1" stroke-dasharray="3 3"/>')
        for x, y in cp["at"]:
            if math.hypot(x, y) < 1.6:
                o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{max(cp["ratio"] * R, 2.5):.2f}" fill="#111827" '
                         f'stroke="#cbd5e1" stroke-width="1"/>')
        o.append(f'<text x="{W - 16}" y="{H - 48}" fill="#9ca3af" font-size="11" text-anchor="end">dashed and grey: '
                 f'{cp["name"]} at the same times</text>')
    for m in d["marks"]:
        o.append(f'<circle cx="{X(m["x"]):.1f}" cy="{Y(m["y"]):.1f}" r="2.2" fill="#1f2937"/><text x="{X(m["x"]):.1f}" '
                 f'y="{Y(m["y"]) - 7:.1f}" fill="#451a03" font-size="10" text-anchor="middle">{m["label"]}</text>')
    for v in d["views"]:
        px, py = X(v["x"]), Y(v["y"])
        if big and v["label"] != "greatest":            # (a large disk, Phobos: the contacts as outlines only)
            o.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{pr:.2f}" fill="none" stroke="#111827" stroke-width="1.2" '
                     f'stroke-dasharray="4 3"/>')
        else:
            o.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{pr:.2f}" fill="#000"/><circle cx="{px:.1f}" cy="{py:.1f}" '
                     f'r="{pr + 5:.1f}" fill="none" stroke="{"#f8fafc" if v["alt"] > 0 else "#6b7280"}" stroke-width="1"/>')
        rr = math.hypot(v["x"], v["y"]) or 1.0           # labels: C1/C4 outside the Sun, C2/C3 and greatest inside
        k = (R + 16) if v["label"] in ("C1", "C4") else (R - 18) if v["label"] in ("C2", "C3") else None
        lx, ly = (cx - v["x"] / rr * k, cy - v["y"] / rr * k + 4) if k else (px, py + pr + 18)
        if big and v["label"] in ("C2", "C3", "greatest"):   # (inside the large disks: below them)
            lx, ly = px, py + pr + 14
        o.append(f'<text x="{lx:.1f}" y="{ly:.1f}" fill="{"#f8fafc" if v["label"] in ("C1", "C4") else "#451a03"}" '
                 f'font-size="11" font-weight="600" text-anchor="middle">{v["label"]}</text>')
    zx, zy = -math.sin(d["zen"]), -math.cos(d["zen"])                # towards the zenith at the greatest transit
    o.append(f'<line x1="{cx + zx * (R + 4):.1f}" y1="{cy + zy * (R + 4):.1f}" x2="{cx + zx * (R + 18):.1f}" '
             f'y2="{cy + zy * (R + 18):.1f}" stroke="#38bdf8" stroke-width="2"/>'
             f'<text x="{cx}" y="{cy - R - 24}" fill="#9ca3af" font-size="11" text-anchor="middle">N</text>'
             f'<text x="{cx - R - 24}" y="{cy + 4}" fill="#9ca3af" font-size="11" text-anchor="middle">E</text>')
    tx, ty = 560, 110                                                # the contacts
    o.append(f'<text x="{tx}" y="{ty}" fill="#e5e7eb" font-size="12" font-weight="600">Contact</text>'
             f'<text x="{tx + 82}" y="{ty}" fill="#e5e7eb" font-size="12" font-weight="600">{"LMST" if d.get("mars") else "at the site"}</text>'
             f'<text x="{tx + 170}" y="{ty}" fill="#e5e7eb" font-size="12" font-weight="600">P · V</text>'
             f'<text x="{tx + 262}" y="{ty}" fill="#e5e7eb" font-size="12" font-weight="600">Sun</text>')
    gk = {"C1": "c1", "C2": "c2", "greatest": "et_ca", "C3": "c3", "C4": "c4"}
    for i, v in enumerate(d["views"]):
        y = ty + 22 + 20 * i
        down = v["alt"] <= 0
        o.append(f'<text x="{tx}" y="{y}" fill="#e5e7eb" font-size="12">{v["label"]}</text>'
                 f'<text x="{tx + 82}" y="{y}" fill="#e5e7eb" font-size="12">{v["time"]}</text>'
                 f'<text x="{tx + 170}" y="{y}" fill="#9ca3af" font-size="12">{v["pa"]:.0f}° · {v["v"]:.0f}°</text>'
                 f'<text x="{tx + 262}" y="{y}" fill="{"#f87171" if down else "#9ca3af"}" font-size="12">'
                 f'{"below" if down else "%.0f°" % v["alt"]}</text>')
    if d.get("geo"):
        y = ty + 40 + 20 * len(d["views"])
        o.append(f'<text x="{tx}" y="{y}" fill="#9ca3af" font-size="11">geocentric (published tables):</text>')
        for i, (lab, k) in enumerate(gk.items()):
            if d["geo"].get(k):
                o.append(f'<text x="{tx + 10}" y="{y + 18 + 16 * i}" fill="#9ca3af" font-size="11">{lab} '
                         f'{d["geo"][k][11:19]}</text>')
    north = "Mars' north" if d.get("mars") else "north"
    o.append(f'<text x="14" y="{H - 30}" fill="#9ca3af" font-size="11">{north} up, east left; {esc(d["name"])} at true size (ring '
             f'around it: white with the Sun up, grey below{"; dashed: at the contacts" if big else ""}); faint path: the Sun below the horizon</text>'
             f'<text x="14" y="{H - 14}" fill="#9ca3af" font-size="11">dotted: the Sun\'s axis; blue tick: towards the zenith '
             f'at the greatest transit; P from the Sun\'s north through east, V from its top</text></svg>')
    out = "".join(o)
    return out[:-len("</svg>")] + "".join(top) + "</svg>"   # the title lines on top of everything


# ----------------------------------------------------------------------------------------------- world map
MAP_GRID_DEG = 2.0


# Math: TR.4 (slide TR): where an event is seen: the body's altitude over its span, on a grid.
def alt_range(spice, body, t0, t1, grid_deg=MAP_GRID_DEG, step_s=600.0, parallax=False):
    """(lat, lon, lowest, highest altitude of the body's centre over [t0, t1]) on a grid; parallax: lower it by the
    body's horizontal parallax x cos(alt) (the Moon: ~1 deg).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    body: str, SPICE name ('SUN', 'MOON')
    t0, t1: float, ET (TDB seconds past J2000), the span
    grid_deg: float, deg, the map grid
    step_s: float, s, time step
    parallax: bool, lower by the horizontal parallax (the Moon)
    Returns: (lat (I,), lon (J,), lowest (I, J), highest (I, J)) float arrays, deg
    """
    lat = np.arange(-90.0, 90.0 + 1e-9, grid_deg)
    lon = np.arange(-180.0, 180.0 + 1e-9, grid_deg)
    LA, LO = np.meshgrid(np.radians(lat), np.radians(lon), indexing="ij")
    up = np.stack((np.cos(LA) * np.cos(LO), np.cos(LA) * np.sin(LO), np.sin(LA)), axis=-1)   # geodetic up (ITRF)
    lo, hi = np.full(LA.shape, 90.0), np.full(LA.shape, -90.0)
    for t in np.append(np.arange(t0, t1, step_s), t1):
        v = np.asarray(spice.spkpos(body, float(t), "J2000", "CN", "EARTH")[0], float)
        s_itrf = np.asarray(spice.pxform("J2000", "ITRF93", float(t)), float) @ lunar.unit(v)
        a = np.arcsin(np.clip(up @ s_itrf, -1, 1))
        if parallax:
            a = a - math.asin(E.EARTH_EQ_KM / float(np.linalg.norm(v))) * np.cos(a)
        a = np.degrees(a)
        lo, hi = np.minimum(lo, a), np.maximum(hi, a)
    return lat, lon, lo, hi


def areas_kml(spice, body, t0, t1, title, names, site=None, grid_deg=MAP_GRID_DEG, parallax=False):
    """KML of two areas: the body up during all of [t0, t1] (names[0]) and during part of it (names[1]).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    body: str, SPICE name
    t0, t1: float, ET (TDB seconds past J2000), the span
    title: str, the document's name
    names: (str, str), the two areas' names
    site: dict(name, lat, lon) or None
    grid_deg: float, deg
    parallax: bool
    Returns: str (KML)
    """
    from pysyzygos import moonmap as MM
    lat, lon, lo, hi = alt_range(spice, body, t0, t1, grid_deg, parallax=parallax)
    pm = []
    plat = np.concatenate(([lat[0] - 1e-6], lat, [lat[-1] + 1e-6]))
    plon = np.concatenate(([lon[0] - 1e-6], lon, [lon[-1] + 1e-6]))
    for name, col, f in ((names[1], "4038bdf8", hi), (names[0], "800b9ef5", lo)):
        f = np.where(np.abs(lat)[:, None] > 80.0, -1.0, f)
        for ring in MM.contours(np.pad(f, 1, constant_values=-1.0), plat, plon, 0.0):
            if len(ring) >= 4:
                pm.append(f'<Placemark><name>{name}</name><Style><LineStyle><width>0</width></LineStyle><PolyStyle>'
                          f'<color>{col}</color></PolyStyle></Style><Polygon><outerBoundaryIs><LinearRing><coordinates>'
                          f'{MM._coords(ring)}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>')
    if site:
        pm.append(f'<Placemark><name>Observer</name><description>{site.get("name", "")}</description><Point>'
                  f'<coordinates>{site["lon"]:.5f},{site["lat"]:.5f},0</coordinates></Point></Placemark>')
    return ('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f'<name>{title}</name>' + "".join(pm) + "</Document></kml>")


def kml(spice, ev, site=None, grid_deg=MAP_GRID_DEG):
    """The world map of a transit: where the Sun is up during all of it, and during part of it (geocentric C1..C4).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    ev: event dict (transit.geo c1, c4)
    site: dict(name, lat, lon) or None
    grid_deg: float, deg
    Returns: str (KML)
    """
    g = ev["transit"]["geo"]
    return areas_kml(spice, SUN, spice.str2et(g["c1"]), spice.str2et(g["c4"]),
                     f"Transit of {ev['name']} {ev['body']['c1'][1][:10]}",
                     ("Transit seen in full", "Transit seen in part"), site, grid_deg)


# ----------------------------------------------------------------------------------------------- the run
def summary(C, start, years, events, warnings, t0, r_arcsec):
    """The run summary of a transit search (db runs table, report header).

    C: the loaded config module (map_dir, site_name, LAT, LON, ...)
    start: str, window start (UTC, as given)
    years: float, window length
    events: list of event dicts
    warnings: list of str
    t0: float, time.time() at the start
    r_arcsec: float, arcsec, the Sun's radius at 1 AU used
    Returns: dict (kind 'transit', ...)
    """
    s = C.site
    return dict(kind="transit", version=__version__, run_utc=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
                window_start=start, window_days=round(years * 365.25, 1), window_years=years, events=len(events),
                hits=len(events), limits=dict(sun_radius_arcsec=r_arcsec),
                site=dict(name=C.site_name, lat=C.LAT, lon=C.LON, ele=C.ELE_MSL, geoid_m=C.GEOID_M,
                          ele_wgs84=C.ELE, ele_ref=s.get("ele_ref", ""), mpc_code=s.get("mpc_code", ""),
                          desc=s.get("desc", ""), body=s.get("body", "earth")),
                warnings=warnings, total_s=round(time.time() - t0, 1))


def write_files(spice, obs, events, C):
    """The track picture (D preview) and the world map of each transit into C.map_dir.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer (events with their own 'obs' use it)
    events: list of event dicts; ev['D']['preview'], ev['map_kml'], ev['global_utc'] set in place
    C: the loaded config module (map_dir, site_name, LAT, LON, ...)
    Returns: None
    """
    from pysyzygos import report
    os.makedirs(C.map_dir, exist_ok=True)
    for ev in events:
        o, sn = ev.get("obs") or obs, ev.get("site_name") or C.site_name
        site = dict(name=sn, lat=ev["earth"]["lat"], lon=ev["earth"]["lon"]) if ev.get("earth") else \
            dict(name=C.site_name, lat=C.LAT, lon=C.LON)
        stem = report.map_stem(ev["body"]["target"], ev["D"]["utc"], sn)
        files = [(os.path.join(C.map_dir, stem + "_transit.svg"), lambda: track_svg(track(o, spice, ev)))]
        if not ev.get("mars"):                           # (the world map: Earth sites only)
            files.append((os.path.join(C.map_dir, stem + "_transit_map.kml"), lambda: kml(spice, ev, site)))
        for path, text in files:
            try:
                body = text()
            except Exception as ex:                      # noqa: BLE001 (the transit without this file)
                print(f" --- {os.path.basename(path)}: {ex}")
                continue
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write(body)
            os.replace(path + ".tmp", path)
            if path.endswith(".svg"):
                ev["D"]["preview"] = path
            else:
                ev["map_kml"] = path
                g = ev["transit"]["geo"]
                ev["global_utc"] = (g.get("c1", "")[:19], g.get("c4", "")[:19])


def main(argv=None):
    """CLI: pysyzygos transits [--start --years --all --earth --add --no-save].

    argv: list of str or None (sys.argv[1:])
    Returns: int exit code (0 ok, 2 refused)
    """
    import argparse
    ap = argparse.ArgumentParser(prog="pysyzygos transits",
                                 description="Transits of Mercury and Venus across the Sun at the site")
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("--start", help="window start, YYYY-MM-DD (default: today)")
    ap.add_argument("--years", type=float, default=30.0)
    ap.add_argument("--site", help="site name in sites.py (default: the config's)")
    ap.add_argument("--all", action="store_true", help="also transits not seen from the site (the Sun down)")
    ap.add_argument("--add", action="store_true", help="add to the transits list (default: a fresh list)")
    ap.add_argument("--earth", action="store_true",
                    help="anywhere on Earth: every transit, each at the point with the Sun overhead at greatest transit")
    ap.add_argument("--no-save", action="store_true", help="only print")
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.site:
        os.environ["PYSYZYGOS_SITE"] = a.site
    from pysyzygos import config as C, screen, mars
    import spiceypy as spice
    screen.load_kernels(spice, ".")
    start = a.start or time.strftime("%Y-%m-%d", time.gmtime())
    et0 = spice.str2et(start.replace("T", " ") + " UTC")
    et1 = et0 + a.years * 365.25 * 86400.0
    if mars.is_mars(C.site):
        return main_mars(spice, C, a, start, et0, et1, t0)
    mars.refuse(C.site, "The transits search")                   # (in space: not yet)
    from pysyzygos import kernels
    ok, why = kernels.long_range_check(spice, ".", et0 - 86400.0, et1 + 86400.0)
    if not ok:
        print(f"Transits: no Earth orientation for all of it: {why}")
        return 2
    warnings_ = [why] if why else []
    if why:
        print("WARNING: " + why)
    r_arc = float(getattr(C, "sun_radius_arcsec", E.SUN_RADIUS_ARCSEC) or E.SUN_RADIUS_ARCSEC)
    obs = lunar.SiteObserver(spice, C.LAT, C.LON, C.ELE, name=C.site_name)
    print(f"PySyzygos {__version__} transits: site {C.site_name}, {start} + {a.years:g} years")
    events = search(spice, obs, et0, et1, E.sun_radius_km(r_arc), keep_all=a.all, earth=a.earth)
    for ev in events:
        b, t = ev["body"], ev["transit"]
        print(f"  {ev['name']:8s} C1 {b['c1'][1][:19]}  C4 {b['c4'][1][11:19]}  {b['type']:8s} "
              f"seen {100 * t['seen']:3.0f}%  Sun up to {t['top_alt']:4.0f} deg  (geocentric C1 {t['geo'].get('c1', '')[:19]})")
    if events:
        print(SAFETY)
    if a.no_save:
        return 0
    write_files(spice, obs, events, C)
    sm = summary(C, start, a.years, events, warnings_, t0, r_arc)
    if a.earth:
        sm["scope"] = "earth"
    lunar.save(events, sm, "", getattr(C, "results_db", "pysyzygos.db"), new_series=not a.add, lst=LIST, csv_path=CSV)
    print(f"saved to the transits list ({CSV}); report: pysyzygos report {CSV} -o {HTML}")
    return 0


def main_mars(spice, C, a, start, et0, et1, t0):
    """The run at a site on Mars (site key body "mars"): Phobos and Deimos across the Sun.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    C: the loaded config module (map_dir, site_name, LAT, LON, ...)
    a: argparse.Namespace of main
    start: str, the window's start (UTC)
    et0, et1: float, ET (TDB seconds past J2000), the window
    t0: float, time.time() at the start
    Returns: int exit code
    """
    from pysyzygos import mars
    if a.earth:
        print("Transits: 'anywhere on Earth' does not apply to a site on Mars")
        return 2
    if not mars.load(spice, et0, et1, "."):
        return 2
    r_arc = float(getattr(C, "sun_radius_arcsec", E.SUN_RADIUS_ARCSEC) or E.SUN_RADIUS_ARCSEC)
    obs = mars.MarsObserver(spice, C.LAT, C.LON, C.ELE, name=C.site_name)
    print(f"PySyzygos {__version__} transits on Mars: site {C.site_name} ({C.LAT:.4f}, {C.LON:.4f} planetocentric), "
          f"from {start} UTC + {a.years:g} years; event times in Mars time (MSD = Mars Sol Date at the site, LMST)")
    events = mars.search(spice, obs, et0, et1, E.sun_radius_km(r_arc), keep_all=a.all,
                         landing_utc=C.site.get("landing_utc"))
    # Mercury, Venus, the Earth and its Moon across the Sun, seen from Mars (scan from Mars' centre)
    planets = search(spice, obs, et0, et1, E.sun_radius_km(r_arc), keep_all=a.all, targets=tuple(MARS_PLANETS),
                     center="MARS", max_s=MARS_MAX_S, log=lambda m: print("planets: " + m))
    for ev in planets:
        r_p = ev["body"]["r_km"]
        ev["mars"] = dict(mars.times(spice, obs, ev, C.site.get("landing_utc")), outline_km=(r_p, r_p), r_eq_km=r_p)
    events = sorted(events + planets, key=lambda e: e["D"]["et"])
    for ev in events:
        b, t, m = ev["body"], ev["transit"], ev["mars"]
        print(f"  {ev['name']:7s} MSD {m['sol_date']}" + (f" (sol {m['sol']})" if m["sol"] is not None else "")
              + f"  LMST C1 {m['contacts']['c1']}  C4 {m['contacts']['c4']}  {t['duration_s']:5.1f} s  "
              f"Sun {t['max_alt']:3.0f} deg up  {t['sep_arcsec']:4.0f}\" from the centre")
    if a.no_save:
        return 0
    write_files(spice, obs, events, C)
    sm = summary(C, start, a.years, events, [], t0, r_arc)
    lunar.save(events, sm, "", getattr(C, "results_db", "pysyzygos.db"), new_series=not a.add, lst=LIST, csv_path=CSV)
    print(f"saved to the transits list ({CSV}); report: pysyzygos report {CSV} -o {HTML}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
