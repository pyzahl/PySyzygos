"""The bright-star add-on (brightstars.py): the choice of a source and its error, when a Gaia entry is replaced, the shipped
sets, the rows a catalog adds and leaves out (near_path, corridor frame, 'only' mode), the asteroids that can pass a star
(against an orbit computed here), names and marks in the report. No SPICE, no network."""
import _testtmp  # noqa: F401
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
import pandas as pd
from pysyzygos import brightstars as B, gaia_local as GL, hipparcos as H, report, starcat as SC

# the smallest error at the date wins; two USNO solutions that disagree: their difference is the error
hip = (1, 1991.25, 80.0, 10.0, 5.0, 10.0, 0.0, 0.5, 1.0)
ubsc = (2, 1991.25, 80.0, 10.0, 5.0, 10.0, 0.0, 0.5, 0.1)
ubad = (3, 2017.0, 80.0 + 10 * 25.75 / 3.6e6 / math.cos(math.radians(10)), 10.0, 5.0, 10.0, 0.0, 2.0, 0.04)
s, e = B.choose([hip, ubsc, ubad], 2027.0)
assert s[0] == 3 and abs(e - math.hypot(2.0, 0.4)) < 1e-6
s, e = B.choose([hip, ubsc, ubad[:3] + (10.0 + 40 / 3.6e6,) + ubad[4:]], 2027.0)
assert abs(e - 40 / math.sqrt(2)) < 0.01, e
assert B.choose([hip], 2027.0)[0][0] == 1
# when ours replaces a Gaia entry
assert B.replaces(2, 1, 60.0, 100.0) and B.replaces(2, 1, 500.0, 100.0)       # no proper motion in Gaia: always
assert B.replaces(1, 3, 3.0, 9.0) and not B.replaces(1, 2, 3.0, 9.0) and not B.replaces(1, 1, 3.0, 9.0)
assert not B.replaces(1, 3, 9.0, 3.0) and B.replaces(3, 1, 3.0, 9.0) and not B.replaces(5, 3, 1.0, 99.0)
assert not B.replaces(0, 3, 1.0, None)

# the shipped sets
for rel, n_min in (("Gaia DR3", 500), ("Gaia DR4", 250)):
    a = B.load(rel)
    assert len(a) >= n_min and len(set(a["hip"])) == len(a) and (np.diff(a["g"]) >= 0).all()
    r = a["replaces"][a["replaces"] != 0]
    assert len(set(r)) == len(r) and (a["pos_err"] > 0).all() and np.isfinite(a["pm_err"]).all()
    for k in (27989, 80763, 21421, 49669, 65474, 37826, 32349):               # Betelgeuse ... Sirius: not in Gaia
        assert (a["replaces"][a["hip"] == k] == 0).all() and (a["hip"] == k).sum() == 1, (rel, k)
    b = a[a["hip"] == 27989][0]
    assert b["source"] in (2, 3) and GL.star_sigma_mas(GL.KIND_HIP, np.nan, b["pos_err"], b["pm_err"], 10.0) < 8
    assert abs(b["ra"] - 88.793) < 0.001 and abs(b["dec"] - 7.4071) < 0.001
assert GL.star_flag(6) and GL.pm_source(6) == "Hipparcos/USNO"

# a catalog with the add-on: one Gaia star replaced, one kept
c = SC.StarCatalog.__new__(SC.StarCatalog)
bright = np.zeros(2, B.DTYPE)
bright["hip"], bright["ra"], bright["dec"], bright["g"], bright["replaces"] = (27989, 17702), (88.79, 100.0), (7.4, 7.4), (-0.6, 2.9), (0, 77)
bright["pos_err"], bright["vi"] = 3.0, 2.3
c.bright, c._bright_u, c._replaced = bright, H.unit(bright["ra"], bright["dec"]), np.array([77])
gaia = np.zeros(2, SC.ROWS)
gaia["source_id"], gaia["ra"], gaia["dec"], gaia["phot_g_mean_mag"] = (77, 78), (100.0, 88.8), 7.4, 9.0
c._path_rows = lambda U, w, cap, sample=None: np.arange(2)
c.rows = lambda idx: (gaia[idx], idx, None)
U = H.unit(np.linspace(88, 101, 200), np.full(200, 7.4))
os.environ["PYSYZYGOS_BRIGHT"] = "1"
got = c.near_path(U, 0.1, 12.0)
assert sorted(got["source_id"]) == [-27989, -17702, 78] and set(got["kind"][got["source_id"] < 0]) == {6}
assert sorted(c.near_path(U, np.full(200, 0.1), 0.0)["source_id"]) == [-27989, 78]           # the G limit
assert sorted(c.near_path(U[:40], 0.1, 12.0)["source_id"]) == [-27989, 78]                    # only near the path
os.environ["PYSYZYGOS_BRIGHT"] = "only"
assert B.enabled() and sorted(c.near_path(U, 0.1, 12.0)["source_id"]) == [-27989, -17702]
os.environ["PYSYZYGOS_BRIGHT"] = "0"
assert not B.enabled() and not B.only()
df = pd.DataFrame(dict(source_id=np.array([77, 78]), ra=[1.0, 2.0], dec=[0.0, 0.0], star_kind=[0, 0], pos_err=[0.1, 0.1], hip=["", ""]))
out = c._with_bright(df, bright)
assert list(out["source_id"]) == [78, -27989, -17702] and out["hip"].iloc[1] == "27989" and out["star_kind"].iloc[1] == 6
assert list(out.columns) == list(df.columns) and out["source_id"].dtype == np.int64

# which asteroids can pass a star: circular orbits in the ecliptic, the Earth standing still at 1 AU
from pysyzygos import orbits as O


class Spice:
    def spkpos(self, name, et, frame, corr, obs):
        return np.array([B.AU_KM, 0.0, 0.0]), 0.0


def ast(ma, group="main"):
    return dict(a=2.5, e=0.0, i=0.0, om=0.0, w=0.0, ma=ma, epoch=2461200.5, group=group)


et0 = (2461260.5 - 2451545.0) * 86400.0
n = math.degrees(math.sqrt(O.GM_SUN / 2.5 ** 3))
r, _ = O.elements_to_state(*(np.array([x], float) for x in (2.5, 0.0, 0.0, 0.0, 0.0, 10.0 + n * 65.3)), 0.0)
u = (r - [1.0, 0.0, 0.0])[0]
u /= np.linalg.norm(u)
star = bright[:1].copy()
star["ra"], star["dec"] = math.degrees(math.atan2(u[1], u[0])) % 360, math.degrees(math.asin(u[2]))   # 10 d + 5.3 d on
k = B.near_asteroids(Spice(), [ast(10.0), ast(30.0), ast(30.0, "neo"), ast(10.0 - 8.0)], et0, et0 + 10 * 86400.0, star)
assert list(k) == [True, False, True, False], k                             # passes; far away; near-Earth: always; behind
assert not B.near_asteroids(Spice(), [ast(10.0)], et0, et0 + 86400.0, star[:0]).any()
assert B.pass_margin_deg(0.5) > 0.03 and B.pass_margin_deg(2.0) > 1.2

# report: its name, no Gaia link, and a giant's own size
rec = dict(star="", star_hip="27989", star_release="Hipparcos/USNO", star_diam_km="56.4")
assert report.star_label(rec)[0] == "Betelgeuse (HIP 27989)" and B.star_name(1) == "HIP 1"
assert report.sky_names(rec) == "HIP 27989"
e = dict(star_release="Hipparcos/USNO", rec=rec, rad=25.0)
assert "star 56 km" in report.release_mark(e) and report.release_mark(dict(e, rad=2000.0)) == ""
# the pick's second step with stand-ins: only stars that rise at the site, only asteroids not screened yet, 'only' mode
import types
from pysyzygos import exports, pick
seen = {}


def fake_screen(rows, *a, **k):
    seen.update(rows=rows, env=os.environ["PYSYZYGOS_BRIGHT"])
    return [dict(number=1)]


os.environ["PYSYZYGOS_BRIGHT"] = "1"
keep = pick.run_screen, SC.is_format2, SC._manifest, B.near_asteroids
pick.run_screen, SC.is_format2, SC._manifest = fake_screen, lambda d: True, lambda d: dict(release="Gaia DR3")
B.near_asteroids = lambda spice, rows, e0, e1, stars: seen.update(stars=stars) or np.ones(len(rows), bool)
a = types.SimpleNamespace(catalog="x", cam_limit=12.0, lat=50.0, lon=0.0, ele=0.0, min_alt=10.0, a_min=None, a_max=None,
                          a_exclude=False, group_set={"main"}, workers=1, mp_start="spawn")
rows_ = [dict(number=i, group=g, a=2.5) for i, g in ((1, "main"), (2, "main"), (3, "tno"))]
assert len(pick.bright_events(None, rows_, rows_[1:2], 0.0, 1.0, {}, a)) == 1
assert [r["number"] for r in seen["rows"]] == [1] and seen["env"] == "only" and os.environ["PYSYZYGOS_BRIGHT"] == "1"
assert seen["stars"]["dec"].min() > -31.5 and 27989 in seen["stars"]["hip"]        # Canopus never rises at 50 N
pick.run_screen, SC.is_format2, SC._manifest, B.near_asteroids = keep
assert exports.pick_shown(dict(number=1, star="-65474", star_mag="0.94", star_kind="6"), set())["star"] == "Spica (HIP 65474)"
print("BRIGHT STAR TESTS PASSED")
