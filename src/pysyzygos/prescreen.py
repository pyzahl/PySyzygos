"""prescreen.py - a pre-screened target list for the pick: every asteroid that has at least one possible occultation in a
region (or anywhere on the Earth) during a window, built once (e.g. per month) and used by any pick of a site in that
region: `pysyzygos pick --prescreen FILE` screens only those asteroids instead of all, otherwise unchanged.

    pysyzygos prescreen build --start 2026-11-01 --days 30 --region 35,60,-130,-60    # lat min,max, lon min,max (deg)
    pysyzygos prescreen build --start 2026-11-01 --days 30 --around-site 500          # a box 500 km around the site
    pysyzygos prescreen build --start 2026-11-01 --days 30 --around-sites 300         # one box around all your sites
    pysyzygos prescreen build --start 2026-11-01 --days 30 --global
    pysyzygos prescreen list                                                          # the built ones
    pysyzygos prescreen show prescreen/<name>.db
    pysyzygos prescreen extract prescreen/<global>.global.npy --region usa            # a region cut from a global one
    pysyzygos prescreen extract prescreen/<global>.global.npy --region 35,60,-10,30 --cam-limit 14
    pysyzygos prescreen query prescreen/<global>.global.npy                           # asteroids for the site
    pysyzygos prescreen remote                                                        # shared ones on the mirror
    pysyzygos prescreen fetch [name|latest]                                           # download one into prescreen/
    pysyzygos prescreen publish prescreen/<global>.global.npy   # maintainers: to release/world-prescreens/ (mirror)

Whole Earth (--global): instead of testing a region, the build stores per event the shadow's motion across the
fundamental plane (star direction, a quadratic in time, its misfit; ~80 bytes, see shadowtrack.py), sorted by time in
<name>.global.npy (+ .json). From it, any site is tested in seconds (pick --prescreen, auto included; query) and any
region cut out (extract: a small region file for picks there, or to share). The build costs about the same as a region
build (the region test was never the expensive part); size ~29 events per asteroid per 20 days at G 16 (~1 GB for
465k asteroids), ~1/13 of that at G 13.2.

Memory and progress: the asteroids go to the worker processes in chunks sized from the free memory (a chunk's numpy
arrays take ~12 x 3 x 8 bytes per asteroid and 10-min time step: 0.29 MB for 7 days, 1.2 MB for 30 days); --max-mem
GB or --mem-frac set the budget, --chunk a fixed size. Fewer workers are used if the budget is too small for them;
chunks shrink when the free memory runs low. After every chunk the events so far are saved in <output>.partial; after
a crash or Ctrl-C the same command resumes there (--fresh starts over).

How (the pick's own parts: SBDB elements, orbits integrated with the planets, the bright-star index, the candidate
scan), but for the whole Earth instead of one site:
  1. per asteroid, the stars (G <= cam_limit, and bright enough for a drop >= min_drop) within Earth radius + its
     radius + reach of its geocentric path: every star whose shadow can touch the Earth;
  2. per candidate, the ground track of the shadow axis (sampled, the Earth's rotation from SPICE every 10 min and
     the spin in between); kept if any sample lies in the region (+ shadow radius + reach) with the star above
     min_alt and the Sun below max_sun_alt there (a region build) - a global build keeps all candidates;
  3. stored in SQLite: the events (asteroid, star, time, geocentric miss, a ground point) and the build settings.
Region: a latitude/longitude box, not a circle. --around-site KM: +-KM/KM_PER_DEG deg of latitude, +-KM/(KM_PER_DEG cos(site
lat)) deg of longitude (exactly KM along the site's meridian and parallel; the poleward edge is a little narrower in km,
the equatorward edge wider). --around-sites KM: the box of all sites plus KM, longitude width taken at the poleward
edge (at least KM everywhere), the short way round across the date line. A candidate is kept if its ground track
touches the box widened by its radius + reach (per latitude), so the effective region is the box + 200 km or more.
All limits are loose on purpose (a superset): the pick then applies its exact site screen, so with a pre-screen built
with limits at least as loose as the pick's, it finds the same events, only faster. The orbits are those of the build
date: rebuild after a month or so (orbit updates of poorly known asteroids), as the search uses the current JPL
Horizons orbit for the final prediction anyway.
"""
from pysyzygos.constants import KM_PER_DEG   # (constants.py)
from pysyzygos.version import __version__
import argparse, glob, json, math, os, sqlite3, sys, tempfile, time
import numpy as np
from pysyzygos import shadowtrack as ST
from pysyzygos import reach            # the reach from the n-sigma limit

DIR = "prescreen"


def L_replace(src, dst):
    """Rename a finished file into place, retried on Windows' "file in use" (gaia_local.replace_file).

    src: str, the finished temp file
    dst: str, its final name
    Returns: None
    """
    from pysyzygos.gaia_local import replace_file
    replace_file(src, dst)
FORMAT = 3                                   # 3: padded grid, 161-sample tracks, plane reach -> ground (ground_reach)
from pysyzygos.constants import PRESCREEN_HALF_MAX_S as HALF_MAX_S   # (constants.py)
PAD_S = 2 * HALF_MAX_S                       # the build's time grid reaches this far beyond the window


# ---------------------------------------------------------------- region
def region_box(lat_min, lat_max, lon_min, lon_max):
    """A region box dict from its four edges.

    lat_min, lat_max: float, deg
    lon_min, lon_max: float, deg (east +; lon_min > lon_max crosses the date line)
    Returns: dict(lat_min, lat_max, lon_min, lon_max)
    """
    if not (-90 <= lat_min < lat_max <= 90):
        raise ValueError("region: need lat_min < lat_max within -90..90")
    return dict(lat_min=float(lat_min), lat_max=float(lat_max), lon_min=float(lon_min), lon_max=float(lon_max))


# named regions (lat min, lat max, lon min, lon max; deg, lon east-positive): --region NAME
REGIONS = {
    "usa": (24.0, 50.0, -125.0, -66.0),                  # contiguous United States
    "north-america": (7.0, 72.0, -170.0, -50.0),
    "central-america": (7.0, 33.0, -118.0, -59.0),
    "south-america": (-56.0, 13.0, -82.0, -34.0),
    "europe": (34.0, 72.0, -25.0, 45.0),
    "africa": (-35.0, 38.0, -18.0, 52.0),
    "middle-east": (12.0, 42.0, 25.0, 63.0),
    "east-asia": (18.0, 54.0, 73.0, 146.0),
    "japan": (24.0, 46.0, 122.0, 146.0),
    "australia": (-44.0, -10.0, 112.0, 154.0),
    "new-zealand": (-48.0, -34.0, 166.0, 179.0),
}


def parse_region(text):
    """A region box from a name of REGIONS or 'lat_min,lat_max,lon_min,lon_max'.

    text: str, a REGIONS name or four numbers
    Returns: dict, a region box
    """
    key = str(text).strip().lower()
    if key in REGIONS:
        return region_box(*REGIONS[key])
    try:
        return region_box(*[float(x) for x in key.split(",")])
    except (TypeError, ValueError):
        raise ValueError(f"region {text!r}: a name ({', '.join(REGIONS)}) or lat_min,lat_max,lon_min,lon_max")


def box_around(lat, lon, km):
    """A lat/lon box reaching km from (lat, lon) in every direction.

    lat, lon: float, deg, the center
    km: float, km, the reach in every direction
    Returns: dict, a region box
    """
    dlat = km / KM_PER_DEG
    dlon = min(km / (KM_PER_DEG * max(math.cos(math.radians(lat)), 0.02)), 180.0)
    return region_box(max(lat - dlat, -90.0), min(lat + dlat, 90.0), lon - dlon, lon + dlon)


def box_around_all(points, km):
    """A lat/lon box reaching km from every (lat, lon) point (e.g. all sites of sites.py): one pre-screen for them all.
    Longitudes: the shortest arc holding all points (across the date line if that is shorter).

    points: iterable of (lat, lon) floats, deg
    km: float, km
    Returns: dict, a region box
    """
    pts = [(float(a), float(b)) for a, b in points]
    if not pts:
        raise ValueError("no points")
    lons = sorted(((b + 180.0) % 360.0) - 180.0 for _, b in pts)
    gaps = [(lons[(i + 1) % len(lons)] - lons[i]) % 360.0 or (360.0 if len(lons) == 1 else 0.0) for i in range(len(lons))]
    i = max(range(len(lons)), key=lambda k: gaps[k])                # the widest gap is outside the box
    west, east = lons[(i + 1) % len(lons)], lons[i]
    lat_lo, lat_hi = min(a for a, _ in pts), max(a for a, _ in pts)
    dlat = km / KM_PER_DEG
    edge = min(max(abs(lat_lo - dlat), abs(lat_hi + dlat)), 89.9)    # the narrowest degree of longitude in the box
    cos_min = max(math.cos(math.radians(edge)), 0.02)
    dlon = km / (KM_PER_DEG * cos_min)
    w, e = west - dlon, east + dlon
    if (e - w) % 360.0 >= 360.0 - 1e-9 or (east - west) % 360.0 + 2 * dlon >= 360.0:
        w, e = -180.0, 180.0
    else:
        w, e = ((w + 180.0) % 360.0) - 180.0, ((e + 180.0) % 360.0) - 180.0
    return region_box(max(lat_lo - dlat, -90.0), min(lat_hi + dlat, 90.0), w, e)


in_box = ST.in_box


def contains(meta, lat, lon):
    """Is the site inside the pre-screen's region (or is it global)?

    meta: dict, a pre-screen's meta (read_meta: start, days, region, cam_limit, hmax, reach_km, built, ...)
    lat, lon: float, deg, the site
    Returns: bool
    """
    box = meta.get("region")
    if not box:
        return True
    return bool(in_box(np.array([lat]), np.array([lon]), box, 0.0)[0])


# ---------------------------------------------------------------- the build (worker processes, own SPICE each)
_W = {}


def _init(folder, catalog_dir, cam_limit):
    """Worker start: chdir to the data folder, load SPICE kernels, open the bright-star index.

    folder: str, the data folder
    catalog_dir: str, the star catalog folder
    cam_limit: float, G mag, the faintest star used
    Returns: None (sets _W)
    """
    import spiceypy as spice
    from pysyzygos import screen as SC, gaia_local as L
    os.chdir(folder)
    SC.load_kernels(spice, folder)
    _W.update(spice=spice, index=L.open_index(catalog_dir, L.index_gmax(cam_limit)))


# Math: CO.1-CO.3, PS.1 (slides CO, PS): the world pre-screen, a corridor for the whole Earth and
# the shadow elements per event.
def build_chunk(spice, rows, et0, et1, index, opt, step_s=600.0, n_track=ST.N_TRACK):
    """The pre-screen events of these asteroids (pick.build_rows dicts). opt: cam_limit, min_drop, reach_km,
    max_sun_alt, min_alt, region (box dict, or None = global). A region build returns a list of event tuples (the
    events table), a global build a ST.DTYPE array (the shadow elements of every event that falls on the Earth in
    the dark with the star up somewhere).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    rows: list of dict, asteroids of pick.build_rows
    et0, et1: float, ET (TDB seconds past J2000), the window
    index: the bright-star index (gaia_local.open_index)
    opt: dict (cam_limit, min_drop, reach_km, max_sun_alt, min_alt, region box or None, ...)
    step_s: float, s, orbit sample step
    n_track: int, ground-track samples per event
    Returns: list of event tuples (region build), or an ST.DTYPE array (global build)
    """
    import pandas as pd
    from pysyzygos import orbits as O, screen as SC
    from pysyzygos.corridor import find_candidates, propagate_linear, pad_for_pm, _unit, EARTH_R_KM
    from pysyzygos import corridor
    from pysyzygos import fastkernels as FK
    # the grid reaches PAD_S beyond the window: an event's track can start or end up to HALF_MAX_S from its
    # Earth-centre time, and the shadow elements need the orbit on both sides of it
    ets = np.arange(et0 - PAD_S, et1 + PAD_S + step_s, step_s)
    sun = np.asarray(spice.spkpos("SUN", ets, "J2000", "LT+S", "EARTH")[0])
    fr = dict(ets=ets, step=step_s, sun_u=sun / np.linalg.norm(sun, axis=1, keepdims=True),
              rot=np.array([spice.pxform("J2000", "ITRF93", float(t)) for t in ets]))      # (T,3,3)
    sun_bary = np.asarray(spice.spkpos("SUN", ets, "J2000", "NONE", "0")[0]) / O.AU_KM
    pad = pad_for_pm(1500.0, ets)
    years = 2000.0 + ets.mean() / (365.25 * 86400.0) - corridor.GAIA_EPOCH_YEAR
    dm_drop = SC.drop_cut(opt["min_drop"]) if opt["min_drop"] > 0 else 99.0
    box = opt.get("region")
    sin_alt, sin_sun = math.sin(math.radians(opt["min_alt"])), math.sin(math.radians(opt["max_sun_alt"]))
    el = {k: np.array([r[k] for r in rows], float) for k in ("a", "e", "i", "om", "w", "ma", "epoch")}
    r_b, v_b = O.propagate(spice, el, ets)
    g = O.astrometric(spice, r_b, v_b, ets)                                           # (n,T,3) km
    delta = np.linalg.norm(g, axis=2)
    U = g / delta[..., None]
    helio = r_b - sun_bary[None]
    rh = np.linalg.norm(helio, axis=2)
    cos_ph = np.sum(helio * g, 2) / (rh * delta)
    speed = np.zeros_like(delta)
    speed[:, 1:] = np.linalg.norm(np.diff(U, axis=1), axis=2) / step_s * delta[:, 1:]
    speed[:, 0] = speed[:, 1]
    out, elems = [], []
    for k, row in enumerate(rows):
        m_ast = SC.hg_mag(row["H"], row["G"], rh[k], delta[k] / O.AU_KM, cos_ph[k])
        cap = min(opt["cam_limit"], float(m_ast.max()) + dm_drop)
        r_max = row["D_max_km"] / 2
        # the n-sigma reach (reach.py), as the pick's allowance: regional builds with their n; whole Earth for every
        # group but the main belt (a center line off the Earth can still pass within n sigma of a site), with the
        # largest n; the main belt keeps the EDGE_KM margin (the documented compromise, ABOUT 2.7.1). Tested with
        # r_test; the events keep the asteroid's own radius.
        main = reach.is_main(row.get("group"), row.get("a")) and not reach.is_far(row.get("a"), row.get("group"))
        n_b = opt.get("reach_sigma", 0) if box is not None else (0 if main else reach.N_MAX)
        r_test = r_max + float(np.max(reach.allowance_km(n_b, delta[k], row.get("group"), row.get("a"),
                                                         row.get("sig1"))))
        margin = EARTH_R_KM + r_test + opt["reach_km"]
        w = np.degrees(margin / delta[k]) + pad / 3600.0
        stars = index.near_path(U[k], w, cap)
        if len(stars) == 0:
            continue
        sdf = pd.DataFrame({c: stars[c].astype(float) for c in ("ra", "dec", "pmra", "pmdec", "phot_g_mean_mag")})
        sdf["source_id"] = stars["source_id"]
        cands = FK.find_candidates(sdf, dict(ets=ets, u=U[k], delta_km=delta[k], step_s=step_s), margin,
                                   block_cells=SCAN_CELLS)                   # NumPy, or the optional Numba scan (same)
        if len(cands) == 0:
            continue
        tc = cands.et_guess.to_numpy()
        js = cands.j.to_numpy()
        half = np.minimum(1.3 * margin / np.maximum(speed[k][js], 0.3), HALF_MAX_S)
        inwin = (tc + half >= et0) & (tc - half <= et1)                             # the track touches the window
        if not inwin.any():
            continue
        cands, tc, js, half = cands[inwin], tc[inwin], js[inwin], half[inwin]
        ra, de = propagate_linear(sdf.iloc[cands.star.to_numpy()], years)
        sdir = _unit(ra, de)                                                         # (c,3)
        stars_i = cands.star.to_numpy()
        for b0 in range(0, len(tc), CAND_BLOCK):                                     # bounded memory per block
            sl = slice(b0, b0 + CAND_BLOCK)
            tau = ST.sample_times(tc[sl], half[sl], n_track)
            gs = ST.interp(g[k], ets, tau)                                           # (c,s,3)
            ex, ny = ST.plane(sdir[sl])
            px, py = np.einsum("csx,cx->cs", gs, ex), np.einsum("csx,cx->cs", gs, ny)
            keep, where = ST.ground_track(px, py, tau, sdir[sl], fr, r_test, box, opt["reach_km"], sin_alt, sin_sun)
            idx = np.where(keep)[0]
            if not len(idx):
                continue
            if box is not None:
                for q in idx:
                    i = b0 + q
                    out.append((int(row["number"]), int(sdf.source_id.iloc[stars_i[i]]), float(tc[i]),
                                float(sdf.phot_g_mean_mag.iloc[stars_i[i]]), float(m_ast[js[i]]),
                                float(cands.d_km.iloc[i]), *[None if not np.isfinite(x) else float(x) for x in where[q]]))
                continue
            step9 = (n_track - 1) // 8                                               # the 9 fit points among the samples
            f = ST.fit(px[idx][:, ::step9], py[idx][:, ::step9], half[sl][idx])
            e = np.zeros(len(idx), ST.DTYPE)
            i = b0 + idx
            e["number"] = int(row["number"])
            e["star"] = sdf.source_id.to_numpy()[stars_i[i]]
            e["et"], e["g"] = tc[i], sdf.phot_g_mean_mag.to_numpy()[stars_i[i]]
            e["m_ast"], e["geo_miss"] = m_ast[js[i]], cands.d_km.to_numpy()[i]
            e["sx"], e["sy"], e["sz"] = sdir[i, 0], sdir[i, 1], sdir[i, 2]
            for key in ("x0", "y0", "vx", "vy", "ax", "ay", "err"):
                e[key] = f[key]
            e["half"], e["r_km"] = half[i], r_max
            elems.append(e)
    if box is None:
        return np.concatenate(elems) if elems else np.zeros(0, ST.DTYPE)
    return out


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events (number INTEGER, star INTEGER, et REAL, g REAL, m_ast REAL, geo_miss_km REAL,
    lat REAL, lon REAL, sun_alt REAL, star_alt REAL);
CREATE INDEX IF NOT EXISTS events_number ON events (number);
CREATE INDEX IF NOT EXISTS events_et ON events (et);
"""


# ---------------------------------------------------------------- memory: the chunk plan
CAND_BLOCK = 1024                 # candidates per ground-track block (161 samples: ~60 MB transient)
SCAN_CELLS = 4e6                  # stars x time steps per candidate-scan block (~30 B each: ~120 MB; corridor's 2.5e7: 730 MB)
BYTES_PER_STEP = 12 * 3 * 8       # per asteroid and time step: the (n,T,3) float64 arrays of a chunk (measured ~10)
CHUNK_FIXED = 120e6               # per chunk on top: one scan block, star lists, one ground-track block (measured ~60 MB)
WORKER_BASE = 600e6               # a worker before its first chunk: Python, numpy/pandas, SPICE kernels, index offsets
MIN_CHUNK, MAX_CHUNK = 100, 2000  # MAX_CHUNK also sets how often progress is saved


def _meminfo():
    """{name: bytes} of /proc/meminfo (Linux), else {}.

    Returns: dict {name: bytes}
    """
    try:
        with open("/proc/meminfo") as f:
            return {k: int(v.split()[0]) * 1024 for k, v in (ln.split(":", 1) for ln in f) if v.split()}
    except (OSError, ValueError):
        return {}


def mem_status():
    """(available, total, swap used) in bytes; None where the system does not tell (non-Linux: available = half of
    the physical memory).

    Returns: (available, total, swap used): ints (bytes) or None
    """
    m = _meminfo()
    if m:
        return m.get("MemAvailable"), m.get("MemTotal"), m.get("SwapTotal", 0) - m.get("SwapFree", 0)
    total = None
    try:
        total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (ValueError, OSError, AttributeError):
        pass
    if total is None and sys.platform == "win32":
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                       [(n, ctypes.c_ulonglong) for n in ("tot", "avail", "tpf", "apf", "tv", "av", "aev")]
        ms = MS()
        ms.dwLength = ctypes.sizeof(MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            return ms.avail, ms.tot, None
    return (total // 2 if total else None), total, None


def peak_rss():
    """Peak resident memory of this process (bytes), None if unknown.

    Returns: int (bytes) or None
    """
    try:
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r if sys.platform == "darwin" else r * 1024
    except (ImportError, OSError):
        return None


def rss_anon():
    """Resident memory of this process that is not file-backed (bytes; Linux), None if unknown: the worker's own
    arrays, without the pages of the memory-mapped star index (counted in peak_rss, but the system can drop them).

    Returns: int (bytes) or None
    """
    try:
        with open("/proc/self/status") as f:
            for ln in f:
                if ln.startswith("RssAnon:"):
                    return int(ln.split()[1]) * 1024
    except (OSError, ValueError):
        pass
    return None


def chunk_bytes(n, steps):
    """Estimated peak of one chunk of n asteroids over this many time steps (numpy arrays of build_chunk).

    n: int, asteroids in the chunk
    steps: int, time steps of the window
    Returns: int, bytes
    """
    return n * steps * BYTES_PER_STEP + CHUNK_FIXED


def plan_chunks(n_rows, steps, workers, budget):
    """(workers, chunk): the largest chunk (<= MAX_CHUNK) that keeps workers x (base + chunk) within budget bytes;
    fewer workers if even MIN_CHUNK does not fit; at least ~4 chunks per worker for an even load.

    n_rows: int, asteroids to build
    steps: int, time steps of the window
    workers: int, the workers wanted
    budget: float, bytes of memory allowed
    Returns: (workers int, chunk int)
    """
    per_ast = steps * BYTES_PER_STEP
    w = max(1, workers)
    while True:
        chunk = int((budget / w - WORKER_BASE - CHUNK_FIXED) // per_ast)
        if chunk >= MIN_CHUNK or w == 1:
            break
        w -= 1
    chunk = max(MIN_CHUNK, min(chunk, MAX_CHUNK, -(-n_rows // (4 * w)) if n_rows else MAX_CHUNK))
    return w, chunk


def _gb(x):
    """Bytes as 'N.N GB' ('?' for None).

    x: int or None, bytes
    Returns: str
    """
    return "?" if x is None else f"{x / 1e9:.1f} GB"


def _hms(s):
    """Seconds as H:MM:SS.

    s: int, s
    Returns: str
    """
    s = int(max(s, 0))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def _chunk_job(args):
    """Worker task: build_chunk of one chunk, with its memory and time.

    args: (rows list of dict, et0 ET, et1 ET, opt dict)
    Returns: (events, numbers list of int, peak RSS bytes, anonymous RSS bytes, seconds float)
    """
    rows, et0, et1, opt = args
    t = time.time()
    ev = build_chunk(_W["spice"], rows, et0, et1, _W["index"], opt)
    return ev, [int(r["number"]) for r in rows], peak_rss(), rss_anon(), time.time() - t


# ---------------------------------------------------------------- the build driver (checkpointed)
def _settings(start, days, region, cam_limit, hmax, min_drop, reach_km, max_sun_alt, min_alt, catalog):
    """The build's settings as stored in its progress file (a resume needs equal ones).

    start: str, YYYY-MM-DD; days: float
    region: dict or None (global)
    cam_limit: float, G mag; hmax: float or None
    min_drop: float, mag; reach_km: float, km
    max_sun_alt, min_alt: float, deg
    catalog: str, the catalog folder
    Returns: dict
    """
    return dict(start=start, days=days, region=region, cam_limit=cam_limit, hmax=hmax, min_drop=min_drop,
                reach_km=reach_km, max_sun_alt=max_sun_alt, min_alt=min_alt, catalog=os.path.basename(str(catalog)),
                format=FORMAT)


from pysyzygos.constants import PRESCREEN_EDGE_KM as EDGE_KM   # (constants.py)


def open_partial(path, settings, fresh=False):
    """The progress file of a build (SQLite: events so far, done asteroid numbers, the settings). An existing one
    with the same settings is resumed; with other settings it is refused unless fresh (then it starts over).

    path: str, the progress file (<out>.partial)
    settings: dict of _settings (+ selection when restricted)
    fresh: bool, discard an existing one
    Returns: sqlite3.Connection; raises SystemExit on other settings
    """
    if fresh and os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA + "CREATE TABLE IF NOT EXISTS done (number INTEGER PRIMARY KEY);"
                      "CREATE TABLE IF NOT EXISTS chunks (n INTEGER, data BLOB);")
    row = con.execute("SELECT value FROM meta WHERE key = 'settings'").fetchone()
    if row is None:
        from pysyzygos import brightstars
        con.execute("INSERT INTO meta VALUES ('settings', ?)", (json.dumps(settings),))
        con.execute("INSERT INTO meta VALUES ('bright', ?)", (json.dumps(brightstars.enabled()),))
        con.commit()
    elif json.loads(row[0]) != json.loads(json.dumps(settings)):
        con.close()
        old = json.loads(row[0])
        if old.get("format") != settings.get("format"):
            raise RuntimeError(f"{path} is a partial build of an older format ({old.get('format')}; now "
                               f"{settings.get('format')}: improved selection), so it cannot be resumed: start over "
                               f"with --fresh (GUI: 'Start over')")
        raise RuntimeError(f"{path} is a partial build with other settings ({row[0]}); "
                           f"use --fresh to discard it (GUI: 'Start over'), or rerun with those settings to resume it")
    return con


# the only cuts of a whole-Earth (shareable) pre-screen: star above and Sun below the geometric horizon (user's rule,
# 2026-11-23): site-independent; each site's min_alt / horizon / max_sun_alt apply in its own pick and search. No
# sky-brightness model exists, so a Sun above 0 (daylight) would admit stars nobody can see.
from pysyzygos.constants import PRESCREEN_SHARED_CUTS as SHARED_CUTS   # (constants.py)


def build(start, days, region, cam_limit=16.0, hmax=17.0, min_drop=0.1, reach_km=EDGE_KM, max_sun_alt=0.0,
          min_alt=0.0, workers=4, out=None, catalog=None, sbdb_cache=None, name=None, chunk=None, mp_start="spawn",
          max_mem=None, mem_frac=0.6, fresh=False, selection=None, reach_sigma=None):
    """Build a pre-screen and write it to out (SQLite). selection (picks.selection: asteroid groups, a range, as the
    pick's) restricts it to those asteroids: a much smaller file, used only by picks inside that selection (check). Progress is saved after every chunk in out + '.partial'; a
    rerun with the same settings resumes there. Chunk size and workers follow the free memory (max_mem bytes or
    mem_frac of the available memory) unless chunk is given. Returns (path, n_events, n_asteroids).

    start: str, YYYY-MM-DD (00:00 UTC)
    days: float, the window's length
    region: dict or None, the region box (None: whole Earth)
    cam_limit: float, G mag; hmax: float or None, H limit (None: all)
    min_drop: float, mag; reach_km: float, km (whole Earth: the edge beyond the Earth)
    max_sun_alt, min_alt: float, deg (whole Earth: SHARED_CUTS)
    workers: int; out: str or None, the file written (None: from name)
    catalog: str or None, the star catalog folder; sbdb_cache: str or None
    name: str or None; chunk: int or None (None: plan_chunks)
    mp_start: str, multiprocessing start method
    max_mem: float or None, bytes; mem_frac: float, part of the free memory used
    fresh: bool, discard a progress file
    selection: dict of picks.selection or None
    reach_sigma: int or None, the n of the reach (region builds)
    Returns: (out str, events int, asteroids int)
    """
    if region is None and (min_alt, max_sun_alt) != SHARED_CUTS:
        sys.exit(f"a whole-Earth pre-screen serves every site: star above {SHARED_CUTS[0]:g} deg and Sun below "
                 f"{SHARED_CUTS[1]:g} deg only (not {min_alt:g} / {max_sun_alt:g}); a site's own limits and horizon "
                 "apply in its pick and search")
    import gc, multiprocessing
    from concurrent.futures import ProcessPoolExecutor, FIRST_COMPLETED, wait
    import spiceypy as spice
    from pysyzygos.home import HOME
    from pysyzygos import pick as P, screen as SC, gaia_local as L
    say = lambda *a: print(*a, file=sys.stderr, flush=True)
    from pysyzygos.steps import Steps
    S, t_s = Steps("pre-screen build"), time.time()
    fields, data, fetched = P.fetch_sbdb(hmax, sbdb_cache or os.path.join(tempfile.gettempdir(), "PySyzygos_sbdb_cache.json"))
    rows = P.build_rows(fields, data, hmax)
    del fields, data
    gc.collect()
    from pysyzygos import sigmatable                             # each asteroid's own sigma outside the main belt
    sig = sigmatable.load()                                      # (the n-sigma reach margins; reach.allowance_km)
    for r in rows:
        if int(r["number"]) in sig:
            r["sig1"] = sig[int(r["number"])]
    if not sig:
        say("no sigma table (pysyzygos sigmas build): asteroids outside the main belt get the fixed allowance")
    from pysyzygos import picks as PK
    sel = PK.selection(**(selection or {}))
    if PK.restricted(sel):                                       # only these asteroids, as the pick's filter
        n_all = len(rows)
        rows = PK.select_rows(rows, sel)
        say(f"asteroid selection {PK.selection_text(sel)}: {len(rows)} of {n_all} asteroids")
    SC.load_kernels(spice, HOME)
    et0 = spice.str2et(f"{start}T00:00:00")
    et1 = et0 + days * 86400.0
    # regional: the n-sigma reach (reach.py), default the largest n (loose, as the other build limits); whole Earth:
    # none needed (every event inside the disk + EDGE_KM is kept at any reach; the pick widens its site test)
    reach_sigma = (reach.N_MAX if reach_sigma is None else reach.n_sigma(reach_sigma)) if region is not None else 0
    opt = dict(cam_limit=cam_limit, min_drop=min_drop, reach_km=reach_km, max_sun_alt=max_sun_alt, min_alt=min_alt,
               region=region, reach_sigma=reach_sigma)
    S.add("asteroid list (JPL SBDB), kernels", time.time() - t_s, len(rows), "asteroids")
    with S.step("star index (catalog)"):
        L.open_index(catalog, L.index_gmax(cam_limit))              # build missing indexes here, once
    supplement = bool(L.use_supplement() and L.has_supplement(catalog))
    name = name or ("global" if region is None else "region") + (f"-{PK.selection_tag(sel)}" if PK.restricted(sel) else "")
    tag = f"__{start}_{days:g}d_G{cam_limit:g}"
    stem = name if name.endswith(tag) or name.endswith(tag[2:]) and name.startswith(("global", "region")) else name + tag
    out = out or os.path.join(DIR, stem + (".global.npy" if region is None else ".db"))   # a --name holding the window
    # tag already (global__2026-12-12_70d_G16) is not doubled (2026-12-12: global__..._G16__2026-12-12_70d_G16)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    partial = out + ".partial"
    settings = dict(_settings(start, days, region, cam_limit, hmax, min_drop, reach_km, max_sun_alt, min_alt, catalog),
                    supplement=supplement, **({"selection": sel} if PK.restricted(sel) else {}),
                    **({"reach_sigma": reach_sigma} if reach_sigma else {}))
    con = open_partial(partial, settings, fresh)
    b_row = con.execute("SELECT value FROM meta WHERE key = 'bright'").fetchone()
    bright = bool(b_row and json.loads(b_row[0]))                  # a partial build from before 1.9.0 goes on without them
    os.environ["PYSYZYGOS_BRIGHT"] = "1" if bright else "0"       # (brightstars.py; inherited by the workers)
    done_nums = {r[0] for r in con.execute("SELECT number FROM done")}
    n_events = con.execute("SELECT COUNT(*) FROM events").fetchone()[0] + \
        (con.execute("SELECT SUM(n) FROM chunks").fetchone()[0] or 0)
    todo = [r for r in rows if int(r["number"]) not in done_nums]
    say(f"pre-screen {name}: {len(rows)} asteroids, {start} + {days:g} d, G <= {cam_limit:g}, reach {reach_km:g} km, "
        f"region {region or 'whole Earth (shadow elements of every event, ' + str(ST.DTYPE.itemsize) + ' B each)'}")
    if done_nums:
        say(f"  resuming {partial}: {len(done_nums)} asteroids done, {n_events} events so far, {len(todo)} to go")

    # the chunk plan from the memory model and the free memory
    steps = int(round((et1 - et0 + 2 * PAD_S) / 600.0)) + 1
    avail, total, swap = mem_status()
    budget = max_mem if max_mem else (avail * mem_frac if avail else 4e9)
    if chunk:
        w = workers
    else:
        w, chunk = plan_chunks(len(todo), steps, workers, budget)
    say(f"  memory: available {_gb(avail)} of {_gb(total)}, swap used {_gb(swap)}, this process {_gb(peak_rss())}; "
        f"budget {_gb(budget)} ({'--max-mem' if max_mem else f'{mem_frac:.0%} of available'})")
    say(f"  numpy per asteroid: {steps} time steps x {BYTES_PER_STEP} B = {steps * BYTES_PER_STEP / 1e6:.2f} MB; "
        f"chunk {chunk} -> ~{_gb(chunk_bytes(chunk, steps))} + worker base ~{_gb(WORKER_BASE)}")
    say(f"  plan: {w} worker(s){f' (of {workers} asked, memory)' if w < workers else ''} x chunk {chunk} "
        f"= ~{_gb(w * (WORKER_BASE + chunk_bytes(chunk, steps)))} peak, "
        f"{-(-len(todo) // chunk) if todo else 0} chunks, progress saved after each")

    import signal

    def _term(*_):
        raise KeyboardInterrupt("terminated")
    try:
        signal.signal(signal.SIGTERM, _term)                     # GUI Stop: save and stop like Ctrl-C
    except ValueError:                                           # not the main thread
        pass
    t0, n_done = time.time(), 0
    pos, pending, wpeak, wbase = 0, {}, 0, 0
    P.single_thread_workers()
    ex = ProcessPoolExecutor(max_workers=w, mp_context=multiprocessing.get_context(mp_start),
                             initializer=_init, initargs=(HOME, catalog, cam_limit))
    try:
        while pos < len(todo) or pending:
            # keep w + 1 chunks in flight; smaller chunks, or a pause, when the free memory runs low
            while pos < len(todo) and len(pending) < w + 1:
                a_now = mem_status()[0]
                if a_now is not None and a_now < 2 * chunk_bytes(chunk, steps) and chunk > MIN_CHUNK:
                    chunk = max(MIN_CHUNK, chunk // 2)
                    say(f"  low memory ({_gb(a_now)} available): chunk now {chunk}")
                if a_now is not None and a_now < chunk_bytes(chunk, steps) and pending:
                    break                                                     # wait for a running chunk first
                job = todo[pos:pos + chunk]
                pending[ex.submit(_chunk_job, (job, et0, et1, opt))] = len(job)
                pos += len(job)
            fin, _ = wait(list(pending), return_when=FIRST_COMPLETED)
            for f in fin:
                pending.pop(f)
                ev, nums, wp, wa, dt = f.result()
                with con:
                    if region is None:
                        con.execute("INSERT INTO chunks VALUES (?, ?)", (len(ev), ev.tobytes()))
                    else:
                        con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)", ev)
                    con.executemany("INSERT OR IGNORE INTO done VALUES (?)", [(x,) for x in nums])
                n_done += len(nums)
                n_events += len(ev)
                wpeak, wbase = max(wpeak, wp or 0), max(wbase, wa or 0)
                el = time.time() - t0
                rate = n_done / el
                a_now, _, sw = mem_status()
                say(f"  {len(done_nums) + n_done}/{len(rows)} asteroids ({(len(done_nums) + n_done) / len(rows):.1%}), "
                    f"{n_events} events | chunk {len(nums)} in {dt:.0f} s, {rate:.0f} ast/s, elapsed {_hms(el)}, "
                    f"ETA {_hms((len(todo) - n_done) / rate)} | mem available {_gb(a_now)}, swap used {_gb(sw)}, "
                    f"worker peak RSS {_gb(wpeak)} (incl. mapped index pages), own after chunk {_gb(wbase or None)}; "
                    f"est chunk ~{_gb(chunk_bytes(len(nums), steps))}")
    except BaseException as e:
        try:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)          # a second Stop must not break the cleanup
        except ValueError:
            pass
        procs = list((getattr(ex, "_processes", None) or {}).values())
        ex.shutdown(wait=False, cancel_futures=True)
        for p in procs:                                            # running chunks are lost anyway: end them now,
            if p.is_alive():                                       # not after minutes (and never leave orphans that
                p.terminate()                                      # hold the GUI's output pipe open)
        for p in procs:
            p.join(5)
        con.close()
        say(f"pre-screen stopped ({type(e).__name__}: {e}); {len(done_nums) + n_done} of {len(rows)} asteroids saved in "
            f"{partial} - rerun the same command to resume")
        raise
    ex.shutdown()
    S.add("screen (workers)", time.time() - t0, n_done, "asteroids this run")
    t_w = time.time()
    meta = dict(name=name, start=start, days=days, et0=et0, et1=et1, region=region, cam_limit=cam_limit,
                hmax=hmax, min_drop=min_drop, reach_km=reach_km, max_sun_alt=max_sun_alt, min_alt=min_alt,
                asteroids_screened=len(rows), sbdb_fetched=fetched, built=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
                build_s=round(time.time() - t0), catalog=os.path.basename(str(catalog)), version=__version__,
                resumed=bool(done_nums), supplement=supplement, bright=bright, workers=w, reach_sigma=reach_sigma, **sel)
    if region is None:
        n_ev, n_ast = _write_global(con, out, meta)
        con.close()
        os.remove(partial)
        S.add("write", time.time() - t_w, n_ev, "events")
        say(f"  indexing (a lat/lon box per track, for fast site and region queries) ...")
        with S.step("index (lat/lon box per track)", n_ev, "events"):
            index(out, w)
    else:
        with con:
            con.execute("DELETE FROM meta")
            con.executemany("INSERT INTO meta VALUES (?, ?)", [(k, json.dumps(v)) for k, v in meta.items()])
            con.execute("DROP TABLE done")
            con.execute("DROP TABLE chunks")
        con.execute("VACUUM")
        n_ev, n_ast = con.execute("SELECT COUNT(*), COUNT(DISTINCT number) FROM events").fetchone()
        con.close()
        L_replace(partial, out)
        S.add("write", time.time() - t_w, n_ev, "events")
    S.info.update(events=n_ev, asteroids=n_ast, resumed=bool(done_nums), output=os.path.basename(out))
    S.emit()
    say(f"pre-screen written: {out}: {n_ev} events of {n_ast} asteroids (of {len(rows)}), {_hms(time.time() - t0)}")
    return out, n_ev, n_ast


def _write_global(con, out, meta):
    """The chunks of a global build -> one ST.DTYPE array sorted by time (out, memory-mapped, so the parent never holds
    all events at once) + its meta (out without .npy + .json). Returns (events, asteroids).

    con: sqlite3.Connection, the progress file (chunks)
    out: str, the .global.npy written
    meta: dict, the meta written next to it
    Returns: (events int, asteroids int)
    """
    n = con.execute("SELECT COALESCE(SUM(n), 0) FROM chunks").fetchone()[0]
    folder = os.path.dirname(os.path.abspath(out))
    tmp_u = os.path.join(folder, f".unsorted_{os.getpid()}.npy")
    tmp_s = out + f".{os.getpid()}.tmp.npy"
    try:
        u = np.lib.format.open_memmap(tmp_u, mode="w+", dtype=ST.DTYPE, shape=(n,))
        i = 0
        for k, blob in con.execute("SELECT n, data FROM chunks"):
            u[i:i + k] = np.frombuffer(blob, ST.DTYPE)
            i += k
        order = np.argsort(u["et"], kind="stable")
        srt = np.lib.format.open_memmap(tmp_s, mode="w+", dtype=ST.DTYPE, shape=(n,))
        for b0 in range(0, n, 1_000_000):
            srt[b0:b0 + 1_000_000] = u[order[b0:b0 + 1_000_000]]
        n_ast = int(len(np.unique(srt["number"]))) if n else 0
        srt.flush()
        del srt, u, order                                    # unmapped before the rename (Windows needs it)
        meta = dict(meta, kind="global", n_events=int(n), n_asteroids=n_ast, dtype=str(ST.DTYPE.descr))
        mtmp = _meta_path(out) + ".tmp"
        with open(mtmp, "w") as f:
            json.dump(meta, f, indent=1)
        L_replace(tmp_s, out)
        L_replace(mtmp, _meta_path(out))
    finally:
        for p in (tmp_u, tmp_s):
            if os.path.exists(p):
                os.remove(p)
    return int(n), n_ast


# ---------------------------------------------------------------- use
def is_global(path):
    """A whole-Earth pre-screen: one file (.global.npy) or a local folder of its G/H slices (.slices).

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    Returns: bool
    """
    return str(path).endswith(".global.npy") or is_sliced(path)


def is_sliced(path):
    """A whole-Earth pre-screen kept in its G/H slices (prescreen_slices.split into prescreen/, or a share folder):
    <name>.slices/ with the slice files and SLICE_META (the entry); a pick reads only the slices it needs.

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    Returns: bool
    """
    return str(path).rstrip("/").rstrip(os.sep).endswith(".slices")


SLICE_META = "meta.json"        # in a .slices folder: its entry (prescreen_slices.split)


def _sliced_meta(path):
    """The meta (list entry) of a local .slices folder: its SLICE_META file, else the folder's list.

    path: str, the .slices folder
    Returns: dict
    """
    path = str(path).rstrip("/").rstrip(os.sep)
    mp = os.path.join(path, SLICE_META)
    if os.path.exists(mp):
        with open(mp) as f:
            return json.load(f)
    from pysyzygos import prescreen_slices as SL           # a folder split before meta.json: its list's entry
    man = SL.load(os.path.join(os.path.dirname(path) or ".", SL.MANIFEST)) or {}
    for e in man.get("prescreens", []):
        if e.get("folder") == os.path.basename(path):
            return e
    raise ValueError(f"{path}: no {SLICE_META} and no entry in {SL.MANIFEST}")


def _meta_path(path):
    """The meta file of a .global.npy (<name>.global.json).

    path: str
    Returns: str
    """
    return str(path)[:-len(".npy")] + ".json"


def read_meta(path):
    """The meta of any pre-screen (.db meta table, .global.json, or a slices entry).

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    Returns: dict
    """
    if is_sliced(path):
        return _sliced_meta(path)
    if is_global(path):
        with open(_meta_path(path)) as f:
            return json.load(f)
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {k: json.loads(v) for k, v in con.execute("SELECT key, value FROM meta")}
    finally:
        con.close()


NUMBERS_BLOCK = 500_000   # rows per block of numbers(): progress after each (~0.3 s from memory)


def numbers(path, et0, et1, gmax=None, progress=None):
    """The asteroid numbers with events of a region pre-screen between et0 and et1 (+- HALF_MAX_S: the stored time
    is the Earth-centre one, the site's can be hours away for slow asteroids), with a star no fainter than gmax (the
    pick's star limit: the pick never uses fainter stars, screen.screen caps at cam_limit; same Gaia G). A pre-screen
    built to G 16 keeps ~1 in 6 asteroids, to G 13.2 only ~1 in 40.
    The table is read straight through (NOT INDEXED), not via the time index: a pick window covers most of a
    pre-screen, and the index visits the rows in random order (2026-11-26: a 1.1 GB file of 8.7 M events, 37 s with
    the file in RAM vs 4.6 s straight through; from a disk many minutes, the pick looked hung). It goes in blocks of
    NUMBERS_BLOCK rows by rowid (the table's own order: still one pass through the file); progress(fraction) is
    called after each block.

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder) (a region one)
    et0, et1: float, ET (TDB seconds past J2000), the window
    gmax: float or None, G mag, the pick's star limit
    progress: callable or None
    Returns: set of int, asteroid numbers
    """
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    g = 99.0 if gmax is None else float(gmax) + 1e-4
    out = set()
    try:
        lo, hi = con.execute("SELECT MIN(rowid), MAX(rowid) FROM events").fetchone()
        if lo is None:
            return out
        for a in range(int(lo), int(hi) + 1, NUMBERS_BLOCK):
            b = min(a + NUMBERS_BLOCK - 1, int(hi))
            out.update(int(r[0]) for r in con.execute(
                "SELECT number FROM events NOT INDEXED WHERE rowid BETWEEN ? AND ? AND et BETWEEN ? AND ? AND g <= ?",
                (a, b, et0 - HALF_MAX_S, et1 + HALF_MAX_S, g)))
            if progress:
                progress((b - int(lo) + 1) / (int(hi) - int(lo) + 1))
        return out
    finally:
        con.close()


# ---------------------------------------------------------------- global pre-screens: queries
SELECT_CHUNK = 2_000_000   # rows per read of select(): ~160 MB of events (+ 48 MB of index) at a time


def _npy_layout(path):
    """(rows, dtype, data offset) of a .npy file, from its header.

    path: str, a .npy file
    Returns: (rows int, dtype numpy.dtype, offset int)
    """
    with open(path, "rb") as f:
        v = np.lib.format.read_magic(f)
        shape, _, dtype = (np.lib.format.read_array_header_1_0(f) if v == (1, 0) else
                           np.lib.format.read_array_header_2_0(f))
        return int(shape[0]), dtype, f.tell()


def _read_rows(path, layout, start, n):
    """Rows start..start+n of a .npy file by a plain read (not memory-mapped: the process does not keep the pages).

    path: str, a .npy file
    layout: tuple of _npy_layout
    start: int, first row
    n: int, rows
    Returns: structured ndarray
    """
    rows, dtype, off = layout
    with open(path, "rb") as f:
        f.seek(off + start * dtype.itemsize)
        return np.fromfile(f, dtype=dtype, count=n)


def _row_of_et(path, layout, et):
    """First row with et >= et in a time-sorted .npy (np.searchsorted, side left) by bisection on single rows: ~27
    reads. (np.searchsorted on the memory-mapped field copies the strided column first and so reads every page of
    the file: 6.4 GB of RSS for the 70-day file.)

    path: str, a time-sorted .npy (field et)
    layout: tuple of _npy_layout
    et: float, ET (TDB seconds past J2000)
    Returns: int, row
    """
    rows, dtype, off = layout
    lo, hi = 0, rows
    with open(path, "rb") as f:
        while lo < hi:
            mid = (lo + hi) // 2
            f.seek(off + mid * dtype.itemsize)
            if np.fromfile(f, dtype=dtype, count=1)["et"][0] < et:
                lo = mid + 1
            else:
                hi = mid
    return lo


def _sources(path, gmax=None, hmax=None):
    """[(events file, index file or None)] holding the events of a global pre-screen for stars to gmax, asteroids to
    hmax: the file itself, or the needed slices of a sliced one (prescreen_slices.choose).

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder) (a global or sliced one)
    gmax, hmax: float or None, the limits
    Returns: list of (events path str, index path str or None)
    """
    if not is_sliced(path):
        ip = _idx_path(path)
        return [(str(path), ip if os.path.exists(ip) else None)]
    from pysyzygos import prescreen_slices as SL
    sl, _, _ = SL.choose(read_meta(path), gmax, hmax)
    return [(os.path.join(path, x["file"]), os.path.join(path, x["idx_file"])) for x in sl if x["rows"]]


def read_bytes(path, meta=None, opt=None):
    """Bytes a pick (opt: cam_limit, hmax) reads from this pre-screen at most: the needed slices of a sliced one, the
    files of the others. best_fit prefers the smaller of equal builds.

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    meta: dict or None (read_meta)
    opt: dict or None (cam_limit, hmax)
    Returns: int, bytes
    """
    opt = opt or {}
    if is_sliced(path):
        from pysyzygos import prescreen_slices as SL
        sl, _, _ = SL.choose(meta or read_meta(path), opt.get("cam_limit"), opt.get("hmax"))
        return sum(int(x.get("bytes", 0)) + int(x.get("idx_bytes", 0)) for x in sl)
    return sum(os.path.getsize(p) for p in ([path, _idx_path(path)] if is_global(path) else [path]) if os.path.exists(p))


def select(path, et0=None, et1=None, gmax=None, with_index=False, hmax=None, progress=None):
    """Events of a global pre-screen whose track touches et0..et1 (default: all) with a star G <= gmax: a ST.DTYPE
    array in memory, sorted by time. The files are sorted by time: a window reads only its part, in SELECT_CHUNK
    rows at a time by plain reads (one pass; memory = the result plus one chunk; until 2026-11-28 the whole window part
    was memory-mapped and gone through several times: 6.9 GB for 20 days of the 70-day file, the machine swapped).
    A sliced pre-screen reads only the slices for gmax and hmax (None: all H). with_index: also the index rows
    (ST.IDX_DTYPE, or None without an index file). progress(fraction, bytes to read) after each chunk.

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder) (a global or sliced one)
    et0, et1: float or None, ET, the window (None: all)
    gmax: float or None, G mag
    with_index: bool, also the index rows
    hmax: float or None, H limit (sliced: which slices)
    progress: callable or None
    Returns: ST.DTYPE array, or (events, IDX_DTYPE array) with with_index
    """
    srcs, parts = _sources(path, gmax, hmax), []
    for ep, ip in srcs:
        lay = _npy_layout(ep)
        i0, i1 = 0, lay[0]
        if et0 is not None and lay[0]:
            i0, i1 = _row_of_et(ep, lay, et0 - HALF_MAX_S), _row_of_et(ep, lay, et1 + HALF_MAX_S)
        parts.append((ep, ip, lay, _npy_layout(ip) if (with_index and ip) else None, i0, i1))
    total = sum(i1 - i0 for *_, i0, i1 in parts)
    nbytes = sum((i1 - i0) * (lay[1].itemsize + (il[1].itemsize if il else 0)) for _, _, lay, il, i0, i1 in parts)
    evs, bs, done = [], [], 0
    for ep, ip, lay, il, i0, i1 in parts:
        for j in range(i0, i1, SELECT_CHUNK):
            k = min(SELECT_CHUNK, i1 - j)
            a = _read_rows(ep, lay, j, k)
            m = np.ones(k, bool)
            if et0 is not None:
                m &= (a["et"] + a["half"] >= et0) & (a["et"] - a["half"] <= et1)
            if gmax is not None:
                m &= a["g"] <= gmax + 1e-4
            evs.append(a[m])
            if il:
                bs.append(_read_rows(ip, il, j, k)[m])
            del a
            done += k
            if progress:
                progress(done / max(total, 1), nbytes)
    ev = np.concatenate(evs) if evs else np.zeros(0, ST.DTYPE)
    b = (np.concatenate(bs) if bs else np.zeros(0, ST.IDX_DTYPE)) if with_index and all(x[3] for x in parts) else None
    if len(parts) > 1 and len(ev):                           # slices: each sorted by time, together not
        order = np.argsort(ev["et"], kind="stable")
        ev = ev[order]
        b = b[order] if b is not None else None
    if not with_index:
        return ev
    return ev, b


def _idx_path(path):
    """The index file of a .global.npy (<name>.global.idx.npy).

    path: str
    Returns: str
    """
    return str(path)[:-len(".npy")] + ".idx.npy"


def has_index(path):
    """True if the global pre-screen has its index (sliced ones always do).

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    Returns: bool
    """
    return is_sliced(path) or os.path.exists(_idx_path(path))


def _index_job(args):
    """Worker task: shadowtrack.bounds of one block of events.

    args: (path str, i0 int, i1 int, reach_km float, min_alt float, max_sun_alt float)
    Returns: (i0 int, IDX_DTYPE array)
    """
    path, i0, i1, reach_km, min_alt, max_sun_alt = args
    ev = np.array(np.load(path, mmap_mode="r")[i0:i1])
    return i0, ST.bounds(_W["spice"], ev, reach_km, min_alt, max_sun_alt)


def _init_spice(folder):
    """Worker start: chdir to the data folder and load SPICE kernels.

    folder: str, the data folder
    Returns: None
    """
    import spiceypy as spice
    from pysyzygos import screen as SC
    os.chdir(folder)
    SC.load_kernels(spice, folder)
    _W.update(spice=spice)


def index(path, workers=4, block=100_000):
    """Write the index of a global pre-screen (<name>.global.idx.npy): per event the lat/lon box of its track's
    usable part (ST.bounds with the build's limits). Site and region queries then test only events whose box comes
    near (about 1 in 20 for a site). Worker processes; minutes for a month.

    path: str, the .global.npy
    workers: int, worker processes
    block: int, events per task
    Returns: str, the index's path
    """
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    from pysyzygos.home import HOME
    from pysyzygos import pick as P
    m = read_meta(path)
    n = len(np.load(path, mmap_mode="r"))
    out = _idx_path(path)
    tmp = out + f".{os.getpid()}.tmp.npy"
    idx = np.lib.format.open_memmap(tmp, mode="w+", dtype=ST.IDX_DTYPE, shape=(n,))
    jobs = [(path, i, min(n, i + block), m["reach_km"], m["min_alt"], m["max_sun_alt"]) for i in range(0, n, block)]
    t0, done = time.time(), 0
    P.single_thread_workers()
    try:
        with ProcessPoolExecutor(max_workers=max(1, workers), mp_context=multiprocessing.get_context("spawn"),
                                 initializer=_init_spice, initargs=(HOME,)) as ex:
            for i0, b in ex.map(_index_job, jobs):
                idx[i0:i0 + len(b)] = b
                done += len(b)
                el = time.time() - t0
                print(f"  index: {done}/{n} events, {_hms(el)}, ETA {_hms(el / done * (n - done))}", file=sys.stderr,
                      flush=True)
        idx.flush()
        del idx
        L_replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return out


NEAR_BLOCK = 200000        # site_numbers: events per block of the index test (~0.5 GB of temporaries)
SITE_BLOCK = 100000        # site_numbers: events per site_mask call (progress after each)


def site_numbers(path, spice, et0, et1, lat, lon, ele_m, opt, log=None):
    """The asteroids of a global pre-screen with an event that can be seen from this site (ST.site_mask) in the
    window. opt: cam_limit, reach_km, min_alt, max_sun_alt (the pick's), widening {number: km} (reach.py), only:
    the asteroid numbers to test (None: all). With an index, only events whose track box
    comes within reach of the site are tested. opt hmax: a sliced pre-screen reads only the slices up to it. log(text):
    progress lines every few seconds (a big window takes minutes: the pick must not look hung).
    Returns (numbers set, events in the window, events tested).

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder) (a global or sliced one)
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the pick's window
    lat, lon: float, deg; ele_m: float, m (the site)
    opt: dict of the pick's limits (cam_limit, hmax, reach_km, min_alt, max_sun_alt, selection, ...)
    log: callable(str) or None
    Returns: (numbers set of int, events in the window int, events tested int)
    """
    from pysyzygos import fastkernels as FK                  # NumPy, or the optional Numba versions (same result)
    t0, last, warned = time.time(), [0.0], []

    def say(text):
        now = time.time()
        if log and now - last[0] >= 3.0:
            last[0] = now
            log(f"  site test: {text}, {now - t0:.0f} s")

    def reading(frac, nbytes):
        if log and not warned:
            warned.append(1)
            avail = mem_status()[0]
            log(f"  site test: reading the window, {nbytes / 1e9:.2f} GB" + (f" (memory available {avail / 1e9:.1f} GB)"
                                                                             if avail else "") + f"; {FK.engine()}")
            if avail is not None and avail < 2 * nbytes:
                log(f"  WARNING: little free memory for this pre-screen window ({avail / 1e9:.1f} GB available): "
                    "the machine may swap. A smaller star limit or window, or local slices (pysyzygos prescreen "
                    "split FILE --local), read less.")
        say(f"reading {frac:.0%}")
    ev, b = select(path, et0, et1, opt.get("cam_limit"), with_index=True, hmax=opt.get("hmax"), progress=reading)
    n_win = len(ev)
    if opt.get("only") is not None:                          # only these asteroids matter (the pick's groups)
        m = np.isin(ev["number"], np.asarray(list(opt["only"]), dtype=ev["number"].dtype))
        ev, b = ev[m], (b[m] if b is not None else None)
    wide = opt.get("widening") or {}                         # the n-sigma reach (reach.py): km per asteroid
    wn = np.array(sorted(wide), dtype=np.int64)
    wk = np.array([wide[k] for k in wn.tolist()], float)

    def reach_of(e):
        if not wide:
            return opt["reach_km"]
        n = e["number"].astype(np.int64)
        i = np.clip(np.searchsorted(wn, n), 0, len(wn) - 1)
        return opt["reach_km"] + np.where(wn[i] == n, wk[i], 0.0)
    if b is not None:                                        # in blocks: the index test's arrays are (events, 33)
        near = np.zeros(len(ev), bool)
        for i in range(0, len(ev), NEAR_BLOCK):
            e = ev[i:i + NEAR_BLOCK]
            near[i:i + NEAR_BLOCK] = FK.near_site(b[i:i + NEAR_BLOCK], e, lat, lon, reach_of(e), opt["min_alt"])
            say(f"index test {min(i + NEAR_BLOCK, len(ev)) / len(ev):.0%} of {len(ev)} events")
        ev = ev[near]
    keep = np.zeros(len(ev), bool)
    for i in range(0, len(ev), SITE_BLOCK):                  # time-sorted: each block spans a short time
        e = ev[i:i + SITE_BLOCK]
        keep[i:i + SITE_BLOCK] = FK.site_mask(spice, e, lat, lon, ele_m, reach_of(e), opt["min_alt"], opt["max_sun_alt"])
        say(f"site geometry {min(i + SITE_BLOCK, len(ev)) / len(ev):.0%} of {len(ev)} events")
    return {int(x) for x in ev["number"][keep]}, n_win, len(ev)


def extract(path, box, out=None, start=None, days=None, gmax=None, name=None):
    """A region pre-screen (SQLite, like a region build) cut from a global one: the events whose ground track
    touches the box (ST.region_mask with the global build's limits), optionally for a shorter window and a brighter
    star limit. Seconds instead of a build. Returns (out, events, asteroids).

    path: str, the .global.npy
    box: dict(lat_min, lat_max, lon_min, lon_max) deg
    out: str or None, the .db written
    start: str or None, YYYY-MM-DD; days: float or None (a shorter window)
    gmax: float or None, G mag
    name: str or None
    Returns: (out str, events int, asteroids int)
    """
    import spiceypy as spice
    from pysyzygos.home import HOME
    from pysyzygos import screen as SC
    SC.load_kernels(spice, HOME)
    m = read_meta(path)
    start, days = start or m["start"], float(days or m["days"])
    et0 = spice.str2et(f"{start}T00:00:00")
    et1 = et0 + days * 86400.0
    if et0 < m["et0"] - 1 or et1 > m["et1"] + 1:
        raise RuntimeError(f"window {start} + {days:g} d not in the global pre-screen ({m['start']} + {m['days']:g} d)")
    gmax = min(float(gmax), m["cam_limit"]) if gmax is not None else m["cam_limit"]
    ev, b = select(path, et0, et1, gmax, with_index=True)
    if b is not None:
        ev = ev[ST.hits_box(b, ev, box, m["reach_km"], m["min_alt"])]
    keep, where = ST.region_mask(spice, ev, box, m["reach_km"], m["min_alt"], m["max_sun_alt"])
    name = name or "region"
    out = out or os.path.join(os.path.dirname(path) or DIR, f"{name}__{start}_{days:g}d_G{gmax:g}.db")
    meta = dict(m, name=name, start=start, days=days, et0=et0, et1=et1, region=box, cam_limit=gmax,
                source=os.path.basename(path), extracted=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()))
    for k in ("kind", "n_events", "n_asteroids", "dtype"):
        meta.pop(k, None)
    fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=os.path.dirname(os.path.abspath(out)), suffix=".tmp")
    os.close(fd)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    e, w = ev[keep], where[keep]
    con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [(int(a["number"]), int(a["star"]), float(a["et"]), float(a["g"]), float(a["m_ast"]),
                      float(a["geo_miss"]), *[None if not np.isfinite(x) else float(x) for x in b]) for a, b in zip(e, w)])
    con.executemany("INSERT INTO meta VALUES (?, ?)", [(k, json.dumps(v)) for k, v in meta.items()])
    con.commit()
    con.close()
    L_replace(tmp, out)
    return out, int(keep.sum()), len(set(e["number"].tolist()))


def check(meta, et0, et1, lat, lon, opt):
    """Problems (list of str) using this pre-screen for a pick: window, region, and limits tighter than the pick's
    (then the pick could miss events the full screen finds). A whole-Earth pre-screen has no reach limit: inside the
    Earth's disk it holds every event at any reach; its reach_km is only the margin beyond the Earth's edge and the
    day/night line (EDGE_KM, plane km), which covers grazes and edge cases, so the pick's own reach is used.

    meta: dict, a pre-screen's meta (read_meta: start, days, region, cam_limit, hmax, reach_km, built, ...)
    et0, et1: float, ET (TDB seconds past J2000), the pick's window
    lat, lon: float, deg, the site
    opt: dict of the pick's limits (cam_limit, hmax, reach_km, min_alt, max_sun_alt, selection, ...)
    Returns: list of str ([] = fits)
    """
    out = []
    if et0 < meta["et0"] - 1 or et1 > meta["et1"] + 1:
        out.append(f"window not covered (pre-screen {meta['start']} + {meta['days']:g} d)")
    if not contains(meta, lat, lon):
        out.append("site outside the pre-screen's region")
    for k, label, worse in (("cam_limit", "star limit", lambda p, b: p > b + 1e-9),
                            ("reach_km", "reach", lambda p, b: p > b + 1e-9),
                            ("min_drop", "minimum drop", lambda p, b: p < b - 1e-9),
                            ("max_sun_alt", "Sun limit", lambda p, b: p > b + 1e-9),
                            ("min_alt", "minimum altitude", lambda p, b: p < b - 1e-9)):
        if k == "reach_km" and not meta.get("region"):        # whole Earth: no reach limit (see above)
            continue
        if k in opt and worse(opt[k], meta[k]):
            out.append(f"{label} {opt[k]:g} beyond the pre-screen's {meta[k]:g}")
    if meta.get("region") and opt.get("reach_sigma", 0) > (meta.get("reach_sigma") or 0):   # reach.py
        out.append(f"reach from the {opt['reach_sigma']}-sigma limit, the pre-screen's from the "
                   f"{meta.get('reach_sigma') or 0}-sigma limit")
    if opt.get("supplement") and not meta.get("supplement"):
        out.append("built without the high-RUWE supplement")
    if opt.get("hmax_all") or (meta.get("hmax") is not None and opt.get("hmax") is not None and opt["hmax"] > meta["hmax"]):
        out.append(f"H limit beyond the pre-screen's ({meta.get('hmax')})")
    from pysyzygos import picks as PK                         # a pre-screen of some asteroid groups / an a range only
    out += PK.selection_covers(meta_selection(meta), opt.get("selection"))
    return out


def meta_selection(meta):
    """The asteroid selection a pre-screen was built with (picks.selection; all asteroids for older builds).

    meta: dict, a pre-screen's meta (read_meta: start, days, region, cam_limit, hmax, reach_km, built, ...)
    Returns: dict of picks.selection
    """
    from pysyzygos import picks as PK
    return PK.selection(meta.get("groups"), meta.get("a_min"), meta.get("a_max"), meta.get("a_exclude", False))


def age_days(meta):
    """Days since the build (orbits of that day: rebuild after a few weeks).

    meta: dict, a pre-screen's meta (read_meta: start, days, region, cam_limit, hmax, reach_km, built, ...)
    Returns: float or None, days
    """
    try:
        import calendar
        return (time.time() - calendar.timegm(time.strptime(meta["built"][:19], "%Y-%m-%dT%H:%M:%S"))) / 86400
    except (KeyError, ValueError, TypeError):
        return None


def counts(path):
    """(events, asteroids) of a pre-screen file.

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    Returns: (events, asteroids): ints or None
    """
    if is_global(path):
        m = read_meta(path)
        return m.get("n_events"), m.get("n_asteroids")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return con.execute("SELECT COUNT(*), COUNT(DISTINCT number) FROM events").fetchone()
    finally:
        con.close()


def best_fit(et0, et1, lat, lon, opt, folder=DIR):
    """The pre-screen to use for a pick: (path, meta) of the newest build that fits (check() empty), or (None, None);
    plus [(path, meta, problems)] of the others, for the message.

    et0, et1: float, ET (TDB seconds past J2000), the pick's window
    lat, lon: float, deg, the site
    opt: dict of the pick's limits (cam_limit, hmax, reach_km, min_alt, max_sun_alt, selection, ...)
    folder: str, the pre-screen folder
    Returns: (path, meta, others list of (path, meta, problems)) ((None, None, others) without a fit)
    """
    fits, other = [], []
    for p, m in list_files(folder):
        bad = check(m, et0, et1, lat, lon, opt)
        (other.append((p, m, bad)) if bad else fits.append((p, m)))
    if not fits:
        return None, None, other
    p, m = max(fits, key=lambda x: preference(x[0], x[1], opt))
    return p, m, other


def preference(path, meta, opt=None):
    """Order of the fitting pre-screens (the largest is used): the newest build, then the shorter window, then the
    fewest bytes to read (a local sliced copy or a smaller fetched one before the full file of the same build).

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    meta: dict, a pre-screen's meta (read_meta: start, days, region, cam_limit, hmax, reach_km, built, ...)
    opt: dict or None (cam_limit, hmax)
    Returns: tuple, a sort key (larger = preferred)
    """
    try:
        nb = read_bytes(path, meta, opt)
    except (OSError, ValueError, KeyError):
        nb = float("inf")
    return meta.get("built", ""), -float(meta["days"]), -nb


def list_files(folder=DIR):
    """[(path, meta)] of the region (.db) and global (.global.npy + .json) pre-screens in folder.

    folder: str, the pre-screen folder
    Returns: list of (path str, meta dict)
    """
    out = []
    paths = glob.glob(os.path.join(folder, "*.db")) + \
        [p for p in glob.glob(os.path.join(folder, "*.global.npy")) if os.path.exists(_meta_path(p))] + \
        [p for p in glob.glob(os.path.join(folder, "*.slices")) if os.path.isfile(os.path.join(p, SLICE_META))]
    for p in sorted(paths):
        try:
            out.append((p, read_meta(p)))
        except (sqlite3.Error, OSError, ValueError):
            continue
    return out


def remove(path):
    """Delete a pre-screen (a global one with its meta file; a sliced one: its folder and list entry).

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    Returns: None
    """
    if is_sliced(path):
        from pysyzygos import prescreen_slices as SL
        path = str(path).rstrip("/").rstrip(os.sep)
        SL.withdraw(os.path.basename(path)[:-len(".slices")], os.path.dirname(path) or ".", log=lambda *a: None)
        return
    for p in ([path, _meta_path(path), _idx_path(path)] if is_global(path) else [path]):
        if os.path.exists(p):
            os.remove(p)


# ------------------------------------------------------------------------- shared pre-screens (mirror)
MANIFEST = "prescreens.json"
SHARE_DIR = os.path.join("release", "world-prescreens")
SHARE_KEYS = ("start", "days", "et0", "et1", "region", "cam_limit", "hmax", "min_drop", "reach_km", "max_sun_alt",
              "min_alt", "supplement", "bright", "asteroids_screened", "n_events", "n_asteroids", "built", "build_s", "version",
              "groups", "a_min", "a_max", "a_exclude")


def _files(path):
    """The files of a global pre-screen to share: events, index, then the meta file (list_files sees a pre-screen
    only once its .json is there, so a fetch writes it last).

    path: str, the .global.npy
    Returns: list of str, paths
    """
    return [p for p in (path, _idx_path(path)) if os.path.exists(p)] + [_meta_path(path)]


def _sha(path):
    """SHA-256 hex digest of a file (read in blocks).

    path: str
    Returns: str
    """
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""):
            h.update(c)
    return h.hexdigest()


def _tar_xz(folder, names, dst):
    """Pack the files names (in folder, no directory part) into dst (.tar.xz): tar + the xz program on all cores if
    both are there, else Python's tarfile with lzma (same format).

    folder: str, where the files are
    names: list of str, file names in it
    dst: str, the .tar.xz written
    Returns: None
    """
    import shutil, subprocess, tarfile
    tmp = dst + ".part"
    if shutil.which("tar") and shutil.which("xz"):
        with open(tmp, "wb") as out:
            tar = subprocess.Popen(["tar", "-cf", "-", "-C", folder] + list(names), stdout=subprocess.PIPE)
            subprocess.run(["xz", "-T0", "-6", "-c"], stdin=tar.stdout, stdout=out, check=True)
            tar.stdout.close()
            if tar.wait() != 0:
                raise RuntimeError("tar failed")
    else:
        with tarfile.open(tmp, "w:xz", preset=6) as t:
            for n in names:
                t.add(os.path.join(folder, n), arcname=n)
    os.replace(tmp, dst)


def catalog_info(name):
    """What the pre-screen's catalog was: {'folder', 'format', 'build_id', 'gmax', 'pm_epoch'} from its catalog.json
    (the folder itself, or the same name without .new / .old after an upgrade swapped it in), else {'folder': name}.

    name: str, the catalog folder
    Returns: dict
    """
    out = {"folder": name}
    for d in (name, name.rsplit(".", 1)[0] if name.endswith((".new", ".old")) else None):
        p = os.path.join(d, "catalog.json") if d else None
        if p and os.path.isfile(p):
            with open(p) as f:
                c = json.load(f)
            dv = c.get("data_version") or (("2.1" if c.get("pm_epoch") else "2.0") if c.get("format") == 2 else None)
            out.update(format=c.get("format", 1), build_id=c.get("build_id"), gmax=c.get("gmax"),   # data_version
                       pm_epoch=(c.get("pm_epoch") or {}).get("date"), data_version=dv)   # as starcat.data_version
            break
    return out


def publish(path, dest=SHARE_DIR, log=print, remote=None):
    """Pack a global pre-screen for the mirror: <name>.tar.xz (events, index, meta) + <name>.tar.xz.sha256 in the share
    folder, and its entry in the folder's prescreens.json (settings, catalog, the archive's and each file's size and
    SHA-256; replaces an entry of the same name). The list starts from the share folder's and the mirror's current
    one (remote: mirror folders, default mirrors(); [] for none), so a pre-screen built on another machine keeps its
    entry. Upload those to the mirror's pre-screen folder (world-prescreens/). Returns the entry.

    path: str, the .global.npy
    dest: str, the share folder
    log: callable(str), progress lines
    remote: list of str or None, mirror URLs whose list is merged (None: mirrors(); []: none)
    Returns: dict, the entry
    """
    if not is_global(path):
        sys.exit("only global (whole-Earth) pre-screens are shared: a region one is cut from them in seconds")
    if is_sliced(path):
        sys.exit("a sliced pre-screen: publish the merged .global.npy (pysyzygos prescreen split makes the slices)")
    m = read_meta(path)
    cuts = (float(m.get("min_alt") or 0.0), float(m.get("max_sun_alt") or 0.0))
    if cuts != SHARED_CUTS:                                  # shared = any site: the geometric horizon, star and Sun
        sys.exit(f"built with star altitude >= {cuts[0]:g} and Sun <= {cuts[1]:g} deg: shared pre-screens must use "
                 f"{SHARED_CUTS[0]:g} and {SHARED_CUTS[1]:g} (sites' horizons and limits apply in their own pick and search)")
    if not has_index(path):
        log("no index yet: building it first (pysyzygos prescreen index)")
        index(path)
    os.makedirs(dest, exist_ok=True)
    name = os.path.basename(path)[:-len(".global.npy")]
    files = [dict(name=os.path.basename(p), bytes=os.path.getsize(p), sha256=_sha(p)) for p in _files(path)]
    archive = name + ".tar.xz"
    out = os.path.join(dest, archive)
    t = time.time()
    log(f"{archive}: packing {', '.join(f['name'] for f in files)} ({sum(f['bytes'] for f in files) / 1e6:.0f} MB) ...")
    _tar_xz(os.path.dirname(os.path.abspath(path)), [f["name"] for f in files], out)
    sha = _sha(out)
    with open(out + ".sha256", "w") as f:
        f.write(f"{sha}  {archive}\n")
    log(f"   {os.path.getsize(out) / 1e6:.0f} MB in {_hms(time.time() - t)}, SHA-256 {sha}")
    entry = {k: m.get(k) for k in SHARE_KEYS}
    entry.update(name=name, kind="global", catalog=catalog_info(m.get("catalog", "")), archive=archive,
                 archive_bytes=os.path.getsize(out), archive_sha256=sha, files=files, published=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()), published_with=__version__)
    mp = os.path.join(dest, MANIFEST)
    local = load_manifest(mp)
    m, there = remote_list(remote, log=lambda *a: None)
    if there is None:
        log(f"   no mirror answered: the list is this folder's only ({len((local or {}).get('prescreens', []))} "
            f"other pre-screen(s)); merge it with the mirror's later: pysyzygos prescreen merge")
    else:
        # the mirror's list is the truth: withdrawn ones (archive deleted there) leave it, and of this folder's list
        # only the pre-screens packed here and not uploaded yet (archive in this folder) are added
        there = on_mirror(there, m, log)
        local = dict(prescreens=[e for e in (local or {}).get("prescreens", [])
                                 if os.path.isfile(os.path.join(dest, e["archive"]))])
    man = merge_manifests([there, local, dict(prescreens=[entry])])
    write_manifest(man, mp)
    synced = remote is not None and list(remote) == synced_remote(dest)
    log(f"{mp}: {len(man['prescreens'])} pre-screen(s) ({', '.join(e['name'] for e in man['prescreens'])}). "
        + ("The folder is the mirror's synced copy: the sync client uploads them." if synced else
           f"Upload {archive}, {archive}.sha256 and {MANIFEST} to the mirror's pre-screen folder "
           f"(urls.URL_PRESCREEN_MIRRORS)"))
    return entry


def withdraw(name, dest=SHARE_DIR, log=print):
    """Take a shared pre-screen off the share folder (the upload folder, or the mirror's synced copy): its .tar.xz
    and .sha256 deleted, its entry dropped from the folder's prescreens.json. Returns True if it was listed or there.
    (A share folder that is not synced: delete the two files on the mirror by hand and upload the list.)

    name: str, the pre-screen's name
    dest: str, the share folder
    log: callable(str), progress lines
    Returns: bool
    """
    name = name[:-len(".tar.xz")] if name.endswith(".tar.xz") else name
    mp = os.path.join(dest, MANIFEST)
    man = load_manifest(mp) or dict(prescreens=[])
    keep = [e for e in man.get("prescreens", []) if e.get("name") != name]
    found = len(keep) != len(man.get("prescreens", []))
    for f in (name + ".tar.xz", name + ".tar.xz.sha256", name + ".tar.xz.part"):
        p = os.path.join(dest, f)
        if os.path.exists(p):
            os.remove(p)
            found = True
            log(f"   deleted {p}")
    if os.path.exists(mp) or keep:
        write_manifest(merge_manifests([dict(prescreens=keep)]), mp)
    from pysyzygos import prescreen_slices as SL               # its slices too
    found = SL.withdraw(name, dest, log=log) or found
    log(f"{name}: withdrawn from {dest} ({len(keep)} pre-screen(s) left in {MANIFEST})")
    return found


def load_manifest(src):
    """A prescreens.json from a file or a URL (http(s):// or file://), or None if it cannot be read.

    src: str, path or URL
    Returns: dict or None
    """
    try:
        if "://" in src:
            return json.loads(_get(src))
        with open(src) as f:
            return json.load(f)
    except Exception:
        return None


def merge_manifests(mans):
    """One list of shared pre-screens from several (None ones skipped): each pre-screen once; listed more than once,
    the one published last wins (an equal time: the later list). Sorted by start, then name.

    mans: list of dict or None
    Returns: dict
    """
    by = {}
    for man in mans:
        for e in (man or {}).get("prescreens", []):
            old = by.get(e.get("name"))
            if old is None or str(e.get("published") or "") >= str(old.get("published") or ""):
                by[e["name"]] = e
    items = sorted(by.values(), key=lambda e: (e.get("start") or "", e["name"]))
    return dict(format=1, about="PySyzygos shared pre-screens: pysyzygos prescreen remote / fetch",
                updated=max((str(e.get("published") or "") for e in items), default=""), prescreens=items)


def write_manifest(man, path):
    """Write a list file atomically (temp file + os.replace).

    man: dict, a shared pre-screens list (prescreens.json: format, prescreens [entries], ...)
    path: str
    Returns: None
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(man, f, indent=1)
    os.replace(path + ".tmp", path)


GONE_STATUS = (404, 410)              # the mirror's answers that mean an archive is not there (deleted)


def archive_state(url):
    """'there', 'gone' (the mirror says it does not exist) or 'unknown: <why>' (no clear answer: network error,
    timeout, a server error, an unexpected status) for one archive (a one-byte request).

    url: str, the archive's URL (http(s) or file://)
    Returns: str
    """
    if url.startswith("file://"):
        return "there" if os.path.isfile(url[len("file://"):]) else "gone"
    try:
        import requests
        r = requests.get(url, headers={"Range": "bytes=0-0"}, timeout=30, stream=True)
        code = r.status_code
        r.close()
    except Exception as e:
        return f"unknown: {str(e)[:80]}"
    if code in (200, 206):
        return "there"
    return "gone" if code in GONE_STATUS else f"unknown: HTTP {code}"


def check_archives(man, mirror, log=print, unknown=None):
    """Names of the listed pre-screens whose archive is not on the mirror (a one-byte request each). Only a clear
    'not found' counts; archives without a clear answer are listed in `unknown` (a list, if given), not as missing.

    man: dict, a shared pre-screens list (prescreens.json: format, prescreens [entries], ...)
    mirror: str, the mirror's base URL
    log: callable(str), progress lines
    unknown: list or None, gets the names without a clear answer
    Returns: list of str, names
    """
    missing = []
    for e in man.get("prescreens", []):
        st = archive_state(mirror + e["archive"])
        log(f"   {e['archive']}: {'on the mirror' if st == 'there' else 'MISSING' if st == 'gone' else st}")
        if st == "gone":
            missing.append(e["name"])
        elif st != "there" and unknown is not None:
            unknown.append(e["name"])
    return missing


def on_mirror(man, mirror, log=print):
    """The mirror's list without the pre-screens whose archive is not on the mirror (deleted there: a clear 'not
    found'; an archive that could not be checked stays in the list, with a warning).

    man: dict, a shared pre-screens list (prescreens.json: format, prescreens [entries], ...)
    mirror: str, the mirror's base URL
    log: callable(str), progress lines
    Returns: dict, the list
    """
    unknown = []
    gone = set(check_archives(man, mirror, log=lambda *a: None, unknown=unknown))
    for name in sorted(gone):
        log(f"   {name}: listed on the mirror, archive not there: left out")
    for name in sorted(unknown):
        log(f"   WARNING {name}: its archive on the mirror could not be checked: kept in the list")
    kept = [e for e in man.get("prescreens", []) if e["name"] not in gone]
    log(f"   mirror's list: {len(kept)} kept ({', '.join(e['name'] for e in kept) or 'none'}), {len(gone)} left out")
    return dict(man, prescreens=kept)


def synced_remote(dest):
    """The mirror list for a share folder that is the mirror's own folder (synced copy): the folder itself.

    dest: str, the share folder
    Returns: list of str, one file:// URL
    """
    return ["file://" + os.path.abspath(dest).rstrip(os.sep) + "/"]


def mirrors():
    """Mirror folders of shared pre-screens: env PYSYZYGOS_PRESCREEN_MIRROR (comma-separated) first, then urls.py.

    Returns: list of str, base URLs ending in '/'
    """
    from pysyzygos import urls as U
    env = [m.strip() for m in os.environ.get("PYSYZYGOS_PRESCREEN_MIRROR", "").split(",") if m.strip()]
    return [m if m.endswith("/") else m + "/" for m in env + list(U.URL_PRESCREEN_MIRRORS)]


def _get(url, timeout=90):
    """Download a URL (file:// or http(s)) as bytes.

    url: str
    timeout: float, s
    Returns: bytes
    """
    if url.startswith("file://"):
        with open(url[len("file://"):], "rb") as f:
            return f.read()
    import requests
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r.content


def remote_list(mirror_list=None, log=print):
    """(mirror, manifest) of the first mirror that answers, or (None, None).

    mirror_list: list of str or None, mirror base URLs (None: mirrors())
    log: callable(str), progress lines
    Returns: (mirror str, list dict) or (None, None)
    """
    for m in (mirrors() if mirror_list is None else mirror_list):
        try:
            return m, json.loads(_get(m + MANIFEST))
        except Exception as e:                                     # unreachable, no manifest, not JSON
            log(f"   {m}: no list ({str(e)[:80]})")
    return None, None


def _choose(items, name):
    """The list entry of that name, or for 'latest' the newest window.

    items: list of dict, list entries
    name: str, a name (with or without .global.npy) or 'latest'
    Returns: dict or None
    """
    if name in (None, "", "latest"):
        return max(items, key=lambda e: (e.get("start") or "", e.get("built") or "")) if items else None
    return next((e for e in items if e["name"] == name or e["name"] + ".global.npy" == name), None)


def fetch(name="latest", folder=DIR, mirror_list=None, log=print):
    """Download a shared pre-screen into folder: its .tar.xz (resumable), SHA-256 checked, then only the listed files
    unpacked (by name; nothing else in the archive is written), each checked again, the meta file last. Nothing is
    downloaded when the files are already there and intact. Returns the .global.npy path.

    name: str, the entry's name or 'latest'
    folder: str, the local pre-screen folder
    mirror_list: list of str or None, mirror base URLs (None: mirrors())
    log: callable(str), progress lines
    Returns: str, the .global.npy path
    """
    import shutil, tarfile
    from pysyzygos import gaia_local as GL
    m, man = remote_list(mirror_list, log)
    if not man:
        sys.exit("no pre-screen mirror answered (offline?)")
    e = _choose(man.get("prescreens", []), name)
    if e is None:
        sys.exit(f"no shared pre-screen '{name}'; available: "
                 + ", ".join(x["name"] for x in man.get("prescreens", [])))
    os.makedirs(folder, exist_ok=True)
    need = sum(f["bytes"] for f in e["files"]) + e["archive_bytes"]
    if shutil.disk_usage(folder).free < need:
        sys.exit(f"not enough disk space in {folder}: {need / 1e9:.1f} GB needed")
    log(f"{e['name']}: {e['start']} + {e['days']:g} d, G <= {e['cam_limit']:g}, {e['n_events']} events of "
        f"{e['n_asteroids']} asteroids, built {str(e.get('built'))[:10]}, from {m}")
    if all(os.path.isfile(os.path.join(folder, f["name"])) and os.path.getsize(os.path.join(folder, f["name"]))
           == f["bytes"] and _sha(os.path.join(folder, f["name"])) == f["sha256"] for f in e["files"]):
        log("   already here and intact")
        return os.path.join(folder, e["name"] + ".global.npy")
    part = os.path.join(folder, e["archive"] + ".part")
    if not (os.path.isfile(part) and os.path.getsize(part) == e["archive_bytes"]):
        log(f"   {e['archive']}: {e['archive_bytes'] / 1e6:.0f} MB")
        if m.startswith("file://"):
            shutil.copyfile(m[len("file://"):] + e["archive"], part)
        else:
            GL._fetch_resume(m + e["archive"], e["archive_bytes"], part)
    log("   checking the SHA-256 ...")
    if _sha(part) != e["archive_sha256"]:
        os.remove(part)
        sys.exit(f"{e['archive']}: SHA-256 mismatch (corrupt download, deleted); run again")
    log(f"   unpacking {e['archive']} ...")
    want = {f["name"]: f for f in e["files"]}
    with tarfile.open(part, "r:xz") as t:
        members = {x.name: x for x in t.getmembers() if x.isfile()}
        missing = [n for n in want if n not in members]
        if missing:
            sys.exit(f"{e['archive']}: {', '.join(missing)} missing in the archive")
        for f in e["files"]:                                      # the list's order: the meta file last
            final = os.path.join(folder, f["name"])
            with t.extractfile(members[f["name"]]) as src, open(final + ".part", "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 22)
            if os.path.getsize(final + ".part") != f["bytes"] or _sha(final + ".part") != f["sha256"]:
                os.remove(final + ".part")
                sys.exit(f"{f['name']}: unpacked file does not match its SHA-256; run again")
            GL.replace_file(final + ".part", final)
    os.remove(part)
    path = os.path.join(folder, e["name"] + ".global.npy")
    log(f"{path}: ready (pick --prescreen auto uses it when it covers the window)")
    return path


def describe(path, meta=None):
    """One line describing a pre-screen (window, region, limits, counts, age) for lists and logs.

    path: str, a pre-screen (region .db, whole-Earth .global.npy, or a .slices folder)
    meta: dict or None (read_meta)
    Returns: str
    """
    m = meta or read_meta(path)
    reg = m.get("region")
    where = "whole Earth" if not reg else (f"lat {reg['lat_min']:.1f}..{reg['lat_max']:.1f}, "
                                           f"lon {reg['lon_min']:.1f}..{reg['lon_max']:.1f}")
    from pysyzygos import picks as PK
    only = PK.selection_text(meta_selection(m))
    return (f"{m.get('name', '?')}: {m['start']} + {m['days']:g} d, {where}, for picks up to G {m['cam_limit']:g}, "
            + (f"reach {m['reach_km']:g} km, " if reg else f"edge {m.get('reach_km', EDGE_KM):g} km, ") + f"H {m.get('hmax')}" + (f", only {only}" if only else "")
            + f"; built {m.get('built', '?')[:16]}" + ("; in G/H slices" if m.get("kind") == "sliced" else ""))


def main(argv=None):
    """CLI: pysyzygos prescreen build|list|show|extract|index|query|publish|manage|merge|remote|fetch|split ...

    argv: list of str or None (sys.argv[1:])
    Returns: int exit code (0 ok, 1 failed, 2 refused, 130 interrupted)
    """
    cfg = {}
    try:
        from pysyzygos import config as C
        g = lambda k, d: getattr(C, k, d)
        cfg = dict(sites=[(v["lat"], v["lon"]) for v in getattr(C, "sites", {}).values() if "lat" in v],
                   lat=C.LAT, lon=C.LON, ele=g("ELE", 0.0), reach=g("max_shadow_dist", 20.0), min_alt=g("MIN_STAR_ALT", 10.0),
                   max_sun_alt=g("MAX_SUN_ALT", 0.0), site=g("site_name", None), catalog=g("gaia_local_dir", "gaia_dr3_g16"),
                   cache=C.cache_path, hmax=g("pick_hmax", 17.0), cam_limit=g("pick_cam_limit", 16.0))
    except (ImportError, AttributeError):
        pass
    c = lambda k, d=None: cfg.get(k, d)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build a pre-screen")
    b.add_argument("--start", required=True, help="UTC date YYYY-MM-DD")
    b.add_argument("--days", type=float, default=30.0)
    where = b.add_mutually_exclusive_group(required=True)
    where.add_argument("--region", help="a name (usa, europe, south-america, ...: see REGIONS) or "
                                        "lat_min,lat_max,lon_min,lon_max in degrees (lon east-positive)")
    where.add_argument("--around-site", type=float, metavar="KM", help="a box this far around the configured site")
    where.add_argument("--around-sites", type=float, metavar="KM",
                       help="one box this far around all sites of sites.py (one pre-screen for all of them)")
    where.add_argument("--global", dest="glob", action="store_true",
                       help="the whole Earth: stores the shadow elements of every event (~80 B each), so any site "
                            "(pick --prescreen) or region (prescreen extract) can be cut from it later")
    b.add_argument("--name", help="name of the pre-screen (default: region / site name / global)")
    b.add_argument("--cam-limit", type=float, default=max(float(c("cam_limit", 16.0)), 16.0), help="faintest star, G")
    b.add_argument("--hmax", type=float, default=c("hmax", 17.0))
    b.add_argument("--all", action="store_true", help="all numbered asteroids, any H")
    from pysyzygos.picks import GROUP_NAMES
    b.add_argument("--groups", default="all", help="only these asteroid groups (as pick --groups): "
                   + ", ".join(GROUP_NAMES) + "; default all. Picks of other groups do not use it")
    b.add_argument("--a-min", type=float, help="only asteroids with a semi-major axis of at least this, AU")
    b.add_argument("--a-max", type=float, help="only asteroids with a semi-major axis of at most this, AU")
    b.add_argument("--a-exclude", action="store_true", help="the asteroids OUTSIDE the --a-min/--a-max range")
    b.add_argument("--min-drop", type=float, default=0.1)
    b.add_argument("--reach", type=float, default=EDGE_KM,
                   help="regional: the largest reach (km) a pick will use; whole Earth (--global): the margin beyond "
                        "the Earth's edge and the day/night line, any pick reach then fits (default %(default)g)")
    b.add_argument("--reach-sigma", type=int, choices=range(4),
                   help="regional: the reach counts from the path's n-sigma limit (largest n a pick will use; default "
                        "3); whole Earth: not needed")
    b.add_argument("--max-sun-alt", type=float, default=0.0, help="loosest Sun limit a pick will use (deg)")
    b.add_argument("--min-alt", type=float, default=0.0, help="lowest star altitude a pick will use (deg)")
    b.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    b.add_argument("--catalog", default=c("catalog"))
    b.add_argument("--chunk", type=int, help="asteroids per chunk (default: from the free memory)")
    b.add_argument("--max-mem", type=float, metavar="GB", help="memory budget for all workers (default: --mem-frac of "
                   "the available memory)")
    b.add_argument("--mem-frac", type=float, default=0.6, help="share of the available memory to use (default 0.6)")
    b.add_argument("--fresh", action="store_true", help="discard a partial build of this name instead of resuming it")
    b.add_argument("-o", "--output")
    sub.add_parser("list", help="the pre-screens in prescreen/")
    s = sub.add_parser("show", help="settings and numbers of one pre-screen")
    s.add_argument("file")
    x = sub.add_parser("extract", help="cut a region pre-screen from a global one (seconds)")
    x.add_argument("file", help="a global pre-screen (.global.npy)")
    xw = x.add_mutually_exclusive_group(required=True)
    xw.add_argument("--region", help=f"a name ({', '.join(REGIONS)}) or lat_min,lat_max,lon_min,lon_max (deg)")
    xw.add_argument("--around-site", type=float, metavar="KM", help="a box this far around the configured site")
    xw.add_argument("--around-sites", type=float, metavar="KM", help="one box this far around all sites of sites.py")
    x.add_argument("--start", help="a later start (default: the global one's)")
    x.add_argument("--days", type=float, help="a shorter window (default: the global one's)")
    x.add_argument("--cam-limit", type=float, help="a brighter star limit (smaller file)")
    x.add_argument("--name")
    x.add_argument("-o", "--output")
    ix = sub.add_parser("index", help="(re)build the lat/lon index of a global pre-screen (done after every build)")
    ix.add_argument("file")
    ix.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    q = sub.add_parser("query", help="asteroids of a global pre-screen with events seen from the configured site")
    q.add_argument("file", help="a global pre-screen (.global.npy)")
    q.add_argument("--start", help="UTC date (default: the pre-screen's start)")
    q.add_argument("--days", type=float, help="default: the pre-screen's window")
    q.add_argument("--cam-limit", type=float, default=c("cam_limit", 16.0), help="faintest star, G")
    q.add_argument("--reach", type=float, default=c("reach", 20.0), help="km")
    q.add_argument("--min-alt", type=float, default=c("min_alt", 10.0))
    q.add_argument("--max-sun-alt", type=float, default=c("max_sun_alt", 0.0))
    q.add_argument("--numbers", action="store_true", help="print the asteroid numbers")
    pb = sub.add_parser("publish", help="pack a global pre-screen (.tar.xz + .sha256) into the share folder for the mirror")
    pb.add_argument("file", help="a global pre-screen (.global.npy)")
    pb.add_argument("--to", default=SHARE_DIR, help=f"share folder (default {SHARE_DIR})")
    pb.add_argument("--no-mirror", action="store_true", help="do not start the list from the mirror's current one")
    pb.add_argument("--synced", action="store_true", help="the share folder IS the mirror's folder (synced, e.g. "
                    "Nextcloud): its own list is the mirror's, no web request")
    mn = sub.add_parser("manage", help="terminal manager for a build server: build, publish, withdraw, clean up "
                        "(curses; --auto for a timer)")
    from pysyzygos import prescreen_manager as PM
    PM.add_arguments(mn)
    mg = sub.add_parser("merge", help="one prescreens.json from the mirror's and other lists (builds on several "
                                      "machines), without repacking")
    mg.add_argument("lists", nargs="*", help="more lists: files, URLs, or file names on the mirror (e.g. "
                                             "prescreens-new.json)")
    mg.add_argument("-o", "--output", default=os.path.join(SHARE_DIR, MANIFEST), help="the merged list (default "
                    "%(default)s): upload it to the mirror as " + MANIFEST)
    mg.add_argument("--no-mirror", action="store_true", help="leave the mirror's current list out")
    mg.add_argument("--check", action="store_true", help="check that every listed archive is on the mirror")
    mg.add_argument("--drop", action="append", default=[], metavar="NAME",
                    help="leave this pre-screen out (withdrawn; repeatable): every list is merged, so a deleted "
                         "archive's entry comes back from the mirror's list otherwise")
    sub.add_parser("remote", help="the shared pre-screens on the mirror")
    fe = sub.add_parser("fetch", help="download a shared pre-screen from the mirror into prescreen/ (a sliced one: "
                        "only the slices and days needed)")
    fe.add_argument("name", nargs="?", default="latest", help="its name (see remote), default: the latest")
    fe.add_argument("--start", help="sliced: first UTC day wanted (default: the pre-screen's start)")
    fe.add_argument("--days", type=float, help="sliced: days wanted (default: to the pre-screen's end)")
    fe.add_argument("--gmax", type=float, help="sliced: faintest star your picks use (default: all the pre-screen has)")
    fe.add_argument("--hmax", type=float, help="sliced: H limit of your picks (default: all asteroids)")
    fe.add_argument("--archive", action="store_true", help="the packed archive (whole file), not the slices")
    spl = sub.add_parser("split", help="cut a global pre-screen into G/H slices for the mirror (downloaded on demand)")
    spl.add_argument("file", help="a global pre-screen (.global.npy)")
    spl.add_argument("--to", default=SHARE_DIR, help=f"share folder (default {SHARE_DIR})")
    spl.add_argument("--synced", action="store_true", help="the share folder IS the mirror's folder (synced)")
    spl.add_argument("--local", action="store_true", help=f"keep the slices here, in {DIR}/ (picks then read only "
                     "the slices they need; the merged file can be deleted)")
    spl.add_argument("--g-edges", default="13,14,15,16", help="G band edges (default 13,14,15,16)")
    spl.add_argument("--h-split", type=float, default=17.0, help="H < this / >= this (default 17)")
    a = ap.parse_args(argv)
    if a.cmd == "publish":
        publish(a.file, a.to, remote=[] if a.no_mirror else (synced_remote(a.to) if a.synced else None))
        return 0
    if a.cmd == "manage":
        from pysyzygos import prescreen_manager as PM
        return PM.main(a)
    if a.cmd == "merge":
        mirror, there = (None, None) if a.no_mirror else remote_list()
        if there is not None:
            there = on_mirror(there, mirror)
        srcs =[("mirror " + MANIFEST, there)] if there is not None else []
        for x in a.lists:
            src = x if ("://" in x or os.path.exists(x) or not mirror) else mirror + x
            man = load_manifest(src)
            if man is None:
                sys.exit(f"cannot read the list {src}")
            srcs.append((src, man))
        if not srcs:
            sys.exit("nothing to merge (no mirror answered, no lists given)")
        merged = merge_manifests([m for _, m in srcs])
        drop = {d[:-len(".tar.xz")] if d.endswith(".tar.xz") else d for d in a.drop}
        unknown = drop - {e["name"] for e in merged["prescreens"]}
        if unknown:
            sys.exit(f"not in the lists: {', '.join(sorted(unknown))}")
        merged = merge_manifests([dict(prescreens=[e for e in merged["prescreens"] if e["name"] not in drop])])
        for src, m in srcs:
            print(f"{src}: {', '.join(e['name'] for e in m.get('prescreens', [])) or '(empty)'}")
        write_manifest(merged, a.output)
        print(f"{a.output}: {len(merged['prescreens'])} pre-screen(s): "
              f"{', '.join(e['name'] for e in merged['prescreens'])}. Upload it to the mirror as {MANIFEST}.")
        if a.check and mirror:
            missing = check_archives(merged, mirror)
            if missing:
                print(f"Not on the mirror yet: {', '.join(missing)} (upload their .tar.xz and .tar.xz.sha256)")
                return 1
        return 0
    if a.cmd == "remote":
        from pysyzygos import picks as PK
        m, man = remote_list()
        if not man:
            print("No pre-screen mirror answered (offline?).")
            return 1
        from pysyzygos import prescreen_slices as SL
        _, sman = SL.remote_list(log=lambda *x: None)
        for e in (sman or {}).get("prescreens", []):
            print(f"  {e['name']}  [sliced: fetch only what you need]\n    {e['start']} + {e['days']:g} d, whole Earth, "
                  f"up to G {e['cam_limit']:g}, H {e.get('hmax') or 'all'}; {e['n_events']} events, "
                  f"{e['total_bytes'] / 1e9:.1f} GB in {len(e['slices'])} slices: "
                  + ", ".join(f"{s['key']} {(s['bytes'] + s['idx_bytes']) / 1e9:.2f}" for s in e["slices"]))
        print(f"Shared pre-screens at {m} (updated {str(man.get('updated'))[:16]}):")
        here = {os.path.basename(p) for p, _ in list_files()}
        for e in man.get("prescreens", []):
            mb = e["archive_bytes"] / 1e6
            print(f"  {e['name']}{'  [installed]' if e['name'] + '.global.npy' in here else ''}\n"
                  f"    {e['start']} + {e['days']:g} d, whole Earth, for picks up to G {e['cam_limit']:g} (any reach"
                  + (f"; only {PK.selection_text(meta_selection(e))}" if PK.restricted(meta_selection(e)) else "") + "); "
                  f"{e['n_events']} events of {e['n_asteroids']} asteroids, built "
                  f"{str(e.get('built'))[:10]} ({e.get('version')}), download {mb:.0f} MB")
        return 0
    if a.cmd == "fetch":
        from pysyzygos import prescreen_slices as SL
        sliced = not a.archive and (any(v is not None for v in (a.start, a.days, a.gmax, a.hmax))
                                    or _sliced_only(a.name))
        if sliced:
            SL.fetch(a.name, a.start, a.days, a.gmax, a.hmax)
        else:
            fetch(a.name)
        return 0
    if a.cmd == "split":
        from pysyzygos import prescreen_slices as SL
        SL.split(a.file, DIR if a.local else a.to, [float(x) for x in a.g_edges.split(",")], a.h_split,
                 sbdb_cache=os.path.join(c("cache") or tempfile.gettempdir(), "PySyzygos_sbdb_cache.json"),
                 synced=a.synced)
        return 0
    if a.cmd == "list":
        for p, m in list_files():
            n_ev, n_ast = counts(p)
            age = age_days(m)
            print(f"{p}\n    {describe(p, m)}\n    {n_ast} asteroids, {n_ev} events"
                  + (f", {age:.0f} days old" if age is not None else "")
                  + ("" if not is_global(p) else ", indexed" if has_index(p) else ", no index"))
        return 0
    if a.cmd == "show":
        m = read_meta(a.file)
        n_ev, n_ast = counts(a.file)
        print(describe(a.file, m))
        print(f"{n_ev} events of {n_ast} asteroids (of {m.get('asteroids_screened')} screened), build {m.get('build_s')} s"
              + (f", {os.path.getsize(a.file) / 1e6:.0f} MB, " + ("indexed" if has_index(a.file) else "no index")
                 if is_global(a.file) else ""))
        return 0
    if a.cmd == "index":
        t = time.time()
        print(f"index written: {index(a.file, a.workers)} in {_hms(time.time() - t)}")
        return 0
    if a.cmd == "query":
        import spiceypy as spice
        from pysyzygos.home import HOME
        from pysyzygos import screen as SC
        if c("lat") is None:
            ap.error("query needs a configured site")
        SC.load_kernels(spice, HOME)
        m = read_meta(a.file)
        et0 = spice.str2et(f"{a.start or m['start']}T00:00:00")
        et1 = et0 + float(a.days or m["days"]) * 86400.0
        t = time.time()
        nums, n_win, n_ev = site_numbers(a.file, spice, et0, et1, c("lat"), c("lon"), c("ele", 0.0),
                                         dict(cam_limit=a.cam_limit, reach_km=a.reach, min_alt=a.min_alt,
                                              max_sun_alt=a.max_sun_alt))
        print(f"site {c('site')}: {len(nums)} asteroids ({n_ev} of {n_win} events tested"
              f"{', index' if has_index(a.file) else ', no index'}; G <= {a.cam_limit:g}, reach {a.reach:g} km, "
              f"star >= {a.min_alt:g}, Sun <= {a.max_sun_alt:g}) in {time.time() - t:.1f} s")
        if a.numbers:
            print(" ".join(str(x) for x in sorted(nums)))
        return 0
    if a.cmd == "extract":
        if a.region:
            box = parse_region(a.region)
            name = a.name or (a.region.lower() if a.region.lower() in REGIONS else "region")
        elif a.around_sites is not None:
            box, name = box_around_all(c("sites"), a.around_sites), a.name or f"sites_{a.around_sites:g}km"
        else:
            box, name = box_around(c("lat"), c("lon"), a.around_site), a.name or f"{c('site') or 'site'}_{a.around_site:g}km"
        t = time.time()
        try:
            out, n_ev, n_ast = extract(a.file, box, a.output, a.start, a.days, a.cam_limit, name)
        except RuntimeError as e:
            print(f"pre-screen: {e}", file=sys.stderr)
            return 2
        print(f"extracted {out}: {n_ev} events of {n_ast} asteroids in {time.time() - t:.1f} s")
        return 0
    if a.glob:
        region, name = None, a.name or "global"
    elif a.around_sites is not None:
        if not c("sites"):
            ap.error("--around-sites needs sites in sites.py")
        region, name = box_around_all(c("sites"), a.around_sites), a.name or f"sites_{a.around_sites:g}km"
    elif a.region:
        region = parse_region(a.region)
        name = a.name or (a.region.lower() if a.region.lower() in REGIONS else "region")
    else:
        if c("lat") is None:
            ap.error("--around-site needs a configured site")
        region, name = box_around(c("lat"), c("lon"), a.around_site), a.name or f"{c('site') or 'site'}_{a.around_site:g}km"
    try:
        _build_cli(a, c, region, name)
    except KeyboardInterrupt:
        return 130
    except RuntimeError as e:
        print(f"pre-screen: {e}", file=sys.stderr)
        return 2
    return 0


def _sliced_only(name):
    """True if `name` (or latest) is published in slices (and not newer as an archive): fetch only what is needed.

    name: str, an entry's name or 'latest'
    Returns: bool
    """
    from pysyzygos import prescreen_slices as SL
    _, sman = SL.remote_list(log=lambda *x: None)
    if not sman:
        return False
    _, man = remote_list(log=lambda *x: None)
    s, ar = _choose(sman.get("prescreens", []), name), _choose((man or {}).get("prescreens", []), name)
    return s is not None and (ar is None or (s.get("start") or "", s.get("built") or "")
                              >= (ar.get("start") or "", ar.get("built") or ""))


def _build_cli(a, c, region, name):
    """The build command's arguments passed on to build().

    a: argparse.Namespace of main
    c: callable(key) -> the config's value or None
    region: dict or None, the region box
    name: str or None
    Returns: None
    """
    from pysyzygos.picks import parse_groups
    build(a.start, a.days, region, a.cam_limit, None if a.all else a.hmax, a.min_drop, a.reach, a.max_sun_alt,
          a.min_alt, a.workers, a.output, a.catalog, os.path.join(c("cache") or tempfile.gettempdir(),
                                                                  "PySyzygos_sbdb_cache.json"), name,
          a.chunk, max_mem=a.max_mem * 1e9 if a.max_mem else None, mem_frac=a.mem_frac, fresh=a.fresh,
          selection=dict(groups=parse_groups(a.groups), a_min=a.a_min, a_max=a.a_max, a_exclude=a.a_exclude),
          reach_sigma=getattr(a, "reach_sigma", None))


if __name__ == "__main__":
    sys.exit(main())
