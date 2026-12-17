"""checkfiles.py - the prediction's pictures for an observed recording, written beside its movie.

The Observation Manager's "Check prediction" searches the event again at the report's station. From that search three
files go into the movie folder, named like the movie (the only files PySyzygos ever writes there):

    <movie>-pysyzygos-preview.svg    the star field at the event, with the camera's field as the recording has it
    <movie>-pysyzygos-preview.pdf    the same as PDF (needs rsvg-convert, Inkscape, or a Chrome/Edge/Chromium browser)
    <movie>-pysyzygos-map.png        the shadow path near the station, as the report's map opens: center line, limits,
                                     1- and 3-sigma limits on OpenStreetMap, the station marked

The map is drawn here with Pillow (Web Mercator tiles, two connections at most as OpenStreetMap asks); no browser is
needed. Without network: the lines on a plain background.
"""
from pysyzygos.version import __version__, __url__
from pysyzygos import net, urls as U
import io, json, math, os, re, shutil, subprocess, sys, tempfile

TAG = "-pysyzygos-"
NAMES = (TAG + "preview.svg", TAG + "preview.pdf", TAG + "map.png")
SIZE = (1200, 800)                  # the map, px (without title and foot)
PAD, MAX_ZOOM = 70, 11              # as the report's map: room around station and nearest path point; closest zoom
TILE = 256
UA = f"PySyzygos/{__version__} (+{__url__})"


# ------------------------------------------------------------------------------------------------ the camera's field
def camera_field(folder, stem):
    """The recording's field from PyStarLight's plate solution.

    folder: str, the movie folder
    stem: str, the movie's name without extension
    Returns: (width, height) arcmin, or None"""
    try:
        with open(os.path.join(folder, stem + ".wcs.json"), encoding="utf-8") as fh:
            scale = float(json.load(fh)["orientation"]["scale_arcsec"])
        with open(os.path.join(folder, stem + ".event.json"), encoding="utf-8") as fh:
            m = json.load(fh)["recording"]["metadata"]
        w, h = float(m["WIDTH"]) * scale / 60, float(m["HEIGHT"]) * scale / 60
        return (w, h) if 0.5 < w < 1200 and 0.5 < h < 1200 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


# ------------------------------------------------------------------------------------------------ the map
def _xy(lat, lon, z):
    """Web Mercator pixel coordinates at zoom z."""
    n = TILE * 2 ** z
    s = math.sin(math.radians(max(min(lat, 85.05), -85.05)))
    return (lon + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def nearest(line, obs):
    """The point of a line nearest to a place (equirectangular: fine at this scale).

    line: list of [lat, lon]
    obs: (lat, lon)
    Returns: (lat, lon) or None"""
    k, best = math.cos(math.radians(obs[0])), None
    for (a0, o0), (a1, o1) in zip(line[:-1], line[1:]):
        ax, ay, bx, by = (o0 - obs[1]) * k, a0 - obs[0], (o1 - obs[1]) * k, a1 - obs[0]
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1.0)))
        px, py = ax + t * dx, ay + t * dy
        if best is None or px * px + py * py < best[0]:
            best = (px * px + py * py, obs[0] + py, obs[1] + px / k)
    return best[1:] if best else None


def view(points, size=SIZE):
    """The zoom and the top left corner that show all points with PAD around them.

    points: list of (lat, lon)
    size: (w, h) px
    Returns: (zoom int, x0, y0 px at that zoom)"""
    for z in range(MAX_ZOOM, -1, -1):
        p = [_xy(a, o, z) for a, o in points]
        xs, ys = [q[0] for q in p], [q[1] for q in p]
        if z == 0 or (max(xs) - min(xs) + 2 * PAD <= size[0] and max(ys) - min(ys) + 2 * PAD <= size[1]):
            return z, (max(xs) + min(xs) - size[0]) / 2, (max(ys) + min(ys) - size[1]) / 2


def _clip(a, b, w, h, m=20):
    """The part of segment a-b inside the picture (+ m px), or None (Liang-Barsky)."""
    t0, t1, dx, dy = 0.0, 1.0, b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] + m), (dx, w + m - a[0]), (-dy, a[1] + m), (dy, h + m - a[1])):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    return (a[0] + t0 * dx, a[1] + t0 * dy), (a[0] + t1 * dx, a[1] + t1 * dy)


def _line(draw, pts, color, width, dash, w, h, k):
    """A line of the path, dashed as in the report, on a picture enlarged k times."""
    on, off = ([float(x) for x in str(dash).replace(",", " ").split()] + [0, 0])[:2] if dash else (0, 0)
    for a, b in zip(pts[:-1], pts[1:]):
        c = _clip(a, b, w, h)
        if not c:
            continue
        (x0, y0), (x1, y1) = c
        n = math.hypot(x1 - x0, y1 - y0)
        if not on or not off or n == 0:
            draw.line([x0 * k, y0 * k, x1 * k, y1 * k], fill=color, width=max(1, round(width * k)))
            continue
        s = 0.0
        while s < n:
            e = min(n, s + on)
            draw.line([(x0 + (x1 - x0) * s / n) * k, (y0 + (y1 - y0) * s / n) * k, (x0 + (x1 - x0) * e / n) * k,
                       (y0 + (y1 - y0) * e / n) * k], fill=color, width=max(1, round(width * k)))
            s += on + off


def _tile(z, x, y, opener=None):
    import urllib.request
    req = urllib.request.Request(U.URL_OSM_TILES.format(z=z, x=x, y=y), headers={"User-Agent": UA})
    with (opener or net.urlopen)(req, timeout=15) as r:
        return r.read()


def label(name):
    """The legend's text of a KML line ('Centre line' -> 'center line')."""
    for start, text in (("Centre", "center line"), ("Center line at site height", "center line at station height"),
                        ("Shadow limit", "shadow limits"), ("1-sigma", "1-sigma limits"), ("3-sigma", "3-sigma limits"),
                        ("Satellite zone", "satellite zone"), ("Proper motion", "other proper motion")):
        if name.startswith(start):
            return text
    m = re.match(r"^Body \d+ (center|limit) (.+?)( [AB])?$", name)                # a binary's other body
    return f"{m[2]} {'center line' if m[1] == 'center' else 'limits'}" if m else name


def map_png(kml, out, title, foot="", tile=_tile):
    """Draw the path near the station.

    kml: str, the path's KML (search)
    out: str, the .png written
    title: str, the first line
    foot: str, the last line (the map's attribution is added)
    tile: callable(z, x, y) -> PNG bytes (tests)
    Returns: str, '' or what is missing ('no map tiles (offline?)')"""
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image, ImageDraw, ImageFont
    from pysyzygos import report
    d = report.kml_to_data(kml)
    pin = next((p for p in d["pins"] if p["name"] == "Observer"), None)
    centre = next((l["pts"] for l in d["lines"] if l["name"].startswith("Centre")), [])
    obs = (pin["lat"], pin["lon"]) if pin else None
    near = nearest(centre, obs) if obs and len(centre) > 1 else None
    pts = [p for p in (obs, near) if p] or [tuple(p) for p in centre]
    if not pts:
        raise ValueError("no path and no station in the KML")
    w, h = SIZE
    z, x0, y0 = view(pts)
    im = Image.new("RGB", (w, h), "#e8e6e1")
    n = 2 ** z
    want = [(tx, ty) for tx in range(int(x0 // TILE), int((x0 + w) // TILE) + 1)
            for ty in range(max(0, int(y0 // TILE)), min(n - 1, int((y0 + h) // TILE)) + 1)]

    def get(t):
        try:
            return t, Image.open(io.BytesIO(tile(z, t[0] % n, t[1]))).convert("RGB")
        except Exception:                                         # noqa: BLE001 (a missing tile: plain ground)
            return t, None
    got = 0
    with ThreadPoolExecutor(2) as ex:
        for (tx, ty), t in ex.map(get, want):
            if t is not None:
                im.paste(t, (round(tx * TILE - x0), round(ty * TILE - y0)))
                got += 1
    k = 2                                                         # lines and dots drawn twice as large, then reduced
    over = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    g = ImageDraw.Draw(over)
    px = lambda a, o: (lambda q: (q[0] - x0, q[1] - y0))(_xy(a, o, z))
    for l in d["lines"]:
        _line(g, [px(*p) for p in l["pts"]], l["color"], l["width"], l.get("dash"), w, h, k)
    font = lambda s: ImageFont.load_default(s)
    if obs:
        x, y = px(*obs)
        g.ellipse([(x - 8) * k, (y - 8) * k, (x + 8) * k, (y + 8) * k], fill="#e11d48", outline="white", width=3 * k)
        t = "Station"
        box = g.textbbox(((x + 16) * k, y * k), t, font=font(15 * k), anchor="lm")
        g.rounded_rectangle([box[0] - 5 * k, box[1] - 4 * k, box[2] + 5 * k, box[3] + 4 * k], 4 * k, fill="white")
        g.text(((x + 16) * k, y * k), t, font=font(15 * k), fill="#111827", anchor="lm")
    over = over.resize((w, h), Image.LANCZOS)
    im.paste(over, (0, 0), over)
    head, foot_h = 44, 66
    page = Image.new("RGB", (w, head + h + foot_h), "white")
    page.paste(im, (0, head))
    g = ImageDraw.Draw(page)
    g.text((14, head // 2), title, font=font(20), fill="#111827", anchor="lm")
    # scale bar: a round number of km, about a fifth of the width
    lat = obs[0] if obs else pts[0][0]
    kpp = 2 * math.pi * 6378.137 * math.cos(math.radians(lat)) / (TILE * 2 ** z)                 # km per px
    km = max((m * 10 ** e for e in range(-1, 5) for m in (1, 2, 5) if m * 10 ** e <= kpp * w / 5), default=1)
    bx, by = 16, head + h - 18
    g.rectangle([bx - 6, by - 24, bx + km / kpp + 10, by + 8], fill="white")
    g.line([bx, by, bx + km / kpp, by], fill="#111827", width=3)
    g.text((bx, by - 12), f"{km:g} km", font=font(14), fill="#111827", anchor="lm")
    x, y, seen = 14, head + h + 20, set()
    for l in d["lines"]:
        t, q = label(l["name"]), [px(*p) for p in l["pts"]]
        if t in seen or not any(_clip(a, b, w, h, 0) for a, b in zip(q[:-1], q[1:])):
            continue                                              # (only the lines in the picture)
        seen.add(t)
        _line(g, [(x, y), (x + 30, y)], l["color"], l["width"], l.get("dash"), w, page.height, 1)
        g.text((x + 36, y), t, font=font(14), fill="#374151", anchor="lm")
        x += 36 + g.textlength(t, font=font(14)) + 22
    g.text((14, head + h + 48), (foot + " · " if foot else "") + "Map data © OpenStreetMap contributors",
           font=font(13), fill="#6b7280", anchor="lm")
    page.save(out, "PNG", optimize=True)
    return "" if got else "no map tiles (offline?)"


# ------------------------------------------------------------------------------------------------ SVG -> PDF
def _browsers():
    """Chrome-like browsers that can print without a window."""
    out = [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge",
                                     "microsoft-edge", "chrome")]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            out += [os.path.join(base, *p) for p in (("Google", "Chrome", "Application", "chrome.exe"),
                                                     ("Microsoft", "Edge", "Application", "msedge.exe"))]
    out += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    return list(dict.fromkeys(p for p in out if p and os.path.isfile(p)))


def svg_to_pdf(svg, pdf, tools=None):
    """Convert a picture with the first program that can.

    svg, pdf: str, paths
    tools: list of (name, callable(svg, pdf, folder) -> command list) or None (all known)
    Returns: str, the program's name, or '' (none there, or all failed)"""
    def page(browser):
        def cmd(s, p, tmp):
            with open(s, encoding="utf-8") as fh:
                text = fh.read()
            m = re.search(r'<svg[^>]*?\bwidth="([\d.]+)(\w*)"[^>]*?\bheight="([\d.]+)(\w*)"', text)
            w, h = (f"{m[1]}{m[2] or 'px'}", f"{m[3]}{m[4] or 'px'}") if m else ("210mm", "297mm")
            f = os.path.join(tmp, "page.html")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><meta charset='utf-8'><style>@page{{size:{w} {h};margin:0}}body{{margin:0}}"
                         f"svg{{display:block}}</style>" + text[text.index("<svg"):])
            from pathlib import Path
            return [browser, "--headless", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                    "--user-data-dir=" + os.path.join(tmp, "profile"), "--print-to-pdf=" + p, Path(f).as_uri()]
        return cmd
    if tools is None:
        tools = [(n, f) for n, f in (("rsvg-convert", lambda s, p, t: ["rsvg-convert", "-f", "pdf", "-o", p, s]),
                                     ("inkscape", lambda s, p, t: ["inkscape", s, "--export-filename=" + p]))
                 if shutil.which(n)] + [(os.path.basename(b), page(b)) for b in _browsers()]
    for name, cmd in tools:
        tmp = tempfile.mkdtemp(prefix="pysyzygos-pdf-")
        try:
            out = os.path.join(tmp, "out.pdf")
            subprocess.run(cmd(os.path.abspath(svg), out, tmp), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           stdin=subprocess.DEVNULL, timeout=90)
            with open(out, "rb") as fh:
                if fh.read(5) != b"%PDF-":
                    continue
            shutil.move(out, pdf)
            return name
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return ""


# ------------------------------------------------------------------------------------------------ all of it
def there(folder, stem):
    """Are the pictures in the movie folder already? (The PDF may be missing: no program for it.)

    folder: str; stem: str
    Returns: bool"""
    return all(os.path.isfile(os.path.join(folder, stem + n)) for n in NAMES if not n.endswith(".pdf"))


def make(work, hit, site_name, title, folder, stem, log=print):
    """Make the pictures of a check's event in its folder and put them beside the movie.

    work: str, the check's folder (its search's preview SVG and KML)
    hit: dict, the event's record (target_id, best_utc)
    site_name: str, the station's name as the search had it (in the file names)
    title: str, the map's title
    folder: str, the movie folder
    stem: str, the movie's name without extension
    log: callable(str)
    Returns: (names written list of str, notes list of str: what could not be made and why)"""
    from pysyzygos.report import map_stem
    base = os.path.join(work, map_stem(hit["target_id"], hit["best_utc"], site_name))
    made, notes = [], []
    svg, pdf, png = (os.path.join(work, stem + n) for n in NAMES)
    if os.path.isfile(base + ".svg"):
        shutil.copyfile(base + ".svg", svg)
        made.append(svg)
        if svg_to_pdf(svg, pdf):
            made.append(pdf)
        else:
            notes.append("no PDF of the preview: install rsvg-convert (librsvg), Inkscape, Chrome or Edge")
    else:
        notes.append("no star field preview (no star catalog?)")
    if os.path.isfile(base + ".kml"):
        try:
            miss = map_png(base + ".kml", png, title, f"PySyzygos {__version__}")
            made.append(png)
            if miss:
                notes.append("map: " + miss)
        except Exception as ex:                                   # noqa: BLE001 (a picture never stops the check)
            notes.append(f"no map: {str(ex)[:120]}")
    out = []
    for p in made:
        to = os.path.join(folder, os.path.basename(p))
        try:
            shutil.copyfile(p, to + ".tmp")
            os.replace(to + ".tmp", to)
            out.append(os.path.basename(p))
        except OSError as ex:
            notes.append(f"the movie folder cannot be written ({ex.strerror or ex}): the pictures are in {work}")
            try:
                os.remove(to + ".tmp")
            except OSError:
                pass
            break
    log(f"pictures beside the movie: {', '.join(out) or 'none'}" + ("; " + "; ".join(notes) if notes else ""))
    return out, notes


if __name__ == "__main__":                                        # python -m pysyzygos.checkfiles in.svg out.pdf
    print(svg_to_pdf(sys.argv[1], sys.argv[2]) or "no program for it")
