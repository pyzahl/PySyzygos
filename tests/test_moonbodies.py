"""Planets and their moons behind the Moon (moonbodies.py): C1-C4 of two moving disks against analytic times, the star
solver as the limit of a target at rest without size, total / annular / partial, the daylight rule, and that a planet
and its moons (minutes apart, no Gaia number) stay separate rows. No SPICE: stand-in observers."""
import _testtmp  # noqa: F401
import math, os, sys, tempfile, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import db, lunar, moonbodies as B, report

RM = lunar.LIMB_RADIUS_KM
D = 384400.0


class Sky:
    """Both bodies on great circles at fixed distances: Moon rate wm, target rate wt (rad/s), the target's circle
    perpendicular to the sky's y axis at the angular offset b at t = 1000 s."""
    def __init__(self, wm, wt, b, dist):
        self.wm, self.wt, self.b, self.dist = wm, wt, b, dist

    def target(self, name, et):
        x = et - 1000.0
        if name == "MOON":
            return D * np.array([math.cos(self.wm * x), math.sin(self.wm * x), 0.0])
        c = self.wt * x
        return self.dist * np.array([math.cos(self.b) * math.cos(c), math.cos(self.b) * math.sin(c), math.sin(self.b)])


def t_of(sep, w, b):                                     # cos sep = cos b cos(w t) for circles of relative rate w
    return math.acos(math.cos(sep) / math.cos(b)) / w


AS = math.radians(1 / 3600.0)
m = math.asin(RM / D)
wm, wt = 0.45 * AS, 0.05 * AS                            # the Moon and a fast target (Venus)
r_km, dist = 71492.0, 8.0e8
r = math.asin(r_km / dist)
for b in (0.0, 600 * AS):                                # contacts with the target's own motion
    s = B.solve(Sky(wm, wt, b, dist), "X", r_km, 1050.0, 900.0)
    assert s["type"] == "total" and abs(s["et_ca"] - 1000) < 0.05, s
    for k, sep, sign in (("c1", m + r, -1), ("c2", m - r, -1), ("c3", m - r, 1), ("c4", m + r, 1), ("mid_d", m, -1),
                         ("mid_r", m, 1)):
        assert abs(s[k] - (1000 + sign * t_of(sep, wm - wt, b))) < 2e-3, (b, k, s[k])
    frozen = t_of(m, wm, b)                              # ignoring the motion would be minutes off
    assert s["mid_r"] - 1000 - frozen > 120

# at rest and without size: the star solver's D and R
obs = Sky(wm, 0.0, 300 * AS, 1e15)
s, star = B.solve(obs, "X", 0.0, 1050.0, 900.0), lunar.solve(obs, lunar.unit(obs.target("X", 0)), 1050.0, 900.0)
assert abs(s["c1"] - star["et_d"]) < 1e-3 and abs(s["c4"] - star["et_r"]) < 1e-3 and abs(s["c1"] - s["c2"]) < 1e-3

# partial (touched, never hidden), a miss, and an annular eclipse (the target larger than the Moon)
s = B.solve(Sky(wm, wt, m, dist), "X", r_km, 1050.0, 900.0)
assert s["type"] == "partial" and s["c2"] is None and s["c3"] is None and s["c1"] < 1000 < s["c4"]
assert abs(B.coverage(s["sep"], s["rho_moon"], s["rho_target"]) - 0.5) < 0.02
assert B.solve(Sky(wm, wt, m + 1.1 * r, dist), "X", r_km, 1050.0, 900.0) is None
s = B.solve(Sky(wm, wt, 0.0, 1.47e8), "SUN", 696000.0 * 1.0, 1050.0, 900.0)
assert s["type"] == "annular" and abs(s["c3"] - s["c2"] - 2 * t_of(s["rho_target"] - m, wm - wt, 0.0)) < 5e-3
assert abs(B.coverage(0.0, m, s["rho_target"]) - (m / s["rho_target"]) ** 2) < 1e-12
assert B.coverage(0.0, m, r) == 1.0 and B.coverage(m + r, m, r) == 0.0

# daylight: only bright planets, never close to the Sun, Moon altitude as always
lim = dict(moon_gmax=10.0, moon_bright_gmax=6.0, moon_min_alt=10.0, moon_max_sun_alt=-6.0, moon_daylight_mag=-1.5)
c = dict(alt=30.0, sun_alt=40.0, limb="B", elong=40.0)
assert B.visible(-4.0, c, lim) and not B.visible(-0.5, c, lim) and not B.visible(-4.0, dict(c, elong=8.0), lim)
assert not B.visible(-4.0, dict(c, alt=5.0), lim) and not B.visible(-4.0, c, dict(lim, moon_daylight_mag=None))
assert B.visible(5.5, dict(c, sun_alt=-20.0), lim) and not B.visible(6.5, dict(c, sun_alt=-20.0), lim)


# list and report: Jupiter, Io and Ganymede touch the limb within 5 minutes and stay three rows
def ev(name, target, et, dur, typ="total"):
    con = dict(limb="B", pa=80.0, ca=-40.0, cusp="N", alt=40.0, az=200.0, sun_alt=30.0, illum=20.0, vn_kms=-0.5,
               elong=50.0, dist_km=D, visible=True)
    utc = lambda t: f"2026-10-06T08:{int(t // 60):02d}:{t % 60:05.2f}"
    total = typ == "total"
    k = dict(c1=et, c2=et + dur if total else None, c3=et + 1000 if total else None, c4=et + 1000 + dur,
             mid_d=et + dur / 2, mid_r=et + 1000 + dur / 2)
    return dict(star=0, name=name, g=-1.9, kind=0, star_source="JPL", hip=0, star_sigma_mas=None, ra=130.0, dec=18.0,
                corr_parallax_mas=0.0, corr_deflection_mas=0.0, et_ca=et + 500, miss_km=100.0, limb_dist_km=5.0,
                waxing=False, s=None, D=dict(con, et=et, utc=utc(et)), R=dict(con, et=k["c4"], utc=utc(k["c4"])),
                body=dict(target=target, type=typ, diam_arcsec=35.0, r_km=1.0, coverage=1.0 if total else 0.4,
                          max_utc=utc(et + 500), **{a: (t, "" if t is None else utc(t)) for a, t in k.items()}))


evs = [ev("Io", "M:Io", 10.0, 3.0), ev("Jupiter", "P:Jupiter", 90.0, 76.0), ev("Ganymede", "M:Ganymede", 250.0, 4.0)]
C = types.SimpleNamespace(site=dict(desc=""), site_name="Test site", LAT=40.0, LON=-73.0, ELE_MSL=10.0, GEOID_M=-30.0,
                          ELE=-20.0, gaia_local_dir="gaia_dr3_g16")
sm = dict(lunar.summary(C, dict(lim), "2026-10-06T00:00", 1.0, evs, 0, [], 0.0), planets=True)
d = tempfile.mkdtemp()
dbp, csv_path, html = (os.path.join(d, x) for x in ("t.db", lunar.CSV, lunar.HTML))
save = lambda e, fresh: lunar.save(e, sm, "Gaia DR3", dbp, new_series=fresh, csv_path=csv_path)
save(evs, True)
con = db.connect(dbp)
assert [x[0] for x in con.execute("SELECT DISTINCT label FROM contacts ORDER BY label")] == \
    ["C1", "C2", "C3", "C4", "D", "R"]
con.close()


def page():
    assert report.main([csv_path, "-o", html]) == 0
    return open(html, encoding="utf-8").read()


p = page()
assert all(f'data-names="{n}"' in p for n in ("Io", "Jupiter", "Ganymede")), "rows merged"
assert "C1 08:01:30" in p and "C2 08:02:46" in p and ">planet</span>" in p and ">moon</span>" in p and "also by day" in p
assert 'data-api="map"' in p and 'data-api="graze"' not in p              # the graze diagram assumes a star at rest
save(evs, False)                                         # the same run again: still three rows
assert page().count('class="keepbtn') == 3
lunar.set_kept(dbp, "Jupiter", evs[1]["D"]["utc"], csv_path=csv_path)     # ★ goes to Jupiter, not to a moon near it
save(evs, True)
assert [r["star_name"] for r in report.read_log(csv_path)[0] if str(r["kept"]) == "True"] == ["Jupiter"]
save([ev("Jupiter", "P:Jupiter", 90.0, 76.0, "partial")], False)
assert "partial, 40% covered at most" in page()
assert "partial, 40 % covered" in lunar.rows([ev("Jupiter", "P:Jupiter", 90.0, 76.0, "partial")])[0]["graze"]
# planets only: the header says so and names no star catalog; --no-stars alone has nothing to search
lunar.save(evs, dict(sm, star_search=False), "", dbp, new_series=True, csv_path=csv_path)
p = page()
assert "no stars, 3 occultations" in p and "+ Hipparcos" not in p
try:
    lunar.main(["--no-stars"])
    raise AssertionError("accepted")
except SystemExit as ex:
    assert ex.code == 2

# the world map with a body: a target at rest, far away and tiny gives the star's map; a disk is touched by more places
# than hide it. Stand-in SPICE: the Moon passing in front of the target, an Earth that does not turn
from pysyzygos import moonmap as MM


class Spice:
    far = 1e14

    def spkpos(self, name, et, frame, corr, obs):
        if name == "MOON":
            return np.array([D, 0.95 * et, 900.0]), 0.0
        return (np.array([0.0, 1.5e8, 0.0]) if name == "SUN" else np.array([self.far, 0.0, 0.0])), 0.0

    def pxform(self, a, b, et):
        return np.eye(3)


sp = Spice()
star = MM.fields(sp, [1.0, 0.0, 0.0], 0.0, RM, grid_deg=10.0)
F = MM.fields(sp, None, 0.0, RM, grid_deg=10.0, body=("X", 1e-3))
assert (star["occ"] == F["occ"]).all() and star["occ"].any() and not star["occ"].all()
assert np.nanmax(np.abs(star["et_d"] - F["et_d"])) < 0.5 and np.nanmax(np.abs(star["dmin_km"] - F["dmin_km"])) < 0.5
assert abs(star["global"][0] - F["global"][0]) < 0.5 and "din_km" not in star
sp.far = 8.0e8
F = MM.fields(sp, None, 0.0, RM, grid_deg=2.0, body=("X", 4 * 71492.0))       # a large disk: a wide partial zone
hid = F["din_km"] < 0
assert (F["occ"] | ~hid).all() and hid.sum() < F["occ"].sum()
assert F["global"][0] < np.nanmin(F["et_d"]) + 1 and "Fully hidden limit" in MM.kml(F, "t")

# the preview with a disk: both contacts as rings, the system's other bodies, no field stars needed
from pysyzygos import moonpreview as MP
a = np.radians(np.arange(0.0, 360.0, 1.0))
c, rm = (-950.0, 0.0), 950.0
limb = np.stack((c[0] + rm * np.sin(a), c[1] + rm * np.cos(a)), axis=1)
line = np.stack((np.arange(-5, 6) * 10.0, np.zeros(11)), axis=1)
none = dict(x=np.zeros(0), y=np.zeros(0), g=np.zeros(0), bp_rp=np.zeros(0))
svg = MP.render_svg(dict(
    phase="D", utc="2026-10-06T08:25:05.00", name="Jupiter", g=-1.9, limb="B", pa=85.0, ca=-67.0, cusp="N", alt=17.0,
    sun_alt=-32.0, illum=20.0, limb_h=None, profile="", graze=False, field=1800.0, fov=(462.0, 264.0), moon_c=c, limb_xy=limb,
    sun_pa=80.0, lit_frac=0.2, r_mean=rm, track=line, track_t=np.arange(-5, 6) * 20.0, stars=none, arcsec_km=1.8, site="T",
    vn=-0.9, zoom=dict(field=110.0, limb=limb[80:100], track=line, t=np.arange(-5, 6) * 20.0),
    disk=dict(r=17.0, color="#ead2a8", sun_pa=80.0, lit_frac=0.99, type="total", coverage=1.0, ref="08:25:40.1",
              at_limb=True, rings=[("C1", "08:25:05.0", 17.0, 0.0), ("C2", "08:26:15.2", -17.0, 0.0)],
              others=[("Io", 120.0, 10.0, False), ("Callisto", 400.0, 30.0, False), ("Europa", -100.0, 0.0, False)])))
for want in ("C1 08:25:05.0 · C2 08:26:15.2", ">C1</text>", ">C2</text>", ">Callisto</text>", "disk 34.0″, 99% lit"):
    assert want in svg, want
assert ">Europa</text>" not in svg and "<title>Europa</title>" in svg      # behind the Moon: no name drawn
print("MOON BODIES TESTS PASSED")
