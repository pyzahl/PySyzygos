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
arch = SC.archive_opt("TESS", 92, Spice, folder, fetch=False, log=lambda m: None)
assert arch["cadence_s"] == 200 and arch["kept"] == 0.8 and len(arch["ranges"]) == 2 and len(arch["dumps"]) == 2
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
    try:
        SC.Footprint(99999)
        raise AssertionError("unknown sector accepted")
    except ValueError:
        pass
    print("test_spacecams: footprint checked with tess-point")
else:
    print("test_spacecams: tess-point not installed: footprint not checked (pip install \"pysyzygos[space]\")")
print("test_spacecams: all passed")
