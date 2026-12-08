"""Reference stations (refsites.py): the 18 IOTA North American standard stations as optional sites, added and
removed as a group without touching the user's own sites. No GUI."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import refsites as R

g = R.groups()["iota_nam"]
assert len(g["stations"]) == 18 and g["stations"][0]["station"] == "Halifax"
hal = g["stations"][0]
assert (hal["lat"], hal["lon"]) == (44.6, -63.6)                   # as published (W negative)
hon = [s for s in g["stations"] if s["station"] == "Honolulu"][0]
assert (hon["lat"], hon["lon"]) == (21.3, -157.9)

sites = {"home": dict(lat=1.0, lon=2.0, ele=3.0), "IOTA Toronto": dict(lat=9.0, lon=9.0, ele=9.0)}   # a user's own
added, skipped = R.add(sites, "iota_nam")
assert len(added) == 17 and skipped == ["IOTA Toronto"] and sites["IOTA Toronto"]["lat"] == 9.0
s = sites["IOTA Halifax"]
assert s["reference"] == "iota_nam" and s["ele"] == 0.0 and s["lat"] == 44.6 and "Halifax" in s["name"]
assert len(R.installed(sites, "iota_nam")) == 17
assert R.add(sites, "iota_nam")[0] and len(sites) == 19             # again: the same 17, no duplicates
gone = R.remove(sites, "iota_nam")
assert len(gone) == 17 and set(sites) == {"home", "IOTA Toronto"}

# saved and read back like any site (sites.py), geoid filled in
from pysyzygos import sitesfile
R.add(sites, "iota_nam")
p = os.path.join(tempfile.mkdtemp(), "sites.py")
sitesfile.save_sites(sites, "home", path=p)
back, default = sitesfile.load_sites(p)
assert default == "home" and back["IOTA Denver"]["reference"] == "iota_nam" and "geoid_m" in back["IOTA Denver"]
print("REFSITES TESTS PASSED")
