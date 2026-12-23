"""Optional compiled versions (Numba) of the pick's whole-Earth site test (shadowtrack.near_site, site_mask) and of
the screens' candidate scan (corridor.find_candidates: pick and pre-screen builds).

The NumPy functions in shadowtrack.py stay the proven reference and the fallback; these do the same arithmetic as
loops (one event at a time, stop at the first sample that is close enough), so they need no large temporary arrays
and use all cores. SPICE stays in Python: the site's positions and the Sun's directions are computed on a time grid
first (as in shadowtrack.site_mask) and handed over as arrays.

Mode (env PYSYZYGOS_NUMBA, else config `numba`, default "auto"):
  off     the NumPy functions only
  auto    Numba if installed (pip install "pysyzygos[fast]"), else NumPy
  verify  both; the NumPy result is used, any difference is counted (MISMATCH) and reported as a run warning

Any failure of Numba (not installed, a compile error) falls back to NumPy, noted once in NOTES.
Compiled code is cached in <data folder>/.numba_cache (NUMBA_CACHE_DIR), so only the first run compiles (a few s).
"""
from pysyzygos.version import __version__  # noqa: F401
import math, os, sys
import numpy as np
from pysyzygos import shadowtrack as ST

MODES = ("off", "auto", "verify")
NOTES = []            # fallbacks (Numba missing or failed): text, once each
MISMATCH = []         # verify mode: (function, events compared, events different)
_STATE = {}           # 'nb': the compiled module part, or False once it failed / is missing


def mode():
    """off | auto | verify: env PYSYZYGOS_NUMBA, else config 'numba' (only if the config is loaded already).

    Returns: str, 'off', 'auto' or 'verify'
    """
    m = os.environ.get("PYSYZYGOS_NUMBA")
    if not m:
        cfg = sys.modules.get("pysyzygos.config")
        m = getattr(cfg, "numba", None) if cfg else None
    m = str(m or "auto").strip().lower()
    return m if m in MODES else "auto"


def _note(text):
    """Remember a fallback note once (NOTES: the pick's WARNINGS) and print it.

    text: str
    Returns: None
    """
    if text not in NOTES:
        NOTES.append(text)
        print(f"WARNING: {text}", file=sys.stderr, flush=True)


def _kernels():
    """The compiled kernels, or None (not installed, or failed before).

    Returns: dict {name: compiled function} or None
    """
    if "nb" in _STATE:
        return _STATE["nb"] or None
    try:
        if "NUMBA_CACHE_DIR" not in os.environ:
            from pysyzygos.home import HOME
            os.environ["NUMBA_CACHE_DIR"] = os.path.join(HOME, ".numba_cache")
        import numba  # noqa: F401
        _STATE["nb"] = _build()
    except ImportError:
        _STATE["nb"] = False
        if mode() != "off" and not os.environ.get("PYSYZYGOS_NUMBA_QUIET"):   # workers: the parent said it
            print(f"NumPy kernels ({missing_text()})", file=sys.stderr, flush=True)
    except Exception as e:                                  # a compile problem: never stop the run for it
        _STATE["nb"] = False
        _note(f"Numba kernels unavailable ({type(e).__name__}: {str(e)[:120]}): NumPy was used")
    return _STATE["nb"] or None


def missing_text():
    """Why Numba is not used, with the way to get it where there is one.

    Returns: str
    """
    import platform
    if sys.platform == "darwin" and platform.machine() == "x86_64":
        return "Numba has no current release for Intel Macs"
    return "Numba not installed; optional: System tab > Optional extras, or: pysyzygos extras add fast"


def available():
    """True if the Numba kernels compiled and can be used.

    Returns: bool
    """
    return _kernels() is not None


def engine():
    """Text for logs: which code the site test uses now.

    Returns: str
    """
    m = mode()
    if m == "off" or not available():
        return "NumPy"
    return "Numba, checked against NumPy" if m == "verify" else "Numba"


# ----------------------------------------------------------------------------------------- the kernels
def _build():
    """Import _nbkernels (Numba compiles there) and collect its functions.

    Returns: dict {name: function}
    """
    from pysyzygos import _nbkernels as K                   # imports numba (ImportError when it is missing)
    return dict(near_site=K.near_site, site_mask=K.site_mask, scan_minima=K.scan_minima, in_discs=K.in_discs)


# ----------------------------------------------------------------------------------------- dispatch
def _compare(name, ref, got):
    """Verify mode: compare a Numba result with NumPy's; a difference goes to MISMATCH (pick WARNINGS) and the log.

    name: str, the kernel
    ref: NumPy's result (array or DataFrame)
    got: Numba's result
    Returns: None
    """
    diff = int(np.count_nonzero(ref != got))
    MISMATCH.append((name, int(len(ref)), diff))
    if diff:
        print(f"WARNING: {name}: Numba and NumPy differ for {diff} of {len(ref)} events (NumPy's result used)",
              file=sys.stderr, flush=True)


def _fast(name, run):
    """run(kernels) or None when Numba is off, missing or fails.

    name: str, the kernel (for the notes)
    run: callable(kernels dict) -> result
    Returns: the result, or None
    """
    if mode() == "off":
        return None
    k = _kernels()
    if k is None:
        return None
    try:
        return run(k)
    except Exception as e:
        _STATE["nb"] = False
        _note(f"Numba {name} failed ({type(e).__name__}: {str(e)[:120]}): NumPy was used")
        return None


def _in_discs_np(S, C, cosr):
    """The NumPy disc test in blocks: any(S @ C.T >= cosr) per star.

    S: (n, 3) float, J2000 unit vectors toward the stars
    C: (m, 3) float, the discs' center unit vectors
    cosr: (m,) float, cosines of their radii
    Returns: (n,) bool
    """
    keep = np.zeros(len(S), bool)
    for k in range(0, len(C), 64):                                                   # (stars x discs) in blocks
        keep |= ((S @ C[k:k + 64].T) >= cosr[None, k:k + 64]).any(axis=1)
    return keep


def in_discs(S, C, cosr):
    """gaia_local.near_path_mask's star test: stars S (n,3) inside any disc (centre C, cos radius cosr), through the
    chosen engine (2026-12-12: the NumPy block test was ~25 % of a pre-screen build; Numba stops at the first disc).

    S: (n, 3) float, J2000 unit vectors toward the stars
    C: (m, 3) float, the discs' center unit vectors
    cosr: (m,) float, cosines of their radii
    Returns: (n,) bool
    """
    S, C, cosr = (np.ascontiguousarray(x, dtype=float) for x in (S, C, cosr))
    got = _fast("in_discs", lambda k: k["in_discs"](S, C, cosr)) if len(S) and len(C) else None
    if got is None or mode() == "verify":
        ref = _in_discs_np(S, C, cosr)
        if got is not None:
            _compare("in_discs", ref, got)
        return ref
    return got


def near_site(b, ev, lat, lon, reach_km, min_alt):
    """shadowtrack.near_site through the chosen engine (same arguments, same result).

    (as shadowtrack.near_site: b, ev, lat, lon, reach_km, min_alt)
    Returns: (c,) bool
    """
    def run(k):
        rho = np.broadcast_to(np.asarray(ev["r_km"].astype(float) + ev["err"].astype(float) + reach_km + ST.TOL_KM,
                                         float), (len(b),))
        return k["near_site"](b["lat_lo"], b["lat_hi"], b["lon_w"], b["lon_width"], b["sin_lo"], b["sin_hi"],
                              np.ascontiguousarray(rho), math.sin(math.radians(min_alt - ST.TOL_DEG)),
                              float(lat), float(lon), 33)
    got = _fast("near_site", run) if len(b) else None
    if got is None or mode() == "verify":
        ref = ST.near_site(b, ev, lat, lon, reach_km, min_alt)
        if got is not None:
            _compare("near_site", ref, got)
        return ref
    return got


def site_mask(spice, ev, lat, lon, ele_m, reach_km, min_alt, max_sun_alt):
    """shadowtrack.site_mask through the chosen engine (same arguments, same result).

    (as shadowtrack.site_mask: spice, ev, lat, lon, ele_m, reach_km, min_alt, max_sun_alt)
    Returns: (c,) bool
    """
    def run(k):
        from pysyzygos import screen as SC
        site = SC.Site(spice, lat, lon, ele_m)
        sin_alt = math.sin(math.radians(min_alt - ST.TOL_DEG))
        sin_sun = math.sin(math.radians(max_sun_alt + ST.TOL_DEG))
        t_lo = float((ev["et"] - ev["half"]).min()) - 120.0             # the grids exactly as shadowtrack.site_mask
        t_hi = float((ev["et"] + ev["half"]).max()) + 120.0
        grid = np.arange(t_lo - 180.0, t_hi + 240.0, 60.0)
        pos, up = site.at(grid)
        sgrid = np.arange(t_lo - 1200.0, t_hi + 1800.0, 600.0)
        sun = np.asarray(spice.spkpos("SUN", sgrid, "J2000", "LT+S", "EARTH")[0])
        sun /= np.linalg.norm(sun, axis=1, keepdims=True)
        sdir = ST.star_dirs(ev)
        ex, ny = ST.plane(sdir)
        rk = np.broadcast_to(np.asarray(reach_km, float), (len(ev),))
        thr = ev["r_km"].astype(float) + ev["err"].astype(float) + rk + ST.TOL_KM
        f = lambda key: np.ascontiguousarray(ev[key].astype(float))
        return k["site_mask"](np.ascontiguousarray(ev["et"]), f("half"), f("x0"), f("y0"), f("vx"), f("vy"),
                              f("ax"), f("ay"), np.ascontiguousarray(sdir), np.ascontiguousarray(ex),
                              np.ascontiguousarray(ny), np.ascontiguousarray(thr), np.linspace(-1, 1, ST.N_SAMPLES),
                              np.ascontiguousarray(pos), np.ascontiguousarray(up), float(grid[0]),
                              float(grid[1] - grid[0]), np.ascontiguousarray(sun), float(sgrid[0]),
                              float(sgrid[1] - sgrid[0]), sin_alt, sin_sun)
    got = _fast("site_mask", run) if len(ev) else None
    if got is None or mode() == "verify":
        ref = ST.site_mask(spice, ev, lat, lon, ele_m, reach_km, min_alt, max_sun_alt)
        if got is not None:
            _compare("site_mask", ref, got)
        return ref
    return got


def _same_frame(a, b):
    """Two DataFrames equal column by column (verify mode).

    a, b: pandas DataFrame
    Returns: bool
    """
    return len(a) == len(b) and all(np.array_equal(a[c].to_numpy(), b[c].to_numpy()) for c in a.columns)


def find_candidates(stars, path, margin_km, slack=1.05, block_cells=2.5e7):
    """corridor.find_candidates through the chosen engine (same arguments, same DataFrame). The Numba scan finds the
    same (star, sample) local minima star by star, put in the original's order (star blocks of block_cells/20,
    sample blocks of block_cells/stars), then the original _refine_candidates.

    (as corridor.find_candidates: stars, path, margin_km, slack, block_cells)
    Returns: pandas DataFrame (star, j, et_guess, d_km)
    """
    from pysyzygos import corridor as CO

    def run(k):
        ets, U, D, step = path["ets"], path["u"], path["delta_km"], path["step_s"]
        mid_year = 2000.0 + float(ets.mean()) / (365.25 * 86400.0)
        ra, dec = CO.propagate_linear(stars, mid_year - CO.GAIA_EPOCH_YEAR)
        S = CO._unit(ra, dec)
        ang_speed = np.linalg.norm(np.diff(U, axis=0), axis=1) / step
        vmax = float((ang_speed * 0.5 * (D[:-1] + D[1:])).max()) + 0.5
        margin_c = math.hypot(margin_km, vmax * step / 2.0)
        pairs = k["scan_minima"](np.ascontiguousarray(S, float), np.ascontiguousarray(U, float),
                                 np.ascontiguousarray(D ** 2, float), margin_c ** 2)
        if len(pairs):                                       # the original's order: star block, sample block, star, j
            per = max(1, int(block_cells // 20))
            sb = pairs[:, 0] // per
            n_blk = np.minimum(len(S) - sb * per, per)
            blk = pairs[:, 1] // np.maximum(20, (block_cells // np.maximum(n_blk, 1)).astype(np.int64))
            pairs = pairs[np.lexsort((pairs[:, 1], pairs[:, 0], blk, sb))]
        return CO._refine_candidates(S, U, D, ets, step, pairs.reshape(-1, 2), margin_km * slack)
    got = _fast("find_candidates", run) if len(stars) else None
    if got is None or mode() == "verify":
        ref = CO.find_candidates(stars, path, margin_km, slack, block_cells)
        if got is not None:
            same = _same_frame(ref, got)
            MISMATCH.append(("find_candidates", int(len(ref)), 0 if same else max(1, abs(len(ref) - len(got)))))
            if not same:
                print(f"WARNING: find_candidates: Numba and NumPy differ ({len(got)} vs {len(ref)} candidates; "
                      "NumPy's result used)", file=sys.stderr, flush=True)
        return ref
    return got
