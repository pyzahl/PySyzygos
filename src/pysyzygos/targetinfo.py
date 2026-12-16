"""targetinfo.py - names, sizes, orbit class and brightness of the targets (JPL SBDB, occultation archive, Gaia DR4)
(from search.py; split 2026-12-15).

Import-safe: the run state (config, the observer, warnings) is in searchstate.py, set by search.py.
"""
import functools
import re
import time

import numpy as np
import requests
import spiceypy as spice

from pysyzygos import bodies, components, sbdb as sbdb_cache, urls as U
from pysyzygos.constants import AU_KM   # (constants.py)
from pysyzygos.constants import OCC_MIN_QUALITY   # (constants.py)
from pysyzygos.searchstate import SIZE_OVERRIDES, run_note

from pysyzygos import searchstate as S


def get_asteroid_name(spk_id):
    """Full name ("218001 (2001 XQ72)") from the SBDB size cache (fetched and cached if missing); the number if SBDB
    cannot be reached. Accepts the asteroid number or its SPK id (20000000 + number), an unnumbered one's provisional
    designation ('2026 ED138'); a major body: its name.

    spk_id: str or int, the target (number, SPK id 20000000 + n, designation, body or binary component)
    Returns: str
    """
    if bodies.is_body(spk_id):
        return bodies.name(spk_id)
    if components.is_component(spk_id):                   # a binary's body: JPL's name of it
        b = next((x for x in components.available(components.system(spk_id), S.config.cache_path)
                  if x["kind"] == components.kind_of(spk_id)), None)
        return (b or {}).get("name") or f"({components.system(spk_id)}) {components.kind_of(spk_id)}"
    if not str(spk_id).strip().isdigit():
        n = str(spk_id).strip()
        return ((sbdb_phys(n) or {}).get("_fullname") or "").strip() or f"({n})"
    n = int(spk_id)
    n = n - 20000000 if n >= 20000000 else n
    phys = sbdb_phys(n)
    return ((phys or {}).get("_fullname") or "").strip() or f"({n})"


def sbdb_phys(target_id, timeout=30):
    """Raw SBDB physical parameters {name: {value, sigma, ref, ...}} plus '_fullname', from the shared cache
    (sbdb.py; also filled by pick.py) or the SBDB API. Returns None if SBDB cannot be reached and
    nothing is cached (failures are not cached).

    target_id: str or int, asteroid number or designation
    timeout: float, s, for the SBDB answer
    Returns: dict or None
    """
    n = str(target_id).strip()
    hit, fresh = sbdb_cache.get(n, S.config.cache_path, getattr(S.config, "sbdb_max_age_days", 30))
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
    sbdb_cache.put({n: entry}, S.config.cache_path)
    return entry["phys"]


# Size bounds: r_km is the nominal radius; r_min_km / r_max_km are about +/-3 sigma, or the albedo range for H-only
# objects, widened by the tri-axial extent if given. They reflect size uncertainty only, not ephemeris uncertainty.

# Sizes, best source first (2026-12-11, user: "use the best we can from all sources"): your SIZE_OVERRIDES; the
# occultation archive (Occult's add-on when installed, else the PDS extract): the shape-model diameter scaled by
# occultations, then the best profile of quality 3+ (equivalent diameter of its ellipse); SBDB's diameter (NEOWISE,
# AKARI, IRAS, ...); Occult's diameter compilation (add-on); H with SBDB's albedo, Gaia DR4's taxonomy albedo
# (gaiasso.py), else 0.14. Gaia DR4's elongation (b/a) widens the size range for every source.
def _occultation_size(n):
    """(D, sigma, r_min, r_max, source) from the occultation archive, or None.

    n: str, the asteroid number
    Returns: (D float km, sigma float km, r_min float km or None, r_max float km or None, source str) or None
    """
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
    """Widen r_min/r_max by Gaia DR4's elongation b/a (a prolate body of the nominal radius' volume).

    out: dict, a size (get_asteroid_size's), changed in place
    n: str, the asteroid number
    Returns: dict(r_km, r_min_km, r_max_km float km, source str, H, G float or None) (out)
    """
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
    """Return dict(r_km, r_min_km, r_max_km, source, H, G), or None if nothing usable.

    target_id: str or int, asteroid number or designation
    timeout: float, s, for the SBDB answer
    Returns: dict(r_km, r_min_km, r_max_km float km, source str, H, G float or None), or None
    """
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


def _phys_fresh(n, age):
    """A cached SBDB entry recent enough and with the orbit class (older entries lack it: fetched once more).

    n: str, the asteroid
    age: float, days, the largest age
    Returns: bool
    """
    hit, fresh = sbdb_cache.get(n, S.config.cache_path, age)
    return fresh and "_class" in hit["phys"]


def asteroid_class(target_id):
    """(code, name) of the asteroid's JPL orbit class (MBA, TJN, APO, TNO, ...; '' if unknown, a planet or moon).

    target_id: str, the target (a binary's body: its system's class)
    Returns: (code str, name str)
    """
    if bodies.is_body(target_id):
        return "", ""
    c = ((sbdb_phys(components.system(target_id)) or {}).get("_class")) or {}
    return c.get("value", ""), c.get("title", "")


def prefetch_sizes(targets, workers=4):
    """Fetch the SBDB data of the targets whose cached copy is missing or stale, several at a time (network only:
    threads); the cache file is then written once, here in the calling thread. sbdb_phys finds them afterwards.

    targets: iterable of str, the run's targets (planets and moons left out)
    workers: int, parallel requests
    Returns: int, entries fetched
    """
    from concurrent.futures import ThreadPoolExecutor
    age = getattr(S.config, "sbdb_max_age_days", 30)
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
        sbdb_cache.put(got, S.config.cache_path)
    print(f"sizes: {len(got)} of {len(todo)} from JPL SBDB in {time.time() - t0:.1f} s ({workers} at a time)")
    return len(got)


def apparent_mag_HG(et, target, H, G=0.15):
    """The target's apparent V magnitude by the H-G system (light time 'LT' from the observer's body).

    et: float, ET (TDB seconds past J2000)
    target: str, the target's SPICE name
    H: float, absolute magnitude
    G: float, slope parameter
    Returns: float, V mag
    """
    ast_from_earth, _ = spice.spkpos(target, et, 'J2000', 'LT', S.CENTER)
    ast_from_sun, _   = spice.spkpos(target, et, 'J2000', 'LT', 'SUN')
    delta = np.linalg.norm(ast_from_earth) / AU_KM
    r     = np.linalg.norm(ast_from_sun) / AU_KM
    alpha = spice.vsep(ast_from_sun, ast_from_earth)      # phase angle at the asteroid, rad
    t = np.tan(alpha / 2)
    phi1, phi2 = np.exp(-3.33 * t**0.63), np.exp(-1.87 * t**1.22)
    return H + 5*np.log10(r * delta) - 2.5*np.log10((1 - G)*phi1 + G*phi2)
