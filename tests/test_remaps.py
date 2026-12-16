"""remaps.py (`pysyzygos maps`): how events are named, which saved events a call takes (last run, a run, the whole list,
reruns), the star's other proper motions from the record, and the files still missing. Made-up events, no SPICE."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys, tempfile, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import db, pmcheck, remaps as M

# --- an event as given on the command line
assert M.parse_event("166") == ("166", "")
assert M.parse_event("166@2026-12-17 03:37") == ("166", "2026-12-17T03:37")
assert M.parse_event("2026 ED138|2026-12-17T03:37:00") == ("2026 ED138", "2026-12-17T03:37:00")
assert M.parse_event("maps/166_20261217T0337_at-Alpha_globe.svg") == ("166", "2026-12-17T03:37")
assert M.parse_event("P-Jupiter_20261223T2359_at-Beta.kml") == ("P-Jupiter", "2026-12-23T23:59")

# --- the saved events
d = tempfile.mkdtemp(); path = os.path.join(d, "t.db")
con = db.connect(path)


def run(site, events):
    """One search with its events [(target, utc)]."""
    s = dict(site=dict(name=site, lat=40.0, lon=9.0, ele=100.0), run_utc="2026-12-16T00:00:00", window_start="2026-12-16", window_days=3)
    rid, _ = db.start_run(con, "corridor")
    for t, utc in events:
        db.add_event(con, rid, dict(target_id=t, target_name=f"{t} Test", best_utc=utc, site_name=site))
    db.finish_run(con, rid, s)
    return rid


a = run("Alpha", [("166", "2026-12-17T03:37:00.000"), ("5", "2026-12-18T01:00:00.000")])
b = run("Beta", [("166", "2026-12-17T03:38:00.000"), ("P:Jupiter", "2026-12-18T02:00:00.000")])
c = run("Beta", [("166", "2026-12-17T03:38:01.000")])                          # the same event searched again
key = lambda evs: [(e["run"], e["stem"]) for e in evs]
last = M.load_events(con)
assert key(last) == [(c, "166_20261217T0338_at-Beta")], key(last)               # default: the last search
assert len(M.load_events(con, run=a)) == 2
alle = M.load_events(con, everything=True)
assert len(alle) == 4 and [e["run"] for e in alle if e["stem"] == "166_20261217T0338_at-Beta"] == [c]    # the later run
assert {e["site_name"] for e in alle} == {"Alpha", "Beta"}
pick = lambda *x: [e["stem"] for e in alle if M.matches(e, [M.parse_event(i) for i in x])]
assert len(pick("166")) == 2 and pick("166@2026-12-17T03:37") == ["166_20261217T0337_at-Alpha"]
assert pick("P-Jupiter", "P:Jupiter@2026-12-19") == ["P-Jupiter_20261218T0200_at-Beta"]
assert pick("16") == []
lst = M.list_runs(con)
assert len(lst) == 3 and "Beta" in lst[0] and "1 events" in lst[0], lst
con.close()

# --- other proper motions: back from the text pmcheck writes
years = 11.0
ests = [dict(label="UCAC5", pmra=-4.0, pmdec=-13.0, err=1.7, east=0.0, north=0.0),
        dict(label="UCAC4 J2000 to Gaia (as Occult)", pmra=2.0, pmdec=-14.5, err=None, east=6.0 * years, north=-1.5 * years)]
rec = dict(best_et=(2027.0 - 2000.0) * 365.25 * 86400, star_pmra=-4.0, star_pmdec=-13.0, star_pm_alts=pmcheck.summary(ests, "UCAC5"))
got = M.pm_alternatives(rec)
assert [g["label"] for g in got] == [e["label"] for e in ests], got
assert all(abs(g[k] - e[k]) < 1e-6 for g, e in zip(got, ests) for k in ("east", "north")), got
assert M.pm_alternatives(dict(best_et=0.0, star_pm_alts=None)) == []

# --- the files to make: what makes sense at the site, and only missing ones on request
R = M.Redraw.__new__(M.Redraw)
open(os.path.join(d, "x.kml"), "w").close()
R.S = types.SimpleNamespace(SITE_BODY="earth", LOCAL=object(), config=types.SimpleNamespace(map_dir=d))
K = ("kml", "globe", "preview")
assert R.wanted(dict(stem="x"), K) == list(K) and R.wanted(dict(stem="x"), K, missing=True) == ["globe", "preview"]
R.S.SITE_BODY = "mars"
assert R.wanted(dict(stem="x"), K) == ["kml", "preview"]
R.S.SITE_BODY, R.S.LOCAL = "space", None
assert R.wanted(dict(stem="x"), K) == []
print("remaps ok")
