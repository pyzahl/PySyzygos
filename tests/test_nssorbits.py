"""Non-single stars (pysyzygos.nssorbits): Thiele-Innes from Campbell elements, Kepler's equation, the photocenter
offset of an orbit (applied while its phase is known), the uncertainty of an acceleration (not extrapolated), the
files and their lookup; corridor.propagate_exact adds the offset."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import json, math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import nssorbits as N

# Thiele-Innes: a face-on circular orbit (i 0, omega 0, node 0): A = G = a0, B = F = 0
A, B, F, G = N.thiele_innes(2.0, 0.0, 0.0, 0.0)
assert np.allclose([A, B, F, G], [2.0, 0.0, 0.0, 2.0])
# Kepler: E - e sin E = M
M, e = np.array([0.3, 2.0, 5.5]), np.array([0.0, 0.5, 0.9])
E = N.kepler(M, e)
assert np.allclose(E - e * np.sin(E), M, atol=1e-12)

d = tempfile.mkdtemp()
ids = np.array([10, 20, 30, 40], np.int64)
rows = np.zeros(4, N.DT)
for k in ("acc", "acc_err", "period", "period_err", "tp", "ecc", "A", "B", "F", "G", "a0"):
    rows[k] = np.nan
# 10: circular face-on orbit, P 100 d, periastron at the epoch, well-known period
rows[0] = (N.KIND_ORBIT, np.nan, np.nan, 100.0, 0.001, 0.0, 0.0, 2.0, 0.0, 0.0, 2.0, 2.0)
# 20: acceleration 0.2 mas/yr^2
rows[1] = (N.KIND_ACCEL, 0.2, 0.01) + (np.nan,) * 9
# 30: an orbit whose period is too uncertain for a date years away
rows[2] = (N.KIND_ORBIT, np.nan, np.nan, 100.0, 5.0, 0.0, 0.0, 2.0, 0.0, 0.0, 2.0, 2.0)
# 40: poorly constrained orbit: sigma only
rows[3] = (N.KIND_ORBIT_POOR, np.nan, np.nan, 300.0, 1.0, 0.0, 0.1, 1.0, 0.0, 0.0, 1.0, 1.5)
p_ids, p_rows, p_meta = N.paths(d)
np.save(p_ids, ids); np.save(p_rows, rows); json.dump({}, open(p_meta, "w"))
assert N.installed(d)
N.use(d, 2017.5)
assert N.active()
# at the epoch + a quarter period (25 d): circular face-on orbit, E = pi/2: X = 0, Y = 1 -> d_ra = G = 2, d_dec = F = 0
jy = 2017.5 + 25.0 / 365.25
dra, ddec = N.offset([10, 20, 30, 40, 99], jy)
assert abs(dra[0] - 2.0) < 1e-9 and abs(ddec[0]) < 1e-9, (dra, ddec)
assert dra[1] == dra[3] == dra[4] == 0 and ddec[1] == ddec[3] == ddec[4] == 0    # acceleration, poor orbit, not NSS
assert abs(dra[2] - 2.0) < 1e-9                                   # 25 d after the epoch: its phase is still known
assert N.offset([30], 2027.5)[0][0] == 0                          # 10 years on: 2 pi x 3650 x 5 / 100^2 rad, unknown
# 10 years later: the acceleration's sigma 1/2 a tau^2, the uncertain orbit's full a0, the poor orbit's a0
s = N.sigma_mas([10, 20, 30, 40, 99], 2027.5)
assert abs(s[1] - 0.5 * 0.2 * 100) < 1e-6 and abs(s[2] - 2.0) < 1e-9 and abs(s[3] - 1.5) < 1e-9 and s[4] == 0, s
assert s[0] < 0.5                                                 # well-known orbit: phase sigma x a0, small
assert N.describe(10, jy).startswith("orbit applied (+2.0, ") and "not extrapolated" in N.describe(20, 2027.5)
assert "too uncertain" in N.describe(30, 2027.5) and "poorly constrained" in N.describe(40, 2027.5)
assert N.describe(99, 2027.5) == ""
# propagate_exact adds the orbit (a stand-in-free check of the offset's sign and units, with astropy if present)
try:
    import astropy  # noqa: F401
    import pandas as pd
    from pysyzygos import corridor
    corridor.set_catalog("Gaia DR4", 2017.5)
    df = pd.DataFrame(dict(source_id=[10, 99], ra=[10.0, 10.0], dec=[20.0, 20.0], parallax=[1.0, 1.0], pmra=[0.0, 0.0],
                           pmdec=[0.0, 0.0], phot_g_mean_mag=[14.0, 14.0]))
    from astropy.time import Time
    utc = (Time(2451545.0 + (jy - 2000.0) * 365.25, format="jd", scale="tt").utc.isot)
    out = corridor.propagate_exact(df, utc, pm_bias=False, rv=False)
    tag = [c for c in out.columns if c.startswith("ra_")][0]
    dra_mas = (out[tag][0] - out[tag][1]) * 3.6e6 * math.cos(math.radians(20.0))
    assert abs(dra_mas - 2.0) < 0.05, dra_mas
except ImportError:
    pass
N.use(None)
assert not N.active() and np.all(N.offset([10], jy)[0] == 0)
print("NSSORBITS TESTS PASSED")
