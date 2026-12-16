"""tangra_report.py - the asteroid occultation report as a Tangra JSON report, format version 1.

Spec: H. Pavlov, http://www.hristopavlov.net/json-report-format.html (Markdown for programs: json-report-format.md).
Any program may write it; IOTA Hub takes it as an observation's `report` file. Contract on our side:
docs/observation_interface.md, section 2c (decided 2026-11-30):

- the measuring program (PyStarLight first) writes the file: events (D/R final, errorSeconds = 1 sigma), result,
  timing method/source/device from the video's metadata, optionalData timing/equipment/recording/lightCurve,
  generator; what it does not know is null;
- the Observation Manager completes the null members from the matching favorite, its site and the observer's
  settings (`complete`, with the origin of every value), checks the file (`check`), and stores what senders push
  (`store`: observations/inbox/<stamp>_<name>.report/ with report.json, the light curve, the log, attachments);
- prediction: `source` "PySyzygos" is not in the spec's closed list yet, so it is left out; `owcEventId` when the
  OccultWatcher Cloud check found the event; our own member optionalData.pysyzygos says where the prediction came from.

Standard library only (no SPICE): used by the observation GUI's API and tests.
"""
from pysyzygos.version import __version__
import json, os, re, tempfile
from datetime import datetime, timedelta, timezone

SPEC_URL = "http://www.hristopavlov.net/json-report-format.html"
FORMAT_VERSION = 1

# closed lists of the spec (reportData and the optionalData members we write)
CLOSED = {
    "result": ("Positive", "Negative"),
    "site.datum": ("WGS84", "NAD1927", "EP1950", "Tokyo", "GBSN80", "Other"),
    "telescope.type": ("Newtonian", "SCT", "Refractor", "Dobsonian", "Binoculars", "NoOpticalAid", "Other"),
    "timing.method": ("VideoFrameAnalysis",),
    "timing.source": ("GpsTimeInserted", "GpsOtherLinking", "VideoAudioTimeSignal", "TapeRecorderTimeSignal",
                      "EyeEarTimeSignal", "Stopwatch", "RadioBroadcast", "Other"),
    "timing.device": ("Stopwatch", "WWV Radio Time", "Beeperbox", "GPS", "Computer NTP", "KIWI-OSD", "IOTA-VTI",
                      "GPS-ABC", "ADVS", "Cellphone", "Other - Specify in Comments"),
    "conditions.stability": ("Steady", "SlightFlickering", "StrongFlickering"),
    "conditions.transparency": ("Clear", "Fog", "ThinCloud", "ThickCloud", "BrokenCloud", "StarFaint",
                                "AvertedVision"),
}
OPTIONAL_CLOSED = {"submission.region": ("Australasia", "Europe", "NorthAmerica", "Other"),
                   "prediction.source": ("OccultWatcherCloudMyEvents", "OccultWatcherCloudSearch", "OccultLocal",
                                         "Pasted")}
# reportData members that must be present (asteroid.number may be null: an unnumbered asteroid); "recommended" ones
# (predictedTimeAtSiteUtc, conditions) are not required
REQUIRED = ("formatVersion", "result", "event.date", "asteroid.name", "star.catalogue", "star.number",
            "observers.names", "observers.moreThanListed", "site.location", "site.longitude", "site.latitude",
            "site.altitudeMetres", "site.datum", "telescope.apertureCm", "telescope.type", "timing.method",
            "timing.source", "timing.device", "comments", "events")
# our datum / telescope codes (obsreport, IOTA-ES form) -> the spec's words
DATUM_WORDS = {"": "WGS84", "N": "NAD1927", "E": "EP1950", "T": "Tokyo", "G": "GBSN80", "*": "Other"}
TELESCOPE_WORDS = {"1": "Refractor", "2": "Newtonian", "3": "SCT", "4": "Dobsonian", "5": "Binoculars", "6": "Other",
                   "7": "NoOpticalAid", "8": "Other"}
TIME_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,7})?Z$")
REPORT_SUFFIX = ".report"            # inbox folder per pushed report
PART_EXT = {"lightcurve": (".csv",), "log": (".txt",), "aperture_record": (".lc", ".pymovie"), "attachment": None}
BLOCKED_EXT = {".exe", ".bat", ".cmd", ".sh", ".ps1", ".js", ".py", ".php", ".pl", ".rb", ".jar", ".msi", ".dll",
               ".so"}                 # as IOTA Hub refuses them


def get(js, path):
    """The member at a dotted path ('site.longitude') of reportData-like dicts, or None."""
    x = js
    for k in path.split("."):
        if not isinstance(x, dict):
            return None
        x = x.get(k)
    return x


def put(js, path, value):
    ks = path.split(".")
    x = js
    for k in ks[:-1]:
        if not isinstance(x.get(k), dict):
            x[k] = {}
        x = x[k]
    x[ks[-1]] = value


def _empty(v):
    return v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, list) and not v)


def check(js):
    """Problems of a report (texts; [] = complete): required reportData members missing, values outside the closed
    lists, events (times, errors, D != R; at least one for a positive, none for a negative)."""
    out = []
    if not isinstance(js, dict) or not isinstance(js.get("reportData"), dict):
        return ["not a Tangra JSON report (no reportData)"]
    rd = js["reportData"]
    for p in REQUIRED:
        v = get(rd, p)
        if p == "comments":
            if not isinstance(v, str):
                out.append("missing: reportData.comments (\"\" for none)")
        elif p == "observers.moreThanListed":
            if not isinstance(v, bool):
                out.append("missing: reportData.observers.moreThanListed")
        elif p == "events":
            if not isinstance(v, list):
                out.append("missing: reportData.events")
        elif _empty(v):
            out.append(f"missing: reportData.{p}")
    if get(rd, "formatVersion") not in (None, FORMAT_VERSION):
        out.append(f"formatVersion {get(rd, 'formatVersion')}: this program writes version {FORMAT_VERSION}")
    if "number" not in (rd.get("asteroid") or {}):
        out.append("missing: reportData.asteroid.number (null for an unnumbered asteroid)")
    for p, ok in CLOSED.items():
        v = get(rd, p)
        if not _empty(v) and v not in ok:
            out.append(f"reportData.{p}: {v!r} is not one of {', '.join(ok)}")
    od = js.get("optionalData") or {}
    for p, ok in OPTIONAL_CLOSED.items():
        v = get(od, p)
        if not _empty(v) and v not in ok:
            out.append(f"optionalData.{p}: {v!r} is not one of {', '.join(ok)}")
    for k in ("longitude", "latitude", "altitudeMetres"):
        v = get(rd, "site." + k)
        if v is not None and not isinstance(v, (int, float)):
            out.append(f"reportData.site.{k} must be a number")
    ev = rd.get("events")
    if isinstance(ev, list):
        if rd.get("result") == "Positive" and not ev:
            out.append("a positive report needs at least one event")
        if rd.get("result") == "Negative" and ev:
            out.append("a negative report has no events (events: [])")
        for i, e in enumerate(ev, 1):
            d, r = (e.get(k) if isinstance(e.get(k), dict) else None for k in ("d", "r"))
            if not d and not r:
                out.append(f"event {i}: neither D nor R")
            for nm, x in (("d", d), ("r", r)):
                if not x:
                    continue
                if not TIME_RE.match(str(x.get("timeUtc") or "")):
                    out.append(f"event {i}: {nm}.timeUtc {x.get('timeUtc')!r} is not ISO 8601 UTC with Z")
                err = x.get("errorSeconds")
                if not isinstance(err, (int, float)) or err < 0.001:
                    out.append(f"event {i}: {nm}.errorSeconds must be a number >= 0.001")
            if d and r and d.get("timeUtc") == r.get("timeUtc"):
                out.append(f"event {i}: D and R must not be the same time")
            if not isinstance(e.get("secondStar"), bool):
                out.append(f"event {i}: secondStar (true/false) missing")
    if _empty(get(od, "generator.application")) or _empty(get(od, "generator.version")):
        out.append("optionalData.generator.application and version should name the program that wrote the file")
    return out


def _utc_z(text):
    """'2026-11-29T08:38:44.487' (or with an offset) -> '2026-11-29T08:38:44.487Z'; '' if unreadable."""
    s = str(text or "").strip().replace(" ", "T")
    if not s:
        return ""
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if t.tzinfo:
        t = t.astimezone(timezone.utc).replace(tzinfo=None)
    return t.isoformat(timespec="milliseconds") + "Z"


def star_of(record):
    """(catalogue, number) of a favorite's star for reportData.star: UCAC4, else TYC, else HIP, else Gaia DR3."""
    r = record or {}
    u, t, h = (str(r.get(k) or "").strip() for k in ("star_ucac4", "star_tyc", "star_hip"))
    h = h[:-2] if h.endswith(".0") else h
    g = str(r.get("star") or "").strip().split(".")[0]
    if (str(r.get("star_release") or "").strip() or "Gaia DR3") != "Gaia DR3":
        g = ""                                     # a DR4 id: not in the spec's catalogue list (check asks for it)
    for cat, num in (("UCAC4", u), ("TYC", t), ("HIP", h), ("Gaia DR3", g)):
        if num:
            return cat, num
    return "", ""


def complete(js, entry=None, site=None, settings=None, owc_id=None):
    """Fill the members the sender left null or out, from a favorite (favorites.load() entry), its site (sites.py
    dict of that site, optional) and the observer's settings (dict: observers [names], location, telescope_type,
    datum, region, station, email). Never overwrites a value the sender gave. Returns (report, origins) with
    origins = {dotted path: 'favorite' | 'site' | 'settings' | 'PySyzygos'} for every value added here."""
    from pysyzygos import obsreport
    js = json.loads(json.dumps(js if isinstance(js, dict) else {}))          # a copy
    rd = js.setdefault("reportData", {})
    od = js.setdefault("optionalData", {})
    origins = {}
    s0 = settings or {}

    def fill(d, path, value, origin, prefix="reportData."):
        if _empty(value) and not isinstance(value, bool) and value != 0:
            return
        if path == "asteroid.number":
            if "number" in (d.get("asteroid") or {}) and d["asteroid"]["number"] is not None:
                return
        elif not _empty(get(d, path)) or isinstance(get(d, path), bool):
            return
        put(d, path, value)
        origins[prefix + path] = origin

    if rd.get("formatVersion") is None:
        rd["formatVersion"] = FORMAT_VERSION
    if entry:
        r, st = entry.get("record") or {}, entry.get("site") or {}
        num, name = obsreport._name_parts(r.get("target_id"), r.get("target_name"))
        if not name:                          # '43169 (1999 XE167)': no name, the provisional designation instead
            m = re.search(r"\(([^()]+)\)\s*$", str(r.get("target_name") or ""))
            name = m.group(1).strip() if m else ""
        if "number" not in (rd.get("asteroid") or {}):
            put(rd, "asteroid.number", int(num) if num else None)
            origins["reportData.asteroid.number"] = "favorite"
        else:
            fill(rd, "asteroid.number", int(num) if num else None, "favorite")
        fill(rd, "asteroid.name", name, "favorite")
        cat, sn = star_of(r)
        if _empty(get(rd, "star.catalogue")) and _empty(get(rd, "star.number")):
            fill(rd, "star.catalogue", cat, "favorite")
            fill(rd, "star.number", sn, "favorite")
        when = _utc_z(r.get("best_utc"))
        fill(rd, "event.date", when[:10], "favorite")
        fill(rd, "event.predictedTimeAtSiteUtc", when, "favorite")
        for k, v in (("longitude", st.get("lon")), ("latitude", st.get("lat")), ("altitudeMetres", st.get("ele"))):
            try:
                fill(rd, "site." + k, round(float(v), 6 if k != "altitudeMetres" else 1), "favorite")
            except (TypeError, ValueError):
                pass
        if _empty(get(od, "submission.station")) and st.get("name"):
            fill(od, "submission.station", str(st["name"]), "favorite", "optionalData.")
        orbit = (entry.get("phys") or {}).get("orbit")
        orbit = orbit[0] if isinstance(orbit, (list, tuple)) and orbit else (orbit or "")
        if "pysyzygos" not in od:
            od["pysyzygos"] = {k: v for k, v in dict(version=entry.get("version") or __version__,
                                                     favorite=entry.get("key") or "", predictedUtc=when,
                                                     orbit=str(orbit)).items() if v}
            origins["optionalData.pysyzygos"] = "PySyzygos"
    if owc_id:
        fill(od, "prediction.owcEventId", str(owc_id), "PySyzygos", "optionalData.")
    s = site or {}
    if s:
        fill(rd, "telescope.apertureCm", s.get("aperture_cm"), "site")
        loc = str(s.get("location") or "").strip()
        fill(rd, "site.location", loc, "site")
    fill(rd, "observers.names", [n for n in (s0.get("observers") or []) if str(n).strip()], "settings")
    if not isinstance(get(rd, "observers.moreThanListed"), bool) and get(rd, "observers.names"):
        put(rd, "observers.moreThanListed", bool(s0.get("more_than_listed", False)))
        origins["reportData.observers.moreThanListed"] = "settings"
    fill(rd, "site.location", s0.get("location"), "settings")
    fill(rd, "site.datum", s0.get("datum") or ("WGS84" if not _empty(get(rd, "site.longitude")) else None),
         "settings")
    fill(rd, "telescope.type", s0.get("telescope_type"), "settings")
    for k in ("region", "email"):
        fill(od, "submission." + k, s0.get(k), "settings", "optionalData.")
    if not isinstance(rd.get("comments"), str):
        rd["comments"] = ""
        origins["reportData.comments"] = "PySyzygos"
    return js, origins


def match_fields(js):
    """The fields obsreport.matching needs (asteroid number/name, date) from a report."""
    rd = (js or {}).get("reportData") or {}
    num = get(rd, "asteroid.number")
    date = get(rd, "event.date") or ""
    if not date:
        ev = rd.get("events") or []
        t = (get(ev[0], "d.timeUtc") or get(ev[0], "r.timeUtc")) if ev else ""
        date = str(t or "")[:10]
    return dict(asteroid_number=str(num) if num not in (None, "") else "",
                asteroid_name=str(get(rd, "asteroid.name") or ""), date=date)


def _safe_name(name, default):
    base = os.path.basename(str(name or "")).strip().replace("\x00", "")
    base = re.sub(r"[^A-Za-z0-9._+ -]", "_", base).strip(". ")
    return base or default


def check_push(report_bytes, files=()):
    """The report of a push, checked with its files.

    report_bytes: bytes or str, the Tangra JSON report
    files: iterable of (part, filename, bytes), part lightcurve (.csv), log (.txt), aperture_record (.lc, .pymovie) or
        attachment
    Returns: dict, the report; raises ValueError (not JSON, not a Tangra JSON report, a wrong or blocked extension)"""
    try:
        js = json.loads(report_bytes.decode("utf-8-sig") if isinstance(report_bytes, bytes) else report_bytes)
    except (ValueError, UnicodeDecodeError) as ex:
        raise ValueError(f"the report is not JSON ({ex})")
    if not isinstance(js, dict) or not isinstance(js.get("reportData"), dict):
        raise ValueError("not a Tangra JSON report (no reportData)")
    seen = set()
    for part, fname, _ in files:
        if part not in PART_EXT:
            raise ValueError(f"unknown part {part!r} (report, lightcurve, log, aperture_record, attachment)")
        ext = os.path.splitext(str(fname))[1].lower()
        if ext in BLOCKED_EXT:
            raise ValueError(f"{fname}: this kind of file is not accepted")
        if PART_EXT[part] and ext not in PART_EXT[part]:
            raise ValueError(f"{fname}: the {part} must be {' or '.join(PART_EXT[part])}")
        if part != "attachment" and part in seen:
            raise ValueError(f"more than one {part}")
        seen.add(part)
    return js


def store(report_bytes, files=(), folder=None):
    """Keep a pushed report and its files in observations/inbox/<stamp>_<name>.report/ (written to a temporary
    folder, then renamed). Until 1.10.5; now recordings.receive, whose merge_inbox takes these folders over.

    report_bytes, files: as check_push
    folder: str or None, the observations folder
    Returns: str, the folder; raises ValueError"""
    from pysyzygos import obsreport
    js = check_push(report_bytes, files)
    d = obsreport.inbox_dir(folder or obsreport.DIR)
    os.makedirs(d, exist_ok=True)
    rd = js["reportData"]
    name = " ".join(str(x) for x in (get(rd, "asteroid.number"), get(rd, "asteroid.name")) if x not in (None, ""))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    out = os.path.join(d, f"{stamp}_{obsreport._slug(name or 'report')}{REPORT_SUFFIX}")
    n = 1
    while os.path.exists(out):
        n += 1
        out = os.path.join(d, f"{stamp}_{obsreport._slug(name or 'report')}_{n}{REPORT_SUFFIX}")
    tmp = tempfile.mkdtemp(prefix=".pysyzygos-", dir=d)
    with open(os.path.join(tmp, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(js, fh, indent=1, ensure_ascii=False)
    used = {"report.json"}
    meta = dict(received=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), files=[])
    for part, fname, data in files:
        nm = _safe_name(fname, part)
        while nm in used:
            nm = "_" + nm
        used.add(nm)
        with open(os.path.join(tmp, nm), "wb") as fh:
            fh.write(data)
        meta["files"].append(dict(part=part, name=nm, bytes=len(data)))
    with open(os.path.join(tmp, "received.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(tmp, out)
    return out


def reports(folder=None):
    """The pushed reports in the inbox, newest first: [dict(path, asteroid, date, generator, received, files)]."""
    from pysyzygos import obsreport
    import glob
    out = []
    for p in glob.glob(os.path.join(glob.escape(obsreport.inbox_dir(folder or obsreport.DIR)), "*" + REPORT_SUFFIX)):
        try:
            with open(os.path.join(p, "report.json"), encoding="utf-8") as fh:
                js = json.load(fh)
            with open(os.path.join(p, "received.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            continue
        f = match_fields(js)
        g = get(js.get("optionalData") or {}, "generator") or {}
        out.append(dict(path=p, asteroid=" ".join(x for x in (f["asteroid_number"], f["asteroid_name"]) if x),
                        date=f["date"], generator=" ".join(str(g.get(k) or "") for k in ("application", "version")).strip(),
                        received=meta.get("received", ""), files=meta.get("files", [])))
    return sorted(out, key=lambda x: x["received"], reverse=True)


# ------------------------------------------------------------------------- from the report form (Observation Manager)
TRANSPARENCY_WORDS = {"1": "Clear", "2": "Fog", "3": "ThinCloud", "4": "ThickCloud", "5": "BrokenCloud",
                      "6": "StarFaint", "7": "AvertedVision"}
STABILITY_WORDS = {"1": "Steady", "2": "SlightFlickering", "3": "StrongFlickering"}
VIDEO_METHODS = ("a", "b", "d")          # IOTA-ES methods that are frame-by-frame analysis (video, sequential images)


def _num_or_none(v):
    try:
        x = float(str(v).strip())
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def _star_parts(star, gaia_id):
    """('UCAC4', '339-098595') from 'UCAC4 339-098595' or '339-098595'; ('Gaia DR3', id) when only the Gaia id."""
    s = str(star or "").strip()
    m = re.fullmatch(r"(\d{3}-\d{6})", s)
    if m:
        return "UCAC4", m.group(1)
    m = re.fullmatch(r"(UCAC4|4UC|TYC|HIP|Gaia DR3|Gaia DR2|UCAC2|UCAC3|URAT1|NOMAD|J-coords)\s*(.+)", s, re.I)
    if m:
        cat = {"4uc": "UCAC4"}.get(m.group(1).lower(), m.group(1))
        return cat, m.group(2).strip()
    g = str(gaia_id or "").strip()
    return ("Gaia DR3", g) if g else ("", s)


def from_fields(f, received=None, generator=None, edited=()):
    """A Tangra JSON report from the Observation Manager's report form (obsreport fields). received: a Tangra JSON
    report the measuring program sent (its values win: they come from the recording and the analysis; the form only
    adds what it lacks), except for the fields the observer changed by hand (edited: their keys): the form's value."""
    from pysyzygos import obsreport
    day = str(f.get("date") or "")[:10]

    def at(hms):
        s = obsreport.seconds_of_day(hms)
        if s is None or not day:
            return _utc_z(hms) or None                          # an ISO time as it is
        return f"{day}T{int(s // 3600) % 24:02d}:{int(s % 3600 // 60):02d}:{s % 60:06.3f}Z"
    outcome = str(f.get("outcome") or "").upper()
    cat, num = _star_parts(f.get("star"), f.get("gaia_id"))
    an = str(f.get("asteroid_number") or "").strip()
    loc = ", ".join(x for x in (str(f.get("nearest_city") or "").strip(), str(f.get("country") or "").strip()) if x)
    rd = dict(formatVersion=FORMAT_VERSION,
              result={"POSITIVE": "Positive", "NEGATIVE": "Negative"}.get(outcome),
              event=dict(date=day or None, predictedTimeAtSiteUtc=at(f.get("predict_time")) if f.get("predict_time") else None),
              asteroid=dict(number=int(an) if an.isdigit() else None, name=str(f.get("asteroid_name") or "").strip() or None),
              star=dict(catalogue=cat or None, number=num or None),
              observers=dict(names=[x for x in (str(f.get("observer1") or "").strip(), str(f.get("observer2") or "").strip()) if x],
                             moreThanListed=bool(str(f.get("more_obs") or "").strip())),
              site=dict(location=loc or None, longitude=_num_or_none(f.get("lon")), latitude=_num_or_none(f.get("lat")),
                        altitudeMetres=_num_or_none(f.get("alt_m")),
                        datum=DATUM_WORDS.get(str(f.get("datum") or ""), "Other")),
              telescope=dict(apertureCm=_num_or_none(f.get("aperture_cm")),
                             type=TELESCOPE_WORDS.get(str(f.get("telescope") or ""))),
              timing=dict(method="VideoFrameAnalysis" if str(f.get("method") or "") in VIDEO_METHODS else None,
                          source=f.get("timing_source") or None, device=f.get("timing_device") or None),
              conditions=dict(stability=STABILITY_WORDS.get(str(f.get("stability") or "")),
                              transparency=TRANSPARENCY_WORDS.get(str(f.get("transparency") or ""))),
              comments=str(f.get("comments") or ""), events=[])
    if outcome == "POSITIVE":
        d, r = at(f.get("d_time")) if f.get("d_time") else None, at(f.get("r_time")) if f.get("r_time") else None
        if d and r and r < d:                                    # R after midnight
            r = (datetime.fromisoformat(r[:-1]) + timedelta(days=1)).isoformat(timespec="milliseconds") + "Z"
        ev = dict(secondStar=False, snr=_num_or_none(f.get("snr")))
        for k, t, acc in (("d", d, f.get("d_acc")), ("r", r, f.get("r_acc"))):
            if t:
                e = _num_or_none(acc)
                ev[k] = dict(timeUtc=t, errorSeconds=max(0.001, round(e, 4)) if e is not None else None)
        rd["events"] = [ev]
    od = dict(generator=generator or dict(application="PySyzygos Observation Manager", version=__version__),
              submission=dict(station=str(f.get("station") or "").strip() or None,
                              email=str(f.get("email") or "").strip() or None),
              equipment=dict(camera=str(f.get("camera") or "").strip() or None),
              timing=dict(exposureSeconds=_num_or_none(f.get("exp_time"))),
              recording=dict(startUtc=at(f.get("start_obs")) if f.get("start_obs") else None,
                             endUtc=at(f.get("end_obs")) if f.get("end_obs") else None))
    js = dict(reportData=rd, optionalData=od)
    if received:                                                  # the measuring program's values win
        def merge(dst, src):
            for k, v in src.items():
                if isinstance(v, dict) and isinstance(dst.get(k), dict):
                    merge(dst[k], v)
                elif not _empty(v) or isinstance(v, bool) or v == 0:
                    dst[k] = v
        js = json.loads(json.dumps(js))
        form = json.loads(json.dumps(js))
        merge(js, json.loads(json.dumps(received)))
        for k in edited:
            m = re.match(r"(reportData\.events)\[\]\.(.+)|([\w.]+)", obsreport.TANGRA_PATH.get(k, ""))
            if m and m.group(1):                                   # the main event's D, R or SNR
                a, b = form["reportData"]["events"], js["reportData"]["events"]
                if a and b:
                    put(b[0], m.group(2), get(a[0], m.group(2)))
            elif m:
                put(js, m.group(3), get(form, m.group(3)))
        if "outcome" in edited and outcome != "POSITIVE":
            js["reportData"]["events"] = []
    js = _prune(js)
    js.setdefault("reportData", {}).setdefault("asteroid", {}).setdefault("number", None)   # null = unnumbered
    return js


def _prune(x):
    """Members that are None left out (the spec: unknown = null or left out), empty dicts too; lists kept."""
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            v = _prune(v)
            if v is None or (isinstance(v, dict) and not v):
                continue
            out[k] = v
        return out
    return [_prune(v) for v in x] if isinstance(x, list) else x
