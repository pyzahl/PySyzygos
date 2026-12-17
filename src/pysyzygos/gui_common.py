"""gui_common.py - what the GUI's modules share (gui.py and the tab modules gui_<tab>.py): the remembered GUI
choices (gui_state.json), site helpers, the catalog selector's choices, running PySyzygos commands as processes with
their output in a log (and a log file per run in logs/), the resizable list boxes, small date helpers.
"""
from pysyzygos.version import __version__
import asyncio, json, math, os, re, sys, time

from pysyzygos import starcat
from pysyzygos.home import HOME as ROOT, PKG                      # ROOT: the data folder (sites.py, maps/, ...)
from nicegui import ui

PY = sys.executable


PYSYZYGOS = [PY, "-u", "-m", "pysyzygos"]                             # how runs are started: PYSYZYGOS + [command, ...]


SITE_KEYS = [  # key, label, default, step  (optional site keys, see sites_example.py)
    ("aperture_cm", "Aperture (cm)", 25.0, 1), ("focal_mm", "Focal length (mm)", None, 10),
    ("mag_adjust", "MagAdjust (mag)", 0.0, 0.1),
    ("sensor_w_mm", "Sensor width (mm)", 5.6, 0.1), ("sensor_h_mm", "Sensor height (mm)", 3.2, 0.1),
    ("frames", "Detection frames", 4, 1),
    ("extinction", "Extinction (mag/airmass)", 0.0, 0.05), ("min_alt", "Min. star altitude (°)", 10.0, 1),
    ("max_sun_alt", "Max. Sun altitude (°)", 0.0, 1), ("reach_km", "Reach (km)", None, 5),
    ("reach_sigma", "Reach from n-σ limit (0-3)", 1, 1),
    ("min_dur_s", "Min. duration (s)", 0.4, 0.05), ("max_exp_s", "Longest exposure (s)", 0.64, 0.01),
]


# ---------------------------------------------------------------- GUI state, site helpers
UI_STATE = os.path.join(ROOT, "gui_state.json")                  # last selected site and catalog (data folder)


def load_ui_state():
    try:
        with open(UI_STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def dist_args():
    """The report's --distance (System tab: shadow distance on the ground, default, or in the fundamental plane)."""
    return ["--distance", load_ui_state().get("shadow_distance") or "ground"]


def save_ui_state(**kw):
    """Remember GUI choices across restarts (gui_state.json in the data folder, written atomically)."""
    import tempfile
    st = dict(load_ui_state(), **kw)
    try:
        fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=ROOT, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f)
        os.replace(tmp, UI_STATE)
    except OSError:
        pass


def mag_limit(s):
    """Faintest star searched, as in pysyzygos_config.py (OWC criterion at the longest usable exposure)."""
    if s.get("mag_limit"):
        return float(s["mag_limit"])
    return round(5 * math.log10(s.get("aperture_cm", 25.0)) + 2.5 * math.log10(s.get("max_exp_s", 0.64)) + 8.5
                 + s.get("mag_adjust", 0.0), 1)


def fov(s):
    focal = s.get("focal_mm") or 100.0 * s.get("aperture_cm", 25.0)
    sw, sh = s.get("sensor_mm", (5.6, 3.2))
    return tuple(2 * math.degrees(math.atan(x / 2 / focal)) * 60 for x in (sw, sh))


# ---------------------------------------------------------------- processes
class Job:
    proc = None                    # the main job: search, pick, pre-screen, setup, report, catalog (one at a time)
    fav = None                     # the Favorites tab's own tasks (path verification): independent of the main job


SUPPLEMENT = dict(on=True)          # header "+ high-RUWE stars": every run gets PYSYZYGOS_SUPPLEMENT (gaia_local)


def catalog_options(found=None):
    """{folder: label} of the catalogs in the data folder for the header's selector (old format and incomplete
    ones marked)."""
    from pysyzygos import gaia_local
    found = gaia_local.find_catalogs(ROOT) if found is None else found

    def kind(d):
        p = os.path.join(ROOT, d)
        if not starcat.is_format2(p):
            return "old format"
        m = starcat._manifest(p)
        if starcat.release_of(m) != starcat.RELEASE:              # Gaia DR4: experimental
            return (f"{starcat.release_of(m).replace('Gaia ', '')} experimental"
                    + (", part of the sky" if m.get("partial_sky") else ""))
        return f"v{starcat.data_version(p)}"
    return {d: f"{d} (G \u2264 {g:g}, " + kind(d) + ")"
            + ("" if ok else f", incomplete {gaia_local.status(os.path.join(ROOT, d))['done']}"
                             f"/{gaia_local.status(os.path.join(ROOT, d))['total']}")
            for d, g, ok, _ in found}


def sigma_needed(p):
    """A saved pick made without the sigma table (its 'no sigma table' warning), which is still missing: the Pick and
    Search tabs offer to build it next to the orange warning."""
    from pysyzygos import picks, sigmatable
    return bool(p) and any(str(w).startswith(picks.SIGMA_WARNING) for w in (p.get("warnings") or [])) \
        and not sigmatable.exists(ROOT)


def sigma_button(pg):
    """'Build the sigma table' for next to an orange 'no sigma table' warning; hidden until sigma_needed. Runs
    pg.sigma_build (gui_pick: the System tab's job, then the warnings are refreshed)."""
    from pysyzygos import sigmatable
    b = ui.button("Build the sigma table (about 1 h)", on_click=lambda: pg.sigma_build()).props(
        "outline dense color=orange").tooltip(
        "Each NEO's, Mars-crosser's, Trojan's, Centaur's and TNO's own path uncertainty from JPL Horizons "
        f"(pysyzygos sigmas build: {sigmatable.BUILD_TIME}). It runs as the current job (see the log; Stop keeps "
        "what it has). Then run the pick again: it uses the table instead of the fixed allowance.")
    b.set_visibility(False)
    return b


LOG_DIR, LOG_KEEP_DAYS = "logs", 30          # every GUI run's output, one file per run (<data folder>/logs)


HOOKS = {}                                   # set by the page: "steps" (show a run's step summary)


def open_run_log(args):
    """A new log file for a run: logs/<YYYYmmdd-HHMMSS>_<command>.log (files older than LOG_KEEP_DAYS deleted).
    Returns (file or None, its path relative to the data folder)."""
    d = os.path.join(ROOT, LOG_DIR)
    try:
        os.makedirs(d, exist_ok=True)
        cut = time.time() - LOG_KEEP_DAYS * 86400
        for f in os.listdir(d):
            p = os.path.join(d, f)
            if f.endswith(".log") and os.path.getmtime(p) < cut:
                os.remove(p)
        words = [x for x in args[args.index("pysyzygos") + 1:] if not x.startswith(("-", "{"))] \
            if "pysyzygos" in args else [os.path.basename(args[0])]
        cmd = "_".join(words[:2]) if words[:1] in (["run"], ["prescreen"], ["catalog"]) else (words or ["run"])[0]
        rel = os.path.join(LOG_DIR, time.strftime("%Y%m%d-%H%M%S") + f"_{re.sub(r'[^A-Za-z0-9_.-]', '_', cmd)}.log")
        return open(os.path.join(ROOT, rel), "w", encoding="utf-8"), rel
    except OSError:
        return None, ""


async def run_process(args, log, env_site=None, on_done=None, env_catalog=None, slot="proc"):
    """Run a PySyzygos command as a subprocess, its output into log. slot: "proc" (the main job: one at a time) or
    "fav" (the Favorites tab's tasks: one at a time among themselves, independent of the main job)."""
    cur = getattr(Job, slot)
    if cur and cur.returncode is None:
        ui.notify("A run is already in progress" if slot == "proc" else
                  "A favorites task is already running (see the log on this tab)", type="warning")
        return None
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYSYZYGOS_HOME=ROOT,
               PYTHONUTF8="1", PYTHONIOENCODING="utf-8")       # UTF-8 output on every system (log: decoded as UTF-8)
    env["PYTHONPATH"] = os.pathsep.join(x for x in (os.path.dirname(PKG), env.get("PYTHONPATH")) if x)   # not installed
    if env_site:
        env["PYSYZYGOS_SITE"] = env_site
    if env_catalog:
        env["PYSYZYGOS_CATALOG"] = env_catalog
    env["PYSYZYGOS_SUPPLEMENT"] = "1" if SUPPLEMENT["on"] else "0"
    nima_mode = load_ui_state().get("orbit_nima")             # System tab: NIMA orbits (search.nima_mode)
    if nima_mode:
        env["PYSYZYGOS_NIMA"] = nima_mode
    star_info = load_ui_state().get("star_info")              # System tab: WDS / VSX look-ups (starinfo.mode)
    if star_info is not None:
        env["PYSYZYGOS_STAR_INFO"] = "auto" if star_info else "off"
    star_names = load_ui_state().get("star_names")            # System tab: names in the previews (preview.label_count)
    if star_names is not None:
        env["PYSYZYGOS_STAR_NAMES"] = "1" if star_names else "0"
    env["PYSYZYGOS_T0"] = repr(time.time())               # this run's start (not the GUI's: start-up times)
    def push(text, replace=False):
        # the page can be gone (browser closed, reloaded or stalled past the reconnect timeout): keep going without it,
        # and keep reading the output, or the process blocks on a full pipe and stays "in progress" forever
        try:
            log.push(text, replace=replace)
        except (RuntimeError, TypeError):
            try:
                log.push(text)
            except RuntimeError:
                pass

    def progress(text):                                      # a '\r' update or the heartbeat: replaces itself
        try:
            (log.progress if hasattr(log, "progress") else log.push)(text)
        except RuntimeError:
            pass

    flog, rel = open_run_log(args)

    def keep(text):                                          # the run's log file (logs/)
        if flog:
            try:
                flog.write(text + "\n")
                flog.flush()
            except OSError:
                pass

    head = (f"$ {' '.join(args)}" + (f"   (site {env_site})" if env_site else "")
            + (f"   (catalog {env_catalog})" if env_catalog else ""))
    push(head)
    keep(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  PySyzygos {__version__}\n{head}")
    t0 = time.time()
    proc = await asyncio.create_subprocess_exec(*args, cwd=ROOT, env=env, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.STDOUT,
                                                stdin=asyncio.subprocess.DEVNULL)   # never waits for an answer:
    # without it the run inherits the terminal the GUI was started from, and setup's questions (no line end, so
    # not shown in the log) wait forever (found 2026-10-17 with "Install the new catalog")
    setattr(Job, slot, proc)
    from pysyzygos import steps as STP
    last_out = [time.time()]
    shown_prog = [False]                                     # the log's last line is a progress line
    last_prog = [""]                                         # its text (a tool's last '\r' state)

    def line_done(text):
        keep(text)
        summary = STP.parse(text)
        if summary is not None:                              # the step summary: shown as a table, not as JSON
            summary["log"] = rel
            if HOOKS.get("steps") and slot == "proc":
                try:
                    HOOKS["steps"](summary)
                except RuntimeError:
                    pass
            return
        push(text, replace=shown_prog[0])                    # a '\r' line's final state takes its place
        shown_prog[0] = False

    async def heartbeat():                                   # no output for a while: say the job is alive
        while proc.returncode is None:
            await asyncio.sleep(HEARTBEAT_S)
            quiet = time.time() - last_out[0]
            if proc.returncode is None and quiet >= HEARTBEAT_S:
                progress(f"   ... still running ({(time.time() - t0) / 60:.1f} min in all, no new output for "
                         f"{quiet:.0f} s; Stop ends it)")
                shown_prog[0], last_prog[0] = True, ""
    hb = asyncio.create_task(heartbeat())
    import codecs
    utf8 = codecs.getincrementaldecoder("utf-8")(errors="replace")     # a character cut by the block's end is kept
    pending = ""
    while True:                                              # raw reads: a tool's '\r' progress shows at once
        chunk = await proc.stdout.read(65536)
        if not chunk:
            break
        last_out[0] = time.time()
        pending += utf8.decode(chunk)
        while True:
            i_n, i_r = pending.find("\n"), pending.find("\r")
            if i_n < 0 and i_r < 0:
                break
            if i_r >= 0 and (i_n < 0 or i_r < i_n):          # '\r': the text so far is a progress state
                seg, pending = pending[:i_r], pending[i_r + 1:]
                if seg.strip():
                    progress(seg.rstrip())
                    shown_prog[0], last_prog[0] = True, seg.rstrip()
                continue
            seg, pending = pending[:i_n], pending[i_n + 1:]
            if seg.strip() or not shown_prog[0]:
                line_done(seg.rstrip())
            else:                                            # '\r ...' then a bare '\n': its last state stays as a line
                line_done(last_prog[0])
    if pending.strip():
        line_done(pending.rstrip())
    hb.cancel()
    rc = await proc.wait()
    # stopped on purpose (Stop, quit, restart): say so; its exit code (-15 = SIGTERM, or the run's own code when it
    # handles the signal, as pre-screen builds do) looked like a failure
    end = (f"--- stopped after {time.time() - t0:.0f} s ({getattr(proc, 'stopped_by')}, exit code {rc})"
           if getattr(proc, "stopped_by", None) else f"--- finished with exit code {rc} in {time.time() - t0:.0f} s")
    push(end + (f"; log saved: {rel}" if rel else ""))
    keep(end)
    if flog:
        flog.close()
    if on_done:
        try:
            await on_done(rc)
        except RuntimeError:                                     # page gone: results stay in their files (picks/, ...)
            pass
    return rc


HEARTBEAT_S = 30                                             # run_process: a "still running" line after this quiet


def stop_process(log, slot="proc", why="Stop button"):
    p = getattr(Job, slot)
    if p and p.returncode is None:
        p.stopped_by = why                                       # run_process names it in the end line
        p.terminate()
        log.push("--- stopping ...")


# ---------------------------------------------------------------- busy Stop buttons
# While a job runs, its Stop buttons (class pyo-stop-proc: the main job, pyo-stop-fav: the Favorites tab's) show moving
# stripes, so a long step without new log lines does not look stalled. busy_tick (gui.index, every second) sets the
# page's body classes pyo-busy-proc / pyo-busy-fav.
BUSY_CSS = """<style>
/* an overlay: Quasar's own button background rule is !important in a cascade layer, which wins over the page's */
body.pyo-busy-proc .pyo-stop-proc::after, body.pyo-busy-fav .pyo-stop-fav::after {
  content: ""; position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
  background-image: repeating-linear-gradient(-45deg, rgba(220,38,38,.25) 0 8px, transparent 8px 16px);
  background-size: 22.63px 22.63px; animation: pyo-busy 0.9s linear infinite; }
@keyframes pyo-busy { from { background-position: 0 0; } to { background-position: 22.63px 0; } }
@media (prefers-reduced-motion: reduce) {
  body.pyo-busy-proc .pyo-stop-proc::after, body.pyo-busy-fav .pyo-stop-fav::after { animation: none; } }
</style>"""


class FastLog:
    """The GUI's log box: a drop-in for ui.log (push, clear, classes). ui.log makes a label ELEMENT per line and, once
    full, re-sends its whole list of children on every new line (NiceGUI 3.17): a search's thousands of lines kept
    the server and the browser so busy that tab clicks waited until the run ended (2026-12-03). Here: one <pre>;
    pushed lines are collected and appended by one JavaScript call every FLUSH_S, the oldest trimmed in the browser
    beyond max_lines; it scrolls along only when it was at the bottom (reading further up stays put).
    progress(text): a line that replaces itself (a tool's '\r' updates, the heartbeat), so a long step shows it is alive
    (2026-12-12, user: "make sure users can see some kind of progress")."""
    FLUSH_S = 0.25

    def __init__(self, max_lines=3000):
        import collections
        self.max_lines = int(max_lines)
        self.buf = collections.deque(maxlen=self.max_lines)      # lines not yet sent (bounded: a dead page)
        self.el = ui.element("pre").style("margin:0; overflow-y:auto; white-space:pre-wrap; word-break:break-word; "
                                          "font-family:ui-monospace,monospace; padding:4px 6px; "
                                          "background:#f8fafc; border:1px solid #e2e8f0; border-radius:4px")
        self.timer = ui.timer(self.FLUSH_S, self._flush)

    def classes(self, *a, **kw):
        self.el.classes(*a, **kw)
        return self

    def push(self, line, replace=False, **_):
        """Normal lines; replace=True: the first of them takes the place of a progress line just before (its end)."""
        for i, t in enumerate(str(line).splitlines() or [""]):
            if i == 0 and replace and self.buf and self.buf[-1][1]:
                self.buf.pop()
                self.buf.append((t, False, True))
            else:
                self.buf.append((t, False, replace and i == 0))

    def progress(self, text):
        """A progress line: replaces the previous progress line (also one already shown)."""
        if self.buf and self.buf[-1][1]:
            self.buf.pop()
            self.buf.append((str(text), True, True))
        else:
            self.buf.append((str(text), True, True))

    def _js(self, body):
        try:
            self.el.client.run_javascript(f"(() => {{ const e = getHtmlElement({self.el.id}); if (!e) return; {body} }})()")
        except Exception:                                    # the page is gone: nothing to show it on
            pass

    def _flush(self):
        if not self.buf:
            return
        items = [[t, bool(p), bool(r)] for t, p, r in self.buf]   # text, is progress, replaces a shown progress line
        self.buf.clear()
        self._js("const end = e.scrollTop + e.clientHeight >= e.scrollHeight - 24; let s = e.textContent; "
                 f"for (const [t, p, r] of {json.dumps(items)}) {{ "
                 "if (r && e.dataset.prog === '1') { const i = s.lastIndexOf('\\n', s.length - 2); s = s.slice(0, i + 1); } "
                 "s += t + '\\n'; e.dataset.prog = p ? '1' : ''; } "
                 f"const L = s.split('\\n'); if (L.length > {self.max_lines + 1}) s = L.slice(-{self.max_lines + 1}).join('\\n'); "
                 "e.textContent = s; if (end) e.scrollTop = e.scrollHeight;")

    def clear(self):
        self.buf.clear()
        self._js("e.textContent = ''; e.dataset.prog = '';")


def tab_name(v):
    """The name of a tabs value (a ui.tab element or its name)."""
    return v if isinstance(v, str) else getattr(v, "_props", {}).get("name", str(v))


def busy_state():
    """(main job running, Favorites job running)."""
    return tuple(p is not None and p.returncode is None for p in (Job.proc, Job.fav))


def busy_tick(shown):
    """Called every second per page: update the body classes when a job starts or ends (shown: the page's last state,
    a one-item list)."""
    now = busy_state()
    if now != shown[0]:
        shown[0] = now
        ui.run_javascript(f"document.body.classList.toggle('pyo-busy-proc', {str(now[0]).lower()});"
                          f"document.body.classList.toggle('pyo-busy-fav', {str(now[1]).lower()});")


# ---------------------------------------------------------------- resizable list boxes
RESIZE_JS = """<script>
// list boxes the user can make taller or shorter (drag the bottom-right corner): .pyo-resize[data-key][data-vh].
// The height is saved only after a drag, as a share of the window height, and restored only when plausible
// (25-92 % of the window); otherwise the box keeps its default. (Saving on every size change stored the box's
// minimum height while the tab was being laid out, so after a restart only a sliver of the list was left.)
(function(){
 var LO=25,HI=92;
 function vh(px){return 100*px/window.innerHeight;}
 function setup(b){if(b.dataset.ready)return;b.dataset.ready='1';var k='pysyzygos_box_'+b.dataset.key;
  try{var v=parseFloat(localStorage.getItem(k));if(v>=LO&&v<=HI)b.style.height=v+'vh';}catch(e){}
  var h0=null;
  b.addEventListener('pointerdown',function(){h0=b.offsetHeight;});
  document.addEventListener('pointerup',function(){if(h0===null)return;var h=b.offsetHeight;
   if(Math.abs(h-h0)>4&&h>0){var v=Math.min(HI,Math.max(LO,vh(h)));b.style.height=v+'vh';
    try{localStorage.setItem(k,v.toFixed(1));}catch(e){}}h0=null;});}
 function scan(){document.querySelectorAll('.pyo-resize[data-key]').forEach(setup);}
 scan();setInterval(scan,1000);
})();
</script>"""


def resizable_box(key, default_vh, scroll=False):
    """A box for a list (iframe or table) whose height the user drags at its bottom-right corner, remembered per box
    in the browser (RESIZE_JS). scroll=True: the content scrolls inside (tables); else it fills the box (iframes)."""
    return ui.element("div").classes("w-full pyo-resize").props(f'data-key="{key}"').style(
        f"height: {default_vh}vh; min-height: 160px; resize: vertical; padding-bottom: 14px; "
        f"overflow: {'auto' if scroll else 'hidden'}; border: 1px solid #ddd; background: #f1f5f9")


PRE_FIXED = {"auto": "auto: a fitting pre-screen, else all", "all": "all asteroids: full screen, pre-screens ignored (slower)"}


def prescreen_regions():
    """Region choices of the Pre-screens panel: around the site(s), the named regions of prescreen.REGIONS (with
    their lat/lon box), the whole Earth."""
    from pysyzygos import prescreen as PS
    hemi = lambda x, p, n: f"{abs(x):g}{p if x >= 0 else n}"
    out = {"site": "around this site", "sites": "around all my sites"}
    for k, (la0, la1, lo0, lo1) in PS.REGIONS.items():
        out["region:" + k] = (f"{k.replace('-', ' ').title().replace('Usa', 'USA')} ({hemi(la0, 'N', 'S')}..{hemi(la1, 'N', 'S')}, "
                              f"{hemi(lo0, 'E', 'W')}..{hemi(lo1, 'E', 'W')})")
    out["global"] = "whole Earth (any site)"
    return out


def _day_et(date):
    """Seconds of 00:00 UTC of a YYYY-MM-DD date on one scale (for comparing pick and pre-screen windows in the GUI,
    which has no SPICE; both start at 00:00 UTC, so the offset to ET cancels)."""
    import calendar
    return float(calendar.timegm(time.strptime(str(date)[:10], "%Y-%m-%d")))


KSTARS_OPT = dict(set_location=True)                   # Results tab option, read by /api/kstars/show


def today_utc():
    """Today's date (UTC), the default start of the Pick and Search windows in the GUI (pysyzygos_config.ct is only the
    command-line default)."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")
