"""spacecraft_art.py - small schematic drawings of the spacecraft presets (spacecraft.PRESETS) for the Site tab, shown
in place of the map for an observer in space (a map at 0, 0 says nothing there). Own drawings: simple shapes, not
to scale, no photos (nothing to download or license). Standard library only.
"""
from pysyzygos.version import __version__  # noqa: F401  (every module records the version it belongs to)

W, H = 420, 300                                   # SVG view box
WRAP = 58                                         # characters per text line
BG = "#0b1020"                                    # night sky
STARS = ((30, 40), (70, 250), (120, 30), (200, 270), (260, 22), (330, 60), (395, 140), (380, 260), (20, 160),
         (160, 120), (300, 200), (240, 150))
METAL = "#cbd5e1"
GOLD = "#d4a017"
PANEL = "#1e3a8a"
PANEL_LINE = "#60a5fa"
FOIL = "#e5c07b"


def _panel(x, y, w, h, cells=4):
    """A solar panel: a dark blue rectangle with cell lines."""
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{PANEL}" stroke="{PANEL_LINE}" stroke-width="1"/>']
    for i in range(1, cells):
        xx = x + w * i / cells
        out.append(f'<line x1="{xx:.1f}" y1="{y}" x2="{xx:.1f}" y2="{y + h}" stroke="{PANEL_LINE}" '
                   'stroke-width="0.6"/>')
    out.append(f'<line x1="{x}" y1="{y + h / 2:.1f}" x2="{x + w}" y2="{y + h / 2:.1f}" stroke="{PANEL_LINE}" '
               'stroke-width="0.6"/>')
    return "".join(out)


def _tess():
    """TESS: a hexagonal bus, two solar wings, four camera tubes side by side under one sunshade."""
    s = [_panel(20, 175, 120, 50, 5), _panel(280, 175, 120, 50, 5),
         '<line x1="140" y1="200" x2="160" y2="200" stroke="#94a3b8" stroke-width="3"/>',
         '<line x1="260" y1="200" x2="280" y2="200" stroke="#94a3b8" stroke-width="3"/>',
         f'<polygon points="160,170 260,170 275,200 260,235 160,235 145,200" fill="{FOIL}" stroke="#8a6d1f"/>',
         f'<rect x="150" y="150" width="120" height="22" fill="{METAL}" stroke="#64748b"/>']
    for i in range(4):                                           # the four cameras, tilted along the 96 deg strip
        x = 158 + i * 28
        s.append(f'<rect x="{x}" y="72" width="20" height="78" rx="3" fill="#e2e8f0" stroke="#64748b"/>'
                 f'<ellipse cx="{x + 10}" cy="72" rx="10" ry="4" fill="#0f172a" stroke="#64748b"/>')
    s.append('<path d="M150,64 Q210,40 270,64 L270,72 L150,72 Z" fill="#f8fafc" opacity="0.85" stroke="#94a3b8"/>')
    return "".join(s), "4 cameras, 24° × 24° each: a 24° × 96° strip of sky per sector"


def _jwst():
    """Webb: the gold hexagonal mirror over the five-layer sunshield."""
    import math
    s = ['<polygon points="40,230 210,262 380,230 210,198" fill="#c4b5fd" opacity="0.35" stroke="#a78bfa"/>',
         '<polygon points="55,222 210,252 365,222 210,192" fill="#e9d5ff" opacity="0.5" stroke="#a78bfa"/>',
         '<polygon points="70,214 210,242 350,214 210,186" fill="#f5f3ff" opacity="0.7" stroke="#a78bfa"/>',
         '<rect x="200" y="180" width="20" height="30" fill="#64748b"/>']
    r, cx, cy = 18, 210, 105                                     # 18 hexagonal segments
    for q, rr in [(0, 0)] + [(k, 1) for k in range(6)] + [(k, 2) for k in range(12)]:
        if rr == 0:
            continue                                             # (the centre is the secondary's hole)
        if rr == 1:
            a = math.radians(60 * q + 30)
            x, y = cx + 2 * r * 0.87 * math.cos(a), cy + 2 * r * 0.87 * math.sin(a)
        else:
            a = math.radians(30 * q + 30)
            d = 4 * r * 0.87 if q % 2 == 0 else 3 * r
            x, y = cx + d * math.cos(a), cy + d * math.sin(a)
        pts = " ".join(f"{x + r * math.cos(math.radians(60 * k)):.1f},{y + r * math.sin(math.radians(60 * k)):.1f}"
                       for k in range(6))
        s.append(f'<polygon points="{pts}" fill="{GOLD}" stroke="#7c5a06" stroke-width="1"/>')
    s.append(f'<line x1="{cx - 60}" y1="{cy + 60}" x2="{cx}" y2="{cy - 2}" stroke="#94a3b8" stroke-width="2"/>'
             f'<line x1="{cx + 60}" y1="{cy + 60}" x2="{cx}" y2="{cy - 2}" stroke="#94a3b8" stroke-width="2"/>'
             f'<circle cx="{cx}" cy="{cy}" r="6" fill="#475569"/>')
    return "".join(s), "6.5 m mirror over a five-layer sunshield, near Sun-Earth L2"


def _hst():
    """Hubble: the silver tube with its aperture door and two solar wings."""
    s = [_panel(40, 55, 60, 190, 3), _panel(320, 55, 60, 190, 3),
         '<line x1="100" y1="150" x2="150" y2="150" stroke="#94a3b8" stroke-width="3"/>',
         '<line x1="270" y1="150" x2="320" y2="150" stroke="#94a3b8" stroke-width="3"/>',
         f'<rect x="150" y="60" width="120" height="190" rx="10" fill="{METAL}" stroke="#64748b"/>',
         '<rect x="150" y="200" width="120" height="50" rx="6" fill="#94a3b8" stroke="#64748b"/>',
         '<ellipse cx="210" cy="60" rx="60" ry="10" fill="#0f172a" stroke="#64748b"/>',
         '<path d="M150,60 L150,30 Q210,10 270,30 L270,60" fill="none" stroke="#94a3b8" stroke-width="3"/>']
    return "".join(s), "2.4 m telescope in low Earth orbit (~530 km)"


def _euclid():
    """Euclid: a tube under a flat sunshield covered with solar cells."""
    s = [f'<rect x="150" y="60" width="110" height="170" rx="6" fill="#f8fafc" stroke="#64748b"/>',
         '<ellipse cx="205" cy="60" rx="55" ry="9" fill="#0f172a" stroke="#64748b"/>',
         _panel(262, 50, 28, 200, 1),
         f'<rect x="140" y="230" width="130" height="26" fill="{FOIL}" stroke="#8a6d1f"/>']
    return "".join(s), "1.2 m wide-field survey telescope near Sun-Earth L2"


def _gaia():
    """Gaia: a cylinder on its wide round sunshield."""
    s = ['<ellipse cx="210" cy="225" rx="180" ry="32" fill="#1e3a8a" stroke="#60a5fa"/>',
         '<ellipse cx="210" cy="225" rx="120" ry="21" fill="#334155" stroke="#94a3b8"/>',
         f'<rect x="160" y="110" width="100" height="112" fill="{FOIL}" stroke="#8a6d1f"/>',
         f'<ellipse cx="210" cy="110" rx="50" ry="10" fill="{METAL}" stroke="#64748b"/>']
    return "".join(s), "the astrometry satellite (retired 2025), near Sun-Earth L2"


def _probe(name):
    """A deep-space probe: a body, a dish and (Lucy, Psyche) solar panels."""
    s = []
    if name == "LUCY":
        s += ['<circle cx="70" cy="150" r="58" fill="#1e3a8a" stroke="#60a5fa"/>',
              '<circle cx="350" cy="150" r="58" fill="#1e3a8a" stroke="#60a5fa"/>']
        note = "Trojan asteroid tour: two 7 m round solar arrays"
    elif name == "PSYCHE":
        s += [_panel(20, 125, 120, 50, 5), _panel(280, 125, 120, 50, 5)]
        note = "to the metal-rich asteroid (16) Psyche: solar-electric propulsion"
    else:
        s += ['<rect x="250" y="160" width="60" height="16" fill="#334155" stroke="#94a3b8"/>']
        note = "Kuiper belt probe: nuclear power (RTG), no solar panels"
    s += ['<line x1="128" y1="150" x2="170" y2="150" stroke="#94a3b8" stroke-width="3"/>',
          '<line x1="250" y1="150" x2="292" y2="150" stroke="#94a3b8" stroke-width="3"/>',
          f'<polygon points="170,120 250,120 260,190 160,190" fill="{FOIL}" stroke="#8a6d1f"/>',
          '<ellipse cx="210" cy="105" rx="62" ry="18" fill="#f1f5f9" stroke="#64748b"/>',
          '<line x1="210" y1="105" x2="210" y2="80" stroke="#64748b" stroke-width="2"/>']
    return "".join(s), note


def _orbit():
    """An own orbit or an unknown Horizons id: the center body with an orbit and a dot."""
    s = ['<circle cx="210" cy="150" r="46" fill="#1d4ed8" stroke="#93c5fd"/>',
         '<path d="M180,130 q15,-12 30,0 q10,10 25,4" stroke="#22c55e" stroke-width="7" fill="none" opacity="0.8"/>',
         '<ellipse cx="210" cy="150" rx="170" ry="70" fill="none" stroke="#fbbf24" stroke-dasharray="6 5"/>',
         '<rect x="368" y="138" width="16" height="16" fill="#e2e8f0" stroke="#64748b"/>',
         _panel(350, 141, 16, 10, 1), _panel(386, 141, 16, 10, 1)]
    return "".join(s), "positions from the orbit given (or JPL Horizons)"


DRAW = {"TESS": _tess, "JWST": _jwst, "HST": _hst, "EUCLID": _euclid, "GAIA": _gaia}


def svg(spacecraft, title="", lines=()):
    """The drawing of a spacecraft preset with its name and a few lines of text.

    spacecraft: str or None, preset key (spacecraft.PRESETS) or a Horizons id; None or '' = an own orbit
    title: str, the heading (e.g. 'TESS (Horizons -95)')
    lines: list of str, text lines under the drawing
    Returns: str, an SVG document
    """
    key = str(spacecraft or "").upper()
    if key in DRAW:
        body, note = DRAW[key]()
    elif key in ("LUCY", "PSYCHE", "NEW HORIZONS"):
        body, note = _probe(key)
    else:
        body, note = _orbit()
    esc = (lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    stars = "".join(f'<circle cx="{x}" cy="{y}" r="1.2" fill="#e2e8f0" opacity="0.8"/>' for x, y in STARS)
    import textwrap
    text = [w for t in [note] + [x for x in lines if x] for w in textwrap.wrap(str(t), WRAP)]
    h = H + 40 + 18 * len(text)
    rows = "".join(f'<text x="14" y="{H + 44 + 18 * i}" font-size="13" fill="#cbd5e1">{esc(t)}</text>'
                   for i, t in enumerate(text))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="100%" '
            f'style="max-height:430px" font-family="sans-serif">'
            f'<rect width="{W}" height="{h}" fill="{BG}" rx="6"/>{stars}{body}'
            f'<text x="14" y="{H + 20}" font-size="16" font-weight="bold" fill="#f8fafc">{esc(title)}</text>'
            f'{rows}<text x="{W - 10}" y="16" font-size="10" fill="#64748b" text-anchor="end">'
            'schematic, not to scale</text></svg>')
