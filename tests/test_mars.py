"""Sites on Mars (mars.py): Mars time (Mars24's worked example), mission sols, the site's frame, the scan's annulus test,
the landers as reference sites, the geoid and the runs that refuse a Mars site, the report rows and the track picture.
SPICE stand-ins only (the full check against the rovers' published transits: VERIFICATION 7.7)."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import io
import math
import os
import sys
from contextlib import redirect_stdout

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import mars as M, refsites as R, geoid

J2000_UTC_DAY = 2451545.0


class Spice:
    """The calls mars.py makes, with Mars a sphere-like ellipsoid fixed in J2000 (rotation about z by Mars' rate)."""
    RADII = {499: (3396.19, 3396.19, 3376.20), 401: (13.0, 11.4, 9.1), 402: (7.8, 6.0, 5.1)}

    def unitim(self, et, a, b):
        return et                                             # TT = TDB to 2 ms

    def str2et(self, s):                                      # ISO UTC -> s past J2000 (TT - UTC 69.184 s, fixed)
        import datetime as dt
        t = dt.datetime.fromisoformat(s.replace("Z", "")).replace(tzinfo=dt.timezone.utc)
        j0 = dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)
        return (t - j0).total_seconds() + 69.184

    def bodvcd(self, code, item, n):
        if item == "PM":
            return 3, [176.63, 350.89198226, 0.0]
        return 3, list(self.RADII[code])

    def latrec(self, r, lon, lat):
        return [r * math.cos(lat) * math.cos(lon), r * math.cos(lat) * math.sin(lon), r * math.sin(lat)]

    def surfnm(self, a, b, c, p):
        n = np.array([p[0] / a ** 2, p[1] / b ** 2, p[2] / c ** 2])
        return n / np.linalg.norm(n)

    def pxform(self, f, t, et):
        w = math.radians(176.63 + 350.89198226 * et / 86400.0)
        c, s = math.cos(w), math.sin(w)
        R = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])   # body-fixed -> J2000
        return R if f == M.FRAME else R.T


sp = Spice()

# Mars time: Mars24's worked example (2000-01-06 00:00:00 UTC: TT - UTC 64.184 s, MSD 44795.99976, MTC 23:59:39)
et = 4.5 * 86400.0 + 64.184 - 43200.0 + 43200.0               # JD_TT 2451549.5007428 as seconds past J2000 TT
assert abs(M.msd(sp, et) - 44795.99976) < 2e-5, M.msd(sp, et)
assert M.hms(M.lmst_h(sp, et, 0.0)) == "23:59:39", M.hms(M.lmst_h(sp, et, 0.0))
assert M.hms(M.lmst_h(sp, et, 15.0)) == "00:59:39"            # one hour per 15 deg east
assert M.hms(25.5) == "01:30:00" and M.hms(1.5, 1) == "01:30:00.0"
assert M.hms(23.999999, 1) == "00:00:00.0"                     # (rounds over midnight)
assert M.hms(M.mtc_h(sp, et)) == "23:59:39" and M.sol_date(sp, et, 0.0) == 44795

# sols: the landing's local sol is sol 0; one Mars sol (88,775.244 s) later sol 1
land = "2021-02-18T20:55:00"
e0 = sp.str2et(land)
assert M.sol(sp, e0, 77.45, land) == 0
assert M.sol(sp, e0 + 397 * 88775.244, 77.45, land) == 397
assert M.sol(sp, e0, 77.45, None) is None

# the observer: on the ellipsoid at height 0, up = the ellipsoid's normal, east horizontal
obs = M.MarsObserver(sp, 18.4447, 77.4508, 0.0, "P")
a, c = 3396.19, 3376.20
x = obs.itrf
assert abs((x[0] ** 2 + x[1] ** 2) / a ** 2 + x[2] ** 2 / c ** 2 - 1.0) < 1e-12
assert abs(math.degrees(math.atan2(x[2], math.hypot(x[0], x[1]))) - 18.4447) < 1e-9      # planetocentric
assert abs(obs.east_itrf @ obs.up_itrf) < 1e-12 and abs(obs.east_itrf[2]) < 1e-12
high = M.MarsObserver(sp, 18.4447, 77.4508, 2000.0)
assert abs(np.linalg.norm(high.itrf - obs.itrf) - 2.0) < 1e-9
alt, az = obs.alt_az(1000.0, obs._rot(1000.0) @ obs.up_itrf)                             # the zenith
assert abs(alt - 90.0) < 1e-9
alt, az = obs.alt_az(1000.0, obs._rot(1000.0) @ obs.east_itrf)
assert abs(alt) < 1e-9 and abs(az - 90.0) < 1e-9

# the scan's turn of the Sun's direction between hourly samples equals the full rotation
w = M.rate_rad_s(sp)
v = np.array([0.3, -0.5, 0.81])
v /= np.linalg.norm(v)
t0, dt = 5000.0, 1234.0
direct = sp.pxform("J2000", M.FRAME, t0 + dt) @ v
turned = M._rot3(np.array([w * dt]))[0] @ (sp.pxform("J2000", M.FRAME, t0) @ v)
assert np.allclose(direct, turned, atol=1e-12)

# the landers as reference sites: body mars and sol 0 kept
g = R.groups()["mars_landers"]
assert g["body"] == "mars" and any(s["station"] == "Perseverance" for s in g["stations"])
sites = {}
R.add(sites, "mars_landers")
p = sites["Mars Perseverance"]
assert p["body"] == "mars" and p["landing_utc"] == "2021-02-18T20:55:00" and M.is_mars(p)
assert not M.is_mars({"lat": 1}) and not M.is_mars("Place (Observer)") and not M.is_mars(None)
assert geoid.fill(dict(p))["geoid_m"] == 0.0                 # no Earth geoid on Mars
assert "body" not in sites.get("IOTA Halifax", {})

# runs that need an Earth site leave with exit code 2 and say why
out = io.StringIO()
with redirect_stdout(out):
    try:
        M.refuse(p, "The pick")
        raise AssertionError("no exit")
    except SystemExit as ex:
        assert ex.code == 2
assert "needs a site on Earth" in out.getvalue()
M.refuse({"lat": 1.0}, "The pick")                            # an Earth site: nothing happens

# record fields at the end of a transit record
ev = dict(mars=dict(msd=54703.0637612, sol_date=54703, lmst="06:41:37.0", ltst="07:20:48.2", mtc="01:31:48.8", sol=2399,
                    contacts=dict(c1="06:41:20.2", c4="06:41:53.7"), outline_km=(11.623, 9.271), r_eq_km=10.4))
f = M.record_fields(ev)
assert f == dict(site_body="mars", mars_sol_date=54703, mars_sol=2399, mars_lmst="06:41:37.0", mars_ltst="07:20:48.2",
                 mars_mtc="01:31:48.8", mars_msd=54703.06376, mars_c1_lmst="06:41:20.2", mars_c2_lmst="",
                 mars_c3_lmst="", mars_c4_lmst="06:41:53.7", body_outline_km=[11.62, 9.27]), f
assert M.hms(6.6936, 1) == "06:41:37.0"
assert M.record_fields({}) == {}

# the track picture of a large disk (Phobos): contacts as dashed outlines, Mars time line, seconds in the marks
from pysyzygos import transit as T
d = dict(name="Phobos", date="2027-11-19", site="P", ratio=0.41, diam=545.0, sep=333.0, sun_arcsec=672.0,
         type="transit", duration_s=34.4, seen=1.0, x=[-1.3, 0.0, 1.3], y=[-0.4, -0.5, -0.4], alt=[16.0] * 3,
         marks=[dict(x=-0.5, y=-0.48, label="10:06:53")], zen=0.3, axis=20.0, geo={},
         views=[dict(label=k, time="10:06:43.0", x=0.3 * i - 0.6, y=-0.5, pa=200.0, v=100.0, alt=16.0)
                for i, k in enumerate(("C1", "C2", "greatest", "C3", "C4"))],
         mars=ev["mars"])
svg = T.track_svg(d)
assert svg.count('stroke-dasharray="4 3"') == 4 and "LMST 06:41:37.0" in svg and "MTC 01:31:48.8" in svg
assert "mission sol 2399" in svg and "local mean solar time" in svg and " UT" not in svg
assert "34.4 s from C1 to C4" in svg and "Mars' north up" in svg and "geocentric" not in svg
assert T.front("M:Phobos")["spice"] == "PHOBOS" and T.front("P:Venus")["spice"] == "VENUS"

# the report: a Mars header and LMST/sol under the name; durations under 2 min in seconds
from pysyzygos import report
run = dict(kind="transit", version="x", run_utc="2026-12-13T00:00:00", window_start="2026-12-13", window_days=365.0,
           window_years=1, events=1, limits={}, site=dict(name="P", lat=18.4, lon=77.4, ele=0.0, body="mars"))
info = dict(report.header_info(run, 18.4, 77.4))
assert "on Mars" in info["Site"] and "Phobos and Deimos" in info["Transits"] and "Mars Sol Date" in info["Times"]

print("test_mars: all passed")
