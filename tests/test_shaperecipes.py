"""test_shaperecipes.py - shape-model formats (shapeformats.py), recipe sources and discovery (shaperecipes.py) with
made-up meshes and a stand-in web server (a dict of addresses), no network."""
import _testtmp  # noqa: F401  (temporary files in one folder, removed at exit)
import io
import json
import re
import os
import sys
import tempfile
import zipfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from pysyzygos import shapeformats as SF, shaperecipes as SR, shapemodels as SM, shapeview as SV  # noqa: E402

V0, F0 = SM.icosphere(2)
V0 = V0 * np.array([3.0, 2.0, 1.5])                  # an ellipsoid in km
N = len(F0)


def as_obj(V, F):
    return "# test\n" + "".join(f"v {x} {y} {z}\n" for x, y, z in V) + "".join(f"f {a+1} {b+1} {c+1}\n" for a, b, c in F)


def as_tri(V, F):
    return f"{len(V)} {len(F)}\n" + "".join(f"{x} {y} {z}\n" for x, y, z in V) + "".join(f"{a+1} {b+1} {c+1}\n" for a, b, c in F)


def as_vf(V, F, count=True):
    return (f"{len(V)} {len(F)}\n" if count else "") + "".join(f"{x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in V) \
        + "".join(f"{a+1} {b+1} {c+1}\n" for a, b, c in F)


def as_ply(V, F):
    return ("ply\nformat ascii 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\n"
            "element face %d\nproperty list uchar int vertex_indices\nend_header\n" % (len(V), len(F))
            + "".join(f"{x} {y} {z}\n" for x, y, z in V) + "".join(f"3 {a} {b} {c}\n" for a, b, c in F))


def as_icq(q=6, r=2.0):
    """A sphere of radius r in ICQ layout: 6 cube faces, (q+1)^2 points each, projected onto the sphere."""
    n = q + 1
    t = np.linspace(-1, 1, n)
    faces = []
    for axis in range(3):
        for sgn in (1, -1):
            for j in range(n):
                for i in range(n):
                    p = np.zeros(3)
                    p[axis] = sgn
                    a, b = [k for k in range(3) if k != axis]
                    p[a], p[b] = (t[i], t[j]) if sgn > 0 else (t[j], t[i])
                    faces.append(p / np.linalg.norm(p) * r)
    return f"{q}\n" + "".join(f"{x:.8f} {y:.8f} {z:.8f}\n" for x, y, z in faces)


vol0 = SM.volume(V0, F0)
for fmt, text in (("obj", as_obj(V0, F0)), ("tri", as_tri(V0, F0)), ("tri", as_vf(V0, F0)),
                  ("vertfacet", as_vf(V0, F0, count=False)), ("ply", as_ply(V0, F0))):
    assert SF.sniff(text.encode()) == fmt, (fmt, SF.sniff(text.encode()))
    V, F, got = SF.read_mesh(text.encode())
    assert got == fmt and len(F) == N and abs(SM.volume(V, F) - vol0) < 1e-3 * vol0, fmt
    c = SF.check_mesh(V, F)
    assert c["ok"] and c["open_edges"] == 0 and c["units"] == "km" and not c["flipped"], (fmt, c)

icq = as_icq()
assert SF.sniff(icq) == "icq"
Vq, Fq, _ = SF.read_mesh(icq)
assert len(Vq) == 6 * 7 * 7 - 12 * 7 + 8, len(Vq)             # shared edges and corners merged
cq = SF.check_mesh(Vq, Fq)
assert cq["ok"] and cq["open_edges"] == 0, cq
assert abs(cq["r_eq"] - 2.0) < 0.1, cq["r_eq"]                  # a coarse sphere, a bit inside
assert abs(SM.volume(Vq, Fq)) > 0

# checks: unit guesses, inward facets, holes, off-center meshes, unknown formats
s = (1.0 / vol0) ** (1 / 3)
assert SF.check_mesh(V0 * s, F0)["units"] == "unit_volume"
assert SF.check_mesh(V0 * 1000, F0, r_km=2.2)["units"] == "m"
assert SF.check_mesh(V0 * 1000, F0)["units"] == "m"
assert SF.check_mesh(V0, F0, r_km=2.0)["units"] == "km"
ci = SF.check_mesh(V0, F0[:, ::-1])
assert ci["ok"] and ci["flipped"] and "turned outward" in ci["notes"][0]
ch = SF.check_mesh(V0, F0[1:])
assert not ch["ok"] and "open edge" in ch["problems"][0]
co = SF.check_mesh(V0 + 10.0, F0)
assert not co["ok"] and "not centered" in co["problems"][0]
for bad in (b"hello world\n", b"", "ply\nformat binary_little_endian 1.0\nend_header\n"):
    try:
        SF.read_mesh(bad)
        raise AssertionError(bad)
    except ValueError:
        pass

# thinning keeps the shape
Vb, Fb = SM.icosphere(5)                                          # 20,480 facets
Vt, Ft = SF.thin(Vb * 4.0, Fb, keep=3000)
assert len(Ft) < 4000 and abs(SF.check_mesh(Vt, Ft)["r_eq"] - 4.0) < 0.2 and SF.check_mesh(Vt, Ft)["ok"]
assert SF.thin(V0, F0)[1] is F0

# spin formats
sp = SF.spin_damit("100 -40 7.5\n2451545.0 30\n")
assert sp["lambda_deg"] == 100 and sp["phi0_deg"] == 30 and sp["sigma_period_h"] is None
kv = SF.spin_keyvalue("Lambda = 100\nbeta: -40\nperiod = 7.5 # h\nt0 = 2451545.0\n")
assert kv["beta_deg"] == -40 and kv["phi0_deg"] == 0.0 and kv["time_scale"] == "JD"
try:
    SF.spin_keyvalue("lambda = 1\n")
    raise AssertionError("spin without period accepted")
except ValueError as e:
    assert "beta" in str(e) and "period" in str(e)

# ------------------------------------------------------------------------------------------------- recipes
assert SR.guess_number("https://x.org/models/433_eros/v003/shape.obj") == "433"
assert SR.guess_number("ast-2024-05-07-1620.obj") == "1620"
assert SR.template_of("https://x.org/a/433/433.obj", "433") == "https://x.org/a/{number}/433.obj"

root = tempfile.mkdtemp()
WEB = {}


def get(url):
    if url not in WEB:
        raise OSError(f"404 {url}")
    v = WEB[url]
    return v if isinstance(v, bytes) else v.encode()


recipe = dict(format=1, key="testsrc", title="Test shapes", credit="Tester et al. 2027", licence="CC BY 4.0",
              kind="per_object", pause_s=0.5, units="auto",
              index=dict(url="https://t.example/list", regex=r"ast\.php\?n=(?P<number>\d+)&id=(?P<id>\d+)"),
              models=dict(url="https://t.example/ast.php?n={number}&id={id}", regex=r"model=(?P<model>\d+)"),
              mesh=dict(url="https://t.example/m/{model}/shape.txt", format="auto"),
              spin=dict(url="https://t.example/m/{model}/spin", format="keyvalue"),
              meta=dict(page="https://t.example/m/{model}", regex=dict(version=r"Released (?P<v>\d{4}-\d\d-\d\d)",
                                                                      d_km=r"D = (?P<v>[\d.]+) km")))
assert SR.validate(recipe) == [], SR.validate(recipe)
for bad, word in ((dict(recipe, key="damit"), "built-in"), (dict(recipe, kind="x"), "kind"),
                  (dict(recipe, pause_s=0.1), "pause_s"), (dict(recipe, spin=None), "spin missing"),
                  (dict(recipe, mesh=dict(url="ftp://x/y")), "mesh.url"),
                  (dict(recipe, index=dict(url="https://t/l", regex="(\\d+)")), "number")):
    assert any(word in p for p in SR.validate(bad)), (word, SR.validate(bad))
os.makedirs(SR.folder(root))
with open(os.path.join(SR.folder(root), "testsrc.json"), "w") as f:
    json.dump(recipe, f)
with open(os.path.join(SR.folder(root), "broken.json"), "w") as f:
    json.dump(dict(recipe, key="Broken"), f)
with open(os.path.join(SR.folder(root), "later.draft.json"), "w") as f:
    json.dump(dict(recipe, key="later"), f)
msgs = []
assert set(SR.load(root, log=msgs.append)) == {"testsrc"}
assert any("broken.json left out" in m for m in msgs) and SR.drafts(root)[0].endswith("later.draft.json")
assert "testsrc" in SM.enabled(root) and SM.SOURCES["testsrc"]["recipe"]
assert not SM.enabled(root)["testsrc"]

WEB["https://t.example/list"] = ('<a href="ast.php?n=433&amp;id=12">Eros</a> <a href="ast.php?n=21&amp;id=3">'
                                 'Lutetia</a> <a href="ast.php?n=433&amp;id=12">again</a>')
WEB["https://t.example/ast.php?n=433&id=12"] = 'model=901 and model=902, model=901'
WEB["https://t.example/m/901/shape.txt"] = as_tri(V0 / 3.0 * 8.0, F0)                # km, 16 km long
WEB["https://t.example/m/902/shape.txt"] = as_tri(V0 * 1000, F0)                     # in metres
WEB["https://t.example/m/901/spin"] = "lambda = 11\nbeta = 17\nperiod = 5.27\nt0 = 2451000.5\nphi0 = 0\n"
WEB["https://t.example/m/902/spin"] = "lambda = 190\nbeta = -5\nperiod = 5.27\nt0 = 2451000.5\n"
WEB["https://t.example/m/901"] = "<p>Released 2020-05-01</p><p>D = 16.8 km</p>"
WEB["https://t.example/m/902"] = "<p>Released 2019-01-01</p>"
orig_get = SM._get
SM._get = get
try:
    assert SM.add(root, "testsrc", log=lambda s: None) == 2
    assert SR.index(root, "testsrc") == {"433": "12", "21": "3"}
    assert SM.has_model(root, "433") and SM.has_model(root, "21+P") and not SM.has_model(root, "1")
    assert SM.available(root, "21")
    got = SM.models_for(root, "433", log=lambda s: None)
    assert len(got) == 2, got
    by = {m["model_id"]: (m, V) for m, V, F in got}
    m1, v1 = by["433_901"]
    assert m1["units"] == "km" and m1["version"] == "2020-05-01" and m1["d_km"] == 16.8 and m1["format"] == "tri"
    assert m1["spin"]["lambda_deg"] == 11 and m1["label"] == "901" and m1["recipe"] == "testsrc.json"
    m2, v2 = by["433_902"]
    assert m2["units"] == "km" and abs(v2[:, 0].max() - 3.0) < 1e-3                 # metres turned into km
    assert SM.models_for(root, "433", log=lambda s: None) and len(SM.local_models(root, "433")) == 2   # no refetch
    WEB.pop("https://t.example/ast.php?n=21&id=3", None)                              # a fetch that fails
    logs = []
    assert SM.models_for(root, "21", log=logs.append) == [] and any("not fetched" in x for x in logs)
    st = {s: t for s, _, t in SM.status(root)}
    assert "(recipe)" in st["testsrc"] and "2 asteroids listed" in st["testsrc"] and "2 model(s)" in st["testsrc"]
    # a picture of a recipe model
    rec = dict(target_id="433", target_name="Eros", best_utc="2027-01-01T00:00:00", star_ra=100.0, star_dec=10.0,
               dist_au=1.0, offset_east_km=0.0, offset_north_km=2.0, motion_ra_ash=30.0, motion_dec_ash=0.0,
               speed_kms=10.0, r_km=8.4, max_duration_s=1.6, site_name="Test site")
    pic = SV.svg(rec, got)
    assert "<svg" in pic and "Tester et al. 2027" in pic and "2020-05-01" in pic, re.findall(">([^<]{8,})<", pic)
    SM.remove(root, "testsrc")
    assert not SR.index(root, "testsrc") and not SM.local_models(root, "433") and not SM.has_model(root, "433")

    # an archive recipe
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("set/1620_a.obj", as_obj(V0 * 0.4, F0))
        z.writestr("set/1620_a_spin.txt", "lambda = 50\nbeta = 60\nperiod = 7.7\nt0 = 2450000\n")
        z.writestr("set/4179_a.obj", as_obj(V0, F0[3:]))                              # not closed: refused
        z.writestr("set/4179_a_spin.txt", "lambda = 50\nbeta = 60\nperiod = 7.7\nt0 = 2450000\n")
        z.writestr("set/99_a.obj", as_obj(V0, F0))                                    # no spin: left out
    WEB["https://t.example/all.zip"] = buf.getvalue()
    arch = dict(format=1, key="testzip", title="Zip shapes", credit="Z", kind="archive", units="km",
                archive=dict(url="https://t.example/all.zip", mesh=r"(?P<number>\d+)_(?P<model>\w+)\.obj$",
                             spin=r"{number}_{model}_spin\.txt$", spin_format="keyvalue"))
    assert SR.validate(arch) == []
    with open(os.path.join(SR.folder(root), "testzip.json"), "w") as f:
        json.dump(arch, f)
    logs = []
    assert SM.add(root, "testzip", log=logs.append) == 1
    assert any("not closed" in x for x in logs) and any("no spin file" in x for x in logs), logs
    assert [m["model_id"] for m, _, _ in SM.models_for(root, "1620", fetch=False)] == ["1620_a"]

    # discovery: a page linking shape files, the file itself, a zip
    WEB["https://shapes.example.org/list.html"] = (
        '<a href="models/433/433_shape.obj">Eros</a> <a href="models/21/21_shape.obj">Lutetia</a> '
        '<a href="models/433/433_spin.txt">spin</a> <a href="models/5/broken.obj">x</a>')
    WEB["https://shapes.example.org/models/433/433_shape.obj"] = as_obj(V0, F0)
    WEB["https://shapes.example.org/models/21/21_shape.obj"] = as_obj(V0, F0)
    WEB["https://shapes.example.org/models/5/broken.obj"] = "nothing here"
    res = SR.discover("https://shapes.example.org/list.html", log=lambda s: None)
    r = res["recipe"]
    assert res["ok"] and r["key"] == "shapes" and r["kind"] == "per_object", r
    assert r["mesh"]["url"] == "https://shapes.example.org/models/{number}/433_shape.obj" or \
        r["mesh"]["url"] == "https://shapes.example.org/models/{number}/{number}_shape.obj" or "{number}" in r["mesh"]["url"]
    assert SR.parse_index(WEB["https://shapes.example.org/list.html"]
                          .replace('href="models', 'href="https://shapes.example.org/models'), r["index"]["regex"])
    assert "spin" in r["spin"]["url"] and any("asteroid numbers seen" in x for x in res["report"])
    assert any("still to fill in: credit" in x for x in SR.validate(r)), SR.validate(r)
    path = SR.save_draft(root, res)
    assert path.endswith("shapes.draft.json") and "shapes" not in SR.load(root)     # drafts are never used
    one = SR.discover("https://shapes.example.org/models/433/433_shape.obj", log=lambda s: None)
    assert one["ok"] and one["recipe"]["mesh"]["format"] == "obj" and "{number}" in one["recipe"]["mesh"]["url"]
    zres = SR.discover("https://t.example/all.zip", log=lambda s: None)
    assert zres["recipe"]["kind"] == "archive" and "(?P<number>" in zres["recipe"]["archive"]["mesh"]
    empty = SR.discover("https://t.example/m/902", log=lambda s: None)
    assert not empty["ok"] and any("no shape files" in x for x in empty["report"])
    # the CLI's check
    f = os.path.join(root, "x.ply")
    with open(f, "w") as fh:
        fh.write(as_ply(V0, F0))
    from pysyzygos import home
    home.HOME = root
    assert SM.main(["check", f, "--diameter", "4.4"]) == 0
    assert SM.main(["recipes"]) == 0
finally:
    SM._get = orig_get
    SM.SOURCES.pop("testsrc", None)
    SM.SOURCES.pop("testzip", None)
print("test_shaperecipes: all passed")
