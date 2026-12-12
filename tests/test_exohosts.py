"""Gaia DR4 exoplanet candidate hosts (pysyzygos.exohosts): build from the archive's rows (false positives left out),
match by position (proper motion from 2017.5) and brightness, labels and texts; the report's badge."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import exohosts as X

d = tempfile.mkdtemp()
out = os.path.join(d, "hosts.npy")
rows = [dict(source_id=1, gaia_candidate_id="Gaia-ASOI-00001", gaia_confirmed_id="Gaia-3b", known_system="",
             origin="Gaia DR3", solution_type="Orbital", comments="", ra=10.0, dec=20.0, pmra=100.0, pmdec=-50.0,
             phot_g_mean_mag=11.0),
        dict(source_id=2, gaia_candidate_id="Gaia-ASOI-00002", gaia_confirmed_id="", known_system="",
             origin="ExoProba;PDark", solution_type="OrbitalAlternative", comments="", ra=200.0, dec=-30.0, pmra=None,
             pmdec=None, phot_g_mean_mag=9.0),
        dict(source_id=3, gaia_candidate_id="Gaia-TROI-00441", gaia_confirmed_id="", known_system="TOI-169",
             origin="Gaia DR4", solution_type="planetary transit", comments="", ra=50.0, dec=5.0, pmra=0.0, pmdec=0.0,
             phot_g_mean_mag=12.0),
        dict(source_id=4, gaia_candidate_id="Gaia-ASOI-00004", gaia_confirmed_id="", known_system="", origin="ExoProba",
             solution_type="Orbital", comments="SB2", ra=60.0, dec=5.0, pmra=0.0, pmdec=0.0, phot_g_mean_mag=12.0)]
assert X.build(rows, out) == 3                                    # the SB2 false positive left out
X._DATA = None
X.load(out)
# host 1 moved by its proper motion: 10 years after 2017.5, +1.0" in RA (on the sky) and -0.5" in Dec
import math
ra = 10.0 + 1.0 / 3600 / math.cos(math.radians(20.0)); dec = 20.0 - 0.5 / 3600
f = X.fields(ra, dec, 2027.5, 11.2)
assert f["exo_host"] == "planet" and "confirmed exoplanet host Gaia-3b (Gaia-ASOI-00001)" in f["exo_text"], f
assert X.fields(10.0, 20.0, 2017.5, 11.0)["exo_host"] == "planet"                # at its epoch, no motion
assert X.fields(10.0, 20.0, 2047.5, 11.0)["exo_host"] == ""                      # 30 yr: 3.4" away from it
assert X.fields(ra, dec, 2027.5, 13.0)["exo_host"] == ""                       # 2 mag too faint: another star
assert X.fields(ra + 3.0 / 3600, dec, 2027.5, 11.0)["exo_host"] == ""          # 2.8" off
# no proper motion in DR4: the wider radius
f = X.fields(200.0 + 2.0 / 3600 / math.cos(math.radians(30.0)), -30.0, 2027.0, 9.1)
assert f["exo_host"] == "planet?" and "a dark companion" in f["exo_text"] and "(OrbitalAlternative)" in f["exo_text"], f
f = X.fields(50.0, 5.0, 2026.0, None)
assert f["exo_host"] == "planet" and "known planetary system TOI-169" in f["exo_text"], f
assert X.fields(60.0, 5.0, 2026.0, 12.0)["exo_host"] == "" and X.fields("x", 5.0, 2026.0)["exo_host"] == ""
# the report's badge
from pysyzygos import report as R
assert R.exo_mark(dict(exo="planet?", exo_text="Gaia DR4 exoplanet candidate host X")).count("planet?") == 1
assert R.exo_mark(dict()) == ""
print("EXOHOSTS TESTS PASSED")
