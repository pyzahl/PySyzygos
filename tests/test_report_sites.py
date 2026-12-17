"""report.py with a list of several sites (Automation), one of them on Mars and searched last: every event keeps its own
map (tiles), pin, planetarium position and horizon; the page's defaults stay the Earth's. Made-up sites; no network."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import csv, json, os, re, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import favorites as F, report as R, urls as U

d = tempfile.mkdtemp()
os.chdir(d)                                                        # (caches of the working folder: none here)
SITES = [dict(name="Alpha", lat=40.0, lon=9.0, ele=100.0), dict(name="Beta", lat=-30.5, lon=20.25, ele=50.0),
         dict(name="Rover", lat=18.44, lon=77.45, ele=-2500.0, body="mars", observer="Rover on Mars")]


def write(order, events, kind="corridor"):
    """hits_log.csv, its runs (in this order) and one KML per event."""
    with open("hits_log.runs.jsonl", "w") as f:
        for n in order:
            s = dict(next(x for x in SITES if x["name"] == n), aperture_cm=20.0, frames=4, mag_adjust=0.0, extinction=0.0)
            f.write(json.dumps(dict(site=s, mode="corridor", limits=dict(
                mag_limit=15, min_star_alt=5, max_sun_alt=0, reach_km=50, min_mag_drop=0.1, min_dur_s=0.0),
                run_utc="2026-12-16T00:00:00", window_start="2026-12-16", window_days=3, targets=1, candidates=1, solves=1, hits=1,
                total_s=1, startup_s=0, init_s=0, search_s=1, maps_s=0, per_asteroid_s=1, per_solve_s=0.1, calc_per_hit_s=0.1)) + "\n")
    os.makedirs("maps", exist_ok=True)
    rows = []
    for k, (tid, site) in enumerate(events):
        utc = f"2026-12-17T0{k}:00:00.000"
        s = next(x for x in SITES if x["name"] == site)
        rows.append(dict(target_id=tid, target_name=f"{tid} Test", best_utc=utc, star=str(1000 + k), star_ra=50.0 + k, star_dec=10.0,
                         mag=11.0, mag_drop=3.0, max_duration_s=2.0, r_km=10.0, min_distance=5.0, star_alt=40, star_az=120,
                         sun_alt=-30, site_name=site, site_body=s.get("body", "")))
        stem = R.map_stem(tid, utc, site)
        with open(os.path.join("maps", stem + ".kml"), "w") as f:
            f.write('<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Centre line</name><LineString>'
                    f'<coordinates>{s["lon"]},{s["lat"]},0 {s["lon"] + 1},{s["lat"]},0</coordinates></LineString></Placemark></Document></kml>')
    with open("hits_log.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    sys.argv = ["report", "hits_log.csv", "--kml-dir", "maps"]
    R.main()
    page = open("hits_report.html", encoding="utf-8").read()
    data = json.loads(re.search(r'id="pathdata"[^>]*>(.*?)</script>', page, re.S)[1])
    return page, {re.search(r"_at-(.+)$", k)[1]: v for k, v in data.items()}


# Mars searched last: the Earth's events stay on the Earth's map, without Mars' pin; Mars' on Mars
page, data = write(["Alpha", "Beta", "Rover"], [("11", "Alpha"), ("12", "Beta"), ("13", "Rover")])
assert f"TILES={json.dumps(U.URL_OSM_TILES)}" in page and data["Rover"]["tiles"] == U.URL_MARS_TILES
assert "tiles" not in data["Alpha"] and "tiles" not in data["Beta"]
assert data["Alpha"]["othersite"] and data["Beta"]["othersite"] and "othersite" not in data["Rover"]
# KStars, Stellarium: each event's own site, none on Mars; the horizon filter's site per row
for cls in ("ksbtn", "stbtn"):
    b = re.findall(rf'<button class="mapbtn {cls}"[^>]*>', page)
    assert [re.search(r'data-lat="([^"]*)" data-lon="([^"]*)"', x).groups() for x in b] == [("40.0", "9.0"), ("-30.5", "20.25")], b
assert re.findall(r'data-fsite="([^"]*)"', page) == ["Alpha", "Beta", "Rover"]
assert "3 sites" in page and "Alpha, Beta, Rover" in page and "times in UT" in page and "LMST" not in page.split("<table")[0]
# the Earth searched last: the same maps
page, data = write(["Rover", "Alpha"], [("11", "Alpha"), ("13", "Rover")])
assert "tiles" not in data["Alpha"] and data["Rover"]["tiles"] == U.URL_MARS_TILES and "othersite" not in data["Alpha"]
# only Mars: Mars' map, no planetarium
page, data = write(["Rover"], [("13", "Rover")])
assert data["Rover"]["tiles"] == U.URL_MARS_TILES and 'class="mapbtn ksbtn"' not in page

# favorites, 'Map of all': one planet per map; both asked for: refused, with the events on Mars named
fav = os.path.join(d, "favorites")
os.makedirs(fav)
kml = os.path.join("maps", sorted(os.listdir("maps"))[0])
open(os.path.join(fav, "a.kml"), "w").write(open(kml).read())
F.load = lambda folder=None: [dict(key=k, record=dict(target_id="11", target_name="11 Test", best_utc="2026-12-17T00:00:00", site_body=b),
                                   files=dict(kml="a.kml")) for k, b in (("earth", ""), ("mars", "mars"))]
both = F.load()
try:
    F.write_glance(fav)
    raise AssertionError("the Earth and Mars on one map")
except F.MixedBodies as ex:
    assert "cannot be drawn on one map" in str(ex) and "Mars (1)" in str(ex) and "(11) Test" in str(ex), ex
assert not os.path.exists(os.path.join(fav, "glance.html"))
for k, tiles in ((0, U.URL_OSM_TILES), (1, U.URL_MARS_TILES)):
    F.load = lambda folder=None, k=k: both[k:k + 1]
    p, n = F.write_glance(fav)
    page = open(p, encoding="utf-8").read()
    assert n == 1 and f"L.tileLayer({json.dumps(tiles)},{{maxZoom:{(18, 9)[k]}," in page and "__TILE" not in page
# switching to Mars' tiles (zoom 9 at most): zoomed out first, not animated, or Leaflet ignores the zoom to the observer
js = R.MAP_JS
assert js.index("map.setZoom(mz,{animate:false})") < js.index("tlayer=L.tileLayer(tu"), "zoom out before the new tiles"
print("test_report_sites: ok")
