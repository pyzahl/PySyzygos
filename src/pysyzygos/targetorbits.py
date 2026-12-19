"""targetorbits.py - JPL Horizons orbit files of the targets (cache, download, outage fallbacks), NIMA ephemerides, a
binary's bodies (from search.py; split 2026-12-15).

Import-safe: the run state (config, the observer, warnings) is in searchstate.py, set by search.py.
"""
from pathlib import Path
import base64
import contextlib
import math
import os
import sys
import threading
import time

import requests
import spiceypy as spice

from pysyzygos import binaries, bodies, components, urls as U
from pysyzygos.searchstate import (BODIES, HORIZONS, HORIZONS_FAULTS, NIMA_STATE, NIMA_USED, OLD_ORBITS, ORBIT_ALT, ORBIT_SOLUTION, SKIPPED,
                                   WARNINGS, _loaded, run_note)
from pysyzygos.targetinfo import sbdb_phys

from pysyzygos import searchstate as S


def load_orbit(target_id, epochs):
    """fetch_target_orbit for the run loop: True when the orbit is loaded; False, with a one-line reason, when JPL
    Horizons has no such object (e.g. a mistyped number) or cannot be reached, so the run goes on with the others.

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    epochs: dict(start, stop str 'YYYY-MM-DD'): the span of the orbit file
    Returns: bool (False: SKIPPED gets the target)
    """
    try:
        fetch_target_orbit(target_id, epochs)
        return True
    except (RuntimeError, requests.RequestException, ValueError) as ex:
        print(f"{target_id}: no orbit from JPL Horizons ({str(ex).strip()[:200]}), skipping")
        SKIPPED.append(str(target_id))
        return False


def _spk_file(target_id, epochs, cache_dir=None):
    """The cache path of this target's orbit file for this span.

    target_id: str, the target
    epochs: dict(start, stop str 'YYYY-MM-DD'): the span of the orbit file
    cache_dir: str or None, the cache folder (None: config cache_path)
    Returns: pathlib.Path
    """
    return Path(cache_dir or S.config.cache_path) / f"PySyzygos_asteroid_{target_id}_{epochs['start']}_{epochs['stop']}.bsp"


def _spk_stale(fn):
    """Missing, or older than orbit_max_age_days: to be downloaded.

    fn: pathlib.Path, an orbit file
    Returns: bool
    """
    max_age = float(getattr(S.config, "orbit_max_age_days", 7)) * 86400.0
    return not fn.is_file() or time.time() - fn.stat().st_mtime > max_age


def _fresh_spk(target_id, epochs, cache_dir=None):
    """A cached orbit file of this asteroid, at most orbit_max_age_days old, whose span covers this window: the
    window's own file, else the newest one downloaded for another window that includes it (e.g. a longer search
    before). Path or None (then it is downloaded).

    target_id: str, the target
    epochs: dict(start, stop str 'YYYY-MM-DD'): the span of the orbit file
    cache_dir: str or None, the cache folder (None: config cache_path)
    Returns: pathlib.Path or None
    """
    cache_dir = cache_dir or S.config.cache_path
    fn = _spk_file(target_id, epochs, cache_dir)
    if not _spk_stale(fn):
        return fn
    from pysyzygos import offline
    start, stop = str(epochs['start'])[:10], str(epochs['stop'])[:10]
    hits = []
    for f in Path(cache_dir).glob(f"PySyzygos_asteroid_{target_id}_*.bsp"):
        m = offline.SPK_RE.search(f.name)
        if m and m[1] == str(target_id) and m[2] <= start and stop <= m[3] and not _spk_stale(f):
            hits.append((f.stat().st_mtime, str(f)))
    return Path(max(hits)[1]) if hits else None


def horizons_up(connect_s=10):
    """Whether JPL Horizons accepts connections: probed once per run (connect_s at most), False from the first failed
    connection on. When it does not, the run takes cached orbit files and the default path uncertainty at once instead
    of waiting for every request (an outage cost ~1 min per target before). Network only: safe in threads.

    connect_s: float, s, the probe's connect timeout
    Returns: bool (HORIZONS['up'])
    """
    if "up" not in HORIZONS and S.LOCAL_ONLY:
        HORIZONS["up"] = False
        WARNINGS["local_only"] = ("local data only (no network): orbits, sizes and path uncertainties from the caches "
                                  "and offline copies, no Gaia online check, WDS/VSX from local copies only")
        print("Local data only: orbits from cached files that cover the window (any age), path uncertainties from "
              "the caches", flush=True)
    if "up" not in HORIZONS:
        import socket
        from urllib.parse import urlparse
        host = urlparse(U.URL_JPL_HORIZONS_API).hostname
        try:
            socket.create_connection((host, 443), timeout=connect_s).close()
            HORIZONS["up"] = True
        except OSError as e:
            HORIZONS["up"] = False
            WARNINGS["horizons"] = f"JPL Horizons did not answer ({type(e).__name__})"
            print(f"WARNING: JPL Horizons ({host}) does not answer ({type(e).__name__}: {str(e)[:60]}): orbits from "
                  f"cached files that cover the window, default path uncertainties", flush=True)
    return HORIZONS["up"]


def horizons_command(target_id):
    """Horizons COMMAND for a small body: the number ('218001;') or, unnumbered, the provisional designation, quoted
    for its space ("'DES=2026 ED138;'"; unquoted Horizons answers 'missing COMMAND content').

    target_id: str or int, asteroid number or provisional designation
    Returns: str
    """
    t = str(target_id).strip()
    return t + ";" if t.isdigit() else f"'DES={t};'"


def _horizons_spk(target_id, epochs, timeout=60):
    """The asteroid's SPK from JPL Horizons as bytes (network only, no SPICE: safe in threads). Raises
    requests.RequestException (network) or RuntimeError (no such object, no SPK). A connection that fails, or an
    answer that is a server fault (HORIZONS_FAULTS, raised as requests.ConnectionError), marks Horizons as down for
    the rest of the run (horizons_up), so fetch_target_orbit takes cached files.

    target_id: str, asteroid number or designation
    epochs: dict(start, stop str 'YYYY-MM-DD'): the span of the orbit file
    timeout: float, s, for the answer
    Returns: bytes (an SPK file)
    """
    for k in range(3):                                        # Horizons answers 503 to too many requests at once
        try:
            resp = requests.get(U.URL_JPL_HORIZONS_API,
                                params={'format': 'json', 'COMMAND': horizons_command(target_id), 'EPHEM_TYPE': 'SPK',
                                        'MAKE_EPHEM': 'YES', 'START_TIME': epochs['start'],
                                        'STOP_TIME': epochs['stop'], 'OBJ_DATA': 'NO'},
                                timeout=(10, timeout))         # connect within 10 s, the answer within timeout
        except requests.ConnectionError as e:                 # refused or connect timeout: no more requests this run
            HORIZONS["up"] = False
            WARNINGS["horizons"] = f"JPL Horizons did not answer ({type(e).__name__})"
            raise
        if resp.status_code != 503 or k == 2:
            break
        time.sleep(1.0 + k)
    resp.raise_for_status()
    data = resp.json()
    if 'spk' not in data:
        text = " ".join(str(data.get('result', data)).split())
        if "out of bounds" in text or "No matches found" in text:
            raise RuntimeError(f"no such object in Horizons: {text[:160]}")
        if any(s in text for s in HORIZONS_FAULTS):            # Horizons itself is broken: down for the run
            if HORIZONS.get("up", True):
                print(f"WARNING: JPL Horizons answers with a server error ({text[:120]}): orbits from cached files "
                      f"that cover the window, default path uncertainties", flush=True)
            HORIZONS["up"] = False
            WARNINGS["horizons"] = f"JPL Horizons answered with a server error ({text[:40].strip()} ...)"
            raise requests.ConnectionError(f"JPL Horizons server error: {text[:120]}")
        raise RuntimeError(f"Horizons gave no SPK: {text[:200]}")
    return base64.b64decode(data['spk'])


def _save_spk(fn, blob):
    """Write an orbit file atomically (temp file + os.replace) and keep an offline copy if switched on.

    fn: pathlib.Path, the cache file
    blob: bytes, the SPK
    Returns: None
    """
    from pysyzygos import offline
    tmp = Path(str(fn) + f".{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_bytes(blob)
    os.replace(tmp, fn)                                        # atomic: never a half-written orbit file
    offline.keep_spk(fn)                                       # a copy for offline use, if switched on


def prefetch_orbits(targets, epochs, workers=2):
    """Download the missing or stale orbit files of these asteroids in parallel (network only, threads; SPICE loads
    them later in the main thread). Failures are left to fetch_target_orbit (fallbacks, messages). Returns the count.

    targets: iterable of str, the run's targets (planets and moons are left out)
    epochs: dict(start, stop str 'YYYY-MM-DD'): the span of the orbit file
    workers: int, parallel downloads
    Returns: int, files downloaded
    """
    from concurrent.futures import ThreadPoolExecutor
    todo = [str(t) for t in targets if not bodies.is_body(t) and _fresh_spk(t, epochs) is None]
    if len(todo) < 2 or not horizons_up():
        return 0

    def one(t):
        if not HORIZONS["up"]:                                # failed meanwhile: the rest from the cache at once
            return 0
        try:
            _save_spk(_spk_file(t, epochs), _horizons_spk(t, epochs))
            return 1
        except Exception as e:
            print(f"orbits: {t}: no answer from JPL Horizons ({type(e).__name__}: {str(e)[:80]})", flush=True)
            return 0
    print(f"orbits: asking JPL Horizons for {len(todo)} orbit file(s), {workers} at a time "
          f"(a request waits up to 60 s if Horizons does not answer) ...", flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=min(workers, len(todo))) as ex:
        n = sum(ex.map(one, todo))
    print(f"orbits: {n} of {len(todo)} downloaded from JPL Horizons in {time.time() - t0:.1f} s ({workers} at a time)")
    return n


def spk_solution(path, head_bytes=65536):
    """The orbit solution a JPL Horizons SPK file was made from, as its comment area names it ('Target body : 11351
    Leucus (1997 TS25) {source: Horizons_SPK:JPL#28}'). JPL's web page shows only the current solution, so this tells
    which one a prediction used.

    path: str, the .bsp file
    head_bytes: int, how much of the file's start to read (the comments follow the file record)
    Returns: str, e.g. 'JPL#28'; '' when the file does not name one (other sources, unreadable file)
    """
    import re
    try:
        with open(path, "rb") as f:
            head = f.read(head_bytes)
    except OSError:
        return ""
    m = re.search(rb"Target body[^\x00]*?\{source:\s*(?:Horizons_SPK:)?([^}\x00]+?)\s*\}", head)
    return m[1].decode("ascii", "replace").strip() if m else ""


def fetch_target_orbit(target_id, epochs, cache_dir=None):
    """The target's orbit loaded into SPICE: the cached file if fresh and covering, else downloaded from JPL
    Horizons, else (no network) an older covering file or the offline copy (run warning); its number
    aliased as a SPICE name, NIMA's ephemeris loaded over it when chosen.

    target_id: str or int, asteroid number or designation
    epochs: dict(start, stop str 'YYYY-MM-DD'): the span of the orbit file
    cache_dir: str or None, the cache folder (None: config cache_path)
    Returns: int, the NAIF id of the SPK's object; raises requests.RequestException or RuntimeError
    """
    cache_dir = cache_dir or S.config.cache_path
    target_id = str(target_id)
    fn = _fresh_spk(target_id, epochs, cache_dir) or _spk_file(target_id, epochs, cache_dir)
    from pysyzygos import offline
    blob = None
    if _spk_stale(fn):                                         # none recent enough that covers the window
        err = requests.ConnectionError("JPL Horizons does not answer in this run")
        if horizons_up():
            print(f"orbit of {target_id}: asking JPL Horizons ...", flush=True)
            try:
                blob = _horizons_spk(target_id, epochs)
            except requests.RequestException as e:
                err = e
        if blob is None:                                       # no network: this file even if old, else a copy
            old = str(fn) if fn.is_file() else offline.spk_fallback(target_id, str(epochs['start'])[:10],
                                                                   str(epochs['stop'])[:10], (cache_dir,))
            if old is None:
                raise err
            print(f"WARNING: JPL Horizons not reachable ({str(err)[:60]}): orbit of {target_id} from "
                  f"{os.path.basename(old)} (downloaded {time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(old)))})")
            fn = Path(old)
            OLD_ORBITS[target_id] = time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(old)))
    if blob is not None:                                       # downloaded now
        _save_spk(fn, blob)
    if target_id not in _loaded:
        spice.furnsh(str(fn))
        _loaded[target_id] = int(spice.spkobj(str(fn))[0])
        ORBIT_SOLUTION[target_id] = spk_solution(str(fn))
        from pysyzygos import kernels as K_
        K_.body_alias(spice, target_id, _loaded[target_id])     # the number as a SPICE name (not boddef: ~161 max)
        nima_orbit(target_id, _loaded[target_id])
    return _loaded[target_id]                           # NAIF id, safe to use directly in spkpos


def nima_mode():
    """off | auto | always: env PYSYZYGOS_NIMA (GUI System tab), else config orbit_nima.

    Returns: str, 'off', 'auto' or 'always'
    """
    m = (os.environ.get("PYSYZYGOS_NIMA") or getattr(S.config, "orbit_nima", "off") or "off").strip().lower()
    return m if m in ("off", "auto", "always") else "off"


def nima_orbit(target_id, naif):
    """Load the NIMA ephemeris (nima.py) of this target over JPL's when the mode and the data choose it (auto: the
    newer last observation). Same body id as JPL's file, loaded after it: SPICE then takes NIMA. Never fatal: any
    problem keeps JPL (printed, and a run note). Returns True when NIMA is used.

    target_id: str, the target
    naif: int, NAIF id of JPL's orbit file's object
    Returns: bool
    """
    mode = nima_mode()
    compare = bool(getattr(S.config, "orbit_compare", True))    # the other orbit beside it (other_orbit)
    if (mode == "off" and not compare) or bodies.is_body(target_id) or components.is_component(target_id):
        return False
    from pysyzygos import nima
    use = False
    try:
        if "index" not in NIMA_STATE:
            NIMA_STATE["index"] = nima.index(S.config.cache_path)
        entry = NIMA_STATE["index"].get(str(target_id))
        if not entry:
            return False
        use, why = nima.choose(mode, entry["last_obs"], nima.jpl_last_obs(sbdb_phys(target_id)))
        if not use and mode != "off":
            print(f"orbit of {target_id}: JPL Horizons ({why})", flush=True)
        if not use and not compare:
            return False
        det = nima.details(entry, S.config.cache_path)
        path = nima.kernel(str(target_id), entry, det, S.config.cache_path)
        if int(spice.spkobj(path)[0]) != int(naif):
            raise ValueError(f"its body id {int(spice.spkobj(path)[0])} is not JPL's {naif}")
        version = det.get("version") or f"NIMAv{entry['version']}"
        if not use:                                             # JPL drives it; NIMA's orbit only for the comparison
            ORBIT_ALT[str(target_id)] = dict(kind="nima", label=version, path=path, det=det)
            return False
        spice.furnsh(path)
        NIMA_USED[str(target_id)] = dict(version=version, reason=why, det=det)
        ORBIT_ALT[str(target_id)] = dict(kind="jpl", label=ORBIT_SOLUTION.get(str(target_id)) or "JPL", path=path, det=None)
        print(f"orbit of {target_id}: {version} (Lucky Star) instead of JPL: {why}", flush=True)
        return True
    except Exception as e:
        if use:
            print(f"orbit of {target_id}: NIMA not used ({type(e).__name__}: {str(e)[:100]}); JPL Horizons", flush=True)
            run_note("nima_failed", target_id)
        else:
            print(f"orbit of {target_id}: no NIMA orbit to compare with ({type(e).__name__}: {str(e)[:100]})", flush=True)
            run_note("nima_compare_failed", target_id)
        return False


@contextlib.contextmanager
def other_orbit(target_id):
    """The other orbit of the comparison (ORBIT_ALT) active inside the with block, the prediction's again after it:
    NIMA's file loaded over JPL's, or the loaded NIMA file unloaded (JPL's then answers). SPICE: the last loaded file
    wins for the same body.

    target_id: str, the target
    Returns: context manager yielding the other orbit's label ('NIMAv7', 'JPL#28'); raises KeyError without one
    """
    a = ORBIT_ALT[str(target_id)]
    if a["kind"] == "nima":
        spice.furnsh(a["path"])
        try:
            yield a["label"]
        finally:
            spice.unload(a["path"])
    else:
        spice.unload(a["path"])
        try:
            yield a["label"]
        finally:
            spice.furnsh(a["path"])


# Math: the other orbit's shadow in the fundamental plane (plane z toward the star; the shadow moves with the
# target's projected motion, so a shift along it changes only the time)
def orbit_difference(d_km, v_kms, star_dir):
    """How far the other orbit's shadow lies from the prediction's: across the track (km in the fundamental plane) and
    in time.

    d_km: (3,) float, km, J2000, the target's position on the other orbit minus on the prediction's, at the event
    v_kms: (3,) float, km/s, J2000, the target's velocity relative to the observer's center
    star_dir: (3,) float, J2000 unit vector toward the star
    Returns: dict(across_km float signed (+ = to the left of the motion, seen toward the star), along_km float,
        dt_s float (the other orbit's event time minus the prediction's), speed_kms float); None without motion
    """
    import numpy as np
    z = np.asarray(star_dir, float) / np.linalg.norm(star_dir)
    d = np.asarray(d_km, float) - np.dot(d_km, z) * z
    v = np.asarray(v_kms, float) - np.dot(v_kms, z) * z
    sp = float(np.linalg.norm(v))
    if sp <= 0:
        return None
    u = v / sp
    n = np.cross(z, u)
    along = float(np.dot(d, u))
    return dict(across_km=float(np.dot(d, n)), along_km=along, dt_s=-along / sp, speed_kms=sp)


def alt_line_wanted(across_km, r_km, frac=None, min_km=None):
    """Draw the other orbit's center line? Only when it lies apart from the prediction's by more than frac of the
    shadow width (at least min_km) across the track: closer, the two lines would look the same.

    across_km: float, km, the separation across the track (fundamental plane)
    r_km: float, km, the shadow radius
    frac: float or None, share of the shadow width (2 r; None: constants.ORBIT_ALT_FRAC)
    min_km: float or None, km, the least separation drawn (None: constants.ORBIT_ALT_MIN_KM)
    Returns: bool
    """
    from pysyzygos.constants import ORBIT_ALT_FRAC, ORBIT_ALT_MIN_KM
    frac = ORBIT_ALT_FRAC if frac is None else frac
    min_km = ORBIT_ALT_MIN_KM if min_km is None else min_km
    return abs(float(across_km)) > max(frac * 2.0 * float(r_km or 0.0), min_km)


def search_bodies(t, et0, et1, system_size):
    """A binary asteroid with JPL ephemerides of its bodies (components.py): [(target id, size)] to search instead of
    the system point ('617+P', '617+S1'; kernels loaded), [] for any other asteroid or when they cannot be had (a
    run warning; the system is searched then).

    t: str, the system's asteroid number
    et0, et1: float, ET (TDB seconds past J2000), the span the bodies' files must cover
    system_size: dict of targetinfo.get_asteroid_size for the system
    Returns: list of (target id str, size dict)
    """
    if not getattr(S.config, "binary_bodies", True) or not str(t).isdigit() or binaries.short(t) in ("", "+moon?"):
        return []
    try:
        found = components.available(t, S.config.cache_path)
        out = []
        tids = [components.ensure_kernel(spice, t, b, et0, et1, S.config.cache_path) for b in found]
        primary = next((b["naif"] for b in found if b["kind"] == "primary"), None)
        if str(t) in NIMA_USED and primary:                # NIMA for the system: every body moved with it
            from pysyzygos import nima
            pad = (bodies.PAD_DAYS - 1.0) * 86400.0        # inside the bodies' files (they end on whole days)
            nima.shift_components(spice, [b["naif"] for b in found], primary, _loaded[str(t)], et0 - pad, et1 + pad,
                                  S.config.cache_path, NIMA_USED[str(t)]["version"])
        for tid in tids:
            size = components.body_size(tid, system_size)
            if size:
                out.append((tid, size))
    except Exception as ex:
        WARNINGS[f"bodies:{t}"] = (f"{t}: its bodies' ephemerides not available ({' '.join(str(ex).split())[:120]}): "
                                   f"the system searched")
        return []
    BODIES[str(t)] = out
    return out


def get_asteroid_ra_dec(target_id, utc_time, observer="EARTH", ref_frame="J2000", abcorr="LT+S"):
    """Calculates the high-precision RA and Dec of an asteroid using SPICE.

    Parameters:
    target_id (str): SPICE ID of the asteroid (e.g., '2000433' for Eros)
    utc_time (str): Target timestamp (e.g., '2026-11-05 04:15:30')
    observer (str): Observer location frame ('EARTH' or a topocentric ID)
    ref_frame (str): Inertial reference frame (typically 'J2000' or 'ICRF')
    abcorr (str): Aberration correction. Use 'LT+S' for occultations.

    Returns: dict(ra, dec deg, range km, et ET); exits on a SPICE error (windows mode only)
    """
    # 1. Load the essential SPICE kernels into the pool
    # Make sure these files are downloaded to your local working directory
    #try:
    #    spice.furnsh("naif0012.tls")  # Leapseconds kernel
    #    spice.furnsh("de440.bsp")  # Planetary ephemeris kernel
        # spice.furnsh("your_asteroid.bsp") # Uncomment and add your asteroid SPK here
    #except Exception as e:
    #    print(f"Kernel loading error: {e}")
    #    print(
    #        "Please ensure 'naif0012.tls' and 'de440.bsp' exist in this path."
    #    )
    #    return

    try:
        # 2. Convert human-readable UTC to Ephemeris Time (seconds past J2000)
        et = spice.str2et(utc_time)

        # 3. Compute the relative state vector (position and velocity)
        # Returns a 6-element list [x, y, z, vx, vy, vz] and light time
        state, lt = spice.spkezr(target_id, et, ref_frame, abcorr, observer)

        # Extract the rectangular position component vector [x, y, z]
        position = state[0:3]

        # 4. Convert rectangular coordinates to Spherical (Range, RA, Dec)
        # Output angles are explicitly returned in radians
        range_km, ra_rad, dec_rad = spice.recrad(position)

        # Convert the radian dimensions cleanly to degrees
        ra_deg = ra_rad * spice.dpr()
        dec_dec = dec_rad * spice.dpr()

        # Print clean results matrix
        print(f"Target SPICE ID   : {target_id}")
        print(f"Observation Time  : {utc_time} UTC")
        print(f"Ephemeris Time(ET): {et:.6f}")
        print("-" * 45)
        print(f"Right Ascension   : {ra_deg:12.6f}°")
        print(f"Declination       : {dec_dec:12.6f}°")
        print(f"Distance (Range)  : {range_km:12.3f} km")
        print(f"One-way Light Time: {lt:12.6f} seconds")

        return {"ra": ra_deg, "dec": dec_dec, "range": range_km, "et": et}

    except spice.utils.support_types.SpiceyError as e:
        print(f"\nSPICE Processing Error: {e}")
        print(
            f"Note: If it says target '{target_id}' was not found, you need to load"
        )
        print("the specific asteroid's .bsp kernel file via spice.furnsh().")
        sys.exit('Exiting as of error.')
