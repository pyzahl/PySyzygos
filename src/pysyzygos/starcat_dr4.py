"""starcat_dr4.py - EXPERIMENTAL: a format-2 star catalog (starcat.py) from Gaia DR4 (released 2026-12-02).

    pysyzygos catalog build --release dr4 --dir gaia_dr4_g16 --gmax 16          # whole sky
    pysyzygos catalog build --release dr4 --dir gaia_dr4_test --gmax 14 --max-files 24   # a partial sky (tests)

How DR4 differs from DR3 for us (checked 2026-12-02, ESA's DR4 pages and files):
  - ESA's bulk files are Parquet: GaiaSource/data/region=.../sector_.../GaiaSource_*.parquet, 2,813 files, 581 GB,
    one row group per file, rows not sorted by G. The server answers HTTP range requests, so per file only its footer
    and the column chunks we keep are fetched (COLUMNS: ~37 % of the bytes) and read from memory (RangeFile): no
    temporary copy of the whole file.
  - Reference epoch J2017.5 (DR3: J2016.0); the catalog.json carries it (ref_epoch) and every propagation reads it
    (corridor.set_catalog). Source ids are new: a DR4 id is not the DR3 id of the same star.
  - gaia_source is the high-quality subset (2.0 of 2.8 billion sources); 2-parameter stars are in it (no pm/parallax:
    kind 2, as in DR3). New columns astrometry_origin (non-single-star solutions -> FLAG_NSS) and
    unreliable_astrometry (-> kind RUWE: kept, flagged, left out without the supplement switch, as high-RUWE stars).
    No RUWE for the non-single-star and source-environment solutions (~17 % of the G <= 14 stars): kind main there
    (dr4_kind), not RUWE.
    No duplicated_source (DR4 removed duplicates; 118,920 close pairs remain, a known issue), no non_single_star.
  - Known issue: ~3.5 M non-single-star sources have no parallax/pm in gaia_source (in nss_acceleration_astro /
    nss_two_body_orbit); here they are 2-parameter stars (pm 0, flagged NSS) until those tables are joined.
Left out for now (Gaia DR3 only): UCAC proper motions of the 2-parameter stars, star names (UCAC4/Tycho-2/HIP: DR4
has only a DR3 neighbourhood table), the radial-velocity table (starrv), the Gaia archive online check.

Needs pyarrow (pip install pyarrow, or the project's extra: pip install -e .[dr4] / uv sync --extra dr4).
"""
from pysyzygos.version import __version__
from pysyzygos import urls as U
import io, os, sys, time
import numpy as np

# DR4 column -> the name the DR3 build (starcat.part_rows, CSV_COLS) reads
RENAME = {"teff": "teff_gspphot"}
COLUMNS = ["source_id", "ra", "dec", "parallax", "pmra", "pmdec", "phot_g_mean_mag", "ruwe",
           "ra_error", "dec_error", "parallax_error", "pmra_error", "pmdec_error",
           "ra_dec_corr", "ra_pmra_corr", "ra_pmdec_corr", "dec_pmra_corr", "dec_pmdec_corr", "pmra_pmdec_corr",
           "ipd_frac_multi_peak", "phot_bp_mean_mag", "phot_rp_mean_mag", "radial_velocity", "radial_velocity_error",
           "teff", "astrometry_origin", "unreliable_astrometry", "ref_epoch"]
REF_EPOCH = 2017.5
MERGE_GAP = 256 * 1024                 # column chunks closer than this are fetched in one request
RETRIES = 6
TIMEOUT_S = 120
RANGE_DEADLINE_S = 180                 # one range request in all: a trickling connection is dropped and retried
                                       # (requests' timeout only limits each wait between bytes; 2026-12-12: a build hung)
STATS = {"requests": 0, "bytes": 0}    # this process: range requests and bytes fetched


WORKER_BYTES = 0.5e9                   # peak per worker (measured 0.39 GB on the largest file, 1 M rows)
MEM_FRAC = 0.4                         # of the available memory for the workers


def workers_for(wanted, mem=None):
    """At most `wanted` workers, as many as fit in MEM_FRAC of the available memory (prescreen.mem_status; mem:
    bytes available, tests), at least 1; prints when it takes fewer."""
    if mem is None:
        try:
            from pysyzygos.prescreen import mem_status
            mem = mem_status()[0]
        except Exception:
            mem = None
    if not mem:
        return max(1, int(wanted))
    n = max(1, min(int(wanted), int(mem * MEM_FRAC // WORKER_BYTES)))
    if n < int(wanted):
        print(f"   {n} workers instead of {int(wanted)}: {mem / 1e9:.1f} GB available, ~{WORKER_BYTES / 1e9:.1f} GB "
              f"each", flush=True)
    return n


def require():
    """Exit with an install hint when pyarrow is missing."""
    try:
        import pyarrow.parquet  # noqa: F401
    except ImportError:
        sys.exit("The Gaia DR4 build needs pyarrow (ESA's DR4 files are Parquet): pip install pyarrow "
                 "(or pip install -e .[dr4] / uv sync --extra dr4 in a clone)")


def list_files(fetch=None):
    """[(name, size)] of ESA's DR4 gaia_source files, from GaiaSource/_data_file_sizes.txt ('./data/... <tab> size';
    the S3 listing is rate-limited). fetch(url) -> text stands in for the web (tests)."""
    url = U.URL_GAIA_DR4_FILES + "_data_file_sizes.txt"
    out = list_files_at(U.URL_GAIA_DR4_FILES, fetch(url) if fetch else None)
    if not out:
        raise RuntimeError(f"no Parquet files listed in {url}")
    return out


def _range(url, a, b, get=None):
    """Bytes a..b (inclusive) of url, retried (the server may answer 503/429 'SlowDown' under load)."""
    if get is not None:
        return get(url, a, b)
    import requests
    last = None
    for k in range(RETRIES):
        try:
            t_end = time.time() + RANGE_DEADLINE_S
            with requests.get(url, headers={"Range": f"bytes={a}-{b}", "Accept-Encoding": "identity"},
                              timeout=(30, TIMEOUT_S), stream=True) as r:
                buf = bytearray()
                while len(buf) < b - a + 1:                      # read1: what has arrived (never waits for a full
                    part = r.raw.read1(1 << 16)                  # chunk), so the deadline is checked as bytes come
                    if not part:
                        break
                    buf += part
                    if time.time() > t_end:
                        raise TimeoutError(f"no complete answer within {RANGE_DEADLINE_S} s")
            if r.status_code == 206 and len(buf) == b - a + 1:
                STATS["requests"] += 1
                STATS["bytes"] += len(buf)
                return bytes(buf)
            last = f"HTTP {r.status_code}, {len(buf)} of {b - a + 1} bytes"
        except Exception as e:                       # network: retried
            last = str(e)[:160]
        if k < RETRIES - 1:
            print(f"\n   retry {k + 1}/{RETRIES - 1} {url.rsplit('/', 1)[-1]}: {last}", file=sys.stderr, flush=True)
        time.sleep(min(60, 2 * 2 ** k))
    raise RuntimeError(f"{url} bytes {a}-{b}: {last}")


class RangeFile(io.RawIOBase):
    """A read-only file of `size` bytes holding only the fetched byte ranges (zeros elsewhere: never read by pyarrow
    when it reads only the columns whose chunks were fetched)."""

    def __init__(self, size):
        self.size, self.pos, self.chunks = int(size), 0, []      # chunks: (start, bytes), sorted, not overlapping

    def add(self, start, data):
        self.chunks.append((int(start), data))
        self.chunks.sort(key=lambda c: c[0])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = (off if whence == 0 else self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def readinto(self, buf):
        n = max(0, min(len(buf), self.size - self.pos))
        mv = memoryview(buf)
        mv[:n] = b"\0" * n
        a, b = self.pos, self.pos + n
        for s, d in self.chunks:
            e = s + len(d)
            if e <= a or s >= b:
                continue
            lo, hi = max(a, s), min(b, e)
            mv[lo - a:hi - a] = d[lo - s:hi - s]
        self.pos = b
        return n


def column_ranges(md, columns):
    """[(start, end)) byte ranges of these columns' chunks in every row group of Parquet metadata md, merged when
    closer than MERGE_GAP."""
    want, rr = set(columns), []
    for g in range(md.num_row_groups):
        rg = md.row_group(g)
        for i in range(rg.num_columns):
            c = rg.column(i)
            if c.path_in_schema not in want:
                continue
            offs = [c.data_page_offset] + ([c.dictionary_page_offset] if c.has_dictionary_page
                                           and c.dictionary_page_offset else [])
            start = min(o for o in offs if o is not None and o > 0)
            rr.append((start, start + c.total_compressed_size))
    rr.sort()
    out = []
    for a, b in rr:
        if out and a - out[-1][1] <= MERGE_GAP:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


BATCH_ROWS = 131072                    # rows decoded at a time (gmax given): low memory per worker


def read_columns(url, size, columns=COLUMNS, get=None, gmax=None):
    """The columns of one remote Parquet file as a pyarrow Table: footer, then the column chunks by range requests.
    Columns the file does not have are left out (the caller fills them). gmax: only rows with phot_g_mean_mag <=
    gmax, decoded and filtered BATCH_ROWS at a time (the full file's columns are never decoded at once)."""
    import pyarrow as pa, pyarrow.parquet as pq
    tail = _range(url, size - 8, size - 1, get)
    if tail[4:] != b"PAR1":
        raise RuntimeError(f"{url}: not a Parquet file (no PAR1 at the end)")
    flen = int.from_bytes(tail[:4], "little")
    f = RangeFile(size)
    f.add(0, b"PAR1")
    f.add(size - 8 - flen, _range(url, size - 8 - flen, size - 1, get))
    md = pq.read_metadata(f)
    have = [c for c in columns if c in set(md.schema.names)]
    for a, b in column_ranges(md, have):
        f.add(a, _range(url, a, b - 1, get))
    f.seek(0)
    if gmax is None:
        return pq.read_table(f, columns=have, use_threads=False, pre_buffer=False)
    pf = pq.ParquetFile(f, pre_buffer=False)
    kept, n = [], 0
    for b in pf.iter_batches(batch_size=BATCH_ROWS, columns=have, use_threads=False):
        n += b.num_rows
        kept.append(bright(pa.Table.from_batches([b]), gmax))
    out = pa.concat_tables(kept) if kept else pa.table({c: [] for c in have})
    STATS["rows_read"] = STATS.get("rows_read", 0) + n
    out = out.replace_schema_metadata({**(out.schema.metadata or {}), b"rows_in_file": str(n).encode()})
    return out


def bright(table, gmax):
    """The rows of a pyarrow table with phot_g_mean_mag <= gmax (in pyarrow: the faint majority never reaches pandas)."""
    import pyarrow.compute as pc
    return table.filter(pc.fill_null(pc.less_equal(table["phot_g_mean_mag"], gmax), False))


def frame(table):
    """A DR4 table -> the DataFrame starcat.part_rows reads (DR3 column names), plus 'unreliable' (bool)."""
    df = table.to_pandas()
    if "ref_epoch" in df and len(df) and not np.allclose(df["ref_epoch"].dropna().to_numpy(float), REF_EPOCH):
        raise RuntimeError(f"unexpected reference epoch {sorted(set(df['ref_epoch'].dropna()))[:3]} (expected "
                           f"{REF_EPOCH})")
    df = df.rename(columns=RENAME)
    origin = df["astrometry_origin"].astype(str) if "astrometry_origin" in df else None
    df["non_single_star"] = (origin.str.startswith("nss").astype(np.int64) if origin is not None else 0)
    df["duplicated_source"] = False
    un = df["unreliable_astrometry"] if "unreliable_astrometry" in df else None
    df["unreliable"] = un.fillna(False).astype(bool).to_numpy() if un is not None else False
    from pysyzygos import starcat
    for c in starcat.CSV_COLS:
        if c not in df:
            df[c] = np.nan
    return df


def dr4_kind(pm_missing, ruwe, unreliable):
    """The catalog kind of DR4 stars: 2-parameter (no pm/parallax) 2; ESA's unreliable_astrometry or RUWE >= 1.4: 1
    (flagged, left out without the supplement switch); else 0, ALSO without a RUWE: DR4 gives none for its
    non-single-star solutions (orbit, acceleration: the better model, flagged NSS) and the source-environment ones."""
    from pysyzygos import starcat
    ruwe = np.asarray(ruwe, float)
    bad = np.asarray(unreliable, bool) | (np.nan_to_num(ruwe, nan=0.0) >= starcat.RUWE_MAX)
    return np.where(np.asarray(pm_missing, bool), starcat.KIND_2P,
                    np.where(bad, starcat.KIND_RUWE, starcat.KIND_MAIN)).astype(np.uint8)


def part_rows(df, gmax):
    """starcat.part_rows with the DR4 kinds (dr4_kind)."""
    from pysyzygos import starcat
    keep = ((df.phot_g_mean_mag <= gmax) & df.ra.notna() & df.dec.notna()).to_numpy()
    out = starcat.part_rows(df, gmax)
    sub = df[keep]
    un = sub["unreliable"].to_numpy(bool) if "unreliable" in sub else np.zeros(len(out), bool)
    miss = (sub.pmra.isna() | sub.parallax.isna()).to_numpy()
    kind = dr4_kind(miss, sub.ruwe.to_numpy(float), un)
    out["flags"] = (out["flags"] & np.uint8(0xFF ^ starcat.FLAG_KIND)) | kind
    return out


def process_file(name, parts_dir, gmax, size=None, get=None):
    """One DR4 source file -> parts_dir/<stem>.npy (PART rows; written last: done). Returns (name, stars in, stars kept,
    seconds), as starcat.process_file. size: the file's size (else from a HEAD request)."""
    from pysyzygos import starcat, gaia_local as GL
    final = os.path.join(parts_dir, starcat.stem(name) + ".npy")
    if os.path.isfile(final):
        return name, None, None, 0.0
    t0 = time.time()
    url = U.URL_GAIA_DR4_FILES + name
    if size is None:
        size = _size(url, get)
    tab = read_columns(url, size, get=get, gmax=gmax)          # filtered by G batch by batch: low memory
    n_in = int((tab.schema.metadata or {}).get(b"rows_in_file", tab.num_rows))
    df = frame(tab)
    tab = None
    arr = part_rows(df, gmax)
    GL._save_atomic(final, arr)
    return name, n_in, len(arr), time.time() - t0


def process_file_sized(name, parts_dir, gmax, sizes=None):
    """process_file with the size from the file list (no HEAD request): starcat.build's worker for DR4."""
    return process_file(name, parts_dir, gmax, size=(sizes or {}).get(name))


def _size(url, get=None):
    if get is not None:
        return get(url, None, None)
    import requests
    for k in range(RETRIES):
        try:
            r = requests.head(url, timeout=TIMEOUT_S)
            if r.ok and r.headers.get("content-length"):
                return int(r.headers["content-length"])
        except Exception:
            pass
        time.sleep(min(60, 2 * 2 ** k))
    raise RuntimeError(f"{url}: size unknown")


# ----------------------------------------------------------------------------------------------- known issue: NSS
# ~3.5 M sources whose astrometry comes from the non-single-star pipeline have no parallax/pm in gaia_source (ESA's
# known issue "Missing proper motion and parallax for nearly 3 million binary sources"); the values are in these two
# tables (same file layout as GaiaSource: data/region=.../sector_.../*.parquet). fix_nss fills them into the catalog.
NSS_TABLES = ("NssAccelerationAstro", "NssTwoBodyOrbit")
NSS_COLUMNS = ["source_id", "solution_type", "parallax", "parallax_error", "pmra", "pmra_error", "pmdec",
               "pmdec_error"]
NSS_THREADS = 6                        # network only (no SPICE): threads


def _region(name):
    """'data/region=0012/sector_001/X.parquet' -> '0012'."""
    for part in name.split("/"):
        if part.startswith("region="):
            return part[len("region="):]
    return ""


def fix_nss(d, regions=None, log=print, fetch_list=None, get=None):
    """Fill parallax and proper motion of the catalog's 2-parameter NSS stars (kind 2 with FLAG_NSS) from ESA's
    nss_acceleration_astro and nss_two_body_orbit files (only the columns needed), in place: core.npy (parallax, pmra,
    pmdec, kind main or RUWE by the quality part's RUWE) and quality.npy (their errors). regions: only the files of
    these regions (a partial-sky build), None = all. Writes catalog.json 'nss_fix'. Returns (wanted, filled)."""
    from concurrent.futures import ThreadPoolExecutor
    from pysyzygos import starcat
    import pyarrow.parquet  # noqa: F401
    man = starcat._manifest(d)
    core = np.load(os.path.join(d, "core.npy"), mmap_mode="r+")
    q = np.load(os.path.join(d, "quality.npy"), mmap_mode="r+") if starcat.group_ok(d, "quality", man) else None
    rows = np.nonzero((starcat.kind_of(core["flags"]) == starcat.KIND_2P) & ((core["flags"] & starcat.FLAG_NSS) > 0))[0]
    ids = np.asarray(core["source_id"][rows])
    order = np.argsort(ids)
    ids, rows = ids[order], rows[order]
    print(f"   non-single stars without proper motion in gaia_source (ESA's known issue): {len(rows):,}; "
          f"filling from {' and '.join(NSS_TABLES)}", flush=True)
    filled = 0
    if len(rows):
        jobs = []
        for t in NSS_TABLES:
            base = U.URL_GAIA_DR4_NSS + t + "/"
            text = fetch_list(base + "_data_file_sizes.txt") if fetch_list else None
            files = list_files_at(base, text)
            jobs += [(base + n, z) for n, z in files if regions is None or _region(n) in regions]

        def one(job):
            url, size = job
            tab = read_columns(url, size, NSS_COLUMNS, get=get)
            return tab.to_pandas()
        got = {}
        done = 0
        with ThreadPoolExecutor(NSS_THREADS) as ex:
            for df in ex.map(one, jobs):
                done += 1
                sid = df.source_id.to_numpy(np.int64)             # ids is sorted: a binary search, not np.isin
                at = np.clip(np.searchsorted(ids, sid), 0, max(len(ids) - 1, 0))   # (isin re-sorted 2.75 M per file)
                df = df[df.pmra.notna().to_numpy() & (ids[at] == sid)]
                for r in df.itertuples(index=False):              # only the matches (a few hundred per file)
                    got.setdefault(int(r.source_id), r)
                if done % 100 == 0 or done == len(jobs):
                    print(f"\r   NSS files {done}/{len(jobs)}, {len(got):,} of {len(rows):,} found", end="", flush=True)
        print(flush=True)
        if got:
            hit = np.array(sorted(got), np.int64)
            pos = rows[np.searchsorted(ids, hit)]
            vals = [got[int(s)] for s in hit]
            col = lambda k: np.array([getattr(v, k) for v in vals], float)
            c = np.array(core[pos])
            c["parallax"], c["pmra"], c["pmdec"] = np.nan_to_num(col("parallax")), col("pmra"), col("pmdec")
            ruwe = np.asarray(q["ruwe"][pos], float) if q is not None else np.full(len(pos), np.nan)
            kind = dr4_kind(np.zeros(len(pos), bool), ruwe, np.zeros(len(pos), bool))
            c["flags"] = (c["flags"] & np.uint8(0xFF ^ starcat.FLAG_KIND)) | kind
            core[pos] = c
            if q is not None:
                qq = np.array(q[pos])
                for k in ("parallax_error", "pmra_error", "pmdec_error"):
                    qq[k] = np.minimum(col(k), starcat.F2_MAX)      # float16: huge stays huge, not inf
                q[pos] = qq
            filled = len(hit)
            fast = pos[np.hypot(c["pmra"].astype(float), c["pmdec"].astype(float)) > starcat.HIGH_PM_MAS]
            if len(fast):                                     # they can leave a search strip's pad: hpm.npy
                hp = os.path.join(d, "hpm.npy")
                starcat._save(hp, np.union1d(np.load(hp), fast).astype(np.int64))
    core.flush()
    if q is not None:
        q.flush()
    core = q = None
    man["nss_fix"] = dict(wanted=int(len(rows)), filled=int(filled), tables=list(NSS_TABLES),
                          regions=sorted(regions) if regions else "all", when=time.strftime("%Y-%m-%d %H:%M:%S"))
    starcat._write_json(os.path.join(d, "catalog.json"), man)
    print(f"   non-single stars: {filled:,} of {len(rows):,} filled", flush=True)
    return len(rows), filled


def list_files_at(base, text=None):
    """[(name, size)] from base + '_data_file_sizes.txt' (text: its content, for tests)."""
    if text is None:
        import requests
        r = requests.get(base + "_data_file_sizes.txt", timeout=TIMEOUT_S)
        r.raise_for_status()
        text = r.text
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].endswith(".parquet") and parts[-1].isdigit():
            out.append((parts[0][2:] if parts[0].startswith("./") else parts[0], int(parts[-1])))
    return out


# ----------------------------------------------------------------------------------------------- star names (xref)
# DR4 has no Tycho-2 / Hipparcos cross-match tables; it has dr3_neighbourhood: each DR4 source's DR3 counterpart
# (ESA's match, proper motion propagated, probable_match). Our DR3 catalogs carry UCAC4 / TYC / HIP per DR3 source id
# (their xref part), so the names come by two id lookups: DR4 id -> DR3 id -> DR3 xref. No coordinate matching here.
NB_TABLE = "Dr3Neighbourhood"
NB_COLUMNS = ["source_id", "dr3_source_id", "probable_match"]
NB_CHECKPOINT = "xref_dr4.partial.npz"     # dr3 id per row + the files done (resume)
NB_CHECK_EVERY = 200                      # files between checkpoints


def dr3_catalog_for(d, root="."):
    """The DR3 catalog (folder) whose xref part names the stars of DR4 catalog d: complete, with xref, a G limit at
    least d's (the smallest such), or None."""
    from pysyzygos import starcat
    g = float(starcat._manifest(d)["gmax"])
    best = None
    for f in sorted(os.listdir(root)):
        p = os.path.join(root, f)
        try:
            if not (starcat.is_format2(p) and starcat.is_dr3(p) and "xref" in starcat.groups_present(p)):
                continue
            gm = float(starcat._manifest(p)["gmax"])
        except (OSError, ValueError, KeyError):
            continue
        if gm >= g - 1e-9 and (best is None or gm < best[0]):
            best = (gm, p)
    return best[1] if best else None


def build_xref_dr4(d, dr3=None, log=print, fetch_list=None, get=None):
    """The xref part (UCAC4 / TYC / HIP) of DR4 catalog d through ESA's dr3_neighbourhood (its probable matches) and
    DR3 catalog dr3's xref part (default: dr3_catalog_for). Writes xref.npy + xref.json, adds 'xref' to catalog.json
    with 'xref_dr4' (counts, the DR3 catalog). Resumes from NB_CHECKPOINT. Returns the counts."""
    from concurrent.futures import ThreadPoolExecutor
    from pysyzygos import starcat, gaia_local as GL
    man = starcat._manifest(d)
    dr3 = dr3 or dr3_catalog_for(d, os.path.dirname(os.path.abspath(d)) or ".")
    if not dr3:
        raise RuntimeError(f"no Gaia DR3 catalog with star names (xref part) and G >= {man['gmax']:g} next to {d}: "
                           f"install one (System tab: ready-made catalogs, with star names) first")
    n = int(man["n_stars"])
    print(f"   star names for {n / 1e6:.1f} M stars: ESA's dr3_neighbourhood (DR4 id -> DR3 id), then the names of "
          f"{os.path.basename(os.path.normpath(dr3))}", flush=True)
    core = np.load(os.path.join(d, "core.npy"), mmap_mode="r")
    ids = np.array(core["source_id"])
    core = None
    order = np.argsort(ids, kind="stable")
    sids = ids[order]
    ids = None
    ck = os.path.join(d, NB_CHECKPOINT)
    dr3_of = np.zeros(n, np.int64)                                 # 0 = no probable DR3 counterpart (yet)
    done = set()
    if os.path.isfile(ck):
        z = np.load(ck, allow_pickle=False)
        if str(z["build_id"]) == str(man.get("build_id")) and len(z["dr3_of"]) == n:
            dr3_of, done = np.array(z["dr3_of"]), set(str(x) for x in z["done"])
            print(f"   resumed: {len(done)} files done before", flush=True)
        z = None
    base = U.URL_GAIA_DR4_XMATCH + NB_TABLE + "/"
    files = list_files_at(base, fetch_list(base + "_data_file_sizes.txt") if fetch_list else None)
    todo = [(nm, z) for nm, z in files if nm not in done]

    def one(job):
        nm, size = job
        t = read_columns(base + nm, size, NB_COLUMNS, get=get).to_pandas()
        t = t[t["probable_match"].fillna(False).astype(bool).to_numpy()]
        s4 = t["source_id"].to_numpy(np.int64)
        at = np.clip(np.searchsorted(sids, s4), 0, max(len(sids) - 1, 0))
        hit = sids[at] == s4 if len(sids) else np.zeros(len(s4), bool)
        return nm, order[at[hit]], t["dr3_source_id"].to_numpy(np.int64)[hit]

    def save():
        tmp = ck + ".tmp.npz"
        np.savez(tmp, dr3_of=dr3_of, done=np.array(sorted(done)), build_id=np.array(str(man.get("build_id"))))
        os.replace(tmp, ck)
    k = 0
    with ThreadPoolExecutor(NSS_THREADS) as ex:
        for nm, rows, d3 in ex.map(one, todo):
            dr3_of[rows] = d3
            done.add(nm)
            k += 1
            if k % 50 == 0 or k == len(todo):
                print(f"\r   neighbourhood files {len(done)}/{len(files)}, {int((dr3_of > 0).sum()):,} of {n:,} with a "
                      f"DR3 id", end="", flush=True)
            if k % NB_CHECK_EVERY == 0:
                save()
    print(flush=True)
    save()
    sids = order = None
    # DR3 id -> the DR3 catalog's row -> its names
    m3 = np.load(os.path.join(dr3, "core.npy"), mmap_mode="r")
    d3ids = np.array(m3["source_id"])
    m3 = None
    o3 = np.argsort(d3ids, kind="stable")
    s3 = d3ids[o3]
    d3ids = None
    x3 = np.load(os.path.join(dr3, "xref.npy"), mmap_mode="r")
    tmp = os.path.join(d, "xref.npy.tmp")
    out = np.lib.format.open_memmap(tmp, mode="w+", dtype=starcat.XREF, shape=(n,))
    named = dict(ucac4=0, tyc=0, hip=0)
    with_dr3 = int((dr3_of > 0).sum())
    for i in range(0, n, starcat.XREF_BLOCK):
        q = dr3_of[i:i + starcat.XREF_BLOCK]
        blk = np.zeros(len(q), starcat.XREF)
        at = np.clip(np.searchsorted(s3, q), 0, max(len(s3) - 1, 0))
        ok = (q > 0) & (s3[at] == q)
        if ok.any():
            rows3 = np.sort(o3[at[ok]])                           # memmap reads in row order
            back = np.argsort(np.argsort(o3[at[ok]]))
            vals = np.array(x3[rows3])[back]
            blk[ok] = vals
        out[i:i + len(q)] = blk
        for kk in named:
            named[kk] += int((blk[kk] > 0).sum())
    out.flush()
    out = x3 = None
    GL.replace_file(tmp, os.path.join(d, "xref.npy"))
    starcat._write_json(os.path.join(d, "xref.json"), dict(group="xref", build_id=man["build_id"], n_stars=n,
                                                           source="dr3_neighbourhood + " + os.path.basename(
                                                               os.path.normpath(dr3))))
    man = starcat._manifest(d)
    man["groups"] = [g for g in ["core"] + list(starcat.GROUPS) if g == "core" or g in man.get("groups", [])
                     or g == "xref"]
    man["xref_dr4"] = dict(dr3_catalog=os.path.basename(os.path.normpath(dr3)), with_dr3_id=with_dr3, **named,
                           table="dr3_neighbourhood (probable_match)", when=time.strftime("%Y-%m-%d %H:%M:%S"))
    starcat._write_json(os.path.join(d, "catalog.json"), man)
    try:
        os.remove(ck)
    except OSError:
        pass
    print(f"   star names: {with_dr3:,} of {n:,} stars with a DR3 counterpart; UCAC4 {named['ucac4']:,}, TYC "
          f"{named['tyc']:,}, HIP {named['hip']:,}", flush=True)
    return dict(with_dr3_id=with_dr3, **named)


# ----------------------------------------------------------------------------------------------- duplicate twins
# DR4 lists some companions of bright stars twice: a plausible entry (RUWE ~20-40, the bright star's motion) and,
# 0.3-0.5" away, a second one with RUWE 300-400 and impossible astrometry (found 2026-12-05: 3 of 79 events of a
# search, each next to a G 7-9 star; DR3 had one companion as a 2-parameter star or none). Such an event is kept
# (the companion is real and may be worth observing) but marked, with the partner named.
TWIN_RUWE = 100.0          # the event star's RUWE at least this (28,562 of the 77.4 M stars of a G 16 catalog)
TWIN_SEP_ARCSEC = 1.0      # partner within this
TWIN_DMAG = 0.6            # partner's G within this
TWIN_RUWE_RATIO = 5.0      # partner's RUWE at least this many times smaller (or none: a main-catalog star)


def twin_of(star, neighbors):
    """The plausible partner of a probable duplicate detection, or None. star: dict source_id, ra, dec (deg), g, ruwe;
    neighbors: DataFrame of the catalog's stars around it (source_id, ra, dec, phot_g_mean_mag, ruwe), the star
    itself included or not. Returns dict(source_id, sep_arcsec, g, ruwe) of the closest partner."""
    import math
    ruwe = star.get("ruwe")
    if ruwe is None or not np.isfinite(float(ruwe)) or float(ruwe) < TWIN_RUWE or neighbors is None or not len(neighbors):
        return None
    ra, de = float(star["ra"]), float(star["dec"])
    best = None
    for n in neighbors.itertuples():
        if int(n.source_id) == int(star["source_id"]):
            continue
        sep = math.hypot(((float(n.ra) - ra + 180.0) % 360.0 - 180.0) * math.cos(math.radians(de)),
                         float(n.dec) - de) * 3600.0
        nr = getattr(n, "ruwe", float("nan"))
        nr = float(nr) if nr is not None else float("nan")
        if (sep <= TWIN_SEP_ARCSEC and abs(float(n.phot_g_mean_mag) - float(star["g"])) <= TWIN_DMAG
                and (not np.isfinite(nr) or nr * TWIN_RUWE_RATIO <= float(ruwe))
                and (best is None or sep < best["sep_arcsec"])):
            best = dict(source_id=int(n.source_id), sep_arcsec=round(sep, 3), g=round(float(n.phot_g_mean_mag), 2),
                        ruwe=None if not np.isfinite(nr) else round(nr, 1))
    return best


def twin_text(t):
    """The record's star_twin text of twin_of's answer ('' for None)."""
    if not t:
        return ""
    return (f"probable DR4 duplicate of Gaia DR4 {t['source_id']} ({t['sep_arcsec']:.2f}″ away, G {t['g']:.2f}"
            + (f", RUWE {t['ruwe']:.1f}" if t.get("ruwe") is not None else "") + ")")
