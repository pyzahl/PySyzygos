"""The second orbit beside the prediction's (JPL's or NIMA's): the difference across the track and in time
(targetorbits.orbit_difference), when its center line is drawn (alt_line_wanted), switching the orbits in SPICE
(other_orbit, with a stand-in), the report's time note and hover, the favorites summary, the KML's shaded paths. No
network, no SPICE kernels."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys, tempfile, math
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import targetorbits as TO, searchstate as SS, report as R, paths as P, favorites as F

# star toward +z: the fundamental plane is x/y; the target moves +x at 20 km/s
z, v = np.array([0.0, 0.0, 1.0]), np.array([20.0, 0.0, 3.0])          # (the z part of the motion does not count)
d = TO.orbit_difference(np.array([200.0, 0.0, 999.0]), v, z)             # 200 km ahead along the motion
assert abs(d["along_km"] - 200) < 1e-9 and abs(d["across_km"]) < 1e-9 and abs(d["dt_s"] + 10.0) < 1e-9, d   # 10 s earlier
d = TO.orbit_difference(np.array([0.0, 5.0, 0.0]), v, z)                 # 5 km to the side
assert abs(abs(d["across_km"]) - 5.0) < 1e-9 and abs(d["dt_s"]) < 1e-9 and abs(d["speed_kms"] - 20.0) < 1e-9
assert TO.orbit_difference(np.ones(3), np.array([0.0, 0.0, 4.0]), z) is None   # no motion in the plane

# the center line: only when more than 10 % of the shadow width apart (at least 1 km)
assert not TO.alt_line_wanted(3.0, 19.2) and TO.alt_line_wanted(4.0, 19.2)    # width 38.4 km: 3.84 km
assert not TO.alt_line_wanted(0.9, 2.0) and TO.alt_line_wanted(1.1, 2.0)      # small body: at least 1 km

# switching: NIMA's file loaded over JPL's for the block, or the loaded NIMA file taken away
calls = []
TO.spice = type("S", (), dict(furnsh=staticmethod(lambda p: calls.append(("load", p))),
                              unload=staticmethod(lambda p: calls.append(("unload", p)))))
SS.ORBIT_ALT["1"] = dict(kind="nima", label="NIMAv7", path="n.bsp", det={})
with TO.other_orbit("1") as label:
    assert label == "NIMAv7" and calls == [("load", "n.bsp")]
assert calls == [("load", "n.bsp"), ("unload", "n.bsp")]
calls.clear()
SS.ORBIT_ALT["2"] = dict(kind="jpl", label="JPL#28", path="n2.bsp", det=None)
try:
    with TO.other_orbit("2"):
        raise RuntimeError("inside")
except RuntimeError:
    pass
assert calls == [("unload", "n2.bsp"), ("load", "n2.bsp")], calls        # back even after an error

# the report: hover text, the time note (amber, red when they disagree), its recording-window advice
rec = dict(orbit_alt="NIMAv7", orbit_alt_across_km=-2.5, orbit_alt_dt_s=9.6, orbit_alt_sigma_km=40.0,
           orbit_alt_sigma_s=3.0, orbit_alt_flag="disagree", ground_scale=1.87)
R.DISTANCE = "ground"
a = R.orbit_alt_info(rec)
assert abs(a["across_km"] - 2.5 * 1.87) < 1e-9 and a["off"] and a["where"] == "on the ground"
t = R.orbit_alt_text(a)
assert t.startswith("The other orbit (NIMAv7) puts the event 9.6 s later and its path 4.7 km apart on the ground") and "disagree" in t
m = R.orbit_alt_mark(dict(orbit_alt=a))
assert 'class="swarn"' in m and "orbits +10 s" in m and "end it 10 s later" in m, m
m = R.orbit_alt_mark(dict(orbit_alt=R.orbit_alt_info(dict(rec, orbit_alt_dt_s=-2.2, orbit_alt_flag=""))))
assert 'class="swarn2"' in m and "orbits −2 s" in m and "start it 2 s earlier" in m, m
assert R.orbit_alt_mark(dict(orbit_alt=R.orbit_alt_info(dict(rec, orbit_alt_dt_s=0.4, orbit_alt_flag="")))) == ""
assert R.orbit_alt_info({}) is None and R.orbit_alt_mark({}) == "" and R.orbit_alt_text(None) == ""
R.DISTANCE = "plane"
assert R.orbit_alt_info(rec)["across_km"] == 2.5 and "in the fundamental plane" in R.orbit_alt_text(R.orbit_alt_info(rec))
R.DISTANCE = "ground"
assert "The other orbit (NIMAv7)" in R.orbit_text(dict(solution="JPL#28", orbit_alt=a))
assert F._orbit_alt_text(rec).startswith("The other orbit (NIMAv7)") and F._orbit_alt_text({}) == ""

# the KML: the other center line and both shadow paths as areas; the report map still opens at the observer
pts = lambda dy: [(i * 60.0, 140.0 + i, 33.0 + dy, 5.0) for i in range(5)]
paths = dict(center=pts(0), edge_plus=pts(0.2), edge_minus=pts(-0.2), sigma1_plus=pts(0.3), sigma1_minus=pts(-0.3),
             sigma_plus=pts(0.5), sigma_minus=pts(-0.5), orbit_alt=("NIMAv7", pts(0.05)),
             orbit_areas=[("JPL#28", pts(0.2), pts(-0.2)), ("NIMAv7", pts(0.25), pts(-0.15))])
P.spice = type("S", (), dict(et2utc=staticmethod(lambda et, f, p: "2027-03-15T18:31:00")))
f = os.path.join(tempfile.mkdtemp(), "a.kml")
P.write_shadow_kml(paths, f, "T", observer=(141.0, 33.0))
names = [e.text for e in ET.parse(f).getroot().iter("{http://www.opengis.net/kml/2.2}name")]
assert "Other orbit NIMAv7" in names and "Shadow path, orbit JPL#28" in names and "Shadow path, orbit NIMAv7" in names
dd = R.kml_to_data(f)
assert len(dd["polys"]) == 2 and dd.get("fit") != "areas", dd.get("fit")
assert next(ln for ln in dd["lines"] if ln["name"].startswith("Other orbit"))["color"] == "#475569"
assert len(dd["polys"][0]["pts"]) == 11                                  # 5 + 5 points, closed
print("ORBIT COMPARE TESTS PASSED")
