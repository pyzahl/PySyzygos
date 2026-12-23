"""gui_pick.py - Pick tab: the event finder over all asteroids for the selected site and window, the saved picks and the
pre-screens (build, download shared ones, delete).

Part of the GUI (gui.py builds the page): panel(pg) adds the tab's controls, handlers(pg) its functions, connect(pg)
wires them up; pg holds the page's elements and functions shared between the tabs.
"""
import csv, datetime as dt, os

from pysyzygos import exports, sigmatable
from pysyzygos.home import HOME as ROOT
from nicegui import background_tasks, run, ui
from pysyzygos.gui_common import (
    PRE_FIXED, PYSYZYGOS, SUPPLEMENT, _day_et, load_ui_state, prescreen_regions, resizable_box, run_process, save_ui_state,
    sigma_button, sigma_needed, stop_process, today_utc)


DOWNLOAD_MARGIN_DAYS = 7          # Download shared: days beyond the pick's window (later picks still fit)


def panel(pg):
    """The pick tab's controls (inside its ui.tab_panel)."""
    with ui.tab_panel(pg.t_pick):
        pg.site_note_p = ui.label().classes("text-sm text-slate-600")
        with ui.row().classes("items-end gap-4"):
            pg.p_start = ui.input("Start (UTC date)", value=today_utc()).props("type=date").classes("w-36")
            pg.p_days = ui.number("Days", value=pg.config.days, min=1, step=1).classes("w-28")
            pg.p_mag = ui.number("Star G limit", step=0.1, min=6, max=21).classes("w-28").tooltip(
                "Faintest star (Gaia G) searched. Default: from the site's telescope (aperture, detection "
                "frames, longest exposure, MagAdjust; Site tab), capped at the catalog's limit; change it for one "
                "pick run. Above G 15 the first pick builds a deeper star index once (a few minutes)")
            ui.button("↺", on_click=lambda: pg.mag_reset("pick")).props("flat dense").tooltip(
                "Back to the site's default star limit")
            pg.p_hmax = ui.number("H below", value=getattr(pg.config, "pick_hmax", 17.0), step=0.5).classes(
                "w-28").tooltip(
                "Only asteroids with H below this are screened (fainter H = smaller asteroids; more asteroids "
                "take longer). An asteroid with a larger H is never found by the pick, but the search finds it if "
                "you enter its number")
            pg.p_all = ui.checkbox("All numbered (slow)")
            pg.p_top = ui.number("Targets (top)", value=200, min=1, step=50).classes("w-28").tooltip(
                "How many asteroids (of the best events, by Rank by) the search computes. 200 by default, ranked by "
                "highest chance: the events most likely to cover the site come first, so 200 hold nearly all of them "
                "(400 by brightest star until 1.10.2: bright-star events are often far from the site). The search is "
                "cheap per asteroid; set it to the pick's number of asteroids to search them all")
            pg.p_workers = ui.number("Workers", value=max(1, (os.cpu_count() or 2) // 2), min=1, step=1).classes(
                "w-28")
            from pysyzygos.picks import SORT_NAMES
            pg.p_sort = ui.select(dict(SORT_NAMES), value="chance", label="Rank by").classes("w-44").tooltip(
                "Which asteroids make the target list (the best 'Targets (top)'), each by its best event: brightest "
                "star, date, observability margin, magnitude drop (largest), longest duration, highest star, highest "
                "chance (the shadow covering the site: the pick's rough estimate from the miss distance, the nominal "
                "size and a typical path uncertainty; the search gives the exact one)")
            pg.p_pre = ui.select(dict(PRE_FIXED), value="auto", label="Asteroids").classes("w-80").tooltip(
                "auto: if a pre-screen fits (its region holds the site, its window this pick's window, its limits "
                "are as loose), only its asteroids are screened: the same events, much faster; else all. "
                "all: every asteroid, for any place and time (slower, no pre-screen needed). "
                "Or one pre-screen by name (listed if it fits)")
            pg.p_bright = ui.checkbox("Bright-star pass", value=bool(load_ui_state().get("pick_bright", True))).tooltip(
                "With a pre-screen built without the brightest stars (Aldebaran, Antares, Regulus, ... from "
                "Hipparcos/USNO, which Gaia lacks or measures poorly): a second pass for them over all asteroids the "
                "pre-screen left out. Rare events; about 2 minutes for a 20-day pick. A full screen ('all') and "
                "newer pre-screens include them anyway")
            pg.p_bright.on_value_change(lambda e: save_ui_state(pick_bright=bool(e.value)))
        pg.p_mag_note = ui.label().classes("text-xs text-slate-500")
        # asteroid groups by JPL's orbit class: ticked = screened (picks.GROUPS); remembered (gui_state pick_groups);
        # first start: all but the main belt (user's choice 2026-11-21: a fast pick of the rarer groups; the CLI pick
        # still screens all groups without --groups); a semi-major-axis range, inside or (exclude) outside; the bands
        # table fills the range
        from pysyzygos.picks import GROUP_NAMES
        st = load_ui_state()
        saved = set(st.get("pick_groups") or (set(GROUP_NAMES) - {"main"}))
        with ui.column().classes("w-full gap-1 border rounded p-3"):
            ui.label("Which asteroids to screen").classes("font-semibold text-sm")
            ui.label("By JPL's orbit class (ticked = screened): Main belt = MBA, IMB (with the Hungarias) and OMB (with "
                     "the Hildas); NEO = Apollo, Amor, Aten, Atira; Everything else = Centaurs and the rest. Unticking "
                     "the main belt leaves ~25,000 of ~900,000 numbered asteroids (~15,000 below H 17): the high-value "
                     "targets in seconds, also with faint stars (raise the Star G limit up to the catalog's). Most NEOs "
                     "are smaller than H 17: raise 'H below' for them. The semi-major axis a narrows the choice "
                     "further, inside the range or (exclude) outside it; empty fields: no limit. Click a band below to "
                     "use its range.").classes("text-xs text-slate-600")
            au = lambda x: f"{x:.2f}".rstrip("0").rstrip(".") + (".0" if x == int(x) else "")    # 2.0, 1.78
            bands = [("Hungarias", 1.78, 2.0), ("Inner main belt", 2.0, 2.5), ("Middle main belt", 2.5, 2.82),
                     ("Outer main belt", 2.82, 3.3), ("Cybeles", 3.3, 3.7), ("Hildas", 3.7, 4.2),
                     ("Jupiter Trojans", 5.0, 5.4)]
            pg.p_bands = ui.table(columns=[dict(name="band", label="Band", field="band", align="left"),
                                           dict(name="a", label="a (AU)", field="a", align="left")],
                                  rows=[dict(band=b, a=f"{au(lo)} - {au(hi)}", lo=lo, hi=hi) for b, lo, hi in bands],
                                  row_key="band").props("dense flat").classes("text-xs w-96")
            pg.p_bands.on("rowClick", lambda e: pg.band_pick(e.args[1]))
            ui.label("A guide: families are better defined with e and i too.").classes("text-xs text-slate-500")
            with ui.row().classes("items-center gap-3"):
                ui.label("Asteroid groups:").classes("text-sm text-slate-600")
                pg.p_groups = {k: ui.checkbox(n, value=k in saved, on_change=lambda e: pg.groups_changed()).props("dense")
                               for k, n in GROUP_NAMES.items()}
                pg.p_moons = ui.checkbox("only with moons", value=bool(st.get("pick_moons")),
                                         on_change=lambda e: pg.groups_changed()).props("dense color=cyan").tooltip(
                    "Of the ticked groups, only asteroids with a known or suspected moon: JPL's satellite count, "
                    "Johnston's list, satellites seen in occultations, and every Gaia DR4 candidate (wobble only "
                    "too). The events then carry '+moon' or '+moon?'")
            with ui.row().classes("items-center gap-3"):
                ui.label("Semi-major axis:").classes("text-sm text-slate-600")
                pg.p_aexcl = ui.checkbox("exclude this range", value=bool(st.get("pick_a_exclude")),
                                         on_change=lambda e: pg.groups_changed()).props("dense")
                pg.p_amin = ui.number("a from (AU)", value=st.get("pick_a_min"), step=0.1, min=0).classes("w-28").props(
                    "dense clearable")
                pg.p_amax = ui.number("a to (AU)", value=st.get("pick_a_max"), step=0.1, min=0).classes("w-28").props(
                    "dense clearable")
                for el in (pg.p_amin, pg.p_amax):
                    el.on_value_change(lambda e: pg.groups_changed())
            pg.p_count = ui.label("").classes("text-sm font-semibold text-slate-700")
        with ui.row().classes("items-center"):
            ui.button("Run pick", on_click=lambda: pg.run_pick()).props("color=primary")
            ui.button("Stop", on_click=lambda: stop_process(pg.log)).props("outline color=negative").classes("pyo-stop-proc")
            pg.pre_info = ui.label().classes("text-sm text-slate-600")
        with ui.expansion("Pre-screens: build once for a region and window, then picks there are fast",
                          icon="speed").classes("w-full border rounded"):
            ui.label("A pick screens every asteroid (~465k) against the stars for your site, which takes many "
                     "minutes for a few weeks. A pre-screen does the site-independent part once for a region and a "
                     "window (about 1-2 hours for 20 days, 4 workers) and keeps only the asteroids with possible "
                     "events there; every later pick of a site inside that region and window ('Asteroids: auto') "
                     "then screens only those (a pick then takes seconds). Build it for the next weeks, around all your "
                     "sites, or for the whole Earth (same build time, bigger file: any site, also later ones); "
                     "rebuild after a few weeks (orbits are those of the build day). Uses the H limit, the asteroid selection (groups, a range: a much smaller "
                     "pre-screen, used only by picks inside that selection) and workers above; star limit "
                     "at least G 16; loose limits (reach 200 km, Sun below 0, star above 0). Stop saves; the same "
                     "build again resumes.").classes("text-sm text-slate-600")
            with ui.row().classes("items-end gap-4"):
                pg.ps_start = ui.input("Start (UTC date)", value=today_utc()).props("type=date").classes("w-36")
                pg.ps_days = ui.number("Days", value=30, min=1, step=1).classes("w-24")
                pg.ps_where = ui.select(prescreen_regions(), value="sites", label="Region").classes(
                    "w-60").tooltip(
                    "Around this site / all my sites: a box this many km around them (Box). A named region: its "
                    "lat/lon box (Box not used). Whole Earth stores the shadow's path of every event (~1 GB per "
                    "month at G 16, less with a brighter star limit), so a pick at any site tests it in seconds; "
                    "command line: 'pysyzygos prescreen extract' cuts a region file from it")
                pg.ps_km = ui.number("Box (km)", value=300, min=50, step=50).classes("w-28").tooltip(
                    "The region is a latitude/longitude box (a rectangle on the map, not a circle): this many km "
                    "north, south, east and west of the site (around all sites: of every site, at least this "
                    "far everywhere). Around one site the poleward edge is a little narrower in km (about 465 of "
                    "500 km at 41 N). Events count if the shadow path comes within the asteroid's radius + 200 km "
                    "(reach) of the box, so the effective region is the box widened by 200 km or more")
                pg.ps_reach = ui.number("Reach / edge (km)", value=200, min=0, step=100).classes("w-36").tooltip(
                    "Whole Earth: how far beyond the Earth's edge (and the day/night line) an event is still kept, "
                    "any pick reach then fits; 200 km by default, e.g. 1000 to keep main-belt events whose path "
                    "misses the Earth but whose n-sigma band still reaches a site (ABOUT 2.7.1; ~1.5 % more events "
                    "per 100 km). Region: the largest reach a pick will use. Asteroids outside the main belt get "
                    "their own wide margin anyway")
                pg.ps_where.on_value_change(lambda e: pg.ps_km.set_visibility(e.value in ("site", "sites")))
                pg.ps_fresh = ui.checkbox("Start over").tooltip(
                    "Discard a stopped build of the same name and window instead of resuming it (needed when "
                    "the build format changed after an update)")
                ui.button("Build pre-screen", on_click=lambda: pg.run_prescreen()).props("outline")
                ui.button("Delete selected", on_click=lambda: pg.delete_prescreens()).props(
                    "flat dense color=negative")
                ui.button("Keep in slices", on_click=lambda: pg.slice_prescreen()).props("outline dense").tooltip(
                    "Cut the selected whole-Earth pre-screen into G/H slices here (G <= 13, 13-14, 14-15, 15-16; "
                    "H < 17 and above). A pick then reads only the slices it needs: at G 15 about a fifth of the "
                    "file, much less memory and time. Afterwards the merged file can be deleted")
                ui.button("Download shared", on_click=lambda: pg.prescreen_shared()).props("outline dense").tooltip(
                    "Whole-Earth pre-screens shared on the mirror (built by other users of PySyzygos): list them "
                    "and download one instead of building it (any site). Sliced ones: only the days, stars (G limit) "
                    "and asteroids (H) of this tab's pick are downloaded")
            ps_cols = [dict(name=k, label=lbl, field=k, sortable=True, align="left") for k, lbl in
                       (("name", "Name"), ("window", "Window"), ("region", "Region"), ("sites", "Sites inside"),
                        ("limits", "For picks up to"), ("found", "Asteroids / events"), ("age", "Built"), ("fits", "This pick"))]
            pg.ps_table = ui.table(columns=ps_cols, rows=[], row_key="path", selection="multiple").classes(
                "w-full").props("flat dense")
            ui.label("'For picks up to': a pre-screen keeps every event a pick with these or stricter limits can "
                     "find (fainter stars, a larger reach or H would need events it left out). Reach is the "
                     "observer's travel distance across the shadow path; a whole-Earth pre-screen has no region, "
                     "only these limits. 'This pick' says why one does not fit.").classes("text-xs text-slate-500")
        with ui.row().classes("w-full items-center gap-4"):
            pg.p_saved = ui.select({}, label="Saved picks of this site").classes("w-96")
            ui.button("Use for search", on_click=lambda: pg.use_saved()).props("outline").tooltip(
                "Set the search window to this pick's window and go to the Search tab")
            ui.button("Rebuild target list", on_click=lambda: pg.retarget()).props("outline").tooltip(
                "A new target list for this saved pick from its events, without picking again: the best 'Targets "
                "(top)' asteroids ranked by 'Rank by' (above). The line below says how many asteroids the pick has: "
                "set Targets (top) to that number to search them all. Searches with this pick then use the new list")
            ui.button("Add to target list", on_click=lambda: pg.retarget(merge=True)).props("outline").tooltip(
                "Keep this pick's target list and add the best 'Targets (top)' asteroids by 'Rank by' that are not "
                "in it yet (at the end, no duplicates). Build a list from several preferences: e.g. Rebuild with the "
                "top 200 by brightest star, then Add the top 100 by longest duration and the top 100 by highest star")
            ui.button("Reload", on_click=lambda: pg.load_pick()).props("flat dense")
            ui.button("CSV", on_click=lambda: pg.pick_csv()).props("outline dense").tooltip(
                "Download the selected pick's events as a CSV table."
                " Columns: csv_exports.py in the data folder (default: as the table shows them; any log column can be added)")
        pg.pick_info = ui.label().classes("text-sm text-slate-600 w-full")
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
            pg.pick_warn = ui.label().classes("text-sm grow font-semibold").style("color:#ea580c")   # fallbacks
            pg.pick_sigma = sigma_button(pg)
        pg.targets_info = ui.label().classes("text-sm text-slate-600 w-full")
        cols = [dict(name=k, label=lbl, field=k, sortable=True, align="left") for k, lbl in PICK_COLS]
        pg.PICK_COLS = cols
        with resizable_box("pick", 55, scroll=True):                # drag the corner to resize (remembered)
            pg.p_table = ui.table(columns=cols, rows=[], row_key="key", pagination=0).classes("w-full").props(
                "flat dense")
            pg.p_table.add_slot("body-cell-tesscut", r'''<q-td :props="props"><a v-if="props.value" :href="props.value"
                target="_blank" title="MAST TESScut: a 15 x 15 pixel cutout of the sector's images (zip of FITS)">cutout</a>
                </q-td>''')


PICK_COLS = (("target", "Target"), ("number", "#"), ("name", "Asteroid"), ("H", "H"), ("utc", "UT"),
             ("star_mag", "G"), ("drop", "Drop"), ("dur_s", "Dur (s)"), ("mag_margin", "Margin"),
             ("miss_km", "Miss (km)"), ("star_alt", "Alt"), ("chance", "Chance"))
# an archive pick (spacecams.py: events a space camera may have recorded): no altitude, no ground margin; where and when
ARCHIVE_COLS = (("target", "Target"), ("number", "#"), ("name", "Asteroid"), ("H", "H"), ("utc", "UT"),
                ("star_mag", "G"), ("drop", "Drop"), ("chord_s", "Chord (s)"), ("miss_km", "Miss (km)"),
                ("chance", "Chance"), ("cam", "Sector/cam/CCD"), ("ffi_offset_s", "s into image"),
                ("exposure_s", "Image (s)"), ("dip_pct", "Dip ≤ %"), ("momentum_dump", "Dump"), ("tesscut", "TESScut"))


def handlers(pg):
    """The pick tab's functions and state, as attributes of pg."""
    def show_saved(*_):
        """Pick tab: show the events of the selected saved pick."""
        p = next((p for p in pg.saved_list if p["py"] == pg.p_saved.value), None)
        rows = []
        if p is None:
            pg.pick_info.text = f"No saved pick for site {pg.state['name']} yet: run a pick."
            pg.pick_warn.text = ""
            pg.pick_sigma.set_visibility(False)
            pg.targets_info.text = ""
        else:
            if os.path.isfile(p["csv"]):
                with open(p["csv"]) as f:
                    rows = list(csv.DictReader(f))
            rows = [dict(exports.pick_shown(r, p["targets"]), key=f"{r.get('number')}_{r.get('utc')}") for r in rows]
        archive = any(r.get("camera") not in (None, "") for r in rows)        # an archive pick: its own columns
        cols = ARCHIVE_COLS if archive else PICK_COLS
        want = [dict(name=k, label=lbl, field=k, sortable=True, align="left") for k, lbl in cols]
        if [c["name"] for c in pg.p_table.columns] != [c["name"] for c in want]:
            pg.p_table.columns = want
            n_ast = len({r.get("number") for r in rows})
            pg.pick_info.text = f"{pg.picks.describe(p)}: {len(rows)} events of {n_ast} asteroids ({p['csv']})"
            pg.pick_warn.text = pg.picks.warnings_text(p)
            pg.pick_sigma.set_visibility(sigma_needed(p))
            pg.targets_info.text = ("Targets: " + ", ".join(p["targets"][:60]) + (" ..." if len(p["targets"]) > 60 else ""))
        pg.p_table.rows = rows
        return len(rows)
    pg.show_saved = show_saved

    def load_pick(select=None):
        """Fill the list of saved picks of the selected site (newest window first) and show one. Returns #events."""
        pg.saved_list[:] = pg.picks.list_for(pg.state["name"], pg.picks_dir)
        pg.p_saved.options = {p["py"]: f"{p['start']} + {p['days']:g} d · {len(p['targets'])} targets · picked "
                                       f"{p['picked'][:16].replace('T', ' ') or '?'}" for p in pg.saved_list}
        pg.p_saved.update()
        keep = select or pg.p_saved.value
        pg.p_saved.value = keep if keep in pg.p_saved.options else (pg.saved_list[0]["py"] if pg.saved_list else None)
        n = pg.show_saved()
        pg.saved_info()
        return n
    pg.load_pick = load_pick

    def prescreen_options(*_):
        """Pick tab: the Asteroids choices (auto, all, the pre-screens that fit this site and window), the line saying
        what the pick will screen, and the pre-screens table."""
        from pysyzygos import prescreen as PS
        opts, rows, fit = dict(PRE_FIXED), [], []
        s = pg.sites.get(pg.state["name"], {})
        try:
            t0 = _day_et(pg.p_start.value)
            t1 = t0 + float(pg.p_days.value or 1) * 86400
            want = dict(cam_limit=float(pg.p_mag.value or 0), hmax=None if pg.p_all.value else float(pg.p_hmax.value or 17),
                        hmax_all=bool(pg.p_all.value), selection=pg.selection_now(),
                        supplement=bool(SUPPLEMENT["on"] and pg.cat_sel.value
                                        and pg.gaia_local.has_supplement(os.path.join(ROOT, pg.cat_sel.value))))
            files = PS.list_files(os.path.join(ROOT, PS.DIR))
        except Exception:
            files, t0, t1, want = [], 0, 0, {}
        for path, m in files:
            m = dict(m, et0=_day_et(m["start"]), et1=_day_et(m["start"]) + m["days"] * 86400)
            bad = PS.check(m, t0, t1, s.get("lat", 0), s.get("lon", 0), want) if s.get("lat") is not None else ["no site"]
            if not bad:
                opts[path] = "pre-screen " + PS.describe(path, m)
                fit.append((m.get("built", ""), path, m))
            reg = m.get("region")
            inside = ["all (site test)"] if not reg else \
                [n for n, v in pg.sites.items() if "lat" in v and PS.contains(m, v["lat"], v["lon"])]
            try:
                n_ev, n_ast = PS.counts(path)
            except Exception:
                n_ev = n_ast = "?"
            age = PS.age_days(m)
            rows.append(dict(path=path, name=m.get("name", "?"),
                             window=f"{m['start']} + {m['days']:g} d",
                             region="whole Earth" if not reg else f"lat {reg['lat_min']:.0f}..{reg['lat_max']:.0f}, "
                                                                  f"lon {reg['lon_min']:.0f}..{reg['lon_max']:.0f}",
                             sites=", ".join(inside) or "-",
                             limits=f"G \u2264 {m['cam_limit']:g}, "
                                    + ("all H" if m.get("hmax") is None else f"H < {m['hmax']:g}")
                                    + (f", reach \u2264 {m['reach_km']:g} km" if reg else
                                       f", edge {m.get('reach_km', 200):g} km")
                                    + (f"; only {pg.picks.selection_text(PS.meta_selection(m))}"
                                       if pg.picks.restricted(PS.meta_selection(m)) else ""),
                             found=f"{n_ast} / {n_ev}",
                             age="?" if age is None else (f"{age:.0f} d ago" + (" (old: rebuild)" if age > 30 else "")),
                             fits="fits" if not bad else "; ".join(bad)))
        pg.p_pre.options = opts
        if pg.p_pre.value not in opts:
            pg.p_pre.value = "auto"
        pg.p_pre.update()
        pg.ps_table.rows = rows
        pg.ps_table.update()
        if pg.p_pre.value == "all":
            pg.pre_info.text = "Screens all asteroids (any place and time; slower)."
        elif fit:
            _, path, m = max(fit, key=lambda x: PS.preference(x[1], x[2], want)) if pg.p_pre.value == "auto" else \
                next(x for x in fit if x[1] == pg.p_pre.value)
            pg.pre_info.text = f"Screens only the asteroids of pre-screen {os.path.basename(path)} (fast)."
        else:
            pg.pre_info.text = ("No pre-screen fits this site and window: screens all asteroids (slower). "
                                "Build one below for fast picks.")
        if s.get("body") == "space" and s.get("instrument"):            # the site's camera field (archive pick)
            pg.pre_info.text = archive_info(s)
    pg.prescreen_options = prescreen_options

    def archive_info(s):
        """The Pick tab's line for a site with a camera field: the sectors in the pick's dates (local table only).

        s: dict, the site (instrument)
        Returns: str
        """
        from pysyzygos import spacecams
        try:
            start = str(pg.p_start.value or "")[:10]
            end = (dt.date.fromisoformat(start) + dt.timedelta(days=float(pg.p_days.value or 1))).isoformat()
        except ValueError:
            return f"Camera field {s['instrument']}: give the window's start date."
        head = f"Camera field {s['instrument']} (archive pick): screens all asteroids; only events where a star was " \
               f"on a CCD while an image was taken. "
        if not spacecams.available():
            return head + f"Needs tess-point: {spacecams.INSTALL_HINT}"
        times = spacecams.ffi_times(ROOT, fetch=False, log=lambda m: None)
        if not times:
            return head + "Sectors: from MIT's table of image times, downloaded when the pick starts."
        ss = spacecams.sectors_in(times, start, end)
        inst = spacecams.instrument(s["instrument"])
        if not ss:
            return head + f"No images in {start} to {end} (a gap between sectors, or after the last listed)."
        return head + f"Sector{'s' if len(ss) > 1 else ''} in {start} to {end}: " + ", ".join(
            f"{x} ({spacecams.ffi_cadence_s(inst, x):g} s images)" for x in ss)

    async def prescreen_shared():
        from pysyzygos import prescreen as PS, prescreen_slices as SL
        ui.notify("Asking the mirror for its shared pre-screens ...")
        (m, man), (sm, sman) = await run.io_bound(
            lambda: (PS.remote_list(None, lambda *a: None), SL.remote_list(None, lambda *a: None)))
        sliced = list(reversed((sman or {}).get("prescreens", [])))
        names = {e["name"] for e in sliced}
        arch = [e for e in reversed((man or {}).get("prescreens", [])) if e["name"] not in names]
        if not sliced and not arch:
            ui.notify("No shared pre-screens (mirror not reachable, or none published yet)", type="warning")
            return
        here = {os.path.basename(p) for p, _ in PS.list_files()}
        g_pick = float(pg.p_mag.value) if pg.p_mag.value else None
        h_pick = None if pg.p_all.value else float(pg.p_hmax.value or 17)

        def sliced_row(e, dlg):
            """One sliced pre-screen: window and limits from this tab's pick (clipped to it), the download size."""
            cam = float(e["cam_limit"])
            # the pick's window + DOWNLOAD_MARGIN_DAYS (clipped to the shared one): the next days' picks still fit
            # (2026-12-13: a 20-day download no longer covered the 20-day pick of the next UTC day)
            fw = (SL.fit_window(e, pg.p_start.value, float(pg.p_days.value or 1) + DOWNLOAD_MARGIN_DAYS)
                  or (SL.span(e)[0], float(e["days"])))
            only = pg.picks.selection_text(PS.meta_selection(e))
            ui.label(f"{e['start']} + {e['days']:g} d, up to G {cam:g}, "
                     f"{'all asteroids' if e.get('hmax') is None else 'H < ' + format(e['hmax'], 'g')}"
                     + (f"; only {only}" if only else "") + f", built {str(e.get('built'))[:10]}: "
                     f"{e['total_bytes'] / 1e9:.1f} GB in {len(e['slices'])} slices").classes("text-sm font-medium")
            with ui.row().classes("items-end gap-2"):
                s_in = ui.input("Start (UTC)", value=str(fw[0])).props("type=date").classes("w-36")
                d_in = ui.number("Days", value=fw[1], min=1, step=1).classes("w-20").tooltip(
                    f"The pick's days + {DOWNLOAD_MARGIN_DAYS} (up to the shared pre-screen's end), so picks of the "
                    "next days still fit: a pick needs its whole window inside the downloaded one")
                g_in = ui.number("Star G limit", value=min(g_pick or cam, cam), min=6, max=cam, step=0.1).classes(
                    "w-28").tooltip(f"Faintest star your picks will use; at most the pre-screen's G {cam:g}. "
                                    "Each magnitude brighter halves to thirds the download")
                h_in = ui.number("H below", value=h_pick, step=0.5).classes("w-24").tooltip(
                    "Your picks' H limit; empty: all asteroids. Below 17: only the slice of asteroids with H < 17 "
                    "(about half of an all-asteroid build)")
                est = ui.label().classes("text-sm")
                btn = ui.button("Download").props("dense outline")

            def args():
                h = h_in.value if h_in.value not in (None, "") else None
                return s_in.value, float(d_in.value or 0), float(g_in.value or cam), None if h is None else float(h)

            def update(*_):
                try:
                    s0, dd, g, h = args()
                    st, dd, _, g_lim, m_h, _, _, plan, need = SL.plan_fetch(e, s0, dd, g, h)
                except (ValueError, TypeError) as x:
                    est.text = str(x)
                    est.classes(replace="text-sm text-red-700")
                    btn.disable()
                    return
                done = SL.out_name(st, dd, g_lim, m_h) + ".global.npy" in here
                est.classes(replace="text-sm " + ("text-green-700" if done else "text-slate-600"))
                est.text = ("installed" if done else
                            f"~{need / 1e9:.2f} GB ({len(plan)} slice{'' if len(plan) == 1 else 's'})")
                btn.set_enabled(not done)
            for el in (s_in, d_in, g_in, h_in):
                el.on_value_change(update)
            update()

            async def get():
                s0, dd, g, h = args()
                dlg.close()
                ui.notify(f"Downloading {e['name']}: {s0} + {dd:g} d, G <= {g:g} (see the log)")
                await run_process(PYSYZYGOS + ["prescreen", "fetch", e["name"], "--start", str(s0), "--days",
                                               f"{dd:g}", "--gmax", f"{g:g}"]
                                  + ([] if h is None else ["--hmax", f"{h:g}"]), pg.log)
                pg.prescreen_options()
            btn.on_click(get)

        with ui.dialog() as dlg, ui.card().classes("max-w-4xl"):
            ui.label("Shared whole-Earth pre-screens").classes("font-semibold")
            ui.label("Built with the limits shown (loose on purpose: a pick with stricter limits finds the same "
                     "events). Orbits are those of the build day: prefer a recent one.").classes("text-xs text-slate-500")
            if sliced:
                ui.label("In slices: only the stars, asteroids and days your picks use are downloaded. Filled in "
                         "from this tab (window, Star G limit, H); a pick with these or stricter limits inside this "
                         "window can use the file.").classes("text-xs text-slate-500")
                for e in sliced:
                    sliced_row(e, dlg)
            if arch:
                ui.label("Whole files (packed archive)").classes("text-sm font-semibold mt-2")
            for e in arch:
                mb = e["archive_bytes"] / 1e6
                with ui.row().classes("items-center gap-3"):
                    only = pg.picks.selection_text(PS.meta_selection(e))
                    ui.label(f"{e['start']} + {e['days']:g} d, for picks up to G {e['cam_limit']:g} (any reach"
                             + (f"; only {only}" if only else "") + "), "
                             f"{e['n_asteroids']} asteroids / {e['n_events']} events, built "
                             f"{str(e.get('built'))[:10]}, {mb:.0f} MB").classes("text-sm")
                    if e["name"] + ".global.npy" in here:
                        ui.label("installed").classes("text-sm text-green-700")
                    else:
                        async def get(name=e["name"]):
                            dlg.close()
                            ui.notify(f"Downloading {name} (see the log)")
                            await run_process(PYSYZYGOS + ["prescreen", "fetch", name, "--archive"], pg.log)
                            pg.prescreen_options()
                        ui.button("Download", on_click=get).props("dense outline")
            ui.button("Close", on_click=dlg.close).props("flat")
        dlg.open()
    pg.prescreen_shared = prescreen_shared

    async def delete_prescreens():
        sel = [r["path"] for r in pg.ps_table.selected]
        if not sel:
            ui.notify("Select pre-screens in the table first", type="warning")
            return
        from pysyzygos import prescreen as PS
        for p in sel:
            try:
                PS.remove(p)
            except OSError as e:
                ui.notify(f"{os.path.basename(p)}: {e}", type="negative")
        pg.ps_table.selected = []
        pg.prescreen_options()
        ui.notify(f"{len(sel)} pre-screen(s) deleted", type="positive")
    pg.delete_prescreens = delete_prescreens

    async def slice_prescreen():
        """Pick tab: the selected whole-Earth pre-screen kept in G/H slices here (prescreen split --local); then offer
        to delete the merged file."""
        from pysyzygos import prescreen as PS
        sel = [r["path"] for r in pg.ps_table.selected if str(r["path"]).endswith(".global.npy")]
        if len(sel) != 1:
            ui.notify("Select one whole-Earth pre-screen (.global.npy) in the table first", type="warning")
            return
        src = sel[0]

        async def done(rc):
            pg.prescreen_options()
            if rc != 0:
                ui.notify("Slicing did not finish (see the log)", type="warning")
                return
            gb = PS.read_bytes(src) / 1e9
            with ui.dialog() as dlg, ui.card().classes("max-w-md"):
                ui.label("Slices ready").classes("font-semibold")
                ui.label(f"Picks now read only the slices they need. Delete the merged file "
                         f"{os.path.basename(src)} ({gb:.1f} GB)? It is needed only to publish it or to split "
                         f"it again.").classes("text-sm")
                with ui.row():
                    def drop():
                        PS.remove(src)
                        dlg.close()
                        pg.prescreen_options()
                        ui.notify(f"{os.path.basename(src)} deleted", type="positive")
                    ui.button("Delete merged file", on_click=drop).props("color=negative")
                    ui.button("Keep it", on_click=dlg.close).props("flat")
            dlg.open()
        await run_process(PYSYZYGOS + ["prescreen", "split", src, "--local"], pg.log, on_done=done)
    pg.slice_prescreen = slice_prescreen

    def pick_csv():
        p = next((p for p in pg.saved_list if p["py"] == pg.p_saved.value), None)
        if p is None or not os.path.isfile(p["csv"]):
            ui.notify("No saved pick with a CSV selected", type="warning")
            return
        pg.download_csv("pick", exports.pick_rows(p["csv"], p["targets"]), os.path.basename(p["csv"]))
    pg.pick_csv = pick_csv

    def use_saved():
        p = next((p for p in pg.saved_list if p["py"] == pg.p_saved.value), None)
        if p is None:
            ui.notify("No saved pick selected", type="warning")
            return
        pg.s_start.value, pg.s_days.value, pg.s_use_file.value = p["start"], p["days"], True
        pg.tabs.value = pg.t_search
    pg.use_saved = use_saved

    def retarget(merge=False):
        """A new target list for the selected saved pick from its CSV (picks.retarget: Targets (top), Rank by);
        merge: added to the current list (those not yet in it)."""
        p = next((p for p in pg.saved_list if p["py"] == pg.p_saved.value), None)
        if p is None or not os.path.isfile(p["csv"]):
            ui.notify("No saved pick with a CSV selected", type="warning")
            return
        top, sort = int(pg.p_top.value or 200), pg.p_sort.value or "chance"
        try:
            n, total, added = pg.picks.retarget(p["py"], top, sort, merge=merge)
        except (OSError, ValueError, KeyError, SyntaxError) as ex:
            ui.notify(f"Target list not rebuilt: {ex}", type="negative")
            return
        pg.load_pick(select=p["py"])
        how = pg.picks.SORT_NAMES.get(sort, sort)
        ui.notify(f"{added} added (top {top} by {how}, those not yet in the list): {n} targets of the pick's {total} "
                  f"asteroids" if merge else f"Target list rebuilt: {n} of the pick's {total} asteroids, ranked by {how}"
                  "; searches with this pick use it", type="positive", multi_line=True)
    pg.retarget = retarget

    from pysyzygos import picks
    pg.picks = picks
    pg.picks_dir = getattr(pg.config, "picks_dir", "picks")
    pg.saved_list = []

    async def sigma_build():
        rc = await pg.sys_sigmas()
        ok = rc == 0 and sigmatable.exists(ROOT)
        ui.notify("Sigma table built: run the pick again to use it" if ok else
                  "The sigma table build stopped (see the log); the button starts it again and it resumes",
                  type="positive" if ok else "warning", timeout=0 if ok else 10000, close_button=ok)
        pg.load_pick()                                            # the warning says the table exists now
        if hasattr(pg, "saved_info"):
            pg.saved_info()
    pg.sigma_build = sigma_build

    async def sigma_ask():
        """Asked once, at the first pick without a sigma table (sigmatable.py): build it now, or pick without it
        (fixed allowance outside the main belt, an orange warning; the System tab's button builds it later)."""
        with ui.dialog() as dlg, ui.card().classes("max-w-xl"):
            ui.label("Path uncertainties outside the main belt").classes("text-lg font-semibold")
            ui.label("The reach counts from each path's n-sigma limit. For NEOs, Mars-crossers, Trojans, Centaurs and "
                     "TNOs the pick takes each asteroid's own uncertainty from JPL Horizons, kept in a table in the data "
                     f"folder (sigma_table.json). It is not here yet. Building it takes {sigmatable.BUILD_TIME}. "
                     "Without it these asteroids get a generous fixed allowance, and the pick says so in orange. "
                     "The System tab's \"Path uncertainties\" button builds it any time; you can also copy "
                     "sigma_table.json from another computer's data folder.").classes("text-sm")
            with ui.row():
                ui.button("Build it now, then pick", on_click=lambda: dlg.submit("build")).props("color=primary")
                ui.button("Pick without it", on_click=lambda: dlg.submit("skip")).props("flat")
        choice = await dlg
        save_ui_state(sigma_asked=True)                           # asked once (any answer, also closing it)
        return choice
    pg.sigma_ask = sigma_ask

    async def run_pick():
        if not pg.catalog_ok():
            return
        _s = pg.sites.get(pg.state["name"], {})
        archive = _s.get("body") == "space" and bool(_s.get("instrument"))   # (the nominal path: no sigma table)
        if not archive and not sigmatable.exists(ROOT) and not load_ui_state().get("sigma_asked"):
            if await sigma_ask() == "build":
                rc = await pg.sys_sigmas()
                if rc != 0:
                    return
        pg.ensure_saved()
        args = PYSYZYGOS + ["pick", "--start", pg.p_start.value, "--days", str(int(pg.p_days.value)),
                "--top", str(int(pg.p_top.value)), "--workers", str(int(pg.p_workers.value)), "--sort", pg.p_sort.value]
        args += ["--all"] if pg.p_all.value else ["--hmax", str(pg.p_hmax.value)]
        if pg.p_mag.value:
            args += ["--cam-limit", f"{float(pg.p_mag.value):g}"]
        if pg.p_pre.value != "all":
            args += ["--prescreen", pg.p_pre.value]                # "auto" or a file
        args += ["--bright-pass"] if pg.p_bright.value else ["--no-bright-pass"]
        sel = selection_args()
        if sel is None:
            return
        args += sel + (["--moons"] if pg.p_moons.value else [])

        async def done(rc):
            if rc == 0:
                n = pg.load_pick(select=pg.picks.paths(pg.state["name"], pg.p_start.value, int(pg.p_days.value), pg.picks_dir)[0])
                pg.s_use_file.value = True
                ui.notify(f"{n} events; saved for site {pg.state['name']}", type="positive")
        await run_process(args, pg.log, env_site=pg.state["name"], on_done=done, env_catalog=pg.cat_sel.value)
    pg.run_pick = run_pick

    async def count_update(*_):
        """'These settings screen N of M asteroids' from the pick's cached asteroid list (picks.count), read once in
        the background; before a pre-screen and the site and star test."""
        from pysyzygos import picks as PK
        cache = os.path.join(getattr(pg.config, "cache_path", "") or "", "PySyzygos_sbdb_cache.json")
        if not os.path.isfile(cache):
            pg.p_count.text = "Asteroid count: after the first pick (it downloads JPL's asteroid list)"
            return
        if pg.p_count.text == "" or "counting" in pg.p_count.text:
            pg.p_count.text = "counting ..."
        idx = await run.io_bound(PK.count_index, cache)
        if idx is None:
            return
        f = lambda v: None if v in (None, "") else float(v)
        hmax = None if pg.p_all.value else float(pg.p_hmax.value or 17)
        if hmax is not None and idx["hmax"] is not None and hmax > idx["hmax"] or hmax is None and idx["hmax"] is not None:
            pg.p_count.text = (f"Asteroid count: the stored list holds H < {idx['hmax']:g} only; the next pick downloads "
                               f"the longer one")
            return
        groups = [k for k, cb in pg.p_groups.items() if cb.value]
        n, n_h = PK.count(idx, hmax, groups, f(pg.p_amin.value), f(pg.p_amax.value), bool(pg.p_aexcl.value),
                          moons=bool(pg.p_moons.value))
        pg.p_count.text = (f"These settings screen {n:,} of {n_h:,} asteroids"
                           + (f" with H < {hmax:g}" if hmax is not None else " (all numbered)")
                           + " (before a pre-screen and the site and star test)")
    pg.count_update = count_update

    def groups_changed():
        background_tasks.create(count_update())
        pg.prescreen_options()                                     # which pre-screens fit depends on the selection
        save_ui_state(pick_groups=[k for k, cb in pg.p_groups.items() if cb.value],
                      pick_a_min=pg.p_amin.value if pg.p_amin.value not in ("",) else None,
                      pick_a_max=pg.p_amax.value if pg.p_amax.value not in ("",) else None,
                      pick_a_exclude=bool(pg.p_aexcl.value), pick_moons=bool(pg.p_moons.value))
    pg.groups_changed = groups_changed

    def band_pick(row):
        """A band of the table: its a range into 'a from / to' (inside it)."""
        pg.p_amin.value, pg.p_amax.value = row["lo"], row["hi"]
        pg.p_aexcl.value = False
        ui.notify(f"a {row['lo']:g} - {row['hi']:g} AU ({row['band']}); clear the fields for no limit", type="info")
    pg.band_pick = band_pick

    def selection_args():
        """The asteroid selection of 'Which asteroids to screen' (groups, a range) as pick / prescreen build
        arguments; None (with a warning) when no group is ticked."""
        groups = [k for k, cb in pg.p_groups.items() if cb.value]
        if not groups:
            ui.notify("Tick at least one asteroid group", type="warning")
            return None
        args = ["--groups", ",".join(groups)] if len(groups) < len(pg.p_groups) else []
        if pg.p_amin.value not in (None, ""):
            args += ["--a-min", f"{float(pg.p_amin.value):g}"]
        if pg.p_amax.value not in (None, ""):
            args += ["--a-max", f"{float(pg.p_amax.value):g}"]
        if pg.p_aexcl.value and (pg.p_amin.value not in (None, "") or pg.p_amax.value not in (None, "")):
            args += ["--a-exclude"]
        return args
    pg.selection_args = selection_args

    def selection_now():
        """The same selection as picks.selection (for the pre-screen fit check)."""
        f = lambda v: None if v in (None, "") else float(v)
        return pg.picks.selection([k for k, cb in pg.p_groups.items() if cb.value], f(pg.p_amin.value),
                                  f(pg.p_amax.value), bool(pg.p_aexcl.value))
    pg.selection_now = selection_now

    async def run_prescreen():
        if not pg.catalog_ok():
            return
        pg.ensure_saved()
        v = pg.ps_where.value
        where = (["--region", v.split(":", 1)[1]] if v.startswith("region:") else
                 {"site": ["--around-site", f"{float(pg.ps_km.value or 300):g}"],
                  "sites": ["--around-sites", f"{float(pg.ps_km.value or 300):g}"], "global": ["--global"]}[v])
        args = PYSYZYGOS + ["prescreen", "build", "--start", pg.ps_start.value, "--days", str(int(pg.ps_days.value)),
                           *where, "--workers", str(int(pg.p_workers.value)),
                           "--reach", f"{float(pg.ps_reach.value if pg.ps_reach.value is not None else 200):g}"]
        args += ["--all"] if pg.p_all.value else ["--hmax", str(pg.p_hmax.value)]
        args += ["--cam-limit", f"{max(16.0, float(pg.p_mag.value or 0)):g}"]
        sel = pg.selection_args()                                  # the same asteroid filter as the pick
        if sel is None:
            return
        args += sel
        if pg.ps_fresh.value:
            args += ["--fresh"]
            pg.ps_fresh.value = False

        async def done(rc):
            pg.prescreen_options()
            if rc == 0:
                ui.notify("Pre-screen built; picks inside its region and window use it ('Asteroids: auto')",
                          type="positive")
            else:
                ui.notify("Pre-screen not finished; the same build again resumes it", type="warning")
        await run_process(args, pg.log, env_site=pg.state["name"], on_done=done, env_catalog=pg.cat_sel.value)
    pg.run_prescreen = run_prescreen


def connect(pg):
    """Wire the tab up and fill it (run after all tabs' handlers)."""
    pg.p_saved.on_value_change(pg.show_saved)

    pg.load_pick()
    for el in (pg.p_start, pg.p_days, pg.p_mag, pg.p_hmax, pg.p_all, pg.p_pre):
        el.on_value_change(pg.prescreen_options)
    pg.prescreen_options()
    for el in (pg.p_hmax, pg.p_all):                                    # the asteroid count follows H and 'all' too
        el.on_value_change(lambda e: background_tasks.create(pg.count_update()))
    background_tasks.create(pg.count_update())
