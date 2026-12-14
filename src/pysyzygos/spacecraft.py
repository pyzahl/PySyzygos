"""spacecraft.py - an observer in space (site key body "space"): a spacecraft by its JPL Horizons id, or a position
and velocity of your own around a central body, as an ephemeris (SPK) every search can use.

    site = dict(body="space", spacecraft="JWST")                         # a preset (PRESETS) or a Horizons id ("-170")
    site = dict(body="space", orbit=dict(center="EARTH", epoch="2026-12-14T00:00:00",
                r_km=[1.5e6, 0, 0], v_kms=[0, 0.3, 0], propagate="two-body"))   # or "linear" (constant velocity)

`load(spice, site, et0, et1, cache_dir)` builds (once, cached) a type-13 SPK of the observer for the window and gives
it a SPICE name (kernels.body_alias), so spkpos/spkcpo take it like a planet: the observer's position, light times
from it, the star's parallax and light deflection seen from it.

Horizons: VECTORS of the spacecraft relative to its centre (the Earth for Earth orbiters and L2 telescopes, else the
Sun), sampled at the preset's step (Hubble: 1 min, its orbit takes 95 min), in pieces below Horizons' line limit.
Own orbit: J2000 position and velocity (km, km/s) relative to the centre at the epoch (UTC), propagated two-body
with the centre's GM (pck/de440 constants: SPICE prop2b) or along a straight line, sampled every STEP_S.

Visibility from space (observer.Space.visible): the star at least sun_elong_min (and at most sun_elong_max) from the
Sun (the instrument's solar exclusion: Hubble 50 deg, Webb 85-135 deg), and not behind the Earth, the Moon or the
centre body (angular radius + EARTH_LIMB_DEG for the Earth's atmosphere).

Import-safe: SPICE is passed in.
"""
import math
import os
import tempfile

import numpy as np

# name: (Horizons id, centre (NAIF id), sample step (min), Sun elongation limits (deg), full name)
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
    """(Horizons id, centre id, step min, (elong min, max), name) of the site's spacecraft, or None (own orbit)."""
    sc = str(site.get("spacecraft") or "").strip()
    if not sc:
        return None
    p = PRESETS.get(sc.upper())
    if p:
        return p
    return (sc, 399, int(site.get("step_min") or 10), (float(site.get("sun_elong_min", 0.0)),
                                                       float(site.get("sun_elong_max", 180.0))), sc)


def describe(site):
    p = preset(site)
    if p:
        return f"{p[4]} (Horizons {p[0]})"
    o = site.get("orbit") or {}
    return (f"own orbit around {o.get('center', 'EARTH')} ({o.get('propagate', 'two-body')}, epoch "
            f"{o.get('epoch', '?')})")


def elong_limits(site):
    """(min, max) Sun elongation (deg) for the site: its own keys, else the preset's, else 0..180."""
    p = preset(site)
    lo, hi = p[3] if p else (0.0, 180.0)
    return float(site.get("sun_elong_min", lo)), float(site.get("sun_elong_max", hi))


def _write_spk(spice, path, naif, center, ets, states, title):
    fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=os.path.dirname(path) or ".", suffix=".bsp")
    os.close(fd)
    os.remove(tmp)                                                   # spkopn wants a new file
    h = spice.spkopn(tmp, "PySyzygos observer", 0)
    spice.spkw13(h, int(naif), int(center), "J2000", float(ets[0]), float(ets[-1]), title[:40], 7, len(ets),
                 np.asarray(states, float), np.asarray(ets, float))
    spice.spkcls(h)
    os.replace(tmp, path)


def _horizons(naif, center, et0, et1, step_min, spice):
    """(ets, states) from Horizons in pieces below HORIZONS_MAX_ROWS."""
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


# Math: SC.1 (slide SC): an own orbit, two-body around the centre (prop2b) or a straight line.
def own_states(spice, orbit, ets):
    """J2000 states (km, km/s) relative to the orbit's centre at the times ets."""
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


def load(spice, site, et0, et1, cache_dir, log=print):
    """Build (cached) and load the observer's SPK for [et0, et1] +/- PAD_DAYS; returns its SPICE name (alias)."""
    from pysyzygos import kernels as K
    t0, t1 = et0 - PAD_DAYS * 86400.0, et1 + PAD_DAYS * 86400.0
    p = preset(site)
    if p:
        naif, center, step, _, name = p
        d0, d1 = spice.et2utc(t0, "ISOC", 0)[:10], spice.et2utc(t1, "ISOC", 0)[:10]
        path = os.path.join(cache_dir, f"PySyzygos_observer_{naif}_{center}_{d0}_{d1}_{step}m.bsp")
        if not os.path.isfile(path):
            log(f"observer {name}: Horizons vectors {d0} .. {d1}, every {step} min ...")
            ets, states = _horizons(naif, center, spice.str2et(d0), spice.str2et(d1) + 86400.0, step, spice)
            _write_spk(spice, path, naif, center, ets, states, f"{name} from JPL Horizons")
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
        alias = "OBSERVER OWN ORBIT"
    spice.furnsh(path)
    K.body_alias(spice, alias, int(naif))
    return alias


def center_body(site):
    """SPICE name of the body the observer is near (blocks the view): the preset's/orbit's centre."""
    p = preset(site)
    if p:
        return {399: "EARTH", 10: "SUN"}.get(p[1], "EARTH")
    return str((site.get("orbit") or {}).get("center", "EARTH")).upper()
