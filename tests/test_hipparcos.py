"""Hipparcos stars (hipparcos.py) and their merge into the Moon search's star list (lunar.star_list): parsing VizieR's
answers, G from V and V-I, the path selection, and the three cases of the merge: a star Gaia lacks is added, a Gaia
2-parameter star gets Hipparcos' astrometry, a good Gaia star stays Gaia's (named HIP n). Stand-in VizieR text and
catalog; no network, no SPICE."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
import pandas as pd
from pysyzygos import corridor, hipparcos as H, lunar

HIP2 = """#Coosys
HIP\tRArad\tDErad\tPlx\tpmRA\tpmDE\te_RArad\te_DErad\te_Plx\te_pmRA\te_pmDE\tHpmag\tV-I
 \tdeg\tdeg\tmas\tmas/yr\tmas/yr\tmas\tmas\tmas\tmas/yr\tmas/yr\tmag\tmag
------\t------\t------\t------\t------\t------\t------\t------\t------\t------\t------\t------\t------
 21421\t068.98000194\t+16.50976158\t  48.94\t   63.45\t -188.94\t  0.64\t  0.43\t  0.77\t  0.84\t  0.65\t 1.0024\t 1.670
 17702\t056.87115\t+24.10514\t   8.09\t   19.34\t  -43.67\t  0.50\t  0.40\t  0.50\t  0.60\t  0.50\t 2.8500\t 0.020
 17531\t056.29\t+24.48\t   8.50\t   20.00\t  -45.00\t  0.70\t  0.60\t  0.70\t  0.80\t  0.70\t 4.2000\t 0.000
 99999\t\t\t\t\t\t\t\t\t\t\t\t
"""
MAIN = """#Coosys
HIP\tVmag\tV-I\tHD
 \tmag\tmag\t
------\t-----\t-----\t------
 21421\t 0.87\t 1.67\t 29139
 17702\t 2.87\t 0.02\t 23630
 17531\t 4.18\t 0.00\t 23302
"""

a = H.parse(HIP2, MAIN)
assert list(a["hip"]) == [21421, 17702, 17531], a["hip"]          # the row without a position is left out
assert a["hd"][0] == 29139 and abs(a["vmag"][0] - 0.87) < 1e-6
# G from V and V-I with the fitted polynomial; at V-I = 0: G - V = the constant term
assert abs(a["g"][2] - (4.18 + H.FIT_G_MINUS_V[-1])) < 1e-4, a["g"]
assert abs(H.g_estimate(a)[0] - (0.87 + np.polyval(H.FIT_G_MINUS_V, 1.67))) < 1e-4

# save / load / status
home = tempfile.mkdtemp()
os.makedirs(H.folder(home))
np.save(os.path.join(H.folder(home), H.FILE), a)
open(os.path.join(H.folder(home), H.META), "w").write('{"n": 3, "built": "x", "epoch": 1991.25}')
assert H.installed(home) and "3" in H.status(home) and len(H.load(home)) == 3

# linear motion: Aldebaran moves 189 mas/yr south: ~6.4" in 34 years
ra, dec = H.linear(a[:1], 2025.25)
assert abs((dec[0] - a["dec"][0]) * 3600 - (-188.94e-3 * 34)) < 1e-6

# path selection: a path through Aldebaran keeps it only
U = H.unit([68.9, 69.0, 69.1], [16.5, 16.5, 16.5])
sel = H.near_path(a, U, 0.3, 10.0, 2026.9)
assert list(sel["hip"]) == [21421]
assert not len(H.near_path(a, U, 0.3, 0.0, 2026.9))               # G limit

# error at a date: position and motion over the years
assert abs(H.sigma_mas(0.64, 0.84, 1991.25 + 35) - math.hypot(0.64, 0.84 * 35)) < 1e-9

# the merge, on a stand-in catalog with two Gaia stars near the Pleiades: a 2-parameter Alcyone (no proper motion,
# large error) and a good star at HIP 17531's place
from pysyzygos import gaia_local
gaia = pd.DataFrame(dict(source_id=[66714384142368256, 65296907494549120],
                         ra=[56.87115 + 19.34e-3 * 25 / 3.6e3 / math.cos(math.radians(24.1)), 56.29 + 20e-3 * 25 / 3.6e3 / math.cos(math.radians(24.48))],
                         dec=[24.10514 - 43.67e-3 * 25 / 3.6e3, 24.48 - 45e-3 * 25 / 3.6e3],
                         parallax=[0.0, 8.5], pmra=[0.0, 20.0], pmdec=[0.0, -45.0], phot_g_mean_mag=[2.896, 4.26],
                         star_kind=[gaia_local.KIND_2P, 0], ruwe=[np.nan, 1.0], pos_err=[0.47, 0.02],
                         pm_err=[np.nan, 0.03], hip=[0, 17531]))


class Cat:
    hpm_rows = []

    def _path_rows(self, U, w, cap):
        return np.arange(2)

    def frame(self, idx, full=False):
        return gaia.iloc[idx].copy()


corridor.GAIA_EPOCH_YEAR = 2016.0
U = H.unit([56.2, 56.6, 57.0, 69.0], [24.3, 24.3, 24.2, 16.5])     # Pleiades, then Aldebaran (a test path)
logs = []
out = lunar.star_list(Cat(), U, 0.5, 10.0, 2026.9, home=home, log=logs.append)
by = {int(s): r for s, r in zip(out["source_id"], out.to_dict("records"))}
assert -21421 in by and by[-21421]["star_source"] in ("UBSC", "UBAD") and lunar.star_name(by[-21421]) == "HIP 21421"
alc = by[66714384142368256]                                       # matched by position: Hipparcos' astrometry
assert alc["star_source"] in ("UBSC", "UBAD") and alc["hip"] == 17702 and alc["epoch_jyear"] == 2016.0, alc
assert abs(alc["pmra"] - 19.34) < 1.5 and alc["sigma_mas"] < 10          # the bright-star add-on's USNO position
good = by[65296907494549120]                                      # matched by number: stays Gaia's
assert good["star_source"] == lunar.GAIA_SOURCE and good["epoch_jyear"] == 2016.0
assert lunar.star_name(good) == "65296907494549120 = HIP 17531"
assert len(out) == 3 and "1 not in Gaia" in logs[-1] and "1 with Hipparcos" in logs[-1], logs

# without the Hipparcos file: Gaia only, and a note
logs.clear()
out = lunar.star_list(Cat(), U, 0.5, 10.0, 2026.9, home=tempfile.mkdtemp(), log=logs.append)
assert len(out) == 2 and "no Hipparcos stars" in logs[-1]

# linear_place of mixed epochs
ra, dec = lunar.linear_place(out, 2016.0)
assert np.allclose(dec, out["dec"].to_numpy())
print("HIPPARCOS TESTS PASSED")
