"""searchstate.py - the run state of one search process (search.py and its helper modules: targetorbits,
targetinfo, pathsigma, searchstars, searchmaps). search.py sets the scalars at start-up (S.config, the
observer, ...); the containers are shared objects (imported by name, changed in place, never rebound).

Import-safe: nothing here loads the config or SPICE kernels.
"""
import spiceypy as spice

from pysyzygos import observer as _obs

# ---- set by search.py at start-up (read as S.<name> by the helper modules)
config = None           # the loaded config module (pysyzygos.config)
SITE_BODY = "earth"     # the site's body: earth | mars | space
SURFACE = None          # observer.Surface of the site's body
CENTER = "EARTH"        # SPICE name of the observer's body (or the spacecraft)
SPACE = None            # observer.Space in space, else None
LOCAL_ONLY = False      # local data only (no network)
EARTH = False           # search anywhere on Earth
LOCAL = None            # the local star catalog (set by the driver)
DB = None               # results database connection (db.py)
T_START = 0.0           # time.time() at the start of the process

# ---- shared containers (search.py and the helpers import them by name)
HORIZONS = {}            # "up": whether JPL Horizons takes connections in this run (horizons_up; False after a failure)
WARNINGS = {}            # problems of this run for the report header: key -> text (run_summary "warnings")
OLD_ORBITS = {}          # target -> date of an older cached orbit file used because Horizons failed
NOTED = {}               # kind -> [targets]: per-target fallbacks and skips (run_note, NOTE_TEXT)
NOTE_TEXT = {"size_stale": "with size data from an older cache (JPL SBDB did not answer)",
             "size_offline": "with size data from the offline copy (JPL SBDB did not answer)",
             "skip_size": "skipped without size data",
             "skip_body": "skipped without an ephemeris",
             "nima_failed": "on JPL's orbit: the NIMA ephemeris could not be loaded",
             "nima_compare_failed": "without the comparison with NIMA's orbit (the NIMA ephemeris could not be loaded)"}
# Answer texts of a broken Horizons server (not of one object): seen 2026-10-26 for every request, while the
# connection worked: "wldini(): missing required file LTKERNL ERROR in VLRDC: Var not declared: IP_ADDR"
HORIZONS_FAULTS = ("missing required file", "Var not declared", "wldini()", "ERROR in ")
SKIPPED = []                                             # targets without an orbit (run summary)
_loaded = {}    # asteroid number -> NAIF id
NIMA_USED = {}           # target -> dict(version, reason, det): the targets on a NIMA ephemeris (Lucky Star) this run
ORBIT_ALT = {}           # target -> the other orbit for the comparison (targetorbits.other_orbit): dict(kind 'nima' | 'jpl',
                         # label, path (NIMA's file to load, or loaded NIMA file to unload), det (NIMA details))
ORBIT_SOLUTION = {}      # target -> 'JPL#28': the orbit solution of the JPL file loaded (targetorbits.spk_solution)
NIMA_STATE = {}          # "index": the NIMA list (once per run), "mode"
REACH = {}               # target -> dict(n, used, ast_sigma1_km, dist_km): the reach from the n-sigma limit (reach.py)
SIGMA_FUT = {}           # target -> Future (or cached dict) of its Horizons path uncertainty at the window's middle
SIGMA_CACHE = "PySyzygos_path_sigma.json"   # in cache_path: per target and day, kept orbit_max_age_days
_SIGMA_TABLE = []          # sigmatable.load(), once
SIZE_OVERRIDES = {}   # curate best values here: {"19": (r_km, r_sigma_km, "source note")}; they take priority
BODIES = {}                                              # system number -> [(target id, size)] of its bodies
OBSERVER_EPHEM = {}                               # in space: the worst event position beyond the measured trajectory
_SITES = {}


def _site(obs_geo):
    """The observer.Site of an obs_geo dict (lat, lon in radians, alt in km; optional 'body'), cached: the same
    numbers as the search used before (np trig, explicit north).

    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    Returns: observer.Site (cached per position and body), or the run's observer.Space in space
    """
    key = (float(obs_geo["lat"]), float(obs_geo["lon"]), float(obs_geo["alt"]), obs_geo.get("body") or SITE_BODY)
    if key[3] == "space":                        # in space: the one observer of the run
        return SPACE
    s = _SITES.get(key)
    if s is None:
        if len(_SITES) > 10000:
            _SITES.clear()
        s = _SITES[key] = _obs.Site.from_geo(spice, obs_geo, body=key[3], north="explicit", trig="numpy")
    return s


def run_note(kind, item):
    """Record an automatic fallback or skip of this run (NOTE_TEXT kinds), so it reaches the run summary and the
    report header (orange), not only the log, where it is easily overlooked.

    kind: str, a NOTE_TEXT key ('size_stale', 'skip_size', ...)
    item: str or int, the target
    Returns: None (NOTED[kind] gets the target once)
    """
    NOTED.setdefault(kind, [])
    if str(item) not in NOTED[kind]:
        NOTED[kind].append(str(item))
