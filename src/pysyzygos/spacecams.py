"""spacecams.py - cameras of space telescopes, where they pointed and when they exposed: the "space horizon" of the
archive pick (pick --instrument TESS --sector N), which looks for occultations that past spacecraft images may hold.

Optional (user, 2026-12-22): nothing here is needed for ordinary use. The instrument data (data/space_instruments.json)
has no dependencies; the TESS footprint needs tess-point (MIT license, C. Burke and A. Levine: the sector pointings
and the focal-plane geometry of every TESS camera and CCD), installed with the extra "space":
    pip install "pysyzygos[space]"
It is imported only when a TESS pick starts; without it the pick says how to add it.

TESS (data/space_instruments.json): 4 cameras of 24 x 24 deg, 4 CCDs each (2048 x 2048 pixels of 21"), 2-s frames
summed on board; in full-frame images (FFIs: 1800 s in sectors 1-26, 600 s in 27-55, 200 s from 56) the highest and
the lowest of each 10 frames are dropped per pixel. When the cameras took FFIs: MIT's table of FFI observation times
(sector, orbit, start, end; downloads and momentum-dump pauses split the sectors); FFIs start on a fixed grid from
each range's start (checked: (934) Thuringia 2025-05-26, the FFI 20:12:45.9-20:16:05.9 is start + 2443 x 200 s).
Momentum dumps (MIT's table of affected 2-min cadences) are marked, not dropped.

The tables go to the data folder's tess/ (downloaded on the first TESS pick, again after MAX_AGE_DAYS).
"""
import importlib.util
import json
import math
import os
import tempfile

import numpy as np

from pysyzygos import urls as U
from pysyzygos.version import __version__

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "space_instruments.json")
FOLDER = "tess"                          # in the data folder: MIT's timing tables
FFI_FILE = "TESS_FFI_observation_times.csv"
DUMP_FILE = "Table_of_momentum_dumps.csv"
MAX_AGE_DAYS = 7.0                       # timing tables fetched again after this (new sectors)
RADIUS_DEG = 18.0                        # coarse test: the camera's half diagonal (17.0 deg) + distortion + pad
INSTALL_HINT = ('System tab > Optional extras > tess-point, or: pysyzygos extras add space  (pip install '
                '"pysyzygos[space]")')
MODULE = "tess_stars2px"                 # tess-point's module
# SPOC calibrated FFIs: 44 collateral columns first, pixels 1-based (tess-point's tess_stars2px_function_entry)
COL_OFFSET, ROW_OFFSET, COL_MIN, COL_MAX, ROW_MAX = 45.0, 1.0, 44.0, 2093.0, 2049.0


def instruments():
    """The instrument data (data/space_instruments.json).

    Returns: dict {name: instrument dict}
    """
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)["instruments"]


def instrument(name):
    """One instrument's data by name (case ignored).

    name: str, e.g. 'TESS'
    Returns: dict; raises KeyError naming the known instruments
    """
    known = instruments()
    for k, v in known.items():
        if k.upper() == str(name).strip().upper():
            return dict(v, key=k)
    raise KeyError(f"unknown instrument {name!r} (known: {', '.join(sorted(known))})")


def for_spacecraft(spacecraft):
    """The instruments of a spacecraft (by its preset name, case ignored).

    spacecraft: str, e.g. 'TESS' (spacecraft.PRESETS key)
    Returns: list of str, instrument keys ([] for none)
    """
    sc = str(spacecraft or "").strip().upper()
    return [k for k, v in instruments().items() if str(v.get("spacecraft", "")).upper() == sc]


def site_equipment(key):
    """The site keys the camera field sets (the Site tab locks them): aperture, focal length, sensor, frames, ...

    key: str, instrument key ('TESS')
    Returns: dict (site keys; sensor_mm a tuple), empty when the instrument gives none
    """
    eq = dict(instrument(key).get("site") or {})
    if "sensor_mm" in eq:
        eq["sensor_mm"] = tuple(float(x) for x in eq["sensor_mm"])
    return eq


def site_text(key, folder="."):
    """The Site tab's line about a camera field: the cameras, the exposures, tess-point, the sectors known.

    key: str, instrument key
    folder: str, the data folder (the local timing table, never downloaded here)
    Returns: str
    """
    inst = instrument(key)
    cads = ", ".join(f"{c:g} s (sectors {lo}-{hi})" if hi < 9999 else f"{c:g} s (from sector {lo})"
                     for lo, hi, c in inst["ffi_cadence_s"])
    t = (f"{inst['cameras']} cameras of {inst['field_deg'][0]:g}° × {inst['field_deg'][1]:g}°, "
         f"{inst['ccds_per_camera']} CCDs each, {inst['pixel_arcsec']:g}\"/pixel, {inst['aperture_cm']:g} cm "
         f"f/{inst['f_ratio']:g}; full-frame images {cads}. Pick: only events where a star was on a CCD while an "
         f"image was taken; the Pick tab's dates choose the sectors.")
    if inst["key"] == "TESS":
        if not available():
            return t + f" Needs tess-point (optional): {INSTALL_HINT}"
        try:
            ss = tess_sectors()
            t += f" tess-point knows sectors {min(ss)}-{max(x for x in ss if x < 1000)}."
        except Exception:
            pass
    return t


def available():
    """Whether tess-point is installed (the optional extra 'space').

    Returns: bool
    """
    return importlib.util.find_spec(MODULE) is not None


def ffi_cadence_s(inst, sector):
    """The FFI exposure (cadence) of a TESS sector.

    inst: dict, instrument data (ffi_cadence_s: [[first sector, last sector, s], ...])
    sector: int
    Returns: float, s
    """
    for lo, hi, s in inst["ffi_cadence_s"]:
        if lo <= int(sector) <= hi:
            return float(s)
    raise ValueError(f"no FFI cadence known for sector {sector}")


def kept_fraction(inst, cadence_s):
    """Share of the exposure time kept after the on-board rejection (8 of 10 frames per pixel for FFIs).

    inst: dict, instrument data (rejection block, dropped)
    cadence_s: float, s
    Returns: float
    """
    rej = inst.get("rejection") or {}
    if not rej or cadence_s <= rej["block"] * inst.get("frame_s", 2.0):   # 20-s data: none
        return 1.0
    return (rej["block"] - rej["dropped"]) / rej["block"]


# ------------------------------------------------------------------------------------------------ timing tables
def _table(name, url, folder=".", fetch=True, log=print, max_age_days=MAX_AGE_DAYS):
    """A timing table's text: the local copy, fetched again when older than max_age_days (kept if offline).

    name: str, file name in folder/FOLDER
    url: str
    folder: str, the data folder
    fetch: bool, allow a download
    log: callable(str)
    max_age_days: float
    Returns: str or None (no copy and no download)
    """
    import time
    path = os.path.join(folder, FOLDER, name)
    old = os.path.exists(path) and time.time() - os.path.getmtime(path) > max_age_days * 86400.0
    if fetch and (old or not os.path.exists(path)):
        try:
            from pysyzygos import net
            with net.urlopen(url, timeout=60) as r:
                blob = r.read()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".part")
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
            os.replace(tmp, path)
            log(f"TESS: {name} downloaded ({len(blob) / 1e3:.0f} kB)")
        except OSError as ex:
            log(f"WARNING: TESS {name} not downloaded ({ex})" + ("; the older copy used" if os.path.exists(path) else ""))
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def parse_ffi_times(text):
    """MIT's FFI observation times: {sector: [(start UTC, end UTC), ...]} ('YYYY-MM-DD HH:MM:SS').

    text: str, the CSV (Sector,Orbit,Start Time,End Time)
    Returns: dict {int: list of (str, str)}
    """
    out = {}
    for line in text.splitlines()[1:]:
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 4 and p[0].isdigit():
            out.setdefault(int(p[0]), []).append((p[2], p[3]))
    for v in out.values():
        v.sort()
    return out


def parse_dumps(text):
    """MIT's momentum-dump table: the UTC times of the affected 2-min cadences ('YYYY-MM-DD HH:MM:SS.ffffff').

    text: str, the CSV ('#' comments; UTC, TJD, spacecraft time, cadence, FFI number)
    Returns: list of str
    """
    out = []
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        utc = line.split(",")[0].replace("UTC", "").strip()
        if utc[:2] in ("19", "20"):
            out.append(utc)
    return out


def ffi_times(folder=".", fetch=True, log=print):
    """The FFI observation times by sector (downloaded when missing or old).

    folder: str, the data folder
    fetch: bool, allow a download
    log: callable(str)
    Returns: dict {sector: [(start UTC, end UTC), ...]} (empty without a table)
    """
    text = _table(FFI_FILE, U.URL_TESS_FFI_TIMES, folder, fetch, log)
    return parse_ffi_times(text) if text else {}


def momentum_dumps(folder=".", fetch=True, log=print):
    """The momentum dumps' 2-min cadences (UTC; downloaded when missing or old).

    folder: str, the data folder
    fetch: bool, allow a download
    log: callable(str)
    Returns: list of str (empty without a table)
    """
    text = _table(DUMP_FILE, U.URL_TESS_DUMPS, folder, fetch, log)
    return parse_dumps(text) if text else []


def sector_window(sector, times):
    """The span of a sector's FFIs (first start, last end).

    sector: int
    times: dict, ffi_times()
    Returns: (start UTC, end UTC) str or None
    """
    r = times.get(int(sector))
    return (r[0][0], r[-1][1]) if r else None


def sectors_in(times, start_utc, end_utc):
    """The sectors with FFIs inside a window (UTC strings compare as text: 'YYYY-MM-DD HH:MM:SS').

    times: dict, ffi_times()
    start_utc, end_utc: str, 'YYYY-MM-DD[ HH:MM:SS]' (a 'T' is taken as a space)
    Returns: list of int, sorted
    """
    a, b = start_utc.replace("T", " "), end_utc.replace("T", " ")
    return sorted(s for s, r in times.items() if any(x < b and y > a for x, y in r))


def archive_opt(name, spice, folder=".", sector=None, et0=None, et1=None, fetch=True, log=print):
    """Everything the screen workers need for the archive test (plain data, picklable): per sector its FFI cadence,
    kept share and FFI ranges (ET), and the momentum dumps (ET). One sector (its whole span), or every sector with
    FFIs in the window et0..et1 (the pick's dates). Sectors tess-point does not know (newer than its release) are left
    out and named in 'skipped'.

    name: str, instrument ('TESS')
    spice: the SPICE module, leap seconds loaded
    folder: str, the data folder (tess/ tables)
    sector: int or None, one sector
    et0, et1: float or None, ET, the window (without sector)
    fetch: bool, allow downloads
    log: callable(str)
    Returns: dict (instrument, sectors {int: dict(cadence_s, kept, ranges [(et0, et1)])}, dumps [et], window
        (UTC, UTC) or None (the span of the sectors' FFIs), skipped [int])
    """
    inst = instrument(name)
    times = ffi_times(folder, fetch, log)
    if sector is not None:
        want = [int(sector)] if int(sector) in times else []
    else:
        u0, u1 = (spice.et2utc(x, "ISOC", 0) for x in (et0, et1))
        want = sectors_in(times, u0, u1)
    try:
        known = set(tess_sectors()) if inst["key"] == "TESS" else set(want)
    except ImportError:                                    # (without tess-point the pick stops before this)
        known = set(want)
    skipped = [x for x in want if x not in known]
    out = {}
    for sc in want:
        if sc in known:
            cad = ffi_cadence_s(inst, sc)
            out[sc] = dict(cadence_s=cad, kept=kept_fraction(inst, cad),
                           ranges=[(spice.str2et(a), spice.str2et(b)) for a, b in times[sc]])
    dumps = sorted(spice.str2et(u) for u in momentum_dumps(folder, fetch, log)) if out else []
    span = [r for sc in out for r in times[sc]]
    return dict(instrument=inst["key"], sectors=out, dumps=dumps, skipped=skipped,
                window=(min(a for a, _ in span), max(b for _, b in span)) if span else None)


def describe(arch, span=True):
    """One line: which sectors, their exposures (and the span of their images).

    arch: dict, archive_opt()
    span: bool, add the sectors' span (a pick of one sector: its window)
    Returns: str
    """
    if not arch["sectors"]:
        return f"{arch['instrument']}: no full-frame images in this window"
    cads = sorted({v["cadence_s"] for v in arch["sectors"].values()})
    ss = sorted(arch["sectors"])
    return (f"{arch['instrument']} sector{'s' if len(ss) > 1 else ''} {', '.join(map(str, ss))}, full-frame images "
            f"{'/'.join(f'{c:g}' for c in cads)} s" + (f" (window {arch['window'][0]} to {arch['window'][1]} UTC)"
                                                       if span and arch.get("window") else ""))


# ------------------------------------------------------------------------------------------------ the footprint
def tess_sectors():
    """The sectors tess-point knows (its built-in pointing table).

    Returns: list of int; raises ImportError without tess-point
    """
    import tess_stars2px as T
    return [int(s) for s in T.TESS_Spacecraft_Pointing_Data.sectors]


def _unit(ra_deg, dec_deg):
    """Unit vectors of RA/Dec (deg).

    ra_deg, dec_deg: float or (k,) float, deg
    Returns: (k, 3) float
    """
    ra, de = np.radians(np.atleast_1d(ra_deg)), np.radians(np.atleast_1d(dec_deg))
    return np.stack([np.cos(de) * np.cos(ra), np.cos(de) * np.sin(ra), np.sin(de)], 1)


class Footprint:
    """The four TESS cameras of one sector (tess-point): a coarse sky test for the screen's grid and the exact
    camera / CCD / pixel of a star.

    sector: int
    """

    def __init__(self, sector):
        import tess_stars2px as T
        if int(sector) not in tess_sectors():
            raise ValueError(f"tess-point {getattr(T, '__version__', '')} has no pointing for sector {sector}: "
                             f"update it ({INSTALL_HINT})")
        self.sector = int(sector)
        self.sc = T.TESS_Spacecraft_Pointing_Data(trySector=self.sector)
        self.fpg = self.sc.fpgObjs[0]
        self.boresights = _unit(self.sc.camRa[:, 0], self.sc.camDec[:, 0])        # (4, 3) camera centers
        self.cos_r = math.cos(math.radians(RADIUS_DEG))

    def coarse(self, U):
        """True where a direction is within RADIUS_DEG of a camera's center (a superset of the CCDs).

        U: (..., 3) float, unit vectors (J2000)
        Returns: (...) bool
        """
        return np.max(np.einsum("...x,cx->...c", U, self.boresights), axis=-1) > self.cos_r

    def pixels(self, ra_deg, dec_deg):
        """The camera, CCD and pixel of a direction (SPOC calibrated FFI convention: 1-based, column incl. the 44
        collateral columns), as tess-point's tess_stars2px_function_entry; [] when it falls in no CCD.

        ra_deg, dec_deg: float, deg (J2000)
        Returns: list of dict(camera, ccd, col, row)
        """
        cams, ccds, _, _, cx, cy = self.fpg.radec2pix(np.array([float(ra_deg)]), np.array([float(dec_deg)]))
        out = []
        for cam, ccd, x, y in zip(cams, ccds, cx, cy):
            col, row = x + COL_OFFSET, y + ROW_OFFSET
            if COL_MIN < col < COL_MAX and 0 < row < ROW_MAX:
                out.append(dict(camera=int(cam), ccd=int(ccd), col=round(float(col), 1), row=round(float(row), 1)))
        return out


_FP = {}


def footprint(sector):
    """Footprint of a sector, made once per process.

    sector: int
    Returns: Footprint
    """
    if int(sector) not in _FP:
        _FP[int(sector)] = Footprint(sector)
    return _FP[int(sector)]


def exposure(et, ranges, cadence_s):
    """The FFI holding a time: FFIs start on a fixed grid from their range's start.

    et: float, ET
    ranges: list of (et0, et1), the sector's FFI ranges
    cadence_s: float, s
    Returns: (start ET, end ET, index in the range) or None (no FFI then)
    """
    for a, b in ranges:
        if a <= et < b:
            k = int((et - a) // cadence_s)
            return a + k * cadence_s, a + (k + 1) * cadence_s, k
    return None


def dump_during(t0, t1, dumps, cadence_2min=120.0):
    """Whether a momentum dump hit the exposure t0..t1 (the dump table lists the affected 2-min cadences).

    t0, t1: float, ET
    dumps: sorted list of ET, the affected 2-min cadences' starts
    cadence_2min: float, s
    Returns: bool
    """
    if not dumps:
        return False
    i = int(np.searchsorted(dumps, t0 - cadence_2min))
    return i < len(dumps) and dumps[i] < t1


def dip_pct(drop_mag, dur_s, exposure_s, kept=1.0):
    """The dip of the star + asteroid light in one exposure if the whole star is hidden for dur_s: the light lost
    during the event (1 - 10^(-0.4 drop)) times the share of the exposure. Without the frame rejection (it removes
    part of a short dip; spacecams' docstring): an upper estimate.

    drop_mag: float, mag, the combined-light drop
    dur_s: float, s, the event's duration
    exposure_s: float, s, the exposure (cadence)
    kept: float, the share of the exposure kept on board (8/10 for TESS FFIs)
    Returns: float, %
    """
    lost = 1.0 - 10.0 ** (-0.4 * drop_mag)
    return 100.0 * lost * min(dur_s, exposure_s) / (exposure_s * kept)


def ffi_name(utc_start, sector, camera, ccd):
    """The calibrated FFI's file name at MAST, with '*' for the camera configuration number we do not know
    (e.g. tess2025146201246-s0092-4-2-*-s_ffic.fits; the time is the exposure start, rounded to the second).

    utc_start: str, 'YYYY-MM-DDTHH:MM:SS' (ISOC), the exposure start
    sector, camera, ccd: int
    Returns: str
    """
    import datetime as dt
    t = dt.datetime.strptime(utc_start[:19], "%Y-%m-%dT%H:%M:%S")
    return f"tess{t:%Y}{t.timetuple().tm_yday:03d}{t:%H%M%S}-s{int(sector):04d}-{camera}-{ccd}-*-s_ffic.fits"


def tesscut_url(ra_deg, dec_deg, sector, size=15):
    """MAST TESScut: a size x size cutout of the sector's FFIs around a position (the whole sector, a zip of FITS).

    ra_deg, dec_deg: float, deg
    sector: int
    size: int, pixels
    Returns: str
    """
    return f"{U.URL_TESSCUT}?ra={ra_deg:.6f}&dec={dec_deg:.6f}&y={size}&x={size}&sector={int(sector)}"


def record_fields(spice, fields, ra_deg, dec_deg, drop_mag, dur_s, miss_km, r_km):
    """The search's record fields of an event in an archive image (the pick's columns, same names and order).

    spice: the SPICE module (et2utc)
    fields: dict, Archive.event_fields of the event ('kept' read, not changed)
    ra_deg, dec_deg: float, deg, the star
    drop_mag: float, mag, the combined-light drop
    dur_s: float, s, the central duration
    miss_km: float, km, the observer's distance from the shadow axis
    r_km: float, km, the asteroid's radius
    Returns: dict (instrument, sector, camera, ccd, col, row, exposure_s, ffi_start_utc, ffi_offset_s, momentum_dump,
        chord_s, dip_pct, ffi_file, tesscut)
    """
    f = dict(fields)
    kept = f.pop("kept", 1.0)
    start = spice.et2utc(f.pop("ffi_start_et"), "ISOC", 1)
    x = miss_km / r_km if r_km > 0 else 1.0
    chord = float(dur_s) * (1.0 - x * x) ** 0.5 if x < 1.0 else 0.0
    dip = dip_pct(drop_mag, chord, f["exposure_s"], kept) if drop_mag == drop_mag else float("nan")
    return dict(instrument=f["instrument"], sector=f["sector"], camera=f["camera"], ccd=f["ccd"], col=f["col"],
                row=f["row"], exposure_s=f["exposure_s"], ffi_start_utc=start, ffi_offset_s=f["ffi_offset_s"],
                momentum_dump=f["momentum_dump"], chord_s=round(chord, 3), dip_pct=round(dip, 4),
                ffi_file=ffi_name(start, f["sector"], f["camera"], f["ccd"]),
                tesscut=tesscut_url(ra_deg, dec_deg, f["sector"]))


class Archive:
    """The archive test in a worker: each moment is tested with the sector exposing then (archive_opt's sectors).

    arch: dict, archive_opt()
    """

    def __init__(self, arch):
        self.arch = arch
        self.feet = {sc: footprint(sc) for sc in arch["sectors"]}

    def sector_at(self, et):
        """The sector whose FFI ranges hold a time, or None.

        et: float, ET
        Returns: int or None
        """
        for sc, v in self.arch["sectors"].items():
            if any(a <= et < b for a, b in v["ranges"]):
                return sc
        return None

    def coarse(self, U, ets, step_s):
        """(n, T) bool: in a camera's field of the sector exposing then (one grid step of slack at the ranges' ends);
        False while no FFI was taken.

        U: (n, T, 3) float, unit vectors observer -> asteroid
        ets: (T,) float, ET of the grid
        step_s: float, s, the grid step
        Returns: (n, T) bool
        """
        ets = np.asarray(ets)
        ok = np.zeros(U.shape[:2], bool)
        for sc, v in self.arch["sectors"].items():
            cols = np.zeros(len(ets), bool)
            for a, b in v["ranges"]:
                cols |= (ets >= a - step_s) & (ets < b + step_s)
            if cols.any():
                ok[:, cols] |= self.feet[sc].coarse(U[:, cols])
        return ok

    def event_fields(self, et, ra_deg, dec_deg):
        """The archive test of one event: the star on a CCD of the sector exposing then; the pick's fields.

        et: float, ET of the event
        ra_deg, dec_deg: float, deg, the star
        Returns: dict (instrument, sector, camera, ccd, col, row, exposure_s, kept, ffi_start_et, ffi_offset_s (s
            into the exposure), momentum_dump) or None (no FFI then, or not on a CCD)
        """
        sc = self.sector_at(et)
        if sc is None:
            return None
        px = self.feet[sc].pixels(ra_deg, dec_deg)
        if not px:
            return None
        v = self.arch["sectors"][sc]
        ex = exposure(et, v["ranges"], v["cadence_s"])
        p = px[0]
        return dict(instrument=self.arch["instrument"], sector=sc, camera=p["camera"], ccd=p["ccd"], col=p["col"],
                    row=p["row"], exposure_s=v["cadence_s"], kept=v["kept"], ffi_start_et=ex[0],
                    ffi_offset_s=round(et - ex[0], 1), momentum_dump=dump_during(ex[0], ex[1], self.arch["dumps"]))


_ARCH = {}


def archive(arch):
    """Archive of archive_opt's dict, made once per process (per instrument and sectors).

    arch: dict, archive_opt()
    Returns: Archive
    """
    key = (arch["instrument"], tuple(sorted(arch["sectors"])))
    if key not in _ARCH:
        _ARCH[key] = Archive(arch)
    return _ARCH[key]
