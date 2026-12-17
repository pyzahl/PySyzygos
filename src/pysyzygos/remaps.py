"""remaps.py - draw the map files of saved results again, without a new search (`pysyzygos maps`).

A search writes three files per event into map_dir: the shadow path (KML), the whole-Earth view (globe) and the star
field (preview). This command makes them from the results database: the corrected star direction, time, size and path
uncertainty are in each event's record; the path, the globe and the preview are computed anew by the search's own
function (searchmaps.write_hit_maps). Use it after a change of the map style, for lost files, or for searches run
without maps (config write_maps, write_globes, write_previews = False).

  pysyzygos maps                          every event of the last search
  pysyzygos maps --run 353                ... of that search (--runs lists them)
  pysyzygos maps --all [--site "Home"]    the whole current results list
  pysyzygos maps 166 "5335@2026-12-17"    single events of the list: the asteroid, with @ a date or time (UT)
  pysyzygos maps --missing                only files that are not there

Only the drawings are made again, not the prediction: times, distances and the results list stay as they are. The
asteroid's orbit is the cached file the search used, whatever its age (it is downloaded when gone); --refresh-orbits
takes JPL's newest. Where the orbit now puts the shadow elsewhere than the saved result, that is reported: search such
events again. Afterwards rebuild the report (Results tab, or `pysyzygos report`): its page holds the paths.

Other proper motions of a 2-parameter star are taken from the record (0.1 mas/yr: their thin lines can shift by a km
or two). Events of the Moon list: `pysyzygos moon --map-event`.
"""
from pysyzygos.version import __version__
import argparse, calendar, json, math, os, re, sys, time, types

LISTS = ("main", "earth", "bodies", "bodies_earth")
SHIFT_KM = 0.1                  # the saved place and today's computation differ by more: reported
SUFFIX = {"kml": ".kml", "globe": "_globe.svg", "preview": ".svg"}


# ----------------------------------------------------------------------------------------------- which events
def parse_event(text):
    """An event as given on the command line.

    text: str, 'TARGET', 'TARGET@TIME' (a UT date or time, as far as given), 'TARGET|TIME' (the report's key) or a map
        file's name '166_20261217T0337[_at-Site...]'
    Returns: (target str, time prefix str 'YYYY-MM-DDTHH:MM...' or '')"""
    s = os.path.basename(str(text).strip()) if re.search(r"_\d{8}T\d{4}", str(text)) else str(text).strip()
    m = re.match(r"^(.+?)_(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)", s)
    if m:
        return m[1], f"{m[2]}-{m[3]}-{m[4]}T{m[5]}:{m[6]}"
    t, _, when = s.partition("@") if "@" in s else s.partition("|")
    return t.strip(), when.strip().replace(" ", "T")


def matches(ev, want):
    """Does a saved event answer one of the wanted ones?

    ev: dict(record, ...) of load_events
    want: list of (target, time prefix) of parse_event
    Returns: bool"""
    from pysyzygos.report import file_id
    r = ev["record"]
    tid = str(r.get("target_id", "")).strip()
    return any(t in (tid, file_id(tid)) and str(r.get("best_utc", "")).startswith(w) for t, w in want)


def load_events(con, lst="main", run=None, everything=False):
    """Saved events with their run. Run twice with the same result (same map file): the later one.

    con: sqlite3.Connection (db.connect)
    lst: str, results list
    run: int or None, a run's id (None: the list's last run)
    everything: bool, the whole current list instead of one run
    Returns: list of dict(run int, record dict, summary dict, site_name str, stem str), in logging order"""
    from pysyzygos import db
    from pysyzygos.report import map_stem
    series = db.current_series(con, lst)
    q = "SELECT e.run_id, e.record, r.summary FROM events e LEFT JOIN runs r ON r.id = e.run_id WHERE "
    if run is None and not everything:
        row = con.execute("SELECT MAX(run_id) FROM events WHERE series=?", (series,)).fetchone()
        run = row[0] if row else None
    rows = con.execute(q + ("e.series=?" if everything else "e.run_id=?") + " ORDER BY e.id",
                       (series if everything else run,)).fetchall()
    out = {}
    for r in rows:
        rec, s = json.loads(r["record"]), json.loads(r["summary"] or "{}")
        site = str((s.get("site") or {}).get("name") or rec.get("site_name") or "")
        stem = map_stem(rec["target_id"], rec["best_utc"], site)
        out.pop(stem, None)
        out[stem] = dict(run=r["run_id"], record=rec, summary=s, site_name=site, stem=stem)
    return list(out.values())


def list_runs(con, lst="main", n=25):
    """The list's last searches, for --runs.

    con: sqlite3.Connection; lst: str; n: int, how many
    Returns: list of str, newest first"""
    from pysyzygos import db
    out = []
    for r in con.execute("SELECT r.id, r.summary, COUNT(e.id) AS n FROM runs r JOIN events e ON e.run_id = r.id WHERE "
                         "e.series=? GROUP BY r.id ORDER BY r.id DESC LIMIT ?", (db.current_series(con, lst), n)):
        s = json.loads(r["summary"] or "{}")
        out.append(f"{r['id']:6d}  {str(s.get('run_utc') or '?')[:16].replace('T', ' ')} UT  {r['n']:5d} events  "
                   f"{(s.get('site') or {}).get('name') or '?'}, {str(s.get('window_start') or '')[:10]} + "
                   f"{s.get('window_days') or 0:g} d")
    return out


def pm_alternatives(rec):
    """The star's other proper motions, back from the record's text (pmcheck.summary).

    rec: dict, the event's record (star_pm_alts, star_pmra, star_pmdec, star_epoch)
    Returns: list of dict(label, east, north mas: the star's place at the event minus the one used)"""
    out = []
    years = 2000.0 + float(rec["best_et"]) / (365.25 * 86400) - float(rec.get("star_epoch") or 2016.0)
    for part in str(rec.get("star_pm_alts") or "").split("; "):
        m = re.match(r"^(.+?) ([+-]\d+\.\d), ([+-]\d+\.\d)(?: ±[\d.]+)? \(.+\)$", part)
        if m and rec.get("star_pmra") is not None and rec.get("star_pmdec") is not None:
            out.append(dict(label=m[1], east=(float(m[2]) - float(rec["star_pmra"])) * years,
                            north=(float(m[3]) - float(rec["star_pmdec"])) * years))
    return out


# ----------------------------------------------------------------------------------------------- the run's state
class Skip(Exception):
    """An event whose files cannot be made, with the reason."""


class Redraw:
    """Sets up, per run, what the search had when it drew the maps: the site, its body, the star catalog."""

    def __init__(self, out=None, refresh=False, offline=False):
        """Load the config and the base kernels.

        out: str or None, another folder for the files (None: config map_dir)
        refresh: bool, the newest orbits from JPL Horizons
        offline: bool, no network at all"""
        import spiceypy as spice
        from pysyzygos import config, screen, searchstate as S
        self.spice, self.S, self.base = spice, S, {k: v for k, v in vars(config).items() if not k.startswith("__")}
        self.base["orbit_max_age_days"] = 0.0 if refresh else 1e9        # the file the search used, whatever its age
        if out:
            self.base["map_dir"] = out
        S.config, S.LOCAL_ONLY = types.SimpleNamespace(**self.base), offline
        if offline:
            from pysyzygos import net
            net.block("maps with local data only")
            from astropy.utils import iers                       # the cached Earth orientation table, whatever its age
            iers.conf.auto_download, iers.conf.auto_max_age = False, None
        from pysyzygos.sitesfile import load_sites
        self.sites = load_sites()[0]
        screen.load_kernels(spice, ".")
        self.run, self.catalogs, self.loaded, self.span, self.mars = None, {}, {}, {}, []

    def spans(self, events):
        """The orbit file's span per target: the windows of all its events here (one run: the search's own file).

        events: list of dict of load_events
        Returns: None (sets span)"""
        from datetime import datetime, timedelta
        for ev in events:
            s = ev["summary"]
            t0 = datetime.fromisoformat(str(s.get("window_start") or ev["record"]["best_utc"])[:10])
            a, b = t0 - timedelta(days=1), t0 + timedelta(days=float(s.get("window_days") or 1) + 2)
            k = str(ev["record"]["target_id"])
            o = self.span.get(k, (a, b))
            self.span[k] = (min(a, o[0]), max(b, o[1]))

    def setup(self, ev):
        """The site, its body and the catalog of the event's run (kept while the run stays the same).

        ev: dict of load_events
        Returns: None; raises Skip"""
        if self.run == ev["run"]:
            return
        from pysyzygos import corridor, observer
        S, s = self.S, ev["summary"]
        site, lim, cat = dict(s.get("site") or {}), s.get("limits") or {}, s.get("star_catalog") or {}
        if site.get("lat") is None:
            raise Skip("its run has no site")
        body = str(site.get("body") or "earth").lower()
        ele = float(site.get("ele_wgs84", site.get("ele", 0.0)) or 0.0)
        cfg = types.SimpleNamespace(**self.base)
        # (the run's 'name' is the site's key, 'desc' its description: sites.py's 'name', on the globe)
        cfg.site = dict(site, name=site.get("desc") or ev["site_name"])
        cfg.site_name, cfg.LAT, cfg.LON, cfg.ELE = ev["site_name"], site["lat"], site["lon"], ele
        cfg.ELE_MSL, cfg.GEOID_M = float(site.get("ele") or 0.0), float(site.get("geoid_m") or 0.0)
        if lim.get("reach_km") is not None:
            cfg.max_shadow_dist = lim["reach_km"]
        own = self.sites.get(ev["site_name"]) or {}          # the preview's camera field: not in the run, sites.py's
        cfg.camera_focal_mm = float(own.get("focal_mm") or 100.0 * float(own.get("aperture_cm") or site.get("aperture_cm")
                                                                           or 25.0))
        cfg.camera_sensor_mm = tuple(own.get("sensor_mm") or (5.6, 3.2))      # (defaults: templates/pysyzygos_config.py)
        S.config, S.SITE_BODY, S.SPACE, S.EARTH = cfg, body, None, s.get("scope") == "earth" and body == "earth"
        et = float(ev["record"]["best_et"])
        if body == "mars":
            from pysyzygos import mars
            if not any(a <= et <= b for a, b in self.mars):
                span = (et - 40 * 86400.0, et + 40 * 86400.0)
                if not mars.load(self.spice, *span, "."):
                    raise Skip("no Mars kernel covering it")
                self.mars.append(span)
        if body == "space":
            if not own:
                raise Skip(f"its observer {ev['site_name']} is no longer among your sites")
            S.SPACE = observer.from_site(self.spice, own, et - 86400.0, et + 86400.0, cfg.cache_path,
                                         name=ev["site_name"], fetch=not S.LOCAL_ONLY)
            S.SURFACE = S.SPACE.surface
        else:
            S.SURFACE = observer.surface(self.spice, body)
        S.CENTER = S.SURFACE.center
        try:                                                 # 'Prediction of': the search's time, not today's
            S.T_START = float(calendar.timegm(time.strptime(str(s.get("run_utc"))[:19], "%Y-%m-%dT%H:%M:%S")))
        except ValueError:
            S.T_START = time.time()
        folder = str(cat.get("folder") or self.base.get("gaia_local_dir") or "")
        if folder not in self.catalogs:
            from pysyzygos import gaia_local
            try:
                c = gaia_local.LocalGaia(folder)
                self.catalogs[folder] = (c, corridor.GAIA_RELEASE, corridor.GAIA_EPOCH_YEAR)
            except Exception as ex:
                print(f"star catalog {folder or '(none)'} not there ({str(ex)[:80]}): no previews, globes without stars")
                self.catalogs[folder] = (None, cat.get("release"), cat.get("epoch"))
        S.LOCAL, release, epoch = self.catalogs[folder]
        corridor.set_catalog(release, epoch)
        self.run = ev["run"]

    def target(self, ev):
        """The target's ephemeris, once per target.

        ev: dict of load_events
        Returns: None; raises Skip"""
        from pysyzygos import bodies, components, targetinfo, targetorbits as TO
        rec, tid = ev["record"], str(ev["record"]["target_id"])
        if tid not in self.loaded:
            a, b = self.span[tid]
            ep = dict(start=a.strftime("%Y-%m-%d"), stop=b.strftime("%Y-%m-%d"))
            et0, et1 = (self.spice.str2et(x + "T00:00:00") for x in (ep["start"], ep["stop"]))
            try:
                if bodies.is_body(tid):
                    bodies.ensure_kernel(self.spice, tid, et0 + 86400.0, et1 - 2 * 86400.0, self.S.config.cache_path)
                    self.loaded[tid] = ""
                else:
                    # the orbit the search used: NIMA's only where the record says so
                    os.environ["PYSYZYGOS_NIMA"] = "always" if "NIMA" in str(rec.get("orbit_source") or "") else "off"
                    system = components.system(tid)
                    self.loaded[tid] = "" if TO.load_orbit(system, ep) else "no orbit"
                    if not self.loaded[tid] and components.is_component(tid):
                        size = targetinfo.get_asteroid_size(system)
                        got = [t for t, _ in TO.search_bodies(system, et0 + 86400.0, et1 - 2 * 86400.0, size)] if size else []
                        self.loaded[tid] = "" if tid in got else "no ephemeris of this body"
            except Exception as ex:
                self.loaded[tid] = f"no ephemeris ({str(ex)[:100]})"
        if self.loaded[tid]:
            raise Skip(self.loaded[tid])

    def shift_km(self, rec, star_dir):
        """How far the shadow axis is now from where the saved result has it, at the saved time (the orbit changed).

        rec: dict, the event's record
        star_dir: (3,) float, J2000 unit vector toward the star
        Returns: float km, or None (the record has no offsets)"""
        import numpy as np
        from pysyzygos.paths import plane_basis
        from pysyzygos.searchmaps import site_lle
        if rec.get("offset_east_km") is None or rec.get("offset_north_km") is None:
            return None
        lon, lat, ele = site_lle(rec)
        s = self.S._site(dict(lat=math.radians(lat), lon=math.radians(lon), alt=ele / 1000.0))
        v = np.asarray(self.spice.spkcpo(str(rec["target_id"]), float(rec["best_et"]), "J2000", "OBSERVER", "CN", s.itrf,
                                         s.center, s.frame)[0][:3])
        x, y, _ = plane_basis(star_dir)
        return float(np.hypot(v @ x - float(rec["offset_east_km"]), v @ y - float(rec["offset_north_km"])))

    def wanted(self, ev, kinds, missing=False):
        """The files to make for an event: those that make sense at its site, with missing only the absent ones.

        ev: dict of load_events (setup done)
        kinds: iterable of searchmaps.KINDS
        missing: bool
        Returns: list of str"""
        S = self.S
        can = dict(kml=S.SITE_BODY != "space", globe=S.SITE_BODY == "earth", preview=S.LOCAL is not None)
        return [k for k in kinds if can[k] and not (missing and os.path.isfile(
            os.path.join(S.config.map_dir, ev["stem"] + SUFFIX[k])))]

    def draw(self, ev, kinds, missing=False):
        """Make an event's files.

        ev: dict of load_events
        kinds: iterable of searchmaps.KINDS
        missing: bool, only absent files
        Returns: (kinds written list of str, shift float km or None); raises Skip"""
        import numpy as np
        from pysyzygos.searchmaps import write_hit_maps
        rec = ev["record"]
        self.setup(ev)
        kinds = self.wanted(ev, kinds, missing)
        if not kinds:
            return [], None
        if rec.get("star_ra") is None or rec.get("star_dec") is None:
            raise Skip("its record has no star direction (an old result): search it again")
        self.target(ev)
        ra, dec = math.radians(float(rec["star_ra"])), math.radians(float(rec["star_dec"]))
        star = np.array([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)])
        sigma3 = 3.0 * float(rec.get("path_sigma1_km") or self.base.get("default_sigma3_km", 10.0) / 3.0)
        size = dict(r_km=rec["r_km"], r_min_km=rec.get("r_min_km"), r_max_km=rec.get("r_max_km"),
                    source=rec.get("size_source") or "")
        corr = dict(parallax_mas=rec.get("corr_parallax_mas") or 0.0, deflection_mas=rec.get("corr_deflection_mas") or 0.0)
        shift = self.shift_km(rec, star)
        return write_hit_maps(rec, str(rec["target_id"]), ev["stem"], star, sigma3, size, corr, pm_alternatives(rec),
                              kinds), shift


def main(argv=None):
    """CLI: pysyzygos maps (see the module's text and --help).

    argv: list of str or None (sys.argv[1:])
    Returns: int exit code (0 ok, 1 some events failed, 2 nothing to do)"""
    from pysyzygos.searchmaps import KINDS
    ap = argparse.ArgumentParser(prog="pysyzygos maps", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("events", nargs="*", metavar="EVENT", help="TARGET or TARGET@TIME (UT, as far as you give it); from "
                    "the whole current list unless --run is given")
    ap.add_argument("--run", type=int, help="the search with this number (--runs)")
    ap.add_argument("--all", action="store_true", help="the whole current results list")
    ap.add_argument("--runs", action="store_true", help="list the last searches and stop")
    ap.add_argument("--list", choices=LISTS, default="main", help="results list (default main; earth: searches anywhere "
                    "on Earth, bodies: planets and moons)")
    ap.add_argument("--site", help="only events of this site")
    ap.add_argument("--kinds", default=",".join(KINDS), help="which files, comma separated (default: kml,globe,preview)")
    ap.add_argument("--missing", action="store_true", help="only files that are not there")
    ap.add_argument("--refresh-orbits", action="store_true", help="JPL's newest orbits instead of the search's")
    ap.add_argument("--offline", action="store_true", help="no network: cached orbits only")
    ap.add_argument("--out", help="write into this folder instead of map_dir")
    ap.add_argument("--dry-run", action="store_true", help="only list what would be drawn")
    a = ap.parse_args(argv)
    kinds = [k.strip() for k in a.kinds.split(",") if k.strip()]
    if not kinds or any(k not in KINDS for k in kinds):
        ap.error(f"--kinds: {', '.join(KINDS)}")
    if a.offline and a.refresh_orbits:
        ap.error("--refresh-orbits needs the network")
    if a.all and a.run is not None:
        ap.error("--all or --run, not both")
    from pysyzygos import config, db
    path = getattr(config, "results_db", db.DEFAULT)
    if not os.path.isfile(path):
        print(f"no results yet ({path})")
        return 2
    con = db.connect(path)
    try:
        if a.runs:
            print("\n".join(list_runs(con, a.list)) or f"no searches in the list '{a.list}'")
            return 0
        evs = load_events(con, a.list, a.run, a.all or bool(a.events) and a.run is None)
    finally:
        con.close()
    if a.events:
        want = [parse_event(x) for x in a.events]
        for x, w in zip(a.events, want):
            if not any(matches(e, [w]) for e in evs):
                print(f"{x}: no such event in " + (f"run {a.run}" if a.run is not None else "the current list"))
        evs = [e for e in evs if matches(e, want)]
    if a.site:
        evs = [e for e in evs if e["site_name"] == a.site]
    if not evs:
        print("no events to draw")
        return 2
    runs = sorted({e["run"] for e in evs})
    sites = list(dict.fromkeys(e["site_name"] or "?" for e in evs))
    print(f"maps: {len(evs)} event(s) of run{'s' if len(runs) > 1 else ''} {', '.join(map(str, runs))}, "
          f"{', '.join(sites)}: {', '.join(kinds)}" + (" (only missing files)" if a.missing else ""), flush=True)
    if a.dry_run:
        folder = a.out or config.map_dir
        for e in evs:
            gone = [k for k in kinds if not os.path.isfile(os.path.join(folder, e["stem"] + SUFFIX[k]))]
            print(f"  {e['stem']}" + (f"  (not there: {', '.join(gone)})" if gone else ""))
        return 0
    t0, n, failed, moved = time.time(), 0, [], []
    R = Redraw(a.out, a.refresh_orbits, a.offline)
    R.spans(evs)
    for k, e in enumerate(evs, 1):
        name = f"{e['record'].get('target_name') or e['record']['target_id']} {str(e['record']['best_utc'])[:16]}"
        try:
            done, shift = R.draw(e, kinds, a.missing)
        except Skip as ex:
            failed.append(f"{name}: {ex}")
            print(f"  {k}/{len(evs)} {name}: not drawn: {ex}", flush=True)
            continue
        except Exception as ex:                                  # noqa: BLE001 (one event never stops the others)
            failed.append(f"{name}: {type(ex).__name__}: {str(ex)[:120]}")
            print(f"  {k}/{len(evs)} {name}: not drawn: {type(ex).__name__}: {str(ex)[:120]}", flush=True)
            continue
        n += len(done)
        if shift is not None and shift > SHIFT_KM:
            moved.append((shift, name))
        if done:
            print(f"  {k}/{len(evs)} {e['stem']}: {', '.join(done)}", flush=True)
    print(f"{n} file(s) written to {a.out or config.map_dir} in {time.time() - t0:.0f} s"
          + (f"; {len(failed)} event(s) not drawn" if failed else ""))
    if moved:
        moved.sort(reverse=True)
        print(f"NOTE: {len(moved)} event(s): today's orbit puts the shadow elsewhere than the saved result, so the new map "
              f"and the list do not agree; search them again: " + "; ".join(f"{m} ({s:.1f} km)" for s, m in moved[:8])
              + (" ..." if len(moved) > 8 else ""))
    if n and not a.out:
        print("The report's page holds the paths: rebuild it (Results tab, 'Rebuild report').")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
