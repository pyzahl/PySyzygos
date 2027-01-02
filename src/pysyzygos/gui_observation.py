"""gui_observation.py - the observation GUI: results and observation reports, separate from the search GUI.

    pysyzygos gui-observation [--port 8081] [--no-browser] [--host 0.0.0.0 | --server]

Its own web app (default port 8081, so it can run beside the search GUI on 8080), its own process and settings
(gui_observation_state.json in the data folder). It only reads the favorites, the saved favorites lists and the
Occult archive of observed events (observed.py); it writes only observation reports (obsreport.py,
observations/<event>/). Tabs:

    Status   what is there: favorites marked observed, saved lists, the Occult archive, PyStarLight analyses,
             saved reports, and what is not built yet
    Events   the events to report on: favorites (observed), a saved list, the Occult archive, analyses received
             from PyStarLight, or saved reports; favorites, lists and the archive as the Results table with its filter
             bar, plus the event choice (the results of one event) and 'results per event' (multi-chord events)
    Report   the observation report of one event and station: prefilled from the event, imports (PyStarLight
             analysis, an IOTA-ES report form; each field shows where it came from: the recording, the analysis, the
             prediction, or edited by hand), saved, and written as an IOTA-ES report form (.txt) for submission
    Chords   the chords of one event (an archive event, or our saved reports of all its stations) in the fundamental
             plane, an ellipse fitted to them and the profile plot (chords.py)

API for PyStarLight (docs/observation_interface.md): GET /api/obs/v1/ (status), POST /api/obs/v1/analysis (its
<movie>.event.json as the body) -> observations/inbox/. Local (127.0.0.1): the key of the connection file
(obsreport.api_file(), written at every start, the key made at the first: PyStarLight on this computer reads it);
from the network (--host 0.0.0.0 or --server) with the search GUI's login and program tokens (server_auth.json:
`pysyzygos gui --set-password`, `pysyzygos gui --new-token PyStarLight`), a token may only use /api/obs/v1/.
"""
from pysyzygos.version import __version__, __codename__, __author__, __copyright__, __license__, __url__
from pysyzygos import chords, favorites, obsreport, observed, recordings, urls as U
from pysyzygos.home import HOME as ROOT, PKG
import argparse, asyncio, json, os, re, sqlite3, time

STATE = "gui_observation_state.json"
RUN = {}                                  # how this app was started (restart: the same port, host and mode)
PORT = 8081                               # default port; if taken, the next free one up to PORT + PORTS - 1
PORTS = 10                                # (the connection file says which: the search GUI's button reads it)
ARCHIVE_LIMIT = 300                       # rows of the Occult archive shown per search (the plain table's limit)
ARCHIVE_PAGE_MAX = 3000                   # archive events on the page without a search (all 17,000: 30 MB, ~15 s to show)
PAGES = {}                                # the events pages, served at /fav/_obs_<source>.html (beside the favorites'
_ARCHIVE = {}                             # map and preview copies, which they link relatively); the archive's events
API = "/api/obs/v1/"                      # the API for PyStarLight (token: read and send here only)


def load_state():
    try:
        with open(os.path.join(ROOT, STATE), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(**kw):
    s = load_state()
    s.update(kw)
    tmp = os.path.join(ROOT, STATE + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, os.path.join(ROOT, STATE))


def size_text(n):
    """A file size for the pages: '2 KB', '1.4 MB'.

    n: int, bytes
    Returns: str"""
    return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{max(1, round(n / 1e3))} KB"


def recording_roots():
    """This computer's named recording folders (recordings.load_roots). Never set: taken over once from the former
    setting 'PyStarLight folder(s)', else ../PyStarLight beside the data folder, if there.

    Returns: list of dict(name, path)"""
    have = recordings.load_roots()
    if have is not None:
        return have
    old = [p for p in load_state().get("pystarlight_dirs") or [] if p]
    guess = os.path.join(os.path.dirname(os.path.abspath(ROOT)), "PyStarLight")
    new = [dict(path=p) for p in old or ([guess] if os.path.isdir(guess) else [])]
    return recordings.save_roots(new) if new else []


def sources():
    """[(value, label)] of the event sources."""
    out = [("fav", "Favorites marked observed"), ("favall", "All favorites")]
    for m in favorites.lists():
        out.append((f"list:{m['slug']}", f"List “{m['name']}” ({m['n']})"))
    st = observed.status()
    out.append(("archive", "Occult archive" + (f" ({st['events']} events)" if st else " (not installed)")))
    out.append(("inbox", f"Recordings from PyStarLight ({len(obsreport.inbox(obsreport.DIR))})"))
    out.append(("reports", "Saved reports"))
    return out


def _fav_row(e):
    r, site = e.get("record") or {}, e.get("site") or {}
    num, name = obsreport._name_parts(r.get("target_id"), r.get("target_name"))
    return dict(id=e["key"], date=str(r.get("best_utc", ""))[:19].replace("T", " "),
                asteroid=" ".join(x for x in (f"({num})" if num else "", name) if x),
                star=obsreport._star_name(r), site=site.get("name", ""), status=e.get("status", ""),
                note=(e.get("note") or "")[:60])


def list_entries(src):
    """The favorites entries of a source 'fav' / 'favall' / 'list:<slug>'."""
    if src in ("fav", "favall"):
        items = favorites.load()
        return [e for e in items if src == "favall" or e.get("status") == "observed"]
    if src.startswith("list:"):
        p = os.path.join(favorites.DIR, favorites.LISTS, src[5:], "list.json")
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f).get("entries", [])
        except (OSError, ValueError):
            return []
    return []


def archive_rows(query, limit=ARCHIVE_LIMIT):
    """Occult archive events matching an asteroid number, a name or a date ('2025-11', '2025-11-21'), newest first
    (limit None: all)."""
    q = str(query or "").strip()
    _, db_file, _ = observed.paths()
    if not os.path.isfile(db_file):
        return []
    con = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    try:
        sql = ("SELECT target_id, best_utc, json_extract(record, '$.target_name'), "
               "json_extract(record, '$.star_catalog'), json_extract(record, '$.n_observers'), "
               "json_extract(record, '$.n_positive') FROM events")
        args = []
        if q:
            sql += " WHERE target_id = ? OR json_extract(record, '$.target_name') LIKE ? OR best_utc LIKE ?"
            args = [q, f"%{q}%", f"{q}%"]
        rows = con.execute(sql + " ORDER BY best_utc DESC" + (f" LIMIT {int(limit)}" if limit else ""), args).fetchall()
    finally:
        con.close()
    return [dict(id=f"{t}|{str(u)[:19]}", date=str(u)[:19].replace("T", " "), asteroid=n or t, star=s or "",
                 site=f"{o or 0} observer(s)", status=f"{p or 0} positive", note="") for t, u, n, s, o, p in rows]


def rows_for(src, query=""):
    if src == "archive":
        return archive_rows(query)
    if src == "inbox":
        q = str(query or "").lower()
        roots, out = recording_roots(), []
        for r in obsreport.inbox(obsreport.DIR):
            if q not in json.dumps(r).lower():
                continue
            e = r.get("recording")
            note = f"received {r['received']} UT"
            if e:
                n, hub = int(e.get("sends") or 1), [h for h in e.get("hub") or [] if h.get("status") != "deleted"]
                note += (f", sent {n} times" if n > 1 else "") + (f"; IOTA Hub: {hub[-1]['status']}" if hub else "")
            st = recordings.state(e, roots, quick=True) if e else None
            out.append(dict(id=r["path"], date=r["date"], asteroid=r["object"], star="", site=r["software"],
                            status=st["text"] if st else "old inbox", note=note))
        return out
    if src == "reports":
        q = str(query or "").lower()
        return [dict(id=r["path"], date=r["date"], asteroid=r["asteroid"], star="", site=r["station"],
                     status=r["outcome"], note=f"saved {r['saved'][:16].replace('T', ' ')}")
                for r in obsreport.saved(obsreport.DIR) if q in json.dumps(r).lower()]
    q = str(query or "").lower()
    rows = [_fav_row(e) for e in list_entries(src)]
    return [r for r in rows if not q or q in json.dumps(r).lower()]


PAGE_SOURCES = ("fav", "favall", "archive")     # and 'list:<slug>': shown as the Results table with its filter bar


def page_source(src):
    return src in PAGE_SOURCES or str(src).startswith("list:")


def page_name(src):
    return "_obs_" + re.sub(r"[^A-Za-z0-9_-]+", "_", src) + ".html"


def _entry_dir(src, key):
    """A favorite's own folder (map, preview, globe copies): favorites/<key>, in a list favorites/lists/<slug>/files/<key>."""
    if src.startswith("list:"):
        return os.path.join(favorites.DIR, favorites.LISTS, src[5:], "files", key)
    return os.path.join(favorites.DIR, key)


def _archive_events():
    """The Occult archive's events (report.build_event of observations_log.csv), built once per file version."""
    from pysyzygos import report as R
    _, _, csv_file = observed.paths()
    if not os.path.isfile(csv_file):
        return []
    mt = os.path.getmtime(csv_file)
    if _ARCHIVE.get("mtime") != mt:
        rows, _ = R.read_log(csv_file)
        events = []
        for r in rows:
            try:
                e = R.build_event(r, None, None, "", ROOT)
            except (KeyError, ValueError):
                continue
            n = R.num(r.get("n_observers"))
            e["nres"] = int(n) if n is not None else None              # results of the event: its observers
            events.append(e)
        _ARCHIVE.clear()
        _ARCHIVE.update(mtime=mt, events=events)
    return _ARCHIVE["events"]


def events_page(src, query=""):
    """The events of a source as the Results table (report.to_html) with the filter bar, plus the event choice and
    'results per event' (several stations, sites or reports of one occultation; the archive: its observers). A click
    on a row picks it (obs_pick). Returns (html, n)."""
    from pysyzygos import report as R
    from pysyzygos import urls as U
    from datetime import datetime
    q = str(query or "").strip()
    meta = dict(span="", sort="date", info=None, generated=datetime.now().strftime("%Y-%m-%d %H:%M"), obs=None,
                site=None, pick=True, nres=True, tiles=U.URL_OSM_TILES, paths={})
    if src == "archive":
        events = _archive_events()
        if q:
            keys = {r["id"] for r in archive_rows(q, limit=None)}
            events = [e for e in events if R.event_key(e["tid"], e["utc"]) in keys]
        events = sorted(events, key=lambda e: e["when"], reverse=True)
        n_all = len(events)
        if not q and n_all > ARCHIVE_PAGE_MAX:
            events = events[:ARCHIVE_PAGE_MAX]
        meta.update(title="Observed occultations (IOTA / Occult archive)", layout="observed",
                    observer="observed events (Occult archive)" + (f" matching “{q}”" if q else "")
                    + (f", the newest {len(events)} of {n_all}: search a number, name, year or month for others"
                       if len(events) < n_all else ""))
    else:
        events, sites = [], set()
        for f in list_entries(src):
            if q and q.lower() not in json.dumps(_fav_row(f)).lower():
                continue
            r, site = f.get("record") or {}, f.get("site") or {}
            try:
                e = R.build_event(r, site.get("lat"), site.get("lon"), _entry_dir(src, f["key"]), favorites.DIR)
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
            e.update(fav=dict(key=f["key"], status=f.get("status", ""), note=f.get("note", ""),
                              added=f.get("added", "")), site=site, pick=f["key"])
            if e["kml_abs"]:
                try:
                    meta["paths"][f["key"]] = R.kml_to_data(e["kml_abs"])
                    e["pkey"] = f["key"]
                except Exception:
                    pass
            sites.add(site.get("name", "?"))
            events.append(e)
        events.sort(key=lambda e: e["when"])
        meta.update(title=dict(sources()).get(src, src), favorites=True, statuses=(), groups=R.group_events(events),
                    observer=f"{len(sites)} site{'s' if len(sites) != 1 else ''}: {', '.join(sorted(sites))}"
                    if sites else "no events")
    if events:
        meta["span"] = f" from {min(e['when'] for e in events):%Y-%m-%d} to {max(e['when'] for e in events):%Y-%m-%d}"
    return R.to_html(events, meta), len(events)


def reports_of(entry):
    """Our saved reports of a favorite's event (any station): same asteroid, times within chords.GROUP_TOL_S."""
    from datetime import datetime, timezone
    r = entry.get("record") or {}
    try:
        t0 = datetime.fromisoformat(str(r.get("best_utc"))[:19]).replace(tzinfo=timezone.utc)
    except ValueError:
        return []
    num, name = obsreport._name_parts(r.get("target_id"), r.get("target_name"))
    out = []
    for x in obsreport.saved(obsreport.DIR):
        f = obsreport.load(x["path"]).get("fields") or {}
        same = (str(f.get("asteroid_number") or "") == str(num or "")) if num else \
            (str(f.get("asteroid_name") or "").strip().lower() == str(name or "").strip().lower())
        t = chords.report_time(f)
        if same and t is not None and abs((t - t0).total_seconds()) <= chords.GROUP_TOL_S:
            out.append(x["path"])
    return out


def archive_key_for(src, sel):
    """The Occult archive event of the chosen row ('target|YYYY-MM-DDTHH:MM:SS'), or None: the archive row itself;
    for a favorite, a saved report or a received analysis the archive's event of the same asteroid within
    chords.GROUP_TOL_S."""
    if not sel:
        return None
    if src == "archive":
        return sel
    tid, utc = "", ""
    if src in ("reports", "inbox"):
        f = (obsreport.load(sel).get("fields") or {}) if src == "reports" else obsreport.from_received(sel)[0]
        t = chords.report_time(f)
        tid, utc = str(f.get("asteroid_number") or "").strip(), t.strftime("%Y-%m-%dT%H:%M:%S") if t else ""
    else:
        e = next((x for x in list_entries(src) if x["key"] == sel), None)
        r = (e or {}).get("record") or {}
        tid, utc = str(r.get("target_id") or "").strip(), str(r.get("best_utc") or "")[:19]
    a = chords.archive_star(tid, utc) if tid and utc else None
    return a["key"] if a else None


def chords_job(src, sel):
    """(kind, what, folder) of the chord plot for the chosen event, or (None, why, None): an archive event; a saved
    report (with the other reports of its event); a favorite (the saved reports of its event)."""
    if not sel:
        return None, "Choose an event first", None
    if src == "archive":
        return "archive", sel, os.path.join(ROOT, chords.DIR, chords.slug(sel))
    if src == "reports":
        paths = [sel]
    elif src == "inbox":
        return None, "Open the report form and save it first: the chords come from saved reports", None
    else:
        e = next((x for x in list_entries(src) if x["key"] == sel), None)
        paths = reports_of(e) if e else []
        if not paths:
            return None, ("No saved report of this event yet: open the report form for each station (PyStarLight's "
                          "analysis) and save it"), None
    paths = chords.report_group(paths[0])
    key = obsreport.event_key(obsreport.load(paths[0]).get("fields") or {})
    return "reports", paths, os.path.join(ROOT, chords.DIR, chords.slug(key))


def sites_dict():
    """sites.py's sites (for the equipment of a favorite's site), or {}."""
    try:
        import runpy
        p = os.path.join(ROOT, "sites.py")
        return runpy.run_path(p).get("sites", {}) if os.path.isfile(p) else {}
    except Exception:
        return {}


def status_lines():
    """[(label, value)] for the Status tab."""
    items = favorites.load()
    obs = [e for e in items if e.get("status") == "observed"]
    lists = favorites.lists()
    st = observed.status()
    reports = obsreport.saved(obsreport.DIR)
    roots = [f"{r['name']} = {r['path']}" for r in recording_roots()]
    return [
        ("PySyzygos", f"{__version__} (observation GUI)"),
        ("Data folder", ROOT),
        ("Favorites", f"{len(items)}, of them {len(obs)} marked observed"),
        ("Saved favorites lists", ", ".join(f"{m['name']} ({m['n']})" for m in lists) or "none"),
        ("Occult archive (observed events)",
         f"{st['events']} events until {st['events_until']}" if st else
         "not installed: System tab of the search GUI, Occult data, 'observations'"),
        ("Recording folders", ", ".join(roots) or "none set (System tab)"),
        ("Recordings from PyStarLight", f"{len(recordings.entries(obsreport.DIR))} in "
                                        f"{os.path.join(ROOT, recordings.entries_dir(obsreport.DIR))}, "
                                        f"{len(obsreport.old_inbox(obsreport.DIR))} in the old inbox (API {API})"),
        ("Saved reports", f"{len(reports)} in {os.path.join(ROOT, obsreport.DIR)}"),
        ("Connection for PyStarLight", f"{obsreport.api_file()} (address, key, inbox; read by PyStarLight)"),
    ]


CHECK_CSS = "w-full gap-0 border rounded p-2"           # the prediction check's box (+ its color)
NOT_YET = """**Not built yet** (this first version: lists, archive, report form, imports, IOTA-ES text):

- Online submission (IOTA-ES / SODIS, Occult's format): the form is written as text, to submit by hand.
- More than one D/R pair per report as separate events (second star, satellite): kept as lines under 'More events'.
- The light curve itself (PyStarLight CSV, plots) attached to a report; Occult's LightData/LightValues.
- Observer profile kept once (name, e-mail, address, equipment per site): entered per report for now.
- Chords: time shifts per chord (Occult's 'shift' for a station's clock), satellites and second stars, a shape model's outline.
- Online submission per IOTA region (IOTA-ES, IOTA North America, RASNZ/IOTA ANZ, ...): which forms and channels.
- Observer profiles and several operators / chord stations: from the camera tool, to be managed.
"""


def defaults_panel():
    """System tab, report defaults: the report fields neither the recording, the analysis nor the prediction gives
    (observers, station, telescope, camera, conditions, ...), filled into a report where its field is empty; the
    IOTA region for the Tangra JSON report. Kept in the data folder's gui_observation_state.json."""
    from nicegui import ui
    have = load_state().get("report_defaults") or {}
    W = {}
    with ui.column().classes("w-full max-w-5xl gap-2 border rounded p-3 mb-3"):
        ui.label("Report defaults").classes("text-lg font-semibold")
        ui.label("Filled into a report where its field is still empty, when you open an event, a PyStarLight analysis "
                 "or a pushed report; the report marks them 'from your defaults'. Values from the recording, the "
                 "analysis and the prediction always come first. \u25c6 goes into the Tangra JSON report too "
                 "(IOTA Hub).").classes("text-sm text-slate-600")
        by = {k: (lab, kind, ch) for k, lab, _s, kind, ch in obsreport.FIELDS}
        with ui.grid(columns=3).classes("w-full gap-x-4"):
            for k in obsreport.DEFAULT_KEYS:
                lab, kind, ch = by[k]
                lab = lab + (" \u25c6" if k in obsreport.TANGRA_PATH else "")
                v = str(have.get(k) or "")
                if kind == "choice":
                    opts = {c: c for c in ch} if isinstance(ch, tuple) else {c: t if c == t else f"{c or '_'} {t}" for c, t in ch.items()}
                    opts = {"": "\u2014", **opts} if "" not in opts else opts
                    W[k] = ui.select(opts, label=lab, value=v if v in opts else "")
                else:
                    W[k] = ui.input(lab, value=v)
                if k in obsreport.TANGRA_PATH:
                    W[k].tooltip("goes into the Tangra JSON report: " + obsreport.TANGRA_PATH[k])
            W["region"] = ui.select({"": "\u2014", **{r: r for r in obsreport.REGIONS}}, label="IOTA region \u25c6",
                                    value=have.get("region") if have.get("region") in obsreport.REGIONS else "").tooltip(
                "goes into the Tangra JSON report: optionalData.submission.region")

        def save():
            d = {k: w.value for k, w in W.items() if w.value not in (None, "")}
            save_state(report_defaults=d)
            ui.notify(f"Defaults saved ({len(d)} fields)")
        ui.button("Save defaults", on_click=save).props("outline dense")


def folders_panel():
    """System tab, recording folders: the named folders with the movies on this computer, the search for moved
    recordings, and taking over the old inbox."""
    from nicegui import run, ui
    rows = [dict(r) for r in recording_roots()]
    with ui.column().classes("w-full max-w-5xl gap-2 border rounded p-3 mb-3"):
        ui.label("Recording folders").classes("text-lg font-semibold")
        ui.label("Where your movies are on this computer, each archive with a short name. PySyzygos keeps references "
                 "such as video-archive/2026/20260312 and copies only the small files (report, analysis, light curve, "
                 "log); it writes nothing there but the pictures of 'Check prediction' (<movie>-pysyzygos-...). Moved "
                 "the whole archive, or another drive letter? Change "
                 "its path here and keep its name. This list belongs to this computer (your settings folder), not to "
                 "the data folder.").classes("text-sm text-slate-600")
        box = ui.column().classes("w-full gap-1")

        def draw():
            box.clear()
            with box:
                for k, r in enumerate(rows):
                    with ui.row().classes("w-full items-center no-wrap gap-2"):
                        ui.input("Name", value=r.get("name", "")).classes("w-48").on_value_change(
                            lambda e, r=r: r.update(name=e.value))
                        ui.input("Folder", value=r.get("path", "")).classes("grow").on_value_change(
                            lambda e, r=r: r.update(path=e.value))
                        ok = os.path.isdir(os.path.expanduser(r.get("path") or ""))
                        ui.label("found" if ok else "not connected" if r.get("path") else "").classes(
                            "text-xs w-24 " + ("text-green-800" if ok else "text-amber-700"))
                        ui.button(icon="delete", on_click=lambda k=k: (rows.pop(k), draw())).props(
                            "flat dense round").tooltip("Take it off the list (nothing is deleted; Save to keep)")
        draw()

        def save():
            rows[:] = [dict(r) for r in recordings.save_roots(rows)]
            draw()
            ui.notify(f"{len(rows)} recording folder(s) saved", type="positive")

        async def find():
            n_ = ui.notification("Looking for moved recordings in the recording folders…", spinner=True, timeout=None)
            try:
                n = await run.io_bound(recordings.find_moved, obsreport.DIR, recording_roots())
            finally:
                n_.dismiss()
            ui.notify(f"{n} moved recording(s) found again" if n else "No moved recording found", type="positive" if n
                      else "info")

        async def merge():
            old = recordings.old_inbox(obsreport.DIR)
            if not old:
                ui.notify("The old inbox is empty")
                return
            with ui.dialog() as dlg, ui.card().classes("w-[760px] max-w-full"):
                ui.label(f"Take over {len(old)} old inbox entries?").classes("font-semibold")
                ui.label("The same recording sent several times becomes one entry with its earlier versions. Where the "
                         "same file lies in a recording folder, only the reference is kept. The old folders are moved "
                         "to observations/inbox/merged; nothing is deleted.").classes("text-sm")
                with ui.column().classes("gap-0 max-h-80 overflow-auto"):
                    for x in old:
                        ui.label(f"{x['date']}  {x['object']}  (received {x['received']} UT)").classes("text-sm")
                with ui.row():
                    ui.button("Take over", on_click=lambda: dlg.submit(True)).props("color=primary")
                    ui.button("Cancel", on_click=lambda: dlg.submit(False)).props("flat")
            if not await dlg:
                return
            n_ = ui.notification("Taking over the old inbox…", spinner=True, timeout=None)
            try:
                n, left = await run.io_bound(recordings.merge_inbox, obsreport.DIR, recording_roots())
            finally:
                n_.dismiss()
            ui.notify(f"{n} taken over; now {len(recordings.entries(obsreport.DIR))} recording(s)"
                      + ("; left: " + "; ".join(left) if left else ""), type="warning" if left else "positive",
                      multi_line=True, timeout=10000)
        with ui.row():
            ui.button("Add folder", on_click=lambda: (rows.append(dict(name="", path="")), draw())).props("flat dense")
            ui.button("Save folders", on_click=save).props("outline dense")
            ui.button("Find moved recordings", on_click=find).props("flat dense").tooltip(
                "Recordings whose folder is gone: looked for by name and content in all folders above")
            ui.button("Take over the old inbox…", on_click=merge).props("flat dense")


def hub_panel():
    """System tab, IOTA Hub: the API key (home.config_dir()/iota_hub.json, mode 600; shown masked, never sent to the
    page), Save / Remove, and a read test."""
    from nicegui import run, ui
    from pysyzygos import iotahub as H
    with ui.column().classes("w-full max-w-3xl gap-2 border rounded p-3"):
        ui.label("IOTA Hub").classes("text-lg font-semibold")
        ui.label("Your API key for IOTA Hub's public API: reading events and observations, and creating drafts of your "
                 "own observations (made on the Hub's developers page with the permissions read and "
                 "observations:write). It is kept in your settings folder, readable by you only, never in the data "
                 "folder. Use the same email address as for OccultWatcher: the Hub links the two accounts by "
                 "it.").classes("text-sm text-slate-600")
        ui.link("Make or manage keys on iota-hub.com", U.URL_IOTA_HUB_WEB + "/developers/keys",
                new_tab=True).classes("text-sm")
        now = ui.label().classes("text-sm")
        with ui.row().classes("w-full items-end gap-2"):
            new = ui.input("New API key", password=True, password_toggle_button=True).props(
                "dense autocomplete=off").classes("grow")
            ui.button("Save", on_click=lambda: save()).props("outline dense")
            ui.button("Remove", on_click=lambda: remove()).props("flat dense color=negative")
            ui.button("Test", on_click=lambda: test()).props("outline dense")
        result = ui.label().classes("text-sm")

        def show():
            k = H.load_config().get("api_key")
            now.text = (f"Key in use: {H.masked(k)}  ({H.key_file()})" if k else
                        f"No key set ({H.key_file()}).")

        def save():
            k = (new.value or "").strip()
            if not k.startswith("iotahub_"):
                ui.notify("That does not look like an IOTA Hub key (iotahub_...)", type="warning")
                return
            H.save_key(k)
            new.value = ""
            show()
            ui.notify("Key saved")

        def remove():
            H.save_key("")
            show()
            ui.notify("Key removed")

        async def test():
            result.text = "asking IOTA Hub ..."
            try:
                ev = await run.io_bound(lambda: H.Hub().events(limit=5, max_items=5))
                ob = await run.io_bound(lambda: H.Hub().observations(limit=5, max_items=5))
                result.text = f"OK: the key reads events ({len(ev)} shown) and observations ({len(ob)} shown)."
            except Exception as ex:                       # HubError, network
                result.text = f"Failed: {ex}"
        show()


def build_page():
    from nicegui import ui
    S = dict(src=load_state().get("source", "fav"), sel=None, entry=None, archive=None, source=None,
             imports=[], report_path=None, origin={}, given={}, setting=False)
    W = {}

    ui.page_title("PySyzygos Observation Manager")
    with ui.header().classes("items-center bg-slate-800"):          # as the search GUI's header
        ui.element("img").props('src=/pysyzygos_logo.svg alt=""').classes("w-9 h-9")
        ui.label("PySyzygos").classes("text-xl font-semibold")
        ui.label(f"v{__version__}").classes("text-xs text-slate-400 self-end mb-1").tooltip(
            f"PySyzygos {__version__} \u201c{__codename__}\u201d")
        ui.label("observation manager").classes("text-slate-300")
        ui.space()
        ui.label(os.path.basename(os.path.abspath(ROOT)) or ROOT).classes("text-slate-300 text-sm").tooltip(
            f"Data folder: {ROOT}")
        ui.button("About", on_click=lambda: about.open()).props("flat dense color=white no-caps")
        ui.button(icon="power_settings_new", on_click=lambda: quit_dialog()).props(
            "flat dense round color=white").tooltip("Restart or quit the observation GUI (this app only; the search "
                                                    "GUI is a separate program)")

    def quit_dialog():
        with ui.dialog() as qd, ui.card().classes("max-w-md"):
            ui.label("Restart or quit the observation GUI?").classes("font-semibold")
            ui.label("Restart: it starts again on the same port (with any update you installed) and this page "
                     "reconnects by itself. " + ("(Server mode: no Quit here; stop it on the server.)" if RUN.get("server")
                                                 else "Quit: it ends; close this browser tab afterwards.")
                     + " The search GUI is not affected.").classes("text-sm")
            with ui.row():
                ui.button("Restart", on_click=lambda: (qd.close(), restart_app())).props("color=primary")
                if not RUN.get("server"):
                    ui.button("Quit", on_click=lambda: (qd.close(), quit_app())).props("color=negative")
                ui.button("Cancel", on_click=qd.close).props("flat")
        qd.open()
    with ui.dialog() as about, ui.card().classes("max-w-xl"):
        with ui.row().classes("items-center gap-4 no-wrap"):
            ui.element("img").props('src=/pysyzygos_logo.svg alt=""').classes("w-20 h-20")
            with ui.column().classes("gap-0"):
                ui.label("PySyzygos Observation Manager").classes("text-2xl font-semibold")
                ui.label(f"Version {__version__} \u201c{__codename__}\u201d").classes("text-slate-600")
                ui.label(f"by {__author__}").classes("text-sm text-slate-600")
        ui.label("The observation side of PySyzygos, a separate app beside the search GUI: your observed events "
                 "(favorites marked observed, saved lists), the IOTA / Occult archive of observed occultations, and "
                 "the observation report of each event and station. The report is prefilled from the prediction, "
                 "takes the recording's own data (GPS site and time, camera, telescope, observers) and the light-"
                 "curve analysis from PyStarLight, shows where every value came from, and is written as an IOTA-ES "
                 "report form for the submission. Every observed event, positive or negative, adds to what we know "
                 "about the sizes, shapes and orbits of the small bodies of the Solar System.").classes("text-sm")
        ui.label("Automated video analysis from PyStarLight is imported directly: the D and R times with their "
                 "accuracy from its light-curve fit, and the recording's own data (GPS site and time, camera, "
                 "telescope, observers), sent by PyStarLight (on this computer the connection sets itself up), found "
                 "in your recording folders, or loaded as its .event.json; no retyping.").classes("text-sm mt-2")
        ui.label("Chords: the stations of one event (an event of the archive, or our reports of all its stations) "
                 "in the fundamental plane, an ellipse fitted to them and the profile plot, with Occult's fit for "
                 "comparison.").classes("text-sm mt-2")
        ui.label("Early version: lists, archive, report form, imports, the IOTA-ES text and the chord plot. The "
                 "submission itself and the forms of the other IOTA regions are still to come (Status "
                 "tab).").classes("text-sm mt-2")
        ui.label("Credits").classes("font-semibold mt-2")
        ui.label("Report form: IOTA-ES (European Section of the International Occultation Timing Association) \u00b7 "
                 "archive of observed occultations: D. Herald's Occult data, published by IOTA, and NASA PDS Small "
                 "Bodies Node (Herald, Dunham et al.) \u00b7 light curves and recording data: PyStarLight \u00b7 "
                 "stars: ESA Gaia DR3 \u00b7 interface: NiceGUI \u00b7 developed with the help of Claude "
                 "(Anthropic) via Claude Code. Full references: README.md.").classes("text-xs text-slate-600")
        ui.label(f"Data folder: {ROOT} \u00b7 reports in {os.path.join(ROOT, obsreport.DIR)} \u00b7 connection "
                 f"for PyStarLight: {obsreport.api_file()}").classes("text-xs text-slate-600 mt-2")
        ui.label(f"{__copyright__}. Free software under the GNU GPL v3 or later ({__license__}); no warranty.").classes(
            "text-xs text-slate-600 mt-2")
        with ui.row().classes("w-full items-center justify-between mt-2"):
            ui.link(__url__, __url__, new_tab=True).classes("text-sm")
            ui.link("OBSERVATION-MANAGER.md", __url__.rstrip("/") + "/blob/main/OBSERVATION-MANAGER.md",
                    new_tab=True).classes("text-sm")
            ui.button("Close", on_click=about.close).props("flat")
    with ui.tabs().classes("w-full") as tabs:
        t_events, t_report = ui.tab("Events"), ui.tab("Report")
        t_chords = ui.tab("Chords")
        t_system = ui.tab("System")
    with ui.tab_panels(tabs, value=t_events).classes("w-full"):
        with ui.tab_panel(t_system):
            folders_panel()
            defaults_panel()
            hub_panel()
        with ui.tab_panel(t_events):
            with ui.row().classes("w-full items-end gap-3"):
                src_sel = ui.select(dict(sources()), value=S["src"] if S["src"] in dict(sources()) else "fav",
                                    label="Events from").classes("w-72")
                q_in = ui.input("Search (asteroid, star, site, date; archive: number, name or date)").classes(
                    "grow")
                ui.button("Search", on_click=lambda: fill_table()).props("outline")
            table = ui.table(columns=[dict(name=k, label=lab, field=k, sortable=True, align="left")
                                      for k, lab in (("date", "Date (UT)"), ("asteroid", "Asteroid"),
                                                     ("star", "Star"), ("site", "Site / observers"),
                                                     ("status", "Status"), ("note", "Note"))],
                             rows=[], row_key="id", selection="single", pagination=25).classes("w-full")
            frame = ui.element("iframe").style("width: 100%; height: 72vh; border: 0; display: block")
            with ui.row().classes("items-end gap-3"):
                pick_lbl = ui.label("").classes("text-sm text-slate-600")
                obs_sel = ui.select({}, label="Observer of the archive event (prefills station and D/R)").classes(
                    "w-96")
                obs_sel.set_visibility(False)
                ui.button("Open the report form", on_click=lambda: open_report()).props("color=primary")
                ui.button("Chord plot", on_click=lambda: chord_plot()).props("outline").tooltip(
                    "The chords of the chosen event in the fundamental plane, an ellipse fitted to them and the "
                    "profile plot: an archive event, or our saved reports of all stations of the event")
                ui.button("Archive record", on_click=lambda: archive_record()).props("outline").tooltip(
                    "The whole record of the event in the IOTA / Occult archive (as the search GUI's Results tab "
                    "shows it): event, star, fit, satellite, every observer with their times, our check. For a "
                    "favorite or a report: the archive's event of the same asteroid and time, if it has one")
        with ui.tab_panel(t_chords):
            ch_title = ui.label("No event: Events tab, choose one, 'Chord plot'.").classes("text-lg font-semibold")
            with ui.row().classes("items-end gap-3"):
                ch_mode = ui.select({"auto": "auto (by the number of chords)", "ellipse": "ellipse",
                                     "circle": "circle", "fixed": "fixed diameter"}, value="auto",
                                    label="Shape fitted").classes("w-64")
                ch_dia = ui.number("Diameter for 'fixed' (km)", format="%.1f").classes("w-48").tooltip(
                    "Empty: the predicted diameter")
                ch_miss = ui.checkbox("Misses as limits").tooltip(
                    "A miss whose track passes inside the outline pushes the fit away from it")
                ui.button("Compute again", on_click=lambda: chord_plot(rebuild=True)).props("outline").tooltip(
                    "Place the stations again (today's JPL Horizons orbit; reports changed since)")
                ui.button("Download SVG", on_click=lambda: chord_download()).props("outline")
            ch_info = ui.label("").classes("text-sm text-slate-600")
            ch_svg = ui.html("").classes("w-full overflow-auto")
            ui.label("Chords in the fit (untick to leave one out; misses count with 'Misses as limits')").classes(
                "text-sm font-medium mt-2")
            ch_table = ui.table(columns=[dict(name=k, label=lab, field=k, align="left") for k, lab in (
                ("n", "#"), ("result", "Result"), ("station", "Observer, station"), ("d", "D (UT)"), ("r", "R (UT)"),
                ("dur", "Duration (s)"), ("oc", "O−C D / R (s)"), ("km", "Radial D / R (km)"), ("note", "Note"))],
                rows=[], row_key="n", selection="multiple").props("dense flat").classes("w-full")
        with ui.tab_panel(t_report):
            title = ui.label("No event chosen: Events tab, choose one, 'Open the report form'.").classes(
                "text-lg font-semibold")
            with ui.row().classes("items-center gap-2"):
                ui.button("Find PyStarLight analysis", on_click=lambda: find_psl()).props("outline dense").tooltip(
                    "Search the PyStarLight folder(s) for <movie>.event.json of this date and asteroid and fill "
                    "D/R times, errors, recording, camera and site from it")
                ui.upload(label="PyStarLight .event.json", auto_upload=True,
                          on_upload=lambda e: upload(e, "psl")).props("accept=.json dense flat").classes("w-56")
                ui.upload(label="IOTA-ES report .txt", auto_upload=True,
                          on_upload=lambda e: upload(e, "iotaes")).props("accept=.txt dense flat").classes("w-56")
                ui.button("Save", on_click=lambda: do_save()).props("color=primary")
                ui.button("IOTA-ES report (.txt)", on_click=lambda: do_export()).props("outline").tooltip(
                    "Save, then download the report as IOTA-ES report form text (for the submission)")
                ui.button("Tangra JSON (.json)", on_click=lambda: tangra_download()).props("outline").tooltip(
                    "Download the report as a Tangra JSON report (format version 1, the file IOTA Hub reads): the "
                    "fields marked \u25c6, completed from the favorite and your defaults; what is still missing is "
                    "shown")
                ui.button("IOTA Hub draft", on_click=lambda: hub_draft()).props("outline").tooltip(
                    "Upload the Tangra JSON report with the light curve and the log as a DRAFT to IOTA Hub (asks "
                    "first); the Hub's checks are shown; submitting is a separate click")
                ui.button("Check prediction", on_click=lambda: check_prediction()).props("outline").tooltip(
                    "Search this event again at the report's station with today's orbit and compare the observed D/R "
                    "with it: mid-time, duration against the predicted chord, the distance from the center line the "
                    "chord implies, and how the prediction moved since the favorite's")
                auto_chk = ui.checkbox("automatically", value=bool(load_state().get("check_auto", True))).tooltip(
                    "Check the prediction when a report with D and R is opened or an analysis is taken over. A search of "
                    "the last 7 days is used again; the button always searches anew")
                auto_chk.on_value_change(lambda e: save_state(check_auto=bool(e.value)))
                extras_chk = ui.checkbox("PySyzygos extra fields", value=bool(load_state().get("extras", True))).tooltip(
                    "Also write PySyzygos' own lines into the report form (Gaia DR3 id, personal equation, telescope "
                    "model, focal reducer, more events, and where each field came from). Off: only the form's lines")
                extras_chk.on_value_change(lambda e: save_state(extras=bool(e.value)))
            files_box = ui.column().classes("w-full gap-0 border rounded p-2 bg-slate-50")
            files_box.set_visibility(False)
            missing_lbl = ui.label("").classes("text-sm text-amber-700")
            hub_box = ui.column().classes("w-full gap-1 border rounded p-2 bg-sky-50")
            hub_box.set_visibility(False)
            check_box = ui.column().classes(CHECK_CSS + " bg-slate-50")
            check_box.set_visibility(False)
            ui.label("\u25c6 goes into the Tangra JSON report (IOTA Hub); all fields but those marked "
                     "(IOTA Hub) go into the IOTA-ES form. Empty "
                     "fields are filled from your defaults (System tab), marked 'from your defaults'.").classes(
                "text-xs text-slate-500")
            for sec in obsreport.SECTIONS:
                with ui.expansion(sec, value=sec in ("Event", "Observation")).classes("w-full border rounded"):
                    with ui.grid(columns=3).classes("w-full gap-x-4"):
                        for key, lab, s_, kind, choices in obsreport.FIELDS:
                            if s_ != sec:
                                continue
                            lab = lab + (" \u25c6" if key in obsreport.TANGRA_PATH else "")
                            if kind == "choice":
                                opts = ({c: c for c in choices} if isinstance(choices, tuple) else
                                        {c: t if c == t else f"{c or '_'} {t}" for c, t in choices.items()})
                                W[key] = ui.select({"": "—", **opts} if "" not in opts else opts, label=lab,
                                                   value="")
                            elif kind == "area":
                                W[key] = ui.textarea(lab).classes("col-span-3").props("rows=2")
                            else:
                                W[key] = ui.input(lab)
                            W[key].on_value_change(lambda e, key=key: edited(key))
                            if key in obsreport.TANGRA_PATH:
                                W[key].tooltip("goes into the Tangra JSON report: " + obsreport.TANGRA_PATH[key])

    def get_fields():
        return {k: ("" if w.value is None else w.value) for k, w in W.items()}

    def mark(key):
        """The field's hint: where its value came from (the recording's are the authentic data)."""
        o = S["origin"].get(key, "")
        hint = ""
        if o.startswith("edited"):
            hint = f"edited by hand (from {obsreport.PSL_ORIGIN.get(o.split(' ', 1)[-1], '?')}: " \
                   f"{S['given'].get(key, '')})"
        elif o:
            hint = f"from {obsreport.PSL_ORIGIN.get(o, o)}"
        W[key].props(f'hint="{hint}"' if hint else "hint=''")
        W[key].classes(replace="text-amber-800" if o.startswith("edited") else
                       "text-green-800" if o == "recording" else "")

    def edited(key):
        if not S["setting"]:
            o = S["origin"].get(key, "")
            if o and not o.startswith("edited") and str(W[key].value or "") != str(S["given"].get(key, "")):
                S["origin"][key] = f"edited {o}"
                mark(key)
            elif o.startswith("edited") and str(W[key].value or "") == str(S["given"].get(key, "")):
                S["origin"][key] = o.split(" ", 1)[1]
                mark(key)
        show_missing()

    def set_fields(f, only_known=False, origin=None):
        S["setting"] = True
        try:
            _set_fields(f, only_known)
        finally:
            S["setting"] = False
        for k in f:
            if k in W and (not only_known or f[k] not in ("", None)):
                if origin and k in origin:
                    S["origin"][k], S["given"][k] = origin[k], "" if f[k] is None else str(f[k])
                elif not only_known:
                    S["origin"].pop(k, None)
                mark(k)
        show_missing()

    def _set_fields(f, only_known=False):
        for k, w in W.items():
            if only_known and (k not in f or f[k] in ("", None)):
                continue
            v = f.get(k, "")
            v = "" if v is None else v
            if isinstance(w, ui.select):
                opts = w.options if isinstance(w.options, dict) else {o: o for o in w.options}
                if str(v) not in opts:
                    w.options = {**opts, str(v): str(v)}
                    w.update()
                w.value = str(v)
            else:
                w.value = str(v)

    def show_missing():
        m = obsreport.missing(get_fields())
        missing_lbl.text = ("Still missing for a submission: " + ", ".join(m)) if m else "Complete for a submission."

    async def fill_table():
        from nicegui import run
        src = S["src"] = src_sel.value
        save_state(source=src)
        S["sel"] = None
        pick_lbl.text = ""
        obs_sel.set_visibility(False)
        paged = page_source(src)
        table.set_visibility(not paged)
        frame.set_visibility(paged)
        if not paged:
            table.rows = rows_for(src, q_in.value)
            table.selected = []
            table.update()
            return
        name = page_name(src)
        if src == "archive" and "events" not in _ARCHIVE:
            ui.notify("Reading the Occult archive (once per start)…")
        PAGES[name], n = await run.io_bound(events_page, src, q_in.value)
        frame.props(f'src="/fav/{name}?t={time.time():.0f}"')

    def picked(key, label=""):
        """A row of the events page was clicked (obs_pick)."""
        S["sel"] = key or None
        pick_lbl.text = f"Chosen: {label or key}" if key else ""
        archive_observers()

    def archive_observers():
        if S["sel"] and src_sel.value == "archive":
            rec, cts = observed.find(S["sel"])
            names = [s.get("observer") for s in (rec or {}).get("obs_sites") or [] if s.get("observer")]
            obs_sel.options = {"": "— the event only —", **{n: n for n in names}}
            obs_sel.value = ""
            obs_sel.update()
            obs_sel.set_visibility(True)
            if rec:
                pick_lbl.text = f"Chosen: {rec.get('target_name') or rec.get('target_id')} {S['sel'].split('|')[-1]}"
        else:
            obs_sel.set_visibility(False)
    ui.on("obs_pick", lambda e: picked(e.args if isinstance(e.args, str) else (e.args or [""])[0]))

    def on_select(e):
        rows = e.selection if hasattr(e, "selection") else table.selected
        S["sel"] = rows[0]["id"] if rows else None
        archive_observers()
    table.on_select(on_select)

    def on_row(e):                                               # a click anywhere on the row chooses it too
        table.selected = [e.args[1]]
        S["sel"] = e.args[1]["id"]
        archive_observers()
    table.on("rowClick", on_row)

    def archive_record():
        from pysyzygos import gui_observed
        if not S["sel"]:
            ui.notify("Choose an event first", type="warning")
            return
        key = archive_key_for(src_sel.value, S["sel"])
        if key is None:
            ui.notify("This event is not in the Occult archive (yet): the archive holds reported observations, "
                      "updated with the Occult data add-on", type="warning", multi_line=True)
            return
        gui_observed.dialog(key)

    CH = dict(data=None, folder=None, busy=False)

    async def chord_plot(rebuild=False):
        """Show the chord plot of the chosen event (Events tab), computing it first if needed (a process of its own:
        SPICE and JPL Horizons); our reports changed since the last computation: computed again."""
        import asyncio, sys as _sys
        if CH["busy"]:
            ui.notify("Still computing the chords…")
            return
        if rebuild and CH["data"]:
            ev = CH["data"]["event"]
            kind, what, folder = ("archive", ev["key"], CH["folder"]) if ev["source"] == "occult archive" else \
                ("reports", chords.report_group(ev["reports"][0]), CH["folder"])
        else:
            kind, what, folder = chords_job(src_sel.value, S["sel"])
        if kind is None:
            ui.notify(what, type="warning", multi_line=True)
            return
        js = os.path.join(folder, "chords.json")
        stale = os.path.isfile(js) and ((kind == "reports" and any(
            os.path.getmtime(p) > os.path.getmtime(js) for p in what)) or chords.load(js).get("format", 1) < chords.FORMAT)
        if rebuild or stale or not os.path.isfile(js):
            CH["busy"] = True
            n = ui.notification("Computing the chords (JPL Horizons orbit, the stations in the fundamental "
                                "plane)…", spinner=True, timeout=None)
            try:
                args = [_sys.executable, "-u", "-m", "pysyzygos", "chords"] + (
                    ["archive", what] if kind == "archive" else ["reports", *what])
                env = dict(os.environ, PYSYZYGOS_HOME=ROOT, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
                p = await asyncio.create_subprocess_exec(*args, cwd=ROOT, env=env, stdout=asyncio.subprocess.PIPE,
                                                         stderr=asyncio.subprocess.STDOUT)
                out = (await p.communicate())[0].decode("utf-8", "replace")
            finally:
                CH["busy"] = False
                n.dismiss()
            if p.returncode != 0 or not os.path.isfile(js):
                tail = [x for x in out.strip().splitlines() if x.strip()][-3:]
                ui.notify("Chords not computed: " + " / ".join(tail)[-400:], type="negative", multi_line=True,
                          timeout=0, close_button=True)
                return
        CH["data"], CH["folder"] = chords.load(js), folder
        o = CH["data"].get("fit_opts") or {}
        S["setting"] = True
        try:
            ch_mode.value, ch_miss.value = o.get("mode", "auto"), bool(o.get("misses"))
            ch_dia.value = o.get("diameter")
        finally:
            S["setting"] = False
        show_chords()
        tabs.value = t_chords

    def show_chords():
        d = CH["data"]
        ev, f = d["event"], d.get("fit") or {}
        ch_title.text = f"{chords.label(ev)} {ev['utc'][:19].replace('T', ' ')} UT · " + \
            ("Occult archive" if ev["source"] == "occult archive" else f"{len(ev.get('reports') or [])} saved report(s)")
        ch_info.text = (f"Star: {d.get('star_used', '')}. Computed {d.get('made', '')[:16].replace('T', ' ')} UT "
                        f"(PySyzygos {d.get('version', '')}). " + "; ".join(chords.fit_lines(d, f))
                        + (f". Occult's fit: {ev['archive_fit']['major']:.1f} × {ev['archive_fit']['minor']:.1f} km, "
                           f"PA {ev['archive_fit']['pa']:.1f}°, center {ev['archive_fit']['x']:+.1f}, "
                           f"{ev['archive_fit']['y']:+.1f} km" if (ev.get("archive_fit") or {}).get("x") is not None
                           else ""))
        ch_svg.content = chords.svg(d, f)
        per = dict(f.get("stations") or {}, **((d.get("fit_sat") or {}).get("stations") or {}))
        rows = []
        for s_ in d["stations"]:
            r = per.get(str(s_["n"])) or {}
            dur = s_["r_t"] - s_["d_t"] if s_.get("d_t") is not None and s_.get("r_t") is not None else None
            body = s_.get("body") or "main"
            rows.append(dict(n=s_["n"], result=s_["result"] + (f" ({body})" if body != "main" else ""), station=f"{s_['observer']}, {s_['place']}".strip(", "),
                             d=(s_.get("d_utc") or "")[11:22], r=(s_.get("r_utc") or "")[11:22],
                             dur="" if dur is None else f"{dur:.2f}",
                             oc=(" / ".join("\u2014" if r.get(k) is None else f"{r[k]:+.2f}" for k in ("d_s", "r_s"))
                                 if r.get("d_s") is not None or r.get("r_s") is not None else "outside the fit"
                                 if "d_km" in r else "inside the fit!" if r.get("miss_inside") else ""),
                             km=" / ".join("\u2014" if r.get(k) is None else f"{r[k]:+.1f}" for k in ("d_km", "r_km"))
                             if "d_km" in r else "",
                             note=s_.get("note", "")))
        S["setting"] = True
        try:
            ch_table.rows = rows
            ch_table.selected = [x for x, s_ in zip(rows, d["stations"]) if s_.get("include", True)
                                 and s_["result"] in ("positive", "miss")]
            ch_table.update()
        finally:
            S["setting"] = False

    def chord_refit(*_):
        """Fit and draw again (no SPICE): the shape, misses, the chords ticked."""
        d = CH["data"]
        if S["setting"] or not d:
            return
        on = {x["n"] for x in ch_table.selected}
        for s_ in d["stations"]:
            if s_["result"] in ("positive", "miss"):
                s_["include"] = s_["n"] in on
        d["fit_opts"] = dict(mode=ch_mode.value or "auto", misses=bool(ch_miss.value),
                             **({"diameter": float(ch_dia.value)} if ch_dia.value else {}))
        chords.save(d, CH["folder"])
        show_chords()
    ch_mode.on_value_change(chord_refit)
    ch_miss.on_value_change(chord_refit)
    ch_dia.on("blur", chord_refit)
    ch_table.on_select(chord_refit)

    def chord_download():
        if not CH["data"]:
            ui.notify("No chord plot yet", type="warning")
            return
        ev = CH["data"]["event"]
        ui.download(os.path.join(CH["folder"], "profile.svg"), f"chords_{chords.slug(ev['key'])}.svg")

    def open_report():
        if not S["sel"]:
            ui.notify("Choose an event in the table first", type="warning")
            return
        src, S["imports"], S["report_path"], S["origin"], S["given"] = src_sel.value, [], None, {}, {}
        S["psl_path"] = S["received"] = S["received_dir"] = S["rec"] = None
        psl = None
        if src == "inbox":
            use_received(S["sel"])
            g, note, og = obsreport.from_received(S["sel"])
            entries = list_entries("favall") + [e for v, _ in sources() if v.startswith("list:")
                                                for e in list_entries(v)]
            hit = obsreport.matching(g, entries)
            f = obsreport.from_favorite(hit[0], sites_dict()) if hit else obsreport.blank()
            S["source"] = dict(kind="recording" if S["rec"] else "pystarlight inbox", file=os.path.basename(S["sel"]),
                               key=hit[0]["key"] if hit else "")
            psl = (g, note, og)
        elif src == "archive":
            rec, cts = observed.find(S["sel"])
            f = obsreport.from_archive(rec or {}, cts, obs_sel.value or None)
            S["source"] = dict(kind="occult archive", key=S["sel"], observer=obs_sel.value or "")
        elif src == "reports":
            r = obsreport.load(S["sel"])
            f, S["source"], S["report_path"] = r.get("fields") or {}, r.get("source") or {}, S["sel"]
            name, old = str(S["source"].get("file") or ""), obsreport.inbox_dir(obsreport.DIR)
            if name and S["source"].get("kind") == "recording":
                use_received(os.path.join(recordings.entries_dir(obsreport.DIR), name))
            elif name and S["source"].get("kind") == "pystarlight inbox":
                use_received(next((p for p in (os.path.join(old, name), os.path.join(old, recordings.MERGED, name))
                                   if os.path.exists(p)), os.path.join(old, name)))
        else:
            e = next((x for x in list_entries(src) if x["key"] == S["sel"]), None)
            if e is None:
                ui.notify("That favorite is gone (list changed?)", type="warning")
                return
            f = obsreport.from_favorite(e, sites_dict())
            S["source"] = dict(kind="favorite" if src.startswith("fav") else "list", key=e["key"],
                               list=src[5:] if src.startswith("list:") else "")
        pred = {k: "prediction" for k in ("predict_time", "pred_d", "pred_r", "probability", "pred_duration",
                                          "dist_center_km", "path_width_km") if f.get(k) not in ("", None)}
        set_fields({**obsreport.blank(), **f}, origin=pred)
        if psl:
            e = recordings.load(S["rec"]) if S["rec"] else None
            apply_import(*psl, kind="pystarlight", software=e["software"] if e else "" if S["received_dir"] else
                         obsreport.software_of(S["sel"]))
        elif not S["report_path"]:
            fill_defaults()
        if S["report_path"]:
            r = obsreport.load(S["report_path"])
            S["origin"].update(r.get("origin") or {})
            for k in S["origin"]:
                if k in W:
                    mark(k)
        show_files()
        auto_check()
        f = get_fields()                                         # with the imports
        title.text = (f"({f.get('asteroid_number')}) " if f.get("asteroid_number") else "") + \
            f"{f.get('asteroid_name', '')} occults {f.get('star', '')} on {f.get('date', '')}" + \
            (f" {f['predict_time']} UT" if f.get("predict_time") else "") + \
            (f" \u00b7 {f['station'] or f.get('observer1', '')}" if f.get("station") or f.get("observer1") else "")
        tabs.value = t_report

    def use_received(path):
        """Remember a recording's entry (or a pushed report in the old inbox): the Tangra JSON report and the IOTA Hub
        draft take its values and files."""
        if recordings.is_entry(path):
            e = recordings.rescan(recordings.load(path), obsreport.DIR, recording_roots())
            rep = recordings.part_path(e, "report")
            S["rec"], S["received"] = e["path"], obsreport.load(rep) if rep else None
            return
        if os.path.isdir(path) and path.endswith(".report"):
            try:
                S["received"], S["received_dir"] = obsreport.load(os.path.join(path, "report.json")), path
            except (OSError, ValueError) as ex:
                ui.notify(f"{os.path.basename(path)}: not readable ({ex})", type="warning")

    def show_files():
        """The box with the opened recording's files: where they are, and what to do when they are not."""
        e = recordings.load(S["rec"]) if S.get("rec") else None
        files_box.set_visibility(bool(e))
        files_box.clear()
        if not e:
            return
        st = recordings.state(e, recording_roots())
        look = dict(found=("check_circle", "text-green-700", "in the movie folder"),
                    copy=("inventory_2", "text-sky-700", "kept copy"),
                    changed=("change_circle", "text-amber-700", "changed in the movie folder since it was sent"),
                    missing=("help", "text-red-700", "not found"))
        with files_box:
            with ui.row().classes("w-full items-center gap-2"):
                ui.label("Recording").classes("font-semibold text-sm")
                ui.label(st["text"]).classes("text-sm grow " + ("text-amber-700" if st["state"] in ("offline", "missing")
                                                                else "text-slate-600"))
                if any(f["state"] == "changed" and f["part"] == "event" for f in st["files"]):
                    ui.button("Take over the new analysis", on_click=lambda: take_over(
                        os.path.join(st["folder"], e["stem"] + recordings.EVENT))).props("dense outline").tooltip(
                        "PyStarLight analysed this movie again: its values into the form; the former files are kept as "
                        "an earlier version")
                if st["state"] in ("offline", "missing"):
                    ui.button("Locate…", on_click=lambda: locate_dialog(e)).props("dense outline")
                ui.button(icon="refresh", on_click=lambda: (use_received(S["rec"]), show_files())).props(
                    "flat dense round").tooltip("Look again (e.g. for a Tangra .lc made since)")
            for f in st["files"]:
                icon, css, tip = look[f["state"]]
                with ui.row().classes("items-center gap-1 no-wrap"):
                    ui.icon(icon).classes(css).tooltip(tip)
                    ui.label(f"{recordings.file_text(f['part'], f['name'])}: {f['name']}"
                             + (f" ({size_text(f['size'])})" if f["size"] else "")
                             + ("" if f["state"] == "found" else f" \u2014 {tip}")).classes("text-xs")
            for v in e.get("versions") or []:
                ui.label(f"Earlier version, sent {v['sent'][:16].replace('T', ' ')} UT ({v.get('software', '')})").classes(
                    "text-xs text-slate-500")
            for h in e.get("hub") or []:
                ui.label(f"IOTA Hub: {h['status']} {h['observation_id']}, uploaded {h['created'][:16].replace('T', ' ')} "
                         f"UT ({len(h.get('files') or [])} files)").classes("text-xs text-slate-500")

    def take_over(event_path):
        """A recording's analysis in its movie folder into the entry and the form (Find, or made again)."""
        try:
            e = recordings.add(event_path, obsreport.DIR, recording_roots())
        except (recordings.RefError, OSError) as ex:
            ui.notify(str(ex), type="warning", multi_line=True)
            return
        use_received(e["path"])
        S["source"] = dict(S.get("source") or {}, kind="recording", file=os.path.basename(e["path"]))
        apply_import(*obsreport.from_received(e["path"]), kind="pystarlight", software=e["software"])
        show_files()
        auto_check()

    def locate_dialog(e):
        with ui.dialog() as dlg, ui.card().classes("w-[680px] max-w-full"):
            ui.label(f"Where is {e.get('movie') or e['stem']} now?").classes("font-semibold")
            ui.label("The movie's folder, inside one of your recording folders (System tab). It is checked by the files' "
                     "content; other recordings that moved with it are found too. If a whole archive moved, change its "
                     "path in the System tab instead.").classes("text-sm")
            p_in = ui.input("Folder").classes("w-full")

            async def go():
                from nicegui import run
                try:
                    n = await run.io_bound(recordings.locate, e, p_in.value, obsreport.DIR, recording_roots())
                except (recordings.RefError, OSError) as ex:
                    ui.notify(str(ex), type="warning", multi_line=True)
                    return
                dlg.close()
                ui.notify(f"{n} recording(s) found again", type="positive")
                show_files()
            with ui.row():
                ui.button("Use this folder", on_click=go).props("color=primary")
                ui.button("Cancel", on_click=dlg.close).props("flat")
        dlg.open()

    def fill_defaults():
        """Empty fields from the defaults (System tab), marked 'from your defaults'."""
        f, og = obsreport.apply_defaults(get_fields(), load_state().get("report_defaults") or {})
        if og:
            set_fields({k: f[k] for k in og}, only_known=True, origin=og)

    def apply_import(f, note, origin=None, kind="", software="", path=None):
        if path:
            S["psl_path"] = path
        set_fields(f, only_known=True, origin=origin)
        fill_defaults()
        S["imports"].append(dict(kind=kind, note=note, software=software))
        ui.notify(note, type="positive", multi_line=True)

    def find_psl():
        f = get_fields()
        roots = [r["path"] for r in recording_roots()]
        found = obsreport.find_pystarlight(roots, f.get("date") or None, f.get("asteroid_number") or None,
                                           f.get("asteroid_name") or None)
        if not found:
            ui.notify("No PyStarLight analysis of this date and asteroid in " + (", ".join(roots) or "no folder: name your recording folders in the System tab"),
                      type="warning")
            return
        with ui.dialog() as dlg, ui.card().classes("w-[760px] max-w-full"):
            ui.label("PyStarLight analyses found").classes("font-semibold")
            for p, obj, day in found:
                with ui.row().classes("w-full items-center no-wrap"):
                    ui.label(f"{day} · {obj}").classes("grow")
                    ui.label("/".join(recordings.to_ref(os.path.dirname(p), recording_roots()) or (p,))).classes(
                        "text-xs text-slate-500")
                    ui.button("Use", on_click=lambda p=p: (dlg.close(), take_over(p))).props("dense")
            ui.button("Close", on_click=dlg.close).props("flat")
        dlg.open()

    async def upload(e, kind):
        data = (await e.file.read()).decode("utf-8", errors="replace")
        name = getattr(e.file, "name", "the file")
        if kind == "psl":
            try:
                js = json.loads(data)
            except ValueError:
                js = None
            if isinstance(js, dict) and isinstance(js.get("reportData"), dict):      # its .report.json
                S["received"], S["received_dir"] = js, None
                apply_import(*obsreport.from_tangra(js), kind="tangra")
                return
            tmp = os.path.join(ROOT, obsreport.DIR, ".upload.event.json")
            os.makedirs(os.path.dirname(tmp), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(data)
            try:
                f, note, og = obsreport.from_pystarlight(tmp)
                soft = obsreport.software_of(tmp)
            except (ValueError, KeyError) as ex:
                ui.notify(f"{name}: not a PyStarLight analysis ({ex})", type="warning")
                return
            finally:
                os.remove(tmp)
            apply_import(f, note.replace(".upload.event.json", name), og, "pystarlight", soft)
        else:
            f = obsreport.from_iotaes(data)
            if not f:
                ui.notify(f"{name}: no report form fields found", type="warning")
                return
            apply_import(f, f"IOTA-ES report {name}: {len(f)} fields", None, "iotaes")

    def favorite_of_report():
        key = (S.get("source") or {}).get("key")
        return next((e for e in list_entries("favall") if e.get("key") == key), None) if key else None

    def tangra_now():
        """(the Tangra JSON report of the form, problems, file stem): from the fields (a report the measuring program
        sent beside its analysis wins where it has values), completed from the favorite and the defaults."""
        from pysyzygos import tangra_report as TR
        f = get_fields()
        received = S.get("received")
        if received:                                             # (another event's report loaded before: not used)
            m = TR.match_fields(received)
            if any(m[k] and str(f.get(k) or "").strip() and str(m[k]) != str(f[k]).strip()
                   and not str(S["origin"].get(k) or "").startswith("edited")          # (a correction by hand: the same)
                   for k in ("asteroid_number", "date")):
                received = None
        pp = S.get("psl_path")
        if pp and not received:
            rj = re.sub(r"\.event\.json$", ".report.json", pp)
            if rj != pp and os.path.isfile(rj):
                try:
                    with open(rj, encoding="utf-8") as fh:
                        received = json.load(fh)
                except (OSError, ValueError):
                    received = None
        defaults = load_state().get("report_defaults") or {}
        js = TR.from_fields(f, received=received,
                            edited=[k for k, o in S["origin"].items() if str(o).startswith("edited")])
        site = dict(aperture_cm=float(f["aperture_cm"])) if TR._num_or_none(f.get("aperture_cm")) else None
        fav = favorite_of_report()
        from pysyzygos import owc
        js, _ = TR.complete(js, fav, site, obsreport.tangra_settings(f, defaults),
                            owc_id=owc.cached_id((fav or {}).get("record"), ROOT))        # (known from an earlier look-up)
        res = {"POSITIVE": "POS", "NEGATIVE": "NEG"}.get(str(f.get("outcome") or "").upper(), "UNS")
        last = (str(f.get("observer1") or "").split() or ["Observer"])[-1]
        stem = "_".join(x for x in (str(f.get("date") or "").replace("-", ""), str(f.get("asteroid_number") or ""),
                                    str(f.get("asteroid_name") or "").replace(" ", "_"), last, res) if x)
        return js, TR.check(js), re.sub(r"[^A-Za-z0-9_+-]", "_", stem)

    def tangra_download():
        js, probs, stem = tangra_now()
        ui.download(json.dumps(js, indent=1, ensure_ascii=False).encode("utf-8"), stem + ".json")
        if probs:
            ui.notify("Downloaded; still missing for IOTA Hub: " + "; ".join(probs), type="warning", multi_line=True,
                      timeout=12000)

    def plain_files():
        """[(slot, path)] of the light curve and the log of a report that is no recording (an analysis found or uploaded,
        a report received before 1.10.6)."""
        if S.get("received_dir"):                                # a pushed report: the files sent with it
            try:
                fs = obsreport.load(os.path.join(S["received_dir"], "received.json")).get("files") or []
            except (OSError, ValueError):
                fs = []
            fs = [(x["part"], os.path.join(S["received_dir"], os.path.basename(x["name"]))) for x in fs
                  if x.get("part") in ("lightcurve", "log")]
            return [x for x in fs if os.path.isfile(x[1])]
        pp = S.get("psl_path")
        if not pp:
            return []
        stem = re.sub(r"\.event\.json$", "", os.path.basename(pp))
        folder = os.path.dirname(pp)
        out = []
        csv = [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.startswith(stem) and n.lower().endswith(".csv")]
        log = [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.startswith(stem) and "log" in n.lower()
               and n.lower().endswith(".txt")]
        if csv:
            out.append(("lightcurve", csv[0]))
        if log:
            out.append(("log", log[0]))
        return out

    def psl_files():
        """The files to upload with the report (recordings.hub_files); without a recording the light curve and the log
        beside the PyStarLight analysis (same movie name). Returns (files list of dict, left_out list of str)."""
        if S.get("rec"):
            return recordings.hub_files(recordings.load(S["rec"]), recording_roots())
        return [dict(slot=s, path=p, size=os.path.getsize(p), text=recordings.file_text(s, p), tick=True, other=False)
                for s, p in plain_files()], []

    def show_hub(obs, note=""):
        hub_box.set_visibility(True)
        hub_box.clear()
        ck = obs.get("checks") or {}
        rd_ = obs.get("readiness") or {}
        with hub_box:
            ui.label(f"IOTA Hub: observation {obs.get('observation_id', '?')} \u2014 {obs.get('submission_status', '?')}"
                     f" ({obs.get('status', '?')})").classes("font-semibold")
            if note:
                ui.label(note).classes("text-sm")
            if rd_.get("missing_required"):
                ui.label("Missing files: " + ", ".join(map(str, rd_["missing_required"]))).classes("text-sm text-amber-700")
            fnd = ck.get("findings") or []
            ui.label(f"Checks: {ck.get('status', '?')}" + (f", {len(fnd)} finding(s)" if fnd else "")).classes("text-sm")
            for x in fnd[:12]:
                ui.label("\u2022 " + str(x.get("title") or x.get("message") or x.get("code") or x)).classes("text-xs")
            with ui.row().classes("items-center gap-2"):
                if obs.get("web_url"):
                    ui.link("Open on iota-hub.com", obs["web_url"], new_tab=True).classes("text-sm")
                ui.button("Refresh", on_click=lambda: hub_refresh(obs["observation_id"])).props("flat dense")
                if obs.get("submission_status") == "draft":
                    ui.button("Submit to IOTA Hub", on_click=lambda: hub_submit(obs["observation_id"])).props(
                        "dense color=primary")
                    ui.button("Delete draft", on_click=lambda: hub_delete(obs["observation_id"])).props(
                        "flat dense color=negative")

    async def hub_refresh(oid):
        from nicegui import run
        from pysyzygos import iotahub as H
        try:
            show_hub(await run.io_bound(lambda: H.Hub().observation(oid)))
        except Exception as ex:
            ui.notify(f"IOTA Hub: {ex}", type="warning")

    async def hub_draft():
        import tempfile
        from nicegui import run
        from pysyzygos import iotahub as H
        if not H.load_config().get("api_key"):
            ui.notify("No IOTA Hub key: System tab, IOTA Hub", type="warning")
            return
        js, probs, stem = tangra_now()
        if probs:
            ui.notify("Not complete for IOTA Hub: " + "; ".join(probs), type="warning", multi_line=True, timeout=15000)
            return
        if S.get("rec"):                                         # the .lc, the movie copy: written after it was sent
            await run.io_bound(recordings.rescan, recordings.load(S["rec"]), obsreport.DIR, recording_roots())
        files, left = await run.io_bound(psl_files)
        ticks, limit = [], recordings.HUB_ATTACHMENTS

        def chosen():
            return [(x["slot"], x["path"]) for x, c in zip(files, ticks) if c.value]

        def recount():
            n = sum(s == "attachment" for s, _ in chosen())
            size = sum(os.path.getsize(p) for _, p in chosen())
            count.text = (f"{len(chosen())} file(s), {size_text(size)}; {n} of at most {limit} attachments"
                          + (f": untick {n - limit}" if n > limit else ""))
            count.classes(replace="text-xs " + ("text-red-700 font-semibold" if n > limit else "text-slate-500"))
            go.set_enabled(n <= limit)

        def set_all(v):
            for x, c in zip(files, ticks):
                c.value = v and not x["other"]

        def row(x):
            ticks.append(ui.checkbox(f"{x['text']}: {os.path.basename(x['path'])} ({size_text(x['size'])})", value=x["tick"],
                                     on_change=lambda: recount()).props("dense").classes("text-sm"))
        with ui.dialog() as dlg, ui.card().classes("w-[760px] max-w-full"):
            ui.label("Upload to IOTA Hub as a draft?").classes("font-semibold")
            ui.label(f"report: {stem}.json (Tangra JSON), with the files ticked:").classes("text-sm")
            with ui.column().classes("w-full gap-1 max-h-[50vh] overflow-auto flex-nowrap"):
                for x in [x for x in files if not x["other"]]:
                    row(x)
                if any(x["other"] for x in files):
                    ui.label("Other files in the movie folder, e.g. plots you saved yourself: tick to add").classes(
                        "text-sm font-semibold mt-2")
                for x in [x for x in files if x["other"]]:
                    row(x)
                for x in left:
                    ui.label("not uploaded: " + x).classes("text-xs text-amber-700")
            if (S.get("check") or {}).get("level") in ("check", "off"):
                ui.label("Prediction check: " + S["check"]["verdict"]).classes("text-sm font-semibold text-amber-700")
            with ui.row().classes("items-center gap-2"):
                count = ui.label()
                if files:
                    ui.button("All outputs", on_click=lambda: set_all(True)).props("flat dense")
                    ui.button("None", on_click=lambda: set_all(False)).props("flat dense")
            if not files and str(get_fields().get("outcome") or "").upper() == "POSITIVE":
                ui.label("No light curve or log found beside the PyStarLight analysis: the Hub keeps the draft until "
                         "they are added (on its page).").classes("text-sm text-amber-700")
            ui.label("A draft is private and can be deleted; nothing is submitted. After a submission IOTA may share the "
                     "files (not the report's private site data) on result pages and in archives: the light curve (.csv), "
                     "the analysis (.event.json) and PyStarLight's form (.report.txt) hold your exact position, the map shows it.").classes(
                "text-xs text-slate-500")
            with ui.row():
                go = ui.button("Upload draft", on_click=lambda: dlg.submit(True)).props("color=primary")
                ui.button("Cancel", on_click=lambda: dlg.submit(False)).props("flat")
        recount()
        if not await dlg:
            return
        if S.get("rec"):                                         # the choice is kept for this recording
            recordings.set_hub_choice(S["rec"], {os.path.basename(x["path"]): c.value for x, c in zip(files, ticks)})
        files = chosen()
        tmp = tempfile.mkdtemp(prefix="pysyzygos-hub-")
        rp = os.path.join(tmp, stem + ".json")
        with open(rp, "w", encoding="utf-8") as fh:
            json.dump(js, fh, indent=1, ensure_ascii=False)
        ui.notify("Uploading to IOTA Hub ...")
        try:
            obs = await run.io_bound(lambda: H.Hub().create_draft([("report", rp)] + files))
            sent = obs.pop("_uploaded")
            refused = [os.path.basename(p) for s, p in files if (s, p) not in sent]
            if refused:
                ui.notify("IOTA Hub does not take this kind of file, left out: " + ", ".join(refused), type="warning",
                          multi_line=True, timeout=15000)
            if S.get("rec") and obs.get("observation_id"):
                recordings.note_hub(S["rec"], obs["observation_id"], "draft", sent)
        except Exception as ex:
            ui.notify(f"IOTA Hub: {ex}", type="negative", multi_line=True, timeout=15000)
            return
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
        save_state(**{"hub_last": dict(observation_id=obs.get("observation_id"), report=stem)})
        show_files()
        show_hub(obs, "Draft created. The Hub runs its checks now: Refresh in a minute.")

    async def hub_submit(oid):
        from nicegui import run
        from pysyzygos import iotahub as H
        with ui.dialog() as dlg, ui.card():
            ui.label("Submit this observation to IOTA Hub? It then goes to the reviewers.").classes("font-semibold")
            with ui.row():
                ui.button("Submit", on_click=lambda: dlg.submit(True)).props("color=primary")
                ui.button("Cancel", on_click=lambda: dlg.submit(False)).props("flat")
        if not await dlg:
            return
        try:
            await run.io_bound(lambda: H.Hub().submit(oid))
            if S.get("rec"):
                recordings.note_hub(S["rec"], oid, "submitted")
                show_files()
            show_hub(await run.io_bound(lambda: H.Hub().observation(oid)), "Submitted.")
        except Exception as ex:
            ui.notify(f"IOTA Hub: {ex}", type="negative", multi_line=True, timeout=15000)

    async def hub_delete(oid):
        from nicegui import run
        from pysyzygos import iotahub as H
        try:
            await run.io_bound(lambda: H.Hub().delete_draft(oid))
            if S.get("rec"):
                recordings.note_hub(S["rec"], oid, "deleted")
                show_files()
            ui.notify("Draft deleted")                         # before the box with the clicked button is cleared
            hub_box.clear()
            hub_box.set_visibility(False)
        except Exception as ex:
            ui.notify(f"IOTA Hub: {ex}", type="negative", multi_line=True)

    check_lock = asyncio.Lock()                                  # one search at a time
    LEVELS = dict(ok=("check_circle", "text-green-700", "bg-green-50 border-green-300"),
                  check=("warning", "text-amber-700", "bg-amber-50 border-amber-400"),
                  off=("error", "text-red-700", "bg-red-50 border-red-400"))

    def auto_check():
        """The check of a report just opened or imported, when there is something to compare (D and R, or a miss)."""
        S["check"], S["check_no"] = None, S.get("check_no", 0) + 1         # a running check is another report's now
        check_box.set_visibility(False)
        f = get_fields()
        times = f.get("d_time") and f.get("r_time") or str(f.get("outcome") or "").upper().startswith("NEG")
        if (auto_chk.value and times and f.get("date") and f.get("lat") and f.get("lon")
                and (f.get("asteroid_number") or f.get("asteroid_name"))
                and (S.get("source") or {}).get("kind") != "occult archive"):
            ui.timer(0.1, lambda: check_prediction(auto=True), once=True)

    async def check_prediction(auto=False):
        from nicegui import run
        from pysyzygos import obscheck
        S["check_no"] = no = S.get("check_no", 0) + 1
        f = get_fields()
        old = None
        key = (S.get("source") or {}).get("key")
        if key:
            old = next((e.get("record") for e in list_entries("favall") if e.get("key") == key), None)
        slug = obsreport._slug(f"{f.get('asteroid_number') or f.get('asteroid_name')}_{f.get('date')}_"
                               f"{f.get('station') or f.get('observer1') or 'station'}")
        keep = os.path.join(ROOT, obsreport.DIR, "checks", slug)
        check_box.set_visibility(True)
        check_box.clear()
        with check_box:
            ui.label("Checking the prediction: a search at the station with today's orbit (~1 min) ...").classes(
                "text-sm")
        check_box.classes(replace=CHECK_CSS + " bg-slate-50")
        try:
            async with check_lock:
                if no != S["check_no"]:                          # another report was opened meanwhile
                    return
                from pysyzygos import checkfiles                  # the movie's folder: its field, and the pictures
                e = recordings.load(S["rec"]) if S.get("rec") else None
                folder = recordings.folder_of(e, recording_roots()) if e else None
                field = checkfiles.camera_field(folder, e["stem"]) if folder else None
                res = await run.io_bound(obscheck.check_report, f, old, lambda *a: None, keep, auto, field)
                pics = ([], [])
                if folder and (res["fresh"] or not checkfiles.there(folder, e["stem"])):
                    h = res["hit"]
                    name = " ".join(str(x) for x in (f"({f.get('asteroid_number')})" if f.get("asteroid_number") else "",
                                                     f.get("asteroid_name") or "") if x)
                    pics = await run.io_bound(checkfiles.make, keep, h, res["label"],
                                              f"{name} \u00b7 {str(h['best_utc'])[:19].replace('T', ' ')} UT \u00b7 "
                                              f"{res['label']}", folder, e["stem"], lambda *a: None)
                    await run.io_bound(recordings.rescan, recordings.load(e["path"]), obsreport.DIR, recording_roots())
        except Exception as ex:
            if no != S["check_no"]:
                return
            check_box.clear()
            with check_box:
                ui.label(f"Check failed: {ex}").classes("text-sm text-red-700")
            return
        if no != S["check_no"]:
            return
        S["check"] = res
        check_box.clear()
        cols = [dict(name="what", label="", field="what", align="left"),
                dict(name="pred", label="Predicted (today's orbit)", field="pred", align="left"),
                dict(name="obs", label="Observed (this report)", field="obs", align="left"),
                dict(name="diff", label="Observed \u2212 predicted", field="diff", align="left")]
        if res.get("has_old"):
            cols.append(dict(name="old", label="Favorite's prediction", field="old", align="left"))
        with check_box:
            if res.get("level") in LEVELS:
                icon, css, box = LEVELS[res["level"]]
                check_box.classes(replace=CHECK_CSS + " " + box)
                with ui.row().classes("items-center gap-2 no-wrap"):
                    ui.icon(icon).classes(css + " text-xl")
                    ui.label(res["verdict"]).classes(css + " font-semibold")
            ui.label(f"Prediction check ({res['checked'][:16]} UTC, PySyzygos {res['version']})").classes(
                "font-semibold")
            ui.table(columns=cols, rows=[dict(r, n=i) for i, r in enumerate(res["rows"])], row_key="n").props(
                "dense flat bordered").classes("w-full")
            for n in res.get("notes") or []:
                ui.label(n).classes("text-sm")
            ui.label(f"Map, preview and globe of this prediction: {keep}").classes("text-xs text-slate-500")
            if pics[0]:
                ui.label("Written beside the movie: " + ", ".join(pics[0])).classes("text-xs text-slate-500")
            for x in pics[1]:
                ui.label(x).classes("text-xs text-amber-700")
        if pics[0]:
            show_files()
        # the form's empty prediction fields from this prediction (marked: from the prediction)
        cur = get_fields()
        fill = {k: v for k, v in (res.get("fill") or {}).items()
                if k in W and str(cur.get(k) if cur.get(k) is not None else "").strip() == ""}
        if fill:
            set_fields(fill, only_known=True, origin={k: "prediction" for k in fill})
            None if auto else ui.notify(f"{len(fill)} empty prediction field(s) filled from this prediction", type="positive")
        # those filled from an older prediction (the favorite's; of a binary the system's): replaced on request only
        new = {k: v for k, v in (res.get("fill") or {}).items() if k in W and k not in fill
               and S["origin"].get(k) == "prediction" and str(cur.get(k)) != str(v)}
        if new:
            def use_new():
                set_fields(new, only_known=True, origin={k: "prediction" for k in new})
                use_btn.set_visibility(False)
                ui.notify(f"{len(new)} prediction field(s) updated", type="positive")
            with check_box:
                use_btn = ui.button(f"Use this prediction in the report ({len(new)} fields)", on_click=use_new).props(
                    "outline dense").tooltip("The report's prediction fields are from an earlier prediction, e.g. your "
                                             "favorite's: replace them (fields you edited stay)")

    def do_save():
        f = get_fields()
        if not (f.get("date") and (f.get("asteroid_number") or f.get("asteroid_name"))):
            ui.notify("Date and asteroid are needed to save", type="warning")
            return None
        p = obsreport.save(f, os.path.join(ROOT, obsreport.DIR), S.get("source"), S["imports"], S["origin"])
        S["imports"], S["report_path"] = [], p
        ui.notify(f"Saved: {os.path.relpath(p, ROOT)}", type="positive")
        return p

    def do_export():
        p = do_save()
        if not p:
            return
        txt = p[:-5] + "_IOTA-ES.txt"
        r = obsreport.load(p)
        soft = [i.get("software") for i in r.get("imports", []) if i.get("software")]
        with open(txt, "w", encoding="utf-8") as fh:
            fh.write(obsreport.to_iotaes(r["fields"], extras=bool(extras_chk.value), origin=r.get("origin"),
                                         sources=soft))
        ui.download(txt, os.path.basename(txt))

    src_sel.on_value_change(lambda *_: fill_table())
    ui.timer(0.1, fill_table, once=True)
    show_missing()


def quit_app():
    """End this app (the power button's 'Quit')."""
    import asyncio
    from nicegui import app, ui
    ui.notify("The observation GUI is quitting: you can close this tab", type="warning", timeout=4000)
    asyncio.get_event_loop().call_later(1.0, app.shutdown)


def restart_app():
    """Start this app again in its process (exec, the same port, host and mode; the page reconnects by itself)."""
    import asyncio, sys
    from nicegui import ui
    ui.notify("The observation GUI restarts: this page reconnects in a few seconds", type="info", timeout=6000)

    def again():
        os.environ["PYSYZYGOS_HOME"] = ROOT
        os.execv(sys.executable, [sys.executable, "-m", "pysyzygos", "gui-observation", "--no-browser",
                                  "--port", str(RUN["port"]), "--host", RUN["host"]]
                 + ["--server"] * bool(RUN.get("server_flag")) + ["--no-auth"] * bool(RUN.get("no_auth")))
    asyncio.get_event_loop().call_later(1.0, again)


def port_free(host, port):
    """True if a server could listen on host:port now (0.0.0.0 also needs the port free on 127.0.0.1)."""
    import socket
    fam = socket.AF_INET6 if ":" in str(host) else socket.AF_INET
    with socket.socket(fam, socket.SOCK_STREAM) as s:
        if os.name != "nt":                   # as the web server: closed connections (TIME_WAIT) do not block,
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)    # a listening program does
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def free_port(host="127.0.0.1"):
    """The first free port from PORT on (PORTS of them), or None."""
    return next((p for p in range(PORT, PORT + PORTS) if port_free(host, p)), None)


def add_api(app, local=True):
    """GET /api/obs/v1/ (status) and POST /api/obs/v1/analysis (a PyStarLight event.json) for PyStarLight. local:
    sending needs the connection file's key (in server mode the guard checks the program tokens instead)."""
    from fastapi import Request
    from fastapi.responses import JSONResponse

    @app.get("/fav/{path:path}")
    def fav_files(path: str):
        """The events pages (PAGES) and, read only, the favorites' files they link (map, preview, globe copies)."""
        from fastapi.responses import FileResponse, HTMLResponse, Response
        if path in PAGES:
            return HTMLResponse(PAGES[path], headers={"Cache-Control": "no-store"})
        base = os.path.realpath(os.path.join(ROOT, favorites.DIR))
        p = os.path.realpath(os.path.join(base, path))
        if not p.startswith(base + os.sep) or not os.path.isfile(p):
            return Response(status_code=404)
        return FileResponse(p)

    MOON_LIVE = {}                                          # moon places computed at a click

    @app.get("/api/moonview.svg")
    def moonview_svg(tid: str, utc: str = "", site: str = "", key: str = "", view: str = ""):
        """The moon picture behind a '+moon' bubble on the events pages (moonview.event_svg, as the search GUI)."""
        from fastapi.responses import Response
        from pysyzygos import moonview, planeview
        v = view if view in planeview.VIEWS else planeview.current(ROOT)
        out = moonview.event_svg(tid, utc, site, key, ROOT, MOON_LIVE, view=v)
        if out is None:
            return Response(status_code=404)
        return Response(content=out, media_type="image/svg+xml", headers={"Cache-Control": "no-store",
                                                                          "X-Plane-View": v})

    @app.get(API)
    def api_status():
        return dict(ok=True, app="PySyzygos observation GUI", version=__version__,
                    inbox=len(obsreport.inbox(obsreport.DIR)), send=API + "analysis", report=API + "report",
                    reference=API + "reference")

    def answer(path):
        """What the sender is told: the entry, its matching favorites, what a report of it still lacks."""
        from pysyzygos import tangra_report as TR
        f, note, _ = obsreport.from_received(path)
        entries = list_entries("favall") + [e for v, _ in sources() if v.startswith("list:") for e in list_entries(v)]
        fav = obsreport.matching(f, entries)
        e = recordings.load(path) if recordings.is_entry(path) else None
        out = dict(ok=True, file=os.path.basename(path), asteroid=" ".join(
            str(x) for x in (f.get("asteroid_number"), f.get("asteroid_name")) if x), date=f.get("date", ""),
                   favorites=[x["key"] for x in fav])
        if e:
            out["msg"] = (f"received; its files stay in {e['root']}/{e['folder']}" if e.get("root") is not None else
                          "received; its files are kept as copies (not in a recording folder of this computer)")
        else:
            out["msg"] = note
        rep = recordings.part_path(e, "report") if e else None
        if rep:
            ff, _ = obsreport.apply_defaults(obsreport.from_favorite(fav[0], sites_dict()) if fav else
                                             obsreport.blank(), load_state().get("report_defaults") or {})
            done, _ = TR.complete(obsreport.load(rep), fav[0] if fav else None,
                                  dict(aperture_cm=float(ff["aperture_cm"])) if ff.get("aperture_cm") not in ("", None)
                                  else None, obsreport.tangra_settings(ff, load_state().get("report_defaults") or {}))
            out["missing"] = TR.check(done)
        return out

    @app.post(API + "reference")
    async def api_reference(request: Request):
        """A recording by reference (docs/observation_interface.md 3a): JSON {event: absolute path of the event.json,
        sha256: its hash}; only inside this computer's recording folders. ok false + code: send the files instead."""
        from starlette.concurrency import run_in_threadpool
        if local and not obsreport.api_key_ok(request.headers.get("authorization")):
            return JSONResponse(dict(ok=False, msg=f"key missing or wrong: see {obsreport.api_file()}"),
                                status_code=401)
        try:
            js = json.loads(await request.body())
            path, sha = str(js["event"]), str(js["sha256"])
        except (ValueError, KeyError, TypeError):
            return JSONResponse(dict(ok=False, code="bad_request", msg="expected JSON with event and sha256"),
                                status_code=400)
        try:
            e = await run_in_threadpool(recordings.add, path, obsreport.DIR, recording_roots(), sha)
        except recordings.RefError as ex:
            return JSONResponse(dict(ok=False, code=ex.code, msg=str(ex)), status_code=409)
        except OSError as ex:
            return JSONResponse(dict(ok=False, code="not_visible", msg=str(ex)), status_code=409)
        return answer(e["path"])

    @app.post(API + "analysis")
    async def api_analysis(request: Request):
        from starlette.concurrency import run_in_threadpool
        if local and not obsreport.api_key_ok(request.headers.get("authorization")):
            return JSONResponse(dict(ok=False, msg=f"key missing or wrong: see {obsreport.api_file()}"),
                                status_code=401)
        body = await request.body()
        if len(body) > obsreport.INBOX_MAX_BYTES:
            return JSONResponse(dict(ok=False, msg="too large"), status_code=413)
        try:
            js = json.loads(body)
            p = await run_in_threadpool(recordings.receive_analysis, js, obsreport.DIR, recording_roots())
        except ValueError as ex:
            return JSONResponse(dict(ok=False, msg=str(ex)), status_code=400)
        return answer(p)

    @app.post(API + "report")
    async def api_report(request: Request):
        """A Tangra JSON report (docs/observation_interface.md 2c) as multipart/form-data: part 'report' (the JSON),
        'lightcurve' (.csv), 'log' (.txt), 'aperture_record' (.lc, .pymovie), 'attachment' (any number). Entered as a
        recording (recordings.receive); the answer says which favorites it belongs to and which required members are
        still missing after completing it from the first."""
        from starlette.concurrency import run_in_threadpool
        if local and not obsreport.api_key_ok(request.headers.get("authorization")):
            return JSONResponse(dict(ok=False, msg=f"key missing or wrong: see {obsreport.api_file()}"),
                                status_code=401)
        size = int(request.headers.get("content-length") or 0)
        if size > obsreport.INBOX_MAX_BYTES * 10:
            return JSONResponse(dict(ok=False, msg="too large"), status_code=413)
        try:
            form = await request.form(max_files=40, max_fields=60)
        except Exception as ex:
            return JSONResponse(dict(ok=False, msg=f"not multipart/form-data ({ex})"), status_code=400)
        report, files = None, []
        for part, v in form.multi_items():
            data = await v.read() if hasattr(v, "read") else str(v).encode("utf-8")
            if part == "report":
                report = data
            else:
                files.append((part, getattr(v, "filename", None) or part, data))
        if report is None:
            return JSONResponse(dict(ok=False, msg="no 'report' part"), status_code=400)
        try:
            e = await run_in_threadpool(recordings.receive, report, files, obsreport.DIR, recording_roots())
        except ValueError as ex:
            return JSONResponse(dict(ok=False, msg=str(ex)), status_code=400)
        return answer(e["path"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("--port", type=int, default=None,
                    help=f"default: {PORT}, or the next free one up to {PORT + PORTS - 1} (the search GUI uses 8080)")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--host", default="127.0.0.1",
                    help="address to listen on; another than 127.0.0.1 (e.g. 0.0.0.0) is server mode with a login")
    ap.add_argument("--server", action="store_true", help="server mode (login) also on 127.0.0.1")
    ap.add_argument("--no-auth", action="store_true", help="server mode without the built-in login (behind a proxy)")
    a = ap.parse_args(argv)
    if a.port is None:
        a.port = free_port(a.host)
        if a.port is None:
            raise SystemExit(f"ports {PORT}-{PORT + PORTS - 1} are all taken on {a.host}: choose one with --port")
    elif not port_free(a.host, a.port):
        raise SystemExit(f"port {a.port} is taken on {a.host} (another program): choose another with --port")
    from nicegui import app, ui
    from pysyzygos import server_mode
    auth_path = os.path.join(ROOT, server_mode.AUTH_FILE)
    server = a.server or a.no_auth or not server_mode.is_loopback(a.host)
    RUN.update(port=a.port, host=a.host, server=server, server_flag=a.server, no_auth=a.no_auth)
    auth = None
    if server and not a.no_auth:
        auth = server_mode.load_auth(auth_path)
        if auth is None:
            raise SystemExit(f"server mode needs a login: pysyzygos gui --set-password (writes {auth_path}); a program "
                             f"such as PyStarLight then gets a token: pysyzygos gui --new-token PyStarLight")
    # the connection file's key (PyStarLight on this computer): checked by the API in local mode, and in server mode
    # by the guard for requests from this computer (127.0.0.1 is served too when listening on 0.0.0.0)
    key_ok = lambda t: obsreport.api_key_ok("Bearer " + str(t))
    app.add_middleware(server_mode.Guard, auth=auth, path=None if auth is None else auth_path, token_paths=(API,),
                       token_post=(API,), local_key=key_ok)
    add_api(app, local=not server)
    if server_mode.is_loopback(a.host) or a.host in ("0.0.0.0", "::", ""):
        obsreport.api_setup(f"http://127.0.0.1:{a.port}", obsreport.inbox_dir(os.path.join(ROOT, obsreport.DIR)), ROOT)
    print(f"PySyzygos {__version__} observation GUI on {a.host}:{a.port}, data folder: {ROOT}"
          + (f"; server mode, login {auth['user']}; tokens may use {API}" if auth else
             "; server mode WITHOUT login (--no-auth)" if server else "")
          + f"; connection for PyStarLight on this computer: {obsreport.api_file()}")
    app.add_static_file(local_file=os.path.join(PKG, "pysyzygos_logo.svg"), url_path="/pysyzygos_logo.svg")
    ui.page("/")(build_page)
    ui.add_head_html("<script>document.documentElement.lang = 'en';</script>", shared=True)
    ui.number.default_props("lang=en")
    ui.run(host=a.host, port=a.port, title="PySyzygos Observation Manager",
           favicon=os.path.join(PKG, "pysyzygos_logo.svg"), show=not (a.no_browser or server), reload=False,
           reconnect_timeout=300, language="en-US")       # a busy or swapped-out browser keeps its page (5 min)


if __name__ in {"__main__", "__mp_main__"}:
    main()
