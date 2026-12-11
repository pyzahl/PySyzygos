"""Solar eclipses (eclipse.py): total / annular / partial with the two lunar radii, the central line and its limits on a
stand-in Earth (the limit is where the inner phase vanishes), coverage on arrays, the map's KML, the phases picture, and
the report row. No SPICE: a stand-in with a Moon and a Sun in line, WGS84 ellipsoid, an Earth at rest."""
import _testtmp  # noqa: F401
import math, os, sys, tempfile, types
from datetime import datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import earth, eclipse as E, lunar, moonbodies as B, moonmap as MM, report

T0 = datetime(2024, 4, 8, 18, 0, 0)


class Spice:
    """Moon at dist km moving in y at 0.9 km/s and z = z0, the Sun far behind it on the x axis."""
    def __init__(self, dist=360000.0, z0=0.0):
        self.dist, self.z0 = dist, z0

    def _pos(self, name, et):
        return np.array([1.5e8, 0.0, 0.0]) if name == "SUN" else np.array([self.dist, 0.9 * et, self.z0])

    def spkpos(self, name, et, frame, corr, obs):
        return self._pos(name, et), 0.0

    def spkcpo(self, name, et, frame, loc, corr, pos, body, ref):
        return np.concatenate((self._pos(name, et) - np.asarray(pos), np.zeros(3))), 0.0

    def pxform(self, a, b, et):
        return np.eye(3)

    def georec(self, lon, lat, h, a, f):
        e2 = f * (2 - f)
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        return np.array([(n + h) * math.cos(lat) * math.cos(lon), (n + h) * math.cos(lat) * math.sin(lon),
                         (n * (1 - e2) + h) * math.sin(lat)])

    def recgeo(self, p, a, f):                           # (a surface point: no height)
        return math.atan2(p[1], p[0]), math.atan2(p[2], (1 - f) ** 2 * math.hypot(p[0], p[1])), 0.0

    def surfpt(self, p, u, a, b, c):
        s = np.array([1 / a, 1 / b, 1 / c])
        P, U = np.asarray(p) * s, np.asarray(u) * s
        A, H, C = U @ U, P @ U, P @ P - 1
        if H * H - A * C < 0:
            raise ValueError("miss")
        return np.asarray(p) + (-H - math.sqrt(H * H - A * C)) / A * np.asarray(u)

    def et2utc(self, et, fmt, prec):
        t = (T0 + timedelta(seconds=float(et))).isoformat(timespec="microseconds")
        return t[:19 + (prec + 1 if prec else 0)]

    def str2et(self, s):
        return (datetime.fromisoformat(s.replace(" UTC", "").strip()) - T0).total_seconds()


r = E.sun_radius_km()
assert abs(r - 696000) < 30 and abs(E.OUTER_KM - 1738.09) < 0.01 and E.INNER_KM < E.OUTER_KM
near, far = Spice(), Spice(dist=400000.0)
site = lambda sp, lat=0.0, lon=0.0: lunar.SiteObserver(sp, lat, lon, 0.0)
s = E.solve(site(near), 30.0)
assert s["type"] == "total" and s["c1"] < s["c2"] < 0 < s["c3"] < s["c4"] and E.magnitude(s) > 1
wide = B.solve(site(near), "SUN", r, 30.0, 600.0, moon_km=E.OUTER_KM)        # one radius only: totality too long
assert wide["c3"] - wide["c2"] > s["c3"] - s["c2"] + 2 and abs(wide["c1"] - s["c1"]) < 1e-3
s = E.solve(site(far), 30.0)
assert s["type"] == "annular" and 0.9 < E.magnitude(s) < 1
s = E.solve(site(near, 20.0), 30.0)
assert s["type"] == "partial" and s["c2"] is None and 0 < E.magnitude(s) < 1

# the path: on the central line Moon and Sun are in line; at the limits the inner phase just vanishes
sp = Spice(z0=1500.0)
P = E.path(sp, 0.0, r, step_s=600.0)
assert len(P) > 5 and all(p["type"] == "total" for p in P if p["dur_s"])
for p in P[2:-2]:
    o = site(sp, p["lat"], p["lon"])
    assert B.separation(o.target("MOON", p["et"]), o.target("SUN", p["et"])) < 1e-8
    for k, sign in (("north", 1), ("south", -1)):
        la, lo = p[k]
        assert sign * (la - p["lat"]) > 0
        x = E.solve(site(sp, la, lo), p["et"], 600.0, r)
        inside = E.solve(site(sp, la - sign * 0.02, lo), p["et"], 600.0, r)
        outside = E.solve(site(sp, la + sign * 0.02, lo), p["et"], 600.0, r)
        assert inside["type"] == "total" and outside["type"] == "partial", (k, inside["type"], outside["type"], x["type"])
assert E.path(Spice(z0=9000.0), 0.0, r) == [] and E.central_point(sp, 1e5) is None

# coverage on arrays as the scalar one
for sep, m, q in ((0.0, 1.0, 0.9), (0.0, 0.9, 1.0), (1.0, 1.0, 1.0), (0.5, 0.97, 1.0), (1.95, 1.0, 1.0), (3.0, 1.0, 1.0)):
    assert abs(float(MM.covered(np.array(sep), np.array(m), np.array(q))) - B.coverage(sep, m, q)) < 1e-9, (sep, m, q)

# the events, the map and the report
d = tempfile.mkdtemp()
evs = E.search(sp, site(sp, P[len(P) // 2]["lat"], P[len(P) // 2]["lon"]), -7200.0, 7200.0, log=lambda *a: None)
assert len(evs) == 1 and evs[0]["body"]["type"] == "total" and evs[0]["D"]["visible"]
assert E.search(sp, site(sp, 0.0, 180.0), -7200.0, 7200.0, log=lambda *a: None) == []         # night side
ev = evs[0]
kml = os.path.join(d, "m.kml")
when, kind = E.make_map(sp, ev["et_ca"], r, kml, dict(name="T", lat=10.0, lon=5.0), grid_deg=3.0)
assert kind == "total" and when[0] < when[1]
K = report.kml_to_data(kml)
names = {x["name"] for x in K["lines"]} | {x["name"] for x in K["polys"]}
for want in ("Centre line", "Path limit, northern", "Path limit, southern", "Path of totality", "Eclipse visible (partial)",
             "Covered 20% of the Sun", "Covered 80% of the Sun"):
    assert want in names, (want, names)
assert any(p["name"].endswith(" UT") and "total, " in p["desc"] for p in K["pins"])
assert next(x for x in K["lines"] if x["name"].startswith("Covered"))["color"] == "#ea580c"
svg = E.phases_svg(E.phases(site(sp, P[len(P) // 2]["lat"], P[len(P) // 2]["lon"]), sp, ev, "Test <site>"))
assert svg.startswith("<svg") and "Solar eclipse (total)" in svg and "maximum" in svg and "solar filter" in svg
assert svg.count("data:image/jpeg;base64,") == 1 and svg.count('href="#corona') == 3 and "by Percy Zahl" in svg
keep, E.CORONA_FILE = E.CORONA_FILE, "/nowhere.jpg"                                 # without the photo: the plain glow
plain = E.phases_svg(E.phases(site(sp, P[len(P) // 2]["lat"], P[len(P) // 2]["lon"]), sp, ev, "T"))
E.CORONA_FILE = keep
assert "data:image" not in plain and "url(#cor)" in plain and "Percy" not in plain
assert svg.count('<use href="#moonart"') == 2 and 'id="moonart" fill="none"' in svg and "fmClip" in svg   # the Moon drawing at C1, C4
keep, E.MOON_ART_FILE = E.MOON_ART_FILE, "/nowhere.svg"                                # without it: the ellipse sketch
bare = E.phases_svg(E.phases(site(sp, P[len(P) // 2]["lat"], P[len(P) // 2]["lon"]), sp, ev, "T"))
E.MOON_ART_FILE = keep
assert "moonart" not in bare and "<ellipse" in bare
tilted = types.SimpleNamespace(pxform=lambda a, b, t: np.array([[1, 0, 0], [0, 0, math.sin(0.5)], [0, 0, math.cos(0.5)]]))
assert abs(E.sun_axis(tilted, 0.0, np.array([1.0, 0, 0])) - math.degrees(0.5)) < 1e-9      # pole towards east: positive
assert "rotate(-0.00)" in svg or "rotate(0.00)" in svg
import xml.dom.minidom
xml.dom.minidom.parseString(svg), xml.dom.minidom.parseString(plain)
assert "C2 " in svg and "Test &lt;site>" in svg
C = types.SimpleNamespace(site=dict(desc=""), site_name="Test site", LAT=10.0, LON=5.0, ELE_MSL=0.0, GEOID_M=0.0, ELE=0.0,
                          gaia_local_dir="gaia_dr3_g16")
lim = dict(lunar.DEFAULTS, moon_min_alt=10.0, moon_max_sun_alt=-6.0)
sm = dict(lunar.summary(C, lim, "2024-04-08T00:00", 1.0, evs, 0, [], 0.0), eclipses=True, star_search=False)
ev["D"]["preview"] = "maps/x_D_Sun.svg"
csv_path, html = os.path.join(d, lunar.CSV), os.path.join(d, lunar.HTML)
lunar.save(evs, sm, "", os.path.join(d, "t.db"), new_series=True, csv_path=csv_path)
assert report.main([csv_path, "-o", html]) == 0
p = open(html, encoding="utf-8").read()
for want in ("total eclipse</span>", "100% covered", "totality ", ">Phases</button>", "certified solar filter", "C2 ", "C3 "):
    assert want in p, want
assert 'data-api="beads"' in p and ">Beads…</button>" in p          # (made on request: beads.py)
import sqlite3, json as _json
con = sqlite3.connect(os.path.join(d, "t.db"))
eid, rec = con.execute("SELECT id, record FROM events").fetchone()
rec = _json.loads(rec); open(os.path.join(d, "b.svg"), "w").write("<svg/>"); rec["beads_svg"] = os.path.join(d, "b.svg")
con.execute("UPDATE events SET record=? WHERE id=?", (_json.dumps(rec), eid)); con.commit(); con.close()
from pysyzygos import db as _db
_c = _db.connect(os.path.join(d, "t.db")); _db.export(_c, csv_path, lst=lunar.LIST); _c.close()
assert report.main([csv_path, "-o", html]) == 0
p2 = open(html, encoding="utf-8").read()
assert ">Beads</button>" in p2 and 'b.svg?m=' in p2 and 'data-lab="↻"' in p2 and ">Beads…</button>" not in p2   # view + rebuild
assert ">-26.7" not in p                                   # (only the sort value, not shown)
assert "total eclipse, 100 % covered" in lunar.rows(evs)[0]["graze"]
print("ECLIPSE TESTS PASSED")
