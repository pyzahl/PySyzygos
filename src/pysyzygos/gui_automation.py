"""gui_automation.py - Automation tab: one job that runs, for every site ticked "Use for automation" (Site tab; sites.py
key automation), a pick and then a search with that pick's targets, one site after the other, all appended to the
current results list; the report at the end. Shows the queue: each site's status, events, targets, hits and time.

Settings: the Pick tab's (window, H limit or all, groups and range, targets, workers, rank, pre-screen auto) and the
Search tab's (minimum drop, maps, previews, corrections, online check, local only); the star limit is each site's own
(as `pysyzygos pick` / `search` take it from sites.py), not the Pick/Search tab's value for the site shown.

The queue lives in AUTO (this process), not in a page: a reloaded or second page shows the same progress (each page
copies it every second, sync). The job goes on when the browser is closed.

Part of the GUI (gui.py builds the page): panel(pg), handlers(pg), connect(pg) as the other tabs.
"""
import csv, glob, json, os, time

from nicegui import ui
from pysyzygos.gui_common import PYSYZYGOS, load_ui_state, run_process, save_ui_state, stop_process
from pysyzygos.sitesfile import load_sites

AUTO = dict(running=False, abort=False, rows=[], status="", progress=0.0, gen=0)
WAIT, PICK, SEARCH, DONE, FAILED, STOPPED = ("⏳ waiting", "▶ pick", "▶ search", "✔ done",
                                             "✖ failed", "■ stopped")
NO_SITE = "No site ticked: Site tab, 'Use for automation', then Save."


def automation_sites():
    """The names of the sites ticked for automation, in sites.py's order."""
    sites, _ = load_sites()
    return [k for k, v in sites.items() if isinstance(v, dict) and v.get("automation")]


def changed():
    AUTO["gen"] += 1


def panel(pg):
    with ui.tab_panel(pg.t_auto):
        ui.label("Automation: a pick and a search for every site ticked 'Use for automation' in the Site tab, one "
                 "site after the other, all added to the current results list; the report at the end. The job runs in "
                 "the program: it goes on when this page is closed or reloaded.").classes("text-sm text-slate-600")
        pg.auto_settings = ui.label().classes("text-xs text-slate-500")
        with ui.row().classes("items-center gap-3"):
            pg.auto_run_btn = ui.button("Run automation", on_click=lambda: pg.auto_run()).props("color=primary")
            ui.button("Stop", on_click=lambda: pg.auto_stop()).props("outline color=negative").classes("pyo-stop-proc")
            pg.auto_fresh = ui.checkbox("Start a fresh results list first",
                                        value=bool(load_ui_state().get("auto_fresh", False))).tooltip(
                "Off (default): every site's events are added to the current results list. On: the first search "
                "starts a new list, the others add to it")
            pg.auto_fresh.on_value_change(lambda e: save_ui_state(auto_fresh=bool(e.value)))
            ui.button("Reload sites", on_click=lambda: pg.auto_refresh()).props("flat dense")
        pg.auto_progress = ui.linear_progress(value=0, show_value=False).props("rounded size=10px").classes("w-full")
        pg.auto_status = ui.label("").classes("text-sm font-medium")
        cols = [dict(name=k, label=lbl, field=k, align="left") for k, lbl in (
            ("n", "#"), ("site", "Site"), ("status", "Status"), ("events", "Pick: events"), ("targets", "Targets"),
            ("hits", "Search: hits"), ("time", "Time"), ("note", "Note"))]
        pg.auto_table = ui.table(columns=cols, rows=[], row_key="n").props("dense flat bordered").classes("w-full")


def handlers(pg):
    def settings_text():
        groups = [k for k, cb in pg.p_groups.items() if cb.value]
        return (f"Pick: {pg.p_start.value} + {int(pg.p_days.value or 0)} d, "
                + ("all numbered" if pg.p_all.value else f"H < {pg.p_hmax.value}")
                + f", groups {', '.join(groups) or 'none'}, top {int(pg.p_top.value or 0)}, rank {pg.p_sort.value}, "
                f"pre-screen {'none' if pg.p_pre.value == 'all' else 'auto'}, {int(pg.p_workers.value or 1)} workers. "
                f"Search: min. drop {pg.s_drop.value}, maps {'on' if pg.s_maps.value else 'off'}, previews "
                f"{'on' if pg.s_prev.value else 'off'}. Star limit: each site's own. (Change them in the Pick and "
                "Search tabs.)")

    seen = [-1]

    def sync():
        """This page's table, status line, progress bar and Run button from AUTO, when it changed."""
        if seen[0] == AUTO["gen"]:
            return
        seen[0] = AUTO["gen"]
        pg.auto_table.rows = [dict(r) for r in AUTO["rows"]]
        pg.auto_table.update()
        pg.auto_status.text = AUTO["status"]
        pg.auto_progress.value = AUTO["progress"]
        pg.auto_run_btn.set_enabled(not AUTO["running"])
    pg.auto_sync = sync

    def refresh(*_):
        if not AUTO["running"]:
            names = automation_sites()
            AUTO.update(rows=[dict(n=i, site=s, status=WAIT, events="", targets="", hits="", time="", note="")
                              for i, s in enumerate(names, 1)],
                        status=f"{len(names)} site(s) ticked for automation." if names else NO_SITE, progress=0.0)
            changed()
        pg.auto_settings.text = settings_text()
        sync()
    pg.auto_refresh = refresh

    def push(text):
        try:
            pg.log.push(text)
        except RuntimeError:                      # the page is gone (reloaded): the job goes on
            pass

    def show(i, total, step, **row):
        AUTO["rows"][i].update(row)
        done = sum(1 for r in AUTO["rows"] if r["status"] in (DONE, FAILED))
        AUTO["progress"] = (done + (0.5 if step == "search" else 0.0)) / max(total, 1)
        if step in ("pick", "search"):
            AUTO["status"] = (f"Site {i + 1} of {total}: {AUTO['rows'][i]['site']} — {step} · "
                              f"{total - i - 1} site(s) to go")
        changed()

    def pick_counts(site):
        py, csv_ = pg.picks.paths(site, pg.p_start.value, int(pg.p_days.value), pg.picks_dir)
        ev = tg = ""
        try:
            with open(csv_, encoding="utf-8") as fh:
                ev = sum(1 for _ in csv.DictReader(fh))
        except OSError:
            pass
        try:
            import ast
            with open(py, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            tg = next((len(ast.literal_eval(n.value)) for n in tree.body if isinstance(n, ast.Assign)
                       and any(getattr(t, "id", "") == "targets" for t in n.targets)), "")
        except (OSError, SyntaxError, ValueError):
            pass
        return ev, tg

    def search_hits(before):
        """Hits of the search just run: '* hit:' lines in its run log (the newest search log, new since before)."""
        logs = sorted(glob.glob(os.path.join("logs", "*_run_search.log")), key=os.path.getmtime)
        if not logs or logs[-1] in before:
            return ""
        with open(logs[-1], encoding="utf-8", errors="replace") as fh:
            return sum(1 for line in fh if line.startswith("* hit:"))

    async def auto_run():
        if AUTO["running"]:
            ui.notify("Automation is already running", type="warning")
            return
        if not pg.catalog_ok():
            return
        pg.ensure_saved()
        refresh()
        names = [r["site"] for r in AUTO["rows"]]
        if not names:
            ui.notify("No site ticked for automation (Site tab)", type="warning")
            return
        sel = pg.selection_args()
        if sel is None:
            return
        # the settings now (the Pick and Search tabs), for every site
        start, days = pg.p_start.value, int(pg.p_days.value)
        pick = PYSYZYGOS + ["pick", "--start", start, "--days", str(days), "--top", str(int(pg.p_top.value)),
                            "--workers", str(int(pg.p_workers.value)), "--sort", pg.p_sort.value]
        pick += ["--all"] if pg.p_all.value else ["--hmax", str(pg.p_hmax.value)]
        if pg.p_pre.value != "all":
            pick += ["--prescreen", "auto"]                  # a pre-screen file chosen by name is for one region
        pick += sel
        search = dict(ct=f"{start}T00:00:00", days=days, min_mag_drop=float(pg.s_drop.value),
                      write_maps=bool(pg.s_maps.value), write_previews=bool(pg.s_prev.value),
                      star_parallax=bool(pg.s_plx.value), light_deflection=bool(pg.s_defl.value),
                      gaia_online_check=bool(pg.s_dbl.value), local_only=bool(pg.s_local.value),
                      targets_source="auto")
        fresh, catalog = bool(pg.auto_fresh.value), pg.cat_sel.value
        AUTO.update(running=True, abort=False)
        changed()
        total, t_all = len(names), time.time()
        try:
            for i, site in enumerate(names):
                if AUTO["abort"]:
                    show(i, total, "stopped", status=STOPPED)
                    continue
                t0 = time.time()
                show(i, total, "pick", status=PICK)
                push(f"=== Automation {i + 1}/{total}: {site}: pick")
                rc = await run_process(pick, pg.log, env_site=site, env_catalog=catalog)
                if rc is None:                               # another run holds the main job slot
                    show(i, total, "failed", status=FAILED, note="another run was in progress")
                    AUTO["abort"] = True
                    continue
                ev, tg = pick_counts(site)
                if rc != 0 or AUTO["abort"]:
                    show(i, total, "failed", status=STOPPED if AUTO["abort"] else FAILED, events=ev, targets=tg,
                         time=f"{time.time() - t0:.0f} s", note=f"pick exit {rc}")
                    continue
                show(i, total, "search", status=SEARCH, events=ev, targets=tg)
                before = set(glob.glob(os.path.join("logs", "*_run_search.log")))
                push(f"=== Automation {i + 1}/{total}: {site}: search")
                rc = await run_process(PYSYZYGOS + ["run", "search", json.dumps(dict(
                    search, results_new_series=fresh and i == 0))], pg.log, env_site=site, env_catalog=catalog)
                ok = rc == 0 and not AUTO["abort"]
                show(i, total, "done" if ok else "failed", status=DONE if ok else (STOPPED if AUTO["abort"] else FAILED),
                     hits=search_hits(before), time=f"{time.time() - t0:.0f} s", note="" if ok else f"search exit {rc}")
            n_done = sum(1 for r in AUTO["rows"] if r["status"] == DONE)
            AUTO["progress"] = AUTO["progress"] if AUTO["abort"] else 1.0
            AUTO["status"] = (f"Finished: {n_done} of {total} site(s) done in {(time.time() - t_all) / 60:.1f} min"
                              + (" (stopped)" if AUTO["abort"] else "") + ". Report: Results tab.")
            changed()
            if n_done:
                try:
                    if pg.res_src.value != "site":
                        pg.res_src.value = "site"
                    await pg.build_report()
                except RuntimeError:                         # the page is gone: the next one shows the report
                    pass
        finally:
            AUTO["running"] = False
            changed()
    pg.auto_run = auto_run

    def auto_stop():
        if not AUTO["running"]:
            return
        AUTO["abort"] = True
        stop_process(pg.log)
        ui.notify("Stopping the automation after the current step", type="warning")
    pg.auto_stop = auto_stop


def connect(pg):
    def opened(e):
        """Opening the tab: an idle queue (all waiting) is read again from sites.py; a running or finished one stays."""
        if getattr(e.value, "_props", {}).get("name", e.value) != "Automation":
            return
        if not AUTO["running"] and all(r["status"] == WAIT for r in AUTO["rows"]):
            pg.auto_refresh()
        else:
            pg.auto_settings.text = ""
            pg.auto_sync()
    pg.tabs.on_value_change(opened)
    if AUTO["running"] or AUTO["rows"]:
        pg.auto_settings.text = ""
        pg.auto_sync()                                       # a running or finished job: its queue as it is
    else:
        pg.auto_refresh()
    ui.timer(1.0, pg.auto_sync)
