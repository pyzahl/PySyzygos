"""spacecams.py: the archive pick's space camera data (TESS): instrument data, MIT's timing tables (FFI ranges, momentum
dumps), the FFI grid (checked on (934) Thuringia 2025-05-26: FFI 20:12:45.9 = range start + 2443 x 200 s), dip
estimate, file names. The footprint (tess-point, optional) only when it is installed: the Thuringia star must fall on
camera 4, CCD 2. No network: the tables are given as text."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import datetime as dt, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import spacecams as SC, cameras

inst = SC.instrument("tess")
assert inst["key"] == "TESS" and inst["spacecraft"] == "TESS" and inst["pixels"] == [2048, 2048]
assert SC.ffi_cadence_s(inst, 1) == 1800 and SC.ffi_cadence_s(inst, 27) == 600 and SC.ffi_cadence_s(inst, 92) == 200
assert SC.kept_fraction(inst, 200.0) == 0.8 and SC.kept_fraction(inst, 20.0) == 1.0       # 20-s data: no rejection
try:
    SC.instrument("nope")
    raise AssertionError("unknown instrument accepted")
except KeyError as ex:
    assert "TESS" in str(ex)
assert any("CCID-80" in s[0] for s in cameras.SENSORS)                                    # in the camera list too

FFI = """Sector,Orbit,Start Time,End Time
91,190,2025-04-10 00:00:00,2025-04-20 00:00:00
92,191,2025-05-07 11:09:27,2025-05-14 00:09:27
92,192,2025-05-21 04:29:26,2025-05-27 10:32:46
"""
DUMPS = """#
#  Times of cadences affected by momentum dumps
#  Fields are UTC, TJD, spacecraft time, cadence number, FFI number
#
2025-05-26 20:14:00.000000 UTC, 0, 0, 0, 0
2025-05-26 22:00:00.000000 UTC, 0, 0, 0, 0
"""
t = SC.parse_ffi_times(FFI)
assert t[92] == [("2025-05-07 11:09:27", "2025-05-14 00:09:27"), ("2025-05-21 04:29:26", "2025-05-27 10:32:46")]
assert SC.sector_window(92, t) == ("2025-05-07 11:09:27", "2025-05-27 10:32:46") and SC.sector_window(1, t) is None
d = SC.parse_dumps(DUMPS)
assert d == ["2025-05-26 20:14:00.000000", "2025-05-26 22:00:00.000000"]


class Spice:                                               # str2et stand-in: UTC seconds (no leap seconds needed)
    @staticmethod
    def str2et(s):
        s = s.replace("T", " ")[:26]
        fmt = "%Y-%m-%d %H:%M:%S.%f" if "." in s else "%Y-%m-%d %H:%M:%S"
        return (dt.datetime.strptime(s, fmt) - dt.datetime(2000, 1, 1, 12)).total_seconds()


folder = tempfile.mkdtemp()
os.makedirs(os.path.join(folder, SC.FOLDER))
for name, text in ((SC.FFI_FILE, FFI), (SC.DUMP_FILE, DUMPS)):
    with open(os.path.join(folder, SC.FOLDER, name), "w") as f:
        f.write(text)
assert SC.sectors_in(t, "2025-05-20", "2025-05-22") == [92] and SC.sectors_in(t, "2025-05-15", "2025-05-20") == []
assert SC.sectors_in(t, "2025-04-15T00:00:00", "2025-05-08") == [91, 92]
arch = SC.archive_opt("TESS", Spice, folder, sector=92, fetch=False, log=lambda m: None)
v = arch["sectors"][92]
assert v["cadence_s"] == 200 and v["kept"] == 0.8 and len(v["ranges"]) == 2 and len(arch["dumps"]) == 2
assert arch["window"] == ("2025-05-07 11:09:27", "2025-05-27 10:32:46")
Spice.et2utc = staticmethod(lambda et, f, p: (dt.datetime(2000, 1, 1, 12) + dt.timedelta(seconds=et)).strftime(
    "%Y-%m-%dT%H:%M:%S"))
both = SC.archive_opt("TESS", Spice, folder, et0=Spice.str2et("2025-04-15 00:00:00"),
                      et1=Spice.str2et("2025-05-08 00:00:00"), fetch=False, log=lambda m: None)
assert sorted(both["sectors"]) == [91, 92] and both["sectors"][91]["cadence_s"] == 200
assert "sectors 91, 92" in SC.describe(both)
none = SC.archive_opt("TESS", Spice, folder, et0=Spice.str2et("2025-05-15 00:00:00"),
                      et1=Spice.str2et("2025-05-20 00:00:00"), fetch=False, log=lambda m: None)
assert none["sectors"] == {} and none["window"] is None and "no full-frame" in SC.describe(none)
arch["ranges"], arch["cadence_s"] = v["ranges"], v["cadence_s"]     # (one sector's, for the functions below)
ev = Spice.str2et("2025-05-26 20:13:51")
ex = SC.exposure(ev, arch["ranges"], arch["cadence_s"])
assert ex[2] == 2443 and abs(ex[0] - Spice.str2et("2025-05-26 20:12:46")) < 0.5, ex   # Thuringia's FFI
assert SC.exposure(Spice.str2et("2025-05-17 00:00:00"), arch["ranges"], 200.0) is None   # between the parts
assert SC.dump_during(ex[0], ex[1], arch["dumps"])                                     # 20:14:00 is inside
assert not SC.dump_during(ex[0] - 3600, ex[1] - 3600, arch["dumps"])
assert SC.ffi_name("2025-05-26T20:12:46.0", 92, 4, 2) == "tess2025146201246-s0092-4-2-*-s_ffic.fits"
u = SC.tesscut_url(341.398207, -10.913941, 92)
assert u.startswith(SC.U.URL_TESSCUT + "?ra=341.398207&dec=-10.913941") and u.endswith("sector=92")
# dip: drop 3.44 mag (the star ~96 % of the light), 2.2 s of 200 s with 8/10 kept: ~1.3 %
p = SC.dip_pct(3.44, 2.2, 200.0, 0.8)
assert 1.30 < p < 1.36, p
assert abs(SC.dip_pct(10.0, 500.0, 200.0) - 100 * (1 - 10 ** -4)) < 1e-9             # longer than the exposure

if SC.available():
    fp = SC.Footprint(92)
    px = fp.pixels(341.398207, -10.913941)                  # Gaia DR3 2607766874976769792 at the event
    assert px and px[0]["camera"] == 4 and px[0]["ccd"] == 2, px
    import numpy as np
    star = SC._unit(341.398207, -10.913941)
    away = -fp.boresights[:1]                               # opposite a camera: outside every camera
    assert fp.coarse(star)[0] and not fp.coarse(away)[0]
    assert fp.pixels(0.0, 89.0) == [] or True               # (any position: no exception)
    A = SC.archive(SC.archive_opt("TESS", Spice, folder, sector=92, fetch=False, log=lambda m: None))
    assert A.sector_at(ev) == 92 and A.sector_at(Spice.str2et("2025-05-17 00:00:00")) is None
    f = A.event_fields(ev, 341.398207, -10.913941)
    assert f["sector"] == 92 and f["camera"] == 4 and f["ccd"] == 2 and abs(f["ffi_offset_s"] - 65.0) < 0.6, f
    assert f["momentum_dump"] and f["kept"] == 0.8 and f["exposure_s"] == 200
    assert A.event_fields(Spice.str2et("2025-05-17 00:00:00"), 341.398207, -10.913941) is None   # no images then
    grid = np.array([ev - 600, ev, Spice.str2et("2025-05-17 00:00:00")])
    m = A.coarse(np.repeat(star[None], 3, axis=1), grid, 600.0)
    assert m.tolist() == [[True, True, False]], m
    try:
        SC.Footprint(99999)
        raise AssertionError("unknown sector accepted")
    except ValueError:
        pass
    print("test_spacecams: footprint checked with tess-point")
else:
    print("test_spacecams: tess-point not installed: footprint not checked (pip install \"pysyzygos[space]\")")
# the search's record fields (same names and order as the pick's columns)
t0 = Spice.str2et("2025-05-26T20:12:46")
f = dict(instrument="TESS", sector=92, camera=4, ccd=2, col=577.2, row=895.4, exposure_s=200.0, kept=0.8,
         ffi_start_et=t0, ffi_offset_s=65.0, momentum_dump=False)
rf = SC.record_fields(Spice, f, 341.398, -10.914, 3.44, 2.81, 13.71, 28.65)
assert list(rf) == ["instrument", "sector", "camera", "ccd", "col", "row", "exposure_s", "ffi_start_utc",
                    "ffi_offset_s", "momentum_dump", "chord_s", "dip_pct", "ffi_file", "tesscut"], list(rf)
assert rf["ffi_start_utc"].startswith("2025-05-26T20:12:46") and "kept" in f, rf
assert abs(rf["chord_s"] - 2.81 * (1 - (13.71 / 28.65) ** 2) ** 0.5) < 1e-3 and 1.3 < rf["dip_pct"] < 1.6, rf
assert rf["ffi_file"].startswith("tess2025146201246-s0092-4-2-"), rf
assert SC.record_fields(Spice, f, 0, 0, 3.0, 2.0, 40.0, 28.65)["chord_s"] == 0.0     # outside the shadow
# the equipment the camera field sets (Site tab locks it)
eq = SC.site_equipment("TESS")
assert eq["aperture_cm"] == 10.5 and eq["focal_mm"] == 147.0 and eq["sensor_mm"] == (62.0, 62.0), eq
assert eq["mag_limit"] > 0 and eq["frames"] == 1, eq

# the spacecraft drawings (Site tab, in the map's place): valid SVG for every preset and an own orbit
import xml.etree.ElementTree as ET
from pysyzygos import spacecraft, spacecraft_art
for k in list(spacecraft.PRESETS) + ["", "-12345"]:
    ET.fromstring(spacecraft_art.svg(k, f"{k} <&>", ["a long line " * 12, ""]))
print("test_spacecams: record fields, equipment, drawings")
print("test_spacecams: all passed")
