"""gui_favorites.py - Favorites tab: the starred events (favorites.py) with their detail panel, map, horizon view,
VizieR and OWC checks, and the path verification (pathcheck.py) with its own log.

Part of the GUI (gui.py builds the page): panel(pg) adds the tab's controls, handlers(pg) its functions, connect(pg)
wires them up; pg holds the page's elements and functions shared between the tabs.
"""
import json, math, os, time

from pysyzygos import exports, favorites, occultations
from pysyzygos.home import HOME as ROOT
from nicegui import run, ui
from pysyzygos.gui_common import (
    FastLog, PYSYZYGOS, load_ui_state, resizable_box, run_process, save_ui_state, stop_process, today_utc)


def panel(pg):
    """The favorites tab's controls (inside its ui.tab_panel)."""
    with ui.tab_panel(pg.t_fav):
        with ui.row().classes("w-full items-center gap-4"):
            pg.fav_info = ui.label().classes("text-sm text-slate-600")
            ui.button("Reload", on_click=lambda: pg.load_favs()).props("flat dense")
            ui.button("Lists", on_click=lambda: pg.fav_lists()).props("outline dense").tooltip(
                "Save the current favorites as a named list (default: the date of the last added one), or load a "
                "saved list again: replace the current favorites with it, or add its events to them. Each list keeps "
                "its own copies of maps and previews (favorites/lists/)")
            ui.button("Map of all", on_click=lambda: pg.fav_glance()).props("outline dense").tooltip(
                "All the favorites' paths (center line, shadow and 1-sigma limits) on one map in a new tab, each "
                "in its own color and labeled with target and date; the table's filter decides which")
            ui.link("Open in a new tab", "/fav/favorites.html", new_tab=True)
            ui.button("Observations", on_click=lambda: pg.open_observations()).props("outline dense").tooltip(
                "The observation GUI (a separate app on port 8081 of this computer): reports of your observed events, "
                "analyses from PyStarLight. Started in the background if it is not running yet, in the same mode as "
                "this GUI (in server mode with the same login)")
            pc_chk = ui.checkbox("Path verification", value=bool(load_ui_state().get("path_check", False))).tooltip(
                "Show the tools to compare a favorite's geodetic path with Occult's path listing (pathcheck.py; "
                "method: VERIFICATION.md section 3)")
            ui.button("CSV", on_click=lambda: pg.fav_csv()).props("outline dense").tooltip(
                "Download the favorites the table shows (its filter and sort order), named favorites_<today>.csv."
                " Columns: csv_exports.py in the data folder (default: as the table shows them; any log column can be added). "
                "The full table with all columns stays in favorites/favorites.csv")
            if getattr(pg.config, "owc_feeds", True):                    # config owc_feeds (on by default)
                ui.button("Check OWC Feeds", on_click=lambda: pg.owc_check("favorites")).props("outline dense").tooltip(
                    "Match the favorites with the events you have announced a station for in OccultWatcher Cloud (My "
                    "Events, your API key in the System tab; one request, at most once an hour): the prediction feed "
                    "and all stations on the event, under the asteroid")
            ui.button("Export .occelmnt", on_click=lambda: pg.fav_occelmnt()).props("outline dense").tooltip(
                "The ticked favorites (shown rows) as one Occult elements file (.occelmnt), e.g. for OccultWatcher "
                "Cloud's Upload Events page (by hand; 100 events a month; choose 'Use occultation prediction elements "
                "computed by OW Cloud' there). Each event's Besselian elements are computed anew from its record and "
                "the orbit the search used (a few seconds per event)")
            ui.button("Cloud forecast", on_click=lambda: pg.fav_weather()).props("outline dense").tooltip(
                "Fetch the cloud forecast (Open-Meteo, free, worldwide: the best weather model for each place) for "
                "every favorite in the next 16 days, one request per site. Shown under the event time (total "
                "cloud cover) and in the panel (the hours around the event, low/mid/high cloud). Clouds are hard to "
                "forecast: trust the last 1-3 days only")
        ui.label("Add events with the ☆ button in the Results report (opened from this GUI). Each favorite keeps "
                 "its own copy of map and preview, so later searches do not change it. Click a row for its preview, "
                 "map and note below; check rows for the actions above the table. Drag the table's bottom-right corner to make "
                 "it taller or shorter (remembered).").classes("text-xs text-slate-500")
        with resizable_box("favorites", 60):                          # drag the corner to resize (remembered)
            pg.f_frame = ui.element("iframe").style("width: 100%; height: 100%; border: 0; display: block")
        with ui.column().classes("w-full gap-3") as pg.f_detail:
            with ui.row().classes("w-full no-wrap gap-4 items-stretch"):
                pg.f_img = ui.element("img").style("width: 420px; max-width: 45vw; border: 1px solid #ddd")
                pg.f_map = ui.leaflet(center=(40.7, -74.0), zoom=9).classes("grow").style(   # as tall as the
                    "height: calc(min(420px, 45vw) * 634 / 560); border: 1px solid #ddd")    # preview (560x634)
                pg.f_nomap = ui.label("No map copied for this event.").classes("text-sm text-slate-500")
            with ui.row().classes("gap-3 items-center text-xs text-slate-600") as pg.f_legend:   # no ui.html:
                for sym, col, txt in (("━", "#15803d", "centre line"), ("━", "#dc2626", "shadow limits"),  # its
                                      ("┄", "#7c3aed", "1σ"), ("╌", "#d97706", "3σ")):         # signature differs
                    with ui.row().classes("gap-1 items-center"):                              # across versions
                        ui.label(sym).style(f"color: {col}; font-weight: 700")
                        ui.label(txt)
                ui.label("marker: site")
                pg.f_bin_legend = ui.row().classes("gap-3 items-center")       # a binary's bodies (on request)
            with ui.column().classes("w-full"):
                pg.f_title = ui.label().classes("text-lg font-semibold")
                pg.f_bar = ui.html("").tooltip(
                    "Across the path at your site: green the shadow, orange out to 1 sigma beyond its edges "
                    "(the path's uncertainty: orbit and star), black the 3-sigma limits; the blue mark is your "
                    "site, with its distance from the centre line and the chance that the shadow covers it")
                pg.f_wx = ui.html("").classes("w-full")                 # cloud forecast (weather.py)
                pg.f_pano = ui.html("").classes("w-full").tooltip(
                    "Your site's 360° photo (Site tab, Horizon): the star at the event time (red ring), the "
                    "horizon line (white) and the margin (dashed)")
                pg.f_info = ui.grid(columns=4).classes("w-full gap-x-6 gap-y-1")   # OWC-style event summary
                pg.f_moon = ui.element("img").style("width: 100%; max-width: 640px").tooltip(
                    "Gaia DR4's model of a possible satellite (astrometric wobble, not confirmed): left its orbit on "
                    "the fundamental plane as the shadows fall (bands: where the satellite's shadow can pass across the "
                    "track; red dashed: your site), right the system seen from above the orbit pole. The satellite's "
                    "place on its orbit is not known; the numbers mark the same places in both panels. Moons placed "
                    "at the event (Moons at the event, below) are filled disks in their source's color")
                with ui.column().classes("w-full gap-1 border rounded p-2") as pg.f_mpos_box:   # moonpos.py, on request
                    ui.label("Moons at the event").classes("font-semibold text-sm")
                    pg.f_mpos_src = ui.html("").classes("text-sm")
                    with ui.row().classes("items-center gap-2"):
                        pg.f_mpos_sel = ui.select({}, label="Source").classes("w-96").props("dense")
                        pg.f_mpos_btn = ui.button("Compute", on_click=lambda: pg.fav_moonpos()).props(
                            "outline dense color=cyan").tooltip(
                            "Where the moons are at this event, from the chosen source (asks the web for JPL and "
                            "Miriade, a few seconds): each moon's offset from the predicted body, the time its shadow "
                            "passes and whether it covers your site. Kept with the favorite; the picture above shows "
                            "them")
                        pg.f_mpos_clear = ui.button("Clear", on_click=lambda: pg.fav_moonpos_clear()).props(
                            "flat dense").tooltip("Forget the computed moon places of this favorite")
                    pg.f_mpos_out = ui.markdown("").classes("w-full text-sm")
                with ui.row().classes("w-full no-wrap gap-6 items-start"):
                    pg.f_err = ui.element("img").style("width: 300px; flex: none").tooltip(
                        "Uncertainty ellipses (sky plane, 1 sigma) at one scale: the target's (JPL Horizons), the star's "
                        "(Gaia DR3, carried to the event date; '!' = a typical star of that G when Gaia's errors "
                        "are not at hand) and the combined one, which moves the path. Only the part across the "
                        "target's motion (dashed) shifts the path on the ground")
                    with ui.column().classes("grow"):
                        pg.f_occ = ui.label().classes("text-sm text-slate-600").tooltip(
                            "Earlier occultations of this asteroid in NASA's archive of observed occultations (PDS "
                            "Small Bodies Node; Herald, Dunham et al.; doi:10.26033/ehqs-jp27). Reference only: the "
                            "prediction uses the size above. Event quality: astrometry only < limits on size < "
                            "reliable size < better than shape models. With the Occult data add-on (System tab): "
                            "IOTA's current archive instead")
                        pg.f_ocd = ui.label().classes("text-sm text-slate-600 whitespace-pre-line").tooltip(
                            "From the optional Occult data add-on (System tab; data by D. Herald, published by "
                            "IOTA): infrared diameters, H in g and r, known satellites, Gaia non-single-star "
                            "solutions at the star (within 3\"). Reference only: the prediction uses the size "
                            "above")
                        with ui.row().classes("items-center gap-2"):
                            ui.button("Double-star check (VizieR)", on_click=lambda: pg.fav_vizier()).props(
                                "outline dense").tooltip(
                                "Ask VizieR (needs the network, a few seconds) for known pairs at this star (the "
                                "Washington Double Star Catalog, WDS: discoverer, separation, position angle, "
                                "magnitudes, last observed; 'O' = orbit in ORB6) and Gaia DR3's signs of a "
                                "companion the local catalog does not keep (elongated image, position wobble, "
                                "colour-window excess). Kept with the favorite")
                        pg.f_viz = ui.label().classes("text-sm text-slate-700 whitespace-pre-line")
                        with ui.row().classes("items-center gap-2") as pg.f_bin_row:
                            pg.f_bin_btn = ui.button("Predict each body (binary)", on_click=lambda: pg.fav_binary()).props(
                                "outline dense color=orange").tooltip(
                                "This asteroid has a known satellite: JPL's orbit (and so this prediction and its map) "
                                "is the system's, a point between the bodies. Computes each body from JPL's own "
                                "ephemerides (Horizons, ~20 s): its offset, closest approach at this site, D and R when "
                                "inside, and its own path on the map. Kept with the favorite")
                        pg.f_bin = ui.markdown().classes("w-full text-sm")
                        pg.f_added = ui.label().classes("text-xs text-slate-500")
                        with ui.row().classes("items-end gap-4"):
                            pg.f_status = ui.select(list(favorites.STATUSES), label="Status").classes("w-40")
                            pg.f_kml = ui.link("KML (ground track)", "#")
                            pg.f_globe = ui.link("Globe (whole-Earth view)", "#", new_tab=True)
                        pg.f_note = ui.textarea("Memo").classes("w-full")
                        with ui.row():
                            ui.button("Save", on_click=lambda: pg.save_fav()).props("color=primary")
                            ui.button("Remove from favorites", on_click=lambda: pg.remove_fav()).props(
                                "outline color=negative")
            with ui.column().classes("w-full gap-2 border-t pt-2") as f_pc:
                ui.label("Path verification: our geodetic path against Occult's listing").classes("font-semibold")
                pg.f_pc_info = ui.label().classes("text-sm text-slate-600")
                with ui.row().classes("gap-2 items-center"):
                    ui.button("Compute our path (fresh)", on_click=lambda: pg.pc_run()).props("outline dense").tooltip(
                        "Runs the search for this event only, with today's orbit from JPL and this version of "
                        "PySyzygos (relaxed limits; about 10-30 s), and keeps its path and orbit files with the "
                        "favorite. Compute it on the same day as the Occult listing: orbits change")
                    ui.button("Export our path (Occult layout)", on_click=lambda: pg.pc_export()).props(
                        "outline dense").tooltip("Our centre line, shadow and 1-sigma limits every 1.45 s as a text "
                                                 "table in Occult's layout, to send for a comparison the other way")
                    ui.button("Last report", on_click=lambda: pg.pc_show()).props("flat dense")
                    ui.button("Keep in owc_refs", on_click=lambda: pg.pc_keep()).props("flat dense").tooltip(
                        "Copy the last comparison (report, points, Occult's listing) to owc_refs/occult_paths/ "
                        "(private) and add a line to its index.md")
                pg.f_pc_list = ui.textarea("Occult's path listing: paste the text (or load the .txt below)").classes(
                    "w-full font-mono text-xs").props("rows=4")
                pg.f_pc_head = ui.textarea("Occult's plot header (optional: JPL#..., RA, Dec, Dia = ...)").classes(
                    "w-full font-mono text-xs").props("rows=2")
                with ui.row().classes("gap-2 items-center"):
                    ui.upload(label="Load listing .txt", auto_upload=True, on_upload=lambda e: pg.pc_upload(e)).props(
                        "accept=.txt dense flat").classes("w-64")
                    ui.button("Compare", on_click=lambda: pg.pc_compare()).props("color=primary")
                    ui.button("Step by step", on_click=lambda: pg.pc_steps()).props("outline").tooltip(
                        "The event step by step from our path: the star from the Gaia catalog through every "
                        "correction (with its amount), the asteroid, the resulting vectors and the Besselian "
                        "elements at the shadow's touch-down, centre and leaving, and the geodetic points then")
                with ui.expansion("Step-by-step data (catalog, corrections, vectors, Besselian elements)").classes(
                        "w-full") as pg.f_pc_steps:
                    pg.f_pc_steps_md = ui.markdown().classes("w-full text-sm")
            f_pc.set_visibility(bool(pc_chk.value))
            pc_chk.on_value_change(lambda e: (f_pc.set_visibility(bool(e.value)), save_ui_state(path_check=bool(e.value))))
        pg.f_detail.set_visibility(False)
        with ui.card().classes("w-full"):                         # this tab's own tasks (path verification) only
            with ui.row().classes("w-full items-center"):
                ui.label("Favorites log").classes("font-semibold").tooltip(
                    "The favorites' own tasks (path verification). They run independently of a search, pick or "
                    "pre-screen, whose output stays in the log of the other tabs")
                ui.button("Clear", on_click=lambda: pg.fav_log.clear()).props("flat dense")
                ui.button("Stop", on_click=lambda: stop_process(pg.fav_log, "fav")).props("flat dense color=negative").classes(
                    "pyo-stop-fav")
            pg.fav_log = FastLog(max_lines=2000).classes("w-full h-48 text-xs")


def handlers(pg):
    """The favorites tab's functions and state, as attributes of pg."""
    async def fav_csv():
        items = favorites.load(os.path.join(ROOT, favorites.DIR))
        if not items:
            ui.notify("No favorites yet", type="warning")
            return
        keys = await pg.shown_keys(pg.f_frame)
        shown = exports.only_shown(exports.favorite_rows(items), keys)
        if keys is not None and not shown:
            ui.notify("No favorites shown (the filter hides them all): nothing to export", type="warning")
            return
        pg.download_csv("favorites", shown, f"favorites_{today_utc()}.csv")
        ui.notify(f"CSV: {len(shown)} favorite(s)" + (" as shown (filter and sort order)" if keys is not None else
                                                      " (all: the page could not be read)"))
    pg.fav_csv = fav_csv

    pg.fav_cur = {"key": None}

    async def open_observations():
        """Open the observation GUI (gui_observation; its port is in the connection file: 8081 or the next free one),
        started in the background if it does not answer, in this GUI's mode (server mode: same host and login)."""
        import asyncio, subprocess, sys, time as _t
        from urllib.parse import urlparse
        from pysyzygos import gui_observation as GO, obsreport, server_mode
        from pysyzygos.gui import GUI_ARGS

        def conn():
            try:
                return obsreport.load(obsreport.api_file())
            except (OSError, ValueError):
                return {}

        def answer(c):
            """The app's name at the connection file's address, '' if something else answers, None if nothing."""
            import urllib.error, urllib.request
            port = urlparse(c.get("url") or "").port
            if not port:
                return None
            req = urllib.request.Request(f"http://127.0.0.1:{port}{GO.API}",
                                         headers={"Authorization": f"Bearer {c['token']}"} if c.get("token") else {})
            try:
                with urllib.request.urlopen(req, timeout=2) as r:          # loopback: no certificates involved
                    return json.load(r).get("app", "")
            except urllib.error.HTTPError as ex:                           # e.g. 401: a login asked for
                return "PySyzygos (login)" if "PySyzygos" in str(ex.headers.get("WWW-Authenticate", "")) else ""
            except Exception:
                return None
        ours = lambda name: bool(name) and ("observation" in name.lower() or name == "PySyzygos (login)")
        c = conn()
        name = await run.io_bound(answer, c) if c else None
        if not ours(name):
            t0 = _t.time()
            env = {k: v for k, v in os.environ.items() if not k.startswith("NICEGUI_")}   # not this GUI's settings
            env.update(PYSYZYGOS_HOME=ROOT, PYTHONUTF8="1")
            logdir = os.path.join(ROOT, "logs")
            os.makedirs(logdir, exist_ok=True)
            log = open(os.path.join(logdir, "observation_gui.log"), "a")
            mode = (["--host", GUI_ARGS.get("host", "127.0.0.1")] + ["--server"] * bool(GUI_ARGS.get("server"))
                    + ["--no-auth"] * bool(GUI_ARGS.get("no_auth"))) if server_mode.MODE["server"] else []
            proc = subprocess.Popen([sys.executable, "-u", "-m", "pysyzygos", "gui-observation", "--no-browser"] + mode,
                                    env=env, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            ui.notify("Starting the observation GUI ...")
            for _ in range(60):
                await asyncio.sleep(0.5)
                if proc.poll() is not None:
                    break                                                  # it stopped: see its log
                c = conn()
                if str(c.get("written", "")) < _t.strftime("%Y-%m-%dT%H:%M:%S", _t.gmtime(t0 - 2)):
                    continue                                               # the file of an earlier start
                name = await run.io_bound(answer, c)
                if ours(name):
                    break
        if not ours(name):
            ui.notify("The observation GUI did not start: see logs/observation_gui.log in the data folder, or start "
                      "it by hand: pysyzygos gui-observation", type="warning", multi_line=True)
            return
        port = urlparse(c.get("url") or "").port or GO.PORT
        # the address the browser uses for this GUI, with the observation GUI's port (this computer or the LAN)
        ui.run_javascript(f"window.open(location.protocol + '//' + location.hostname + ':{port}/', '_blank')")
    pg.open_observations = open_observations

    async def fav_glance():
        """All favorites' paths on one map (favorites.write_glance), those the table shows, in a new tab."""
        keys = await pg.shown_keys(pg.f_frame)
        try:
            _, n = await run.io_bound(favorites.write_glance, favorites.DIR, keys)
        except favorites.MixedBodies as ex:                      # the Earth's and Mars' events: no common map
            ui.notify(str(ex), type="warning", multi_line=True, timeout=15000)
            return
        if not n:
            ui.notify("No favorite with a map (KML) to show" + (" among those shown" if keys is not None else ""),
                      type="warning")
            return
        ui.navigate.to(f"/fav/glance.html?t={time.time():.0f}", new_tab=True)
        ui.notify(f"Map of {n} favorite path{'s' if n != 1 else ''}" + (" (as the table shows them)" if keys is not None
                                                                       else ""))
    pg.fav_glance = fav_glance

    def fav_lists():
        """Dialog: save the favorites as a named list, load (replace / add) or delete saved lists."""
        def confirm(text, label, action):
            with ui.dialog() as c, ui.card():
                ui.label(text)
                with ui.row().classes("w-full justify-end"):
                    ui.button("Cancel", on_click=c.close).props("flat")
                    ui.button(label, on_click=lambda: (c.close(), action())).props("color=primary")
            c.open()

        def done(ok_msg, reload=False):
            ok, msg = ok_msg
            ui.notify(msg, type="positive" if ok else "warning")
            if reload:
                pg.load_favs()
            show.refresh()

        def save():
            name = (name_in.value or "").strip() or favorites.default_list_name(favorites.load())
            if any(m["slug"] == favorites.list_slug(name) for m in favorites.lists()):
                confirm(f"Replace the saved list \u201c{name}\u201d with the current favorites?", "Replace",
                        lambda: done(favorites.save_list(name, overwrite=True)))
            else:
                done(favorites.save_list(name))

        def load(m, mode):
            n = len(favorites.load())
            if mode == "add" or not n or favorites.saved_as():               # nothing unsaved is replaced
                done(favorites.load_list(m["slug"], mode=mode), reload=True)
            else:
                confirm(f"The current {n} favorites are not saved as a list (new or changed since). Replace them with "
                        f"\u201c{m['name']}\u201d ({m['n']})? They are kept as the list "
                        f"\u201c{favorites.PREVIOUS}\u201d until the next load.", "Replace",
                        lambda: done(favorites.load_list(m["slug"]), reload=True))

        with ui.dialog() as dlg, ui.card().classes("w-[720px] max-w-full"):
            ui.label("Favorites lists").classes("text-lg font-semibold")
            with ui.row().classes("w-full items-end gap-2"):
                name_in = ui.input("Save the current favorites as",
                                   value=favorites.default_list_name(favorites.load())).classes("grow")
                ui.button("Save", on_click=save).props("color=primary")
            with ui.row().classes("w-full items-end gap-2"):
                n_obs = len(favorites.past_observed())
                obs_in = ui.input("Observed events go to the list",
                                  value=load_ui_state().get("observed_list") or favorites.OBSERVED_LIST).classes(
                    "grow").tooltip("Name of the list that collects your observed events (created if missing; "
                                    "the name is remembered)")
                ui.button(f"Move past observed ({n_obs})", on_click=lambda: archive()).props("outline").tooltip(
                    "Put every past event marked 'observed' (any outcome) into that saved list (added to the "
                    "events it holds; a newer copy replaces an older one)")
                keep_chk = ui.checkbox("keep them in the favorites too", value=False).tooltip(
                    "Unticked: they are moved (removed from the current favorites)")

            def archive():
                name = (obs_in.value or "").strip() or favorites.OBSERVED_LIST
                if not favorites.past_observed():
                    ui.notify("No past events marked observed", type="warning")
                    return
                save_ui_state(observed_list=name)
                done(favorites.archive_observed(move=not keep_chk.value, name=name), reload=not keep_chk.value)

            @ui.refreshable
            def show():
                ls = favorites.lists()
                if not ls:
                    ui.label("No saved lists yet.").classes("text-sm text-slate-500")
                for m in ls:
                    with ui.row().classes("w-full items-center gap-2 border-t pt-1 no-wrap"):
                        with ui.column().classes("grow gap-0"):
                            ui.label(m["name"]).classes("font-medium")
                            ui.label(f"{m['n']} favorites \u00b7 events {m['span']} \u00b7 saved "
                                     f"{m['saved'][:16].replace('T', ' ')} UTC").classes("text-xs text-slate-500")
                        ui.button("Load", on_click=lambda m=m: load(m, "replace")).props("dense outline").tooltip(
                            "Replace the current favorites with this list")
                        ui.button("Add", on_click=lambda m=m: load(m, "add")).props("dense flat").tooltip(
                            "Add this list's events to the current favorites")
                        ui.button("Delete", on_click=lambda m=m: confirm(
                            f"Delete the saved list \u201c{m['name']}\u201d?", "Delete",
                            lambda: done(favorites.delete_list(m["slug"])))).props("dense flat color=negative")
            show()
            with ui.row().classes("w-full justify-end"):
                ui.button("Close", on_click=dlg.close).props("flat")
        dlg.open()
    pg.fav_lists = fav_lists

    async def fav_binary():
        """Each body of a binary asteroid from JPL's own ephemerides (components.py), on request."""
        key = pg.fav_cur["key"]
        if not key:
            ui.notify("Click a favorite first", type="warning")
            return

        async def done(rc):
            e = next((x for x in favorites.load() if x["key"] == key), None)
            if rc == 0 and e and e.get("binary"):
                from pysyzygos import components
                pg.f_bin.content = components.markdown(e["binary"])
                pg.draw_fav_map(e)
                ui.notify("Each body computed: table below, paths on the map", type="positive")
            else:
                ui.notify("Not computed: see the log (JPL may have no ephemerides of this asteroid's bodies)",
                          type="warning", multi_line=True)
        pg.f_bin.content = "*computing each body (JPL Horizons) ...*"
        await run_process(PYSYZYGOS + ["binary", key], pg.fav_log, on_done=done, slot="fav")
    pg.fav_binary = fav_binary

    async def checked_fav_keys():
        """The favorite keys of the ticked rows the page shows (top to bottom), [] when none, None if unreadable."""
        try:
            return await ui.run_javascript(
                f"const f=getHtmlElement({pg.f_frame.id});const d=f&&f.contentDocument;if(!d)return null;"
                "return [...d.querySelectorAll('tr.favrow')].filter(r=>r.style.display!=='none'&&"
                "r.querySelector('input.favsel')&&r.querySelector('input.favsel').checked).map(r=>r.dataset.key);",
                timeout=5.0)
        except Exception:
            return None
    pg.checked_fav_keys = checked_fav_keys

    async def fav_occelmnt():
        """Favorites tab: the ticked favorites as one .occelmnt file (pysyzygos occelmnt, a subprocess: SPICE), then
        the download."""
        from pysyzygos import occelmnt
        keys = await pg.checked_fav_keys()
        if keys is None:
            ui.notify("The favorites page could not be read: wait until it has loaded", type="warning")
            return
        if not keys:
            ui.notify("Tick the favorites to export first (the boxes at the left of the rows)", type="warning")
            return
        if len(keys) > occelmnt.MAX_EVENTS:
            ui.notify(f"{len(keys)} ticked: OccultWatcher takes {occelmnt.MAX_EVENTS} events a month; tick fewer",
                      type="warning")
            return
        folder = os.path.join(pg.config.cache_path, "pysyzygos_exports")
        os.makedirs(folder, exist_ok=True)
        name = f"favorites_{today_utc()}_{len(keys)}.occelmnt"
        out = os.path.join(folder, name)
        if os.path.exists(out):
            os.remove(out)

        async def done(rc):
            if os.path.isfile(out):
                ui.download(out, name)
                ui.notify(f"{name}: see the log for each event" + ("; some were left out" if rc else ""),
                          type="positive" if not rc else "warning", multi_line=True)
            else:
                ui.notify("No .occelmnt written: see the log", type="warning")
        ui.notify(f"Computing the elements of {len(keys)} favorite(s) ...")
        await run_process(PYSYZYGOS + ["occelmnt"] + keys + ["-o", out], pg.fav_log, on_done=done, slot="fav")
    pg.fav_occelmnt = fav_occelmnt

    def fav_moon_draw(e):
        """The moon picture and the 'Moons at the event' section of a favorite (moonview.py, moonpos.py)."""
        from pysyzygos import moonview, moonpos, binaries, components
        import base64
        try:
            moon_svg = moonview.picture(e["record"], e.get("moons"))
        except Exception as ex:                             # a picture only: never break the panel
            moon_svg = None
            pg.fav_log.push(f"satellite picture: {type(ex).__name__}: {ex}")
        pg.f_moon.set_visibility(moon_svg is not None)
        if moon_svg:
            pg.f_moon.props(f'src="data:image/svg+xml;base64,{base64.b64encode(moon_svg.encode()).decode()}" '
                            f'alt="Moons of the asteroid"')
        tid = components.system(str(e["record"].get("target_id", "")).strip())
        hint = tid.isdigit() and (binaries.has_moon(tid) or moonpos.moon_list(tid))
        pg.f_mpos_box.set_visibility(bool(hint))
        if not hint:
            return
        try:
            srcs = moonpos.sources(tid)
        except Exception as ex:
            srcs = []
            pg.fav_log.push(f"moon sources: {type(ex).__name__}: {ex}")
        mark = {"ready": "✓", "online": "↗", "none": "–"}
        pg.f_mpos_src.content = "<br>".join(
            f'{mark[s["state"]]} <b>{s["label"]}</b>: {s["note"]}' for s in srcs) + (
            "" if any(s["state"] != "none" for s in srcs) else
            "<br><i>No source knows where its moon is on its orbit (period only, or a Gaia candidate): the picture "
            "shows the possible places.</i>")
        opts = {s["key"]: s["label"] + (" (online)" if s["state"] == "online" else "") for s in srcs
                if s["state"] != "none"}
        keep = pg.f_mpos_sel.value if pg.f_mpos_sel.value in opts else None   # the source just computed stays chosen
        pg.f_mpos_sel.options = opts
        pg.f_mpos_sel.value = keep or next(iter(opts), None)
        pg.f_mpos_sel.update()
        pg.f_mpos_btn.set_enabled(bool(opts))
        pg.f_mpos_clear.set_visibility(bool(e.get("moons")))
        pg.f_mpos_out.content = moonpos.markdown(e.get("moons"))
    pg.fav_moon_draw = fav_moon_draw

    async def fav_moonpos():
        """Compute the moons' places at the event from the chosen source; kept with the favorite (field 'moons')."""
        from pysyzygos import moonpos, db
        key, src = pg.fav_cur["key"], pg.f_mpos_sel.value
        e = next((x for x in favorites.load() if x["key"] == key), None)
        if not e or not src:
            ui.notify("Click a favorite and choose a source first", type="warning")
            return
        pg.f_mpos_btn.disable()
        pg.f_mpos_out.content = f"*computing ({moonpos.SOURCES[src]}) ...*"
        try:
            res = await run.io_bound(moonpos.compute, {k: db._cell(v) for k, v in e["record"].items()}, src)
        except Exception as ex:
            ui.notify(f"Not computed: {type(ex).__name__}: {str(ex)[:160]}", type="warning", multi_line=True)
            res = None
        finally:
            pg.f_mpos_btn.enable()
        e = next((x for x in favorites.load() if x["key"] == key), None)   # read again: the panel may have moved on
        if res is not None and e is not None:
            moons = dict(e.get("moons") or {}, **{src: res})
            favorites.set_field(key, "moons", moons)
            e["moons"] = moons
            for msg in res["errors"]:
                pg.fav_log.push(f"moons at the event: {msg}")
            n = len(res["moons"])
            ui.notify(f"{n} moon{'s' if n != 1 else ''} placed ({moonpos.SOURCES[src]})"
                      + (f"; {len(res['errors'])} not (see the log)" if res["errors"] else ""),
                      type="positive" if n else "warning")
        if e is not None and pg.fav_cur["key"] == key:
            pg.fav_moon_draw(e)
    pg.fav_moonpos = fav_moonpos

    def fav_moonpos_clear():
        key = pg.fav_cur["key"]
        if key and favorites.set_field(key, "moons", {}):
            e = next((x for x in favorites.load() if x["key"] == key), None)
            if e is not None:
                pg.fav_moon_draw(e)
    pg.fav_moonpos_clear = fav_moonpos_clear

    async def fav_vizier():
        from pysyzygos import doubles as D_
        e = next((x for x in favorites.load() if x["key"] == pg.fav_cur["key"]), None)
        if not e:
            ui.notify("Click a favorite first", type="warning")
            return
        r = e["record"]
        try:
            sid = int(str(r.get("star")).split(".")[0])
            ra, dec = float(r["star_ra"]), float(r["star_dec"])
        except (KeyError, TypeError, ValueError):
            ui.notify("This favorite has no star position", type="warning")
            return
        pg.f_viz.text = "asking VizieR ..."
        try:
            v = await run.io_bound(D_.vizier_check, sid, ra, dec)
        except OSError as ex:
            pg.f_viz.text = ""
            ui.notify(f"VizieR not reachable: {str(ex)[:120]}", type="warning")
            return
        favorites.set_field(e["key"], "vizier", v)
        pg.f_viz.text = "\n".join(D_.vizier_text(v))
        ui.notify(f"{len(v['wds'])} WDS pair(s), {len(v['hints'])} sign(s)", type="positive")
    pg.fav_vizier = fav_vizier

    def load_favs(select=None):
        """Rebuild the favorites page (report table) and show it; keep or set the selected favorite."""
        favorites.write_page()
        items = favorites.load()
        pg.fav_info.text = f"{len(items)} favorite event{'s' if len(items) != 1 else ''}"
        pg.f_frame.props(f"src=/fav/favorites.html?t={time.time():.0f}")
        if select:
            pg.fav_cur["key"] = select
        if pg.fav_cur["key"] not in {e["key"] for e in items}:
            pg.fav_cur["key"] = None
        pg.show_fav()
    pg.load_favs = load_favs

    async def fav_weather():
        """Fetch the cloud forecast for the favorites' sites (weather.py), then show the table again."""
        from pysyzygos import weather
        items = favorites.load()
        sites, n, errors = await run.io_bound(weather.check, items, ROOT)
        for err in errors:
            pg.fav_log.push(f"Cloud forecast failed: {err}")
        if not n:
            ui.notify("No favorite within the forecast range (the next 16 days)", type="warning")
            return
        ui.notify(f"Cloud forecast for {n} event(s) at {sites} site(s)"
                  + (f"; {len(errors)} failed: details in the Favorites log" if errors else ""),
                  type="warning" if errors else "positive")
        pg.load_favs(pg.fav_cur["key"])
    pg.fav_weather = fav_weather

    def current_fav():
        return next((e for e in favorites.load() if e["key"] == pg.fav_cur["key"]), None)
    pg.current_fav = current_fav

    def fav_pano(e):
        """The site's photo with the star at the event, or None (the favorite's site found in sites.py by position)."""
        from pysyzygos import panorama, report as R_
        site, r = e.get("site") or {}, e["record"]
        try:
            lat, lon = float(site["lat"]), float(site["lon"])
        except (KeyError, TypeError, ValueError):
            return None
        # sites at this position with a photo; the one named like the favorite's site first (site variants share a
        # position, e.g. 'Home-Deck' and 'Home-Deck-Fall' with a photo per season), else the first
        here = [(k, v) for k, v in pg.sites.items() if abs(float(v.get("lat", 99)) - lat) < 2e-4
                and abs(float(v.get("lon", 999)) - lon) < 2e-4 and v.get("horizon_image")]
        want = str(site.get("name") or "").strip().lower()
        s = next((v for k, v in here if want and want in (str(k).lower(), str(v.get("name") or "").strip().lower())),
                 here[0][1] if here else None)
        if not s or not os.path.isfile(s["horizon_image"]):
            return None
        f = lambda k: (lambda v: v if v == v else None)(float(r[k])) if str(r.get(k) or "").strip() not in (
            "", "nan") else None
        alt, az = f("star_alt"), f("star_az")
        if az is None and alt is not None and f("star_ra") is not None:
            try:
                alt, az = R_.alt_az(f("star_ra"), f("star_dec"), r.get("best_utc"), lat, lon)
            except Exception:
                az = None
        hi = 70 if alt is None else min(90, max(70, int(alt // 10 + 2) * 10))
        return panorama.svg(s["horizon_image"], float(s.get("horizon_image_az", 0)), s.get("horizon"),
                            s.get("horizon_margin", 15), star=(az, alt), alt_range=(-10, hi), width=1100,
                            label=None if alt is None else f"star {alt:.0f}°")
    pg.fav_pano = fav_pano

    def show_fav(*_):
        e = pg.current_fav()
        pg.f_detail.set_visibility(e is not None)
        if e is None:
            return
        r, site, files = e["record"], e.get("site") or {}, e.get("files") or {}
        pg.f_title.text = favorites.title_text(e)
        pg.pc_refresh()
        pg.f_info.clear()
        with pg.f_info:
            for group, rows in favorites.event_info(e):
                with ui.column().classes("gap-0"):
                    ui.label(group).classes("text-lg font-semibold")
                    for k, v in rows:
                        with ui.row().classes("gap-1 no-wrap text-base"):
                            ui.label(f"{k}:").classes("text-slate-500 whitespace-nowrap")
                            ui.label(str(v)).classes("text-slate-800 min-w-0 break-words")
        rr = e["record"]
        num_ = lambda k: (lambda v: v if v == v else None)(float(rr[k])) if str(rr.get(k) or "").strip() not in (
            "", "nan") else None
        from pysyzygos import report as R_
        bar = R_.chance_bar_svg(num_("min_distance"), num_("r_km"), num_("path_sigma1_km"), num_("p_site"))
        pg.f_bar.content = bar or ""
        pg.f_bar.set_visibility(bar is not None)
        from pysyzygos import weather
        w = weather.info(site.get("lat"), site.get("lon"), r.get("best_utc"), weather.load(ROOT))
        pg.f_wx.content = (f'<div style="font-size:.9rem">{weather.text(w, site.get("tz"))}</div>' + weather.strip_html(
            w, site.get("tz"))) if w else ""
        pg.f_wx.set_visibility(w is not None)
        pano = pg.fav_pano(e)
        pg.f_pano.content = pano or ""
        pg.f_pano.set_visibility(pano is not None)
        pg.fav_moon_draw(e)
        err = favorites.error_svg(e)
        pg.f_err.set_visibility(err is not None)
        if err:
            import base64
            pg.f_err.props(f'src="data:image/svg+xml;base64,{base64.b64encode(err.encode()).decode()}" alt="Error ellipses"')
        pg.f_occ.text = occultations.text(e["record"].get("target_id", ""))
        from pysyzygos import occultdata
        ocd = occultdata.summary(e["record"].get("target_id", ""))
        try:
            ocd += occultdata.star_text(float(e["record"]["star_ra"]), float(e["record"]["star_dec"]))
        except (KeyError, TypeError, ValueError):
            pass
        pg.f_ocd.text = "\n".join(ocd)
        pg.f_ocd.set_visibility(bool(ocd))
        from pysyzygos import doubles as D_
        pg.f_viz.text = "\n".join(D_.vizier_text(e.get("vizier")))
        from pysyzygos import binaries, components
        tid = str(e["record"].get("target_id", "")).strip()
        pg.f_bin_row.set_visibility(bool(tid.isdigit() and binaries.lookup(tid)))   # not DR4 candidates
        pg.f_bin.content = components.markdown(e["binary"]) if e.get("binary") else ""
        pg.f_added.text = favorites.prediction_text(e)
        pg.f_status.value, pg.f_note.value = e.get("status", "planned"), e.get("note", "")
        pg.f_img.set_visibility("svg" in files)
        if "svg" in files:
            pg.f_img.props(f'src=/fav/{files["svg"]}?t={int(time.time())} alt="Event preview"')
        pg.f_globe.set_visibility("globe" in files)
        if "globe" in files:
            pg.f_globe.props(f'href=/fav/{files["globe"]}')
        pg.f_kml.set_visibility("kml" in files)
        if "kml" in files:
            pg.f_kml.props(f'href=/fav/{files["kml"]} download')
        pg.draw_fav_map(e)
    pg.show_fav = show_fav

    pg.fav_layers = []

    pg.FAV_TILES = dict(earth=None, layer=None, shown="earth")

    def fav_tiles(body):
        """The favorites map's tiles for the event's body: OpenStreetMap, or OpenPlanetaryMap's Mars basemap."""
        from pysyzygos import urls as U
        want = "mars" if body == "mars" else "earth"
        t = pg.FAV_TILES
        if t["earth"] is None:                                   # the map's own OpenStreetMap layer
            t["earth"] = t["layer"] = next((x for x in pg.f_map.layers if type(x).__name__ == "TileLayer"), None)
        if want == t["shown"]:
            return
        if t["layer"] is not None:
            pg.f_map.remove_layer(t["layer"])
        if want == "mars":                                      # no deeper than its tiles, at once: an animated zoom
            pg.f_map.run_map_method("setZoom", 9, {"animate": False})        # would swallow the fit to the observer
        e0 = t["earth"]
        t["layer"] = (pg.f_map.tile_layer(url_template=U.URL_MARS_TILES, options=dict(
            maxZoom=9, attribution=f'Mars: <a href="{U.URL_OPM}">OpenPlanetaryMap</a> (CC BY)'))
            if want == "mars" else pg.f_map.tile_layer(url_template=e0.url_template, options=dict(e0.options)))
        t["shown"] = want

    def draw_fav_map(e):
        """The favorite's own KML copy on the map: shadow path lines and the site, zoomed to the nearest path part."""
        from pysyzygos import report
        for layer in pg.fav_layers:
            pg.f_map.remove_layer(layer)
        pg.fav_layers.clear()
        kml = (e.get("files") or {}).get("kml")
        try:
            data = report.kml_to_data(os.path.join(favorites.DIR, kml)) if kml else None
        except Exception:
            data = None
        for el in (pg.f_map, pg.f_legend):
            el.set_visibility(data is not None)
        pg.f_nomap.set_visibility(data is None)
        if data is None:
            return
        fav_tiles(str((e.get("record") or {}).get("site_body") or "earth"))   # an event on Mars: Mars tiles
        bk = (e.get("binary") or {}).get("kml")                  # a binary: each body's path (components.py)
        pg.f_bin_legend.clear()
        if bk:
            from pysyzygos import report as R_
            cols = {p: c for p, c, _, _ in R_.LINE_STYLES}
            with pg.f_bin_legend:
                ui.label("|").classes("text-slate-300")
                for i, b in enumerate((e.get("binary") or {}).get("bodies") or [], 1):
                    with ui.row().classes("gap-1 items-center"):
                        ui.label("━").style(f"color: {cols.get(f'Body {i} center', '#2563eb')}; font-weight: 700")
                        ui.label(f"{b['name']} (JPL)")
                ui.label("(green, red: the system's orbit, between the bodies)")
            try:
                data["lines"] = data["lines"] + report.kml_to_data(os.path.join(favorites.DIR, bk))["lines"]
            except Exception:
                pass
        for ln in data["lines"]:
            if len(ln["pts"]) > 1:
                opts = {"color": ln["color"], "weight": ln["width"]}
                if ln.get("dash"):
                    opts["dashArray"] = ln["dash"]
                pg.fav_layers.append(pg.f_map.generic_layer(name="polyline", args=[ln["pts"], opts]))
        site = e.get("site") or {}
        centre = next((ln["pts"] for ln in data["lines"] if ln["name"].startswith("Centre")), [])
        if site.get("lat") is not None and site.get("lon") is not None:
            obs = [site["lat"], site["lon"]]
            pg.fav_layers.append(pg.f_map.marker(latlng=tuple(obs)))
            near = min(centre, key=lambda p: (p[0] - obs[0]) ** 2 + ((p[1] - obs[1]) * math.cos(math.radians(obs[0]))) ** 2,
                       default=obs)
            bounds = [obs, near]
        else:
            bounds = centre or [[0, 0]]

        def fit():
            pg.f_map.run_map_method("invalidateSize")
            pg.f_map.run_map_method("fitBounds", bounds, {"padding": [50, 50], "maxZoom": 11})
        ui.timer(0.3, fit, once=True)
    pg.draw_fav_map = draw_fav_map

    def save_fav():
        e = pg.current_fav()
        if e:
            ok, msg = favorites.update(e["key"], status=pg.f_status.value, note=pg.f_note.value or "")
            ui.notify(msg, type="positive" if ok else "warning")
            pg.load_favs(select=e["key"])
    pg.save_fav = save_fav

    async def remove_fav():
        e = pg.current_fav()
        if not e:
            return
        with ui.dialog() as dlg, ui.card():
            ui.label(f"Remove {pg.f_title.text} and its copied map and preview?")
            with ui.row():
                ui.button("Remove", on_click=lambda: dlg.submit(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: dlg.submit(False)).props("flat")
        if await dlg:
            ok, msg = favorites.remove(e["key"])
            ui.notify(msg, type="positive" if ok else "warning")
            pg.fav_cur["key"] = None
            pg.load_favs()
    pg.remove_fav = remove_fav

    def pc_dir():
        from pysyzygos import pathcheck
        return pathcheck.fav_dir(pg.fav_cur["key"], os.path.join(ROOT, favorites.DIR)) if pg.fav_cur["key"] else None
    pg.pc_dir = pc_dir

    def pc_newest(pattern):
        import glob as _glob
        d = pg.pc_dir()
        files = sorted(_glob.glob(os.path.join(d, pattern))) if d else []
        return files[-1] if files else None
    pg.pc_newest = pc_newest

    def pc_refresh():
        d = pg.pc_dir()
        try:
            m = json.load(open(os.path.join(d, "meta.json")))
            pg.f_pc_info.text = (f"Our path: computed {m['run_utc']} UTC with PySyzygos {m['version']}, orbit "
                                 f"{m.get('orbit') or '?'}." + ("  Last comparison: " + os.path.basename(pg.pc_newest('compare_*.md'))
                                                         if pg.pc_newest('compare_*.md') else ""))
        except (OSError, ValueError, TypeError):
            pg.f_pc_info.text = "Our path: not computed yet (Compute our path first)."
        st = pg.pc_newest("steps_*.md")
        pg.f_pc_steps_md.content = open(st, encoding="utf-8").read() if st else "*Not computed yet: Step by step.*"
    pg.pc_refresh = pc_refresh

    async def pc_run():
        if not pg.fav_cur["key"]:
            return
        async def done(rc):
            pg.pc_refresh()
            ui.notify("Our path is computed" if rc == 0 else "Computing our path failed: see the log",
                      type="positive" if rc == 0 else "negative")
        await run_process(PYSYZYGOS + ["path-check", "run", pg.fav_cur["key"]], pg.fav_log, on_done=done,
                          env_catalog=pg.cat_sel.value, slot="fav")
    pg.pc_run = pc_run

    async def pc_export():
        if not pg.fav_cur["key"]:
            return
        async def done(rc):
            f = pg.pc_newest("pysyzygos_path_*.txt")
            if rc == 0 and f:
                ui.download(f, os.path.basename(f))
            else:
                ui.notify("Export failed: compute our path first (see the log)", type="negative")
        await run_process(PYSYZYGOS + ["path-check", "export", pg.fav_cur["key"]], pg.fav_log, on_done=done,
                          env_catalog=pg.cat_sel.value, slot="fav")
    pg.pc_export = pc_export

    async def pc_upload(e):
        data = await e.file.read()
        pg.f_pc_list.value = data.decode("utf-8", errors="replace") if b"\x00" not in data[:200] else ""
        ui.notify(f"Loaded {getattr(e.file, 'name', 'the file')}: {len(pg.f_pc_list.value.splitlines())} lines")
    pg.pc_upload = pc_upload

    def pc_show(path=None):
        path = path or pg.pc_newest("compare_*.md")
        if not path:
            ui.notify("No comparison yet", type="warning")
            return
        pg.pc_md.content = open(path, encoding="utf-8").read()
        pg.pc_state["md"] = path
        pg.pc_dialog.open()
    pg.pc_show = pc_show

    async def pc_compare():
        if not pg.fav_cur["key"]:
            return
        if not (pg.f_pc_list.value or "").strip():
            ui.notify("Paste Occult's path listing first (or load its .txt)", type="warning")
            return
        d = pg.pc_dir()
        if not os.path.isfile(os.path.join(d, "path.npz")):
            ui.notify("Compute our path first", type="warning")
            return
        lp, hp = os.path.join(d, "occult_input.txt"), os.path.join(d, "occult_header_input.txt")
        open(lp, "w", encoding="utf-8").write(pg.f_pc_list.value)
        open(hp, "w", encoding="utf-8").write(pg.f_pc_head.value or "")
        async def done(rc):
            pg.pc_refresh()
            if rc == 0:
                pg.pc_show()
            else:
                ui.notify("The comparison failed: see the log", type="negative")
        await run_process(PYSYZYGOS + ["path-check", "compare", pg.fav_cur["key"], lp, "--header", hp], pg.fav_log,
                          on_done=done, env_catalog=pg.cat_sel.value, slot="fav")
    pg.pc_compare = pc_compare

    async def pc_steps():
        if not pg.fav_cur["key"]:
            return
        if not os.path.isfile(os.path.join(pg.pc_dir(), "path.npz")):
            ui.notify("Compute our path first", type="warning")
            return
        async def done(rc):
            pg.pc_refresh()
            if rc == 0:
                pg.f_pc_steps.open()
            else:
                ui.notify("Step by step failed: see the log", type="negative")
        await run_process(PYSYZYGOS + ["path-check", "steps", pg.fav_cur["key"]], pg.fav_log, on_done=done,
                          env_catalog=pg.cat_sel.value, slot="fav")
    pg.pc_steps = pc_steps

    async def pc_keep():
        if pg.fav_cur["key"]:
            await run_process(PYSYZYGOS + ["path-check", "keep", pg.fav_cur["key"]], pg.fav_log, slot="fav")
    pg.pc_keep = pc_keep

    def on_fav_select(e):
        pg.fav_cur["key"] = e.args if isinstance(e.args, str) else (e.args or [None])[0]
        pg.show_fav()
    pg.on_fav_select = on_fav_select

    def on_fav_changed(_):                        # the page changed favorites (mass actions): refresh the panel
        if pg.fav_cur["key"] not in set(favorites.keys()):
            pg.fav_cur["key"] = None
        pg.show_fav()
    pg.on_fav_changed = on_fav_changed


def connect(pg):
    """Wire the tab up and fill it (run after all tabs' handlers)."""
    with ui.dialog() as pg.pc_dialog, ui.card().classes("w-full max-w-5xl"):
        pg.pc_md = ui.markdown().classes("w-full text-sm")
        pg.pc_state = {"md": None}
        with ui.row():
            ui.button("Download .md", on_click=lambda: ui.download(pg.pc_state["md"], os.path.basename(pg.pc_state["md"]))
                      if pg.pc_state["md"] else None).props("outline dense")
            ui.button("Close", on_click=pg.pc_dialog.close).props("flat dense")

    ui.on("fav_select", pg.on_fav_select)
    ui.on("fav_changed", pg.on_fav_changed)
    pg.tabs.on_value_change(lambda e: pg.load_favs() if e.value == pg.t_fav or e.value == "Favorites" else None)
    pg.load_favs()
