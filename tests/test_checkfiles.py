"""checkfiles.py: the pictures of "Check prediction" beside a movie: the camera's field from the plate solution, the map
(view, dashes, legend, without network), SVG to PDF through stand-in programs, only our own files written into the
movie folder, and a folder that cannot be written. Made-up data; no network."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import io, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from PIL import Image
from pysyzygos import checkfiles as C, recordings as R
from pysyzygos.report import map_stem

d = tempfile.mkdtemp()
movie, work = os.path.join(d, "movie"), os.path.join(d, "work")
os.makedirs(movie), os.makedirs(work)
json.dump(dict(orientation=dict(scale_arcsec=2.4)), open(os.path.join(movie, "run.wcs.json"), "w"))
json.dump(dict(recording=dict(metadata=dict(WIDTH="400", HEIGHT="300"))), open(os.path.join(movie, "run.event.json"), "w"))
assert C.camera_field(movie, "run") == (16.0, 12.0) and C.camera_field(movie, "other") is None

# the view: station and nearest path point with room around, zoom 11 at most
assert C.nearest([[47.0, 10.0], [48.0, 10.0]], (47.5, 9.5)) == (47.5, 10.0)
z, x0, y0 = C.view([(47.0, 9.6), (47.0, 9.7)])
assert z == 11
z, x0, y0 = C.view([(40.0, 0.0), (55.0, 30.0)])
for a, o in ((40.0, 0.0), (55.0, 30.0)):
    x, y = C._xy(a, o, z)
    assert C.PAD <= x - x0 <= C.SIZE[0] - C.PAD and C.PAD <= y - y0 <= C.SIZE[1] - C.PAD, (z, x - x0, y - y0)
assert C._clip((-500, 10), (500, 10), 100, 100, 0) == ((0.0, 10.0), (100.0, 10.0)) and C._clip((-9, -9), (-1, -1), 100, 100, 0) is None
assert [C.label(n) for n in ("Centre line", "Shadow limit A", "1-sigma limit B", "Body 1 limit Patroclus A")] == [
    "center line", "shadow limits", "1-sigma limits", "Patroclus limits"]

hit = dict(target_id="617+S1", best_utc="2026-01-04T22:43:53.102")
base = os.path.join(work, map_stem(hit["target_id"], hit["best_utc"], "Testville"))
line = lambda n, o: (f"<Placemark><name>{n}</name><LineString><coordinates>{o},46,0 {o},47,0 {o},48,0</coordinates></LineString>"
                     f"</Placemark>")
open(base + ".kml", "w").write('<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>' + line("Centre line", 9.9)
                               + line("Shadow limit A", 9.2) + line("3-sigma limit A", 5.0)
                               + "<Placemark><name>Observer</name><Point><coordinates>9.6,47,0</coordinates></Point></Placemark></Document></kml>")
open(base + ".svg", "w").write('<svg xmlns="http://www.w3.org/2000/svg" width="560" height="634"/>')


def tile(z, x, y):
    b = io.BytesIO()
    Image.new("RGB", (256, 256), (200, 220, 200)).save(b, "PNG")
    asked.append((z, x, y))
    return b.getvalue()


asked, png = [], os.path.join(d, "m.png")
assert C.map_png(base + ".kml", png, "Title", "foot", tile=tile) == ""
im = Image.open(png).convert("RGB")
assert im.size == (C.SIZE[0], C.SIZE[1] + 110) and 12 <= len(asked) <= 30 and len(set(asked)) == len(asked), len(asked)
px = {c for _, c in im.getcolors(1 << 24)}
assert (225, 29, 72) in px and (21, 128, 61) in px, "station or center line missing"


def offline(*a):
    raise OSError("offline")


assert "offline" in C.map_png(base + ".kml", png, "Title", tile=offline) and os.path.getsize(png) > 1000

# SVG -> PDF: the first program that gives a PDF
py = lambda code: (lambda s, p, t: [sys.executable, "-c", code, p])
good = py("import sys; open(sys.argv[1],'wb').write(b'%PDF-1.4 x')")
tools = [("missing", lambda s, p, t: ["/no/such/program"]), ("wrong", py("import sys; open(sys.argv[1],'w').write('no')")), ("good", good)]
assert C.svg_to_pdf(base + ".svg", os.path.join(d, "o.pdf"), tools) == "good" and C.svg_to_pdf(base + ".svg", os.path.join(d, "p.pdf"), tools[:2]) == ""
assert not os.path.exists(os.path.join(d, "p.pdf"))

# all of it: three files with our names, nothing else touched; listed for the upload
C._tile, real = tile, C.svg_to_pdf
C.map_png.__defaults__ = ("", tile)
C.svg_to_pdf = lambda s, p: real(s, p, tools)
before = {n: os.path.getmtime(os.path.join(movie, n)) for n in os.listdir(movie)}
assert not C.there(movie, "run")
out, notes = C.make(work, hit, "Testville", "Title", movie, "run", log=lambda *a: None)
assert out == ["run" + n for n in C.NAMES] and notes == [] and C.there(movie, "run"), (out, notes)
assert set(os.listdir(movie)) == set(before) | set(out) and all(os.path.getmtime(os.path.join(movie, n)) == t for n, t in before.items())
assert [R.file_text(p, n) for p, n in R.discover(movie, "run") if "-pysyzygos-" in n] == ["PySyzygos map"] + ["PySyzygos star field"] * 2
C.svg_to_pdf = lambda s, p: ""
out, notes = C.make(work, hit, "Testville", "Title", movie, "run", log=lambda *a: None)
assert len(out) == 2 and "no PDF" in notes[0]
out, notes = C.make(work, hit, "Testville", "Title", os.path.join(d, "gone"), "run", log=lambda *a: None)
assert out == [] and "cannot be written" in notes[-1]
print("test_checkfiles: ok")
