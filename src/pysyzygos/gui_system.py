"""gui_system.py - System tab: data in use, star catalog parts and updates, planet kernels, Occult data add-on, offline
copies, cache.

Part of the GUI (gui.py builds the page): panel(pg) adds the tab's controls, handlers(pg) its functions, connect(pg)
wires them up; pg holds the page's elements and functions shared between the tabs.
"""
import html, json, os, shutil, signal, subprocess, sys, time

from pysyzygos import home, planeview, starcat
from pysyzygos.home import HOME as ROOT, PKG
from nicegui import run, ui
from pysyzygos.gui_common import PYSYZYGOS, catalog_options, run_process, save_ui_state, load_ui_state

# A catalog build of another G limit from ESA's files (hours): a process of its own, detached from the GUI (it goes on
# when the GUI restarts, and a search or pick can run meanwhile); its state in the data folder, its output in logs/.
BUILD_STATE = "catalog_build.json"


def build_state():
    """The background catalog build (dict: pid, dir, gmax, workers, xref, log, started), or None."""
    try:
        with open(os.path.join(ROOT, BUILD_STATE), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def build_folder(g, release="dr3"):
    """A free folder name for a catalog of limit g: gaia_dr3_g18, else gaia_dr3_g18_v2, _v3, ... (an old-format or
    other catalog keeps its folder; an unfinished build of the same name is offered again: it resumes, also one with
    all stars but without the CDS steps (proper motions of the 2-parameter stars, star names)). release dr4:
    gaia_dr4_g18, ..."""
    base = f"gaia_{release}_g{float(g):g}".replace(".", "_")
    for name in [base] + [f"{base}_v{k}" for k in range(2, 10)]:
        d = os.path.join(ROOT, name)
        if not os.path.exists(d) or (os.path.isfile(os.path.join(d, "build.json")) and not starcat.is_format2(d)) \
                or cds_missing(d, g) or step_missing(d, g, release):
            return name
    return base + "_new"


def step_missing(d, g, release):
    """A catalog of this release and limit whose build stopped before its last step (DR4: the NSS proper motions):
    offered again, so Build finishes it instead of starting a new one in a _v2 folder."""
    try:
        if not starcat.is_format2(d) or (release == "dr4") == starcat.is_dr3(d):
            return False
        return (abs(float(starcat._manifest(d)["gmax"]) - float(g)) < 1e-9
                and any(state == "pending" for _, state, _ in starcat.build_steps(d)))
    except (OSError, ValueError, KeyError):
        return False


def cds_missing(d, g):
    """A finished catalog of limit g whose CDS steps did not run (CDS down at the end of a build)."""
    try:
        m = starcat._manifest(d)
        if starcat.release_of(m) != starcat.RELEASE:
            return False                            # DR4: no CDS steps
        return (starcat.is_format2(d) and abs(float(m["gmax"]) - float(g)) < 1e-9
                and (not m.get("pm_xmatch") or "xref" not in starcat.groups_present(d)))
    except (OSError, ValueError, KeyError):
        return False


def pid_alive(pid):
    """Is the build process still running? A finished child of this GUI stays a zombie until it is collected: it is
    collected here (waitpid), and a zombie of another parent counts as ended too (os.kill alone said 'running', so a
    stopped build blocked the next one, 2026-12-02)."""
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True)
        return str(int(pid)) in r.stdout
    try:
        done, _ = os.waitpid(int(pid), os.WNOHANG)            # our own child: collect it once it has ended
        if done:
            return False
    except ChildProcessError:                                 # not our child (another GUI process, a restart)
        pass
    except OSError:
        pass
    try:
        with open(f"/proc/{int(pid)}/stat") as fh:            # Linux: state Z = ended, not yet collected
            if fh.read().rsplit(")", 1)[-1].split()[0] == "Z":
                return False
    except (OSError, IndexError):
        pass
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def start_build(folder, gmax, workers=6, xref=True, fetch=None, groups=None, release="dr3"):
    """Start `pysyzygos catalog build --dir folder --gmax G [--xref]` detached; returns its state. A limit that is
    ready-made (fetch True; None: starcat.ZENODO_STEM, 16 and 18.7) is downloaded instead (`catalog fetch`, the parts
    groups, default all) into a new folder."""
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    log = os.path.join("logs", f"catalog_build_{folder}.log")
    if fetch is None:                               # explicit True: also into a folder a stopped download left
        fetch = (release == "dr3" and float(gmax) in starcat.ZENODO_STEM
                 and not os.path.exists(os.path.join(ROOT, folder)))
    if fetch:
        groups = groups or ("quality,extras" + (",xref" if xref else ""))
        args = [sys.executable, "-u", "-m", "pysyzygos", "catalog", "fetch", "--dir", folder, "--gmax", f"{gmax:g}",
                "--groups", groups] + (["--release", release] if release != "dr3" else [])
    else:
        args = [sys.executable, "-u", "-m", "pysyzygos", "catalog", "build", "--dir", folder, "--gmax", f"{gmax:g}",
                "--workers", str(int(workers))] + (["--release", "dr4"] if release == "dr4" else []) \
            + (["--xref"] if xref else [])
    env = {k: v for k, v in os.environ.items() if not k.startswith("NICEGUI_")}
    env.update(PYSYZYGOS_HOME=ROOT, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    kw = (dict(creationflags=0x00000008 | 0x00000200) if os.name == "nt"          # DETACHED_PROCESS, NEW_PROCESS_GROUP
          else dict(start_new_session=True))
    with open(os.path.join(ROOT, log), "a", encoding="utf-8") as fh:
        fh.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}: {' '.join(args[3:])}\n")
        fh.flush()
        p = subprocess.Popen(args, cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
    st = dict(pid=p.pid, dir=folder, gmax=gmax, workers=int(workers), xref=bool(xref), log=log,
              release=release,
              fetch=bool(fetch), groups=args[-1] if fetch else None,
              started=time.strftime("%Y-%m-%d %H:%M:%S"), t0=time.time())
    tmp = os.path.join(ROOT, BUILD_STATE + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    os.replace(tmp, os.path.join(ROOT, BUILD_STATE))
    return st


def stop_build(st):
    """Stop the build (and its download workers); a later build of the same folder resumes."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(int(st["pid"]))], capture_output=True)
    else:
        try:
            os.killpg(int(st["pid"]), signal.SIGTERM)                 # its own session: the workers too
        except (ProcessLookupError, PermissionError):
            pass


def log_tail(path, n=40):
    """The last n lines of a log (a progress line rewritten with \\r counts once, as last shown)."""
    try:
        with open(os.path.join(ROOT, path), "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 64000))
            text = fh.read().decode("utf-8", "replace")
    except OSError:
        return []
    # a Windows log ends its lines with \r\n: drop that \r first, else the text after it (nothing) is all that is left
    lines = [ln.rstrip("\r").split("\r")[-1].rstrip() for ln in text.split("\n")]
    return [ln for ln in lines if ln.strip()][-n:]


def steps_of(st):
    """starcat.build_steps of the build in st (what it was started with)."""
    return starcat.build_steps(os.path.join(ROOT, st["dir"]), xref=bool(st.get("xref", True)))


def pending(st):
    if st.get("fetch") and not starcat.is_format2(os.path.join(ROOT, st["dir"])):
        return ["download"]                         # a stopped download: Retry resumes it
    return [step for step, state, _ in steps_of(st) if state == "pending"]


def build_progress(st):
    """(running, text) of the background build."""
    running = pid_alive(st["pid"])
    d = os.path.join(ROOT, st["dir"])
    done = starcat.is_format2(d)
    s = starcat.status(d)
    if done:
        stage = (f"stars complete: {s.get('n_stars', 0) / 1e6:.1f} M, {s['gb']:.1f} GB"
                 + (", the later steps are running" if running and pending(st) else ""))
    elif st.get("fetch"):
        stage = "downloading the ready-made catalog (Zenodo / mirror)"
    elif s["total"]:
        stage = (f"{s['done']} of {s['total']} ESA files ({100.0 * s['done'] / s['total']:.0f} %)"
                 + (": merging" if s["done"] == s["total"] else ""))
    else:
        stage = "starting (listing ESA's files)"
    el = time.time() - float(st.get("t0") or time.time())
    tail = log_tail(st["log"], 1)
    return running, (f"{st['dir']} (G \u2264 {st['gmax']:g}): {stage} \u00b7 "
                     + (f"running for {el / 3600:.1f} h" if running else
                        "stopped: steps pending (below), Retry when the service is back" if done and pending(st) else
                        "finished" if done else "stopped: Retry to resume" if st.get("fetch") else
                        "stopped: Build again to resume")
                     + (f" \u00b7 {tail[0][:140]}" if tail else ""))


def owc_panel():
    """System tab, OccultWatcher: the user's own API key for OWC's My Events API (owcmy.py; home.config_dir()/owc.json,
    mode 600; shown masked, never sent to the page), Save / Remove, and a test (one events/list request). Laid out as
    the Observation Manager's IOTA Hub panel."""
    from pysyzygos import owcmy as O, urls as U
    with ui.column().classes("w-full max-w-3xl gap-2 border rounded p-3"):
        ui.label("OccultWatcher").classes("text-lg font-semibold")
        ui.label("Your API key for OccultWatcher Cloud's My Events: the events you have announced a station for (read "
                 "only). OccultWatcher allows it for your own announced events, a few times a day; never share the "
                 "key. It is kept in your settings folder, readable by you only, never in the data folder. Use the "
                 "same email address as for IOTA Hub: the Hub links the two accounts by it.").classes(
            "text-sm text-slate-600")
        with ui.row().classes("gap-4"):
            ui.link("Get your key: OccultWatcher Cloud, User Profile, Permissions & Settings", U.URL_OWC_CLOUD,
                    new_tab=True).classes("text-sm")
            ui.link("About the My Events API", U.URL_OWC_API_HELP, new_tab=True).classes("text-sm")
        now = ui.label().classes("text-sm")
        with ui.row().classes("w-full items-end gap-2"):
            new = ui.input("New API key", password=True, password_toggle_button=True).props(
                "dense autocomplete=off").classes("grow")
            ui.button("Save", on_click=lambda: save()).props("outline dense")
            ui.button("Remove", on_click=lambda: remove()).props("flat dense color=negative")
            ui.button("Test", on_click=lambda: test()).props("outline dense")
            ui.button("Clear OWC info", on_click=lambda: clear()).props("flat dense").tooltip(
                "Forget what 'Check OWC Feeds' found (kept until now so that only new events are asked for): the "
                "next check looks every event up again")
        result = ui.label().classes("text-sm")

        def clear():
            n = O.clear(ROOT)
            result.text = f"OWC information of {n} event(s) cleared; rebuild the Results page to hide its lines."
            ui.notify("OWC information cleared")

        def show():
            k = O.api_key()
            src = (f"environment {O.ENV}" if os.environ.get(O.ENV) else O.key_file())
            now.text = f"Key in use: {O.masked(k)}  ({src})" if k else f"No key set ({O.key_file()})."

        def save():
            k = (new.value or "").strip()
            if not O.looks_valid(k):
                ui.notify("That does not look like an OccultWatcher key (32 hexadecimal digits)", type="warning")
                return
            O.save_key(k)
            new.value = ""
            show()
            ui.notify("Key saved")

        def remove():
            O.save_key("")
            show()
            ui.notify("Key removed")

        async def test():
            result.text = "asking OccultWatcher ..."
            try:
                ev = await run.io_bound(O.events)
                result.text = (f"OK: the key works; {len(ev)} announced event{'s' if len(ev) != 1 else ''} "
                               f"(upcoming and the last 3 days).")
            except Exception as ex:                       # LoginNeeded, network
                result.text = f"Failed: {ex}"
        show()


def panel(pg):
    """The system tab's controls (inside its ui.tab_panel)."""
    with ui.tab_panel(pg.t_sys):
        from pysyzygos import offline
        ui.label(f"Data folder: {home.describe()}").classes("text-sm text-slate-600")
        # updates: looked up when this tab is first opened (no messages elsewhere); a git checkout can be updated here
        from pysyzygos import urls as U
        from pysyzygos.version import __version__
        with ui.row().classes("items-center gap-3"):
            ui.label(f"PySyzygos {__version__}").classes("font-semibold")
            pg.upd_info = ui.label("").classes("text-sm")
            ui.link("Changelog", U.URL_CHANGELOG, new_tab=True).classes("text-sm")
            pg.upd_rel = ui.link("Release", "", new_tab=True).classes("text-sm")
            pg.upd_rel.set_visibility(False)
            from pysyzygos import urls as U_
            pg.upd_git = ui.link("Get git (installer)", U_.URL_GIT_DOWNLOAD, new_tab=True).classes("text-sm").tooltip(
                "Git for Windows, macOS or Linux. Then switch this ZIP folder to git (README: 'Installed from the "
                "ZIP? Switch to git'): updates become one click here")
            pg.upd_git.set_visibility(False)
            pg.upd_btn = ui.button("Update", on_click=lambda: pg.upd_run()).props("outline dense color=primary").tooltip(
                "git pull (fast-forward only: never merges, never touches your changes), the dependencies if they "
                "changed, then a restart. Your data folder (sites, results, catalogs) is not touched")
            pg.upd_btn.set_visibility(False)
            ui.button("Check", on_click=lambda: pg.upd_check()).props("flat dense").tooltip(
                "Look for a newer version (git fetch, or the newest GitHub release for a ZIP install)")
        pg.upd_new = ui.expansion("What is new").classes("w-full text-sm")
        pg.upd_new.set_visibility(False)
        with pg.upd_new:
            pg.upd_md = ui.markdown("").classes("text-sm")
        # the optional extras of pyproject (extras.py): what each gives, installed or not, add/remove on a click
        pg.ext_exp = ui.expansion("Optional extras").classes("w-full text-sm")
        with pg.ext_exp:
            ui.label("Packages PySyzygos can use but does not need: everything works without them. Adding or "
                     "removing one runs the installer of this installation (shown in the log), then PySyzygos needs "
                     "a restart.").classes("text-xs text-slate-500")
            pg.ext_box = ui.column().classes("w-full gap-2")
        with ui.row().classes("gap-2 items-center"):
            ui.button("Setup status", on_click=lambda: pg.sys_status()).props("outline dense").tooltip(
                "pysyzygos setup --status (in the log below): kernels, Earth orientation, catalogs, supplement, "
                "the site's height")
            ui.button("Refresh Earth orientation", on_click=lambda: pg.sys_earth()).props("outline dense").tooltip(
                "Download earth_latest_high_prec.bpc again now (pysyzygos setup --refresh-earth): it predicts the "
                "Earth's rotation ~3 months ahead and is otherwise refreshed after earth_pck_max_age days. Searches "
                "past its end use NAIF's long-term prediction (up to a year after its last measurement) and say so "
                "in the Warnings line")
            ui.button("Path uncertainties (outside the main belt)", on_click=lambda: pg.sys_sigmas()).props(
                "outline dense").tooltip(
                "pysyzygos sigmas build: each NEO's, Mars-crosser's, Trojan's, Centaur's and TNO's own path "
                "uncertainty from JPL Horizons (~25,000 asteroids, about an hour the first time, then only entries "
                "older than 30 days). The pick uses it for the reach from the n-sigma limit, so none of them is cut; "
                "without it they get a generous fixed allowance. The main belt uses a fixed 200 mas (ABOUT 2.7.1)")
        with ui.row().classes("gap-2 items-center"):
            ui.label("Shadow distance in Results and Favorites:").classes("text-sm")
            pg.sys_dist = ui.select({"ground": "on the ground (default)", "plane": "in the fundamental plane"},
                                    value=load_ui_state().get("shadow_distance") or "ground").props("dense").classes(
                "w-60").tooltip(
                "On the ground: the site's distance from the center line across the track on the ground (the shadow "
                "cylinder's footprint is stretched where the star is low, up to 1 / sin of its altitude). In the "
                "fundamental plane: perpendicular to the star, as the solver and the chance use it. The hover of each "
                "distance shows both.")
            pg.sys_dist.on_value_change(lambda e: pg.set_distance(e.value))
        with ui.row().classes("gap-2 items-center"):
            ui.label("Fundamental plane drawn as:").classes("text-sm")
            pg.sys_view = ui.select(dict(planeview.LABELS), value=planeview.current()).props("dense").classes(
                "w-72").tooltip(
                "Which side the shadow plane is seen from in the moon picture and the chord plot (Observation "
                "Manager). Telescope view: from the observer toward the star, as the sky looks (Occult's profile "
                "plots). Star view: from the star onto the Earth, mirrored, like a map of the shadow path (some "
                "published plots). Sky pictures (previews, eclipses, transits) always show the sky.")
            pg.sys_view.on_value_change(lambda e: pg.set_plane_view(e.value))
        with ui.row().classes("gap-2 items-center"):
            ui.label("Orbits of TNOs and Centaurs:").classes("text-sm")
            pg.sys_nima = ui.select({"off": "JPL Horizons (default)", "auto": "NIMA when it has newer data",
                                     "always": "NIMA whenever it has the object"},
                                    value=load_ui_state().get("orbit_nima") or "off").props("dense").classes(
                "w-72").tooltip(
                "NIMA: the Lucky Star project's ephemerides (Paris Observatory) of ~400 TNOs, Centaurs and some "
                "Trojans. They include stellar-occultation positions and unpublished astrometry, and for many TNOs "
                "they are several times more precise than JPL's; for others JPL has newer observations. 'Newer "
                "data' compares the dates of the last observation in each fit (the same date: NIMA). All other "
                "asteroids keep JPL. Every search says per object which orbit it used, and the results show it "
                "(the path uncertainty then comes from NIMA's own table).")
            pg.sys_nima.on_value_change(lambda e: (save_ui_state(orbit_nima=e.value), ui.notify(
                "Orbits of TNOs: " + {"off": "JPL Horizons", "auto": "NIMA when it has newer data",
                                      "always": "NIMA whenever it has the object"}[e.value] + " (from the next search)",
                type="info")))
        pg.sys_names = ui.checkbox("Star names in the preview", value=bool(load_ui_state().get(
            "star_names", getattr(pg.config, "preview_star_labels", 5)))).props("dense").tooltip(
            "The star-field preview names the target star and the brightest stars (five in the camera frame, five "
            "around it: HIP, TYC, UCAC4 or Gaia). Applies to searches started after switching, also to the pictures of "
            "the Observation Manager's prediction check; previews already drawn stay as they are")
        pg.sys_names.on_value_change(lambda e: (save_ui_state(star_names=bool(e.value)), ui.notify(
            "Star names in the preview " + ("on" if e.value else "off") + " (from the next search)", type="info")))
        ui.separator()
        with ui.row().classes("items-center gap-2"):
            ui.label("Data in use").classes("font-semibold")
            ui.button("Refresh", on_click=lambda: pg.sys_info_refresh()).props("flat dense").tooltip(
                "pysyzygos info: time and Earth orientation (valid ranges), the star catalogs (the one in use "
                "marked), the asteroid data in the cache and the offline copies, results")
        pg.sys_info = ui.column().classes("w-full gap-1")
        with ui.row().classes("gap-2 items-center"):
            ui.button("Download orbits again", on_click=lambda: pg.sys_cache(True)).props("outline dense").tooltip(
                "Delete the cached orbit files (JPL Horizons): the next search downloads the current orbits. "
                "Searches do this by themselves for files older than orbit_max_age_days (config, default 7)")
            ui.button("Empty cache", on_click=lambda: pg.sys_cache_ask()).props("flat dense color=negative").tooltip(
                f"Delete PySyzygos's files in {pg.config.cache_path}: orbit files, the pick's asteroid list (the next "
                "pick downloads it again, ~100 MB), size data, CSV exports. The offline copies stay")
        with ui.row().classes("gap-2 items-center"):
            ui.label("Unused map files").classes("text-sm")
            pg.maps_mode = ui.select({"ask": "ask at start", "auto": "delete at every start", "off": "keep"},
                                     value=load_ui_state().get("maps_clean", "ask")).props("dense").classes("w-52")
            pg.maps_mode.on_value_change(lambda e: save_ui_state(maps_clean=e.value))
            ui.button("Remove now", on_click=lambda: pg.sys_maps_ask()).props("flat dense").tooltip(
                "Map files (KML, previews, globes) of events in no current results list, no favorite and no saved "
                "list: left by older lists and reruns. Asks first")
        ui.separator()
        with ui.row().classes("items-center gap-2"):
            ui.label("Star catalog").classes("font-semibold")
            ui.label("(the one selected in the header)").classes("text-xs text-slate-500")
        pg.cat_box = ui.column().classes("w-full gap-1")
        ui.separator()
        ui.label("Planets and moons offline").classes("font-semibold")
        ui.label("NAIF's kernels of the planet systems: with one, the positions of that planet and its moons come "
                 "from your computer; without, from JPL Horizons per search (needs the network). Uranus: Horizons "
                 "only (NAIF splits it into very large files).").classes("text-xs text-slate-500")
        pg.planets_box = ui.column().classes("w-full gap-0")
        ui.separator()
        ui.label("Double and variable stars (WDS, AAVSO VSX)").classes("font-semibold")
        ui.label("After each search, every event star is looked up in the Washington Double Star Catalog (measured "
                 "pairs: separation, position angle, magnitudes, first and last observation) and in the AAVSO "
                 "Variable Star Index (type, range, period). Shown as badges after the star's magnitude in Results "
                 "and Favorites, with a filter. Reference only: the drop and the path do not use them. Online: one "
                 "VizieR request per event star, ~0.1-0.4 s, 3 at a time (~10 s per 100 stars; at most 500 per "
                 "search). Local copies answer in well under a millisecond per star, offline, and the WDS one is "
                 "GSU's current file (VizieR's copy lags and lacks the last observation).").classes(
            "text-xs text-slate-500")
        pg.si_chk = ui.checkbox("Look up the result stars in the WDS and VSX after each search",
                                value=load_ui_state().get("star_info", True)).props("dense")
        pg.si_box = ui.column().classes("w-full gap-0")
        with ui.row().classes("items-center gap-2"):
            ui.button("Update local copies", on_click=lambda: pg.si_update()).props("outline dense").tooltip(
                "Download the installed catalogs again (WDS: GSU's current file; VSX: the VizieR copy, updated "
                "weekly or so)")
        ui.separator()
        ui.label("Shape models (3D)").classes("font-semibold")
        ui.label("Published shapes of asteroids with their spin: rows of an asteroid that has one get a '3D' link in "
                 "Results and Favorites, which draws the shape at the event's time as seen on the fundamental plane, "
                 "shaded, with your site's chord across it (where the star disappears and reappears for this shape and "
                 "orientation). Drawn on click. Rotation phases older than a few years are often uncertain: the "
                 "picture then shows all phases' outlines in gray.").classes("text-xs text-slate-500")
        pg.shp_box = ui.column().classes("w-full gap-1")
        with ui.row().classes("gap-2 items-center"):
            from pysyzygos import shapeview as _SV
            ui.label("Light in the shape pictures:").classes("text-sm")
            pg.shp_light = ui.select(dict(_SV.LIGHTS), value=_SV.light_mode(ROOT)).props("dense").classes(
                "w-72").tooltip(
                "Artificial light from the viewer's side (upper left) shows the shape's structure best. The Sun: the "
                "real illumination at the event, with the terminator; at a large phase angle much of the body is dark")
            pg.shp_light.on_value_change(lambda e: (save_ui_state(shape_light=e.value),
                                                    ui.notify("Shape pictures drawn from now on use this light",
                                                              type="info")))
        with ui.row().classes("gap-2 items-center"):
            ui.label("Models in a shape picture:").classes("text-sm")
            pg.shp_show = ui.select(dict(_SV.SHOW), value=_SV.show_mode(ROOT)).props("dense").classes(
                "w-72").tooltip(
                "The newest two (often the two mirror pole solutions of one study); older versions are named under "
                "the picture. All models: every version, three panels per row, newest first")
            pg.shp_show.on_value_change(lambda e: save_ui_state(shape_models=e.value))
        ui.separator()
        ui.label("Hipparcos stars (Moon tab)").classes("font-semibold")
        ui.label("The brightest stars, which Gaia lacks (Aldebaran, Spica, Antares, Regulus, Pollux) or measures "
                 "poorly (many stars brighter than G ~ 5), from Hipparcos: the new reduction (van Leeuwen 2007) "
                 "with V, V-I and HD numbers of the original catalog; 117,955 stars, 8 MB from VizieR, a few "
                 "seconds. Used by the Moon search (fetched at its first run when missing).").classes(
            "text-xs text-slate-500")
        pg.hip_box = ui.column().classes("w-full gap-0")
        ui.separator()
        ui.label("Lunar limb profile (Moon tab)").classes("font-semibold")
        ui.label("The Moon's limb from LRO's laser altimeter (LOLA, NASA PDS: heights every 0.47 km) and NAIF's "
                 "lunar orientation: the mountains and valleys at the limb move a contact by seconds (more near the "
                 "cusps) and make grazes. 545 MB, one download; without it the limb is a smooth sphere (~2 s "
                 "uncertainty).").classes("text-xs text-slate-500")
        pg.limb_box = ui.column().classes("w-full gap-0")
        ui.separator()
        ui.label("Reference stations").classes("font-semibold")
        ui.label("Stations of published predictions as extra sites (header's site selector), to set our results "
                 "beside them: positions as published, height 0 (sea level); the Moon and the asteroid searches "
                 "run at them like at any site. Unticking removes exactly these sites again.").classes(
            "text-xs text-slate-500")
        pg.ref_box = ui.column().classes("w-full gap-0")
        ui.separator()
        ui.label("Occult data (optional add-on)").classes("font-semibold")
        ui.label("Asteroid data that D. Herald maintains for the Occult program, published by IOTA: infrared "
                 "diameters, H and G in two colours, asteroid satellites, the occultation results archive "
                 "(updated continuously; replaces the yearly NASA PDS extract in the favorites panel), Gaia "
                 "non-single stars. Shown with the favorites as reference; the predictions do not use them yet. "
                 "Stored in the data folder's occult_data/.").classes("text-xs text-slate-500")
        pg.occ_box = ui.column().classes("w-full gap-0")
        with ui.row().classes("items-center gap-2"):
            pg.obs_info = ui.label().classes("text-sm")
            ui.button("Check our predictions", on_click=lambda: pg.obs_check_run()).props("outline dense").tooltip(
                "Every observed event of the archive against PySyzygos's prediction for it (today's JPL orbit, the "
                "search's star corrections): observed minus predicted across and along the track. One JPL Horizons "
                "request per asteroid, two at a time: a few hours for all; Stop and run again to continue")
            ui.button("Summary", on_click=lambda: pg.obs_check_show()).props("flat dense")
        with ui.row().classes("items-center gap-2"):
            ui.button("Check for updates", on_click=lambda: pg.occ_check()).props("outline dense").tooltip(
                "Compare the installed datasets with the server's (a few small requests); changed ones can then "
                "be downloaded again")
            pg.occ_src = ui.input("Occult 'Resource Files' folder").props("dense outlined").classes("w-96")
            ui.button("Import", on_click=lambda: pg.occ_import()).props("flat dense").tooltip(
                "Copy the datasets from an Occult installation instead of downloading them (their server date is "
                "then unknown: 'Check for updates' lists them)")
        ui.separator()
        owc_panel()
        ui.separator()
        ui.label("Offline use").classes("font-semibold")
        ui.label("The pick's asteroid list (JPL SBDB) and the searches' orbit files (JPL Horizons) are cached in "
                 f"{pg.config.cache_path}, which is lost when the computer restarts where it is /dev/shm. With copies "
                 "kept here (the data folder's offline/), a pick or search without network uses them and says how "
                 "old they are: plan online, observe offline. The list is ~34 MB compressed (asteroids with "
                 "H < 17).").classes("text-xs text-slate-500")
        pg.off_chk = ui.checkbox("Keep copies of orbit downloads for use without network", value=offline.enabled())
        pg.off_info = ui.label().classes("text-sm text-slate-600 whitespace-pre-line")
        with ui.row().classes("gap-2"):
            ui.button("Copy now", on_click=lambda: pg.sys_copy()).props("outline dense").tooltip(
                "Copy what is in the cache now (the asteroid list of the last pick, the orbit files of past "
                "searches) and switch the copies on")
            ui.button("Remove copies", on_click=lambda: pg.sys_remove_ask()).props("flat dense color=negative")


def handlers(pg):
    """The system tab's functions and state, as attributes of pg."""
    async def set_distance(mode):
        """System tab: the shadow distance shown (ground / plane): saved, used by this process (favorites page, CSV
        exports) and the report runs (dist_args); both pages rebuilt."""
        from pysyzygos import report
        save_ui_state(shadow_distance=mode)
        report.DISTANCE = mode
        pg.load_favs()
        ui.notify("Shadow distance " + ("on the ground" if mode == "ground" else "in the fundamental plane")
                  + ": rebuilding the results page", type="info")
        await pg.build_report()
    pg.set_distance = set_distance

    def set_plane_view(view):
        """System tab: the side the fundamental plane is seen from (planeview: telescope / star), saved in
        gui_state.json, which the moon picture and the chord plot read when drawn; the favorite shown is redrawn."""
        save_ui_state(plane_view=view)
        from pysyzygos import favorites
        key = (getattr(pg, "fav_cur", None) or {}).get("key")
        e = next((x for x in favorites.load() if x["key"] == key), None) if key else None
        if e is not None:
            pg.fav_moon_draw(e)
        ui.notify(planeview.LABELS.get(view, view) + ": used by the moon pictures and chord plots drawn from now on",
                  type="info")
    pg.set_plane_view = set_plane_view

    def sys_refresh():
        from pysyzygos import offline
        pg.off_info.text = offline.status_text()
    pg.sys_refresh = sys_refresh

    def sys_toggle(e):
        from pysyzygos import offline
        offline.set_enabled(bool(e.value))
        pg.sys_refresh()
    pg.sys_toggle = sys_toggle

    async def sys_status():
        await run_process(PYSYZYGOS + ["setup", "--status"], pg.log)
    pg.sys_status = sys_status

    async def sys_earth():
        await run_process(PYSYZYGOS + ["setup", "--refresh-earth"], pg.log)
        await pg.sys_info_refresh()
    pg.sys_earth = sys_earth

    async def sys_sigmas():
        save_ui_state(sigma_asked=True)
        return await run_process(PYSYZYGOS + ["sigmas", "build"], pg.log)
    pg.sys_sigmas = sys_sigmas

    async def sys_copy():
        from pysyzygos import offline
        ok, n = await run.io_bound(offline.copy_now, pg.config.cache_path)
        pg.off_chk.value = offline.enabled()
        pg.sys_refresh()
        ui.notify(f"Copied: asteroid list {'yes' if ok else 'no (none in the cache: run a pick first)'}, {n} orbit files",
                  type="positive" if ok or n else "warning")
    pg.sys_copy = sys_copy

    def sys_remove_ask():
        with ui.dialog() as d, ui.card():
            ui.label("Remove all offline copies (asteroid list, orbit files)?")
            with ui.row():
                ui.button("Remove", on_click=lambda: (pg.sys_remove(), d.close())).props("color=negative")
                ui.button("Cancel", on_click=d.close).props("flat")
        d.open()
    pg.sys_remove_ask = sys_remove_ask

    def sys_remove():
        from pysyzygos import offline
        offline.remove()
        pg.off_chk.value = False
        pg.sys_refresh()
    pg.sys_remove = sys_remove

    async def sys_cache(orbits_only):
        from pysyzygos import cleanup
        n, size = await run.io_bound(cleanup.empty_cache, pg.config.cache_path, orbits_only)
        ui.notify(f"Deleted {n} {'orbit files' if orbits_only else 'cache files'} ({size / 1e6:.0f} MB)",
                  type="positive")
        await pg.sys_info_refresh()
    pg.sys_cache = sys_cache

    def sys_cache_ask():
        async def go():
            d.close()
            await pg.sys_cache(False)

        with ui.dialog() as d, ui.card():
            ui.label(f"Delete PySyzygos's cached downloads in {pg.config.cache_path} (orbit files, asteroid list, size "
                     "data)? They are downloaded again when needed; the offline copies stay.")
            with ui.row():
                ui.button("Empty cache", on_click=go).props("color=negative")
                ui.button("Cancel", on_click=d.close).props("flat")
        d.open()
    pg.sys_cache_ask = sys_cache_ask

    async def sys_maps_ask():
        from pysyzygos import favorites, mapclean
        args = (ROOT, pg.config.map_dir, getattr(pg.config, "results_db", "pysyzygos.db"), favorites.DIR)
        r = await run.io_bound(mapclean.run, *args)
        if not r["files"]:
            ui.notify(mapclean.text(r).capitalize(), type="info")
            return

        async def go():
            d.close()
            done = await run.io_bound(lambda: mapclean.run(*args, yes=True))
            ui.notify(mapclean.text(done).capitalize(), type="positive")

        with ui.dialog() as d, ui.card():
            ui.label(f"{mapclean.text(r).capitalize()}. Delete them? Files of the current results lists, the "
                     "favorites and the saved lists stay.")
            with ui.row():
                ui.button("Delete", on_click=go).props("color=negative")
                ui.button("Cancel", on_click=d.close).props("flat")
        d.open()
    pg.sys_maps_ask = sys_maps_ask

    def sys_maps_start(pending):
        """The question at a GUI start while gui_state maps_clean is not answered (unused map files were found).

        pending: dict from mapclean.run (dry run), empty when there is nothing to ask
        Returns: None
        """
        from pysyzygos import favorites, mapclean
        if not pending or load_ui_state().get("maps_clean", "ask") != "ask":
            return
        args = (ROOT, pg.config.map_dir, getattr(pg.config, "results_db", "pysyzygos.db"), favorites.DIR)

        async def answer(mode):
            d.close()
            pending.clear()                                       # asked once per start (other pages too)
            if mode in ("auto", "off"):                           # 'once' and 'later': asked again next start
                save_ui_state(maps_clean=mode)
                pg.maps_mode.value = mode
            if mode in ("auto", "once"):
                done = await run.io_bound(lambda: mapclean.run(*args, yes=True))
                ui.notify(mapclean.text(done).capitalize(), type="positive")

        with ui.dialog().props("persistent") as d, ui.card().classes("max-w-xl"):
            ui.label("Unused map files").classes("text-lg font-semibold")
            ui.label(f"The maps folder holds {mapclean.text(pending)}: maps, previews and globes of events that are "
                     "in no current results list, no favorite and no saved list (older lists and reruns). "
                     "Files of the current lists, the favorites and the saved lists always stay.")
            with ui.column().classes("gap-1"):
                ui.button("Delete them, and from now on at every start", on_click=lambda: answer("auto")
                          ).props("color=negative")
                ui.button("Delete them now, ask again next time", on_click=lambda: answer("once")).props("outline")
                ui.button("Keep them, never delete by itself", on_click=lambda: answer("off")).props("flat")
                ui.button("Decide later", on_click=lambda: answer("later")).props("flat dense")
            ui.label("Changed later in the System tab (Unused map files)").classes("text-xs text-slate-500")
        d.open()
    pg.sys_maps_start = sys_maps_start

    def cat_refresh(*_):
        """The System tab's catalog section: parts of a format-2 catalog (checkboxes), or the upgrade of an old one."""
        pg.cat_box.clear()
        d = os.path.join(ROOT, pg.cat_sel.value) if pg.cat_sel.value else None
        with pg.cat_box:
            if not d:                       # no catalog yet: the download and build below must still show
                ui.label("No star catalog yet: download the ready-made one below (Download; G \u2264 16 is the "
                         "usual choice), or run the data setup (pysyzygos setup; Windows: Start menu \u2192 "
                         "PySyzygos \u2192 Data setup)").classes("text-sm text-red-700")
            elif starcat.is_format2(d):
                st = starcat.status(d)
                v, newer = starcat.data_version(d), starcat.update_available(d)
                ui.label(f"{pg.cat_sel.value}: data version {v} ({starcat.DATA_TEXT.get(v, '')}), G \u2264 "
                         f"{st['gmax']:g}, {st['n_stars'] / 1e6:.1f} M stars, {st['gb']:.1f} GB"
                         + ("" if newer else " \u2014 the latest")).classes("text-sm text-slate-700")
                if newer:
                    with ui.row().classes("items-center gap-3"):
                        ui.label(f"Data version {newer} is published: {starcat.DATA_TEXT.get(newer, '')}, and the "
                                 f"star names (xref). The parts that changed are downloaded next to this one and "
                                 f"swapped in.").classes("text-sm text-amber-800")
                        upd_del = ui.checkbox("delete the previous version afterwards", value=True).props("dense")
                        ui.button(f"Update to {newer}", on_click=lambda: pg.cat_update(pg.cat_sel.value, upd_del.value)
                                  ).props("color=primary dense")
                ready = float(st["gmax"]) in starcat.ZENODO_STEM
                ui.checkbox(f"core ({starcat.group_bytes(d, 'core') / 1e9:.1f} GB): {starcat.GROUP_TEXT['core']}",
                            value=True).props("dense disable")
                off = starcat.disabled_groups(d)
                for g in starcat.GROUPS:
                    have = g in st["groups"]
                    size = starcat.group_bytes(d, g) / 1e9 if have else None
                    off_gb = (os.path.getsize(os.path.join(d, f"{g}.npy{starcat.OFF}")) / 1e9 if g in off else None)
                    label = (f"{g}" + (f" ({size:.1f} GB)" if have else
                                       f" (switched off, files kept: {off_gb:.1f} GB)" if g in off else "")
                             + f": {starcat.GROUP_TEXT[g]}")
                    cb = ui.checkbox(label, value=have).props("dense")
                    if not have and not ready and g not in off and g != "xref":   # xref: built here if needed
                        cb.set_enabled(False)
                        cb.tooltip("This catalog was built from ESA's files: a part comes only with a new build "
                                   "(pysyzygos catalog build writes all parts)")
                    cb.on_value_change(lambda e, g=g: pg.cat_part(d, g, e.value))
                if not starcat.is_dr3(d):                   # DR4: the binary stars' orbits (nssorbits, 2026-12-12)
                    from pysyzygos import nssorbits
                    with ui.row().classes("items-center gap-3"):
                        if nssorbits.installed(d):
                            try:
                                m = json.load(open(nssorbits.paths(d)[2]))
                                txt = (f"binary-star orbits: {m.get('orbits', 0) + m.get('orbits_poor', 0):,} orbits, "
                                       f"{m.get('accelerations', 0):,} accelerations (built {str(m.get('when', ''))[:10]})")
                            except (OSError, ValueError):
                                txt = "binary-star orbits: built"
                            ui.label(txt).classes("text-sm text-slate-700")
                        else:
                            ui.label("binary-star orbits: not built. About 8 % of the stars have Gaia DR4 orbit or "
                                     "acceleration solutions; without them they are taken as single stars (a note in "
                                     "the report's Warnings).").classes("text-sm text-amber-800")
                            ui.button("Build binary-star orbits", on_click=lambda: pg.cat_nss(pg.cat_sel.value)).props(
                                "color=primary dense").tooltip(
                                "Fetches the orbits and accelerations of this catalog's binary stars from ESA's DR4 "
                                "files (only the needed columns, about 1 GB; a few minutes, longer on a slow link; "
                                "the log shows the progress). Needs the package pyarrow.")
            else:
                st = pg.gaia_local.status(d)
                ui.label(f"{pg.cat_sel.value}: G \u2264 {st.get('gmax', 0):g}, {st['gb']:.1f} GB, the old format (before "
                         f"1.3.0)").classes("text-sm text-slate-700")
                ui.label("The new format: one sort order for every lookup (no separate pick index), the high-RUWE and "
                         "2-parameter stars included, and optional parts: Gaia's errors and flags (quality), colours "
                         "and radial velocities (extras), UCAC4 / Tycho-2 / Hipparcos names (xref). G \u2264 16 is "
                         "ready-made on Zenodo and the mirror; other limits are built "
                         "from ESA's files (about 2 h). It is installed next to the old one and swapped in; the old "
                         "one is kept as <folder>.old until you delete it.").classes("text-xs text-slate-500")
                with ui.row().classes("items-center gap-3"):
                    up_parts = ui.select({"quality,xref": "core + quality + star names (recommended)",
                                          "quality": "core + quality", "none": "core only",
                                          "all": "all parts (+ extras, star names)"},
                                         value="quality,xref").props("dense outlined")
                    up_del = ui.checkbox("delete the old catalog when the new one is in place", value=True).props(
                        "dense")
                    ui.button("Upgrade the catalog", on_click=lambda: pg.cat_upgrade_ask(
                        pg.cat_sel.value, up_parts.value, up_del.value)).props("outline dense")
            for old in sorted(f for f in os.listdir(ROOT) if f.startswith("gaia_dr3_") and f.endswith(".old")):
                with ui.row().classes("items-center gap-2"):
                    ui.label(f"{old}: the catalog before the upgrade").classes("text-sm text-slate-600")
                    ui.button("Delete", on_click=lambda o=old: pg.cat_delete_old(o)).props("flat dense color=negative")
            # the ready-made catalogs (Zenodo / mirrors): sizes, installed or not, download (ready_made / start_build)
            with ui.row().classes("items-center gap-3 mt-2"):
                ui.label("Ready-made catalogs (Zenodo, mirror)").classes("text-sm font-medium")
                ui.button("Check online", on_click=lambda: pg.cat_ready_check()).props("flat dense")
            pg.cat_ready = ui.column().classes("w-full gap-1")
            pg.cat_ready_draw(READY["info"] or starcat.ready_made(online=False), READY["online"])
            pg.cat_pub = ui.column().classes("w-full gap-1")              # catalogs listed on the mirror (DR4)
            pg.cat_pub_draw(READY.get("published"))
            # another limit (G 18, ...): built from ESA's files in the background (build_state / start_build)
            ui.label("Build a catalog with another limit (from ESA's files, in the background; G \u2264 16 and "
                     "18.7 are ready-made: downloaded from Zenodo instead, all parts)").classes(
                "text-sm font-medium mt-2")
            ui.label("Reads all of ESA's Gaia DR3 files whatever the limit (753 GB of downloads): hours (G \u2264 16 "
                     "took 1 h 49 min, G \u2264 18 holds ~4\u00d7 the stars). It runs on its own: searches and picks "
                     "can run meanwhile, and it goes on when the GUI restarts; a stopped build resumes where it stopped. "
                     "Then choose it in the header's catalog selector.").classes("text-xs text-slate-500")
            last = load_ui_state().get("catalog_build") or {}          # the form as last used (gui_state.json)
            if not last:                                               # else the build in the state file, if DR4
                bs = build_state() or {}
                last = dict(release=bs.get("release", "dr3"), gmax=bs.get("gmax", 18.0),
                            workers=bs.get("workers", 6)) if bs.get("release") == "dr4" else {}
            with ui.row().classes("items-end gap-3"):
                b_rel = ui.select({"dr3": "Gaia DR3", "dr4": "Gaia DR4 (experimental)"},
                                  value=last.get("release", "dr3"), label="Release").classes("w-48")
                b_g = ui.number("G limit", value=float(last.get("gmax", 18.0)), min=12.0, max=21.0, step=0.1,
                                format="%.1f").classes("w-24")
                b_dir = ui.input("Folder", value=build_folder(float(last.get("gmax", 18.0)),
                                                              last.get("release", "dr3"))).classes("w-48")
                b_w = ui.number("Downloads at once", value=int(last.get("workers", 6)), min=1, max=16, step=1,
                                format="%d").classes("w-36")
                b_x = ui.checkbox("star names (UCAC4 / Tycho / HIP)", value=True).props("dense")
                def refolder(*_):
                    b_dir.set_value(build_folder(b_g.value or 18.0, b_rel.value))
                    save_ui_state(catalog_build=dict(release=b_rel.value, gmax=float(b_g.value or 18.0),
                                                     workers=int(b_w.value or 6)))
                b_g.on_value_change(refolder)
                b_w.on_value_change(refolder)
                ui.button("Build in the background", on_click=lambda: pg.cat_build_start(
                    b_dir.value, b_g.value, b_w.value, b_x.value, b_rel.value)).props("outline dense")
            dr4_note = ui.label(
                "EXPERIMENTAL — to be tested: Gaia DR4 (released 2026-12-02; epoch J2017.5, new source ids). "
                "Reads only the needed columns of ESA's Parquet files (~31 % of 581 GB for the whole sky: ~180 GB; "
                "G ≤ 16 is the same download as G ≤ 14), then fills the proper motions ESA's DR4 misses for "
                "~3.5 M binary-star sources from its NSS tables. Star names (UCAC4 / Tycho-2 / HIP): through ESA's "
                "DR3-to-DR4 table (~16 GB) and the names of a DR3 catalog you have (with its star-names part, G limit "
                "at least this one's). Left out for now (Gaia DR3 only): the UCAC proper motions of the 2-parameter "
                "stars, the Gaia archive online check; Occult/OWC match stars by DR3 ids. Compare its events with a "
                "DR3 catalog's before relying on it.").classes("text-xs text-orange-800")

            def rel_changed(*_):
                dr4 = b_rel.value == "dr4"
                dr4_note.set_visibility(dr4)
                refolder()
            b_rel.on_value_change(rel_changed)
            rel_changed()
            with ui.row().classes("items-center gap-2 w-full") as pg.cat_build_row:
                pg.cat_build_lbl = ui.label("").classes("text-sm text-slate-700 grow")
                ui.button("Log", on_click=lambda: pg.cat_build_log()).props("flat dense")
                pg.cat_build_stop = ui.button("Stop", on_click=lambda: pg.cat_build_stop_ask()).props(
                    "flat dense color=negative")
                pg.cat_build_retry = ui.button("Retry the missing steps", on_click=lambda: pg.cat_build_retry_go()
                                               ).props("outline dense color=primary")
                pg.cat_build_clear = ui.button("Clear", on_click=lambda: pg.cat_build_dismiss()).props("flat dense")
            pg.cat_build_steps = ui.html("").classes("text-xs")
            pg.cat_build_tick()
    pg.cat_refresh = cat_refresh

    READY = {"info": None, "online": False}         # the last check of the ready-made catalogs (for redraws)
    PARTS = {"quality,xref": "core + quality + star names (recommended)", "quality": "core + quality",
             "none": "core only", "quality,extras,xref": "all parts"}

    def installed(g):
        """Folders in the data folder holding a format-2 catalog of limit g."""
        return [f for f in sorted(os.listdir(ROOT)) if f.startswith("gaia_dr3_") and not f.endswith((".old", ".new"))
                and starcat.is_format2(os.path.join(ROOT, f))
                and abs(float(starcat._manifest(os.path.join(ROOT, f)).get("gmax", -1)) - g) < 1e-9]

    def cat_ready_draw(info, online):
        """One line per ready-made limit: part sizes, where it is (after Check online), installed folder or
        Download with a choice of parts."""
        pg.cat_ready.clear()
        with pg.cat_ready:
            for g, parts in info.items():
                have = installed(g)
                sizes = " \u00b7 ".join(f"{p} {e['size'] / 1e9:.1f} GB" if e["size"] else f"{p} ?"
                                         for p, e in parts.items())
                if online:
                    core = parts["core"]
                    where = ", ".join((["Zenodo"] if core["zenodo"] else []) + core["mirrors"]) or "not available"
                else:
                    where = "Check online for availability"
                known = g in starcat.ZENODO_STEM
                with ui.row().classes("items-center gap-3"):
                    ui.label(f"G \u2264 {g:g}").classes("text-sm font-medium w-16")
                    ui.label(f"{sizes} \u2014 {where}" + ("" if known else " (new: not known to this version)")
                             ).classes("text-sm " + ("text-slate-700" if not online or where != "not available"
                                                     else "text-slate-400"))
                    if have:
                        ui.label(f"installed: {', '.join(have)}").classes("text-sm text-green-800")
                    elif not online or where != "not available":
                        sel = ui.select(PARTS, value="quality,xref").props("dense outlined").classes("w-72")
                        ui.button("Download", on_click=lambda g=g, sel=sel: pg.cat_ready_get(g, sel.value, info)
                                  ).props("outline dense color=primary")
    pg.cat_ready_draw = cat_ready_draw

    PUB_PARTS = {"quality,xref": "core + quality + star names (recommended)", "quality": "core + quality",
                 "none": "core only", "quality,extras,xref": "all parts"}

    def cat_pub_draw(entries):
        """The non-DR3 catalogs listed on the mirror (catalogs.json, `catalog publish`): one line each, installed
        folder or Download; nothing before Check online."""
        pg.cat_pub.clear()
        if entries is None:
            return
        with pg.cat_pub:
            other = [e for e in entries if e.get("release") != starcat.RELEASE]
            if not other:
                ui.label("No Gaia DR4 catalog on the mirror yet").classes("text-sm text-slate-400")
            for e in other:
                g = float(e["gmax"])
                sizes = " \u00b7 ".join(f"{p['part']} {p['bytes'] / 1e9:.1f} GB" for p in e["parts"])
                have = [f for f in sorted(os.listdir(ROOT)) if starcat.is_format2(os.path.join(ROOT, f))
                        and starcat._manifest(os.path.join(ROOT, f)).get("build_id") == e.get("build_id")]
                with ui.row().classes("items-center gap-3"):
                    ui.label(f"{e['release'].replace('Gaia ', '')} G \u2264 {g:g}").classes("text-sm font-medium w-24")
                    ui.label(f"{e.get('n_stars', 0) / 1e6:.1f} M stars \u00b7 {sizes} \u2014 mirror, published "
                             f"{str(e.get('published', ''))[:10]}" + (" \u00b7 experimental" if e.get("experimental")
                                                                         else "")).classes("text-sm text-slate-700")
                    if have:
                        ui.label(f"installed: {', '.join(have)}").classes("text-sm text-green-800")
                    else:
                        sel = ui.select(PUB_PARTS, value="quality,xref").props("dense outlined").classes("w-72")
                        ui.button("Download", on_click=lambda e=e, sel=sel: pg.cat_pub_get(e, sel.value)
                                  ).props("outline dense color=primary")
    pg.cat_pub_draw = cat_pub_draw

    def cat_pub_get(e, parts):
        """Download a catalog listed on the mirror into a new folder in the background (catalog fetch --release)."""
        want = ["core"] + [p for p in parts.split(",") if p != "none"]
        gb = sum(p["bytes"] for p in e["parts"] if p["part"] in want) / 1e9
        free = shutil.disk_usage(ROOT).free / 1e9
        if free < 2.4 * gb:
            ui.notify(f"Not enough disk space: about {2.4 * gb:.0f} GB needed while unpacking, {free:.0f} GB free",
                      type="warning")
            return
        st = build_state()
        if st and pid_alive(st["pid"]):
            ui.notify(f"A build or download is running ({st['dir']}): one at a time", type="warning")
            return
        rel = e["release"].replace("Gaia ", "").lower()
        g = float(e["gmax"])
        folder = build_folder(g, rel)
        start_build(folder, g, xref="xref" in parts, fetch=True, groups=parts, release=rel)
        ui.notify(f"Downloading {e['release']} G \u2264 {g:g} ({gb:.1f} GB) into {folder} in the background; "
                  f"progress below", type="positive", multi_line=True)
        BUILD["running"] = True
        pg.cat_build_tick()
    pg.cat_pub_get = cat_pub_get

    async def cat_ready_check():
        """Ask Zenodo (newest version) and the mirrors what is ready-made."""
        n = ui.notification("Asking Zenodo and the mirror \u2026", spinner=True, timeout=None)
        try:
            READY["published"] = await run.io_bound(starcat.published)
        except Exception:                                # the mirror's list: optional
            READY["published"] = []
        pg.cat_pub_draw(READY["published"])
        try:
            READY["info"] = await run.io_bound(starcat.ready_made, True)
            READY["online"] = True
        except Exception as e:                       # Zenodo down: the mirrors were not asked either
            n.dismiss()
            ui.notify(f"Zenodo did not answer ({str(e)[:100]}); sizes as known to this version", type="warning")
            return
        n.dismiss()
        pg.cat_ready_draw(READY["info"], True)
    pg.cat_ready_check = cat_ready_check

    def cat_ready_get(g, parts, info):
        """Download a ready-made catalog into a new folder in the background (as a build: progress, Stop, Log)."""
        gb = sum((info[g][p]["size"] or 0) for p in ["core"] + [p for p in parts.split(",") if p != "none"]) / 1e9
        free = shutil.disk_usage(ROOT).free / 1e9
        if gb and free < 2.4 * gb:
            ui.notify(f"Not enough disk space: about {2.4 * gb:.0f} GB needed while unpacking, {free:.0f} GB free",
                      type="warning")
            return
        st = build_state()
        if st and pid_alive(st["pid"]):
            ui.notify(f"A build or download is running ({st['dir']}): one at a time", type="warning")
            return
        folder = build_folder(g)
        st = start_build(folder, g, xref="xref" in parts, fetch=True, groups=parts)
        ui.notify(f"Downloading G \u2264 {g:g} ({gb:.1f} GB) into {folder} in the background; progress below",
                  type="positive", multi_line=True)
        BUILD["running"] = True
        pg.cat_build_tick()
    pg.cat_ready_get = cat_ready_get

    BUILD = {"running": None}                       # the last seen state: a finished build refreshes the header once

    def cat_build_tick():
        """The background build's progress line (every 10 s, and when the section is drawn)."""
        st = build_state()
        row = getattr(pg, "cat_build_row", None)
        if row is None:
            return
        row.set_visibility(st is not None)
        if st is None:
            return
        running, text = build_progress(st)
        pg.cat_build_lbl.text = text
        pg.cat_build_lbl.classes(replace="text-sm grow " + ("text-slate-700" if running else
                                 "text-green-800" if starcat.is_format2(os.path.join(ROOT, st["dir"])) else "text-amber-800"))
        pg.cat_build_stop.set_visibility(running)
        pg.cat_build_clear.set_visibility(not running)
        todo = (starcat.is_format2(os.path.join(ROOT, st["dir"])) or st.get("fetch")) and pending(st)
        pg.cat_build_retry.set_visibility(not running and bool(todo))
        mark = {"done": ("\u2713", "text-green-800"), "pending": ("\u2026" if running else "\u2717", "text-amber-800"),
                "skipped": ("\u2013", "text-slate-500")}
        pg.cat_build_steps.set_content("<br>".join(
            f'<span class="{mark[state][1]}">{mark[state][0]} {html.escape(step)}: {state}'
            f'{" (" + html.escape(detail) + ")" if detail else ""}</span>' for step, state, detail in steps_of(st))
            if not (st.get("fetch") and not starcat.is_format2(os.path.join(ROOT, st["dir"]))) else "")
        if BUILD["running"] and not running:          # just finished or stopped: the header lists it
            if hasattr(pg, "catalog_refresh"):
                pg.catalog_refresh()                     # the runs' check (Pick, Search) knows it as complete
            opts = catalog_options()
            ok = starcat.is_format2(os.path.join(ROOT, st["dir"]))
            first = ok and not pg.cat_sel.value and st["dir"] in opts   # the first catalog: selected at once
            pg.cat_sel.set_options(opts, value=pg.cat_sel.value if pg.cat_sel.value in opts else
                                   st["dir"] if first else None)
            ui.notify(f"Catalog {st['dir']} is ready" + (" and selected in the header" if first else
                                                          ": choose it in the header") if ok else
                      f"The build of {st['dir']} stopped (see Log); Build again to resume",
                      type="positive" if ok else "warning", timeout=0, close_button=True)
        BUILD["running"] = running
    pg.cat_build_tick = cat_build_tick

    def cat_build_start(folder, g, workers, xref, release="dr3"):
        folder = str(folder or "").strip()
        st = build_state()
        if st and pid_alive(st["pid"]):
            ui.notify(f"A build is running ({st['dir']}): one at a time", type="warning")
            return
        prefix = f"gaia_{release}_"
        if not folder.startswith(prefix) or os.sep in folder or "/" in folder:
            ui.notify(f"The folder's name starts with {prefix} (e.g. {prefix}g18), in the data folder", type="warning")
            return
        if release == "dr4":
            try:
                import pyarrow  # noqa: F401
            except ImportError:
                ui.notify("The Gaia DR4 build needs pyarrow: pip install pyarrow (or uv sync --extra dr4 in a clone), "
                          "then restart PySyzygos", type="warning", multi_line=True, timeout=0, close_button=True)
                return
        d = os.path.join(ROOT, folder)
        if starcat.is_format2(d) and not any(state == "pending" for _, state, _ in starcat.build_steps(d, xref=bool(xref))):
            ui.notify(f"{folder} is a complete catalog already", type="warning")
            return
        if not starcat.is_format2(d) and os.path.isfile(os.path.join(d, "catalog.json")):
            ui.notify(f"{folder} holds a catalog of the old format: choose another folder", type="warning")
            return
        st = start_build(folder, float(g or 18.0), int(workers or 6), bool(xref), release=release)
        ui.notify(f"Building {folder} (G \u2264 {st['gmax']:g}) in the background; progress below, output in {st['log']}",
                  type="positive", multi_line=True)
        BUILD["running"] = True
        pg.cat_build_tick()
    pg.cat_build_start = cat_build_start

    def cat_build_retry_go():
        """The same build again: the finished steps are skipped, the pending ones tried once more."""
        st = build_state()
        if st and st.get("fetch"):                    # a stopped download: resumed (the .part file is kept)
            start_build(st["dir"], st["gmax"], xref=st.get("xref", True), fetch=True, groups=st.get("groups"),
                        release=st.get("release", "dr3"))
            BUILD["running"] = True
            pg.cat_build_tick()
        elif st:
            pg.cat_build_start(st["dir"], st["gmax"], st.get("workers", 6), st.get("xref", True),
                               st.get("release", "dr3"))
    pg.cat_build_retry_go = cat_build_retry_go

    def cat_build_stop_ask():
        st = build_state()
        if not st:
            return

        def go():
            d.close()
            stop_build(st)
            ui.notify(f"Stopping the build of {st['dir']}; Build again to resume", type="warning")
            ui.timer(2.0, pg.cat_build_tick, once=True)
        with ui.dialog() as d, ui.card():
            ui.label(f"Stop the build of {st['dir']}? The files done so far are kept: building the same folder "
                     f"again resumes.")
            with ui.row():
                ui.button("Stop the build", on_click=go).props("color=negative")
                ui.button("Cancel", on_click=d.close).props("flat")
        d.open()
    pg.cat_build_stop_ask = cat_build_stop_ask

    def cat_build_dismiss():
        try:
            os.remove(os.path.join(ROOT, BUILD_STATE))
        except OSError:
            pass
        BUILD["running"] = None
        pg.cat_build_tick()
    pg.cat_build_dismiss = cat_build_dismiss

    def cat_build_log():
        st = build_state()
        if not st:
            return
        with ui.dialog() as d, ui.card().classes("w-[90vw] max-w-[1100px]"):
            ui.label(f"{st['log']} (last lines)").classes("font-semibold")
            ui.code("\n".join(log_tail(st["log"], 60)) or "(empty)").classes("w-full text-xs")
            ui.button("Close", on_click=d.close).props("flat")
        d.open()
    pg.cat_build_log = cat_build_log

    def planets_refresh(*_):
        from pysyzygos import bodies
        pg.planets_box.clear()
        with pg.planets_box:
            for g, fname, size, have, n in bodies.kernels_status(ROOT):
                label = f"{g.capitalize()} system ({fname}, " + (f"{n / 1e9:.2f} GB)" if have else f"{size})")
                cb = ui.checkbox(label, value=have).props("dense")
                cb.on_value_change(lambda e, g=g, fname=fname: pg.planet_kernel(g, fname, e.value))
    pg.planets_refresh = planets_refresh

    async def planet_kernel(g, fname, on):
        from pysyzygos import bodies
        if on:
            ui.notify(f"Downloading {fname} from NAIF (see the log; large files take a while)")
            await run_process(PYSYZYGOS + ["planets", "add", g], pg.log)
            pg.planets_refresh()
            await pg.sys_info_refresh()
            return

        async def go(delete):
            dlg.close()
            if delete:
                await run.io_bound(bodies.remove_naif, g, ROOT)
                ui.notify(f"{fname} deleted: {g.capitalize()} positions now from JPL Horizons", type="positive")
            pg.planets_refresh()
            await pg.sys_info_refresh()

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-lg"):
            ui.label(f"Delete {fname}?").classes("font-semibold")
            ui.label(f"Searches of the {g.capitalize()} system then take the positions from JPL Horizons (needs the "
                     f"network). Ticking it again downloads the file anew from NAIF.").classes("text-sm")
            with ui.row():
                ui.button("Delete", on_click=lambda: go(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: go(False)).props("flat")
        dlg.open()
    pg.planet_kernel = planet_kernel

    def occ_refresh(*_):
        from pysyzygos import occultdata
        pg.occ_box.clear()
        with pg.occ_box:
            for s in occultdata.status():
                when = (s["server_date"][5:16] if s["server_date"] else "imported" if s["source"] else "")
                label = (f"{s['key']}: {s['text']} (" + (f"{s['bytes'] / 1e6:.1f} MB, {when})" if s["installed"]
                                                          else f"{s['zip']})"))
                cb = ui.checkbox(label, value=s["installed"]).props("dense")
                cb.on_value_change(lambda e, k=s["key"]: pg.occ_toggle(k, e.value))
        from pysyzygos import observed
        st = observed.status()
        pg.obs_info.text = ("Observed events: download 'observations' above" if st is None else
                            f"Observed events: {st['events']} until {st['events_until']} (Results tab, Show: Observed "
                            f"events)" + (f"; predictions checked {st['checked']}" if st.get("checked") else ""))
    pg.occ_refresh = occ_refresh

    def si_refresh(*_):
        from pysyzygos import starinfo
        pg.si_box.clear()
        with pg.si_box:
            for s in starinfo.status(ROOT):
                if s["installed"]:
                    label = (f"local copy of {s['name'].upper()}: {s['rows']:,} rows, {s['bytes'] / 1e6:.0f} MB, "
                             f"server date {(s['server_date'] or '?')[5:16]}"
                             + (f", brighter than {s['mag_max']:g} mag" if s.get("mag_max") else ""))
                else:
                    label = f"local copy of {s['name'].upper()}: {s['text']} ({s['approx']})"
                cb = ui.checkbox(label, value=s["installed"]).props("dense")
                cb.on_value_change(lambda e, k=s["name"]: pg.si_toggle(k, e.value))
    pg.si_refresh = si_refresh

    async def si_toggle(name, on):
        from pysyzygos import starinfo
        if on:
            ui.notify(f"Downloading {name.upper()} (see the log)")
            await run_process(PYSYZYGOS + ["star-info", "add", name], pg.log)
            pg.si_refresh()
            return

        async def go(delete):
            dlg.close()
            if delete:
                await run.io_bound(starinfo.remove, name, ROOT)
                ui.notify(f"Local {name.upper()} deleted: look-ups go online", type="positive")
            pg.si_refresh()

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-lg"):
            ui.label(f"Delete the local copy of {name.upper()}?").classes("font-semibold")
            ui.label("The look-ups then ask VizieR online; ticking it again downloads it anew.").classes("text-sm")
            with ui.row():
                ui.button("Delete", on_click=lambda: go(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: go(False)).props("flat")
        dlg.open()
    pg.si_toggle = si_toggle

    def shp_refresh(*_):
        """Draw the Shape models block: one checkbox per source (shapemodels.SOURCES) with what it holds."""
        from pysyzygos import shapemodels as SM
        pg.shp_box.clear()
        with pg.shp_box:
            for src, on, text in SM.status(ROOT):
                info = SM.SOURCES[src]
                with ui.column().classes("w-full gap-0"):
                    cb = ui.checkbox(info["title"] + (f" ({info['size']})" if info.get("size") else ""),
                                     value=on).props("dense")
                    cb.on_value_change(lambda e, src=src: pg.shp_toggle(src, e.value))
                    if info.get("text"):
                        ui.label(info["text"]).classes("text-xs text-slate-600 ml-8")
                    ui.label(text.split(": ", 1)[-1]).classes("text-xs text-slate-500 ml-8")
            ui.label("More sources: a recipe (JSON: where the files are, which format; no program code) makes a "
                     "collection a source here. Discover reads a web page, a shape file or a zip and drafts one; a "
                     "draft is used only after you check and save it.").classes("text-xs text-slate-500 mt-2")
            with ui.row().classes("items-center gap-2 w-full"):
                addr = ui.input("Address of a shape collection, file or zip").props("dense clearable").classes(
                    "grow")
                ui.button("Discover", on_click=lambda: pg.shp_discover(addr.value)).props("outline dense")
            from pysyzygos import shaperecipes as SR
            for path in SR.drafts(ROOT):
                with ui.row().classes("items-center gap-2"):
                    ui.label(f"draft: {os.path.basename(path)}").classes("text-xs")
                    ui.button("Edit", on_click=lambda p=path: pg.shp_recipe_edit(p)).props("flat dense")
    pg.shp_refresh = shp_refresh

    async def shp_discover(address):
        """Draft a recipe from an address (network only, no SPICE: in this process) and open it in the editor."""
        from pysyzygos import shaperecipes as SR
        address = (address or "").strip()
        if not address.startswith(("https://", "http://")):
            ui.notify("An https or http address, please", type="warning")
            return
        ui.notify(f"Reading {address} ...")
        try:
            res = await run.io_bound(SR.discover, address, None, lambda s: None)
        except (OSError, ValueError) as e:
            ui.notify(f"Not read: {e}", type="negative", timeout=8000)
            return
        path = SR.save_draft(ROOT, res)
        with pg.shp_box.parent_slot.parent:                      # the block is redrawn: its buttons go away
            pg.shp_refresh()
            pg.shp_recipe_edit(path)
    pg.shp_discover = shp_discover

    def shp_recipe_edit(path):
        """The draft editor: discover's report, the recipe as JSON; Check (validate), Save as recipe (when valid:
        <key>.json, the draft removed), Delete draft."""
        from pysyzygos import shaperecipes as SR, shapemodels as SM
        try:
            with open(path, encoding="utf-8") as f:
                draft = json.load(f)
        except (OSError, ValueError) as e:
            ui.notify(f"{os.path.basename(path)} not read: {e}", type="negative")
            return
        report = draft.pop("_report", [])
        anchor = pg.shp_box.parent_slot.parent                   # stays when the block is redrawn

        def parsed():
            try:
                r = json.loads(box.value)
            except ValueError as e:
                msg.set_text(f"Not valid JSON: {e}")
                return None, ["JSON"]
            return r, SR.validate(r)

        def check():
            r, bad = parsed()
            if r is not None:
                msg.set_text("Usable." if not bad else "To fix: " + "; ".join(bad))

        def save():
            r, bad = parsed()
            if r is None or bad:
                msg.set_text("To fix first: " + "; ".join(bad))
                return
            r = {k: v for k, v in r.items() if not k.startswith("_")}
            SM._write_json(os.path.join(SR.folder(ROOT), f"{r['key']}.json"), r)
            try:
                os.remove(path)
            except OSError:
                pass
            d.close()
            with anchor:
                pg.shp_refresh()
                ui.notify(f"Recipe {r['key']} saved: switch it on in the list", type="positive")

        def delete():
            try:
                os.remove(path)
            except OSError:
                pass
            d.close()
            with anchor:
                pg.shp_refresh()

        with anchor, ui.dialog() as d, ui.card().classes("w-[56rem] max-w-full"):
            ui.label(f"Draft recipe {os.path.basename(path)}").classes("text-lg font-semibold")
            if report:
                ui.html("<pre style='white-space:pre-wrap;font-size:12px;margin:0'>"
                        + html.escape("\n".join(report)) + "</pre>").classes("w-full bg-slate-50 p-2 rounded")
            ui.label("Fill in what it asks for ('(fill in ...)'), and compare units, spin convention and time scale "
                     "with the source's own documentation. URLs may hold {number}, {id}, {model}.").classes("text-xs")
            box = ui.textarea(value=json.dumps(draft, indent=1)).props("outlined autogrow").classes(
                "w-full font-mono text-xs")
            msg = ui.label("").classes("text-sm text-amber-800")
            with ui.row():
                ui.button("Check", on_click=check).props("outline")
                ui.button("Save as recipe", on_click=save).props("color=primary")
                ui.button("Delete draft", on_click=delete).props("flat color=negative")
                ui.button("Close", on_click=d.close).props("flat")
        check()
        d.open()
    pg.shp_recipe_edit = shp_recipe_edit

    async def shp_toggle(src, on):
        """Switch a shape-model source on (pysyzygos shapes add: downloads what it needs) or off (asks, deletes)."""
        from pysyzygos import shapemodels as SM
        if on:
            ui.notify(f"{SM.SOURCES[src]['title']}: downloading (see the log)")

            async def done(rc):
                pg.shp_refresh()
                if rc == 0:
                    ui.notify("Shape models on: the '3D' links appear in Results and Favorites when their page is "
                              "built next", type="positive", multi_line=True)
            await run_process(PYSYZYGOS + ["shapes", "add", src], pg.log, on_done=done)
            return

        async def go(delete):
            dlg.close()
            if delete:
                await run.io_bound(SM.remove, ROOT, src)
                ui.notify(f"{SM.SOURCES[src]['title']}: switched off, its models deleted", type="positive")
            pg.shp_refresh()

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-lg"):
            ui.label(f"Switch off {SM.SOURCES[src]['title']}?").classes("font-semibold")
            ui.label("Its models are deleted; switching it on again downloads them anew.").classes("text-sm")
            with ui.row():
                ui.button("Delete", on_click=lambda: go(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: go(False)).props("flat")
        dlg.open()
    pg.shp_toggle = shp_toggle

    def hip_refresh(*_):
        from pysyzygos import hipparcos
        pg.hip_box.clear()
        with pg.hip_box:
            cb = ui.checkbox(hipparcos.status(ROOT).replace(f" ({hipparcos.folder(ROOT)})", ""),
                             value=hipparcos.installed(ROOT)).props("dense")
            cb.on_value_change(lambda e: pg.hip_toggle(e.value))
    pg.hip_refresh = hip_refresh

    async def hip_toggle(on):
        from pysyzygos import hipparcos
        if on:
            ui.notify("Downloading the Hipparcos stars (see the log)")
            await run_process(PYSYZYGOS + ["hipparcos", "add"], pg.log)
            pg.hip_refresh()
            return

        async def go(delete):
            dlg.close()
            if delete:
                await run.io_bound(hipparcos.remove, ROOT)
                ui.notify("Hipparcos stars deleted: the Moon search fetches them again at its next run",
                          type="positive")
            pg.hip_refresh()

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-lg"):
            ui.label("Delete the Hipparcos stars?").classes("font-semibold")
            ui.label("Without them the Moon search misses the brightest stars; it downloads them again at its next "
                     "run (8 MB).").classes("text-sm")
            with ui.row():
                ui.button("Delete", on_click=lambda: go(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: go(False)).props("flat")
        dlg.open()
    pg.hip_toggle = hip_toggle

    def limb_refresh(*_):
        from pysyzygos import limb
        pg.limb_box.clear()
        st = limb.status(ROOT)
        with pg.limb_box:
            cb = ui.checkbox("LOLA LDEM_64 limb profile: " + ("installed" if st["ok"] else "not installed"),
                             value=st["ok"]).props("dense")
            cb.on_value_change(lambda e: pg.limb_toggle(e.value))
    pg.limb_refresh = limb_refresh

    async def limb_toggle(on):
        from pysyzygos import limb
        if on:
            if limb.installed(ROOT):
                return
            ui.notify("Downloading the lunar limb profile, 545 MB (see the log)")
            await run_process(PYSYZYGOS + ["limb", "add"], pg.log)
            pg.limb_refresh()
            return
        if not limb.installed(ROOT) and not os.path.isdir(limb.folder(ROOT)):
            return

        async def go(yes):
            dlg.close()
            if yes:
                await run.io_bound(limb.remove, ROOT)
                ui.notify("Limb profile deleted: the Moon search uses the smooth limb", type="positive")
            pg.limb_refresh()

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-lg"):
            ui.label("Delete the lunar limb profile (545 MB)?").classes("font-semibold")
            ui.label("The Moon search then uses a smooth limb (times ~2 s less certain, no grazes); ticking it again "
                     "downloads it anew.").classes("text-sm")
            with ui.row():
                ui.button("Delete", on_click=lambda: go(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: go(False)).props("flat")
        dlg.open()
    pg.limb_toggle = limb_toggle

    def ref_refresh(*_):
        from pysyzygos import refsites
        pg.ref_box.clear()
        with pg.ref_box:
            for gid, g in refsites.groups().items():
                have = refsites.installed(pg.sites, gid)
                cb = ui.checkbox(f"{g['title']} ({len(g['stations'])}: "
                                 f"{', '.join(s['station'] for s in g['stations'][:4])}, ...)"
                                 + (f": {len(have)} in your sites" if have else ""), value=bool(have)).props("dense")
                cb.tooltip(g["source"])
                cb.on_value_change(lambda e, k=gid: pg.ref_toggle(k, e.value))
    pg.ref_refresh = ref_refresh

    async def ref_toggle(gid, on):
        from pysyzygos import refsites
        from pysyzygos.sitesfile import save_sites

        def store(msg):
            save_sites(pg.sites, pg.state.get("default", pg.default_site))
            pg.sel.options = list(pg.sites)
            pg.sel.update()
            ui.notify(msg, type="positive")
            pg.ref_refresh()

        if on:
            if refsites.installed(pg.sites, gid):
                return
            added, skipped = refsites.add(pg.sites, gid)
            store(f"{len(added)} reference stations added to your sites (site selector in the header)"
                  + (f"; {len(skipped)} names already used by your own sites: left alone" if skipped else ""))
            return
        names = refsites.installed(pg.sites, gid)
        if not names:
            return

        async def go(yes):
            dlg.close()
            if not yes:
                pg.ref_refresh()
                return
            if pg.state["name"] in names:                    # the shown site goes: the default first
                default = pg.state.get("default", pg.default_site)
                pg.sel.value = default if default not in names else next(n for n in pg.sites if n not in names)
            refsites.remove(pg.sites, gid)
            store(f"{len(names)} reference stations removed from your sites")

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-lg"):
            ui.label(f"Remove the {len(names)} reference stations from your sites?").classes("font-semibold")
            ui.label("Only the sites added here (marked as reference stations); your own sites stay. Their results "
                     "in the results lists stay too.").classes("text-sm")
            with ui.row():
                ui.button("Remove", on_click=lambda: go(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: go(False)).props("flat")
        dlg.open()
    pg.ref_toggle = ref_toggle

    async def si_update():
        from pysyzygos import starinfo
        names = [s["name"] for s in starinfo.status(ROOT) if s["installed"]]
        if not names:
            ui.notify("No local copy installed: tick one above to download it", type="warning")
            return
        await run_process(PYSYZYGOS + ["star-info", "add"] + names, pg.log)
        pg.si_refresh()
    pg.si_update = si_update

    async def upd_check():
        """Look for a newer version (selfupdate.status): a note, the changelog of the new version, Update if possible."""
        from pysyzygos import selfupdate
        pg.upd_checked = True
        pg.upd_info.text = "checking for updates ..."
        s = await run.io_bound(selfupdate.status)
        rel = s.get("release") or {}
        pg.upd_rel.set_visibility(bool(rel.get("url")) and s.get("kind") not in ("pypi", "main")
                                  and (s.get("kind") == "zip" or s.get("release_newer")))
        pg.upd_git.set_visibility(s.get("kind") == "zip")
        if rel.get("url"):
            pg.upd_rel.props(f"href={rel['url']}")
            pg.upd_rel.text = f"Release {rel.get('tag', '')}"
        behind = s.get("behind") or 0
        if s.get("kind") == "git" and behind:
            v = s.get("remote_version") or "?"
            pg.upd_info.text = (f"new version {v} available ({behind} change(s))" if s.get("possible") else
                                f"new version {v} available ({behind} change(s)); update by hand: {s.get('reason')}")
            pg.upd_info.classes(replace="text-sm text-amber-700")
        elif s.get("kind") == "pypi":
            if s.get("possible"):
                pg.upd_info.text = (f"new version {s.get('remote_version')} on PyPI: Update runs "
                                    f"'{s.get('command')}'")
                pg.upd_info.classes(replace="text-sm text-amber-700")
            else:
                pg.upd_info.text = (s.get("reason") or "up to date") + ("" if s.get("main") else " \u00b7 installed from PyPI (x.y.0 releases)")
                pg.upd_info.classes(replace="text-sm text-slate-600")
        elif s.get("kind") == "main":
            h = s.get("main") or {}
            if s.get("possible"):
                pg.upd_info.text = (f"newer developer version on GitHub: main {str(h.get('commit', ''))[:7]} "
                                    f"(version {h.get('version', '?')}, {h.get('date', '')}): Update installs it")
                pg.upd_info.classes(replace="text-sm text-amber-700")
            else:
                pg.upd_info.text = ((s.get("reason") or "up to date") + " \u00b7 the developer version (GitHub's "
                                    "main, without git); back to the releases: pysyzygos update --channel release")
                pg.upd_info.classes(replace="text-sm text-slate-600")
        elif s.get("kind") == "zip":
            pg.upd_info.text = ((f"release {rel.get('tag')} available: download it" if s.get("release_newer") else
                                 "up to date with the releases" if rel else "no update information (offline?)")
                                + " \u00b7 installed from a ZIP: switch it to git for one-click updates and the patch "
                                  "versions between releases (README: 'Installed from the ZIP? Switch to git')")
            pg.upd_info.classes(replace="text-sm" + (" text-amber-700" if s.get("release_newer") else ""))
        else:
            pg.upd_info.text = s.get("reason") or "up to date"
            pg.upd_info.classes(replace="text-sm text-slate-600")
        pg.upd_btn.set_visibility(bool(s.get("possible")))
        text = s.get("changelog") or ""
        commits = s.get("commits") or []
        pg.upd_md.content = (text + ("\n\n**Changes:**\n" + "\n".join(f"- {c[1] if len(c) > 1 else c[0]}" for c in commits)
                                     if commits else ""))
        pg.upd_new.set_visibility(bool(text or commits))
    pg.upd_check = upd_check
    pg.upd_checked = False

    def ext_refresh(*_):
        """Draw the Optional extras block from extras.status() (installed or not, version, what it gives)."""
        from pysyzygos import extras
        st = extras.status()
        _, _, note = extras.command([x["key"] for x in st if x["installed"]])
        pg.ext_exp.text = f"Optional extras ({sum(x['installed'] for x in st)} of {len(st)} installed)"
        pg.ext_box.clear()
        with pg.ext_box:
            for x in st:
                with ui.column().classes("w-full gap-0"):
                    with ui.row().classes("items-center gap-3 no-wrap"):
                        ui.label(x["title"]).classes("font-semibold text-sm")
                        ui.label(f"installed {x['version']}" if x["installed"] else "not installed").classes(
                            "text-xs " + ("text-green-700" if x["installed"] else "text-slate-500"))
                        ui.label(f"extra '{x['key']}', {x['size']}").classes("text-xs text-slate-500")
                        k = x["key"]
                        if x["installed"]:
                            ui.button("Remove", on_click=lambda k=k: pg.ext_ask(k, False)).props(
                                "flat dense color=negative")
                        else:
                            ui.button("Install", on_click=lambda k=k: pg.ext_ask(k, True)).props(
                                "outline dense color=primary")
                    ui.label(x["text"]).classes("text-xs text-slate-600")
            ui.label(f"This installation: {note}").classes("text-xs text-slate-500")
    pg.ext_refresh = ext_refresh

    def ext_ask(key, add):
        """Confirm, then install or remove one extra (pysyzygos extras add|remove KEY) and offer the restart.

        key: str, the extra
        add: bool, install (True) or remove (False)
        Returns: None
        """
        from pysyzygos import extras
        x = extras.info(key)
        want = [k for k in extras.KEYS if (extras.installed(k) or (add and k == key)) and not (not add and k == key)]
        cmd, _, note = extras.command(want, remove=[] if add else [key])
        if cmd is None:
            ui.notify(f"Not from here: {note}", type="warning", timeout=8000)
            return

        async def go():
            dlg.close()

            async def done(rc):
                pg.ext_refresh()
                if rc != 0:
                    ui.notify("Not done: see the log", type="warning")
                    return
                with ui.dialog() as d2, ui.card().classes("max-w-md"):
                    ui.label(f"{x['title']}: {'installed' if add else 'removed'}").classes("font-semibold")
                    ui.label("Restart now to use the change (this page reconnects by itself)?").classes("text-sm")
                    with ui.row():
                        ui.button("Restart", on_click=lambda: (d2.close(), pg.restart_app())).props("color=primary")
                        ui.button("Later", on_click=d2.close).props("flat")
                d2.open()
            await run_process(PYSYZYGOS + ["extras", "add" if add else "remove", key], pg.log, on_done=done)

        with ui.dialog() as dlg, ui.card().classes("max-w-lg"):
            ui.label(f"{'Install' if add else 'Remove'} {x['title']}?").classes("font-semibold")
            ui.label(x["text"]).classes("text-sm")
            ui.label(f"{x['size']}; {note}:").classes("text-xs text-slate-600")
            ui.label(" ".join(cmd)).classes("text-xs font-mono break-all")
            ui.label("A search or pick running now is not affected; restart PySyzygos afterwards.").classes(
                "text-xs text-slate-500")
            with ui.row():
                ui.button("Install" if add else "Remove", on_click=go).props(
                    "color=primary" if add else "color=negative")
                ui.button("Cancel", on_click=dlg.close).props("flat")
        dlg.open()
    pg.ext_ask = ext_ask

    async def upd_run():
        async def done(rc):
            if rc != 0:
                ui.notify("Update not done: see the log", type="warning")
                await upd_check()
                return
            with ui.dialog() as dlg, ui.card().classes("max-w-md"):
                ui.label("PySyzygos is updated").classes("font-semibold")
                ui.label("Restart now to use the new version (this page reconnects by itself)?").classes("text-sm")
                with ui.row():
                    ui.button("Restart", on_click=lambda: (dlg.close(), pg.restart_app())).props("color=primary")
                    ui.button("Later", on_click=dlg.close).props("flat")
            dlg.open()
        await run_process(PYSYZYGOS + ["update"], pg.log, on_done=done)
    pg.upd_run = upd_run

    async def obs_check_run():
        from pysyzygos import observed
        if observed.status() is None:
            ui.notify("Download the 'observations' dataset first", type="warning")
            return
        await run_process(PYSYZYGOS + ["obs-check", "run"], pg.log)
        pg.occ_refresh()
    pg.obs_check_run = obs_check_run

    def obs_check_show():
        from pysyzygos import obscheck
        md = obscheck.files()[1]
        if not os.path.isfile(md):
            ui.notify("No check yet: 'Check our predictions'", type="warning")
            return
        with ui.dialog() as dlg, ui.card().classes("w-[90vw] max-w-6xl"):
            with ui.scroll_area().classes("h-[75vh] w-full"):
                ui.markdown(open(md, encoding="utf-8").read()).classes("text-sm")
            ui.button("Close", on_click=dlg.close).props("flat")
        dlg.open()
    pg.obs_check_show = obs_check_show

    async def occ_toggle(key, on):
        from pysyzygos import occultdata
        if on:
            ui.notify(f"Downloading {key} (see the log)")
            await run_process(PYSYZYGOS + ["occult-data", "add", key], pg.log)
            pg.occ_refresh()
            return

        async def go(delete):
            dlg.close()
            if delete:
                await run.io_bound(occultdata.remove, key)
                ui.notify(f"{key} deleted", type="positive")
            pg.occ_refresh()

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-lg"):
            ui.label(f"Delete the dataset '{key}'?").classes("font-semibold")
            ui.label("Ticking it again downloads it anew.").classes("text-sm")
            with ui.row():
                ui.button("Delete", on_click=lambda: go(True)).props("color=negative")
                ui.button("Cancel", on_click=lambda: go(False)).props("flat")
        dlg.open()
    pg.occ_toggle = occ_toggle

    async def occ_check():
        from pysyzygos import occultdata
        new = await run.io_bound(occultdata.check_updates)
        if not new:
            ui.notify("The installed Occult datasets are up to date", type="positive")
            return
        with ui.dialog() as dlg, ui.card().classes("max-w-lg"):
            ui.label("Newer on the server:").classes("font-semibold")
            for k, d in new.items():
                ui.label(f"{k}: {d}").classes("text-sm")

            async def go():
                dlg.close()
                await run_process(PYSYZYGOS + ["occult-data", "update"], pg.log)
                pg.occ_refresh()
            with ui.row():
                ui.button("Download", on_click=go).props("color=primary")
                ui.button("Later", on_click=dlg.close).props("flat")
        dlg.open()
    pg.occ_check = occ_check

    async def occ_import():
        src = (pg.occ_src.value or "").strip()
        if not src or not os.path.isdir(src):
            ui.notify("Enter the path of an Occult 'Resource Files' folder", type="warning")
            return
        await run_process(PYSYZYGOS + ["occult-data", "import", src], pg.log)
        pg.occ_refresh()
    pg.occ_import = occ_import

    async def cat_part(d, g, on):
        if on:
            if g in starcat.disabled_groups(d):                     # switched off earlier: back at once
                ok = await run.io_bound(starcat.enable_group, d, g)
                ui.notify(f"The catalog part '{g}' is switched on again" if ok else
                          f"The kept files of '{g}' do not fit this catalog: download it again", type="positive"
                          if ok else "warning")
            else:
                ui.notify(f"Downloading the catalog part '{g}' (see the log)")
                await run_process(PYSYZYGOS + ["catalog", "add", g, "--dir", d], pg.log)
            pg.cat_refresh()
            await pg.sys_info_refresh()
            return
        size = starcat.group_bytes(d, g) / 1e9
        built = float(starcat.status(d)["gmax"]) not in starcat.ZENODO_STEM
        back = ("It can come back only with a new build of this catalog from ESA's files (about 2 h)." if built else
                "It can come back with a download (from Zenodo or a mirror).")

        async def done(how):
            dlg.close()
            try:
                if how == "off":
                    await run.io_bound(starcat.disable_group, d, g)
                    ui.notify(f"The catalog part '{g}' is switched off; its files are kept", type="positive")
                elif how == "delete":
                    await run.io_bound(starcat.remove_group, d, g)
                    ui.notify(f"The catalog part '{g}' is deleted ({size:.1f} GB freed)", type="positive")
            except OSError as e:                                # Windows: the file is in use (a run, the GUI)
                ui.notify(f"Not possible now: {str(e)[:160]}. Restart the GUI with no run going, then try again.",
                          type="warning", timeout=10000)
            pg.cat_refresh()                                       # cancel: the checkbox shows the part again
            await pg.sys_info_refresh()

        with ui.dialog().props("persistent") as dlg, ui.card().classes("max-w-xl"):
            ui.label(f"Stop using the catalog part '{g}' ({size:.1f} GB)?").classes("font-semibold")
            ui.label(f"{starcat.GROUP_TEXT[g]}.").classes("text-sm")
            ui.label("Switch off: it is no longer used, its files stay (ticking it again switches it back on at "
                     f"once). Delete: frees {size:.1f} GB. {back}").classes("text-sm text-slate-600")
            with ui.row():
                ui.button("Switch off, keep the files", on_click=lambda: done("off")).props("color=primary")
                ui.button("Delete", on_click=lambda: done("delete")).props("flat color=negative")
                ui.button("Cancel", on_click=lambda: done("cancel")).props("flat")
        dlg.open()
    pg.cat_part = cat_part

    async def cat_update(name, delete_old=True):
        """Bring a format-2 catalog to the newest published data version (setup --update-catalog)."""
        ui.notify("Updating the catalog: see the log for its progress")
        await run_process(PYSYZYGOS + ["setup", "--update-catalog", "--no-geoip", "--dir", name]
                          + (["--delete-old"] if delete_old else []), pg.log)
        d = os.path.join(ROOT, name)
        if starcat.is_format2(d) and not starcat.update_available(d):
            ui.notify(f"{name} is now data version {starcat.data_version(d)}. The page reloads in 5 s.",
                      type="positive", timeout=5000)
            save_ui_state(catalog=name, site=pg.state["name"])
            ui.timer(5.0, ui.navigate.reload, once=True)
        else:
            ui.notify("The update is not finished (see the log); run it again to resume", type="warning")
        opts = catalog_options()
        pg.cat_sel.set_options(opts, value=pg.cat_sel.value if pg.cat_sel.value in opts else None)
        pg.cat_refresh()
        await pg.sys_info_refresh()
    pg.cat_update = cat_update

    async def cat_nss(name):
        """Build a DR4 catalog's binary-star orbits (pysyzygos catalog nss): progress in the log (files, MB, time)."""
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            ui.notify("This needs the package pyarrow: uv sync --extra dr4 (git clone) or pip install "
                      "\"pysyzygos[dr4]\" (release install), then restart PySyzygos", type="warning", multi_line=True,
                      timeout=0, close_button=True)
            return
        ui.notify("Building the binary-star orbits: see the log for the progress (a few minutes)")
        rc = await run_process(PYSYZYGOS + ["catalog", "nss", "--dir", name], pg.log)
        ui.notify("Binary-star orbits built" if rc == 0 else "Not finished (see the log); run it again",
                  type="positive" if rc == 0 else "warning")
        pg.cat_refresh()
    pg.cat_nss = cat_nss

    def cat_upgrade_ask(name, parts, delete_old):
        """What the upgrade will do (source, time, disk), then run it."""
        d = os.path.join(ROOT, name)
        st = pg.gaia_local.status(d)
        gmax = float(st.get("gmax") or 16)
        new = starcat.staging_dir(d)
        free = shutil.disk_usage(ROOT).free / 1e9
        old_gb = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(d) for f in fs) / 1e9
        if starcat.is_format2(new):
            how = (f"A finished new catalog is already there ({os.path.basename(new)}, parts: "
                   f"{', '.join(starcat.groups_present(new))}): it is only swapped in, with all its parts.")
        elif gmax in starcat.ZENODO_STEM:
            gb = sum((starcat.ARCHIVE_SHA256.get(starcat.archive_name(gmax, g)) or (0,))[0] or 0
                     for g in ("core", "quality")) / 1e9 or 3.0
            how = (f"The ready-made G \u2264 {gmax:g} catalog is downloaded (about {gb:.0f} GB for core + quality, from "
                   f"the fastest of Zenodo and the mirrors), checked and unpacked: minutes to an hour or more.")
        else:
            how = (f"G \u2264 {gmax:g} is built from ESA's Gaia files: 753 GB streamed, about 2 hours, all parts "
                   f"(a build cannot add parts later). Your computer must stay on and online.")
        with ui.dialog() as dlg, ui.card().classes("max-w-xl"):
            ui.label(f"Upgrade {name} to the new catalog format").classes("font-semibold")
            ui.label(how).classes("text-sm")
            ui.label(f"It is installed next to the old one ({os.path.basename(new)}) and swapped in when complete; "
                     f"searches can go on meanwhile with the old one. Free disk: {free:.0f} GB; the old catalog "
                     f"takes {old_gb:.1f} GB" + (" and is deleted afterwards." if delete_old else
                                                 f" and is kept as {name}.old.")).classes("text-sm text-slate-600")
            with ui.row():
                async def go():
                    dlg.close()
                    await pg.cat_upgrade(name, parts, delete_old)
                ui.button("Upgrade", on_click=go).props("color=primary")
                ui.button("Cancel", on_click=dlg.close).props("flat")
        dlg.open()
    pg.cat_upgrade_ask = cat_upgrade_ask

    async def cat_upgrade(name, parts="quality", delete_old=True):
        ui.notify("Upgrading the catalog: see the log for its progress")
        args = PYSYZYGOS + ["setup", "--upgrade-catalog", "--no-geoip", "--groups", parts, "--dir", name]
        await run_process(args + (["--delete-old"] if delete_old else []), pg.log)
        d = os.path.join(ROOT, name)
        if starcat.is_format2(d):
            ui.notify(f"{name} is now in the new format" + ("; the old catalog is deleted" if delete_old and
                      not os.path.exists(d + ".old") else "") + ". The page reloads in 5 s.", type="positive",
                      timeout=5000)
            save_ui_state(catalog=name, site=pg.state["name"])            # the reloaded page selects it
            ui.timer(5.0, ui.navigate.reload, once=True)              # header list and tabs from the new state
        else:
            ui.notify("The upgrade is not finished (see the log); run it again to resume", type="warning")
        opts = catalog_options()
        pg.cat_sel.set_options(opts, value=pg.cat_sel.value if pg.cat_sel.value in opts else None)
        pg.cat_refresh()
        await pg.sys_info_refresh()
    pg.cat_upgrade = cat_upgrade

    def cat_delete_old(name):
        async def go():
            d.close()
            await run.io_bound(shutil.rmtree, os.path.join(ROOT, name), True)
            ui.notify(f"Deleted {name}", type="positive")
            pg.cat_refresh()

        with ui.dialog() as d, ui.card():
            ui.label(f"Delete {name} (the catalog before the upgrade, with its star indexes and supplement)?")
            with ui.row():
                ui.button("Delete", on_click=go).props("color=negative")
                ui.button("Cancel", on_click=d.close).props("flat")
        d.open()
    pg.cat_delete_old = cat_delete_old

    async def sys_info_refresh():
        import subprocess
        env = dict(os.environ, PYSYZYGOS_HOME=ROOT, PYTHONUTF8="1",
                   PYTHONPATH=os.pathsep.join(x for x in (os.path.dirname(PKG), os.environ.get("PYTHONPATH")) if x))
        if pg.cat_sel.value:
            env["PYSYZYGOS_CATALOG"] = pg.cat_sel.value
        r = await run.io_bound(subprocess.run, PYSYZYGOS + ["info", "--json"], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL,
                               cwd=ROOT, env=env, timeout=120)
        pg.sys_info.clear()
        with pg.sys_info:
            try:
                data = json.loads(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                ui.label(f"pysyzygos info failed: {(r.stderr or r.stdout)[-300:]}").classes("text-sm text-red-700")
                return
            for group, rows in data:
                ui.label(group).classes("text-base font-semibold mt-1")
                with ui.grid(columns=2).classes("w-full gap-x-4 gap-y-0").style("grid-template-columns: 16rem 1fr"):
                    for k, v in rows:
                        ui.label(k).classes("text-sm text-slate-500")
                        ui.label(v).classes("text-sm text-slate-800 break-words")
        pg.sys_refresh()
    pg.sys_info_refresh = sys_info_refresh


def connect(pg):
    """Wire the tab up and fill it (run after all tabs' handlers)."""
    pg.off_chk.on_value_change(pg.sys_toggle)

    async def first_open(e):                                    # the update check: once, when the tab is opened
        if e.value in (pg.t_sys, "System") and not pg.upd_checked:
            await pg.upd_check()
    pg.tabs.on_value_change(first_open)
    pg.sys_refresh()
    pg.cat_refresh()
    pg.planets_refresh()
    pg.occ_refresh()
    pg.si_refresh()
    pg.ext_refresh()
    pg.shp_refresh()
    pg.hip_refresh()
    pg.ref_refresh()
    pg.limb_refresh()
    pg.si_chk.on_value_change(lambda e: (save_ui_state(star_info=bool(e.value)), ui.notify(
        "WDS / VSX look-ups " + ("on" if e.value else "off") + " (from the next search)", type="info")))
    pg.cat_sel.on_value_change(pg.cat_refresh)
    ui.timer(10.0, pg.cat_build_tick)                           # the background catalog build's progress
    pg.tabs.on_value_change(lambda e: pg.sys_info_refresh() if e.value in (pg.t_sys, "System") else None)
