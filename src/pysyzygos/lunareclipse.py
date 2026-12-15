"""Lunar eclipses (Moon tab "Lunar eclipses", `pysyzygos moon --lunar-eclipses`): the Moon in the Earth's penumbra and
umbra. The contacts are the same for every observer (the shadow is the Earth's): P1/P4 penumbra, U1/U4 umbra, U2/U3
totality, greatest eclipse when the Moon's centre is nearest the shadow's axis. A site only adds where the Moon is in
its sky.

Geometry (geocentric, as published tables): APPARENT places of Sun and Moon (light time and aberration: the shadow's
axis points away from where the Sun is seen; with astrometric places greatest eclipse came 70-90 s late); seen from
the Earth's centre, at the Moon's distance, the shadow's angular radii are, after Danjon (SHADOW_RULE "danjon", as
NASA's Five Millennium Canon),

    umbra     1.01 pi_moon - s_sun + pi_sun      (pi: equatorial horizontal parallaxes; s: the Sun's angular radius;
    penumbra  1.01 pi_moon + s_sun + pi_sun       the 1 % stands for the atmosphere's absorbing layer)

or Chauvenet's older rule ("chauvenet": 1.02 (0.998340 pi_moon -+ s_sun + pi_sun)). Magnitudes: (radius + s_moon - sep)
/ (2 s_moon). Checked against NASA's catalog for 10 eclipses 2021-2029: magnitudes within 0.0001, phase durations within
0.1 min, greatest eclipse within 1 s (docs/verification/lunar_eclipse_check.py).

Import-safe: SPICE is passed in.
"""
import math

import numpy as np

from pysyzygos import eclipse as E, lunar, moonbodies as B

TARGET = "L:Eclipse"
from pysyzygos.constants import MOON_K_SMOOTH
from pysyzygos.earth import A_KM as EARTH_EQ_KM   # WGS84 equatorial radius, km (earth.py)
MOON_KM = MOON_K_SMOOTH * EARTH_EQ_KM            # 1738.09 km: the mean limb (NASA's k)
SHADOW_RULE = "danjon"
ABCORR = "CN+S"                              # apparent places (published tables' convention, checked)
LABELS = ("p1", "u1", "u2", "max", "u3", "u4", "p4")


def _ang(r_km, d_km):
    """Angular radius (rad) of a sphere of radius r_km at the distance d_km.

    r_km: float, km
    d_km: float, km
    Returns: float, rad
    """
    return math.asin(min(1.0, r_km / d_km))


# Math: LE.1 (slide LE): the shadow's radii and the Moon's distance from its axis.
def state(spice, et, r_sun=None, rule=None):
    """(sep, rho_umbra, rho_penumbra, s_moon) in rad at et, seen from the Earth's centre.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et: float, ET (TDB seconds past J2000)
    r_sun: float or None, km, the Sun's radius (None: eclipse.sun_radius_km())
    rule: 'danjon', 'chauvenet' or None (SHADOW_RULE)
    Returns: (sep, rho_umbra, rho_penumbra, s_moon): floats, rad
    """
    M = np.asarray(spice.spkpos(lunar.MOON, float(et), "J2000", ABCORR, "EARTH")[0], float)
    S = np.asarray(spice.spkpos(E.SUN, float(et), "J2000", ABCORR, "EARTH")[0], float)
    dm, ds = float(np.linalg.norm(M)), float(np.linalg.norm(S))
    pi_m, pi_s = _ang(EARTH_EQ_KM, dm), _ang(EARTH_EQ_KM, ds)
    s_s, s_m = _ang(r_sun or E.sun_radius_km(), ds), _ang(MOON_KM, dm)
    if (rule or SHADOW_RULE) == "chauvenet":
        pi_1 = 0.998340 * pi_m                           # (the Earth's radius at ~45 deg latitude)
        um, pen = 1.02 * (pi_1 - s_s + pi_s), 1.02 * (pi_1 + s_s + pi_s)
    else:
        um, pen = 1.01 * pi_m - s_s + pi_s, 1.01 * pi_m + s_s + pi_s
    return B.separation(M, -S), um, pen, s_m


def full_moons(spice, et0, et1):
    """Geocentric oppositions of Moon and Sun near enough to the shadow (hourly scan).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the window
    Returns: list of float, ET (geocentric minima of the Moon's distance from the antisolar point, below 2 deg)
    """
    ets = np.arange(et0 - 8 * 3600.0, et1 + 8 * 3600.0, 3600.0)
    pos = lambda n: lunar.unit(np.array([np.asarray(spice.spkpos(n, float(t), "J2000", ABCORR, "EARTH")[0], float)
                                         for t in ets]))
    a = np.degrees(np.arccos(np.clip(np.sum(pos(lunar.MOON) * -pos(E.SUN), axis=1), -1, 1)))
    k = np.flatnonzero((a[1:-1] <= a[:-2]) & (a[1:-1] < a[2:]) & (a[1:-1] < 2.0)) + 1
    return [float(ets[i]) for i in k]


# Math: LE.2 (slide LE): contacts, type and magnitudes.
def solve(spice, et_guess, r_sun=None, rule=None):
    """dict(type 'total'|'partial'|'penumbral', et of p1, u1, u2, max, u3, u4, p4 (None where there is none), umag,
    pmag, sep, gamma-like sep in Earth radii); None without an eclipse.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et_guess: float, ET (TDB seconds past J2000), the full Moon
    r_sun: float or None, km, the Sun's radius (None: eclipse.sun_radius_km())
    rule: 'danjon', 'chauvenet' or None (SHADOW_RULE)
    Returns: dict(type, p1, u1, u2, max, u3, u4, p4 ET or None, sep, rho_u, rho_p, s_moon rad, umag, pmag) or None
    """
    from scipy.optimize import brentq, minimize_scalar
    st = lambda t: state(spice, t, r_sun, rule)
    res = minimize_scalar(lambda x: st(et_guess + x)[0], bounds=(-6 * 3600.0, 6 * 3600.0), method="bounded",
                          options={"xatol": 0.01})
    t_max = et_guess + float(res.x)
    sep, um, pen, sm = st(t_max)
    if sep >= pen + sm:
        return None

    def pair(g):
        if g(t_max) >= 0:
            return None, None
        out = []
        for sign in (-1, 1):
            near, far = t_max, t_max + sign * 600.0
            while g(far) < 0:
                near, far = far, far + sign * 600.0
            out.append(brentq(g, min(near, far), max(near, far), xtol=1e-3))
        return tuple(out)
    p1, p4 = pair(lambda t: (lambda s, u, p, m: s - (p + m))(*st(t)))
    u1, u4 = pair(lambda t: (lambda s, u, p, m: s - (u + m))(*st(t)))
    u2, u3 = pair(lambda t: (lambda s, u, p, m: s - (u - m))(*st(t)))
    kind = "total" if u2 is not None else "partial" if u1 is not None else "penumbral"
    return dict(type=kind, p1=p1, u1=u1, u2=u2, max=t_max, u3=u3, u4=u4, p4=p4, sep=sep,
                umag=(um + sm - sep) / (2 * sm), pmag=(pen + sm - sep) / (2 * sm), rho_u=um, rho_p=pen, s_moon=sm)


def moon_alt(obs, et):
    """The Moon's altitude and azimuth at the site.

    obs: observer.Site (alt_az, target; Centre for anywhere on Earth: see moonearth)
    et: float, ET (TDB seconds past J2000)
    Returns: (alt, az): float deg
    """
    M = obs.target(lunar.MOON, et)
    return obs.alt_az(et, M)


def seen(obs, sol, a="p1", b="p4", step_s=120.0):
    """Part of the phase from a to b with the Moon's centre above the site's horizon (0..1).

    obs: observer.Site (alt_az, target; Centre for anywhere on Earth: see moonearth)
    sol: dict of solve
    a, b: str, the phase's first and last contact keys ('p1', 'p4', 'u1', 'u4')
    step_s: float, s, sample step
    Returns: float, 0..1
    """
    if sol[a] is None:
        return 0.0
    ts = np.append(np.arange(sol[a], sol[b], step_s), sol[b])
    return float(np.mean([moon_alt(obs, t)[0] > 0 for t in ts]))


def event(obs, spice, sol):
    """The eclipse as an event of lunar.search's kind (D = P1, R = P4), ev['body'] (no disk contacts) and
    ev['leclipse'].

    obs: observer.Site (alt_az, target; Centre for anywhere on Earth: see moonearth)
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    sol: dict of solve
    Returns: event dict (lunar.star_event's keys; 'body' with no disk contacts; 'leclipse' dict(type, umag, pmag, times,
        alts, seen, seen_umbral, total_s, partial_s, pen_s))
    """
    utc = lambda t: "" if t is None else spice.et2utc(t, "ISOC", 2)
    alts = {k: (moon_alt(obs, sol[k]) if sol[k] is not None else (None, None)) for k in LABELS}
    first_um = "u1" if sol["u1"] is not None else "p1"
    ev = dict(star=0, name="Lunar eclipse", g=-12.7, kind=0, star_source="JPL", hip=0, star_sigma_mas=None, bp_rp=None,
              parallax_mas=0.0, corr_parallax_mas=0.0, corr_deflection_mas=0.0, et_ca=sol["max"], profile="", s=None,
              graze=False, crossings=[], waxing=False, miss_km=0.0, limb_dist_km=0.0)
    ev["body"] = dict(target=TARGET, spice=lunar.MOON, type=sol["type"], diam_arcsec=2 * math.degrees(sol["s_moon"]) * 3600.0,
                      r_km=MOON_KM, coverage=0.0, max_utc=utc(sol["max"]),
                      **{k: (None, "") for k in ("c1", "c2", "c3", "c4", "mid_d", "mid_r")})
    ev["leclipse"] = dict(type=sol["type"], umag=sol["umag"], pmag=sol["pmag"],
                          times={k: utc(sol[k]) for k in LABELS}, alts={k: v[0] for k, v in alts.items()},
                          seen=seen(obs, sol), seen_umbral=seen(obs, sol, first_um, first_um.replace("1", "4")),
                          total_s=None if sol["u2"] is None else sol["u3"] - sol["u2"],
                          partial_s=None if sol["u1"] is None else sol["u4"] - sol["u1"], pen_s=sol["p4"] - sol["p1"])
    for tag, k in (("D", "p1"), ("R", "p4")):
        alt, az = alts[k]
        sun_alt = obs.alt_az(sol[k], obs.target(E.SUN, sol[k]))[0]
        ev[tag] = dict(et=sol[k], utc=utc(sol[k]), pa=0.0, ca=0.0, cusp="", limb="", alt=alt, az=az, sun_alt=sun_alt,
                       elong=180.0, illum=100.0, vn_kms=0.0, dist_km=float(np.linalg.norm(obs.target(lunar.MOON, sol[k]))),
                       visible=alt > 0)
    B.set_place(ev, obs, lunar.MOON)
    return ev


def search(spice, obs, et0, et1, r_sun=None, keep_all=False, penumbral=True, log=print):
    """Lunar eclipses in [et0, et1] with some of them (P1-P4) with the Moon above the site's horizon unless keep_all;
    penumbral=False leaves the penumbral-only ones out.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer.Site (alt_az, target; Centre for anywhere on Earth: see moonearth)
    et0, et1: float, ET (TDB seconds past J2000), the window
    r_sun: float or None, km, the Sun's radius (None: eclipse.sun_radius_km())
    keep_all: bool, also eclipses with the Moon below the horizon throughout
    penumbral: bool, include penumbral-only eclipses
    log: callable(str), progress lines
    Returns: list of event dicts (event())
    """
    out = []
    for et_g in full_moons(spice, et0, et1):
        sol = solve(spice, et_g, r_sun)
        if sol is None or sol["p4"] < et0 or sol["p1"] > et1 or (not penumbral and sol["type"] == "penumbral"):
            continue
        ev = event(obs, spice, sol)
        if keep_all or ev["leclipse"]["seen"] > 0:
            out.append(ev)
    log(f"lunar eclipses: {len(out)} at the site")
    return out


def record_fields(ev):
    """The extra record fields of a lunar eclipse (lunar.record adds them at the end).

    ev: event dict
    Returns: dict (lecl_type, lecl_umag, lecl_pmag, lecl_seen, lecl_seen_umbral, lecl_total_s, lecl_partial_s,
        lecl_pen_s, lecl_<contact>_utc, lecl_<contact>_alt); {} without ev['leclipse']
    """
    L = ev.get("leclipse")
    if not L:
        return {}
    r = lambda v, n: None if v is None else round(v, n)
    out = dict(lecl_type=L["type"], lecl_umag=r(L["umag"], 4), lecl_pmag=r(L["pmag"], 4), lecl_seen=r(L["seen"], 3),
               lecl_seen_umbral=r(L["seen_umbral"], 3), lecl_total_s=r(L["total_s"], 1), lecl_partial_s=r(L["partial_s"], 1),
               lecl_pen_s=r(L["pen_s"], 1))
    for k in LABELS:
        out[f"lecl_{k}_utc"] = L["times"][k]
        out[f"lecl_{k}_alt"] = r(L["alts"][k], 2)
    return out


# ----------------------------------------------------------------------------------------------- the picture
def diagram(obs, spice, ev):
    """Numbers for `diagram_svg`: the shadow's circles at greatest eclipse and the Moon at each contact, relative to the
    shadow's centre (deg, x east, y north), the Moon's altitude at the site.

    obs: observer.Site (alt_az, target; Centre for anywhere on Earth: see moonearth)
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    ev: event dict of event()
    Returns: dict (type, date, site, umag, pmag, rho_u, rho_p, s_moon deg, views [dict(label, time, x, y deg, alt)],
        ecl rad (the ecliptic's direction), total_s, partial_s, pen_s, seen)
    """
    L, b = ev["leclipse"], ev["body"]
    et_max = ev["et_ca"]
    S = np.asarray(spice.spkpos(E.SUN, et_max, "J2000", ABCORR, "EARTH")[0], float)
    axis = -lunar.unit(S)
    n, e = lunar.sky_axes(axis)
    _, um, pen, sm = state(spice, et_max)

    def rel(t):
        M = lunar.unit(np.asarray(spice.spkpos(lunar.MOON, float(t), "J2000", ABCORR, "EARTH")[0], float))
        A = -lunar.unit(np.asarray(spice.spkpos(E.SUN, float(t), "J2000", ABCORR, "EARTH")[0], float))
        d = M - A
        return math.degrees(float(d @ e)), math.degrees(float(d @ n))
    views = []
    for k in LABELS:
        t = L["times"][k]
        if not t:
            continue
        et = spice.str2et(t)
        x, y = rel(et)
        views.append(dict(label=k.upper() if k != "max" else "greatest", time=t[11:19], x=x, y=y, alt=L["alts"][k]))
    ecl = np.asarray(spice.pxform("ECLIPJ2000", "J2000", et_max), float)[:, 2]       # the ecliptic's pole
    t_dir = np.cross(ecl, axis)
    return dict(type=L["type"], date=b["max_utc"][:10], site=getattr(obs, "name", ""), umag=L["umag"], pmag=L["pmag"],
                rho_u=math.degrees(um), rho_p=math.degrees(pen), s_moon=math.degrees(sm), views=views,
                ecl=math.atan2(float(t_dir @ e), float(t_dir @ n)), total_s=L["total_s"], partial_s=L["partial_s"],
                pen_s=L["pen_s"], seen=L["seen"])


def _dur(s):
    """A duration as 'H h MM min' or 'M min SS s' ('' for None).

    s: float or None, s
    Returns: str
    """
    return "" if s is None else f"{int(round(s)) // 3600} h {int(round(s)) % 3600 // 60:02d} min" if s >= 3600 else \
        f"{int(round(s)) // 60} min {int(round(s)) % 60:02d} s"


def diagram_svg(d):
    """SVG of a lunar eclipse: the Earth's penumbra and umbra (north up, east left), the Moon at each contact, the
    ecliptic, a table of the contacts with the Moon's altitude at the site.

    d: dict of diagram()
    Returns: str (SVG)
    """
    W, H = 900, 560
    cx, cy = 300.0, 310.0
    k = 200.0 / max(d["rho_p"] + 2 * d["s_moon"], 1e-6)          # px per degree
    X, Y = lambda x: cx - x * k, lambda y: cy - y * k
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;")
    sub = (f"umbral magnitude {d['umag']:.3f}, penumbral {d['pmag']:.3f}"
           + (f" · totality {_dur(d['total_s'])}" if d["total_s"] else "")
           + (f" · partial phase {_dur(d['partial_s'])}" if d["partial_s"] else "") + f" · penumbral {_dur(d['pen_s'])}")
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="system-ui,sans-serif"><defs><radialGradient id="um"><stop offset="0" stop-color="#3b0d0d"/>'
         f'<stop offset="1" stop-color="#7f1d1d"/></radialGradient></defs><rect width="{W}" height="{H}" fill="#0b1020"/>',
         f'<text x="14" y="24" fill="#e5e7eb" font-size="15" font-weight="600">Lunar eclipse ({d["type"]}) {d["date"]} · '
         f'{esc(d["site"])} · UT</text><text x="14" y="44" fill="#9ca3af" font-size="12">{esc(sub)}</text>',
         f'<circle cx="{cx}" cy="{cy}" r="{d["rho_p"] * k:.1f}" fill="#1f2937" stroke="#4b5563"/>'
         f'<circle cx="{cx}" cy="{cy}" r="{d["rho_u"] * k:.1f}" fill="url(#um)" stroke="#991b1b"/>']
    ex, ey = math.sin(d["ecl"]), math.cos(d["ecl"])
    L_ = (d["rho_p"] + 2 * d["s_moon"]) * k
    o.append(f'<line x1="{cx - ex * L_:.1f}" y1="{cy + ey * L_:.1f}" x2="{cx + ex * L_:.1f}" y2="{cy - ey * L_:.1f}" '
             f'stroke="#6b7280" stroke-dasharray="2 5"/><text x="{cx + ex * L_ - 6:.1f}" y="{cy - ey * L_ - 6:.1f}" '
             f'fill="#6b7280" font-size="10">ecliptic</text>')
    pts = " ".join(f"{X(v['x']):.1f},{Y(v['y']):.1f}" for v in d["views"])
    o.append(f'<polyline points="{pts}" fill="none" stroke="#94a3b8" stroke-dasharray="4 3"/>')
    rm = d["s_moon"] * k
    for v in d["views"]:
        px, py = X(v["x"]), Y(v["y"])
        inside = math.hypot(v["x"], v["y"])
        fill = "#b45309" if inside < d["rho_u"] - d["s_moon"] + 1e-6 else "#e5e7eb"
        o.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{rm:.1f}" fill="{fill}" fill-opacity="0.35" '
                 f'stroke="{"#f8fafc" if (v["alt"] or -1) > 0 else "#6b7280"}" stroke-width="1.2"/>'
                 f'<text x="{px:.1f}" y="{py + 4:.1f}" fill="#f8fafc" font-size="11" text-anchor="middle">{v["label"]}</text>')
    o.append(f'<text x="{cx}" y="{cy - L_ - 12:.1f}" fill="#9ca3af" font-size="11" text-anchor="middle">N</text>'
             f'<text x="{cx - L_ - 14:.1f}" y="{cy + 4}" fill="#9ca3af" font-size="11" text-anchor="middle">E</text>')
    tx, ty = 600, 100
    o.append(f'<text x="{tx}" y="{ty}" fill="#e5e7eb" font-size="12" font-weight="600">Contact</text>'
             f'<text x="{tx + 90}" y="{ty}" fill="#e5e7eb" font-size="12" font-weight="600">UT</text>'
             f'<text x="{tx + 180}" y="{ty}" fill="#e5e7eb" font-size="12" font-weight="600">Moon</text>')
    names = dict(P1="P1 penumbra", U1="U1 umbra", U2="U2 total", greatest="greatest", U3="U3", U4="U4", P4="P4")
    for i, v in enumerate(d["views"]):
        y = ty + 22 + 20 * i
        down = (v["alt"] or -1) <= 0
        o.append(f'<text x="{tx}" y="{y}" fill="#e5e7eb" font-size="12">{names.get(v["label"], v["label"])}</text>'
                 f'<text x="{tx + 90}" y="{y}" fill="#e5e7eb" font-size="12">{v["time"]}</text>'
                 f'<text x="{tx + 180}" y="{y}" fill="{"#f87171" if down else "#9ca3af"}" font-size="12">'
                 f'{"below" if down else "%.0f° up" % v["alt"]}</text>')
    o.append(f'<text x="14" y="{H - 30}" fill="#9ca3af" font-size="11">north up, east left, as seen from the Earth\'s '
             f'centre; the shadow at greatest eclipse (Danjon\'s enlargement); the Moon\'s ring white while it is above '
             f'the horizon</text><text x="14" y="{H - 14}" fill="#9ca3af" font-size="11">the contacts are '
             f'the same for everyone who has the Moon above the horizon; the Moon\'s color in totality cannot be '
             f'predicted (Danjon scale L 0-4)</text></svg>')
    return "".join(o)


# ----------------------------------------------------------------------------------------------- world map
def kml(spice, ev, site=None, grid_deg=2.0):
    """KML: where the Moon is up during the whole umbral phase (else the penumbral one), and during part of it.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    ev: event dict of event()
    site: dict(name, lat, lon) or None (no pin)
    grid_deg: float, deg, the map grid
    Returns: str (KML)
    """
    from pysyzygos import transit
    L = ev["leclipse"]
    a, b = ("u1", "u4") if L["times"]["u1"] else ("p1", "p4")
    t0, t1 = spice.str2et(L["times"][a]), spice.str2et(L["times"][b])
    phase = "umbral phase" if a == "u1" else "eclipse"
    return transit.areas_kml(spice, lunar.MOON, t0, t1, f"Lunar eclipse ({L['type']}) {ev['body']['max_utc'][:10]}",
                             (f"Lunar eclipse seen in full ({phase})", f"Lunar eclipse seen in part ({phase})"),
                             site, grid_deg, parallax=True)
