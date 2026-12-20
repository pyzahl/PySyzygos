"""moonview.py: Gaia DR4's satellite model drawn on the fundamental plane and from above the orbit pole: projections
in cases with a known answer, the bands across the track, the observer's side, the SVG."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
os_env = __import__("os").environ; os_env["PYSYZYGOS_PLANE_VIEW"] = "telescope"   # never the user's GUI choice
import math, os, sys
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import moonview as M, binaries as B
from pysyzygos.constants import OBLIQUITY_J2000_ARCSEC

eps = math.radians(OBLIQUITY_J2000_ARCSEC / 3600.0)
assert np.allclose(M.ecliptic_to_j2000(0, 90), [0, -math.sin(eps), math.cos(eps)]), "ecliptic north pole"
assert np.allclose(M.ecliptic_to_j2000(90, 0), [0, math.cos(eps), math.sin(eps)])


def eq_to_ecl(v):
    """J2000 unit vector -> ecliptic (lon, lat) deg (inverse of ecliptic_to_j2000, for the test cases)."""
    x, y, z = v
    ye, ze = math.cos(eps) * y + math.sin(eps) * z, -math.sin(eps) * y + math.cos(eps) * z
    return math.degrees(math.atan2(ye, x)) % 360, math.degrees(math.asin(max(-1, min(1, ze))))


def entry(pole_vec, sep=(4.0, 6.0), k=(0.1, 0.9), r=10.0):
    lon, lat = eq_to_ecl(pole_vec)
    return dict(r_km=r, windows=[[12.5, 0.1, 3.0, 0.3, 5.0, 0.2, 2.0, 12.0]],
                models=[[sep[0], 0.5, sep[1], 0.6, k[0], 0.02, k[1], 0.02, lon, lat, 1.0]])


ra, dec = 30.0, 20.0                                    # the star
z = np.array([math.cos(math.radians(dec)) * math.cos(math.radians(ra)),
              math.cos(math.radians(dec)) * math.sin(math.radians(ra)), math.sin(math.radians(dec))])
east = np.cross([0, 0, 1], z); east /= np.linalg.norm(east)
north = np.cross(z, east)
rec = dict(target_id="12345", target_name="(12345) Test", star_ra=ra, star_dec=dec, r_km=10.0, motion_ra_ash=20.0,
           motion_dec_ash=0.0, offset_east_km=0.0, offset_north_km=-25.0, best_utc="2027-01-05T03:12:44.1")

# pole along the line of sight: the orbit is a circle of radius a on the plane; bands +- (a + rs)
g = M.geometry(rec, entry(z))
assert abs(g["aspect_deg"]) < 0.01 and len(g["solutions"]) == 2
a = g["solutions"][0]
rad = np.hypot(*np.array(a["fp"]).T)
assert np.allclose(rad, 40.0, atol=1e-6), (rad.min(), rad.max())
assert np.allclose(a["band"], (-41.0, 41.0), atol=0.01), a["band"]
b = g["solutions"][1]
assert abs(b["a_km"] - 60.0) < 1e-9 and abs(b["rs_km"] - 9.0) < 1e-9 and np.allclose(b["band"], (-69.0, 69.0), atol=0.01)

# pole to the north on the sky, motion east: the orbit is a line along east, the band only the satellite's size
g = M.geometry(rec, entry(north))
assert abs(g["aspect_deg"] - 90.0) < 0.01
fp = np.array(g["solutions"][0]["fp"])
assert np.abs(fp[:, 1]).max() < 1e-6 and abs(np.abs(fp[:, 0]).max() - 40.0) < 1e-6
assert np.allclose(g["solutions"][0]["band"], (-1.0, 1.0), atol=1e-6)
assert np.allclose(g["motion"], [1.0, 0.0])
# the axis is 25 km south of the observer: the observer is 25 km north = left of an eastward motion (+)
assert abs(g["observer_across_km"] - 25.0) < 1e-9
assert g["period_h"] == 12.5 and g["p_noise"] == 0.2 and g["n_models"] == 1

# pole at 60 deg from the line of sight: an ellipse with axes a and a cos 60
p = math.cos(math.radians(60)) * z + math.sin(math.radians(60)) * north
g = M.geometry(rec, entry(p))
fp = np.array(g["solutions"][0]["fp"])
assert abs(g["aspect_deg"] - 60.0) < 0.01
assert abs(np.abs(fp[:, 0]).max() - 40.0) < 1e-3 and abs(np.abs(fp[:, 1]).max() - 20.0) < 1e-3
# the same places in both panels: place 0 (u1 = p x z) lies in the sky plane (top view x axis)
assert abs(np.hypot(*fp[0]) - 40.0) < 1e-6 and g["solutions"][0]["top"][0] == [40.0, 0.0]

# the picture: valid SVG, both panels, the legend's facts
s = M.svg(g)
root = ET.fromstring(s)
text = " ".join(t.text or "" for t in root.iter("{http://www.w3.org/2000/svg}text"))
for want in ("Fundamental plane", "From above the orbit pole", "Solution A", "Solution B", "+25 km across",
             "inside the satellite band of B", "line of sight 60° from the pole", "Wobble period 12.5 h", "Orbit pole (ecliptic)"):
    assert want in text, want
assert "Gaia's model radius" not in text, "same radius: no second one named"

# the pole marker: at 60 deg from the line of sight toward the star it points away from us (dashed), north on the plane
assert np.allclose(g["pole_sky"], [0.0, math.sin(math.radians(60))], atol=1e-9) and g["pole_z"] > 0
mark = M._pole_marker(g, 100.0, 100.0, 10.0)
assert ">pole</text>" in mark and 'stroke-dasharray="4 3"' in mark.split("<polygon")[0], "away from us: the tip dashed"
gt = M.geometry(rec, entry(-p))                                 # the pole toward us: tip solid, the far end dashed
mt = M._pole_marker(gt, 100.0, 100.0, 10.0)
assert 'stroke-dasharray' not in mt.split("<polygon")[0] and 'stroke-dasharray' in mt.split("<polygon")[1]
assert "pole toward us" in M._pole_marker(M.geometry(rec, entry(-z)), 100.0, 100.0, 10.0)
assert "pole away" in M._pole_marker(M.geometry(rec, entry(z)), 100.0, 100.0, 10.0)

# no pole in the model (about a third of them): the orbit's tilt is unknown, the moon stays within a (circle on the
# plane), its shadow within +-(a + rs) across the track; no pole marker, no numbered places
e0 = entry(z)
e0["models"][0][8] = e0["models"][0][9] = None
g0 = M.geometry(rec, e0)
assert g0["pole"] is None and g0["aspect_deg"] is None and g0["pole_sky"] is None
assert np.allclose(np.hypot(*np.array(g0["solutions"][0]["fp"]).T), 40.0) and np.allclose(g0["solutions"][0]["band"], (-41, 41))
s0 = M.svg(g0)
t0 = " ".join(t.text or "" for t in ET.fromstring(s0).iter("{http://www.w3.org/2000/svg}text"))
assert "pole not known" in t0 and "not in Gaia's model" in t0 and "Numbers:" not in t0 and ">pole<" not in s0
assert M._pole_marker(g0, 0, 0, 5) == ""
e2 = entry(north)                                               # a second model with a pole wins over one without
e2["models"].insert(0, list(e0["models"][0]))
assert M.geometry(rec, e2)["pole"] is not None and M.geometry(rec, e2)["n_models"] == 1

# none without a model, a star or for non-numbered targets
assert M.geometry(rec, None) is None and M.geometry(rec, dict(r_km=5.0, windows=[], models=[])) is None
assert M.geometry(dict(rec, star_ra=""), entry(z)) is None
assert M.picture(dict(rec, target_id="P:Jupiter")) is None
old = B.dr4
try:
    B.dr4 = lambda n: entry(z) if str(n) == "12345" else None
    assert M.picture(rec).startswith("<svg") and M.picture(dict(rec, target_id="99")) is None
finally:
    B.dr4 = old
# what Gaia DR4 tells, and the '+moon?' bubble: its category, and the picture's link only with a model
assert B.dr4_kind(None) is None and B.dr4_kind(entry(z)) == "orbit" and B.dr4_kind(e0) == "size"
assert B.dr4_kind(dict(r_km=5.0, windows=[], models=[[None] * 10 + [1.0]])) == "wobble"
from pysyzygos import report as R
old_strong, old_short, old_lookup = B.dr4_strong, B.short, B.lookup
try:
    B.short, B.lookup = (lambda n: "+moon?"), (lambda n: None)
    ev = dict(tid="12345", utc="2027-01-05T03:12:44.100", site_name="Site 2", label="(12345) Test")
    B.dr4_strong = lambda n: entry(z)
    m = R.binary_mark("12345", ev)
    assert '<span class="bink">orbit</span>' in m and 'data-moonsrc="/api/moonview.svg?tid=12345&amp;' in m, m
    assert "utc=2027-01-05T03%3A12%3A44.100" in m and "site=Site+2" in m and "key=" not in m
    assert "a suspected moon with a model" in m and "Click: the moon" in m
    mf = R.binary_mark("12345", dict(ev, fav=dict(key="12345_20270105T0312")))
    assert "key=12345_20270105T0312" in mf
    assert "data-moonsrc" not in R.binary_mark("12345"), "no event: no link"
    B.dr4_strong = lambda n: dict(r_km=5.0, windows=[], models=[[None] * 10 + [1.0]])
    mw = R.binary_mark("12345", ev)
    assert '<span class="bink">wobble</span>' in mw and "data-moonsrc" not in mw and "wobble only" in mw
    old_text = B.text; B.text = lambda n: "known moon"
    B.short, B.lookup = (lambda n: "+moon"), (lambda n: {"name": "Test"})   # a known moon Gaia modeled too
    B.dr4_strong = lambda n: entry(z)
    mk = R.binary_mark("12345", ev)
    assert '>+moon <span class="bink">DR4 orbit</span>' in mk and "data-moonsrc" in mk, mk
    B.dr4_strong = lambda n: dict(r_km=5.0, windows=[], models=[[None] * 10 + [1.0]])
    assert "bink" not in R.binary_mark("12345", ev)       # known moon, wobble only: nothing added
    B.short, B.lookup, B.text = (lambda n: "+moon?"), (lambda n: None), old_text
    B.dr4_strong = lambda n: None                          # no strong candidate: as before
    assert R.binary_mark("12345", ev) == '<sup class="bin" title="">+moon?</sup>' or "bink" not in R.binary_mark("12345", ev)
finally:
    B.dr4_strong, B.short, B.lookup = old_strong, old_short, old_lookup
# the side the plane is seen from (planeview): a moon 30 km east of the body is drawn left in the telescope view,
# right in the star view; the compass and the caption follow
import re
from pysyzygos import planeview as PV
moon = [dict(name="Testmoon", source="jpl", east_km=30.0, north_km=0.0, los_km=0.0, r_km=3.0, across_km=0.0, along_km=0.0, dt_s=0.0,
             miss_km=50.0, covered=False)]
gk = M.geometry(rec, None, known=moon)
col = M.SOURCE_COLORS["jpl"]
for view, side in (("telescope", -1), ("star", 1)):
    sv = M.svg(gk, view)
    body = float(re.search(r'<circle cx="([-0-9.]+)" cy="[-0-9.]+" r="[-0-9.]+" fill="#475569"', sv).group(1))
    mx = float(re.search(r'<circle cx="([-0-9.]+)" cy="[-0-9.]+" r="[-0-9.]+" fill="' + col, sv).group(1))
    assert (mx - body) * side > 10, (view, mx, body)
    assert PV.caption(view) in sv, view
# the choice: env first, then gui_state.json, else telescope
d = __import__("tempfile").mkdtemp()
os_env.pop(PV.ENV)
assert PV.current(d) == "telescope"
with open(os.path.join(d, "gui_state.json"), "w") as fh:
    fh.write('{"plane_view": "star"}')
assert PV.current(d) == "star" and PV.east("star") == 1.0 and PV.east("telescope") == -1.0
os_env[PV.ENV] = "telescope"
assert PV.current(d) == "telescope"
with open(os.path.join(d, "gui_state.json"), "w") as fh:
    fh.write('{"plane_view": "sideways"}')
os_env.pop(PV.ENV)
assert PV.current(d) == "telescope"
os_env[PV.ENV] = "telescope"
print("MOONVIEW TESTS PASSED")
