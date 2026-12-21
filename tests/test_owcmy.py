"""owcmy.py: the user's own OccultWatcher API key (stored mode 600, masked, checked) and the My Events request (the
key in the OW-ApiKey header, never in the URL; 401 -> LoginNeeded). A stand-in replaces the network."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import io, json, os, stat, sys, tempfile, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import owcmy as O, urls as U

os.environ.pop(O.ENV, None)
d = tempfile.mkdtemp()
p = os.path.join(d, "cfg", "owc.json")
O.key_file = lambda: p                                  # never the user's own settings folder
KEY = "0123456789abcdef0123456789abcdef"                   # made up
assert O.looks_valid(KEY) and O.looks_valid("01234567-89ab-cdef-0123-456789abcdef") and not O.looks_valid("iotahub_x_y")
assert O.api_key(p) == "" and O.load_config(p) == {}
O.save_key(KEY, p)
assert stat.S_IMODE(os.stat(p).st_mode) == 0o600 and O.api_key(p) == KEY
assert O.masked(KEY) == "0123…****" and KEY not in O.masked(KEY) and O.masked("") == ""
os.environ[O.ENV] = "f" * 32
assert O.api_key(p) == "f" * 32
os.environ.pop(O.ENV)
O.save_key("", p)
assert not os.path.exists(p)

seen = []
class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False
def opener(req, timeout):
    seen.append((req.full_url, dict(req.header_items())))
    if req.get_header("Ow-apikey") != KEY:
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
    return Resp(json.dumps([{"Id": "x", "Object": "(3200) Phaethon", "EventTimeUtc": "2026-11-02T02:41:12.25"}]).encode())
ev = O.events(KEY, opener)
assert ev[0]["Object"] == "(3200) Phaethon"
url, hdr = seen[0]
assert url == U.URL_OWC_MY_EVENTS + "events/list" and KEY not in url and hdr.get("Ow-apikey") == KEY
try:
    O.events("e" * 32, opener)
    raise AssertionError("401 not raised")
except O.LoginNeeded as ex:
    assert "did not accept" in str(ex)
try:
    O.get("events/list", "", opener)
    raise AssertionError("no key: must refuse before any request")
except O.LoginNeeded:
    assert len(seen) == 2
# the tables' OWC line from My Events: one details-list request, a copy for an hour, matched by asteroid, time, star
from pysyzygos import owc
EVS = [dict(Id="5d3e1b7a-0000-0000-0000-000000000001", OwcId="2132-3200-113475-649342-U113475", Object="(3200) Phaethon",
            EventTimeUtc="2026-11-02T02:41:12.25", RAJ2000Hours=7.5, DEJ2000Deg=20.0, Feed="IBEROC",
            OneSigmaErrorWidthKm=3.1, Stations=[
                dict(StationName="Home", IsOwnStation=True, EventTimeUtc="2026-11-02T02:41:15.0", ChordOffsetKm=-2.5,
                     StationPos=0, Report=4),
                dict(StationName="Other", IsOwnStation=False, EventTimeUtc="2026-11-02T02:41:10.0", ChordOffsetKm=12.0,
                     StationPos=1, Report=0)]),
       dict(Id="x2", OwcId="other-star", Object="(3200) Phaethon", EventTimeUtc="2026-11-02T02:43:00",
            RAJ2000Hours=7.6, DEJ2000Deg=20.0, Stations=[])]
calls = []
class R2(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False
def op2(req, timeout):
    calls.append(req.full_url)
    assert req.full_url.endswith("events/details-list") and req.get_header("Ow-apikey") == KEY
    return R2(json.dumps(EVS).encode())
f = tempfile.mkdtemp()
rec = dict(target_id="3200", best_utc="2026-11-02T02:41:14.900", star_ra=112.5 + 0.3 / 3600, star_dec=20.0)
ev, how = O.match(rec, EVS)
assert ev["OwcId"].startswith("2132") and how == "star"                 # the other star of the same asteroid: not it
assert O.match(dict(rec, star_ra="", star_dec=""), EVS)[1] == "time"
assert O.match(dict(rec, best_utc="2026-11-02T03:30:00"), EVS) == (None, None)
assert O.match(dict(rec, target_id="3201"), EVS) == (None, None)
other = dict(rec, target_id="99999")
res = O.check([rec, other], f, key=KEY, opener=op2)
assert res["found"] == 1 and res["missing"] == 2 and res["announced"] == 2 and res["fetched"] and len(calls) == 1, res
assert owc.load(f)[owc.key(other)]["event"] is None                      # not announced: kept as looked up
res2 = O.check([rec, other], f, key=KEY, opener=op2)
assert not res2["requested"] and res2["cached"] == 2 and len(calls) == 1, res2   # all known: no request
new = dict(rec, best_utc="2026-11-03T05:00:00.000")
res3 = O.check([rec, other, new], f, key=KEY, opener=op2)
assert res3["requested"] and res3["missing"] == 1 and not res3["fetched"] and len(calls) == 1, res3   # the hour's copy
O.check([rec], f, force=True, key=KEY, opener=op2)
assert len(calls) == 2
cache = owc.load(f)
label, tip, url = owc.info("3200", rec["best_utc"], cache)
assert label == "OWC IBEROC · 2 stations" and url.endswith("2132-3200-113475-649342-U113475"), (label, url)
assert "Home (yours): -2.5 km from the center line, in the shadow path, reported: positive" in tip, tip
assert "from your My Events" in tip and "3.1 km (1 sigma)" in tip
assert owc.cached_id(rec, f) == "2132-3200-113475-649342-U113475"       # the Tangra report's owcEventId
assert O.clear(f) == 3 and owc.load(f) == {} and not os.path.exists(os.path.join(f, O.COPY))
O.check([rec], f, key=KEY, opener=op2)
assert len(calls) == 3                                                    # cleared: asked again
# right-click: one event looked up again (a fresh request even within the hour), its record found in the favorites
favs = [dict(record=rec)]
assert O.find_record("3200", "2026-11-02T02:41:14.900", f, favs=favs) is rec
assert O.find_record("3200", "2026-11-02T05:00:00", f, favs=favs) is None
n0 = len(calls)
out = O.recheck(rec, f, key=KEY, opener=op2)
assert out["ok"] and out["found"] and out["label"].startswith("OWC IBEROC") and len(calls) == n0 + 1, out
miss = O.recheck(dict(rec, target_id="3201"), f, key=KEY, opener=op2)
assert miss["ok"] and not miss["found"] and "Not among your 2 announced" in miss["msg"] and len(calls) == n0 + 2
from pysyzygos import report as Rp
Rp._OWC.clear()
cwd = os.getcwd(); os.chdir(f)
try:
    line = Rp.owc_line(dict(tid="3200", utc="2026-11-02T02:41:14.900"))
finally:
    os.chdir(cwd)
assert 'data-tid="3200"' in line and 'data-utc="2026-11-02T02:41:14.900"' in line and "Right-click" in line, line
assert "contextmenu" in Rp.OWC_JS and "/api/owc/recheck" in Rp.OWC_JS
assert "again?\\n" in Rp.OWC_JS and "again?\n" not in Rp.OWC_JS    # a JavaScript \\n, not a line break inside a string
print("OWCMY TESTS PASSED")
