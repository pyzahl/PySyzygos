"""moonview.py - a picture of an asteroid's possible satellite from Gaia DR4's model, for one event: the satellite's
orbit projected onto the fundamental plane (as its shadow would fall, with the bands across the track where the
satellite's shadow can pass and the observer's track), and the system seen from above its orbit pole.

Gaia DR4's candidates (binaries.dr4: astrometric wobble of the light center) give the separation in primary radii and
the size ratio satellite/primary, each for two possible solutions (A: usually a small moon, B: a near-equal pair), and
the orbit pole (ecliptic). The satellite's place on its orbit (phase) is not known: the picture shows where it can be.
Circular orbit assumed.

    geometry(record, entry)    numbers in km on the fundamental plane and in the orbit plane (no SPICE)
    svg(g)                     the picture (two panels and a legend), pure
    picture(record)            svg(geometry(...)) for a favorite's record, or None without a DR4 model
"""
from pysyzygos.version import __version__
from pysyzygos.constants import OBLIQUITY_J2000_ARCSEC
import math

import numpy as np

N_ORBIT = 181                  # points on an orbit
N_GHOSTS = 8                   # possible satellite places drawn on each orbit
PANEL = 300                    # px, each panel's width and height
COLORS = {"A": "#7c3aed", "B": "#ea580c"}     # solution A (purple), B (orange)


def _f(v):
    """A record value as a float, None for empty or NaN."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


# Math: MV.1 (slide MV): an ecliptic direction (lon, lat) -> J2000 equatorial: rotation about x by the obliquity eps
def ecliptic_to_j2000(lon_deg, lat_deg):
    """Unit vector in J2000 (equatorial) of an ecliptic J2000 direction.

    lon_deg: float, deg, ecliptic longitude
    lat_deg: float, deg, ecliptic latitude
    Returns: (3,) float, unit vector
    """
    l, b, e = math.radians(lon_deg), math.radians(lat_deg), math.radians(OBLIQUITY_J2000_ARCSEC / 3600.0)
    x, y, z = math.cos(b) * math.cos(l), math.cos(b) * math.sin(l), math.sin(b)
    return np.array([x, math.cos(e) * y - math.sin(e) * z, math.sin(e) * y + math.cos(e) * z])


# Math: MV.2, MV.3 (slide MV): sky axes x = east = (0,0,1) x z, y = north = z x x (z toward the star, as the
# fundamental plane FP);
# orbit plane axes u1 = p x z / |p x z| (in the sky plane too), u2 = p x u1; a satellite at angle t:
# a (cos t u1 + sin t u2), on the plane (east, north) = (q.x, q.y), across the track = (east, north).(-m_n, m_e)
def geometry(record, entry):
    """The satellite picture's numbers for one event: orbits on the fundamental plane and in the orbit plane, the
    bands across the track where the satellite's shadow can pass, the observer's track.

    record: dict, the event's record (star_ra/star_dec deg, r_km, motion_ra_ash/motion_dec_ash "/h, offset_east_km/
        offset_north_km: the shadow axis minus the observer on the plane, km; best_utc, max_duration_s)
    entry: dict, Gaia DR4's candidate (binaries.dr4: r_km, windows, models)
    Returns: dict (R_km, gaia_r_km, pole (lon, lat) or None, aspect_deg or None, pole_sky (east, north) of the pole's
        unit vector or None, pole_z = pole . z (> 0: the pole points away from us, toward the star) or None, motion
        (east, north) unit, solutions [dict(name, sep, k, a_km, rs_km, fp [(east, north)] km, top [(x, y)] km, band
        (lo, hi) km across, left of the motion +)], observer_across_km or None, period_h, p_noise, n_models, target), or
        None without a usable model. Without a pole (none in Gaia's DR4 table: a model gives both or neither) the orbit's orientation is not
        known: fp is the circle of radius a the moon stays inside, whatever the orientation, and the band +-(a + rs).
    """
    models = [m for m in (entry or {}).get("models", []) if m and (m[0] or m[2])]
    rg = _f((entry or {}).get("r_km"))
    ra, dec = _f(record.get("star_ra")), _f(record.get("star_dec"))
    if not models or not rg or ra is None or dec is None:
        return None
    with_pole = [m for m in models if m[8] is not None and m[9] is not None]
    m = (with_pole or models)[0]
    z = np.array([math.cos(math.radians(dec)) * math.cos(math.radians(ra)),
                  math.cos(math.radians(dec)) * math.sin(math.radians(ra)), math.sin(math.radians(dec))])
    ex = _unit(np.cross([0.0, 0.0, 1.0], z))
    ny = np.cross(z, ex)
    if with_pole:
        p = ecliptic_to_j2000(m[8], m[9])
        pz = float(np.clip(p @ z, -1.0, 1.0))
        u1 = np.cross(p, z)
        u1 = _unit(u1) if np.linalg.norm(u1) > 1e-9 else ex      # pole along the line of sight: any axis
        u2 = np.cross(p, u1)
    else:                                                         # unknown pole: the envelope, a circle in the sky
        p, pz, u1, u2 = None, None, ex, ny
    mra, mde = _f(record.get("motion_ra_ash")), _f(record.get("motion_dec_ash"))
    mot = _unit([mra, mde]) if mra is not None and mde is not None and (mra or mde) else np.array([-1.0, 0.0])
    across = np.array([-mot[1], mot[0]])                          # left of the motion
    t = np.linspace(0.0, 2.0 * math.pi, N_ORBIT)
    sols = []
    for name, sep, k in (("A", m[0], m[4]), ("B", m[2], m[6])):
        if not sep or k is None:
            continue
        a, rs = sep * rg, k * rg
        q = a * (np.cos(t)[:, None] * u1 + np.sin(t)[:, None] * u2)
        fp = np.stack([q @ ex, q @ ny], axis=1)
        cross = fp @ across
        sols.append(dict(name=name, sep=sep, k=k, a_km=a, rs_km=rs, fp=fp.tolist(),
                         top=np.stack([a * np.cos(t), a * np.sin(t)], axis=1).tolist(),
                         band=(float(cross.min() - rs), float(cross.max() + rs))))
    if not sols:
        return None
    dx, dy = _f(record.get("offset_east_km")), _f(record.get("offset_north_km"))
    obs = None if dx is None or dy is None else float(np.array([-dx, -dy]) @ across) + 0.0   # observer minus the axis
    ws = sorted((entry.get("windows") or []), key=lambda w: (w[5] if w[5] is not None else 1e9))
    tid, name = str(record.get("target_id", "")).strip(), str(record.get("target_name") or "").strip()
    return dict(R_km=_f(record.get("r_km")) or rg, gaia_r_km=rg, pole=(m[8], m[9]) if p is not None else None,
                aspect_deg=math.degrees(math.acos(pz)) if p is not None else None,
                pole_sky=[float(p @ ex), float(p @ ny)] if p is not None else None, pole_z=pz,
                motion=mot.tolist(), solutions=sols,
                observer_across_km=obs, period_h=ws[0][0] if ws else None, p_noise=ws[0][5] if ws else None,
                n_models=len(with_pole or models), target=name or tid, utc=str(record.get("best_utc") or "")[:19],
                duration_s=_f(record.get("max_duration_s")))


def _txt(x, y, s, size=11, anchor="start", color="#334155", weight="normal"):
    s = str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{color}" '
            f'font-weight="{weight}">{s}</text>')


def _arrow(x0, y0, x1, y1, color, w=1.6, dash=""):
    ang = math.atan2(y1 - y0, x1 - x0)
    h = [(x1 - 8 * math.cos(ang - 0.4), y1 - 8 * math.sin(ang - 0.4)),
         (x1 - 8 * math.cos(ang + 0.4), y1 - 8 * math.sin(ang + 0.4))]
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{color}" stroke-width="{w}"{d}/>'
            f'<polygon points="{x1:.1f},{y1:.1f} {h[0][0]:.1f},{h[0][1]:.1f} {h[1][0]:.1f},{h[1][1]:.1f}" '
            f'fill="{color}"/>')


def _poly(pts, color, w=1.5, dash="", fill="none", opacity=1.0):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="{fill}" stroke="{color}" '
            f'stroke-width="{w}" stroke-opacity="{opacity}"{d}/>')


def _ghosts(pts, rs, to_px, s, color, numbers=False, center=None):
    """Faint satellite disks at N_GHOSTS places along an orbit (its phase is unknown); numbers: each place's number
    beside it, outward from center (the same numbers in both panels: where a place puts the satellite's shadow)."""
    out = []
    for i in range(N_GHOSTS):
        x, y = to_px(*pts[int(i * (len(pts) - 1) / N_GHOSTS)])
        r = max(rs * s, 1.5)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{color}" fill-opacity="0.22" '
                   f'stroke="{color}" stroke-opacity="0.5" stroke-width="0.8"/>')
        if numbers:
            dx, dy = x - center[0], y - center[1]
            d = math.hypot(dx, dy) or 1.0
            out.append(_txt(x + dx / d * (r + 7), y + dy / d * (r + 7) + 3.5, i + 1, 9.5, "middle", color, "bold"))
    return "".join(out)


def _wrap(text, width):
    """Lines of at most width characters, broken at spaces."""
    lines, cur = [], ""
    for w in text.split(" "):
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    return lines + ([cur] if cur else [])


def _fp_panel(g, x0, y0):
    """The fundamental-plane panel: east left, north up, km; bands parallel to the motion."""
    sols, R = g["solutions"], g["R_km"]
    ext = max([s["a_km"] + s["rs_km"] for s in sols] + [R])
    obs = g["observer_across_km"]
    if obs is not None and abs(obs) < 3 * ext:
        ext = max(ext, abs(obs))
    sc = (PANEL / 2 - 22) / (ext * 1.08)
    cx, cy = x0 + PANEL / 2, y0 + PANEL / 2 + 6
    to_px = lambda e, n: (cx - e * sc, cy - n * sc)
    me, mn = g["motion"]
    ac = (-mn, me)
    big = 3 * ext

    def band(lo, hi):
        pts = [(ac[0] * d + me * s_, ac[1] * d + mn * s_) for d, s_ in ((lo, -big), (lo, big), (hi, big), (hi, -big))]
        return " ".join("%.1f,%.1f" % to_px(*q) for q in pts)

    def line(d):
        (xa, ya), (xb, yb) = to_px(ac[0] * d - me * big, ac[1] * d - mn * big), to_px(ac[0] * d + me * big, ac[1] * d + mn * big)
        return xa, ya, xb, yb

    cid = f"fpclip{int(x0)}"
    out = [f'<clipPath id="{cid}"><rect x="{x0}" y="{y0 + 18}" width="{PANEL}" height="{PANEL - 18}"/></clipPath>',
           f'<rect x="{x0}" y="{y0 + 18}" width="{PANEL}" height="{PANEL - 18}" fill="#f8fafc" stroke="#cbd5e1"/>',
           _txt(x0 + PANEL / 2, y0 + 12, "Fundamental plane (as the shadows fall)", 12, "middle", "#0f172a", "bold"),
           f'<g clip-path="url(#{cid})">']
    for s in sols:
        out.append(f'<polygon points="{band(*s["band"])}" fill="{COLORS[s["name"]]}" fill-opacity="0.08"/>')
        for d in s["band"]:
            xa, ya, xb, yb = line(d)
            out.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="{COLORS[s["name"]]}" '
                       f'stroke-width="0.8" stroke-dasharray="{"" if s["name"] == "A" else "4 3"}" stroke-opacity="0.7"/>')
    out.append(f'<polygon points="{band(-R, R)}" fill="#64748b" fill-opacity="0.18"/>')
    if obs is not None:
        xa, ya, xb, yb = line(obs)
        out.append(f'<line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" stroke="#dc2626" stroke-width="1.4" '
                   f'stroke-dasharray="6 4"/>')
    for s in sols:
        pts = [to_px(*q) for q in s["fp"]]
        if g["pole"] is None:                                     # tilt unknown: the moon stays inside the circle
            out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{(s["a_km"] + s["rs_km"]) * sc:.1f}" '
                       f'fill="{COLORS[s["name"]]}" fill-opacity="0.07"/>')
            out.append(_poly(pts, COLORS[s["name"]], 1.2, "2 3" if s["name"] == "A" else "6 4"))
            continue
        out.append(_poly(pts, COLORS[s["name"]], 1.6, "" if s["name"] == "A" else "5 3"))
        out.append(_ghosts(s["fp"], s["rs_km"], to_px, sc, COLORS[s["name"]], s is sols[0], (cx, cy)))
    out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(R * sc, 2):.1f}" fill="#475569" fill-opacity="0.85"/>')
    out.append(_pole_marker(g, cx, cy, max(R * sc, 2)))
    out.append("</g>")
    ax, ay = x0 + 30, y0 + PANEL - 30                              # the motion's direction
    out.append(_arrow(ax - me * 18, ay + mn * 18, ax + me * 18, ay - mn * 18, "#0f172a"))
    out.append(_txt(ax, ay + 24, "motion", 10, "middle"))
    nx, ny_ = x0 + PANEL - 26, y0 + 46                             # compass: north up, east left
    out.append(_arrow(nx, ny_, nx, ny_ - 18, "#64748b", 1.2) + _arrow(nx, ny_, nx - 18, ny_, "#64748b", 1.2))
    out.append(_txt(nx, ny_ - 22, "N", 10, "middle", "#64748b") + _txt(nx - 26, ny_ + 4, "E", 10, "middle", "#64748b"))
    return "".join(out)


POLE_COLOR = "#0f766e"


def _pole_marker(g, cx, cy, rpx):
    """The orbit pole at the primary on the fundamental plane: its axis projected (length by its foreshortening), the
    end pointing toward us solid with an arrow, the far end dashed; nearly along the line of sight a dot (toward us)
    or a cross (away). '' without a pole.

    g: dict, geometry()
    cx, cy: float, px, the primary's center
    rpx: float, px, the primary's radius
    Returns: str (SVG)
    """
    if g["pole"] is None:
        return ""
    de, dn = g["pole_sky"]
    toward = g["pole_z"] < 0                                      # z points to the star: -z toward us
    L = 2.2 * rpx + 24                                            # the axis' full (unforeshortened) half length
    vx, vy = -de * L, -dn * L                                     # east left, north up
    if math.hypot(vx, vy) < rpx + 6:                              # along the line of sight
        k = rpx * 0.45
        mark = (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{k:.1f}" fill="none" stroke="#ffffff" stroke-width="1.5"/>'
                + (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.8" fill="#ffffff"/>' if toward else
                   f'<path d="M{cx - k * .7:.1f},{cy - k * .7:.1f}L{cx + k * .7:.1f},{cy + k * .7:.1f}M{cx - k * .7:.1f},'
                   f'{cy + k * .7:.1f}L{cx + k * .7:.1f},{cy - k * .7:.1f}" stroke="#ffffff" stroke-width="1.5"/>'))
        return mark + _txt(cx + rpx + 4, cy - rpx - 2, "pole " + ("toward us" if toward else "away"), 10, "start",
                           POLE_COLOR, "bold")
    u = math.hypot(vx, vy)
    ux, uy = vx / u, vy / u
    out = []
    for sign, near in ((1, toward), (-1, not toward)):           # + end: the pole; - end: the opposite pole
        x0, y0 = cx + sign * ux * rpx, cy + sign * uy * rpx       # from the disk's edge outward
        x1, y1 = cx + sign * vx, cy + sign * vy
        if sign == 1:
            out.append(_arrow(x0, y0, x1, y1, POLE_COLOR, 2.0, "" if near else "4 3"))
            out.append(_txt(x1 + ux * 10, y1 + uy * 10 + 4, "pole", 10, "middle", POLE_COLOR, "bold"))
        else:
            out.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{POLE_COLOR}" '
                       f'stroke-width="2"{"" if near else " stroke-dasharray=\"4 3\""}/>')
    return "".join(out)


def _top_panel(g, x0, y0):
    """The orbit-plane panel: seen from above the orbit pole, the line of sight (toward the star) pointing down."""
    sols, R = g["solutions"], g["R_km"]
    ext = max([s["a_km"] + s["rs_km"] for s in sols] + [R])
    sc = (PANEL / 2 - 22) / (ext * 1.08)
    cx, cy = x0 + PANEL / 2, y0 + PANEL / 2 + 6
    to_px = lambda x, y: (cx + x * sc, cy - y * sc)
    known = g["pole"] is not None
    out = [f'<rect x="{x0}" y="{y0 + 18}" width="{PANEL}" height="{PANEL - 18}" fill="#f8fafc" stroke="#cbd5e1"/>',
           _txt(x0 + PANEL / 2, y0 + 12, "From above the orbit pole" if known else "The orbit, face-on (pole not known)",
                12, "middle", "#0f172a", "bold")]
    for s in sols:
        pts = [to_px(*q) for q in s["top"]]
        out.append(_poly(pts, COLORS[s["name"]], 1.6, "" if s["name"] == "A" else "5 3"))
        out.append(_ghosts(s["top"], s["rs_km"], to_px, sc, COLORS[s["name"]], known and s is sols[0], (cx, cy)))
        if not known:
            continue
        a = s["a_km"]                                             # the orbit's sense (counterclockwise from above)
        (xa, ya), (xb, yb) = to_px(a * math.cos(0.95), a * math.sin(0.95)), to_px(a * math.cos(1.2), a * math.sin(1.2))
        out.append(_arrow(xa, ya, xb, yb, COLORS[s["name"]], 1.6))
    out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(R * sc, 2):.1f}" fill="#475569" fill-opacity="0.85"/>')
    if not known:
        out.append(_txt(x0 + 8, y0 + 34, "sizes and distances only: the tilt toward us is not known", 10))
        return "".join(out)
    k = max(R * sc, 2) * 0.45                                     # the pole points at us here: a dot
    out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{k:.1f}" fill="none" stroke="#ffffff" stroke-width="1.5"/>'
               f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.8" fill="#ffffff"/>')
    out.append(_arrow(cx, cy + max(R * sc, 2) + 4, cx, y0 + PANEL - 8, "#0f172a", 1.2, "3 3"))
    out.append(_txt(cx + 6, y0 + PANEL - 10, "toward the star", 10, "start"))
    out.append(_txt(x0 + 8, y0 + 34, f"line of sight {g['aspect_deg']:.0f}° from the pole", 10))
    return "".join(out)


def svg(g):
    """The picture: fundamental plane (left), orbit plane from above the pole (right), legend below.

    g: dict, geometry()
    Returns: str (SVG)
    """
    W, gap = 2 * PANEL + 20, 20
    legend = []
    for s in g["solutions"]:
        lo, hi = s["band"]
        legend.append((COLORS[s["name"]],
                       f"Solution {s['name']}: satellite {s['sep']:g} primary radii out (~{s['a_km']:.0f} km), size "
                       f"ratio {s['k']:g} (~{2 * s['rs_km']:.0f} km across); its shadow: {lo:+.0f} to {hi:+.0f} km "
                       f"across the track"))
    obs = g["observer_across_km"]
    if obs is not None:
        inside = [s["name"] for s in g["solutions"] if s["band"][0] <= obs <= s["band"][1]]
        legend.append(("#dc2626", f"Your site (red dashed): {round(obs) + 0:+d} km across the track (+ = left of the motion); "
                                  + (f"inside the satellite band of {' and '.join(inside)}" if inside else
                                     "outside the satellite bands")))
    legend.append(("#475569", f"Primary: radius {g['R_km']:.1f} km (gray band: its shadow path)"
                   + (f"; Gaia's model radius {g['gaia_r_km']:g} km" if abs(g['gaia_r_km'] - g['R_km']) > 0.05 * g['R_km']
                      else "")))
    per = (f"wobble period {g['period_h']:g} h" if g["period_h"] else "") + (
        f", noise probability {g['p_noise']:g} %" if g["p_noise"] is not None else "")
    if g["pole"] is not None:
        legend.append((POLE_COLOR, f"Orbit pole (ecliptic) {g['pole'][0]:g}°, {g['pole'][1]:+g}°"
                       + (f" (first of {g['n_models']} pole solutions)" if g["n_models"] > 1 else "")
                       + ": at the primary its direction on the plane, solid where it points toward us, dashed behind"
                       + " (a primary's spin axis is usually close to its moon's orbit pole)"))
    else:
        legend.append((POLE_COLOR, "Orbit pole: not in Gaia's model, so the orbit's tilt is not known. On the plane the "
                                   "moon stays inside the shaded circles (its distance), its shadow within the bands"))
    if per:
        legend.append(("#334155", per[0].upper() + per[1:]))
    legend.append(("#334155", "Gaia DR4 candidate (astrometric wobble), not confirmed. Circular orbit assumed; the "
                              "satellite's place on it is not known: faint disks show possible places."))
    if g["pole"] is not None:
        legend.append(("#334155", "Numbers: the same places of the satellite in both panels."))
    width = int((W - 24) / 5.7)
    legend = [(c, lines) for c, t in legend for lines in [_wrap(t, width)]]
    H = PANEL + 34 + sum(14 * len(lines) + 2 for _, lines in legend) + 10
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'font-family="sans-serif"><rect width="{W}" height="{H}" fill="#ffffff"/>',
           _txt(W / 2, 14, f"{g['target']} · {g['utc'].replace('T', ' ')} UT · possible satellite (Gaia DR4)", 13,
                "middle", "#0f172a", "bold"),
           _fp_panel(g, 0, 22), _top_panel(g, PANEL + gap, 22)]
    y = PANEL + 22 + 22
    for color, lines in legend:
        out.append(f'<rect x="4" y="{y - 9}" width="10" height="10" fill="{color}" fill-opacity="0.7"/>')
        for ln in lines:
            out.append(_txt(20, y, ln, 10.5))
            y += 14
        y += 2
    out.append("</svg>")
    return "".join(out)


def picture(record):
    """The satellite picture of an event (favorites panel), or None when Gaia DR4 has no model for the asteroid.

    record: dict, the event's record
    Returns: str (SVG) or None
    """
    from pysyzygos import binaries
    tid = str(record.get("target_id", "")).strip()
    if not tid.isdigit():
        return None
    g = geometry(record, binaries.dr4(tid))
    return svg(g) if g else None
