"""nssorbits.py - the motion of non-single stars beyond their proper motion (Gaia DR4 catalogs, 2026-12-11).

For stars whose DR4 astrometry comes from a non-single-star solution (astrometry_origin nss_*, the catalog's FLAG_NSS),
gaia_source gives the barycentric position and proper motion at 2017.5; the rest of the motion is in ESA's tables:
  * nss_two_body_orbit, astrometric orbits (Campbell elements: semi_major_axis of the photocenter, inclination,
    arg_periastron, pos_ascending_node, eccentricity, period, t_periastron relative to the reference epoch): APPLIED,
    the photocenter's offset at the event (Thiele-Innes, # Math: NS.1, NS.2), when the period is known well enough for
    the date (phase uncertainty <= PHASE_MAX); else not applied and the orbit's size goes into the star's uncertainty.
  * nss_acceleration_astro (acceleration and jerk): NOT applied. Checked on 24,000 DR3 acceleration stars against
    DR4 (2026-12-11, VERIFICATION.md 10): extrapolating DR3's acceleration 1.5 years beyond its data made the velocity
    worse for most of them (better in 4-52 % depending on the solution type; the jerk term much worse): most turned
    out to be orbits of a few years. Instead the star's uncertainty grows: 1/2 |a| tau^2 (tau from the epoch; NS.3).

Files in the catalog folder (built by `pysyzygos catalog nss --dir D`, also as the last step of a DR4 build):
  nss_ids.npy (int64 source_id, sorted), nss.npy (DT, same order), nss.json (build_id, counts, when).
"""
from pysyzygos.version import __version__
import json, math, os, time
import numpy as np

from pysyzygos.constants import NSS_PHASE_MAX as PHASE_MAX   # (constants.py)
ORBIT_TYPES = ("Orbital", "OrbitalAlternative", "OrbitalAlternativeValidated", "OrbitalTargetedSearch",
               "OrbitalTargetedSearchValidated", "AstroSpectroSB1", "AstroSpectroSB2")   # + 'OrbitalPoorlyConstrained': sigma only
KIND_ACCEL, KIND_ORBIT, KIND_ORBIT_POOR = 1, 2, 3
DT = np.dtype([("kind", "u1"), ("acc", "<f4"), ("acc_err", "<f4"), ("period", "<f8"), ("period_err", "<f4"),
               ("tp", "<f8"), ("ecc", "<f4"), ("A", "<f4"), ("B", "<f4"), ("F", "<f4"), ("G", "<f4"), ("a0", "<f4")])
ACC_COLUMNS = ["source_id", "acceleration_ra", "acceleration_dec", "acceleration_ra_error", "acceleration_dec_error"]
ORB_COLUMNS = ["source_id", "solution_type", "period", "period_error", "t_periastron", "eccentricity",
               "semi_major_axis", "inclination", "arg_periastron", "pos_ascending_node"]
_CUR = {"dir": None, "ids": None, "rows": None, "epoch": 2017.5}


# Math: NS.1 (slide NS): Thiele-Innes elements of the photocenter orbit from the Campbell elements.
def thiele_innes(a0, inc_deg, omega_deg, node_deg):
    """(A, B, F, G) in mas from a0 (mas), inclination, argument of periastron and position angle of the node (deg).

    a0: float or ndarray, mas, the photocenter orbit's semi-major axis
    inc_deg, omega_deg, node_deg: float or ndarray, deg
    Returns: (A, B, F, G): floats or ndarrays, mas
    """
    i, w, O = (np.radians(np.asarray(x, float)) for x in (inc_deg, omega_deg, node_deg))
    a0 = np.asarray(a0, float)
    A = a0 * (np.cos(w) * np.cos(O) - np.sin(w) * np.sin(O) * np.cos(i))
    B = a0 * (np.cos(w) * np.sin(O) + np.sin(w) * np.cos(O) * np.cos(i))
    F = -a0 * (np.sin(w) * np.cos(O) + np.cos(w) * np.sin(O) * np.cos(i))
    G = -a0 * (np.sin(w) * np.sin(O) - np.cos(w) * np.cos(O) * np.cos(i))
    return A, B, F, G


def kepler(M, e, n=12):
    """Eccentric anomaly E for mean anomaly M (rad) and eccentricity e (Newton, vectorized).

    M: float or ndarray, rad, mean anomaly
    e: float or ndarray, eccentricity
    n: int, Newton iterations
    Returns: float or ndarray, rad
    """
    M, e = np.asarray(M, float), np.asarray(e, float)
    E = M + e * np.sin(M)
    for _ in range(n):
        E = E - (E - e * np.sin(E) - M) / (1.0 - e * np.cos(E))
    return E


# Math: NS.2 (slide NS): the photocenter's offset at time t (days from the reference epoch).
def orbit_offset(r, t_days):
    """(d_ra_cosdec, d_dec, phase_sigma) in mas, rad for rows r (DT) at t_days from the catalog epoch.

    r: structured array of DT rows (period, tp, ecc, A, B, F, G, period_err, ...)
    t_days: float or ndarray, days since the catalog epoch
    Returns: (d_ra_cosdec mas, d_dec mas, phase_sigma rad): ndarrays
    """
    P = np.asarray(r["period"], float)
    M = 2.0 * np.pi * (t_days - np.asarray(r["tp"], float)) / P
    e = np.asarray(r["ecc"], float)
    e = np.where(np.isfinite(e), e, 0.0)
    E = kepler(np.mod(M, 2 * np.pi), e)
    X, Y = np.cos(E) - e, np.sqrt(1.0 - e * e) * np.sin(E)
    dra = np.asarray(r["B"], float) * X + np.asarray(r["G"], float) * Y
    ddec = np.asarray(r["A"], float) * X + np.asarray(r["F"], float) * Y
    sig = 2.0 * np.pi * np.abs(t_days - np.asarray(r["tp"], float)) * np.nan_to_num(np.asarray(r["period_err"], float)) / P ** 2
    return dra, ddec, sig


def paths(d):
    """The NSS files of catalog folder d: (ids, rows, meta).

    d: str, the catalog folder
    Returns: (nss_ids.npy, nss.npy, nss.json) paths, str
    """
    return os.path.join(d, "nss_ids.npy"), os.path.join(d, "nss.npy"), os.path.join(d, "nss.json")


def installed(d):
    """True if catalog folder d has all three NSS files.

    d: str, the catalog folder
    Returns: bool
    """
    ids, rows, meta = paths(d)
    return all(os.path.isfile(p) for p in (ids, rows, meta))


def use(d, epoch=2017.5):
    """Make catalog folder d's NSS data current for this process (StarCatalog calls it); none there: off.

    d: str or None, the catalog folder
    epoch: float, Julian year of the catalog's positions
    Returns: None (sets _CUR)
    """
    if d == _CUR["dir"]:
        return
    _CUR.update(dir=d, ids=None, rows=None, epoch=float(epoch))
    if d and installed(d):
        ids, rows, _ = paths(d)
        _CUR["ids"] = np.load(ids)                                    # in memory (searchsorted on a memmap reads all)
        _CUR["rows"] = np.load(rows, mmap_mode="r")


def active():
    """True while a catalog's NSS data are in use (use()).

    Returns: bool
    """
    return _CUR["ids"] is not None and len(_CUR["ids"]) > 0


def _rows(source_ids):
    """(mask, rows) of the source ids found in the current NSS data.

    source_ids: (n,) int, Gaia DR4 source ids
    Returns: (mask (n,) bool, rows: DT records of the found ones)
    """
    sid = np.asarray(source_ids, np.int64)
    ids = _CUR["ids"]
    at = np.clip(np.searchsorted(ids, sid), 0, len(ids) - 1)
    hit = ids[at] == sid
    rows = np.zeros(len(sid), DT)
    if hit.any():
        rows[hit] = np.array(_CUR["rows"][at[hit]])
    return hit, rows


def offset(source_ids, jyear):
    """(d_ra_cosdec, d_dec) in mas to add to the propagated positions (0 where nothing applies).

    source_ids: (n,) int, Gaia DR4 source ids
    jyear: float, Julian year of the event
    Returns: (d_ra_cosdec, d_dec): two (n,) float arrays, mas
    """
    n = len(source_ids)
    if not active() or not n:
        return np.zeros(n), np.zeros(n)
    hit, r = _rows(source_ids)
    dra, ddec = np.zeros(n), np.zeros(n)
    orb = hit & (r["kind"] == KIND_ORBIT)
    if orb.any():
        t = (float(jyear) - _CUR["epoch"]) * 365.25
        a, b, s = orbit_offset(r[orb], t)
        ok = s <= PHASE_MAX
        dra[np.nonzero(orb)[0][ok]], ddec[np.nonzero(orb)[0][ok]] = a[ok], b[ok]
    return dra, ddec


# Math: NS.3 (slide NS): the uncertainty left: orbits by their phase, accelerations by their curvature.
def sigma_mas(source_ids, jyear):
    """The star's extra position uncertainty (mas, 1 sigma) from its non-single-star motion; 0 where none.

    source_ids: (n,) int, Gaia DR4 source ids
    jyear: float, Julian year of the event
    Returns: (n,) float, mas
    """
    n = len(source_ids)
    if not active() or not n:
        return np.zeros(n)
    hit, r = _rows(source_ids)
    out = np.zeros(n)
    tau = float(jyear) - _CUR["epoch"]
    acc = hit & (r["kind"] == KIND_ACCEL)
    out[acc] = 0.5 * np.asarray(r["acc"][acc], float) * tau * tau
    orb = hit & (r["kind"] == KIND_ORBIT)
    if orb.any():
        _, _, s = orbit_offset(r[orb], tau * 365.25)
        a0 = np.asarray(r["a0"][orb], float)
        out[orb] = np.where(s <= PHASE_MAX, a0 * s, a0)
    poor = hit & (r["kind"] == KIND_ORBIT_POOR)
    out[poor] = np.asarray(r["a0"][poor], float)
    return out


def describe(source_id, jyear):
    """'' or a short text for the record: 'orbit applied (+0.8, -1.1 mas; a0 1.5 mas, P 645 d)' / 'acceleration
    0.15 mas/yr2: +-6.8 mas (not extrapolated)' / 'orbit, period too uncertain: +-1.5 mas'.

    source_id: int, Gaia DR4 source id
    jyear: float, Julian year of the event
    Returns: str
    """
    if not active():
        return ""
    hit, r = _rows([source_id])
    if not hit[0]:
        return ""
    r = r[0]
    tau = float(jyear) - _CUR["epoch"]
    if r["kind"] == KIND_ACCEL:
        return f"acceleration {float(r['acc']):.2f} mas/yr2: +-{0.5 * float(r['acc']) * tau * tau:.1f} mas (not extrapolated)"
    if r["kind"] == KIND_ORBIT_POOR:
        return f"orbit poorly constrained (a0 {float(r['a0']):.1f} mas, P {float(r['period']):.0f} d): +-{float(r['a0']):.1f} mas"
    a, b, s = orbit_offset(r[None], tau * 365.25)
    if s[0] <= PHASE_MAX:
        return (f"orbit applied ({a[0]:+.1f}, {b[0]:+.1f} mas; a0 {float(r['a0']):.1f} mas, "
                f"P {float(r['period']):.0f} d)")
    return f"orbit, period too uncertain for the date (a0 {float(r['a0']):.1f} mas): +-{float(r['a0']):.1f} mas"


def build_dr4(d, log=print, get=None, fetch_list=None, threads=4):
    """Fetch the NSS parameters of the catalog's FLAG_NSS stars from ESA's DR4 files (only the needed columns, file
    by file) and write nss_ids.npy, nss.npy, nss.json in the catalog folder. Returns (accelerations, orbits).

    d: str, the DR4 catalog folder (core.npy with FLAG_NSS)
    log: callable(str), progress lines
    get: callable or None, ranged HTTP reader for starcat_dr4.read_columns (None: its default; tests: a stand-in)
    fetch_list: callable(url) -> str or None, ESA's file list text (None: downloaded)
    threads: int, parallel file reads
    Returns: (accelerations int, orbits int); raises RuntimeError without pyarrow
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from pysyzygos import starcat, starcat_dr4 as D4, urls as U
    try:
        import pyarrow  # noqa: F401  (ESA's DR4 files are Parquet)
    except ImportError:
        raise RuntimeError("reading Gaia DR4's files needs the package pyarrow: 'uv sync --extra dr4' in a git "
                           "clone, 'uv tool install --with pyarrow pysyzygos' or 'pip install \"pysyzygos[dr4]\"' "
                           "for a release install; then run this again") from None
    core = np.load(os.path.join(d, "core.npy"), mmap_mode="r")
    want = []
    for i in range(0, len(core), 8_000_000):                      # blocks: never the whole column at once
        blk = np.array(core[i:i + 8_000_000][["source_id", "flags"]])
        want.append(blk["source_id"][(blk["flags"] & starcat.FLAG_NSS) > 0].astype(np.int64))
    del core
    ids = np.sort(np.concatenate(want)) if want else np.zeros(0, np.int64)
    log(f"   non-single-star solutions in the catalog: {len(ids):,}; fetching their orbits and accelerations")
    parts = {KIND_ACCEL: [], KIND_ORBIT: []}

    def match(df):
        sid = df.source_id.to_numpy(np.int64)
        at = np.clip(np.searchsorted(ids, sid), 0, max(len(ids) - 1, 0))
        return df[ids[at] == sid] if len(ids) else df.iloc[0:0]

    def acc_rows(df):
        r = np.zeros(len(df), DT)
        r["kind"] = KIND_ACCEL
        f = lambda k: df[k].to_numpy(float)
        r["acc"] = np.hypot(np.nan_to_num(f("acceleration_ra")), np.nan_to_num(f("acceleration_dec")))
        r["acc_err"] = np.hypot(np.nan_to_num(f("acceleration_ra_error")), np.nan_to_num(f("acceleration_dec_error")))
        for k in ("period", "period_err", "tp", "ecc", "A", "B", "F", "G", "a0"):
            r[k] = np.nan
        return df.source_id.to_numpy(np.int64), r

    def orb_rows(df):
        f = lambda k: df[k].to_numpy(float)
        ok = np.isfinite(f("semi_major_axis")) & np.isfinite(f("inclination")) & np.isfinite(f("pos_ascending_node")) \
            & np.isfinite(f("period")) & (f("period") > 0)       # astrometric orbits only (not SB1/eclipsing alone)
        df = df[ok]
        r = np.zeros(len(df), DT)
        good = df.solution_type.isin(ORBIT_TYPES).to_numpy()
        r["kind"] = np.where(good, KIND_ORBIT, KIND_ORBIT_POOR)
        r["acc"] = r["acc_err"] = np.nan
        r["period"], r["period_err"], r["tp"] = f("period"), f("period_error"), np.nan_to_num(f("t_periastron"))
        r["ecc"] = np.nan_to_num(f("eccentricity"))
        r["A"], r["B"], r["F"], r["G"] = thiele_innes(f("semi_major_axis"), f("inclination"),
                                                      np.nan_to_num(f("arg_periastron")), f("pos_ascending_node"))
        r["a0"] = f("semi_major_axis")
        return df.source_id.to_numpy(np.int64), r

    for tab, cols, kind, conv in (("NssAccelerationAstro", ACC_COLUMNS, KIND_ACCEL, acc_rows),
                                  ("NssTwoBodyOrbit", ORB_COLUMNS, KIND_ORBIT, orb_rows)):
        base = U.URL_GAIA_DR4_NSS + tab + "/"
        files = D4.list_files_at(base, fetch_list(base + "_data_file_sizes.txt") if fetch_list else None)
        log(f"   {tab}: {len(files)} files from ESA ({sum(z for _, z in files) / 1e9:.2f} GB; only the needed columns "
            f"are fetched)")
        t_tab, t_last = time.time(), 0.0

        def one(job):
            n_, z_ = job
            return conv(match(D4.read_columns(base + n_, z_, cols, get=get).to_pandas()))
        done, nfound = 0, 0
        with ThreadPoolExecutor(threads) as ex:
            for fut in as_completed([ex.submit(one, f) for f in files]):   # progress as files finish (any order)
                got = fut.result()
                done += 1
                parts[kind].append(got)
                nfound += len(got[0])
                if time.time() - t_last >= 3 or done == len(files):      # every 3 s: visibly alive on slow links
                    t_last = time.time()
                    el = t_last - t_tab
                    eta = el / done * (len(files) - done)
                    log(f"\r   {tab}: files {done}/{len(files)}, {nfound:,} stars found, "
                        f"{D4.STATS['bytes'] / 1e6:,.0f} MB fetched, {el / 60:.1f} min"
                        + (f", ~{eta / 60:.0f} min to go" if done < len(files) else ""), end="")
        log("")
    cat = lambda k, i: np.concatenate([p[i] for p in parts[k]]) if parts[k] else (np.zeros(0, np.int64) if i == 0 else np.zeros(0, DT))
    sid = np.concatenate([cat(KIND_ORBIT, 0), cat(KIND_ACCEL, 0)])
    rows = np.concatenate([cat(KIND_ORBIT, 1), cat(KIND_ACCEL, 1)])
    sid, first = np.unique(sid, return_index=True)               # an orbit wins over an acceleration (listed first)
    rows = rows[first]
    p_ids, p_rows, p_meta = paths(d)
    for p, a in ((p_ids, sid), (p_rows, rows)):
        np.save(p + ".tmp.npy", a)
        os.replace(p + ".tmp.npy", p)
    man = starcat._manifest(d)
    meta = dict(build_id=man.get("build_id"), release=man.get("release"), epoch=man.get("ref_epoch", 2017.5),
                accelerations=int((rows["kind"] == KIND_ACCEL).sum()), orbits=int((rows["kind"] == KIND_ORBIT).sum()),
                orbits_poor=int((rows["kind"] == KIND_ORBIT_POOR).sum()), wanted=int(len(ids)),
                when=time.strftime("%Y-%m-%d %H:%M:%S"), version=__version__)
    with open(p_meta + ".tmp", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    os.replace(p_meta + ".tmp", p_meta)
    _CUR["dir"] = None                                            # reload on the next use()
    return meta["accelerations"], meta["orbits"] + meta["orbits_poor"]
