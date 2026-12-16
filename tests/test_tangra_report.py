"""tangra_report.py: check, complete (from a favorite, its site, the observer's settings; never overwriting what the
sender gave) and store a Tangra JSON report; the spec's own example passes the check."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import copy, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import tangra_report as TR

# the spec's example (json-report-format.html, "A positive observation with one event"), shortened optionalData
SPEC = {
    "reportData": {
        "formatVersion": 1, "result": "Positive",
        "event": {"date": "2026-08-19", "predictedTimeAtSiteUtc": "2026-08-19T10:27:31.000Z"},
        "asteroid": {"number": 60, "name": "Echo"},
        "star": {"catalogue": "UCAC4", "number": "361-172758"},
        "observers": {"names": ["Hanna Observer"], "moreThanListed": False},
        "site": {"location": "Dunedin, New Zealand", "longitude": 170.503611, "latitude": -45.874167,
                 "altitudeMetres": 12, "datum": "WGS84"},
        "telescope": {"apertureCm": 20.3, "type": "SCT"},
        "timing": {"method": "VideoFrameAnalysis", "source": "GpsTimeInserted", "device": "IOTA-VTI"},
        "conditions": {"stability": "SlightFlickering", "transparency": "Clear"},
        "comments": "Star faint, 2x integration.",
        "events": [{"secondStar": False, "d": {"timeUtc": "2026-08-19T10:27:31.245Z", "errorSeconds": 0.04},
                    "r": {"timeUtc": "2026-08-19T10:27:35.805Z", "errorSeconds": 0.04}, "snr": 7.4}]},
    "optionalData": {"generator": {"application": "Tangra", "version": "4.0.1", "addin": "TOTA"},
                     "submission": {"region": "Australasia", "station": "Home", "stationNo": 2}}}

assert TR.check(SPEC) == [], TR.check(SPEC)

# a negative: events [] passes, events with a positive's entries do not
neg = copy.deepcopy(SPEC)
neg["reportData"].update(result="Negative", events=[])
assert TR.check(neg) == []
neg["reportData"]["events"] = SPEC["reportData"]["events"]
assert any("negative" in p for p in TR.check(neg))

# bad values: closed list, time format, error, D == R
bad = copy.deepcopy(SPEC)
bad["reportData"]["telescope"]["type"] = "Cassegrain"
e = bad["reportData"]["events"][0]
e["d"]["timeUtc"] = "2026-08-19 10:27:31"
e["r"]["errorSeconds"] = 0.0
probs = TR.check(bad)
assert any("telescope.type" in p for p in probs) and any("ISO 8601" in p for p in probs) \
    and any("errorSeconds" in p for p in probs), probs

# what PyStarLight sends: the analysis part only, the rest null
psl = {"reportData": {"formatVersion": 1, "result": "Positive", "asteroid": None, "star": None,
                      "timing": {"method": "VideoFrameAnalysis", "source": "GpsOtherLinking", "device": "GPS"},
                      "events": [{"secondStar": False, "d": {"timeUtc": "2026-11-29T08:38:44.100Z", "errorSeconds": 0.02},
                                  "r": {"timeUtc": "2026-11-29T08:38:44.900Z", "errorSeconds": 0.03}, "snr": 9.1}]},
       "optionalData": {"generator": {"application": "PyStarLight", "version": "0.3.0"},
                        "timing": {"exposureSeconds": 0.05, "videoSystem": "Digital", "videoFileFormat": "SER"}}}
missing = TR.check(psl)
for m in ("asteroid.name", "star.catalogue", "observers.names", "site.longitude", "telescope.apertureCm",
          "site.location", "telescope.type"):
    assert any(m in p for p in missing), (m, missing)

fav = {"key": "43169_20261129T0838", "version": "1.7.1", "phys": {"orbit": ["JPL#53", "ref"]},
       "record": {"target_id": "43169", "target_name": "43169 (1999 XE167)", "best_utc": "2026-11-29T08:38:44.487",
                  "star": "609148653178171136", "star_ucac4": "", "star_tyc": "1234-567-1", "star_hip": ""},
       "site": {"name": "Test site", "lat": 41.5, "lon": -73.25, "ele": 30.0}}
site = {"aperture_cm": 10.7, "location": "Testtown, NY, USA"}
settings = {"observers": ["Ann Observer"], "telescope_type": "Refractor", "region": "NorthAmerica"}
done, origins = TR.complete(psl, fav, site, settings, owc_id="2116-43169-1")
assert TR.check(done) == [], TR.check(done)
rd, od = done["reportData"], done["optionalData"]
assert rd["asteroid"] == {"number": 43169, "name": "1999 XE167"}, rd["asteroid"]
assert rd["star"] == {"catalogue": "TYC", "number": "1234-567-1"}          # no UCAC4: TYC before Gaia
assert rd["event"] == {"date": "2026-11-29", "predictedTimeAtSiteUtc": "2026-11-29T08:38:44.487Z"}
assert rd["site"]["longitude"] == -73.25 and rd["site"]["datum"] == "WGS84" and rd["site"]["location"] == "Testtown, NY, USA"
assert rd["telescope"] == {"apertureCm": 10.7, "type": "Refractor"} and rd["comments"] == ""
assert rd["timing"]["source"] == "GpsOtherLinking"                          # the sender's value kept
assert rd["events"] == psl["reportData"]["events"]
assert od["prediction"] == {"owcEventId": "2116-43169-1"} and "source" not in od["prediction"]
assert od["pysyzygos"]["favorite"] == "43169_20261129T0838" and od["pysyzygos"]["orbit"] == "JPL#53"
assert od["submission"] == {"station": "Test site", "region": "NorthAmerica"}
assert origins["reportData.asteroid.name"] == "favorite" and origins["reportData.telescope.type"] == "settings" \
    and "reportData.timing.source" not in origins and "reportData.events" not in origins
assert psl["reportData"]["asteroid"] is None                                 # the input is not changed

# never overwrite: the spec's complete report stays as it is
same, o2 = TR.complete(SPEC, fav, site, settings)
assert same["reportData"] == SPEC["reportData"], "complete() changed a sender's value"
assert set(o2) <= {"optionalData.pysyzygos"}, o2

# store: a folder per report with its files; refusals
d = tempfile.mkdtemp()
p = TR.store(json.dumps(psl).encode(), [("lightcurve", "../evil/lc.csv", b"t,f\n"), ("log", "psl_log.txt", b"log"),
                                       ("attachment", "plot.png", b"png")], d)
assert p.endswith(TR.REPORT_SUFFIX) and sorted(os.listdir(p)) == ["lc.csv", "plot.png", "psl_log.txt",
                                                                  "received.json", "report.json"], os.listdir(p)
for files, msg in (([("lightcurve", "lc.txt", b"")], "must be .csv"), ([("attachment", "x.exe", b"")], "not accepted"),
                   ([("log", "a_log.txt", b""), ("log", "b_log.txt", b"")], "more than one"),
                   ([("video", "x.ser", b"")], "unknown part")):
    try:
        TR.store(json.dumps(psl).encode(), files, d)
        raise AssertionError(msg)
    except ValueError as ex:
        assert msg in str(ex), (msg, ex)
for body in (b"{not json", b'{"reportData": 1}'):
    try:
        TR.store(body, [], d)
        raise AssertionError(body)
    except ValueError:
        pass
lst = TR.reports(d)
assert len(lst) == 1 and lst[0]["generator"] == "PyStarLight 0.3.0" and lst[0]["date"] == "2026-11-29", lst
print("test_tangra_report: ok")

# the Observation Manager's defaults: only empty fields, marked; settings for complete() from report fields
from pysyzygos import obsreport as O
f, og = O.apply_defaults(dict(observer1="", camera="QHY174 GPS", telescope=""),
                         dict(observer1="Ann Observer", camera="ignored", telescope="3", region="Europe"))
assert f["observer1"] == "Ann Observer" and f["camera"] == "QHY174 GPS" and f["telescope"] == "3"
assert og == {"observer1": "defaults", "telescope": "defaults"}, og
st = O.tangra_settings(dict(observer1="Ann Observer", observer2="Bob", more_obs="", nearest_city="Testtown",
                            country="US", datum="", telescope="3", lat="41.5", email="a@b.c"), dict(region="Europe"))
assert st == dict(observers=["Ann Observer", "Bob"], more_than_listed=False, location="Testtown, US", datum="WGS84",
                  telescope_type="SCT", region="Europe", email="a@b.c"), st
print("test_tangra_report: defaults ok")

# from the report form: words for the codes, times on the date, R after midnight, the sender's values win
form = dict(outcome="POSITIVE", asteroid_number="43169", asteroid_name="1999 XE167", star="339-098595",
            gaia_id="609148653178171136", date="2026-11-29", predict_time="23:59:59.5", observer1="Ann Observer",
            nearest_city="Testtown", country="US", lat="41.5", lon="-73.25", alt_m="30", datum="", telescope="3",
            aperture_cm="10.7", method="a", d_time="23:59:59.600", d_acc="0.03", r_time="00:00:00.400", r_acc="0.0004",
            snr="9.1", transparency="1", stability="2", comments="", station="Test site", camera="QHY174 GPS",
            exp_time="0.05", start_obs="23:58:00", end_obs="00:02:00")
js = TR.from_fields(form)
rd = js["reportData"]
assert rd["star"] == {"catalogue": "UCAC4", "number": "339-098595"} and rd["telescope"] == {"apertureCm": 10.7, "type": "SCT"}
assert rd["site"]["datum"] == "WGS84" and rd["site"]["location"] == "Testtown, US"
assert rd["conditions"] == {"stability": "SlightFlickering", "transparency": "Clear"}
ev = rd["events"][0]
assert ev["d"]["timeUtc"] == "2026-11-29T23:59:59.600Z" and ev["r"]["timeUtc"] == "2026-11-30T00:00:00.400Z", ev
assert ev["r"]["errorSeconds"] == 0.001 and ev["snr"] == 9.1
probs = TR.check(js)
assert probs == ["missing: reportData.timing.source", "missing: reportData.timing.device"], probs
sent = {"reportData": {"timing": {"method": "VideoFrameAnalysis", "source": "GpsOtherLinking", "device": "GPS"},
                       "events": [{"secondStar": False, "d": {"timeUtc": "2026-11-29T23:59:59.610Z", "errorSeconds": 0.02},
                                   "r": {"timeUtc": "2026-11-30T00:00:00.390Z", "errorSeconds": 0.02}, "snr": 10.0}]},
        "optionalData": {"generator": {"application": "PyStarLight", "version": "0.3.0"}}}
both = TR.from_fields(form, received=sent)
assert TR.check(both) == [] and both["reportData"]["events"] == sent["reportData"]["events"]
assert both["optionalData"]["generator"]["application"] == "PyStarLight"
neg = TR.from_fields(dict(form, outcome="NEGATIVE"), received={"reportData": {"timing": sent["reportData"]["timing"]}})
assert neg["reportData"]["events"] == [] and TR.check(neg) == [], TR.check(neg)
# the form's timing source and device (IOTA Hub requires both): its own choice counts, lists as the spec's
own = dict(form, timing_source="GpsTimeInserted", timing_device="IOTA-VTI")
assert TR.check(TR.from_fields(own)) == []
assert TR.from_fields(own, received=sent)["reportData"]["timing"] == sent["reportData"]["timing"]    # not edited
assert TR.from_fields(own, received=sent, edited=["timing_source", "timing_device"])["reportData"]["timing"] == dict(
    method="VideoFrameAnalysis", source="GpsTimeInserted", device="IOTA-VTI")
assert set(O.TIMING_SOURCE) - {""} == set(TR.CLOSED["timing.source"])
assert set(O.TIMING_DEVICE) - {""} == set(TR.CLOSED["timing.device"])
ed = TR.from_fields(dict(own, d_time="23:59:59.700", comments="mine"), received=sent, edited=["d_time", "comments"])
assert ed["reportData"]["events"][0]["d"] == dict(timeUtc="2026-11-29T23:59:59.700Z", errorSeconds=0.02), ed
assert ed["reportData"]["events"][0]["snr"] == 10.0 and ed["reportData"]["comments"] == "mine"
assert O.from_tangra({"reportData": {}})[0] == {}
# a pushed report: form -> report -> the same form fields; listed in the inbox with the analyses and read from there
g, note, og = O.from_tangra(dict(TR.from_fields(own)))
for k in ("asteroid_number", "asteroid_name", "date", "observer1", "nearest_city", "country", "telescope", "method",
          "timing_source", "timing_device", "d_time", "r_time", "transparency", "stability", "camera", "outcome"):
    assert g[k] == own[k], (k, g.get(k), own[k])
assert float(g["lat"]) == 41.5 and float(g["lon"]) == -73.25 and g["duration"] == 0.8 and g["datum"] == "", g
assert og["d_time"] == "analysis" and og["lat"] == og["camera"] == "recording" and g["star"] == "UCAC4 339-098595"
d2 = tempfile.mkdtemp()
p2 = TR.store(json.dumps(TR.from_fields(own)).encode(), [("log", "a_log.txt", b"log")], d2)
assert [(x["path"], x["object"], x["files"]) for x in O.inbox(d2)] == [(p2, "43169 1999 XE167", 1)], O.inbox(d2)
assert O.from_received(p2)[0]["d_time"] == "23:59:59.600"
print("test_tangra_report: from the form ok")
