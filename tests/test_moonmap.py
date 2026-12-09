"""Lunar visibility maps (moonmap.py): the marching-squares contours (a circle comes out as one closed ring of the
right radius; NaN cells skipped), the KML from synthetic fields (areas, limits split by the Moon's altitude, horizon
lines), and the report's KML reader with polygons (zoom to the areas). No SPICE."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import moonmap as MM, report

lat = np.arange(-90.0, 90.0 + 1e-9, 1.0)
lon = np.arange(-180.0, 180.0 + 1e-9, 1.0)
LA, LO = np.meshgrid(lat, lon, indexing="ij")
r = np.hypot(LA - 10.0, LO + 40.0)                              # a "circle" of radius 20 deg around (10 N, 40 W)
rings = MM.contours(20.0 - r, lat, lon, 0.0)
assert len(rings) == 1, len(rings)
ring = np.array(rings[0])
assert np.allclose(ring[0], ring[-1], atol=1e-6)                   # closed
assert np.all(np.abs(np.hypot(ring[:, 0] - 10.0, ring[:, 1] + 40.0) - 20.0) < 0.15)
f = 20.0 - r
f[:, 220:] = np.nan                                                # NaN cells: no line through them
assert all(p[1] <= 40.0 + 1e-6 for ln in MM.contours(f, lat, lon) for p in ln)
assert MM.sample(20.0 - r, lat, lon, [(10.0, -40.0)])[0] == 20.0

# synthetic fields: a band 30 deg wide (|lat| < 15), the Moon up west of 0 E at D, west of 30 E at R
R = 1738.8
d = np.abs(LA) * MM.DEG_KM / 1.0 * (R / (15 * MM.DEG_KM))           # = R at |lat| = 15
occ = d < R
F = dict(lat=lat, lon=lon, occ=occ, dmin_km=d, radius_km=R,
         alt_d=np.where(occ, -LO, np.nan), alt_r=np.where(occ, 30.0 - LO, np.nan), alt_ca=15.0 - LO,
         sun_d=np.where(occ, -20.0 - LO, np.nan), limb_d=np.where(occ, LA / 15.0, np.nan),
         et_d=np.where(occ, 1000.0 + 60 * (LO + 180), np.nan), et_r=np.where(occ, 4000.0 + 60 * (LO + 180), np.nan),
         et=(0.0, 30000.0), **{"global": (None, None)})
k = MM.kml(F, "test", site=dict(name="Test site", lat=0.0, lon=-60.0))
for want in ("Visible: disappearance and reappearance", "Visible: reappearance only", "Occultation limit",
             "Occultation limit, Moon below the horizon", "Disappearance with the Moon on the horizon",
             "Reappearance with the Moon on the horizon", "Sun on the horizon at disappearance",
             "Dark/bright limb boundary at disappearance", "<name>Observer</name>"):
    assert want in k, want
path = os.path.join(tempfile.mkdtemp(), "m.kml")
open(path, "w").write(k)
data = report.kml_to_data(path)
assert data["fit"] == "areas" and data["polys"] and data["pins"][0]["name"] == "Observer"
both = [p for p in data["polys"] if p["name"].startswith("Visible: disappearance and")]
pts = np.array(both[0]["pts"])
assert pts[:, 0].min() > -15.5 and pts[:, 0].max() < 15.5 and pts[:, 1].max() < 1.0, (pts.min(0), pts.max(0))
lim = [l for l in data["lines"] if l["name"] == "Occultation limit"]
assert lim and lim[0]["color"] == "#15803d" and lim[0]["width"] == 3
assert all(max(p[1] for p in l["pts"]) <= 15.0 + 1.5 for l in lim)    # solid only where the Moon is up (west of 15 E)
print("MOONMAP TESTS PASSED")
