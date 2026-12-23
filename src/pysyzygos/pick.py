"""pick.py - find the actual occultation events at your site for all asteroids, OWC-style, and choose the
`targets` list for search.py from the best of them.

Pipeline
  1. asteroids : JPL SBDB bulk query, full-precision elements (numbered, H < --hmax, or --all), cached as JSON
  2. paths     : every asteroid integrated with the planets over the window (orbits, ~0.01" vs Horizons)
  3. events    : actual Gaia stars (local catalog, bright-star index) along the path, solved for your site
                 (screen); only while the asteroid is up and the Sun is down
  4. detection : OWC's General Observability Criterion, StarMag < 5 log10(aperture_cm) + 2.5 log10(duration/frames)
                 + 8.5 + MagAdjust (no atmospheric extinction: the search applies it), plus --min-drop. No minimum duration
                 here: any short dip is kept (--min-dur is recorded only; the search computes the exact duration).
                 Durations for this use the upper size bound, so H-only sizes are not dismissed too early.
  5. output    : pick_events.csv (all events), a ranked table, and targets.py with the asteroids of the best events.
                 Their size data goes to the shared size cache, so search.py needs no SBDB lookups for them.
                 search.py then computes the events exactly (Horizons SPK, exact solver, maps).

Defaults come from pysyzygos_config.py (site, window ct/days, reach, altitude limits, pick_* settings).
Needs the kernels and the local Gaia catalog with its bright-star index: pysyzygos setup
"""
from pysyzygos.version import __version__
from pysyzygos import net                      # https with certifi's certificate authorities
from pysyzygos import urls as U
import argparse, datetime as dt, json, math, os, re, sys, tempfile, time, urllib.parse, urllib.request
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from pysyzygos.home import HOME
from pysyzygos import sbdb                                     # shared per-asteroid size cache

SBDB_URL = U.URL_JPL_SBDB_QUERY_API
SBDB_FIELDS = ["spkid", "full_name", "H", "G", "diameter", "diameter_sigma", "extent", "albedo", "a", "e", "i", "om",
               "w", "ma", "epoch", "condition_code", "neo", "class", "pha", "sats"]

from pysyzygos.picks import GROUPS, GROUP_NAMES, SIGMA_WARNING, group_of, parse_groups   # asteroid groups (light module)


# ---------------------------------------------------------------- SBDB

def hms(seconds):
    """Seconds as H:MM:SS (progress lines).

    seconds: float, s
    Returns: str
    """
    s = int(max(seconds, 0))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"

WARNINGS = []    # automatic fallbacks of this pick (an older asteroid list): saved in pick_meta, shown in the GUI


def fetch_sbdb(hmax, cache, max_age_s=None):
    """Bulk SBDB download of numbered asteroids with H < hmax (hmax None: all), full-precision elements. Cached (atomic
    write); reused while it covers hmax, has all SBDB_FIELDS in full precision and is younger than max_age_s (config
    sbdb_max_age_days). Returns (fields, data, fetched).

    hmax: float or None, the H limit (None: all numbered)
    cache: str, the cache JSON
    max_age_s: float or None, s
    Returns: (fields list of str, data list of rows, fetched str ISO)
    """
    max_age_s = sbdb.max_age_s() if max_age_s is None else max_age_s
    want = math.inf if hmax is None else hmax
    stale = None                                                 # an expired cache: still usable without network
    if cache and os.path.exists(cache):
        with open(cache) as f:
            blob = json.load(f)
        fetched = blob.get("fetched") or os.path.getmtime(cache)
        usable = blob.get("hmax", 0) >= want and blob.get("full_prec") and set(SBDB_FIELDS) <= set(blob["fields"])
        if usable and time.time() - fetched < max_age_s:
            return blob["fields"], blob["data"], fetched
        stale = blob if usable else None
    from pysyzygos import offline
    copy = offline.sbdb_fallback(want)                           # the cache emptied (e.g. /dev/shm after a restart):
    if (copy and copy.get("full_prec") and set(SBDB_FIELDS) <= set(copy.get("fields", []))   # a fresh offline copy
            and time.time() - (copy.get("fetched") or 0) < max_age_s):                       # instead of 100 MB again
        print(f"asteroid list from the offline copy of {time.strftime('%Y-%m-%d', time.gmtime(copy['fetched']))} "
              f"(the cache had none, e.g. after a restart)", file=sys.stderr)
        _write_cache(cache, copy)
        return copy["fields"], copy["data"], copy["fetched"]
    q = dict(fields=",".join(SBDB_FIELDS), **{"sb-kind": "a", "sb-ns": "n", "full-prec": "true"})
    if hmax is not None:
        q["sb-cdata"] = json.dumps({"AND": [f"H|LT|{hmax}"]})
    print(f"Downloading SBDB ({'all numbered' if hmax is None else f'H < {hmax}'}, full precision) ...", file=sys.stderr)
    try:
        with net.urlopen(SBDB_URL + "?" + urllib.parse.urlencode(q), timeout=1200) as r:
            blob = json.load(r)
    except (OSError, ValueError) as e:                           # no network (or a broken answer): an older list
        old = offline.sbdb_fallback(want) or stale
        if old is None:
            raise
        age = (time.time() - (old.get("fetched") or 0)) / 86400.0
        print(f"WARNING: SBDB not reachable ({str(e)[:80]}): using the asteroid list from "
              f"{time.strftime('%Y-%m-%d', time.gmtime(old.get('fetched') or 0))} ({age:.0f} days old; orbits of that "
              f"date)", file=sys.stderr)
        WARNINGS.append(f"JPL SBDB did not answer: asteroid list and orbits of "
                        f"{time.strftime('%Y-%m-%d', time.gmtime(old.get('fetched') or 0))} ({age:.0f} days old)")
        return old["fields"], old["data"], old.get("fetched")
    blob["hmax"], blob["fetched"], blob["full_prec"] = want, time.time(), True
    offline.keep_sbdb(blob)                                      # a compressed copy for offline use, if switched on
    _write_cache(cache, blob)
    return blob["fields"], blob["data"], blob["fetched"]


def _write_cache(cache, blob):
    """Write the SBDB list cache atomically (and keep the offline copy if switched on).

    cache: str, the cache JSON
    blob: dict(fields, data, fetched, hmax, ...)
    Returns: None
    """
    if not cache:
        return
    fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=os.path.dirname(os.path.abspath(cache)), suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(blob, f)
    os.replace(tmp, cache)


def to_float(x, default=float("nan")):
    """float(x), or default for blanks and junk.

    x: str or number or None
    default: float
    Returns: float
    """
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def build_rows(fields, data, hmax):
    """Asteroid dicts for the screen. Sizes follow pysyzygos.get_asteroid_size: measured diameter (upper bound +3 sigma,
    15 % if no sigma) or, from H, albedo 0.14 nominal and 0.05 upper bound. bin_km: for a binary whose bodies the
    search takes separately (components.py), the moons' reach beyond the system point (screen margins).

    fields: list of str, the SBDB list's columns
    data: list of rows (lists), the SBDB list
    hmax: float or None, the H limit
    Returns: list of dict (number, spkid, bin_km, name, H, G, D_km, D_max_km, D_est, cc, neo, cls, group, pha, sats,
        a, e, i, om, w, ma, epoch; main adds sig1 from the sigma table)
    """
    from pysyzygos import binaries, components
    rows, kn = [], components.known()
    for r in data:
        d = dict(zip(fields, r))
        H, a, e = to_float(d["H"]), to_float(d["a"]), to_float(d["e"])
        if math.isnan(H) or not (a > 0 and 0 <= e < 0.99) or math.isnan(to_float(d["epoch"])):
            continue                                                       # no bound orbit or missing elements
        if hmax is not None and H >= hmax:
            continue
        spk = int(d["spkid"])
        D = to_float(d["diameter"])
        if D > 0:
            Dmax, est = D + 3 * to_float(d["diameter_sigma"], 0.15 * D), False
        else:
            Dp = lambda p: 1329.0 / math.sqrt(p) * 10 ** (-H / 5)
            D, Dmax, est = Dp(0.14), Dp(0.05), True
        G = to_float(d["G"])
        cls = str(d.get("class") or "").strip()
        num = spk - 20000000 if spk >= 20000000 else spk - 2000000
        rows.append(dict(number=num, spkid=spk, bin_km=float(binaries.zone_km(num) or 0.0) if str(num) in kn else 0.0,
                         name=(d["full_name"] or "").strip(), H=H, G=0.15 if math.isnan(G) else G, D_km=D, D_max_km=Dmax,
                         D_est=est, cc=to_float(d["condition_code"], 9.0), neo=d.get("neo") == "Y",
                         cls=cls, group=group_of(cls), pha=d.get("pha") == "Y", sats=int(to_float(d.get("sats"), 0.0)),
                         **{k: to_float(d[k]) for k in ("a", "e", "i", "om", "w", "ma", "epoch")}))
    return rows


# ---------------------------------------------------------------- screening (worker processes, own SPICE each)
_W = {}


def site_obs_args(a, et0, et1):
    """The extra worker arguments of an observer off the Earth (site dict, window, cache), else none: the workers
    then take the Earth site of lat/lon/ele as always.

    a: argparse.Namespace of main (site, catalog, limits, ...)
    et0, et1: float, ET (TDB seconds past J2000), the window
    Returns: tuple (site dict, et0, et1, cache dir) or ()
    """
    s = getattr(a, "site_obs", None)
    return (s, et0, et1, getattr(a, "cache_obs", ".")) if s else ()


def _init(folder, catalog_dir, cam_limit, lat, lon, ele, site=None, et0=None, et1=None, cache_dir="."):
    """Worker start: chdir to the data folder, load SPICE kernels, open the bright-star index, make the site.

    folder: str, the data folder
    catalog_dir: str, the star catalog folder
    cam_limit: float, G mag, the faintest star used
    lat, lon: float, deg; ele: float, m (the Earth site)
    site: dict or None, the sites.py entry off the Earth
    et0, et1: float or None, ET, the window (spacecraft ephemeris)
    cache_dir: str, the cache folder
    Returns: None (sets _W)
    """
    import spiceypy as spice
    from pysyzygos import screen as SC, gaia_local as L
    os.chdir(folder)
    SC.load_kernels(spice, folder)
    _W.update(spice=spice, SC=SC, index=L.open_index(catalog_dir, L.index_gmax(cam_limit)),
              site=SC.make_site(spice, lat, lon, ele, site, et0, et1, cache_dir, folder))   # (Earth, Mars, space)


def _screen_chunk(args):
    """Worker task: screen.screen of one chunk of rows.

    args: (rows list of dict, et0 ET, et1 ET, opt dict)
    Returns: (events list of dict, number of rows)
    """
    rows, et0, et1, opt = args
    return _W["SC"].screen(_W["spice"], rows, et0, et1, _W["site"], _W["index"], opt, chunk=max(len(rows), 1)), len(rows)


BLAS_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS",
             "NUMEXPR_NUM_THREADS", "NUMBA_NUM_THREADS")   # Numba too: the workers are the parallelism (fastkernels)


def single_thread_workers():
    """One BLAS thread per worker process: numpy's OpenBLAS otherwise starts one thread per CPU in every worker (4
    workers on 8 cores: 32 threads, each worker's own thread got ~40 % of a CPU). Set in the parent's environment
    before the pool starts, so the spawned workers read it when they import numpy; a value the user set is kept.

    Returns: None (sets BLAS_VARS and PYSYZYGOS_NUMBA in os.environ)
    """
    for k in BLAS_VARS:
        os.environ.setdefault(k, "1")
    from pysyzygos import fastkernels as FK                 # the config's numba mode: workers do not load the config
    os.environ.setdefault("PYSYZYGOS_NUMBA", FK.mode())
    FK.available()                                          # the "Numba not installed" line once, in the parent
    from pysyzygos import brightstars
    os.environ.setdefault("PYSYZYGOS_BRIGHT", "1" if brightstars.enabled() else "0")
    os.environ["PYSYZYGOS_NUMBA_QUIET"] = "1"               # not again in every worker


MEM_FRAC = 0.6                     # share of the available memory the workers' chunks may use


def run_screen(rows, et0, et1, opt, site_args, workers, chunk=None, mp_start="spawn"):
    """Screen rows in worker processes. Workers are started with "spawn": each loads its own SPICE kernels with its
    own file handles. With "fork" (the Linux default before Python 3.14) they would inherit the parent's open kernel
    files and share their read position, so parallel reads of de440.bsp collide (SPICE(RECORDNOTFOUND),
    SPICE(INVALIDRADIUS), corrupted DAF), more often the more workers run.
    Without chunk, chunk size and workers follow the free memory (the pre-screen's model): screen() holds ~12
    (n, T, 3) float64 arrays per chunk, so a fixed 2000 asteroids took ~8 GB per worker for 100 days (10-min steps)
    and the system killed a worker (BrokenProcessPool).

    rows: list of dict, asteroids of build_rows (number, name, H, G, D_km, D_max_km, a, e, i, om, w, ma, epoch, ...)
    et0, et1: float, ET (TDB seconds past J2000), the window
    opt: dict of screen limits (reach_km, min_alt, max_sun_alt, min_drop, cam_limit, aperture, frames, mag_adjust,
        horizon, reach_sigma, ...)
    site_args: tuple, _init's arguments after folder (catalog_dir, cam_limit, lat, lon, ele[, site, et0, et1, cache])
    workers: int, worker processes
    chunk: int or None, rows per task (None: from the free memory, prescreen.plan_chunks)
    mp_start: str, multiprocessing start method ('spawn')
    Returns: list of event dicts (screen.screen's)
    """
    import multiprocessing
    from pysyzygos import gaia_local as L, prescreen as PS
    folder = HOME                                          # kernels and catalogs (workers start there)
    # build a missing bright-star index here, once: workers only open it (before, each worker built it at the same
    # time, reading the whole catalog into memory: swap and a stalled system with a star limit above G 15)
    L.open_index(site_args[0], L.index_gmax(site_args[1]))
    if not chunk:
        steps = int(round((et1 - et0) / 600.0)) + 2        # screen()'s 10-min grid
        avail, total, swap = PS.mem_status()
        budget = avail * MEM_FRAC if avail else 4e9
        asked = workers
        workers, chunk = PS.plan_chunks(len(rows), steps, workers, budget)
        print(f"memory: available {PS._gb(avail)} of {PS._gb(total)}, swap used {PS._gb(swap)}; {workers} worker(s)"
              f"{f' (of {asked} asked, memory)' if workers < asked else ''} x chunk {chunk} = "
              f"~{PS._gb(workers * (PS.WORKER_BASE + PS.chunk_bytes(chunk, steps)))} peak", file=sys.stderr, flush=True)
    jobs = [(rows[i:i + chunk], et0, et1, opt) for i in range(0, len(rows), chunk)]
    events, done, t0 = [], 0, time.time()
    single_thread_workers()
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context(mp_start),
                             initializer=_init, initargs=(folder, *site_args)) as ex:
        for ev, n in ex.map(_screen_chunk, jobs):
            events += ev
            done += n
            el = time.time() - t0
            print(f"  {done}/{len(rows)} asteroids, {len(events)} events, {hms(el)}, "
                  f"ETA {hms(el / done * (len(rows) - done))}", file=sys.stderr, flush=True)
    return events


def _moon_ok(r, a):
    """The --moons filter: True without it, else only rows of asteroids with a known or suspected moon.

    r: dict, a pick row (number, sats)
    a: argparse namespace (moons)
    Returns: bool
    """
    from pysyzygos import binaries
    return not getattr(a, "moons", False) or binaries.has_moon(r["number"], r.get("sats", 0))


def bright_events(spice, all_rows, done, et0, et1, opt, a):
    """The events of the bright-star add-on (brightstars.py: the stars Gaia lacks) for the asteroids that the pre-screen
    left out, because it was built without those stars: first the asteroids that come near one at all (two-body), then
    the usual screen of those with the add-on's stars only.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    all_rows: list of dict, every asteroid of the pick (build_rows)
    done: set, numbers the pre-screen already screened with the add-on (left out)
    et0, et1: float, ET (TDB seconds past J2000), the window
    opt: dict of screen limits (reach_km, min_alt, max_sun_alt, min_drop, cam_limit, aperture, frames, mag_adjust,
        horizon, reach_sigma, ...)
    a: argparse.Namespace of main (site, catalog, limits, ...)
    Returns: list of event dicts
    """
    import numpy as np
    from pysyzygos import brightstars as B, starcat
    if not B.enabled() or not starcat.is_format2(a.catalog):
        return []
    t0 = time.time()
    stars = B.load(starcat.release_of(starcat._manifest(a.catalog)))
    stars = stars[(stars["g"] <= a.cam_limit) & (90.0 - np.abs(stars["dec"] - a.lat) > max(a.min_alt, 0.0) - 1.0)]   # rises
    have = {int(r["number"]) for r in done}
    lo, hi = (a.a_min if a.a_min is not None else 0.0), (a.a_max if a.a_max is not None else float("inf"))
    rest = [r for r in all_rows if int(r["number"]) not in have and r["group"] in a.group_set
            and (lo <= r["a"] <= hi) != bool(a.a_exclude) and _moon_ok(r, a)]
    near = B.near_asteroids(spice, rest, et0, et1, stars)
    rest = [r for r, k in zip(rest, near) if k]
    print(f"brightest stars ({len(stars)} not or poorly in Gaia, not in this pre-screen): {len(rest)} more asteroids come near "
          f"one ({time.time() - t0:.0f} s)", file=sys.stderr, flush=True)
    if not rest:
        return []
    old = os.environ.get("PYSYZYGOS_BRIGHT")
    os.environ["PYSYZYGOS_BRIGHT"] = "only"              # inherited by the workers
    try:
        ev = run_screen(rest, et0, et1, opt, (a.catalog, a.cam_limit, a.lat, a.lon, a.ele, *site_obs_args(a, et0, et1)), a.workers, mp_start=a.mp_start)
    finally:
        if old is None:
            os.environ.pop("PYSYZYGOS_BRIGHT", None)
        else:
            os.environ["PYSYZYGOS_BRIGHT"] = old
    print(f"brightest stars: {len(ev)} events, {time.time() - t0:.0f} s", file=sys.stderr, flush=True)
    return ev


# ---------------------------------------------------------------- output
def write_targets(path, best, a):
    """Write an importable module:  from targets import targets, target_names  (and pick_meta: site, window, settings)

    path: str, the targets .py written
    best: list of dict, one event per asteroid (the pick's top ones, ranked)
    a: argparse.Namespace of main (site, catalog, limits, ...)
    Returns: None
    """
    now = dt.datetime.now(dt.timezone.utc)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# generated by pysyzygos pick on {now:%Y-%m-%d %H:%M} UTC\n")
        f.write(f"# events {a.start} + {a.days:g} d, site {a.site or a.lat}, reach {a.reach:g} km, G <= {a.cam_limit:g}, "
                f"{a.aperture:g} cm aperture, {a.frames} frames, MagAdjust {a.mag_adjust:+g}, no extinction, "
                f"min duration {a.min_dur:g} s, min drop {a.min_drop:g}\n")
        f.write(f"# asteroids screened: {getattr(a, 'screened', '') or 'all'}\n")
        if getattr(a, "arch", None):
            from pysyzygos import spacecams
            f.write(f"# archive pick: {spacecams.describe(a.arch, a.sector is not None)}; observer {a.instrument} "
                    f"(star on a CCD while an image was taken)\n")
        f.write("# star altitude: " + ("above the site's horizon line" if getattr(a, "horizon_used", False)
                                       else f">= {a.min_alt:g} deg") + "\n")
        if a.a_min is not None or a.a_max is not None:
            f.write(f"# semi-major axis: {'excluded ' if a.a_exclude else ''}{'' if a.a_min is None else a.a_min} to "
                    f"{'' if a.a_max is None else a.a_max} AU\n")
        if getattr(a, "group_set", None) and a.group_set != set(GROUP_NAMES):
            f.write(f"# asteroid groups: {', '.join(GROUP_NAMES[g] for g in GROUP_NAMES if g in a.group_set)}\n")
        if getattr(a, "moons", False):
            f.write("# only asteroids with moons: known (JPL, Johnston, occultations) or suspected (Gaia DR4)\n")
        if WARNINGS:
            f.write(f"# WARNINGS: {'; '.join(WARNINGS)}\n")
        f.write(f"# order: best event first (sorted by {a.sort}); comment = that event\n\n")
        f.write("targets = [\n")
        for e in best:
            f.write(f"    {str(e['number'])!r},   # {e['name'][:28]:<28} {e['utc'][:16]}  G {e['star_mag']:5.2f}  "
                    f"drop {e['drop']:5.2f}  dur {e['dur_s']:4.2f} s  miss {e['miss_km']:5.1f} km\n")
        f.write("]\n\ntarget_names = {\n")
        for e in best:
            f.write(f"    {str(e['number'])!r}: {e['name']!r},\n")
        f.write("}\n")
        meta = dict(site=a.site, start=a.start, days=a.days, picked=f"{now:%Y-%m-%dT%H:%M:%S}", version=__version__, lat=a.lat, lon=a.lon,
                    reach_km=a.reach, cam_limit=a.cam_limit, hmax=None if a.all else a.hmax, top=a.top, sort=a.sort,
                    groups=sorted(getattr(a, "group_set", None) or GROUP_NAMES), a_min=a.a_min, a_max=a.a_max,
                    a_exclude=bool(a.a_exclude), moons=bool(getattr(a, "moons", False)), warnings=list(WARNINGS),
                    min_alt=a.min_alt, horizon=bool(getattr(a, "horizon_used", False)))
        if getattr(a, "arch", None):
            meta.update(instrument=a.instrument, sectors=sorted(a.arch["sectors"]),
                        exposure_s=sorted({v["cadence_s"] for v in a.arch["sectors"].values()}))
        f.write(f"\npick_meta = {meta!r}\n")


from pysyzygos.picks import SORT_KEYS, SORT_ASC                 # (shared with picks.retarget)


def main(argv=None):
    """CLI: pysyzygos pick (see --help): the screen of all asteroids for one site and window.

    argv: list of str or None (sys.argv[1:])
    Returns: int exit code (0 ok, 2 refused: pre-screen does not fit, site off the Earth for a pre-screen, ...)
    """
    cfg = {}
    try:
        from pysyzygos import config as C, mars
        g = lambda k, d: getattr(C, k, d)
        cfg = dict(site=g("site_name", None), picks_dir=g("picks_dir", "picks"), lat=C.LAT, lon=C.LON, ele=C.ELE, reach=C.max_shadow_dist, reach_sigma=g("reach_sigma", 0), min_alt=C.MIN_STAR_ALT,
                   sun=C.MAX_SUN_ALT, cache=C.cache_path, start=str(C.ct)[:10], days=C.days,
                   catalog=g("gaia_local_dir", "gaia_dr3_g16"), min_drop=g("min_mag_drop", 0.1),
                   cam_limit=g("pick_cam_limit", 15.0), aperture=g("pick_aperture_cm", 25.0),
                   mag_adjust=g("pick_mag_adjust", 0.0), extinction=g("pick_extinction", 0.0),
                   frames=g("pick_frames", 4), min_dur=g("pick_min_dur_s", 0.4), hmax=g("pick_hmax", 17.0),
                   horizon=g("HORIZON", []) if g("horizon_limit", True) else [],
                   site_dict=g("site", None) if isinstance(g("site", None), dict) else None,
                   min_alt_site=g("MIN_STAR_ALT_SITE", C.MIN_STAR_ALT), horizon_margin=g("HORIZON_MARGIN", 15.0))
    except (ImportError, AttributeError) as ex:
        print(f"note: pysyzygos_config.py not usable ({ex}); give the site on the command line", file=sys.stderr)
    c = lambda k, d=None: cfg.get(k, d)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("--start", default=c("start"), help="UTC date YYYY-MM-DD (default: config ct, else today)")
    ap.add_argument("--days", type=float, default=c("days", 30), help="window length (default: config days)")
    ap.add_argument("--hmax", type=float, default=c("hmax", 17.0), help="asteroids with H below this (default 17)")
    ap.add_argument("--all", action="store_true", help="exhaustive: all numbered asteroids, any H (~900k, slower)")
    ap.add_argument("--groups", default="all",
                    help="asteroid groups to screen, comma separated: " + ", ".join(f"{k} ({n})" for k, n in GROUP_NAMES.items())
                         + "; default all")
    ap.add_argument("--a-min", type=float, help="only asteroids with a semi-major axis of at least this, AU")
    ap.add_argument("--a-max", type=float, help="only asteroids with a semi-major axis of at most this, AU")
    ap.add_argument("--a-exclude", action="store_true", help="screen the asteroids OUTSIDE the --a-min/--a-max range")
    ap.add_argument("--moons", action="store_true",
                    help="only asteroids with a known or suspected moon: JPL's satellite count, Johnston's list, "
                         "satellites seen in occultations, Gaia DR4 candidates (any, wobble only too)")
    ap.add_argument("--lat", type=float, default=c("lat"))
    ap.add_argument("--lon", type=float, default=c("lon"), help="east-positive degrees")
    ap.add_argument("--ele", type=float, default=c("ele", 0.0), help="site height, m")
    ap.add_argument("--reach", type=float, help="km you can travel from the site (default: config max_shadow_dist; "
                    "0 with --instrument)")
    ap.add_argument("--reach-sigma", type=int, choices=range(4),
                    help="the reach counts from the path's n-sigma limit (0 = from the shadow's edge; config "
                         "reach_sigma; 0 with --instrument); the pick allows 200 mas at the asteroid's distance, the search the real sigma")
    ap.add_argument("--min-alt", type=float, help="minimum star altitude, deg (default: the site's min_alt; a site "
                    "with a horizon: its lowest point, the horizon line decides; config horizon_limit)")
    ap.add_argument("--no-horizon", action="store_true", help="ignore the site's horizon (the site's min_alt only)")
    ap.add_argument("--bright-pass", dest="bright_pass", action="store_true", default=bool(c("pick_bright_pass", True)),
                    help="with a pre-screen built without the brightest stars (Hipparcos/USNO add-on): a second pass "
                         "for them over all asteroids the pre-screen left out (~2 min for 20 days; config "
                         "pick_bright_pass)")
    ap.add_argument("--no-bright-pass", dest="bright_pass", action="store_false")
    ap.add_argument("--max-sun-alt", type=float, default=c("sun", 0.0), help="Sun must be below this, deg")
    ap.add_argument("--min-drop", type=float, default=c("min_drop", 0.1), help="smallest useful magnitude drop")
    ap.add_argument("--cam-limit", type=float, default=c("cam_limit", 15.0), help="faintest star, G (bright-star index)")
    ap.add_argument("--aperture", type=float, default=c("aperture", 25.0), help="telescope aperture, cm")
    ap.add_argument("--mag-adjust", type=float, default=c("mag_adjust", 0.0),
                    help="OWC MagAdjust: + for better conditions (dark sky, sensitive camera), - for worse")
    ap.add_argument("--extinction", type=float, default=c("extinction", 0.0),
                    help="ignored (kept for old command lines): the pick uses no extinction, the search applies the site's")
    ap.add_argument("--frames", type=int, default=c("frames", 4), help="exposures the event must last (detection frames)")
    ap.add_argument("--min-dur", type=float, default=c("min_dur", 0.4),
                    help="recorded only: the pick keeps any short dip")
    ap.add_argument("--sort", choices=sorted(SORT_KEYS), default="chance",
                    help="ranking (default since 1.10.3: highest chance at the site first; before: mag)")
    ap.add_argument("--top", type=int, default=200,      # 40 until 1.7.1, 400 by brightest star until 1.10.2
                    help="asteroids written to targets.py (best events first)")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2), help="parallel processes")
    ap.add_argument("--mp-start", choices=("spawn", "forkserver", "fork"), default="spawn",
                    help="how worker processes start (default spawn; fork shares the parent's open SPICE kernel files "
                         "and breaks parallel reads, for diagnosis only)")
    ap.add_argument("--catalog", default=c("catalog", "gaia_dr3_g16"), help="local Gaia catalog folder")
    ap.add_argument("--sbdb-cache", help="SBDB download cache (default: <config cache_path>/PySyzygos_sbdb_cache.json)")
    ap.add_argument("--prescreen", metavar="FILE|auto|all",
                    help="screen only the asteroids of this pre-screen (pysyzygos prescreen build): faster, the same "
                         "events if the pre-screen covers the window and the site and its limits are as loose; "
                         "'auto': the newest fitting one in prescreen/, else all asteroids; 'all' (or none, the "
                         "default): the full screen of all asteroids, pre-screens ignored (they are kept)")
    ap.add_argument("--instrument", help="archive pick: events a space camera may have recorded (TESS; needs the "
                    "optional extra 'space': pip install \"pysyzygos[space]\"); the observer is the spacecraft")
    ap.add_argument("--sector", type=int, help="with --instrument TESS: one sector (window = its full-frame images); "
                    "without it the sectors in --start/--days")
    ap.add_argument("-o", "--output", default="pick_events.csv")
    ap.add_argument("--targets-file", default="targets.py", help="importable targets list ('' to skip)")
    ap.add_argument("--picks-dir", default=c("picks_dir", "picks"),
                    help="also save this pick per site and window here, for later searches ('' to skip)")
    a = ap.parse_args(argv)
    a.arch, a.from_site = None, False
    _site = c("site_dict") or {}
    if not a.instrument and str(_site.get("body", "")).lower() == "space" and _site.get("instrument") \
            and (a.lat, a.lon) == (c("lat"), c("lon")):  # the site's Camera field (Site tab): the archive pick
        a.instrument, a.from_site = str(_site["instrument"]), True
    if a.instrument:                                    # the archive pick (spacecams.py): a space camera's images
        from pysyzygos import spacecams
        try:
            inst = spacecams.instrument(a.instrument)
        except KeyError as ex:
            ap.error(str(ex))
        if inst["key"] == "TESS" and not spacecams.available():
            print(f"pick --instrument TESS needs tess-point (optional): {spacecams.INSTALL_HINT}", file=sys.stderr)
            return 2
        if a.from_site and spacecams.instrument(a.instrument)["spacecraft"].upper() != \
                str(_site.get("spacecraft", "")).upper():
            ap.error(f"the site's camera field {a.instrument} does not belong to its spacecraft "
                     f"{_site.get('spacecraft')}")
        a.instrument = inst["key"]
        a.lat = 0.0 if a.lat is None else a.lat         # not used: the observer is the spacecraft
        a.lon = 0.0 if a.lon is None else a.lon
        a.reach = 0.0 if a.reach is None else a.reach
        a.reach_sigma = 0 if a.reach_sigma is None else a.reach_sigma   # a point observer: the nominal path
    a.reach = c("reach", 20.0) if a.reach is None else a.reach
    a.reach_sigma = c("reach_sigma", 0) if a.reach_sigma is None else a.reach_sigma
    if a.lat is None or a.lon is None:
        ap.error("need --lat and --lon (no pysyzygos_config.py found)")
    a.start = a.start or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    if a.sbdb_cache is None:
        a.sbdb_cache = os.path.join(c("cache") or tempfile.gettempdir(), "PySyzygos_sbdb_cache.json")

    hmax = None if a.all else a.hmax
    try:
        a.group_set = parse_groups(a.groups)
    except ValueError as ex:
        ap.error(str(ex))
    T = {"start": time.time()}                          # phase timings (printed at the end)
    fields, data, fetched = fetch_sbdb(hmax, a.sbdb_cache)
    rows = build_rows(fields, data, hmax)
    if a.reach_sigma:                                   # the n-sigma reach: each asteroid's own sigma outside the main
        from pysyzygos import sigmatable                # belt (sigma_table.json, pysyzygos sigmas build)
        sig = sigmatable.load()
        for r in rows:
            if int(r["number"]) in sig:
                r["sig1"] = sig[int(r["number"])]
        if not sig:
            WARNINGS.append(f"{SIGMA_WARNING} (pysyzygos sigmas build): NEOs, Mars-crossers, Trojans, Centaurs and TNOs "
                            "with the fixed allowance")
            print(f"WARNING: {WARNINGS[-1]} (thousands of km: their events can be far from the site; System tab: "
                  f"build the sigma table, ~1 h once)", file=sys.stderr)   # in the log too, not only the pick's meta
    T["list"] = time.time()
    N = {"list": len(rows)}                             # counts for the step summary
    import spiceypy as spice
    from pysyzygos import screen as SC
    SC.load_kernels(spice, HOME)
    T["kernels"] = time.time()
    et0 = spice.str2et(a.start + "T00:00:00")
    et1 = et0 + a.days * 86400.0
    if a.instrument:                                    # one sector's FFIs, or the sectors in the pick's dates
        from pysyzygos import spacecams
        a.arch = spacecams.archive_opt(a.instrument, spice, HOME, sector=a.sector, et0=et0, et1=et1,
                                       log=lambda m: print(m, file=sys.stderr))
        for sc in a.arch["skipped"]:
            WARNINGS.append(f"{a.instrument} sector {sc}: not in this tess-point's pointing table (left out; update "
                            f"tess-point)")
            print(f"WARNING: {WARNINGS[-1]}", file=sys.stderr)
        if not a.arch["sectors"]:
            where = f"sector {a.sector}" if a.sector is not None else f"{a.start} + {a.days:g} d"
            print(f"pick: no {a.instrument} full-frame images known for {where} (MIT's table: a gap between sectors, a "
                  f"sector still to come, or the table not reachable)", file=sys.stderr)
            return 2
        if a.sector is not None:                        # the sector's span is the window
            et0, et1 = (spice.str2et(x) for x in a.arch["window"])
            a.start, a.days = a.arch["window"][0][:10], round((et1 - et0) / 86400.0, 3)
        print(f"{spacecams.describe(a.arch, a.sector is not None)}: only where a star was on a CCD while an image was "
              f"taken (tess-point)", file=sys.stderr)
    # the observer off the Earth (site key body: Mars, or "space": a spacecraft / own orbit; observer.py): the
    # workers build it from the site dict; pre-screens are whole-Earth files, so every asteroid is screened
    a.site_obs, a.cache_obs = None, c("cache")
    _sd = c("site_dict")
    if a.arch and not a.from_site:                      # the spacecraft of the archive pick (CLI)
        from pysyzygos import spacecams
        _sd = dict(body="space", spacecraft=spacecams.instrument(a.instrument)["spacecraft"],
                   name=f"{a.instrument}" + (f" S{a.sector}" if a.sector is not None else ""))
    if _sd and str(_sd.get("body", "earth")).lower() != "earth" and (a.arch or (a.lat, a.lon) == (c("lat"), c("lon"))):
        a.site_obs = _sd
        if a.prescreen not in ("all", "none"):
            print(f"pick off the Earth ({_sd.get('body')}): pre-screens hold events on the Earth only: screening all "
                  f"asteroids (slower)", file=sys.stderr)
        a.prescreen = "none"
        if str(_sd.get("body")).lower() == "space":       # its ephemeris once here (the workers find it cached)
            from pysyzygos import spacecraft as SCR
            SCR.load(spice, _sd, et0, et1, c("cache"), log=lambda m: print(m, file=sys.stderr))
            _why = SCR.describe_quality(SCR.LAST.get("name", ""), SCR.LAST.get("info") or {},
                                        *SCR.quality(spice, SCR.LAST.get("info"), et1))
            if _why:                                       # the window reaches beyond the measured trajectory
                WARNINGS.append(_why)
                print(f"WARNING: {_why}", file=sys.stderr)
            if SCR.LAST.get("note"):                       # Horizons did not answer: an older trajectory
                WARNINGS.append(SCR.LAST["note"])
        elif str(_sd.get("body")).lower() == "mars":       # its kernel once here: every worker would download it
            from pysyzygos import mars
            if not mars.load(spice, et0 - 86400.0, et1 + 86400.0, HOME, log=lambda m: print(m, file=sys.stderr)):
                sys.exit("pick: no Mars kernel for this window (see above)")
    from pysyzygos import kernels as K
    span = K.pck_span(spice, os.path.join(HOME, K.EARTH_PCK))
    if (et0 < span[0] or et1 > span[1]) and not K.historic_earth_pck(HOME):
        print("window before 2000 or after the Earth orientation prediction: getting the historic/long-term Earth "
              "orientation file", file=sys.stderr)
        if not K.download_historic_earth_pck(HOME):            # the workers load it (screen.load_kernels)
            sys.exit("no Earth orientation for the whole window: pysyzygos setup --historic-earth (when online)")
        spice.kclear()
        SC.load_kernels(spice, HOME)                           # again, the historic file first
    ok, why = K.long_term_check(spice, HOME, et1)
    if not ok:
        sys.exit(f"no Earth orientation for the whole window: {why}. Shorten the window (days) or refresh the Earth "
                 f"orientation (System tab, or pysyzygos setup --refresh-earth)")
    if why:
        WARNINGS.append(why)                                   # pick_meta, targets.py header, the search's Warnings
        print(f"WARNING: {why}", file=sys.stderr)
    opt = dict(reach_km=a.reach, reach_sigma=a.reach_sigma, min_alt=a.min_alt, max_sun_alt=a.max_sun_alt, min_drop=a.min_drop,
               min_dur=a.min_dur, cam_limit=a.cam_limit, aperture=a.aperture, frames=a.frames,
               mag_adjust=a.mag_adjust, extinction=a.extinction)
    use_hz = bool(c("horizon")) and not a.no_horizon and (a.lat, a.lon) == (c("lat"), c("lon")) and not a.arch
    if a.arch:
        opt["footprint"] = a.arch                       # screen.screen: on a CCD while an FFI was exposing
    if a.min_alt is None:                               # the horizon's lowest point, else the site's own min_alt
        a.min_alt = c("min_alt", 10.0) if use_hz else c("min_alt_site", c("min_alt", 10.0))
    opt["min_alt"] = a.min_alt
    if use_hz:
        opt["horizon"] = c("horizon")                   # the config site's horizon replaces min_alt (screen.screen)
        opt["horizon_margin"] = c("horizon_margin", 15.0)  # negative: stars that far behind the line count
        a.horizon_used = True
        print(f"horizon: the site's ({len(opt['horizon'])} points, {a.min_alt:g}-"
              f"{max(h for _, h in opt['horizon']):g} deg) instead of a flat minimum altitude", file=sys.stderr)
    from pysyzygos import gaia_local as L
    sup = bool(L.use_supplement() and L.has_supplement(a.catalog))   # high-RUWE stars too: the pre-screen must have them
    from pysyzygos.picks import selection as _selection         # a pre-screen of some groups only fits this selection
    opt_ps = dict(hmax=hmax, hmax_all=a.all, supplement=sup,
                  selection=_selection(a.group_set, a.a_min, a.a_max, a.a_exclude))
    if a.prescreen in ("all", "none"):                  # the full screen, pre-screens ignored
        a.prescreen = None
    if a.prescreen == "auto":                           # the newest fitting pre-screen, else the full screen
        from pysyzygos import prescreen as PS
        path, _, other = PS.best_fit(et0, et1, a.lat, a.lon, dict(opt, **opt_ps))
        if path is None:
            print("pre-screen: none fits this pick" + "".join(f"\n  {os.path.basename(p)}: {'; '.join(bad)}"
                                                            for p, _, bad in other)
                  + "\n  -> screening all asteroids", file=sys.stderr)
        a.prescreen = path
    all_rows, with_bright = rows, True                  # (a full screen meets the bright-star add-on's stars too)
    if a.prescreen:                                     # only the asteroids with events in the pre-screen
        from pysyzygos import prescreen as PS
        meta = PS.read_meta(a.prescreen)
        bad = PS.check(meta, et0, et1, a.lat, a.lon, dict(opt, **opt_ps))
        if bad:
            print(f"pre-screen {a.prescreen} does not fit this pick: " + "; ".join(bad) +
                  ". Build a fitting one (pysyzygos prescreen build) or pick without --prescreen.", file=sys.stderr)
            return 2
        n_all = len(rows)
        from pysyzygos import components                # binaries searched body by body: their moons' events
        kn = {int(n) for n in components.known()}       # may not be in a pre-screen (screened with the system)
        from pysyzygos import reach                     # the n-sigma reach: a pre-screen built before 1.5.4 holds the
        old = tuple(int(x) for x in re.findall(r"\d+", str(meta.get("version") or "0"))[:3]) < (1, 5, 4)   # asteroids
        other = (lambda r: not reach.is_main(r.get("group"), r.get("a")) or reach.is_far(r.get("a"), r.get("group"))) \
            if a.reach_sigma and old else (lambda r: False)   # outside the main belt without their wide margin:
        #                                                     # all of them screened (~25,000; ABOUT 2.7.1)
        lo = a.a_min if a.a_min is not None else 0.0     # the site test only for asteroids that the group and range
        hi = a.a_max if a.a_max is not None else float("inf")   # filters below keep and that are not screened anyway
        want = [r for r in rows if r["group"] in a.group_set and (lo <= r["a"] <= hi) != bool(a.a_exclude)
                and int(r["number"]) not in kn and not other(r) and _moon_ok(r, a)]
        if PS.is_global(a.prescreen) and not want:       # e.g. only groups outside the main belt, old pre-screen
            keep, how = set(), "no site test needed: all chosen asteroids are screened"
        elif PS.is_global(a.prescreen):                 # whole Earth: the site test on the stored shadow elements
            t_q = time.time()
            wide = {int(r["number"]): float(reach.allowance_km(a.reach_sigma, reach.delta_max_km(r["a"], r["e"]),
                                                                r.get("group"), r.get("a"), r.get("sig1")))
                    for r in want} if a.reach_sigma else {}
            keep, n_win, n_tested = PS.site_numbers(a.prescreen, spice, et0, et1, a.lat, a.lon, a.ele,
                                                    dict(opt, widening=wide, only=[int(r["number"]) for r in want],
                                                         hmax=None if a.all else hmax),
                                                    log=lambda t: print(t, file=sys.stderr, flush=True))
            from pysyzygos import fastkernels as FK
            WARNINGS.extend(x for x in FK.NOTES if x not in WARNINGS)   # Numba failed: NumPy used (run warning)
            bad = [f"{n} {d} of {c}" for n, c, d in FK.MISMATCH if d]
            if bad:
                WARNINGS.append("site test: Numba differed from NumPy (" + ", ".join(bad) + " events; NumPy's result used)")
            how = (f"site test of {n_tested} of {n_win} events (G <= {a.cam_limit:g}, reach {a.reach:g} km, {FK.engine()}"
                   + (", index" if PS.has_index(a.prescreen) else "; no index: pysyzygos prescreen index FILE")
                   + f") in {time.time() - t_q:.1f} s")
        else:
            print(f"pre-screen {os.path.basename(a.prescreen)}: reading its events in the window "
                  f"({os.path.getsize(a.prescreen) / 1e9:.1f} GB) ...", file=sys.stderr, flush=True)
            t_r, t_said = time.time(), [time.time()]

            def said(frac):                             # percent and ETA every few seconds (slow disks)
                now = time.time()
                if now - t_said[0] >= 3.0 and frac < 1.0:
                    t_said[0] = now
                    el = now - t_r
                    print(f"  {100 * frac:3.0f} %, {el:.0f} s, ETA {el / max(frac, 1e-9) - el:.0f} s",
                          file=sys.stderr, flush=True)
            keep = PS.numbers(a.prescreen, et0, et1, a.cam_limit, progress=said)
            print(f"  read in {time.time() - t_r:.1f} s", file=sys.stderr, flush=True)
            how = f"events in the window with a star G <= {a.cam_limit:g}"
        rows = [r for r in rows if int(r["number"]) in keep or int(r["number"]) in kn or other(r)]
        with_bright = bool(meta.get("bright"))
        print(f"pre-screen {PS.describe(a.prescreen, meta)}: {len(rows)} of {n_all} asteroids ({how})", file=sys.stderr)
        a.screened = f"{len(rows)} of {n_all} (pre-screen {os.path.basename(a.prescreen)})"
    if a.a_min is not None or a.a_max is not None:       # a semi-major-axis range (AU)
        n_before = len(rows)
        lo, hi = (a.a_min if a.a_min is not None else 0.0), (a.a_max if a.a_max is not None else float("inf"))
        rows = [r for r in rows if (lo <= r["a"] <= hi) != bool(a.a_exclude)]
        rng = (f"a {a.a_min:g}-{a.a_max:g} AU" if a.a_min is not None and a.a_max is not None else
               f"a >= {a.a_min:g} AU" if a.a_min is not None else f"a <= {a.a_max:g} AU")
        rng = f"not {rng}" if a.a_exclude else rng
        print(f"{rng}: {len(rows)} of {n_before} asteroids", file=sys.stderr)
        a.screened = (f"{a.screened} -> " if getattr(a, "screened", "") else "") + f"{len(rows)} of {n_before} with {rng}"
    if a.group_set != set(GROUP_NAMES):                 # only the chosen asteroid groups (JPL orbit class)
        n_before = len(rows)
        count = {}
        for r in rows:
            count[r["group"]] = count.get(r["group"], 0) + 1
        rows = [r for r in rows if r["group"] in a.group_set]
        print(f"asteroid groups {', '.join(GROUP_NAMES[g] for g in GROUP_NAMES if g in a.group_set)}: {len(rows)} of "
              f"{n_before} asteroids (" + ", ".join(f"{GROUP_NAMES[g]} {count.get(g, 0)}" for g in GROUP_NAMES) + ")",
              file=sys.stderr)
        a.screened = (f"{getattr(a, 'screened', '') or n_before} -> " if getattr(a, "screened", "") else "") + \
            f"{len(rows)} of {n_before} in groups " + ", ".join(GROUP_NAMES[g] for g in GROUP_NAMES if g in a.group_set)
    if getattr(a, "moons", False):                      # only asteroids with a known or suspected moon
        n_before = len(rows)
        rows = [r for r in rows if _moon_ok(r, a)]
        print(f"only with moons (known or suspected): {len(rows)} of {n_before} asteroids", file=sys.stderr)
        a.screened = (f"{a.screened} -> " if getattr(a, "screened", "") else "") + \
            f"{len(rows)} of {n_before} with moons"
    T["select"] = time.time()
    N["screened"] = len(rows)
    a.site = c("site") if (a.lat, a.lon) == (c("lat"), c("lon")) else None
    if a.arch and not a.from_site:                      # saved picks per instrument (and sector)
        a.site = f"{a.instrument}" + (f" S{a.sector}" if a.sector is not None else "")
    print(f"{len(rows)} asteroids, {a.start} + {a.days:g} d, site {a.site or ''}"
          f"{'' if a.arch else f' {a.lat:.4f} {a.lon:.4f}'}, reach {a.reach:g} km, "
          f"G <= {a.cam_limit:g}, {a.workers} workers", file=sys.stderr)
    t0 = time.time()
    ev = run_screen(rows, et0, et1, opt, (a.catalog, a.cam_limit, a.lat, a.lon, a.ele, *site_obs_args(a, et0, et1)), a.workers, mp_start=a.mp_start)
    print(f"screened in {time.time() - t0:.0f} s: {len(ev)} events", file=sys.stderr)
    if not with_bright and a.bright_pass:
        ev += bright_events(spice, all_rows, rows, et0, et1, opt, a)
    elif not with_bright:
        print("brightest stars (not in this pre-screen): second pass off (--bright-pass, Pick tab checkbox)",
              file=sys.stderr, flush=True)
    T["screen"] = time.time()
    N["events"] = len(ev)

    E = pd.DataFrame(ev)
    if E.empty:
        print("no events found")
        print_timing(T, a.prescreen, N)
        return 0
    E["utc"] = [spice.et2utc(x, "ISOC", 0) for x in E.et]
    info = {int(r["number"]): r for r in rows}           # the orbit class and its flags with every event
    E["class"] = [info.get(int(n), {}).get("cls", "") for n in E.number]
    E["pha"] = [bool(info.get(int(n), {}).get("pha")) for n in E.number]
    E["sats"] = [int(info.get(int(n), {}).get("sats") or 0) for n in E.number]
    E["a_au"] = [round(float(info.get(int(n), {}).get("a") or float("nan")), 4) for n in E.number]
    E = E.sort_values(SORT_KEYS[a.sort], ascending=SORT_ASC[a.sort]).reset_index(drop=True)
    cols = ["number", "name", "H", "utc", "star", "star_mag", "drop", "dur_s", "dur_max_s", "mag_margin",
            "miss_km", "inside", "star_alt", "sun_alt", "m_ast", "D_km", "D_est", "speed_kms", "cc", "star_ra",
            "star_dec", "et", "star_kind", "star_ruwe", "class", "pha", "sats", "a_au", "sigma_km", "chance"]   # newer: at the end
    if a.arch:                                          # the archive pick: where and when the camera recorded it
        from pysyzygos import spacecams
        E["ffi_start_utc"] = [spice.et2utc(x, "ISOC", 1) for x in E.ffi_start_et]
        E["ffi_file"] = [spacecams.ffi_name(u, s_, c_, d_) for u, s_, c_, d_ in
                         zip(E.ffi_start_utc, E.sector, E.camera, E.ccd)]
        E["tesscut"] = [spacecams.tesscut_url(r_, d_, s_) for r_, d_, s_ in zip(E.star_ra, E.star_dec, E.sector)]
        cols += ["instrument", "sector", "camera", "ccd", "col", "row", "exposure_s", "ffi_start_utc", "ffi_offset_s",
                 "momentum_dump", "chord_s", "dip_pct", "ffi_file", "tesscut"]
    for col in ("star_kind", "star_ruwe"):
        if col not in E:
            E[col] = 0 if col == "star_kind" else float("nan")
    E[cols].to_csv(a.output, index=False, float_format="%.6g")
    print(f"{'#':>7} {'name':<26} {'UT':<19} {'G':>5} {'drop':>5} {'dur':>5}  {'marg':>5} {'miss':>6} {'alt':>4}")
    for e in E.head(max(a.top, 20)).itertuples():
        print(f"{e.number:>7} {e.name[:26]:<26} {e.utc[:19]:<19} {e.star_mag:5.2f} {e.drop:5.2f} "
              f"{e.dur_s:5.2f}{'~' if e.D_est else ' '}{e.mag_margin:6.2f} {e.miss_km:6.1f} {e.star_alt:4.0f}")
    best = E.drop_duplicates("number").head(a.top).to_dict("records")
    if a.targets_file:
        write_targets(a.targets_file, best, a)
    saved = None
    if a.picks_dir and a.site:                          # kept per site and window: search.py reuses it
        from pysyzygos import picks
        os.makedirs(a.picks_dir, exist_ok=True)
        saved, saved_csv = picks.paths(a.site, a.start, a.days, a.picks_dir)
        write_targets(saved, best, a)
        E[cols].to_csv(saved_csv, index=False, float_format="%.6g")
    raw = {int(r[fields.index("spkid")]): dict(zip(fields, r)) for r in data}
    n_put = sbdb.put({str(e["number"]): sbdb.entry_from_bulk(raw[int(e["spkid"])], fetched)
                               for e in best if int(e["spkid"]) in raw}, c("cache"))
    print(f"\nall events: {a.output}   (~ = diameter from H; dur is nominal, detection uses the upper size bound;\n"
          f"marg = magnitudes below the OWC observability limit)")
    if a.targets_file:
        print(f"targets of the best {len(best)} events: {a.targets_file}   ->   from targets import targets")
    if saved:
        print(f"saved for site {a.site}, {a.start} + {a.days:g} d: {saved} (+ .csv); searches of this site and window use it")
    print(f"size data of {n_put} targets -> {sbdb.cache_file(c('cache'))}", file=sys.stderr)
    N["targets"] = len(best)
    print_timing(T, a.prescreen, N)
    return 0


def print_timing(T, prescreen, N=None):
    """One line: where the pick's time went (start-up = Python and imports, from when the command started), and the
    step summary (steps.py: a table, and the line the GUI shows as the run summary). N: counts per step.

    T: dict {step: time.time() at its end} (start, list, kernels, select, screen, output)
    prescreen: str, the pre-screen choice (for the summary)
    N: dict {step: count} or None
    Returns: None
    """
    T["output"] = time.time()
    t0 = float(os.environ.get("PYSYZYGOS_T0") or T["start"])
    d = lambda a, b: T[b] - T[a]
    print(f"timing: total {T['output'] - t0:.1f} s = start-up {T['start'] - t0:.1f} + asteroid list "
          f"{d('start', 'list'):.1f} + kernels {d('list', 'kernels'):.1f} + "
          f"{'pre-screen' if prescreen else 'asteroid choice'} {d('kernels', 'select'):.1f} + screen (workers incl.) "
          f"{d('select', 'screen'):.1f} + output {d('screen', 'output'):.1f} s", file=sys.stderr)
    from pysyzygos.steps import Steps
    N, S = N or {}, Steps("pick")
    S.t0 = t0
    S.add("start-up (Python, modules)", T["start"] - t0)
    S.add("asteroid list (JPL SBDB)", d("start", "list"), N.get("list"), "asteroids")
    S.add("kernels (SPICE)", d("list", "kernels"))
    S.add("pre-screen site test" if prescreen else "asteroid choice", d("kernels", "select"), N.get("screened"),
          "asteroids kept")
    if "screen" in T:
        S.add("screen (workers)", d("select", "screen"), N.get("events"), "events")
        S.add("output (tables, targets)", d("screen", "output"), N.get("targets"), "targets")
    if prescreen:
        S.info["prescreen"] = os.path.basename(str(prescreen))
    S.emit()


if __name__ == "__main__":
    sys.exit(main())
