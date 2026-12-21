"""owcmy.py - OccultWatcher Cloud "My Events" with the user's own API key.

OccultWatcher documents one API for programs (https://www.occultwatcher.net/help/my-events-api.html): read-only, the
events the user has announced a station for, the key in the OW-ApiKey header. Its rules: each user's own key (never
built into software), only one's own announced events, a few fetches a day (never polling, never bulk). The key is
kept in the settings folder (home.config_dir()/owc.json, mode 600, like iota_hub.json), never in the data folder,
never sent to a page. Standard library only. The per-asteroid lookup of owc.py is never made with this key.
"""
import json
import os
import tempfile
import urllib.request

from pysyzygos.version import __version__
from pysyzygos import urls as U

FILE = "owc.json"
ENV = "PYSYZYGOS_OWC_KEY"
TIMEOUT_S = 30


def key_file():
    """The key's file: home.config_dir()/owc.json.

    Returns: str
    """
    from pysyzygos import home
    return os.path.join(home.config_dir(), FILE)


def load_config(path=None):
    """The stored settings {'api_key': ...}, or {} when not set.

    path: str or None, the file (None: key_file())
    Returns: dict
    """
    try:
        with open(path or key_file(), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def api_key(path=None):
    """The key in use: env PYSYZYGOS_OWC_KEY, else the stored one, else ''.

    path: str or None, the file (None: key_file())
    Returns: str
    """
    return (os.environ.get(ENV) or load_config(path).get("api_key") or "").strip()


def save_key(key, path=None):
    """Store the key (mode 600, atomic); an empty key removes the file.

    key: str, the OWC API key
    path: str or None, the file (None: key_file())
    Returns: str, the file's path
    """
    path = path or key_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not str(key or "").strip():
        if os.path.exists(path):
            os.remove(path)
        return path
    d = dict(load_config(path), api_key=str(key).strip())
    fd, tmp = tempfile.mkstemp(prefix=".owc-", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return path


def masked(key):
    """The key as shown on screen: its first 4 characters, the rest hidden ('e9e0…****').

    key: str
    Returns: str ('' without a key)
    """
    k = str(key or "")
    return f"{k[:4]}…****" if len(k) > 8 else ("****" if k else "")


def looks_valid(key):
    """Whether a pasted text looks like an OWC key (32 hexadecimal digits, dashes allowed: a GUID).

    key: str
    Returns: bool
    """
    k = str(key or "").strip().replace("-", "").lower()
    return len(k) == 32 and all(c in "0123456789abcdef" for c in k)


class LoginNeeded(RuntimeError):
    """OWC answered 401: no key, or the key is not valid."""


def get(path, key=None, opener=None, timeout=TIMEOUT_S):
    """One GET of the My Events API (U.URL_OWC_MY_EVENTS + path) with the key in the OW-ApiKey header.

    path: str, e.g. 'events/list', 'events/details-list', 'owc/event/my/<Id>/occelmnts'
    key: str or None, the key (None: api_key())
    opener: callable(request, timeout) -> response, or None (net.urlopen; tests pass a stand-in)
    timeout: float, s
    Returns: the decoded JSON answer (list or dict); raises LoginNeeded on 401, urllib errors otherwise
    """
    import urllib.error
    key = key or api_key()
    if not key:
        raise LoginNeeded("no OccultWatcher API key set (System tab)")
    req = urllib.request.Request(U.URL_OWC_MY_EVENTS + path, headers={
        "OW-ApiKey": key, "Accept": "application/json", "User-Agent": f"PySyzygos/{__version__}"})
    if opener is None:
        from pysyzygos import net
        opener = net.urlopen
    try:
        with opener(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as ex:
        if ex.code == 401:
            raise LoginNeeded("OccultWatcher did not accept the API key (401)") from None
        raise


def events(key=None, opener=None):
    """Your announced events (events/list): upcoming and those of the last 3 days.

    key: str or None, the key (None: api_key())
    opener: callable or None, as get()
    Returns: list of dict (OWC's fields: Id, Object, EventTimeUtc, StarMag, MagDrop, MaxDurSec, ...)
    """
    d = get("events/list", key, opener)
    return d if isinstance(d, list) else []


# ------------------------------------------------------------------ the tables' OWC line from My Events
COPY = "owc_my_events.json"              # in the data folder: the last details-list answer and when it came
MIN_FETCH_S = 3600.0                     # OWC: "a few times a day, or just before an observing session"
STAR_TOL_ARCSEC = 2.0                    # our corrected direction vs OWC's J2000 place of the star
POS_NAMES = {0: "in the shadow path", 1: "within 1 sigma", 2: "within 3 sigma", 3: "outside"}
REPORT_NAMES = {0: "", 1: "miss", 2: "clouded out", 3: "technical failure", 4: "positive", 5: "no observation",
                6: "report to follow"}


def details(folder=".", force=False, key=None, opener=None, now=None):
    """Your announced events with their stations (events/details-list), fetched at most once per MIN_FETCH_S: an
    earlier answer in <folder>/owc_my_events.json is used while it is younger, unless force.

    folder: str, the data folder
    force: bool, fetch even when the copy is young
    key: str or None, the key (None: api_key())
    opener: callable or None, as get()
    now: float or None, Unix s (tests)
    Returns: (list of dict events, float age of the answer in s, bool fetched now)
    """
    import time
    now = time.time() if now is None else now
    path = os.path.join(folder, COPY)
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = None
    if old and not force and now - float(old.get("fetched", 0)) < MIN_FETCH_S:
        return old.get("events") or [], now - float(old["fetched"]), False
    d = get("events/details-list", key, opener)
    evs = d if isinstance(d, list) else []
    fd, tmp = tempfile.mkstemp(prefix=".owc_my-", dir=os.path.abspath(folder))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(dict(fetched=now, events=evs), fh)
    os.replace(tmp, path)
    return evs, 0.0, True


def _number(obj):
    """The asteroid number of OWC's 'Object' ('(3200) Phaethon' -> '3200'), or ''."""
    import re
    m = re.match(r"\s*\((\d+)\)", str(obj or ""))
    return m.group(1) if m else ""


def _utc(text):
    from datetime import datetime, timezone
    s = str(text or "").strip().rstrip("Z").replace(" ", "T")
    try:
        return datetime.fromisoformat(s.split(".")[0]).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _sep_arcsec(ra1, de1, ra2, de2):
    """Angle between two directions (deg) in arcsec."""
    import math
    r1, d1, r2, d2 = map(math.radians, (ra1, de1, ra2, de2))
    c = math.sin(d1) * math.sin(d2) + math.cos(d1) * math.cos(d2) * math.cos(r1 - r2)
    return math.degrees(math.acos(max(-1.0, min(1.0, c)))) * 3600.0


def match(record, evs, tol_min=None):
    """The announced OWC event of a record: same asteroid number, time within tol_min, the star by position (match
    'star') or, without a star position, by time alone ('time').

    record: dict, the event's record (target_id, best_utc, star_ra, star_dec deg)
    evs: list of dict, details() events
    tol_min: float or None, minutes (None: constants.OWC_TIME_TOL_MIN)
    Returns: (dict OWC event, 'star' | 'time') or (None, None)
    """
    from pysyzygos.constants import OWC_TIME_TOL_MIN
    tol = (tol_min if tol_min is not None else OWC_TIME_TOL_MIN) * 60.0
    num = str(record.get("target_id", "")).strip().split("+")[0]
    when = _utc(record.get("best_utc"))
    if not num.isdigit() or when is None:
        return None, None
    try:
        ra, de = float(record.get("star_ra")), float(record.get("star_dec"))
    except (TypeError, ValueError):
        ra = de = None
    best = None
    for ev in evs:
        if _number(ev.get("Object")) != num:
            continue
        times = [_utc(ev.get("EventTimeUtc"))] + [_utc(s.get("EventTimeUtc")) for s in ev.get("Stations") or []]
        dt = min((abs((t - when).total_seconds()) for t in times if t), default=None)
        if dt is None or dt > tol:
            continue
        if ra is not None and ev.get("RAJ2000Hours") is not None and ev.get("DEJ2000Deg") is not None:
            if _sep_arcsec(ra, de, 15.0 * float(ev["RAJ2000Hours"]), float(ev["DEJ2000Deg"])) <= STAR_TOL_ARCSEC:
                return ev, "star"
            continue                                     # another star of the same asteroid
        if best is None or dt < best[0]:
            best = (dt, ev)
    return (best[1], "time") if best else (None, None)


def summary(ev, how):
    """The owc.py cache entry of an announced event (so the tables' OWC line and owc.cached_id work as before): id,
    page url, time, tags (the prediction feed), stations (name, signed distance from the center line, position,
    report), match, source 'my events'.

    ev: dict, an OWC My Events event
    how: str, 'star' or 'time'
    Returns: dict
    """
    st = []
    for s in ev.get("Stations") or []:
        pos = POS_NAMES.get(s.get("StationPos"), "")
        rep = REPORT_NAMES.get(s.get("Report"), "")
        st.append(dict(obs=str(s.get("StationName") or "") + (" (yours)" if s.get("IsOwnStation") else ""),
                       dist=s.get("ChordOffsetKm"), cmtmt=pos, report=bool(s.get("Report")),
                       report_text=rep))
    feed = str(ev.get("Feed") or "").strip()
    return dict(id=ev.get("OwcId"), url=U.URL_OWC_EVENT_PAGE + str(ev.get("OwcId") or ""),
                time=ev.get("EventTimeUtc"), tags=[feed] if feed else [], stations=st, match=how,
                source="my events", my_id=ev.get("Id"), sigma1_km=ev.get("OneSigmaErrorWidthKm"),
                prediction_updated=ev.get("PredictionUpdated"))


def check(records, folder=".", force=False, key=None, opener=None):
    """Fill owc.py's cache (owc_cache.json) for the records from your announced events. Only records never looked
    up (not in the cache, found or not) are asked for: when there are none, no request at all; else one details-list
    request (or the copy younger than MIN_FETCH_S). Each looked-up record stays in the cache, found or not, until
    clear() (the GUI's "Clear OWC info").

    records: list of dict, the tables' records
    folder: str, the data folder
    force: bool, look every record up again (and fetch even when the copy is young)
    key: str or None, the key (None: api_key())
    opener: callable or None, as get()
    Returns: dict(found, missing (records looked up now), cached (records already in the cache), announced (events in
        My Events, None without a request), age_s, fetched, requested)
    """
    from datetime import datetime, timezone
    from pysyzygos import owc
    cache = owc.load(folder)
    todo = [r for r in records if force or owc.key(r) not in cache]
    out = dict(found=0, missing=len(todo), cached=len(records) - len(todo), announced=None, age_s=None,
               fetched=False, requested=False)
    if not todo:
        return out
    evs, age, fetched = details(folder, force, key, opener)
    out.update(announced=len(evs), age_s=age, fetched=fetched, requested=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    for r in todo:
        ev, how = match(r, evs)
        cache[owc.key(r)] = dict(checked=stamp, event=summary(ev, how) if ev is not None else None,
                                 source="my events")
        out["found"] += ev is not None
    fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=os.path.abspath(folder), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=1)
    os.replace(tmp, os.path.join(folder, owc.CACHE))
    return out


def clear(folder="."):
    """Forget all OWC information: the tables' cache (owc_cache.json) and the last My Events answer, so the next
    check looks every event up again.

    folder: str, the data folder
    Returns: int, the number of events that were in the cache
    """
    from pysyzygos import owc
    n = len(owc.load(folder))
    for name in (owc.CACHE, COPY):
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass
    return n


def find_record(tid, utc, root=".", favs=None):
    """The record of an event shown in a table: a favorite of that target and time, else the newest event of that
    target and time (to the ms, then the minute) in the results database (any list).

    tid: str, the target id
    utc: str, the event's time (best_utc)
    root: str, the data folder
    favs: list of dict or None, the favorites (None: favorites.load())
    Returns: dict record, or None
    """
    from pysyzygos import db, favorites
    favs = favorites.load() if favs is None else favs
    for f in favs:
        r = f.get("record") or {}
        if str(r.get("target_id", "")).strip() == str(tid).strip() and str(r.get("best_utc", ""))[:19] == utc[:19]:
            return r
    try:
        from pysyzygos import config as cfg
        res_db = getattr(cfg, "results_db", db.DEFAULT)
    except Exception:
        res_db = db.DEFAULT
    path = os.path.join(root, res_db)
    if not os.path.isfile(path):
        return None
    con = db.connect(path)
    try:
        for prefix in (favorites.utc_id(utc), utc[:16]):
            rec, _ = db.find_event_run(con, tid, prefix)
            if rec is not None:
                return {k: db._cell(v) for k, v in rec.items()}
    finally:
        con.close()
    return None


def recheck(record, folder=".", key=None, opener=None):
    """Look one event up again (the user asked: right-click on its OWC line): a fresh details-list request, the
    cache entry replaced.

    record: dict, the event's record
    folder: str, the data folder
    key, opener: as get()
    Returns: dict(ok, found, label, tip, url, msg)
    """
    from pysyzygos import owc
    res = check([record], folder, force=True, key=key, opener=opener)
    hit = owc.info(record.get("target_id"), record.get("best_utc"), owc.load(folder))
    if not hit:
        return dict(ok=True, found=False, msg=f"Not among your {res['announced']} announced events (OccultWatcher, "
                                               "just now)")
    label, tip, url = hit
    return dict(ok=True, found=True, label=label, tip=tip, url=url, msg=f"OccultWatcher: {label} (just now)")
