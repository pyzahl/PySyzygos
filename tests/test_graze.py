"""Grazes (graze.py): the hidden intervals of a row of crossings, the diagram (SVG) and the lines (KML) from a
synthetic analysis, and the report reading the graze lines. The geometry itself is checked against IOTA's 2026 lines
(owc_refs/lunar_rasc2026/grazecheck.py: +13 m median, 136 m MAD on 1,477 points). No SPICE."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import graze as G, report

assert G.hidden_intervals([], 0, 100) == []
assert G.hidden_intervals([("D", 10, 1.0), ("R", 20, 1.2), ("D", 30, 1.0), ("R", 35, 1.1)], 0, 100) == [(10, 20), (30, 35)]
assert G.hidden_intervals([("R", 5, 1.0)], 0, 100) == [(0, 5)]           # hidden from the start
assert G.hidden_intervals([("D", 90, 1.0)], 0, 100) == [(90, 100)]        # hidden to the end

offs = list(np.round(np.arange(-1.0, 1.0001, 0.5), 3))
rows = [[], [("D", 100.0, 2.1), ("R", 104.0, 2.0)], [("D", 90.0, 1.0), ("R", 130.0, 1.0)],
        [("D", 80.0, 0.5), ("R", 140.0, 0.4)], [("D", 70.0, 0.1), ("R", 150.0, 0.1)]]
line = [(-86.0 + 0.1 * k, 21.6 + 0.01 * k, 1000.0 + 10 * k) for k in range(5)]
A = dict(line=line, line_h=line, nearest=dict(lat=21.62, lon=-85.8, et=1020.0, dist_km=0.5, side="S"),
         perp=[1.0, 0.0], offsets=offs, rows=rows, band=(-0.5, 1.0), h_km=0.25)
svg = G.svg(A, "Graze of X", "test", lambda t: f"2026-01-07T03:{int(t) // 60:02d}:{int(t) % 60:02d}.0", "Test site")
assert svg.startswith("<svg") and "limit line (smooth limb, IOTA)" in svg and "outermost event -0.5 km" in svg
assert "Test site (+0.50 km)" in svg and svg.count('fill="#111827"') >= 4
assert G.svg(dict(A, rows=[[] for _ in offs]), "x", "y", str) is None          # nothing hidden anywhere: no diagram
k = G.kml(A, "Graze of X", dict(name="Test site", lat=21.6, lon=-85.9))
for want in ("Graze limit (smooth limb, sea level)", "Graze limit at 250 m", "Graze: outermost event", "Observer"):
    assert want in k, want
path = os.path.join(tempfile.mkdtemp(), "g.kml")
open(path, "w").write(k)
d = report.kml_to_data(path)
names = {l["name"].split(" (")[0]: l for l in d["lines"]}
assert names["Graze limit"]["color"] == "#15803d" and d["pins"][0]["name"] == "Observer" and "polys" not in d
out = [l for l in d["lines"] if l["name"].startswith("Graze: outermost")][0]
assert all(abs(p[0] - (q[1] - 0.75 / G.EARTH_KM_DEG)) < 1e-4 for p, q in zip(out["pts"], line))   # 0.75 km south
print("GRAZE TESTS PASSED")
