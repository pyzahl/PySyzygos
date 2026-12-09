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
# a graze-only row (the line within reach, the star not covered at the site): no D/R at the site, the line's data
ev4 = dict(ev2, star=65296907494549121, name="65296907494549121", hip=None, graze_only=True, graze=True, crossings=[], s=[1.0, 0.0, 0.0],
           graze_line=dict(lat=40.9, lon=-73.0, et=851200000.0, dist_km=18.25, bearing_deg=20.0, compass="NNE", side="S"))
ev4["D"] = dict(ev2["D"], visible=True)
ev4["R"] = dict(ev4["D"])
rec4 = lunar.record(ev4, "Test site", "Gaia DR3")
assert rec4["graze_only"] is True and rec4["d_utc"] == "" and rec4["duration_s"] is None
assert rec4["graze_line_dist_km"] == 18.25 and rec4["graze_line_dir"] == "NNE" and rec4["graze_line_side"] == "S"
assert lunar.rows([ev4])[0]["ph"] == "G" and lunar.rows([ev4])[0]["graze"] == "18.2 km NNE S limit"
lunar.save([ev4], sm, "Gaia DR3", os.path.join(d, "t.db"), new_series=True, csv_path=csv_path)
assert report.main([csv_path, "-o", html]) == 0
page = open(html, encoding="utf-8").read()
assert "graze dark" in page and "18.2 km NNE · S limit" in page and 'data-api="graze"' in page
# kept (starred) events stay through fresh lists until unstarred; found again, the new row takes the star over
dbp = os.path.join(d, "t.db")
kept_rec = lunar.set_kept(dbp, rec4["star_name"], rec4["best_utc"], on=True, csv_path=csv_path)
assert kept_rec["kept"] is True
lunar.save([ev2], sm, "Gaia DR3", dbp, new_series=True, csv_path=csv_path)       # fresh: ev2 + the kept graze
rows_, _ = report.read_log(csv_path)
assert len(rows_) == 2 and sorted(str(r.get("kept")) for r in rows_) == ["", "True"]
assert report.main([csv_path, "-o", html]) == 0
page = open(html, encoding="utf-8").read()
assert 'class="keepbtn on"' in page and 'data-o="kept"' in page and "kept" in page.split('data-fflags="')[1] + page
lunar.save([ev4], sm, "Gaia DR3", dbp, new_series=True, csv_path=csv_path)       # found again: one row, still kept
rows_, _ = report.read_log(csv_path)
assert len(rows_) == 1 and str(rows_[0]["kept"]) == "True"
lunar.save([ev4], sm, "Gaia DR3", dbp, new_series=False, csv_path=csv_path)      # added: the newer row has the star
con = db.connect(dbp)
assert [r.get("kept") for r in db.events(con, lst=lunar.LIST)] == [False, True]
con.close()
lunar.set_kept(dbp, rec4["star_name"], rec4["best_utc"], on=False, csv_path=csv_path)
lunar.save([ev2], sm, "Gaia DR3", dbp, new_series=True, csv_path=csv_path)       # unstarred: gone in a fresh list
rows_, _ = report.read_log(csv_path)
assert len(rows_) == 1 and rows_[0]["star_name"] == ev2["name"]
# the Site column, always (the same event at two sites looked alike); requests name the row's site
assert ">Site</th>" in open(html, encoding="utf-8").read()
sm2 = dict(sm, site=dict(sm["site"], name="Other site"))
lunar.save([ev2], sm2, "Gaia DR3", dbp, new_series=False, csv_path=csv_path)
assert report.main([csv_path, "-o", html]) == 0
page = open(html, encoding="utf-8").read()
assert ">Site</th>" in page and '<td data-s="Other site">Other site</td>' in page
assert 'data-site="Other site"' in page and 'data-site="Test site"' in page
con = db.connect(dbp)
assert lunar._find_event(con, ev2["name"], ev2["D"]["utc"])[1]["site_name"] == "Other site"     # newest
assert lunar._find_event(con, ev2["name"], ev2["D"]["utc"], site="Test site")[1]["site_name"] == "Test site"
try:
    lunar._find_event(con, ev2["name"], ev2["D"]["utc"], site="Nowhere")
    raise AssertionError("found at a site it is not listed for")
except LookupError:
    pass
con.close()
print("LUNAR TESTS PASSED")
