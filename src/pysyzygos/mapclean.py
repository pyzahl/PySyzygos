"""mapclean.py - remove map files no result uses any more: the KML, preview, globe and path files in map_dir of
events that are in no current results list, no favorite and no saved list.

    pysyzygos cleanup --maps            list what would be deleted (nothing is deleted)
    pysyzygos cleanup --maps --yes      delete it

A search, a Moon or transit run writes its files to map_dir (maps/) named after the event: <target>_<YYYYMMDDTHHMM>
[_at-<site>][...] (report.map_stem). A fresh results list leaves the old list's files there, and reruns leave files
of the same event a minute off. In use (kept):
  - events of the CURRENT series of every results list (main, bodies, earth, moon, transits, ...) in the results
    database and in owc_check.db: their target and every time of the record (best_utc, d_utc, r_utc, ...) at the
    minute, and every file name the record names (Moon previews, maps, beads, graze pictures);
  - favorites and the entries of saved lists (they have their own copies; kept anyway: later backfills look here);
  - files younger than MIN_AGE_S (a run still writing), and any file whose name has no event stamp.
Old .tmp files (an interrupted write) are removed. The GUI looks at its start when config maps_autoclean is True
(template: True), in a background thread, and asks once what to do (gui_state maps_clean: ask / auto / off; System
tab "Unused map files", "Remove now" at any time).
"""
from pysyzygos.version import __version__
import glob, json, os, re, sqlite3, time

MIN_AGE_S = 24 * 3600                    # files younger than this are never removed (a run may still be writing)
STAMP = re.compile(r"^(.+?)_(\d{8}T\d{4})(?=[_.]|$)")      # <target file id>_<YYYYMMDDTHHMM>
FILE_EXT = (".svg", ".kml", ".npz", ".png", ".pdf", ".html", ".json")
OTHER_DBS = ("owc_check.db",)            # results databases of checks that write into map_dir too
MOON_FILE_ID = "L-Moon"                  # lunar.TARGET as file id: eclipse, planet and star files of the Moon list


def file_id(target_id):
    """The target as in file names (report.file_id, repeated here: report imports too much for a cleanup).

    target_id: str
    Returns: str
    """
    return str(target_id).strip().replace(":", "-")


def stamp(utc):
    """A time as in file names.

    utc: str, 'YYYY-MM-DDTHH:MM...' (or with a space)
    Returns: str 'YYYYMMDDTHHMM', or '' when it is no such time
    """
    s = str(utc or "").strip()[:16].replace(":", "").replace("-", "").replace(" ", "T")
    return s if re.fullmatch(r"\d{8}T\d{4}", s) else ""


def record_keys(rec, keys, names):
    """Add what one record uses: (file id, stamp) for its target at each of its times, and file names it names.

    rec: dict, a results record (values as stored: strings, numbers, lists)
    keys: set of (str, str), changed in place
    names: set of str, file base names, changed in place
    Returns: None
    """
    if not isinstance(rec, dict):
        return
    tid = str(rec.get("target_id") or rec.get("target") or "")
    ids = {file_id(tid)} if tid else set()
    if tid.startswith(("L:", "S:")) or rec.get("kind") in ("moon", "transit"):
        ids.add(MOON_FILE_ID)
    for k, v in rec.items():
        if isinstance(v, str):
            if k == "utc" or k.endswith("_utc"):
                st = stamp(v)
                if st:
                    keys.update((i, st) for i in ids)
            elif v.lower().endswith(FILE_EXT) and len(v) < 1000:
                names.add(os.path.basename(v.replace("\\", "/")))


def _entry_keys(e, keys, names):
    rec = e.get("record") if isinstance(e, dict) else None
    record_keys(rec or {}, keys, names)
    for v in ((e or {}).get("files") or {}).values():
        if isinstance(v, str):
            names.add(os.path.basename(v))


def db_current(path, keys, names):
    """Add the events of each results list's current series in one database (read only).

    path: str, the database file
    keys, names: sets, changed in place (see record_keys)
    Returns: int, events read (0 without the file)
    """
    if not os.path.isfile(path):
        return 0
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    try:
        series = [int(v) for (v,) in con.execute("SELECT value FROM meta WHERE key LIKE 'series%'")
                  if str(v).strip().lstrip("-").isdigit()]
        n = 0
        for s in series:
            for (raw,) in con.execute("SELECT record FROM events WHERE series=?", (s,)):
                try:
                    record_keys(json.loads(raw), keys, names)
                except (TypeError, ValueError):
                    continue
                n += 1
        try:
            for (raw,) in con.execute("SELECT entry FROM favorites"):
                try:
                    _entry_keys(json.loads(raw), keys, names)
                except (TypeError, ValueError):
                    continue
        except sqlite3.Error:
            pass
        return n
    finally:
        con.close()


def in_use(root=".", results_db="pysyzygos.db", favorites_dir="favorites"):
    """What map files are in use.

    root: str, the data folder
    results_db: str, the results database (relative to root, or absolute)
    favorites_dir: str, the favorites folder (its lists/ hold the saved lists)
    Returns: (keys set of (file id, stamp), names set of file base names, events int)
    """
    keys, names = set(), set()
    n = 0
    for p in (results_db,) + OTHER_DBS:
        n += db_current(p if os.path.isabs(p) else os.path.join(root, p), keys, names)
    fav = favorites_dir if os.path.isabs(favorites_dir) else os.path.join(root, favorites_dir)
    fj = os.path.join(fav, "favorites.json")                     # before the database held them (older folders)
    for path in [fj] + sorted(glob.glob(os.path.join(fav, "lists", "*", "list.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        entries = data.get("entries") if isinstance(data, dict) else data
        for e in entries or []:
            _entry_keys(e, keys, names)
    return keys, names, n


def stale(map_dir, keys, names, now=None, min_age_s=MIN_AGE_S):
    """The files in map_dir no result uses.

    map_dir: str
    keys, names: from in_use
    now: float, Unix time (None: now)
    min_age_s: float, s, younger files are kept
    Returns: list of (path str, bytes int, why str)
    """
    now = time.time() if now is None else now
    out = []
    if not os.path.isdir(map_dir):
        return out
    for de in os.scandir(map_dir):
        if not de.is_file(follow_symlinks=False):
            continue
        st = de.stat(follow_symlinks=False)
        if now - st.st_mtime < min_age_s:
            continue
        name = de.name
        if name.endswith(".tmp"):
            out.append((de.path, st.st_size, "interrupted write"))
            continue
        m = STAMP.match(name)
        if not m or name in names or (m.group(1), m.group(2)) in keys:
            continue
        out.append((de.path, st.st_size, "no result uses it"))
    return sorted(out)


def remove(items, log=print):
    """Delete the files.

    items: list from stale
    log: callable(str) for failures
    Returns: (files int, bytes int)
    """
    n = size = 0
    for p, b, _ in items:
        try:
            os.remove(p)
            n += 1
            size += b
        except OSError as e:
            log(f"not deleted: {p} ({e})")
    return n, size


def run(root=".", map_dir="maps", results_db="pysyzygos.db", favorites_dir="favorites", yes=False, log=print):
    """Find and (with yes) delete unused map files.

    root: str, the data folder
    map_dir: str, relative to root or absolute
    results_db: str, see in_use
    favorites_dir: str
    yes: bool, delete (False: only count)
    log: callable(str)
    Returns: dict(files, bytes, deleted, deleted_bytes, events, kept)
    """
    md = map_dir if os.path.isabs(map_dir) else os.path.join(root, map_dir)
    keys, names, n = in_use(root, results_db, favorites_dir)
    items = stale(md, keys, names)
    total = sum(b for _, b, _ in items)
    kept = sum(1 for de in os.scandir(md) if de.is_file()) - len(items) if os.path.isdir(md) else 0
    done = remove(items, log) if yes else (0, 0)
    return dict(files=len(items), bytes=total, deleted=done[0], deleted_bytes=done[1], events=n, kept=kept)


def text(r):
    """One line about a run's result.

    r: dict from run
    Returns: str
    """
    def gb(b):
        return f"{b / 1e9:.2f} GB" if b >= 1e8 else f"{b / 1e6:.1f} MB" if b >= 1e5 else f"{b / 1e3:.0f} kB"
    def files(n):
        return f"{n} unused map file{'' if n == 1 else 's'}"
    if r["deleted"]:
        return f"removed {files(r['deleted'])} ({gb(r['deleted_bytes'])}); {r['kept']} in use kept"
    if r["files"]:
        return f"{files(r['files'])} ({gb(r['bytes'])}); {r['kept']} in use"
    return f"no unused map files ({r['kept']} in use)"
