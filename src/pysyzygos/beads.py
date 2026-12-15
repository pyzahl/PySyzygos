"""Baily's beads of a solar eclipse at a site (on request: the report's "Beads…"): the real lunar limb (LOLA heights,
limb.py) against the Sun's edge around the contacts C2 and C3.

At a position angle P the Moon's limb is R_L(P) (km from its centre, at the event's libration) and the Sun's far edge, seen
from the Moon's centre, is at

    d(P) = c . u + sqrt(rho^2 - (c x u)^2)          (c: the Sun's centre from the Moon's, rho: its radius, both in km
                                                     at the Moon's distance; u: the unit vector towards P)

so sunlight shows where g(P) = d(P) - R_L(P) > 0: a bead in each valley. Totality begins (real C2) when the last g > 0
vanishes and ends (C3) when the first one appears; an annular eclipse's ring closes (C2) when the last g < 0 does.

The limb is taken along the line of sight to the Moon's centre (its directions to the limb differ by 0.26 deg: below the
grid's 0.47 km); the Sun is a sharp disk of the setting's radius, without limb darkening: the beads' brightness is only a
sketch. Exposure times after F. Espenak's eclipse exposure guide: t = N^2 / (ISO 2^Q).
"""
import math

import numpy as np

from pysyzygos import eclipse as E, lunar

WINDOW_DEG = 60.0                    # position angles around the contact
BIN_DEG = 0.1                        # the pictures' resolution along the limb (the brightest point of each bin)
from pysyzygos.constants import MOON_RADIUS_KM as R0_KM   # (constants.py)
PX_PER_KM = 2.5                      # the pictures' radial exaggeration of the limb and the sunlit band
BAND_PX = 14.0                       # ... up to this far above the mean limb
SCAN_S = 40.0                        # the beads' phase is looked for this long before C2 / after C3
ZOOM_DEG = 20.0                      # each frame shows the limb this far to each side of the contact
FRAMES_C2 = (-15.0, -8.0, -4.0, -2.0, -1.0, -0.5, 0.0)        # s from the real contact
FRAMES_C3 = (0.0, 0.5, 1.0, 2.0, 4.0, 8.0, 15.0)
# subject, Q (Espenak, total solar eclipse exposures)
EXPOSURE_Q = (("Baily's beads, diamond ring", 12), ("chromosphere", 11), ("prominences", 9), ("inner corona (0.1 R)", 7),
              ("corona 0.5 R", 3), ("corona 1 R", 1), ("outer corona (4 R)", -1))
EXPOSURE_ISOS = (100, 400)
DEFAULT_F = (8.0, 10.0)               # the exposure table's columns besides the site's telescope
STRIP_Y, STRIP_GAP = 400, 44          # the picture's limb strips
SHUTTER = (1 / 8000, 1 / 4000, 1 / 2000, 1 / 1000, 1 / 500, 1 / 250, 1 / 125, 1 / 60, 1 / 30, 1 / 15, 1 / 8, 1 / 4, 1 / 2,
           1.0, 2.0, 4.0)


def geometry(obs, et):
    """(c (east, north) km, rho km, s): the Sun's centre from the Moon's and its radius, at the Moon's distance; s the Moon's
    direction.

    obs: observer.Site
    et: float, ET (TDB seconds past J2000)
    Returns: (c (2,) float km, rho float km, s (3,) float J2000 unit vector)
    """
    M, S = obs.target(lunar.MOON, et), obs.target(E.SUN, et)
    s, dm = lunar.unit(M), float(np.linalg.norm(M))
    n, e = lunar.sky_axes(M)
    u = lunar.unit(S)
    k = dm / float(u @ s)
    return np.array([float(u @ e) * k, float(u @ n) * k]), dm * math.tan(math.asin(E.sun_radius_km(E.SUN_RADIUS_ARCSEC) / float(np.linalg.norm(S)))), s


# Math: BB.1 (slide BB): sunlight between the Moon's real limb and the Sun's far edge, per position angle.
def gap(c, rho, pa_deg, prof):
    """g(P) km: the Sun's far edge minus the Moon's limb at the position angles pa_deg (negative: covered).

    c: (2,) float, km, the Sun's center from the Moon's (east, north)
    rho: float, km, the Sun's radius at the Moon's distance
    pa_deg: (n,) float, deg
    prof: (n,) float or float, km, the limb radius at pa_deg
    Returns: (n,) float, km
    """
    p = np.radians(pa_deg)
    ue, un = np.sin(p), np.cos(p)
    along = c[0] * ue + c[1] * un
    across = c[0] * un - c[1] * ue
    return along + np.sqrt(np.maximum(rho * rho - across * across, 0.0)) - prof


def setup(spice, obs, et, heights, pa_c, step=None):
    """The limb profile around pa_c (WINDOW_DEG to each side, half a grid pixel apart) at et's libration: (pa, R_L).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer.Site
    et: float, ET (TDB seconds past J2000) (libration)
    heights: limb.Heights (LOLA limb profile)
    pa_c: float, deg, the window's center
    step: float or None, deg (None: half a grid pixel)
    Returns: (pa (n,) float deg, R_L (n,) float km)
    """
    from pysyzygos import limb
    step = step or 0.5 / heights.sources[0].ppd
    pa = np.arange(pa_c - WINDOW_DEG, pa_c + WINDOW_DEG, step)
    R = limb.orientation(spice, obs, et)
    s = lunar.unit(obs.target(lunar.MOON, et))
    prof = np.concatenate([limb.profile(heights, R, s, pa[i:i + 2000])[0] for i in range(0, len(pa), 2000)])
    return pa, prof


def light(obs, et, pa, prof):
    """(largest, smallest) g over the window at et.

    obs: observer.Site
    et: float, ET (TDB seconds past J2000)
    pa: (n,) float, deg, position angles of the profile (setup)
    prof: (n,) float, km, the limb's radius from the Moon's center at pa (R_L)
    Returns: (max g, min g): floats, km
    """
    c, rho, _ = geometry(obs, et)
    g = gap(c, rho, pa, prof)
    return float(g.max()), float(g.min())


# Math: BB.2 (slide BB): the real C2 / C3 on the limb profile.
def real_contact(obs, t_smooth, pa, prof, kind, which, span=40.0):
    """The real C2 or C3 near the smooth one: total: the last / first sunlight (max g = 0); annular: the ring closes / opens
    (min g = 0). None when the window holds no crossing.

    obs: observer.Site
    t_smooth: float, ET (TDB seconds past J2000) of the smooth-limb contact
    pa: (n,) float, deg, position angles of the profile (setup)
    prof: (n,) float, km, the limb's radius from the Moon's center at pa (R_L)
    kind: 'total' or 'annular'
    which: 'c2' or 'c3'
    span: float, s, searched either side of t_smooth
    Returns: float ET, or None
    """
    from scipy.optimize import brentq
    f = (lambda t: light(obs, t, pa, prof)[0]) if kind == "total" else (lambda t: light(obs, t, pa, prof)[1])
    ts = t_smooth + np.arange(-span, span + 1e-9, 0.5)
    v = np.array([f(t) for t in ts])
    up = kind != "total"                                 # total: g falls through 0 at C2; annular: rises
    want = (lambda a, b: a > 0 >= b) if (which == "c2") != up else (lambda a, b: a <= 0 < b)
    idx = [i for i in range(len(ts) - 1) if want(v[i], v[i + 1])]
    if not idx:
        return None
    i = min(idx, key=lambda i: abs(ts[i] - t_smooth))
    return brentq(f, ts[i], ts[i + 1], xtol=1e-3)


def segments(mask):
    """Runs of True: [(start, end)] indices.

    mask: (n,) bool
    Returns: list of (start, end) ints (end exclusive)
    """
    m = np.concatenate(([False], mask, [False])).astype(int)
    d = np.diff(m)
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def stretches(obs, et, pa, prof):
    """(number of sunlit stretches, the longest one, the smooth limb's sunlit length, its number of stretches) at et;
    lengths in deg of PA.

    obs: observer.Site
    et: float, ET (TDB seconds past J2000)
    pa: (n,) float, deg, position angles of the profile (setup)
    prof: (n,) float, km, the limb's radius from the Moon's center at pa (R_L)
    Returns: (n int, longest float deg, smooth_length float deg, smooth_n int)
    """
    c, rho, _ = geometry(obs, et)
    step = float(pa[1] - pa[0])
    seg = segments(gap(c, rho, pa, prof) > 0)
    lit_s = gap(c, rho, pa, np.full(len(pa), float(np.median(prof)))) > 0
    return len(seg), max(((b - a) * step for a, b in seg), default=0.0), float(lit_s.sum()) * step, len(segments(lit_s))


def frame(obs, et, pa, prof, kind):
    """One frame: the beads (sunlit stretches: centre PA, width deg, height km) and the c, rho of the moment.

    obs: observer.Site
    et: float, ET (TDB seconds past J2000)
    pa: (n,) float, deg, position angles of the profile (setup)
    prof: (n,) float, km, the limb's radius from the Moon's center at pa (R_L)
    kind: 'total' or 'annular'
    Returns: dict(et, beads [(pa deg, width deg, height km)], lit_frac, c [east, north] km, rho km,
        band dict(pa, limb, gap lists))
    """
    c, rho, _ = geometry(obs, et)
    g = gap(c, rho, pa, prof)
    lit = g > 0
    beads = [(float(pa[a:b].mean()), float(pa[b - 1] - pa[a]) + float(pa[1] - pa[0]), float(g[a:b].max()))
             for a, b in segments(lit)]
    # for the picture: per BIN_DEG the limb (km above R0) and the Sun's edge above it at the bin's brightest point
    nb = int(round(BIN_DEG / float(pa[1] - pa[0]))) or 1
    m = len(pa) // nb * nb
    gb, pb = g[:m].reshape(-1, nb), prof[:m].reshape(-1, nb)
    j = gb.argmax(axis=1)
    rows = np.arange(len(j))
    band = dict(pa=np.round(pa[:m].reshape(-1, nb).mean(axis=1), 3).tolist(),
                limb=np.round(pb[rows, j] - R0_KM, 3).tolist(), gap=np.round(gb[rows, j], 3).tolist())
    return dict(et=et, beads=beads, lit_frac=float(lit.mean()), c=c.tolist(), rho=rho, band=band)


# Math: BB.3 (slide BB): Espenak's exposure formula with the Sun's airmass.
def exposures(f_ratio, isos=EXPOSURE_ISOS, sun_alt=60.0):
    """[(subject, {iso: shutter text})]: t = N^2 / (ISO 2^Q), lengthened for the Sun's airmass (0.25 mag per airmass), to the
    nearest shutter speed.

    f_ratio: float, the telescope's focal ratio N
    isos: tuple of int, ISO values
    sun_alt: float, deg, the Sun's altitude (airmass; at least 5 deg)
    Returns: list of (subject str, {iso: shutter text str})
    """
    airmass = 1.0 / max(math.sin(math.radians(max(sun_alt, 5.0))), 0.087)
    extra = 10 ** (0.4 * 0.25 * (airmass - 1.0))
    out = []
    for name, q in EXPOSURE_Q:
        row = {}
        for iso in isos:
            t = f_ratio ** 2 / (iso * 2 ** q) * extra
            s = min(SHUTTER, key=lambda x: abs(math.log(x / t)))
            short = t < SHUTTER[0] / 1.5                  # (faster than the fastest shutter: stop down or a filter)
            row[iso] = ("≤" if short else "") + (f"1/{round(1 / s)} s" if s < 1 else f"{s:g} s")
        out.append((name, row))
    return out


def analyse(spice, obs, ev_body, et_ca, heights, kind):
    """The beads around both contacts: dict(kind, c2/c3 (real, smooth), frames_c2/c3, pa, prof (around C2), pa3, prof3,
    phase windows).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer.Site
    ev_body: dict with c2, c3 = (ET, utc) pairs (the smooth contacts)
    et_ca: float, ET (TDB seconds past J2000) of the maximum (libration for the profile)
    heights: limb.Heights (LOLA limb profile)
    kind: 'total' or 'annular'
    Returns: dict(kind, c2/c3 dict(real, smooth ET, pa_c, beads_from, beads_to, n_max, beads_open), frames_c2/c3 lists
        of frame() + dt, pa_c2/c3, prof_c2/c3 arrays)
    """
    out = dict(kind=kind)
    for k, frames in (("c2", FRAMES_C2), ("c3", FRAMES_C3)):
        t_s = ev_body[k][0]
        c, _, _ = geometry(obs, t_s)
        pa_c = math.degrees(math.atan2(c[0], c[1])) % 360.0 if kind == "total" else (math.degrees(math.atan2(-c[0], -c[1])) % 360.0)
        pa, prof = setup(spice, obs, et_ca, heights, pa_c)
        t_r = real_contact(obs, t_s, pa, prof, kind, k)
        base = t_r if t_r is not None else t_s
        out[k] = dict(real=t_r, smooth=t_s, pa_c=pa_c)
        out["frames_" + k] = [frame(obs, base + dt, pa, prof, kind) | dict(dt=dt) for dt in frames]
        out["pa_" + k], out["prof_" + k] = pa, prof
        # the beads' phase (total only): the crescent broken by the mountains (its longest sunlit stretch shorter than half
        # the smooth limb's crescent; the thin horns always break up and do not count), or light in the valleys only.
        # (Annular: the edges run nearly parallel near the contact, mountains cut the thin ring for minutes: no single
        # duration; the frames show it.)
        ts = base + (np.arange(-SCAN_S, 0.01, 0.2) if k == "c2" else np.arange(0.0, SCAN_S + 0.01, 0.2))
        broken, n = [], []
        for t in ts:
            st = stretches(obs, t, pa, prof)
            n.append(st[0])
            if kind == "total" and st[0] and (st[1] < 0.5 * st[2] or st[2] == 0.0):
                broken.append(t)
        out[k]["beads_from"], out[k]["beads_to"] = (min(broken), max(broken)) if broken else (None, None)
        out[k]["n_max"] = max(n)
        out[k]["beads_open"] = bool(broken) and abs((broken[0] if k == "c2" else broken[-1]) - ts[0 if k == "c2" else -1]) < 0.1
    return out


# ----------------------------------------------------------------------------------------------- picture
def _xy(cx, cy, pa_deg, r):
    """SVG point at position angle pa_deg and radius r from (cx, cy) (north up, east left).

    cx, cy: float, px, the center
    pa_deg: float, deg
    r: float, px
    Returns: (x, y) floats, px
    """
    a = math.radians(pa_deg)
    return cx - math.sin(a) * r, cy - math.cos(a) * r            # north up, east left


def _frame_svg(fr, cx, cy, w, h, kind, pa_c, uid):
    """One frame, zoomed on the limb around the contact (+-ZOOM_DEG across the w x h box at cx, cy): the dark Moon, the
    sunlit band between its limb and the Sun's edge, exaggerated radially (PX_PER_KM, up to BAND_PX), glowing.

    fr: dict of frame()
    cx, cy: float, px, the box's center
    w, h: float, px, the box's size
    kind: 'total' or 'annular'
    pa_c: float, deg, the contact's position angle
    uid: str, unique id suffix for the clip path
    Returns: list of str (SVG parts)
    """
    R = (w / 2) / math.sin(math.radians(ZOOM_DEG))
    a = math.radians(pa_c)
    mx, my = cx + math.sin(a) * (R - h * 0.15), cy + math.cos(a) * (R - h * 0.15)      # the Moon's centre (limb a bit out)
    rad = lambda km: R + min(max(km, -3.0), BAND_PX / PX_PER_KM) * PX_PER_KM
    b = fr["band"]
    pa, limb, g = np.array(b["pa"]), np.array(b["limb"]), np.array(b["gap"])
    view = np.abs(((pa - pa_c + 180) % 360) - 180) <= ZOOM_DEG + 2
    pa, limb, g = pa[view], limb[view], g[view]
    o = [f'<clipPath id="f{uid}"><rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}" rx="4"/></clipPath>'
         f'<rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}" rx="4" fill="#0b1020" stroke="#1f2937"/>'
         f'<g clip-path="url(#f{uid})">']
    if kind == "total":                                           # the chromosphere's pink rim
        o.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{R + 3:.1f}" fill="none" stroke="#ff4d8d" stroke-opacity="0.55" '
                 f'stroke-width="3" filter="url(#glow)"/>')
    else:                                                         # the Sun's edge beyond the window's light
        o.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{R + BAND_PX / 2:.1f}" fill="none" stroke="#fde68a" '
                 f'stroke-width="{BAND_PX:.1f}" filter="url(#glow)"/>')
        pts = [_xy(mx, my, p, R - 1) for p in np.linspace(pa[0], pa[-1], 80)] + \
              [_xy(mx, my, p, R + BAND_PX + 4) for p in np.linspace(pa[-1], pa[0], 80)]
        o.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in pts) + '" fill="#0b1020"/>')
    limb_pts = [_xy(mx, my, p, rad(hh)) for p, hh in zip(pa, limb)]  # the Moon with its mountains
    o.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in limb_pts)
             + f' {mx:.1f},{my:.1f}" fill="#000" stroke="#1f2937" stroke-width="0.5"/>')
    for a_, b_ in segments(g > 0):                                # each sunlit stretch as a polygon
        lo = [_xy(mx, my, p, rad(hh)) for p, hh in zip(pa[a_:b_], limb[a_:b_])]
        hi = [_xy(mx, my, p, max(rad(hh + d), rad(hh) + 0.7)) for p, hh, d in zip(pa[a_:b_], limb[a_:b_], g[a_:b_])]
        if b_ - a_ == 1:                                          # a single bin: a dot
            x, y = _xy(mx, my, pa[a_], rad(limb[a_]) + 0.6)
            o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.2" fill="#fffbe8" filter="url(#glow)"/>')
            continue
        o.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in lo + hi[::-1])
                 + '" fill="#fffbe8" stroke="#fffbe8" stroke-width="0.7" filter="url(#glow)"/>')
    o.append('</g>')
    return o


def exposure_columns(eq=None):
    """[(column label, iso, exposures rows)]: the site's telescope (eq['site'] = (label, f-ratio)) if known, then the default
    focal ratios DEFAULT_F, each at EXPOSURE_ISOS; eq['sun_alt'] lengthens them for a low Sun.

    eq: dict or None (site (label, f-ratio), sun_alt deg)
    Returns: list of (label str, iso int, exposures() rows)
    """
    eq = eq or {}
    alt = eq.get("sun_alt")
    alt = 60.0 if alt is None else float(alt)
    setups = ([eq["site"]] if eq.get("site") else []) + [(f"f/{n:g}", n) for n in DEFAULT_F]
    out = []
    for lab, n in setups:
        rows = exposures(n, isos=EXPOSURE_ISOS, sun_alt=alt)
        out += [(lab, iso, rows) for iso in EXPOSURE_ISOS]
    return out


def svg(A, title, sub, utc, eq=None, photo=""):
    """SVG: rows of simulated frames around C2 and C3 (the Sun's edge, the dark Moon, the beads as glows, north up, east left),
    strips of the limb with the Sun's edge at each frame around both contacts, and the exposure table (total eclipses: the
    site's telescope, eq = dict(site=(label, f-ratio), sun_alt=deg), and f/8, f/10).

    A: dict of analyse()
    title: str, first line
    sub: str, second line
    utc: callable(ET) -> ISO UTC str
    eq: dict or None (as exposure_columns)
    photo: str, not used (no caller passes it)
    Returns: str (SVG)
    """
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;")
    n, w, h0 = len(FRAMES_C2), 132, 92
    W = n * w + 40
    H = STRIP_Y + 2 * (92 + STRIP_GAP) + (200 if A["kind"] == "total" else 0)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="system-ui,sans-serif">'
         f'<defs><filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="1.6" '
         f'result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
         f'<radialGradient id="bead"><stop offset="0" stop-color="#fff"/><stop offset="0.25" stop-color="#fff6c8"/>'
         f'<stop offset="1" stop-color="#ffd27a" stop-opacity="0"/></radialGradient>'
         f'<radialGradient id="chrom"><stop offset="0.9" stop-color="#ff4d8d" stop-opacity="0"/><stop offset="0.97" '
         f'stop-color="#ff4d8d" stop-opacity="0.55"/><stop offset="1" stop-color="#ff4d8d" stop-opacity="0"/></radialGradient></defs>'
         f'<rect width="{W}" height="{H}" fill="#0b1020"/>',
         f'<text x="14" y="24" fill="#e5e7eb" font-size="15" font-weight="600">{esc(title)}</text>',
         f'<text x="14" y="43" fill="#9ca3af" font-size="12">{esc(sub)}</text>',
         f'<text x="14" y="60" fill="#fbbf24" font-size="11">{esc(E.SAFETY)}'
         + (' The ring of an annular eclipse is never safe to look at.' if A["kind"] != "total" else "") + '</text>']
    for row, (k, label) in enumerate((("c2", "C2"), ("c3", "C3"))):
        y = 78 + row * (h0 + 52)
        info = A[k]
        t_lab = f"{label} {utc(info['real'])[11:21]} (smooth limb {utc(info['smooth'])[11:21]})" if info["real"] else \
            f"{label} {utc(info['smooth'])[11:21]} (smooth limb; real limb: no crossing found)"
        o.append(f'<text x="20" y="{y + 12}" fill="#e5e7eb" font-size="12">{esc(t_lab)}'
                 + (f' · beads {">" if info.get("beads_open") else ""}{abs(info["beads_to"] - info["beads_from"]):.1f} s, up to {info["n_max"]}'
                    if info["beads_from"] else f' · up to {info["n_max"]} sunlit stretches' if A["kind"] != "total" else "")
                 + '</text>')
        for i, fr in enumerate(A["frames_" + k]):
            cx, cy = 20 + i * w + w / 2, y + 24 + h0 / 2
            o.extend(_frame_svg(fr, cx, cy, w - 8, h0, A["kind"], info["pa_c"], f"{k}{i}"))
            o.append(f'<text x="{cx}" y="{cy + h0 / 2 + 16}" fill="#9ca3af" font-size="10.5" text-anchor="middle">'
                     f'{fr["dt"]:+g} s · {len(fr["beads"])} bead{"s" if len(fr["beads"]) != 1 else ""}</text>')
    # the strips: limb heights and the Sun's edge (km above the mean 1737.4 km) over PA, around C2 and around C3
    gx, gw, gh = 60, W - 100, 92
    cols = ("#fde68a", "#fcd34d", "#fbbf24", "#f59e0b", "#f97316", "#ef4444", "#dc2626")
    for si, (k, label) in enumerate((("c2", "C2"), ("c3", "C3"))):
        gy = STRIP_Y + si * (gh + STRIP_GAP)
        pa, prof = A["pa_" + k], A["prof_" + k]
        sel = np.abs(((pa - A[k]["pa_c"] + 180) % 360) - 180) <= 25
        pa, prof = pa[sel], prof[sel] - R0_KM
        frs = A["frames_" + k]
        cols_k = cols if k == "c2" else cols[::-1]                 # (C3: red at the contact, light again outward)
        edges = [gap(np.array(fr["c"]), fr["rho"], pa, np.zeros(len(pa))) - R0_KM for fr in frs]
        lo, hi = float(prof.min()) - 0.5, float(max(prof.max(), max(e.max() for e in edges))) + 0.5
        hi = min(hi, float(prof.max()) + 8.0)                      # (the far frames' edges: off the top)
        X = lambda p: gx + (p - pa[0]) / (pa[-1] - pa[0]) * gw
        Y = lambda v: gy + gh * (1 - (v - lo) / (hi - lo))
        o.append(f'<text x="{gx}" y="{gy - 8}" fill="#e5e7eb" font-size="12">The limb around {label} (LOLA heights, km above '
                 f'{R0_KM:g}) and the Sun\'s edge at each frame</text>'
                 f'<text x="{gx + gw}" y="{gy - 8}" font-size="11" text-anchor="end">'
                 + " ".join(f'<tspan fill="{col}">{fr["dt"]:+g} s</tspan>' for fr, col in zip(frs, cols_k)) + '</text>'
                 f'<clipPath id="s{k}"><rect x="{gx}" y="{gy}" width="{gw}" height="{gh}"/></clipPath>'
                 f'<rect x="{gx}" y="{gy}" width="{gw}" height="{gh}" fill="#05070f" stroke="#374151"/><g clip-path="url(#s{k})">')
        for e_, col in zip(edges, cols_k):
            pts = " ".join(f"{X(p):.1f},{Y(min(max(v, lo - 1), hi + 1)):.1f}" for p, v in zip(pa[::4], e_[::4]))
            o.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="1"/>')
        pts = " ".join(f"{X(p):.1f},{Y(v):.1f}" for p, v in zip(pa[::2], prof[::2]))
        o.append(f'<polygon points="{X(pa[0]):.1f},{gy + gh} {pts} {X(pa[-1]):.1f},{gy + gh}" fill="#374151" stroke="#9ca3af" '
                 f'stroke-width="0.8"/></g>')
        for v in range(int(math.ceil(lo)), int(hi) + 1, 2):
            o.append(f'<text x="{gx - 6}" y="{Y(v) + 3:.1f}" fill="#6b7280" font-size="9.5" text-anchor="end">{v:+d}</text>')
        for p in range(int(math.ceil(pa[0] / 10)) * 10, int(pa[-1]) + 1, 10):
            o.append(f'<text x="{X(p):.1f}" y="{gy + gh + 13}" fill="#6b7280" font-size="9.5" text-anchor="middle">PA {p % 360}°</text>')
    if A["kind"] == "total":
        cols_ = exposure_columns(eq)
        ty = STRIP_Y + 2 * (gh + STRIP_GAP) + 4
        alt = (eq or {}).get("sun_alt")
        o.append(f'<text x="{gx}" y="{ty}" fill="#e5e7eb" font-size="12">Exposures (F. Espenak\'s guide'
                 + (f'; Sun at {alt:.0f}°' if alt is not None else "") + '): bracket ±2 stops; ≤: faster than 1/8000 s, stop down</text>')
        cx0, cw = gx + 200, (gw - 200) / max(len(cols_), 1)
        o.append(f'<text x="{gx}" y="{ty + 20}" fill="#9ca3af" font-size="11">' + "".join(
            f'<tspan x="{cx0 + cw * j}">{esc(lab)}</tspan>' for j, (lab, _, _) in enumerate(cols_)) + '</text>')
        o.append(f'<text x="{gx}" y="{ty + 35}" fill="#9ca3af" font-size="11">' + "".join(
            f'<tspan x="{cx0 + cw * j}">ISO {iso}</tspan>' for j, (_, iso, _) in enumerate(cols_)) + '</text>')
        for r_, (name, _) in enumerate(EXPOSURE_Q):
            yy = ty + 53 + r_ * 17
            o.append(f'<text x="{gx}" y="{yy}" fill="#e5e7eb" font-size="11.5">{esc(name)}' + "".join(
                f'<tspan x="{cx0 + cw * j}">{rows[r_][1][iso]}</tspan>' for j, (_, iso, rows) in enumerate(cols_)) + '</text>')
    o.append(f'<text x="{W - 14}" y="{H - 10}" fill="#6b7280" font-size="10" text-anchor="end">north up, east left; the limb and the '
             f'sunlit band exaggerated {PX_PER_KM:g} px/km; the Sun without limb darkening</text></svg>')
    return "".join(o)
