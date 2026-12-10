"""gui_moon.py - Moon tab: lunar occultations of stars at the site (lunar.py, experimental: no limb profile yet),
their own results list ('moon') and report.

Part of the GUI (gui.py builds the page): panel(pg) adds the tab's controls, handlers(pg) its functions, connect(pg)
the first fill; pg holds the page's elements and functions shared between the tabs. The tab's choices are kept in
gui_state (moon_*), so a page rebuilt after a long disconnect keeps them.
"""
import os, time

from nicegui import ui

from pysyzygos import lunar
from pysyzygos.gui_common import (PYSYZYGOS, load_ui_state, resizable_box, run_process, save_ui_state, stop_process,
                                  today_utc)
from pysyzygos.home import HOME as ROOT

KEYS = ("moon_days", "moon_gmax", "moon_bright_gmax", "moon_fresh", "moon_profile")


def panel(pg):
    """The Moon tab's controls (inside its ui.tab_panel)."""
    st = load_ui_state()
    with ui.tab_panel(pg.t_moon):
        # temporary (1.9.0): remove when the Moon work is complete (limb profile, grazes, planets)
        with ui.row().classes("w-full items-center gap-3 px-3 py-2 rounded bg-orange-100 border border-orange-300"):
            ui.label("Experimental").classes("font-semibold text-orange-800")
            ui.label("Work in progress. With the lunar limb profile installed (System "
                     "tab) the times follow the real limb (checked against IOTA's predictions: ~0.3 s); without it "
                     "the limb is a smooth sphere (~2 s), as always for planets and their moons. Results and layout "
                     "may still change.").classes("text-sm text-orange-800")
        ui.label("Lunar occultations of stars, and of planets and their moons, and solar eclipses at the selected site: when each star disappears behind the Moon's limb "
                 "(D) and reappears (R).").classes("text-sm text-slate-600")
        with ui.row().classes("items-end gap-4"):
            pg.m_start = ui.input("Start (UTC date)", value=today_utc()).props("type=date").classes("w-36")
            pg.m_days = ui.number("Days", value=st.get("moon_days", 30), min=1, max=400, step=1).classes("w-24")
            pg.m_gmax = ui.number("Dark limb: star G ≤", value=st.get("moon_gmax", lunar.DEFAULTS["moon_gmax"]),
                                  min=0, max=16, step=0.5).classes("w-40").tooltip(
                "Faintest star (Gaia G) listed at the Moon's dark limb")
            pg.m_bgmax = ui.number("Bright limb: star G ≤",
                                   value=st.get("moon_bright_gmax", lunar.DEFAULTS["moon_bright_gmax"]),
                                   min=-2, max=12, step=0.5).classes("w-40").tooltip(
                "Faintest star at the sunlit limb: its glare hides fainter stars")
            pg.m_mapg = ui.number("Maps for stars G ≤", value=st.get("moon_map_gmax", 6.0), min=-2, max=16,
                                  step=0.5).classes("w-40").tooltip(
                "A world visibility map (report: Map) for each observable event of a star at least this bright; "
                "about 5 s per map, so a high limit makes long runs slower")
            pg.m_grazes = ui.checkbox("Grazes within the site's reach", value=st.get("moon_grazes", False)).tooltip(
                "Also the grazing occultations whose limit line passes within the site's reach (Site tab, reach km), "
                "where the star is not covered at the site itself: their rows show the line's distance and direction "
                "and the nearest point; Graze… gives the diagram there")
            pg.m_stars = ui.checkbox("Stars", value=st.get("moon_stars", True)).tooltip(
                "Occultations of stars. Off: only planets, their moons and eclipses, as ticked (a few seconds per year searched; no "
                "star catalog needed); the grazes and the exact limb are for stars only")
            pg.m_planets = ui.checkbox("Planets and their moons", value=st.get("moon_planets", True)).tooltip(
                "Also occultations of the planets and their larger moons. They are disks: C1 first touch, C2 fully "
                "hidden, C3 first light, C4 last touch. The magnitude limits are the stars'; Venus and Jupiter are "
                "also listed by day. Smooth limb for now: times good to a few seconds")
            pg.m_eclipses = ui.checkbox("Solar eclipses", value=st.get("moon_eclipses", True)).tooltip(
                "Also solar eclipses with any part above the site's horizon: contacts, maximum, covered part of the Sun; "
                "the map shows the path of totality or annularity. The altitude and Sun limits of the Site tab do not "
                "apply. Never look at the Sun without a certified solar filter")
            pg.m_fresh = ui.checkbox("Start a fresh list", value=st.get("moon_fresh", True)).tooltip(
                "On: the run's events replace the list, except the starred (★ kept) ones, which stay until you "
                "unstar them. Off: the events are added to the list")
            pg.m_profile = ui.checkbox("Exact limb (LOLA profile)", value=st.get("moon_profile", True)).tooltip(
                "On: D and R on the real limb (mountains and valleys; System tab installs it; ~0.3 s from IOTA's "
                "predictions). Off: a smooth limb, faster for long windows (a year: ~30 s instead of ~2.5 min), "
                "times ~2 s less certain, no graze marks")
        pg.m_limits = ui.label().classes("text-xs text-slate-500")
        with ui.row():
            ui.button("Run", on_click=lambda: pg.run_moon()).props("color=primary")
            ui.button("Stop", on_click=lambda: stop_process(pg.log)).props(
                "outline color=negative").classes("pyo-stop-proc")
            ui.button("Rebuild report", on_click=lambda: pg.build_moon_report()).props("outline")
            ui.link("Open in a new tab", f"/out/{lunar.HTML}", new_tab=True).classes("self-center")
            ui.button("CSV", on_click=lambda: pg.moon_csv()).props("outline dense").tooltip(
                f"Download the Moon results list ({lunar.CSV}: every column)")
        ui.label("Stars from the local Gaia catalog and, for the brightest ones Gaia lacks or measures poorly "
                 "(Aldebaran, Spica, Antares, Regulus, ...), from Hipparcos (System tab). The Moon from JPL DE440. "
                 f"The results are their own list ({lunar.CSV}).").classes("text-xs text-slate-500")
        with resizable_box("moon", 60):
            pg.m_frame = ui.element("iframe").style("width: 100%; height: 100%; border: 0; display: block")


def handlers(pg):
    """The Moon tab's functions, as attributes of pg."""
    def moon_remember(*_):
        save_ui_state(moon_days=pg.m_days.value, moon_gmax=pg.m_gmax.value, moon_bright_gmax=pg.m_bgmax.value,
                      moon_fresh=bool(pg.m_fresh.value), moon_profile=bool(pg.m_profile.value),
                      moon_map_gmax=pg.m_mapg.value, moon_grazes=bool(pg.m_grazes.value), moon_planets=bool(pg.m_planets.value),
                      moon_stars=bool(pg.m_stars.value), moon_eclipses=bool(pg.m_eclipses.value))
        moon_limits()
    pg.moon_remember = moon_remember

    def moon_limits():
        """The site's limits the run uses (Moon altitude, Sun), from the Site tab."""
        s = pg.sites.get(pg.state["name"], {}) if getattr(pg, "sites", None) else {}
        pg.m_limits.text = (f"Site {pg.state['name']}: Moon altitude ≥ {s.get('min_alt', 10):g}°, Sun "
                            f"≤ {s.get('max_sun_alt', 0):g}° (Site tab); contacts outside these limits are "
                            "greyed, events with none observable are left out")
    pg.moon_limits = moon_limits

    async def run_moon():
        if not (pg.m_stars.value or pg.m_planets.value or pg.m_eclipses.value):
            ui.notify("Tick Stars, Planets and their moons, or Solar eclipses", type="warning")
            return
        if pg.m_stars.value and not pg.catalog_ok():
            return
        pg.ensure_saved()
        args = ["moon", "--start", str(pg.m_start.value), "--days", str(int(pg.m_days.value or 30)),
                "--gmax", str(float(pg.m_gmax.value)), "--bright-gmax", str(float(pg.m_bgmax.value))]
        if not pg.m_profile.value:
            args.append("--no-profile")
        if pg.m_grazes.value:
            args.append("--grazes")
        if pg.m_planets.value:
            args.append("--planets")
        if pg.m_eclipses.value:
            args.append("--eclipses")
        if not pg.m_stars.value:
            args.append("--no-stars")
        if pg.m_mapg.value is not None:
            args += ["--map-gmax", str(float(pg.m_mapg.value))]
        if pg.m_fresh.value:
            args.append("--fresh")

        async def done(rc):
            if rc == 0:
                await pg.build_moon_report()
        await run_process(PYSYZYGOS + args, pg.log, env_site=pg.state["name"], on_done=done,
                          env_catalog=pg.cat_sel.value)
    pg.run_moon = run_moon

    async def build_moon_report(rc=0):
        if not os.path.isfile(os.path.join(ROOT, lunar.CSV)) and not os.path.isfile(
                os.path.join(ROOT, lunar.CSV.replace(".csv", ".runs.jsonl"))):
            ui.notify("No Moon search yet", type="warning")
            return
        await run_process(PYSYZYGOS + ["report", lunar.CSV, "-o", lunar.HTML, "--layout", "moon"], pg.log)
        pg.m_frame.props(f"src=/out/{lunar.HTML}?t={int(time.time())}")
    pg.build_moon_report = build_moon_report

    def moon_csv():
        path = os.path.join(ROOT, lunar.CSV)
        if not os.path.isfile(path):
            ui.notify("No Moon events yet", type="warning")
            return
        ui.download(path, f"moon_{today_utc()}.csv")
    pg.moon_csv = moon_csv


def connect(pg):
    """Remember the choices; the last report in the frame."""
    for el in (pg.m_days, pg.m_gmax, pg.m_bgmax, pg.m_fresh, pg.m_profile, pg.m_mapg, pg.m_grazes, pg.m_planets, pg.m_stars, pg.m_eclipses):
        el.on_value_change(pg.moon_remember)
    pg.sel.on_value_change(lambda e: pg.moon_limits())
    pg.moon_limits()
    if os.path.isfile(os.path.join(ROOT, lunar.HTML)):
        pg.m_frame.props(f"src=/out/{lunar.HTML}?t={int(time.time())}")
