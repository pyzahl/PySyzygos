"""pathsigma.py - the path's uncertainty (JPL Horizons, NIMA, caches, the sigma table) and the reach from the n-sigma
limit (from search.py; split 2026-12-15).

Import-safe: the run state (config, the observer, warnings) is in searchstate.py, set by search.py.
"""
from datetime import datetime
import json
import math
import os
import time

import numpy as np
import spiceypy as spice

from pysyzygos import bodies, components, corridor, gaia_local, nssorbits, reach
from pysyzygos.paths import path_error
from pysyzygos.constants import MAS_PER_PI   # (constants.py)
from pysyzygos.constants import SIGMA_NEAR_DAYS   # (constants.py)
from pysyzygos.searchstate import NIMA_USED, REACH, SIGMA_CACHE, SIGMA_FUT, WARNINGS, _SIGMA_TABLE
from pysyzygos.targetinfo import asteroid_class
from pysyzygos.targetorbits import horizons_up

from pysyzygos import searchstate as S


def _sigma_cache(any_age=False):
    """The cached path uncertainties {'target|YYYY-MM-DD': perr dict + t (time saved)} from SIGMA_CACHE.

    any_age: bool, also entries older than orbit_max_age_days
    Returns: dict ({} without the file)
    """
    path = os.path.join(S.config.cache_path, SIGMA_CACHE)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    if any_age:
        return data
    keep = time.time() - 86400.0 * float(getattr(S.config, "orbit_max_age_days", 7))
    return {k: v for k, v in data.items() if v.get("t", 0) > keep}


def cached_path_error(target_id, utc):
    """The path uncertainty without JPL Horizons (outage, local data only): the cached Horizons answer of the same
    target nearest in date (within SIGMA_NEAR_DAYS, any age; sigma3_km scaled to the distance at utc, the ellipse in
    mas as it was), else the sigma table's 1 sigma (sigmatable.py: non-main-belt targets; no ellipse), else None
    (the default). The dict carries 'from' (cache <date> | table) for the run warning.

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    utc: str, ISO UTC of the event
    Returns: dict(sigma3_km km, smaa_mas, smia_mas mas, pa_deg deg (None without an ellipse)[, from str])
        or None (the default)
    """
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
            d_now = np.linalg.norm(spice.spkpos(str(target_id), spice.str2et(str(utc)), 'J2000', 'CN', S.CENTER)[0])
            d_then = np.linalg.norm(spice.spkpos(str(target_id), spice.str2et(f"{best[1]}T00:00:00"), 'J2000', 'CN',
                                                 S.CENTER)[0])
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
    later run without network finds them.

    pairs: list of (target str, utc str, perr dict or None)
    Returns: None
    """
    got = [(components.system(t), str(u)[:10], p) for t, u, p in pairs if p and "from" not in p]
    if not got:
        return
    path, now = os.path.join(S.config.cache_path, SIGMA_CACHE), time.time()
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
    the targets; cached per target and day (SIGMA_CACHE). Returns the executor (None when not needed).

    targets: iterable of str, the run's targets
    et_mid: float, ET (TDB seconds past J2000), the window's middle
    workers: int, parallel Horizons queries
    Returns: concurrent.futures.ThreadPoolExecutor or None (SIGMA_FUT filled per target)
    """
    if S.EARTH or reach_n() == 0:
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
    """Write the path uncertainties of this run into the cache (atomic).

    et_mid: float, ET (TDB seconds past J2000), the window's middle (the cache key's day)
    Returns: None
    """
    utc = spice.et2utc(et_mid, "ISOC", 0)
    cache, now = _sigma_cache(), time.time()
    for t, f in SIGMA_FUT.items():
        if hasattr(f, "done") and f.done() and not f.exception() and f.result():
            cache[f"{components.system(t)}|{utc[:10]}"] = dict(f.result(), t=now)
    path = os.path.join(S.config.cache_path, SIGMA_CACHE)
    try:
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(cache, fh)
        os.replace(tmp, path)
    except OSError as ex:
        print(f"path uncertainty cache not written ({ex})")


def reach_n():
    """n of the reach from the n-sigma limit: config reach_sigma (the site's key reach_sigma, else the template's).

    Returns: int, 0..3
    """
    return reach.n_sigma(getattr(S.config, "reach_sigma", 0))


def motion_on_sky(target_id, et, dt=600.0):
    """(east, north) motion of the target on the sky over +-dt (radians; geocentric, astrometric): the direction of
    its path in the fundamental plane.

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    et: float, ET (TDB seconds past J2000)
    dt: float, s, half the interval
    Returns: (east, north) floats, rad over 2 dt
    """
    def radec(t):
        _, ra, de = spice.recrad(spice.spkpos(str(target_id), t, 'J2000', 'CN', S.CENTER)[0])
        return ra, de
    (a0, d0), (a1, d1) = radec(et - dt), radec(et + dt)
    return ((a1 - a0 + math.pi) % (2 * math.pi) - math.pi) * math.cos(0.5 * (d0 + d1)), d1 - d0


def across_sigma_km(target_id, et, perr, star_mas, d_km):
    """The path's 1 sigma ACROSS its track (km at the target): the target's error ellipse (perr: smaa/smia/pa in mas,
    Horizons or NIMA) plus the star's circle (star_mas), perpendicular to the target's motion on the sky. Horizons'
    RSS is the whole ellipse (sqrt(a^2 + b^2)), mostly along the track, which only shifts the time. None without an
    ellipse (then the RSS is used).

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    et: float, ET (TDB seconds past J2000)
    perr: dict (path_error's: smaa_mas, smia_mas, pa_deg) or None
    star_mas: float, mas, the star's 1-sigma position error (0: the asteroid alone)
    d_km: float, km, the target's distance
    Returns: float km, or None
    """
    if not perr or perr.get("smaa_mas") is None or perr.get("smia_mas") is None:
        return None
    from pysyzygos import ellipses
    c = ellipses.add(ellipses.cov(float(perr["smaa_mas"]), float(perr["smia_mas"]), float(perr.get("pa_deg") or 0.0)),
                     ellipses.cov(float(star_mas or 0.0), float(star_mas or 0.0), 0.0))
    x = ellipses.across_track(c, *motion_on_sky(target_id, et))
    return None if x is None else x * d_km * math.pi / MAS_PER_PI


def compare_orbits(target_id, et, utc, star_dir, perr_jpl, r_km):
    """The other orbit (JPL's or NIMA's, targetorbits.other_orbit) against the prediction's at the event: how far its
    shadow lies across the track and in time, both orbits' own 1-sigma there, and whether they disagree (more apart
    than their combined 1 sigma, across or in time). Record fields; {} when the target has no other orbit.

    target_id: str, the target's SPICE name
    et: float, ET (TDB seconds past J2000), the event
    utc: str, ISO UTC of the event
    star_dir: (3,) float, J2000 unit vector toward the star
    perr_jpl: dict or None, JPL Horizons' path_error (smaa/smia/pa mas, sigma3_km)
    r_km: float, km, the shadow radius
    Returns: dict (orbit_alt, orbit_alt_across_km, orbit_alt_dt_s, orbit_alt_sigma_km, orbit_alt_sigma_s,
        orbit_alt_flag, orbit_alt_line) or {}
    """
    from pysyzygos import nima
    from pysyzygos.searchstate import ORBIT_ALT
    from pysyzygos.targetorbits import other_orbit, orbit_difference, alt_line_wanted
    a = ORBIT_ALT.get(str(target_id))
    if not a:
        return {}
    state = lambda: np.asarray(spice.spkezr(str(target_id), et, 'J2000', 'CN', S.CENTER)[0], float)
    p0 = state()
    with other_orbit(target_id) as label:
        p1 = state()
    diff = orbit_difference(p1[:3] - p0[:3], p0[3:], star_dir)
    if diff is None:
        return {}
    d_km = float(np.linalg.norm(p0[:3]))
    nu = NIMA_USED.get(str(target_id))
    pe_n = nima.path_error((nu or {}).get("det") or a.get("det") or {}, utc, d_km)
    acr, alo = [], []                                         # each orbit's 1 sigma across and along the track
    for pe in (pe_n, perr_jpl):
        if not pe or not pe.get("sigma3_km"):
            continue
        rss = float(pe["sigma3_km"]) / 3.0
        x = across_sigma_km(target_id, et, pe, 0.0, d_km) or rss
        acr.append(x)
        alo.append(math.sqrt(max(rss * rss - x * x, 0.0)))
    s_km = math.hypot(*acr) if len(acr) == 2 else float("nan")
    s_s = math.hypot(*alo) / diff["speed_kms"] if len(alo) == 2 else float("nan")
    off = (math.isfinite(s_km) and abs(diff["across_km"]) > s_km) or (math.isfinite(s_s) and abs(diff["dt_s"]) > s_s)
    return dict(orbit_alt=label, orbit_alt_across_km=round(diff["across_km"], 3), orbit_alt_dt_s=round(diff["dt_s"], 3),
                orbit_alt_sigma_km=round(s_km, 3), orbit_alt_sigma_s=round(s_s, 3),
                orbit_alt_flag="disagree" if off else "", orbit_alt_line=bool(alt_line_wanted(diff["across_km"], r_km)))


def target_sigma1_km(target_id, et):
    """The target's 1-sigma path uncertainty (km at the target) at et, for the reach: NIMA's table on a NIMA orbit,
    the rough per-body value for planets and moons, else JPL Horizons (one query), else the default.

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    et: float, ET (TDB seconds past J2000)
    Returns: float, km (1 sigma across the track where an ellipse is known, else RSS / 3)
    """
    from pysyzygos import nima
    utc = spice.et2utc(et, "ISOC", 0)
    if bodies.is_body(target_id):
        return float(bodies.sigma3_km(target_id)) / 3.0
    d_km = float(np.linalg.norm(spice.spkpos(str(target_id), et, 'J2000', 'CN', S.CENTER)[0]))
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
    return acr or ((pe or {}).get("sigma3_km") or S.config.default_sigma3_km) / 3.0


def reach_widening(target_id, size, et0, et1):
    """Pass 1, per target: how much wider than r + reach the corridor must be for the reach from the n-sigma limit
    (reach.py; every target when n > 0). Fills REACH[target]; 0 when the rule does not apply.
    The corridor allows for the asteroid's sigma (at the window's middle, + 20 %) and a star of up to STAR_CAP_MAS;
    each candidate then gets its own star's uncertainty (handle_star). Once per target and run (windows mode asks
    per window).

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    size: dict of targetinfo.get_asteroid_size (not used for the width)
    et0, et1: float, ET (TDB seconds past J2000), the window
    Returns: float, km
    """
    if str(target_id) in REACH:
        return REACH[str(target_id)].get("widening_km", 0.0)
    n = reach_n()
    REACH[str(target_id)] = dict(n=n, used=False, ast_sigma1_km=0.0, dist_km=0.0, widening_km=0.0)
    if S.EARTH or not reach.applies(n):
        return 0.0
    et = 0.5 * (et0 + et1)
    try:
        s1 = 1.2 * target_sigma1_km(target_id, et)
        d_km = float(np.linalg.norm(spice.spkpos(str(target_id), et, 'J2000', 'CN', S.CENTER)[0]))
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
    print(f"{target_id}: reach {S.config.max_shadow_dist:g} km from the {n}-sigma limit (asteroid 1 sigma ~{s1 / 1.2:.0f} km): "
          f"corridor {w:.0f} km wider")
    return w


def reach_for(target_id, row, et):
    """The reach for one candidate (km beyond the shadow's edge): the plain reach, + n x the path's 1 sigma
    (asteroid and this star) for targets the n-sigma rule applies to.

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    row: a candidate's catalog row (namedtuple: star_kind, ruwe, pos_err, pm_err, source_id)
    et: float, ET (TDB seconds past J2000) of the candidate
    Returns: float, km (config max_shadow_dist + n sigma)
    """
    rw = REACH.get(str(target_id))
    if not rw or not rw["used"]:
        return float(S.config.max_shadow_dist)
    s_mas = gaia_local.star_sigma_mas(int(getattr(row, "star_kind", 0) or 0), getattr(row, "ruwe", None),
                                      getattr(row, "pos_err", None), getattr(row, "pm_err", None),
                                      2000.0 + et / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
    s_mas = with_nss_sigma(s_mas, row, et)
    s_km = (s_mas or 0.0) * rw["dist_km"] * np.pi / MAS_PER_PI
    return float(S.config.max_shadow_dist) + reach.widening_km(rw["n"], float(np.hypot(rw["ast_sigma1_km"], s_km)),
                                                             reach.cap_for(rw.get("far"), rw.get("group")))


def _sigma_warning(perrs, why):
    """Run warning: where the path uncertainties of hits without a fresh Horizons answer came from.

    perrs: list of dict(sigma3_km km, smaa_mas, smia_mas mas, pa_deg deg (None without an ellipse)[, from str])
        or None (the default)
    why: str, why Horizons was not asked or gave none
    Returns: None (WARNINGS['path_error'] set)
    """
    n_cache = sum(1 for p in perrs if p and str(p.get("from", "")).startswith("cache"))
    n_table = sum(1 for p in perrs if p and p.get("from") == "table")
    n_def = sum(1 for p in perrs if not p)
    parts = ([f"{n_cache} from cached Horizons values (nearest day within {SIGMA_NEAR_DAYS:g} d)"] if n_cache else []) \
        + ([f"{n_table} from the sigma table (no ellipse)"] if n_table else []) \
        + ([f"{n_def} default ({S.config.default_sigma3_km:g} km 3-sigma)"] if n_def else [])
    text = f"path uncertainty of {len(perrs)} hit(s) without JPL Horizons ({why}): " + ", ".join(parts)
    print(f"path uncertainties: {text}", flush=True)
    WARNINGS["path_error"] = text


def with_nss_sigma(s_mas, row, et):
    """The star's position uncertainty (mas) with its non-single-star motion added (nssorbits: an orbit's phase, an
    acceleration not extrapolated); unchanged where the catalog has none.

    s_mas: float or None, mas, the star's 1-sigma position error
    row: the candidate's catalog row (source_id)
    et: float, ET (TDB seconds past J2000)
    Returns: float (mas) or s_mas unchanged
    """
    sid = getattr(row, "source_id", None)
    if sid is None or not nssorbits.active():
        return s_mas
    extra = float(nssorbits.sigma_mas([int(sid)], 2000.0 + et / 31557600.0)[0])
    return float(np.hypot(s_mas or 0.0, extra)) if extra > 0 else s_mas


def nss_text(row, et):
    """A short text of the star's non-single-star solution (nssorbits.describe), '' without one.

    row: the candidate's catalog row (source_id)
    et: float, ET (TDB seconds past J2000)
    Returns: str
    """
    sid = getattr(row, "source_id", None)
    return nssorbits.describe(int(sid), 2000.0 + et / 31557600.0) if sid is not None and nssorbits.active() else ""
