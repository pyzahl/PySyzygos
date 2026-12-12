"""starcat.py - the local star catalog, format 2 (since 1.3.0): all Gaia stars to a G limit in one catalog, sorted by
sky cell and magnitude, with the optional data in separate files of the same row order.

Why a new format: the first format (gaia_local.py) kept 40 bytes per star in 3386 files (one per ESA source file),
the high-RUWE and 2-parameter stars in a separate supplement, and the pick needed a copy of all stars sorted by cell
(bright_G16.0.v2.npy: as large as the catalog). Here one sort order serves every lookup (searches, picks, pre-screens,
previews), positions take 8 instead of 16 bytes, and what is not needed for finding events (Gaia's errors and flags,
colours) is optional:

    core      31 B/star   source_id, position, parallax, proper motion, G, flags (kind, duplicated, non-single star)
    quality   20 B/star   RUWE, errors and correlations (the star's error ellipse), NSS, multi-peak: what the online
                          check fetched per event, so a search without network has it too
    extras    10 B/star   BP and RP magnitudes (colour), radial velocity, Teff: for a star-size model later

G <= 16: 78 M stars (70 M with 5/6-parameter astrometry and RUWE < 1.4, 8 M high-RUWE or 2-parameter, flagged):
core 2.4 GB, + quality 1.6 GB, + extras 0.8 GB.

    pysyzygos catalog build --dir gaia_dr3_g16 --gmax 16     # from ESA's files (753 GB streamed, ~2 h; resumable)
    pysyzygos catalog fetch --dir gaia_dr3_g16              # ready-made G <= 16 from Zenodo (core + --groups)
    pysyzygos catalog add quality | remove extras           # optional parts, any time (System tab: checkboxes)
    pysyzygos catalog off extras | on extras                # switch a part off (files kept) / on again
    pysyzygos catalog xref                                  # build the cross-reference part (UCAC4, TYC, HIP)
    pysyzygos catalog status | xmatch | pack
    pysyzygos catalog publish --dir gaia_dr4_g16 --synced ~/BNLBox/ZENODO-MIRROR-GAIA   # to the mirror (synced folder)

Layout of a catalog folder:
    catalog.json     format 2, release, gmax, cell size, stars, build id, groups present, cuts (written last: done)
    offsets.npy      int64, n_cells + 1: the rows of each 0.25 deg cell (cell = dec band * 1440 + ra band)
    core.npy         CORE rows, sorted by cell, then G
    hpm.npy          int64 rows of the stars with proper motion > HIGH_PM_MAS (they can leave a search strip's pad)
    quality.npy, extras.npy    optional, the same rows; each with <group>.json (build id, stars) so a later download
                               cannot be joined to another build
Network only for building and downloads; reading needs numpy (and pandas for DataFrames).
"""
from pysyzygos.version import __version__
from pysyzygos import urls as U
import argparse, functools, json, math, os, secrets, shutil, subprocess, sys, tempfile, time
import numpy as np

FORMAT = 2
RELEASE = "Gaia DR3"
RELEASES = {"dr3": ("Gaia DR3", 2016.0), "dr4": ("Gaia DR4", 2017.5)}     # build --release: (name, reference epoch)
DR4_NOTE = ("EXPERIMENTAL: Gaia DR4 catalog (J2017.5, new source ids). Searches work with it; star names come via "
            "ESA's dr3_neighbourhood and a DR3 catalog's names (--xref); left out (DR3 only): the 2-parameter proper "
            "motions from UCAC, the Gaia archive check and OWC/Occult star-id matches")


def release_of(man):
    """The Gaia release of a catalog (catalog.json 'release'; catalogs before 2026-12-02 are DR3)."""
    return str((man or {}).get("release") or RELEASE)


def epoch_of(man):
    """The reference epoch (Julian year, TCB) of a catalog (catalog.json 'ref_epoch'; DR3: 2016.0)."""
    return float((man or {}).get("ref_epoch") or 2016.0)


def is_dr3(d):
    """Is folder d a Gaia DR3 catalog (or not a format-2 one: the old format is DR3)?"""
    try:
        return release_of(_manifest(d)) == RELEASE
    except (OSError, ValueError):
        return True
CELL = 0.25                                                    # deg
N_RA, N_DEC = int(round(360 / CELL)), int(round(180 / CELL))
N_CELLS = N_RA * N_DEC
SCALE = CELL / 2.0 ** 32                                       # deg per position step (0.0002 mas)
G_MMAG_NONE = 0xFFFF
CORR_NONE = -128
HIGH_PM_MAS = 1500.0                                           # as gaia_local (the corridor pm pad)
RUWE_MAX = 1.4
F2_MAX = 65000.0                                               # largest value stored in the float16 parts
KIND_MAIN, KIND_RUWE, KIND_2P, KIND_2P_UCAC5, KIND_2P_UCAC4, KIND_2P_EPOCH = 0, 1, 2, 3, 4, 5    # as gaia_local
KINDS_2P_PM = (KIND_2P_UCAC5, KIND_2P_UCAC4, KIND_2P_EPOCH)       # 2-parameter stars with a proper motion (not Gaia's)
FLAG_KIND, FLAG_DUP, FLAG_NSS = 0x07, 0x08, 0x10

CORE = np.dtype([("source_id", "<i8"), ("dra", "<u4"), ("ddec", "<u4"), ("parallax", "<f4"), ("pmra", "<f4"),
                 ("pmdec", "<f4"), ("g", "<u2"), ("flags", "u1")])
CORR_COLS = ("ra_dec_corr", "ra_pmra_corr", "ra_pmdec_corr", "dec_pmra_corr", "dec_pmdec_corr", "pmra_pmdec_corr")
ERR_COLS = ("ra_error", "dec_error", "parallax_error", "pmra_error", "pmdec_error")
QUALITY = np.dtype([("ruwe", "<f2")] + [(c, "<f2") for c in ERR_COLS] + [(c, "i1") for c in CORR_COLS]
                   + [("nss", "u1"), ("multi_peak", "u1")])
EXTRAS = np.dtype([("bp", "<u2"), ("rp", "<u2"), ("rv", "<f2"), ("rv_error", "<f2"), ("teff", "<f2")])
XREF = np.dtype([("ucac4", "<u4"), ("tyc", "<u4"), ("hip", "<u4")])   # 0 = none; see ucac4_name, tyc_name
XREF_CHECKPOINT = "xref.partial.npz"                              # build_xref: zone and TYC/HIP results so far
XREF_BLOCK = 16_000_000                                           # rows per block (low memory)
GROUPS = {"quality": QUALITY, "extras": EXTRAS, "xref": XREF}
GROUP_TEXT = {"core": "positions, motions, G, flags (needed)",
              "quality": "RUWE, Gaia's errors and flags (error ellipse, double-star hints without network)",
              "extras": "BP/RP colour, radial velocity, Teff (for a star-size model later)",
              "xref": "UCAC4, Tycho-2 and Hipparcos numbers (star names as Occult and OWC show them)"}
PART = np.dtype(CORE.descr + QUALITY.descr + EXTRAS.descr + [("cell", "<u4")])
CSV_COLS = ["source_id", "ra", "dec", "parallax", "pmra", "pmdec", "phot_g_mean_mag", "ruwe", *ERR_COLS, *CORR_COLS,
            "non_single_star", "ipd_frac_multi_peak", "duplicated_source", "phot_bp_mean_mag", "phot_rp_mean_mag",
            "radial_velocity", "radial_velocity_error", "teff_gspphot"]
# common output layout of near_path (as gaia_local.COMMON_DTYPE: the pick screen's star rows)
ROWS = np.dtype([("source_id", "<i8"), ("ra", "<f8"), ("dec", "<f8"), ("parallax", "<f4"), ("pmra", "<f4"),
                 ("pmdec", "<f4"), ("phot_g_mean_mag", "<f4"), ("ruwe", "<f4"), ("kind", "u1")])
ZENODO_STEM = {16.0: "gaia_dr3_g16_v2", 18.7: "gaia_dr3_g18_7_v2"}    # archives <stem>_<group>.tar.xz on the record
# the catalog's DATA version: <format>.<update>; 2.0 = format 2 as published with 1.3.0, 2.1 = with the epoch proper
# motions of the 2-parameter stars (1.3.2). Mirror folders are named after it (catalog_v2.1/). Published: LATEST.
DATA_LATEST = {16.0: "2.1", 18.7: "2.1"}
DATA_TEXT = {"1": "the old format (before 1.3.0)", "2.0": "format 2 as published with 1.3.0",
             "2.1": "with the epoch proper motions of the 2-parameter stars (1.3.2)"}
# the published archives (build d242c96ed70f63b3, 2026-10-16): size and SHA-256, so a mirror's copy is checked without
# Zenodo; a newer build on Zenodo (another checksum there) is taken from Zenodo's .sha256 instead
ARCHIVE_SHA256 = {
    "gaia_dr3_g16_v2_core.tar.xz": (2035404320, "f1fe5accc8fdddb2bbeda689551f6b8e79cce2ac2a71d51c40a84ee4c1e75e5f"),  # 1.3.2
    "gaia_dr3_g16_v2_quality.tar.xz": (None, "46d11d3a7f6fc717b27e71fe3ed4378dba907656b69e9d1cc2f44024273bc278"),
    "gaia_dr3_g16_v2_extras.tar.xz": (None, "1262480f747c207fc868727e6f110da63f62d64f3f57a96dc91ad87a9f38ba10"),
    "gaia_dr3_g16_v2_xref.tar.xz": (124126432, "e9cda32869ae96753ab95e966d2a19b2488d7ca19363cf580ab22395436ff16d"),
    # G 18.7 (build of 2026-11-04/05, 476.4 M stars; pm of the 2-parameter stars from the UCAC5/UCAC4 zone files)
    "gaia_dr3_g18_7_v2_core.tar.xz": (12144185628, "27f3715d62948aa7d021a3a4a711f85a195006fd0328476f5b59c538ac2a8db9"),
    "gaia_dr3_g18_7_v2_quality.tar.xz": (6820661104, "82f5eab021b0dd3a4b40e13952ec4ab1e6cdf7c3948a7169635ffe33aae7c21d"),
    "gaia_dr3_g18_7_v2_extras.tar.xz": (2241741620, "f5ea968efef6a5a1eaaeaca9c3b692923003bc31a3726c653c02953c34bdc668"),
    "gaia_dr3_g18_7_v2_xref.tar.xz": (212749760, "5a1cea492d2ce02b71af192dd49058482588137a074923a04dfb9328cae8ae06"),
}


# ----------------------------------------------------------------------------------------------- encoding
def cell_of(ra_deg, dec_deg):
    di = np.clip(np.floor((np.asarray(dec_deg, float) + 90.0) / CELL), 0, N_DEC - 1).astype(np.int64)
    ri = (np.floor((np.asarray(ra_deg, float) % 360.0) / CELL).astype(np.int64)) % N_RA
    return di * N_RA + ri


def encode(ra_deg, dec_deg):
    """(cell, dra, ddec): the cell and the position inside it in steps of SCALE."""
    ra, dec = np.asarray(ra_deg, float) % 360.0, np.asarray(dec_deg, float)
    cell = cell_of(ra, dec)
    q = lambda x: np.clip(np.floor(x / SCALE + 0.5), 0, 2 ** 32 - 1).astype(np.uint32)
    return cell, q(ra - (cell % N_RA) * CELL), q(dec + 90.0 - (cell // N_RA) * CELL)


def decode(cell, dra, ddec):
    cell = np.asarray(cell, np.int64)
    return ((cell % N_RA) * CELL + np.asarray(dra, float) * SCALE,
            (cell // N_RA) * CELL - 90.0 + np.asarray(ddec, float) * SCALE)


def _mmag(m):
    m = np.asarray(m, float)
    return np.where(np.isfinite(m), np.clip(np.round(m * 1000.0), 0, G_MMAG_NONE - 1), G_MMAG_NONE).astype(np.uint16)


def _mag(u):
    u = np.asarray(u)
    return np.where(u == G_MMAG_NONE, np.nan, u / 1000.0)


def _corr(c):
    c = np.asarray(c, float)
    return np.where(np.isfinite(c), np.clip(np.round(c * 127.0), -127, 127), CORR_NONE).astype(np.int8)


def _uncorr(i):
    i = np.asarray(i)
    return np.where(i == CORR_NONE, np.nan, i / 127.0)


def kind_of(flags):
    return np.asarray(flags) & FLAG_KIND


# ----------------------------------------------------------------------------------------------- build
def part_rows(df, gmax):
    """PART rows of a Gaia source table (DataFrame with CSV_COLS): every star with G <= gmax and a position; kind
    main (5/6-parameter, RUWE < RUWE_MAX), RUWE (5/6-parameter, RUWE >= RUWE_MAX) or 2-parameter (no parallax/pm:
    stored 0, a cross-match may add a proper motion later)."""
    df = df[(df.phot_g_mean_mag <= gmax) & df.ra.notna() & df.dec.notna()]
    out = np.zeros(len(df), PART)
    col = lambda c: df[c].to_numpy(dtype=float, na_value=np.nan)
    cell, out["dra"], out["ddec"] = encode(col("ra"), col("dec"))
    out["cell"] = cell
    out["source_id"] = df.source_id.to_numpy(np.int64)
    two_p = np.isnan(col("pmra")) | np.isnan(col("parallax"))
    for c in ("parallax", "pmra", "pmdec"):
        out[c] = np.nan_to_num(col(c))
    out["g"] = _mmag(col("phot_g_mean_mag"))
    ruwe = col("ruwe")
    kind = np.where(two_p, KIND_2P, np.where(ruwe < RUWE_MAX, KIND_MAIN, KIND_RUWE))
    dup = df.duplicated_source.astype(str).str.strip().str.lower().isin(("true", "1", "t")).to_numpy()
    nss = np.nan_to_num(col("non_single_star")).astype(np.int64)
    out["flags"] = kind | np.where(dup, FLAG_DUP, 0) | np.where(nss > 0, FLAG_NSS, 0)
    f2 = lambda x: np.minimum(x, F2_MAX)                    # float16 parts: a huge value stays huge, not inf
    out["ruwe"] = f2(ruwe)
    for c in ERR_COLS:
        out[c] = f2(col(c))
    for c in CORR_COLS:
        out[c] = _corr(col(c))
    out["nss"] = np.clip(nss, 0, 255)
    out["multi_peak"] = np.clip(np.nan_to_num(col("ipd_frac_multi_peak")), 0, 255)
    out["bp"], out["rp"] = _mmag(col("phot_bp_mean_mag")), _mmag(col("phot_rp_mean_mag"))
    out["rv"], out["rv_error"], out["teff"] = col("radial_velocity"), col("radial_velocity_error"), col("teff_gspphot")
    return out


def stem(name):
    """The part file's stem of an ESA source file: GaiaSource_000000-003111 (DR3 .csv.gz), GaiaSource_000_001_001
    (DR4 data/region=.../sector_.../*.parquet)."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    for ext in (".csv.gz", ".parquet"):
        if base.endswith(ext):
            return base[:-len(ext)]
    return base


def process_file(name, parts_dir, gmax):
    """Download one ESA source file, keep its stars as PART rows in parts_dir/<stem>.npy (written last: done).
    Returns (name, stars in, stars kept, seconds)."""
    import pandas as pd
    from pysyzygos import gaia_local as GL
    stem = name[:-len(".csv.gz")]
    final = os.path.join(parts_dir, stem + ".npy")
    if os.path.isfile(final):
        return name, None, None, 0.0
    t0 = time.time()
    fd, gz = tempfile.mkstemp(prefix="pysyzygos-", dir=parts_dir, suffix=".csv.gz.tmp")
    os.close(fd)
    try:
        GL._download(name, gz)
        df = pd.read_csv(gz, compression="gzip", comment="#", na_values=["null"], usecols=CSV_COLS)
    finally:
        os.remove(gz)
    arr = part_rows(df, gmax)
    GL._save_atomic(final, arr)
    return name, len(df), len(arr), time.time() - t0


MIN_FREE_BYTES = 2.0e9                                        # build: no new file while less memory is available
MIN_FREE_FRAC = 0.08                                          # ... or less than this share of the physical memory


def low_memory(mem=None):
    """Is the available memory below MIN_FREE_BYTES / MIN_FREE_FRAC of the total? (prescreen.mem_status; mem: (available,
    total) for tests). False when the system does not tell."""
    if mem is None:
        try:
            from pysyzygos.prescreen import mem_status
            mem = mem_status()[:2]
        except Exception:
            return False
    avail, total = mem
    if not avail:
        return False
    return avail < max(MIN_FREE_BYTES, MIN_FREE_FRAC * (total or 0))


def throttled(ex, fn, names, args, inflight, low=low_memory, wait_s=5.0):
    """(name, future) of the jobs fn(name, *args) as they finish, with at most `inflight` submitted at a time, and none
    added while low() (little memory available: the running ones finish first; with none running it waits): a build
    never pushes the desktop into the OOM killer (Firefox was killed once by systemd-oomd, 2026-12-02)."""
    from concurrent.futures import wait, FIRST_COMPLETED
    pending, todo, said = {}, list(names), False
    while todo or pending:
        while todo and len(pending) < inflight:
            if low():
                if not said:
                    print("\n   little memory available: no new file until there is more (other programs keep "
                          "theirs)", flush=True)
                    said = True
                if pending:
                    break
                time.sleep(wait_s)
                continue
            n = todo.pop(0)
            pending[ex.submit(fn, n, *args)] = n
        if not pending:
            continue
        done, _ = wait(list(pending), timeout=wait_s, return_when=FIRST_COMPLETED)
        for f in done:
            yield pending.pop(f), f


def _write_json(path, obj):
    from pysyzygos import gaia_local as GL
    fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=os.path.dirname(os.path.abspath(path)), suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(obj, f, indent=1)
    GL.replace_file(tmp, path)


def build(out_dir, gmax=16.0, workers=6, groups=("quality", "extras"), files=None, keep_parts=False, release="dr3",
          max_files=None):
    """Build (or resume) a format-2 catalog in out_dir from ESA's Gaia files: 1) each source file -> parts/<stem>.npy
    (resumable), 2) merge into cell order, sorted by G in each cell (low memory: memory-mapped output), 3) catalog.json.
    files: [(name, size)] instead of ESA's listing (tests). release: 'dr3' (csv.gz files, epoch 2016.0) or 'dr4'
    (EXPERIMENTAL: Parquet files, only the needed columns fetched by HTTP range requests, epoch 2017.5; starcat_dr4).
    max_files: only that many source files, spread over the list (a partial sky, for tests). Returns status(out_dir)."""
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from pysyzygos import gaia_local as GL
    if is_format2(out_dir) and not is_dr3(out_dir) and not _manifest(out_dir).get("nss_fix"):
        from pysyzygos.starcat_dr4 import fix_nss, _region       # a DR4 build stopped in its last step: resumed
        bj = os.path.join(out_dir, "build.json")
        b = json.load(open(bj)) if os.path.isfile(bj) else {}
        fix_nss(out_dir, regions={_region(n) for n in b.get("files", [])} if b.get("partial_sky") else None)
        if not keep_parts:
            shutil.rmtree(os.path.join(out_dir, "parts"), ignore_errors=True)
            if os.path.isfile(bj):
                os.remove(bj)
    if is_format2(out_dir):
        print(f"{out_dir}: complete")
        return status(out_dir)
    if os.path.isfile(os.path.join(out_dir, "catalog.json")):
        sys.exit(f"{out_dir} holds a catalog of the old format; build the new one elsewhere (setup --upgrade-catalog "
                 f"does it next to it and swaps)")
    parts = os.path.join(out_dir, "parts")
    os.makedirs(parts, exist_ok=True)
    bpath = os.path.join(out_dir, "build.json")
    release = str(release or "dr3").lower()
    if release not in RELEASES:
        sys.exit(f"unknown release {release}: {', '.join(RELEASES)}")
    rel_name, rel_epoch = RELEASES[release]
    if release == "dr4":
        from pysyzygos import starcat_dr4 as D4
        D4.require()
        worker, source = None, U.URL_GAIA_DR4_FILES               # set below, with the files' sizes
        print(DR4_NOTE, flush=True)
    else:
        worker, source = process_file, U.URL_GAIA_DR3_FILES
    b = json.load(open(bpath)) if os.path.isfile(bpath) else None
    if b and abs(b["gmax"] - gmax) > 1e-9:
        sys.exit(f"{out_dir} holds a partial build with G <= {b['gmax']:g}; use another folder")
    if b and b.get("release", "dr3") != release:
        sys.exit(f"{out_dir} holds a partial {b.get('release', 'dr3').upper()} build; use another folder")
    if files is None and b and b.get("sizes"):                 # resume: the same file list as started
        files = list(zip(b["files"], b["sizes"]))
    if files is None:
        print(f"listing ESA's {rel_name} files ...", flush=True)
        files = D4.list_files() if release == "dr4" else GL.list_files()
        if max_files and max_files < len(files):              # spread over the list: a partial sky (tests)
            step = len(files) / float(max_files)
            files = [files[int(i * step)] for i in range(int(max_files))]
    _write_json(bpath, dict(format=FORMAT, gmax=gmax, groups=list(groups), source=source, release=release,
                            files=[n for n, _ in files], sizes=[int(z) for _, z in files],
                            partial_sky=bool(max_files), started=time.strftime("%Y-%m-%d %H:%M:%S")))
    if worker is None:
        worker = functools.partial(D4.process_file_sized, sizes=dict(files))
        workers = D4.workers_for(workers) if workers > 0 else 0   # from the free memory (Firefox was OOM-killed once)
    for t in os.listdir(parts):
        if t.endswith(".tmp"):
            os.remove(os.path.join(parts, t))
    todo = [n for n, _ in files if not os.path.isfile(os.path.join(parts, stem(n) + ".npy"))]
    gb = sum(s for n, s in files if n in set(todo)) / 1e9
    share = "" if release == "dr3" else f"; only the needed columns are fetched, ~{gb * 0.31:.1f} GB"
    print(f"{len(files)} source files, {len(todo)} to do ({gb:.1f} GB of files{share}), G <= {gmax:g}, "
          f"{workers} workers", flush=True)
    done, kept, seen, failed = 0, 0, 0, []
    if todo:
        ex = ProcessPoolExecutor(max_workers=workers) if workers > 0 else None
        prog = GL.Progress("ESA build", len(todo), fmt=lambda x: f"{x:.0f} files", rate=lambda r: f"{r * 60:.1f} files/min")
        prog(0, " (first files take a minute or two)", force=True)
        stream = ((n, None) for n in todo) if ex is None else throttled(ex, worker, todo, (parts, gmax), workers + 1)
        try:
            for name, fut in stream:
                try:
                    _, n_in, n_keep, _ = worker(name, parts, gmax) if fut is None else fut.result()
                except Exception as e:                   # this file failed after its retries: a rerun resumes it
                    failed.append(name)
                    print(f"\n   failed: {name}: {str(e)[:160]}", flush=True)
                    if len(failed) >= max(3, workers) and done == len(failed) - 1:
                        raise RuntimeError(f"the first {len(failed)} Gaia files all failed to download from "
                                           f"{source}: offline, server down, or blocked by a proxy or "
                                           f"firewall. Last error: {str(e)[:200]}") from None
                    continue
                finally:
                    done += 1
                if n_in is not None:
                    seen, kept = seen + n_in, kept + n_keep
                prog(done, f", {kept / 1e6:.1f} M of {seen / 1e6:.1f} M stars kept", force=done == len(todo))
        finally:
            if ex is not None:
                ex.shutdown(cancel_futures=True)
        prog.finish(f"{done - len(failed)} files, {kept / 1e6:.1f} M stars kept")
    if failed:
        print(f"{len(failed)} files failed (network); rerun to fetch just those (it resumes)")
        return status(out_dir)
    merge(out_dir, gmax, groups, [os.path.join(parts, stem(n) + ".npy") for n, _ in files], source=source,
          release=rel_name, epoch=rel_epoch, partial_sky=bool(b.get("partial_sky") if b else max_files))
    if release == "dr4":                                       # ESA's known issue: NSS stars without pm
        from pysyzygos.starcat_dr4 import fix_nss, _region
        fix_nss(out_dir, regions={_region(n) for n, _ in files} if json.load(open(bpath)).get("partial_sky") else None)
    if not keep_parts:
        shutil.rmtree(parts, ignore_errors=True)
        os.remove(bpath)
    return status(out_dir)


def merge(out_dir, gmax, groups, part_files, source="", block=4_000_000, release=RELEASE, epoch=2016.0,
          partial_sky=False):
    """Parts -> core.npy (+ groups), offsets.npy, hpm.npy, catalog.json. Peak memory: one part or one block."""
    from pysyzygos import gaia_local as GL
    t0 = time.time()
    counts = np.zeros(N_CELLS, np.int64)
    prog = GL.Progress("merge", 2 * len(part_files), fmt=lambda x: f"{x:.0f} file reads", rate=lambda r: f"{r:.0f} files/s")
    for i, f in enumerate(part_files, 1):
        counts += np.bincount(np.load(f, mmap_mode="r")["cell"], minlength=N_CELLS)
        prog(i)
    offsets = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
    n = int(offsets[-1])
    names = ["core"] + [g for g in GROUPS if g in groups and set(GROUPS[g].names) <= set(PART.names)]
    dts = dict(core=CORE, **GROUPS)
    tmp = {g: os.path.join(out_dir, f"{g}.npy.tmp") for g in names}
    outs = {g: np.lib.format.open_memmap(tmp[g], mode="w+", dtype=dts[g], shape=(n,)) for g in names}
    cursor = offsets[:-1].copy()
    for i, f in enumerate(part_files, 1):
        a = np.load(f)
        cell = a["cell"].astype(np.int64)
        order = np.argsort(cell, kind="stable")
        a, cell = a[order], cell[order]
        pos = cursor[cell] + (np.arange(len(cell)) - np.searchsorted(cell, cell, side="left"))
        for g in names:
            sub = np.zeros(len(a), dts[g])
            for k in dts[g].names:
                sub[k] = a[k]
            outs[g][pos] = sub
        cursor += np.bincount(cell, minlength=N_CELLS)
        prog(len(part_files) + i)
    prog.finish("read; sorting by G within cells")
    hpm, i = [], 0
    while i < n:                                                   # sort each cell by G, a block of cells at a time
        j = int(offsets[np.searchsorted(offsets, i + block, side="right") - 1])
        if j <= i:
            j = int(offsets[np.searchsorted(offsets, i, side="right")])
        c = np.searchsorted(offsets, np.arange(i, j), side="right") - 1
        blk = np.array(outs["core"][i:j])
        order = np.lexsort((blk["source_id"], blk["g"], c))
        outs["core"][i:j] = blk[order]
        for g in names[1:]:
            outs[g][i:j] = np.array(outs[g][i:j])[order]
        b = blk[order]
        pm = np.hypot(b["pmra"].astype(float), b["pmdec"].astype(float))
        hpm.append(i + np.where(pm > HIGH_PM_MAS)[0])
        i = j
    for g in names:
        outs[g].flush()
    outs = blk = b = None                                          # unmapped before the renames (Windows)
    build_id = secrets.token_hex(8)
    _save(os.path.join(out_dir, "offsets.npy"), offsets)
    _save(os.path.join(out_dir, "hpm.npy"), np.concatenate(hpm) if hpm else np.zeros(0, np.int64))
    for g in names:
        GL.replace_file(tmp[g], os.path.join(out_dir, f"{g}.npy"))
        if g != "core":
            _write_json(os.path.join(out_dir, f"{g}.json"), dict(group=g, build_id=build_id, n_stars=n))
    _write_json(os.path.join(out_dir, "catalog.json"), dict(
        format=FORMAT, release=release, ref_epoch=float(epoch), gmax=float(gmax), cell_deg=CELL, n_stars=n,
        build_id=build_id, partial_sky=bool(partial_sky),
        groups=names, ruwe_max=RUWE_MAX, high_pm_mas=HIGH_PM_MAS, source=source, version=__version__,
        created=time.strftime("%Y-%m-%d %H:%M:%S"),
        contents=f"all stars G <= {gmax:g} with a position; kinds {KIND_MAIN} main, {KIND_RUWE} RUWE >= {RUWE_MAX}, "
                 f"{KIND_2P} 2-parameter (no parallax/pm, stored 0), {KIND_2P_UCAC5}/{KIND_2P_UCAC4} 2-parameter "
                 f"with a UCAC5/UCAC4 proper motion"))
    print(f"catalog: {n / 1e6:.1f} M stars in {time.time() - t0:.0f} s -> {out_dir}", flush=True)


def _save(path, arr):
    from pysyzygos import gaia_local as GL
    GL._save_atomic(path, arr)


def cds_up(timeout=15):
    """Does CDS XMatch answer at all? (one short request: an unreachable server otherwise costs ~7 min of timeouts
    before the zone-file fallback starts)"""
    import requests
    try:
        requests.head(U.URL_CDS_XMATCH, timeout=timeout)
        return True
    except Exception:
        return False


def xmatch(out_dir, chunk=50000, log=print, fetch=None, local=None, zone_fetch=None, zones=None,
           stages=("ucac5", "ucac4")):
    """Proper motions for the 2-parameter stars (Gaia has none): UCAC5, then UCAC4 via CDS XMatch, as
    gaia_local.supplement_pm. When CDS does not answer (local None: probed; True: always), the same matches are made
    here from the UCAC5 and UCAC4 zone files (xmatch_ucac5_local, xmatch_ucac4_local; CDS or its CfA mirror).
    stages: which of the two (a redo of one: the other's matches stay as stored).
    Written into core.npy in place (pmra/pmdec, kind 3/4) and, if present, quality.npy (the UCAC proper-motion
    errors as pmra_error/pmdec_error). Stars with an epoch motion (kind 5, when xref ran first) take a UCAC one only
    where its error is smaller (choose_pm's rule). fetch(rows, cat) stands in for the XMatch call, zone_fetch(url)
    for the zone downloads (tests). Recorded in catalog.json (pm_xmatch); a rerun only looks at stars still
    without. Returns the counts."""
    import pandas as pd
    from pysyzygos import gaia_local as GL
    man = _manifest(out_dir)
    core = np.load(os.path.join(out_dir, "core.npy"), mmap_mode="r+")
    offsets = np.load(os.path.join(out_dir, "offsets.npy"))
    kinds = kind_of(np.asarray(core["flags"]))
    rows = np.where((kinds == KIND_2P) | (kinds == KIND_2P_EPOCH))[0]
    kinds = None
    c = np.array(core[rows])
    ra, dec = decode(np.searchsorted(offsets, rows, side="right") - 1, c["dra"], c["ddec"])
    todo = pd.DataFrame(dict(source_id=c["source_id"], ra=ra, dec=dec, g=_mag(c["g"]), row=rows))
    c = ra = dec = None
    if local is None:
        local = fetch is None and not cds_up()
    log(f"   {len(todo)} 2-parameter stars: proper motions from UCAC5, then UCAC4 "
        + ("(CDS XMatch not reachable: from the UCAC5/UCAC4 zone files)" if local
           else f"(CDS XMatch, {chunk} per request)"))
    fetch = fetch or GL._xmatch
    found, method = {}, "CDS XMatch"
    for stage, cat, pick, kind in (("ucac5", "vizier:I/340/ucac5", GL.pick_ucac5, KIND_2P_UCAC5),
                                   ("ucac4", "vizier:I/322A/out", GL.pick_ucac4, KIND_2P_UCAC4)):
        if stage not in stages:
            continue
        left = todo[~todo.source_id.isin(found)]
        try:
            if local:
                raise RuntimeError("CDS XMatch not reachable")
            for i in range(0, len(left), chunk):
                p = pick(fetch(left.iloc[i:i + chunk], cat))
                for sid, pa, pd_, pe in zip(p.source_id.astype("int64"), p.pmra, p.pmdec, p.pm_error):
                    found[int(sid)] = (float(pa), float(pd_), float(pe), kind)
                log(f"   {cat.split(':')[1]}: {min(i + chunk, len(left))}/{len(left)} stars, {len(found)} with a "
                    f"proper motion")
        except RuntimeError as e:                               # CDS down: the zone files instead
            if not local:
                log(f"   {str(e)[:160]}: from the zone files instead")
            local, method = True, "zone files"
            left = left[~left.source_id.isin(found)]
            get = xmatch_ucac5_local if stage == "ucac5" else xmatch_ucac4_local
            for sid, v in get(out_dir, left, fetch=zone_fetch, log=log, zones=zones).items():
                found[sid] = v + (kind,)
    qpath = os.path.join(out_dir, "quality.npy")
    q = np.load(qpath, mmap_mode="r+") if os.path.isfile(qpath) else None
    if found:
        by_sid = dict(zip(todo.source_id.tolist(), todo.row.tolist()))
        r = np.array([by_sid[s] for s in found], np.int64)
        v = np.array(list(found.values()), float)                  # pmra, pmdec, pm_error, kind
        order = np.argsort(r)
        r, v = r[order], v[order]
        old = kind_of(np.asarray(core["flags"][r]))
        cur = np.full(len(r), np.inf)                              # stored motion's error (none: infinite)
        if q is not None:
            e = np.maximum(np.asarray(q["pmra_error"][r], float), np.asarray(q["pmdec_error"][r], float))
            cur = np.where((old == KIND_2P_EPOCH) & np.isfinite(e) & (e > 0), e, cur)
        else:
            cur = np.where(old == KIND_2P_EPOCH, 0.0, cur)          # unknown: keep the epoch motion
        take = v[:, 2] < cur
        r, v = r[take], v[take]
        core["pmra"][r], core["pmdec"][r] = v[:, 0], v[:, 1]
        core["flags"][r] = (core["flags"][r] & np.uint8(0xFF ^ FLAG_KIND)) | v[:, 3].astype(np.uint8)
        if q is not None:
            q["pmra_error"][r] = q["pmdec_error"][r] = v[:, 2]
    core.flush()
    if q is not None:
        q.flush()
    k = kind_of(core["flags"])
    n5, n4, n0 = int((k == KIND_2P_UCAC5).sum()), int((k == KIND_2P_UCAC4).sum()), int((k == KIND_2P).sum())
    core = q = None
    man["pm_xmatch"] = dict(two_param=n5 + n4 + n0, ucac5=n5, ucac4=n4, none=n0, date=time.strftime("%Y-%m-%d"),
                            source=method,
                            method=f"{method}: UCAC5 (Gaia DR1 2015.0 pos <= 0.2\", dG <= 0.5), then UCAC4 "
                                   "(pos at 2016 <= 0.5\", dmag <= 1)")
    _write_json(os.path.join(out_dir, "catalog.json"), man)
    for f in (PM_CHECKPOINT.format("ucac5"), PM_CHECKPOINT.format("ucac4")):
        if os.path.isfile(os.path.join(out_dir, f)):
            os.remove(os.path.join(out_dir, f))
    log(f"   proper motions: {n5} from UCAC5, {n4} from UCAC4, {n0} still without (of {n5 + n4 + n0})")
    return man["pm_xmatch"]


UCAC5_REC = np.dtype([("srcid", "<i8"), ("rag", "<i4"), ("dcg", "<i4"), ("erg", "<i2"), ("edg", "<i2"),
                      ("flg", "i1"), ("nu1", "i1"), ("epi", "<i2"), ("ira", "<i4"), ("idc", "<i4"), ("pmir", "<i2"),
                      ("pmid", "<i2"), ("pmer", "<i2"), ("pmed", "<i2"), ("phgm", "<i2"),
                      ("rest", "V10")])                       # 52 B (UCAC5 readme 4c: zone files u5z/z001..z900)
UCAC5_ZONES = 900                                              # 0.2 deg zones from the south pole
UCAC5_RADIUS_ARCSEC, UCAC5_DMAG = 0.2, 0.5                     # as gaia_local.pick_ucac5
UCAC4_PM_RADIUS_ARCSEC, UCAC4_PM_DMAG = 0.5, 1.0               # as gaia_local.pick_ucac4
PM_CHECKPOINT = "pm_local_{}.partial.npz"                      # zone-file matches so far per stage (by build_id)


def ucac5_records(zone, fetch=None):
    """The records (UCAC5_REC) of a UCAC5 zone file. fetch(url) -> bytes stands in for the download (tests)."""
    return np.frombuffer(_zone_blob([U.URL_UCAC5_ZONES] + list(U.URL_UCAC5_ZONES_MIRRORS), f"z{zone:03d}", fetch),
                         dtype=UCAC5_REC)


def _pm_checkpoint(d, stage, n):
    """(zones done, {source_id: (pmra, pmdec, pm_error)}) of an interrupted zone-file match of this build and stage."""
    p = os.path.join(d, PM_CHECKPOINT.format(stage))
    try:
        z = np.load(p)
        if str(z["build_id"]) == _manifest(d).get("build_id") and str(z["stage"]) == stage and int(z["n"]) == n:
            return int(z["done"]), dict(zip(z["sid"].tolist(), map(tuple, z["v"].tolist())))
    except (OSError, KeyError, ValueError):
        pass
    return 0, {}


def _save_pm_checkpoint(d, stage, n, done, found):
    p = os.path.join(d, PM_CHECKPOINT.format(stage))
    tmp = p + ".tmp.npz"
    np.savez(tmp, build_id=_manifest(d).get("build_id", ""), stage=stage, n=n, done=done,
             sid=np.array(list(found), np.int64), v=np.array(list(found.values()), float).reshape(-1, 3))
    os.replace(tmp, p)


def xmatch_ucac5_local(d, todo, fetch=None, log=print, zones=None):
    """UCAC5 proper motions for the stars todo (DataFrame source_id, ra, dec, g at 2016.0) from the zone files, as
    gaia_local.pick_ucac5 does with CDS XMatch's pairs: the nearest UCAC5 star whose Gaia DR1 position (2015.0) is
    within 0.2" and whose DR1 G is within 0.5 mag. Streams the 900 files (5.5 GB, none kept); checkpointed every 25
    zones. Returns {source_id: (pmra*, pmdec, larger pm error)} in mas/yr."""
    from scipy.spatial import cKDTree
    zones = list(range(1, UCAC5_ZONES + 1) if zones is None else zones)
    ra, de = todo.ra.to_numpy(float), todo.dec.to_numpy(float)
    g, sid = todo.g.to_numpy(float), todo.source_id.to_numpy(np.int64)
    order = np.argsort(de, kind="stable")
    ra, de, g, sid = ra[order], de[order], g[order], sid[order]
    best = np.full(len(sid), np.inf)
    start, found = _pm_checkpoint(d, "ucac5", len(sid))
    chord = 2 * np.sin(np.radians(UCAC5_RADIUS_ARCSEC / 3600.0) / 2)
    pad = 0.01                                                 # deg: a star filed by its UCAC position
    t0 = time.time()
    for k, z in enumerate(zones, 1):
        if k <= start:
            continue
        lo, hi = -90.0 + (z - 1) * 0.2, -90.0 + z * 0.2
        a, b = np.searchsorted(de, lo - pad), np.searchsorted(de, hi + pad, side="right")
        if b > a:
            recs = ucac5_records(z, fetch)
            if len(recs):
                tree = cKDTree(_unit(recs["rag"] / 3.6e6, recs["dcg"] / 3.6e6))
                kk = min(4, len(recs))
                dist, j = tree.query(_unit(ra[a:b], de[a:b]), k=kk, distance_upper_bound=chord)
                dist, j = dist.reshape(b - a, kk), j.reshape(b - a, kk)
                ok = np.isfinite(dist)
                jj = np.minimum(j, len(recs) - 1)
                ok &= np.abs(recs["phgm"][jj] / 1000.0 - g[a:b, None]) <= UCAC5_DMAG
                first = np.argmax(ok, axis=1)                  # the nearest that passes (query sorts by distance)
                hit = ok[np.arange(b - a), first]
                i = np.where(hit)[0]
                jsel, dsel = jj[i, first[i]], dist[i, first[i]]
                better = dsel < best[a + i]
                for ii, jb, db in zip(i[better], jsel[better], dsel[better]):
                    r = recs[jb]
                    pe = max(float(r["pmer"]), float(r["pmed"])) / 10.0
                    found[int(sid[a + ii])] = (r["pmir"] / 10.0, r["pmid"] / 10.0, pe if pe > 0 else 9.9)
                    best[a + ii] = db
        if k % 25 == 0 or k == len(zones):
            _save_pm_checkpoint(d, "ucac5", len(sid), k, found)
            el = time.time() - t0
            log(f"   UCAC5 zone files: {k}/{len(zones)}, {len(found)} with a proper motion, {el / 60:.0f} min, "
                f"ETA {el / max(k - start, 1) * (len(zones) - k) / 60:.0f} min")
    return found


def xmatch_ucac4_local(d, todo, fetch=None, log=print, zones=None):
    """UCAC4 proper motions for the stars todo (DataFrame source_id, ra, dec, g at 2016.0) from the zone files, as
    gaia_local.pick_ucac4 does with CDS XMatch's pairs: the nearest UCAC4 star whose J2000 position moved with its
    own motion to 2016.0 is within 0.5" and whose magnitude (fit model, else APASS V) is within 1 mag of G. A
    position match of its own, not the star names (xref): those give each UCAC4 star to one Gaia star only, and a
    2-parameter star is often the fainter one of a close pair (checked 2026-11-05: 89 matches in one zone, none
    named). Streams the 900 files (~9 GB, none kept); checkpointed every 25 zones. Returns {source_id: (pmra*,
    pmdec, larger pm error)} in mas/yr."""
    from scipy.spatial import cKDTree
    zones = list(range(1, UCAC4_ZONES + 1) if zones is None else zones)
    ra, de = todo.ra.to_numpy(float), todo.dec.to_numpy(float)
    g, sid = todo.g.to_numpy(float), todo.source_id.to_numpy(np.int64)
    order = np.argsort(de, kind="stable")
    ra, de, g, sid = ra[order], de[order], g[order], sid[order]
    best = np.full(len(sid), np.inf)
    start, found = _pm_checkpoint(d, "ucac4", len(sid))
    chord = 2 * np.sin(np.radians(UCAC4_PM_RADIUS_ARCSEC / 3600.0) / 2)
    pad = 0.02                                                 # deg: filed by J2000, fast stars moved since
    t0 = time.time()
    for k, z in enumerate(zones, 1):
        if k <= start:
            continue
        lo, hi = -90.0 + (z - 1) * 0.2, -90.0 + z * 0.2
        a, b = np.searchsorted(de, lo - pad), np.searchsorted(de, hi + pad, side="right")
        if b > a:
            recs = ucac4_records(z, fetch)
            has = (recs["pmrac"] != 32767) & (recs["pmdc"] != 32767)
            recs = recs[has]
            if len(recs):
                de_u = (recs["spd"] - 324000000) / 3.6e6
                cosd = np.maximum(np.cos(np.radians(de_u)), 1e-6)
                ra16 = recs["ra"] / 3.6e6 + recs["pmrac"] / 10.0 * 16.0 / 3.6e6 / cosd
                de16 = de_u + recs["pmdc"] / 10.0 * 16.0 / 3.6e6
                v = np.frombuffer(np.ascontiguousarray(recs["rest"]).tobytes(), np.uint8).reshape(len(recs), 48)
                vmag = np.ascontiguousarray(v[:, 18:20]).view("<i2").ravel()
                mag = np.where(recs["magm"] < 20000, recs["magm"], vmag) / 1000.0
                tree = cKDTree(_unit(ra16 % 360.0, de16))
                kk = min(4, len(recs))
                dist, j = tree.query(_unit(ra[a:b], de[a:b]), k=kk, distance_upper_bound=chord)
                dist, j = dist.reshape(b - a, kk), j.reshape(b - a, kk)
                jj = np.minimum(j, len(recs) - 1)
                ok = np.isfinite(dist) & (np.abs(mag[jj] - g[a:b, None]) <= UCAC4_PM_DMAG) & (mag[jj] < 20.0)
                first = np.argmax(ok, axis=1)                  # the nearest that passes
                i = np.where(ok[np.arange(b - a), first])[0]
                jsel, dsel = jj[i, first[i]], dist[i, first[i]]
                better = dsel < best[a + i]
                err = (np.maximum(recs["sigpmr"].astype(float), recs["sigpmd"].astype(float)) + 128.0) / 10.0
                for ii, jb, db in zip(i[better], jsel[better], dsel[better]):
                    found[int(sid[a + ii])] = (recs["pmrac"][jb] / 10.0, recs["pmdc"][jb] / 10.0, float(err[jb]))
                    best[a + ii] = db
        if k % 25 == 0 or k == len(zones):
            _save_pm_checkpoint(d, "ucac4", len(sid), k, found)
            el = time.time() - t0
            log(f"   UCAC4 zone files: {k}/{len(zones)}, {len(found)} with a proper motion, {el / 60:.0f} min, "
                f"ETA {el / max(k - start, 1) * (len(zones) - k) / 60:.0f} min")
    return found


# ----------------------------------------------------------------------------------------------- cross-references
UCAC4_REC = np.dtype([("ra", "<i4"), ("spd", "<i4"), ("magm", "<i2"), ("maga", "<i2"), ("sigmag", "i1"),
                      ("objt", "i1"), ("cdf", "i1"), ("sigra", "i1"), ("sigdc", "i1"), ("na1", "i1"), ("nu1", "i1"),
                      ("cu1", "i1"), ("cepra", "<i2"), ("cepdc", "<i2"), ("pmrac", "<i2"), ("pmdc", "<i2"),
                      ("sigpmr", "i1"), ("sigpmd", "i1"), ("rest", "V48")])   # 78 B (UCAC4 readme; sig*: +128 offset)
UCAC4_ZONES = 900                                               # 0.2 deg zones from the south pole (UCAC4 doc 3i)
XREF_RADIUS_ARCSEC = 1.0                                        # nearest UCAC4 star at J2000 within this ...
XREF_DMAG = 1.5                                                 # ... and its aperture magnitude within this of G


def ucac4_id(zone, number):
    return int(zone) * 1_000_000 + int(number)


def ucac4_name(v):
    """'573-029535' for the stored number (zone x 1e6 + running number), '' for none."""
    v = int(v)
    return f"{v // 1_000_000:03d}-{v % 1_000_000:06d}" if v else ""


def tyc_id(t1, t2, t3):
    return (int(t1) * 20000 + int(t2)) * 4 + int(t3)            # TYC1 <= 9537, TYC2 <= 12121, TYC3 1..3: fits u4


def tyc_name(v):
    v = int(v)
    return f"{v // 4 // 20000}-{v // 4 % 20000}-{v % 4}" if v else ""


def star_names(row):
    """{'ucac4': 'UCAC4 573-029535', 'tyc': 'TYC 1876-1234-1', 'hip': 'HIP 12345'} from an xref row (keys only for
    the numbers the star has)."""
    out = {}
    if int(row["ucac4"]):
        out["ucac4"] = "UCAC4 " + ucac4_name(row["ucac4"])
    if int(row["tyc"]):
        out["tyc"] = "TYC " + tyc_name(row["tyc"])
    if int(row["hip"]):
        out["hip"] = f"HIP {int(row['hip'])}"
    return out


def _unit(ra_deg, dec_deg):
    ra, dec = np.radians(ra_deg), np.radians(dec_deg)
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], -1)


ZONE_DEADLINE_S = 600                                          # one UCAC4 zone file (~10 MB): give up after this


def _download(url, timeout=60, deadline=ZONE_DEADLINE_S):
    """The bytes at url, with a limit on the WHOLE download: a server that sends a few bytes now and then never trips
    the read timeout (found 2026-10-17: a zone file stuck at 9.9 MB for 20 hours). The body is read with read1 (what
    has arrived, never waiting for a full chunk) and the deadline checked after each read (2026-12-12: closing the
    connection from a timer thread did not interrupt a blocked read); the caller retries."""
    import requests
    t_end = time.time() + deadline
    r = requests.get(url, timeout=timeout, stream=True, headers={"Accept-Encoding": "identity"})
    try:
        r.raise_for_status()
        buf = bytearray()
        while True:
            part = r.raw.read1(1 << 16)
            if not part:
                break
            buf += part
            if time.time() > t_end:
                raise TimeoutError(f"{url}: not complete after {deadline} s")
        n = int(r.headers.get("Content-Length") or len(buf))
        if len(buf) != n:
            raise IOError(f"{url}: {len(buf)} of {n} bytes")
        return bytes(buf)
    finally:
        r.close()


_ZONE_BASE = {}                                                    # per zone set: the source that answered last


def _zone_blob(bases, name, fetch=None):
    """The bytes of zone file name from the first of bases that answers (CDS, then its mirrors in turn; the next
    files start at the one that answered). fetch(url) -> bytes stands in for the download (tests)."""
    if fetch is not None:
        return fetch(bases[0] + name)
    key = bases[0]
    for k in range(5):
        i = (_ZONE_BASE.get(key, 0) + k) % len(bases)
        try:
            blob = _download(bases[i] + name)
            _ZONE_BASE[key] = i
            return blob
        except Exception:
            if k == 4:
                raise
            time.sleep(10 * (k + 1))


def ucac4_records(zone, fetch=None):
    """The records (UCAC4_REC) of a UCAC4 zone file, in file order: the running number is index+1. fetch(url) ->
    bytes stands in for the download (tests)."""
    return np.frombuffer(_zone_blob([U.URL_UCAC4_ZONES] + list(U.URL_UCAC4_ZONES_MIRRORS), f"z{zone:03d}", fetch),
                         dtype=UCAC4_REC)


def ucac4_zone(zone, fetch=None, records=None):
    """(ra_deg, dec_deg, maga) of a UCAC4 zone file at J2000 (records in file order: the running number is index+1)."""
    a = ucac4_records(zone, fetch) if records is None else records
    return a["ra"] / 3.6e6, (a["spd"] - 324000000) / 3.6e6, a["maga"] / 1000.0


EPOCH_MIN_YEARS = 8.0                                          # epoch pm only over a longer interval than this
EPOCH_GAIA_POS_ERR = 2.0                                       # mas, when the catalog has no quality part
EPOCH_METHOD = ("UCAC4 central-epoch position -> Gaia DR3 2016.0 position, used where its error (over the interval) "
                "is smaller than the UCAC5/UCAC4 one")


def epoch_pm(rec, ra, dec, e_ra=None, e_dec=None, epoch=2016.0):
    """Proper motion from UCAC4's MEASURED position to Gaia's (epoch: 2016.0 for DR3, 2017.5 for DR4), with its errors (mas/yr, per axis). UCAC4's
    J2000 positions are its central-epoch measurements (cepra/cepdc, ~1998) carried forward with its own, often poor,
    proper motion, so they are first taken back to the central epochs. Errors: UCAC4's position errors at the central
    epochs (sigra/sigdc) and Gaia's (e_ra/e_dec, mas) over the interval. rec: UCAC4_REC rows matching ra/dec (deg).
    Returns (pmra*, pmdec, err_ra, err_dec, ok); ok False without central epochs or below EPOCH_MIN_YEARS."""
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    e_ra = np.full(len(ra), EPOCH_GAIA_POS_ERR) if e_ra is None else np.nan_to_num(np.asarray(e_ra, float),
                                                                                    nan=EPOCH_GAIA_POS_ERR)
    e_dec = np.full(len(ra), EPOCH_GAIA_POS_ERR) if e_dec is None else np.nan_to_num(np.asarray(e_dec, float),
                                                                                      nan=EPOCH_GAIA_POS_ERR)
    cra, cde = 1900.0 + rec["cepra"] / 100.0, 1900.0 + rec["cepdc"] / 100.0
    cosd = np.maximum(np.cos(np.radians(dec)), 1e-6)
    ra_u, de_u = rec["ra"] / 3.6e6, (rec["spd"] - 324000000) / 3.6e6
    ra_c = ra_u + rec["pmrac"] / 10.0 * (cra - 2000.0) / 3.6e6 / cosd       # back to the central epochs
    de_c = de_u + rec["pmdc"] / 10.0 * (cde - 2000.0) / 3.6e6
    tra, tde = epoch - cra, epoch - cde
    ok = (rec["cepra"] > 0) & (rec["cepdc"] > 0) & (tra >= EPOCH_MIN_YEARS) & (tde >= EPOCH_MIN_YEARS)
    tra, tde = np.where(ok, tra, 1.0), np.where(ok, tde, 1.0)
    dra = ((ra - ra_c + 180.0) % 360.0 - 180.0) * cosd * 3.6e6
    pmra, pmde = dra / tra, (dec - de_c) * 3.6e6 / tde
    sra = np.hypot(rec["sigra"].astype(float) + 128.0, e_ra) / tra
    sde = np.hypot(rec["sigdc"].astype(float) + 128.0, e_dec) / tde
    return pmra, pmde, sra, sde, ok


def choose_pm(d, rows, recs, dry_run=False, log=print):
    """For the 2-parameter stars rows (catalog d) and their UCAC4 records recs: the epoch proper motion (epoch_pm)
    replaces the stored one (UCAC5, UCAC4 or none) where its error is smaller (the larger axis error on both sides:
    the UCAC errors are stored that way, xmatch). The
    stored errors come from quality.npy (pmra_error/pmdec_error; without it the stored motion is kept, unless the
    star has none). Written into core.npy (pmra, pmdec, kind KIND_2P_EPOCH) and quality.npy in place unless dry_run.
    Returns counts: candidates, replaced per old kind ('2', '3', '4'), kept."""
    rows = np.asarray(rows, np.int64)
    out = dict(candidates=0, replaced={}, kept=0)
    if len(rows) == 0:
        return out
    order = np.argsort(rows)
    rows, recs = rows[order], recs[order]
    core = np.load(os.path.join(d, "core.npy"), mmap_mode="r" if dry_run else "r+")
    offsets = np.load(os.path.join(d, "offsets.npy"))
    qpath = os.path.join(d, "quality.npy")
    q = np.load(qpath, mmap_mode="r" if dry_run else "r+") if os.path.isfile(qpath) else None
    c = np.array(core[rows])
    ra, dec = decode(np.searchsorted(offsets, rows, side="right") - 1, c["dra"], c["ddec"])
    qq = np.array(q[rows]) if q is not None else None
    pmra, pmde, sra, sde, ok = epoch_pm(recs, ra, dec, None if qq is None else qq["ra_error"],
                                        None if qq is None else qq["dec_error"])
    kind = kind_of(c["flags"])
    if qq is not None:                                         # error of the stored motion (none: infinite)
        cur = np.maximum(qq["pmra_error"].astype(float), qq["pmdec_error"].astype(float))   # UCAC: the larger one
        cur = np.where(np.isfinite(cur) & (cur > 0), cur, np.inf)
    else:                                                      # unknown: keep a stored motion
        cur = np.zeros(len(rows))
    cur = np.where(kind == KIND_2P, np.inf, cur)
    take = ok & (np.maximum(sra, sde) < cur) & (kind != KIND_2P_EPOCH)
    out["candidates"] = int(ok.sum())
    out["replaced"] = {str(int(k)): int((take & (kind == k)).sum()) for k in (KIND_2P, KIND_2P_UCAC5, KIND_2P_UCAC4)}
    out["kept"] = int((ok & ~take).sum())
    if not dry_run and take.any():
        r = rows[take]
        core["pmra"][r], core["pmdec"][r] = pmra[take].astype(np.float32), pmde[take].astype(np.float32)
        core["flags"][r] = (c["flags"][take] & np.uint8(0xFF ^ FLAG_KIND)) | np.uint8(KIND_2P_EPOCH)
        core.flush()
        if q is not None:
            q["pmra_error"][r], q["pmdec_error"][r] = sra[take], sde[take]
            q.flush()
    core = q = None
    return out


def _add_counts(a, b):
    a["candidates"] += b["candidates"]
    a["kept"] += b["kept"]
    for k, v in b["replaced"].items():
        a["replaced"][k] = a["replaced"].get(k, 0) + v
    return a


def pm_epoch(d, zones=range(1, UCAC4_ZONES + 1), fetch=None, dry_run=False, log=print):
    """choose_pm for every 2-parameter star of catalog d with a UCAC4 number (xref part): streams the zone files that
    hold such stars (~9 GB in all, none kept). Recorded in catalog.json (pm_epoch). Returns the counts."""
    if not group_ok(d, "xref"):
        sys.exit(f"{d}: the xref part (UCAC4 numbers) is needed first: pysyzygos catalog add xref --dir {d}")
    core = np.load(os.path.join(d, "core.npy"), mmap_mode="r")
    two_p = np.where(kind_of(np.asarray(core["flags"])) >= KIND_2P)[0]
    core = None
    xref = np.load(os.path.join(d, "xref.npy"), mmap_mode="r")
    u = np.asarray(xref["ucac4"][two_p]).astype(np.int64)
    xref = None
    two_p, u = two_p[u > 0], u[u > 0]
    zone_of = u // 1_000_000
    log(f"   epoch proper motions: {len(two_p)} 2-parameter stars with a UCAC4 number"
        f"{' (dry run: nothing written)' if dry_run else ''}")
    total, t0 = dict(candidates=0, replaced={}, kept=0), time.time()
    zones = [z for z in zones if (zone_of == z).any()]
    for k, z in enumerate(zones, 1):
        sel = zone_of == z
        recs = ucac4_records(z, fetch)
        idx = u[sel] % 1_000_000 - 1
        good = idx < len(recs)
        _add_counts(total, choose_pm(d, two_p[sel][good], recs[idx[good]], dry_run, log))
        if k % 25 == 0 or k == len(zones):
            el = time.time() - t0
            log(f"   zone {z}: {k}/{len(zones)}, {sum(total['replaced'].values())} replaced, {total['kept']} kept, "
                f"{el / 60:.0f} min, ETA {el / k * (len(zones) - k) / 60:.0f} min")
    if not dry_run:
        man = _manifest(d)
        man["data_version"] = "2.1"
        man["pm_epoch"] = dict(total, date=time.strftime("%Y-%m-%d"), min_years=EPOCH_MIN_YEARS, method=EPOCH_METHOD)
        _write_json(os.path.join(d, "catalog.json"), man)
    log(f"   epoch proper motions: {sum(total['replaced'].values())} replaced (old kind: {total['replaced']}), "
        f"{total['kept']} kept their UCAC5/UCAC4 motion (smaller error)")
    return total


def _rows_in_dec(core, offsets, lo, hi):
    """Row indices of the stars whose cells overlap the declination band lo..hi (deg)."""
    b0 = max(int(np.floor((lo + 90.0) / CELL)), 0)
    b1 = min(int(np.floor((hi + 90.0) / CELL)), N_DEC - 1)
    a, b = int(offsets[b0 * N_RA]), int(offsets[(b1 + 1) * N_RA])
    return np.arange(a, b, dtype=np.int64)


def match_ucac4(d, best_d=None, best_u=None, zones=range(1, UCAC4_ZONES + 1), fetch=None, log=print, records=None):
    """UCAC4 numbers for the catalog's stars: each zone's J2000 positions against our stars moved back to J2000 with
    their proper motions (2-parameter stars: their stored motion, else none), the nearest within XREF_RADIUS_ARCSEC
    and XREF_DMAG of G, each UCAC4 star given to one Gaia star only (the nearest). Returns (best UCAC4 number per row,
    0 = none; the match distance in arcsec). records: a list that gets (rows, UCAC4 numbers, UCAC4_REC rows) of the
    matched 2-parameter stars per zone (for choose_pm in the same pass; keep only those still the best at the end)."""
    from scipy.spatial import cKDTree
    core = np.load(os.path.join(d, "core.npy"), mmap_mode="r")
    offsets = np.load(os.path.join(d, "offsets.npy"))
    n = len(core)
    best_d = np.full(n, np.inf, np.float32) if best_d is None else best_d
    best_u = np.zeros(n, np.uint32) if best_u is None else best_u
    rad = np.radians(XREF_RADIUS_ARCSEC / 3600.0)
    chord = 2 * np.sin(rad / 2)
    t0, found = time.time(), 0
    zones = list(zones)
    for k, z in enumerate(zones, 1):
        recs = ucac4_records(z, fetch)
        ra_u, de_u, mag_u = ucac4_zone(z, records=recs)
        if len(ra_u) == 0:
            continue
        lo, hi = -90.0 + (z - 1) * 0.2, -90.0 + z * 0.2
        pad = XREF_RADIUS_ARCSEC / 3600.0 + 0.02            # + up to ~70" of motion back to 2000 (fast stars)
        rows = _rows_in_dec(core, offsets, lo - pad, hi + pad)
        if len(rows) == 0:
            continue
        c = np.asarray(core[rows])
        cells = np.searchsorted(offsets, rows, side="right") - 1
        ra, de = decode(cells, c["dra"], c["ddec"])
        dt = 2000.0 - 2016.0                                 # Gaia DR3 epoch 2016.0 -> J2000 (UCAC4's positions)
        de2 = de + c["pmdec"].astype(float) * dt / 3.6e6
        ra2 = ra + c["pmra"].astype(float) * dt / 3.6e6 / np.maximum(np.cos(np.radians(de)), 1e-6)
        keep = (de2 >= lo - XREF_RADIUS_ARCSEC / 3600.0) & (de2 <= hi + XREF_RADIUS_ARCSEC / 3600.0)
        rows, ra2, de2, g = rows[keep], ra2[keep], de2[keep], _mag(c["g"][keep])
        if len(rows) == 0:
            continue
        tree = cKDTree(_unit(ra_u, de_u))
        dist, j = tree.query(_unit(ra2 % 360.0, de2), k=1, distance_upper_bound=chord)
        ok = np.isfinite(dist)
        dmag = np.abs(np.where(ok, mag_u[np.minimum(j, len(mag_u) - 1)], 0) - g)
        ok &= (dmag <= XREF_DMAG) | (np.where(ok, mag_u[np.minimum(j, len(mag_u) - 1)], 20.0) >= 19.999)
        rr, jj, dd = rows[ok], j[ok], (2 * np.arcsin(dist[ok] / 2) * 206264.806).astype(np.float32)
        order = np.lexsort((dd, jj))                         # one Gaia star per UCAC4 star: the nearest
        rr, jj, dd = rr[order], jj[order], dd[order]
        first = np.concatenate([[True], jj[1:] != jj[:-1]]) if len(jj) else np.zeros(0, bool)
        rr, jj, dd = rr[first], jj[first], dd[first]
        better = dd < best_d[rr]
        best_d[rr[better]] = dd[better]
        best_u[rr[better]] = z * 1_000_000 + (jj[better] + 1)
        if records is not None:
            two_p = kind_of(np.asarray(core["flags"][rr[better]])) >= KIND_2P
            rb, jb = rr[better][two_p], jj[better][two_p]
            records.append((rb, z * 1_000_000 + (jb + 1), np.array(recs[jb])))
        found += int(better.sum())
        if k % 25 == 0 or k == len(zones):
            el = time.time() - t0
            log(f"   UCAC4: zone {z}/{UCAC4_ZONES}, {int((best_u > 0).sum()) / 1e6:.1f} M stars named, "
                f"{el / 60:.0f} min, ETA {el / k * (len(zones) - k) / 60:.0f} min")
    return best_u, best_d


def _gaia_ids(table, col, lo_id, hi_id, cap=50000, log=print, query=None):
    """{source_id: original_ext_source_id} from a Gaia DR3 cross-match table, split by source_id range so each
    asynchronous query stays below the archive's cap for anonymous users."""
    if query is None:
        from pysyzygos import doubles
        ok, why = doubles.archive_status()
        if not ok:
            raise RuntimeError(why)
        from astroquery.gaia import Gaia                     # imported here: its import contacts the archive
        query = lambda q: Gaia.launch_job_async(q, verbose=False).get_results().to_pandas()
    out, todo = {}, [(lo_id, hi_id)]
    while todo:
        a, b = todo.pop()
        df = None
        for k in range(4):
            try:
                df = query(f"SELECT source_id, {col} FROM {table} WHERE source_id BETWEEN {a} AND {b}")
                break
            except Exception as e:
                if k == 3:
                    raise
                log(f"   retry ({str(e)[:80]})")
                time.sleep(10 * (k + 1))
        if len(df) >= cap and b > a:                          # cut off at the cap: split the range
            m = (a + b) // 2
            todo += [(a, m), (m + 1, b)]
            continue
        out.update(zip(df["source_id"].astype("int64"), df[col].astype(str)))
    return out


def tyc_hip(log=print, query=None, parts=64):
    """{source_id: TYC number} and {source_id: HIP number} from Gaia DR3's best-neighbour tables."""
    top = 2 ** 63 - 1
    step = top // parts
    tyc, hip = {}, {}
    for k in range(parts):
        a, b = k * step, (top if k == parts - 1 else (k + 1) * step - 1)
        for sid, v in _gaia_ids("gaiadr3.tycho2tdsc_merge_best_neighbour", "original_ext_source_id", a, b, log=log,
                                query=query).items():
            try:
                t1, t2, t3 = (int(x) for x in v.strip().split("-"))
                tyc[sid] = tyc_id(t1, t2, t3)
            except ValueError:
                pass
        for sid, v in _gaia_ids("gaiadr3.hipparcos2_best_neighbour", "original_ext_source_id", a, b, log=log,
                                query=query).items():
            try:
                hip[sid] = int(float(v))
            except ValueError:
                pass
        log(f"   Tycho-2 / Hipparcos: {k + 1}/{parts} id ranges, {len(tyc)} TYC, {len(hip)} HIP")
    return tyc, hip


def build_xref(d, zones=range(1, UCAC4_ZONES + 1), fetch=None, query=None, log=print, tyc_parts=64,
               pm_epoch_wanted=True):
    """The xref part of catalog d: UCAC4 (match_ucac4) and TYC / HIP (tyc_hip) numbers per row -> xref.npy +
    xref.json (the core's build id). About 9 GB of UCAC4 zone files are streamed (none kept). pm_epoch_wanted: the
    same pass also gives the 2-parameter stars the epoch proper motion where it is better (choose_pm; changes the
    core)."""
    from pysyzygos import gaia_local as GL
    man = _manifest(d)
    log(f"   cross-references for {man['n_stars'] / 1e6:.1f} M stars: UCAC4 (CDS, 900 zone files), TYC and HIP "
        f"(Gaia archive)")
    ck = os.path.join(d, XREF_CHECKPOINT)                         # the downloads' results, kept until xref.npy is in
    saved = _xref_checkpoint(ck, man["build_id"])
    if "ucac" in saved:
        log(f"   UCAC4 matches from the checkpoint {XREF_CHECKPOINT} (zones not downloaded again)")
        ucac = saved["ucac"]
        found = [(saved["rows"], saved["nums"], saved["recs"])] if len(saved["rows"]) else []
    else:
        found = []
        ucac, dist = match_ucac4(d, zones=zones, fetch=fetch, log=log, records=found)
        dist = None                                                # 4 bytes per star, not needed any more
        saved = dict(ucac=ucac, rows=np.concatenate([f[0] for f in found]) if found else np.zeros(0, np.int64),
                     nums=np.concatenate([f[1] for f in found]) if found else np.zeros(0, np.int64),
                     recs=np.concatenate([f[2] for f in found]) if found else np.zeros(0, UCAC4_REC))
        found = [(saved["rows"], saved["nums"], saved["recs"])] if len(saved["rows"]) else []
        _save_xref_checkpoint(ck, man["build_id"], saved)
    if "tyc_ids" in saved:
        log("   Tycho-2 / Hipparcos numbers from the checkpoint")
        tyc = dict(zip(saved["tyc_ids"].tolist(), saved["tyc_vals"].tolist()))
        hip = dict(zip(saved["hip_ids"].tolist(), saved["hip_vals"].tolist()))
    else:
        tyc, hip = tyc_hip(log=log, query=query, parts=tyc_parts)
        for col, m in (("tyc", tyc), ("hip", hip)):
            saved[f"{col}_ids"] = np.fromiter(m.keys(), np.int64, len(m))
            saved[f"{col}_vals"] = np.fromiter(m.values(), np.int64, len(m))
        _save_xref_checkpoint(ck, man["build_id"], saved)
    saved = None
    rows_of = _rows_of_ids(d, [np.fromiter(m.keys(), np.int64, len(m)) for m in (tyc, hip)])
    tmp = os.path.join(d, "xref.npy.tmp")                          # written through a memmap: low memory
    xref = np.lib.format.open_memmap(tmp, mode="w+", dtype=XREF, shape=(len(ucac),))
    for i in range(0, len(ucac), XREF_BLOCK):
        xref["ucac4"][i:i + XREF_BLOCK] = ucac[i:i + XREF_BLOCK]
    n_named = dict(ucac4=int((ucac > 0).sum()))
    for col, m, (pos, ids) in zip(("tyc", "hip"), (tyc, hip), rows_of):
        vals = np.array([m[int(x)] for x in ids], np.int64)
        xref[col][pos] = vals
        n_named[col] = int((vals > 0).sum())
    xref.flush()
    xref = None                                                    # unmapped before the rename (Windows)
    GL.replace_file(tmp, os.path.join(d, "xref.npy"))
    _write_json(os.path.join(d, "xref.json"), dict(group="xref", build_id=man["build_id"], n_stars=man["n_stars"],
                                                  ucac4=n_named["ucac4"], tyc=n_named["tyc"],
                                                  hip=n_named["hip"], radius_arcsec=XREF_RADIUS_ARCSEC,
                                                  dmag=XREF_DMAG, created=time.strftime("%Y-%m-%d %H:%M:%S")))
    man["groups"] = [g for g in ["core"] + list(GROUPS) if g == "core" or g in man.get("groups", []) or g == "xref"]
    _write_json(os.path.join(d, "catalog.json"), man)
    if found and pm_epoch_wanted:                                # epoch proper motions from the same zone files
        rows = np.concatenate([f[0] for f in found])
        nums = np.concatenate([f[1] for f in found])
        recs = np.concatenate([f[2] for f in found])
        last = ucac[rows] == nums                              # a later zone may have matched the star better
        counts = choose_pm(d, rows[last], recs[last], log=log)
        man = _manifest(d)
        man["data_version"] = "2.1"
        man["pm_epoch"] = dict(counts, date=time.strftime("%Y-%m-%d"), min_years=EPOCH_MIN_YEARS, method=EPOCH_METHOD)
        _write_json(os.path.join(d, "catalog.json"), man)
        log(f"   epoch proper motions: {sum(counts['replaced'].values())} replaced (old kind: {counts['replaced']}), "
            f"{counts['kept']} kept their UCAC5/UCAC4 motion (smaller error)")
    try:
        os.remove(ck)
    except OSError:
        pass
    log(f"   xref: UCAC4 for {n_named['ucac4'] / 1e6:.1f} M stars, TYC {n_named['tyc']}, HIP {n_named['hip']}")
    return status(d)


def _rows_of_ids(d, id_sets):
    """For each array of Gaia source_ids: (rows, ids) of those in catalog d, by a block scan of the core (no sort of
    all source_ids: 8 bytes per star twice, ~8 GB at G 18.7)."""
    core = np.load(os.path.join(d, "core.npy"), mmap_mode="r")
    keys = [np.unique(ids) for ids in id_sets]
    out = [([], []) for _ in keys]
    for i in range(0, len(core), XREF_BLOCK):
        sid = np.array(core["source_id"][i:i + XREF_BLOCK])
        for k, u in enumerate(keys):
            if len(u):
                p = np.minimum(np.searchsorted(u, sid), len(u) - 1)
                hit = np.where(u[p] == sid)[0]
                out[k][0].append(i + hit)
                out[k][1].append(sid[hit])
    core = None
    return [(np.concatenate(r) if r else np.zeros(0, np.int64), np.concatenate(v) if v else np.zeros(0, np.int64))
            for r, v in out]


def _xref_checkpoint(path, build_id):
    """The arrays of an earlier, interrupted build_xref of the same core (build_id), else {}."""
    try:
        with np.load(path) as z:
            if str(z["build_id"]) != build_id:
                return {}
            return {k: z[k] for k in z.files if k != "build_id"}
    except (OSError, KeyError, ValueError):
        return {}


def _save_xref_checkpoint(path, build_id, arrays):
    tmp = path + ".tmp.npz"
    np.savez(tmp, build_id=np.array(build_id), **arrays)
    os.replace(tmp, path)


# ----------------------------------------------------------------------------------------------- data version
def data_version(d):
    """'2.1' / '2.0' for a format-2 catalog (catalog.json 'data_version', else '2.1' when it has the epoch proper
    motions, pm_epoch), '1' for the old format, '' when d holds no catalog."""
    if is_format2(d):
        man = _manifest(d)
        return str(man.get("data_version") or ("2.1" if man.get("pm_epoch") else "2.0"))
    try:
        from pysyzygos import gaia_local as GL
        return "1" if GL.status(d).get("complete") else ""
    except Exception:
        return ""


def update_available(d):
    """The newer published data version for format-2 catalog d (a ready-made limit), or None."""
    if not is_format2(d) or not is_dr3(d):                   # the published data versions are DR3 catalogs
        return None
    latest = DATA_LATEST.get(float(_manifest(d)["gmax"]))
    v = data_version(d)
    return latest if latest and tuple(map(int, v.split("."))) < tuple(map(int, latest.split("."))) else None


def update(d, keep_archive=False, log=print, files=None, mirror_list=None):
    """Bring format-2 catalog d to the published data version: the core and the parts that changed are downloaded
    into <d>.new (with the parts d has, and xref), unchanged parts (extras) are copied over, then <d>.new is swapped in
    (the old one -> <d>.old, returned). A partial <d>.new resumes. files / mirror_list: as fetch (tests)."""
    from pysyzygos import gaia_local as GL
    new = staging_dir(d)
    gmax = float(_manifest(d)["gmax"])
    have = groups_present(d)[1:]
    want = sorted(set(have) | {"xref"})
    copy = [g for g in want if g in UNCHANGED.get(DATA_LATEST.get(gmax), ()) and g in have]
    log(f"   update {d} to data version {DATA_LATEST.get(gmax)}: download core + {', '.join(g for g in want if g not in copy)}"
        + (f", keep {', '.join(copy)}" if copy else ""))
    if not is_format2(new):
        fetch(new, gmax, [g for g in want if g not in copy], keep_archive, files=files, mirror_list=mirror_list)
    for g in copy:
        if not group_ok(new, g):
            for f in _group_files(g):
                shutil.copy2(os.path.join(d, f), os.path.join(new, f + ".tmp"))
                GL.replace_file(os.path.join(new, f + ".tmp"), os.path.join(new, f))
            man = _manifest(new)
            man["groups"] = sorted(set(man.get("groups", [])) | {g})
            _write_json(os.path.join(new, "catalog.json"), man)
    if not group_ok(new, "xref") or (copy and not all(group_ok(new, g) for g in copy)):
        raise RuntimeError(f"{new} is not complete: run the update again to resume")
    return swap_in(d)


UNCHANGED = {"2.1": ("extras",)}                              # parts the same as in the previous data version


# ----------------------------------------------------------------------------------------------- folder state
def _manifest(d):
    with open(os.path.join(d, "catalog.json")) as f:
        return json.load(f)


def is_format2(d):
    try:
        return _manifest(d).get("format") == FORMAT and os.path.isfile(os.path.join(d, "core.npy"))
    except (OSError, ValueError):
        return False


def group_ok(d, g, man=None):
    """Is the optional group g present and from the same build as the core?"""
    man = man or _manifest(d)
    try:
        with open(os.path.join(d, f"{g}.json")) as f:
            m = json.load(f)
    except (OSError, ValueError):
        return False
    return (m.get("build_id") == man.get("build_id") and m.get("n_stars") == man.get("n_stars")
            and os.path.isfile(os.path.join(d, f"{g}.npy")))


def build_steps(d, xmatch=True, xref=True):
    """The steps of a catalog build as [(step, 'done' | 'pending' | 'skipped', detail)]: the stars from ESA's files,
    the proper motions of the 2-parameter stars (CDS XMatch: UCAC5/UCAC4), the star names (xref: UCAC4 zone files
    from CDS or its CfA mirror, Tycho-2/Hipparcos from ESA's Gaia archive). For the GUI and the build's last lines."""
    dr4 = not is_dr3(d) if is_format2(d) else _build_release(d) == "dr4"
    if dr4:                                                       # EXPERIMENTAL: no UCAC pm step (DR3 only)
        xmatch = False
    if not is_format2(d):
        s = status(d)
        detail = f"{s['done']} of {s['total']} ESA files" if s.get("total") else ""
        return [("stars from ESA's Gaia files", "pending", detail),
                ("proper motions of the non-single stars (ESA's NSS tables, DR4 known issue)", "pending", "")
                if dr4 else ("proper motions of the 2-parameter stars", "pending" if xmatch else "skipped", "CDS XMatch"),
                ("star names (UCAC4 / Tycho-2 / HIP)", "pending" if xref else "skipped", "")]
    man = _manifest(d)
    pm = man.get("pm_xmatch") or {}
    have_x = "xref" in groups_present(d)
    steps = [("stars from ESA's Gaia files", "done", f"{man.get('n_stars', 0) / 1e6:.1f} M stars")]
    if pm:
        steps.append(("proper motions of the 2-parameter stars", "done",
                      f"{pm.get('ucac5', 0) + pm.get('ucac4', 0):,} of {pm.get('two_param', 0):,} from UCAC5/UCAC4"))
    else:
        steps.append(("proper motions of the 2-parameter stars", "pending" if xmatch else "skipped",
                      "CDS XMatch, else the UCAC5/UCAC4 zone files (CDS or its CfA mirror)"))
    steps.append(("star names (UCAC4 / Tycho-2 / HIP)", "done" if have_x else "pending" if xref else "skipped",
                  (_xref_dr4_text(man) if have_x and dr4 else "") if have_x else
                  "via ESA's dr3_neighbourhood and a DR3 catalog's names (catalog xref)" if dr4 else
                  "needs the UCAC4 zone files (CDS or its CfA mirror) and ESA's Gaia archive"))
    if dr4:                                                       # instead of UCAC: ESA's own NSS tables
        nf = man.get("nss_fix") or {}
        steps[1] = ("proper motions of the non-single stars (ESA's NSS tables, DR4 known issue)",
                    "done" if nf else "pending",
                    f"{nf.get('filled', 0):,} of {nf.get('wanted', 0):,}" if nf else
                    "running, or stopped: then build again (Retry) to finish it")
    return steps


def _xref_dr4_text(man):
    x = man.get("xref_dr4") or {}
    return (f"via {x.get('dr3_catalog', 'DR3')}: UCAC4 {x.get('ucac4', 0):,}, TYC {x.get('tyc', 0):,}, "
            f"HIP {x.get('hip', 0):,}") if x else ""


def _build_release(d):
    """The release of a build in progress in d ('dr3' when unknown)."""
    try:
        with open(os.path.join(d, "build.json")) as f:
            return json.load(f).get("release", "dr3")
    except (OSError, ValueError):
        return "dr3"


def groups_present(d):
    man = _manifest(d)
    return ["core"] + [g for g in GROUPS if group_ok(d, g, man)]


def group_bytes(d, g):
    return sum(os.path.getsize(os.path.join(d, f)) for f in (
        ("core.npy", "offsets.npy", "hpm.npy") if g == "core" else (f"{g}.npy",)) if os.path.isfile(os.path.join(d, f)))


def status(d):
    """As gaia_local.status: total/done (1/1 when complete), gb, complete, gmax; plus format, n_stars, groups."""
    if is_format2(d):
        man = _manifest(d)
        gs = groups_present(d)
        return dict(total=1, done=1, gb=sum(group_bytes(d, g) for g in gs) / 1e9, complete=True, gmax=man["gmax"],
                    format=FORMAT, n_stars=man["n_stars"], groups=gs, pm_xmatch=man.get("pm_xmatch"),
                    release=release_of(man), ref_epoch=epoch_of(man), partial_sky=bool(man.get("partial_sky")))
    b = os.path.join(d, "build.json")
    if os.path.isfile(b):
        bj = json.load(open(b))
        parts = os.path.join(d, "parts")
        have = {f for f in os.listdir(parts) if f.endswith(".npy")} if os.path.isdir(parts) else set()
        done = sum((stem(n) + ".npy") in have for n in bj["files"])
        return dict(total=len(bj["files"]), done=done, gb=0.0, complete=False, gmax=bj["gmax"], format=FORMAT,
                    groups=[])
    return dict(total=0, done=0, gb=0.0, complete=False, format=FORMAT, groups=[])


OFF = ".off"                                                    # a switched-off part: its files renamed, not deleted


def remove_group(d, g):
    """Delete an optional part (also a switched-off one)."""
    if g == "core" or g not in GROUPS:
        raise ValueError(f"only optional parts can be removed: {', '.join(GROUPS)}")
    for f in (f"{g}.npy", f"{g}.json", f"{g}.npy{OFF}", f"{g}.json{OFF}"):
        p = os.path.join(d, f)
        if os.path.exists(p):
            os.remove(p)
    man = _manifest(d)
    man["groups"] = [x for x in man.get("groups", []) if x != g]
    _write_json(os.path.join(d, "catalog.json"), man)


def disabled_groups(d):
    """Optional parts switched off (files kept as <part>.npy.off)."""
    return [g for g in GROUPS if os.path.isfile(os.path.join(d, f"{g}.npy{OFF}"))]


def disable_group(d, g):
    """Switch an optional part off without deleting it: its files are renamed (<part>.npy.off), so it is not used and
    enable_group brings it back at once. No-op if it is not there."""
    from pysyzygos import gaia_local as GL
    if g == "core" or g not in GROUPS:
        raise ValueError(f"only optional parts can be switched off: {', '.join(GROUPS)}")
    for f in (f"{g}.npy", f"{g}.json"):
        p = os.path.join(d, f)
        if os.path.exists(p):
            GL.replace_file(p, p + OFF)                         # retried on Windows while a map is open
    man = _manifest(d)
    man["groups"] = [x for x in man.get("groups", []) if x != g]
    _write_json(os.path.join(d, "catalog.json"), man)


def enable_group(d, g):
    """Switch a switched-off part on again (rename back). True if it is in use afterwards."""
    from pysyzygos import gaia_local as GL
    for f in (f"{g}.npy", f"{g}.json"):
        p = os.path.join(d, f)
        if os.path.exists(p + OFF) and not os.path.exists(p):
            GL.replace_file(p + OFF, p)
    if not group_ok(d, g):
        return False
    man = _manifest(d)
    man["groups"] = [x for x in ["core"] + list(GROUPS) if x == "core" or x in man.get("groups", []) or x == g]
    _write_json(os.path.join(d, "catalog.json"), man)
    return True


# ----------------------------------------------------------------------------------------------- read side
def _use_supplement():
    from pysyzygos import gaia_local as GL
    return GL.use_supplement()


class StarCatalog:
    """Read side of a format-2 catalog: the methods of gaia_local.LocalGaia (cone, corridor_stars, high_pm, gmax) and of
    its BrightIndex (near_path), on one memory-mapped core. supplement (default: gaia_local.use_supplement()): also the
    high-RUWE and 2-parameter stars (flagged by kind); off: kind 0 only. bright (default: brightstars.enabled()): the
    release's bright-star add-on (brightstars.py: source_id -HIP, kind 6) in near_path, corridor_stars and cone, in place
    of the Gaia entries it replaces; frame and rows (row numbers of the core) stay Gaia's."""

    def __init__(self, d, supplement=None, allow_partial=False, bright=None):
        self.dir = d
        self.man = _manifest(d)
        self.gmax = float(self.man["gmax"])
        self.release, self.epoch = release_of(self.man), epoch_of(self.man)
        from pysyzygos import corridor
        corridor.set_catalog(self.release, self.epoch)          # every propagation of this process from its epoch
        from pysyzygos import nssorbits
        nssorbits.use(d, self.epoch)                              # DR4: binary-star orbits (nss.npy), if built
        self.sup = _use_supplement() if supplement is None else bool(supplement)
        self.offsets = np.load(os.path.join(d, "offsets.npy"))
        self.core = np.load(os.path.join(d, "core.npy"), mmap_mode="r")
        self.hpm_rows = np.load(os.path.join(d, "hpm.npy"))
        self.groups = {g: np.load(os.path.join(d, f"{g}.npy"), mmap_mode="r") for g in GROUPS if group_ok(d, g, self.man)}
        self.quality = self.groups.get("quality")
        self.extras = self.groups.get("extras")
        self.xref = self.groups.get("xref")
        self.stars = self.core                                   # (BrightIndex users test len(index.stars))
        from pysyzygos import brightstars
        use = brightstars.enabled() if bright is None else bool(bright)
        self.bright = brightstars.load(self.release) if use else brightstars.load("")[:0]
        self._bright_u = corridor._unit(self.bright["ra"], self.bright["dec"]) if len(self.bright) else None
        self._replaced = np.sort(self.bright["replaces"][self.bright["replaces"] != 0])

    # rows -------------------------------------------------------------------------------------
    def _cell_rows(self, cells, cap=None):
        """Row indices of these cells, G <= cap (each cell is sorted by G: only its bright end is read)."""
        cells = np.asarray(cells, np.int64)
        lo, hi = self.offsets[cells], self.offsets[cells + 1]
        keep = hi > lo
        lo, hi = lo[keep], hi[keep]
        if cap is not None and cap < self.gmax:
            g, lim = self.core["g"], int(math.floor(cap * 1000.0 + 1e-6))
            hi = np.array([a + np.searchsorted(g[a:b], lim, "right") for a, b in zip(lo, hi)], np.int64)
        if not len(lo):
            return np.empty(0, np.int64)
        n = hi - lo
        return np.repeat(lo - np.concatenate([[0], np.cumsum(n)[:-1]]), n) + np.arange(int(n.sum()))

    def rows(self, idx):
        """ROWS (structured) of the row indices idx (sorted), without the stars the supplement switch leaves out."""
        idx = np.asarray(idx, np.int64)
        c = np.asarray(self.core[idx])
        if not self.sup and len(c):
            m = kind_of(c["flags"]) == KIND_MAIN
            idx, c = idx[m], c[m]
        out = np.zeros(len(c), ROWS)
        out["ra"], out["dec"] = decode(np.searchsorted(self.offsets, idx, side="right") - 1, c["dra"], c["ddec"])
        for k in ("source_id", "parallax", "pmra", "pmdec"):
            out[k] = c[k]
        out["phot_g_mean_mag"] = _mag(c["g"])
        out["kind"] = kind_of(c["flags"])
        out["ruwe"] = np.asarray(self.quality["ruwe"][idx], float) if self.quality is not None else np.nan
        return out, idx, c

    def frame(self, idx, full=False):
        """DataFrame like gaia_local._frame (COLS, star_kind, ruwe, pos_err, pm_err); full: also the quality columns
        (Gaia's names, as the online check: ruwe, the errors and correlations, non_single_star, ipd_frac_multi_peak,
        duplicated_source) and the extras (phot_bp_mean_mag, phot_rp_mean_mag, radial_velocity, ...)."""
        import pandas as pd
        r, idx, c = self.rows(idx)
        df = pd.DataFrame({k: r[k].astype(np.float64) if k != "source_id" else r[k] for k in
                           ("source_id", "ra", "dec", "parallax", "pmra", "pmdec", "phot_g_mean_mag")})
        df["star_kind"] = r["kind"].astype(np.int64)
        df["ruwe"] = r["ruwe"].astype(np.float64)
        q = np.asarray(self.quality[idx]) if self.quality is not None else None
        df["pos_err"] = np.maximum(q["ra_error"], q["dec_error"]).astype(np.float64) if q is not None else np.nan
        two_p_pm = np.isin(r["kind"], KINDS_2P_PM)
        if self.release != RELEASE:                      # DR4: Gaia's own pm error for high-RUWE stars too (their
            two_p_pm |= r["kind"] == KIND_RUWE           # sigma: gaia_local.star_sigma_mas)
        df["pm_err"] = (np.where(two_p_pm, np.maximum(q["pmra_error"], q["pmdec_error"]), np.nan).astype(np.float64)
                        if q is not None else np.nan)
        if self.release != RELEASE and self.extras is not None and not full:
            # DR4: the catalog's own radial velocities (extras) for the perspective acceleration (corridor
            # propagate_exact); DR3 catalogs use starrv's table of DR3 ids instead
            df["radial_velocity"] = np.asarray(self.extras["rv"][idx], np.float64)
        if full:
            df["duplicated_source"] = (c["flags"] & FLAG_DUP) > 0
            if q is not None:
                for k in ERR_COLS:
                    df[k] = q[k].astype(np.float64)
                for k in CORR_COLS:
                    df[k] = _uncorr(q[k])
                df["non_single_star"] = q["nss"].astype(np.int64)
                df["ipd_frac_multi_peak"] = q["multi_peak"].astype(np.int64)
            else:
                df["non_single_star"] = ((c["flags"] & FLAG_NSS) > 0).astype(np.int64)
            if self.xref is not None:
                x = np.asarray(self.xref[idx])
                df["ucac4"] = [ucac4_name(v) for v in x["ucac4"]]
                df["tyc"] = [tyc_name(v) for v in x["tyc"]]
                df["hip"] = [str(int(v)) if v else "" for v in x["hip"]]
            if self.extras is not None:
                e = np.asarray(self.extras[idx])
                df["phot_bp_mean_mag"], df["phot_rp_mean_mag"] = _mag(e["bp"]), _mag(e["rp"])
                for k, src in (("radial_velocity", "rv"), ("radial_velocity_error", "rv_error"), ("teff_gspphot", "teff")):
                    df[k] = e[src].astype(np.float64)
        return df

    # lookups (the interfaces of LocalGaia and BrightIndex) ---------------------------------------
    def _path_rows(self, U, w_deg, cap, sample_deg=None):
        from pysyzygos.corridor import _radec, _unit
        from pysyzygos.gaia_local import cells_near, near_path_mask
        if len(U) == 0:
            return np.empty(0, np.int64)
        w_deg = np.broadcast_to(np.asarray(w_deg, float), (len(U),))
        ang = np.degrees(np.arccos(np.clip(np.sum(U[:-1] * U[1:], axis=1), -1, 1)))
        cum = np.concatenate(([0.0], np.cumsum(ang)))
        pick = np.unique(np.concatenate((np.searchsorted(cum, np.arange(0, cum[-1], sample_deg or CELL / 5)),
                                         [len(U) - 1])))
        ra, dec = _radec(U[pick])
        cells = cells_near(ra, dec, 1.5 * float(np.max(w_deg)) + CELL / 5, CELL)
        idx = self._cell_rows(cells, cap)
        if not len(idx):
            return idx
        c = np.asarray(self.core[idx][["dra", "ddec"]])
        r, d = decode(np.searchsorted(self.offsets, idx, side="right") - 1, c["dra"], c["ddec"])
        return idx[near_path_mask(_unit(r, d), U, w_deg)]

    # the bright-star add-on
    def _bright_near(self, U, w_deg, cap):
        """The add-on's stars near the path U (0.05 deg wider: some move by arcseconds a year), G <= cap."""
        a = self.bright
        if not len(a) or not len(U):
            return a[:0]
        from pysyzygos.gaia_local import near_path_mask
        keep = near_path_mask(self._bright_u, U, np.broadcast_to(np.asarray(w_deg, float), (len(U),)) + 0.05)
        return a[keep & ((a["g"] <= cap + 1e-6) if cap is not None else True)]

    def _with_bright(self, df, add):
        """A frame without the replaced Gaia entries, plus the add-on's rows add."""
        if len(self._replaced) and len(df):
            df = df[~np.isin(df["source_id"].to_numpy(np.int64), self._replaced)]
        if len(add):
            import pandas as pd
            from pysyzygos import brightstars
            b = brightstars.frame(add, list(df.columns))
            df = pd.concat([df, b], ignore_index=True) if len(df) else b
        return df.reset_index(drop=True)

    def near_path(self, U, w_deg, mag_cap=None, sample_deg=None):
        """As BrightIndex.near_path: ROWS within w_deg of the path U (a superset; the scan does the exact test)."""
        from pysyzygos import brightstars
        idx = np.empty(0, np.int64) if brightstars.only() else self._path_rows(U, w_deg, mag_cap, sample_deg)
        r = self.rows(idx)[0]
        if len(self.bright):
            if len(r) and len(self._replaced):
                r = r[~np.isin(r["source_id"], self._replaced)]
            add = self._bright_near(U, w_deg, mag_cap)
            if len(add):
                r = np.concatenate((r, brightstars.rows(add, ROWS)))
        return r

    def high_pm(self):
        return self.rows(self.hpm_rows)[0]

    def corridor_stars(self, plan, include_high_pm=True, chunk_deg=0.05):
        """As LocalGaia.corridor_stars: stars (G <= the plan's mag cap) near its path, plus the fast movers."""
        path = plan["path"]
        U, D = path["u"], path["delta_km"]
        w = np.degrees(plan["margin_km"] / D) + plan["pad_arcsec"] / 3600.0
        cap = plan["mag_cap"]
        if cap > self.gmax + 1e-9:
            print(f"{plan['target']}: magnitude cap {cap:.1f} is fainter than the local catalog (G <= {self.gmax:g}); "
                  f"using {self.gmax:g}")
        idx = self._path_rows(U, w, cap)
        if include_high_pm and len(self.hpm_rows):
            h = self.hpm_rows[_mag(self.core["g"][self.hpm_rows]) <= cap + 1e-9]
            idx = np.union1d(idx, h)
        df = self.frame(idx).drop_duplicates("source_id").reset_index(drop=True)
        return self._with_bright(df, self._bright_near(U, w, cap)) if len(self.bright) else df

    def names(self, source_id, ra_deg, dec_deg, radius_arcsec=60.0):
        """{'star_ucac4': '573-029535', 'star_tyc': '...', 'star_hip': '...'} of a star found by its source_id near
        ra/dec (the event's direction: within a minute of arc of Gaia's 2016 place for all but the fastest stars);
        {} without the xref part or when the star is not found."""
        if self.xref is None:
            return {}
        df = self.cone(ra_deg, dec_deg, radius_arcsec / 3600.0)
        me = df[df["source_id"].astype("int64") == int(source_id)] if len(df) else df
        if not len(me):
            return {}
        m = me.iloc[0]
        return dict(star_ucac4=m["ucac4"], star_tyc=m["tyc"], star_hip=m["hip"])

    def cone(self, ra_deg, dec_deg, radius_deg, mag_cap=None):
        """As LocalGaia.cone, with all columns there are (frame full=True)."""
        from pysyzygos.corridor import _unit
        from pysyzygos.gaia_local import cells_near
        idx = self._cell_rows(cells_near([ra_deg], [dec_deg], [radius_deg], CELL), mag_cap)
        if len(idx):
            c = np.asarray(self.core[idx][["dra", "ddec"]])
            r, d = decode(np.searchsorted(self.offsets, idx, side="right") - 1, c["dra"], c["ddec"])
            idx = idx[_unit(r, d) @ _unit(ra_deg, dec_deg) >= math.cos(math.radians(radius_deg))]
        df = self.frame(idx, full=True)
        if not len(self.bright):
            return df
        a = self.bright
        m = self._bright_u @ _unit(ra_deg, dec_deg) >= math.cos(math.radians(radius_deg))
        return self._with_bright(df, a[m & ((a["g"] <= mag_cap) if mag_cap is not None else True)])


# ----------------------------------------------------------------------------------------------- Zenodo
def stem_of(gmax, release=RELEASE):
    """The archives' file stem of a limit: the known one, else gaia_dr3_g<G>_v2 with '_' for '.' (as pack writes it);
    a Gaia DR4 catalog: gaia_dr4_g<G>_v1."""
    if release != RELEASE:
        return f"gaia_{release.replace('Gaia ', '').lower()}_g{float(gmax):g}_v1".replace(".", "_")
    return ZENODO_STEM.get(float(gmax)) or f"gaia_dr3_g{float(gmax):g}_v2".replace(".", "_")


def archive_name(gmax, group):
    return f"{stem_of(gmax)}_{group}.tar.xz"


ARCHIVE_PATTERN = r"gaia_dr3_g(\d+(?:_\d+)?)_v2_(core|quality|extras|xref)\.tar\.xz"


def ready_made(online=True, listing=None, mirror_list=None):
    """The ready-made catalogs: {gmax: {group: {"size": bytes or None, "zenodo": bool|None, "mirrors": [host]}}}.
    Offline: the known limits (ZENODO_STEM) with the sizes stored in ARCHIVE_SHA256 (None: unknown, availability
    None). Online: the newest Zenodo version's files (one request; also limits this version does not know, by
    ARCHIVE_PATTERN) and each mirror per known archive (a mirror folder cannot be listed). listing: [(name, size)]
    stands in for Zenodo's file list, mirror_list for mirrors() (tests). Raises OSError when Zenodo does not answer
    (the mirrors are still asked first only when online)."""
    import re
    out = {}
    for g in ZENODO_STEM:
        out[g] = {p: dict(size=(ARCHIVE_SHA256.get(archive_name(g, p)) or (None,))[0],
                          zenodo=None, mirrors=[]) for p in ["core"] + list(GROUPS)}
    if not online:
        return out
    if listing is None:
        import requests
        from pysyzygos import gaia_local as GL
        r = requests.get(GL.ZENODO_API, timeout=60)
        r.raise_for_status()
        listing = [(f["key"], f["size"]) for f in r.json()["files"]]
    names = dict(listing)
    for name, size in listing:
        m = re.fullmatch(ARCHIVE_PATTERN, name)
        if m:
            g = float(m.group(1).replace("_", "."))
            out.setdefault(g, {p: dict(size=None, zenodo=False, mirrors=[]) for p in ["core"] + list(GROUPS)})
    for g, parts in out.items():
        for p, e in parts.items():
            name = archive_name(g, p)
            e["zenodo"] = name in names and name + ".sha256" in names
            if e["zenodo"]:
                e["size"] = names[name]
            for mirror in (mirrors() if mirror_list is None else mirror_list):
                size = _remote_size(mirror + name, timeout=30)
                if size:
                    e["mirrors"].append(mirror.split("/")[2] if "://" in mirror else mirror)
                    e["size"] = e["size"] or size
    return dict(sorted(out.items()))


GROUP_FILES = {"core": ("catalog.json", "offsets.npy", "core.npy", "hpm.npy")}


def _group_files(g):
    return GROUP_FILES.get(g, (f"{g}.json", f"{g}.npy"))


def pack(d, out_folder, groups=None, xz_threads=0):
    """The Zenodo archives of catalog d: <stem>_<group>.tar.xz (+ .sha256) per group, top folder <stem>. Uses xz with
    threads where installed (-T0), else Python's lzma. Returns the archive paths."""
    import tarfile, hashlib
    man = _manifest(d)
    stem = stem_of(man["gmax"], release_of(man))
    os.makedirs(out_folder, exist_ok=True)
    out = []
    for g in groups or groups_present(d):
        tar = os.path.join(out_folder, f"{stem}_{g}.tar")
        with tarfile.open(tar, "w") as tf:
            for f in _group_files(g):
                tf.add(os.path.join(d, f), arcname=f"{stem}/{f}")
        xz = tar + ".xz"
        if shutil.which("xz"):
            subprocess.run(["xz", f"-T{xz_threads}", "-6", "-f", tar], check=True)
        else:
            import lzma
            with open(tar, "rb") as src, lzma.open(xz, "wb", preset=6) as dst:
                shutil.copyfileobj(src, dst, 1 << 22)
            os.remove(tar)
        h = hashlib.sha256()
        with open(xz, "rb") as f:
            for blk in iter(lambda: f.read(1 << 22), b""):
                h.update(blk)
        with open(xz + ".sha256", "w") as f:
            f.write(f"{h.hexdigest()}  {os.path.basename(xz)}\n")
        print(f"   {os.path.basename(xz)}: {os.path.getsize(xz) / 1e9:.2f} GB", flush=True)
        out.append(xz)
    return out


MIRROR_INDEX = "catalogs.json"          # in the mirror's root: one entry per published catalog folder
MIRROR_ENTRY = "catalog_release.json"   # in each published folder: that catalog's entry


def publish(d, root, groups=None, work=os.path.join("release", "catalog_publish"), log=print):
    """Put catalog d on the mirror through its locally synced copy `root` (the folder the Nextcloud client syncs,
    e.g. ~/BNLBox/ZENODO-MIRROR-GAIA, holding catalog_v2.1/ and world-prescreens/): pack the parts (pack: <stem>_<part>
    .tar.xz + .sha256) in `work` (local, not synced), then move them into root/<folder>/ under hidden names first (the
    sync client skips hidden files) and rename (os.replace), then write <folder>/catalog_release.json and merge the
    entry into root/catalogs.json (each folder once; the newest wins). Folder: catalog_<release>_<created date>, e.g.
    catalog_dr4_2026-12-02: a new folder per build, files never replaced in place (a client checks the checksums it
    read). Refused: an incomplete catalog, a partial sky (--max-files test builds), a DR4 build without its NSS step,
    a folder of that name holding another build. Returns the folder path."""
    import hashlib
    if not is_format2(d):
        raise SystemExit(f"{d}: not a complete format-2 catalog")
    man = _manifest(d)
    rel = release_of(man)
    if man.get("partial_sky"):
        raise SystemExit(f"{d} covers only part of the sky (a test build): not for the mirror")
    if rel != RELEASE and not man.get("nss_fix"):
        raise SystemExit(f"{d}: the DR4 build's last step (NSS proper motions) is missing: build again to finish it")
    if not os.path.isdir(root):
        raise SystemExit(f"{root}: no such folder (the mirror's synced copy)")
    groups = list(groups or groups_present(d))
    folder = f"catalog_{rel.replace('Gaia ', '').lower()}_{str(man.get('created', ''))[:10] or time.strftime('%Y-%m-%d')}"
    dest = os.path.join(root, folder)
    entry_path = os.path.join(dest, MIRROR_ENTRY)
    if os.path.isfile(entry_path):
        old = json.load(open(entry_path))
        if old.get("build_id") != man.get("build_id"):
            raise SystemExit(f"{dest} holds another build ({old.get('build_id')}); files are never replaced in "
                             f"place: withdraw it first or publish under another date")
    os.makedirs(dest, exist_ok=True)
    stem = stem_of(man["gmax"], rel)
    log(f"   packing {d} ({rel}, G <= {man['gmax']:g}, {man['n_stars'] / 1e6:.1f} M stars): {', '.join(groups)}")
    files = []
    for g in groups:
        name = f"{stem}_{g}.tar.xz"
        final = os.path.join(dest, name)
        if os.path.isfile(final) and os.path.isfile(final + ".sha256"):
            sha = open(final + ".sha256").read().split()[0]
            log(f"   {name}: already on the mirror")
        else:
            xz = pack(d, work, [g])[0]
            sha = open(xz + ".sha256").read().split()[0]
            for src, dst in ((xz, final), (xz + ".sha256", final + ".sha256")):
                tmp = os.path.join(dest, "." + os.path.basename(dst) + ".copying")
                shutil.copyfile(src, tmp)
                os.replace(tmp, dst)
                os.remove(src)
        files.append(dict(part=g, archive=name, bytes=os.path.getsize(final), sha256=sha))
    entry = dict(folder=folder, release=rel, ref_epoch=epoch_of(man), gmax=float(man["gmax"]), n_stars=man["n_stars"],
                 build_id=man.get("build_id"), created=man.get("created"), stem=stem, parts=files,
                 experimental=rel != RELEASE, nss_fix=man.get("nss_fix", {}).get("filled") if man.get("nss_fix") else None,
                 published=time.strftime("%Y-%m-%d %H:%M:%S"), version=__version__)
    _write_json(entry_path, entry)
    idx_path = os.path.join(root, MIRROR_INDEX)
    try:
        idx = json.load(open(idx_path))
    except (OSError, ValueError):
        idx = {"catalogs": []}
    idx["catalogs"] = [e for e in idx.get("catalogs", []) if e.get("folder") != folder] + [entry]
    idx["updated"] = entry["published"]
    _write_json(idx_path, idx)
    gb = sum(f["bytes"] for f in files) / 1e9
    log(f"   published {folder}/ ({gb:.2f} GB in {len(files)} archives) and {MIRROR_INDEX}; the sync client uploads "
        f"them (check that it has finished before announcing)")
    return dest


def synced_root():
    """The mirror's synced folder from the pre-screen manager's settings (prescreen_manager.json share_dir =
    <root>/world-prescreens: its parent), or None."""
    try:
        with open("prescreen_manager.json", encoding="utf-8") as fh:
            st = json.load(fh)
        share = (st.get("settings") or st).get("share_dir")
    except (OSError, ValueError, AttributeError):
        return None
    return os.path.dirname(os.path.normpath(os.path.expanduser(share))) if share else None


def mirrors():
    """Mirror folders of the catalog archives: env PYSYZYGOS_CATALOG_MIRROR (comma-separated) first, then urls.py."""
    env = [m.strip() for m in os.environ.get("PYSYZYGOS_CATALOG_MIRROR", "").split(",") if m.strip()]
    return [m if m.endswith("/") else m + "/" for m in env + list(getattr(U, "URL_CATALOG_MIRRORS", []))]


def _remote_size(url, timeout=90):                              # a busy Nextcloud took 23 s to start (2026-10-17)
    """Size of a remote file (bytes) from a 1-byte range request, or None (also: file:// paths)."""
    if url.startswith("file://"):
        p = url[len("file://"):]
        return os.path.getsize(p) if os.path.isfile(p) else None
    import requests
    try:
        with requests.get(url, headers={"Range": "bytes=0-0"}, stream=True, timeout=timeout) as r:
            if r.status_code == 206 and "/" in r.headers.get("Content-Range", ""):
                return int(r.headers["Content-Range"].rsplit("/", 1)[1])
            if r.status_code == 200 and r.headers.get("Content-Length"):
                return int(r.headers["Content-Length"])
    except (requests.RequestException, ValueError):
        pass
    return None


def _probe(url, nbytes=4 << 20, timeout=45):
    """Download speed of a source (bytes/s) from its first nbytes; 0 when it does not answer."""
    if url.startswith("file://"):
        return float("inf") if os.path.isfile(url[len("file://"):]) else 0.0
    import requests
    t0, got = time.time(), 0
    try:
        with requests.get(url, headers={"Range": f"bytes=0-{nbytes - 1}"}, stream=True, timeout=timeout) as r:
            if r.status_code not in (200, 206):
                return 0.0
            for c in r.iter_content(1 << 16):
                got += len(c)
                if got >= nbytes or time.time() - t0 > timeout:
                    break
    except requests.RequestException:
        return 0.0
    return got / max(time.time() - t0, 1e-3)


def sources(name, files=None, mirror_list=None):
    """[(label, url, size)] of the places that have this archive, fastest first, and the SHA-256 to expect: the stored
    one (ARCHIVE_SHA256), else Zenodo's .sha256, else the first mirror's. files: {name: (size, url)} stands in for
    Zenodo's listing (tests); mirror_list for mirrors()."""
    from pysyzygos import gaia_local as GL
    found, sha_zen = [], None
    t0 = time.time()
    print(f"   {name}: asking Zenodo ...", flush=True)
    try:
        fl = files if files is not None else GL.zenodo_files(None, name)
        if name in fl:
            found.append(("Zenodo " + GL.ZENODO_DOI, fl[name][1], fl[name][0]))
            if name + ".sha256" in fl:
                sha_zen = _get_text(fl[name + ".sha256"][1]).split()[0].lower()
            print(f"   Zenodo: has it, {fl[name][0] / 1e9:.2f} GB (answer in {time.time() - t0:.0f} s)", flush=True)
    except SystemExit:                                            # not (yet) in the newest Zenodo version
        print(f"   Zenodo: no {name} there (yet; answer in {time.time() - t0:.0f} s); trying the mirrors", flush=True)
    except (OSError, ValueError, KeyError) as e:                  # Zenodo unreachable
        print(f"   Zenodo: no answer ({str(e)[:80]}); trying the mirrors", flush=True)
    for m in (mirrors() if mirror_list is None else mirror_list):
        host = m.split("/")[2] if m.startswith(("http://", "https://")) else "(local folder)"
        t0 = time.time()
        print(f"   asking mirror {host} ... (a busy server can take a minute to answer)", flush=True)
        size = _remote_size(m + name)
        if size:
            found.append((f"mirror {host}", m + name, size))
            print(f"   mirror {host}: has it, {size / 1e9:.2f} GB (answer in {time.time() - t0:.0f} s)", flush=True)
        else:
            print(f"   mirror {host}: no answer or no such file ({time.time() - t0:.0f} s)", flush=True)
    stored = ARCHIVE_SHA256.get(name)
    expect = sha_zen or (stored[1] if stored else None)
    if expect is None:
        for label, url, _ in found:
            if label.startswith("mirror"):
                try:
                    expect = _get_text(url + ".sha256").split()[0].lower()
                    break
                except Exception:
                    continue
    if stored and stored[0] and found:
        found = [f for f in found if f[2] == stored[0] or (sha_zen and sha_zen != stored[1])]
    if len(found) > 1:
        print(f"   {len(found)} sources: measuring their speed (a few MB each) ...", flush=True)
    speed = {url: _probe(url) for _, url, _ in found} if len(found) > 1 else {}
    found.sort(key=lambda f: -speed.get(f[1], 0.0))
    for label, url, _ in found:
        if url in speed:
            print(f"   {label}: {speed[url] / 1e6:.1f} MB/s" if speed[url] != float("inf") else f"   {label}: local",
                  flush=True)
    return found, expect


def fetch(d, gmax=16.0, groups=("quality",), keep_archive=False, files=None, mirror_list=None):
    """Install the ready-made catalog (core) and the optional groups into d: from the fastest of Zenodo and the mirrors
    (sources), resumable (a partial download continues from another source if one fails), SHA-256 checked. A complete
    core is kept; groups already there are skipped. files / mirror_list stand in for Zenodo / mirrors() (tests).
    Returns status(d)."""
    from pysyzygos import gaia_local as GL
    # any limit: the known ones (ZENODO_STEM) and newer ones on Zenodo (ready_made); none there: exit below
    want = (["core"] if not is_format2(d) else []) + [g for g in groups
                                                      if not (is_format2(d) and group_ok(d, g))]
    for g in want:
        name = archive_name(gmax, g)
        found, expect = sources(name, files, mirror_list)
        if not found or not expect:
            sys.exit(f"{name}: not found on Zenodo nor on a mirror (offline?); rerun later, or build from ESA's files "
                     f"(--source esa)")
        _install(d, name, g, found, found[0][2], expect, keep_archive)
    return status(d)


def _install(d, name, g, found, size, expect, keep_archive=False):
    """Download archive `name` (part g) from the first working of found [(label, url, size)] (resumable, the next
    source continues a partial file), check its SHA-256 (expect), unpack it into d, check a part belongs to d's
    core. Shared by fetch (DR3 ready-made) and fetch_published (a catalog listed on the mirror)."""
    from pysyzygos import gaia_local as GL
    archive = os.path.join(os.path.dirname(os.path.abspath(d)), name)
    free = shutil.disk_usage(os.path.dirname(archive)).free
    if free < 2.4 * size:
        sys.exit(f"not enough disk space next to {d}: {2.4 * size / 1e9:.1f} GB needed, {free / 1e9:.1f} GB free")
    print(f"   {name}, {size / 1e9:.2f} GB ({GROUP_TEXT[g]})", flush=True)
    if not os.path.isfile(archive):
        for k, (label, url, _) in enumerate(found):
            have = os.path.getsize(archive + ".part") if os.path.isfile(archive + ".part") else 0
            print(f"   downloading from {label}" + (f", resuming at {have / 1e9:.2f} GB" if have else "")
                  + " (progress every 10 s)", flush=True)
            try:
                GL._fetch_resume(url, size, archive + ".part")
                break
            except Exception as e:                           # this source failed: the next one resumes the .part
                if k == len(found) - 1:
                    raise
                print(f"   {label} failed ({str(e)[:100]}); trying the next source", flush=True)
        print("   checking the SHA-256 ...", flush=True)
        if GL._sha256(archive + ".part") != expect:
            os.remove(archive + ".part")
            sys.exit(f"{name}: SHA-256 mismatch (corrupt download, deleted); rerun to download again")
        GL.replace_file(archive + ".part", archive)
    elif GL._sha256(archive) != expect:
        sys.exit(f"{archive} exists but its SHA-256 does not match; delete it and rerun")
    print(f"   unpacking {name} ...", flush=True)
    GL.unpack_archive(archive, d, need="catalog.json" if g == "core" else f"{g}.json")
    if g != "core" and not group_ok(d, g):
        remove_group(d, g)
        sys.exit(f"{name} does not belong to the catalog in {d} (another build): download the core again")
    if not keep_archive:
        os.remove(archive)
    print(f"   {g}: done ({GROUP_TEXT[g]})", flush=True)


def mirror_roots():
    """The mirrors' root folders (each catalog mirror folder's parent: .../catalog_v2.1/ -> .../), where catalog
    publish puts catalogs.json and the catalog_<release>_<date>/ folders."""
    out = []
    for m in mirrors():
        r = m.rstrip("/").rsplit("/", 1)[0] + "/"
        if r not in out:
            out.append(r)
    return out


def published(roots=None, get=None):
    """The catalogs listed on the mirrors (each root's catalogs.json, written by publish): entries as publish wrote
    them plus 'base' (the folder's address). A mirror that does not answer is skipped. get(url) -> text (tests)."""
    get = get or _get_text
    out, seen = [], set()
    for root in (mirror_roots() if roots is None else roots):
        try:
            idx = json.loads(get(root + MIRROR_INDEX))
        except Exception:
            continue
        for e in idx.get("catalogs", []):
            key = (e.get("folder"), e.get("build_id"))
            if key in seen or not e.get("folder") or not e.get("parts"):
                continue
            seen.add(key)
            out.append(dict(e, base=root + e["folder"] + "/"))
    return sorted(out, key=lambda e: (e.get("release", ""), float(e.get("gmax", 0)), e.get("published", "")))


def choose_published(entries, release, gmax=None):
    """The newest published catalog of this release ('dr4' or 'Gaia DR4') and limit (None: the brightest limit)."""
    rel = release if release.startswith("Gaia ") else "Gaia " + release.upper()
    c = [e for e in entries if e.get("release") == rel and (gmax is None or abs(float(e["gmax"]) - float(gmax)) < 1e-9)]
    if gmax is None and c:
        g0 = min(float(e["gmax"]) for e in c)
        c = [e for e in c if abs(float(e["gmax"]) - g0) < 1e-9]
    return max(c, key=lambda e: e.get("published", "")) if c else None


def fetch_published(d, entry, groups=("quality", "xref"), keep_archive=False, get=None, size_of=None):
    """Install a catalog listed on the mirror (published entry) into d: the core, then the parts in groups that the
    entry has. Each archive is checked first against the list: its .sha256 on the mirror and its size there must match
    (the list can arrive before the archives while the mirror is still uploading), then downloaded, SHA-256 checked
    and unpacked (_install). Returns status(d)."""
    get = get or _get_text
    size_of = size_of or _remote_size
    parts = {p["part"]: p for p in entry["parts"]}
    want = (["core"] if not is_format2(d) else []) + [g for g in groups if g in parts and g != "core"
                                                      and not (is_format2(d) and group_ok(d, g))]
    if entry.get("experimental"):
        print(f"   {entry.get('release')} catalog (EXPERIMENTAL), G <= {float(entry['gmax']):g}, "
              f"{entry.get('n_stars', 0) / 1e6:.1f} M stars, published {entry.get('published', '?')}", flush=True)
    for g in want:
        p = parts[g]
        url = entry["base"] + p["archive"]
        try:
            sha = get(url + ".sha256").split()[0]
        except Exception as e:
            sys.exit(f"{p['archive']}: its checksum file is not on the mirror yet ({str(e)[:80]}); try again later")
        size = size_of(url)
        if sha != p["sha256"] or (size is not None and size != p["bytes"]):
            sys.exit(f"{p['archive']}: the mirror does not hold the listed file yet (still uploading?); try again later")
        _install(d, p["archive"], g, [("mirror", url, p["bytes"])], p["bytes"], p["sha256"], keep_archive)
        if g == "core" and _manifest(d).get("build_id") != entry.get("build_id"):
            sys.exit(f"{d}: the core is another build than the list says; delete {d} and download again")
    return status(d)


def _get_text(url):
    if url.startswith("file://"):
        with open(url[len("file://"):]) as f:
            return f.read()
    import requests
    return requests.get(url, timeout=60).text


def add_group(d, g, keep_archive=False):
    """Add an optional group to catalog d: from Zenodo when d is the published build (same build id), else it needs a
    new build (the ESA build writes every group: rebuild without removing it)."""
    if g not in GROUPS:
        raise ValueError(f"unknown part {g!r}: {', '.join(GROUPS)}")
    if group_ok(d, g):
        print(f"{d}: {g} already there")
        return status(d)
    if g in disabled_groups(d) and enable_group(d, g):           # switched off earlier: back at once
        print(f"{d}: {g} switched on again (its files were kept)")
        return status(d)
    gmax = float(_manifest(d)["gmax"])
    if g == "xref":                                              # from UCAC4 and Gaia's tables: any catalog can build it
        if gmax in ZENODO_STEM:
            try:
                return fetch(d, gmax, (g,), keep_archive)
            except SystemExit as e:                              # not published yet (or offline): build it here
                print(f"   {str(e)[:160]}\n   building it here instead (UCAC4 from CDS, TYC/HIP from the Gaia "
                      f"archive; about an hour)", flush=True)
        return build_xref(d)
    if gmax not in ZENODO_STEM:
        sys.exit(f"{d} was built from ESA's files (G <= {gmax:g}); its {g} part comes only with a new build "
                 f"(pysyzygos catalog build writes all parts)")
    return fetch(d, gmax, (g,), keep_archive)


# ----------------------------------------------------------------------------------------------- upgrade
def staging_dir(d):
    return os.path.normpath(d) + ".new"


def swap_in(d):
    """Move the finished new catalog d.new to d; an old catalog in d goes to d.old (deleted by the caller or the user
    when it is not needed). Returns the old folder or None."""
    from pysyzygos import gaia_local as GL
    new, old = staging_dir(d), os.path.normpath(d) + ".old"
    if not is_format2(new):
        raise RuntimeError(f"{new} holds no finished catalog")
    moved = None
    if os.path.exists(d):
        if os.path.exists(old):
            shutil.rmtree(old)
        GL.replace_file(d, old)
        moved = old
    GL.replace_file(new, d)
    return moved


def main(argv=None):
    from pysyzygos import gaia_local as GL
    d0, g0 = GL.default_dir()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("cmd", choices=["build", "fetch", "add", "remove", "off", "on", "status", "xmatch", "xref",
                                    "pm-epoch", "pack", "publish", "nss"])
    ap.add_argument("group", nargs="?", help="add/remove/off/on: quality or extras (off keeps the files, on uses them "
                                            "again)")
    ap.add_argument("--dir", default=d0 or "gaia_dr3_g16", help="catalog folder (default: config gaia_local_dir)")
    ap.add_argument("--gmax", type=float, default=None,
                    help="build: faintest G (default: config gaia_local_gmax or 16); fetch: 16 (the ready-made one)")
    ap.add_argument("--workers", type=int, default=6, help="build: parallel downloads")
    ap.add_argument("--release", choices=sorted(RELEASES), default="dr3",
                    help="build: dr3 (default) or dr4 (EXPERIMENTAL: Gaia DR4, epoch J2017.5, needs pyarrow)")
    ap.add_argument("--dr3", default=None, help="xref of a DR4 catalog: the DR3 catalog whose star names are taken "
                                                "(default: the smallest complete one with names and a G limit >= it)")
    ap.add_argument("--max-files", type=int, default=None,
                    help="build: only N of ESA's source files, spread over the list (a partial sky, for tests)")
    ap.add_argument("--groups", default="quality", help="fetch: optional parts, comma-separated (quality,extras; "
                                                        "'none' for the core only)")
    ap.add_argument("--no-xmatch", action="store_true", help="build: leave the 2-parameter stars without proper motion")
    ap.add_argument("--xref", action="store_true", help="build: then the star names (UCAC4 / Tycho-2 / Hipparcos) and the "
                    "epoch proper motions, as 'catalog xref' (the GUI's background build)")
    ap.add_argument("--keep-archive", action="store_true")
    ap.add_argument("--mirror", help="fetch/add: another folder address with the archives (as env "
                                     "PYSYZYGOS_CATALOG_MIRROR)")
    ap.add_argument("--out", default="release", help="pack: folder for the archives")
    ap.add_argument("--synced", help="publish: the mirror's locally synced folder (its root, e.g. "
                                     "~/BNLBox/ZENODO-MIRROR-GAIA; default: the parent of the pre-screen "
                                     "manager's share folder)")
    ap.add_argument("--dry-run", action="store_true", help="pm-epoch: count only, write nothing")
    ap.add_argument("--no-pm-epoch", action="store_true", help="xref: leave the proper motions as they are")
    a = ap.parse_args(argv)
    groups = [] if a.groups.strip().lower() in ("", "none", "core") else [g.strip() for g in a.groups.split(",")]
    if a.mirror:
        os.environ["PYSYZYGOS_CATALOG_MIRROR"] = a.mirror
    if a.cmd == "build":
        st = build(a.dir, g0 if a.gmax is None else a.gmax, a.workers, release=a.release, max_files=a.max_files)
        failed = []                                                # each later step on its own: another may work
        if st["complete"] and not is_dr3(a.dir):                  # DR4: no UCAC pm step; names via DR3 ids
            a.no_xmatch = True
            if a.xref and "xref" not in groups_present(a.dir):
                print("star names (xref) via ESA's dr3_neighbourhood ...", flush=True)
                try:
                    from pysyzygos.starcat_dr4 import build_xref_dr4
                    build_xref_dr4(a.dir)
                except (RuntimeError, OSError) as e:
                    failed.append(f"star names: {str(e)[:300]}")
            from pysyzygos import nssorbits
            if not nssorbits.installed(a.dir):                    # binary-star orbits and accelerations (2026-12-11)
                print("non-single stars: orbits and accelerations ...", flush=True)
                try:
                    nssorbits.build_dr4(a.dir, log=functools.partial(print, flush=True))
                except (RuntimeError, OSError) as e:
                    failed.append(f"non-single-star orbits: {str(e)[:300]}")
            dr4_xref, a.xref = a.xref, False                      # not the DR3 name step below
        else:
            dr4_xref = None
        if st["complete"] and not a.no_xmatch and not (_manifest(a.dir).get("pm_xmatch") or {}):
            try:
                xmatch(a.dir)
            except (RuntimeError, OSError) as e:
                failed.append(f"proper motions of the 2-parameter stars: {str(e)[:300]}")
        if st["complete"] and a.xref and "xref" not in groups_present(a.dir):
            print("star names (xref) and epoch proper motions ...", flush=True)
            try:
                build_xref(a.dir, log=functools.partial(print, flush=True), pm_epoch_wanted=not a.no_pm_epoch)
            except (RuntimeError, OSError) as e:
                failed.append(f"star names: {str(e)[:300]}")
        if st["complete"]:
            for step, state, detail in build_steps(a.dir, xmatch=not a.no_xmatch,
                                                   xref=a.xref if dr4_xref is None else dr4_xref):
                print(f"   {step}: {state}{' (' + detail + ')' if detail else ''}", flush=True)
        if failed:
            sys.exit("\n".join(failed) + f"\ncatalog build stopped: the stars of {a.dir} are complete and usable; "
                     f"start the build again later (a network service was not reachable): it does only the steps "
                     f"still pending.")
        print(f"catalog build finished: {a.dir}" if is_format2(a.dir) else f"catalog build stopped: {a.dir} (run again "
              f"to resume)", flush=True)
    elif a.cmd == "nss":                                          # DR4: binary-star orbits / accelerations (nssorbits)
        if is_dr3(a.dir):
            sys.exit("catalog nss: Gaia DR4 catalogs only (DR3 keeps the single-star astrometry)")
        from pysyzygos import nssorbits
        try:
            n_acc, n_orb = nssorbits.build_dr4(a.dir, log=functools.partial(print, flush=True))
        except RuntimeError as e:
            sys.exit(f"catalog nss: {e}")
        print(f"{a.dir}: {n_orb:,} orbits, {n_acc:,} accelerations -> nss.npy")
    elif a.cmd == "fetch" and a.release != "dr3":                 # a catalog listed on the mirror (catalog publish)
        e = choose_published(published(), a.release, a.gmax)
        if not e:
            sys.exit(f"no {a.release.upper()} catalog" + (f" with G <= {a.gmax:g}" if a.gmax else "")
                     + f" listed on the mirror ({', '.join(mirror_roots())})")
        fetch_published(a.dir, e, groups, a.keep_archive)
    elif a.cmd == "fetch":
        fetch(a.dir, 16.0 if a.gmax is None else a.gmax, groups, a.keep_archive)
    elif a.cmd == "add":
        add_group(a.dir, a.group, a.keep_archive)
    elif a.cmd == "remove":
        remove_group(a.dir, a.group)
    elif a.cmd == "off":
        disable_group(a.dir, a.group)
    elif a.cmd == "on":
        if not enable_group(a.dir, a.group):
            sys.exit(f"{a.dir}: no switched-off {a.group} to switch on (pysyzygos catalog add {a.group} downloads it)")
    elif a.cmd == "xref" and not is_dr3(a.dir):                  # DR4: names via ESA's dr3_neighbourhood
        from pysyzygos.starcat_dr4 import build_xref_dr4
        build_xref_dr4(a.dir, dr3=a.dr3)
    elif a.cmd in ("xmatch", "pm-epoch") and not is_dr3(a.dir):
        sys.exit(f"{a.dir} is a {release_of(_manifest(a.dir))} catalog: '{a.cmd}' is for Gaia DR3 catalogs only (for now)")
    elif a.cmd == "xmatch":
        xmatch(a.dir)
    elif a.cmd == "xref":
        build_xref(a.dir, log=functools.partial(print, flush=True), pm_epoch_wanted=not a.no_pm_epoch)
    elif a.cmd == "pm-epoch":
        pm_epoch(a.dir, dry_run=a.dry_run, log=functools.partial(print, flush=True))
    elif a.cmd == "pack":
        pack(a.dir, a.out)
    elif a.cmd == "publish":
        synced = a.synced or synced_root()
        if not synced:
            sys.exit("publish needs --synced <the mirror's synced folder> (or a pre-screen manager share folder set)")
        publish(a.dir, os.path.expanduser(synced), groups=groups if a.groups != "quality" else None,
                log=functools.partial(print, flush=True))
    print(json.dumps(status(a.dir)))


if __name__ == "__main__":
    sys.exit(main())
