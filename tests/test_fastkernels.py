"""fastkernels.py: the optional Numba site test (near_site, site_mask) gives exactly the NumPy result of
shadowtrack.py for random events at several sites (near a pole, across the date line, per-event reach); modes off /
verify, and the fallback when Numba is missing. Without Numba only the fallback is tested. No SPICE: a stand-in
with the real call contracts (georec, pxform as the Earth's rotation, spkpos of the Sun)."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault("NUMBA_CACHE_DIR", os.path.join(os.environ.get("TMPDIR", "/tmp"), "numba_cache"))
import numpy as np
from pysyzygos import shadowtrack as ST, fastkernels as FK


class Spice:                                    # stand-in: spherical Earth turning about z, the Sun slowly moving
    def georec(self, lon, lat, alt, re, f):
        r = re + alt
        return [r * math.cos(lat) * math.cos(lon), r * math.cos(lat) * math.sin(lon), r * math.sin(lat)]

    def pxform(self, fr, to, et):
        a = ST.OMEGA * et
        return [[math.cos(a), -math.sin(a), 0.0], [math.sin(a), math.cos(a), 0.0], [0.0, 0.0, 1.0]]

    def spkpos(self, target, ets, frame, corr, obs):
        ets = np.atleast_1d(ets)
        a = 2 * math.pi * ets / 3.15576e7
        return np.stack([np.cos(a), np.sin(a) * 0.917, np.sin(a) * 0.397], 1) * 1.496e8, ets * 0 + 499.0


spice = Spice()
rng = np.random.default_rng(7)


def events(n, lat, lon, et0=1.0e6):
    """Random events whose shadow axis passes within a few hundred km of the site (many pass, many do not)."""
    ev = np.zeros(n, ST.DTYPE)
    ev["et"] = np.sort(rng.uniform(et0, et0 + 3 * 86400, n))
    s = rng.normal(size=(n, 3))
    s /= np.linalg.norm(s, axis=1, keepdims=True)
    ev["sx"], ev["sy"], ev["sz"] = s.T
    ex, ny = ST.plane(s)
    site = np.array(spice.georec(math.radians(lon), math.radians(lat), 0.3, 6378.137, 0))
    P = np.array([np.array(spice.pxform("", "", t)) @ site for t in ev["et"]])
    ev["x0"] = np.einsum("cx,cx->c", P, ex) + rng.normal(0, 300, n)
    ev["y0"] = np.einsum("cx,cx->c", P, ny) + rng.normal(0, 300, n)
    ev["vx"], ev["vy"] = rng.normal(0, 8, n), rng.normal(0, 8, n)
    ev["ax"], ev["ay"] = rng.normal(0, 1e-4, n), rng.normal(0, 1e-4, n)
    ev["half"] = rng.uniform(60, 3000, n)
    ev["r_km"] = rng.uniform(1, 60, n)
    ev["err"] = rng.uniform(0, 20, n)
    ev["number"] = rng.integers(1, 5000, n)
    return ev


def index_rows(n):
    b = np.zeros(n, ST.IDX_DTYPE)
    b["lat_lo"] = rng.uniform(-89, 80, n)
    b["lat_hi"] = np.minimum(b["lat_lo"] + rng.uniform(0, 40, n), 90)
    b["lon_w"] = rng.uniform(-180, 180, n)
    b["lon_width"] = np.where(rng.random(n) < 0.05, 360.0, rng.uniform(0, 200, n))
    b["sin_lo"] = rng.uniform(-0.2, 0.9, n)
    b["sin_hi"] = np.minimum(b["sin_lo"] + rng.uniform(0, 0.6, n), 1.0)
    b[rng.random(n) < 0.03] = np.nan                     # tracks with no usable sample
    return b


SITES = [(40.95, -72.93, 30), (46.98, 9.66, 900), (-33.9, 151.2, 50), (78.2, 15.6, 10), (-0.5, 179.9, 0),
         (12.0, -179.8, 0)]


def numpy_only():
    return FK._STATE.get("nb") is False


# --- fallback first: Numba "missing" -> exactly the NumPy functions
FK._STATE["nb"] = False
ev = events(300, *SITES[0][:2])
b = index_rows(300)
assert np.array_equal(FK.near_site(b, ev, 40.95, -72.93, 25.0, 15.0), ST.near_site(b, ev, 40.95, -72.93, 25.0, 15.0))
assert np.array_equal(FK.site_mask(spice, ev, 40.95, -72.93, 30, 25.0, 15.0, 0.0),
                      ST.site_mask(spice, ev, 40.95, -72.93, 30, 25.0, 15.0, 0.0))
assert FK.engine() == "NumPy"
FK._STATE.clear()

if FK.available():
    # --- Numba = NumPy, event for event
    tot = [0, 0]
    for lat, lon, ele in SITES:
        for reach, min_alt, sun in ((25.0, 15.0, 0.0), (300.0, 5.0, -6.0), ("per event", 10.0, 0.0)):
            ev = events(4000, lat, lon)
            b = index_rows(4000)
            r = rng.uniform(0, 2000, len(ev)) if reach == "per event" else reach
            want = ST.near_site(b, ev, lat, lon, r, min_alt)
            got = FK.near_site(b, ev, lat, lon, r, min_alt)
            assert np.array_equal(want, got), ("near_site", lat, lon, reach, int((want != got).sum()))
            want = ST.site_mask(spice, ev, lat, lon, ele, r, min_alt, sun)
            got = FK.site_mask(spice, ev, lat, lon, ele, r, min_alt, sun)
            assert np.array_equal(want, got), ("site_mask", lat, lon, reach, int((want != got).sum()))
            tot[0] += len(ev)
            tot[1] += int(want.sum())
    assert 0.05 * tot[0] < tot[1] < 0.95 * tot[0], tot                  # a real mix of kept and dropped events
    assert FK.engine() == "Numba"
    # --- verify: both run, NumPy's result, no difference counted
    os.environ["PYSYZYGOS_NUMBA"] = "verify"
    FK.MISMATCH.clear()
    ev = events(500, 46.98, 9.66)
    assert np.array_equal(FK.site_mask(spice, ev, 46.98, 9.66, 900, 50.0, 10.0, 0.0),
                          ST.site_mask(spice, ev, 46.98, 9.66, 900, 50.0, 10.0, 0.0))
    assert FK.MISMATCH == [("site_mask", 500, 0)] and FK.engine() == "Numba, checked against NumPy"
    # --- off: NumPy, the kernels not called
    os.environ["PYSYZYGOS_NUMBA"] = "off"
    k = FK._STATE["nb"]

    def boom(*a):
        raise AssertionError("kernel called in mode off")
    FK._STATE["nb"] = dict(near_site=boom, site_mask=boom)
    b = index_rows(len(ev))
    assert np.array_equal(FK.near_site(b, ev, 46.98, 9.66, 50.0, 10.0), ST.near_site(b, ev, 46.98, 9.66, 50.0, 10.0))
    assert np.array_equal(FK.site_mask(spice, ev, 46.98, 9.66, 900, 50.0, 10.0, 0.0),
                          ST.site_mask(spice, ev, 46.98, 9.66, 900, 50.0, 10.0, 0.0))
    FK._STATE["nb"] = k
    assert FK.engine() == "NumPy"
    del os.environ["PYSYZYGOS_NUMBA"]

    # --- the screens' candidate scan: the same DataFrame (pairs, order, refined times and misses)
    import pandas as pd
    from pysyzygos import corridor as CO
    n_c = 0
    for case in range(12):
        m = int(rng.integers(50, 3000))
        ets = 8.3e8 + 600.0 * np.arange(m)
        a0, d0 = rng.uniform(0, 360), rng.uniform(-60, 60)
        t = np.linspace(0, 1, m)
        ra = a0 + rng.uniform(-3, 3) * t + rng.uniform(-0.5, 0.5) * np.sin(6 * t)       # a slow loop on the sky
        de = d0 + rng.uniform(-2, 2) * t + rng.uniform(-0.3, 0.3) * np.cos(5 * t)
        U = CO._unit(ra, de)
        D = rng.uniform(5e7, 4e8) * (1 + 0.2 * np.sin(3 * t))
        k = int(rng.integers(0, 4000))
        j = rng.integers(0, m, k)
        stars = pd.DataFrame(dict(ra=ra[j] + rng.normal(0, 0.003, k), dec=de[j] + rng.normal(0, 0.003, k),
                                  pmra=rng.normal(0, 20, k), pmdec=rng.normal(0, 20, k),
                                  phot_g_mean_mag=rng.uniform(8, 16, k)))
        stars["source_id"] = np.arange(k)
        path = dict(ets=ets, u=U, delta_km=D, step_s=600.0)
        margin = float(rng.uniform(7000, 9000))
        for bc in (2.5e7, 2000.0):
            want = CO.find_candidates(stars, path, margin, block_cells=bc)
            got = FK.find_candidates(stars, path, margin, block_cells=bc)
            assert FK._same_frame(want, got), ("find_candidates", case, bc, len(want), len(got))
            n_c += len(want)
    assert n_c > 1000, n_c
    print(f"test_fastkernels: ok ({tot[0]} events, {tot[1]} kept, {n_c} candidates; Numba = NumPy)")
else:
    print("test_fastkernels: ok (Numba not installed: fallback only)")

# ---------- gaia_local.path_discs (vectorized) and near_path_mask's disc test (FK.in_discs: NumPy or Numba) against the
# old loop per path chunk (2026-12-12): the same discs and the same stars, with Numba and without
from pysyzygos import gaia_local as L
def old(S, U, w_deg, chunk_deg=0.05):
    ang = np.degrees(np.arccos(np.clip(np.sum(U[:-1] * U[1:], axis=1), -1, 1)))
    cum = np.concatenate(([0.0], np.cumsum(ang)))
    edges = np.unique(np.concatenate((np.searchsorted(cum, np.arange(0, cum[-1], chunk_deg)), [len(U) - 1])))
    C, cosr = [], []
    for i0, i1 in zip(edges[:-1], edges[1:]):
        c = U[i0:i1 + 1].mean(axis=0); c /= np.linalg.norm(c)
        r = np.degrees(np.arccos(np.clip(U[i0:i1 + 1] @ c, -1, 1))).max() + 1.2 * w_deg[i0:i1 + 1].max()
        C.append(c); cosr.append(math.cos(math.radians(r)))
    if not C:
        C, cosr = [U[0]], [math.cos(math.radians(1.2 * w_deg[0]))]
    C, cosr = np.array(C), np.array(cosr)
    keep = np.zeros(len(S), bool)
    for k in range(0, len(C), 64):
        keep |= ((S @ C[k:k + 64].T) >= cosr[None, k:k + 64]).any(axis=1)
    return keep, C, cosr


for _mode in ("auto", "off"):
    os.environ["PYSYZYGOS_NUMBA"] = _mode
    rng = np.random.default_rng(3)
    for trial in range(60):
        m = int(rng.integers(1, 2000))
        t = np.linspace(0, rng.uniform(0.001, 1.0), m)                # radians of path, with a wiggle
        ra0, de0 = rng.uniform(0, 2 * np.pi), rng.uniform(-1.3, 1.3)
        ra = ra0 + t * rng.uniform(-1, 1) + 0.01 * np.sin(t * rng.uniform(1, 50))
        de = np.clip(de0 + t * rng.uniform(-1, 1), -1.55, 1.55)
        U = np.c_[np.cos(de) * np.cos(ra), np.cos(de) * np.sin(ra), np.sin(de)]
        w = rng.uniform(0.001, 0.5, m)
        n = 3000
        sra = ra0 + rng.uniform(-1.2, 1.2, n); sde = np.clip(de0 + rng.uniform(-1.2, 1.2, n), -1.57, 1.57)
        S = np.c_[np.cos(sde) * np.cos(sra), np.cos(sde) * np.sin(sra), np.sin(sde)]
        k0, C0, c0 = old(S, U, w)
        C1, c1 = L.path_discs(U, w)
        assert C0.shape == C1.shape and np.allclose(C0, C1, atol=1e-12) and np.allclose(c0, c1, atol=1e-12), trial
        assert np.array_equal(k0, L.near_path_mask(S, U, w)), trial
os.environ.pop("PYSYZYGOS_NUMBA", None)
print("test_fastkernels: path discs and the disc test equal to the old loop (Numba " +
      ("used" if FK.available() else "not installed") + ")")
