"""constants.py - every physical and astronomical constant, body size and catalog epoch, and the default distances,
margins and tolerances of the searches, in one place.

Modules take them from here, mostly under their own old names (`from pysyzygos.constants import X as NAME`), so
`reach.CAP_KM` and the like still work. What is NOT here: the user's settings (templates/pysyzygos_config.py,
sites.py; manual appendix), and software tuning that belongs to one module (memory and chunk sizes, worker counts,
network timeouts, ports, file formats, picture sizes in pixels).

Changing a value here changes results: check against owc_refs/observer_baseline (compare.py), and say so in the
CHANGELOG. Standard library only, no side effects.
"""
import math

# ================================================================================================= physics, units
C_KM_S = 299792.458                         # speed of light, km/s
AU_KM = 149597870.7                         # astronomical unit, km (IAU 2012)
PC_KM = 3.0856775814913673e13               # parsec, km
DAY_S = 86400.0                             # seconds per day
GM_SUN_AU3_DAY2 = 2.9591220828411956e-04    # GM of the Sun, AU^3/day^2 (DE440; orbits.py, with the planets' there)
ARCSEC_PER_RAD = 180.0 * 3600.0 / math.pi   # 206264.806...
OBLIQUITY_J2000_ARCSEC = 84381.448            # IAU 1976 obliquity of the ecliptic at J2000 (SPICE's ECLIPJ2000)
MAS_PER_RAD = ARCSEC_PER_RAD * 1000.0
MAS_PER_PI = 648000000.0                    # milliarcseconds in 180 deg: x mas = x * pi / MAS_PER_PI rad (exact)
GM_KM3_S2 = {                               # GM of the bodies an own orbit can circle, km^3/s^2 (DE440, gm_de440.tpc)
    "SUN": 132712440041.279419, "MERCURY": 22031.868551, "VENUS": 324858.592000, "EARTH": 398600.435507,
    "MOON": 4902.800118, "MARS": 42828.375816, "JUPITER": 126686531.900, "SATURN": 37931206.234,
    "URANUS": 5793951.256, "NEPTUNE": 6835099.97}

# ================================================================================================= the Earth
WGS84_A_KM = 6378.137                       # WGS84 semi-major axis, km (GPS heights, Occult's paths; earth.py)
WGS84_F = 1.0 / 298.257223563               # WGS84 flattening
WGS84_C_KM = WGS84_A_KM * (1.0 - WGS84_F)   # semi-minor (polar) axis, 6356.752314 km
EARTH_OMEGA_RAD_S = 7.2921150e-5            # the Earth's rotation, rad/s (sidereal)
KM_PER_DEG = 111.2                          # km per degree of latitude on the ground (boxes and margins in degrees)

# ================================================================================================= the Moon
MOON_RADIUS_KM = 1737.4                     # IAU mean radius = LOLA's reference sphere about the centre of mass
# Until the limb profile: the mean height of the observed limb above that sphere, measured on 377 video timings
# 2016-2021 of the Lunar Occultation Archive (VizieR VI/132C; docs/verification/lunar_archive_check.py): median
# 1.445, mean 1.421 km, spread 1.31 km (1 sigma). The limb seen is the highest terrain along each line of sight, so
# it lies above the mean radius; with the bare sphere the predicted times were ~2-3 s off on average.
MOON_MEAN_LIMB_KM = 1.42
MOON_K_OUTER = 0.272508                     # NASA's lunar radius / Earth radius for C1, C4 (mean limb; eclipse.py)
MOON_K_INNER = 0.272281                     # ... for C2, C3 and the path (totality only while the valleys are covered)
MOON_K_SMOOTH = 0.2725076                   # IAU/NASA's k of the smooth limb (lunar eclipses, IOTA's graze lines)
MOON_SMOOTH_LIMB_KM = 1738.09               # IOTA's/Occult's smooth limb (k 0.2725076 x 6378.14 km): graze lines

# ================================================================================================= the Sun
SUN_RADIUS_ARCSEC = 959.63                  # the Sun's radius at 1 AU (696,000 km; config sun_radius_arcsec)
SUN_RADIUS_KM = 696000.0
SUN_MAG = -26.7

# ================================================================================================= Mars
MARS_SECOND_S = 1.0274912517                # SI seconds per Mars second (a sol = 24 Mars hours = 88,775.244 s)

# ================================================================================================= catalog epochs
GAIA_DR3_EPOCH = 2016.0                     # Julian year (TCB) of Gaia DR3's positions
GAIA_DR4_EPOCH = 2017.5                     # ... of Gaia DR4's
HIPPARCOS_EPOCH = 1991.25                   # Hipparcos' catalog epoch (TT)

# ================================================================================================= stars
HIGH_PM_MAS = 1500.0                        # stars faster than this are added to the corridor separately (pm pad)
RUWE_MAX = 1.4                              # RUWE from which a star is in the supplement / flagged
PM_UNKNOWN_MAS_YR = 10.0                    # 1 sigma per axis of an unknown proper motion (stars G 10-16)
RUWE_SIGMA_CAP_MAS = 1000.0     # a high-RUWE star's position uncertainty at the event: at most 1 arcsec (2026-12-05:
                                # DR4 stars with RUWE 300-400, mostly duplicate detections, gave 30-37 arcsec and paths
                                # +-58,000 km 1 sigma; a Gaia detection is never that far off)
EPOCH_PM_MIN_YEARS = 8.0                    # epoch proper motions (UCAC4 -> Gaia) only over a longer interval
EPOCH_GAIA_POS_ERR_MAS = 2.0                # Gaia's position error when the catalog has no quality part
RV_THRESHOLD = 24445.0       # starrv: pm x |rv| x parallax: 0.01 mas within 20 years (0.01 / (400 x 4.8481e-9 / 4.74047))
NSS_PHASE_MAX = 0.5          # rad: a DR4 binary's orbit is applied while its phase at the event is known to this

# ------------------------------------------------------------------------------- star matching (radii, magnitudes)
DOUBLE_DMAG = 5.0            # neighbours more than this fainter than the star are ignored (< 1 % of its light)
DOUBLE_MULTI_PEAK_PCT = 2    # ipd_frac_multi_peak above this (%): Gaia saw two peaks, likely a close pair
DOUBLE_NOTE_DMAG = 0.1       # a neighbour is noted (double_hint) when it lowers the drop by at least this
XREF_RADIUS_ARCSEC = 1.0     # nearest UCAC4 star at J2000 within this ...
XREF_DMAG = 1.5              # ... and its aperture magnitude within this of G
PM_CHECK_RADIUS_ARCSEC = 3.0                # pmcheck: VizieR cone around the star
PM_CHECK_MATCH_ARCSEC = 1.0                 # the catalog's position (moved to 2016) within this of Gaia's
HIP_MATCH_ARCSEC = 2.0       # lunar: a Hipparcos star and a Gaia star closer than this (at the date) ...
HIP_MATCH_DMAG = 1.0         # ... and this close in G are the same star
BRIGHT_GMAX = 9.0            # brightstars: Hipparcos stars brighter than this are considered
BRIGHT_MATCH_ARCSEC = 3.0    # the same star in Gaia at its epoch ...
BRIGHT_MATCH_DMAG = 1.2      # ... and this close in G (Hipparcos' G is an estimate)
BRIGHT_BLEND_ARCSEC = 6.0    # a double Hipparcos saw as one: Gaia's stars within this ...
BRIGHT_BLEND_DMAG = 1.0      # ... together about as bright (within this)
BRIGHT_ORBIT_MAS = 1000.0    # stars with a known orbit (Sirius, Procyon, alpha Cen): this uncertainty
BRIGHT_OTHER_FACTOR = 4.0    # Mars-crossers, Trojans, Centaurs, TNOs: the bright-star pass' margin times this
EXO_MATCH_ARCSEC = 1.5       # exohosts: position at the event vs the host moved by its proper motion
EXO_MATCH_ARCSEC_NO_PM = 3.0                # hosts without a DR4 proper motion (NSS solutions: ESA's known issue)
EXO_MATCH_DMAG = 1.0         # G of the event star vs the host's
TWIN_RUWE = 100.0            # DR4 twin: the event star's RUWE at least this (28,562 of the 77.4 M stars at G 16)
TWIN_SEP_ARCSEC = 1.0        # partner within this
TWIN_DMAG = 0.6              # partner's G within this
TWIN_RUWE_RATIO = 5.0        # partner's RUWE at least this many times smaller (or none: a main-catalog star)
STARINFO_WDS_ARCSEC = 5.0    # WDS: primary or companion position vs the star
STARINFO_VSX_ARCSEC = 3.0    # VSX
STARINFO_ROLE_MIN_ARCSEC = 1.0              # the star is called the companion only when the primary is further off
STARINFO_SEARCH_ARCSEC = 60.0               # local/online cone: primaries up to this far (the star may be a companion)
STARINFO_VSX_DMAG = 1.5      # the star's G within the variable's range +- this (G, V bands; others 2 x)
STARINFO_VSX_MAG_MAX = 17.0  # local copy: rows brighter than this at maximum (G 16 catalog + colour margin)

# ================================================================================================= asteroids
MOON_PHASE_G = 0.5                          # H-G slope for planets' moons: a flatter phase curve than asteroids
OCC_MIN_QUALITY = 3                         # occultation profile used as size: "reliable size" or better
SSO_ALBEDO_SPREAD = 1.0      # gaiasso: the albedo range for the size range: mean -+ this sigma of log(albedo)
SSO_BA_MIN = 0.3             # gaiasso: b/a below this: not used (a few extreme solutions)
DR4_SAT_P_MAX = 1.0          # % : the largest noise-only probability for a DR4 "+moon?" flag and a zone

# ------------------------------------------------------------------------------- path uncertainty and the reach
REACH_N_MAX = 3              # the reach counts from the path's n-sigma limit, n = 0..this
REACH_CAP_KM = 5000.0        # a 1-sigma uncertainty above this widens the reach by this only (orbits of no use)
STAR_CAP_MAS = 100.0         # largest star position uncertainty the corridor scan allows for (2-parameter stars)
FAR_AU = 5.5                 # beyond this (or JPL group TNO / 'other': Centaurs etc.) an asteroid is "far": rare
                             # (~1,150 events per 40 days worldwide, 0.005 % of a global pre-screen), its path often
                             # uncertain by more than the Earth (TNOs: 1 sigma 1,300-37,500 km, worst sampled
                             # ~128,000 km), and a wide strip costs nearly nothing there (100,000 km = 5" at 40 AU):
FAR_SIGMA_KM = 150000.0      # the pick's and pre-screens' allowance per sigma for far ones; the search: sigma uncapped
NEAR_SIGMA_KM = 5000.0       # NEOs, Mars-crossers, Trojans without a sigma-table entry: allowance per sigma (the sample's
                             # largest 1 sigma: NEO 330, Mars-crosser 1,100, Trojan 430 km); with one: 1.5 x its sigma
SIGMA_TABLE_FACTOR = 1.5     # a sigma-table value (sigmatable.py, refreshed monthly) times this: it grows between queries
ORBIT_ALT_NOTE_S = 1.0       # the event time carries a note when the other orbit's event is this many s apart
ORBIT_ALT_FRAC = 0.10        # the other orbit's center line is drawn when it lies this share of the shadow width
ORBIT_ALT_MIN_KM = 1.0       #   apart across the track, at least this many km (closer: the lines look the same)
PICK_SIGMA_MAS = 200.0       # the pick has no orbit uncertainties: it allows this (asteroid and star together, 1 sigma)
                             # as an angle at the asteroid's distance (2002 XV93: 85 mas); the search applies the real one
# Typical 1-sigma path uncertainty across the track of numbered main-belt asteroids (mas), by number: medians of
# Horizons' values in 712 search results (2026-10..12; numbered asteroids are observed longer the lower the number).
# For the pick's chance ranking only; the pick's reach keeps the safe PICK_SIGMA_MAS.
MAIN_SIGMA_MAS = ((50000, 3.0), (100000, 5.0), (200000, 15.0), (400000, 43.0), (700000, 60.0), (None, 64.0))
SIGMA_NEAR_DAYS = 30.0       # a cached Horizons uncertainty of the same target this many days apart stands in

# ------------------------------------------------------------------------------- pre-screens (whole-Earth files)
PRESCREEN_HALF_MAX_S = 6 * 3600.0           # an event's track: at most +-6 h around its Earth-centre time
PRESCREEN_EDGE_KM = 200.0    # default build reach; for a whole-Earth pre-screen the margin beyond the Earth's edge
PRESCREEN_SHARED_CUTS = (0.0, 0.0)          # (min_alt, max_sun_alt), deg: the only cuts of a shared pre-screen
TRACK_TOL_KM = 10.0          # extra margin of the site test (sampling, site height, geoid)
TRACK_TOL_DEG = 1.0          # extra margin of the star and Sun altitude limits
TRACK_POLAR_LAT = 80.0       # a track reaching beyond this latitude gets all longitudes

# ================================================================================================= results
NEAR_EDGE_KM = 10.0          # misses closer than this to the shadow edge get the amber tag
TWILIGHT_SUN_ALT = -12.0     # Sun above this at the site (nautical/civil twilight): marked next to the star
EVENT_GROUP_TOL_S = 600.0    # results/reports of one event: same target, times within 10 min (sites see it apart)
OWC_TIME_TOL_MIN = 10.0      # OWC lookup: a match by time only: OWC's central time within this of ours (no Gaia id)
OWC_SEARCH_TOL_MIN = 120.0   # ... candidates looked at in detail
OWC_CHECK_WARN_T = 1.5       # owc-check list: a match with a larger time difference is highlighted
OWC_CHECK_DROP_TOTAL = 5.0   # drops above this are total occultations either way: not compared

# ================================================================================================= Moon, planets, Sun
MOON_PAD_DEG = 0.05          # star selection beyond the disk: grid half-steps and proper motion since the catalog epoch
MOON_KEEP_TOL_S = 300.0      # a new event within this of a kept one (same star, same site) is the same event
MOON_SCAN_SEP_DEG = 2.5      # planets behind the Moon, geocentric: parallax (<= 1.03) + disk (0.28) + half a step (0.3)
DAYLIGHT_MAG = -1.5          # targets at least this bright are also listed with the Sun up ...
DAYLIGHT_ELONG_DEG = 15.0    # ... but not this close to it (pointing there is dangerous)
MIN_MOON_RADIUS_KM = 100.0   # moons of the planets below this are far too faint beside the Moon
TRANSIT_NEAR_DEG = 0.40      # closest geocentric approaches below this are solved (Sun 0.27 + parallax + disk)
TRANSIT_MAX_S = 10 * 3600.0  # the longest transit (Mercury in May: ~8 h)
TRANSIT_FROM_MARS_MAX_S = 16 * 3600.0   # ... of a planet seen from Mars (the Earth: ~8-9 h)
MARS_PAD_S = 300.0           # Mars: scan windows widened by this
MARS_ANNULUS_PAD_KM = 150.0  # the annulus: the moon's radial and vertical range over the window + this
MARS_SUN_MIN_ALT = -1.0      # transits with the Sun this far below the horizon at all four contacts are left out
MARS_MOON_MAX_RADIUS_KM = 15.0   # the moons' scan: larger than Phobos' longest radius (13.4 km)
MARS_MAX_TRANSIT_S = 1800.0  # the longest transit (Deimos: ~2 min; Phobos ~30 s)
BODY_KERNEL_PAD_DAYS = 2.0   # planets'/moons'/observers' Horizons kernels: the search window +/- this

# ================================================================================================= observers in space
SPACE_LIMB_PAD_DEG = 0.5     # a star this close above the Earth's (or a body's) limb counts as hidden (atmosphere)
OBSERVER_MAX_AGE_DAYS = 1.0  # a spacecraft's cached trajectory reaching beyond its measured part: fetched again
                             # after this many days (the prediction changes; Hubble's TLEs are renewed often)

# shape models (shapemodels.py, shapeview.py)
SHAPE_PHASE_LOST_DEG = 90.0                  # rotation phase 1-sigma beyond this: drawn as all phases (envelope)
SHAPE_PHASES = 12                            # phases drawn for the envelope when the phase is lost or not given
DIDYMOS_PERIOD_SIGMA_H = 0.0001              # Didymos's rotation period 2.2600 +- 0.0001 h (Naidu et al. 2020)
DIMORPHOS_PERIOD_SIGMA_S = 1.5               # Dimorphos's orbit period after DART, 11 h 22 min 3 s +- 1.5 s (Naidu et al. 2024)
DART_IMPACT_UTC = "2022-09-26T23:14:24.184"  # DART's impact on Dimorphos (NAIF's didymos_system PCK)
TDB_MINUS_UTC_S = 69.184                     # TT - UTC since 2017 (37 leap seconds + 32.184 s; TDB - TT < 2 ms)
