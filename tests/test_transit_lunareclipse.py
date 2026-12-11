"""Transits (transit.py), lunar eclipses (lunareclipse.py), planets on the real limb (moonbodies.on_limb) and the
anywhere-on-Earth point (moonearth.ground_point): contacts against analytic times with stand-in observers and a stand-in
SPICE; no kernels."""
import _testtmp  # noqa: F401
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import limb, lunar, lunareclipse as LE, moonbodies as B, moonearth as ME, transit as T

AS = math.radians(1 / 3600.0)
AU = 1.495978707e8


def t_of(sep, w, b):                                     # cos sep = cos b cos(w t) for circles of relative rate w
    return math.acos(math.cos(sep) / math.cos(b)) / w


# ------------------------------------------------------------------ transits: the planet in front of the Sun
class Sky:
    """The Sun at rest on the x axis; the planet (at dist) on a great circle offset by b, rate w, closest at t = 1000."""
    def __init__(self, w, b, dist):
        self.w, self.b, self.dist = w, b, dist

    def target(self, name, et):
        if name == "SUN":
            return AU * np.array([1.0, 0.0, 0.0])
        c = self.w * (et - 1000.0)
        return self.dist * np.array([math.cos(self.b) * math.cos(c), math.cos(self.b) * math.sin(c), math.sin(self.b)])


r_sun, r_p, dist = 696000.0, 2439.7, 0.6 * AU
rs, rp = math.asin(r_sun / AU), math.asin(r_p / dist)
w = 4.0 * AS / 60.0                                      # Mercury: ~4"/min across the Sun
for b in (0.0, 600 * AS):
    s = T.solve(Sky(w, b, dist), "P:Mercury", 1050.0, r_sun, r_p)
    assert s["type"] == "annular" and abs(s["et_ca"] - 1000.0) < 0.05, s     # (annular = the whole disk on the Sun)
    for k, sep, sign in (("c1", rs + rp, -1), ("c2", rs - rp, -1), ("c3", rs - rp, 1), ("c4", rs + rp, 1)):
        assert abs(s[k] - (1000.0 + sign * t_of(sep, w, b))) < 5e-3, (b, k, s[k])
    assert 4 * 3600 < s["c4"] - s["c1"] < T.MAX_S, s["c4"] - s["c1"]
s = T.solve(Sky(w, rs, dist), "P:Mercury", 1050.0, r_sun, r_p)              # only the edge: no C2/C3
assert s["type"] == "partial" and s["c2"] is None
assert T.solve(Sky(w, rs + 2 * rp, dist), "P:Mercury", 1050.0, r_sun, r_p) is None


class Spice:
    """spkpos for the conjunction scan: the Sun fixed; Mercury in front of it at t0, behind it at t1."""
    def __init__(self, t0, t1):
        self.t0, self.t1 = t0, t1

    def spkpos(self, name, et, frame, abcorr, obs):
        if name == "SUN":
            return AU * np.array([1.0, 0.0, 0.0]), 0.0
        near = abs(et - self.t0) < abs(et - self.t1)
        tc, d = (self.t0, 0.6 * AU) if near else (self.t1, 1.4 * AU)
        c = math.radians(2.0) * (et - tc) / 43200.0
        return d * np.array([math.cos(0.1 * rs) * math.cos(c), math.cos(0.1 * rs) * math.sin(c), math.sin(0.1 * rs)]), 0.0


sp = Spice(30 * 86400.0, 90 * 86400.0)
conj = T.conjunctions(sp, 0.0, 120 * 86400.0, "P:Mercury")
assert len(conj) == 1 and abs(conj[0][0] - 30 * 86400.0) < 2.0, conj                 # the superior one is left out

# ------------------------------------------------------------------ lunar eclipses
D_MOON = 384400.0


class SpiceLE:
    """The Sun on the -x axis (anti-Sun +x); the Moon on a great circle offset by b, closest to the axis at t = 0."""
    def __init__(self, b, w=0.55 * AS):
        self.b, self.w = b, w

    def spkpos(self, name, et, frame, abcorr, obs):
        if name == "SUN":
            return AU * np.array([-1.0, 0.0, 0.0]), 0.0
        c = self.w * et
        return D_MOON * np.array([math.cos(self.b) * math.cos(c), math.cos(self.b) * math.sin(c), math.sin(self.b)]), 0.0


ang = lambda r, d: math.asin(r / d)
pi_m, pi_s, s_s, s_m = ang(6378.137, D_MOON), ang(6378.137, AU), ang(LE.E.sun_radius_km(), AU), ang(LE.MOON_KM, D_MOON)
um, pen = 1.01 * pi_m - s_s + pi_s, 1.01 * pi_m + s_s + pi_s
for b, kind in ((0.0, "total"), (um, "partial"), (um + 1.5 * s_m, "penumbral")):
    sp = SpiceLE(b)
    s = LE.solve(sp, 100.0)
    assert s["type"] == kind and abs(s["max"]) < 0.05, (b, s["type"], s["max"])
    assert abs(s["umag"] - (um + s_m - b) / (2 * s_m)) < 1e-6 and abs(s["pmag"] - (pen + s_m - b) / (2 * s_m)) < 1e-6
    for k, sep, sign in (("p1", pen + s_m, -1), ("p4", pen + s_m, 1), ("u1", um + s_m, -1), ("u4", um + s_m, 1),
                         ("u2", um - s_m, -1), ("u3", um - s_m, 1)):
        if s[k] is not None:
            assert abs(s[k] - sign * t_of(sep, sp.w, b)) < 5e-3, (b, k, s[k])
        else:
            assert sep <= b + 1e-12, (b, k)
assert LE.solve(SpiceLE(pen + 1.2 * s_m), 0.0) is None
ch = LE.state(SpiceLE(0.0), 0.0, rule="chauvenet")
assert abs(ch[1] - 1.02 * (0.998340 * pi_m - s_s + pi_s)) < 1e-12 and ch[2] > pen       # the older, larger shadow


class Obs:                                               # a site that always has the Moon at 30 deg
    name = "test"

    def target(self, name, et):
        return np.array([1.0, 0.0, 0.0]) * (D_MOON if name == "MOON" else -AU)

    def alt_az(self, et, d):
        return (30.0, 180.0) if d[0] > 0 else (-30.0, 0.0)


class SpiceUTC(SpiceLE):
    def et2utc(self, et, fmt, prec):
        from datetime import datetime, timedelta, timezone
        return (datetime(2026, 3, 3, tzinfo=timezone.utc) + timedelta(seconds=float(et))).strftime("%Y-%m-%dT%H:%M:%S.%f")[:20 + prec]


sp = SpiceUTC(0.0)
ev = LE.event(Obs(), sp, LE.solve(sp, 100.0))
rec = LE.record_fields(ev)
assert rec["lecl_type"] == "total" and rec["lecl_seen"] == 1.0 and rec["lecl_u2_utc"] and rec["lecl_total_s"] > 0
assert ev["D"]["visible"] and ev["body"]["target"] == LE.TARGET
svg = LE.diagram_svg(dict(type="total", date="2026-03-03", site="test", umag=1.15, pmag=2.18, rho_u=0.7, rho_p=1.2,
                          s_moon=0.25, ecl=0.3, total_s=3500.0, partial_s=12400.0, pen_s=20300.0, seen=1.0,
                          views=[dict(label=k, time="11:00:00", x=0.1 * i, y=0.0, alt=10.0 - 5 * i)
                                 for i, k in enumerate(("P1", "U1", "U2", "greatest", "U3", "U4", "P4"))]))
assert svg.startswith("<svg") and svg.count("<circle") >= 9 and "below" in svg

# ------------------------------------------------------------------ planets on the real limb
D = 384400.0


class SkyM:
    def __init__(self, wm, b, dist):
        self.wm, self.b, self.dist = wm, b, dist

    def target(self, name, et):
        x = et - 1000.0
        if name == "MOON":
            return D * np.array([math.cos(self.wm * x), math.sin(self.wm * x), 0.0])
        return self.dist * np.array([math.cos(self.b), 0.0, math.sin(self.b)])


class H:
    name = "flat"
    sources = [type("G", (), {"ppd": 16})()]


orig = (limb.orientation, limb.profile)
try:
    limb.orientation = lambda spice, obs, et: np.eye(3)
    obs = SkyM(0.45 * AS, 300 * AS, 8.0e8)
    for h in (0.0, 2.0):                                 # a limb 2 km above the sphere everywhere: contacts shift by h / v
        limb.profile = lambda Hh, R, s, pa, h=h: (np.full(len(np.atleast_1d(pa)), lunar.LIMB_RADIUS_KM + h), None)
        sm = B.solve(obs, "X", 71492.0, 1050.0, 900.0)
        rl = B.on_limb(None, obs, "X", 71492.0, sm, H())
        if h == 0.0:
            for k in ("c1", "c2", "c3", "c4", "mid_d", "mid_r"):
                assert abs(rl[k] - sm[k]) < 0.05, (k, rl[k] - sm[k])
        else:
            big = B.solve(obs, "X", 71492.0, 1050.0, 900.0, moon_km=lunar.LIMB_RADIUS_KM + h)
            for k in ("c1", "c2", "c3", "c4"):
                assert abs(rl[k] - big[k]) < 0.1, (k, rl[k] - big[k])
            assert rl["c1"] < sm["c1"] and rl["c4"] > sm["c4"]
            assert abs(rl["limb_h"]["c1"] - (lunar.LIMB_RADIUS_KM + h - limb.R0_KM)) < 1e-9
        assert rl["smooth"]["c1"] == sm["c1"]
finally:
    limb.orientation, limb.profile = orig
near, far = B.disk_edges(np.array([0.0, 100.0]), 10.0, np.array([0.0, 90.0]))
assert abs(near[0] - 90.0) < 1e-9 and abs(far[0] - 110.0) < 1e-9 and np.isnan(near[1])


# ------------------------------------------------------------------ anywhere on Earth: the event's point
class SpiceG:
    def pxform(self, a, b, et):
        return np.eye(3)

    def surfpt(self, p, u, a, b, c):
        p, u = np.asarray(p, float), np.asarray(u, float) / np.linalg.norm(u)
        k = np.array([1 / a, 1 / b, 1 / c])
        A, Bq, Cq = np.sum((u * k) ** 2), 2 * np.sum(p * u * k ** 2), np.sum((p * k) ** 2) - 1
        disc = Bq * Bq - 4 * A * Cq
        if disc < 0:
            raise ValueError("miss")
        return p + (-Bq - math.sqrt(disc)) / (2 * A) * u

    def recgeo(self, p, a, f):
        return math.atan2(p[1], p[0]), math.atan2(p[2], math.hypot(p[0], p[1])), 0.0


lat, lon = ME.ground_point(SpiceG(), np.array([0.0, 0.0, 400000.0]), np.array([0.0, 0.0, 1.0]), 0.0)
assert abs(lat - 90.0) < 1e-9
lat, lon = ME.ground_point(SpiceG(), np.array([0.0, 8000.0, 400000.0]), np.array([0.0, 0.0, 1.0]), 0.0)
assert abs(lat) < 1e-9 and abs(lon - 90.0) < 1e-9                                   # missed: the nearest point
lat, lon = ME.ground_point(SpiceG(), np.array([400000.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0]), 0.0)
assert abs(lat) < 1e-9 and abs(lon) < 1e-9                                          # the point under the body

print("TRANSIT AND LUNAR ECLIPSE TESTS PASSED")
