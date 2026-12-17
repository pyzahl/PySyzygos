"""preview.py - event preview: the star field around the occulted star at the event time, as an SVG image.

Shows the stars of the local Gaia catalog (moved by proper motion to the event date) in a finder field a few times
larger than the camera's field of view, the camera frame centred on the target star, the target star, the asteroid's
position and its track (+/- 1 h), a scale bar and the north/east directions. Orientation: north up, east left, as seen
on the sky (a telescope may flip or rotate this). A magnifier in the top right corner (`zoom`, 10-50 arcsec) shows
the target star with its close neighbours: each star as a sharp core plus a halo of the seeing's size (where halos
overlap, the stars blend in a camera), neighbours labelled with G difference and separation, the asteroid's track
with second ticks, and per neighbour (hover) when the asteroid passes it and how far its shadow path lies from the
target star's.

Star look (style "photo", default since 2026-12-02; "classic" = the plain white dots before): after ESA's Gaia DR4
star-field renderings (ESA/Gaia/DPAC, the GaiaStars renderer by G. Jevardat: every star from its position and G, BP,
RP; reddened stars warm; a compact Moffat core with a faint halo; two thin diffraction spikes on the brightest only):
the colour from BP-RP (`star_color`, unknown: neutral white), the profile as a shared radial gradient per colour
(`_psf_defs`: Moffat core + halo), spikes on the field's brightest stars (`_spikes`). The magnifier uses the same.

Star names (2026-12-17): the brightest stars inside the camera frame and around it are labelled (`star_labels`), each
with the first name it has of HIP, TYC, UCAC4, Gaia (`star_name`); hovering a star shows its name too.

Standard library + numpy; the caller supplies the stars and the asteroid track (search.py does, with SPICE).
"""
from pysyzygos.version import __version__
import math, os
import numpy as np

SIZE = 560                                 # image width and height, px (field area)
DENSE_START, DENSE_KEEP = 4000, 1500      # very dense field (> DENSE_START stars): only the brightest DENSE_KEEP are
                                           # drawn normally, the fainter ones as small dim dots
MAX_STARS = 50000                          # at most this many stars drawn (the brightest): a very wide field (e.g. a
                                           # large preview_field_factor) once gave 3 M stars, 90 s and an SVG no browser opened
ZOOM_PX = 184                              # magnifier box, px (top right corner of the field)
ZOOM_MIN, ZOOM_MAX, ZOOM_DEFAULT = 10.0, 50.0, 30.0   # its field, arcsec (auto: 3 x the nearest neighbour's distance)
ZOOM_DMAG = 6.0                            # neighbours labelled up to this much fainter than the target
# star colours by Gaia BP-RP (blackbody-like scale from hot to cool; reddened stars come out warm, as in ESA's
# renderings): (bp_rp, (r, g, b)), interpolated; outside the table: its ends
COLOR_TABLE = ((-0.4, (155, 176, 255)), (0.0, (172, 192, 255)), (0.4, (228, 233, 255)), (0.7, (255, 246, 236)),
               (1.0, (255, 228, 196)), (1.5, (255, 204, 150)), (2.2, (255, 172, 104)), (3.2, (255, 140, 80)))
NEUTRAL = "#f8fafc"                        # no BP-RP
COLOR_BINS = 16                            # shared gradients (colour steps)
MOFFAT_A, MOFFAT_BETA = 0.10, 3.0          # core: (1 + (r/a)^2)^-beta, r in units of the drawn radius
HALO_B, HALO_LEVEL = 0.40, 0.10            # halo: level (1 + (r/b)^2)^-1.5
LABEL_PX, LABEL_CH = 9.5, 0.64             # star names: font size, px; character width / font size (DejaVu Sans digits)
LABEL_COLOR = "#a8b3c7"
LABEL_AVOID = 150                          # names keep clear of this many of the field's brightest stars
SPIKE_G, SPIKE_MAX = 9.5, 12               # spikes: stars brighter than G 9.5, at most the 12 brightest of a field


def camera_fov_arcmin(focal_mm, sensor_mm):
    """(width, height) of the camera field of view in arcmin."""
    return tuple(2 * math.degrees(math.atan(s / 2 / focal_mm)) * 60 for s in sensor_mm)


def _gnomonic(ra, dec, ra0, dec0):
    """Tangent-plane coordinates (arcmin) of (ra, dec) around (ra0, dec0): xi east, eta north."""
    ra, dec, ra0, dec0 = (np.radians(np.asarray(x, float)) for x in (ra, dec, ra0, dec0))
    cosc = np.sin(dec0) * np.sin(dec) + np.cos(dec0) * np.cos(dec) * np.cos(ra - ra0)
    xi = np.cos(dec) * np.sin(ra - ra0) / cosc
    eta = (np.cos(dec0) * np.sin(dec) - np.sin(dec0) * np.cos(dec) * np.cos(ra - ra0)) / cosc
    return np.degrees(xi) * 60, np.degrees(eta) * 60


def label_count(setting=5):
    """How many stars get a name: env PYSYZYGOS_STAR_NAMES (the System tab's switch: 0 off, 1 on), else the setting.

    setting: int, config preview_star_labels
    Returns: int, render_svg's labels; 0: no names
    """
    n, v = max(0, int(setting or 0)), (os.environ.get("PYSYZYGOS_STAR_NAMES") or "").strip()
    return 0 if v == "0" else (n or 5) if v == "1" else n


def star_name(hip="", tyc="", ucac4="", source_id="", release="Gaia DR3"):
    """A star's name for a label: the first it has of HIP, TYC, UCAC4 and Gaia.

    hip: str or int, Hipparcos number, '' or 0 without one
    tyc: str, Tycho-2 number ('1219-1987-1'), '' without one
    ucac4: str, UCAC4 number ('541-004475'), '' without one
    source_id: int or str, Gaia source_id; negative: -HIP (the bright-star add-on); '' or 0 without one
    release: str, the Gaia release the source_id belongs to
    Returns: str, e.g. 'HIP 11532'; '' without any name
    """
    h, t, u, s = (("" if v is None else str(v).strip()) for v in (hip, tyc, ucac4, source_id))
    h = h[:-2] if h.endswith(".0") else h
    if s.startswith("-") and h in ("", "0"):
        h = s[1:]
    if h not in ("", "0", "nan"):
        return f"HIP {h}"
    if t not in ("", "nan"):
        return f"TYC {t}"
    if u not in ("", "nan"):
        return f"UCAC4 {u}"
    return f"{release} {s}" if s not in ("", "0", "nan") and not s.startswith("-") else ""


def _hits(a, b, pad=1.5):
    """True if two boxes overlap or come closer than pad.

    a, b: (x0, y0, x1, y1) float, px
    pad: float, px
    Returns: bool
    """
    return a[0] - pad < b[2] and a[2] + pad > b[0] and a[1] - pad < b[3] and a[3] + pad > b[1]


def _name_text(b, name, size, color):
    """A star name as an SVG text element with a thin dark outline.

    b: (x0, y0, x1, y1), px, its box
    name: str
    size: float, font size, px
    color: str
    Returns: str
    """
    return (f'<text class="sname" x="{b[0]:.1f}" y="{b[1] + 0.82 * size + 0.5:.1f}" fill="{color}" font-size="{size}" '
            f'stroke="#05070f" stroke-width="2.5" stroke-opacity="0.75" paint-order="stroke">{_esc(name)}</text>')


def _first_free(boxes, taken, stars, lines, area=SIZE):
    """The first box clear of everything; in a crowded field then over faint stars, at last over the frame's lines.

    boxes: list of (x0, y0, x1, y1), px, best first
    taken, stars, lines: as in star_labels
    area: float, width and height of the field, px
    Returns: one of boxes, or None
    """
    boxes = [b for b in boxes if b[0] >= 3 and b[1] >= 3 and b[2] <= area - 3 and b[3] <= area - 3
             and not any(_hits(b, t) for t in taken)]
    return next((b for tier in (stars[:LABEL_AVOID] + lines, stars[:40] + lines, stars[:12]) for b in boxes
                 if not any(_hits(b, t) for t in tier)), None)


def star_labels(points, taken, stars=(), lines=(), size=LABEL_PX, area=SIZE):
    """Places star names beside their stars without covering each other or the picture's other parts
    (_first_free). A star without a free spot gets no name.

    points: list of (x, y, r, name), px; r the star's drawn radius; the most important first
    taken: list of (x0, y0, x1, y1), px, boxes never covered
    stars: list of boxes of the field's stars, brightest first: LABEL_AVOID of them are kept clear, at last 12
    lines: list of boxes covered only when nothing else is free (the camera frame)
    size: float, font size, px
    area: float, width and height of the field, px
    Returns: (list of str SVG text elements, list of their boxes (x0, y0, x1, y1))
    """
    out, boxes, taken, stars, lines = [], [], list(taken), list(stars), list(lines)
    for x, y, r, name in points:
        w, h, g = len(name) * LABEL_CH * size, 1.1 * size, r + 3
        d = 0.7 * g
        spots = ((x + g, y - h / 2), (x + d, y - d - h), (x + d, y + d), (x - g - w, y - h / 2), (x - d - w, y - d - h),
                 (x - d - w, y + d), (x - w / 2, y - g - h), (x - w / 2, y + g))
        b = _first_free([(x0, y0, x0 + w, y0 + h) for x0, y0 in spots], taken, stars, lines, area)
        if b is None:
            continue
        taken.append(b)
        boxes.append(b)
        out.append(_name_text(b, name, size, LABEL_COLOR))
    return out, boxes


def zoom_field_arcsec(sep_nearest=None, fixed=None):
    """The magnifier's field (arcsec): fixed if given, else 3 x the nearest neighbour's separation, 10-50 arcsec;
    30 arcsec without a neighbour within 25 arcsec."""
    if fixed:
        return float(np.clip(fixed, 1.0, 600.0))
    if sep_nearest is None or sep_nearest > 25.0:
        return ZOOM_DEFAULT
    return float(np.clip(3.0 * sep_nearest, ZOOM_MIN, ZOOM_MAX))


def _zoom_svg(z, target, field_scale, ox, oy, style="photo"):
    """The magnifier (module doc) as SVG elements; box at (ox, oy) in the field's pixels.
    z: dict(stars=dict(ra, dec, g), field_arcsec, track=[(s, ra, dec)] (seconds from the event), delta_km, r_km,
    seeing_arcsec)."""
    S, fa = ZOOM_PX, float(z["field_arcsec"])
    k = S / fa                                                          # px per arcsec
    c = S / 2
    out = [f'<g transform="translate({ox:.1f},{oy:.1f})">',
           '<defs><clipPath id="zclip"><rect width="%d" height="%d"/></clipPath>'
           '<radialGradient id="zhalo"><stop offset="0" stop-color="#f8fafc" stop-opacity="1"/>'
           '<stop offset="0.5" stop-color="#f8fafc" stop-opacity="0.45"/>'
           '<stop offset="1" stop-color="#f8fafc" stop-opacity="0"/></radialGradient></defs>' % (S, S),
           f'<rect width="{S}" height="{S}" fill="#02040a" stroke="#f43f5e" stroke-width="1.2"/>',
           '<g clip-path="url(#zclip)">']
    st = z.get("stars") or {}
    xi, eta = _gnomonic(st.get("ra", []), st.get("dec", []), target["ra"], target["dec"])
    xi, eta = np.asarray(xi, float) * 60, np.asarray(eta, float) * 60   # arcsec
    g = np.asarray(st.get("g", []), float)
    g0 = float(target["g"])
    photo = style == "photo"
    zc = np.asarray(st.get("bp_rp", np.full(len(g), np.nan)), float)
    if photo:
        out[1] = out[1].replace("</defs>", "") + _psf_defs("z", {b: c for b, c in (_color_bin(v) for v in zc)})[6:]
    # the asteroid's track: direction and speed for the per-star passing times and shadow offsets
    tr = z.get("track") or []
    u = rate = None
    if len(tr) > 1:
        ts = np.array([p[0] for p in tr], float)
        txi, teta = _gnomonic([p[1] for p in tr], [p[2] for p in tr], target["ra"], target["dec"])
        txi, teta = np.asarray(txi, float) * 60, np.asarray(teta, float) * 60
        d = np.array([txi[-1] - txi[0], teta[-1] - teta[0]])
        rate = float(np.hypot(*d) / (ts[-1] - ts[0])) if ts[-1] > ts[0] else None   # arcsec/s
        u = d / max(np.hypot(*d), 1e-12)
    seeing = float(z.get("seeing_arcsec") or 2.0)
    halo = max(seeing * k, 3.0)                                         # px: halo radius ~ the seeing FWHM
    labels = []
    for i in np.argsort(-g):                                            # faint first
        x, y = c - xi[i] * k, c - eta[i] * k
        if not (-halo <= x <= S + halo and -halo <= y <= S + halo):
            continue
        dg = g[i] - g0
        f = 10 ** (-0.4 * dg)                                           # flux relative to the target
        core = float(np.clip(1.4 + 3.6 * f ** 0.5, 1.2, 6.5))
        op = float(np.clip(0.25 + 0.6 * f ** 0.5, 0.18, 0.85))
        sep = float(np.hypot(xi[i], eta[i]))
        is_target = sep < 0.05 and abs(dg) < 0.3
        tip = f"G {g[i]:.2f}"
        if not is_target:
            pa = math.degrees(math.atan2(xi[i], eta[i])) % 360.0
            tip += f" (\u0394G {dg:+.2f}), {sep:.2f}\u2033 at PA {pa:.0f}\u00b0 from the target star"
            if u is not None and rate:
                along = xi[i] * u[0] + eta[i] * u[1]                    # arcsec along the asteroid's motion
                across = -xi[i] * u[1] + eta[i] * u[0]
                tip += f"; the asteroid passes it {along / rate:+.1f} s from the event"
                if z.get("delta_km"):
                    tip += (f", its shadow path {abs(math.radians(across / 3600.0) * z['delta_km']):,.0f} km "
                            f"from the target star's")
            if dg <= ZOOM_DMAG:
                labels.append((sep, x, y, core, f"\u0394G {dg:+.1f} \u00b7 {sep:.1f}\u2033"))
        if photo:
            b, col = _color_bin(zc[i])
            if math.isfinite(zc[i]):
                tip += f", BP\u2212RP {zc[i]:.2f}"
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{halo * 1.3:.1f}" fill="url(#z{"n" if b < 0 else b})" '
                       f'fill-opacity="{min(1.0, op + 0.25):.2f}"/>'
                       f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{core * 0.8:.1f}" fill="{col}"><title>{_esc(tip)}</title>'
                       f'</circle>')
        else:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{halo:.1f}" fill="url(#zhalo)" fill-opacity="{op:.2f}"/>'
                       f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{core:.1f}" fill="#f8fafc"><title>{_esc(tip)}</title></circle>')
    if len(tr) > 1:                                                     # the track, ticks in seconds
        pts = " ".join(f"{c - a * k:.1f},{c - b * k:.1f}" for a, b in zip(txi, teta))
        out.append(f'<polyline points="{pts}" fill="none" stroke="#f59e0b" stroke-width="1.2" stroke-dasharray="3 3"/>')
        for t_, a, b in zip(ts, txi, teta):
            out.append(f'<circle cx="{c - a * k:.1f}" cy="{c - b * k:.1f}" r="{2.2 if t_ == 0 else 1.3}" '
                       f'fill="#f59e0b"><title>{t_:+.0f} s</title></circle>')
    # the target star: open ring; neighbours: labels (closest first, no overlaps, at most 6)
    out.append(f'<circle cx="{c}" cy="{c}" r="{max(halo, 8) + 3:.1f}" fill="none" stroke="#f43f5e" '
               f'stroke-width="1" stroke-opacity="0.8"/>')
    placed = []
    for sep, x, y, core, text in sorted(labels)[:6]:
        lx, ly = x + core + 4, y - core - 2
        anchor = ""
        if lx + 70 > S:
            lx, anchor = x - core - 4, ' text-anchor="end"'
        while any(abs(ly - b) < 11 and abs(lx - a) < 70 for a, b in placed):
            ly += 11
        placed.append((lx, ly))
        out.append(f'<text x="{lx:.1f}" y="{ly:.1f}" fill="#fbbf24" font-size="10"{anchor}>{_esc(text)}</text>')
    out.append('</g>')
    # title strip (field, seeing) and bottom strip (scale bar, the asteroid's apparent size)
    bar = next((b for b in (1, 2, 5, 10, 20) if b * k >= S / 6), 20)
    out.append(f'<g font-size="10"><rect width="{S}" height="16" fill="#02040a" fill-opacity="0.75"/>'
               f'<text x="5" y="12" fill="#f43f5e">zoom {fa:.0f}\u2033</text>'
               f'<text x="{S - 5}" y="12" fill="#cbd5e1" text-anchor="end">seeing {seeing:.1f}\u2033 (halos)</text>'
               f'<rect y="{S - 16}" width="{S}" height="16" fill="#02040a" fill-opacity="0.75"/>'
               f'<path d="M6,{S - 8} h{bar * k:.1f}" stroke="#cbd5e1" stroke-width="1.5"/>'
               f'<text x="{bar * k + 10:.1f}" y="{S - 4}" fill="#cbd5e1">{bar}\u2033</text>')
    if z.get("delta_km") and z.get("r_km"):
        out.append(f'<text x="{S - 5}" y="{S - 4}" fill="#f59e0b" text-anchor="end"><title>the asteroid\'s track as '
                   f'seen from your site, dots every {abs(tr[1][0] - tr[0][0]) if len(tr) > 1 else 0:.0f} s; its '
                   f'apparent diameter</title>asteroid \u2300 {2 * math.degrees(z["r_km"] / z["delta_km"]) * 3.6e6:.0f} mas</text>')
    out.append('</g>')
    out.append('</g>')
    return out


def star_color(bp_rp):
    """Hex colour of a star from its BP-RP (COLOR_TABLE, linear between the rows); NEUTRAL when unknown."""
    try:
        c = float(bp_rp)
    except (TypeError, ValueError):
        return NEUTRAL
    if not math.isfinite(c):
        return NEUTRAL
    xs = [t[0] for t in COLOR_TABLE]
    rgb = [int(round(float(np.interp(c, xs, [t[1][k] for t in COLOR_TABLE])))) for k in range(3)]
    return "#%02x%02x%02x" % tuple(rgb)


def _color_bin(bp_rp):
    """(bin index, colour) of BP-RP on COLOR_BINS steps over the table's range; bin -1 = NEUTRAL."""
    try:
        c = float(bp_rp)
    except (TypeError, ValueError):
        return -1, NEUTRAL
    if not math.isfinite(c):
        return -1, NEUTRAL
    lo, hi = COLOR_TABLE[0][0], COLOR_TABLE[-1][0]
    k = int(np.clip(round((c - lo) / (hi - lo) * (COLOR_BINS - 1)), 0, COLOR_BINS - 1))
    return k, star_color(lo + k * (hi - lo) / (COLOR_BINS - 1))


def _psf_stops():
    """(offset, opacity) of the star profile over the drawn radius: Moffat core + faint halo, 0 at the edge."""
    out = []
    edge = (1 + (1 / MOFFAT_A) ** 2) ** -MOFFAT_BETA + HALO_LEVEL * (1 + (1 / HALO_B) ** 2) ** -1.5
    for r in (0, 0.03, 0.06, 0.1, 0.15, 0.22, 0.3, 0.4, 0.55, 0.7, 0.85, 1.0):
        v = (1 + (r / MOFFAT_A) ** 2) ** -MOFFAT_BETA + HALO_LEVEL * (1 + (r / HALO_B) ** 2) ** -1.5
        out.append((r, max(0.0, min(1.0, (v - edge) / (1 - edge)))))
    return out


def _psf_defs(prefix, used):
    """<radialGradient> defs, one per colour bin used (ids <prefix><bin>, bin -1 -> 'n'), and the spike gradients."""
    stops = _psf_stops()
    out = []
    for k, col in sorted(used.items()):
        gid = f"{prefix}{'n' if k < 0 else k}"
        out.append(f'<radialGradient id="{gid}">' + "".join(
            f'<stop offset="{o:.2f}" stop-color="{col}" stop-opacity="{a:.3f}"/>' for o, a in stops)
            + '</radialGradient>')
    for d, (x2, y2) in (("h", (1, 0)), ("v", (0, 1))):
        out.append(f'<linearGradient id="{prefix}s{d}" x1="0" y1="0" x2="{x2}" y2="{y2}">'
                   '<stop offset="0" stop-color="#ffffff" stop-opacity="0"/>'
                   '<stop offset="0.5" stop-color="#ffffff" stop-opacity="0.75"/>'
                   '<stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>')
    return "<defs>" + "".join(out) + "</defs>"


def _spikes(prefix, x, y, length, width=0.9):
    """Two thin diffraction spikes (a horizontal and a vertical bar fading to both ends) through (x, y)."""
    return (f'<rect x="{x - length:.1f}" y="{y - width / 2:.2f}" width="{2 * length:.1f}" height="{width:.2f}" '
            f'fill="url(#{prefix}sh)"/>'
            f'<rect x="{x - width / 2:.2f}" y="{y - length:.1f}" width="{width:.2f}" height="{2 * length:.1f}" '
            f'fill="url(#{prefix}sv)"/>')


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render_svg(stars, target, track, fov_arcmin, field_factor=3.0, title="", subtitle="", min_field_arcmin=10.0,
               disks=None, body_name=None, field_arcmin=None, corridor_arcsec=None, corridor_km=None, zoom=None,
               style="photo", labels=5, release="Gaia DR3"):
    """SVG text of the preview.
    stars: dict of arrays ra, dec (deg, at the event date), g (Gaia G), optional bp_rp (colours; style "photo") and
    hip, tyc, ucac4, source_id (names)
    target: dict ra, dec, g (the occulted star), optional name
    labels: names for this many of the brightest stars inside the camera frame and as many around it; 0: no names, not the
    target's either
    release: the Gaia release of source_id
    track: list of (minutes from the event, ra, dec) of the asteroid; must include 0
    fov_arcmin: (width, height) of the camera field.
    disks: planets and moons to draw at their angular size, [dict(ra, dec, r_arcsec, label, main)] (main: the
    occulting body; moon: marked with a "+" whatever its size); body_name: the occulting body's name for the legend (a planet or moon) instead of "asteroid";
    field_arcmin: the field size instead of the camera-based one (planets and moons: zoomed to their system).
    corridor_arcsec: half-width of the searched strip around the track (dotted lines; corridor_km for the legend).
    zoom: the magnifier (_zoom_svg's z), None for none."""
    fw, fh = fov_arcmin
    field = field_arcmin or max(field_factor * max(fw, fh), min_field_arcmin)   # square finder field, arcmin
    scale = SIZE / field                                               # px per arcmin
    cx = cy = SIZE / 2
    px = lambda xi: cx - xi * scale                                    # east left
    py = lambda eta: cy - eta * scale                                  # north up
    head = 74
    W, H = SIZE, SIZE + head
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
           f'font-family="system-ui,sans-serif">',
           f'<rect width="{W}" height="{H}" fill="#0b1020"/>',
           f'<text x="12" y="22" fill="#e5e7eb" font-size="15" font-weight="600">{_esc(title)}</text>',
           f'<text x="12" y="42" fill="#9ca3af" font-size="12">{_esc(subtitle)}</text>',
           f'<g transform="translate(0,{head})">',
           f'<rect width="{SIZE}" height="{SIZE}" fill="#05070f"/>']
    n_all = len(np.asarray(stars["g"]))
    if n_all > MAX_STARS:                                              # only the brightest (header line says so)
        keep = np.sort(np.argsort(np.asarray(stars["g"], float), kind="stable")[:MAX_STARS])
        stars = {k: np.asarray(v)[keep] for k, v in stars.items()}
    # stars, faint first so bright ones are drawn on top
    xi, eta = _gnomonic(stars["ra"], stars["dec"], target["ra"], target["dec"])
    g = np.asarray(stars["g"], float)
    order = np.argsort(-g)
    X, Y = px(np.asarray(xi, float)), py(np.asarray(eta, float))
    inside = (X >= 0) & (X <= SIZE) & (Y >= 0) & (Y <= SIZE)
    g_in = np.sort(g[inside])
    g_dim = float(g_in[DENSE_KEEP]) if len(g_in) > DENSE_START else None   # very dense: fainter than this dimmed
    g_max = float(g_in[-1]) if len(g_in) else 0.0
    photo = style == "photo"
    bp_rp = np.asarray(stars.get("bp_rp", np.full(len(g), np.nan)), float) if photo else None
    if photo:                                                          # shared gradients, then the stars
        bins = {k: _color_bin(bp_rp[k]) for k in order if inside[k]}
        out.append(_psf_defs("p", {b: c for b, c in bins.values()}))
        bright = [k for k in np.argsort(g) if inside[k] and g[k] < SPIKE_G][:SPIKE_MAX]
    idcols = [np.asarray(stars[c]) if c in stars else None for c in ("hip", "tyc", "ucac4", "source_id")]
    name_of = lambda k: star_name(*("" if c is None else c[k] for c in idcols), release=release)
    radius = lambda k: float(np.clip(0.8 + 0.55 * (16.5 - g[k]), 0.7, 7.5))
    for k in order:
        if not inside[k]:
            continue
        if g_dim is not None and g[k] > g_dim:                         # small, dim dot, fading towards the limit
            t = (g[k] - g_dim) / max(g_max - g_dim, 0.1)
            r, op = 0.85 - 0.4 * t, 0.38 - 0.22 * t
        else:
            r, op = radius(k), min(1.0, 0.45 + 0.08 * (16.5 - g[k]))
        faint = g_dim is not None and g[k] > g_dim                      # (no names on thousands of faint dots)
        nm = "" if faint else _esc(name_of(k))
        nm = f" \u00b7 {nm}" if nm else ""
        if not photo:
            out.append(f'<circle cx="{X[k]:.1f}" cy="{Y[k]:.1f}" r="{r:.2f}" fill="#f8fafc" fill-opacity="'
                       f'{op:.2f}"><title>G {g[k]:.2f}{nm}</title></circle>')
            continue
        b, col = bins[k]
        tip = f"G {g[k]:.2f}" + (f", BP\u2212RP {bp_rp[k]:.2f}" if math.isfinite(bp_rp[k]) else "") + nm
        if g_dim is not None and g[k] > g_dim:                         # dense field: the faint ones stay plain dots
            out.append(f'<circle cx="{X[k]:.1f}" cy="{Y[k]:.1f}" r="{r:.2f}" fill="{col}" fill-opacity="{op:.2f}">'
                       f'<title>{tip}</title></circle>')
            continue
        R = 2.6 * r + 0.8                                              # the profile's radius: core + halo
        out.append(f'<circle cx="{X[k]:.1f}" cy="{Y[k]:.1f}" r="{R:.2f}" fill="url(#p{"n" if b < 0 else b})" '
                   f'fill-opacity="{min(1.0, op + 0.15):.2f}"><title>{tip}</title></circle>')
    if photo:                                                          # spikes on top of the brightest
        for k in bright:
            out.append(_spikes("p", X[k], Y[k], float(np.clip(6 + 5.5 * (SPIKE_G - g[k]), 6, 55))))
    # camera frame
    out.append(f'<rect x="{cx - fw * scale / 2:.1f}" y="{cy - fh * scale / 2:.1f}" width="{fw * scale:.1f}" '
               f'height="{fh * scale:.1f}" fill="none" stroke="#38bdf8" stroke-width="1.5" stroke-dasharray="6 4"/>')
    out.append(f'<text x="{cx - fw * scale / 2 + 4:.1f}" y="{cy - fh * scale / 2 - 6:.1f}" fill="#38bdf8" '
               f'font-size="11">camera {fw:.1f}′ × {fh:.1f}′</text>')
    # translucent backing for the legend and scale bar (bottom left)
    leg_h = 56 + (18 if corridor_arcsec and track else 0)
    out.append(f'<rect x="8" y="{SIZE - 10 - leg_h}" width="320" height="{leg_h}" rx="4" fill="#05070f" fill-opacity="0.8"/>')
    # asteroid track and position
    if track:
        t = np.array([p[0] for p in track], float)
        axi, aeta = _gnomonic([p[1] for p in track], [p[2] for p in track], target["ra"], target["dec"])
        pts = " ".join(f"{px(a):.1f},{py(b):.1f}" for a, b in zip(axi, aeta))
        out.append(f'<polyline points="{pts}" fill="none" stroke="#f59e0b" stroke-width="1.5" stroke-dasharray="3 3"/>')
        if corridor_arcsec and len(t) > 1:                              # searched strip: track +/- half-width
            tx, ty = np.gradient(np.asarray(axi, float)), np.gradient(np.asarray(aeta, float))
            n = np.hypot(tx, ty)
            n[n == 0] = 1.0
            w = corridor_arcsec / 60.0                                  # arcmin
            for sgn in (1, -1):
                pts = " ".join(f"{px(a + sgn * w * -b_ / nn):.1f},{py(b + sgn * w * a_ / nn):.1f}"
                               for a, b, a_, b_, nn in zip(axi, aeta, tx, ty, n))
                out.append(f'<polyline points="{pts}" fill="none" stroke="#a3e635" stroke-width="1.2" '
                           f'stroke-dasharray="1 4" stroke-linecap="round" stroke-opacity="0.8"/>')
            out.append(f'<g font-size="11" fill="#a3e635"><path d="M16,{SIZE - 70} h22" stroke="#a3e635" stroke-width="1.2" '
                       f'stroke-dasharray="1 4" stroke-linecap="round"/><text x="44" y="{SIZE - 66}">search corridor '
                       f'±{corridor_arcsec:.1f}″' + (f' (±{corridor_km:,.0f} km)' if corridor_km else '') + '</text></g>')
        if len(t) > 1:                                                  # arrow at the end: direction of motion
            x1, y1, x0, y0 = px(axi[-1]), py(aeta[-1]), px(axi[-2]), py(aeta[-2])
            ang = math.atan2(y1 - y0, x1 - x0)
            a1, a2 = ang + 2.6, ang - 2.6
            out.append(f'<path d="M{x1:.1f},{y1:.1f} L{x1 + 7 * math.cos(a1):.1f},{y1 + 7 * math.sin(a1):.1f} '
                       f'M{x1:.1f},{y1:.1f} L{x1 + 7 * math.cos(a2):.1f},{y1 + 7 * math.sin(a2):.1f}" '
                       f'stroke="#f59e0b" stroke-width="1.5"/>')
        i0 = int(np.argmin(np.abs(t)))
        ax, ay = px(axi[i0]), py(aeta[i0])
        out.append(f'<path d="M{ax:.1f},{ay - 5:.1f} L{ax + 5:.1f},{ay:.1f} L{ax:.1f},{ay + 5:.1f} L{ax - 5:.1f},{ay:.1f} Z" '
                   f'fill="none" stroke="#f59e0b" stroke-width="1.5"><title>asteroid at the event</title></path>')
        out.append(f'<g font-size="11" fill="#f59e0b"><path d="M16,{SIZE - 52} h22" stroke="#f59e0b" stroke-width="1.5" '
                   f'stroke-dasharray="3 3"/><text x="44" y="{SIZE - 48}">{_esc(body_name or "asteroid")} track '
                   f'{t[0]:+.0f} to {t[-1]:+.0f} min, '
                   f'◇ at the event</text></g>')
    # planets and moons at their angular size (the occulting body brighter), labelled
    blocked = []                                                        # boxes the star names keep clear of
    placed = []                                                         # label positions (no overlaps)
    for dk in disks or []:
        dxi, deta = _gnomonic([dk["ra"]], [dk["dec"]], target["ra"], target["dec"])
        x, y, rr = px(dxi[0]), py(deta[0]), max(dk["r_arcsec"] / 60.0 * scale, 2.0)
        if -rr <= x <= SIZE + rr and -rr <= y <= SIZE + rr:
            fill = "#fde68a" if dk.get("main") else "#cbd5e1"
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rr:.1f}" fill="{fill}" fill-opacity="0.35" stroke="{fill}" '
                       f'stroke-width="1.2"><title>{_esc(dk["label"])}: radius {dk["r_arcsec"]:.1f}″</title></circle>')
            if dk.get("moon"):                                          # every moon: a "+" at its centre
                k = max(4.0, rr + 3.0)
                out.append(f'<path d="M{x - k:.1f},{y:.1f} H{x + k:.1f} M{x:.1f},{y - k:.1f} V{y + k:.1f}" '
                           f'stroke="#22d3ee" stroke-width="1.3"><title>{_esc(dk["label"])}</title></path>')
            left = x + rr + 4 + 7 * len(dk["label"]) > SIZE - 4             # near the right edge: label on the left
            lx, ly = (x - rr - 4, y - rr - 2) if left else (x + rr + 4, y - rr - 2)
            while any(abs(ly - py_) < 12 and abs(lx - px_) < 60 for px_, py_ in placed):
                ly += 12
            placed.append((lx, ly))
            wl = 7 * len(dk["label"])
            blocked += [(x - rr, y - rr, x + rr, y + rr), (lx - wl if left else lx, ly - 10, lx if left else lx + wl, ly + 3)]
            out.append(f'<text x="{lx:.1f}" y="{ly:.1f}" fill="{fill}" font-size="11"'
                       + (' text-anchor="end"' if left else '') + f'>{_esc(dk["label"])}</text>')
    # target star
    r = 11
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#f43f5e" stroke-width="1.8"/>')
    out.append(f'<path d="M{cx - r - 9},{cy} H{cx - r - 2} M{cx + r + 2},{cy} H{cx + r + 9} '
               f'M{cx},{cy - r - 9} V{cy - r - 2} M{cx},{cy + r + 2} V{cy + r + 9}" stroke="#f43f5e" stroke-width="1.8"/>')
    out.append(f'<text x="{cx + r + 12}" y="{cy + 4}" fill="#f43f5e" font-size="12">G {target["g"]:.2f}</text>')
    if zoom:                                                            # magnifier, top right, with a leader line
        ox, oy = SIZE - ZOOM_PX - 8, 8
        out.append(f'<path d="M{cx + 8},{cy - 8} L{ox},{oy + ZOOM_PX}" stroke="#f43f5e" stroke-width="0.8" '
                   f'stroke-opacity="0.6" stroke-dasharray="2 3"/>')
        out += _zoom_svg(zoom, target, scale, ox, oy, style=style)
    # compass (north up, east left) and scale bar
    out.append(f'<g stroke="#9ca3af" stroke-width="1.5" fill="#9ca3af" font-size="12">'
               f'<path d="M{SIZE - 30},{SIZE - 30} V{SIZE - 70} M{SIZE - 30},{SIZE - 30} H{SIZE - 70}"/>'
               f'<text x="{SIZE - 35}" y="{SIZE - 75}" stroke="none">N</text>'
               f'<text x="{SIZE - 86}" y="{SIZE - 26}" stroke="none">E</text></g>')
    bar = max(1, round(field / 5))                                      # arcmin
    out.append(f'<g stroke="#9ca3af" stroke-width="2" font-size="12" fill="#9ca3af">'
               f'<path d="M16,{SIZE - 22} H{16 + bar * scale:.1f}"/>'
               f'<text x="16" y="{SIZE - 30}" stroke="none">{bar}′</text></g>')
    # star names: the target's, then the brightest stars'
    fx0, fx1, fy0, fy1 = cx - fw * scale / 2, cx + fw * scale / 2, cy - fh * scale / 2, cy + fh * scale / 2
    panels = [(0, SIZE - 12 - leg_h, 330, SIZE), (SIZE - 90, SIZE - 88, SIZE, SIZE)]               # legend, compass
    if zoom:
        panels.append((SIZE - ZOOM_PX - 10, 0, SIZE, ZOOM_PX + 10))
    blocked += panels + [(cx - 21, cy - 21, cx + 21, cy + 21), (cx + r + 10, cy - 7, cx + r + 62, cy + 6),   # target, "G ..."
                         (fx0, fy0 - 17, fx0 + 120, fy0 - 3)]                                    # "camera ..."
    frame = [(fx0, fy0, fx1, fy0), (fx0, fy1, fx1, fy1), (fx0, fy0, fx0, fy1), (fx1, fy0, fx1, fy1)]
    if track and len(track) > 1:                                        # the track, as a chain of small boxes
        tx, ty = px(np.asarray(axi, float)), py(np.asarray(aeta, float))
        for a0, b0, a1, b1 in zip(tx[:-1], ty[:-1], tx[1:], ty[1:]):
            for s in np.linspace(0, 1, max(2, min(400, int(math.hypot(a1 - a0, b1 - b0) / 4) + 1))):
                x, y = a0 + s * (a1 - a0), b0 + s * (b1 - b0)
                blocked.append((x, y, x, y))
    seen = [k for k in np.argsort(g, kind="stable") if inside[k] and math.hypot(X[k] - cx, Y[k] - cy) > 12
            and not any(p[0] <= X[k] <= p[2] and p[1] <= Y[k] <= p[3] for p in panels)]
    dots = [(X[k] - radius(k), Y[k] - radius(k), X[k] + radius(k), Y[k] + radius(k)) for k in seen[:LABEL_AVOID]]
    if labels and target.get("name"):                                              # below or above "G ...", else around the target
        n, tx0 = len(target["name"]) * LABEL_CH * 10, cx + r + 12
        spots = [(tx0, cy + 8), (tx0, cy - 20), (cx - 24 - n, cy - 5), (tx0 + 54, cy - 5), (cx - n / 2, cy + 23),
                 (cx - n / 2, cy - 35)]
        spots = [(x, y, x + n, y + 11) for x, y in spots]
        box = _first_free(spots, blocked, dots, frame) or spots[0]
        out.append(_name_text(box, target["name"], 10, "#f43f5e"))
        blocked.append(box)
    if labels:
        framed = lambda k: fx0 <= X[k] <= fx1 and fy0 <= Y[k] <= fy1
        chosen = [k for k in seen if framed(k)][:labels] + [k for k in seen if not framed(k)][:labels]
        out += star_labels([(X[k], Y[k], radius(k), n) for k in chosen for n in [name_of(k)] if n], blocked, dots, frame)[0]
    out.append("</g>")
    out.append(f'<text x="12" y="60" fill="#6b7280" font-size="11">'
               f'field {field:.0f}′ · stars to G {float(np.max(g)) if len(g) else 0:.1f}'
               + (f' (brightest {MAX_STARS:,} of {n_all:,})' if n_all > MAX_STARS else '')
               + (f' · dense: fainter than G {g_dim:.1f} dimmed' if g_dim is not None else '') + ' · N up, E left</text>')
    out.append("</svg>")
    return "\n".join(out)
