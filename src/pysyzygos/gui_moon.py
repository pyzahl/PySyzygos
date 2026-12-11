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
                     "tab) the times follow the real limb (checked against IOTA's predictions: ~0.3 s), for planets "
                     "and their moons too; without it the limb is a smooth sphere (~2 s). Results and layout "
                     "may still change.").classes("text-sm text-orange-800")
        ui.label("Lunar occultations of stars, and of planets and their moons, solar and lunar eclipses at the selected site: when each star disappears behind the Moon's limb "
                 "(D) and reappears (R).").classes("text-sm text-slate-600")
        with ui.row().classes("items-end gap-4"):
            pg.m_start = ui.input("Start (UTC date)", value=today_utc()).props("type=date").classes("w-36")
            pg.m_days = ui.number("Days", value=st.get("moon_days", 30), min=1, max=36525, step=1).classes("w-24").tooltip(
                "Up to 100 years (36525 days). Stars take about 2.5 minutes per year with the exact limb (30 s "
                "without), planets about 10 s per year, eclipses a few seconds; each world map 5-15 s more (30 years "
                "of planets and eclipses: about 12 minutes). Limited by the Earth orientation data (1962 to "
                "2126 with the long-term file); beyond a year ahead the clock times rest on the forecast of the Earth's "
                "rotation (a note in the report's Warnings)")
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
                "also listed by day. With the exact limb ticked the disk's edges meet the real limb (the RASC Handbook's "
                "center times within ~0.1 s median); else the smooth limb, a few seconds")
            pg.m_eclipses = ui.checkbox("Solar eclipses", value=st.get("moon_eclipses", True)).tooltip(
                "Also solar eclipses with any part above the site's horizon: contacts, maximum, covered part of the Sun; "
                "the map shows the path of totality or annularity. The altitude and Sun limits of the Site tab do not "
                "apply. Never look at the Sun without a certified solar filter")
            pg.m_leclipses = ui.checkbox("Lunar eclipses", value=st.get("moon_leclipses", True)).tooltip(
                "Also lunar eclipses with any part while the Moon is above the site's horizon: P1/P4 penumbra, U1/U4 "
                "umbra, U2/U3 totality, magnitudes (the shadow after Danjon, as NASA's canon); Shadow shows the "
                "Moon's path through the shadow, the map where the Moon is up")
            pg.m_fresh = ui.checkbox("Start a fresh list", value=st.get("moon_fresh", True)).tooltip(
                "On: the run's events replace the list, except the starred (★ kept) ones, which stay until you "
                "unstar them. Off: the events are added to the list")
            pg.m_profile = ui.checkbox("Exact limb (LOLA profile)", value=st.get("moon_profile", True)).tooltip(
                "On: D and R on the real limb (mountains and valleys; System tab installs it; ~0.3 s from IOTA's "
                "predictions). Off: a smooth limb, faster for long windows (a year: ~30 s instead of ~2.5 min), "
                "times ~2 s less certain, no graze marks")
        pg.m_limits = ui.label().classes("text-xs text-slate-500")
        with ui.row().classes("items-center gap-3"):
            pg.m_scope = ui.toggle({"site": "At the site", "earth": "Anywhere on Earth"},
                                   value=st.get("moon_scope", "site"),
                                   on_change=lambda e: (save_ui_state(moon_scope=e.value), pg.m_scope_changed())
                                   ).props("dense no-caps")
            pg.m_scope_note = ui.label().classes("text-xs text-slate-500")
        with ui.row():
            ui.button("Run", on_click=lambda: pg.run_moon()).props("color=primary")
            ui.button("Stop", on_click=lambda: stop_process(pg.log)).props(
                "outline color=negative").classes("pyo-stop-proc")
            ui.button("Rebuild report", on_click=lambda: pg.build_moon_report()).props("outline")
            pg.m_link = ui.link("Open in a new tab", f"/out/{lunar.HTML}", new_tab=True).classes("self-center")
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
                      moon_stars=bool(pg.m_stars.value), moon_eclipses=bool(pg.m_eclipses.value),
                      moon_leclipses=bool(pg.m_leclipses.value))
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
        if not (pg.m_stars.value or pg.m_planets.value or pg.m_eclipses.value or pg.m_leclipses.value):
            ui.notify("Tick Stars, Planets and their moons, Solar eclipses or Lunar eclipses", type="warning")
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
        if pg.m_leclipses.value:
            args.append("--lunar-eclipses")
        if not pg.m_stars.value:
            args.append("--no-stars")
        if pg.m_mapg.value is not None:
            args += ["--map-gmax", str(float(pg.m_mapg.value))]
        if pg.m_fresh.value:
            args.append("--fresh")
        if pg.m_scope.value == "earth":
            args.append("--earth")

        async def done(rc):
            if rc == 0:
                await pg.build_moon_report()
        await run_process(PYSYZYGOS + args, pg.log, env_site=pg.state["name"], on_done=done,
                          env_catalog=pg.cat_sel.value)
    pg.run_moon = run_moon

    def m_files():
        """(csv, html) of the chosen scope's list."""
        return (lunar.CSV_EARTH, lunar.HTML_EARTH) if pg.m_scope.value == "earth" else (lunar.CSV, lunar.HTML)

    async def build_moon_report(rc=0):
        csv_f, html_f = m_files()
        if not os.path.isfile(os.path.join(ROOT, csv_f)) and not os.path.isfile(
                os.path.join(ROOT, csv_f.replace(".csv", ".runs.jsonl"))):
            ui.notify("No Moon search " + ("anywhere on Earth " if csv_f != lunar.CSV else "") + "yet", type="warning")
            return
        await run_process(PYSYZYGOS + ["report", csv_f, "-o", html_f, "--layout", "moon"], pg.log)
        pg.m_frame.props(f"src=/out/{html_f}?t={int(time.time())}")
    pg.build_moon_report = build_moon_report

    def m_scope_changed():
        """At the site / anywhere on Earth: the note, the list's report in the frame."""
        earth = pg.m_scope.value == "earth"
        pg.m_scope_note.text = ("every event seen somewhere on Earth, each at its own point (where it is central; lunar "
                                "eclipses: the Moon overhead), no altitude or Sun limits; its own list. Keep the star "
                                "limits low (G 4-6): there are hundreds of fainter ones a day" if earth else
                                "events the selected site can observe (its limits)")
        csv_f, html_f = m_files()
        pg.m_link.props(f"href=/out/{html_f}")
        pg.m_grazes.set_enabled(not earth)
        if os.path.isfile(os.path.join(ROOT, html_f)):
            pg.m_frame.props(f"src=/out/{html_f}?t={int(time.time())}")
        else:
            pg.m_frame.props("src=about:blank")
    pg.m_scope_changed = m_scope_changed

    def moon_csv():
        csv_f, _ = m_files()
        path = os.path.join(ROOT, csv_f)
        if not os.path.isfile(path):
            ui.notify("No Moon events yet", type="warning")
            return
        ui.download(path, f"moon{'_earth' if csv_f != lunar.CSV else ''}_{today_utc()}.csv")
    pg.moon_csv = moon_csv


def connect(pg):
    """Remember the choices; the last report in the frame."""
    for el in (pg.m_days, pg.m_gmax, pg.m_bgmax, pg.m_fresh, pg.m_profile, pg.m_mapg, pg.m_grazes, pg.m_planets, pg.m_stars, pg.m_eclipses,
               pg.m_leclipses):
        el.on_value_change(pg.moon_remember)
    pg.sel.on_value_change(lambda e: pg.moon_limits())
    pg.moon_limits()
    pg.m_scope_changed()
