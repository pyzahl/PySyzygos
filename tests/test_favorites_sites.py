"""One event at several sites of one results list (Automation): map files per site, the star button finds the row's
own site's event, one favorite per event and site, memo 'also at: ...', a Site column in Results."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys, tempfile
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import favorites as F, db, report as R

tmp = tempfile.mkdtemp()
maps, fav = os.path.join(tmp, "maps"), os.path.join(tmp, "favorites")
os.makedirs(maps)

# map file names: the site after the stamp; lookups prefer the row's site, else the files without a site (older runs)
assert R.site_slug("Seewis Obs. (Dome 2)") == "Seewis-Obs-Dome-2" and "_" not in R.site_slug("a_b")
assert R.map_stem("17834", "2026-10-03T02:53:07", "Site 2") == "17834_20261003T0253_at-Site-2"
assert R.map_stem("P:Jupiter", "2026-10-03T02:53:07") == "P-Jupiter_20261003T0253"
for site in ("Site 2", "Site 4"):
    for ext in ("kml", "svg"):
        open(os.path.join(maps, R.map_stem("17834", "2026-10-03T02:53:07", site) + "." + ext), "w").write(site)
    open(os.path.join(maps, R.map_stem("17834", "2026-10-03T02:53:07", site) + "_globe.svg"), "w").write(site)
open(os.path.join(maps, "17834_20261003T0253.kml"), "w").write("old")
when = datetime(2026, 10, 3, 2, 53)
assert R.find_kml(maps, "17834", when, site="Site 2").endswith("_at-Site-2.kml")
assert R.find_kml(maps, "17834", when, "svg", site="Site 4").endswith("_at-Site-4.svg")
assert R.find_kml(maps, "17834", when, "globe", site="Site 4").endswith("_at-Site-4_globe.svg")
assert R.find_kml(maps, "17834", when, site="Site 3").endswith("17834_20261003T0253.kml"), "no own file: the old one"
assert R.find_kml(maps, "17834", when, "svg", site="Site 3") is None, "never another site's preview"
assert R.find_kml(maps, "17834", when, "svg") is not None, "no site given: any"

# a list with the event at three sites (Automation order 2, 3, 4)
con = db.connect(os.path.join(tmp, "results.db"))
chance = {"Site 2": 0.9, "Site 3": 0.85, "Site 4": 0.01}
for site, p in chance.items():
    rid, _ = db.start_run(con, "corridor")
    db.add_event(con, rid, dict(target_id="17834", target_name="17834 (1998 HL43)", best_utc=f"2026-10-03T02:53:0{len(site)}",
                                best_et=100.0 + len(site), star="2514569868519950720", mag=7.39, p_site=p))
    db.finish_run(con, rid, dict(site=dict(name=site, lat=1.0, lon=2.0)))
rec, run = db.find_event_run(con, "17834", "2026-10-03T02:53")
assert run["site"]["name"] == "Site 4", "without a site: the newest"
rec, run = db.find_event_run(con, "17834", "2026-10-03T02:53", site="Site 2")
assert run["site"]["name"] == "Site 2" and rec["p_site"] == 0.9
assert db.find_event_run(con, "17834", "2026-10-03T02:53", site="Elsewhere") == (None, None)
others = db.other_sites(con, "17834", rec["best_et"], rec["star"], "Site 2")
assert [n for n, _ in others] == ["Site 3", "Site 4"], others
assert all(r.get("site_name") for r in db.events(con, site=True)) and not db.events(con)[0].get("site_name")

# favorites: Site 2 and Site 3 starred, each its own favorite with its own files; Site 2 twice refused
rec2 = {k: db._cell(v) for k, v in rec.items()}
ok, msg = F.add(rec2, run, maps, fav, others=others)
assert ok and "Site 2" in msg, msg
e2 = F.load(fav)[0]
assert e2["key"] == "17834_20261003T0253" and e2["result_site"] == "Site 2" and e2["record"]["site_name"] == "Site 2"
assert e2["note"] == "also at: Site 3 85 %, Site 4 1 %" and e2["note_auto"] == e2["note"]
assert open(os.path.join(fav, e2["files"]["svg"])).read() == "Site 2", "Site 2's own preview"
assert e2["key"] not in F.edited(fav), "the automatic memo is no edit"
assert not F.add(rec2, run, maps, fav)[0], "same event and site: refused"
rec3, run3 = db.find_event_run(con, "17834", "2026-10-03T02:53", site="Site 3")
ok, msg = F.add({k: db._cell(v) for k, v in rec3.items()}, run3, maps, fav, note="mine")
e3 = F.load(fav)[0]
assert ok and e3["key"] == "17834_20261003T0253_at-Site-3" and e3["note"] == "mine" and e3["site"]["name"] == "Site 3"
assert "svg" not in e3["files"] and open(os.path.join(fav, e3["files"]["kml"])).read() == "old"
sk = F.site_keys(fav)
assert sk["17834_20261003T0253|Site 2"] == [e2["key"]] and sk["17834_20261003T0253|Site 3"] == [e3["key"]]
assert "17834_20261003T0253|Site 4" not in sk
u2 = F.utc_id(rec2["best_utc"])
assert sk[f"17834_20261003T0253|Site 2|{u2}"] == e2["key"] and sk["17834_20261003T0253|Site 2"] == [e2["key"]]

# another prediction of the same event and site (DR4 catalog, NIMA orbit): a favorite of its own, never a replacement
rec4 = dict(rec2, best_utc="2026-10-03T02:53:06.364", star_release="Gaia DR4", orbit_source="NIMAv7 (Lucky Star)",
            orbit_solution="JPL#28")
ok, msg = F.add(rec4, run, maps, fav)
e4 = F.load(fav)[0]
assert ok and e4["key"] == "17834_20261003T0253_at-Site-2", (msg, e4["key"])
assert e4["note"] == e4["note_auto"] and e4["note"].startswith(
    "prediction 2: Gaia DR4 · orbit NIMAv7 (Lucky Star), over JPL#28; 0.4 s later than 1 (Gaia DR3)"), e4["note"]
assert e4["key"] not in F.edited(fav)
ok, msg = F.add(dict(rec4, best_utc="2026-10-03T02:53:05.000"), run, maps, fav)
e5 = F.load(fav)[0]
assert ok and e5["key"] == "17834_20261003T0253_at-Site-2_p2" and e5["note"].startswith("prediction 3:"), e5
assert not F.add(rec4, run, maps, fav)[0], "the same prediction again: refused"
sk = F.site_keys(fav)
assert sk["17834_20261003T0253|Site 2"] == [e5["key"], e4["key"], e2["key"]]
assert sk["17834_20261003T0253|Site 2|2026-10-03T02:53:06.364"] == e4["key"]
assert sk[f"17834_20261003T0253|Site 2|{u2}"] == e2["key"]
assert F.prediction_label(dict(orbit_solution="nan")) == "Gaia DR3"
# DR3 and DR4 within the same second share one event key: the map of all keeps both, labeled
for k in (e2["key"], e4["key"]):
    os.makedirs(os.path.join(fav, k), exist_ok=True)
    open(os.path.join(fav, k, "a.kml"), "w").write("<kml/>")
F._save([dict(e, files=dict(kml=f"{e['key']}/a.kml")) for e in F.load(fav)], fav)
R_kml = R.kml_to_data
R.kml_to_data = lambda path: dict(lines=[dict(name="Center line", pts=[[1, 2], [3, 4]])], pins=[])
try:
    ek = R.event_key("17834", rec4["best_utc"])
    assert ek == R.event_key("17834", rec2["best_utc"]), "same second"
    g = F.glance_data(fav, keys=[ek, ek])            # the page lists the key once per row
finally:
    R.kml_to_data = R_kml
assert sorted(x["key"] for x in g) == sorted([e2["key"], e4["key"]]), [x["key"] for x in g]
assert all(" · Gaia DR" in x["title"] for x in g), [x["title"] for x in g]
con.close()

# Results page: a Site column when the list holds several sites, star buttons carry the site
ev = [R.build_event(dict(target_id="17834", best_utc="2026-10-03T02:53:07", mag="7.39", site_name=s), 1.0, 2.0,
                    maps, tmp) for s in ("Site 2", "Site 4")]
META = dict(title="t", span="", observer="o", generated="g", tiles="", obs=None)
page = R.to_html(ev, dict(META))
assert 'title="Site the event was predicted for">Site</th>' in page and 'id="favall"' not in page.split("</thead>")[0]
assert 'data-site="Site 4"' in page and '<td data-s="Site 2">Site 2</td>' in page
assert "_at-Site-4.svg" in page and "_at-Site-2.svg" in page, "each row its own preview"
one = R.to_html(ev[:1], dict(META))
assert ">Site</th>" not in one, "one site: no Site column"
print("FAVORITES SITES TESTS PASSED")
