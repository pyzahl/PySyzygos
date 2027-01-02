"""gui.py - local web interface for PySyzygos (NiceGUI): set up observing sites on a map, run the search or the
pick tool, follow the log, look at the results.

    pysyzygos                            # opens http://127.0.0.1:8080 in the browser (same as: pysyzygos gui)
    pysyzygos --port 8090 --no-browser

It listens on this computer only (127.0.0.1), because it can start programs. On a server (intranet, one user):
`--set-password` once, then `--host 0.0.0.0`: server mode with a login (pysyzygos/server_mode.py; SERVER_MODE.md). Every run is its own process
(`python -m pysyzygos run ...`, pysyzygos/runner.py), so SPICE stays out of the GUI; settings chosen here apply to that run only, pysyzygos_config.py is
not changed. Saving a site rewrites sites.py (comments in it are not kept).

The page is built by index() here (header, dialogs, tabs, log) and the tab modules gui_site, gui_pick, gui_bodies,
gui_search, gui_results, gui_favorites and gui_system; gui_common holds what they share (runs, log files, GUI state).
"""
from pysyzygos.version import __version__, __codename__, __author__, __copyright__, __license__, __url__
import argparse, asyncio, json, os, sys
from types import SimpleNamespace

from pysyzygos import home
from pysyzygos import urls as U
from pysyzygos.home import HOME as ROOT, PKG                      # ROOT: the data folder (sites.py, maps/, ...)
os.chdir(ROOT)
from nicegui import app, ui
from pysyzygos import geo
from pysyzygos import server_mode                                # server mode (login, tokens) and the cross-site guard
from pysyzygos import favorites
from pysyzygos import exports
from pysyzygos import starcat
from pysyzygos.sitesfile import load_sites
from pysyzygos import (gui_automation, gui_bodies, gui_favorites, gui_moon, gui_pick, gui_results, gui_search, gui_site,  # the tabs
                       gui_system)
from pysyzygos.gui_common import (BUSY_CSS, FastLog, HOOKS, Job, KSTARS_OPT, RESIZE_JS, busy_tick, SUPPLEMENT, catalog_options, load_ui_state,
                                  save_ui_state)


GUI_ARGS = {}                                                    # the options this GUI was started with (restart)


def _stop_job(why):
    for p in (Job.proc, Job.fav):
        if p is not None and p.returncode is None:
            p.stopped_by = why                                   # named in the run's end line (run_process)
            try:
                p.terminate()
            except ProcessLookupError:
                pass


def quit_app():
    """End the program (GUI 'Quit'): stop a running job, then shut the server down."""
    ui.notify("PySyzygos is quitting: you can close this tab", type="warning", timeout=4000)
    _stop_job("Quit")
    asyncio.get_event_loop().call_later(1.0, app.shutdown)


def restart_app():
    """Start the same program again in this process (GUI 'Restart'): exec replaces it, with the same command line;
    the listening socket is closed on exec (Python sockets are not inherited), so the new server takes the port and
    the open page reconnects by itself."""
    ui.notify("PySyzygos restarts: this page reconnects in a few seconds", type="info", timeout=6000)
    _stop_job("Restart")

    def again():                                                # same port; no new browser tab: this one reconnects
        os.environ["PYSYZYGOS_HOME"] = ROOT
        os.execv(sys.executable, [sys.executable, "-m", "pysyzygos", "gui", "--port", str(GUI_ARGS.get("port", 8080)),
                                  "--no-browser", "--host", GUI_ARGS.get("host", "127.0.0.1")]
                 + ["--server"] * bool(GUI_ARGS.get("server")) + ["--no-auth"] * bool(GUI_ARGS.get("no_auth")))
    asyncio.get_event_loop().call_later(1.0, again)


# ---------------------------------------------------------------- page
MAPS_PENDING = {}                  # unused map files found at start while the question is not answered (mapclean.run)


@ui.page("/")
def index():
    pg = SimpleNamespace()          # the page: its elements and functions, shared with the tab modules (gui_<tab>.py)
    from pysyzygos import config
    pg.config = config
    pg.sites, pg.default_site = load_sites()
    pg.last = load_ui_state()                                       # the site and catalog chosen last time
    pg.state = dict(name=pg.last["site"] if pg.last.get("site") in pg.sites else pg.default_site)
    ui.page_title("PySyzygos")
    ui.add_body_html(RESIZE_JS)                                  # resizable list boxes (resizable_box)
    ui.add_head_html(BUSY_CSS)                                   # Stop buttons with moving stripes while a job runs
    shown = [(False, False)]
    ui.timer(1.0, lambda: busy_tick(shown))
    with ui.header().classes("items-center bg-slate-800"):
        ui.element("img").props('src=/pysyzygos_logo.svg alt=""').classes("w-9 h-9")
        ui.label("PySyzygos").classes("text-xl font-semibold")
        ui.label(f"v{__version__}").classes("text-xs text-slate-400 self-end mb-1").tooltip(
            f"PySyzygos {__version__} \u201c{__codename__}\u201d")
        ui.label("asteroid occultation search").classes("text-slate-300")
        ui.space()
        ui.label("Site for all runs:").classes("text-slate-300")
        pg.sel = ui.select(list(pg.sites), value=pg.state["name"]).props("dark dense options-dense standout").classes("w-48")
        from pysyzygos import gaia_local
        pg.gaia_local = gaia_local
        found = pg.gaia_local.find_catalogs(ROOT)
        pg.complete = {d for d, g, ok, _ in found if ok}
        pg.cat_gmax = {d: float(g) for d, g, ok, _ in found if g is not None}
        cats = catalog_options(found)
        ui.label("Catalog:").classes("text-slate-300")
        pg.cat_sel = ui.select(cats, value=pg.last["catalog"] if pg.last.get("catalog") in pg.complete else
                               pg.config.gaia_local_dir if pg.config.gaia_local_dir in pg.complete else
                               (min(pg.complete) if pg.complete else (next(iter(cats)) if cats else None))
                               ).props("dark dense options-dense standout").classes("w-64").tooltip(
            "Local Gaia catalogs in the project folder. Install or add one with: pysyzygos setup [--gmax 16]")
        SUPPLEMENT["on"] = bool(pg.last.get("supplement", True))
        pg.sup_chk = ui.checkbox("+ high-RUWE stars", value=SUPPLEMENT["on"]).props("dark dense").classes(
            "text-slate-300")
        ui.button("About", on_click=lambda: pg.about.open()).props("flat dense color=white no-caps")
        ui.button(icon="power_settings_new", on_click=lambda: pg.quit_dialog()).props(
            "flat dense round color=white").tooltip("Restart or quit PySyzygos (the program, not only this page)")
    def quit_dialog():
        """Restart (the same program again: picks up an update, e.g. after git pull) or quit; for a GUI started from
        a launcher, where the process is not at hand."""
        busy = any(p is not None and p.returncode is None for p in (Job.proc, Job.fav))
        with ui.dialog() as qd, ui.card().classes("max-w-md"):
            ui.label("Restart or quit PySyzygos?").classes("font-semibold")
            ui.label("Restart: the program starts again (with any update you installed) and this page reconnects "
                     "by itself. " + ("(Server mode: no Quit here; stop it on the server, e.g. systemctl --user stop pysyzygos.)"
                                      if server_mode.MODE["server"] else
                                      "Quit: the program ends; close this browser tab afterwards.")
                     + (" A run is still going: it is stopped." if busy else "")).classes("text-sm")
            with ui.row():
                ui.button("Restart", on_click=lambda: (qd.close(), restart_app())).props("color=primary")
                if not server_mode.MODE["server"]:
                    ui.button("Quit", on_click=lambda: (qd.close(), quit_app())).props("color=negative")
                ui.button("Cancel", on_click=qd.close).props("flat")
        qd.open()
    pg.quit_dialog = quit_dialog
    pg.restart_app = restart_app

    with ui.dialog() as pg.about, ui.card().classes("max-w-xl"):
        with ui.row().classes("items-center gap-4 no-wrap"):
            ui.element("img").props('src=/pysyzygos_logo.svg alt=""').classes("w-20 h-20")
            with ui.column().classes("gap-0"):
                ui.label("PySyzygos").classes("text-2xl font-semibold")
                ui.label(f"Version {__version__} \u201c{__codename__}\u201d").classes("text-slate-600")
                ui.label(f"by {__author__}").classes("text-sm text-slate-600")
        ui.label("Mainly a tool to predict asteroid occultations for your observing sites and to verify them: it "
                 "picks the events at your site from all numbered asteroids, computes them exactly (JPL Horizons orbits, "
                 "NAIF SPICE, a local Gaia catalog), shows shadow paths, star-field previews and whole-Earth plots, and "
                 "checks predictions against observed events. Every observed event, positive or negative, adds to what "
                 "we know about the sizes, shapes and orbits of the small bodies of the Solar System.").classes("text-sm")
        ui.label("It also covers other occultation-type events in our Solar System: stars occulted by the planets and "
                 "their moons, lunar occultations of stars and planets (with grazes on the real lunar limb), solar and "
                 "lunar eclipses, and transits of Mercury and Venus across the Sun.").classes("text-sm mt-1")
        ui.label("The name: Greek s\u00fdzygos (\u03c3\u03cd\u03b6\u03c5\u03b3\u03bf\u03c2), \u201cyoked together\u201d (syn "
                 "\u201ctogether\u201d, zyg\u00f3n \u201cyoke\u201d), the root of syzygy: three celestial bodies in a "
                 "straight line, as the observer, the asteroid and the star are during an occultation. Called PyOccult "
                 "up to version 0.18.").classes("text-sm mt-2")
        ui.label("Credits").classes("font-semibold mt-2")
        ui.label("Stars: ESA Gaia DR3 (Gaia/DPAC) \u00b7 orbits and sizes: JPL Horizons and Small-Body Database \u00b7 "
                 "planets and Earth orientation: NAIF SPICE (SpiceyPy), DE440 \u00b7 coastlines: Natural Earth \u00b7 "
                 "maps: OpenStreetMap contributors, Leaflet \u00b7 interface: NiceGUI \u00b7 also Astropy, astroquery, "
                 "NumPy, SciPy, pandas \u00b7 reference predictions: Occult (D. Herald) and Occult Watcher Cloud "
                 "(H. Pavlov) \u00b7 the IOTA community \u00b7 developed with the help of Claude (Anthropic) via "
                 "Claude Code. Full references: README.md.").classes("text-xs text-slate-600")
        ui.label(f"Data folder: {home.describe()}. Change it with: pysyzygos setup --home <folder>").classes(
            "text-xs text-slate-600 mt-2")
        ui.label(f"{__copyright__}. Free software under the GNU GPL v3 or later ({__license__}); no warranty. "
                 "Gaia data: CC BY-NC 3.0 IGO.").classes("text-xs text-slate-600 mt-2")
        with ui.row().classes("w-full items-center justify-between mt-2"):
            with ui.column().classes("gap-0"):
                ui.link(__url__, __url__, new_tab=True).classes("text-sm")
                ui.link("User manual (PDF)", U.URL_MANUAL_PDF, new_tab=True).classes("text-sm")
            ui.button("Close", on_click=lambda: pg.about.close()).props("flat")
    with ui.tabs().classes("w-full") as pg.tabs:
        pg.t_site, pg.t_pick = ui.tab("Site"), ui.tab("Pick")
        pg.t_bod = ui.tab("Planets & Moons")
        pg.t_moon = ui.tab("Moon")
        pg.t_search, pg.t_res = ui.tab("Search"), ui.tab("Results")
        pg.t_fav = ui.tab("Favorites")
        pg.t_auto = ui.tab("Automation")
        pg.t_sys = ui.tab("System")
    pg.log_card = None

    # the tab shown last (gui_state last_tab): a page rebuilt after a long disconnect (a swapped-out browser) opens
    # there, not on Site
    tab0 = pg.last.get("last_tab") if pg.last.get("last_tab") in (
        "Site", "Pick", "Planets & Moons", "Moon", "Search", "Results", "Favorites", "Automation", "System") else "Site"
    with ui.tab_panels(pg.tabs, value=tab0).classes("w-full"):
        gui_site.panel(pg)
        gui_search.panel(pg)
        gui_pick.panel(pg)
        gui_bodies.panel(pg)
        gui_moon.panel(pg)
        gui_results.panel(pg)
        gui_favorites.panel(pg)
        gui_automation.panel(pg)
        gui_system.panel(pg)

    with ui.card().classes("w-full") as pg.log_card:
        with ui.row().classes("w-full items-center"):
            ui.label("Log").classes("font-semibold")
            ui.button("Clear", on_click=lambda: pg.log.clear()).props("flat dense")
        pg.log = FastLog(max_lines=3000).classes("w-full h-64 text-xs")   # not ui.log: see FastLog
        pg.steps_box = ui.column().classes("w-full gap-1")

    def show_steps(sm):
        """The run summary under the log: the steps of the last pick, search or pre-screen build."""
        pg.steps_box.clear()
        total = sm.get("total_s") or 0.0
        with pg.steps_box:
            with ui.row().classes("items-center gap-3"):
                ui.label(f"Run summary: {sm.get('tool', '')}, {total:.1f} s").classes("font-semibold")
                if sm.get("log"):
                    ui.label(f"full log: {sm['log']}").classes("text-xs text-slate-500")
                ui.button("Hide", on_click=pg.steps_box.clear).props("flat dense")
            rows = []
            for r in sm.get("steps", []):
                pct = 100.0 * r["s"] / total if total else 0.0
                rows.append(dict(step=("\u2003" if r.get("group") else "") + r["name"], s=f"{r['s']:.1f}",
                                 pct=f"{pct:.0f} %", bar="\u2588" * int(round(pct / 4)),
                                 n=(f"{r['n']} {r['unit']}".strip() if r.get("n") is not None else "")))
            cols = [dict(name="step", label="Step", field="step", align="left"),
                    dict(name="s", label="Time (s)", field="s", align="right"),
                    dict(name="pct", label="Share", field="pct", align="right"),
                    dict(name="bar", label="", field="bar", align="left", classes="text-amber-600"),
                    dict(name="n", label="Count", field="n", align="left")]
            ui.table(columns=cols, rows=rows, row_key="step").props("flat dense").classes("w-full text-xs")
    pg.show_steps = show_steps

    HOOKS["steps"] = pg.show_steps
    # the Favorites tab has its own log (its tasks only): the main one is not shown there
    pg.tabs.on_value_change(lambda e: pg.log_card.set_visibility(e.value not in (pg.t_fav, "Favorites")))
    pg.tabs.on_value_change(lambda e: save_ui_state(last_tab=getattr(e.value, "_props", {}).get("name", e.value)
                                                    if not isinstance(e.value, str) else e.value))
    pg.log_card.set_visibility(pg.tabs.value not in (pg.t_fav, "Favorites"))

    # every tab's functions and state (attributes of pg), then the wiring, in the order the tabs need it
    gui_site.handlers(pg)
    gui_search.handlers(pg)
    gui_pick.handlers(pg)
    gui_bodies.handlers(pg)
    gui_moon.handlers(pg)
    gui_results.handlers(pg)
    gui_favorites.handlers(pg)
    gui_automation.handlers(pg)
    gui_system.handlers(pg)

    def catalog_limit(*_):                                        # the catalog's limit caps the star limits
        pg.mag_apply()
    pg.catalog_limit = catalog_limit

    def supplement_state(*_):
        """The header switch: enabled when the selected catalog has a complete supplement (gaia_local)."""
        d = os.path.join(ROOT, pg.cat_sel.value) if pg.cat_sel.value else None
        have = bool(d and pg.gaia_local.has_supplement(d))
        pg.sup_chk.set_enabled(have)
        if d and starcat.is_format2(d):
            pg.sup_chk.tooltip("Also search the stars with Gaia RUWE >= 1.4 (often unresolved doubles) and the "
                               "2-parameter sources (no or a cross-matched proper motion). This catalog includes them; "
                               "they are flagged \u2691 in the results (position, and so the path, less certain).")
            return
        pg.sup_chk.tooltip("Also search the stars the main catalog leaves out: Gaia RUWE >= 1.4 (often unresolved "
                           "doubles) and 2-parameter sources (no proper motion). OWC predicts events on them; here they "
                           "are flagged \u2691 in the results (position, and so the path, less certain). "
                           + ("" if have else f"Not built for this catalog yet: pysyzygos gaia supplement --dir "
                                              f"{pg.cat_sel.value} --gmax 16 (about 2 h, ~0.3 GB)"))
    pg.supplement_state = supplement_state

    def supplement_change(e):
        SUPPLEMENT["on"] = bool(e.value)
        save_ui_state(supplement=bool(e.value), catalog=pg.cat_sel.value, site=pg.state["name"])
        pg.prescreen_options()
    pg.supplement_change = supplement_change

    def catalog_refresh():
        """pg.complete / pg.cat_gmax from the data folder again (a download or build finished since the page opened)."""
        found = pg.gaia_local.find_catalogs(ROOT)
        pg.complete = {d for d, g, ok, _ in found if ok}
        pg.cat_gmax = {d: float(g) for d, g, ok, _ in found if g is not None}
    pg.catalog_refresh = catalog_refresh

    def catalog_ok():
        """Runs need a complete catalog: tell the user how to get one otherwise."""
        if pg.cat_sel.value and pg.cat_sel.value not in pg.complete:
            catalog_refresh()                                # finished after the page was built?
        if pg.cat_sel.value in pg.complete:
            return True
        ui.notify(("No complete Gaia catalog yet" if not pg.cat_sel.value else f"Catalog {pg.cat_sel.value} is incomplete")
                  + ": run  pysyzygos setup  (it resumes), then restart the GUI", type="warning", timeout=10000)
        return False
    pg.catalog_ok = catalog_ok

    def results_db():
        return os.path.join(ROOT, getattr(pg.config, "results_db", "pysyzygos.db"))
    pg.results_db = results_db

    async def shown_keys(frame):
        """The event keys of the rows the report page in this iframe shows, top to bottom (report.event_key), or
        None if the page cannot be read (not loaded yet): the CSV downloads export what is shown."""
        try:
            return await ui.run_javascript(
                f"const f=getHtmlElement({frame.id});const d=f&&f.contentDocument;if(!d)return null;"
                "const r=[...d.querySelectorAll('table tbody tr[data-ev]')];if(!r.length&&!d.querySelector('table'))"
                "return null;return r.filter(x=>x.style.display!=='none').map(x=>x.dataset.ev);", timeout=5.0)
        except Exception:
            return None
    pg.shown_keys = shown_keys

    def download_csv(kind, rows, name):
        """A CSV download with the columns of csv_exports.py (data folder) for this table."""
        folder = os.path.join(pg.config.cache_path, "pysyzygos_exports")
        os.makedirs(folder, exist_ok=True)
        try:
            exports.write(kind, rows, os.path.join(folder, name), home=ROOT)
        except Exception as ex:                                  # a broken csv_exports.py: say so
            ui.notify(f"CSV export failed ({type(ex).__name__}: {ex}); check csv_exports.py in the data folder",
                      type="negative", timeout=10000)
            return
        ui.download(os.path.join(folder, name), name)
    pg.download_csv = download_csv

    gui_site.connect(pg)

    pg.sel.on_value_change(lambda e: pg.switch_site(e.value) if e.value in pg.sites else None)   # asks first if unsaved

    pg.cat_sel.on_value_change(pg.catalog_limit)
    pg.cat_sel.on_value_change(lambda e: save_ui_state(catalog=e.value, site=pg.state["name"]) if e.value else None)

    pg.sup_chk.on_value_change(pg.supplement_change)
    pg.cat_sel.on_value_change(pg.supplement_state)
    pg.supplement_state()
    pg.show_site(pg.state["name"])

    gui_search.connect(pg)
    gui_pick.connect(pg)
    gui_bodies.connect(pg)
    gui_moon.connect(pg)
    gui_system.connect(pg)
    gui_automation.connect(pg)
    gui_results.connect(pg)
    gui_favorites.connect(pg)
    maps_ticks = [0]                                             # asks about unused map files once the count is

    def maps_tick():                                             # there (the start's thread; up to a minute)
        maps_ticks[0] += 1
        if MAPS_PENDING or maps_ticks[0] > 20:
            maps_timer.deactivate()
            pg.sys_maps_start(MAPS_PENDING)
    maps_timer = ui.timer(3.0, maps_tick)


def local_star_names(config):
    """lookup(record) for favorites.backfill_names: the star's UCAC4 / TYC / HIP names from a local catalog with the
    xref part: the one selected in the GUI header, else the config's, else any other; None for every record when no
    catalog has it."""
    from pysyzygos import gaia_local, starcat
    state = {}

    def with_xref():
        names = [load_ui_state().get("catalog"), config.gaia_local_dir] + sorted(
            f for f in os.listdir(ROOT) if f.startswith("gaia_dr3_") and not f.endswith((".old", ".new")))
        for n in names:
            d = os.path.join(ROOT, n) if n else None
            try:
                if d and starcat.is_format2(d) and starcat.group_ok(d, "xref"):
                    return gaia_local.LocalGaia(d)
            except Exception:
                continue
        return None

    def lookup(r):
        if "cat" not in state:
            try:
                c = with_xref()
                state["cat"] = c if getattr(c, "xref", None) is not None else None
            except Exception:
                state["cat"] = None
        c = state["cat"]
        if c is None:
            return None
        try:
            return c.names(int(str(r.get("star")).split(".")[0]), float(r["star_ra"]), float(r["star_dec"])) or \
                dict(star_ucac4="", star_tyc="", star_hip="")
        except (KeyError, TypeError, ValueError):
            return None
    return lookup


def local_double_check(config):
    """check(record) for favorites.backfill_doubles: the close/double-star check (doubles.py) from the local catalog,
    without SPICE; None for every record when no complete catalog is there."""
    from pysyzygos import doubles, gaia_local
    state = {}

    def check(r):
        if "local" not in state:
            try:
                state["local"] = gaia_local.LocalGaia(config.gaia_local_dir)
            except Exception:                                    # no or incomplete catalog: try again next start
                state["local"] = None
        local = state["local"]
        try:
            ra, dec, g, et = (float(r[k]) for k in ("star_ra", "star_dec", "mag", "best_et"))
            m_ast = float(r.get("m_ast")) if str(r.get("m_ast", "")) not in ("", "nan", "None") else None
        except (KeyError, TypeError, ValueError):
            return None
        if local is None:
            return None
        rad = float(getattr(config, "companion_radius_arcsec", 4.0))
        years = 2000.0 + et / (365.25 * 86400) - doubles.GAIA_EPOCH
        comps = doubles.companions(local.cone(ra, dec, (rad + 3.0) / 3600.0), int(str(r["star"]).split(".")[0]), ra, dec, g,
                                   years, rad)
        return doubles.fields(comps, g, m_ast, "local")
    return check


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--host", default="127.0.0.1",
                    help="address to listen on (default 127.0.0.1: this computer only); another one, e.g. 0.0.0.0 "
                         "(all interfaces), turns on server mode with a login (SERVER_MODE.md)")
    ap.add_argument("--server", action="store_true",
                    help="server mode on 127.0.0.1 too (behind a proxy on the same computer)")
    ap.add_argument("--set-password", action="store_true",
                    help=f"set the server mode's user name and password ({server_mode.AUTH_FILE} in the data folder)")
    ap.add_argument("--new-token", metavar="NAME",
                    help="a read-only token for another program (e.g. PyStarLight) to read the favorites API "
                         "/api/v1/ (pysyzygos/pointing.py); shown once")
    ap.add_argument("--revoke-token", metavar="NAME", help="revoke a program's token")
    ap.add_argument("--list-tokens", action="store_true", help="list the programs' tokens (names and dates)")
    ap.add_argument("--no-auth", action="store_true",
                    help="server mode without the built-in login: only behind a proxy that does the login itself")
    a = ap.parse_args()
    auth_path = os.path.join(ROOT, server_mode.AUTH_FILE)
    if a.set_password:
        server_mode.set_password_interactive(auth_path)
        return
    if a.new_token or a.revoke_token or a.list_tokens:
        server_mode.token_main(auth_path, a.new_token, a.revoke_token, a.list_tokens)
        return
    server_mode.MODE["server"] = a.server or a.no_auth or not server_mode.is_loopback(a.host)
    GUI_ARGS.update(port=a.port, host=a.host, server=a.server, no_auth=a.no_auth)
    auth = None
    if server_mode.MODE["server"]:
        auth = None if a.no_auth else server_mode.load_auth(auth_path)
        if auth is None and not a.no_auth:
            sys.exit(f"server mode needs a login: pysyzygos gui --set-password (writes {auth_path}), or --no-auth "
                     f"behind a proxy that asks for one")
        print(f"server mode on {a.host}:{a.port}: "
              + ("NO built-in login (--no-auth: the proxy must ask for one)" if a.no_auth else
                 f"login as {auth['user']}") + "; KStars, Stellarium and Quit are off")
    app.add_middleware(server_mode.Guard, auth=auth, path=None if auth is None else auth_path)   # cross-site guard
    # always, the login (browser) and tokens (programs) in server mode
    print(f"PySyzygos {__version__}, data folder: {home.describe()}")
    from pysyzygos import config
    os.makedirs(config.map_dir, exist_ok=True)
    app.add_static_files("/out/maps", os.path.join(ROOT, config.map_dir), max_cache_age=0)
    app.add_static_file(local_file=os.path.join(PKG, "pysyzygos_logo.svg"), url_path="/pysyzygos_logo.svg")
    from pysyzygos import kstars                                      # report's KStars buttons (Linux; hidden elsewhere)
    from pysyzygos import stellarium                                  # report's Stellarium buttons (any system)
    os.makedirs(os.path.join(ROOT, favorites.DIR), exist_ok=True)
    from pysyzygos import sbdb                                        # full SBDB data (shape, rotation) for older favorites
    favorites.backfill_phys(lambda t: sbdb.get_full(t, config.cache_path))
    favorites.backfill_class(lambda t: sbdb.get_full(t, config.cache_path))   # orbit class (report's class filter)
    favorites.backfill_globes(config.map_dir)                   # globe plots of later searches for older favorites
    favorites.backfill_doubles(local_double_check(config))      # close/double stars for favorites added before
    favorites.backfill_names(local_star_names(config))          # UCAC4 / TYC / HIP names (catalog part xref)
    favorites.backfill_earth_sites()                            # anywhere-on-Earth favorites: the event's own point
    favorites.backfill_timezones(geo.timezone)                  # site time zones (online, once per site)
    favorites.backfill_event()                                  # OWC-style event data for older favorites (Horizons)
    import threading                                            # error ellipses (Horizons, one Gaia job): may be slow
    threading.Thread(target=favorites.backfill_errors, daemon=True).start()
    if getattr(config, "maps_autoclean", True):                 # map files no result uses (after the globe backfill)
        def _mapclean():                                        # gui_state maps_clean: 'auto' deletes; 'ask' (not
            from pysyzygos import mapclean                      # answered yet) only counts, the page asks once
            mode = load_ui_state().get("maps_clean", "ask")
            if mode == "off":
                return
            try:
                r = mapclean.run(ROOT, config.map_dir, getattr(config, "results_db", "pysyzygos.db"),
                                 favorites.DIR, yes=(mode == "auto"))
                if r["deleted"]:
                    print("maps: " + mapclean.text(r))
                elif r["files"]:
                    MAPS_PENDING.update(r)
            except Exception as e:                              # never stops the GUI
                print(f"maps: unused map files not removed ({e})")
        threading.Thread(target=_mapclean, daemon=True).start()
    favorites.write_csv()
    from pysyzygos import report as _report                     # the shadow distance shown (System tab)
    _report.DISTANCE = load_ui_state().get("shadow_distance") or "ground"
    favorites.write_page()                                      # with this version's page code (filter bar, sorting)
    app.add_static_files("/fav", os.path.join(ROOT, favorites.DIR), max_cache_age=0)

    from fastapi import HTTPException, Query
    from pysyzygos import pointing                              # favorites for other programs (read-only, JSON)

    @app.get("/api/v1/")
    def api_index():
        return pointing.index()

    def api_select(frm, to, status, site, limit):
        try:
            return pointing.select(favorites.load(), frm, to, status, site, limit)
        except ValueError as e:
            raise HTTPException(400, f"bad time: {e}")

    @app.get("/api/v1/favorites")
    def api_favorites(frm: str = Query(None, alias="from"), to: str = None, status: str = None, site: str = None,
                      limit: int = None):
        return {"version": __version__, "favorites": [pointing.event(e) for e in
                                                      api_select(frm, to, status, site, limit)]}

    @app.get("/api/v1/favorites/next")
    def api_next(frm: str = Query("now", alias="from"), status: str = None, site: str = None):
        rows = api_select(frm, None, status, site, 1)
        return {"version": __version__, "favorite": pointing.event(rows[0]) if rows else None}

    @app.get("/api/v1/favorites/{key}")
    def api_favorite(key: str):
        e = next((x for x in favorites.load() if x.get("key") == key), None)
        if e is None:
            raise HTTPException(404, f"no favorite {key}")
        return {"version": __version__, "favorite": pointing.event(e)}

    MOON_LIVE = {}                                          # moon places computed at a click: (tid, utc, site, src)

    @app.get("/api/moonview.svg")
    def moonview_svg(tid: str, utc: str = "", site: str = "", key: str = "", view: str = ""):
        """The moon picture of a results row, a favorite or an Occult archive row (moonview.event_svg); view
        telescope|star from the popup's switch (else the System tab's), sent back as X-Plane-View."""
        from fastapi import Response
        from pysyzygos import moonview, planeview
        v = view if view in planeview.VIEWS else planeview.current(ROOT)
        out = moonview.event_svg(tid, utc, site, key, ROOT, MOON_LIVE, view=v)
        if out is None:
            raise HTTPException(404, f"no event {tid} {utc[:19]}")
        return Response(content=out, media_type="image/svg+xml", headers={"Cache-Control": "no-store",
                                                                          "X-Plane-View": v})

    @app.get("/api/shape.svg")
    def shape_svg(tid: str, utc: str = "", site: str = "", key: str = "", view: str = ""):
        """The shape model picture of a results row or a favorite (shapeview.event_svg; models fetched now); view
        telescope|star from the popup's switch (else the System tab's), sent back as X-Plane-View."""
        from fastapi import Response
        from pysyzygos import planeview, shapeview
        v = view if view in planeview.VIEWS else planeview.current(ROOT)
        out = shapeview.event_svg(tid, utc, site, key, ROOT, view=v)
        if out is None:
            raise HTTPException(404, f"no event {tid} {utc[:19]}")
        return Response(content=out, media_type="image/svg+xml", headers={"Cache-Control": "no-store",
                                                                          "X-Plane-View": v})

    @app.get("/api/owc/recheck")
    def owc_recheck(tid: str, utc: str):
        """Right-click on an OWC line (report, favorites): look that one event up in your OWC My Events again."""
        from pysyzygos import owcmy
        if not owcmy.api_key():
            return {"ok": False, "msg": "no OccultWatcher API key (System tab)"}
        rec = owcmy.find_record(tid, utc, ROOT)
        if rec is None:
            return {"ok": False, "msg": f"event {tid} {utc[:19]} not found"}
        try:
            out = owcmy.recheck(rec, ROOT)
        except Exception as ex:                                 # LoginNeeded, network
            return {"ok": False, "msg": str(ex)[:200]}
        if any(str(f["record"].get("target_id")) == tid for f in favorites.load()):   # its page bakes the line in
            try:
                favorites.write_page()
            except Exception:
                pass
        return out

    @app.get("/api/favorites/keys")
    def favorites_keys():
        return {"keys": favorites.keys(), "edited": favorites.edited(), "sites": favorites.site_keys()}

    @app.get("/api/favorites/update")
    def favorites_update(keys: str, status: str = "", note: str | None = None):
        """Set the status and/or the memo (note; '' removes it) of the favorites keys (comma separated)."""
        fields = dict(status=status) if status else {}
        if note is not None:
            fields["note"] = note.strip()
        if not fields:
            return {"ok": False, "msg": "nothing to change"}
        ok, msg = favorites.update_many([k for k in keys.split(",") if k], **fields)
        favorites.write_page()
        return {"ok": ok, "msg": msg}

    @app.get("/api/favorites/remove")
    def favorites_remove(keys: str):
        ok, msg = favorites.remove_many([k for k in keys.split(",") if k])
        favorites.write_page()
        return {"ok": ok, "msg": msg}

    @app.get("/api/favorites/cleanup")
    def favorites_cleanup():
        ok, msg = favorites.cleanup()
        favorites.write_page()
        return {"ok": ok, "msg": msg}

    @app.get("/api/favorites/observed_list")
    def favorites_observed_list():
        """The list that collects observed events (remembered name) and how many past observed events there are."""
        return {"name": load_ui_state().get("observed_list") or favorites.OBSERVED_LIST,
                "n": len(favorites.past_observed())}

    @app.get("/api/favorites/archive")
    def favorites_archive(name: str = ""):
        name = name.strip() or load_ui_state().get("observed_list") or favorites.OBSERVED_LIST
        save_ui_state(observed_list=name)
        ok, msg = favorites.archive_observed(name=name)
        favorites.write_page()
        return {"ok": ok, "msg": msg}

    def _last_line(out):
        """A process's last output line (an error's message, not its traceback); the whole output goes to the GUI's terminal."""
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if lines:
            print("moon request failed:\n" + out.strip()[-3000:], file=sys.stderr, flush=True)
        return lines[-1][:300] if lines else "no output"

    @app.get("/api/moon/map")
    async def moon_map(star: str, d: str, site: str = ""):
        """The Moon report's 'Map…': the visibility map of one event (pysyzygos moon --map-event, a process: SPICE),
        then the Moon report again; answers the map's key, which the page opens after reloading."""
        from pysyzygos import lunar
        from pysyzygos.gui_common import PYSYZYGOS
        env = dict(os.environ, PYSYZYGOS_HOME=ROOT, PYTHONUNBUFFERED="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        env["PYTHONPATH"] = os.pathsep.join(x for x in (os.path.dirname(PKG), env.get("PYTHONPATH")) if x)

        async def run_(*args):
            p = await asyncio.create_subprocess_exec(*PYSYZYGOS, *args, cwd=ROOT, env=env,
                                                     stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out, _ = await p.communicate()
            return p.returncode, out.decode("utf-8", "replace")
        rc, out = await run_("moon", "--map-event", star, d, *(("--event-site", site) if site else ()))
        key = next((ln.split("=", 1)[1].strip() for ln in out.splitlines() if ln.startswith("MAPKEY=")), "")
        if rc != 0 or not key:
            msg = next((ln for ln in out.splitlines() if ln.startswith("no map:")), _last_line(out))
            return {"ok": False, "msg": msg}
        rc, out = await run_("report", lunar.CSV, "-o", lunar.HTML, "--layout", "moon")
        if rc != 0:
            return {"ok": False, "msg": "the map was made, the report failed: " + _last_line(out)}
        return {"ok": True, "key": key}

    @app.get("/api/moon/graze")
    async def moon_graze(star: str, d: str, site: str = ""):
        """The Moon report's 'Graze…': the graze diagram and lines of one event near the run's site (pysyzygos moon
        --graze-event, a process), then the report again; answers the diagram's path (the page opens it)."""
        from pysyzygos import lunar
        from pysyzygos.gui_common import PYSYZYGOS
        env = dict(os.environ, PYSYZYGOS_HOME=ROOT, PYTHONUNBUFFERED="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        env["PYTHONPATH"] = os.pathsep.join(x for x in (os.path.dirname(PKG), env.get("PYTHONPATH")) if x)

        async def run_(*args):
            p = await asyncio.create_subprocess_exec(*PYSYZYGOS, *args, cwd=ROOT, env=env,
                                                     stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out, _ = await p.communicate()
            return p.returncode, out.decode("utf-8", "replace")
        rc, out = await run_("moon", "--graze-event", star, d, *(("--event-site", site) if site else ()))
        svg = next((ln.split("=", 1)[1].strip() for ln in out.splitlines() if ln.startswith("GRAZESVG=")), "")
        if rc != 0 or not svg:
            msg = next((ln for ln in out.splitlines() if ln.startswith("no graze:")), _last_line(out))
            return {"ok": False, "msg": msg}
        rc, out = await run_("report", lunar.CSV, "-o", lunar.HTML, "--layout", "moon")
        if rc != 0:
            return {"ok": False, "msg": "the graze was analysed, the report failed: " + _last_line(out)}
        import urllib.parse
        return {"ok": True, "svg": urllib.parse.quote(os.path.relpath(svg, ROOT).replace(os.sep, "/"))}

    @app.get("/api/moon/beads")
    async def moon_beads(star: str, d: str, site: str = ""):
        """The Moon report's 'Beads…': Baily's beads of one solar eclipse at the run's site (pysyzygos moon --beads-event,
        a process), then the report again; answers the picture's path (the page opens it)."""
        from pysyzygos import lunar
        from pysyzygos.gui_common import PYSYZYGOS
        env = dict(os.environ, PYSYZYGOS_HOME=ROOT, PYTHONUNBUFFERED="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        env["PYTHONPATH"] = os.pathsep.join(x for x in (os.path.dirname(PKG), env.get("PYTHONPATH")) if x)

        async def run_(*args):
            p = await asyncio.create_subprocess_exec(*PYSYZYGOS, *args, cwd=ROOT, env=env,
                                                     stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            out, _ = await p.communicate()
            return p.returncode, out.decode("utf-8", "replace")
        rc, out = await run_("moon", "--beads-event", star, d, *(("--event-site", site) if site else ()))
        svg = next((ln.split("=", 1)[1].strip() for ln in out.splitlines() if ln.startswith("BEADSSVG=")), "")
        if rc != 0 or not svg:
            msg = next((ln for ln in out.splitlines() if ln.startswith("no beads:")), _last_line(out))
            return {"ok": False, "msg": msg}
        rc, out = await run_("report", lunar.CSV, "-o", lunar.HTML, "--layout", "moon")
        if rc != 0:
            return {"ok": False, "msg": "the beads were simulated, the report failed: " + _last_line(out)}
        import urllib.parse
        return {"ok": True, "svg": urllib.parse.quote(os.path.relpath(svg, ROOT).replace(os.sep, "/"))}

    @app.get("/api/moon/keep")
    async def moon_keep(star: str, d: str, on: int = 1, site: str = ""):
        """The Moon report's ☆: star (keep) or unstar an event of the current Moon list (kept ones stay in a fresh
        list), then the report again in the background (the page marks the row itself)."""
        from pysyzygos import config as cfg, lunar, db
        from pysyzygos.gui_common import PYSYZYGOS
        try:
            lunar.set_kept(os.path.join(ROOT, getattr(cfg, "results_db", db.DEFAULT)), star, d, on=bool(on),
                           csv_path=os.path.join(ROOT, lunar.CSV), site=site or None)
        except LookupError as ex:
            return {"ok": False, "msg": str(ex)}
        env = dict(os.environ, PYSYZYGOS_HOME=ROOT, PYTHONUNBUFFERED="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        env["PYTHONPATH"] = os.pathsep.join(x for x in (os.path.dirname(PKG), env.get("PYTHONPATH")) if x)
        p = await asyncio.create_subprocess_exec(*PYSYZYGOS, "report", lunar.CSV, "-o", lunar.HTML, "--layout", "moon",
                                                 cwd=ROOT, env=env, stdout=asyncio.subprocess.DEVNULL,
                                                 stderr=asyncio.subprocess.DEVNULL)
        await p.wait()
        return {"ok": True, "on": bool(on)}

    @app.get("/api/favorites/add")
    def favorites_add(tid: str, utc: str, site: str = ""):
        """Star a results row: the event of that row's site (a list can hold the same event at several sites:
        Automation), one favorite per event and site; its memo names the other sites of the list and their chance."""
        from pysyzygos import config as cfg, report, db
        con = db.connect(os.path.join(ROOT, getattr(cfg, "results_db", db.DEFAULT)))
        others = []
        try:                                                # any results list (asteroids, planets & moons)
            rec, run = db.find_event_run(con, tid, favorites.utc_id(utc), site=site.strip() or None)  # that prediction
            if rec is None:                                 # a time written another way: the newest of that minute
                rec, run = db.find_event_run(con, tid, utc[:16], site=site.strip() or None)
            if rec is not None and site.strip():
                others = db.other_sites(con, tid, rec.get("best_et"), rec.get("star", ""), site.strip())
        finally:
            con.close()
        if rec is None:                                     # an older log without the database
            rec, run = favorites.find_record(cfg.hits_output_cvs_file, tid, utc), report.read_last_run(cfg.hits_output_cvs_file)
        if rec is None:
            return {"ok": False, "msg": f"event {tid} {utc[:19]} not found in the results"}
        from pysyzygos import sbdb
        rec = {k: db._cell(v) for k, v in rec.items()}       # as a hit-log row ('' for none/NaN, as the export)
        ok, msg = favorites.add(rec, run, cfg.map_dir, sbdb=sbdb.get_full(tid, cfg.cache_path), others=others)
        if ok:
            favorites.backfill_timezones(geo.timezone)          # the new favorite's site time zone (once per site)
        favorites.write_page()
        base = favorites.key_of(tid, rec.get("best_utc") or utc)
        sk = favorites.site_keys()                              # the new favorite's key: the star button removes it
        u = favorites.utc_id(rec.get("best_utc") or utc)
        return {"ok": ok, "msg": msg, "key": sk.get(f"{base}|{site.strip()}|{u}") or sk.get(f"{base}|*|{u}", "")}

    # named filter sets of the report pages (report.filter_bar), shared by Results, Favorites, Planets & Moons
    @app.get("/api/filters")
    def filters_list():
        return {"ok": True, "sets": load_ui_state().get("filters") or {}}

    @app.get("/api/filters/save")
    def filters_save(name: str, spec: str):
        try:
            data = json.loads(spec)
            assert isinstance(data, dict)
        except (ValueError, AssertionError):
            return {"ok": False, "msg": "filter set not saved: not a filter"}
        name = name.strip()[:60]
        if not name:
            return {"ok": False, "msg": "filter set not saved: no name"}
        sets = dict(load_ui_state().get("filters") or {}, **{name: data})
        save_ui_state(filters=sets)
        return {"ok": True, "msg": f"filter set {name} saved"}

    @app.get("/api/filters/delete")
    def filters_delete(name: str):
        sets = dict(load_ui_state().get("filters") or {})
        sets.pop(name, None)
        save_ui_state(filters=sets)
        return {"ok": True, "msg": f"filter set {name} deleted"}

    DESKTOP_OFF = "server mode: KStars and Stellarium would be moved on the server, not on your computer"

    @app.get("/api/kstars/status")
    def kstars_status():
        ok, msg = (False, DESKTOP_OFF) if server_mode.MODE["server"] else kstars.available()
        return {"ok": ok, "msg": msg}

    @app.get("/api/stellarium/status")
    def stellarium_status():                                # no probe: the buttons stay a blind try in local mode
        return {"ok": not server_mode.MODE["server"], "msg": DESKTOP_OFF if server_mode.MODE["server"] else ""}

    @app.get("/api/kstars/show")
    def kstars_show(ra: float, dec: float, utc: str, fov: float = 2.0, lat: float = None, lon: float = None,
                    ele: float = 0.0, names: str = ""):
        if server_mode.MODE["server"]:
            return {"ok": False, "msg": DESKTOP_OFF}
        ok, msg = kstars.show(ra, dec, utc, fov, lat, lon, ele, set_location=KSTARS_OPT["set_location"],
                              names=[n for n in names.split("|") if n])
        return {"ok": ok, "msg": msg}

    @app.get("/api/stellarium/show")
    def stellarium_show(ra: float, dec: float, utc: str, fov: float = 2.0, lat: float = None, lon: float = None,
                        ele: float = 0.0, names: str = ""):
        if server_mode.MODE["server"]:
            return {"ok": False, "msg": DESKTOP_OFF}
        tz = site_timezone(lat, lon) if KSTARS_OPT["set_location"] and lat is not None and lon is not None else None
        ok, msg = stellarium.show(ra, dec, utc, fov, lat, lon, ele, set_location=KSTARS_OPT["set_location"], tz=tz,
                                  names=[n for n in names.split("|") if n])
        return {"ok": ok, "msg": msg}

    TZ_CACHE = {}

    def site_timezone(lat, lon):
        """IANA time zone at a site: from a favorite at the same place (looked up before), else Open-Meteo once."""
        key = (round(float(lat), 3), round(float(lon), 3))
        if key not in TZ_CACHE:
            tz = next((e["site"]["tz"] for e in favorites.load() if (e.get("site") or {}).get("tz")
                       and abs(float(e["site"].get("lat", 99)) - lat) < 1e-3
                       and abs(float(e["site"].get("lon", 999)) - lon) < 1e-3), None)
            tz = tz or geo.timezone(lat, lon)
            if not tz:
                return None                                  # offline: try again next time
            TZ_CACHE[key] = tz
        return TZ_CACHE[key]
    app.add_static_file(local_file=os.path.join(ROOT, "hits_report.html"), url_path="/out/hits_report.html",
                        strict=False, max_cache_age=0)
    app.add_static_file(local_file=os.path.join(ROOT, "bodies_report.html"), url_path="/out/bodies_report.html",
                        strict=False, max_cache_age=0)
    for name in ("earth_report.html", "observed_report.html",          # the Results tab's other sources
                 "bodies_earth_report.html",                           # Planets & Moons anywhere on Earth
                 "moon_report.html", "moon_earth_report.html",         # the Moon tab (at the site, anywhere on Earth)
                 "transits_report.html"):                              # Planets & Moons: transits of the Sun
        app.add_static_file(local_file=os.path.join(ROOT, name), url_path=f"/out/{name}", strict=False, max_cache_age=0)
    # always the decimal point: Firefox formats number fields by the page's language (German: "45,12345"), while the
    # values, logs and reports are Python's "45.12345". The page declares English before it is drawn, and every number
    # field carries lang="en" itself (so a browser translation or add-on cannot change it either)
    ui.add_head_html("<script>document.documentElement.lang = 'en';</script>", shared=True)
    ui.number.default_props("lang=en")
    ui.run(host=a.host, port=a.port, title="PySyzygos", favicon=os.path.join(PKG, "pysyzygos_logo.svg"),
           show=not (a.no_browser or server_mode.MODE["server"]), reload=False, reconnect_timeout=300, language="en-US")   # a busy or swapped-out browser keeps its page (5 min)


if __name__ in {"__main__", "__mp_main__"}:
    main()
