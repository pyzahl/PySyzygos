"""recordings.py - the recordings behind the observation reports: references into the movie folders, not copies.

The movie folder (video, light curve, Tangra .lc, plots, log, PyStarLight's event.json and report.json) is the master;
it is only read, never written. PySyzygos keeps one entry per recording, observations/recordings/<key>/:

  recording.json   the reference: a named recording folder + the relative path ("/" on every system), every file with
                   size and SHA-256, earlier versions, the IOTA Hub drafts made from it
  <small files>    copies of report.json, event.json, the light curve and the log (COPY_PARTS): a report can be opened
                   and uploaded while the drive with the movies is not connected
  versions/<sent>/ those copies as sent before, when an analysis was made again

Recording folders are named once per computer (roots_file(), in the user's settings folder, not in the data folder):
{"folders": [{"name": "video-archive", "path": "/media/usb/OTEVideo"}]}. A moved or restored archive: change that one
path. No symbolic links: they need special rights on Windows and do not survive ZIPs, exFAT and cloud copies.

A recording is recognized by its fingerprint (the video's size and the hash of its first MiB), so renaming, moving
and analyzing again keep its entry. Files sent from another computer, which are in no recording folder here, are
kept as copies. Standard library only; used by the Observation Manager and its API.
"""
from pysyzygos.version import __version__
import hashlib, json, os, re, shutil, tempfile, time
from datetime import datetime, timezone

DIR = "recordings"                  # in observations/
RECORD = "recording.json"
FORMAT = 1
ROOTS_FILE = "recording_folders.json"
MERGED = "merged"                   # observations/inbox/merged/: old inbox entries after merge_inbox
HEAD_BYTES = 1 << 20                # of the video, for its fingerprint
COPY_PARTS = ("report", "event", "lightcurve", "log")
PLOTS = ("-summary-mag", "-summary", "-mag-hist", "-diffraction")
# everything else PyStarLight writes beside the movie (<stem> + one of these), what it shows; the order is that of the
# upload: past IOTA Hub's number of attachments the last ones are left out
GENERATED = ([(s + ".png", "plot") for s in PLOTS] + [
    ("-pysyzygos-map.png", "PySyzygos map"), ("-pysyzygos-preview.pdf", "PySyzygos star field"),       # (checkfiles.py)
    ("-pysyzygos-preview.svg", "PySyzygos star field"),
    (".mp4", "movie copy"), (".mkv", "movie copy"), (".pystarlight.csv", "light curve, all columns"),
    (".report.txt", "IOTA-ES form by PyStarLight"), ("-stack.png", "stacked field")]
    + [(s + x, "plot") for x in (".pdf", ".svg") for s in PLOTS]
    + [("-stack.pdf", "stacked field"), ("-stack.svg", "stacked field"), ("-stack.fits", "stacked field"),
       (".apertures.json", "apertures"), (".stars.json", "star names"), (".target.json", "target star"),
       (".double.json", "double star"), (".astrometry.json", "astrometry"), (".wcs.fit", "plate solution"),
       (".wcs.json", "plate solution")])
OTHER_EXT = (".png", ".jpg", ".jpeg", ".pdf", ".svg", ".gif", ".txt", ".csv", ".json", ".xlsx", ".mp4", ".mkv", ".webm")
OTHER_MAX = 40                      # other files of a movie folder offered for an upload
WRITE_WAIT_S = 10.0                 # a file changed less than this ago may still be written (the .lc, the movie copy)
EVENT, REPORT = ".event.json", ".report.json"
PART_TEXT = {"report": "report", "event": "analysis", "lightcurve": "light curve", "log": "analysis log",
             "aperture_record": "aperture record", "attachment": "attachment", "movie": "video"}
# IOTA Hub's limits (its API, 2026-12): the aperture record and one attachment, number of attachments
HUB_MAX = {"aperture_record": 500 * 10 ** 6, "attachment": 50 * 10 ** 6}
HUB_ATTACHMENTS = 25


class RefError(ValueError):
    """A reference that cannot be used; code: 'not_visible' (no such file here: another computer), 'outside_folders'
    (in none of the named recording folders), 'changed' (another content than announced), 'not_analysis'."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json(path, data):
    """Write JSON atomically (temp file + os.replace).

    path: str
    data: JSON-serializable
    Returns: None"""
    fd, tmp = tempfile.mkstemp(prefix=".pysyzygos-", dir=os.path.dirname(path) or ".", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def _slug(text):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text or "").strip()).strip("._") or "recording"


# ----------------------------------------------------------------------------------------------- recording folders
def roots_file():
    """The file with this computer's named recording folders (the user's settings folder).

    Returns: str, path"""
    from pysyzygos import home
    return os.path.join(home.config_dir(), ROOTS_FILE)


def load_roots(path=None):
    """This computer's named recording folders, or None while none were ever set.

    path: str or None (roots_file())
    Returns: list of dict(name, path), or None"""
    try:
        with open(path or roots_file(), encoding="utf-8") as fh:
            got = json.load(fh).get("folders") or []
    except (OSError, ValueError, AttributeError):
        return None
    return [dict(name=str(r["name"]), path=str(r["path"])) for r in got if r.get("name") and r.get("path")]


def save_roots(roots, path=None):
    """Save the named recording folders. Names are made unique and file-name safe (entries refer to them).

    roots: iterable of dict(name, path)
    path: str or None (roots_file())
    Returns: list of dict(name, path), as saved"""
    out, used = [], set()
    for r in roots:
        p = os.path.expanduser(str(r.get("path") or "").strip())
        if not p:
            continue
        base = name = _slug(r.get("name") or os.path.basename(os.path.normpath(p)))
        n = 1
        while name.lower() in used:
            n += 1
            name = f"{base}-{n}"
        used.add(name.lower())
        out.append(dict(name=name, path=os.path.abspath(p)))
    p = path or roots_file()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    _write_json(p, dict(folders=out))
    return out


def _inside(path, root):
    """The part of path below root (os separators, '' for root itself), or None when it is not inside."""
    a, b = os.path.realpath(path), os.path.realpath(root)
    try:
        if os.path.normcase(os.path.commonpath([a, b])) != os.path.normcase(b):
            return None
    except ValueError:                                               # another drive on Windows
        return None
    rel = os.path.relpath(a, b)
    return "" if rel == "." else rel


def to_ref(folder, roots):
    """The reference of a folder: the innermost named recording folder holding it (links resolved).

    folder: str, absolute path
    roots: list of dict(name, path)
    Returns: (name str, relative path str with '/'), or None (in none of them)"""
    best = None
    for r in roots or []:
        rel = _inside(folder, r["path"]) if os.path.isdir(r["path"]) else None
        if rel is not None and (best is None or len(rel) < len(best[1])):
            best = (r["name"], rel)
    return (best[0], best[1].replace(os.sep, "/")) if best else None


def folder_of(entry, roots):
    """The entry's movie folder on this computer, or None: no reference, its recording folder not set up or not
    connected here, the folder gone, or a path that would lead out of the recording folder.

    entry: dict, a recording entry
    roots: list of dict(name, path)
    Returns: str, absolute path, or None"""
    r = next((x for x in roots or [] if x["name"] == entry.get("root")), None)
    if r is None or entry.get("folder") is None:
        return None
    p = os.path.join(r["path"], *[x for x in str(entry["folder"]).split("/") if x])
    return p if os.path.isdir(p) and _inside(p, r["path"]) is not None else None


# ----------------------------------------------------------------------------------------------- files
def sha256(path):
    """SHA-256 hex digest of a file, read in blocks.

    path: str
    Returns: str"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fingerprint(path):
    """The video's identity without reading all of it: size + hash of its first HEAD_BYTES; a folder of frames: the
    names and sizes of its files.

    path: str, the video file or folder
    Returns: str '<size>-<16 hex digits>'"""
    if os.path.isdir(path):
        fs = sorted((n, os.path.getsize(os.path.join(path, n))) for n in os.listdir(path)
                    if os.path.isfile(os.path.join(path, n)) and re.search(r"\.fi?ts?(\.fz|\.gz)?$", n, re.I))
        return f"{sum(s for _, s in fs)}-{hashlib.sha256(json.dumps(fs).encode()).hexdigest()[:16]}"
    with open(path, "rb") as fh:
        head = fh.read(HEAD_BYTES)
    return f"{os.path.getsize(path)}-{hashlib.sha256(head).hexdigest()[:16]}"


def file_text(part, name=""):
    """What a recording's file is, for lists.

    part: str, its part (report, event, lightcurve, log, aperture_record, attachment, movie)
    name: str, its file name
    Returns: str, e.g. 'plot', 'movie copy'"""
    n = os.path.basename(str(name))
    if n.endswith(EVENT):
        return PART_TEXT["event"]
    if part == "attachment":
        return next((t for s, t in sorted(GENERATED, key=lambda x: -len(x[0])) if n.endswith(s)), PART_TEXT[part])
    return PART_TEXT.get(part, part)


def discover(folder, stem, movie=""):
    """The files of one recording in its movie folder, by PyStarLight's names.

    folder: str, the movie folder
    stem: str, the analysis files' common name (<stem>.event.json)
    movie: str, the video's name (event.json 'movie'; only a name, never a path)
    Returns: list of (part str, name str)"""
    want = [("report", stem + REPORT), ("event", stem + EVENT), ("lightcurve", stem + ".csv"),
            ("log", stem + ".analysis-log.txt")]
    out = [(p, n) for p, n in want if os.path.isfile(os.path.join(folder, n))]
    rec = next((n for n in (stem + ".lc", stem + ".pymovie") if os.path.isfile(os.path.join(folder, n))), None)
    out += [("aperture_record", rec)] if rec else []
    m = os.path.basename(str(movie or "").replace("\\", "/"))
    out += [("attachment", stem + s) for s, _ in GENERATED
            if stem + s != m and os.path.isfile(os.path.join(folder, stem + s))]      # (m: the recording itself, e.g. .mp4)
    if m and os.path.exists(os.path.join(folder, m)):
        out.append(("movie", m))
    return out


def _describe(folder, part, name, old=None):
    """A file's entry: size, mtime and SHA-256 (the video: fingerprint). old: its former entry (same size and time:
    the hash is taken over, the file not read again)."""
    p = os.path.join(folder, name)
    st = os.stat(p)
    size = st.st_size if os.path.isfile(p) else None
    if old and old.get("name") == name and old.get("size") == size and old.get("mtime") == int(st.st_mtime):
        return dict(old, part=part)
    f = dict(part=part, name=name, size=size, mtime=int(st.st_mtime))
    f["fingerprint" if part == "movie" else "sha256"] = fingerprint(p) if part == "movie" else sha256(p)
    return f


def _same(folder, f):
    """Is the file there with the recorded content? (None: not there.) Equal size and time count as equal; after a
    move or a restored backup (another time) its hash decides."""
    p = os.path.join(folder, f["name"])
    if not os.path.exists(p):
        return None
    st = os.stat(p)
    if os.path.isfile(p) and st.st_size != f.get("size"):
        return False
    if int(st.st_mtime) == f.get("mtime"):
        return True
    return fingerprint(p) == f.get("fingerprint") if f["part"] == "movie" else sha256(p) == f.get("sha256")


# ----------------------------------------------------------------------------------------------- entries
def entries_dir(base):
    return os.path.join(base, DIR)


def load(path):
    """A recording's entry.

    path: str, its folder (observations/recordings/<key>) or its recording.json
    Returns: dict (+ 'path', its folder), or None"""
    p = path if str(path).endswith(".json") else os.path.join(path, RECORD)
    try:
        with open(p, encoding="utf-8") as fh:
            return dict(json.load(fh), path=os.path.dirname(os.path.abspath(p)))
    except (OSError, ValueError):
        return None


def _save(entry):
    _write_json(os.path.join(entry["path"], RECORD), {k: v for k, v in entry.items() if k != "path"})
    return entry


def entries(base):
    """Every recording's entry, the last sent first.

    base: str, the observations folder
    Returns: list of dict"""
    d = entries_dir(base)
    out = [load(os.path.join(d, n)) for n in (os.listdir(d) if os.path.isdir(d) else []) if not n.startswith(".")]
    return sorted((e for e in out if e), key=lambda e: e.get("updated") or "", reverse=True)


def is_entry(path):
    return bool(path) and os.path.isfile(os.path.join(str(path), RECORD))


def _find_entry(base, rid, stem, start):
    """The entry of this recording: the same fingerprint; where one is unknown, the same name and starting minute."""
    for e in entries(base):
        if rid and e.get("id"):
            if e["id"] == rid:
                return e
        elif e.get("stem") == stem and (e.get("start") or "")[:16] == (start or "")[:16]:
            return e
    return None


def _entry_for(base, rid, stem, start):
    """The recording's entry, or a new one (its folder made, not saved yet)."""
    e = _find_entry(base, rid, stem, start)
    if e:
        return e
    d = entries_dir(base)
    os.makedirs(d, exist_ok=True)
    key, n = _slug(stem), 1
    while os.path.exists(os.path.join(d, key)):
        n += 1
        key = f"{_slug(stem)}_{n}"
    os.makedirs(os.path.join(d, key))
    return dict(format=FORMAT, id=rid, stem=stem, start=start, root=None, folder=None, files=[], versions=[], hub=[],
                first=_now(), sends=0, path=os.path.join(d, key))


def _copies(entry):
    return [f for f in entry.get("files") or [] if f.get("copied")]


def _keep_version(entry, new):
    """Move the copies to versions/<sent>/ when the new files (list of dicts with sha256) differ from them."""
    old = {f["name"]: f.get("sha256") for f in _copies(entry) if f["part"] in COPY_PARTS}
    if not old or old == {f["name"]: f.get("sha256") for f in new if f["part"] in COPY_PARTS}:
        return
    sent = entry.get("updated") or entry["first"]
    tag = re.sub(r"[^0-9T]", "", sent)
    d, n = os.path.join(entry["path"], "versions", tag), 1
    while os.path.exists(d):
        n += 1
        d = os.path.join(entry["path"], "versions", f"{tag}_{n}")
    os.makedirs(d)
    for name in old:
        p = os.path.join(entry["path"], name)
        if os.path.isfile(p):
            os.replace(p, os.path.join(d, name))
    entry["versions"].append(dict(sent=sent, software=entry.get("software", ""), folder=os.path.basename(d),
                                  files=[{k: f.get(k) for k in ("part", "name", "size", "sha256")}
                                         for f in entry["files"]]))


def _put_copy(entry, name, data=None, src=None):
    """Write a copy into the entry's folder (atomic): the bytes data, or the file src."""
    fd, tmp = tempfile.mkstemp(prefix=".pysyzygos-", dir=entry["path"], suffix=".tmp")
    with os.fdopen(fd, "wb") as fh:
        if src is None:
            fh.write(data)
        else:
            with open(src, "rb") as s:
                shutil.copyfileobj(s, fh, 1 << 20)
    os.replace(tmp, os.path.join(entry["path"], name))


def add(event_path, base, roots, sha=None, count=True):
    """Enter the recording of a PyStarLight analysis by reference: its folder relative to a named recording folder,
    every file with its hash, and copies of the small ones.

    event_path: str, absolute path of <stem>.event.json
    base: str, the observations folder
    roots: list of dict(name, path)
    sha: str or None, the SHA-256 the sender announced for event.json (another computer's path may exist here too)
    count: bool, counts as sent (False: only looked up again)
    Returns: dict, the entry; raises RefError"""
    event_path = os.path.abspath(str(event_path))
    name = os.path.basename(event_path)
    if not name.endswith(EVENT):
        raise RefError("not_analysis", f"{name}: not a PyStarLight analysis (*{EVENT})")
    if not os.path.isfile(event_path):
        raise RefError("not_visible", f"{name}: no such file on this computer")
    folder = os.path.dirname(event_path)
    ref = to_ref(folder, roots)
    if ref is None:
        raise RefError("outside_folders", f"{folder} is in none of the recording folders (Observation Manager, System "
                                          f"tab)")
    if sha and sha256(event_path) != str(sha).lower():
        raise RefError("changed", f"{name}: another content here than announced")
    try:
        with open(event_path, encoding="utf-8") as fh:
            js = json.load(fh)
        rec = js.get("recording") or {}
    except (OSError, ValueError, AttributeError) as ex:
        raise RefError("not_analysis", f"{name}: not readable ({ex})")
    stem = name[:-len(EVENT)]
    found = discover(folder, stem, js.get("movie"))
    movie = next((n for p, n in found if p == "movie"), None)
    rid = fingerprint(os.path.join(folder, movie)) if movie else None
    start = f"{rec.get('date') or ''}T{rec.get('first_utc') or ''}"
    e = _entry_for(base, rid, stem, start)
    old = {(f["part"], f["name"]): f for f in e["files"]}
    same_place = (e.get("root"), e.get("folder")) == ref
    files = [_describe(folder, p, n, old.get((p, n)) if same_place else None) for p, n in found]
    _keep_version(e, files)
    for f in files:
        f["copied"] = f["part"] in COPY_PARTS
        have = os.path.join(e["path"], f["name"])
        if f["copied"] and not (os.path.isfile(have) and (old.get((f["part"], f["name"])) or {}).get("sha256")
                                == f["sha256"]):
            _put_copy(e, f["name"], src=os.path.join(folder, f["name"]))
    for (_, n), o in old.items():                         # a plot once sent as a copy, now referenced: one is enough
        if o.get("copied") and any(f["name"] == n and not f["copied"] and f.get("sha256") == o.get("sha256")
                                   for f in files) and os.path.isfile(os.path.join(e["path"], n)):
            os.remove(os.path.join(e["path"], n))
    e.update(id=rid or e.get("id"), stem=stem, start=start, movie=movie or "", root=ref[0], folder=ref[1], files=files,
             asteroid=_asteroid(js.get("object")), date=str(rec.get("date") or ""),
             software=str(js.get("software") or ""), version=__version__)
    if count or not e.get("updated"):
        e.update(updated=_now(), sends=int(e.get("sends") or 0) + 1)
    return _save(e)


def _asteroid(obj):
    """'3450 Dommanget' of a recording's object text '(3450) Dommanget occ. UCAC4 595-032623'."""
    s = re.split(r"\s+occ\b\.?", str(obj or ""), maxsplit=1, flags=re.I)[0].strip()
    return re.sub(r"^\((\d+)\)\s*", r"\1 ", s)


def find_local(name, sha, roots, limit=200000):
    """A file of this name and content in the recording folders (links not followed).

    name: str, the file's name
    sha: str, its SHA-256; or the dict of a JSON file (written anew on its way here: the same data count)
    roots: list of dict(name, path)
    limit: int, folders looked at
    Returns: str, path, or None"""
    n = 0
    for r in roots or []:
        for d, dirs, names in os.walk(r["path"]):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            n += 1
            if n > limit:
                return None
            if name in names:
                try:
                    p = os.path.join(d, name)
                    if isinstance(sha, dict):
                        with open(p, encoding="utf-8") as fh:
                            if json.load(fh) == sha:
                                return p
                    elif sha256(p) == sha:
                        return p
                except (OSError, ValueError):
                    pass
    return None


def receive_analysis(js, base, roots):
    """An event.json sent without its report (older PyStarLight): entered by reference when the same one lies in a
    recording folder here, else kept in the old inbox.

    js: dict, the event.json
    base: str, the observations folder
    roots: list of dict(name, path)
    Returns: str, the entry's folder or the stored file's path; raises ValueError (not an analysis)"""
    from pysyzygos import obsreport
    stem = os.path.splitext(os.path.basename(str(js.get("movie") or "") if isinstance(js, dict) else ""))[0]
    here = find_local(stem + EVENT, js, roots) if stem else None
    return add(here, base, roots)["path"] if here else obsreport.store_analysis(js, base)


def receive(report_bytes, files, base, roots, sent=None):
    """A report pushed with its files (tangra_report's parts). When the same report lies in a recording folder of this
    computer, only the reference is entered (add); else (sent by another computer) the files are kept as copies.

    report_bytes: bytes, the Tangra JSON report
    files: list of (part, filename, bytes), part lightcurve | log | aperture_record | attachment
    base: str, the observations folder
    roots: list of dict(name, path)
    sent: str or None, ISO UTC of the push (an old inbox entry's; None: now)
    Returns: dict, the entry; raises ValueError (not a report, a refused file)"""
    from pysyzygos import tangra_report as TR
    js = TR.check_push(report_bytes, files)
    od = js.get("optionalData") or {}
    ev = str(TR.get(od, "pyStarLight.eventJson") or "")
    names = [TR._safe_name(n, p) for p, n, _ in files]
    lc = next((n for (p, _, _), n in zip(files, names) if p == "lightcurve"), "")
    stem = ev[:-len(EVENT)] if ev.endswith(EVENT) else os.path.splitext(lc)[0]
    if stem:
        stem = TR._safe_name(stem, "report")
        here = find_local(stem + REPORT, js, roots)
        if here and os.path.isfile(here[:-len(REPORT)] + EVENT):
            had = [e.get("updated") or "" for e in entries(base) if e.get("stem") == stem]
            e = add(here[:-len(REPORT)] + EVENT, base, roots)
            return _save(dict(e, updated=max([sent] + had))) if sent else e
    m = TR.match_fields(js)
    ast = " ".join(x for x in (m["asteroid_number"], m["asteroid_name"]) if x)
    stem = stem or _slug(f"{m['date']}_{ast}")
    start = str(TR.get(od, "recording.startUtc") or m["date"])
    e = _entry_for(base, None, stem, start)
    new, used = [], set()
    for part, name, data in [("report", stem + REPORT, report_bytes)] + [(p, n, d) for (p, _, d), n in zip(files, names)]:
        while name in used or name == RECORD:
            name = "_" + name
        used.add(name)
        new.append((dict(part=part, name=name, size=len(data), sha256=hashlib.sha256(data).hexdigest(), copied=True,
                         mtime=None), data))
    if sent and (e.get("updated") or "") > sent:                # older than what the entry has: only a version of it
        want = {f["name"]: f["sha256"] for f, _ in new if f["part"] in COPY_PARTS}
        if all(any(want.get(f["name"]) != f.get("sha256") for f in v if f["name"] in want)
               for v in [e["files"]] + [x["files"] for x in e["versions"]]):
            d = os.path.join(e["path"], "versions", re.sub(r"[^0-9T]", "", sent))
            os.makedirs(d, exist_ok=True)
            for f, data in new:
                if f["part"] in COPY_PARTS:
                    with open(os.path.join(d, f["name"]), "wb") as fh:
                        fh.write(data)
            g = od.get("generator") or {}
            e["versions"].append(dict(sent=sent, software=" ".join(str(g.get(k) or "") for k in (
                "application", "version")).strip(), folder=os.path.basename(d),
                                      files=[{k: f[k] for k in ("part", "name", "size", "sha256")} for f, _ in new]))
            e["versions"].sort(key=lambda v: v["sent"])
        return _save(dict(e, sends=int(e.get("sends") or 0) + 1))
    _keep_version(e, [f for f, _ in new])
    for f, data in new:
        _put_copy(e, f["name"], data=data)
    g = od.get("generator") or {}
    e.update(stem=stem, start=start, files=[f for f, _ in new] + [f for f in e["files"] if f["name"] not in used
                                                                  and not f.get("copied")],
             asteroid=ast, date=m["date"], movie=e.get("movie") or "", version=__version__, updated=sent or _now(),
             software=" ".join(str(g.get(k) or "") for k in ("application", "version")).strip(),
             sends=int(e.get("sends") or 0) + 1)
    return _save(e)


# ----------------------------------------------------------------------------------------------- where the files are
def state(entry, roots, quick=False):
    """Where the recording's files are now.

    entry: dict
    roots: list of dict(name, path)
    quick: bool, only whether the folder is there (no file looked at)
    Returns: dict(state 'found' | 'offline' (its recording folder not connected or not set up here) | 'missing'
        (the recording folder is there, the movie folder is not) | 'copies' (no reference: sent by another
        computer), text str, folder str or None, files list of dict(part, name, size, state 'found' | 'changed' |
        'copy' | 'missing', path str or None))"""
    folder = folder_of(entry, roots)
    r = next((x for x in roots or [] if x["name"] == entry.get("root")), None)
    where = f"{entry.get('root')}/{entry.get('folder')}" if entry.get("folder") else str(entry.get("root"))
    if entry.get("root") is None:
        st, text = "copies", "copies here (sent by another computer)"
    elif folder:
        st, text = "found", where
    elif r is None:
        st, text = "offline", f"{where}: recording folder “{entry['root']}” is not set up on this computer (System tab)"
    elif not os.path.isdir(r["path"]):
        st, text = "offline", f"{where}: {r['path']} is not connected"
    else:
        st, text = "missing", f"{where}: not found (moved?)"
    out = []
    for f in [] if quick else entry.get("files") or []:
        copy = os.path.join(entry["path"], f["name"])
        copy = copy if f.get("copied") and os.path.isfile(copy) else None
        ok = _same(folder, f) if folder else None
        s = "found" if ok else "changed" if ok is False else "copy" if copy else "missing"
        out.append(dict(part=f["part"], name=f["name"], size=f.get("size"), state=s,
                        path=copy or (os.path.join(folder, f["name"]) if ok else None)))
    return dict(state=st, text=text, folder=folder, files=out)


def rescan(entry, base, roots):
    """Look at the movie folder again for files made since (a Tangra .lc, plots). Only while the analysis there is
    still the one entered: a new one is taken over by add, on the user's word (the report may rest on the old).

    entry: dict
    base: str, the observations folder
    roots: list of dict(name, path)
    Returns: dict, the entry (unchanged when its folder is not there)"""
    folder = folder_of(entry, roots)
    p = os.path.join(folder, entry["stem"] + EVENT) if folder else None
    ev = next((f for f in entry["files"] if f["part"] == "event"), None)
    if not p or not ev or not _same(folder, ev):
        return entry
    try:
        return add(p, base, roots, count=False)
    except (RefError, OSError):
        return entry


def locate(entry, folder, base, roots):
    """Point an entry to its movie folder's new place, checked by content; other entries whose folders moved the same
    way follow.

    entry: dict
    folder: str, the folder now holding the files
    base: str, the observations folder
    roots: list of dict(name, path)
    Returns: int, entries found again (this one included); raises RefError"""
    folder = os.path.abspath(os.path.expanduser(str(folder or "").strip()))
    if not os.path.isdir(folder):
        raise RefError("not_visible", f"{folder}: no such folder on this computer")
    ref = to_ref(folder, roots)
    if ref is None:
        raise RefError("outside_folders", f"{folder} is in none of your recording folders: add its archive in the System "
                                          f"tab first")
    if not any(_same(folder, f) for f in entry["files"]):
        raise RefError("changed", f"{folder}: none of this recording's files there (name and content)")
    old = (entry.get("root"), str(entry.get("folder") or ""))
    _save(dict(entry, root=ref[0], folder=ref[1]))
    # the part of the path that changed: 'a/b/x' -> 'c/x' means a/b -> c for the neighbors too
    a, b = old[1].split("/"), ref[1].split("/")
    while len(a) > 0 and len(b) > 0 and a[-1] == b[-1]:
        a, b = a[:-1], b[:-1]
    n = 1
    for e in entries(base):
        if e["path"] == entry["path"] or e.get("root") != old[0] or folder_of(e, roots):
            continue
        parts = str(e.get("folder") or "").split("/")
        if parts[:len(a)] != a:
            continue
        new = dict(e, root=ref[0], folder="/".join(b + parts[len(a):]))
        d = folder_of(new, roots)
        if d and any(_same(d, f) for f in e["files"]):
            _save(new)
            n += 1
    return n


def find_moved(base, roots):
    """Look for the recordings whose movie folder is gone in all recording folders connected now.

    base: str, the observations folder
    roots: list of dict(name, path)
    Returns: int, entries found again"""
    lost = {e["path"]: e for e in entries(base) if e.get("root") and not folder_of(e, roots)}
    n = 0
    while lost:
        path, e = lost.popitem()
        if folder_of(load(path) or e, roots):                        # moved along with one before
            continue
        ev = next((f for f in e["files"] if f["part"] == "event"), None)
        p = find_local(ev["name"], ev["sha256"], roots) if ev else None
        if p:
            try:
                n += locate(e, os.path.dirname(p), base, roots)
            except RefError:
                pass
    return n


# ----------------------------------------------------------------------------------------------- uses
def part_path(entry, part):
    """The kept copy of a part (report, event, lightcurve, log), or None.

    entry: dict
    part: str
    Returns: str path or None"""
    f = next((f for f in _copies(entry) if f["part"] == part), None)
    p = os.path.join(entry["path"], f["name"]) if f else None
    return p if p and os.path.isfile(p) else None


def other_files(entry, roots):
    """Files in the movie folder that are not among the recording's: plots saved by hand under another name, notes, other
    programs' results. Not listed: frames and videos of other recordings, files of unknown kinds.

    entry: dict
    roots: list of dict(name, path)
    Returns: list of str, names; those beginning like the movie first"""
    folder = folder_of(entry, roots)
    if not folder:
        return []
    names = os.listdir(folder)
    known = {f["name"] for f in entry["files"]} | {entry["stem"] + REPORT}
    stems = [n[:-len(EVENT)] for n in names if n.endswith(EVENT) and n[:-len(EVENT)] != entry["stem"]]
    out = [n for n in names if n not in known and not n.startswith(".") and n.lower().endswith(OTHER_EXT)
           and os.path.isfile(os.path.join(folder, n))
           and not any(n.startswith(s) and not (entry["stem"].startswith(s) and n.startswith(entry["stem"])) for s in stems)]
    return sorted(out, key=lambda n: (not n.startswith(entry["stem"]), n.lower()))[:OTHER_MAX]


def hub_files(entry, roots):
    """The files for an IOTA Hub draft besides the report: the light curve, the log and the analysis (event.json; the kept
    copies: they belong to the report sent), the aperture record and every other file PyStarLight wrote (from the movie
    folder, only unchanged and finished ones), then the folder's other files to choose from. The video itself is not
    uploaded.

    entry: dict
    roots: list of dict(name, path)
    Returns: (files list of dict(slot, path, size, text, tick, other), left_out list of str); tick: chosen unless the user
        decides otherwise (the last choice for this recording, else every file PyStarLight wrote, up to
        HUB_ATTACHMENTS attachments)"""
    out, left, n = [], [], 0
    files = state(entry, roots)["files"]
    files = [f for f in files if f["part"] == "event"] + [f for f in files if f["part"] != "event"]     # (ours: first)
    folder, choice = folder_of(entry, roots), entry.get("hub_choice") or {}
    files += [dict(part="attachment", name=x, state="found", path=os.path.join(folder, x), other=True)
              for x in other_files(entry, roots)]
    attached = {f["name"] for f in files if f["part"] in ("event", "attachment") and f["path"]}
    for f in files:
        slot = "attachment" if f["part"] == "event" else f["part"]
        if slot not in ("lightcurve", "log", "aperture_record", "attachment"):
            continue
        other = bool(f.get("other"))
        why = (None if f["path"] else "changed since it was sent: send the analysis again" if f["state"] == "changed"
               else "not found")
        size = os.path.getsize(f["path"]) if f["path"] else 0
        if not why and "-pysyzygos-" not in f["name"] and os.path.dirname(f["path"]) != entry["path"] and time.time() - os.path.getmtime(f["path"]) < WRITE_WAIT_S:
            why = "still being written: open this window again in a moment"
        if not why and size > HUB_MAX.get(slot, size):
            why = f"larger than IOTA Hub takes ({HUB_MAX[slot] // 10 ** 6} MB)"
        if why:
            if not other or f["name"].startswith(entry["stem"]):
                left.append(f"{f['name']}: {why}")
            continue
        tick = bool(choice.get(f["name"], not other))
        if slot == "attachment" and tick and not choice.get(f["name"]):          # (the user's own choices come first)
            n += 1
            tick = n <= HUB_ATTACHMENTS - sum(bool(v) and k in attached for k, v in choice.items())
        out.append(dict(slot=slot, path=f["path"], size=size, text="file" if other else file_text(f["part"], f["name"]),
                        tick=tick, other=other))
    return out, left


def set_hub_choice(path, choice):
    """Remember which files of a recording go to IOTA Hub.

    path: str, the entry's folder
    choice: dict name -> bool
    Returns: None"""
    e = load(path)
    if e:
        e["hub_choice"] = {str(k): bool(v) for k, v in choice.items()}
        _save(e)


def note_hub(path, observation_id, status, files=None):
    """Keep what was uploaded to IOTA Hub from a recording, or a draft's new status.

    path: str, the entry's folder
    observation_id: str, the Hub's id
    status: str, 'draft', 'submitted' or 'deleted'
    files: list of (slot, path) as uploaded, or None (only the status)
    Returns: None"""
    e = load(path)
    if not e:
        return
    h = next((x for x in e["hub"] if x.get("observation_id") == observation_id), None)
    if h is None:
        h = dict(observation_id=observation_id, created=_now())
        e["hub"].append(h)
    h.update(status=status, changed=_now())
    if files is not None:
        h["files"] = [dict(slot=s, name=os.path.basename(p), size=os.path.getsize(p), sha256=sha256(p))
                      for s, p in files]
    _save(e)


# ----------------------------------------------------------------------------------------------- the old inbox
def old_inbox(base):
    """The reports and analyses received before there were entries (observations/inbox/), oldest first.

    base: str, the observations folder
    Returns: list of dict(path, object, date, received, ...) (obsreport.old_inbox)"""
    from pysyzygos import obsreport
    return sorted(obsreport.old_inbox(base), key=lambda x: (x["received"], x["path"]))


def merge_inbox(base, roots):
    """Enter everything in the old inbox as recordings (the same recording sent several times: one entry, the former
    ones its versions) and move the old folders to observations/inbox/merged/; nothing is deleted.

    base: str, the observations folder
    roots: list of dict(name, path)
    Returns: (merged int, left list of str: what stays, and why)"""
    from pysyzygos import obsreport
    done, left = 0, []
    out = os.path.join(obsreport.inbox_dir(base), MERGED)
    for x in old_inbox(base):
        p = x["path"]
        try:
            if os.path.isdir(p):
                with open(os.path.join(p, "report.json"), "rb") as fh:
                    rep = fh.read()
                with open(os.path.join(p, "received.json"), encoding="utf-8") as fh:
                    meta = json.load(fh)
                fs = []
                for f in meta.get("files") or []:
                    with open(os.path.join(p, f["name"]), "rb") as fh:
                        fs.append((f["part"], f["name"], fh.read()))
                receive(rep, fs, base, roots, sent=meta.get("received"))
            else:
                here = find_local(re.sub(r"^\d{14}_", "", os.path.basename(p)), obsreport.load(p), roots)
                if not here:
                    left.append(f"{os.path.basename(p)}: not in a recording folder of this computer")
                    continue
                add(here, base, roots)
        except (OSError, ValueError, KeyError) as ex:
            left.append(f"{os.path.basename(p)}: {ex}")
            continue
        os.makedirs(out, exist_ok=True)
        os.replace(p, os.path.join(out, os.path.basename(p)))
        done += 1
    return done, left
