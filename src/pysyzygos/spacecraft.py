"""spacecraft.py - an observer in space (site key body "space"): a spacecraft by its JPL Horizons id, or a position
and velocity of your own around a central body, as an ephemeris (SPK) every search can use.

    site = dict(body="space", spacecraft="JWST")                         # a preset (PRESETS) or a Horizons id ("-170")
    site = dict(body="space", orbit=dict(center="EARTH", epoch="2026-12-14T00:00:00",
                r_km=[1.5e6, 0, 0], v_kms=[0, 0.3, 0], propagate="two-body"))   # or "linear" (constant velocity)

`load(spice, site, et0, et1, cache_dir)` builds (once, cached) a type-13 SPK of the observer for the window and gives
it a SPICE name (kernels.body_alias), so spkpos/spkcpo take it like a planet: the observer's position, light times
from it, the star's parallax and light deflection seen from it.

Horizons: VECTORS of the spacecraft relative to its center (the Earth for Earth orbiters and L2 telescopes, else the
Sun), sampled at the preset's step (Hubble: 1 min, its orbit takes 95 min), in pieces below Horizons' line limit.
Own orbit: J2000 position and velocity (km, km/s) relative to the center at the epoch (UTC), propagated two-body
with the center's GM (pck/de440 constants: SPICE prop2b) or along a straight line, sampled every STEP_S.

How far to trust it (Horizons' own words, read with each download: `trajectory_info`): Hubble's trajectory is a chain
of public two-line elements (JSpOC TLEs), reliable "days" ahead (air drag); Webb's is Goddard's definitive
(as-flown) solution up to about a week ago, then a 28-day prediction without burns, then the 5-year schedule; Lucy,
Psyche, New Horizons: the navigation fit up to a date, then the planned trajectory with its maneuvers. The kind of
each event's position goes into its record (observer_ephem) and, beyond the measured part, into the run's Warnings.
A window reaching past the measured part is fetched again after OBSERVER_MAX_AGE_DAYS (offline runs never fetch).

Visibility from space (observer.Space.visible): the star at least sun_elong_min (and at most sun_elong_max) from the
Sun (the instrument's solar exclusion: Hubble 50 deg, Webb 85-135 deg), and not behind the Earth, the Moon or the
center body (angular radius + EARTH_LIMB_DEG for the Earth's atmosphere).

Import-safe: SPICE is passed in.
"""
import math
import os
import tempfile

import numpy as np

# name: (Horizons id, center (NAIF id), sample step (min), Sun elongation limits (deg), full name)
PRESETS = {
    "HST": ("-48", 399, 1, (50.0, 180.0), "Hubble Space Telescope"),
    "JWST": ("-170", 399, 30, (85.0, 135.0), "James Webb Space Telescope"),
    "EUCLID": ("-680", 399, 30, (87.0, 110.0), "Euclid"),
    "GAIA": ("-139479", 399, 30, (0.0, 180.0), "Gaia"),
    "TESS": ("-95", 399, 10, (54.0, 180.0), "TESS"),
    "LUCY": ("-49", 10, 60, (0.0, 180.0), "Lucy"),
    "PSYCHE": ("-255", 10, 60, (0.0, 180.0), "Psyche"),
    "NEW HORIZONS": ("-98", 10, 120, (0.0, 180.0), "New Horizons"),
}
CUSTOM_ID = -999001                       # NAIF id of an own orbit (negative: no clash with asteroid numbers)
STEP_S = 60.0                             # own orbit: sample step
HORIZONS_MAX_ROWS = 60000                 # rows per Horizons request (its limit is ~90,000 lines)
from pysyzygos.constants import BODY_KERNEL_PAD_DAYS as PAD_DAYS, SPACE_LIMB_PAD_DEG as EARTH_LIMB_DEG   # (constants.py)


def preset(site):
    """(Horizons id, center id, step min, (elong min, max), name) of the site's spacecraft, or None (own orbit).

    site: dict, a sites.py entry with body 'space' (spacecraft: preset name or Horizons id; or orbit dict)
    Returns: (horizons_id str, center_id int, step_min int, (elong_min, elong_max) floats deg, name str) or None
    """
    sc = str(site.get("spacecraft") or "").strip()
    if not sc:
        return None
    p = PRESETS.get(sc.upper())
    if p:
        return p
    return (sc, 399, int(site.get("step_min") or 10), (float(site.get("sun_elong_min", 0.0)),
                                                       float(site.get("sun_elong_max", 180.0))), sc)


def describe(site):
    """A short text of the site's observer: the spacecraft and its Horizons id, or the own orbit.

    site: dict, a sites.py entry with body 'space' (spacecraft: preset name or Horizons id; or orbit dict)
    Returns: str
    """
    p = preset(site)
    if p:
        return f"{p[4]} (Horizons {p[0]})"
    o = site.get("orbit") or {}
    return (f"own orbit around {o.get('center', 'EARTH')} ({o.get('propagate', 'two-body')}, epoch "
            f"{o.get('epoch', '?')})")


def elong_limits(site):
    """(min, max) Sun elongation (deg) for the site: its own keys, else the preset's, else 0..180.

    site: dict, a sites.py entry with body 'space' (spacecraft: preset name or Horizons id; or orbit dict)
    Returns: (min, max) floats, deg
    """
    p = preset(site)
    lo, hi = p[3] if p else (0.0, 180.0)
    return float(site.get("sun_elong_min", lo)), float(site.get("sun_elong_max", hi))


# ------------------------------------------------------------------------------------------- the trajectory record
MONTHS = {m: i + 1 for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                                          "Nov", "Dec"))}


def _date(text):
    """'2026-Dec-07 00:01' or '2026-Nov-22' -> '2026-12-07T00:01:00' (None if not a date).

    text: str
    Returns: str ISO or None
    """
    import re
    m = re.match(r"(\d{4})-([A-Z][a-z]{2})-(\d{1,2})(?:\s+(\d\d):(\d\d))?", text.strip())
    if not m or m[2] not in MONTHS:
        return None
    return f"{m[1]}-{MONTHS[m[2]]:02d}-{int(m[3]):02d}T{m[4] or '00'}:{m[5] or '00'}:00"


def parse_record(text, fetched):
    """The trajectory part of a Horizons object record -> dict(kind, measured_to (ISO or None), source, files):
    kind 'tle' (two-line elements: measured to the fetch day, reliable days ahead), 'navigation' (a definitive or
    fitted solution to measured_to, then prediction/plan), 'unknown' (the record does not say).

    text: str, Horizons' answer to the object record (OBJ_DATA)
    fetched: str, ISO UTC of the request
    Returns: dict(kind, measured_to, source, files)
    """
    import re
    files = []
    for ln in text.splitlines():
        m = re.match(r"\s*(\S+)\s+(\d{4}-[A-Z][a-z]{2}-\d{1,2}(?:\s+\d\d:\d\d)?)\s+"
                     r"(\d{4}-[A-Z][a-z]{2}-\d{1,2}(?:\s+\d\d:\d\d)?)\s*$", ln)
        if m:
            files.append((m[1], _date(m[2]), _date(m[3])))
    low = text.lower()
    if "two-line" in low or " tle" in low:
        return dict(kind="tle", measured_to=fetched, files=files,
                    source="public two-line elements (JSpOC TLEs): reliable only days ahead")
    defin = [f for f in files if re.search(r"defin|recon|as-flown", f[0], re.I)]
    if defin:
        return dict(kind="navigation", measured_to=max(f[2] for f in defin), files=files,
                    source="definitive (as-flown) solution, then prediction / planned schedule")
    m = re.search(r"(?:fit|data|tracking)[^.\n]{0,40}?(?:through|used is)\s+(\d{4}-[A-Z][a-z]{2}-\d{1,2})",
                  text, re.I)                    # TESS: "Last tracking data used is 2026-Dec-07, predicts thereafter."
    if m:
        return dict(kind="navigation", measured_to=_date(m[1]), files=files,
                    source="navigation fit, then prediction / the flight plan with its maneuvers")
    return dict(kind="unknown", measured_to=None, files=files,
                source="Horizons' record does not say how far it is measured (a plan or a reference trajectory)")


def trajectory_info(naif):
    """Horizons' object record of a spacecraft, parsed (parse_record); {} when Horizons cannot be asked.

    naif: str or int, the spacecraft's Horizons id
    Returns: dict (parse_record's + fetched) or {}
    """
    import datetime as dt
    import requests
    from pysyzygos import urls as U
    try:
        r = requests.get(U.URL_JPL_HORIZONS_API, params=dict(format="text", COMMAND=f"'{naif}'", OBJ_DATA="YES",
                                                             MAKE_EPHEM="NO"), timeout=60)
        r.raise_for_status()
    except Exception:
        return {}
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return dict(parse_record(r.text, now), fetched=now)


def quality(spice, info, et):
    """(kind, days beyond the measured part) of the observer's position at et: 'measured', 'prediction' (TLE or a
    navigation prediction/plan), 'own' (an own orbit), 'unknown'.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    info: dict of trajectory_info / parse_record (kind, measured_to, source, files, fetched)
    et: float, ET (TDB seconds past J2000)
    Returns: (kind str, days ahead float or None)
    """
    if not info:
        return "unknown", None
    if info.get("kind") == "own":
        return "own", None
    to = info.get("measured_to")
    if not to:
        return "unknown", None
    ahead = (et - spice.str2et(to.replace("T", " ") + " UTC")) / 86400.0
    return ("measured", ahead) if ahead <= 0 else ("prediction", ahead)


def describe_quality(name, info, kind, ahead):
    """One line for the run's Warnings (None when measured or an own orbit).

    name: str, the observer's name
    info: dict of trajectory_info / parse_record (kind, measured_to, source, files, fetched)
    kind: str, quality()'s kind
    ahead: float or None, days beyond the measured part
    Returns: str or None
    """
    if kind in ("measured", "own"):
        return None
    if kind == "unknown":
        return (f"{name}: {info.get('source') or 'no trajectory record'}: positions of a reference trajectory, "
                f"how far measured is unknown")
    days = f"{ahead:.1f} days" if ahead < 10 else f"{ahead:.0f} days"
    if info.get("kind") == "tle":
        return f"{name}: TLE prediction {days} beyond the last elements: reliable only days ahead (air drag)"
    return (f"{name}: {days} beyond the measured trajectory (to {str(info.get('measured_to'))[:10]}): a prediction "
            f"or the mission's plan; a maneuver not in it moves the observer")


def _write_spk(spice, path, naif, center, ets, states, title):
    """Write states as a type-13 (Hermite) SPK.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    path: str, the .bsp written (replaced)
    naif: int, the body id written
    center: int, the center's NAIF id
    ets: (n,) float, ET, increasing
    states: (n, 6) float, km and km/s, J2000 relative to center
    title: str, the file's internal name
    Returns: None
    """
    fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=os.path.dirname(path) or ".", suffix=".bsp")
    os.close(fd)
    os.remove(tmp)                                                   # spkopn wants a new file
    h = spice.spkopn(tmp, "PySyzygos observer", 0)
    spice.spkw13(h, int(naif), int(center), "J2000", float(ets[0]), float(ets[-1]), title[:40], 7, len(ets),
                 np.asarray(states, float), np.asarray(ets, float))
    spice.spkcls(h)
    os.replace(tmp, path)


def _horizons(naif, center, et0, et1, step_min, spice):
    """(ets, states) from Horizons in pieces below HORIZONS_MAX_ROWS.

    naif: str or int, the spacecraft's Horizons id
    center: int, the center's NAIF id (399 Earth, 10 Sun)
    et0, et1: float, ET (TDB seconds past J2000), the span
    step_min: int, minutes between states
    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    Returns: (ets (n,) float ET, states (n, 6) float km, km/s)
    """
    from pysyzygos import bodies
    span = HORIZONS_MAX_ROWS * step_min * 60.0
    ets, sts = [], []
    t = et0
    while t < et1:
        t_end = min(et1, t + span)
        e, s = bodies._horizons_states(naif, center, spice.et2utc(t, "ISOC", 0).replace("T", " "),
                                       spice.et2utc(t_end, "ISOC", 0).replace("T", " "), step_min=step_min)
        keep = e > (ets[-1][-1] if ets else -np.inf)
        ets.append(e[keep])
        sts.append(s[keep])
        t = t_end
    return np.concatenate(ets), np.concatenate(sts)


# Math: SC.1 (slide SC): an own orbit, two-body around the center (prop2b) or a straight line.
def own_states(spice, orbit, ets):
    """J2000 states (km, km/s) relative to the orbit's center at the times ets.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    orbit: dict(center SPICE name, epoch ISO UTC, r_km [x, y, z] km, v_kms [vx, vy, vz] km/s (J2000), propagate
        'two-body' | 'linear'[, gm_km3_s2])
    ets: (n,) float, ET
    Returns: (n, 6) float, km and km/s
    """
    t0 = spice.str2et(str(orbit["epoch"]).replace("T", " ") + " UTC")
    s0 = np.array(list(orbit["r_km"]) + list(orbit["v_kms"]), float)
    if str(orbit.get("propagate", "two-body")).lower() == "linear":
        return np.array([np.concatenate((s0[:3] + s0[3:] * (t - t0), s0[3:])) for t in ets])
    from pysyzygos.constants import GM_KM3_S2
    c = str(orbit.get("center", "EARTH")).upper()
    try:                                                # the loaded constants, else DE440's (constants.py)
        gm = float(spice.bodvcd(spice.bodn2c(c), "GM", 1)[1][0])
    except Exception:
        gm = float(orbit.get("gm_km3_s2") or GM_KM3_S2[c])
    return np.array([spice.prop2b(gm, s0, float(t - t0)) for t in ets])


LAST = {}                                 # the last load: info (trajectory record), alias, name, note (a fallback)


def _stale(spice, path, info, t1):
    """A cached Horizons ephemeris to fetch again: older than OBSERVER_MAX_AGE_DAYS and the window reaches beyond
    the measured part (the prediction may have changed), or no record of how far it is measured.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    path: str, the cached ephemeris
    info: dict of trajectory_info / parse_record (kind, measured_to, source, files, fetched) (or {})
    t1: float, ET (TDB seconds past J2000), the window's end
    Returns: bool
    """
    import time
    from pysyzygos.constants import OBSERVER_MAX_AGE_DAYS
    if (time.time() - os.path.getmtime(path)) / 86400.0 < OBSERVER_MAX_AGE_DAYS:
        return False
    to = (info or {}).get("measured_to")
    return not to or t1 > spice.str2et(to.replace("T", " ") + " UTC")


def load(spice, site, et0, et1, cache_dir, log=print, fetch=True):
    """Build (cached) and load the observer's SPK for [et0, et1] +/- PAD_DAYS; returns its SPICE name (alias).
    fetch False (offline): a cached file of any age, never Horizons. LAST: its trajectory record (quality).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    site: dict, a sites.py entry with body 'space' (spacecraft: preset name or Horizons id; or orbit dict)
    et0, et1: float, ET (TDB seconds past J2000), the window
    cache_dir: str, the cache folder
    log: callable(str), progress lines
    fetch: bool, may ask JPL Horizons
    Returns: str, the SPICE name (alias 'OBSERVER <NAME>'); raises when no ephemeris can be had
    """
    import json
    from pysyzygos import kernels as K
    t0, t1 = et0 - PAD_DAYS * 86400.0, et1 + PAD_DAYS * 86400.0
    note = ""
    p = preset(site)
    if p:
        naif, center, step, _, name = p
        d0, d1 = spice.et2utc(t0, "ISOC", 0)[:10], spice.et2utc(t1, "ISOC", 0)[:10]
        path = os.path.join(cache_dir, f"PySyzygos_observer_{naif}_{center}_{d0}_{d1}_{step}m.bsp")
        info_path = path[:-4] + ".json"
        info = json.load(open(info_path, encoding="utf-8")) if os.path.isfile(info_path) else {}
        old = os.path.isfile(path)
        new = not old
        if fetch and old and _stale(spice, path, info, t1):
            log(f"observer {name}: the cached trajectory is older than a day and the window reaches beyond its "
                f"measured part: asking Horizons again")
            new = True
        if new:
            if not fetch:
                raise RuntimeError(f"no cached ephemeris of {name} for {d0} .. {d1} (offline)")
            log(f"observer {name}: Horizons vectors {d0} .. {d1}, every {step} min ...")
            try:
                ets, states = _horizons(naif, center, spice.str2et(d0), spice.str2et(d1) + 86400.0, step, spice)
                _write_spk(spice, path, naif, center, ets, states, f"{name} from JPL Horizons")
            except Exception as ex:
                if not old:
                    raise
                import time
                new = False                                # no answer: the cached one, said in the run's Warnings
                note = (f"{name}: JPL Horizons gave no new trajectory ({str(ex)[:80]}): the cached one of "
                        f"{time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(path)))} is used")
                log(f"WARNING: {note}")
        if (new or not info) and fetch:                  # its record (also for a file cached without one)
            info = trajectory_info(naif)
            with open(info_path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(info, f, indent=1)
            os.replace(info_path + ".tmp", info_path)
            if info:
                log(f"observer {name}: {info.get('source')}"
                    + (f"; measured to {info['measured_to'][:10]}" if info.get("measured_to") else ""))
        alias = f"OBSERVER {name.upper()}"
    else:
        o = site.get("orbit") or {}
        naif, center = int(o.get("naif", CUSTOM_ID)), spice.bodn2c(str(o.get("center", "EARTH")).upper())
        ets = np.arange(t0, t1 + STEP_S, STEP_S)
        import hashlib
        key = hashlib.sha1(repr((sorted(o.items()), round(t0), round(t1))).encode()).hexdigest()[:12]
        path = os.path.join(cache_dir, f"PySyzygos_observer_own_{key}.bsp")
        if not os.path.isfile(path):
            log(f"observer: own orbit around {o.get('center', 'EARTH')} ({o.get('propagate', 'two-body')}), "
                f"{len(ets)} states")
            _write_spk(spice, path, naif, center, ets, own_states(spice, o, ets), "PySyzygos own orbit")
        alias, name, info = "OBSERVER OWN ORBIT", "own orbit", dict(kind="own", source="own orbit")
    spice.furnsh(path)
    K.body_alias(spice, alias, int(naif))
    LAST.update(info=info, alias=alias, name=name, note=note)
    return alias


def center_body(site):
    """SPICE name of the body the observer is near (blocks the view): the preset's/orbit's center.

    site: dict, a sites.py entry with body 'space' (spacecraft: preset name or Horizons id; or orbit dict)
    Returns: str, SPICE name
    """
    p = preset(site)
    if p:
        return {399: "EARTH", 10: "SUN"}.get(p[1], "EARTH")
    return str((site.get("orbit") or {}).get("center", "EARTH")).upper()
