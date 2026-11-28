"""gui_common.sigma_needed: the Pick and Search tabs offer 'Build the sigma table' next to the orange warning only
for a pick made without the table, and only while the table is still missing."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ["PYSYZYGOS_HOME"] = tempfile.mkdtemp()
from pysyzygos import gui_common as GC, picks, sigmatable

warned = {"warnings": [picks.SIGMA_WARNING + " (pysyzygos sigmas build): NEOs ... with the fixed allowance"]}
have = [False]
sigmatable.exists = lambda *a, **k: have[0]
assert GC.sigma_needed(warned)
assert not GC.sigma_needed({"warnings": ["an older asteroid list"]})      # another warning: no button
assert not GC.sigma_needed({"warnings": []}) and not GC.sigma_needed(None)
have[0] = True
assert not GC.sigma_needed(warned)                                         # built since: pick again (text says so)
print("sigma_needed: ok")
