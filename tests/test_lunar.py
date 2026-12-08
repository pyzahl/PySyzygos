"""Lunar occultations (lunar.py): position and cusp angles, the bright-limb sign, the limb test, and the D/R solver on a
Moon moving in a straight line past a star (analytic contact times). No SPICE: a stand-in observer."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import lunar

R = lunar.LIMB_RADIUS_KM

# position angle: north 0, east 90 (east = z x d at the direction d)
d = np.array([1.0, 0.0, 0.0])                                 # RA 0, Dec 0: north +z, east +y
assert abs(lunar.position_angle(d, np.array([0, 0, 1.0])) - 0.0) < 1e-9
assert abs(lunar.position_angle(d, np.array([0, 1.0, 0])) - 90.0) < 1e-9
assert abs(lunar.position_angle(d, np.array([0, 0, -1.0])) - 180.0) < 1e-9

# cusp angle: bright limb toward PA 270 (Sun west), cusps at 0 (N) and 180 (S); dark limb positive
ca, cusp = lunar.cusp_angle(90.0, 270.0)
assert abs(ca - 90.0) < 1e-9                                  # centre of the dark limb
ca, cusp = lunar.cusp_angle(20.0, 270.0)
assert abs(ca - 20.0) < 1e-9 and cusp == "N", (ca, cusp)
ca, cusp = lunar.cusp_angle(160.0, 270.0)
assert abs(ca - 20.0) < 1e-9 and cusp == "S", (ca, cusp)
ca, cusp = lunar.cusp_angle(300.0, 270.0)                     # bright limb: negative
assert abs(ca + 60.0) < 1e-9 and cusp == "N", (ca, cusp)

# the limb test: the ray's distance from the Moon's centre
M = np.array([384400.0, 1000.0, 0.0])
assert abs(np.linalg.norm(lunar.limb_offset(M, np.array([1.0, 0, 0]))) - 1000.0) < 1e-9


# D/R on a straight track: Moon at distance D along x, moving in y at v km/s, star ray along x offset b in z
class Line:
    def __init__(self, b, v=0.6, D=384400.0, t0=1000.0):
        self.b, self.v, self.D, self.t0 = b, v, D, t0

    def target(self, name, et):
        return np.array([self.D, self.v * (et - self.t0), self.b])


s = np.array([1.0, 0.0, 0.0])
for b in (0.0, 900.0, 1700.0):
    obs = Line(b)
    sol = lunar.solve(obs, s, 1000.0 + 37.0, 600.0)
    half = math.sqrt(R ** 2 - b ** 2) / obs.v
    assert abs(sol["et_ca"] - 1000.0) < 0.01, sol
    assert abs(sol["miss_km"] - b) < 1e-3, sol
    assert abs(sol["et_d"] - (1000.0 - half)) < 1e-3 and abs(sol["et_r"] - (1000.0 + half)) < 1e-3, (b, sol, half)

# candidates: EVERY pass of the Moon over a star (a window can hold several: the Moon returns every ~27 days);
# before 2026-12-07 only the closest one of the whole window was kept (a year: ~1 of 13 Pleiades passes)
ang = np.radians(np.arange(0, 720, 0.1))                     # two turns along the equator, 0.1 deg per grid step
U2 = np.stack((np.cos(ang), np.sin(ang), np.zeros_like(ang)), axis=1)
a2 = np.full(len(U2), np.radians(0.26))
S2 = np.array([[math.cos(math.radians(30)), math.sin(math.radians(30)), math.sin(math.radians(0.1))],
               [0.0, 0.0, 1.0]])                              # on the path (twice) / far away
S2 /= np.linalg.norm(S2, axis=1, keepdims=True)
ci, ck = lunar.approach(U2, a2, S2, 1.0, math.radians(0.1))
assert list(ci) == [0, 0] and abs(ck[0] - 300) <= 1 and abs(ck[1] - 3900) <= 1, (ci, ck)

# a miss: no D/R
sol = lunar.solve(Line(R + 5.0), s, 1000.0, 600.0)
assert "et_d" not in sol and sol["miss_km"] > R

# visibility: a bright-limb contact needs the brighter limit
lim = dict(moon_gmax=10.0, moon_bright_gmax=6.0, moon_min_alt=10.0, moon_max_sun_alt=-6.0)
c = dict(alt=30.0, sun_alt=-20.0, limb="B")
assert not lunar.visible(dict(g=8.0), c, lim) and lunar.visible(dict(g=5.0), c, lim)
assert lunar.visible(dict(g=8.0), dict(c, limb="D"), lim)
assert not lunar.visible(dict(g=5.0), dict(c, alt=5.0), lim) and not lunar.visible(dict(g=5.0), dict(c, sun_alt=0.0), lim)

# rows: D and R apart, only visible ones unless both
ev = dict(star=1, g=5.0, waxing=True, limb_dist_km=100.0,
          D=dict(utc="2026-12-21T22:00:00.00", visible=True, limb="D", pa=80.0, ca=40.0, cusp="N", alt=40.0, az=200.0,
                 sun_alt=-30.0, illum=93.0, vn_kms=-0.5),
          R=dict(utc="2026-12-21T23:00:00.00", visible=False, limb="B", pa=260.0, ca=-40.0, cusp="S", alt=30.0,
                 az=220.0, sun_alt=-30.0, illum=93.0, vn_kms=0.5))
assert [r["ph"] for r in lunar.rows([ev])] == ["D"] and len(lunar.rows([ev], both=True)) == 2
assert lunar.rows([ev])[0]["ca"] == "+40N" and lunar.rows([ev])[0]["illum"] == "93+"
# results: one record per occultation (listed by D when observable, else R), saved as the 'moon' list and exported;
# the report's Moon layout reads it back
import tempfile, types
from pysyzygos import db, report
ev2 = dict(ev, star=65296907494549120, name="65296907494549120 = HIP 17531", hip=17531, kind=0, star_source="Gaia",
           star_sigma_mas=float("nan"), ra=56.29, dec=24.48, corr_parallax_mas=1.0, corr_deflection_mas=0.1)
for p in ("D", "R"):
    ev2[p] = dict(ev2[p], et=851200000.0 + (0 if p == "D" else 3600), elong=150.0, dist_km=370000.0)
rec = lunar.record(ev2, "Test site", "Gaia DR3")
assert rec["target_id"] == "L:Moon" and rec["best_phase"] == "D" and rec["best_utc"] == ev2["D"]["utc"]
assert rec["star_sigma_mas"] is None and rec["d_limb"] == "D" and rec["r_visible"] is False and rec["duration_s"] == 3600
ev3 = dict(ev2, D=dict(ev2["D"], visible=False), R=dict(ev2["R"], visible=True))
assert lunar.record(ev3, "Test site", "Gaia DR3")["best_phase"] == "R"
d = tempfile.mkdtemp()
C = types.SimpleNamespace(site=dict(desc=""), site_name="Test site", LAT=40.0, LON=-73.0, ELE_MSL=10.0, GEOID_M=-30.0,
                          ELE=-20.0, gaia_local_dir="gaia_dr3_g16")
sm = lunar.summary(C, dict(lim), "2026-12-21T21:00", 2.0, [ev2], 360, [], 0.0)
csv_path = os.path.join(d, lunar.CSV)
lunar.save([ev2], sm, "Gaia DR3", os.path.join(d, "t.db"), new_series=True, csv_path=csv_path)
lunar.save([ev2], sm, "Gaia DR3", os.path.join(d, "t.db"), new_series=True, csv_path=csv_path)     # fresh list: once
rows_, _ = report.read_log(csv_path)
assert len(rows_) == 1 and rows_[0]["target_id"] == "L:Moon"
con = db.connect(os.path.join(d, "t.db"))
assert [r[0] for r in con.execute("SELECT label FROM contacts ORDER BY label")] == ["D", "D", "R", "R"]
html = os.path.join(d, lunar.HTML)
assert report.main([csv_path, "-o", html]) == 0                          # layout found by itself (run kind 'moon')
page = open(html, encoding="utf-8").read()
assert "PySyzygos lunar occultations" in page and "HIP 17531" in page and "PA 80 CA +40N" in page
assert "Limb</span>" not in page and "a sphere of 1738.82 km" in page and 'class="muted"' in page
# a row with a preview: the D button, and the star cell's badge stays the star's source (a file name showed there)
rows_[0]["d_preview"] = "maps/L-Moon_x_D_1.svg"
import csv as _csv
with open(csv_path, "w", newline="", encoding="utf-8") as f:
    w = _csv.DictWriter(f, fieldnames=list(rows_[0]))
    w.writeheader()
    w.writerow(rows_[0])
assert report.main([csv_path, "-o", html]) == 0
page = open(html, encoding="utf-8").read()
assert 'data-src="maps/L-Moon_x_D_1.svg"' in page and '>D</button>' in page
assert 'badge kind">maps/' not in page
print("LUNAR TESTS PASSED")
