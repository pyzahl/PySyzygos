"""gui_bodies.py - Planets & Moons tab: planets and their moons as targets (bodies.py), their own results list and
report.

Part of the GUI (gui.py builds the page): panel(pg) adds the tab's controls, handlers(pg) its functions; pg holds the
page's elements and functions shared between the tabs.
"""
import json, os, time

from pysyzygos import exports
from pysyzygos.home import HOME as ROOT
from nicegui import ui
from pysyzygos.gui_common import (PYSYZYGOS, dist_args, load_ui_state, resizable_box, run_process, save_ui_state,
                                  stop_process, today_utc)

# results of the two scopes: at the site (list 'bodies') and anywhere on Earth (list 'bodies_earth')
LISTS = {"site": dict(lst="bodies", csv="bodies_log.csv", html="bodies_report.html"),
         "earth": dict(lst="bodies_earth", csv="bodies_earth_log.csv", html="bodies_earth_report.html")}


def panel(pg):
    """The bodies tab's controls (inside its ui.tab_panel)."""
    with ui.tab_panel(pg.t_bod):
        pg.site_note_b = ui.label().classes("text-sm text-slate-600")
        from pysyzygos import bodies as bodies_mod
        pg.bodies_mod = bodies_mod
        pg.b_checks, pg.b_small = {}, {}
        with ui.row().classes("items-start gap-6"):
            for grp in pg.bodies_mod.GROUPS:
                major, small = pg.bodies_mod.featured(grp)
                with ui.column().classes("gap-0"):
                    ui.label(f"{grp.capitalize()} system").classes("font-semibold")
                    for t in major:
                        kind = pg.bodies_mod.kind(t)
                        pg.b_checks[t] = ui.checkbox(f"{pg.bodies_mod.name(t)}" + (f" ({kind})" if kind != "moon" else ""),
                                                     value=(grp == "jupiter")).props("dense")
                    if small:
                        pg.b_small[grp] = ui.checkbox(f"smaller moons ({len(small)})", value=False).props(
                            "dense").tooltip(", ".join(pg.bodies_mod.name(t) for t in small[:40])
                                             + (" ..." if len(small) > 40 else "")
                                             + ": like small asteroids (faint, narrow paths, less certain orbits)")
        with ui.row().classes("items-end gap-4"):
            pg.b_start = ui.input("Start (UTC date)", value=today_utc()).props("type=date").classes("w-36")
            pg.b_days = ui.number("Days", value=30, min=1, step=1).classes("w-28")
            pg.b_mag = ui.number("Star G limit", step=0.1, min=6, max=21).classes("w-28").tooltip(
                "Faintest star (Gaia G) searched. Default: from the site's telescope (aperture, detection frames, longest "
                "exposure, MagAdjust; Site tab), capped at the catalog's limit; change it for one run. "
                "Planets have no drop limit (any star they cover disappears); moons also need the min. drop")
            ui.button("↺", on_click=lambda: pg.mag_reset("bodies")).props("flat dense").tooltip(
                "Back to the site's default star limit")
            pg.b_drop = ui.number("Moons: min. drop (mag)", value=getattr(pg.config, "min_mag_drop", 0.1),
                                  step=0.05).classes("w-36").tooltip(
                "Moons are bright (about mag 5 for Jupiter's): only bright stars give a measurable drop")
            pg.b_fresh = ui.checkbox("Start a fresh list", value=True)
        pg.b_mag_note = ui.label().classes("text-xs text-slate-500")
        with ui.row().classes("items-center gap-3"):
            pg.b_scope = ui.toggle({"site": "At the site", "earth": "Anywhere on Earth"},
                                   value=load_ui_state().get("bodies_scope", "site"),
                                   on_change=lambda e: (save_ui_state(bodies_scope=e.value),
                                                      pg.b_scope_changed())).props("dense no-caps")
            pg.b_scope_note = ui.label().classes("text-xs text-slate-500")
        with ui.row():
            ui.button("Run", on_click=lambda: pg.run_bodies()).props("color=primary")
            ui.button("Stop", on_click=lambda: stop_process(pg.log)).props("outline color=negative").classes("pyo-stop-proc")
            ui.button("Rebuild report", on_click=lambda: pg.build_bodies_report()).props("outline")
            pg.b_link = ui.link("Open in a new tab", "/out/bodies_report.html", new_tab=True).classes("self-center")
            ui.button("CSV", on_click=lambda: pg.bodies_csv()).props("outline dense").tooltip(
                "Download the events the table shows (its filter and sort order), with disappearance and reappearance times."
                " Columns: csv_exports.py in the data folder (default: as the table shows them; any log column can be added)")
        ui.label("Disappearance (D) and reappearance (R) at your site (anywhere on Earth: at the event's center-line "
                 "point), from JPL Horizons positions (a small kernel per window). The results are their own lists "
                 "(bodies_log.csv; anywhere on Earth: bodies_earth_log.csv), apart from the asteroid "
                 "search.").classes("text-xs text-slate-500")
        with resizable_box("bodies", 60):
            pg.b_frame = ui.element("iframe").style("width: 100%; height: 100%; border: 0; display: block")
        st = load_ui_state()
        with ui.expansion("Transits of the Sun (Mercury, Venus; from a site on Mars: Phobos, Deimos)", icon="wb_sunny",
                          value=bool(st.get("transit_open", False)),
                          on_value_change=lambda e: save_ui_state(transit_open=bool(e.value))).classes("w-full"):
            ui.label("A daytime search: Mercury or Venus as a black dot crossing the Sun, at the selected site (C1, C2 on "
                     "the disk, C3, C4 off it; the geocentric times of published tables on hover). Only a few per "
                     "century: search decades. Never look at the Sun without a certified solar filter, also in front "
                     "of optics.").classes("text-sm text-slate-600")
            with ui.row().classes("items-end gap-4"):
                pg.tr_start = ui.input("Start (UTC date)", value=today_utc()).props("type=date").classes("w-36")
                pg.tr_years = ui.number("Years", value=st.get("transit_years", 50), min=1, max=500, step=1).classes(
                    "w-24").tooltip("Limited by the Earth orientation data (1962 to 2126 with the long-term file); "
                                    "beyond a year ahead the clock times rest on the forecast of the Earth's rotation").on_value_change(lambda e: save_ui_state(transit_years=e.value))
                pg.tr_scope = ui.toggle({"site": "At the site", "earth": "Anywhere on Earth"},
                                        value=st.get("transit_scope", "site"),
                                        on_change=lambda e: save_ui_state(transit_scope=e.value)).props("dense no-caps")
                pg.tr_all = ui.checkbox("Also not seen from the site", value=False).tooltip(
                    "Also the transits that happen while the Sun is below the site's horizon (at the site)")
                ui.button("Search transits", on_click=lambda: pg.run_transits()).props("color=primary")
                ui.link("Open in a new tab", "/out/transits_report.html", new_tab=True).classes("self-center")
            with resizable_box("transits", 40):
                pg.tr_frame = ui.element("iframe").style("width: 100%; height: 100%; border: 0; display: block")


def handlers(pg):
    """The bodies tab's functions and state, as attributes of pg."""
    async def run_bodies():
        """Planets & Moons tab: search the ticked bodies (their own results list), then show their report."""
        if not pg.catalog_ok():
            return
        targets = [t for t, c in pg.b_checks.items() if c.value]
        for grp, c in pg.b_small.items():                  # a system's smaller moons, all at once
            if c.value:
                targets += pg.bodies_mod.featured(grp)[1]
        if not targets:
            ui.notify("Tick at least one body", type="warning")
            return
        pg.ensure_saved()
        earth = pg.b_scope.value == "earth"
        li = LISTS["earth" if earth else "site"]
        over = dict(ct=f"{pg.b_start.value}T00:00:00", days=int(pg.b_days.value), targets=targets, targets_source="list",
                    results_list=li["lst"], hits_output_cvs_file=li["csv"],
                    results_new_series=bool(pg.b_fresh.value),
                    min_mag_drop=float(pg.b_drop.value), gaia_online_check=False,
                    **({"MAG_MIN": float(pg.b_mag.value)} if pg.b_mag.value else {}))
        if earth:                                          # every event whose shadow touches the Earth (as the Search tab)
            over.update(search_scope="earth", max_shadow_dist=0.0)

        async def done(rc):
            if rc == 0:
                await pg.build_bodies_report()
        await run_process(PYSYZYGOS + ["run", "search", json.dumps(over)], pg.log,
                          env_site=pg.state["name"], on_done=done, env_catalog=pg.cat_sel.value)
    pg.run_bodies = run_bodies

    def b_list():
        return LISTS["earth" if pg.b_scope.value == "earth" else "site"]

    async def build_bodies_report(rc=0):
        li = b_list()
        if not os.path.isfile(os.path.join(ROOT, li["csv"])) and not os.path.isfile(
                os.path.join(ROOT, li["csv"].replace(".csv", ".runs.jsonl"))):
            ui.notify("No planet or moon search " + ("anywhere on Earth " if li["lst"] != "bodies" else "") + "yet",
                      type="warning")
            return
        await run_process(PYSYZYGOS + ["report", li["csv"], "-o", li["html"], "--layout", "bodies"]
                          + dist_args(),
                          pg.log)
        pg.b_frame.props(f"src=/out/{li['html']}?t={int(time.time())}")
    pg.build_bodies_report = build_bodies_report

    def b_scope_changed():
        """At the site / anywhere on Earth: the note, the list's report in the frame, remembered."""
        earth = pg.b_scope.value == "earth"
        pg.b_scope_note.text = ("every event whose shadow touches the Earth, by day or night: no site, Sun, altitude "
                                "or reach limits; D/R and altitudes at the event's center-line point (its own results "
                                "list)" if earth else "events the selected site can observe (its limits and reach)")
        li = b_list()
        pg.b_link.props(f"href=/out/{li['html']}")
        if os.path.isfile(os.path.join(ROOT, li["html"])):
            pg.b_frame.props(f"src=/out/{li['html']}?t={int(time.time())}")
        else:
            pg.b_frame.props("src=about:blank")
    pg.b_scope_changed = b_scope_changed

    async def bodies_csv():
        li = b_list()
        path = os.path.join(ROOT, li["csv"])
        if not os.path.isfile(path):
            ui.notify("No planet or moon events yet", type="warning")
            return
        keys = await pg.shown_keys(pg.b_frame)
        shown = exports.only_shown(exports.results_rows(pg.results_db(), li["lst"]), keys)
        if keys is not None and not shown:
            ui.notify("No events shown (the filter hides them all): nothing to export", type="warning")
            return
        pg.download_csv("bodies", shown, f"bodies{'_earth' if li['lst'] != 'bodies' else ''}_{today_utc()}.csv")
    pg.bodies_csv = bodies_csv

    async def run_transits():
        """Transits of Mercury and Venus at the site (pysyzygos transits: a fresh list each time), then the report."""
        pg.ensure_saved()
        args = ["transits", "--start", str(pg.tr_start.value), "--years", str(int(pg.tr_years.value or 50))]
        on_mars = (pg.sites.get(pg.state.get("name")) or {}).get("body") == "mars"   # mars.py: Phobos and Deimos
        if pg.tr_scope.value == "earth" and on_mars:
            ui.notify("The site is on Mars: 'Anywhere on Earth' does not apply; searching at the site", type="warning")
        if pg.tr_scope.value == "earth" and not on_mars:
            args.append("--earth")
        elif pg.tr_all.value:
            args.append("--all")

        async def done(rc):
            if rc == 0:
                await run_process(PYSYZYGOS + ["report", "transits_log.csv", "-o", "transits_report.html"], pg.log)
                pg.tr_frame.props(f"src=/out/transits_report.html?t={int(time.time())}")
        await run_process(PYSYZYGOS + args, pg.log, env_site=pg.state["name"], on_done=done)
    pg.run_transits = run_transits


def connect(pg):
    """First fill: the scope's note and its list's last report (run after all tabs' handlers)."""
    pg.b_scope_changed()
    if os.path.isfile(os.path.join(ROOT, "transits_report.html")):
        pg.tr_frame.props(f"src=/out/transits_report.html?t={int(time.time())}")
