"""Occultations of planets and their moons by the Moon (Moon tab "Planets and their moons"): a solver of its own next
to the star solver (lunar.py), because these targets move during the event and are disks, not points.

Geometry, from the observer: the target and the Moon are both taken from the site at every time (SPICE 'CN', each with
its own light time), so the target's motion and both finite distances are in the vectors. Seen from one point, two
spheres are two cones; with sep the angle between the centres and rho = asin(R / distance) the angular radii:

    C1, C4  (first, last touch)               sep = rho_moon + rho_target
    C2, C3  (begin, end of the inner phase)   sep = |rho_moon - rho_target|
    centre covered / uncovered                sep = rho_moon

The inner phase: the target hidden (rho_moon > rho_target: planets, a total solar eclipse) or inside it the Moon
(annular eclipse). No C2/C3: a partial event. A target at rest with no size gives the star solver's D and R exactly
(sin(sep) |M| = R; tests/test_moonbodies.py).

The limb is the smooth one of lunar.py (LIMB_RADIUS_KM), targets are spheres of their equatorial radius: the real
limb, flattening, phases and rings are later steps (MOON.md). Not corrected: the Sun's light deflection of the target
relative to the Moon (some 10 mas at small elongations: < 0.1 s).

Import-safe: SPICE is passed in.
"""
import math

import numpy as np

from pysyzygos import lunar

AU_KM = 1.495978707e8
# de440 has Mercury and Venus themselves, of the others the systems' barycentres (used for the scan; the bodies:
# bodies.ensure_kernel). Magnitudes: Astronomical Almanac formulas (Meeus, ch. 41) for Mercury and Venus.
INNER = {"P:Mercury": dict(name="Mercury", spice="MERCURY", naif=199),
         "P:Venus": dict(name="Venus", spice="VENUS", naif=299)}
BARY = {"mars": "MARS BARYCENTER", "jupiter": "JUPITER BARYCENTER", "saturn": "SATURN BARYCENTER",
        "uranus": "URANUS BARYCENTER", "neptune": "NEPTUNE BARYCENTER"}
SCAN_STEP_S = 3600.0         # geocentric scan; the Moon passes ~0.5 deg per step
SCAN_SEP_DEG = 2.5           # geocentric: parallax (<= 1.03) + disk (0.28) + half a step (0.3) and room for moons
NEAR_S, NEAR_STEP_S = 4 * 3600.0, 300.0        # around a geocentric approach: the site's own closest approaches
DAYLIGHT_MAG = -1.5          # targets at least this bright are also listed with the Sun up ...
DAYLIGHT_ELONG_DEG = 15.0    # ... but not this close to it (pointing there is dangerous)
MIN_MOON_RADIUS_KM = 100.0   # moons of the planets below this are far too faint beside the Moon


# ----------------------------------------------------------------------------------------------- the solver
def separation(a, b):
    """Angle between two vectors (rad), accurate for small angles."""
    return math.atan2(float(np.linalg.norm(np.cross(a, b))), float(np.dot(a, b)))


def ang_radius(r_km, v):
    return math.asin(min(1.0, r_km / float(np.linalg.norm(v))))


# Math: MB.1 (slide MB): separation and angular radii of the two disks, seen from the site.
def state(obs, target, r_km, et, moon_km=lunar.LIMB_RADIUS_KM):
    """(sep, rho_moon, rho_target) in rad at et. target: a SPICE name."""
    M, T = obs.target(lunar.MOON, et), obs.target(target, et)
    return separation(M, T), ang_radius(moon_km, M), ang_radius(r_km, T)


def closest(obs, target, et_guess, half_s):
    """(et, separation rad) of the closest approach near et_guess."""
    from scipy.optimize import minimize_scalar
    f = lambda x: separation(obs.target(lunar.MOON, et_guess + x), obs.target(target, et_guess + x))
    res = minimize_scalar(f, bounds=(-half_s, half_s), method="bounded", options={"xatol": 1e-3})
    return et_guess + float(res.x), float(res.fun)


def _crossings(g, et_ca, step_s=300.0, max_s=6 * 3600.0):
    """(before, after): where g (negative at et_ca) becomes zero on either side of et_ca; None if not negative."""
    from scipy.optimize import brentq
    if not g(et_ca) < 0:
        return None
    out = []
    for sign in (-1, 1):
        near, far = et_ca, et_ca + sign * step_s
        while g(far) <= 0:
            near, far = far, far + sign * step_s
            if abs(far - et_ca) > max_s:
                return None
        out.append(brentq(g, min(near, far), max(near, far), xtol=1e-4))
    return tuple(out)


# Math: MB.2, MB.3 (slide MB): the four contacts and the type.
def solve(obs, target, r_km, et_guess, half_s, moon_km=lunar.LIMB_RADIUS_KM, inner_km=None):
    """(inner_km: another lunar radius for C2 and C3, eclipse.py.) The contacts near et_guess: dict(et_ca, sep, rho_moon, rho_target, type, c1..c4, mid_d, mid_r) or None (no
    touch). type: 'total' (hidden), 'annular' (the Moon inside the target's disk) or 'partial' (c2 = c3 = None);
    mid_d/mid_r: the centre's disappearance and reappearance (None if it stays uncovered)."""
    et_ca, _ = closest(obs, target, et_guess, half_s)
    st = lambda t: state(obs, target, r_km, t, moon_km)

    def outer(t):
        s, m, r = st(t)
        return s - (m + r)

    def inner(t):
        s, m, r = state(obs, target, r_km, t, inner_km or moon_km)
        return s - abs(m - r)

    def centre(t):
        s, m, _ = st(t)
        return s - m
    o = _crossings(outer, et_ca)
    if o is None:
        return None
    i, c = _crossings(inner, et_ca), _crossings(centre, et_ca)
    s, m, r = st(et_ca)
    m_in = state(obs, target, r_km, et_ca, inner_km or moon_km)[1]
    return dict(et_ca=et_ca, sep=s, rho_moon=m, rho_target=r, rho_inner=m_in,
                type="partial" if i is None else "total" if m_in >= r else "annular",
                c1=o[0], c4=o[1], c2=i[0] if i else None, c3=i[1] if i else None,
                mid_d=c[0] if c else None, mid_r=c[1] if c else None)


# Math: MB.4 (slide MB): the covered part of the disk.
def coverage(sep, m, r):
    """Covered fraction of the target's disk (area) for the angular radii m (Moon) and r (target)."""
    if sep >= m + r:
        return 0.0
    if sep <= abs(m - r):
        return 1.0 if m >= r else (m / r) ** 2
    a = math.acos(max(-1.0, min(1.0, (sep * sep + r * r - m * m) / (2 * sep * r))))
    b = math.acos(max(-1.0, min(1.0, (sep * sep + m * m - r * r) / (2 * sep * m))))
    area = r * r * (a - math.sin(2 * a) / 2) + m * m * (b - math.sin(2 * b) / 2)
    return area / (math.pi * r * r)


# ----------------------------------------------------------------------------------------------- targets
def magnitude(spice, target, et):
    """Apparent V of a target (approximate; Saturn without its rings)."""
    from pysyzygos import bodies
    if target not in INNER:
        return bodies.magnitude(spice, target, et)
    n = INNER[target]["spice"]
    T = np.asarray(spice.spkpos(n, et, "J2000", "LT", "EARTH")[0], float)
    S = np.asarray(spice.spkpos(n, et, "J2000", "LT", "SUN")[0], float)
    i = math.degrees(separation(T, S))                   # phase angle: Earth -> body against Sun -> body
    v = 5 * math.log10(np.linalg.norm(T) / AU_KM * np.linalg.norm(S) / AU_KM)
    if target == "P:Mercury":
        return v - 0.42 + 0.0380 * i - 0.000273 * i ** 2 + 0.000002 * i ** 3
    return v - 4.40 + 0.0009 * i + 0.000239 * i ** 2 - 0.00000065 * i ** 3


def radius_km(spice, target):
    """Equatorial radius of a planet (moons: mean radius)."""
    from pysyzygos import bodies
    if target in INNER:
        return float(spice.bodvcd(INNER[target]["naif"], "RADII", 3)[1][0])
    return float(bodies.size(spice, target)["r_km"])


def scan(spice, et0, et1):
    """[(system, et)]: the geocentric approaches of the Moon to each planet (system) within SCAN_SEP_DEG."""
    ets = np.arange(et0 - 2 * SCAN_STEP_S - NEAR_S, et1 + 2 * SCAN_STEP_S + NEAR_S, SCAN_STEP_S)
    pos = lambda n: np.array([np.asarray(spice.spkpos(n, float(t), "J2000", "CN", "EARTH")[0], float) for t in ets])
    U = lunar.unit(pos(lunar.MOON))
    out = []
    for system, name in [("mercury", "MERCURY"), ("venus", "VENUS"), *BARY.items()]:
        V = lunar.unit(pos(name))
        a = np.degrees(np.arccos(np.clip(np.sum(U * V, axis=1), -1, 1)))
        k = np.flatnonzero((a[1:-1] <= a[:-2]) & (a[1:-1] < a[2:]) & (a[1:-1] < SCAN_SEP_DEG)) + 1
        out += [(system, float(ets[i])) for i in k]
    return sorted(out, key=lambda x: x[1])


def approaches(obs, target, et_geo):
    """The site's own closest approaches (grid times) around a geocentric one: the parallax moves them by hours."""
    ets = np.arange(et_geo - NEAR_S, et_geo + NEAR_S + 1, NEAR_STEP_S)
    a = np.array([separation(obs.target(lunar.MOON, t), obs.target(target, t)) for t in ets])
    return [float(ets[i]) for i in np.flatnonzero((a[1:-1] <= a[:-2]) & (a[1:-1] < a[2:])) + 1]


def system_targets(spice, system, et, gmax):
    """The targets of a planet's system bright enough for the search: the planet, then its moons."""
    from pysyzygos import bodies
    if system in ("mercury", "venus"):
        return [f"P:{system.capitalize()}"]
    out = []
    for t in bodies.GROUPS[system]:
        b = bodies.parse(t)
        if b["prefix"] == "P" or (b.get("radius_km") or 0) >= MIN_MOON_RADIUS_KM:
            bary = np.asarray(spice.spkpos(BARY[system], et, "J2000", "LT", "EARTH")[0], float)
            sun = np.asarray(spice.spkpos(BARY[system], et, "J2000", "LT", "SUN")[0], float)
            g = b["v10"] + 5 * math.log10(np.linalg.norm(bary) * np.linalg.norm(sun) / AU_KM ** 2)
            if g <= gmax:
                out.append(t)
    return out


def spice_name(spice, target, et, cache_dir, folder="."):
    """The target's SPICE name with its ephemeris loaded for et +- 1 day (raises when JPL Horizons is needed and cannot
    be reached)."""
    from pysyzygos import bodies
    if target in INNER:
        return INNER[target]["spice"]
    bodies.ensure_kernel(spice, target, et - 86400.0, et + 86400.0, cache_dir, folder)
    return bodies.parse(target)["alias"]


def neighbours(obs, target, et):
    """[(name, direction, is planet)]: the other bodies of the target's system whose ephemeris is loaded."""
    from pysyzygos import bodies
    b = bodies.parse(target)
    if not b:
        return []
    out = []
    for t in bodies.GROUPS[b["group"]]:
        if t != target and t in bodies.LOADED:
            o = bodies.parse(t)
            out.append((o["name"], obs.target(o["alias"], et), o["prefix"] == "P"))
    return out


# Math: MB.5 (slide MB): a planet's moon behind its planet or in its shadow.
def hidden_by_planet(obs, spice, moon, planet, r_planet, et):
    """'' or why a planet's moon cannot be seen at et: behind the planet's disk, or in its shadow."""
    T, P = obs.target(moon, et), obs.target(planet, et)
    if np.linalg.norm(T) > np.linalg.norm(P) and separation(T, P) < ang_radius(r_planet, P):
        return "behind the planet"
    S = obs.target("SUN", et)
    if np.linalg.norm(T - S) > np.linalg.norm(P - S) and separation(T - S, P - S) < ang_radius(r_planet, P - S):
        return "in the planet's shadow"
    return ""


# ----------------------------------------------------------------------------------------------- events
def visible(g, c, limits):
    """Can the contact be observed: as a star's, but bright planets also with the Sun up (not close to the Sun)."""
    day = limits.get("moon_daylight_mag", DAYLIGHT_MAG)
    if c["alt"] < limits["moon_min_alt"]:
        return False
    if c["sun_alt"] > limits["moon_max_sun_alt"] and not (
            day is not None and g <= day and c["elong"] >= DAYLIGHT_ELONG_DEG):
        return False
    return g <= (limits["moon_bright_gmax"] if c["limb"] == "B" else limits["moon_gmax"])


def contact(obs, spice, et, target):
    """lunar.contact for a moving target: its direction at et, and the limb's rate across the moving target."""
    c = lunar.contact(obs, spice, et, lunar.unit(obs.target(target, et)))
    miss = lambda t: lunar.miss_km(obs, t, lunar.unit(obs.target(target, t)))
    c["vn_kms"] = miss(et + 0.5) - miss(et - 0.5)
    return c


def event(obs, spice, target, name, sname, r_km, sol, limits, position="JPL"):
    """The event as lunar.search's (D = C1, the first touch; R = C4, the last one), plus ev['body']."""
    utc = lambda t: "" if t is None else spice.et2utc(t, "ISOC", 2)
    g = magnitude(spice, target, sol["et_ca"])
    miss = lunar.miss_km(obs, sol["et_ca"], lunar.unit(obs.target(sname, sol["et_ca"])))
    ev = dict(star=0, name=name, g=g, kind=0, star_source=position, hip=0, star_sigma_mas=None,
              ra=None, dec=None, bp_rp=None,                 # (set_place, once the listed contact is known)
              parallax_mas=0.0, corr_parallax_mas=0.0, corr_deflection_mas=0.0, et_ca=sol["et_ca"], miss_km=miss,
              limb_dist_km=lunar.LIMB_RADIUS_KM - miss, waxing=lunar.waxing(spice, sol["et_ca"]), profile="",
              s=None, graze=False, crossings=[])
    ev["body"] = dict(target=target, spice=sname, type=sol["type"], diam_arcsec=2 * math.degrees(sol["rho_target"]) * 3600.0,
                      r_km=r_km, coverage=coverage(sol["sep"], sol["rho_moon"], sol["rho_target"]),
                      max_utc=utc(sol["et_ca"]),
                      **{k: (sol[k], utc(sol[k])) for k in ("c1", "c2", "c3", "c4", "mid_d", "mid_r")})
    for tag, k, k2 in (("D", "c1", "c2"), ("R", "c4", "c3")):
        c = contact(obs, spice, sol[k], sname)
        c["visible"] = visible(g, c, limits)
        if not c["visible"] and sol[k2] is not None:     # rising or setting (or dusk) between the two contacts
            c["visible"] = visible(g, contact(obs, spice, sol[k2], sname), limits)
        ev[tag] = dict(et=sol[k], utc=utc(sol[k]), **c)
    return ev


def set_place(ev, obs, sname):
    """ra/dec at the contact the event is listed by (the target moves: up to ~3' from C1 to C4)."""
    u = lunar.unit(obs.target(sname, ev[lunar.best_contact(ev)]["et"]))
    ev["ra"], ev["dec"] = math.degrees(math.atan2(u[1], u[0])) % 360.0, math.degrees(math.asin(u[2]))


def search(spice, obs, et0, et1, limits, cache_dir, folder=".", log=print, keep_all=False, warnings=None):
    """Occultations of planets and their moons by the Moon for obs in [et0, et1]: events like lunar.search's, sorted
    by C1. warnings: a list that gets the fallbacks (a planet's centre from its system's barycentre, moons left out)."""
    from pysyzygos import bodies
    gmax = max(limits["moon_gmax"], limits["moon_bright_gmax"])
    events, failed = [], {}
    approach = scan(spice, et0, et1)
    log(f"Moon: {len(approach)} approaches to planets")
    for system, et_geo in approach:
        # first the planet's system as a whole: near enough at this site for the planet or one of its moons?
        centre = INNER[f"P:{system.capitalize()}"]["spice"] if system in ("mercury", "venus") else BARY[system]
        guesses = []
        for t in approaches(obs, centre, et_geo):
            et_ca, sep = closest(obs, centre, t, 1.5 * NEAR_STEP_S)
            dist = float(np.linalg.norm(obs.target(centre, et_ca)))
            orbit = 0.0 if system in ("mercury", "venus", "mars") else 4.0e6      # Iapetus 3.6e6 km
            if sep < math.radians(0.29) + 1.05 * orbit / dist:
                guesses.append((et_ca, orbit / dist))
        if not guesses:
            continue
        planet_name = r_planet = None
        for target in system_targets(spice, system, et_geo, gmax):
            name = INNER[target]["name"] if target in INNER else bodies.parse(target)["name"]
            try:
                sname = spice_name(spice, target, et_geo, cache_dir, folder)
            except Exception as ex:                      # noqa: BLE001 (offline): the barycentre, or no moons
                failed.setdefault(str(ex)[:80], set()).add(name)
                if target.startswith("M:"):
                    continue
                sname = BARY[system]
            r_km = radius_km(spice, target)
            if target.startswith("P:"):
                planet_name, r_planet = sname, r_km
            for et_ca, width in guesses:
                # a moon's own closest approach: up to (its distance from the planet) / (the Moon's ~0.3"/s) away
                half = 900.0 + width * 206265.0 / 0.25
                grid = np.arange(et_ca - half, et_ca + half + 1, NEAR_STEP_S)
                a = [separation(obs.target(lunar.MOON, t), obs.target(sname, t)) for t in grid]
                sol = solve(obs, sname, r_km, float(grid[int(np.argmin(a))]), 1.5 * NEAR_STEP_S)
                if sol is None or sol["c4"] < et0 or sol["c1"] > et1:
                    continue
                ev = event(obs, spice, target, name, sname, r_km, sol, limits)
                if target.startswith("M:") and planet_name:
                    for tag in ("D", "R"):
                        why = hidden_by_planet(obs, spice, sname, planet_name, r_planet, ev[tag]["et"])
                        if why:
                            ev[tag]["visible"], ev[tag]["hidden"] = False, why
                set_place(ev, obs, sname)
                if keep_all or ev["D"]["visible"] or ev["R"]["visible"]:
                    if not any(e["name"] == name and abs(e["et_ca"] - ev["et_ca"]) < 60 for e in events):
                        events.append(ev)
    for why, names in failed.items():
        w = (f"no ephemeris from JPL Horizons for {', '.join(sorted(names))} ({why}): planets taken at their system's "
             f"barycenter (up to ~0.2 s off), their moons left out")
        log("WARNING: " + w)
        if warnings is not None:
            warnings.append(w)
    events.sort(key=lambda e: e["D"]["et"])
    return events


def record_fields(ev):
    """The extra record fields of a planet or moon (lunar.record adds them at the end); {} for a star."""
    b = ev.get("body")
    if not b:
        return {}
    return dict(body=b["target"], body_event=b["type"], body_diam_arcsec=round(b["diam_arcsec"], 2),
                body_coverage=round(b["coverage"], 4), max_utc=b["max_utc"],
                **{f"{k}_utc": b[k][1] for k in ("c1", "c2", "c3", "c4", "mid_d", "mid_r")},
                d_hidden=ev["D"].get("hidden", ""), r_hidden=ev["R"].get("hidden", ""))
