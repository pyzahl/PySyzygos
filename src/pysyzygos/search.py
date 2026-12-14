from pysyzygos.constants import MAS_PER_PI   # (constants.py)
from pysyzygos.version import __version__
from pysyzygos import urls as U
import sys, base64, functools, math, os, re, threading, time
T_START = time.time()                    # run statistics: start-up time is measured from here
from datetime import datetime
import numpy as np
import requests
import json
import subprocess
import pandas as pd
from pathlib import Path

from scipy.optimize import minimize_scalar
import spiceypy as spice
from spiceypy.utils.exceptions import NotFoundError
from astropy import units as u
from astropy.time import Time
from astropy.coordinates import EarthLocation
from astropy.coordinates import SkyCoord
import astropy.units as u

# to Silence Warnings:
import warnings, erfa
warnings.filterwarnings("ignore", category=erfa.ErfaWarning)

from pysyzygos import config
from pysyzygos import mars as _mars
from pysyzygos import observer as _obs            # the observer: a site on a body's surface, or in space (observer.py)
SITE_BODY = str((getattr(config, "site", None) or {}).get("body", "earth") if isinstance(getattr(config, "site", None),
                                                                                       dict) else "earth").lower()
SURFACE = _obs.surface(spice, "earth")            # the site's body: its centre, body-fixed frame and ellipsoid
CENTER = SURFACE.center                           # SPICE name of the site's body ('EARTH'); others: after the kernels
SPACE = None                                      # an observer in space (observer.Space), set after the kernels
OBSERVER_EPHEM = {}                               # in space: the worst event position beyond the measured trajectory
_SITES = {}


def _site(obs_geo):
    """The observer.Site of an obs_geo dict (lat, lon in radians, alt in km; optional 'body'), cached: the same
    numbers as the search used before (np trig, explicit north)."""
    key = (float(obs_geo["lat"]), float(obs_geo["lon"]), float(obs_geo["alt"]), obs_geo.get("body") or SITE_BODY)
    if key[3] == "space":                        # in space: the one observer of the run
        return SPACE
    s = _SITES.get(key)
    if s is None:
        if len(_SITES) > 10000:
            _SITES.clear()
        s = _SITES[key] = _obs.Site.from_geo(spice, obs_geo, body=key[3], north="explicit", trig="numpy")
    return s
from pysyzygos.paths import shadow_path, path_sigma3_km, path_error, write_shadow_kml, site_probability, height_shift_km, \
    ground_scale
from pysyzygos import corridor
from pysyzygos import doubles          # close and double stars at an event
from pysyzygos import brightstars      # the stars Gaia lacks (Hipparcos/USNO add-on): names, sizes
from pysyzygos import exohosts         # Gaia DR4 exoplanet candidate hosts: a note at the event star
from pysyzygos import nssorbits        # Gaia DR4 binary stars: the photocenter orbit, the acceleration's sigma
from pysyzygos import horizon          # the site's own horizon (OccultWatcher [User Horizon])
from pysyzygos import db               # results database
from pysyzygos import bodies           # planets and moons as targets (P:Jupiter, M:Io, ...)
from pysyzygos import binaries         # known asteroid satellites
from pysyzygos import components       # a binary's bodies with their own JPL ephemerides ('617+P', '617+S1')
from pysyzygos import astrometry
from pysyzygos import reach            # the reach from the path's n-sigma limit
from pysyzygos import sbdb as sbdb_cache
from pysyzygos import screen          # OWC observability formula, extinction



def local_only():
    """Search with local data only (no look-ups at all): env PYSYZYGOS_LOCAL_ONLY (1/0), else config local_only (GUI
    Search tab checkbox: a run override). Orbits, sizes and path uncertainties then come from the caches and the
    offline copies, the star checks from the local catalog and local WDS/VSX copies."""
    v = (os.environ.get("PYSYZYGOS_LOCAL_ONLY") or "").strip().lower()
    if v:
        return v in ("1", "on", "true", "yes")
    return bool(getattr(config, "local_only", False))


LOCAL_ONLY = local_only()
if LOCAL_ONLY:
    from pysyzygos import net as _net
    _net.block("search with local data only")
    from astropy.utils import iers as _iers                 # the cached Earth orientation table, whatever its age
    _iers.conf.auto_download = False                        # (UT1 for the star's place of date; mas level)
    _iers.conf.auto_max_age = None
    print("* Local data only: no network in this run (orbits, sizes and path uncertainties from the caches and the "
          "offline copies; star checks from the local catalog)", flush=True)

########################## PROLOGUE KERNEL INIT SECTION


if config.force_cleanup:
    print ('Cleanup old files:')
    for filename in ["naif0012.tls", "de440.bsp", "pck00010.tpc", "earth_latest_high_prec.bpc"]:
        if os.path.exists(filename):
            print ('removing: ', filename)
            os.remove(filename)

# Wipe out old file/memory states completely
spice.clpool()



from pysyzygos.kernels import check_file_age, download_kernels, pck_comment_dates


# ==========================================
# KERNEL DOWNLOADING UTILITY
# ==========================================



EARTH_PCK = {}                                     # coverage of the Earth orientation file (run summary)
if download_kernels(-1 if LOCAL_ONLY else config.earth_pck_max_age, refresh=not LOCAL_ONLY):   # local only: as they are
    try:
        print (f'* PySyzygos {__version__}: loading compute kernels *')
        # Load all required kernels
        from pysyzygos.kernels import lsk_file
        spice.furnsh(lsk_file("."))        # Leapseconds (the newest local naifNNNN.tls)
        spice.furnsh("pck00010.tpc")       # Planetary constants
        spice.furnsh("de440.bsp")          # Major planets base
        from pysyzygos import kernels as K
        _w0 = spice.str2et(str(config.ct))
        _w1 = _w0 + config.days * 86400.0
        _latest = K.pck_span(spice, K.EARTH_PCK)                    # 2000-01-01 .. ~3 months ahead
        _hist = K.historic_earth_pck(".")
        if _w0 < _latest[0] and not _hist:                          # a historic window: Earth orientation before 2000
            print(f"* Search window starts {spice.et2utc(_w0, 'ISOC', 0)[:10]}, before {K.EARTH_PCK} "
                  f"({spice.et2utc(_latest[0], 'ISOC', 0)[:10]}): getting the historic Earth orientation file")
            _hist = K.download_historic_earth_pck(".")
        elif _w1 > _latest[1] and not _hist:                        # past the prediction: the long-term file
            print(f"* Search window ends {spice.et2utc(_w1, 'ISOC', 0)[:10]}, after {K.EARTH_PCK} "
                  f"({spice.et2utc(_latest[1], 'ISOC', 0)[:10]}): getting the long-term Earth orientation file")
            _hist = K.download_historic_earth_pck(".")
        _spans = []
        if _hist:                                                   # loaded first: EARTH_PCK wins where both cover
            spice.furnsh(_hist)
            _spans.append((os.path.basename(_hist), *K.pck_span(spice, _hist)))
        spice.furnsh(K.EARTH_PCK)
        _spans.append((K.EARTH_PCK, *_latest))
        EARTH_PCK = pck_comment_dates(K.EARTH_PCK)
        EARTH_PCK["stop"] = spice.et2utc(_latest[1], 'ISOC', 0)
        if _hist:
            EARTH_PCK["historic"] = dict(file=os.path.basename(_hist), start=spice.et2utc(_spans[0][1], 'ISOC', 0))
        _win_start, _win_end = spice.et2utc(_w0, 'ISOC', 0), spice.et2utc(_w1, 'ISOC', 0)
        print ('---------------------------------------------')
        print (f"* Earth PCK of {EARTH_PCK['created'] or '?'}: measured to {EARTH_PCK['last_datum'] or '?'}, "
               f"predicted to {EARTH_PCK['stop'][:10]}"
               + (f"; before {spice.et2utc(_latest[0], 'ISOC', 0)[:10]}: {os.path.basename(_hist)} (from "
                  f"{EARTH_PCK['historic']['start'][:10]})" if _hist else ""))
        _ok, _why = K.window_coverage(_spans, _w0, min(_w1, _latest[1]))
        if not _ok:                                                 # start (or a gap): no Earth orientation there
            sys.exit(f"Search window {_win_start[:10]} .. {_win_end[:10]}: no Earth orientation for all of it ({_why} "
                     f"the files: " + ", ".join(f"{n_} {spice.et2utc(a_, 'ISOC', 0)[:10]}..{spice.et2utc(b_, 'ISOC', 0)[:10]}"
                                                 for n_, a_, b_ in _spans)
                     + "). For dates before 2000: pysyzygos setup --historic-earth (downloads "
                       f"{K.EARTH_HISTORIC_GLOB}, ~31 MB)")
        _ok, _why = K.long_term_check(spice, ".", _w1)              # future: the long-term prediction, capped
        if not _ok:
            sys.exit(f"Search window: no Earth orientation for all of it: {_why}. Shorten the window (days) or "
                     f"refresh the Earth orientation (System tab, or pysyzygos setup --refresh-earth)")
        if _why:                                                    # -> run_warnings (Warnings line of the report)
            EARTH_PCK["long_term"] = _why
            print(f"  WARNING: {_why}")
        print ('---------------------------------------------')
    
        print ('* Testing Compute Kernels *')
        
        et = spice.str2et("2026-09-28 UTC")
        print(f"🚀 Success! CSPICE Active. Target ET: {et}")
        print ('---------------------------------------------')
        print ('---------- COMPUTE SYSTEM READY -------------')
        print ('---------------------------------------------')
            
    except Exception as e:
        print ('---------------------------------------------')
        print(f"CSPICE Error: {e}")
        print ('---------------------------------------------')
        sys.exit('Exiting as of error.')

########################## PROLOGUE KERNEL INIT SECTION END

# ---- the observer (observer.py): a site on the Earth (default), on another body (site key body, e.g. "mars": its
# satellite kernel), or in space (body "space": a spacecraft or an own orbit, its ephemeris built for the window)
if SITE_BODY != "earth":
    _w0 = spice.str2et(str(config.ct).replace("T", " ") + " UTC")
    _w1 = _w0 + config.days * 86400.0
    if SITE_BODY == "mars" and not _mars.load(spice, _w0 - 86400.0, _w1 + 86400.0, "."):
        sys.exit("Mars site: no Mars kernel (mar099s.bsp / mar099.bsp) covering the window")
    if SITE_BODY == "space":
        try:
            SPACE = _obs.from_site(spice, config.site, _w0, _w1, config.cache_path,
                                   name=getattr(config, "site_name", ""), fetch=not LOCAL_ONLY)
        except Exception as _ex:
            sys.exit(f"Observer in space: no ephemeris for {config.site_name} ({_ex})")
        SURFACE = SPACE.surface
    else:
        SURFACE = _obs.surface(spice, SITE_BODY)
    CENTER = SURFACE.center
    print(f"* observer: {SPACE.name if SPACE else config.site_name + ' on ' + SITE_BODY.capitalize()} "
          f"(SPICE {CENTER})")




### NOW OCCULT CALC AND STAR+ASTEROID EPH MANAGEMENT

# Math: OB.1, OB.2 (slide OB): the site (WGS84, georec) turned to J2000 by R(t) = pxform.
def observer_j2000(et, obs_geo):
    s = _site(obs_geo)
    return spice.pxform(s.frame, 'J2000', et) @ s.itrf

def moon_info(et, star_dir, obs_geo):
    moon_geo, _ = spice.spkpos('MOON', et, 'J2000', 'LT+S', CENTER)
    moon_topo = moon_geo - observer_j2000(et, obs_geo)
    sep = np.degrees(spice.vsep(moon_topo, star_dir))

    moon_from_sun, _ = spice.spkpos('MOON', et, 'J2000', 'LT+S', 'SUN')
    alpha = spice.vsep(moon_from_sun, moon_geo)              # phase angle at the Moon
    illum = 100.0 * (1 + np.cos(alpha)) / 2

    sun_geo, _ = spice.spkpos('SUN', et, 'J2000', 'LT+S', CENTER)
    R = spice.pxform('J2000', 'ECLIPJ2000', et)
    mv, sv = R @ moon_geo, R @ sun_geo
    age = np.degrees(np.arctan2(mv[1], mv[0]) - np.arctan2(sv[1], sv[0])) % 360.0

    return dict(moon_sep_deg=sep, moon_alt_deg=alt_deg(et, moon_topo, obs_geo),
                moon_illum_pct=illum, moon_age_deg=age)

def gaia_cone(ra_deg, dec_deg, radius_arcmin, mag_limit):
    """Archive cone query, used only by the old "windows" search mode (the corridor mode reads the local Gaia copy).
    Not cached. Async: the sync launch_job silently truncates at 2000 rows."""
    query = f"""
    SELECT 
        source_id, ra, dec, parallax, pmra, pmdec, phot_g_mean_mag, ruwe, radial_velocity
    FROM gaiadr3.gaia_source
    WHERE 1=CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra_deg}, {dec_deg}, {radius_arcmin / 60.0}))
    AND phot_g_mean_mag <= {mag_limit}
    AND pmra IS NOT NULL AND pmdec IS NOT NULL -- Required for propagation
    AND ruwe < 1.4
    """
    ok, why = doubles.archive_status()
    if not ok:
        print(f"An error occurred: {why}")
        return None
    try:
        from astroquery.gaia import Gaia        # here only: importing it contacts the Gaia archive (7 s, 2026-10-16)
        return Gaia.launch_job_async(query).get_results().to_pandas()
    except Exception as e:
        print(f"An error occurred: {e}")
        return None

# fetch_and_propagate_stars(): df = gaia_cone(...).copy(); then your existing SkyCoord /
# apply_space_motion block, unchanged. Never cache that part.

def fetch_and_propagate_stars(
    ra_deg, dec_deg, event_time_str, radius_arcmin=10.0, mag_limit=16.0
):
    """Fetches Gaia DR3 stars and propagates their RA/Dec to a specific event time.

    Parameters:
    ra_deg (float): Center RA in decimal degrees (ICRS)
    dec_deg (float): Center Dec in decimal degrees (ICRS)
    event_time_str (str): Target date/time in ISO format (e.g., '2026-11-05
    12:00:00')
    radius_arcmin (float): Cone search radius in arcminutes
    mag_limit (float): Faintest G-band magnitude to include
    """
    # Parse target time and define reference epochs
    target_time = Time(event_time_str, scale="utc")
    gaia_epoch = Time("2016-01-01T12:00:00", scale="tcb")  # Gaia DR3 J2016.0 reference
    # gaia_cone(...)      -> raw Gaia table (epoch 2016.0)
    # propagate(df, time) -> adds ra_YYYYMMDD / dec_YYYYMMDD, never cached
    
    print(
        f"Querying Gaia DR3 & propagating positions to: {target_time.iso} UTC..."
    )

    df = gaia_cone(ra_deg, dec_deg, radius_arcmin, mag_limit)
    if df is None:
        return None
        
    # Handle missing or negative parallaxes safely by clipping them to 0 (very distant stars)
    #safe_parallax = np.where(
    #    df["parallax"].isna() | (df["parallax"] < 0), 0, df["parallax"]
    #)
    safe_parallax = np.clip(df["parallax"].fillna(0.0).to_numpy(), 0.01, None)   # mas, i.e. 100 kpc max
    
    # Initialize SkyCoord array at the native Gaia J2016.0 epoch
    stars_j2016 = SkyCoord(
        ra=df["ra"].values * u.deg,
        dec=df["dec"].values * u.deg,
        distance=CoordinateDistance(safe_parallax),
        pm_ra_cosdec=corridor.gaia_pm(df, getattr(config, "gaia_pm_bias", True))[0] * u.mas / u.yr,
        pm_dec=corridor.gaia_pm(df, getattr(config, "gaia_pm_bias", True))[1] * u.mas / u.yr,
        radial_velocity=(np.nan_to_num(df["radial_velocity"].to_numpy(float)) if getattr(config, "star_rv", True)
                         and "radial_velocity" in df else np.zeros(len(df))) * u.km / u.s,
        obstime=gaia_epoch,
        frame="icrs",
    )
    
    # Apply 3D space motion propagation to the target event epoch
    # This handles proper motion and positional changes accurately
    stars_target_epoch = stars_j2016.apply_space_motion(
        new_obstime=target_time
    )
    
    # Append the new highly precise computed coordinates back into the table
    df[f"ra_{target_time.datetime.strftime('%Y%m%d')}"] = (
        stars_target_epoch.ra.deg
    )
    df[f"dec_{target_time.datetime.strftime('%Y%m%d')}"] = (
        stars_target_epoch.dec.deg
    )

    print(f"Successfully processed {len(df)} stars.")
    return df



def CoordinateDistance(parallax_mas):
    """Helper to convert parallax safely to distance."""
    # Where parallax is 0, place the star effectively at infinity (100,000 parsecs)

    # Create a mask for where the parallax is safe
    condition = parallax_mas > 0

    # Compute safely: out fills the fallback value, where restricts execution
    distance_pc = np.divide(1000.0, parallax_mas, out=np.full_like(parallax_mas, 100000.0), where=condition)
    return distance_pc * u.pc


    
    


def get_asteroid_name(spk_id):
    """Full name ("218001 (2001 XQ72)") from the SBDB size cache (fetched and cached if missing); the number if SBDB
    cannot be reached. Accepts the asteroid number or its SPK id (20000000 + number), an unnumbered one's provisional
    designation ('2026 ED138'); a major body: its name."""
    if bodies.is_body(spk_id):
        return bodies.name(spk_id)
    if components.is_component(spk_id):                   # a binary's body: JPL's name of it
        b = next((x for x in components.available(components.system(spk_id), config.cache_path)
                  if x["kind"] == components.kind_of(spk_id)), None)
        return (b or {}).get("name") or f"({components.system(spk_id)}) {components.kind_of(spk_id)}"
    if not str(spk_id).strip().isdigit():
        n = str(spk_id).strip()
        return ((sbdb_phys(n) or {}).get("_fullname") or "").strip() or f"({n})"
    n = int(spk_id)
    n = n - 20000000 if n >= 20000000 else n
    phys = sbdb_phys(n)
    return ((phys or {}).get("_fullname") or "").strip() or f"({n})"



_loaded = {}    # asteroid number -> NAIF id

def load_orbit(target_id, epochs):
    """fetch_target_orbit for the run loop: True when the orbit is loaded; False, with a one-line reason, when JPL
    Horizons has no such object (e.g. a mistyped number) or cannot be reached, so the run goes on with the others."""
    try:
        fetch_target_orbit(target_id, epochs)
        return True
    except (RuntimeError, requests.RequestException, ValueError) as ex:
        print(f"{target_id}: no orbit from JPL Horizons ({str(ex).strip()[:200]}), skipping")
        SKIPPED.append(str(target_id))
        return False


SKIPPED = []                                             # targets without an orbit (run summary)


def _spk_file(target_id, epochs, cache_dir=config.cache_path):
    return Path(cache_dir) / f"PySyzygos_asteroid_{target_id}_{epochs['start']}_{epochs['stop']}.bsp"


def _spk_stale(fn):
    """Missing, or older than orbit_max_age_days: to be downloaded."""
    max_age = float(getattr(config, "orbit_max_age_days", 7)) * 86400.0
    return not fn.is_file() or time.time() - fn.stat().st_mtime > max_age


def _fresh_spk(target_id, epochs, cache_dir=config.cache_path):
    """A cached orbit file of this asteroid, at most orbit_max_age_days old, whose span covers this window: the
    window's own file, else the newest one downloaded for another window that includes it (e.g. a longer search
    before). Path or None (then it is downloaded)."""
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


HORIZONS = {}            # "up": whether JPL Horizons takes connections in this run (horizons_up; False after a failure)
WARNINGS = {}            # problems of this run for the report header: key -> text (run_summary "warnings")
OLD_ORBITS = {}          # target -> date of an older cached orbit file used because Horizons failed
NOTED = {}               # kind -> [targets]: per-target fallbacks and skips (run_note, NOTE_TEXT)
NOTE_TEXT = {"size_stale": "with size data from an older cache (JPL SBDB did not answer)",
             "size_offline": "with size data from the offline copy (JPL SBDB did not answer)",
             "skip_size": "skipped without size data",
             "skip_body": "skipped without an ephemeris",
             "nima_failed": "on JPL's orbit: the NIMA ephemeris could not be loaded"}


def run_note(kind, item):
    """Record an automatic fallback or skip of this run (NOTE_TEXT kinds), so it reaches the run summary and the
    report header (orange), not only the log, where it is easily overlooked."""
    NOTED.setdefault(kind, [])
    if str(item) not in NOTED[kind]:
        NOTED[kind].append(str(item))
# Answer texts of a broken Horizons server (not of one object): seen 2026-10-26 for every request, while the
# connection worked: "wldini(): missing required file LTKERNL ERROR in VLRDC: Var not declared: IP_ADDR"
HORIZONS_FAULTS = ("missing required file", "Var not declared", "wldini()", "ERROR in ")


def horizons_up(connect_s=10):
    """Whether JPL Horizons accepts connections: probed once per run (connect_s at most), False from the first failed
    connection on. When it does not, the run takes cached orbit files and the default path uncertainty at once instead
    of waiting for every request (an outage cost ~1 min per target before). Network only: safe in threads."""
    if "up" not in HORIZONS and LOCAL_ONLY:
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
    for its space ("'DES=2026 ED138;'"; unquoted Horizons answers 'missing COMMAND content')."""
    t = str(target_id).strip()
    return t + ";" if t.isdigit() else f"'DES={t};'"


def _horizons_spk(target_id, epochs, timeout=60):
    """The asteroid's SPK from JPL Horizons as bytes (network only, no SPICE: safe in threads). Raises
    requests.RequestException (network) or RuntimeError (no such object, no SPK). A connection that fails, or an
    answer that is a server fault (HORIZONS_FAULTS, raised as requests.ConnectionError), marks Horizons as down for
    the rest of the run (horizons_up), so fetch_target_orbit takes cached files."""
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
    from pysyzygos import offline
    tmp = Path(str(fn) + f".{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_bytes(blob)
    os.replace(tmp, fn)                                        # atomic: never a half-written orbit file
    offline.keep_spk(fn)                                       # a copy for offline use, if switched on


def prefetch_orbits(targets, epochs, workers=2):
    """Download the missing or stale orbit files of these asteroids in parallel (network only, threads; SPICE loads
    them later in the main thread). Failures are left to fetch_target_orbit (fallbacks, messages). Returns the count."""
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


def fetch_target_orbit(target_id, epochs, cache_dir=config.cache_path):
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
        from pysyzygos import kernels as K_
        K_.body_alias(spice, target_id, _loaded[target_id])     # the number as a SPICE name (not boddef: ~161 max)
        nima_orbit(target_id, _loaded[target_id])
    return _loaded[target_id]                           # NAIF id, safe to use directly in spkpos


NIMA_USED = {}           # target -> dict(version, reason, det): the targets on a NIMA ephemeris (Lucky Star) this run
NIMA_STATE = {}          # "index": the NIMA list (once per run), "mode"
REACH = {}               # target -> dict(n, used, ast_sigma1_km, dist_km): the reach from the n-sigma limit (reach.py)
SIGMA_FUT = {}           # target -> Future (or cached dict) of its Horizons path uncertainty at the window's middle
SIGMA_CACHE = "PySyzygos_path_sigma.json"   # in cache_path: per target and day, kept orbit_max_age_days


def _sigma_cache(any_age=False):
    path = os.path.join(config.cache_path, SIGMA_CACHE)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    if any_age:
        return data
    keep = time.time() - 86400.0 * float(getattr(config, "orbit_max_age_days", 7))
    return {k: v for k, v in data.items() if v.get("t", 0) > keep}


from pysyzygos.constants import SIGMA_NEAR_DAYS   # (constants.py)
_SIGMA_TABLE = []          # sigmatable.load(), once


def cached_path_error(target_id, utc):
    """The path uncertainty without JPL Horizons (outage, local data only): the cached Horizons answer of the same
    target nearest in date (within SIGMA_NEAR_DAYS, any age; sigma3_km scaled to the distance at utc, the ellipse in
    mas as it was), else the sigma table's 1 sigma (sigmatable.py: non-main-belt targets; no ellipse), else None
    (the default). The dict carries 'from' (cache <date> | table) for the run warning."""
    sysid = components.system(target_id)
    day = str(utc)[:10]
    best = None
    for k, v in _sigma_cache(any_age=True).items():
        t, _, d = k.partition("|")
        if t != sysid or not d:
            continue
        try:
            gap = abs((datetime.fromisoformat(d) - datetime.fromisoformat(day)).days)
        except ValueError:
            continue
        if gap <= SIGMA_NEAR_DAYS and (best is None or gap < best[0]):
            best = (gap, d, v)
    if best:
        out = {k: v for k, v in best[2].items() if k != "t"}
        try:                                                  # km at the target: its distance then vs now
            d_now = np.linalg.norm(spice.spkpos(str(target_id), spice.str2et(str(utc)), 'J2000', 'CN', CENTER)[0])
            d_then = np.linalg.norm(spice.spkpos(str(target_id), spice.str2et(f"{best[1]}T00:00:00"), 'J2000', 'CN',
                                                 CENTER)[0])
            out["sigma3_km"] = float(out["sigma3_km"]) * float(d_now / d_then)
        except Exception:                                     # outside the orbit file: as cached
            pass
        out["from"] = f"cache {best[1]}"
        return out
    if not _SIGMA_TABLE:
        from pysyzygos import sigmatable
        try:
            _SIGMA_TABLE.append(sigmatable.load())
        except Exception:                                     # noqa: BLE001 - no table: the default
            _SIGMA_TABLE.append({})
    s1 = _SIGMA_TABLE[0].get(int(sysid)) if str(sysid).isdigit() else None
    if s1:
        return dict(sigma3_km=3.0 * float(s1), smaa_mas=None, smia_mas=None, pa_deg=None, **{"from": "table"})
    return None


def save_hit_sigmas(pairs):
    """Keep the per-hit Horizons answers [(target, utc, perr)] in the cache too (key target|day of the event), so a
    later run without network finds them."""
    got = [(components.system(t), str(u)[:10], p) for t, u, p in pairs if p and "from" not in p]
    if not got:
        return
    path, now = os.path.join(config.cache_path, SIGMA_CACHE), time.time()
    cache = _sigma_cache(any_age=True)
    for t, d, p in got:
        cache[f"{t}|{d}"] = dict(p, t=now)
    try:
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cache, fh)
        os.replace(tmp, path)
    except OSError as ex:
        print(f"path uncertainty cache not written ({ex})")


def prefetch_sigmas(targets, et_mid, workers=2):
    """The reach from the n-sigma limit needs every target's path uncertainty before its corridor is planned: the
    Horizons queries (network only) start here in threads, after the orbit downloads, while pass 1 works through
    the targets; cached per target and day (SIGMA_CACHE). Returns the executor (None when not needed)."""
    if EARTH or reach_n() == 0:
        return None
    from concurrent.futures import ThreadPoolExecutor
    from pysyzygos import paths as _paths                  # unwrapped: the step timer is not thread-safe
    utc = spice.et2utc(et_mid, "ISOC", 0)
    cache = _sigma_cache()
    ex = ThreadPoolExecutor(max_workers=workers)
    n_ask = 0
    for t in targets:
        t = str(t).strip()
        if bodies.is_body(t):
            continue
        key = f"{components.system(t)}|{utc[:10]}"
        if key in cache:
            SIGMA_FUT[t] = cache[key]
        elif not horizons_up():                               # outage or local data only: the caches
            SIGMA_FUT[t] = cached_path_error(t, utc)
        else:
            SIGMA_FUT[t] = ex.submit(_paths.path_error, components.system(t), utc)
            n_ask += 1
    if n_ask:
        print(f"path uncertainties (reach from the {reach_n()}-sigma limit): asking JPL Horizons for {n_ask} "
              f"target(s), {workers} at a time, while pass 1 runs ...", flush=True)
    return ex


def save_sigmas(et_mid):
    """Write the path uncertainties of this run into the cache (atomic)."""
    utc = spice.et2utc(et_mid, "ISOC", 0)
    cache, now = _sigma_cache(), time.time()
    for t, f in SIGMA_FUT.items():
        if hasattr(f, "done") and f.done() and not f.exception() and f.result():
            cache[f"{components.system(t)}|{utc[:10]}"] = dict(f.result(), t=now)
    path = os.path.join(config.cache_path, SIGMA_CACHE)
    try:
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cache, fh)
        os.replace(tmp, path)
    except OSError as ex:
        print(f"path uncertainty cache not written ({ex})")


def reach_n():
    """n of the reach from the n-sigma limit: config reach_sigma (the site's key reach_sigma, else the template's)."""
    return reach.n_sigma(getattr(config, "reach_sigma", 0))


def motion_on_sky(target_id, et, dt=600.0):
    """(east, north) motion of the target on the sky over +-dt (radians; geocentric, astrometric): the direction of
    its path in the fundamental plane."""
    def radec(t):
        _, ra, de = spice.recrad(spice.spkpos(str(target_id), t, 'J2000', 'CN', CENTER)[0])
        return ra, de
    (a0, d0), (a1, d1) = radec(et - dt), radec(et + dt)
    return ((a1 - a0 + math.pi) % (2 * math.pi) - math.pi) * math.cos(0.5 * (d0 + d1)), d1 - d0


def across_sigma_km(target_id, et, perr, star_mas, d_km):
    """The path's 1 sigma ACROSS its track (km at the target): the target's error ellipse (perr: smaa/smia/pa in mas,
    Horizons or NIMA) plus the star's circle (star_mas), perpendicular to the target's motion on the sky. Horizons'
    RSS is the whole ellipse (sqrt(a^2 + b^2)), mostly along the track, which only shifts the time. None without an
    ellipse (then the RSS is used)."""
    if not perr or perr.get("smaa_mas") is None or perr.get("smia_mas") is None:
        return None
    from pysyzygos import ellipses
    c = ellipses.add(ellipses.cov(float(perr["smaa_mas"]), float(perr["smia_mas"]), float(perr.get("pa_deg") or 0.0)),
                     ellipses.cov(float(star_mas or 0.0), float(star_mas or 0.0), 0.0))
    x = ellipses.across_track(c, *motion_on_sky(target_id, et))
    return None if x is None else x * d_km * math.pi / MAS_PER_PI


def target_sigma1_km(target_id, et):
    """The target's 1-sigma path uncertainty (km at the target) at et, for the reach: NIMA's table on a NIMA orbit,
    the rough per-body value for planets and moons, else JPL Horizons (one query), else the default."""
    from pysyzygos import nima
    utc = spice.et2utc(et, "ISOC", 0)
    if bodies.is_body(target_id):
        return float(bodies.sigma3_km(target_id)) / 3.0
    d_km = float(np.linalg.norm(spice.spkpos(str(target_id), et, 'J2000', 'CN', CENTER)[0]))
    nu = NIMA_USED.get(components.system(target_id))
    if nu:
        pe = nima.path_error(nu["det"], utc, d_km)
        if pe:
            return across_sigma_km(target_id, et, pe, 0.0, d_km) or pe["sigma3_km"] / 3.0
    f = SIGMA_FUT.get(str(target_id))                         # queried in the background (prefetch_sigmas)
    if f is None:
        pe = path_error(components.system(target_id), utc) if horizons_up() else cached_path_error(target_id, utc)
    elif hasattr(f, "result"):
        try:
            pe = f.result()
        except Exception:
            pe = None
    else:
        pe = f
    try:                                                      # across the track (the part that moves the path)
        acr = across_sigma_km(target_id, et, pe, 0.0, d_km)
    except Exception:
        acr = None
    return acr or ((pe or {}).get("sigma3_km") or config.default_sigma3_km) / 3.0


def reach_widening(target_id, size, et0, et1):
    """Pass 1, per target: how much wider than r + reach the corridor must be for the reach from the n-sigma limit
    (reach.py; every target when n > 0). Fills REACH[target]; 0 when the rule does not apply.
    The corridor allows for the asteroid's sigma (at the window's middle, + 20 %) and a star of up to STAR_CAP_MAS;
    each candidate then gets its own star's uncertainty (handle_star). Once per target and run (windows mode asks
    per window)."""
    if str(target_id) in REACH:
        return REACH[str(target_id)].get("widening_km", 0.0)
    n = reach_n()
    REACH[str(target_id)] = dict(n=n, used=False, ast_sigma1_km=0.0, dist_km=0.0, widening_km=0.0)
    if EARTH or not reach.applies(n):
        return 0.0
    et = 0.5 * (et0 + et1)
    try:
        s1 = 1.2 * target_sigma1_km(target_id, et)
        d_km = float(np.linalg.norm(spice.spkpos(str(target_id), et, 'J2000', 'CN', CENTER)[0]))
    except Exception as ex:                                  # never stops the search: the plain reach then
        print(f"{target_id}: reach from the {n}-sigma limit not used ({str(ex)[:120]})")
        return 0.0
    star_km = reach.STAR_CAP_MAS * d_km * np.pi / MAS_PER_PI
    try:                                                     # TNOs, Centaurs: sigma not capped (reach.FAR_AU)
        from pysyzygos import picks                          # (light module; asteroid groups)
        code = asteroid_class(target_id)[0]
        group = picks.group_of(code) if code else None
    except Exception:
        group = None
    far = reach.is_far(group=group, delta_km=d_km)
    w = reach.widening_km(n, float(np.hypot(s1, star_km)), reach.cap_for(far, group))
    REACH[str(target_id)] = dict(n=n, used=True, ast_sigma1_km=s1, dist_km=d_km, widening_km=w, far=far, group=group)
    print(f"{target_id}: reach {config.max_shadow_dist:g} km from the {n}-sigma limit (asteroid 1 sigma ~{s1 / 1.2:.0f} km): "
          f"corridor {w:.0f} km wider")
    return w


def reach_for(target_id, row, et):
    """The reach for one candidate (km beyond the shadow's edge): the plain reach, + n x the path's 1 sigma
    (asteroid and this star) for targets the n-sigma rule applies to."""
    rw = REACH.get(str(target_id))
    if not rw or not rw["used"]:
        return float(config.max_shadow_dist)
    s_mas = gaia_local.star_sigma_mas(int(getattr(row, "star_kind", 0) or 0), getattr(row, "ruwe", None),
                                      getattr(row, "pos_err", None), getattr(row, "pm_err", None),
                                      2000.0 + et / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
    s_mas = with_nss_sigma(s_mas, row, et)
    s_km = (s_mas or 0.0) * rw["dist_km"] * np.pi / MAS_PER_PI
    return float(config.max_shadow_dist) + reach.widening_km(rw["n"], float(np.hypot(rw["ast_sigma1_km"], s_km)),
                                                             reach.cap_for(rw.get("far"), rw.get("group")))


def nima_mode():
    """off | auto | always: env PYSYZYGOS_NIMA (GUI System tab), else config orbit_nima."""
    m = (os.environ.get("PYSYZYGOS_NIMA") or getattr(config, "orbit_nima", "off") or "off").strip().lower()
    return m if m in ("off", "auto", "always") else "off"


def nima_orbit(target_id, naif):
    """Load the NIMA ephemeris (nima.py) of this target over JPL's when the mode and the data choose it (auto: the
    newer last observation). Same body id as JPL's file, loaded after it: SPICE then takes NIMA. Never fatal: any
    problem keeps JPL (printed, and a run note). Returns True when NIMA is used."""
    mode = nima_mode()
    if mode == "off" or bodies.is_body(target_id):
        return False
    from pysyzygos import nima
    try:
        if "index" not in NIMA_STATE:
            NIMA_STATE["index"] = nima.index(config.cache_path)
        entry = NIMA_STATE["index"].get(str(target_id))
        if not entry:
            return False
        use, why = nima.choose(mode, entry["last_obs"], nima.jpl_last_obs(sbdb_phys(target_id)))
        if not use:
            print(f"orbit of {target_id}: JPL Horizons ({why})", flush=True)
            return False
        det = nima.details(entry, config.cache_path)
        path = nima.kernel(str(target_id), entry, det, config.cache_path)
        if int(spice.spkobj(path)[0]) != int(naif):
            raise ValueError(f"its body id {int(spice.spkobj(path)[0])} is not JPL's {naif}")
        spice.furnsh(path)
        NIMA_USED[str(target_id)] = dict(version=det.get("version") or f"NIMAv{entry['version']}", reason=why, det=det)
        print(f"orbit of {target_id}: {NIMA_USED[str(target_id)]['version']} (Lucky Star) instead of JPL: {why}",
              flush=True)
        return True
    except Exception as e:
        print(f"orbit of {target_id}: NIMA not used ({type(e).__name__}: {str(e)[:100]}); JPL Horizons", flush=True)
        run_note("nima_failed", target_id)
        return False

SIZE_OVERRIDES = {}   # curate best values here: {"19": (r_km, r_sigma_km, "source note")}; they take priority

# Size bounds: r_km is the nominal radius; r_min_km / r_max_km are about +/-3 sigma, or the albedo range for H-only
# objects, widened by the tri-axial extent if given. They reflect size uncertainty only, not ephemeris uncertainty.

def sbdb_phys(target_id, timeout=30):
    """Raw SBDB physical parameters {name: {value, sigma, ref, ...}} plus '_fullname', from the shared cache
    (sbdb.py; also filled by pick.py) or the SBDB API. Returns None if SBDB cannot be reached and
    nothing is cached (failures are not cached)."""
    n = str(target_id).strip()
    hit, fresh = sbdb_cache.get(n, config.cache_path, getattr(config, "sbdb_max_age_days", 30))
    if fresh and "_class" in hit["phys"]:                       # entries from before the orbit class: once more
        return hit["phys"]
    try:
        resp = requests.get(U.URL_JPL_SBDB_API, params={"sstr": n, "phys-par": 1}, timeout=timeout)
        resp.raise_for_status()
        entry = sbdb_cache.entry_from_api(resp.json())
    except (requests.RequestException, ValueError) as e:
        print(f"SBDB lookup failed for {n}: {e}")
        if hit:
            run_note("size_stale", n)
            return hit["phys"]                                    # stale data beats none
        from pysyzygos import offline                             # without network: the copies kept for offline use
        old = offline.phys_fallback(n)
        if old:
            print(f"  size data of {n} from the offline copy")
            run_note("size_offline", n)
            return old["phys"]
        return None
    sbdb_cache.put({n: entry}, config.cache_path)
    return entry["phys"]


# Sizes, best source first (2026-12-11, user: "use the best we can from all sources"): your SIZE_OVERRIDES; the
# occultation archive (Occult's add-on when installed, else the PDS extract): the shape-model diameter scaled by
# occultations, then the best profile of quality 3+ (equivalent diameter of its ellipse); SBDB's diameter (NEOWISE,
# AKARI, IRAS, ...); Occult's diameter compilation (add-on); H with SBDB's albedo, Gaia DR4's taxonomy albedo
# (gaiasso.py), else 0.14. Gaia DR4's elongation (b/a) widens the size range for every source.
from pysyzygos.constants import OCC_MIN_QUALITY   # (constants.py)


def _occultation_size(n):
    """(D, sigma, r_min, r_max, source) from the occultation archive, or None."""
    try:
        from pysyzygos import occultations
        a = occultations.lookup(n)
    except Exception:                                             # noqa: BLE001 - reference data only
        return None
    if not a:
        return None
    sd = a.get("shape_dia") or {}
    if sd.get("d"):
        D, u = float(sd["d"]), float(sd.get("u") or 0.05 * float(sd["d"]))
        models = ", ".join(sd.get("models") or [])
        return D, u, None, None, (f"occultations: shape-model diameter ({models}, {sd.get('events', 0)} events)"
                                  if models else f"occultations: shape-model diameter ({sd.get('events', 0)} events)")
    b = a.get("best") or {}
    if b.get("major") and b.get("minor") and int(b.get("q") or 0) >= OCC_MIN_QUALITY:
        M, m = float(b["major"]), float(b["minor"])
        D = (M * m) ** 0.5
        u = max(0.5 * ((b.get("major_u") or 0) + (b.get("minor_u") or 0)), 0.05 * D)
        return D, u, m / 2, M / 2, f"occultation profile {b.get('date', '')}: {M:.1f} x {m:.1f} km (quality {b['q']})"
    return None


def _shape_range(out, n):
    """Widen r_min/r_max by Gaia DR4's elongation b/a (a prolate body of the nominal radius' volume)."""
    try:
        from pysyzygos import gaiasso
        sh = gaiasso.shape(n)
    except Exception:                                             # noqa: BLE001
        sh = None
    if sh and out["r_km"]:
        a, b, _ = gaiasso.semi_axes(out["r_km"], sh)
        out["r_min_km"], out["r_max_km"] = min(out["r_min_km"], b), max(out["r_max_km"], a)
        out["source"] += f"; range with Gaia DR4 elongation b/a {sh:.2f}"
    return out


@functools.lru_cache(maxsize=None)
# Math: SZ.1-SZ.3 (slide SZ): the size: curated, else the occultation archive's, SBDB's diameter, Occult's compilation,
# else from H and the albedo (SBDB's, Gaia DR4's taxonomy cluster, or 0.14); the range widened by Gaia's shape.
def get_asteroid_size(target_id, timeout=30):
    """Return dict(r_km, r_min_km, r_max_km, source, H, G), or None if nothing usable."""
    n = str(target_id).strip()
    pp = sbdb_phys(n, timeout)                 # also for overrides: H and G for the asteroid magnitude

    def num(name, key="value"):
        try:
            return float(pp[name][key])
        except (KeyError, TypeError, ValueError):
            return None

    H, G = (num("H"), num("G")) if pp else (None, None)
    if n in SIZE_OVERRIDES:
        r, sg, src = SIZE_OVERRIDES[n]
        return dict(r_km=r, r_min_km=max(r - 3*sg, 0.0), r_max_km=r + 3*sg, source=src, H=H, G=G)
    occ = _occultation_size(n) if n.isdigit() else None
    if occ:
        D, sg, rmin, rmax, src = occ
        out = dict(r_km=D/2, r_min_km=max((D - 3*sg)/2, 0.0), r_max_km=(D + 3*sg)/2, source=src, H=H, G=G)
        if rmin:
            out["r_min_km"], out["r_max_km"] = min(out["r_min_km"], rmin), max(out["r_max_km"], rmax)
        return _shape_range(out, n)
    if pp is None:
        return None

    D = num("diameter")
    if D:
        sg = num("diameter", "sigma") or num("diameter_sigma") or 0.15 * D   # assume 15% if absent
        out = dict(r_km=D/2, r_min_km=max((D - 3*sg)/2, 0.0), r_max_km=(D + 3*sg)/2,
                   source=f"SBDB diameter (ref {pp['diameter'].get('ref', '?')})", H=H, G=G)
        ext = [float(x) for x in re.findall(r"[\d.]+", str(pp.get("extent", {}).get("value", "")))]
        if len(ext) >= 2:                      # tri-axial full dimensions -> semi-axes
            out["r_min_km"] = min(out["r_min_km"], min(ext)/2)
            out["r_max_km"] = max(out["r_max_km"], max(ext)/2)
        return _shape_range(out, n)
    if n.isdigit():
        try:
            from pysyzygos import occultdata
            od = occultdata.diameter(n)
        except Exception:                                         # noqa: BLE001 - optional add-on
            od = None
        if od and od.get("d") and not od.get("from_h"):
            D, sg = float(od["d"]), float(od.get("u") or 0.15 * float(od["d"]))
            out = dict(r_km=D/2, r_min_km=max((D - 3*sg)/2, 0.0), r_max_km=(D + 3*sg)/2,
                       source="Occult diameters (infrared surveys, weighted)", H=H, G=G)
            return _shape_range(out, n)

    if H is None:
        return None                            # no diameter and no H: no size estimate possible

    Dp = lambda p: 1329.0 / np.sqrt(p) * 10**(-H/5)
    p = num("albedo")
    if p:
        out = dict(r_km=Dp(p)/2, r_min_km=Dp(min(p*1.5, 1))/2, r_max_km=Dp(p/1.5)/2, source="H + SBDB albedo", H=H, G=G)
        return _shape_range(out, n)
    try:
        from pysyzygos import gaiasso
        ga = gaiasso.albedo(n) if n.isdigit() else None
    except Exception:                                             # noqa: BLE001
        ga = None
    if ga:
        p, lo, hi, txt = ga
        out = dict(r_km=Dp(p)/2, r_min_km=Dp(hi)/2, r_max_km=Dp(lo)/2, source=f"H + albedo {p:.2f} from {txt}",
                   H=H, G=G)
        return _shape_range(out, n)
    out = dict(r_km=Dp(0.14)/2, r_min_km=Dp(0.30)/2, r_max_km=Dp(0.05)/2, source="H only, albedo assumed", H=H, G=G)
    return _shape_range(out, n)



def get_asteroid_ra_dec(target_id, utc_time, observer="EARTH", ref_frame="J2000", abcorr="LT+S"):
    """Calculates the high-precision RA and Dec of an asteroid using SPICE.

    Parameters:
    target_id (str): SPICE ID of the asteroid (e.g., '2000433' for Eros)
    utc_time (str): Target timestamp (e.g., '2026-11-05 04:15:30')
    observer (str): Observer location frame ('EARTH' or a topocentric ID)
    ref_frame (str): Inertial reference frame (typically 'J2000' or 'ICRF')
    abcorr (str): Aberration correction. Use 'LT+S' for occultations.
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




from pysyzygos.constants import AU_KM   # (constants.py)

def apparent_mag_HG(et, target, H, G=0.15):
    ast_from_earth, _ = spice.spkpos(target, et, 'J2000', 'LT', CENTER)
    ast_from_sun, _   = spice.spkpos(target, et, 'J2000', 'LT', 'SUN')
    delta = np.linalg.norm(ast_from_earth) / AU_KM
    r     = np.linalg.norm(ast_from_sun) / AU_KM
    alpha = spice.vsep(ast_from_sun, ast_from_earth)      # phase angle at the asteroid, rad
    t = np.tan(alpha / 2)
    phi1, phi2 = np.exp(-3.33 * t**0.63), np.exp(-1.87 * t**1.22)
    return H + 5*np.log10(r * delta) - 2.5*np.log10((1 - G)*phi1 + G*phi2)


# Math: OB.1, OB.2, LT.1, LT.2, FP.1, FP.2 (slides OB, LT, FP): rho with the light time from the
# site (spkcpo 'CN'), the plane axes x, y, z = s, and the offsets xi, eta.
def besselian_offsets(et, star_vector, observer_geo, asteroid_target):
    """Offsets (km) of the shadow axis from the observer on the fundamental plane.
    x points east, y points celestial north; the value is asteroid axis minus observer."""
    # Plane basis: z toward the star, x east, y north
    z_axis = star_vector / np.linalg.norm(star_vector)
    x_axis = np.cross([0.0, 0.0, 1.0], z_axis)
    if np.linalg.norm(x_axis) < 1e-12:          # star at a celestial pole
        x_axis = np.array([1.0, 0.0, 0.0])
    x_axis /= np.linalg.norm(x_axis)
    y_axis = np.cross(z_axis, x_axis)
    M = np.vstack((x_axis, y_axis, z_axis))

    # Asteroid relative to the observer, with the light time from the observer (not from the Earth's centre: an
    # observer closer to the asteroid by z = R sin(star altitude) gets its light z/c sooner, up to 21 ms, while the
    # asteroid moves with its barycentric velocity; in the Earth's frame that is the aberration of the shadow's
    # direction, up to ~0.6 km at the surface; found against Occult, VERIFICATION.md section 3). 'CN', no stellar
    # aberration: aberration shifts the star and the asteroid alike. Observer fixed in ITRF93 (lon/lat in radians,
    # alt in km).
    s = _site(observer_geo)                               # (observer.Site: WGS84 on the Earth)
    state, _ = spice.spkcpo(str(asteroid_target), et, 'J2000', 'OBSERVER', 'CN', s.itrf, s.center, s.frame)

    d = M @ np.asarray(state[:3])
    return d[0], d[1]


# Math: FP.2 (slide FP): d = |(xi, eta)|.
def get_besselian_miss_distance(*args):
    return np.hypot(*besselian_offsets(*args))

def event_context(et, star_dir, target, r_km, m_star, m_ast):
    """Event data as OWC's event page shows it (favorites panel): the target's distance (au) and its motion on the sky
    ("/h, RA x cos Dec and Dec, geocentric), the star's elongation from the Sun, the combined magnitude before the
    event, and the times the shadow is on the Earth (shadow_from_utc / shadow_to_utc: the shadow's centre within one
    Earth radius + the body's radius of the Earth's centre, i.e. any part of the shadow touching the Earth)."""
    from scipy.optimize import brentq
    def geo(t):
        return np.asarray(spice.spkpos(target, t, 'J2000', 'CN', CENTER)[0])
    a = geo(et)
    dist = float(np.linalg.norm(a))
    rd = [spice.recrad(geo(t))[1:] for t in (et - 60.0, et + 60.0)]
    dra = (rd[1][0] - rd[0][0] + math.pi) % (2 * math.pi) - math.pi
    dec = (rd[0][1] + rd[1][1]) / 2
    sun = np.asarray(spice.spkpos('SUN', et, 'J2000', 'LT+S', CENTER)[0])
    out = dict(dist_au=dist / AU_KM,
               motion_ra_ash=math.degrees(dra * math.cos(dec)) * 3600 * 30.0,      # per 120 s -> per hour
               motion_dec_ash=math.degrees(rd[1][1] - rd[0][1]) * 3600 * 30.0,
               sun_elong_deg=math.degrees(math.acos(float(np.clip(star_dir @ sun / np.linalg.norm(sun), -1, 1)))),
               m_combined=(-2.5 * math.log10(10 ** (-0.4 * m_star) + 10 ** (-0.4 * m_ast))
                           if m_ast is not None and np.isfinite(m_ast) else m_star),
               shadow_from_utc="", shadow_to_utc="")
    lim = corridor.EARTH_R_KM + r_km
    axis = lambda t: float(np.linalg.norm(np.cross(geo(t), star_dir)))   # shadow axis to the Earth's centre, km
    t0 = et + minimize_scalar(lambda dt: axis(et + dt), bounds=(-7200.0, 7200.0), method="bounded",
                              options={"xatol": 0.5}).x                    # offset from et: sub-second tolerance
    if axis(t0) < lim:
        times = []
        for sign in (-1, 1):
            step, far = 600.0, t0
            for _ in range(144):                                  # 10 min steps, up to a day each side
                far += sign * step
                if axis(far) > lim:
                    break
            else:
                break
            a_, b_ = (far, t0) if sign < 0 else (t0, far)
            times.append(brentq(lambda t: axis(t) - lim, a_, b_, xtol=0.1))
        if len(times) == 2:
            out.update(shadow_from_utc=spice.et2utc(times[0], "ISOC", 0), shadow_to_utc=spice.et2utc(times[1], "ISOC", 0))
    return out


def contact_times(et_ca, miss_km, r_km, speed_kms, star_dir, obs_geo, target):
    """(et_D, et_R): disappearance and reappearance at the site, where the distance from the shadow axis equals r_km,
    on both sides of the closest approach et_ca; None if the site is outside the shadow. For major bodies, whose
    events last minutes to hours (asteroids: the closest approach is enough)."""
    from scipy.optimize import brentq
    if not (miss_km < r_km) or not speed_kms or speed_kms <= 0:
        return None
    f = lambda et: get_besselian_miss_distance(et, star_dir, obs_geo, target) - r_km
    half = math.sqrt(r_km ** 2 - miss_km ** 2) / speed_kms
    out = []
    for sign in (-1, 1):
        step = max(2.0 * half, 60.0)
        far = et_ca + sign * step
        for _ in range(8):                                        # widen until outside the shadow
            if f(far) > 0:
                break
            far += sign * step
        else:
            return None
        a, b = (far, et_ca) if sign < 0 else (et_ca, far)
        out.append(brentq(f, a, b, xtol=1e-3))
    return tuple(out)


# Math: OV.2, OV.3 (slide OV): speed from +-1 s, chord, duration, magnitude drop.
def event_metrics(et, star_dir, obs_geo, target, r_km, m_star, m_ast, dt=1.0):
    dx0, dy0 = besselian_offsets(et - dt, star_dir, obs_geo, target)
    dx1, dy1 = besselian_offsets(et + dt, star_dir, obs_geo, target)
    dx,  dy  = besselian_offsets(et,      star_dir, obs_geo, target)
    v     = np.hypot(dx1 - dx0, dy1 - dy0) / (2*dt)       # shadow speed vs observer, km/s
    b     = np.hypot(dx, dy)                               # impact parameter, km
    chord = 2*np.sqrt(max(r_km**2 - b**2, 0.0))
    drop  = 2.5*np.log10(1 + 10**(0.4*(m_ast - m_star)))
    return dict(speed_kms=v, chord_km=chord, duration_s=chord/v, mag_drop=drop)



# Math: OV.1 (slide OV): the local vertical u (geodetic normal) in J2000.
def _up_j2000(et, obs_geo):
    s = _site(obs_geo)
    return spice.pxform(s.frame, 'J2000', et) @ s.up_itrf

# Math: FP.3 (slide FP): k = ground / plane distance across the track, evaluated halfway between the site and the
# center line (k changes across the track with the star's altitude; at the site alone: 0.45 % off at 100 km).
def ground_distance(et, star_dir, obs_geo, target_id, d_km):
    """k: the site's distance from the center line on the ground is k x d_km (its plane distance at the closest
    approach et). paths.ground_scale at the ground point halfway to the center line (the horizontal direction that
    reduces the plane offset fastest). NaN if the star is too low there."""
    from pysyzygos import earth
    from pysyzygos.paths import plane_basis
    if _site(obs_geo).kind == "space":            # in space the plane distance is the distance
        return 1.0

    def k_at(geo):
        p0 = np.array(besselian_offsets(et - 1.0, star_dir, geo, target_id))
        p1 = np.array(besselian_offsets(et + 1.0, star_dir, geo, target_id))
        return ground_scale((p1 - p0) / 2.0, star_dir, _up_j2000(et, geo))
    k0 = k_at(obs_geo)
    if not np.isfinite(k0) or d_km < 1e-6:
        return k0
    x_ax, y_ax, _ = plane_basis(star_dir)
    dx, dy = besselian_offsets(et, star_dir, obs_geo, target_id)
    e = (dx * x_ax + dy * y_ax) / np.hypot(dx, dy)               # from the site toward the shadow's center
    up = _up_j2000(et, obs_geo)
    c = e - (e @ up) * up                                        # horizontal: toward the center line on the ground
    c /= np.linalg.norm(c)
    s = _site(obs_geo)
    R = spice.pxform('J2000', s.frame, et)
    site = np.array(s.itrf)
    lon, lat, _ = _obs.from_rec(spice, s.surface, site + R @ (c * d_km * k0 / 2.0))
    k1 = k_at(dict(lon=lon, lat=lat, alt=obs_geo['alt'], body=s.body))
    return k1 if np.isfinite(k1) else k0


def sun_alt_deg(et, obs_geo):
    if _site(obs_geo).kind == "space":            # no horizon, no sky brightness: as "Sun far below"
        return -90.0
    sun, _ = spice.spkpos('SUN', et, 'J2000', 'LT+S', _site(obs_geo).center)
    return np.degrees(np.arcsin(_up_j2000(et, obs_geo) @ (sun / np.linalg.norm(sun))))

def alt_deg(et, direction, obs_geo):
    if _site(obs_geo).kind == "space":            # no horizon: as "overhead"
        return 90.0
    return np.degrees(np.arcsin(_up_j2000(et, obs_geo) @ (direction / np.linalg.norm(direction))))

def az_deg(et, direction, obs_geo):
    """Azimuth (deg, from north through east) of a J2000 direction at the site: the local east and north turned to
    J2000 with the Earth's real rotation (UT1, polar motion), as alt_deg."""
    s = _site(obs_geo)
    if s.kind == "space":
        return 0.0
    R = spice.pxform(s.frame, 'J2000', et)
    east = R @ s.east_itrf
    north = R @ s.north_itrf
    d = direction / np.linalg.norm(direction)
    return float(np.degrees(np.arctan2(d @ east, d @ north)) % 360.0)


# Math: OV.1 (slide OV): star above h_min and Sun below h_sun,max at the site.
def observable(et, star_dir, obs_geo, min_star_alt=config.MIN_STAR_ALT, max_sun_alt=config.MAX_SUN_ALT):
    s = _site(obs_geo)
    if s.kind == "space":                         # in space: the Sun's elongation, no Earth/Moon/body in front
        ok, _elong, _blocked = s.visible(et, star_dir)
        return bool(ok), 90.0, -90.0
    star_alt = alt_deg(et, star_dir, obs_geo)
    sun_alt = sun_alt_deg(et, obs_geo)
    return bool(star_alt > min_star_alt and sun_alt < max_sun_alt), star_alt, sun_alt

def window_is_observable(et0, span, obs_geo, target_id, min_star_alt=config.MIN_STAR_ALT, max_sun_alt=config.MAX_SUN_ALT, alt_margin=config.ALT_MARGIN):
    if _site(obs_geo).kind == "space":
        return True
    for e in (et0 - span/2, et0, et0 + span/2):
        ast, _ = spice.spkpos(target_id, e, 'J2000', 'CN', _site(obs_geo).center)
        if (sun_alt_deg(e, obs_geo) < max_sun_alt and
                alt_deg(e, ast, obs_geo) > min_star_alt - alt_margin):
            return True
    return False




# ==========================================
# 3. EXECUTION AND TEST HARNESS
# ==========================================
# Math: IN.1, CA.1-CA.3 (slides IN, CA): s from (ra, dec); t* = t0 + argmin d over the bracket (bounded
# Brent on the offset, xatol 1 ms: d_min off only to second order, CA.3); hit if d_min < r_max + reach.
def star_test (loc = EarthLocation(lat=40.7128*u.deg, lon=-74.0060*u.deg, height=10*u.m),
               center_time_utc = "2026-10-01T04:30:00", time_span = 24*3600,
               star_ra=np.radians(68.98), star_dec=np.radians(16.50),
               asteroid_id = "200019",
               r_asteroid_km = 50.0,
               r_search_km = 0.0):
    # Define Target Star Coordinates (ICRS / J2000)
    # Example: Aldebaran or target star of choice
    #star_ra = np.radians(68.98)   # RA in radians
    #star_dec = np.radians(16.50)  # Dec in radians
    
    # Unit vector pointing to the star
    star_direction = np.array([
        np.cos(star_dec) * np.cos(star_ra),
        np.cos(star_dec) * np.sin(star_ra),
        np.sin(star_dec)
    ])

    # Define Target Asteroid (SPICE ID or Name string if loaded in kernel)
    # For this demonstration template, we fall back to '301' (Moon) if specific asteroid .bsp isn't found
    #asteroid_id = "200019"  # Example SPICE ID for Asteroid 19 Fortuna

    # Define Observer Location via Astropy
    #loc = EarthLocation(lat=40.7128*u.deg, lon=-74.0060*u.deg, height=10*u.m)
    obs_geo = loc if isinstance(loc, dict) else {         # (a dict: a site off the Earth, observer.py)
        'lon': loc.lon.to(u.rad).value,
        'lat': loc.lat.to(u.rad).value,
        'alt': loc.height.to(u.km).value
    }

    
    # Center-of-window Guess Time (UTC)
    # center_time_utc = "2026-10-01T04:30:00"

    #print (loc, obs_geo, center_time_utc)

    et_center = spice.str2et(center_time_utc)
    
    print(f"Targeting window around: {center_time_utc} UTC")
    print(f"Initial Ephemeris Time (ET): {et_center:.3f}\n")

    # Objective in seconds from et_center: the bounded solver's tolerance is sqrt(eps)*|x| + xatol/3, which for a raw
    # ET (~8.4e8 s) is ~12 s, i.e. tens of km of miss distance. With a small offset xatol really applies.
    def objective_func(dt):
        return get_besselian_miss_distance(et_center + dt, star_direction, obs_geo, asteroid_id)

    time_span2 = time_span/2
    print("Computing exact time of closest approach...")
    result = minimize_scalar(
        objective_func,
        bounds=(-time_span2, time_span2),
        method='bounded',
        options={'xatol': 1e-3, 'maxiter': 1000} # ~1 ms
    )

    if result.success:
        best_et = et_center + result.x
        min_distance = result.fun
        best_utc = spice.et2utc(best_et, "ISOC", 3)
        
        print("\n--- OCCULTATION SOLVER RESULTS ---")
        print(f"Time of Maximum Occultation: {best_utc} UTC")
        print(f"Minimum Shadow Axis Distance to Observer: {min_distance:.3f} km")
        
        # Real-world condition mapping:
        # Assuming an asteroid radius R_ast (e.g., 50 km)
        #r_asteroid_km = 50.0 
        if min_distance < r_asteroid_km:

            print(f"👉 SUCCESS: An occultation is PREDICTED at this site! Observer inside the shadow path.")
            print(f"*** Asterioid ", asteroid_id, " (", get_asteroid_name(asteroid_id), "), with star RA=",star_ra, " DE=", star_dec, " @ET=", best_et, ", UTC=", best_utc, " min dist=", min_distance, " km ", "***")
            if not observable(best_et, star_direction, obs_geo):
                print(f" ** BUT NOT OBSERVABLE, BELOW HORIZON OR LIMITS **")
                return { "best_utc": best_utc, "best_et": best_et, "min_distance": min_distance, "observable": "no" }
            return { "best_utc": best_utc, "best_et": best_et, "min_distance": min_distance,  "observable": "yes" }
            
        else:
            if min_distance < r_asteroid_km+r_search_km:
                if not observable(best_et, star_direction, obs_geo):
                    print(f" ** BUT NOT OBSERVABLE, BELOW HORIZON OR LIMITS **")
                    return { "best_utc": best_utc, "best_et": best_et, "min_distance": min_distance, "observable": "no, in search range" }
                return { "best_utc": best_utc, "best_et": best_et, "min_distance": min_distance,  "observable": "yes, in search range" }
            else:
                print(f"❌ MISS: Shadow path misses observer by {min_distance - r_asteroid_km:.3f} km.")
    else:
        print("Solver failed to converge on an event window.")

    return None



def screen_stars(ra_deg, dec_deg, target, et0, span, margin_km, step=60.0):
    ets = np.arange(et0 - span/2, et0 + span/2 + step, step)
    ast, _ = spice.spkpos(target, ets, 'J2000', 'CN', CENTER)      # astrometric, matches Gaia
    dist = np.linalg.norm(ast, axis=1)
    u_ast = ast / dist[:, None]
    ra, dec = np.radians(ra_deg), np.radians(dec_deg)
    s = np.column_stack((np.cos(dec)*np.cos(ra), np.cos(dec)*np.sin(ra), np.sin(dec)))
    chord = np.linalg.norm(s[:, None, :] - u_ast[None, :, :], axis=2)   # (stars, times)
    return np.where((chord * dist).min(axis=1) < margin_km)[0]          # ~plane distance, km




_seen = {}

def is_new_hit(target_id, star_id, et, tol=300.0):
    ets = _seen.setdefault((target_id, star_id), [])
    if any(abs(et - e) < tol for e in ets):
        return False
    ets.append(et)
    return True

def target_test(loc, event_time_utc, time_span, target_id, size, mag_lim=20.0, max_shadow_distance=0.0):
    obs_geo = {'lon': loc.lon.to(u.rad).value, 'lat': loc.lat.to(u.rad).value,
               'alt': loc.height.to(u.km).value}
    r_search = size['r_max_km']
    et0 = spice.str2et(event_time_utc)

    assert target_id in _loaded, f"fetch_target_orbit({target_id}) must run first"
    
    if not window_is_observable(et0, time_span, obs_geo, target_id):
        return          # skips Horizons position, Gaia query, screening, solver
    
    target = get_asteroid_ra_dec(target_id, utc_time=event_time_utc)     # cone centre only

    event_df = fetch_and_propagate_stars(target['ra'], target['dec'], event_time_utc, 10.0, mag_lim)
    if event_df is None or event_df.empty:
        return
    ra_col  = event_df.filter(regex=r'^ra_\d{8}$').columns[0]
    dec_col = event_df.filter(regex=r'^dec_\d{8}$').columns[0]

    idx = screen_stars(event_df[ra_col].to_numpy(), event_df[dec_col].to_numpy(),
                       target_id, et0, time_span,
                       margin_km=SURFACE.a + r_search + config.max_shadow_dist     # (6378 before 1.10.3)
                       + reach_widening(target_id, size, et0 - time_span / 2, et0 + time_span / 2))
    print (f"Pre-Screening: {idx}")
    for row in event_df.iloc[idx].itertuples(index=False):
        handle_star(loc, obs_geo, target_id, size, row, ra_col, dec_col, et0, time_span, r_search, -np.inf, np.inf)


RUN = dict(candidates=0, gated=0, solves=0, hits=0, maps_s=0.0, calc_s=0.0)      # run statistics (see run_summary)
PENDING = []             # asteroid hits waiting for their path uncertainty (handle_star -> finish_pending)
DEFER_HITS = True        # False: each hit finished at once (one Horizons query at a time, as before 1.3.3)
PATH_ERROR_WORKERS = 2   # parallel Horizons queries for the path uncertainties (3 at once: ~40 % answered 503)


def finish_pending():
    """Finish the collected asteroid hits: their path uncertainties from JPL Horizons, PATH_ERROR_WORKERS at a time
    (network only: threads), a failed one asked again once on its own, then each hit completed in the order found, in
    the main thread (SPICE). Returns the number of hits logged."""
    if not PENDING:
        return 0
    from concurrent.futures import ThreadPoolExecutor
    items = list(PENDING)
    PENDING.clear()
    t0 = time.time()
    if not horizons_up():                                    # outage or local data only: the caches, no waiting
        perrs = [cached_path_error(t, u_) for (t, u_, _) in items]
        _sigma_warning(perrs, "JPL Horizons not asked" if LOCAL_ONLY else "JPL Horizons does not answer")
        STEPS.add("hit: path uncertainty (JPL Horizons)", time.time() - t0, len(items), "hits", group=P2)
        return sum(bool(fin(perr)) for (_, _, fin), perr in zip(items, perrs))
    with ThreadPoolExecutor(max_workers=min(PATH_ERROR_WORKERS, len(items))) as ex:
        perrs = list(ex.map(lambda it: path_error(components.system(it[0]), it[1]), items))   # network only
    again = [k for k, p in enumerate(perrs) if p is None]
    for k in again:                                          # busy server or no covariance: once more, alone
        time.sleep(1.0)
        perrs[k] = path_error(components.system(items[k][0]), items[k][1])
    dt = time.time() - t0
    save_hit_sigmas([(t, u_, p) for (t, u_, _), p in zip(items, perrs)])
    missing = [k for k, p in enumerate(perrs) if p is None]
    for k in missing:                                        # no answer: the caches
        perrs[k] = cached_path_error(items[k][0], items[k][1])
    if missing:
        _sigma_warning([perrs[k] for k in missing], f"JPL Horizons gave none for {len(missing)} of {len(perrs)}")
    STEPS.add("hit: path uncertainty (JPL Horizons)", dt, len(items), "hits", group=P2)
    print(f"path uncertainties: {len(items)} from JPL Horizons in {dt:.1f} s ({PATH_ERROR_WORKERS} at a time"
          + (f"; {len(again)} asked again, {len(missing)} without" if again else "") + ")")
    return sum(bool(fin(perr)) for (_, _, fin), perr in zip(items, perrs))


def _sigma_warning(perrs, why):
    """Run warning: where the path uncertainties of hits without a fresh Horizons answer came from."""
    n_cache = sum(1 for p in perrs if p and str(p.get("from", "")).startswith("cache"))
    n_table = sum(1 for p in perrs if p and p.get("from") == "table")
    n_def = sum(1 for p in perrs if not p)
    parts = ([f"{n_cache} from cached Horizons values (nearest day within {SIGMA_NEAR_DAYS:g} d)"] if n_cache else []) \
        + ([f"{n_table} from the sigma table (no ellipse)"] if n_table else []) \
        + ([f"{n_def} default ({config.default_sigma3_km:g} km 3-sigma)"] if n_def else [])
    text = f"path uncertainty of {len(perrs)} hit(s) without JPL Horizons ({why}): " + ", ".join(parts)
    print(f"path uncertainties: {text}", flush=True)
    WARNINGS["path_error"] = text


def _phys_fresh(n, age):
    """A cached SBDB entry recent enough and with the orbit class (older entries lack it: fetched once more)."""
    hit, fresh = sbdb_cache.get(n, config.cache_path, age)
    return fresh and "_class" in hit["phys"]


def asteroid_class(target_id):
    """(code, name) of the asteroid's JPL orbit class (MBA, TJN, APO, TNO, ...; '' if unknown, a planet or moon)."""
    if bodies.is_body(target_id):
        return "", ""
    c = ((sbdb_phys(components.system(target_id)) or {}).get("_class")) or {}
    return c.get("value", ""), c.get("title", "")


def prefetch_sizes(targets, workers=4):
    """Fetch the SBDB data of the targets whose cached copy is missing or stale, several at a time (network only:
    threads); the cache file is then written once, here in the calling thread. sbdb_phys finds them afterwards."""
    from concurrent.futures import ThreadPoolExecutor
    age = getattr(config, "sbdb_max_age_days", 30)
    todo = [str(t).strip() for t in targets if not bodies.is_body(t) and not _phys_fresh(str(t).strip(), age)]
    if len(todo) < 2:
        return 0

    def one(n):
        for k in range(2):                                    # a busy server: once more after a pause
            try:
                resp = requests.get(U.URL_JPL_SBDB_API, params={"sstr": n, "phys-par": 1}, timeout=30)
                resp.raise_for_status()
                return n, sbdb_cache.entry_from_api(resp.json())
            except (requests.RequestException, ValueError) as e:
                err = e
                time.sleep(1.0)
        print(f"sizes: {n}: no answer from JPL SBDB ({type(err).__name__}: {str(err)[:80]})", flush=True)
        return n, None                                        # sbdb_phys tries again (messages, fallbacks)
    print(f"sizes: asking JPL SBDB for {len(todo)} asteroid(s), {workers} at a time ...", flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=min(workers, len(todo))) as ex:
        got = {n: e for n, e in ex.map(one, todo) if e}
    if got:
        sbdb_cache.put(got, config.cache_path)
    print(f"sizes: {len(got)} of {len(todo)} from JPL SBDB in {time.time() - t0:.1f} s ({workers} at a time)")
    return len(got)
from pysyzygos.steps import Steps
STEPS = Steps("search")                  # where the time goes, per step (table + GUI run summary; wrap_steps)
P1, P2 = "asteroid data (pass 1)", "stars, scan and solve (pass 2)"


def wrap_steps():
    """Time the corridor run's steps: the functions each step calls are replaced by timed versions (steps.py); the
    callers stay as they are. Parts of pass 1 and 2 are listed under them; per-hit work is marked 'hit:'."""
    global prefetch_orbits, prefetch_sizes, load_orbit, get_asteroid_size, window_is_observable, star_test, path_error
    global event_context, online_double_check, star_info_check
    W = STEPS.wrap
    for name in ("start-up (Python, kernels, catalog)", "setup (targets, catalog, site)", P1, P2,
                 "online double check (Gaia archive)", "double and variable stars (WDS, VSX)",
                 "results (database, CSV export)"):
        STEPS.add(name, 0.0)                                         # the table's order
    prefetch_orbits = W("orbits (JPL Horizons, downloads)", prefetch_orbits, group=P1)
    prefetch_sizes = W("sizes (JPL SBDB, downloads)", prefetch_sizes, group=P1)
    load_orbit = W("orbits (load)", load_orbit, "asteroids", group=P1)
    get_asteroid_size = W("sizes (JPL SBDB)", get_asteroid_size, "asteroids", group=P1)
    corridor.plan_corridor = W("corridor plans", corridor.plan_corridor, "asteroids", group=P1)
    corridor.corridor_candidates = W("stars and candidate scan", corridor.corridor_candidates, "asteroids", group=P2)
    window_is_observable = W("early gate (Sun, altitude)", window_is_observable, "candidates", group=P2)
    corridor.propagate_exact = W("star motion (astropy)", corridor.propagate_exact, "candidates", group=P2)
    astrometry.corrected_star_dir = W("star corrections (parallax, deflection)", astrometry.corrected_star_dir,
                                      "candidates", group=P2)
    star_test = W("exact solve (SciPy, SPICE)", star_test, "solves", group=P2)
    if not DEFER_HITS:
        path_error = W("hit: path uncertainty (JPL Horizons)", path_error, "hits", group=P2)
    event_context = W("hit: event data", event_context, "hits", group=P2)
    from pysyzygos import pmcheck
    pmcheck.estimates = W("hit: proper-motion check (VizieR)", pmcheck.estimates, "stars", group=P2)
    online_double_check = W("online double check (Gaia archive)", online_double_check, "runs")
    star_info_check = W("double and variable stars (WDS, VSX)", star_info_check, "runs")
RUN_RECORDS = []         # this run's hits (for the online double-star check after the search)
DB, RUN_ID = None, None  # results database (db.py) and this run's id, set by the driver
LOCAL = None             # the local Gaia catalog (set by the driver), for the event previews


def write_preview(record, target_id, stem):
    """Event preview SVG (preview.py): stars of the local catalog around the target star at the event date,
    camera frame, asteroid track +/- 1 h; a planet or moon as a disk with its system's bodies, zoomed to them.
    Written to <map_dir>/<stem>.svg next to the KML."""
    from pysyzygos import preview
    fov = preview.camera_fov_arcmin(config.camera_focal_mm, config.camera_sensor_mm)
    field = max(config.preview_field_factor * max(fov), 10.0)
    et = record["best_et"]
    disks, sub, name, zoom_field = None, None, None, None
    if bodies.is_body(target_id):                        # the planet or moon as a disk, with its system's bodies
        b, disks, name = bodies.parse(target_id), [], bodies.name(target_id)
        for t in [t for t in bodies.GROUPS.get(b["group"], [target_id]) if t in bodies.LOADED]:
            try:                                         # bodies of this run (their kernels are loaded)
                v = np.asarray(spice.spkpos(bodies.parse(t)["alias"], et, 'J2000', 'CN', CENTER)[0])
                r_km = float(np.asarray(spice.bodvcd(int(bodies.parse(t)["naif"]), "RADII", 3)[1]).max())
            except Exception:
                continue
            _, a_, d_ = spice.recrad(v)
            disks.append(dict(ra=np.degrees(a_), dec=np.degrees(d_), r_arcsec=np.degrees(r_km / np.linalg.norm(v)) * 3600,
                              label=bodies.name(t), main=(bodies.parse(t)["naif"] == b["naif"]),
                              moon=bodies.parse(t)["kind"] == "moon"))
        # zoom: the system's bodies near the target (within 15'), at least 8 disk diameters, 2' minimum
        u0 = np.array([math.cos(math.radians(record["star_dec"])) * math.cos(math.radians(record["star_ra"])),
                       math.cos(math.radians(record["star_dec"])) * math.sin(math.radians(record["star_ra"])),
                       math.sin(math.radians(record["star_dec"]))])
        seps, near_other = [], False
        for dk in disks:
            u = np.array([math.cos(math.radians(dk["dec"])) * math.cos(math.radians(dk["ra"])),
                          math.cos(math.radians(dk["dec"])) * math.sin(math.radians(dk["ra"])), math.sin(math.radians(dk["dec"]))])
            sep = math.degrees(math.acos(float(np.clip(u @ u0, -1, 1)))) * 60 + dk["r_arcsec"] / 60
            if sep <= 15.0:
                seps.append(sep)
                near_other |= not dk["main"]
        main_r = max([dk["r_arcsec"] for dk in disks if dk["main"]] or [1.0]) / 60
        # a point-like body alone (a small moon: disk < 1", no other body of its system within 15'): the camera-based
        # field and the magnifier as for asteroids (the 2' minimum zoom showed no star but the occulted one)
        if near_other or main_r * 60 >= 1.0:
            zoom_field = float(max(2.4 * max(seps or [0.0]), 16 * main_r, 2.0))
            field = zoom_field
        dur = record.get("duration_s") or 0.0
        sub = (f"{corridor.GAIA_RELEASE} {record['star']} \u00b7 G {record['mag']:.2f} \u00b7 "
               + (f"D {record['d_utc'][11:21]} \u00b7 R {record['r_utc'][11:21]} UT \u00b7 " + (f"{dur / 60:.1f} min" if dur >= 120 else f"{dur:.2f} s")
                  if record.get("d_utc") else f"passes {record['min_distance'] - record['r_km']:.0f} km outside the limb"))
    stars = LOCAL.cone(record["star_ra"], record["star_dec"], field / 60 * 0.75, config.preview_mag_limit)
    ra, de = corridor.propagate_linear(stars, 2000.0 + et / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
    def radec(t):
        _, a, d = spice.recrad(spice.spkpos(target_id, t, 'J2000', 'CN', CENTER)[0])
        return np.degrees(a), np.degrees(d)
    # track span: about a quarter of the field, between 30 min and 12 h each side
    (a0, d0), (a1, d1) = radec(et - 600.0), radec(et + 600.0)
    rate = np.hypot((a1 - a0) * np.cos(np.radians(d0)), d1 - d0) * 60 / 20.0            # arcmin per minute
    span = int(np.clip(field / 4 / max(rate, 1e-9), 30 if zoom_field is None else 2, 720))
    track = []                                       # points beyond the orbit file's span are left out
    for m in np.linspace(-span, span, 13):
        try:
            track.append((m, *radec(et + 60.0 * m)))
        except spice.utils.exceptions.SpiceyError:
            continue
    # the searched strip (corridor.plan_corridor): Earth radius + body radius + reach, at the event distance
    corr_km = corridor.EARTH_R_KM + float(record.get("r_max_km") or record.get("r_km") or 0.0) + float(config.max_shadow_dist)
    delta = float(np.linalg.norm(spice.spkpos(target_id, et, 'J2000', 'CN', CENTER)[0]))
    zoom = None
    if getattr(config, "preview_zoom", True) and zoom_field is None:   # magnifier on the target star (asteroids,
                                                                       # point-like moons)
        try:
            zs = LOCAL.cone(record["star_ra"], record["star_dec"], 40.0 / 3600.0)   # every star of the catalog
            zra, zde = corridor.propagate_linear(zs, 2000.0 + et / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
            zg = zs.phot_g_mean_mag.to_numpy().astype(float)
            sep = np.hypot(((zra - record["star_ra"] + 180.0) % 360.0 - 180.0) * np.cos(np.radians(record["star_dec"])), zde - record["star_dec"]) * 3600
            others = sep[~((sep < 0.05) & (np.abs(zg - record["mag"]) < 0.3))]     # not the target star itself
            fa = preview.zoom_field_arcsec(float(others.min()) if len(others) else None,
                                           getattr(config, "preview_zoom_arcsec", None))
            # the track across the box: about 1.2 box widths, ticks in whole seconds
            half = max(1, int(np.ceil(0.6 * fa / max(rate, 1e-6))))   # rate: arcmin/min = arcsec/s
            step_s = next((x for x in (1, 2, 5, 10, 30, 60, 120, 300, 600) if half / x <= 6), 600)
            half = int(np.ceil(half / step_s)) * step_s
            # seen from the site (the geocentric track is off by the parallax, arcseconds at this scale)
            lon_, lat_, ele_ = site_lle(record)
            zsite = _site(dict(lat=math.radians(lat_), lon=math.radians(lon_), alt=ele_ / 1000.0))
            def radec_site(t):
                v = spice.spkcpo(target_id, t, 'J2000', 'OBSERVER', 'CN', zsite.itrf, zsite.center, zsite.frame)[0][:3]
                _, a, d = spice.recrad(v)
                return np.degrees(a), np.degrees(d)
            ztrack = [(float(t_), *radec_site(et + t_)) for t_ in np.arange(-half, half + step_s, step_s)]
            zoom = dict(stars=dict(ra=zra, dec=zde, g=zg, bp_rp=_bp_rp(zs)), field_arcsec=fa, track=ztrack, delta_km=delta,
                        r_km=float(record.get("r_km") or 0.0), seeing_arcsec=getattr(config, "preview_seeing_arcsec", 2.0))
        except Exception as ex:                                         # the preview without it
            print(f" --- no zoom in the preview: {ex}")
    svg = preview.render_svg(dict(ra=ra, dec=de, g=stars.phot_g_mean_mag.to_numpy(), bp_rp=_bp_rp(stars)),
                             dict(ra=record["star_ra"], dec=record["star_dec"], g=record["mag"]), track, fov,
                             config.preview_field_factor,
                             title=f"{record['target_name']}  {record['best_utc'][:19].replace('T', ' ')} UT",
                             subtitle=sub or (f"{corridor.GAIA_RELEASE} {record['star']} \u00b7 G {record['mag']:.2f} \u00b7 drop "
                                      f"{record['mag_drop']:.2f} mag \u00b7 max {record['max_duration_s']:.2f} s \u00b7 "
                                      f"miss {record['min_distance']:.1f} km"), disks=disks, body_name=name,
                             field_arcmin=zoom_field, corridor_arcsec=np.degrees(corr_km / delta) * 3600, corridor_km=corr_km,
                             zoom=zoom, style=getattr(config, "preview_style", "photo"))
    os.makedirs(config.map_dir, exist_ok=True)
    with open(f"{config.map_dir}/{stem}.svg", "w", encoding="utf-8") as f:
        f.write(svg)


def _bp_rp(df):
    """BP-RP of the cone's stars (the catalog's extras part), NaN where unknown or without that part."""
    if "phot_bp_mean_mag" in df and "phot_rp_mean_mag" in df:
        return (df["phot_bp_mean_mag"].to_numpy(float) - df["phot_rp_mean_mag"].to_numpy(float))
    return np.full(len(df), np.nan)


def write_globe(record, target_id, stem, star_dir, paths, sigma3, size, corr):
    """Whole-Earth view of the event (globe.py) as <map_dir>/<stem>_globe.svg."""
    from pysyzygos import globe
    stars = None
    if LOCAL is not None:
        cat = LOCAL.cone(record["star_ra"], record["star_dec"], 1.42, min(float(record["mag"]) + 1.5, 13.0))
        ra, de = corridor.propagate_linear(cat, 2000.0 + record["best_et"] / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
        stars = (ra, de, cat.phot_g_mean_mag.to_numpy())
    of_date = None
    try:
        from astropy.coordinates import TETE
        c = SkyCoord(ra=record["star_ra"] * u.deg, dec=record["star_dec"] * u.deg, frame="icrs").transform_to(
            TETE(obstime=Time(record["best_utc"], scale="utc")))
        of_date = (float(c.ra.deg), float(c.dec.deg))
    except Exception:
        pass
    d = globe.globe_data(spice, record, target_id, star_dir, paths, sigma3,
                         site=(*site_lle(record)[:2], "event point" if EARTH else config.site.get("name", config.site_name)), stars=stars,
                         size=size, run_utc=datetime.fromtimestamp(T_START).strftime("%Y-%m-%dT%H:%M:%S"),
                         corrections=corr, of_date=of_date, style=getattr(config, "globe_style", "color"),
                         page=getattr(config, "globe_page", "A4"))
    with open(f"{config.map_dir}/{stem}_globe.svg", "w", encoding="utf-8") as f:
        f.write(globe.render_svg(d))


def save_path_debug(fname, paths, record, target_id, star_dir, sigma3):
    """Debug (config debug_save_paths): the event's geodetic shadow path as NumPy .npz, for later verification.
    Arrays: one per line of paths.shadow_path ('center', 'edge_plus', 'edge_minus', 'sigma1_plus', ...), each (n, 4)
    float64: ET (s, TDB), longitude (deg, east +), latitude (deg, geodetic on the WGS84 ellipsoid at height 0 m, as
    Occult's default output; Earth orientation ITRF93), centre-line duration (s,
    NaN where none); and the event: target_id, target_name, star (Gaia DR3 source_id), star_ra / star_dec (deg, the
    corrected direction the path uses), star_dir (J2000 unit vector), mag, best_utc, best_et, r_km, sigma3_km,
    min_distance_km, site (lon, lat, ele m), version; 'center_height' is the centre line at the site's height (ele);
    a binary's other bodies (components.py) as 'body_1', ... with their names in body_labels. Read: d = np.load(fname);
    d['center'][:, 1:3]; str(d['best_utc'])."""
    plain = {k: v for k, v in paths.items() if k not in ("pm_alts", "bodies", "center_height_name")}
    plain.update({f"pm_{i}": pts for i, (_, pts) in enumerate(paths.get("pm_alts") or [], 1)})   # other proper motions
    plain.update({f"body_{i}": pts for i, (_, pts) in enumerate(paths.get("bodies") or [], 1)})  # a binary's other bodies
    lines = {name: np.array([(et, lon, lat, np.nan if dur is None else dur) for et, lon, lat, dur in pts], float)
             .reshape(-1, 4) for name, pts in plain.items()}
    np.savez(fname, **lines, line_names=np.array(list(plain)),
             pm_labels=np.array([lab for lab, _ in paths.get("pm_alts") or []] or [""]),
             body_labels=np.array([lab for lab, _ in paths.get("bodies") or []] or [""]), columns=np.array(["et", "lon_deg", "lat_deg", "dur_s"]),
             target_id=np.array(str(target_id)), target_name=np.array(str(record.get("target_name", ""))),
             star=np.array(int(record["star"]), dtype=np.int64), star_ra=float(record["star_ra"]),
             star_dec=float(record["star_dec"]), star_dir=np.asarray(star_dir, float), mag=float(record["mag"]),
             best_utc=np.array(str(record["best_utc"])), best_et=float(record["best_et"]), r_km=float(record["r_km"]),
             sigma3_km=float(sigma3), min_distance_km=float(record["min_distance"]),
             site=np.array(site_lle(record), float), version=np.array(__version__),
             ellipsoid=np.array("WGS84 a=6378.137 km f=1/298.257223563"), height_m=0.0)


def owc_opt():
    """The chosen site's equipment for screen.owc_limit / extinction_loss (from pysyzygos_config, i.e. sites.py)."""
    return dict(aperture=config.pick_aperture_cm, frames=config.pick_frames, mag_adjust=config.pick_mag_adjust,
                extinction=config.pick_extinction)


EARTH = getattr(config, "search_scope", "site") == "earth" and SITE_BODY == "earth"   # anywhere on Earth (no site, no limits)


def site_lle(record):
    """(lon, lat, ele_m) the event is described for: the site, or (search anywhere on Earth) the event's own point
    on the center line at the closest approach to the Earth's center, at height 0."""
    if EARTH and record.get("ground_lon") is not None:
        return float(record["ground_lon"]), float(record["ground_lat"]), 0.0
    return config.LON, config.LAT, config.ELE


# Math: FP.1, FP.2 (slide FP): the plane through the geocentre (an observer at the Earth's centre); PL.2, PL.3 (slide
# PL): the pin with its ground point's own light time, as the path lines (paths.ground_point).
def earth_point(target_id, star_dir, et_guess, bracket_s, r_km):
    """Search anywhere on Earth: the shadow's closest approach to the Earth's centre (the axis in the fundamental
    plane through the geocentre, asteroid 'CN' from the geocentre) within et_guess +/- bracket_s/2, and whether any
    part of the shadow (radius r_km) touches the Earth: the WGS84 ellipsoid's outline on the plane is an ellipse
    with semi-axes A (x, east) and sqrt(A^2 sin^2 d + C^2 cos^2 d) (y, north; d = the star's declination).
    Returns None (misses the Earth) or dict(et, x, y, miss (km, plane), lon, lat (deg: the axis point on the ground
    at et, with that point's own light time (paths.ground_point, PL.3: on the center line, as the path lines; with
    the geocentric light time alone it was ~0.3 km beside it); for a shadow touching only with its edge, the ground
    point just inside the Earth's outline nearest the axis), central (the axis itself meets the Earth))."""
    from pysyzygos import earth
    from pysyzygos.paths import plane_basis, ground_point, bary_velocity
    x_ax, y_ax, z_ax = plane_basis(star_dir)
    def xy(dt):
        v = np.asarray(spice.spkpos(str(target_id), et_guess + dt, 'J2000', 'CN', CENTER)[0])
        return np.array([v @ x_ax, v @ y_ax])
    r = minimize_scalar(lambda dt: float(np.hypot(*xy(dt))), bounds=(-bracket_s / 2, bracket_s / 2), method='bounded',
                        options={'xatol': 1e-3, 'maxiter': 1000})
    dt = float(r.x)
    if min(dt + bracket_s / 2, bracket_s / 2 - dt) < 1.0:             # on the bracket's edge: not a real minimum
        return None
    p = xy(dt)
    a, c = SURFACE.a, SURFACE.c                                 # (the Earth: WGS84)
    sd = float(star_dir[2]) / float(np.linalg.norm(star_dir))
    b = math.sqrt(a * a * sd * sd + c * c * (1.0 - sd * sd))
    if (p[0] / (a + r_km)) ** 2 + (p[1] / (b + r_km)) ** 2 > 1.0:
        return None
    k = (p[0] / a) ** 2 + (p[1] / b) ** 2
    q = p * math.sqrt(0.998 / k) if k > 0.998 else p             # edge only: the nearest point just inside
    et = et_guess + dt
    R = spice.pxform('J2000', SURFACE.frame, et)
    ast0 = np.asarray(spice.spkpos(str(target_id), et, 'J2000', 'CN', CENTER)[0])
    try:                                                        # with the ground point's own light time (PL.3), as the
        pt = ground_point(q[0] * x_ax + q[1] * y_ax, ast0, bary_velocity(str(target_id), et, ast0), z_ax, R,
                          (a, a, c), far_km=2.0 * a)            # path lines: the pin is on the center line
    except NotFoundError:
        try:                                                    # an edge-only shadow: the geocentric point
            pt = spice.surfpt(R @ (q[0] * x_ax + q[1] * y_ax + 2.0 * a * z_ax), R @ (-z_ax), a, a, c)
        except NotFoundError:
            return None
    lon, lat, _ = _obs.from_rec(spice, SURFACE, pt)
    return dict(et=et, x=float(p[0]), y=float(p[1]), miss=float(np.hypot(*p)), lon=math.degrees(lon),
                lat=math.degrees(lat), central=bool(k <= 1.0))


BODIES = {}                                              # system number -> [(target id, size)] of its bodies


def search_bodies(t, et0, et1, system_size):
    """A binary asteroid with JPL ephemerides of its bodies (components.py): [(target id, size)] to search instead of
    the system point ('617+P', '617+S1'; kernels loaded), [] for any other asteroid or when they cannot be had (a
    run warning; the system is searched then)."""
    if not getattr(config, "binary_bodies", True) or not str(t).isdigit() or binaries.short(t) in ("", "+moon?"):
        return []
    try:
        found = components.available(t, config.cache_path)
        out = []
        tids = [components.ensure_kernel(spice, t, b, et0, et1, config.cache_path) for b in found]
        primary = next((b["naif"] for b in found if b["kind"] == "primary"), None)
        if str(t) in NIMA_USED and primary:                # NIMA for the system: every body moved with it
            from pysyzygos import nima
            pad = (bodies.PAD_DAYS - 1.0) * 86400.0        # inside the bodies' files (they end on whole days)
            nima.shift_components(spice, [b["naif"] for b in found], primary, _loaded[str(t)], et0 - pad, et1 + pad,
                                  config.cache_path, NIMA_USED[str(t)]["version"])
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


def other_bodies(target_id, star_dir, et, sigma3):
    """The other bodies' path lines of a binary for this hit's map: [(name, points)] as 'Body n center <name>',
    'Body n limit <name> A/B' (n: the body's place, primary 1; report.LINE_STYLES colors)."""
    out = []
    for i, (tid, size) in enumerate(BODIES.get(components.system(target_id), []), 1):
        if tid == target_id:
            continue
        try:
            nm = re.sub(r"^\(?\d+\)?\s*", "", get_asteroid_name(tid)).strip() or tid
            bp = shadow_path(tid, star_dir, et, size["r_km"], sigma3, surface=SURFACE)
            out += [(f"Body {i} center {nm}", bp["center"]), (f"Body {i} limit {nm} A", bp["edge_plus"]),
                    (f"Body {i} limit {nm} B", bp["edge_minus"])]
        except Exception as ex:
            print(f" --- no path for {tid}: {ex}")
    return out


# Math: ST2 (slide ST2, via astrometry.corrected_star_dir), CA.2 (bracket-edge minima rejected), then
# OV.1-OV.3 and the path uncertainty for the hit.
def with_nss_sigma(s_mas, row, et):
    """The star's position uncertainty (mas) with its non-single-star motion added (nssorbits: an orbit's phase, an
    acceleration not extrapolated); unchanged where the catalog has none."""
    sid = getattr(row, "source_id", None)
    if sid is None or not nssorbits.active():
        return s_mas
    extra = float(nssorbits.sigma_mas([int(sid)], 2000.0 + et / 31557600.0)[0])
    return float(np.hypot(s_mas or 0.0, extra)) if extra > 0 else s_mas


def nss_text(row, et):
    sid = getattr(row, "source_id", None)
    return nssorbits.describe(int(sid), 2000.0 + et / 31557600.0) if sid is not None and nssorbits.active() else ""


def handle_star(loc, obs_geo, target_id, size, row, ra_col, dec_col, et_guess, bracket_s, r_search, win_lo, win_hi,
                t_start=None):
    """Refine one candidate star with the exact solver, log it (CSV, KML map) if it is a real, observable hit.
    The solver searches et_guess +/- bracket_s/2. win_lo / win_hi: ET limits of the run (an event outside them
    belongs to a neighbouring run). t_start: when work on this candidate began (for calc_s). Returns True if logged."""
    t_start = t_start or time.time()
    RUN["solves"] += 1
    ra, dec = np.radians(getattr(row, ra_col)), np.radians(getattr(row, dec_col))
    corr = {"parallax_mas": 0.0, "deflection_mas": 0.0}
    if getattr(config, "star_parallax", True) or getattr(config, "light_deflection", True):
        # corrected direction at the estimated event time: both change by micro-arcseconds within the solver window
        u0 = np.array([np.cos(dec)*np.cos(ra), np.cos(dec)*np.sin(ra), np.sin(dec)])
        u1, corr = astrometry.corrected_star_dir(spice, u0, float(getattr(row, "parallax", np.nan)), et_guess, target_id,
                                                 parallax=getattr(config, "star_parallax", True),
                                                 deflection=getattr(config, "light_deflection", True),
                                                 bodies=bodies.deflectors(target_id), center=CENTER)
        ra, dec = np.arctan2(u1[1], u1[0]) % (2*np.pi), np.arcsin(np.clip(u1[2], -1.0, 1.0))
    gp = None
    reach_km = float(config.max_shadow_dist)
    if EARTH:                                           # anywhere on Earth: the geocentric closest approach, then the
        star_dir0 = np.array([np.cos(dec)*np.cos(ra), np.cos(dec)*np.sin(ra), np.sin(dec)])   # event at its point
        gp = earth_point(target_id, star_dir0, et_guess, bracket_s, r_search)
        if gp is None or not (win_lo <= gp['et'] <= win_hi):
            print(f" --- misses the Earth (or outside the run window) --- ")
            return False
        loc = EarthLocation(lat=gp['lat']*u.deg, lon=gp['lon']*u.deg, height=0*u.m)
        obs_geo = {'lon': math.radians(gp['lon']), 'lat': math.radians(gp['lat']), 'alt': 0.0}
        res = star_test(loc, spice.et2utc(gp['et'], "ISOC", 3), 600.0, ra, dec, target_id, r_search, 1e5)
        if res is None:
            print(f" --- no solution at the ground point --- ")
            return False
    else:
        reach_km = reach_for(target_id, row, et_guess)      # the reach (+ n sigma: reach.py)
        res = star_test(loc, spice.et2utc(et_guess, "ISOC", 3), bracket_s, ra, dec, target_id, r_search, reach_km)
    if res is None:
        print (f" --- miss --- ")
        return False
    # minimum on the bracket edge is not a real minimum; a neighbouring window/candidate finds it
    if not EARTH and min(res['best_et'] - (et_guess - bracket_s/2), (et_guess + bracket_s/2) - res['best_et']) < 1.0:
        print (f" --- not real --- ")
        return False
    if not (win_lo <= res['best_et'] <= win_hi):
        print (f" --- outside run window --- ")
        return False
    if not is_new_hit(target_id, row.source_id, res['best_et']):
        print (f" --- not a hit --- ")
        return False
    star_dir = np.array([np.cos(dec)*np.cos(ra), np.cos(dec)*np.sin(ra), np.sin(dec)])
    ok, star_alt, sun_alt = observable(res['best_et'], star_dir, obs_geo)
    if not ok and not EARTH:                           # anywhere on Earth: kept, with the altitudes at its point
        print (f" --- not visible --- ")
        return False                                   # drop this line to log invisible events too
    m_ast = (apparent_mag_HG(res['best_et'], target_id, size['H'], size.get('G') or 0.15)
             if size.get('H') is not None else np.nan)
    met = event_metrics(res['best_et'], star_dir, obs_geo, target_id, size['r_km'], row.phot_g_mean_mag, m_ast)
    if np.isfinite(met['mag_drop']) and met['mag_drop'] < getattr(config, "min_mag_drop", 0.1):
        print (f" --- too low mag drop dM = {met['mag_drop']} --- ")
        return False
    # the site's minimum duration (min_dur_s), on the nominal central duration as shown in the results: applied here
    # only, never in the pick or the pre-screens, which keep any short dip (user, 2026-10-29 and 2026-11-23)
    dur = 2 * size['r_km'] / met['speed_kms'] if met['speed_kms'] > 0 else np.inf
    if dur < float(getattr(config, "pick_min_dur_s", 0.0) or 0.0):
        print (f" --- too short: {dur:.2f} s < min. duration {config.pick_min_dur_s:g} s --- ")
        return False
    moon = moon_info(res['best_et'], star_dir, obs_geo)

    record = dict(target_id=target_id, target_name=get_asteroid_name(target_id),
                  best_utc=res['best_utc'], best_et=res['best_et'],
                  min_distance=res['min_distance'], margin_km=res['min_distance'] - size['r_km'],
                  r_km=size['r_km'], r_min_km=size['r_min_km'], r_max_km=size['r_max_km'],
                  r_search_km=r_search, size_source=size['source'],
                  star=row.source_id, mag=row.phot_g_mean_mag,
                  star_ra=np.degrees(ra), star_dec=np.degrees(dec),
                  star_alt=star_alt, sun_alt=sun_alt, m_ast=m_ast, **met, **moon,
                  observable=res['observable'],
                  corr_parallax_mas=corr["parallax_mas"], corr_deflection_mas=corr["deflection_mas"])
    if SITE_BODY != "earth":                           # off the Earth: the observer (observer.py; at the record's end)
        record.update(site_body=SITE_BODY, observer=SPACE.name if SPACE else config.site_name)
    if SPACE is not None:                              # how far its trajectory is measured (spacecraft.quality)
        from pysyzygos import spacecraft as _SCR
        _kind, _ahead = _SCR.quality(spice, _SCR.LAST.get("info"), res['best_et'])
        record.update(observer_ephem=_kind if _ahead is None or _kind == "measured" else f"{_kind} {_ahead:.1f} d")
        _w = OBSERVER_EPHEM.get("worst")
        if _kind != "measured" and (_w is None or (_ahead or 0.0) > (_w[1] or 0.0)):
            OBSERVER_EPHEM["worst"] = (_kind, _ahead)
    if gp is not None:                                 # anywhere on Earth: where and when, geocentric
        record.update(scope="earth", ground_lon=round(gp["lon"], 5), ground_lat=round(gp["lat"], 5),
                      geo_utc=spice.et2utc(gp["et"], "ISOC", 3), geo_miss_km=round(gp["miss"], 3),
                      geo_x_km=round(gp["x"], 3), geo_y_km=round(gp["y"], 3), central=gp["central"])
    dx, dy = besselian_offsets(res['best_et'], star_dir, obs_geo, target_id)
    record.update(offset_east_km=dx, offset_north_km=dy,
                  max_duration_s=2*size['r_km']/met['speed_kms'])
    # OWC observability with atmospheric extinction at the star's altitude (upper size bound, as the pick tool)
    opt = owc_opt()
    ext = float(screen.extinction_loss(star_alt, opt))
    record.update(airmass=float(screen.airmass(star_alt)), extinction_mag=ext,
                  mag_margin=float(screen.owc_limit(2*size['r_max_km']/met['speed_kms'], opt)) - row.phot_g_mean_mag - ext,
                  calc_s=time.time() - t_start)
    # close and double stars (doubles.py): neighbours whose light stays in the camera image; online check after the run
    rad = float(getattr(config, "companion_radius_arcsec", 4.0))
    comps, flags, near = [], {}, None
    if LOCAL is not None:
        years = 2000.0 + res['best_et'] / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR
        near = LOCAL.cone(record["star_ra"], record["star_dec"], (rad + 3.0) / 3600.0)
        comps = doubles.companions(near, row.source_id, record["star_ra"], record["star_dec"], row.phot_g_mean_mag,
                                   years, rad)
        flags = doubles.star_flags(near, row.source_id, years)      # format-2 catalog with its quality part
    record.update(doubles.fields(comps, row.phot_g_mean_mag, m_ast, "local" if LOCAL is not None else "none", flags))
    def finish(perr):
        """The rest of the hit, with the path uncertainty perr (paths.path_error, None for planets and moons): sigma,
        chance, star fields, database, maps. Asteroid hits are collected and finished after pass 2 (finish_pending:
        the Horizons queries in parallel, then this in the main thread, SPICE), planets and moons at once."""
        # chance that the shadow covers the site, from the path uncertainty (Horizons 3-sigma RSS, else the default)
        nu = NIMA_USED.get(components.system(target_id))
        if nu and not bodies.is_body(target_id):             # on NIMA's orbit: its own uncertainty, not JPL's
            from pysyzygos import nima
            d_km = float(np.linalg.norm(spice.spkpos(str(target_id), res['best_et'], 'J2000', 'CN', CENTER)[0]))
            perr = nima.path_error(nu["det"], res['best_utc'], d_km) or perr
        if bodies.is_body(target_id):                        # planet or moon: no Horizons RSS; rough per-body value
            sigma3_h, src = bodies.sigma3_km(target_id), "ephemeris estimate"
        elif nu:
            sigma3_h, src = (perr or {}).get("sigma3_km"), "NIMA"
        else:
            sigma3_h, src = (perr or {}).get("sigma3_km"), "Horizons"
        sigma3 = sigma3_h or config.default_sigma3_km
        ast_sigma1 = sigma3 / 3.0
        # supplement star: its own position uncertainty at the event date (no or a poor proper motion) widens the path
        star_kind = int(getattr(row, "star_kind", 0) or 0)
        s_mas = gaia_local.star_sigma_mas(star_kind, getattr(row, "ruwe", None), getattr(row, "pos_err", None),
                                          getattr(row, "pm_err", None),
                                          2000.0 + res['best_et'] / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
        s_mas = with_nss_sigma(s_mas, row, res['best_et'])      # DR4 binary stars: orbit phase / acceleration
        s_km, pm_alts, pm_check = None, [], ""
        twin = ""                                         # DR4: a probable duplicate detection of a companion (marked)
        if not corridor.is_dr3() and LOCAL is not None:
            try:
                from pysyzygos import starcat_dr4 as D4
                if float(getattr(row, "ruwe", float("nan")) or float("nan")) >= D4.TWIN_RUWE:
                    twin_near = LOCAL.cone(float(row.ra), float(row.dec), D4.TWIN_SEP_ARCSEC * 1.5 / 3600.0)
                    twin = D4.twin_text(D4.twin_of(dict(source_id=row.source_id, ra=row.ra, dec=row.dec,
                                                        g=row.phot_g_mean_mag, ruwe=row.ruwe), twin_near))
            except Exception as ex:                       # a side note: never stops the search
                print(f" --- no duplicate check: {ex}")
        if gaia_local.KIND_2P <= star_kind < gaia_local.KIND_HIP and getattr(config, "pm_alternatives", True):
            # 2-parameter star: the other proper-motion estimates (VizieR); their spread is the realistic uncertainty
            try:
                from pysyzygos import pmcheck
                n_failed = len(pmcheck.FAILED)
                yrs = 2000.0 + res['best_et'] / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR
                pe = getattr(row, "pos_err", None)
                pm_alts = pmcheck.estimates(float(row.ra), float(row.dec), float(row.phot_g_mean_mag),
                                            used=(float(row.pmra), float(row.pmdec)), years=yrs, ra_err=pe, dec_err=pe)
                if len(pmcheck.FAILED) > n_failed:                        # VizieR did not answer for this star
                    pm_check = "not done (VizieR did not answer)"
                spread = pmcheck.spread_mas(pm_alts)
                if spread and spread > (s_mas or 0.0):
                    s_mas = spread
            except Exception as ex:                                       # offline: the quoted error only
                print(f" --- proper-motion estimates not checked: {ex}")
                pm_alts, pm_check = [], f"not done ({str(ex)[:80]})"
        if s_mas:
            d_km = float(np.linalg.norm(spice.spkpos(str(target_id), res['best_et'], 'J2000', 'CN', CENTER)[0]))
            s_km = s_mas * d_km * np.pi / MAS_PER_PI
            sigma3 = 3.0 * float(np.hypot(ast_sigma1, s_km))
            if not record.get("star_err_smaa_mas"):                # the star's error ellipse (circle) for the favorites
                record.update(star_err_smaa_mas=s_mas, star_err_smia_mas=s_mas, star_err_pa_deg=0.0)
        sigma1_rss = sigma3 / 3.0                            # the whole ellipse (Horizons RSS) + the star
        try:                                                 # the part across the track: lines, chance, reach
            d_ev = float(np.linalg.norm(spice.spkpos(str(target_id), res['best_et'], 'J2000', 'CN', CENTER)[0]))
            acr = None if bodies.is_body(target_id) else across_sigma_km(target_id, res['best_et'], perr, s_mas, d_ev)
        except Exception as ex:
            print(f" --- sigma across the track not computed ({str(ex)[:80]}): the whole ellipse used")
            acr = None
        if acr and acr > 0:
            sigma3 = 3.0 * acr
        record.update(path_sigma1_km=sigma3 / 3.0, sigma_source=(src if sigma3_h else "default") + (" + star" if s_km else "")
                      + (", across the track" if acr and acr > 0 else ""),
                      p_site=float("nan") if EARTH else site_probability(res['min_distance'], size['r_km'], sigma3 / 3.0))
        rw = REACH.get(str(target_id)) or {}                 # the reach from the n-sigma limit (reach.py)
        reach_fields = reach.fields(rw.get("n", reach_n()), size['r_km'], sigma3 / 3.0, res['min_distance'],
                                    bool(rw.get("used")) and not EARTH)
        contacts = []
        record["kind"] = bodies.kind(target_id)
        if components.is_component(target_id):               # a binary's body (new fields at the end of the record)
            record.update(system_id=components.system(target_id), body=components.kind_of(target_id))
        if bodies.is_body(target_id):                        # disappearance and reappearance at the site
            ct = contact_times(res['best_et'], res['min_distance'], size['r_km'], met['speed_kms'], star_dir, obs_geo,
                               target_id)
            record.update(d_utc=spice.et2utc(ct[0], "ISOC", 2) if ct else "", r_utc=spice.et2utc(ct[1], "ISOC", 2) if ct else "",
                          duration_s=(ct[1] - ct[0]) if ct else 0.0)
            if ct:
                contacts = [("D", record["d_utc"], ct[0], None), ("R", record["r_utc"], ct[1], None)]
        if not bodies.is_body(target_id) and perr and perr.get("smaa_mas") is not None:   # error ellipse (1 sigma)
            record.update(ast_err_smaa_mas=perr["smaa_mas"], ast_err_smia_mas=perr["smia_mas"], ast_err_pa_deg=perr["pa_deg"])
        try:                                                 # OWC-style event data (favorites panel); never fatal
            record.update(event_context(res['best_et'], star_dir, target_id, size['r_km'], row.phot_g_mean_mag, m_ast))
        except Exception as ex:
            print(f"(event data skipped: {ex})")
        if nu and not bodies.is_body(target_id):             # the orbit's source (new fields at the end)
            record.update(orbit_source=nu["version"] + " (Lucky Star)", orbit_choice=nu["reason"])
        RUN_RECORDS.append(record)
        # supplement stars (gaia_local: RUWE >= 1.4 or 2-parameter): flagged; new fields at the end of the record
        kind_, ruwe_ = int(getattr(row, "star_kind", 0) or 0), getattr(row, "ruwe", float("nan"))
        record.update(star_kind=kind_, star_ruwe=float(ruwe_) if ruwe_ is not None else float("nan"),
                      star_flag=gaia_local.star_flag(kind_, ruwe_), ast_sigma1_km=ast_sigma1,
                      star_sigma_mas=s_mas if s_mas else float("nan"), star_sigma_km=s_km if s_km else float("nan"))
        record.update(star_az=az_deg(res['best_et'], star_dir, obs_geo))     # the report's compass direction (exact UT1)
        pm_e = getattr(row, "pm_err", float("nan"))                         # the catalog's proper motion and its source
        record.update(star_pmra=float(getattr(row, "pmra", float("nan"))), star_pmdec=float(getattr(row, "pmdec", float("nan"))),
                      star_pm_err=float(pm_e) if pm_e is not None else float("nan"),
                      star_pm_source=gaia_local.pm_source(kind_))
        if pm_alts:                                                       # the other estimates (pmcheck)
            from pysyzygos import pmcheck
            sp = pmcheck.spread_mas(pm_alts)
            record.update(star_pm_spread_mas=round(sp, 1),
                          star_pm_spread_km=round(sp * s_km / s_mas, 1) if s_km and s_mas else float("nan"),
                          star_pm_alts=pmcheck.summary(pm_alts, gaia_local.pm_source(kind_)))
        names = dict(star_ucac4="", star_tyc="", star_hip="")             # the star's other names (catalog part xref)
        if near is not None and "ucac4" in near:
            me = near[near["source_id"].astype("int64") == int(row.source_id)]
            if len(me):
                names = dict(star_ucac4=me["ucac4"].iloc[0], star_tyc=me["tyc"].iloc[0], star_hip=me["hip"].iloc[0])
        if kind_ == gaia_local.KIND_HIP:                                  # bright-star add-on: no Gaia number
            names["star_hip"] = str(-int(row.source_id))
            record["star"] = ""
        record.update(names)
        # the site's own horizon (horizon.py, OccultWatcher's [User Horizon]): behind it / near it, as a warning
        site_ = {} if EARTH else (getattr(config, "site", None) or {})
        hz_flag, hz_alt, hz_sep = horizon.assess(site_.get("horizon") or [], record.get("star_alt"), record.get("star_az"),
                                                 float(site_.get("horizon_margin", 15.0)))
        record.update(horizon_flag=hz_flag, horizon_alt=float("nan") if hz_alt is None else round(hz_alt, 1),
                      horizon_sep_deg=float("nan") if hz_sep is None else round(hz_sep, 1))
        # with horizon_limit (default) the horizon replaces min_alt (config.py lowered MIN_STAR_ALT to its lowest
        # point, never below 0): behind it = not visible; else only with the old horizon_filter key
        # a negative horizon_margin lets the star be that far behind the line (kept, marked 'behind')
        allow = horizon.allowance(site_.get("horizon_margin", 15.0))
        if (hz_flag == "behind" and record["star_alt"] < hz_alt - allow
                and (getattr(config, "horizon_limit", True)
                     or (site_.get("horizon_filter") and site_.get("alt_limit") != "fixed"))):
            print(f"  {record['target_name']} at {record['best_utc'][:19]} UT: star behind the site's horizon "
                  f"({record['star_alt']:.0f} deg, horizon {hz_alt:.0f} deg there"
                  + (f", {allow:g} deg allowed" if allow else "") + "): left out")
            return False
        # the site's height moves the center line it sees across the track (the map lines are at height 0)
        try:
            lon_, lat_, ele_ = site_lle(record)
            hs = height_shift_km(target_id, star_dir, res['best_et'], lon_, lat_, ele_ / 1000.0,
                                 surface=SURFACE) if ele_ else None
        except Exception:                                                  # a side value: never stops the search
            hs = None
        record.update(height_shift_km=float("nan") if hs is None else round(hs, 3))
        try:                                                               # JPL orbit class (report hover, filters)
            record.update(zip(("ast_class", "ast_class_name"), asteroid_class(target_id)))
        except Exception:
            record.update(ast_class="", ast_class_name="")
        try:                                                               # the distances on the ground (FP.3)
            k = ground_distance(res['best_et'], star_dir, obs_geo, target_id, res['min_distance'])
        except Exception:
            k = float("nan")
        record.update(ground_scale=round(k, 4) if np.isfinite(k) else float("nan"),
                      ground_dist_km=round(res['min_distance'] * k, 3) if np.isfinite(k) else float("nan"),
                      ground_margin_km=round((res['min_distance'] - size['r_km']) * k, 3) if np.isfinite(k)
                      else float("nan"))
        record.update(reach_fields)                                       # reach from the n-sigma limit (end)
        record.update(path_sigma_rss_km=round(sigma1_rss, 3))             # the whole ellipse's 1 sigma (end)
        record.update(star_pm_check=pm_check)                             # '' or why the VizieR check failed (end)
        record.update(star_twin=twin)                                     # DR4 duplicate detection? (end; 2026-12-05)
        record.update(star_nss=nss_text(row, res['best_et']))         # DR4 binary star: orbit applied / sigma (end)
        record.update(exohosts.fields(record.get("star_ra"), record.get("star_dec"),         # Gaia DR4 exoplanet
                                      2000.0 + res['best_et'] / 31557600.0, record.get("mag")))   # host? (end; 2026-12-11)
        hip_star = kind_ == gaia_local.KIND_HIP
        record.update(star_release="Hipparcos/USNO" if hip_star else corridor.GAIA_RELEASE,   # 'Gaia DR3' / 'Gaia DR4'
                      star_epoch=corridor.GAIA_EPOCH_YEAR)                                    # (end; 2026-12-02)
        diam = brightstars.DIAMETER_MAS.get(-int(row.source_id)) if hip_star else None         # a star that is a disk
        if diam:
            d_km = float(np.linalg.norm(spice.spkpos(str(target_id), res['best_et'], 'J2000', 'CN', CENTER)[0]))
            record.update(star_diam_mas=diam, star_diam_km=round(diam * d_km * np.pi / MAS_PER_PI, 1))
        record.update(frames_max=round(screen.frames_max(record["max_duration_s"], row.phot_g_mean_mag,
                                                         record["extinction_mag"], opt), 2))   # detection frames (end)
        print(f"* hit: {record['target_name']} at {record['best_utc'][:19]} UT"
              + (f"  (star: {record['star_flag']}" + (f"; path +-{s_km:.0f} km 1-sigma from the star" if s_km else "")
                 + ")" if record["star_flag"] else "")
              + (f"  [{twin}]" if twin else ""))
        db.add_event(DB, RUN_ID, record, kind=record["kind"], contacts=contacts)   # hits_log.csv: exported after the run
        RUN["hits"] += 1
        RUN["calc_s"] += record["calc_s"]

        t_map = time.time()
        from pysyzygos.report import map_stem                 # P:Jupiter -> P-Jupiter (no ':' in file names)
        # KML, preview, globe: <target>_<YYYYMMDDTHHMM>_at-<site>, so the same event at several sites of one list
        # (Automation) keeps each site's own files
        stem = map_stem(target_id, res['best_utc'], getattr(config, "site_name", ""))
        if config.write_maps and SITE_BODY != "space" and res['min_distance'] < r_search + reach_km:   # (no ground in space)
            os.makedirs(config.map_dir, exist_ok=True)
            paths = shadow_path(target_id, star_dir, res['best_et'], size['r_km'], sigma3,
                                sat_km=binaries.zone_km(target_id),    # known satellite: its zone on the map
                                height_km=site_lle(record)[2] / 1000.0,   # + the center line at the site's height
                                surface=SURFACE)
            paths["center_height_name"] = f"Center line at site height ({site_lle(record)[2]:.0f} m)"
            if components.is_component(target_id):                        # a binary's body: the others too
                paths["bodies"] = other_bodies(target_id, star_dir, res['best_et'], sigma3)
            paths["pm_alts"] = []                                         # the centre line with each other proper motion
            for e in pm_alts:
                if abs(e["east"]) + abs(e["north"]) < 1.0:
                    continue
                try:
                    from pysyzygos import pmcheck
                    alt = shadow_path(target_id, pmcheck.shifted_dir(star_dir, e["east"], e["north"]), res['best_et'],
                                      size['r_km'], sigma3, surface=SURFACE)
                    paths["pm_alts"].append((e["label"], alt["center"]))
                except Exception as ex:
                    print(f" --- no path for proper motion {e['label']}: {ex}")
            write_shadow_kml(paths, f"{config.map_dir}/{stem}.kml",
                             f"{record['target_name']} / " + (brightstars.star_name(-int(row.source_id)) if int(row.source_id) < 0
                                                                  else f"Gaia {row.source_id}"), observer=site_lle(record)[:2])
            if getattr(config, "debug_save_paths", False):               # debug: the geodetic path for later checks
                try:
                    save_path_debug(f"{config.map_dir}/{stem}_path.npz", paths, record, target_id, star_dir, sigma3)
                except Exception as ex:                                   # never stops the search
                    print(f" --- no path debug file: {ex}")
            if getattr(config, "write_globes", True) and SITE_BODY == "earth":    # (the globe: the Earth's)
                try:
                    write_globe(record, target_id, stem, star_dir, paths, sigma3, size, corr)
                except Exception as ex:                                   # a plot must never stop the search
                    print(f" --- no globe plot: {ex}")
        if getattr(config, "write_previews", False) and LOCAL is not None:
            try:
                write_preview(record, target_id, stem)
            except Exception as ex:                                       # a preview must never stop the search
                print(f" --- no preview: {ex}")
        RUN["maps_s"] += time.time() - t_map
        return True


    if bodies.is_body(target_id) or not DEFER_HITS:
        return finish(None if bodies.is_body(target_id) else path_error(components.system(target_id), res['best_utc']))
    PENDING.append((target_id, res['best_utc'], finish))
    return True

def run_warnings():
    """Problems of this run, short texts for the run summary and the report header (orange): Horizons down or
    broken, orbits from older cached files, skipped targets, stale size data, default path uncertainties, online
    checks not done. Every automatic fallback or skip belongs here (run_note / WARNINGS), not only in the log."""
    out = [WARNINGS["horizons"]] if "horizons" in WARNINGS else []
    if SPACE is not None and OBSERVER_EPHEM.get("worst"):   # events beyond the spacecraft's measured trajectory
        from pysyzygos import spacecraft as _SCR
        _t = _SCR.describe_quality(SPACE.name, _SCR.LAST.get("info") or {}, *OBSERVER_EPHEM["worst"])
        if _t:
            out.append(_t)
    if SITE_BODY != "earth":                           # the path uncertainty is the Earth's view of it (for now)
        out.append(f"observer {'in space' if SITE_BODY == 'space' else 'on ' + SITE_BODY.capitalize()}: the path "
                   f"uncertainties are JPL Horizons' as seen from the Earth (km at the asteroid), an approximation here")
    if EARTH_PCK.get("long_term"):                          # Earth orientation past the high-precision file
        out.append(EARTH_PCK["long_term"])
    if OLD_ORBITS:
        days = sorted(OLD_ORBITS.values())
        out.append(f"{len(OLD_ORBITS)} orbit(s) from older cached files (downloaded "
                   + (days[0] if days[0] == days[-1] else f"{days[0]} to {days[-1]}") + ")")
    if SKIPPED:
        out.append(f"{len(SKIPPED)} asteroid(s) skipped without an orbit: " + ", ".join(SKIPPED[:10])
                   + (", ..." if len(SKIPPED) > 10 else ""))
    pmc = sys.modules.get("pysyzygos.pmcheck")              # imported only when a 2-parameter star came up
    if getattr(pmc, "FAILED", None):
        out.append(f"proper-motion check not done for {len(pmc.FAILED)} star(s) ("
                   + ("local data only" if LOCAL_ONLY else "VizieR did not answer") + ")")
    for kind, items in NOTED.items():
        if items:
            out.append(f"{len(items)} target(s) {NOTE_TEXT.get(kind, kind)}: " + ", ".join(items[:10])
                       + (", ..." if len(items) > 10 else ""))
    out += [v for k, v in WARNINGS.items() if k != "horizons"]
    return out


def run_summary(mode, t_main, t_pass1, t_pass2, n_targets):
    """Print the run statistics and the site/limits, and append them as one JSON line to <hits log>.runs.jsonl
    (read by report.py for the page header)."""
    t_end = time.time()
    n_ok = max(n_targets, 1)
    s = dict(run_utc=datetime.fromtimestamp(T_START, tz=__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), mode=mode, local_only=LOCAL_ONLY,
             version=__version__,
             window_start=str(config.ct), window_days=config.days, targets=n_targets,
             candidates=RUN["candidates"], gated=RUN["gated"], solves=RUN["solves"], hits=RUN["hits"],
             total_s=t_end - T_START, startup_s=t_main - T_START, init_s=t_pass1, search_s=t_pass2,
             maps_s=RUN["maps_s"], per_asteroid_s=(t_pass1 + t_pass2) / n_ok, search_per_asteroid_s=t_pass2 / n_ok,
             per_solve_s=(t_pass2 - RUN["maps_s"]) / max(RUN["solves"], 1),
             calc_per_hit_s=RUN["calc_s"] / max(RUN["hits"], 1),
             site=dict(name=config.site_name, desc=config.site.get("name", ""), mpc_code=config.site.get("mpc_code"),
                       **({} if SITE_BODY == "earth" else dict(body=SITE_BODY, observer=SPACE.name if SPACE else "")),
                       lat=config.LAT, lon=config.LON,
                       ele=getattr(config, "ELE_MSL", config.ELE), geoid_m=getattr(config, "GEOID_M", 0.0),
                       ele_wgs84=config.ELE, ele_ref=config.site.get("ele_ref", "msl"),
                       aperture_cm=config.pick_aperture_cm, frames=config.pick_frames,
                       mag_adjust=config.pick_mag_adjust, extinction=config.pick_extinction),
             limits=dict(mag_limit=config.MAG_MIN, min_star_alt=config.MIN_STAR_ALT, max_sun_alt=config.MAX_SUN_ALT,
                         reach_km=config.max_shadow_dist, min_mag_drop=getattr(config, "min_mag_drop", 0.1),
                         min_dur_s=config.pick_min_dur_s,
                         horizon_limit=bool(getattr(config, "horizon_limit", True)
                                            and (getattr(config, "site", None) or {}).get("horizon"))),
             earth_pck=EARTH_PCK, targets_from=globals().get("TARGETS_FROM", ""), scope="earth" if EARTH else "site",
             corrections=dict(star_parallax=bool(getattr(config, "star_parallax", True)),
                              light_deflection=bool(getattr(config, "light_deflection", True)),
                              gaia_pm_bias=bool(getattr(config, "gaia_pm_bias", True)) and corridor.is_dr3(),
                              star_rv=bool(getattr(config, "star_rv", True)) and corridor.is_dr3()),
             star_catalog=dict(folder=str(getattr(config, "gaia_local_dir", "") or ""), release=corridor.GAIA_RELEASE,
                               epoch=corridor.GAIA_EPOCH_YEAR))
    print(f"\nRun summary ({mode}): {n_targets} asteroids, {s['candidates']} candidates, {s['solves']} exact solves, "
          f"{s['hits']} hits")
    print(f"  total {s['total_s']:.1f} s = start-up {s['startup_s']:.1f} s + asteroid data {t_pass1:.1f} s + search "
          f"{t_pass2:.1f} s (of it maps {s['maps_s']:.1f} s)")
    print(f"  per asteroid {s['per_asteroid_s']:.2f} s (search {s['search_per_asteroid_s']:.2f} s); search time per "
          f"exact solve {s['per_solve_s'] * 1000:.0f} ms (with star lookup and scan); calculation per hit "
          f"{s['calc_per_hit_s'] * 1000:.0f} ms")
    if SKIPPED:
        s["skipped_targets"] = list(SKIPPED)
        print(f"  skipped (no orbit from JPL Horizons, e.g. a mistyped number): {', '.join(SKIPPED)}")
    if NIMA_USED:
        s["orbits_nima"] = {t: f"{v['version']}: {v['reason']}" for t, v in NIMA_USED.items()}
        print("  NIMA orbits (Lucky Star): " + ", ".join(f"{t} {v['version']}" for t, v in NIMA_USED.items()))
    warn = run_warnings()
    if warn:
        s["warnings"] = warn
        print("  WARNINGS: " + "; ".join(warn))
    t_db = time.time()
    db.finish_run(DB, RUN_ID, s)                         # results database; then the exports of the current series
    n = db.export(DB, config.hits_output_cvs_file, lst=getattr(config, "results_list", "main"))
    print(f"  results: {getattr(config, 'results_db', db.DEFAULT)}, current series {n} event(s) -> "
          f"{config.hits_output_cvs_file}")
    STEPS.add("start-up (Python, kernels, catalog)", t_main - STEPS.t0)
    if mode == "corridor":
        STEPS.add(P1, t_pass1, n_targets, "asteroids")
        STEPS.add(P2, t_pass2, s["candidates"], "candidates")
        STEPS.add("hit: maps (KML, preview, globe)", RUN["maps_s"], s["hits"], "hits", group=P2)
    else:
        STEPS.add("search (windows mode)", t_pass2, n_targets, "asteroids")
    STEPS.add("results (database, CSV export)", time.time() - t_db, n, "events in the list")
    STEPS.info.update(hits=s["hits"], solves=s["solves"], candidates=s["candidates"], targets=n_targets)
    STEPS.emit()
    return s


def online_double_check(records):
    """After the search: Gaia archive check of this run's event stars (doubles.py; config gaia_online_check), one
    query for all; updates their rows in the hit log. Skipped quietly when off, offline or slow."""
    if not records or not getattr(config, "gaia_online_check", True):
        return
    if LOCAL_ONLY:
        print(f"* Gaia online check: local data only, not asked ({len(records)} event star(s))")
        return
    if not corridor.is_dr3():                    # the archive check matches Gaia DR3 source ids
        print(f"* Gaia online check: {corridor.GAIA_RELEASE} catalog (experimental): not asked (the check uses DR3 "
              f"ids); its own flags are in the catalog's quality part ({len(records)} event star(s))")
        return
    # a format-2 catalog with its quality part has the star's flags, and every neighbour that matters (up to DMAG
    # fainter) when it reaches that deep with all stars (supplement on): the archive adds nothing for such events
    local_all = (LOCAL is not None and getattr(LOCAL, "quality", None) is not None and getattr(LOCAL, "sup", False))
    if local_all:
        skip = [r for r in records if float(r["mag"]) + doubles.DMAG <= LOCAL.gmax]
        records = [r for r in records if float(r["mag"]) + doubles.DMAG > LOCAL.gmax]
        if skip:
            print(f"* Gaia online check: {len(skip)} event star(s) fully covered by the local catalog (G <= "
                  f"{LOCAL.gmax:g} with Gaia's flags), not asked")
        if not records:
            return
        why = (f"stars fainter than G {LOCAL.gmax - doubles.DMAG:g}: neighbours up to {doubles.DMAG:g} mag fainter go "
               f"beyond the catalog's G {LOCAL.gmax:g}; Gaia's flags of the stars are local already")
    elif LOCAL is not None and hasattr(LOCAL, "quality") and LOCAL.quality is None:
        why = "the catalog has no quality part: Gaia's flags and neighbours from the archive"
    elif LOCAL is not None and hasattr(LOCAL, "quality"):
        why = "the high-RUWE stars are switched off: neighbours among them from the archive"
    else:
        why = "an old-format catalog (no Gaia flags in it): flags and neighbours from the archive"
    rad = float(getattr(config, "companion_radius_arcsec", 4.0))
    print(f"* Gaia online check of {len(records)} event star(s) (close and double stars; {why}) ...")
    archive = doubles.fetch_online([(r["star_ra"], r["star_dec"]) for r in records], rad)
    if archive is None:
        WARNINGS["online_check"] = (f"Gaia online check of {len(records)} event star(s) not done "
                                    f"({doubles.LAST_SKIP.get('why', 'archive offline or slow')}): close/double-star "
                                    f"notes from the local catalog only")
        return
    upd = doubles.online_fields(records, rad, archive)
    n = db.update_events(DB, records, upd, lst=getattr(config, "results_list", "main"))
    flagged = sum(1 for u in upd if u["double_hint"])
    print(f"* Gaia online check: {n} event(s) updated, {flagged} with a close or double star note")


def star_info_check(records):
    """After the search: known double stars (WDS) and variables (AAVSO VSX) at the event stars (starinfo.py; config
    star_info / GUI System checkbox), local copies or VizieR; updates their rows in the results database."""
    from pysyzygos import starinfo
    how = starinfo.mode()
    if not records or how == "off":
        return
    if LOCAL_ONLY:
        how = "local"                                             # the local copies only (none installed: nothing)
    try:
        upd, note = starinfo.check(records, how=how)
    except Exception as ex:                                       # noqa: BLE001 - reference data, never fatal
        upd, note = [], f"WDS/VSX look-up failed ({str(ex)[:120]})"
    if note:
        WARNINGS["star_info"] = note
    if upd:
        for r, u in zip(records, upd):
            r.update(u)
        db.update_events(DB, records, upd, lst=getattr(config, "results_list", "main"))


def target_test_corridor(loc, plan, target_id, size, local=None, stars_cands=None):
    """Replacement for the per-window target_test(): one call per asteroid for the whole run.
    plan = corridor.plan_corridor(...) (needs SPICE, build serially). local = gaia_local.LocalGaia.
    stars_cands = (stars, candidates) if already computed. Returns the number of logged hits."""
    obs_geo = loc if isinstance(loc, dict) else \
        {'lon': loc.lon.to(u.rad).value, 'lat': loc.lat.to(u.rad).value, 'alt': loc.height.to(u.km).value}
    r_search = size['r_max_km']
    stars, cands = stars_cands or corridor.corridor_candidates(plan, local)
    if cands.empty:
        return 0
    ets = plan['path']['ets']
    win_lo, win_hi = float(ets[0]), float(ets[-1])
    n_log = 0
    RUN["candidates"] += len(cands)
    for cand in cands.sort_values('et_guess').itertuples(index=False):
        t_start = time.time()
        # the observer's closest approach can be up to margin/speed away from the Earth-centre estimate
        bracket = corridor.solver_bracket_s(plan, cand.j)
        # cheap early gate (Sun and asteroid altitude) before any solver work
        if not EARTH and not window_is_observable(cand.et_guess, bracket, obs_geo, target_id):
            RUN["gated"] += 1
            continue
        # only the candidates need exact space motion: propagate each to its own event time
        prop = corridor.propagate_exact(stars.iloc[[cand.star]], spice.et2utc(cand.et_guess, "ISOC", 0),
                                        pm_bias=getattr(config, "gaia_pm_bias", True),
                                        rv=getattr(config, "star_rv", True))
        ra_col = prop.filter(regex=r'^ra_\d{8}$').columns[0]
        dec_col = prop.filter(regex=r'^dec_\d{8}$').columns[0]
        row = next(prop.itertuples(index=False))
        n_log += handle_star(loc, obs_geo, target_id, size, row, ra_col, dec_col, cand.et_guess, bracket,
                             r_search, win_lo, win_hi, t_start)
    return n_log


def resolve_targets():
    """targets_source "auto": the saved pick of this site covering the search window (picks), else the
    config list (targets.py or the manual one). Sets config.targets; returns a description for the run summary."""
    if getattr(config, "targets_source", "auto") != "auto":
        return f"list ({len(config.targets)} targets)"
    from pysyzygos import picks
    p = picks.best_for(config.site_name, str(config.ct)[:10], config.days, getattr(config, "picks_dir", "picks"),
                                config.LAT, config.LON)
    if p is None:
        print(f"* No saved pick for site {config.site_name} covers {str(config.ct)[:10]} + {config.days:g} d: "
              f"using the config list / targets.py ({len(config.targets)} targets)")
        return f"targets.py / config list ({len(config.targets)} targets)"
    config.targets = p["targets"]
    config.target_names = p["names"]
    print(f"* Targets: {picks.describe(p)}")
    if p.get("warnings"):                                       # the pick's own fallbacks carry over to this run
        WARNINGS["pick"] = "targets from a pick with warnings: " + "; ".join(picks.warnings_of(p))
        print(f"  WARNING: {WARNINGS['pick']}")
    return picks.describe(p)


if __name__ == "__main__":
    t_main = time.time()
    DB = db.connect(getattr(config, "results_db", db.DEFAULT))       # results database (db.py)
    if db.import_log(DB, config.hits_output_cvs_file):               # an older hit log, once
        print(f"* imported {config.hits_output_cvs_file} into {getattr(config, 'results_db', db.DEFAULT)}")
    RUN_ID, _ = db.start_run(DB, getattr(config, "search_mode", "corridor"),
                             new_series=bool(getattr(config, "results_new_series", False)),
                             lst=getattr(config, "results_list", "main"))
    mag_min = config.MAG_MIN
    TARGETS_FROM = resolve_targets()
    obs_loc = (EarthLocation(lat=config.LAT*u.deg, lon=config.LON*u.deg, height=config.ELE*u.m)
               if SITE_BODY == "earth" else           # off the Earth: the observer's dict (observer.py)
               dict(lat=math.radians(config.LAT), lon=math.radians(config.LON), alt=config.ELE / 1000.0, body=SITE_BODY))


    t0 = pd.Timestamp(config.ct)
    epochs = {'start': (t0 - pd.Timedelta(days=1)).strftime('%Y-%m-%d'),
              'stop':  (t0 + pd.Timedelta(days=config.days + 2)).strftime('%Y-%m-%d')}   # >= 24 h after the window
                                                                       # (dates round down; previews draw +-12 h)
    periods = (pd.date_range(start=config.ct, periods=int(config.days*86400/config.spn), freq=f"{config.spn}s")
                 .strftime("%Y-%m-%d %H:%M:%S").tolist())

    if getattr(config, "search_mode", "corridor") == "windows":    # old path: ~200 Gaia cones per asteroid
        t_w = time.time()
        for t in config.targets:
            if bodies.is_body(t):
                print(f"{t}: planets and moons need the corridor search mode, skipping")
                run_note("skip_body", t)
                continue
            if not load_orbit(t, epochs):                           # once per target; unknown numbers: skipped
                continue
            size = get_asteroid_size(t)
            if size is None:
                print(f"No size data for {t}, skipping")
                run_note("skip_size", t)
                continue
            print(f"Estimated/known target {t} size: {size['r_max_km']:.1f} km (H={size.get('H')}, G={size.get('G')})")
            for ctp in periods:
                target_test(obs_loc, ctp, config.spn + 600, t, size, mag_min)   # +10 min so windows overlap
        finish_pending()                                               # the collected hits: uncertainties, maps
        run_summary("windows", t_main, 0.0, time.time() - t_w, len(config.targets))
        spice.kclear()
        sys.exit(0)

    # stars come from the local Gaia copy (python gaia_local.py build); checked first, before any SPK work
    if not getattr(config, "gaia_local_dir", None):
        sys.exit("corridor mode needs the local Gaia catalog: set gaia_local_dir and run  pysyzygos setup")
    from pysyzygos import gaia_local
    local = gaia_local.LocalGaia(config.gaia_local_dir)         # raises if the catalog is incomplete
    LOCAL = local
    print(f"Using local Gaia catalog {config.gaia_local_dir} (G <= {local.gmax})")
    if not corridor.is_dr3():                    # EXPERIMENTAL (2026-12-02): a Gaia DR4 catalog
        WARNINGS["gaia_dr4"] = (f"star catalog {config.gaia_local_dir}: {corridor.GAIA_RELEASE} (experimental, epoch "
                                f"J{corridor.GAIA_EPOCH_YEAR:g}); DR3-only checks left out (Gaia archive check, "
                                f"radial-velocity table, UCAC proper motions)"
                                + ("; covers only part of the sky" if getattr(local, "man", {}).get("partial_sky")
                                   else ""))
        print("  " + WARNINGS["gaia_dr4"])
        if not nssorbits.installed(config.gaia_local_dir):         # binary-star orbits not built for this catalog
            WARNINGS["nss_missing"] = (f"{config.gaia_local_dir}: no binary-star orbits (nss.npy): stars with Gaia DR4 "
                                       f"orbit or acceleration solutions (~8 %) are taken as single stars; build them "
                                       f"with 'pysyzygos catalog nss --dir {config.gaia_local_dir}' (needs the package "
                                       f"pyarrow: 'uv sync --extra dr4' in a clone, 'pip install pysyzygos[dr4]' "
                                       f"otherwise)")
            print("  " + WARNINGS["nss_missing"])
    if mag_min > local.gmax:                                      # (a GUI or config limit beyond the catalog)
        print(f"Star limit G {mag_min:g} is fainter than the catalog: using G {local.gmax:g}")
        mag_min = local.gmax
    if float(getattr(config, "gaia_local_gmax", local.gmax)) < local.gmax - 1e-9 and abs(mag_min - config.gaia_local_gmax) < 1e-9:
        print(f"Note: gaia_local_gmax = {config.gaia_local_gmax:g} in pysyzygos_config.py caps the star limit at "
              f"G {mag_min:g}, the catalog goes to G {local.gmax:g} (set gaia_local_gmax = {local.gmax:g} to use it)")

    et0 = spice.str2et(t0.strftime("%Y-%m-%dT%H:%M:%S"))
    et1 = et0 + config.days * 86400.0

    # pass 1 (serial, SPICE): sizes, SPKs and one corridor plan per target

    print(
        f"Pass 1 (serial, SPICE): sizes, SPKs and one corridor plan per target"
    )

    wrap_steps()
    STEPS.add("setup (targets, catalog, site)", time.time() - t_main)
    t_p1 = time.time()
    plans = {}
    import threading as _th                                         # sizes (SBDB) while the orbits download
    _sizes = _th.Thread(target=prefetch_sizes, args=(config.targets,), daemon=True)
    _sizes.start()
    prefetch_orbits(config.targets, epochs)                         # missing orbit files: several downloads at once
    _sizes.join()
    _sigmas = prefetch_sigmas(config.targets, 0.5 * (et0 + et1))    # path uncertainties for the n-sigma reach
    for t in config.targets:
        mag_lim = mag_min
        if bodies.is_body(t):                                      # planet or moon: kernel from Horizons, radii
            try:
                bodies.ensure_kernel(spice, t, et0, et1, config.cache_path)
            except Exception as ex:
                print(f"{t}: no ephemeris ({str(ex)[:160]}), skipping")
                run_note("skip_body", t)
                continue
            size = bodies.size(spice, t)
            print(f"Major body {t}: radius {size['r_km']:.0f} km, stars G <= {mag_lim:g}")
        else:
            if not load_orbit(t, epochs):                           # once per target; unknown numbers: skipped
                continue
            size = get_asteroid_size(t)
            if size is None:
                print(f"No size data for {t}, skipping")
                run_note("skip_size", t)
                continue
            print(f"Estimated/known target {t} size: {size['r_max_km']:.1f} km (H={size.get('H')}, G={size.get('G')})")
            parts = search_bodies(t, et0, et1, size)
            if parts:                                               # a binary with each body's own ephemeris
                print(f"{t}: its bodies searched instead of the system point: "
                      + ", ".join(f"{get_asteroid_name(b)} (D {2 * s_['r_km']:.0f} km)" for b, s_ in parts))
                for b, s_ in parts:
                    plans[b] = (s_, corridor.plan_corridor(b, et0, et1, s_, mag_lim,
                                                           config.max_shadow_dist + reach_widening(b, s_, et0, et1),
                                                           min_drop=getattr(config, "min_mag_drop", 0.1),
                                                           step_s=getattr(config, "corridor_step_s", 600.0),
                                                           center=CENTER, body_radius_km=SURFACE.a))
                continue
        plans[t] = (size, corridor.plan_corridor(t, et0, et1, size, mag_lim,
                                                 config.max_shadow_dist + reach_widening(t, size, et0, et1),
                                                 min_drop=getattr(config, "min_mag_drop", 0.1),
                                                 step_s=getattr(config, "corridor_step_s", 600.0),
                                                 center=CENTER, body_radius_km=SURFACE.a))

    if _sigmas is not None:
        save_sigmas(0.5 * (et0 + et1))
        _sigmas.shutdown(wait=False, cancel_futures=True)
    t_p1 = time.time() - t_p1

    # pass 2 (serial, SPICE): stars from the local catalog, scan and solve
    t_p2 = time.time()
    print(
        f"Pass 2 (serial, SPICE): stars from the local catalog, scan and solve"
    )
    for t, (size, plan) in plans.items():
        n = target_test_corridor(obs_loc, plan, t, size, local=local)
        print(f"{t}: {n} hit(s) found")
    n_fin = finish_pending()                                         # path uncertainties in parallel, then the rest
    print(f"{n_fin} hit(s) logged")
    t_p2 = time.time() - t_p2
    online_double_check(RUN_RECORDS)
    star_info_check(RUN_RECORDS)
    run_summary("corridor", t_main, t_p1, t_p2, len(plans))
    spice.kclear()
