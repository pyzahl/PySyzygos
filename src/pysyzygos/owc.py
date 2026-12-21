"""owc.py - look up events in OccultWatcher Cloud (OWC): the prediction feeds (tags such as IBEROC) and the
observers who signed up (stations). On by default since 1.3.3 (config `owc_feeds`, before: `owc_lookup`, off): the
"Check OWC Feeds" button in the GUI's Results and Favorites tabs.

It uses the interface behind OWC's public event pages (no login; undocumented, so it can change): per event one
search by asteroid number and date, `events/?astNo=&dt=&bf=`, and one detail request, `event/<id>`. The OWC event is
matched by the star's Gaia DR3 id, else by time. Requests go one at a time with a pause, name PySyzygos in the user
agent, and run only when the user clicks the button. Results are kept in <data folder>/owc_cache.json (shown in
the report and favorites tables, linked to the OWC event page). Standard library only.
"""
from pysyzygos.version import __version__, __url__
from pysyzygos import net                      # https with certifi's certificate authorities
from pysyzygos import urls as U
import json, os, tempfile, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

CACHE = "owc_cache.json"
PAUSE_S = 1.0                     # between requests: gentle on OWC's server
from pysyzygos.constants import OWC_TIME_TOL_MIN as TIME_TOL_MIN   # (constants.py)
from pysyzygos.constants import OWC_SEARCH_TOL_MIN as SEARCH_TOL_MIN   # (constants.py)
UA = f"PySyzygos/{__version__} (+{__url__})"
_last = [0.0]


class LoginNeeded(OSError):
    """OWC refuses requests without a login."""


def _get(url, timeout=20):
    """JSON from url (one polite request)."""
    wait = PAUSE_S - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with net.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as ex:                         # name the request: which one failed, and how
        if ex.code in (401, 403):                                # (2026-12-17: the public look-up answers 401)
            raise LoginNeeded("OccultWatcher Cloud no longer answers without a login: event look-ups are not possible "
                              f"(HTTP {ex.code})") from None
        raise OSError(f"HTTP {ex.code} {ex.reason} for {url}") from None
    except urllib.error.URLError as ex:
        raise OSError(f"{ex.reason} for {url}") from None
    finally:
        _last[0] = time.time()


def search(ast_no, date, buffer_days=1):
    """OWC events of an asteroid within date +/- buffer_days (list of dicts: id, time, star, tags, rank, ...)."""
    q = urllib.parse.urlencode({"astNo": int(ast_no), "dt": date, "bf": int(buffer_days)})
    return _get(f"{U.URL_OWC_API}/events/?{q}") or []


def event(event_id):
    """One OWC event in detail (tags, stations, gaia, predictions, ...)."""
    return _get(f"{U.URL_OWC_API}/event/{urllib.parse.quote(str(event_id), safe='')}")


def _owc_time(text):
    """'2026-Oct-11, 22:51:08' -> aware UTC datetime, or None."""
    try:
        return datetime.strptime(str(text).replace(",", "").strip(), "%Y-%b-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _utc(text):
    base = str(text).strip().rstrip("Z").split(".")[0]
    return datetime.fromisoformat(base).replace(tzinfo=timezone.utc)


def summary(detail, match):
    """The cache entry of an OWC event: id, page url, tags, stations (observer, signed distance from the centre line
    in km, commitment), match ('star' or 'time')."""
    st = [dict(obs=s.get("obs") or "", dist=s.get("dist"), cmtmt=s.get("cmtmt") or "", report=bool(s.get("report")))
          for s in (detail.get("stations") or [])]
    return dict(id=detail.get("id"), url=U.URL_OWC_EVENT_PAGE + str(detail.get("id")), time=detail.get("time"),
                tags=[t.get("name") for t in (detail.get("tags") or []) if t.get("name")], stations=st, match=match)


def lookup(record):
    """The OWC event for a hit_log record (target_id, best_utc, star): summary(...) or None (not on OWC)."""
    if not str(record["target_id"]).strip().isdigit():          # OWC searches by asteroid number only
        return None
    when = _utc(record["best_utc"])
    found = search(record["target_id"], when.strftime("%Y-%m-%d"), 1)
    cands = []
    for e in found:
        t = _owc_time(e.get("time"))
        if t is not None and abs((t - when).total_seconds()) <= SEARCH_TOL_MIN * 60:
            cands.append((abs((t - when).total_seconds()), e))
    cands.sort(key=lambda x: x[0])
    star = str(record.get("star", "")).split(".")[0]
    if (record.get("star_release") or "Gaia DR3") != "Gaia DR3":
        star = ""                                     # OWC's events carry Gaia DR3 ids: match by time only
    first = None
    for dt_s, e in cands[:3]:
        d = event(e["id"])
        if str(((d or {}).get("gaia") or {}).get("id") or "") == star and star:
            return summary(d, "star")
        if first is None and dt_s <= TIME_TOL_MIN * 60:
            first = d
    return summary(first, "time") if first else None


def key(record):
    return f"{str(record['target_id']).strip()}_{str(record['best_utc'])[:16]}"


def load(folder="."):
    try:
        with open(os.path.join(folder, CACHE), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def check(records, folder=".", progress=None):
    """Look up the records in OWC and save the results in the cache (also 'not on OWC'). Returns (found, checked,
    errors). progress(i, n): optional callback."""
    cache, found, errors = load(folder), 0, []
    for i, r in enumerate(records, 1):
        try:
            res = lookup(r)
        except LoginNeeded as ex:                                 # the same for every event: not asked again
            errors.append(str(ex))
            break
        except Exception as ex:                                   # network trouble: keep going, report it
            errors.append(f"{r.get('target_id')} {str(r.get('best_utc'))[:16]}: {str(ex)[:300]}")
            continue
        cache[key(r)] = dict(checked=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), event=res)
        found += res is not None
        if progress:
            progress(i, len(records))
    fd, tmp = tempfile.mkstemp(prefix="pysyzygos-", dir=os.path.abspath(folder), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=1)
    os.replace(tmp, os.path.join(folder, CACHE))
    return found, len(records) - len(errors), errors


def cached_id(record, folder="."):
    """The OWC event id of a record from an earlier look-up (matched by its star), or None. No request.

    record: dict or None (target_id, best_utc)
    folder: str, the data folder
    Returns: str or None"""
    if not record or not record.get("best_utc"):
        return None
    ev = (load(folder).get(key(record)) or {}).get("event") or {}
    return ev.get("id") if ev.get("match") == "star" else None


def info(target_id, best_utc, cache):
    """(label, hover text, url) for the tables, or None if not checked or not on OWC."""
    entry = cache.get(f"{str(target_id).strip()}_{str(best_utc)[:16]}")
    ev = (entry or {}).get("event")
    if not ev:
        return None
    n = len(ev["stations"])
    label = "OWC" + (" " + " ".join(ev["tags"]) if ev["tags"] else "") + f" · {n} station{'s' if n != 1 else ''}"
    mine = ev.get("source") == "my events"
    lines = [f"OccultWatcher Cloud event {ev['id']} ({ev.get('time') or ''}), "
             + ("from your My Events, " if mine else "") + f"checked {entry['checked'][:16]} UTC"
             + ("" if ev.get("match") == "star" else "; matched by time only")]
    if mine and ev.get("sigma1_km") is not None:
        lines.append(f"OWC's path uncertainty: {ev['sigma1_km']} km (1 sigma)")
    for s in ev["stations"]:
        d = f"{s['dist']:+.1f} km" if isinstance(s.get("dist"), (int, float)) else "?"
        if mine:
            lines.append(f"{s['obs']}: {d} from the center line" + (f", {s['cmtmt']}" if s.get("cmtmt") else "")
                         + (f", reported: {s['report_text']}" if s.get("report_text") else ""))
        else:
            lines.append(f"{s['obs']}: {d} from the centre line, commitment {s['cmtmt'] or '?'}"
                         + (", reported" if s.get("report") else ""))
    return label, "\n".join(lines), ev["url"]
