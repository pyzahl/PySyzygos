"""Observers off the Earth (observer.py, spacecraft.py): spacecraft presets and elongation limits, an own orbit
(straight line), the visibility from space (Sun elongation, bodies in front), the Site tab's orbit line. SPICE
stand-ins only (the real check, Webb and Chariklo 2022: VERIFICATION 9.5)."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import observer as O, spacecraft as SC

# presets, a typed Horizons id, an own orbit
assert SC.preset(dict(spacecraft="jwst"))[0] == "-170" and SC.elong_limits(dict(spacecraft="JWST")) == (85.0, 135.0)
assert SC.preset(dict(spacecraft="HST"))[2] == 1                       # Hubble: 1-min samples (95-min orbit)
assert SC.preset(dict(spacecraft="-98"))[0] == "-98"                   # any Horizons id
assert SC.elong_limits(dict(spacecraft="HST", sun_elong_min=60)) == (60.0, 180.0)   # the site's own limit wins
assert SC.preset(dict(orbit=dict(center="EARTH"))) is None and "own orbit around EARTH" in SC.describe(dict(orbit={}))
assert SC.center_body(dict(spacecraft="LUCY")) == "SUN" and SC.center_body(dict(orbit=dict(center="mars"))) == "MARS"


class Spice:
    """Stand-in: str2et of ISO UTC (seconds from 2026-12-14T00:00), bodies at fixed J2000 positions."""
    POS = {"SUN": np.array([1.5e8, 0.0, 0.0]), "EARTH": np.array([0.0, 7000.0, 0.0]), "MOON": np.array([0.0, 0.0, -3.8e5])}

    def str2et(self, s):
        return 0.0

    def spkpos(self, b, et, frame, abcorr, obs):
        return self.POS[b], 0.0

    def bodvcd(self, code, item, n):
        return 3, [1737.4, 1737.4, 1737.4]

    def bodn2c(self, name):
        return 301


sp = Spice()
st = SC.own_states(sp, dict(epoch="2026-12-14T00:00:00", r_km=[1.0, 2.0, 3.0], v_kms=[0.5, 0.0, -1.0],
                            propagate="linear"), [0.0, 10.0])
assert np.allclose(st[1], [6.0, 2.0, -7.0, 0.5, 0.0, -1.0]) and np.allclose(st[0][:3], [1.0, 2.0, 3.0])

# visibility from space: elongation window, the Earth (7000 km away, radius 6378: 65.7 deg + 0.5) in front
sky = lambda d, el=(0.0, 180.0): O.sky_clear(sp, "OBS", 0.0, d, el, ["EARTH", "MOON"])
ok, e, b = sky([0.0, 1.0, 0.0])                                         # straight at the Earth
assert not ok and b == "EARTH" and abs(e - 90.0) < 1e-9
ok, e, b = sky([0.0, -1.0, 0.0])                                        # away from it: clear
assert ok and b == ""
ok, e, b = sky([0.0, -1.0, 0.0], (85.0, 135.0))                         # Webb's window: 90 deg from the Sun is fine
assert ok
ok, e, b = sky([1.0, 0.0, 0.0], (85.0, 135.0))                          # at the Sun: outside the window
assert not ok and e < 1e-6 and b == ""
at = lambda deg: np.array([math.sin(math.radians(deg)), math.cos(math.radians(deg)), 0.0])   # deg from the Earth
assert sky(at(66.3))[0] and not sky(at(66.0))[0]      # the Earth's disk: asin(6378/7000) = 65.67 deg + 0.5 deg pad

# Space observer: its own centre, no horizon
s = O.Space(sp, "OBS", label="test", elong=(50.0, 180.0), near="earth")
assert s.blockers == ["EARTH", "MOON"] and s.alt_az(0.0, [0, 0, 1]) == (90.0, 0.0) and not s.pos(0.0).any()
assert s.surface.a == 0.0 and s.surface.f == 0.0 and s.kind == "space" and s.pole(0.0) is None

# the Site tab's orbit line
from pysyzygos.gui_site import keep_other_keys, orbit_text, parse_orbit
o = parse_orbit("earth 2026-12-14T00:00:00 42164 0 0 0 3.0747 0 two-body")
assert o == dict(center="EARTH", epoch="2026-12-14T00:00:00", r_km=[42164.0, 0.0, 0.0], v_kms=[0.0, 3.0747, 0.0],
                 propagate="two-body")
assert parse_orbit("SUN, 2026-12-14T00:00:00, 1.5e8, 0, 0, 0, 0, 0")["propagate"] == "two-body"
for bad in ("EARTH 2026", "EARTH 2026-12-14 1 2 3 4 5 6 sideways"):
    try:
        parse_orbit(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
# Horizons' trajectory records (texts as Horizons writes them, 2026-12-13)
r = SC.parse_record(""" SPACECRAFT TRAJECTORY:
   The trajectory here is a concatenation of publicly released JSpOC two-line
   elements.""", "2026-12-13T10:00:00")
assert r["kind"] == "tle" and r["measured_to"] == "2026-12-13T10:00:00"
r = SC.parse_record(""" Trajectory files                             Start (TDB)         End (TDB)
 ----------------------------------------  -----------------  -----------------
 DEFINITIVE_EPHEMERIS_202135913-2026333    2021-Dec-25 13:01  2026-Dec-07 00:01
 28D_NOBURN_PREDICT_SK_2026341000000_05U   2026-Dec-07 00:01  2027-Jan-04 00:01
 5Y_SCHEDULE_2026341000000_05U.V0.1        2027-Jan-04 00:01  2031-Dec-06 23:59""", "x")
assert r["kind"] == "navigation" and r["measured_to"] == "2026-12-07T00:01:00" and len(r["files"]) == 3
r = SC.parse_record("Post-launch trajectory from navigation.\nData fit through 2026-Nov-22, prediction thereafter:", "x")
assert r["kind"] == "navigation" and r["measured_to"] == "2026-11-22T00:00:00"
r = SC.parse_record("  Concatenated short-term tag-up predictions, each covering ~3-4 days:\n\n"
                    "  Last tracking data used is 2026-Dec-07, predicts thereafter.\n", "x")      # TESS (-95)
assert r["kind"] == "navigation" and r["measured_to"] == "2026-12-07T00:00:00"
assert SC.parse_record("a reference trajectory", "x")["kind"] == "unknown"


class T:
    def str2et(self, s):
        return 0.0                                      # the measured end at et 0


assert SC.quality(T(), dict(kind="navigation", measured_to="2026-12-07T00:01:00"), -86400.0) == ("measured", -1.0)
k, d = SC.quality(T(), dict(kind="tle", measured_to="x"), 9 * 86400.0)
assert (k, d) == ("prediction", 9.0)
assert "TLE prediction 9.0 days" in SC.describe_quality("Hubble", dict(kind="tle"), k, d)
assert "beyond the measured trajectory (to 2026-12-07)" in SC.describe_quality(
    "Webb", dict(kind="navigation", measured_to="2026-12-07T00:01:00"), "prediction", 20.0)
assert SC.quality(T(), dict(kind="own"), 5.0) == ("own", None) and SC.describe_quality("x", {}, "own", None) is None
assert SC.quality(T(), {}, 5.0) == ("unknown", None)
# the Site tab loses nothing: an own orbit comes back exactly, keys the form does not show stay
o = dict(center="EARTH", epoch="2026-12-14T00:00:00", r_km=[1234567.89, -0.1234567890123, 42164.0],
         v_kms=[0.0, 3.0746612345, -1.5e-7], propagate="linear", naif=-999123, gm_km3_s2=398600.4)
back = parse_orbit(orbit_text(o))
assert back == {k: v for k, v in o.items() if k not in ("naif", "gm_km3_s2")}, back
assert orbit_text({}) == "" and " 42164 " in orbit_text(o)
saved = dict(name="Own", lat=0.0, lon=0.0, ele=0.0, body="space", orbit=o, sun_elong_min=60.0, horizon_name="old", my_note="x")
s = keep_other_keys(dict(name="Own", lat=0.0, lon=0.0, ele=0.0, body="space", orbit=back), saved)
assert s == {k: v for k, v in saved.items() if k != "horizon_name"}, s             # (a horizon removed in the form stays away)
s = keep_other_keys(dict(body="space", spacecraft="JWST"), dict(body="space", spacecraft="HST", sun_elong_min=60.0, mag_limit=14))
assert s == dict(body="space", spacecraft="JWST", mag_limit=14), s                 # another spacecraft: not the old one's window
s = keep_other_keys(dict(lat=1.0), dict(lat=1.0, body="mars", landing_utc="2021-02-18T20:55:00", reference="mars_landers"))
assert "landing_utc" not in s and s["reference"] == "mars_landers", s              # back to the Earth: no landing time
s = keep_other_keys(dict(body="mars", reference="mars_landers", landing_utc="x", mag_limit=14), {}, new_site=True)
assert s == dict(body="mars", mag_limit=14), s                                     # a new site: not part of the stations' group

# Horizons down: the cached trajectory stays, is used, and the run says so; without a cached one: an error
import os, tempfile, time
d = tempfile.mkdtemp()
from pysyzygos import kernels as K


class Sp2(Spice):
    loaded = []

    def et2utc(self, et, fmt, prec):
        return "2026-12-14T00:00:00"

    def furnsh(self, p):
        self.loaded.append(p)


def down(*a, **k):
    raise OSError("no route to host")


sp2, hz, ba = Sp2(), SC._horizons, K.body_alias
SC._horizons, K.body_alias = down, lambda *a: None
site = dict(body="space", spacecraft="HST")
try:
    SC.load(sp2, site, 0.0, 86400.0, d, log=lambda m: None)
    raise AssertionError("no error without any trajectory")
except OSError:
    pass
f = os.path.join(d, f"PySyzygos_observer_{SC.preset(site)[0]}_{SC.preset(site)[1]}_2026-12-14_2026-12-14_{SC.preset(site)[2]}m.bsp")
open(f, "w").write("cached")
open(f[:-4] + ".json", "w").write('{"kind": "tle"}')
os.utime(f, (time.time() - 5 * 86400,) * 2)
assert SC.load(sp2, site, 0.0, 86400.0, d, log=lambda m: None) == "OBSERVER " + SC.preset(site)[4].upper()
assert open(f).read() == "cached" and sp2.loaded == [f] and "cached one of" in SC.LAST["note"], SC.LAST
os.utime(f)
SC.load(sp2, site, 0.0, 86400.0, d, log=lambda m: None)
assert SC.LAST["note"] == ""                                                       # fresh: nothing to say
SC._horizons, K.body_alias = hz, ba
print("test_space_observer: all passed")
