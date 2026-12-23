from pysyzygos.constants import MAS_PER_PI   # (constants.py)
from pysyzygos.version import __version__
import sys, math, os, time
T_START = time.time()                    # run statistics: start-up time is measured from here
from datetime import datetime
import numpy as np
import pandas as pd

from scipy.optimize import minimize_scalar
import spiceypy as spice
from spiceypy.utils.exceptions import NotFoundError
from astropy import units as u
from astropy.coordinates import EarthLocation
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
EARTH = getattr(config, "search_scope", "site") == "earth" and SITE_BODY == "earth"   # anywhere on Earth (no site, no limits)


from pysyzygos.paths import shadow_path, path_error, write_shadow_kml, site_probability, height_shift_km, \
    ground_scale
from pysyzygos import corridor
from pysyzygos import gaia_local        # the local star catalog; star kinds and sigmas (both search modes)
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
from pysyzygos import screen          # OWC observability formula, extinction
from pysyzygos import searchstate as S
from pysyzygos.searchstate import (WARNINGS, OLD_ORBITS, NOTED, NOTE_TEXT, SKIPPED, _loaded, NIMA_USED, REACH,
                                   OBSERVER_EPHEM, _site, run_note)
from pysyzygos.targetorbits import load_orbit, horizons_up, prefetch_orbits, search_bodies, get_asteroid_ra_dec
from pysyzygos.targetinfo import get_asteroid_name, get_asteroid_size, asteroid_class, prefetch_sizes, apparent_mag_HG
from pysyzygos.pathsigma import (cached_path_error, save_hit_sigmas, prefetch_sigmas, save_sigmas, reach_n,
                                 across_sigma_km, reach_widening, reach_for, _sigma_warning, with_nss_sigma, nss_text, compare_orbits)
from pysyzygos.searchstars import fetch_and_propagate_stars, online_double_check, star_info_check
from pysyzygos.searchmaps import write_hit_maps, site_lle


def _share_state():
    """Hand this process's run state to the helper modules (searchstate.py: S.config, the observer, ...): called
    wherever search.py sets one of them.

    Returns: None
    """
    for k in ("config", "SITE_BODY", "SURFACE", "CENTER", "SPACE", "LOCAL_ONLY", "EARTH", "LOCAL", "DB", "T_START"):
        if k in globals():
            setattr(S, k, globals()[k])


def local_only():
    """Search with local data only (no look-ups at all): env PYSYZYGOS_LOCAL_ONLY (1/0), else config local_only (GUI
    Search tab checkbox: a run override). Orbits, sizes and path uncertainties then come from the caches and the
    offline copies, the star checks from the local catalog and local WDS/VSX copies.

    Returns: bool
    """
    v = (os.environ.get("PYSYZYGOS_LOCAL_ONLY") or "").strip().lower()
    if v:
        return v in ("1", "on", "true", "yes")
    return bool(getattr(config, "local_only", False))


LOCAL_ONLY = local_only()
_share_state()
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


from pysyzygos.kernels import download_kernels, pck_comment_dates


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
# ---- the camera field (site key instrument, spacecams.py; optional extra 'space'): in space only the events whose
# star was on one of the spacecraft camera's detectors while it took an image (as the archive pick)
ARCHIVE = None
if SPACE is not None and (config.site or {}).get("instrument"):
    from pysyzygos import spacecams as _SCAM
    _inst = _SCAM.instrument(config.site["instrument"])
    if _inst["key"] == "TESS" and not _SCAM.available():
        sys.exit(f"Site {config.site_name}: the camera field {_inst['key']} needs tess-point (optional): "
                 f"{_SCAM.INSTALL_HINT}")
    _arch = _SCAM.archive_opt(_inst["key"], spice, ".", et0=_w0, et1=_w1, fetch=not LOCAL_ONLY)
    for _sc in _arch["skipped"]:
        WARNINGS[f"archive_{_sc}"] = (f"{_inst['key']} sector {_sc}: not known to the installed tess-point (update "
                                      "it): its images were left out")
    if not _arch["sectors"]:
        sys.exit(f"Site {config.site_name}: no {_inst['name']} images in the search window "
                 f"({_SCAM.describe(_arch, False)})")
    print(f"* camera field: {_SCAM.describe(_arch, False)}: only events in its images")
    ARCHIVE = _SCAM.archive(_arch)
_share_state()                                    # the observer, for the helper modules


### NOW OCCULT CALC AND STAR+ASTEROID EPH MANAGEMENT

# Math: OB.1, OB.2 (slide OB): the site (WGS84, georec) turned to J2000 by R(t) = pxform.
def observer_j2000(et, obs_geo):
    """The site's position from its body's center, J2000 (km), at et.

    et: float, ET (TDB seconds past J2000)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    Returns: (3,) float, km
    """
    s = _site(obs_geo)
    return spice.pxform(s.frame, 'J2000', et) @ s.itrf

def moon_info(et, star_dir, obs_geo):
    """The Moon at the event: its distance from the star, altitude, illuminated part and age.

    et: float, ET (TDB seconds past J2000)
    star_dir: (3,) float, J2000 direction toward the star
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    Returns: dict(moon_sep_deg, moon_alt_deg deg, moon_illum_pct %, moon_age_deg deg (elongation along the ecliptic))
    """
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


    
    


from pysyzygos.constants import AU_KM   # (constants.py)


# Math: OB.1, OB.2, LT.1, LT.2, FP.1, FP.2 (slides OB, LT, FP): rho with the light time from the
# site (spkcpo 'CN'), the plane axes x, y, z = s, and the offsets xi, eta.
def besselian_offsets(et, star_vector, observer_geo, asteroid_target):
    """Offsets (km) of the shadow axis from the observer on the fundamental plane.
    x points east, y points celestial north; the value is asteroid axis minus observer.

    et: float, ET (TDB seconds past J2000)
    star_vector: (3,) float, J2000 direction toward the star (any length)
    observer_geo: dict(lat, lon rad, alt km[, body]): the observer (as obs_geo)
    asteroid_target: str, the target's SPICE name
    Returns: (x, y): floats, km
    """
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
    """The miss distance (km): |besselian_offsets(...)|.

    *args: besselian_offsets' arguments (et, star_vector, observer_geo, asteroid_target)
    Returns: float, km
    """
    return np.hypot(*besselian_offsets(*args))

def event_context(et, star_dir, target, r_km, m_star, m_ast):
    """Event data as OWC's event page shows it (favorites panel): the target's distance (au) and its motion on the sky
    ("/h, RA x cos Dec and Dec, geocentric), the star's elongation from the Sun, the combined magnitude before the
    event, and the times the shadow is on the Earth (shadow_from_utc / shadow_to_utc: the shadow's centre within one
    Earth radius + the body's radius of the Earth's centre, i.e. any part of the shadow touching the Earth).

    et: float, ET (TDB seconds past J2000) of the event
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    target: str, the target's SPICE name
    r_km: float, km, its radius
    m_star: float, G mag
    m_ast: float or None, V mag of the target
    Returns: dict(dist_au, motion_ra_ash, motion_dec_ash ("/h), sun_elong_deg, m_combined, shadow_from_utc,
        shadow_to_utc str)
    """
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
    events last minutes to hours (asteroids: the closest approach is enough).

    et_ca: float, ET (TDB seconds past J2000) of the closest approach at the site
    miss_km: float, km, the site's distance from the shadow axis then
    r_km: float, km, the body's radius
    speed_kms: float, km/s, the shadow's speed relative to the site
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    target: str, the target's SPICE name
    Returns: (et_D, et_R) floats ET, or None
    """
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
    """Shadow speed, chord, duration and magnitude drop at the site at et (the closest approach).

    et: float, ET (TDB seconds past J2000)
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    target: str, the target's SPICE name
    r_km: float, km, the body's radius
    m_star: float, G mag
    m_ast: float, V mag of the target
    dt: float, s, half the interval for the speed
    Returns: dict(speed_kms km/s, chord_km km, duration_s s, mag_drop mag)
    """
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
    """The site's local vertical (ellipsoid normal) as a J2000 unit vector at et.

    et: float, ET (TDB seconds past J2000)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    Returns: (3,) float
    """
    s = _site(obs_geo)
    return spice.pxform(s.frame, 'J2000', et) @ s.up_itrf

# Math: FP.3 (slide FP): k = ground / plane distance across the track, evaluated halfway between the site and the
# center line (k changes across the track with the star's altitude; at the site alone: 0.45 % off at 100 km).
def ground_distance(et, star_dir, obs_geo, target_id, d_km):
    """k: the site's distance from the center line on the ground is k x d_km (its plane distance at the closest
    approach et). paths.ground_scale at the ground point halfway to the center line (the horizontal direction that
    reduces the plane offset fastest). NaN if the star is too low there.

    et: float, ET (TDB seconds past J2000) of the closest approach
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    d_km: float, km, the plane distance from the center line
    Returns: float k (1 in space), or NaN
    """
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
    """The Sun's geometric altitude (deg) at the site (in space: -90, as 'Sun far below').

    et: float, ET (TDB seconds past J2000)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    Returns: float, deg
    """
    if _site(obs_geo).kind == "space":            # no horizon, no sky brightness: as "Sun far below"
        return -90.0
    sun, _ = spice.spkpos('SUN', et, 'J2000', 'LT+S', _site(obs_geo).center)
    return np.degrees(np.arcsin(_up_j2000(et, obs_geo) @ (sun / np.linalg.norm(sun))))

def alt_deg(et, direction, obs_geo):
    """The geometric altitude (deg) of a J2000 direction at the site (in space: 90).

    et: float, ET (TDB seconds past J2000)
    direction: (3,) float, J2000 direction (any length)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    Returns: float, deg
    """
    if _site(obs_geo).kind == "space":            # no horizon: as "overhead"
        return 90.0
    return np.degrees(np.arcsin(_up_j2000(et, obs_geo) @ (direction / np.linalg.norm(direction))))

def az_deg(et, direction, obs_geo):
    """Azimuth (deg, from north through east) of a J2000 direction at the site: the local east and north turned to
    J2000 with the Earth's real rotation (UT1, polar motion), as alt_deg.

    et: float, ET (TDB seconds past J2000)
    direction: (3,) float, J2000 direction (any length)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    Returns: float, deg (0 in space)
    """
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
    """Can the event be seen: the star above min_star_alt and the Sun below max_sun_alt (in space: the Sun's
    elongation and no body in front).

    et: float, ET (TDB seconds past J2000)
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    min_star_alt, max_sun_alt: float, deg (config's)
    Returns: (ok bool, star_alt deg, sun_alt deg): always index it
    """
    s = _site(obs_geo)
    if s.kind == "space":                         # in space: the Sun's elongation, no Earth/Moon/body in front
        ok, _elong, _blocked = s.visible(et, star_dir)
        return bool(ok), 90.0, -90.0
    star_alt = alt_deg(et, star_dir, obs_geo)
    sun_alt = sun_alt_deg(et, obs_geo)
    return bool(star_alt > min_star_alt and sun_alt < max_sun_alt), star_alt, sun_alt

def window_is_observable(et0, span, obs_geo, target_id, min_star_alt=config.MIN_STAR_ALT, max_sun_alt=config.MAX_SUN_ALT, alt_margin=config.ALT_MARGIN):
    """Early gate: is the target up (min_star_alt - alt_margin) with the Sun below max_sun_alt at the
    start, middle or end of the window (always True in space).

    et0: float, ET (TDB seconds past J2000), the window's middle
    span: float, s, the window's length
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    min_star_alt, max_sun_alt, alt_margin: float, deg (config's)
    Returns: bool
    """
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
    
    """The exact solve for one star: the closest approach of the shadow axis to the site within
    center_time_utc +- time_span/2 (bounded Brent on the offset, 1 ms), a hit when inside r_asteroid_km +
    r_search_km.

    loc: astropy EarthLocation of the site, or (off the Earth) the obs_geo dict
    center_time_utc: str, ISO UTC, the guess
    time_span: float, s, the bracket's full width
    star_ra, star_dec: float, rad, the star's (corrected) direction
    asteroid_id: str, the target's SPICE name
    r_asteroid_km: float, km, its (largest) radius
    r_search_km: float, km, the reach
    Returns: dict(best_utc str, best_et ET, min_distance km, observable 'yes' | 'no' | '... in search range') or None
    """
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
    """Windows mode: the stars whose plane distance from the target's geocentric path gets below margin_km in the
    window (a chord approximation on a step grid).

    ra_deg, dec_deg: (n,) float, deg, the stars
    target: str, the target's SPICE name
    et0: float, ET (TDB seconds past J2000), the window's middle
    span: float, s, its length
    margin_km: float, km
    step: float, s, the grid step
    Returns: (k,) int, indices of the stars kept
    """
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
    """False for a hit of this target and star within tol of one already found (overlapping windows).

    target_id: str, the target
    star_id: int, the star's source_id
    et: float, ET (TDB seconds past J2000) of the hit
    tol: float, s
    Returns: bool
    """
    ets = _seen.setdefault((target_id, star_id), [])
    if any(abs(et - e) < tol for e in ets):
        return False
    ets.append(et)
    return True

def target_test(loc, event_time_utc, time_span, target_id, size, mag_lim=20.0, max_shadow_distance=0.0):
    """Windows mode, one window: the Gaia cone around the target, the screen, then handle_star per star.

    loc: astropy EarthLocation of the site
    event_time_utc: str, ISO UTC, the window's middle
    time_span: float, s, the window's length
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    size: dict of targetinfo.get_asteroid_size (r_km, r_min_km, r_max_km, H, G, ...)
    mag_lim: float, G mag, the faintest star
    max_shadow_distance: float, km (not used: config max_shadow_dist)
    Returns: None
    """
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
BODY_TRIES = {}          # (system, star id) -> {body target: handle_star arguments}: a binary's bodies on one star
BODY_HITS = set()        # (system, star id, body target) of the bodies' hits (companion_pass)
COMPANION_REACH_KM = 1e5 # a companion body is solved without a reach limit
DEFER_HITS = True        # False: each hit finished at once (one Horizons query at a time, as before 1.3.3)
PATH_ERROR_WORKERS = 2   # parallel Horizons queries for the path uncertainties (3 at once: ~40 % answered 503)


def finish_pending():
    """Finish the collected asteroid hits: their path uncertainties from JPL Horizons, PATH_ERROR_WORKERS at a time
    (network only: threads), a failed one asked again once on its own, then each hit completed in the order found, in
    the main thread (SPICE). Returns the number of hits logged.

    Returns: int
    """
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


from pysyzygos.steps import Steps
STEPS = Steps("search")                  # where the time goes, per step (table + GUI run summary; wrap_steps)
P1, P2 = "asteroid data (pass 1)", "stars, scan and solve (pass 2)"


def wrap_steps():
    """Time the corridor run's steps: the functions each step calls are replaced by timed versions (steps.py); the
    callers stay as they are. Parts of pass 1 and 2 are listed under them; per-hit work is marked 'hit:'.

    Returns: None (rebinds this module's step functions)
    """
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


def owc_opt():
    """The chosen site's equipment for screen.owc_limit / extinction_loss (from pysyzygos_config, i.e. sites.py).

    Returns: dict(aperture cm, frames int, mag_adjust mag, extinction mag per airmass)
    """
    return dict(aperture=config.pick_aperture_cm, frames=config.pick_frames, mag_adjust=config.pick_mag_adjust,
                extinction=config.pick_extinction)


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
    point just inside the Earth's outline nearest the axis), central (the axis itself meets the Earth)).

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    et_guess: float, ET (TDB seconds past J2000), the scan's guess
    bracket_s: float, s, the bracket's full width
    r_km: float, km, the shadow's radius
    Returns: dict(et ET, x, y, miss km, lon, lat deg, central bool) or None
    """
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


# Math: ST2 (slide ST2, via astrometry.corrected_star_dir), CA.2 (bracket-edge minima rejected), then
# OV.1-OV.3 and the path uncertainty for the hit.
def handle_star(loc, obs_geo, target_id, size, row, ra_col, dec_col, et_guess, bracket_s, r_search, win_lo, win_hi,
                t_start=None, companion_of=None):
    """Refine one candidate star with the exact solver, log it (CSV, KML map) if it is a real, observable hit.
    The solver searches et_guess +/- bracket_s/2. win_lo / win_hi: ET limits of the run (an event outside them
    belongs to a neighbouring run). t_start: when work on this candidate began (for calc_s). Returns True if logged.

    loc: astropy EarthLocation of the site, or (off the Earth) the obs_geo dict
    obs_geo: dict(lat, lon float rad, alt float km[, body str]): the observer (searchstate._site turns it into
        an observer.Site; in space the run's observer.Space)
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    size: dict of targetinfo.get_asteroid_size (r_km, r_min_km, r_max_km, H, G, ...)
    row: the candidate star's catalog row (namedtuple: source_id, ra/dec columns, parallax, phot_g_mean_mag, ...)
    ra_col, dec_col: str, the row's fields of the star's place at the event date (ra_YYYYMMDD, deg)
    et_guess: float, ET (TDB seconds past J2000), the scan's guess
    bracket_s: float, s, the solver's bracket (full width)
    r_search: float, km, the body's largest radius
    win_lo, win_hi: float, ET (TDB seconds past J2000), the run's window
    t_start: float or None, time.time() when work on this candidate began
    companion_of: str or None, another body of the same binary system that covers the site on this star: this body
        is logged too, without a reach limit, marked (record companion_of; companion_pass)
    Returns: bool (hit logged, or queued in PENDING)
    """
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
        reach_km = COMPANION_REACH_KM if companion_of else reach_for(target_id, row, et_guess)   # (+ n sigma: reach.py)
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
    arch_fields = None
    if ARCHIVE is not None:                            # the camera field: the star on a detector during an image
        arch_fields = ARCHIVE.event_fields(res['best_et'], float(np.degrees(ra)), float(np.degrees(dec)))
        if arch_fields is None:
            print (f" --- not in a camera image --- ")
            return False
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
        perr_jpl = perr                                      # (JPL Horizons' answer, for the orbit comparison)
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
        if not bodies.is_body(target_id):                   # JPL's orbit solution of the file used ('JPL#28'; JPL's
            record.update(orbit_solution=S.ORBIT_SOLUTION.get(str(target_id), ""))     # page shows only the newest)
        if nu and not bodies.is_body(target_id):             # the orbit's source (new fields at the end)
            record.update(orbit_source=nu["version"] + " (Lucky Star)", orbit_choice=nu["reason"])
        if not bodies.is_body(target_id):                   # the other orbit (JPL's or NIMA's) beside it (end)
            try:
                record.update(compare_orbits(str(target_id), res['best_et'], res['best_utc'], star_dir, perr_jpl,
                                             size['r_km']))
            except Exception as ex:                          # a comparison: never stops the search
                print(f" --- orbits not compared: {str(ex)[:100]}")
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
        if components.is_component(target_id):            # a binary's body: logged because another body hits (end)
            record.update(companion_of=companion_of or "")
        if arch_fields is not None:                       # the camera field: sector, CCD, pixel, image (end)
            record.update(_SCAM.record_fields(spice, arch_fields, record["star_ra"], record["star_dec"],
                                              record.get("mag_drop", float("nan")), record["max_duration_s"],
                                              res['min_distance'], size['r_km']))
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
        kinds = []
        if config.write_maps and SITE_BODY != "space" and res['min_distance'] < r_search + reach_km:   # (no ground in space)
            kinds.append("kml")
            if getattr(config, "write_globes", True) and SITE_BODY == "earth":    # (the globe: the Earth's)
                kinds.append("globe")
        if getattr(config, "write_previews", False) and LOCAL is not None:
            kinds.append("preview")
        write_hit_maps(record, target_id, stem, star_dir, sigma3, size, corr, pm_alts, kinds)   # ('pysyzygos maps' too)
        RUN["maps_s"] += time.time() - t_map
        return True


    if bodies.is_body(target_id) or not DEFER_HITS:
        return finish(None if bodies.is_body(target_id) else path_error(components.system(target_id), res['best_utc']))
    PENDING.append((target_id, res['best_utc'], finish))
    if components.is_component(target_id) and not companion_of:
        BODY_HITS.add((components.system(target_id), int(row.source_id), target_id))
    return True

def run_warnings():
    """Problems of this run, short texts for the run summary and the report header (orange): Horizons down or
    broken, orbits from older cached files, skipped targets, stale size data, default path uncertainties, online
    checks not done. Every automatic fallback or skip belongs here (run_note / WARNINGS), not only in the log.

    Returns: list of str
    """
    out = [WARNINGS["horizons"]] if "horizons" in WARNINGS else []
    if SPACE is not None and OBSERVER_EPHEM.get("worst"):   # events beyond the spacecraft's measured trajectory
        from pysyzygos import spacecraft as _SCR
        _t = _SCR.describe_quality(SPACE.name, _SCR.LAST.get("info") or {}, *OBSERVER_EPHEM["worst"])
        if _t:
            out.append(_t)
    if SPACE is not None:                              # Horizons did not answer: an older trajectory of the observer
        from pysyzygos import spacecraft as _SCR
        if _SCR.LAST.get("note"):
            out.append(_SCR.LAST["note"])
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
    (read by report.py for the page header).

    mode: str, 'corridor' or 'windows'
    t_main: float, time.time() when the driver started
    t_pass1, t_pass2: float, s, the passes' durations
    n_targets: int, targets searched
    Returns: dict, the run summary (also in the results database and the .runs.jsonl export)
    """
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


def target_test_corridor(loc, plan, target_id, size, local=None, stars_cands=None):
    """Replacement for the per-window target_test(): one call per asteroid for the whole run.
    plan = corridor.plan_corridor(...) (needs SPICE, build serially). local = gaia_local.LocalGaia.
    stars_cands = (stars, candidates) if already computed. Returns the number of logged hits.

    loc: astropy EarthLocation of the site, or (off the Earth) the obs_geo dict
    plan: dict of corridor.plan_corridor
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    size: dict of targetinfo.get_asteroid_size (r_km, r_min_km, r_max_km, H, G, ...)
    local: gaia_local.LocalGaia / starcat.StarCatalog, or None (with stars_cands)
    stars_cands: (stars DataFrame, candidates DataFrame) or None
    Returns: int
    """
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
        if components.is_component(target_id):            # kept: another body's hit on this star logs this one too
            BODY_TRIES.setdefault((components.system(target_id), int(row.source_id)), {})[target_id] = (
                loc, obs_geo, target_id, size, row, ra_col, dec_col, cand.et_guess, bracket, r_search, win_lo, win_hi)
        n_log += handle_star(loc, obs_geo, target_id, size, row, ra_col, dec_col, cand.et_guess, bracket,
                             r_search, win_lo, win_hi, t_start)
    return n_log


def companion_pass():
    """A binary's bodies searched one by one (components.py): when one body covers the site on a star, the system's
    other bodies on that star are logged too, wherever their shadows fall (marked companion_of), so the results show
    the whole system: the primary missing the site by 400 km beside its moon's hit. Off with config
    binary_companions = False; not for anywhere on Earth (each body finds its own point there).

    Returns: int, the companion rows queued
    """
    if EARTH or not getattr(config, "binary_companions", True):
        return 0
    n = 0
    for (system, sid), tries in BODY_TRIES.items():
        hitters = [t for t in tries if (system, sid, t) in BODY_HITS]
        if not hitters:
            continue
        for t, args in tries.items():
            if (system, sid, t) in BODY_HITS:
                continue
            print(f"{t}: the system's other body on this star ({hitters[0]} covers the site): solved without a reach")
            n += bool(handle_star(*args, companion_of=hitters[0]))
    return n


def resolve_targets():
    """targets_source "auto": the saved pick of this site covering the search window (picks), else the
    config list (targets.py or the manual one). Sets config.targets; returns a description for the run summary.

    Returns: str
    """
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
    _share_state()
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
    local = gaia_local.LocalGaia(config.gaia_local_dir)         # raises if the catalog is incomplete
    LOCAL = local
    _share_state()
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
    n_cmp = companion_pass()                                          # a binary's other bodies beside a body's hit
    if n_cmp:
        print(f"{n_cmp} other bod{'ies' if n_cmp > 1 else 'y'} of binary systems added beside their hits")
    n_fin = finish_pending()                                         # path uncertainties in parallel, then the rest
    print(f"{n_fin} hit(s) logged")
    t_p2 = time.time() - t_p2
    online_double_check(RUN_RECORDS)
    star_info_check(RUN_RECORDS)
    run_summary("corridor", t_main, t_p1, t_p2, len(plans))
    spice.kclear()
