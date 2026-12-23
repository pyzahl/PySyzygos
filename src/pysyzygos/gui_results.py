"""gui_results.py - Results tab: the report of the current results list, CSV download, OccultWatcher Cloud check.

Part of the GUI (gui.py builds the page): panel(pg) adds the tab's controls, handlers(pg) its functions, connect(pg)
wires them up; pg holds the page's elements and functions shared between the tabs. The SQL filter (a condition on the
results database's view hits, db.HITS) rebuilds the report with the matching events (report --where).
"""
import csv, json, os, re, time

from pysyzygos import db, exports, favorites
from pysyzygos.home import HOME as ROOT
from nicegui import run, ui
from pysyzygos import server_mode
from pysyzygos.gui_common import KSTARS_OPT, PYSYZYGOS, dist_args, load_ui_state, resizable_box, run_process, save_ui_state

# the SQL filter's help: columns of the view hits, the run's site, and the functions (db.HITS, db.FUNCTIONS)
SQL_NAMES = ([(n, "%" if k == "pct" else u, m) for n, _, k, u, m in db.HITS]
             + [("site", "", "the site the search was for (its name in sites.py)")] + list(db.FUNCTIONS))
# the tab's sources: label, results list, and where their files are (paths relative to the data folder)
SOURCES = {"site": "Search results (your sites)", "earth": "Search results: anywhere on Earth",
           "observed": "Observed events (Occult archive)"}


def source_files(pg, key):
    """dict(csv, db, lst, out, url) of a results source (SOURCES)."""
    from pysyzygos import observed
    res_db = os.path.join(ROOT, getattr(pg.config, "results_db", "pysyzygos.db"))
    if key == "observed":
        _, d, c = observed.paths()
        return dict(csv=c, db=d, lst=observed.LIST, out=os.path.join(ROOT, "observed_report.html"),
                    url="/out/observed_report.html")
    if key == "earth":
        return dict(csv=os.path.join(ROOT, "earth_log.csv"), db=res_db, lst="earth",
                    out=os.path.join(ROOT, "earth_report.html"), url="/out/earth_report.html")
    return dict(csv=os.path.join(ROOT, pg.config.hits_output_cvs_file), db=res_db, lst="main",
                out=os.path.join(ROOT, "hits_report.html"), url="/out/hits_report.html")


def where_key(src):
    return "sql_where" if src == "site" else f"sql_where_{src}"


SQL_EXAMPLES = ["mag < 11 AND chance > 30", "duration >= 1 AND sun_alt < -12", "ruwe < 1.4 AND star_flag = ''",
                "utc < '2026-11-15' AND star_alt > 20", "horizon = '' AND mag_drop > 0.5", "name LIKE '%Phaethon%'",
                "star_alt > horizon_alt(star_az) + 5", "cbet <> ''", "fit_quality >= 3 AND chords >= 5",
                "abs(dx_across) > 2 * radius", "frames_max >= 10 AND mag_drop > 0.5",
                "var_amp > 0.3 OR wds_sep < 2"]


def panel(pg):
    """The results tab's controls (inside its ui.tab_panel)."""
    with ui.tab_panel(pg.t_res):
        with ui.row().classes("items-center"):
            pg.res_src = ui.select(SOURCES, value=load_ui_state().get("results_source") or "site", label="Show",
                                   on_change=lambda e: pg.res_switch(e.value)).classes("w-72").props("dense").tooltip(
                "Your searches at your sites; searches anywhere on Earth (Search tab, 'Where'); or the observed "
                "occultations of the IOTA / Occult archive (System tab, Occult data: 'observations')")
            ui.button("Rebuild report", on_click=lambda: pg.build_report()).props("outline")
            if getattr(pg.config, "owc_feeds", True):                    # config owc_feeds (on by default)
                ui.button("Check OWC Feeds", on_click=lambda: pg.owc_check("results")).props("outline dense").tooltip(
                    "Match these events with the events you have announced a station for in OccultWatcher Cloud (My "
                    "Events, your API key in the System tab; one request, at most once an hour): the prediction feed "
                    "and all stations announced on the event, shown under the asteroid with a link to the OWC event "
                    "page. Events you have not announced: OWC does not share them")
            pg.res_link = ui.link("Open in a new tab", "/out/hits_report.html", new_tab=True)
            ui.button("CSV", on_click=lambda: pg.hits_csv()).props("outline dense").tooltip(
                "Download the events the table shows (its filter and sort order) as a CSV table."
                " Columns: csv_exports.py in the data folder (default: as the table shows them; any log column can be added)")
            ui.button("Copy targets", on_click=lambda: pg.res_targets(False)).props("outline dense").tooltip(
                "Copy the asteroid numbers of the events the table shows (its filter) to the clipboard, comma "
                "separated, each once")
            ui.button("Search these targets", on_click=lambda: pg.res_targets(True)).props("outline dense").tooltip(
                "Put the asteroid numbers of the events the table shows into the Search tab's target list (instead "
                "of the saved pick) and open it: e.g. to run the same events again with another star catalog "
                "(header: DR3 or DR4)")
            ui.checkbox("KStars/Stellarium: set its location to the event site", value=KSTARS_OPT["set_location"],
                        on_change=lambda e: KSTARS_OPT.update(set_location=bool(e.value))).tooltip(
                "The report's KStars buttons (Linux, KStars running) and Stellarium buttons (Remote Control "
                "plugin). Off: they keep their location (KStars tells you if that is far from the site)."
            ).set_visibility(not server_mode.MODE["server"])      # server mode: they would act on the server
        # SQL filter (advanced): a condition on the results database's view hits (db.HITS); the report is rebuilt
        # with only the matching events (report --where). The simple filter bar is in the report page itself.
        pg.sql_note = ui.label().classes("text-sm text-blue-800")
        with ui.expansion("SQL filter (advanced): a condition such as  mag < 11 AND chance > 30",
                          on_value_change=lambda e: pg.sql_from_bar(only_if_empty=True) if e.value else None
                          ).classes("w-full"):
            with ui.row().classes("w-full items-end gap-2 no-wrap"):
                pg.sql_in = ui.input("Condition", value=load_ui_state().get("sql_where") or "").classes("grow").props(
                    "dense clearable").tooltip("SQL condition on the columns listed below (AND, OR, NOT, <, <=, =, <>, "
                                               ">=, >, LIKE '%text%', IN (...), IS NULL); strings in single quotes")
                ui.button("From filter bar", on_click=lambda: pg.sql_from_bar()).props("dense flat no-caps").tooltip(
                    "Write the report's filter bar settings as an SQL condition, to edit (AND to OR, ...)")
                ui.button("Apply", on_click=lambda: pg.sql_apply()).props("dense color=primary")
                ui.button("Clear", on_click=lambda: pg.sql_clear()).props("dense outline")
            pg.sql_sugg = ui.row().classes("gap-1 min-h-[1.5rem]")       # field names matching the word being typed
            with ui.row().classes("items-center gap-1"):
                ui.label("Examples:").classes("text-xs text-slate-500")
                for x in SQL_EXAMPLES:
                    ui.button(x, on_click=lambda x=x: pg.sql_in.set_value(x)).props("dense flat no-caps size=sm")
            with ui.row().classes("items-end gap-2"):
                pg.sql_saved = ui.select({}, label="Saved conditions", on_change=lambda e: pg.sql_pick(e.value)).classes(
                    "w-64").props("dense")
                ui.button("Save as ...", on_click=lambda: pg.sql_save()).props("dense outline")
                ui.button("Delete", on_click=lambda: pg.sql_delete()).props("dense flat color=negative")
            with ui.expansion("Fields (click one to insert it)").classes("w-full"):
                pg.sql_fields = ui.table(
                    columns=[dict(name="name", label="Column", field="name", align="left"),
                             dict(name="unit", label="Unit", field="unit", align="left"),
                             dict(name="meaning", label="Meaning", field="meaning", align="left")],
                    rows=[dict(name=n, unit=u, meaning=m) for n, u, m in SQL_NAMES],
                    row_key="name").props("dense flat").classes("w-full text-xs")
        with resizable_box("results", 75):                            # drag the corner to resize (remembered)
            pg.frame = ui.element("iframe").style("width: 100%; height: 100%; border: 0; display: block")


def handlers(pg):
    """The results tab's functions and state, as attributes of pg."""
    async def owc_check(which):
        """Match the Results or Favorites events with your announced OccultWatcher events (owcmy.py: My Events with
        your own key, one request, at most once an hour), then show the tables again. OWC's per-asteroid lookup
        (owc.py) is not made: OWC answers it only with a login and allows the key for your own events only."""
        from pysyzygos import owc, owcmy
        if not owcmy.api_key():
            ui.notify("No OccultWatcher API key: enter yours in the System tab (OccultWatcher). OWC shares only the "
                      "events you have announced a station for", type="warning", multi_line=True, timeout=10000)
            return
        if which == "results":
            path = source_files(pg, pg.res_src.value)["csv"]
            with open(path, newline="") if os.path.isfile(path) else open(os.devnull) as f:
                recs = list(csv.DictReader(f))
        else:
            recs = [f["record"] for f in favorites.load()]
        uniq = {owc.key(r): r for r in recs if str(r.get("target_id", "")).strip().isdigit() and r.get("best_utc")}
        if not uniq:
            ui.notify("No events to check", type="warning")
            return
        try:
            res = await run.io_bound(owcmy.check, list(uniq.values()), ROOT)
        except Exception as ex:                                 # LoginNeeded (401), network
            pg.log.push(f"OWC My Events failed: {ex}")
            ui.notify(f"OccultWatcher: {ex}", type="warning", multi_line=True, timeout=10000)
            return
        if not res["requested"]:
            ui.notify(f"All {res['cached']} event(s) were looked up before: no request (System tab, OccultWatcher, "
                      f"'Clear OWC info' to look them up again)", type="info", multi_line=True, timeout=8000)
            return
        if not res["announced"]:
            ui.notify("You have no announced events in OccultWatcher: the key shows only events you have announced a "
                      "station for (OWC Cloud, the event page). Announce, then 'Clear OWC info' (System tab) and check "
                      "again", type="warning", multi_line=True, timeout=12000)
            return
        age = "fetched now" if res["fetched"] else f"the copy fetched {res['age_s'] / 60:.0f} min ago"
        ui.notify(f"OccultWatcher My Events ({res['announced']} announced, {age}): {res['missing']} new event(s) "
                  f"looked up, {res['found']} among them; {res['cached']} known from before. OWC shares only your "
                  f"announced events", type="positive" if res["found"] else "info", multi_line=True, timeout=8000)
        if which == "results":
            await pg.build_report()
        else:
            pg.load_favs(pg.fav_cur["key"])
    pg.owc_check = owc_check

    def cur():
        """The shown source's files (source_files)."""
        return source_files(pg, pg.res_src.value)
    pg.res_files = cur

    def cur_where():
        return (load_ui_state().get(where_key(pg.res_src.value)) or "").strip()

    def show_frame():
        f = cur()
        pg.res_link.props(f"href={f['url']}")
        if os.path.isfile(f["out"]):
            pg.frame.props(f"src={f['url']}?t={int(time.time())}")
        else:
            pg.frame.props("src=about:blank")

    async def build_report(rc=0):
        f, src, where = cur(), pg.res_src.value, cur_where()
        if not os.path.isfile(f["csv"]) and not os.path.isfile(os.path.splitext(f["csv"])[0] + ".runs.jsonl"):
            ui.notify({"observed": "The observed events are not there yet: System tab, Occult data, add "
                                   "'observations' (the archive is then built into a database)",
                       "earth": "No search anywhere on Earth yet: Search tab, Where: anywhere on Earth"}.get(
                          src, "No search results yet (run a search)"), type="warning", multi_line=True)
            show_frame()
            return
        if src in ("site", "earth") and os.path.isfile(f["db"]):    # the CSV fresh from the database (site_name, ...)
            def export(dbp=f["db"], csvp=f["csv"], lst=f["lst"]):
                con = db.connect(dbp)                               # in the worker thread (sqlite: one thread)
                try:
                    return db.export(con, csvp, None, lst)
                finally:
                    con.close()
            try:
                await run.io_bound(export)
            except Exception as ex:                                 # the report then reads the CSV as it is
                print(f"export before the report: {ex}")
        await run_process(PYSYZYGOS + ["report", f["csv"], "-o", f["out"], "--db", f["db"], "--list", f["lst"]]
                          + dist_args()
                          + (["--sort", "date"] if src == "observed" else []) + (["--where", where] if where else []),
                          pg.log)
        show_frame()
        sql_show()
    pg.build_report = build_report

    async def res_switch(src):
        save_ui_state(results_source=src)
        pg.sql_in.value = cur_where()
        sql_show()
        f = cur()
        if os.path.isfile(f["out"]):
            show_frame()
        else:
            await build_report()
    pg.res_switch = res_switch
    pg.res_show_frame = show_frame

    # ------------------------------------------------ SQL filter
    def sql_show():
        where = cur_where()
        pg.sql_note.text = f"SQL filter active: {where}   (Clear in 'SQL filter' to show all events)" if where else ""

    async def sql_apply():
        where = (pg.sql_in.value or "").strip()
        if not where:
            return await sql_clear()
        try:
            n = len(await run.io_bound(db.where_keys, cur()["db"], where, cur()["lst"]))
        except ValueError as ex:
            ui.notify(f"SQL filter not usable: {ex}", type="negative", multi_line=True)
            return
        save_ui_state(**{where_key(pg.res_src.value): where})
        ui.notify(f"SQL filter: {n} event(s) of the current results list match", type="positive" if n else "warning")
        await pg.build_report()
    pg.sql_apply = sql_apply

    async def sql_from_bar(only_if_empty=False):
        """Fill the condition with the filter bar's settings in the report frame (db.filter_to_sql): a start for a
        custom condition. only_if_empty: leave a condition already written alone."""
        if only_if_empty and (pg.sql_in.value or "").strip():
            return
        try:
            spec = await ui.run_javascript(
                f"const f=getHtmlElement({pg.frame.id});const d=f&&f.contentDocument;const b=d&&d.getElementById('fbar');"
                "if(!b)return null;const s={},h=[],o=[];"
                "b.querySelectorAll('input[data-t]').forEach(i=>{if(i.value)s[i.dataset.t]=i.value;});"
                "b.querySelectorAll('input[data-f]').forEach(i=>{if(i.value!==''&&!isNaN(parseFloat(i.value)))s[i.dataset.f]=parseFloat(i.value);});"
                "b.querySelectorAll('input[data-h]').forEach(i=>{if(i.checked)h.push(i.dataset.h);});"
                "b.querySelectorAll('input[data-o]').forEach(i=>{if(i.checked)o.push(i.dataset.o);});"
                "s.hide=h;s.only=o;return s;", timeout=5.0)
        except Exception:
            spec = None
        sql = db.filter_to_sql(spec) if spec else ""
        if sql:
            pg.sql_in.value = sql
        elif not only_if_empty:
            ui.notify("The filter bar above the report has no settings (or the report is not shown yet)",
                      type="warning")
    pg.sql_from_bar = sql_from_bar

    async def sql_clear():
        pg.sql_in.value = ""
        save_ui_state(**{where_key(pg.res_src.value): ""})
        await pg.build_report()
    pg.sql_clear = sql_clear

    def sql_suggest(*_):
        """Field names starting with the word being typed, as buttons that complete it."""
        m = re.search(r"([A-Za-z_]+)$", pg.sql_in.value or "")
        word = m.group(1).lower() if m else ""
        pg.sql_sugg.clear()
        hits = [h for h in SQL_NAMES if word and h[0].startswith(word) and h[0] != word][:10]
        with pg.sql_sugg:
            for name, unit, meaning in hits:
                ui.button(name, on_click=lambda n=name: sql_complete(n)).props("dense flat no-caps size=sm").tooltip(
                    meaning + (f" ({unit})" if unit else ""))

    def sql_complete(name):
        txt = pg.sql_in.value or ""
        m = re.search(r"[A-Za-z_]*$", txt)                      # the word being typed (may be empty)
        pg.sql_in.value = txt[:m.start()] + name + " "

    def sql_insert(name):
        txt = (pg.sql_in.value or "").rstrip()
        pg.sql_in.value = (txt + " " + name + " ").lstrip()

    def sql_saved_refresh(select=None):
        q = load_ui_state().get("sql_queries") or {}
        pg.sql_saved.options = {k: k for k in sorted(q)}
        pg.sql_saved.value = select if select in q else None
        pg.sql_saved.update()

    def sql_pick(name):
        q = load_ui_state().get("sql_queries") or {}
        if name in q:
            pg.sql_in.value = q[name]
    pg.sql_pick = sql_pick

    def sql_save():
        where = (pg.sql_in.value or "").strip()
        if not where:
            ui.notify("Write a condition first", type="warning")
            return
        with ui.dialog() as dlg, ui.card():
            name = ui.input("Name of this condition", value=pg.sql_saved.value or "").classes("w-80")
            with ui.row():
                def ok():
                    n = (name.value or "").strip()
                    if not n:
                        return
                    q = dict(load_ui_state().get("sql_queries") or {}, **{n: where})
                    save_ui_state(sql_queries=q)
                    sql_saved_refresh(n)
                    dlg.close()
                    ui.notify(f"Condition '{n}' saved", type="positive")
                ui.button("Save", on_click=ok).props("color=primary")
                ui.button("Cancel", on_click=dlg.close).props("flat")
        dlg.open()
    pg.sql_save = sql_save

    def sql_delete():
        n = pg.sql_saved.value
        if not n:
            ui.notify("Choose a saved condition first", type="warning")
            return
        q = dict(load_ui_state().get("sql_queries") or {})
        q.pop(n, None)
        save_ui_state(sql_queries=q)
        sql_saved_refresh()
        ui.notify(f"Condition '{n}' deleted")
    pg.sql_delete = sql_delete
    pg.sql_suggest, pg.sql_insert, pg.sql_saved_refresh, pg.sql_show = sql_suggest, sql_insert, sql_saved_refresh, sql_show


def show_observed(pg, key):
    """The whole record of an observed event (observed.details) in a dialog: sections, observers and our check;
    here with the button that checks the event at every observer's site (gui_observed.dialog)."""
    from pysyzygos import gui_observed

    def check_button(dlg, rec, obs):
        n_sites = sum(1 for o in obs if o.get("lat") is not None and o.get("result") in ("positive", "miss", "clouded"))

        async def check():
            dlg.close()
            ui.notify(f"Checking at {n_sites} observer site(s): one search each (see the log) ...")

            async def done(rc):
                pg.load_favs()
                ui.notify("Added to the favorites (one per observer site)" if rc == 0 else
                          "Check not completed: see the log", type="positive" if rc == 0 else "warning")
            await run_process(PYSYZYGOS + ["obs-check", "event", key], pg.log, on_done=done)
        ui.button(f"Check at the {n_sites} site(s) \u2192 favorites", on_click=check).props(
            "outline dense color=primary").tooltip(
            "A search at every observer's site (their coordinates and height; the event's star, +-1 h, no "
            "limits), each added to the favorites with map, preview and globe: site = the place and the "
            "observer, status 'observed', note = what they saw and what PySyzygos predicts there")
    gui_observed.dialog(key, buttons=check_button)


def connect(pg):
    """Wire the tab up and fill it (run after all tabs' handlers)."""
    ui.on("obs_select", lambda e: show_observed(pg, e.args if isinstance(e.args, str) else (e.args or [""])[0]))
    pg.sql_in.on_value_change(pg.sql_suggest)
    pg.sql_fields.on("rowClick", lambda e: pg.sql_insert(e.args[1]["name"]))
    pg.sql_saved_refresh()
    pg.sql_show()
    pg.sql_in.value = (load_ui_state().get(where_key(pg.res_src.value)) or "")
    pg.sql_show()
    pg.res_show_frame()                                                 # the last report, at once (Rebuild: a new one)

    async def res_targets(to_search):
        """The targets of the events the report shows (pg.shown_keys: its filter, table order), each once: to the
        clipboard, or into the Search tab's target list (saved-pick switch off) and that tab opened."""
        keys = await pg.shown_keys(pg.frame)
        if not keys:
            ui.notify("No events shown (or the report is not loaded yet)", type="warning")
            return
        targets = []
        for k in keys:
            t = str(k).split("|", 1)[0].strip()
            if re.fullmatch(r"\d+\+\w+", t):                    # a binary's body (617+P): the system's number
                t = t.split("+", 1)[0]
            if t and t not in targets:
                targets.append(t)
        text = ", ".join(targets)
        if to_search:
            pg.s_targets.value = text
            pg.s_use_file.value = False
            pg.tabs.value = pg.t_search
            ui.notify(f"{len(targets)} target(s) of {len(keys)} event(s) in the Search tab's list; choose the catalog "
                      f"in the header, then Run search", type="positive", multi_line=True)
            return
        await ui.run_javascript(                                   # navigator.clipboard needs https or localhost:
            "const t=" + json.dumps(text) + ";"                    # else the old textarea way (server mode, LAN)
            "if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t);}"
            "else{const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();"
            "document.execCommand('copy');a.remove();}", timeout=5.0)
        ui.notify(f"Copied {len(targets)} target(s) ({len(keys)} event(s)) to the clipboard", type="positive")
    pg.res_targets = res_targets

    async def hits_csv():
        f = pg.res_files()
        path = f["csv"]
        if not os.path.isfile(path):
            ui.notify("No events in this list yet", type="warning")
            return
        from pysyzygos import report
        run = report.read_last_run(path) or {}             # name it like the picks: site, window
        site, start = (run.get("site") or {}).get("name"), str(run.get("window_start") or "")[:10]
        name = (f"hits_{pg.picks._safe(site)}__{start}_{float(run['window_days']):g}d.csv"
                if site and start and run.get("window_days") else os.path.basename(path))
        rows, keys = await run.io_bound(exports.results_rows, f["db"], f["lst"]), await pg.shown_keys(pg.frame)
        shown = exports.only_shown(rows, keys)
        if keys is not None and not shown:
            ui.notify("No events shown (the filter hides them all): nothing to export", type="warning")
            return
        pg.download_csv("results", shown, name)
        ui.notify(f"CSV: {len(shown)} event(s)" + (" as shown (filter and sort order)" if keys is not None else
                                                   " (all: the report page could not be read)"))
    pg.hits_csv = hits_csv
