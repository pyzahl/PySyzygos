"""report.py - turn PySyzygos's hits_log.csv into a readable event list (HTML or Markdown).

Columns follow the Occult Watcher (OWC) list - asteroid, event time (UT), star magnitude, magnitude
drop, maximum duration, star altitude with compass direction, Moon distance with phase icon - plus the
observer's shadow distance (from the shadow centre line) and a link to the KML ground-track file.

Standard library only. Usage:

    pysyzygos report hits_log.csv                       # -> hits_report.html next to the CSV
    pysyzygos report hits_log.csv -o events.html --kml-dir maps --max-miss 50 --min-drop 0.5
    pysyzygos report hits_log.csv --format md           # Markdown table instead
    pysyzygos report hits_log.csv --sort date           # by event time (default: by star magnitude)

The observer position (needed only for the compass direction) comes from pysyzygos_config.py (LAT, LON)
if that file is importable, or from --lat / --lon (east-positive degrees).

KML files are looked up as  <kml-dir>/<target_id>_<YYYYMMDD>T<HHMM>*.kml , i.e. the name that
paths.write_shadow_kml() is given in the pipeline hook (best_utc truncated to the minute).

For every event with a KML file the HTML page gets a "Map" button: an interactive map (Leaflet + OpenStreetMap
tiles, loaded from the internet when the button is first used) showing the shadow centre line, the shadow
limits, the 3-sigma limits and the observer. The path data is embedded in the page, so it works when the file
is opened straight from disk. A link opens the closest centre-line point in Google Maps. --no-embed turns it off.
"""
from pysyzygos.version import __version__
from pysyzygos import urls as U
import argparse
import csv
import glob
import html
import json
import math
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
MOON_ICONS = "🌑🌒🌓🌔🌕🌖🌗🌘"          # moon_age_deg: 0 new, 90 first quarter, 180 full, 270 last quarter
from pysyzygos.constants import NEAR_EDGE_KM as NEAR_KM   # (constants.py)


# ---------------------------------------------------------------- reading the log

def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def read_log(path):
    """Rows as dicts. Tolerates repeated header lines (columns get added over time) and short/long rows."""
    rows, header, skipped = [], None, 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        for raw in csv.reader(f):
            if not raw or not any(c.strip() for c in raw):
                continue
            if raw[0].strip() == "target_id":
                header = [c.strip() for c in raw]
                continue
            if header is None or len(raw) != len(header):
                skipped += 1
                continue
            rows.append(dict(zip(header, raw)))
    return rows, skipped


def read_last_run(csv_path):
    """The last run summary search.py appended to <hits log>.runs.jsonl, or None."""
    path = os.path.splitext(csv_path)[0] + ".runs.jsonl"
    try:
        with open(path) as f:
            lines = [ln for ln in f if ln.strip()]
        return json.loads(lines[-1]) if lines else None
    except (OSError, ValueError):
        return None


def run_sites(csv_path):
    """The sites of a list's runs (Automation, searches at several sites), from its <hits log>.runs.jsonl.

    csv_path: str, the hits log
    Returns: dict {site name: site dict of its last run (name, lat, lon, ele, body, aperture_cm, ...)}"""
    out = {}
    try:
        with open(os.path.splitext(csv_path)[0] + ".runs.jsonl", encoding="utf-8") as f:
            for ln in f:
                s = (json.loads(ln).get("site") or {}) if ln.strip() else {}
                if s.get("name"):
                    out[s["name"]] = s
    except (OSError, ValueError, AttributeError):
        pass
    return out


def header_info(run, lat, lon):
    """(label, text) lines for the page header: site, equipment, limits, run statistics."""
    if not run:
        if lat is None or lon is None:
            return []
        return [("Site", f"{abs(lat):.4f}°{'N' if lat >= 0 else 'S'} {abs(lon):.4f}°{'E' if lon >= 0 else 'W'}"
                         " (no run summary found)")]
    if run.get("kind") == "observed":                           # the Occult archive (observed.py)
        return [("Source", f"{run.get('source', '')}: {run.get('events', '?')} observed events until "
                           f"{run.get('events_until', '?')} (archive file of {run.get('file_date', '?')})"),
                ("Built", f"PySyzygos {run.get('version', '?')}, {run.get('run_utc', '?')} UTC"
                          + (f"; predictions checked {run['checked']} ({run.get('checked_n', '?')} events, "
                             f"obs-check)" if run.get("checked") else "; predictions not checked yet (obs-check)"))]
    s, L = run["site"], run["limits"]
    if run.get("kind") == "transit":                            # transits of Mercury and Venus (transit.py)
        ns, ew = ("N" if s["lat"] >= 0 else "S"), ("E" if s["lon"] >= 0 else "W")
        if s.get("body") == "mars":                             # a site on Mars (mars.py): Phobos and Deimos
            return [("Site", f"{s['name']}" + (f" ({s['desc']})" if (s.get("desc") or s['name']) != s['name'] else "")
                     + f", on Mars: {abs(s['lat']):.4f}°{ns} {abs(s['lon']):.4f}°{ew} planetocentric, {s['ele']:g} m "
                       f"above the IAU ellipsoid"),
                    ("Transits", "Phobos and Deimos across the Sun with the Sun above the site's horizon; C1-C4 at the "
                                 "site (light times from there), each moon as the circle of equal area to its outline "
                                 "seen from the site"),
                    ("Times", "Mars time (NASA's Mars24 definitions): the site's Mars Sol Date (MSD, a running count "
                              "of sols, changing at local mean midnight) and, for landers, the mission's sol; the "
                              "contacts in local mean solar time (LMST); at greatest transit also local true solar "
                              "time (LTST) and Coordinated Mars Time (MTC, the prime meridian's mean solar time). "
                              "Only the search window's start is an Earth date (UTC). Durations in SI seconds (a Mars "
                              "second, 1/88,775 of a sol, is 1.0275 s)"),
                    ("Run", f"PySyzygos {run.get('version', '?')}, {run['run_utc']} UT, {run['window_start'][:10]} + "
                            f"{run.get('window_years', round(run['window_days'] / 365.25, 1)):g} years, "
                            f"{run['events']} transits, {run.get('total_s', 0):.0f} s")] + warnings_info(run)
        return [("Site", "anywhere on Earth: every transit, each at the point with the Sun overhead at greatest transit; "
                         "Map: where it is seen" if run.get("scope") == "earth" else
                 f"{s['name']}" + (f" ({s['desc']})" if (s.get("desc") or s['name']) != s['name'] else "")
                 + f": {abs(s['lat']):.4f}°{ns} {abs(s['lon']):.4f}°{ew}, {s['ele']:g} m"),
                ("Transits", f"Mercury and Venus across the Sun with any part above the site's horizon; C1-C4 at the "
                             f"site (light times from there), the geocentric ones of published tables on hover and in "
                             f"Track; the Sun's radius {L.get('sun_radius_arcsec', 959.63):g}″ at 1 AU. Altitude and Sun "
                             f"columns: the Sun's altitude. Never look at the Sun without a certified solar filter"),
                ("Run", f"PySyzygos {run.get('version', '?')}, {run['run_utc']} UT, {run['window_start'][:10]} + "
                        f"{run.get('window_years', round(run['window_days'] / 365.25, 1)):g} years, {run['events']} transits, "
                        f"{run.get('total_s', 0):.0f} s")] + warnings_info(run)
    if run.get("kind") == "moon":                               # lunar occultations (lunar.py)
        ns, ew = ("N" if s["lat"] >= 0 else "S"), ("E" if s["lon"] >= 0 else "W")
        return [("Site", "anywhere on Earth: every event seen somewhere, each described at its own point (stars, planets "
                         "and solar eclipses: where the occultation is central at the geocentric closest approach; lunar "
                         "eclipses: the Moon overhead at greatest eclipse); no altitude or Sun limits there; Map: where "
                         "else" if run.get("scope") == "earth" else
                 f"{s['name']}" + (f" ({s['desc']})" if (s.get("desc") or s['name']) != s['name'] else "")
                 + f": {abs(s['lat']):.4f}°{ns} {abs(s['lon']):.4f}°{ew}, {s['ele']:g} m"
                 + (f", MPC code {s['mpc_code']}" if s.get("mpc_code") else "")),
                ("Limits", f"stars G ≤ {L['moon_gmax']:g} at the dark limb, G ≤ {L['moon_bright_gmax']:g} at "
                           f"the bright limb, Moon altitude ≥ {L['moon_min_alt']:g}°, Sun ≤ "
                           f"{L['moon_max_sun_alt']:g}°"
                           + (f"; planets of magnitude {L['moon_daylight_mag']:g} or brighter also by day"
                              if run.get("planets") and L.get("moon_daylight_mag") is not None else "")),
                ("Limb", f"the {L['limb_profile']} limb profile (LRO LOLA heights at each event's libration)"
                 if L.get("limb_profile") else
                 f"a sphere of {L.get('limb_radius_km', 1738.82):.2f} km (mean radius + the mean height of the observed "
                 f"limb); no limb profile: times uncertain by ~2 s (1 sigma)")] + (
                [("Planets", f"four contacts of the disk: C1 first touch, C2 hidden, C3 first light, C4 last touch; "
                                + (f"on the {L['limb_profile']} limb profile (the disk's edges against the mountains and "
                                   f"valleys)" if L.get("limb_profile") else
                                   f"on the smooth limb ({L.get('limb_radius_km', 1738.82):.2f} km), a few seconds "
                                   f"uncertain"))] if run.get("planets") else []) + [
                *([("Lunar eclipses", "the Moon in the Earth's shadow, with any part of it above the site's horizon: "
                                      "P1/P4 penumbra, U1/U4 umbra, U2/U3 totality, the same moments everywhere; shadow "
                                      "after Danjon (as NASA's canon)")] if run.get("lunar_eclipses") else []),
                *([("Eclipses", f"solar eclipses with any part above the horizon; C1-C4 with the Sun's radius "
                                f"{L.get('sun_radius_arcsec', 959.63):g}″ at 1 AU and NASA's two lunar radii (k 0.272508, "
                                f"C2/C3 0.272281); the real limb can move C2 and C3 by a few seconds. Never look at the Sun "
                                f"without a certified solar filter")] if run.get("eclipses") else []),
                ("Run", f"PySyzygos {run.get('version', '?')}, {run['run_utc']} UT, {run['window_start'][:16]} + "
                        f"{run['window_days']:g} d, "
                        + (f"{run.get('stars', '?')} stars near the Moon's path, " if run.get("star_search", True)
                           else "no stars, ")
                        + f"{run['events']} occultations, {run.get('total_s', 0):.0f} s"
                        + (f", catalog {run.get('catalog', '?')} + Hipparcos" if run.get("star_search", True) else ""))] + warnings_info(run)
    if run.get("scope") == "earth":                             # a search without a site (search_scope 'earth')
        return [("Site", "anywhere on Earth: every event whose shadow touches the Earth; each is described at the "
                         "center line's point at the closest approach to the Earth's center (altitudes, Sun, Moon "
                         "there)"),
                ("Limits", f"stars G \u2264 {L['mag_limit']:g}, drop \u2265 {L['min_mag_drop']:g} mag; no Sun, "
                           f"altitude or reach limits"),
                ("Run", (f"PySyzygos {run['version']}, " if run.get("version") else "") + f"{run['run_utc']} UT, "
                        f"{run['window_start'][:10]} + {run['window_days']:g} d, {run['targets']} asteroids, "
                        f"{run['candidates']} candidates, {run['solves']} exact solves, {run['hits']} hits")
                ] + warnings_info(run)
    ns, ew = ("N" if s["lat"] >= 0 else "S"), ("E" if s["lon"] >= 0 else "W")
    body = s.get("body") or "earth"                             # off the Earth (observer.py): Mars, space
    out = [("Site", f"{s['name']}" + (f" ({s['desc']})" if (s.get("desc") or s['name']) != s['name'] else "") +
            (f": in space, {s.get('observer', '')} (positions from its ephemeris; no horizon: the Sun's elongation "
             f"and the Earth, the Moon and the body it orbits decide what it sees; no ground track)"
             if body == "space" else
             f", on {body.capitalize()}: {abs(s['lat']):.4f}°{ns} {abs(s['lon']):.4f}°{ew} planetocentric, "
             f"{s['ele']:g} m above the IAU ellipsoid (paths on {body.capitalize()}'s surface)"
             if body != "earth" else
             f": {abs(s['lat']):.4f}°{ns} {abs(s['lon']):.4f}°{ew}, {s['ele']:g} m")
            + ("" if body != "earth" else " (WGS84)" if s.get("ele_ref") == "ellipsoid" else
               f" above sea level, {s['ele_wgs84']:.0f} m above WGS84 (geoid {s['geoid_m']:+.1f} m)" if s.get("geoid_m")
               else "")
            + (f", MPC code {s['mpc_code']}" if s.get("mpc_code") else "")),
           ("Equipment", f"{s['aperture_cm']:g} cm aperture, {s['frames']} detection frames, MagAdjust "
                         f"{s['mag_adjust']:+g}, extinction " +
                         (f"{s['extinction']:g} mag/airmass" if s["extinction"] else "off")),
           ("Limits", f"stars G ≤ {L['mag_limit']:g}, " + ("star above the site's horizon" if L.get("horizon_limit")
                                    else f"star altitude ≥ {L['min_star_alt']:g}°") + f", Sun ≤ "
                      f"{L['max_sun_alt']:g}°, reach {L['reach_km']:g} km, drop ≥ {L['min_mag_drop']:g} mag, "
                      f"duration ≥ {L['min_dur_s']:g} s"),
           ("Run", (f"PySyzygos {run['version']}, " if run.get("version") else "") + f"{run['run_utc']} UT, {run['window_start'][:10]} + {run['window_days']:g} d, {run['targets']} asteroids, "
                   f"{run['candidates']} candidates, {run['solves']} exact solves, {run['hits']} hits"
                   + (f"; targets: {run['targets_from']}" if run.get("targets_from") else "")),
           *warnings_info(run),
           ("Timing", f"total {run['total_s']:.1f} s: start-up {run['startup_s']:.1f} s, asteroid data "
                      f"{run['init_s']:.1f} s, search {run['search_s']:.1f} s (maps {run['maps_s']:.1f} s); "
                      f"{run['per_asteroid_s']:.2f} s per asteroid, {run['per_solve_s'] * 1000:.0f} ms search time per "
                      f"exact solve" + (f", {run['calc_per_hit_s'] * 1000:.0f} ms calculation per hit"
                                        if "calc_per_hit_s" in run else ""))]
    if run.get("corrections"):
        c = run["corrections"]
        out.append(("Astrometry", f"stellar parallax {'on' if c.get('star_parallax') else 'off'}, light deflection by "
                                  f"Sun, Jupiter, Saturn {'on' if c.get('light_deflection') else 'off'}"
                                  + (f", Gaia bright-star proper-motion bias {'on' if c['gaia_pm_bias'] else 'off'}"
                                     if "gaia_pm_bias" in c else "")
                                  + (f", radial velocity of fast stars {'on' if c['star_rv'] else 'off'}"
                                     if "star_rv" in c else "")))
    if run.get("earth_pck"):
        out.append(("Earth orientation", earth_pck_text(run["earth_pck"], run)))
    return out


def earth_pck_text(e, run):
    """Coverage of the Earth orientation file the run used, and which part of it the search window falls in."""
    from datetime import date, timedelta
    last, stop = e.get("last_datum"), (e.get("stop") or "")[:10]
    txt = (f"earth_latest_high_prec.bpc of {(e.get('created') or '?')[:10]}: measured to {last or '?'}, "
           f"predicted to {stop or '?'}")
    try:
        w0 = date.fromisoformat(run["window_start"][:10])
        w1 = (w0 + timedelta(days=float(run["window_days"]))).isoformat()
    except (KeyError, ValueError):
        return txt
    if last and w1 <= last:
        part = "measured values"
    elif last and w0.isoformat() >= last:
        part = "predicted values"
    else:
        part = f"measured values up to {last}, predicted after" if last else "?"
    return txt + f"; this window ({w0.isoformat()} to {w1}) uses {part}"


def parse_utc(text):
    """'2026-10-08T22:10:05.939' (any number of decimals, optional Z) -> aware UTC datetime. Python before 3.11
    only reads 3 or 6 decimals with datetime.fromisoformat."""
    base, _, frac = str(text).strip().rstrip("Z").partition(".")
    t = datetime.fromisoformat(base).replace(tzinfo=timezone.utc)
    return t + timedelta(seconds=float("0." + frac)) if frac else t


def class_code(r):
    """The record's JPL orbit class code ('APO', 'MBA', ...), '' if not known (older records, planets and moons)."""
    code = str(r.get("ast_class") or "").strip().upper()
    return "" if code in ("", "NAN") else code


def class_text(r):
    """'Jupiter Trojan (TJN)' from the record's JPL orbit class (ast_class / ast_class_name); '' if not known."""
    code = str(r.get("ast_class") or "").strip()
    if not code or code.lower() == "nan":
        return ""
    name = str(r.get("ast_class_name") or "").strip()
    if not name or name.lower() == "nan":
        from pysyzygos.picks import CLASS_NAMES
        name = CLASS_NAMES.get(code, "")
    return f"{name} ({code})" if name else code


def size_estimated(e):
    """True if the event's asteroid size comes from H with an assumed albedo (no measured diameter)."""
    return str(e.get("size_src") or "").lower().startswith("h only")


def target_label(target_id, name):
    """asteroid_label, also for a binary's body searched on its own ('617+S1', '(617) Patroclus I Menoetius' ->
    '(617) Patroclus I Menoetius'; components.py)."""
    from pysyzygos import components
    return asteroid_label(components.system(target_id), name)


def part_badge(tid):
    """' <span class="badge kind">satellite I</span>' for a binary's body searched on its own, else ''."""
    from pysyzygos import components
    k = components.kind_of(tid)
    return (f' <span class="badge kind" title="searched with its own JPL ephemeris: this body\'s shadow (the map shows '
            f'the other bodies too)">{esc(k)}</span>') if k else ""


def asteroid_label(target_id, name):
    """'218001 (2001 XQ72)' -> '(218001) 2001 XQ72';  '4272 Entsuji (1977 EG5)' -> '(4272) Entsuji'."""
    name = (name or "").strip()
    if name.startswith(("Numbered Asteroid", "Unnumbered")):
        name = ""
    m = re.match(r"^\(?\d+\)?\s*(.*)$", name)
    rest = m.group(1).strip() if m else name
    if rest.startswith("(") and rest.endswith(")") and rest.count("(") == 1:
        rest = rest[1:-1]                                        # only a provisional designation
    else:
        rest = re.sub(r"\s*\([^()]*\)\s*$", "", rest)            # a name is known: drop the designation
    return f"({target_id}) {rest}".strip()


# ---------------------------------------------------------------- azimuth (stdlib spherical astronomy)

def julian_date(dt):
    return 2440587.5 + (dt - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds() / 86400.0


def precess_j2000(ra, dec, jd):
    """J2000 -> mean equator/equinox of date (IAU 1976, Meeus ch. 21); radians."""
    T = (jd - 2451545.0) / 36525.0
    s = lambda arcsec: math.radians(arcsec / 3600.0)
    zeta = s(2306.2181 * T + 0.30188 * T**2 + 0.017998 * T**3)
    z = s(2306.2181 * T + 1.09468 * T**2 + 0.018203 * T**3)
    theta = s(2004.3109 * T - 0.42665 * T**2 - 0.041833 * T**3)
    A = math.cos(dec) * math.sin(ra + zeta)
    B = math.cos(theta) * math.cos(dec) * math.cos(ra + zeta) - math.sin(theta) * math.sin(dec)
    C = math.sin(theta) * math.cos(dec) * math.cos(ra + zeta) + math.cos(theta) * math.sin(dec)
    return math.atan2(A, B) + z, math.asin(max(-1.0, min(1.0, C)))


def alt_az(ra_deg, dec_deg, when, lat_deg, lon_deg):
    """Altitude and azimuth (deg, from north through east) of a J2000 position. Only for records without the search's
    star_az (before 2026-10-16; the search computes it with SPICE and the measured UT1). Here UT1 is taken as UTC (under
    0.01 deg today; with leap seconds ending in 2027 UT1 - UTC grows, ~0.25 deg after a century) and nutation and
    aberration are left out (well under 0.1 deg): fine for a compass direction."""
    jd = julian_date(when)
    ra, dec = precess_j2000(math.radians(ra_deg), math.radians(dec_deg), jd)
    T = (jd - 2451545.0) / 36525.0
    gmst = (280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * T * T - T**3 / 38710000.0) % 360.0
    H = math.radians(gmst + lon_deg) - ra
    phi = math.radians(lat_deg)
    sin_alt = math.sin(dec) * math.sin(phi) + math.cos(dec) * math.cos(phi) * math.cos(H)
    alt = math.degrees(math.asin(max(-1.0, min(1.0, sin_alt))))
    az = math.degrees(math.atan2(-math.cos(dec) * math.sin(H),
                                 math.sin(dec) * math.cos(phi) - math.cos(dec) * math.sin(phi) * math.cos(H))) % 360.0
    return alt, az


def compass(az):
    return COMPASS[int((az + 22.5) // 45) % 8]


# ---------------------------------------------------------------- building events

def file_id(target_id):
    """The target as part of a file or folder name: 'P:Jupiter' -> 'P-Jupiter' (':' is not allowed on Windows);
    asteroid numbers unchanged."""
    return str(target_id).strip().replace(":", "-")


SITE_TAG = "_at-"                                             # map files: <target>_<YYYYMMDDTHHMM>_at-<site slug>.*


def site_slug(name):
    """A site name as part of a file name: letters and digits, the rest '-' (never '_': '_globe.svg' must stay the
    globe plot's ending); '' for no name."""
    return re.sub(r"[^A-Za-z0-9]+", "-", str(name or "")).strip("-")


def map_stem(target_id, best_utc, site_name=""):
    """The stem of an event's map files (KML, preview, globe): <target>_<YYYYMMDDTHHMM>, + _at-<site> when the site is
    known (since 1.8.5: the same event at several sites of one list, e.g. Automation, each keeps its own files)."""
    base = f"{file_id(target_id)}_{str(best_utc).strip()[:16].replace(':', '').replace('-', '').replace(' ', 'T')}"
    slug = site_slug(site_name)
    return base + (SITE_TAG + slug if slug else "")


def find_kml(kml_dir, target_id, when, ext="kml", site=None):
    """<kml_dir>/<target>_<YYYYMMDDTHHMM>*.<ext>: the KML ground track, or with ext="svg" the event preview.
    site: the row's site name: its own files (_at-<site>) first, else files without a site (before 1.8.5), never
    another site's. None: the first file found (any site)."""
    if not kml_dir or not os.path.isdir(kml_dir):
        return None
    stamp, target_id = when.strftime("%Y%m%dT%H%M"), file_id(target_id)
    found = sorted(glob.glob(os.path.join(glob.escape(kml_dir), f"{glob.escape(str(target_id))}_{stamp}*.{ext}")))
    if ext == "globe":                                           # the whole-Earth view <stem>_globe.svg
        found = sorted(glob.glob(os.path.join(glob.escape(kml_dir), f"{glob.escape(str(target_id))}_{stamp}*_globe.svg")))
    elif ext == "svg":                                           # the preview, not the globe plot
        found = [f for f in found if not f.endswith("_globe.svg")]
    if site is not None and found:
        tag = SITE_TAG + site_slug(site) if site_slug(site) else None
        own = [f for f in found if tag and os.path.basename(f).split(".")[0].removesuffix("_globe").endswith(tag)]
        plain = [f for f in found if SITE_TAG not in os.path.basename(f)]
        found = own or plain
    return found[0] if found else None


JPL_SBDB = U.URL_JPL_SBDB_PAGE                                       # asteroid page, + number
VIZIER_GAIA = U.URL_VIZIER_GAIA_DR3                                   # star, + Gaia DR3 id
KML_NS = "{http://www.opengis.net/kml/2.2}"
# first match wins; 'Body n ...': a binary's bodies, each from JPL's own ephemeris (components.py, on request)
LINE_STYLES = (("Body 1 center", "#2563eb", 3, None), ("Body 1 limit", "#2563eb", 1.2, None),   # colors no other
               ("Body 2 center", "#111827", 3, None), ("Body 2 limit", "#111827", 1.2, None),   # line uses; limits solid
               ("Body 3 center", "#0d9488", 3, None), ("Body 3 limit", "#0d9488", 1.2, None),   # (sigma lines: dashed)
               ("Center line at site height", "#65a30d", 2, "10 4"), ("Centre", "#15803d", 3, None), ("Shadow limit", "#dc2626", 2, None), ("1-sigma", "#7c3aed", 1.5, "2 4"),
               ("3-sigma", "#d97706", 2, "6 6"), ("Satellite zone", "#0891b2", 1.5, "1 5"),
               ("Proper motion", "#db2777", 1.5, "8 3 2 3"),       # the centre with another proper motion (pmcheck)
               ("Other orbit", "#475569", 2.5, "10 5"),           # the other orbit's center line (JPL / NIMA)
               # lunar occultation maps (moonmap.py)
               ("Occultation limit, Moon below the horizon", "#15803d", 1.5, "2 5"), ("Occultation limit", "#15803d", 3, None),
               ("Path limit", "#dc2626", 2, None), ("Maximum at", "#6b7280", 1, "1 3"),        # solar eclipses
               ("Covered ", "#ea580c", 2, None),
               ("Fully hidden limit", "#d92f9d", 2, "6 3"),
               ("Disappearance with the Moon on the horizon", "#dc2626", 2.5, None),
               ("Reappearance with the Moon on the horizon", "#2563eb", 2.5, None),
               ("Sun on the horizon at disappearance", "#f59e0b", 2, "8 4"),
               ("Dark/bright limb boundary at disappearance", "#7c3aed", 2, "3 4"),
               ("Disappearance at", "#6b7280", 1, "1 3"),
               ("Graze limit (smooth limb", "#15803d", 2.5, None), ("Graze limit at", "#16a34a", 2, "8 4"),
               ("Graze: outermost event", "#7c3aed", 2, "3 4"))
AREA_STYLES = (("Shadow path, orbit", "#475569", 0.14),   # both orbits' paths: darker where they overlap
               ("Eclipse visible", "#f59e0b", 0.15), ("Path of ", "#1e293b", 0.5),
               ("Visible: disappearance and reappearance", "#6366f1", 0.35),   # filled areas (KML polygons)
               ("Visible: disappearance only", "#f472b6", 0.30), ("Visible: reappearance only", "#38bdf8", 0.30),
               ("Transit seen in full", "#f59e0b", 0.45), ("Transit seen in part", "#38bdf8", 0.25),
               ("Lunar eclipse seen in full", "#b91c1c", 0.40), ("Lunar eclipse seen in part", "#38bdf8", 0.25))


def kml_to_data(path):
    """Lines and pins of a paths KML as a compact dict ([lat, lon] order, ~1 m precision).
    Line colours are re-mapped to map-friendly ones (the KML uses neon colours meant for Google Earth).
    Longitudes along a line are made continuous across the date line (178.8 after -179.8 becomes -181.2), else a
    web map draws that step the long way round, as a straight line across the whole map; each line is then
    shifted by 360 deg so that its part nearest the observer pin lies next to it."""
    root = ET.parse(path).getroot()
    lines, pins, polys = [], [], []
    for pm in root.iter(KML_NS + "Placemark"):
        name = (pm.findtext(KML_NS + "name") or "").strip()
        ls = pm.find(f".//{KML_NS}LineString/{KML_NS}coordinates")
        pt = pm.find(f".//{KML_NS}Point/{KML_NS}coordinates")
        pg = pm.find(f".//{KML_NS}Polygon/{KML_NS}outerBoundaryIs/{KML_NS}LinearRing/{KML_NS}coordinates")
        if pg is not None and pg.text:                            # filled areas (the Moon's visibility map)
            pts = [[round(float(c.split(",")[1]), 4), round(float(c.split(",")[0]), 4)] for c in pg.text.split()]
            color, op = "#6366f1", 0.3
            for prefix, col, o_ in AREA_STYLES:
                if name.startswith(prefix):
                    color, op = col, o_
                    break
            polys.append(dict(name=name, color=color, op=op, pts=pts))
        elif ls is not None and ls.text:
            pts = []
            for tok in ls.text.split():
                c = tok.split(",")
                if len(c) >= 2:
                    pts.append([round(float(c[1]), 5), round(float(c[0]), 5)])
            color, width, dash = "#2563eb", 2, None
            for prefix, col, w, d in LINE_STYLES:
                if name.startswith(prefix):
                    color, width, dash = col, w, d
                    break
            lines.append(dict(name=name, color=color, width=width, dash=dash, pts=pts))
        elif pt is not None and pt.text:
            c = pt.text.strip().split(",")
            pins.append(dict(name=name, desc=(pm.findtext(KML_NS + "description") or "").strip(),
                             lat=round(float(c[1]), 5), lon=round(float(c[0]), 5)))
    ref = next((p["lon"] for p in pins if p["name"] == "Observer"), 0.0)
    for ln in lines + polys:
        pts = ln["pts"]
        for i in range(1, len(pts)):                              # continuous across the date line
            while pts[i][1] - pts[i - 1][1] > 180:
                pts[i][1] -= 360
            while pts[i][1] - pts[i - 1][1] < -180:
                pts[i][1] += 360
        if pts:
            k = min((-2, -1, 0, 1, 2), key=lambda k: min(abs(p[1] + 360 * k - ref) for p in pts))
            for p in pts:
                p[1] = round(p[1] + 360 * k, 5)
    centre = next((ln["pts"] for ln in lines if ln["name"].startswith("Centre")), [])
    for p in pins:                                                # minute marks: on their (shifted) line
        if p["name"] != "Observer" and centre:
            k = min((-2, -1, 0, 1, 2), key=lambda k: min(abs(q[1] - p["lon"] - 360 * k) + abs(q[0] - p["lat"])
                                                         for q in centre))
            p["lon"] = round(p["lon"] + 360 * k, 5)
    out = dict(lines=lines, pins=pins)
    if polys:                                                     # a visibility map: opens zoomed to its areas
        out.update(polys=polys)
        if not centre:                                            # (an asteroid's path: at the observer as before)
            out.update(fit="areas")
    return out


def size_source_text(src):
    """A size source for a hover text: 'SBDB diameter (NEOWISE)' instead of SBDB's reference with its URN and web
    address; other texts unchanged."""
    src = (src or "").strip()
    if "(ref" not in src:
        return src
    base, ref = src.split("(ref", 1)
    low = ref.lower()
    name = next((n for k, n in (("neowise", "NEOWISE"), ("akari", "AKARI"), ("iras", "IRAS"), ("msx", "MSX"),
                                ("occult", "occultations"), ("radar", "radar")) if k in low), None)
    if not name:
        m = re.search(r"abs/(\d{4}[A-Za-z&.]+[\d.]+[A-Z])", ref)          # an ADS bibcode
        name = m[1] if m else ref.strip(" ()")[:40]
    return f"{base.strip()} ({name})"


def star_release(r):
    """The Gaia release of the record's star id: 'Gaia DR3' (records before 2026-12-02 and DR3 catalogs) or 'Gaia DR4'
    (an experimental DR4 catalog: its source ids are not DR3's)."""
    return str(r.get("star_release") or "").strip() or "Gaia DR3"


def star_label(r):
    """(name, other names) of an event's star: 'UCAC4 573-029535' when the record has a UCAC4 number (catalog part
    xref), else 'Gaia DR3 <id>' (or 'Gaia DR4 <id>', star_release); the other names (Gaia, TYC, HIP) for a hover
    text."""
    gaia = f"{star_release(r)} {str(r.get('star') or '').strip()}" if str(r.get("star") or "").strip() else ""
    u, t, h = (str(r.get(k) or "").strip() for k in ("star_ucac4", "star_tyc", "star_hip"))
    if h.endswith(".0"):
        h = h[:-2]
    others = [x for x in (gaia if u else "", f"TYC {t}" if t else "", f"HIP {h}" if h else "") if x]
    if not u and not gaia and h:                             # bright-star add-on (brightstars.py): not from Gaia
        from pysyzygos import brightstars
        return brightstars.star_name(h), "position from Hipparcos/USNO, not Gaia"
    return (f"UCAC4 {u}" if u else gaia), " · ".join(others)


def sky_names(r):
    """The star's names a planetarium may know, best first, joined by '|' for the KStars/Stellarium buttons: 'HIP n'
    (catalog part xref), then 'Gaia DR3 <id>' (Stellarium finds both when its star catalogs reach the star; it does
    not know TYC names). '' without any."""
    if str(r.get("body") or "").strip():                     # a planet or moon behind the Moon: its name
        return str(r.get("star_name") or "").strip()
    h = str(r.get("star_hip") or "").strip()
    h = h[:-2] if h.endswith(".0") else h
    g = str(r.get("star") or "").strip().split(".")[0]
    dr3 = star_release(r) == "Gaia DR3"                      # planetariums know DR3 ids (not DR4 ones, so far)
    return "|".join(x for x in (f"HIP {h}" if h else "", f"Gaia DR3 {g}" if g.isdigit() and dr3 else "") if x)


def build_event(r, lat, lon, kml_dir, out_dir):
    when = parse_utc(r["best_utc"])
    tid = r["target_id"].strip()
    mag, drop = num(r.get("mag")), num(r.get("mag_drop"))
    speed, rad = num(r.get("speed_kms")), num(r.get("r_km"))
    dur = num(r.get("max_duration_s"))
    if dur is None and speed and rad is not None:
        dur = 2 * rad / speed
    alt, az = num(r.get("star_alt")), num(r.get("star_az"))
    ra, dec = num(r.get("star_ra")), num(r.get("star_dec"))
    archive = (r.get("source") or "") == "Occult archive"       # observed events: no site, no maps of ours
    if az is None and None not in (ra, dec, lat, lon) and not archive:
        calc_alt, az = alt_az(ra, dec, when, lat, lon)
        alt = calc_alt if alt is None else alt
    moon = None
    if (num(r.get("moon_alt_deg")) or -1) > 0 and num(r.get("moon_sep_deg")) is not None:
        age = num(r.get("moon_age_deg"))
        icon = MOON_ICONS[int(round(age / 45.0)) % 8] if age is not None else "🌙"
        illum = num(r.get("moon_illum_pct"))
        moon = dict(icon=icon, sep=num(r["moon_sep_deg"]), alt=num(r["moon_alt_deg"]), illum=illum)
    row_site = str(r.get("site_name") or "").strip() or None     # its own site's map files (several sites in a list)
    kml_abs = None if archive else find_kml(kml_dir, tid, when, site=row_site)
    if str(r.get("map_kml") or "").strip():                       # a lunar occultation's visibility map (moonmap.py)
        mk = str(r["map_kml"]).strip()
        kml_abs = mk if os.path.isabs(mk) else os.path.join(out_dir, mk)
        kml_abs = kml_abs if os.path.isfile(kml_abs) else None
    prev_abs = None if archive else find_kml(kml_dir, tid, when, "svg", site=row_site)
    fov = 2.0                                                    # deg; the preview's field when there is one
    if prev_abs:
        try:
            with open(prev_abs, encoding="utf-8") as f:
                m = re.search(r"field (\d+(?:\.\d+)?)\u2032", f.read())
            fov = float(m[1]) / 60.0 if m else fov
        except OSError:
            pass
    preview = urllib.parse.quote(os.path.relpath(prev_abs, out_dir).replace(os.sep, "/")) if prev_abs else None
    globe_abs = None if archive else find_kml(kml_dir, tid, when, "globe", site=row_site)
    globe = urllib.parse.quote(os.path.relpath(globe_abs, out_dir).replace(os.sep, "/")) if globe_abs else None
    kml = urllib.parse.quote(os.path.relpath(kml_abs, out_dir).replace(os.sep, "/")) if kml_abs else None
    miss, margin = num(r.get("min_distance")), num(r.get("margin_km"))
    if margin is None and miss is not None and rad is not None:
        margin = miss - rad
    miss_p, margin_p = miss, margin                              # in the observer's fundamental plane (chance, chord)
    g_miss, g_margin = num(r.get("ground_dist_km")), num(r.get("ground_margin_km"))
    dist_kind = "plane"
    if DISTANCE == "ground" and g_miss is not None:              # on the ground (default; FP.3), when recorded
        miss, margin, dist_kind = g_miss, g_margin, "ground"
    body = ":" in tid                                            # a planet or moon (bodies.py: P:Jupiter, M:Io)
    label = (r.get("target_name") or tid.split(":", 1)[1]).strip() if body else target_label(tid, r.get("target_name"))
    return dict(when=when, label=label, full=(r.get("target_name") or "").strip(), tid=tid, body=body,
                cls=class_text(r), ccode=class_code(r), site_name=str(r.get("site_name") or "").strip(), orbit=str(r.get("orbit_source") or "").replace("nan", "").strip(), solution=str(r.get("orbit_solution") or "").replace("nan", "").strip(), kind=(r.get("kind") or ("asteroid" if not body else "")).strip(),
                d_utc=(r.get("d_utc") or "").strip(), r_utc=(r.get("r_utc") or "").strip(),
                contact_dur=num(r.get("duration_s")) if (r.get("d_utc") or "").strip() else None,
                star=r.get("star", "").strip(), star_release=star_release(r), star_name=star_label(r)[0], star_tip=star_label(r)[1], sky_names=sky_names(r),
                hz=(str(r.get("horizon_flag") or "").strip(), num(r.get("horizon_alt")), num(r.get("horizon_sep_deg"))),
                mag=mag, drop=drop, dur=dur, alt=alt,
                compass=compass(az) if az is not None else "", az=az, moon=moon,
                miss=miss, margin=margin, miss_p=miss_p, margin_p=margin_p, dist_kind=dist_kind,
                g_scale=num(r.get("ground_scale")), rad=rad, hshift=num(r.get("height_shift_km")),
                frames=num(r.get("frames_max")),
                reach_n=num(r.get("reach_n")), reach_dist=num(r.get("reach_dist_km")), kml=kml, kml_abs=kml_abs, preview=preview,
                m_ast=num(r.get("m_ast")), m_before=num(r.get("m_before")), calc=num(r.get("calc_s")),
                sun=num(r.get("sun_alt")),
                margin_mag=num(r.get("mag_margin")), airmass=num(r.get("airmass")), ext=num(r.get("extinction_mag")),
                size_src=(r.get("size_source") or "").strip(), utc=r["best_utc"].strip(),
                drop_blend=num(r.get("mag_drop_blended")), dhint=(r.get("double_hint") or "").strip(),
                sflag=(r.get("star_flag") or "").strip(), star_sigma=num(r.get("star_sigma_km")),
                pm_alts=(r.get("star_pm_alts") or "").strip(), pm_check=(r.get("star_pm_check") or "").strip(), orbit_alt=orbit_alt_info(r),
                twin=(r.get("star_twin") or "").strip(),
                exo=(r.get("exo_host") or "").strip(), exo_text=(r.get("exo_text") or "").strip(),
                wds=(r.get("wds") or "").strip(), wds_sep=num(r.get("wds_sep_arcsec")),
                var=(r.get("var") or "").strip(), var_type=(r.get("var_type") or "").strip(),
                var_amp=num(r.get("var_amp_mag")), sinfo=(r.get("star_info") or "").strip(),
                p_site=num(r.get("p_site")), sigma1=num(r.get("path_sigma1_km")),
                ruwe=num(r.get("star_ruwe")) if num(r.get("star_ruwe")) is not None else num(r.get("gaia_ruwe")),
                sigma_src=(r.get("sigma_source") or "").strip(), ra=ra, dec=dec, fov=fov,
                globe=globe, rec=r)


from pysyzygos.constants import EVENT_GROUP_TOL_S as GROUP_TOL_S   # (constants.py)


def group_events(events, tol=GROUP_TOL_S):
    """Results of the same event (several stations, sites or reports of one occultation): same target, event times
    within tol of the previous one. Sets e['grp'] (the first result's event key to the minute) and e['nres'] (results
    in the group); returns [(grp, label, n)] by time, for the filter bar's event choice."""
    out, last = [], {}
    for e in sorted(events, key=lambda x: x["when"]):
        g = last.get(e["tid"])
        if g is None or (e["when"] - g["end"]).total_seconds() > tol:
            g = dict(id=f"{e['tid']}|{e['utc'][:16]}", label=f"{e['label']} {e['utc'][:16].replace('T', ' ')} UT",
                     members=[])
            last[e["tid"]] = g
            out.append(g)
        g["end"] = e["when"]
        g["members"].append(e)
    for g in out:
        for e in g["members"]:
            e["grp"], e["nres"] = g["id"], len(g["members"])
    return [(g["id"], g["label"], len(g["members"])) for g in out]


def group_mark(e):
    """'3 results' after the target when several results belong to its event (a click shows only them); else ''."""
    if not e.get("grp") or (e.get("nres") or 0) < 2:
        return ""
    return (f' <button class="grpbtn" type="button" data-g="{esc(e["grp"])}" title="{e["nres"]} results of this '
            f'event (stations, sites or reports): click to show only them, again to show all">{e["nres"]} results'
            f'</button>')


def dedupe(events, tol=300.0):
    """Reruns append the same event again; the later log line replaces the earlier one. The same event at another
    site (a list of several sites: Automation, searches at several sites) is an event of its own, and so is the same
    event computed with another Gaia release's catalog (DR3 vs DR4: often the same source id, another prediction)."""
    kept = []
    for ev in events:
        for i, k in enumerate(kept):
            if k["tid"] == ev["tid"] and k["star"] == ev["star"] and (
                    k["star"] or all((k.get("rec") or {}).get(f) == (ev.get("rec") or {}).get(f)
                                     for f in ("star_name", "star_hip"))) and (k.get("site_name") or "") == (
                    ev.get("site_name") or "") and (k.get("star_release") or "Gaia DR3") == (
                    ev.get("star_release") or "Gaia DR3") and abs((k["when"] - ev["when"]).total_seconds()) < tol:
                kept[i] = ev
                break
        else:
            kept.append(ev)
    return kept


def fmt_time(when):
    t = when + timedelta(seconds=0.5)
    return f"{t.year}-{MONTHS[t.month - 1]}-{t.day:02d} {t:%H:%M:%S}"


def fmt(v, nd=2, unit=""):
    return "—" if v is None else f"{v:.{nd}f}{unit}"


def alt_text(e):
    return "—" if e["alt"] is None else f"{e['alt']:.0f}° {e['compass']}".rstrip()


def horizon_text(e):
    """'' or the site horizon's warning: 'behind horizon (28°)' / 'near horizon (6° from it)'."""
    flag, h, sep = e.get("hz") or ("", None, None)
    if flag == "behind":
        return f"behind horizon ({h:.0f}° there)" if h is not None else "behind horizon"
    if flag == "near":
        return f"near horizon ({sep:.0f}° from it)" if sep is not None else "near horizon"
    return ""


def horizon_mark(e):
    """A mountain mark after the altitude for the site's own horizon (horizon.py): yellow behind it, red near it
    (OccultWatcher's colours); '' without a warning."""
    t = horizon_text(e)
    if not t:
        return ""
    col = "#b45309" if t.startswith("behind") else "#dc2626"
    return f' <span class="hzmark" style="color:{col}" title="{esc(t)}">\u26f0</span>'


def alt_cell(e, tip):
    """The altitude cell: '45° SE'; with the page's 'azimuth in degrees' switch '45° az 132°' (data-az, AZ_JS); the
    site horizon's mark after it."""
    az = f' data-az="{e["az"]:.0f}"' if e.get("az") is not None and e["alt"] is not None else ""
    sort = "" if e["alt"] is None else f"{e['alt']:.1f}"
    hz = horizon_text(e)
    tip = tip + (esc(" · " + hz) if hz else "")
    return (f'<td data-s="{sort}" title="{tip}"><span class="altcell"{az}>{esc(alt_text(e))}</span>'
            f'{horizon_mark(e)}</td>')


AZ_SWITCH = ('<span class="azsw" title="Tick: the star\'s azimuth in degrees (north 0, east 90) instead of the '
             'compass direction (remembered)"><input type="checkbox" id="azdeg">az°</span>')   # in the Altitude header
AZ_JS = """<script>
(function(){var b=document.getElementById('azdeg');if(!b)return;
var w=b.parentNode;w.addEventListener('click',function(ev){ev.stopPropagation();if(ev.target!==b){b.checked=!b.checked;
 b.dispatchEvent(new Event('change'));}});                    // in the header: no sorting by this click
var cs=[].slice.call(document.querySelectorAll('.altcell[data-az]'));cs.forEach(function(c){c.dataset.cmp=c.textContent;});
function show(on){cs.forEach(function(c){c.textContent=on?c.dataset.cmp.split(' ')[0]+' az '+c.dataset.az+'\u00b0':c.dataset.cmp;});
 try{localStorage.setItem('az_deg',on?'1':'0');}catch(e){}}
try{b.checked=localStorage.getItem('az_deg')==='1';}catch(e){}
b.addEventListener('change',function(){show(b.checked);});if(b.checked)show(true);})();
</script>"""


def off_earth(e):
    """An event seen from Mars or from space (search record site_body; observer.py): the Earth's Moon means nothing."""
    return str((e.get("rec") or {}).get("site_body") or "earth") != "earth"


NO_MOON = [False]                              # to_html: every event off the Earth: no Moon column on the page


def moon_text(e):
    return "" if not e["moon"] or off_earth(e) else f"{e['moon']['icon']} {e['moon']['sep']:.0f}°"


def moon_cell(e, moon, moon_tip):
    """The Moon-distance cell (none on a page of events off the Earth: NO_MOON)."""
    if NO_MOON[0]:
        return ""
    if off_earth(e):
        return '<td title="seen from Mars or from space: the Earth\'s Moon does not matter"></td>'
    key = f"{moon['sep']:.1f}" if moon and moon.get("sep") is not None else ""
    return f'<td data-s="{key}" title="{moon_tip}">{esc(moon_text(e))}</td>'


# ---------------------------------------------------------------- HTML

CSS = """td.muted{opacity:.45}
.keepbtn{border:none;background:none;cursor:pointer;font-size:1.1em;color:#999;padding:0 2px}.keepbtn.on{color:#e0a000}
.keepbtn:disabled{cursor:default}.keepbtn:disabled:not(.on){display:none}

.azsw{display:block;font-size:.75rem;font-weight:normal;text-transform:none;color:var(--muted);white-space:nowrap;
 cursor:pointer;margin-top:2px}
td.mag{white-space:normal;min-width:4.2em} td.evtime .tz{font-size:.8rem;color:var(--muted)}
.azsw input{vertical-align:middle;margin:0 2px 0 0;cursor:pointer}.favbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px}
:root{--bg:#f6f7f9;--card:#fff;--ink:#16202b;--muted:#5d6b7a;--line:#e1e5ea;--head:#eef1f5;--accent:#1f6feb;
--in-bg:#dff5e6;--in-ink:#14653a;--near-bg:#fdf0d2;--near-ink:#7a5200}
@media (prefers-color-scheme:dark){:root{--bg:#10151b;--card:#171e26;--ink:#e6ebf1;--muted:#93a1b1;--line:#2a3441;
--head:#1e2732;--accent:#6aa6ff;--in-bg:#17402a;--in-ink:#8be0ae;--near-bg:#4a3a12;--near-ink:#f3cf7a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1440px;margin:0 auto;padding:24px 16px 40px}
h1{font-size:1.35rem;margin:0 0 4px}
.sub{color:var(--muted);margin:0 0 16px}
.info{display:grid;grid-template-columns:max-content 1fr;gap:2px 14px;font-size:.88rem;margin:0 0 16px}
.info dt{color:var(--muted)}.info dd{margin:0}.info .warn{color:#ea580c;font-weight:600}
.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;min-width:760px}
th,td{padding:8px 7px;text-align:left;white-space:nowrap;border-bottom:1px solid var(--line)}
th{white-space:normal;vertical-align:bottom}
td.tools{white-space:normal;min-width:9.5em} td.ast{white-space:normal;min-width:9em}
td .sub{white-space:normal} .badge{white-space:nowrap}
td.tools .mapbtn{margin:2px 0}
th{background:var(--head);font-size:.8rem;text-transform:uppercase;letter-spacing:.03em;color:var(--muted);
cursor:pointer;user-select:none;position:sticky;top:0}
th.sorted-asc::after{content:" ▲"}th.sorted-desc::after{content:" ▼"}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:var(--head)}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.sub{display:block;color:var(--muted);font-size:.78rem;line-height:1.5}
.badge{display:inline-block;padding:0 8px;border-radius:99px;font-size:.78rem}
.in{background:var(--in-bg);color:var(--in-ink)}.near{background:var(--near-bg);color:var(--near-ink)}
a{color:var(--accent)}
a.owc{display:inline-block;margin-top:2px;padding:0 6px;border-radius:6px;font-size:.78rem;text-decoration:none;
 background:color-mix(in srgb,#2563eb 14%,transparent);color:var(--accent)}
span.wx{display:inline-block;margin-top:2px;padding:0 6px;border-radius:6px;font-size:.78rem;white-space:nowrap}
span.wx-clear{background:color-mix(in srgb,#15803d 16%,transparent);color:#15803d}
span.wx-part{background:color-mix(in srgb,#d97706 16%,transparent);color:#b45309}
span.wx-cloudy{background:color-mix(in srgb,#64748b 18%,transparent);color:var(--muted)}
.badge.kind{background:color-mix(in srgb,#7c3aed 14%,transparent);color:#6d28d9;font-size:.72rem}
sup.bin{color:#0891b2;font-weight:600;margin-left:3px;cursor:help;white-space:nowrap}
sup.bin .bink{font-weight:400;font-size:.9em;opacity:.85}
span.cmp{color:#64748b;font-size:.82em;margin-left:4px;cursor:help;white-space:nowrap;border:1px dashed #94a3b8;
 border-radius:4px;padding:0 3px}
sup.bin.moonon{cursor:pointer;text-decoration:underline dotted}
sup.shp{color:#a16207;font-weight:600;margin-left:3px;white-space:nowrap;display:none}
sup.shp.moonon{display:inline;cursor:pointer;text-decoration:underline dotted}
span.dbl{color:#b26a00;font-weight:600;cursor:help;white-space:nowrap}
span.swds,span.svar,span.srel{font-size:.78em;border-radius:3px;padding:0 .25em;margin-left:.2em;cursor:help;white-space:nowrap}
span.swds{color:#6a4c93;border:1px solid #b9a6d6}
span.srel{color:#1d4ed8;border:1px solid #93c5fd}
span.svar{color:#00796b;border:1px solid #80cbc4}
span.sexo{font-size:.78em;border-radius:3px;padding:0 .25em;margin-left:.2em;cursor:help;white-space:nowrap;color:#9a3412;border:1px solid #fdba74}
span.sflag{color:#b26a00;font-size:85%;cursor:help;white-space:nowrap}
span.twi{color:#8a6d00;font-size:85%;cursor:help;white-space:nowrap}
span.swarn2{color:#92400e;background:#fde68a;font-weight:600;font-size:85%;padding:0 4px;border-radius:3px;cursor:help;white-space:nowrap}
span.swarn{color:#fff;background:#c62828;font-weight:700;font-size:85%;padding:0 4px;border-radius:3px;cursor:help;white-space:nowrap}
span.sizeest{color:#3730a3;background:#e0e7ff;font-weight:600;font-size:75%;padding:0 4px;border-radius:3px;
 cursor:help;white-space:nowrap;vertical-align:middle}
.notesbox{margin-top:16px}.notesbox summary{cursor:pointer;font-weight:600;color:var(--muted);font-size:.9rem}
.notes{color:var(--muted);font-size:.85rem;margin-top:6px}
.notes li{margin:3px 0}
.empty{padding:28px;text-align:center;color:var(--muted)}
"""

JS = """
// sortable columns; the last sort of each page (results, favorites, planets and moons) is kept in the browser and
// applied again when the page loads (a rebuilt report keeps its order)
var SORTKEY='pyo_sort:'+location.pathname;
function thKey(th){return th.textContent.replace(/\\s+/g,' ').trim();}
document.querySelectorAll('th[data-k]').forEach(function(th){
  th.addEventListener('click',function(){
    var tb=th.closest('table').tBodies[0],i=th.cellIndex,rows=Array.from(tb.rows),
        dir=th.classList.contains('sorted-asc')?-1:1;
    try{localStorage.setItem(SORTKEY,JSON.stringify({k:thKey(th),d:dir}));}catch(e){}
    th.closest('tr').querySelectorAll('th').forEach(function(h){h.classList.remove('sorted-asc','sorted-desc')});
    th.classList.add(dir===1?'sorted-asc':'sorted-desc');
    rows.sort(function(a,b){
      var x=a.cells[i].dataset.s||'',y=b.cells[i].dataset.s||'',num=/^\\s*-?\\d+(\\.\\d+)?([eE][-+]?\\d+)?\\s*$/;
      var c=(num.test(x)&&num.test(y))?parseFloat(x)-parseFloat(y):x.localeCompare(y);return c*dir;});
    rows.forEach(function(r){tb.appendChild(r)});
  });
});
(function(){try{var s=JSON.parse(localStorage.getItem(SORTKEY)||'null');if(!s)return;
 var th=Array.from(document.querySelectorAll('th[data-k]')).find(function(h){return thKey(h)===s.k;});if(!th)return;
 th.classList.remove('sorted-asc','sorted-desc');th.click();if(s.d===-1)th.click();}catch(e){}})();
"""


MAP_CSS = """
.mapbtn,.tb{font:inherit;font-size:.85rem;padding:2px 10px;border:1px solid var(--line);border-radius:6px;background:var(--head);color:var(--ink);cursor:pointer}
.mapbtn:hover,.tb:hover{border-color:var(--accent);color:var(--accent)}
dialog{width:min(980px,96vw);height:min(720px,90vh);padding:0;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink);overflow:hidden}
dialog[open]{display:flex;flex-direction:column}
dialog::backdrop{background:rgba(0,0,0,.55)}
.dh{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 14px;border-bottom:1px solid var(--line)}
.dh h2{font-size:1rem;margin:0}
.dh button{font:inherit;font-size:1.1rem;border:0;background:none;color:var(--muted);cursor:pointer}
#map{flex:1;min-height:200px;background:#cfd8e3;color:#16202b;padding:0}
.df{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;padding:10px 14px;border-top:1px solid var(--line);font-size:.85rem}
.legend{margin-left:auto;color:var(--muted)}
.legend i{display:inline-block;width:18px;height:3px;margin:0 5px 2px 12px;vertical-align:middle}
.legend .lg{white-space:nowrap}.legend .lg i{box-shadow:0 0 0 1px rgba(128,128,128,.45)}
.legend i.dash{background:repeating-linear-gradient(90deg,#d97706 0 6px,transparent 6px 10px)}
.legend i.dot{background:repeating-linear-gradient(90deg,#7c3aed 0 2px,transparent 2px 5px)}
"""

OWC_JS = """<script>
(function(){            /* right-click on an OWC line: look that event up again (GUI /api/owc/recheck), http only */
  if(!/^http/.test(location.protocol))return;
  document.addEventListener('contextmenu',function(ev){var a=ev.target.closest&&ev.target.closest('a.owc[data-tid]');
    if(!a)return;ev.preventDefault();
    pyoAsk('Look this event up in OccultWatcher again?\\n'+a.dataset.tid+'  '+a.dataset.utc.slice(0,19).replace('T',' ')+
      ' UT\\n(one request to your My Events)','Look up',function(){
      fetch('/api/owc/recheck?tid='+encodeURIComponent(a.dataset.tid)+'&utc='+encodeURIComponent(a.dataset.utc))
       .then(function(r){return r.json();}).then(function(j){
        if(!j.ok){pyoToast('OWC: '+(j.msg||'failed'),true);return;}
        if(j.found){a.textContent=j.label;a.title=j.tip+'\\nRight-click: look this event up in OccultWatcher again (in the GUI)';
          a.href=j.url;}else{a.textContent='OWC: not among your announced events';a.removeAttribute('href');}
        pyoToast(j.msg||'Looked up');})
       .catch(function(){pyoToast('No answer from the GUI',true);});});});})();
</script>"""

LEAFLET_TAGS = (f'<link rel="stylesheet" href="{U.URL_LEAFLET_CSS}">'
                f'<script defer src="{U.URL_LEAFLET_JS}"></script>')

TOAST_JS = """<script>
function pyoToast(msg,stay){var t=document.getElementById('pyotoast');if(!t){t=document.createElement('div');t.id='pyotoast';
 t.setAttribute('role','status');t.style.cssText='position:fixed;left:50%;bottom:20px;transform:translateX(-50%);'+
 'max-width:min(720px,92vw);padding:10px 14px;border-radius:8px;background:#1e293b;color:#f8fafc;font-size:.9rem;'+
 'box-shadow:0 4px 16px rgba(0,0,0,.3);z-index:1000';document.body.appendChild(t);}
 t.textContent=msg;t.hidden=false;clearTimeout(t._h);t._h=setTimeout(function(){t.hidden=true;},stay?9000:4000);}
// the explanations below the table: open or closed as last time (one setting for every page)
document.addEventListener('DOMContentLoaded',function(){var d=document.getElementById('pyonotes');if(!d)return;
 try{if(localStorage.getItem('pyo_notes')==='closed')d.open=false;}catch(e){}
 d.addEventListener('toggle',function(){try{localStorage.setItem('pyo_notes',d.open?'open':'closed');}catch(e){}});});
// a question in the page's own style (the browser's confirm/prompt boxes show "127.0.0.1:8081 says" at the top edge):
// onYes() on OK; with value (a string) an input field too, onYes(text); opts {multi: a text area, empty: allow ''}
function pyoAsk(msg,ok,onYes,value,opts){opts=opts||{};var d=document.createElement('dialog');
 d.style.cssText='width:min(440px,92vw);height:fit-content;padding:18px 20px;border-radius:10px';
 var p=document.createElement('p');p.style.cssText='margin:0 0 14px;white-space:pre-line';p.textContent=msg;d.appendChild(p);
 var inp=null;if(typeof value==='string'){inp=document.createElement(opts.multi?'textarea':'input');inp.value=value;
  if(opts.multi)inp.rows=5;
  inp.style.cssText='width:100%;box-sizing:border-box;font:inherit;padding:4px 6px;margin:0 0 14px';d.appendChild(inp);}
 var row=document.createElement('div');row.style.cssText='display:flex;justify-content:flex-end;gap:8px';
 function btn(t,f){var b=document.createElement('button');b.className='tb';b.type='button';b.textContent=t;
  b.addEventListener('click',f);row.appendChild(b);return b;}
 function close(){d.close();d.remove();}
 btn('Cancel',close);
 var y=btn(ok||'OK',function(){var v=inp?inp.value.trim():undefined;if(inp&&!v&&!opts.empty)return;close();onYes(v);});
 y.style.cssText='background:var(--accent);color:#fff;border-color:var(--accent)';
 d.appendChild(row);d.addEventListener('cancel',function(){d.remove();});
 if(inp&&!opts.multi)inp.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();y.click();}});
 document.body.appendChild(d);d.showModal();(inp||y).focus();}
</script>"""

# observed events (layout 'observed'): a click on a row asks the GUI for the whole record (gui_results: obs_select)
OBS_JS = """<style>tr.obsrow{cursor:pointer} tr.obsrow.cur td{background:color-mix(in srgb,var(--accent) 12%,transparent)}</style>
<script>(function(){
function tell(n,a){try{if(parent&&parent!==window&&parent.emitEvent){parent.emitEvent(n,a);return true;}}catch(e){}return false;}
document.querySelectorAll('tr.obsrow').forEach(function(tr){tr.addEventListener('click',function(ev){
 if(ev.target.closest('input,button,a'))return;
 document.querySelectorAll('tr.obsrow.cur').forEach(function(x){x.classList.remove('cur');});
 tr.classList.add('cur');
 if(!tell('obs_select',tr.dataset.ev)&&window.pyoToast)pyoToast('The full record opens in the GUI (Results tab); here: pysyzygos observed show <asteroid> --date <date>');});});
})();</script>"""

# Observation Manager (gui_observation, meta 'pick'): a click on a row picks it (obs_pick: data-pick, else the event
# key); the 'n results' button shows only that event's results (the bar's event choice)
PICK_JS = """<style>tr.obsrow{cursor:pointer} tr.obsrow.cur td{background:color-mix(in srgb,var(--accent) 12%,transparent)}
.grpbtn{font:inherit;font-size:.72rem;font-weight:600;padding:0 6px;margin-left:4px;border:1px solid var(--accent);
 border-radius:4px;background:transparent;color:var(--accent);cursor:pointer}.grpbtn.on{background:var(--accent);color:#fff}</style>
<script>(function(){
function tell(n,a){try{if(parent&&parent!==window&&parent.emitEvent){parent.emitEvent(n,a);return true;}}catch(e){}return false;}
document.querySelectorAll('tr.obsrow').forEach(function(tr){tr.addEventListener('click',function(ev){
 if(ev.target.closest('input,button,a,select'))return;
 document.querySelectorAll('tr.obsrow.cur').forEach(function(x){x.classList.remove('cur');});
 tr.classList.add('cur');tell('obs_pick',tr.dataset.pick||tr.dataset.ev);});});
var es=document.querySelector('select[data-s=evt]');
function marks(){document.querySelectorAll('.grpbtn').forEach(function(b){b.classList.toggle('on',!!es&&es.value===b.dataset.g);});}
document.querySelectorAll('.grpbtn').forEach(function(b){b.addEventListener('click',function(ev){ev.stopPropagation();
 if(!es)return;es.value=(es.value===b.dataset.g)?'':b.dataset.g;es.dispatchEvent(new Event('change'));
 var bar=document.getElementById('fbar');if(bar&&es.value)bar.open=true;});});
document.addEventListener('pyofilter',marks);marks();
})();</script>"""

FAV_JS = """<script>
(function(){var bs=document.querySelectorAll('.favbtn');if(!bs.length||location.protocol==='file:')return;
var ON='In the favorites: click to remove it again',OFF='Add to the favorites (with its map and preview)';
function tell(){try{if(parent&&parent!==window&&parent.emitEvent)parent.emitEvent('fav_changed','');}catch(e){}}
fetch('/api/favorites/keys').then(function(r){return r.json();}).then(function(j){
 var edited=new Set(j.edited||[]),SK=j.sites||{};    // edited: a note or a status set; SK: 'event|site' -> favorite key
 // SK: 'event|site|utc' -> the favorite of that very prediction; 'event|site' -> [keys of all its predictions]
 function u(b){return (b.dataset.utc||'').slice(0,23);}
 function sk(b){return b.dataset.key+'|'+(b.dataset.site||'');}
 function fk(b){var s=b.dataset.site||'',k=b.dataset.key;return SK[k+'|'+s+'|'+u(b)]||(s?'':SK[k+'|*|'+u(b)])||'';}
 function same(b){bs.forEach(function(x){if(x!==b&&sk(x)===sk(b))mark(x,!!fk(x));});}  // the event's other rows
 function put(b,key){SK[sk(b)+'|'+u(b)]=key;var l=SK[sk(b)]=(SK[sk(b)]||[]);if(l.indexOf(key)<0)l.push(key);same(b);}
 function drop(b,key){delete SK[sk(b)+'|'+u(b)];if(SK[sk(b)])SK[sk(b)]=SK[sk(b)].filter(function(x){return x!==key;});
  same(b);}
 function mark(b,on){var n=(SK[sk(b)]||(b.dataset.site?[]:SK[b.dataset.key+'|*'])||[]).length-(on?1:0);
  b.textContent=on?'★':'☆';b.title=(on?ON:OFF)+(n>0?' ('+n+' other prediction'+(n>1?'s':'')+' of this event '+
  (n>1?'are':'is')+' a favorite already: '+(on?'they stay':'this one is added beside')+')':'');}
 bs.forEach(function(b){b.hidden=false;mark(b,!!fk(b));
  b.addEventListener('click',function(){
   if(b.textContent==='★'){                    // a favorite: remove it again (asked first only if you edited it)
    var k=fk(b),rm=function(){fetch('/api/favorites/remove?'+new URLSearchParams({keys:k}))
     .then(function(r){return r.json();}).then(function(j){if(j.ok){drop(b,k);
      mark(b,false);tell();}pyoToast(j.msg,!j.ok);})
     .catch(function(){pyoToast('Favorites: no answer from the GUI',true);});};
    if(edited.has(k))pyoAsk('Remove this event from the favorites?\\nIts status and note are deleted '+
      'with it.','Remove',rm);else rm();return;}
   var q=new URLSearchParams({tid:b.dataset.tid,utc:b.dataset.utc,site:b.dataset.site||''});
   fetch('/api/favorites/add?'+q).then(function(r){return r.json();}).then(function(j){
    if(j.ok){put(b,j.key);mark(b,true);tell();}pyoToast(j.msg,!j.ok);})
   .catch(function(){pyoToast('Favorites: no answer from the GUI',true);});});});
 // star every event the table shows (its filter), not yet a favorite: one after another, asked once
 var all=document.createElement('button');all.className='mapbtn';all.type='button';all.id='favall';
 all.textContent='\u2606 Star all shown';
 all.title='Add every event the table shows now (after the filter) to the favorites, with its map and preview';
 var bar=document.getElementById('fbar');(bar||document.querySelector('.wrap')).insertAdjacentElement(bar?'afterend':'beforebegin',all);
 all.style.margin='0 0 10px';
 all.addEventListener('click',function(){
  var todo=[].slice.call(bs).filter(function(b){var tr=b.closest('tr');
   return b.textContent!=='\u2605'&&tr&&tr.style.display!=='none';});
  if(!todo.length){pyoToast('Every event shown is a favorite already');return;}
  pyoAsk('Add the '+todo.length+' event(s) shown to the favorites?','Add all',function(){
   var n=0,bad=0,i=0;all.disabled=true;
   (function next(){
    if(i>=todo.length){all.disabled=false;all.textContent='\u2606 Star all shown';tell();
     pyoToast(n+' event(s) added to the favorites'+(bad?', '+bad+' not (see the log)':''),bad>0);return;}
    var b=todo[i++];all.textContent='\u2606 adding '+i+' of '+todo.length+' \u2026';
    fetch('/api/favorites/add?'+new URLSearchParams({tid:b.dataset.tid,utc:b.dataset.utc,site:b.dataset.site||''}))
     .then(function(r){return r.json();}).then(function(j){if(j.ok){put(b,j.key);
      mark(b,true);n++;}else{bad++;console.log(j.msg);}})
     .catch(function(){bad++;}).then(next);})();});});
}).catch(function(){});})();
</script>"""

FAVPAGE_CSS = """<style>
.favbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 10px;font-size:.9rem}
.favbar select{font:inherit;padding:2px 4px}
th,td{padding:8px 6px} tr.favrow{cursor:pointer} tr.favrow.cur td{background:color-mix(in srgb,var(--accent) 12%,transparent)}
td.fstat{position:relative;white-space:nowrap}td.fstat[data-memo]{cursor:help}
td.fstat .nflag{display:inline-block;margin-left:5px;padding:0 3px;border-radius:4px;font-size:.95rem;line-height:1.3;
 background:#fde68a;vertical-align:middle}
td.fstat .nbub{display:none;position:absolute;right:0;top:100%;z-index:20;width:max-content;
 max-width:24em;white-space:pre-wrap;padding:6px 9px;border:1px solid var(--line);border-radius:8px;background:var(--card);
 color:var(--ink);box-shadow:0 4px 14px rgba(0,0,0,.18);font-size:.85rem;line-height:1.35;text-align:left}
td.fstat:hover .nbub,td.fstat .nflag:focus+.nbub{display:block}
tr.favrow td:last-child{white-space:normal;min-width:9.5em}
</style>"""
FAVPAGE_JS = FAVPAGE_CSS + """<script>
(function(){
var boxes=[].slice.call(document.querySelectorAll('.favsel')),all=document.getElementById('favall'),
    cnt=document.getElementById('favcount');
function shown(b){var r=b.closest('tr');return !r||r.style.display!=='none';}   // rows the filter hides: never acted on
function sel(){return boxes.filter(function(b){return b.checked&&shown(b);}).map(function(b){return b.value;});}
function upd(){var v=boxes.filter(shown);cnt.textContent=sel().length+' selected';
 if(all)all.checked=v.length>0&&sel().length===v.length;}
document.addEventListener('pyofilter',upd);
boxes.forEach(function(b){b.addEventListener('change',upd);});
if(all)all.addEventListener('change',function(){boxes.forEach(function(b){if(shown(b)||!all.checked)b.checked=all.checked;});upd();});
function tell(n,a){try{if(parent&&parent!==window&&parent.emitEvent)parent.emitEvent(n,a);}catch(e){}}
function call(url,done){fetch(url).then(function(r){return r.json();}).then(function(j){pyoToast(j.msg,!j.ok);
  tell('fav_changed','');if(j.ok)setTimeout(function(){location.reload();},700);})
 .catch(function(){pyoToast('Favorites: no answer from the GUI (open this page from the GUI)',true);});}
function need(){var k=sel();if(!k.length){pyoToast('Select events first (check boxes on the left)');return null;}return k;}
document.getElementById('favsetst').addEventListener('click',function(){var k=need();if(!k)return;
 call('/api/favorites/update?'+new URLSearchParams({keys:k.join(','),status:document.getElementById('favstatus').value}));});
document.getElementById('favsetmemo').addEventListener('click',function(){var k=need();if(!k)return;
 var cur='';if(k.length===1){var b=boxes.find(function(x){return x.value===k[0];});
  var n=b&&b.closest('tr')?b.closest('tr').querySelector('td.fstat .nbub'):null;cur=n?n.textContent:'';}
 pyoAsk('Memo for '+k.length+' selected event(s) (empty: remove the memo):','Set memo',function(t){
  call('/api/favorites/update?'+new URLSearchParams({keys:k.join(','),note:t}));},cur,{multi:true,empty:true});});
document.getElementById('favdel').addEventListener('click',function(){var k=need();if(!k)return;
 pyoAsk('Remove '+k.length+' favorite(s) with their copied maps and previews?','Remove',function(){
  call('/api/favorites/remove?'+new URLSearchParams({keys:k.join(',')}));});});
document.getElementById('favpast').addEventListener('click',function(){
 pyoAsk('Remove every favorite whose event is before today (UTC)?','Remove',function(){call('/api/favorites/cleanup');});});
document.getElementById('favobs').addEventListener('click',function(){
 fetch('/api/favorites/observed_list').then(function(r){return r.json();}).then(function(j){
  if(!j.n){pyoToast('No past events marked observed');return;}
  pyoAsk('Move the '+j.n+' past event(s) marked observed into this list (added to what it holds):','Move',function(n){
   call('/api/favorites/archive?'+new URLSearchParams({name:n||j.name}));},j.name);})
 .catch(function(){pyoToast('Favorites: no answer from the GUI (open this page from the GUI)',true);});});
document.querySelectorAll('tr.favrow').forEach(function(tr){tr.addEventListener('click',function(ev){
 if(ev.target.closest('input,button,a'))return;
 document.querySelectorAll('tr.favrow.cur').forEach(function(x){x.classList.remove('cur');});
 tr.classList.add('cur');tell('fav_select',tr.dataset.key);});});
upd();
// event times: UT (default), this computer's time zone, or each site's time zone; remembered in this browser.
// (tsel, not sel: sel() above is the selection helper, a var of the same name in this function would replace it)
var cells=[].slice.call(document.querySelectorAll('td.evtime')),tsel=document.getElementById('favtime'),
    head=document.getElementById('evtimehead'),M=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
cells.forEach(function(c){var w=c.querySelector('span.sub');if(w)c.removeChild(w);   // the cloud badge
  c.dataset.ut=c.textContent;c._wx=w;if(w)c.appendChild(w);});                          // (weather_line) is kept
function zoned(c,tz){var o={year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',
  second:'2-digit',hour12:false,timeZoneName:'short'};if(tz)o.timeZone=tz;var p={};
  try{new Intl.DateTimeFormat('en-US',o).formatToParts(new Date(c.dataset.utc)).forEach(function(x){p[x.type]=x.value;});}
  catch(e){return [c.dataset.ut,''];}
  return [p.year+'-'+M[+p.month-1]+'-'+('0'+p.day).slice(-2)+' '+(p.hour==='24'?'00':p.hour)+':'+p.minute+':'+p.second,
    p.timeZoneName||''];}
function put(c,v){c.textContent=v[0];if(v[1]){c.appendChild(document.createElement('br'));   // the zone below: narrower
  var z=document.createElement('span');z.className='tz';z.textContent=v[1];c.appendChild(z);}
  if(c._wx)c.appendChild(c._wx);}
function show(mode){cells.forEach(function(c){put(c,mode==='local'?zoned(c,null):
  mode==='site'?(c.dataset.tz?(function(v){return [v[0],v[1]+' ('+c.dataset.tz.split('/').pop().replace(/_/g,' ')+')'];})(
  zoned(c,c.dataset.tz)):[c.dataset.ut,'UT (site zone unknown)']):[c.dataset.ut,'']);});
  if(head)head.firstChild.textContent={ut:'Event time (UT)',local:'Event time (local)',site:'Event time (site)'}[mode];
  try{localStorage.setItem('fav_time',mode);}catch(e){}}
if(tsel){try{var m=localStorage.getItem('fav_time');if(m)tsel.value=m;}catch(e){}
  tsel.addEventListener('change',function(){show(tsel.value);});if(tsel.value!=='ut')show(tsel.value);}
})();
</script>"""

KSTARS_JS = """<script>
(function(){var site=__SITE__,bs=document.querySelectorAll('.ksbtn');if(!bs.length||location.protocol==='file:')return;
fetch('/api/kstars/status').then(function(r){return r.json();}).then(function(j){if(!j.ok)return;
 bs.forEach(function(b){b.hidden=false;b.addEventListener('click',function(){
  var q=new URLSearchParams({ra:b.dataset.ra,dec:b.dataset.dec,utc:b.dataset.utc,fov:b.dataset.fov});
  if(b.dataset.names)q.set('names',b.dataset.names);
  var st=b.dataset.lat?{lat:b.dataset.lat,lon:b.dataset.lon,ele:b.dataset.ele}:site;
  if(st){q.set('lat',st.lat);q.set('lon',st.lon);q.set('ele',st.ele||0);}
  b.textContent='KStars …';
  fetch('/api/kstars/show?'+q).then(function(r){return r.json();}).then(function(j){
   b.textContent=j.ok?'KStars ✓':'KStars ✗';b.title=j.msg;pyoToast(j.msg,!j.ok||j.msg.indexOf('; ')>0);
   setTimeout(function(){b.textContent='KStars';},4000);})
  .catch(function(){b.textContent='KStars ✗';pyoToast('KStars: no answer from the GUI',true);});});});}).catch(function(){});})();
(function(){var site=__SITE__,bs=document.querySelectorAll('.stbtn');if(!bs.length||location.protocol==='file:')return;
fetch('/api/stellarium/status').then(function(r){return r.json();}).then(function(j){if(!j.ok)return;
 bs.forEach(function(b){b.hidden=false;b.addEventListener('click',function(){
  var q=new URLSearchParams({ra:b.dataset.ra,dec:b.dataset.dec,utc:b.dataset.utc,fov:b.dataset.fov});
  if(b.dataset.names)q.set('names',b.dataset.names);
  var st=b.dataset.lat?{lat:b.dataset.lat,lon:b.dataset.lon,ele:b.dataset.ele}:site;
  if(st){q.set('lat',st.lat);q.set('lon',st.lon);q.set('ele',st.ele||0);}
  b.textContent='Stellarium …';
  fetch('/api/stellarium/show?'+q).then(function(r){return r.json();}).then(function(j){
   b.textContent=j.ok?'Stellarium ✓':'Stellarium ✗';b.title=j.msg;pyoToast(j.msg,!j.ok);
   setTimeout(function(){b.textContent='Stellarium';},4000);})
  .catch(function(){b.textContent='Stellarium ✗';pyoToast('Stellarium: no answer from the GUI',true);});});});}).catch(function(){});})();
</script>"""

PREVIEW_DIALOG = """<dialog id="prevdlg" aria-label="Event preview" style="width:auto;height:auto;max-width:96vw;max-height:96vh">
<div class="dh"><h2>Preview</h2><button class="tb" id="prevview" type="button" hidden
 title="The fundamental plane seen from the star's side: the far hemisphere, east to the right; a moon behind the asteroid comes to the front">View from the star side</button><button id="prevclose" type="button" aria-label="Close preview">✕</button></div>
<img id="previmg" alt="Event preview" style="display:block;max-width:min(560px,94vw);max-height:84vh;margin:0 auto">
</dialog>
<script>
(function(){var d=document.getElementById('prevdlg'),img=document.getElementById('previmg');
document.querySelectorAll('.prevbtn').forEach(function(b){b.addEventListener('click',function(){
  d.querySelector('h2').textContent=b.dataset.t;img.src=b.dataset.src;img.style.width='';
  var vb=document.getElementById('prevview');if(vb)vb.hidden=true;
  img.style.maxWidth=b.dataset.wide?'min(1024px,94vw)':'min(560px,94vw)';if(!d.open)d.showModal();});});
document.getElementById('prevclose').addEventListener('click',function(){d.close();});
d.addEventListener('click',function(ev){if(ev.target===d)d.close();});})();
</script>"""

MOONVIEW_JS = """<script>
(function(){            /* '+moon?' with Gaia DR4's model: the picture from the GUI (/api/moonview.svg), http only */
  if(!/^http/.test(location.protocol))return;
  var d=document.getElementById('prevdlg'),img=document.getElementById('previmg');if(!d)return;
  var vb=document.getElementById('prevview'),cur={src:'',view:'',shp:false};
  function load(){              /* the last click wins; never the previous picture meanwhile */
    var n=(window.pyoPicNo=(window.pyoPicNo||0)+1);
    img.src=pyoNote(cur.shp?'Drawing the shape … (the first picture of an asteroid downloads its models)':'Drawing …');
    fetch(cur.src+(cur.view?'&view='+cur.view:''),{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);
        var v=r.headers.get('X-Plane-View');if(v&&n===window.pyoPicNo&&vb){cur.view=v;
          vb.textContent=v==='star'?'View from the telescope':'View from the star side';vb.hidden=false;}
        return r.blob();})
      .then(function(bl){if(n===window.pyoPicNo)img.src=URL.createObjectURL(bl);})
      .catch(function(e){if(n===window.pyoPicNo)img.src=pyoNote('Not drawn: '+e.message);});}
  if(vb)vb.addEventListener('click',function(ev){ev.stopPropagation();if(!cur.src)return;
    cur.view=cur.view==='star'?'telescope':'star';load();});
  document.querySelectorAll('sup.bin[data-moonsrc],sup.shp[data-moonsrc]').forEach(function(b){b.classList.add('moonon');
    b.addEventListener('click',function(ev){ev.stopPropagation();ev.preventDefault();
      d.querySelector('h2').textContent=b.dataset.t;img.style.maxWidth='min(820px,94vw)';img.style.width='min(820px,94vw)';
      cur={src:b.dataset.moonsrc,view:'',shp:b.classList.contains('shp')};   /* opens in the System tab's view */
      if(vb)vb.hidden=true;load();
      if(!d.open)d.showModal();});});
  function pyoNote(t){return 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="820" height="60">'
    +'<text x="12" y="36" font-family="sans-serif" font-size="16" fill="#475569">'+t.replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</text></svg>');}
})();
</script>"""

DIALOG = """<dialog id="mapdlg" aria-label="Shadow path map">
<div class="dh"><h2>Map</h2><button id="mapclose" type="button" aria-label="Close map">✕</button></div>
<div id="map"></div>
<div class="df"><button class="tb" id="mapobs" type="button">Zoom to observer</button>
<button class="tb" id="mapall" type="button">Whole path</button>
<a id="mapgm" target="_blank" rel="noopener" hidden>Closest center-line point in Google Maps</a>
<span class="legend" id="maplgd"></span></div>
</dialog>"""

MOONMAP_JS = """<script>
(function(){            /* the Moon rows' 'Map…': the GUI makes the map (/api/moon/map), the page reloads and opens it */
  var k=sessionStorage.getItem('pyo_open_map'),sv=sessionStorage.getItem('pyo_open_prev');
  if(k){sessionStorage.removeItem('pyo_open_map');
    setTimeout(function(){var b=document.querySelector('.mapbtn[data-k="'+k+'"]');if(b)b.click();},300);}
  if(sv){sessionStorage.removeItem('pyo_open_prev');
    setTimeout(function(){var b=document.querySelector('.prevbtn[data-src^="'+sv+'"]');if(b)b.click();},300);}
  if(!/^http/.test(location.protocol))return;
  document.querySelectorAll('.keepbtn').forEach(function(b){b.disabled=false;
    b.addEventListener('click',function(ev){ev.stopPropagation();ev.preventDefault();if(b.dataset.busy)return;
      var on=!b.classList.contains('on');b.dataset.busy='1';b.textContent='…';
      fetch('/api/moon/keep?star='+encodeURIComponent(b.dataset.star)+'&d='+encodeURIComponent(b.dataset.d)+'&on='+(on?1:0)+'&site='+encodeURIComponent(b.dataset.site||''))
        .then(function(r){return r.json();}).then(function(j){delete b.dataset.busy;
          if(!j.ok){b.textContent=b.classList.contains('on')?'★':'☆';
                    if(window.pyoToast)pyoToast('Keep: '+(j.msg||'not found'),true);return;}
          b.classList.toggle('on',on);b.textContent=on?'★':'☆';
          b.title=on?'Kept: stays in the list when a run starts a fresh one; click to unstar':
                     'Keep this event: it stays in the list when a run starts a fresh one';
          var tr=b.closest('tr'),fl=(tr.dataset.fflags||'').split(' ').filter(function(x){return x&&x!=='kept';});
          if(on)fl.push('kept');tr.dataset.fflags=fl.join(' ');})
        .catch(function(){delete b.dataset.busy;b.textContent=b.classList.contains('on')?'★':'☆';
                          if(window.pyoToast)pyoToast('No answer from the GUI',true);});
    },true);});
  document.querySelectorAll('.mkmap').forEach(function(b){b.hidden=false;b.className+=' mapbtn';
    b.addEventListener('click',function(ev){ev.stopPropagation();if(b.disabled)return;
      var api=b.dataset.api||'map',LAB={map:'Map…',graze:'Graze…',beads:'Beads…'},
          NAME={map:'Map: ',graze:'Graze: ',beads:'Beads: '};
      b.disabled=true;b.textContent={map:'making map…',graze:'analysing graze… (~20 s)',beads:'simulating beads… (~30 s)'}[api];
      fetch('/api/moon/'+api+'?star='+encodeURIComponent(b.dataset.star)+'&d='+encodeURIComponent(b.dataset.d)+'&site='+encodeURIComponent(b.dataset.site||''))
        .then(function(r){return r.json();}).then(function(j){
          if(j.ok){if(j.svg)sessionStorage.setItem('pyo_open_prev',j.svg);else sessionStorage.setItem('pyo_open_map',j.key);
                   location.reload();}
          else{b.disabled=false;b.textContent=b.dataset.lab||LAB[api];b.title=j.msg||'';
               if(window.pyoToast)pyoToast(NAME[api]+(j.msg||'failed'),true);}})
        .catch(function(){b.disabled=false;b.textContent=b.dataset.lab||LAB[api];
               if(window.pyoToast)pyoToast('No answer from the GUI',true);});
    },true);});
})();
</script>"""

MAP_JS = """
(function(){
var DATA=JSON.parse(document.getElementById('pathdata').textContent),TILES=__TILES__,OBS0=__OBS__,
    dlg=document.getElementById('mapdlg'),box=document.getElementById('map'),gm=document.getElementById('mapgm'),
    map=null,layer=null,obs=null,near=null,tlayer=null,turl=null;
function nearest(line,o){            /* closest point of a polyline to o; equirectangular is fine at this scale */
  var k=Math.cos(o[0]*Math.PI/180),best=null;
  for(var i=0;i<line.length-1;i++){
    var ax=(line[i][1]-o[1])*k,ay=line[i][0]-o[0],bx=(line[i+1][1]-o[1])*k,by=line[i+1][0]-o[0],
        dx=bx-ax,dy=by-ay,L2=dx*dx+dy*dy,t=L2?Math.max(0,Math.min(1,-(ax*dx+ay*dy)/L2)):0,
        px=ax+t*dx,py=ay+t*dy,d=px*px+py*py;
    if(!best||d<best.d)best={d:d,lat:o[0]+py,lon:o[1]+px/k};
  }
  return best;
}
function zoomAll(){if(map&&layer)map.fitBounds(layer.getBounds(),{padding:[20,20]});}
var areas=null;
function zoomAreas(){if(map&&areas&&areas.getLayers().length)map.fitBounds(areas.getBounds(),{padding:[20,20]});else zoomAll();}
function zoomObs(){
  if(!map)return;
  if(obs&&near)map.fitBounds([[obs[0],obs[1]],[near.lat,near.lon]],{padding:[70,70],maxZoom:11});
  else if(obs)map.setView(obs,7);
  else zoomAll();
}
function lgdName(n,main){            /* legend label of a KML line name; main = the hit's body when bodies are shown */
  var m=/^Body \\d+ (center|limit) (.+?)( [AB])?$/.exec(n);
  if(m)return m[2]+(m[1]==='center'?' center line':' limits');
  if(n.indexOf('Center line at site height')===0)return 'center line at site height';
  if(n.indexOf('Centre')===0)return main?main+' center line':'center line';
  if(n.indexOf('Shadow limit')===0)return main?main+' limits':'shadow limits';
  if(n.indexOf('1-sigma')===0)return '1\u03c3 limits';
  if(n.indexOf('3-sigma')===0)return '3\u03c3 limits';
  if(n.indexOf('Satellite zone')===0)return 'satellite zone';
  if(n.indexOf('Proper motion')===0)return 'proper motion '+n.slice(14);
  if(n.indexOf('Other orbit ')===0)return 'center line, orbit '+n.slice(12);
  if(n.indexOf('Shadow path, orbit ')===0)return 'shadow path, orbit '+n.slice(19);
  if(n.indexOf('Disappearance at ')===0)return 'disappearance times (UT)';
  if(n.indexOf('Maximum at ')===0)return 'maximum, every 30 min (UT)';
  if(n.indexOf('Covered ')===0)return 'part of the Sun covered: 20, 40, 60, 80%';
  if(n.indexOf('Path limit')===0)return 'path limits';
  return n;
}
function legend(lines,title){         /* one entry per kind of line drawn, in drawing order, with its own color/dash */
  var main=lines.some(function(l){return l.name.indexOf('Body ')===0;})?String(title||'').split(' \u00b7 ')[0]:'',
      seen={},el=document.getElementById('maplgd');el.textContent='';
  lines.forEach(function(l){var t=lgdName(l.name,main);if(seen[t])return;seen[t]=1;
    var i=document.createElement('i'),d=(l.dash||'').split(' ').map(Number);
    i.style.height=(l.width>=2.5?3:2)+'px';
    i.style.background=d.length>1&&d[0]?'repeating-linear-gradient(90deg,'+l.color+' 0 '+d[0]+'px,transparent '+d[0]+'px '+(d[0]+d[1])+'px)':l.color;
    var sp=document.createElement('span');sp.className='lg';sp.appendChild(i);sp.appendChild(document.createTextNode(t));
    el.appendChild(sp);});
}
function show(key,title){
  var d=DATA[key];if(!d)return;
  dlg.querySelector('h2').textContent=title;
  if(!dlg.open)dlg.showModal();
  if(!window.L){box.innerHTML='<p style="margin:14px">The map library could not be loaded (offline?). Use the KML link instead.</p>';return;}
  if(!map){box.textContent='';                 /* only before the first map: later it would remove Leaflet's panes */
    map=L.map(box,{worldCopyJump:true});}
  var tu=d.tiles||TILES;                       /* TILES: the Earth's; an event on Mars brings its own (mixed pages) */
  if(tu!==turl){if(tlayer)tlayer.remove();
    var mz=tu.indexOf('mars')>=0?9:18;         /* zoomed in deeper than the new tiles go: out first, without animation */
    if(turl&&map.getZoom()>mz)map.setZoom(mz,{animate:false});   /* (Leaflet's own one swallowed the zoom to the observer) */
    tlayer=L.tileLayer(tu,mz===9?{maxZoom:9,attribution:'Mars: OpenPlanetaryMap (CC BY)'}:
      {maxZoom:18,attribution:'&copy; OpenStreetMap contributors'}).addTo(map);turl=tu;}
  if(layer)layer.remove();
  layer=L.featureGroup().addTo(map);
  var centre=null;obs=d.othersite?null:OBS0;   /* OBS0: the last run's site, not another site's event */
  areas=L.featureGroup().addTo(layer);
  (d.polys||[]).forEach(function(p){
    L.polygon(p.pts,{color:p.color,weight:0,fillColor:p.color,fillOpacity:p.op}).bindTooltip(p.name,{sticky:true}).addTo(areas);
  });
  d.lines.forEach(function(l){
    L.polyline(l.pts,{color:l.color,weight:l.width,dashArray:l.dash||null}).bindTooltip(l.name,{sticky:true}).addTo(layer);
    if(!centre&&l.name.indexOf('Centre')===0)centre=l.pts;
  });
  d.pins.forEach(function(p){
    if(p.name==='Observer'){obs=[p.lat,p.lon];
      L.circleMarker(obs,{radius:7,color:'#fff',weight:2,fillColor:'#e11d48',fillOpacity:1}).bindTooltip('Observer',{permanent:true,direction:'right'}).addTo(layer);}
    else L.circleMarker([p.lat,p.lon],{radius:3,color:'#15803d',weight:1,fillOpacity:1}).bindTooltip(p.name+(p.desc?' · '+p.desc:'')).addTo(layer);
  });
  legend((d.polys||[]).map(function(p){return {name:p.name,color:p.color,width:6,dash:null};}).concat(d.lines),title);
  near=(obs&&centre&&centre.length>1)?nearest(centre,obs):null;
  if(near&&!d.tiles){gm.href='__GMAPS__'+near.lat.toFixed(5)+','+near.lon.toFixed(5);gm.hidden=false;}
  else gm.hidden=true;
  setTimeout(function(){map.invalidateSize();if(d.fit==='areas')zoomAreas();else zoomObs();},0);
}
document.querySelectorAll('.mapbtn').forEach(function(b){b.addEventListener('click',function(){show(b.dataset.k,b.dataset.t);});});
document.getElementById('mapobs').addEventListener('click',zoomObs);
document.getElementById('mapall').addEventListener('click',zoomAll);
document.getElementById('mapclose').addEventListener('click',function(){dlg.close();});
dlg.addEventListener('click',function(ev){if(ev.target===dlg)dlg.close();});
})();
"""


def map_script(paths, meta):
    data = json.dumps(paths, separators=(",", ":")).replace("</", "<\\/")
    js = (MAP_JS.replace("__TILES__", json.dumps(meta["tiles"])).replace("__OBS__", json.dumps(meta["obs"]))
          .replace("__GMAPS__", U.URL_GOOGLE_MAPS_SEARCH))
    return f'<script id="pathdata" type="application/json">{data}</script><script>{js}</script>'


def esc(s):
    return html.escape(str(s), quote=True)


DIST_HEAD = {"ground": "on the ground", "plane": "in the fundamental plane"}
DIST_NOTE = {"ground": "Shadow dist is the observer's distance from the shadow centre line on the ground, across the "
                       "track: the shadow cylinder's footprint is stretched where the star is low (up to 1 / sin of "
                       "its altitude against the fundamental plane, which the chance uses; hover for both).",
             "plane": "Shadow dist is the observer's distance from the shadow centre line in the fundamental plane "
                      "(perpendicular to the star; on the ground it is up to 1 / sin of the star's altitude larger; "
                      "hover for both)."}
DISTANCE = "ground"      # the shadow distance shown: "ground" (FP.3, default) or "plane" (the observer's fundamental
                         # plane); the GUI's System tab (gui_state shadow_distance), --distance


def dist_text(e):
    """Hover of the shadow distance: which distance it is, and the other one."""
    if e.get("miss") is None:
        return ""
    if e.get("dist_kind") == "ground":
        return (f"on the ground, across the track (the stretched footprint of the shadow); {e['miss_p']:.1f} km in the "
                f"fundamental plane (x {e['g_scale']:.2f})" if e.get("g_scale") else "on the ground, across the track")
    if DISTANCE == "ground":
        return "in the fundamental plane (an older result without the ground distance)"
    return (f"in the fundamental plane (perpendicular to the star)" +
            (f"; {e['miss_p'] * e['g_scale']:.1f} km on the ground" if e.get("g_scale") else ""))


def reach_badge(e):
    """Events kept by the reach from the n-sigma limit (reach.py; outside the shadow): 'in 1σ' when the site lies
    inside that limit, else how far beyond it (still within the reach)."""
    n, d = e.get("reach_n"), e.get("reach_dist")
    if not n or d is None or (e.get("margin") is not None and e["margin"] <= 0):
        return ""
    n = int(n)
    if d <= 0:
        return (f'<span class="sub"><span class="badge near" title="the site lies {-d:.0f} km inside the path\'s '
                f'{n}-sigma limit (r + {n} sigma from the center line)">in {n}\u03c3</span></span>')
    return (f'<span class="sub" title="{d:.0f} km beyond the path\'s {n}-sigma limit, within the reach">'
            f'{d:.0f} km past {n}\u03c3</span>')


def shadow_cell(e):
    if e["miss"] is None:
        return '<td class="num" data-s="">—</td>'
    m = e["margin"]
    if m is None:
        sub = ""
    elif m <= 0:
        sub = '<span class="sub"><span class="badge in" title="inside the shadow path">inside</span></span>'
    elif m <= NEAR_KM:
        sub = (f'<span class="sub"><span class="badge near" title="{m:.1f} km outside the shadow path">'
               f'{m:.1f} km out</span></span>')
    else:
        sub = f'<span class="sub" title="{m:.1f} km outside the shadow path">{m:.1f} km out</span>'
    sub += reach_badge(e)
    tip = "; ".join(t for t in (dist_text(e), height_text(e.get("hshift"))) if t)
    tip = f' title="{esc(tip)}"' if tip else ""
    return f'<td class="num" data-s="{e["miss"]:.3f}" style="min-width:5.5em"{tip}>{e["miss"]:.1f} km{sub}</td>'


def height_text(km):
    """The site-height shift of the center line (record height_shift_km) as a sentence; '' if not known."""
    if km is None:
        return ""
    side = "A" if km >= 0 else "B"
    return (f"Your site's height moves the center line you see {abs(km):.2f} km across the track (towards limit {side}) "
            f"from the one at height 0 (the map shows both); the distance shown already includes it")



def map_cell(e):
    fav = ("" if e.get("fav") else
           f'<button class="mapbtn favbtn" type="button" hidden data-tid="{esc(e["tid"])}" data-utc="{esc(e["utc"])}" '
           f'data-key="{esc(file_id(e["tid"]))}_{e["when"]:%Y%m%dT%H%M}" data-site="{esc(e.get("site_name") or "")}" '
           f'aria-label="Favorite">☆</button> ')
    site = e.get("site") or {}                                   # favorites: each row has its own site
    ks_site = (f'data-lat="{site["lat"]}" data-lon="{site["lon"]}" data-ele="{site.get("ele") or 0}" '
               if site.get("lat") is not None and site.get("lon") is not None else "")
    names = f'data-names="{esc(e.get("sky_names") or "")}" ' if e.get("sky_names") else ""
    ks = fav + (f'<button class="mapbtn ksbtn" type="button" hidden data-ra="{e["ra"]:.7f}" data-dec="{e["dec"]:.7f}" '
          f'data-utc="{esc(e["utc"])}" data-fov="{e["fov"]:.3f}" {ks_site}{names}title="Point KStars at the star at the event '
          f'time, seen from the site (Linux, KStars running, report opened from the GUI)">KStars</button> '
          if e.get("ra") is not None and e.get("dec") is not None and not off_earth(e) else "")
    if e.get("ra") is not None and e.get("dec") is not None and not off_earth(e):     # (both stand on the Earth) shown whenever the GUI serves the page (blind try)
        ks += (f'<button class="mapbtn stbtn" type="button" hidden data-ra="{e["ra"]:.7f}" data-dec="{e["dec"]:.7f}" '
               f'data-utc="{esc(e["utc"])}" data-fov="{e["fov"]:.3f}" {ks_site}{names}title="Point Stellarium at the star at '
               f'the event time (Stellarium running with its Remote Control plugin on port 8090; report opened from '
               f'the GUI)">Stellarium</button> ')
    if not e["kml"] and not e.get("preview") and not e.get("globe"):
        return f'<td class="tools">{ks}—</td>' if ks else '<td class="tools">—</td>'
    title = f'{e["label"]} · {fmt_time(e["when"])} UT'
    out = ks
    if e.get("pkey"):
        out += f'<button class="mapbtn" type="button" data-k="{esc(e["pkey"])}" data-t="{esc(title)}">Map</button> '
    if e.get("preview"):
        out += (f'<button class="mapbtn prevbtn" type="button" data-src="{e["preview"]}" data-t="{esc(title)}" '
                f'title="Star field at the event: camera frame, target star, asteroid track">Preview</button> ')
    if e.get("globe"):
        out += (f'<button class="mapbtn prevbtn" type="button" data-src="{e["globe"]}" data-t="{esc(title)}" '
                f'data-wide="1" title="Whole-Earth view: the Earth seen from the star with the shadow path, '
                f'minute marks and the event parameters">Globe</button> ')
    if e["kml"]:
        out += f'<a href="{e["kml"]}" download title="KML for Google Earth or My Maps">KML</a>'
    return f'<td class="tools">{out}</td>'


_OWC = {}


def owc_line(e):
    """'<span class=sub><a class=owc ...>OWC IBEROC · 2 stations</a></span>' under the asteroid when the event was
    looked up in OccultWatcher Cloud (owc.py; cache owc_cache.json in the data folder = the working folder); hover
    lists the stations, the link opens the OWC event page. Empty otherwise."""
    from pysyzygos import owc
    try:
        m = os.path.getmtime(owc.CACHE)
    except OSError:
        return ""
    if _OWC.get("m") != m:
        _OWC.update(m=m, data=owc.load("."))
    hit = owc.info(e["tid"], e["utc"], _OWC["data"])
    if not hit:
        return ""
    label, tip, url = hit
    tip += "\nRight-click: look this event up in OccultWatcher again (in the GUI)"
    return (f'<span class="sub"><a class="owc" href="{esc(url)}" target="_blank" rel="noopener" '
            f'data-tid="{esc(str(e["tid"]))}" data-utc="{esc(str(e["utc"]))}" title="{esc(tip)}">{esc(label)}</a></span>')


_WX = {}


def weather_line(e):
    """'<span class="sub"><span class="wx wx-clear">🌙 12 %</span></span>' under a favorite's time: the cloud forecast
    at its site and time (weather.py; cache weather_cache.json in the data folder = the working folder, filled by the
    GUI's "Cloud forecast" button), details on hover. Empty without a forecast."""
    from pysyzygos import weather
    site = e.get("site") or {}
    try:
        m = os.path.getmtime(weather.CACHE)
    except OSError:
        return ""
    if _WX.get("m") != m:
        _WX.update(m=m, data=weather.load("."))
    w = weather.info(site.get("lat"), site.get("lon"), e["utc"], _WX["data"])
    if not w:
        return ""
    return (f'<span class="sub"><span class="wx wx-{weather.level(w["total"])}" title="{esc(weather.text(w, site.get("tz")))}">'
            f'{esc(weather.short(w))}</span></span>')


def sbdb_id(tid):
    """The JPL SBDB lookup of a target: the system's number for a binary's body ('617+S1' -> '617')."""
    from pysyzygos import components
    return components.system(tid)


def shape_mark(e):
    """'<sup class=shp>3D</sup>' after the asteroid when a shape model can be drawn (shapemodels.py: a source switched
    on in the System tab holds or can fetch one); a click opens the shape at the event with the site's chord
    (shapeview.py, made by the GUI: /api/shape.svg; over http only, MOONVIEW_JS).

    e: dict, the event (build_event: tid, utc, site_name, label; fav with the favorite's key)
    Returns: str (HTML), empty without a model or for planets, moons and the Moon list
    """
    tid = str(e.get("tid") or "")
    if e.get("body") or not tid.split("+")[0].isdigit():
        return ""
    try:
        from pysyzygos import shapemodels
        if not shapemodels.has_model(".", tid):
            return ""
    except Exception:
        return ""
    q = dict(tid=tid, utc=str(e.get("utc") or ""), site=str(e.get("site_name") or ""))
    if isinstance(e.get("fav"), dict) and e["fav"].get("key"):
        q["key"] = e["fav"]["key"]
    tip = "Click: the asteroid's shape model at this event, with your site's chord (System tab: Shape models)"
    return (f'<sup class="shp" data-moonsrc="/api/shape.svg?{esc(urllib.parse.urlencode(q))}" '
            f'data-t="{esc(str(e.get("label") or tid) + " · shape at the event")}" title="{esc(tip)}">3D</sup>')


def binary_mark(tid, e=None):
    """'<sup class=bin>+moon</sup>' after the asteroid when it has known satellites (binaries.py), with details on
    hover; empty otherwise. A Gaia DR4 candidate carries what Gaia tells ('+moon? orbit' / 'size' / 'wobble'; a known
    moon Gaia also modeled: '+moon DR4 orbit' / 'DR4 size'); with a
    model (orbit or size) and the event e given, a click opens the moon picture (moonview.py, made by the GUI:
    /api/moonview.svg; over http only, MOONVIEW_JS).

    tid: str, the target id
    e: dict or None, the event (build_event: tid, utc, site_name, label; fav with the favorite's key)
    Returns: str (HTML)
    """
    from pysyzygos import binaries, components, moonpos
    live = False                                          # placed at a click (JPL's bodies, Occult's elements)

    def link(placed, label):
        q = dict(tid=str(tid), utc=str(e.get("utc") or ""), site=str(e.get("site_name") or ""))
        if isinstance(e.get("fav"), dict) and e["fav"].get("key"):
            q["key"] = e["fav"]["key"]
        return (f' data-moonsrc="/api/moonview.svg?{esc(urllib.parse.urlencode(q))}" '
                f'data-t="{esc(str(e.get("label") or tid) + label)}"')
    if components.is_component(tid):                     # a body searched on its own: say which; its system at a click
        live = e is not None and moonpos.live_source(tid) is not None
        if not live:
            return part_badge(tid)
        tip = "Click: where the system's bodies are at this event (JPL's ephemeris of each body)"
        return part_badge(tid) + f'<sup class="bin"{link(True, " · the system at the event")} title="{esc(tip)}">system</sup>'
    tag = binaries.short(tid)
    if not tag:
        return ""
    live = e is not None and moonpos.live_source(tid) is not None
    note = ("\nThe prediction follows JPL's orbit of the system, a point between the bodies; each body's own path "
            "and timing: star the event, then Favorites, 'Predict each body (binary)'") if tag != "+moon?" else ""
    kind = binaries.dr4_kind(binaries.dr4_strong(tid))
    head, extra, data = "", "", ""
    if kind:
        head = binaries.DR4_KINDS[kind] + "\n"
        if tag == "+moon?" and not binaries.lookup(tid):
            extra = f' <span class="bink">{kind}</span>'
        elif kind in ("orbit", "size"):                   # a known moon that Gaia DR4 modeled too: say so
            extra = f' <span class="bink">DR4 {kind}</span>'
    placed = e is not None and ((isinstance(e.get("fav"), dict) and bool(e["fav"].get("moons"))) or live)
    if e is not None and (kind in ("orbit", "size") or placed):
        data = link(placed, " · moons at the event" if placed else " · possible moon (Gaia DR4)")
        note += ("\nClick: the moons at the event (where they are on their orbits)" if placed else
                 "\nClick: the moon's orbit on the fundamental plane and from above its pole")
    return f'<sup class="bin"{data} title="{esc(head + binaries.text(tid) + note)}">{esc(tag)}{extra}</sup>'


def companion_mark(e):
    """' <span class=cmp>other body, misses by 402 km</span>' on a binary body's row that is listed only because
    another body of the system covers the site on the same star (search companion_pass); '' otherwise.

    e: dict, the event (build_event: rec with companion_of, margin_km; tid)
    Returns: str (HTML)
    """
    rec = e.get("rec") or {}
    other = str(rec.get("companion_of") or "").strip()
    if not other:
        return ""
    from pysyzygos import components
    margin = e.get("margin")                                      # the distance shown (ground or plane: DISTANCE)
    if margin is None:
        try:
            margin = float(rec.get("margin_km"))
        except (TypeError, ValueError):
            margin = float("nan")
    miss = f"misses your site by {margin:.0f} km" if margin == margin and margin > 0 else "also covers your site"
    kind = components.kind_of(other) or "body"
    tip = (f"Listed because the system's {kind} ({other}) covers your site on the same star; this body {miss}. "
           f"The map shows both bodies' paths.")
    return f' <span class="cmp" title="{esc(tip)}">other body, {esc(miss)}</span>'


def double_mark(e):
    """' <span class=dbl>⚠ 0.82</span>' after the drop when a close or double star is known (doubles.py): the drop
    with the neighbours' light, details on hover; empty otherwise."""
    if not e.get("dhint"):
        return ""
    val = f" {e['drop_blend']:.2f}" if e.get("drop_blend") is not None else ""
    return f' <span class="dbl" title="{esc(e["dhint"])}">\u26a0{val}</span>'


def star_flag_tip(flag):
    """Hover text of a supplement star's flag (gaia_local supplement: RUWE >= 1.4 or a 2-parameter source)."""
    if flag.startswith("RUWE"):
        return (f"Gaia {flag} (>= 1.4): the star's astrometry fits a single star poorly, often an unresolved double; its "
                f"position, and so the shadow path, is less certain than usual. From the high-RUWE supplement of the "
                f"local catalog.")
    if "pm " in flag:                                            # a proper motion from another catalog
        src = flag.split("pm ", 1)[1]
        how = ("from UCAC4's measured position (around 1998) to Gaia's (2016)" if "epoch" in src else f"from {src}")
        return (f"Gaia 2-parameter source: Gaia measured its position only, no parallax or proper motion. Its proper "
                f"motion here is {how}, less precise than Gaia's (sources and the choice: ABOUT.md 2.4.1), so the "
                f"shadow path is less certain than usual.")
    return ("Gaia 2-parameter source: position only, no parallax or proper motion, and none found in UCAC5 or UCAC4; "
            "its position at the event date is off by its unknown motion since 2016 (typically 0.05-0.2\"), so the "
            "shadow path is less certain.")


def star_noted(e):
    """The star's own uncertainty (km, 1 sigma) when it is more than half the asteroid's radius but not more than the
    radius (the amber tier below star_uncertain's red); else None."""
    s, r = e.get("star_sigma"), e.get("rad")
    return s if s is not None and r and 0.5 * r < s <= max(r, 1.0) else None


def star_uncertain(e):
    """The star's own position uncertainty (km, 1 sigma, across the path) when it matters: larger than the asteroid's
    radius (then it decides whether the shadow reaches the site at all); else None."""
    s, r = e.get("star_sigma"), e.get("rad")
    return s if s is not None and s > max(r or 0.0, 1.0) else None


from pysyzygos.constants import TWILIGHT_SUN_ALT   # (constants.py)


def twilight_text(sun_alt):
    """'☼ -8°' when the Sun is above TWILIGHT_SUN_ALT at the event (twilight; the star must be bright enough to
    see), else ''. sun_alt: degrees or None."""
    if sun_alt is None or sun_alt <= TWILIGHT_SUN_ALT:
        return ""
    return f"\u263c {sun_alt:.0f}\u00b0".replace("-", "\u2212")


def twilight_mark(e):
    """twilight_text as a small HTML mark after the star magnitude, with a hover text."""
    t = twilight_text(e.get("sun"))
    if not t:
        return ""
    kind = "civil twilight" if e["sun"] > -6 else "nautical twilight"
    tip = (f"Twilight: the Sun is {e['sun']:.1f} deg high at the site at the event ({kind}). Only bright enough stars "
           f"can be seen against the sky; check your camera's limit in twilight.")
    return f' <span class="twi" title="{esc(tip)}">{t}</span>'


def orbit_alt_info(r):
    """The other orbit's comparison of a record (search: pathsigma.compare_orbits), or None (none, older records).

    r: dict, the event record (orbit_alt, orbit_alt_across_km, orbit_alt_dt_s, orbit_alt_sigma_km, orbit_alt_sigma_s,
        orbit_alt_flag, ground_scale)
    Returns: dict(label, across_km (on the ground with DISTANCE 'ground'), dt_s, sigma_km, sigma_s, off bool, where
        'on the ground' | 'in the fundamental plane') or None
    """
    label = str(r.get("orbit_alt") or "").replace("nan", "").strip()
    dt, acr = num(r.get("orbit_alt_dt_s")), num(r.get("orbit_alt_across_km"))
    if not label or dt is None or acr is None:
        return None
    g = num(r.get("ground_scale")) if DISTANCE == "ground" else None
    k = g if g and math.isfinite(g) else 1.0
    sk = num(r.get("orbit_alt_sigma_km"))
    return dict(label=label, across_km=abs(acr) * k, dt_s=dt, sigma_km=None if sk is None or not math.isfinite(sk) else sk * k,
                sigma_s=num(r.get("orbit_alt_sigma_s")), off=str(r.get("orbit_alt_flag") or "") == "disagree",
                where="on the ground" if k != 1.0 else "in the fundamental plane")


def orbit_alt_text(a):
    """'The other orbit (NIMAv7) puts the event 9.6 s later and its path 4.1 km apart on the ground (together 1 sigma:
    3.2 s, 40 km): the orbits agree.' '' without a comparison."""
    if not a:
        return ""
    when = f"{abs(a['dt_s']):.1f} s {'later' if a['dt_s'] > 0 else 'earlier'}" if abs(a["dt_s"]) >= 0.05 else "at the same time"
    sig = ""
    if a.get("sigma_km") is not None and a.get("sigma_s") is not None and math.isfinite(a["sigma_s"]):
        sig = f" (both orbits' 1 sigma together: {a['sigma_s']:.1f} s, {a['sigma_km']:.1f} km)"
    return (f"The other orbit ({a['label']}) puts the event {when} and its path {a['across_km']:.1f} km apart "
            f"{a['where']}{sig}: " + ("the orbits disagree." if a["off"] else "the orbits agree within their uncertainties."))


def orbit_alt_mark(e):
    """In the event time cell: a note when the other orbit's event lies ORBIT_ALT_NOTE_S or more apart in time, red
    when the orbits disagree; the hover says how to widen the recording window. '' otherwise."""
    from pysyzygos.constants import ORBIT_ALT_NOTE_S
    a = e.get("orbit_alt")
    if not a or (abs(a["dt_s"]) < ORBIT_ALT_NOTE_S and not a["off"]):
        return ""
    side = "end it" if a["dt_s"] > 0 else "start it"
    tip = (orbit_alt_text(a) + f" Recording window: {side} {abs(a['dt_s']):.0f} s "
           + ("later" if a["dt_s"] > 0 else "earlier") + " than for this prediction alone to cover both orbits.")
    sign, cls = ("+" if a["dt_s"] > 0 else "\u2212"), ("swarn" if a["off"] else "swarn2")
    return f' <span class="{cls}" title="{esc(tip)}">orbits {sign}{abs(a["dt_s"]):.0f} s</span>'


def pm_check_mark(e):
    """After the star magnitude: an amber 'pm ?' note when the star's proper-motion check (pmcheck: the other catalogs'
    estimates on VizieR, for a 2-parameter star) was not done in that run; '' otherwise."""
    why = e.get("pm_check") or ""
    if not why:
        return ""
    tip = (f"Proper-motion check {why}: this 2-parameter star's motion was not compared with the other catalogs "
           f"(UCAC5, UCAC4), so its uncertainty is the catalog's quoted one and may be too small; the path may lie "
           f"farther off than drawn. Search again later (or check the event on OWC) before observing.")
    return f' <span class="swarn2" title="{esc(tip)}">pm ?</span>'


def star_mark(e):
    """After the star magnitude: a red '⚠ star ±150 km' when the star's position is too uncertain for this path
    (2-parameter star without a proper motion, ...), else the small '⚑ RUWE 1.65' for a supplement star; empty for a
    main-catalog star. Plus pm_check_mark when the proper-motion check was not done."""
    return _star_mark(e) + release_mark(e) + pm_check_mark(e) + twin_mark(e) + star_info_mark(e) + exo_mark(e)


def exo_mark(e):
    """'planet?' (a Gaia DR4 exoplanet candidate host) or 'planet' (confirmed or a known planetary system) after the
    star's magnitude (exohosts.py); '' otherwise."""
    t = e.get("exo") or ""
    if not t:
        return ""
    tip = ((e.get("exo_text") or "Gaia DR4 exoplanet host") + ". A note only: the prediction is unchanged. A star "
           "with an astrometric orbit wobbles (its light center moves by up to a few mas).")
    return f' <span class="sexo" title="{esc(tip)}">{esc(t)}</span>'


def twin_mark(e):
    """After the star magnitude: an amber 'twin?' when the DR4 star is probably a duplicate detection of a companion
    (starcat_dr4.twin_of: RUWE >= 100 and a plausible entry of nearly the same brightness within 1"); '' otherwise."""
    t = e.get("twin") or ""
    if not t:
        return ""
    tip = (f"Gaia DR4: {t}. DR4 lists some companions of bright stars twice; this entry's astrometry (RUWE, proper "
           f"motion) is not to be trusted, its partner's is. The companion itself is real: the event may still be "
           f"worth observing, but expect the path where the partner's position puts it (search with a DR3 catalog "
           f"or check the partner).")
    return f' <span class="swarn2" title="{esc(tip)}">twin?</span>'


def big_star_mark(e):
    """'star 43 km' after the magnitude of a giant whose own disk matters at the asteroid's distance (star_diam_km)."""
    d, r = num((e.get("rec") or {}).get("star_diam_km")), e.get("rad")
    if d is None or not r or d < 0.1 * 2 * r:
        return ""
    tip = (f"The star is a disk of {d:.0f} km at the asteroid's distance (asteroid {2 * r:.0f} km): it fades instead of "
           f"switching off, and the drop and duration shown (for a point) are too large")
    return f' <span class="swarn2" title="{esc(tip)}">star {d:.0f} km</span>'


def release_mark(e):
    """' DR4' after the magnitude when the star comes from a Gaia DR4 catalog (DR3, the default, is not marked): the
    same event computed with both catalogs shows as two rows."""
    rel = str(e.get("star_release") or "Gaia DR3")
    if not rel.startswith("Gaia"):
        return big_star_mark(e)
    if rel == "Gaia DR3":
        return ""
    return (f' <span class="srel" title="star from a {esc(rel)} catalog (experimental): its own id, position and '
            f'proper motion">{esc(rel.replace("Gaia ", ""))}</span>')


def star_info_mark(e):
    """'WDS 1.2″' (a known pair; the closest separation) and 'var 0.8' (a known variable; its amplitude) after the
    star's magnitude, the catalog lines on hover (starinfo.py); empty when neither is known."""
    out = ""
    src = f" (look-up: {e['sinfo']})" if e.get("sinfo") else ""
    if e.get("wds"):
        s = e.get("wds_sep")
        sep = "" if s is None else (" <0.1\u2033" if s < 0.05 else f" {s:.1f}\u2033")
        tip = ("Washington Double Star Catalog: " + e["wds"].replace("; ", "\n") + src +
               "\nA companion within a few arcsec shares the star image: the drop is smaller, and a step may show.")
        out += f' <span class="swds" title="{esc(tip)}">WDS{sep}</span>'
    if e.get("var"):
        a = e.get("var_amp")
        tip = ("AAVSO Variable Star Index: " + e["var"].replace("; ", "\n") + src +
               "\nThe star's brightness changes: the magnitude and the expected drop may differ on the night.")
        out += f' <span class="svar" title="{esc(tip)}">var{"" if a is None else f" {a:.1f}"}</span>'
    return out


def _star_mark(e):
    f = e.get("sflag") or ""
    if not f:
        return ""
    s = star_uncertain(e)
    alts = (e.get("pm_alts") or "").strip()
    more = (f" Proper-motion estimates (VizieR; their spread sets this uncertainty): {alts}." if alts else "")
    tip = star_flag_tip(f) + (f" The star's position at the event date is uncertain by about {s:.0f} km (1 sigma) "
                              f"across the path, more than the asteroid's radius: this event may well not be "
                              f"observable here; check other predictions (OWC) before observing." if s else "") + more
    if s:
        return f' <span class="swarn" title="{esc(tip)}">\u26a0 star \u00b1{s:.0f} km</span>'
    h = star_noted(e)                                             # half the radius .. the radius: worth a look
    if h:
        tip += (f" The star's position is uncertain by about {h:.0f} km (1 sigma), more than half the asteroid's "
                f"radius: the path may lie noticeably off.")
        return f' <span class="swarn2" title="{esc(tip)}">star \u00b1{h:.0f} km</span>'
    return f' <span class="sflag" title="{esc(tip)}">\u2691 {esc(f)}</span>'


def contact_text(utc):
    """'2026-10-11T02:19:37.48' -> '02:19:37.5'; '' -> '—'."""
    if not utc:
        return "\u2014"
    t = parse_utc(utc)
    return f"{t:%H:%M:}{t.second + t.microsecond / 1e6:04.1f}"


def html_row_body(e):
    """A row of the planets & moons layout: D, closest approach and R at the site, duration, star, sky, chance."""
    s = lambda v, nd=3: "" if v is None else f"{v:.{nd}f}"
    moon = e["moon"]
    moon_tip = esc(f"Moon {moon['alt']:.0f}\u00b0 above horizon, {moon['illum']:.0f}% lit") if moon and moon["illum"] is not None else ""
    alt_tip = esc(f"azimuth {e['az']:.0f}\u00b0" if e["az"] is not None else "")
    dur = e.get("contact_dur")
    dur_txt = "\u2014" if not dur else (f"{dur / 60:.1f} min" if dur >= 120 else f"{dur:.1f} s")
    tip = esc(f"{e.get('full') or e['label']} \u00b7 radius {e['rad']:.0f} km, {size_source_text(e['size_src'])}"
              if e["rad"] else (e.get("full") or ""))
    d_ts = parse_utc(e["d_utc"]).timestamp() if e.get("d_utc") else ""
    return (
        f'<tr{filter_attrs(e)}><td class="ast" data-s="{esc(e["tid"])}" title="{tip}">{esc(e["label"])} '
        f'<span class="badge kind">{esc(e["kind"] or "body")}</span></td>'
        f'<td data-s="{d_ts}" title="{esc(e.get("d_utc") or "outside the shadow: no contact")} UTC">'
        f'{esc(e["when"].strftime("%Y-%b-%d"))} {contact_text(e.get("d_utc"))}</td>'
        f'<td data-s="{e["when"].timestamp():.3f}" title="{esc(e["utc"])} UTC (closest approach to the observer)">'
        f'{esc(contact_text(e["utc"]))}</td>'
        f'<td title="{esc(e.get("r_utc") or "")} UTC">{contact_text(e.get("r_utc"))}</td>'
        f'<td class="num" data-s="{s(dur)}">{dur_txt}</td>'
        f'<td class="num mag" data-s="{s(e["mag"])}">{fmt(e["mag"])}{star_mark(e)}{twilight_mark(e)}</td>'
        f'{alt_cell(e, alt_tip)}'
        + moon_cell(e, moon, moon_tip) +
        f"{shadow_cell(e)}" + chance_cell(e) + f"{map_cell(e)}</tr>")


def html_row_moon(e):
    """A row of the Moon layout (lunar.py): star, D and R at the site (time, limb, position and cusp angle; greyed
    when it cannot be observed), duration, altitude, Sun, illumination."""
    r = e["rec"]
    s = lambda v, nd=3: "" if v is None else f"{v:.{nd}f}"
    site_nm = str(r.get("site_name") or "").strip()
    body = str(r.get("body") or "").strip()                   # a planet or one of its moons (moonbodies.py)

    def second(p):
        """The disk's other contact: after C1 its C2 (hidden), before C4 its C3 (first light); '' for a star."""
        if not body:
            return "", ""
        k2, mid = ("c2", "mid_d") if p == "D" else ("c3", "mid_r")
        t2, tm = str(r.get(f"{k2}_utc") or "").strip(), str(r.get(f"{mid}_utc") or "").strip()
        cov = num(r.get("body_coverage"))
        part = f"partial, {100 * cov:.0f}% covered at most" if cov is not None else "partial"
        why = str(r.get(f"{p.lower()}_hidden") or "").strip()
        first = "C1 (first touch)" if p == "D" else "C4 (last touch)"
        tip = (f"{first}; " + (f"{'C2 (fully hidden)' if p == 'D' else 'C3 (first light)'} {t2[11:]} UTC" if t2 else part)
               + (f"; the disk's center at the limb {tm[11:]} UTC" if tm else "") + f"; disk "
               f"{fmt(num(r.get('body_diam_arcsec')), 1)}″; "
               + (f"on the {r.get('limb_profile')} limb profile" + (f" (smooth limb: C1 {str(r.get('c1_smooth_utc'))[11:22]})"
                  if r.get("c1_smooth_utc") else "") if str(r.get("limb_profile") or "").strip() else "smooth limb (a few seconds)")
               + (f"; not seen: {why}" if why else "") + ". ")
        return tip, f"{k2.upper()} {contact_text(t2)}" if t2 else part

    def contact(p):
        k = p.lower()
        utc = (r.get(f"{k}_utc") or "").strip()
        if not utc:
            return '<td>—</td>'
        vis = str(r.get(f"{k}_visible")).lower() == "true"
        limb = {"D": "dark", "B": "bright"}.get(str(r.get(f"{k}_limb") or "").strip(), "")
        pa, ca, cusp = num(r.get(f"{k}_pa")), num(r.get(f"{k}_ca")), str(r.get(f"{k}_cusp") or "").strip()
        alt, sun, vn = num(r.get(f"{k}_alt")), num(r.get(f"{k}_sun_alt")), num(r.get(f"{k}_vn_kms"))
        tip = (f"{'Disappearance' if p == 'D' else 'Reappearance'} {utc} UTC at the {limb} limb, position angle "
               f"{fmt(pa, 1)}°, cusp angle {'' if ca is None else f'{ca:+.0f}'}°{cusp}; Moon {fmt(alt, 0)}° "
               f"up, Sun {fmt(sun, 0)}°; the limb moves {fmt(None if vn is None else abs(vn), 2)} km/s across "
               f"the star" + ("" if num(r.get(f"{k}_limb_h_km")) is None else
                             f"; limb {num(r.get(f'{k}_limb_h_km')):+.2f} km (LOLA, above 1737.4 km)") + ("" if vis else " — not observable with the limits (Moon low, daylight, or the star "
                                            "too faint for a bright limb)"))
        ca_t = "" if ca is None else f"{ca:+.0f}{cusp}"
        tip2, text2 = second(p)
        tip = tip2 + (tip.replace("across the star", f"across {r.get('star_name')}") if body else tip)
        return (f'<td data-s="{parse_utc(utc).timestamp():.2f}" title="{esc(tip)}"'
                + ('' if vis else ' class="muted"') + f'>{("C1 " if p == "D" else "C4 ") if body else ""}{contact_text(utc)} '
                f'<span class="badge kind">{esc(limb or "?")}</span> <span class="sub">PA {fmt(pa, 0)} CA {ca_t}'
                + (f'<br>{esc(text2)}' if text2 else '') + '</span></td>')

    sun = body == "S:Sun"                                     # a solar eclipse (eclipse.py)
    cov, seen = num(r.get("body_coverage")), num(r.get("eclipse_seen"))
    if sun:
        def contact(p):
            k, first, k2 = p.lower(), "C1" if p == "D" else "C4", "c2" if p == "D" else "c3"
            t, t2 = str(r.get(f"{k}_utc") or ""), str(r.get(f"{k2}_utc") or "").strip()
            alt, central = num(r.get(f"{k}_alt")), "totality" if r.get("body_event") == "total" else "annularity"
            tip = (f"{first}: the eclipse {'begins' if p == 'D' else 'ends'} {t} UTC, Sun {fmt(alt, 0)}° up"
                   + ("" if (alt or 0) > 0 else " (below the horizon)") + f"; on the Sun's edge at P {fmt(num(r.get(k + '_pa')), 0)}° "
                   f"(from north through east), V {fmt(num(r.get(k + '_v')), 0)}° (from the top)"
                   + (f"; {k2.upper()}, {central} {'begins' if p == 'D' else 'ends'} {t2} UTC" if t2 else ""))
            return (f'<td data-s="{parse_utc(t).timestamp():.2f}" title="{esc(tip)}"'
                    + ("" if (alt or 0) > 0 else ' class="muted"') + f'>{first} {contact_text(t)} <span class="sub">P '
                    f'{fmt(num(r.get(k + "_pa")), 0)}° V {fmt(num(r.get(k + "_v")), 0)}°'
                    + (f'<br>{k2.upper()} {contact_text(t2)}' if t2 else '') + '</span></td>')

    transit = str(r.get("kind") or "") == "transit"           # Mercury or Venus on the Sun (transit.py)
    on_mars = str(r.get("site_body") or "") == "mars"         # Phobos or Deimos from a site on Mars (mars.py)
    if transit and on_mars:
        def contact(p):                                        # Mars time only (LMST at the site)
            k, first, k2 = p.lower(), "C1" if p == "D" else "C4", "c2" if p == "D" else "c3"
            t = str(r.get(f"mars_{first.lower()}_lmst") or "").strip()
            t2 = str(r.get(f"mars_{k2}_lmst") or "").strip()
            alt = num(r.get(f"{k}_alt"))
            tip = (f"{first}: the transit {'begins' if p == 'D' else 'ends'} at {t} local mean solar time (LMST) at the "
                   f"site, Sun {fmt(alt, 0)}° up; on the Sun's edge at P {fmt(num(r.get(k + '_pa')), 0)}° (from Mars' "
                   f"north through east), V {fmt(num(r.get(k + '_v')), 0)}° (from the top)"
                   + (f"; {k2.upper()} {t2} LMST" if t2 else ""))
            return (f'<td data-s="{parse_utc(r.get(f"{k}_utc")).timestamp():.2f}" title="{esc(tip)}"'
                    + ("" if (alt or 0) > 0 else ' class="muted"') + f'>{first} {esc(t)} <span class="sub">LMST · P '
                    f'{fmt(num(r.get(k + "_pa")), 0)}° V {fmt(num(r.get(k + "_v")), 0)}°'
                    + (f'<br>{k2.upper()} {esc(t2)}' if t2 else '') + '</span></td>')
        sun = False
    elif transit:
        def contact(p):
            k, first, k2 = p.lower(), "C1" if p == "D" else "C4", "c2" if p == "D" else "c3"
            t, t2 = str(r.get(f"{k}_utc") or ""), str(r.get(f"{k2}_utc") or "").strip()
            alt = num(r.get(f"{k}_alt"))
            g = str(r.get(f"geo_{k2[:1]}{'1' if p == 'D' else '4'}_utc") or "").strip()
            tip = (f"{first}: the transit {'begins' if p == 'D' else 'ends'} {t} UTC at the site, Sun {fmt(alt, 0)}° up"
                   + ("" if (alt or 0) > 0 else " (below the horizon)") + f"; on the Sun's edge at P {fmt(num(r.get(k + '_pa')), 0)}° "
                   f"(from north through east), V {fmt(num(r.get(k + '_v')), 0)}° (from the top)"
                   + (f"; {k2.upper()} {t2} UTC" if t2 else "") + (f"; geocentric {first} {g} UTC (published tables)" if g else ""))
            return (f'<td data-s="{parse_utc(t).timestamp():.2f}" title="{esc(tip)}"'
                    + ("" if (alt or 0) > 0 else ' class="muted"') + f'>{first} {contact_text(t)} <span class="sub">P '
                    f'{fmt(num(r.get(k + "_pa")), 0)}° V {fmt(num(r.get(k + "_v")), 0)}°'
                    + (f'<br>{k2.upper()} {contact_text(t2)}' if t2 else '') + '</span></td>')
        sun = False

    lecl = body == "L:Eclipse"                                # the Moon in the Earth's shadow (lunareclipse.py)
    if lecl:
        def contact(p):
            k, first, k2 = p.lower(), "P1" if p == "D" else "P4", "u1" if p == "D" else "u4"
            t, t2 = str(r.get(f"{k}_utc") or ""), str(r.get(f"lecl_{k2}_utc") or "").strip()
            alt, alt2 = num(r.get(f"{k}_alt")), num(r.get(f"lecl_{k2}_alt"))
            tip = (f"{first}: the Moon {'enters' if p == 'D' else 'leaves'} the Earth's penumbra {t} UTC, Moon {fmt(alt, 0)}° "
                   f"up" + ("" if (alt or 0) > 0 else " (below the horizon)")
                   + (f"; {k2.upper()}: {'enters' if p == 'D' else 'leaves'} the umbra {t2} UTC, Moon {fmt(alt2, 0)}° up"
                      if t2 else "") + ". The same moment everywhere the Moon is up")
            return (f'<td data-s="{parse_utc(t).timestamp():.2f}" title="{esc(tip)}"'
                    + ("" if (alt or 0) > 0 else ' class="muted"') + f'>{first} {contact_text(t)}'
                    + (f'<br><span class="sub{"" if (alt2 or 0) > 0 else " muted"}">{k2.upper()} {contact_text(t2)}</span>'
                       if t2 else '') + '</td>')

    graze_only = str(r.get("graze_only")).lower() == "true"
    if graze_only:                                            # a graze line within reach (the star not covered here)
        gd, gdir, gsd = num(r.get("graze_line_dist_km")), str(r.get("graze_line_dir") or ""), str(r.get("graze_line_side") or "")
        glat, glon = num(r.get("graze_line_lat")), num(r.get("graze_line_lon"))
        limb_g = {"D": "dark", "B": "bright"}.get(str(r.get("d_limb") or "").strip(), "")
        where = (f"{abs(glat):.4f}°{'N' if glat >= 0 else 'S'} {abs(glon):.4f}°{'E' if glon >= 0 else 'W'}"
                 if glat is not None and glon is not None else "")
        gtip = (f"Grazing occultation: the {'northern' if gsd == 'N' else 'southern'} limit line passes "
                f"{fmt(gd, 1)} km {gdir} of the site (nearest point {where}, {r.get('best_utc', '')[:19]} UTC, at the "
                f"site's height, smooth limb as IOTA's lines); the star is not covered at the site itself. "
                f"Graze… : the diagram across the line")
        ca_g = num(r.get("d_ca"))
        ca_t = ("" if ca_g is None else f"{ca_g:+.0f}") + str(r.get("d_cusp") or "")
        muted = "" if str(r.get("d_visible")).lower() == "true" else ' class="muted"'
        cell_d = (f'<td data-s="{e["when"].timestamp():.2f}" title="{esc(gtip)}"{muted}>{contact_text(r.get("best_utc"))} '
                  f'<span class="badge kind">graze {esc(limb_g)}</span> <span class="sub">{fmt(gd, 1)} km {esc(gdir)} · '
                  f'{esc(gsd)} limit</span></td>')
        cell_r = (f'<td title="{esc(gtip)}"><span class="sub">{esc(where)}<br>PA {fmt(num(r.get("d_pa")), 0)} '
                  f'CA {esc(ca_t)}</span></td>')
        contact = lambda p: cell_d if p == "D" else cell_r
    name = str(r.get("star_name") or "").strip() or e.get("star_name") or e.get("star") or "?"
    src = str(r.get("star_source") or "").strip()
    sig = num(r.get("star_sigma_mas"))
    tip = (f"{name}; position from {src or 'Gaia'}" + (f", ±{sig:.0f} mas at the event" if sig else "")
           + (f"; {e['star_tip']}" if e.get("star_tip") else ""))
    illum, wax = num(r.get("moon_illum_pct")), str(r.get("moon_waxing")).lower() == "true"
    mission_sol = str(r.get("mars_sol") or "").strip() if on_mars else ""
    mission_sol = "" if mission_sol in ("None", "nan") else mission_sol
    dur = e.get("contact_dur")
    d_ts = parse_utc(r["d_utc"]).timestamp() if r.get("d_utc") else e["when"].timestamp()
    tools = map_cell(dict(e, fav=True, label="Solar eclipse" if sun else f"Transit of {name}" if transit else
                          "Lunar eclipse" if lecl else f"Moon · {name}"))                       # (favorites for Moon events: later)
    pbtn = ""
    for ph in ("D", "R"):                                     # the contact previews (moonpreview.py)
        pv = str(r.get(f"{ph.lower()}_preview") or "").strip()
        if pv and lecl:
            pbtn += (f'<button class="mapbtn prevbtn" type="button" data-src="{urllib.parse.quote(pv.replace(os.sep, "/"))}" '
                     f'data-wide="1" data-t="{esc("Lunar eclipse · " + (r.get("max_utc") or "")[:10] + " · " + site_nm)}" '
                     f'title="The Earth\'s shadow and the Moon at each contact">Shadow</button> ')
        elif pv and transit:
            pbtn += (f'<button class="mapbtn prevbtn" type="button" data-src="{urllib.parse.quote(pv.replace(os.sep, "/"))}" '
                     f'data-wide="1" data-t="{esc("Transit of " + name + " · " + (r.get("max_utc") or "")[:10] + " · " + site_nm)}" '
                     f'title="The path across the Sun with the contacts">Track</button> ')
        elif pv and sun:
            pbtn += (f'<button class="mapbtn prevbtn" type="button" data-src="{urllib.parse.quote(pv.replace(os.sep, "/"))}" '
                     f'data-wide="1" data-t="{esc("Solar eclipse · " + (r.get("max_utc") or "")[:10] + " · " + site_nm)}" '
                     f'title="The Sun at each contact and at the maximum, the covered part over time">Phases</button> ')
        elif pv:
            pv_url = urllib.parse.quote(pv.replace(os.sep, "/"))     # (not `src`: that is the star's source)
            pbtn += (f'<button class="mapbtn prevbtn" type="button" data-src="{pv_url}" '
                     f'data-t="{esc(name + " · " + ph + " " + (r.get(ph.lower() + "_utc") or "")[:22])}" '
                     f'title="{"Disappearance" if ph == "D" else "Reappearance"}: the sky and the limb at the contact, '
                     f'with a magnifier of the limb at true scale">{ph}</button> ')
    ref_utc = str(r.get("d_utc") or r.get("best_utc") or "").strip()
    earth = str(r.get("scope") or "") == "earth"              # anywhere on Earth: no on-request tools (they need a site)
    if not e.get("pkey") and ref_utc and not transit and not lecl and not earth:   # no map yet: made on request (GUI only: MOONMAP_JS)
        pbtn += (f'<button class="mkmap" type="button" hidden data-api="map" data-star="{esc(name)}" data-site="{esc(site_nm)}" '
                 f'data-d="{esc(ref_utc)}" title="Make the world visibility map of this event (about 5 s), then '
                 f'open it">Map…</button> ')
    gsvg = str(r.get("graze_svg") or "").strip()
    gsite = str(r.get("site_name") or "").strip()
    if gsvg:                                                  # the graze diagram and its lines on the map
        pbtn += (f'<button class="mapbtn prevbtn" type="button" data-src="{urllib.parse.quote(gsvg.replace(os.sep, "/"))}" '
                 f'data-wide="1" data-t="{esc(name + " · graze" + (" from " + gsite if gsite else ""))}" title="The graze: the star hidden behind the '
                 f'limb\'s mountains, seen from places across the limit line">Graze</button> ')
        if e.get("gkey"):
            pbtn += (f'<button class="mapbtn" type="button" data-k="{esc(e["gkey"])}" data-t="{esc(name + " · graze" + (" from " + gsite if gsite else ""))}" '
                     f'title="The graze limit lines near the site">Graze map</button> ')
    elif ref_utc and not body and not earth and (str(r.get("graze")).lower() == "true" or (num(r.get("limb_dist_km")) or 99) < 20.0):
        pbtn += (f'<button class="mkmap" type="button" hidden data-api="graze" data-star="{esc(name)}" data-site="{esc(site_nm)}" '
                 f'data-d="{esc(ref_utc)}" title="Analyse the graze near the site: the limit lines and who sees '
                 f'which disappearances and reappearances across them (about 20 s)">Graze…</button> ')
    bsvg = str(r.get("beads_svg") or "").strip()
    if sun and bsvg:                                          # Baily's beads (beads.py), made on request
        try:                                                  # (the file's time in the link: a rebuilt picture is not cached)
            ver = f"?m={int(os.path.getmtime(bsvg))}"
        except OSError:
            ver = ""
        beads_t = "Baily's beads · " + (r.get("max_utc") or "")[:10] + " · " + site_nm   # (3.11: no backslash in {})
        pbtn += (f'<button class="mapbtn prevbtn" type="button" data-src="{urllib.parse.quote(bsvg.replace(os.sep, "/"))}{ver}" '
                 f'data-wide="1" data-t="{esc(beads_t)}" '
                 f'title="Simulated frames around C2 and C3 on the real lunar limb, exposure suggestions">Beads</button> '
                 f'<button class="mkmap" type="button" hidden data-api="beads" data-lab="↻" data-star="{esc(name)}" '
                 f'data-site="{esc(site_nm)}" data-d="{esc(ref_utc)}" title="Rebuild the Baily\'s beads picture (after a '
                 f'change of the site\'s telescope in the Site tab, or of the limb data)">↻</button> ')
    elif sun and ref_utc and not earth and str(r.get("body_event") or "") in ("total", "annular") and r.get("c2_utc"):
        pbtn += (f'<button class="mkmap" type="button" hidden data-api="beads" data-star="{esc(name)}" data-site="{esc(site_nm)}" '
                 f'data-d="{esc(ref_utc)}" title="Simulate Baily\'s beads at this site on the real lunar limb (LOLA), with '
                 f'the real C2/C3 and exposure suggestions for the site\'s telescope (about 10-30 s)">Beads…</button> ')
    if pbtn:
        tools = tools.replace('<td class="tools">', '<td class="tools">' + pbtn, 1)
    if lecl:
        src, kind, mx = "", str(r.get("lecl_type") or ""), str(r.get("max_utc") or "")
        um, tot, seen_l = num(r.get("lecl_umag")), num(r.get("lecl_total_s")), num(r.get("lecl_seen"))
        tip = (f"Lunar eclipse ({kind}): greatest {mx} UTC, umbral magnitude {fmt(um, 3)}, penumbral "
               f"{fmt(num(r.get('lecl_pmag')), 3)}; U2 {str(r.get('lecl_u2_utc') or '—')[11:19]}, U3 "
               f"{str(r.get('lecl_u3_utc') or '—')[11:19]}; Moon at greatest {fmt(num(r.get('lecl_max_alt')), 0)}° up")
        name_mark = (f' <span class="badge kind">{esc(kind)}</span><br><span class="sub">greatest '
                     f'{esc(contact_text(mx))}, umbral mag {fmt(um, 2)}'
                     + (f'<br>totality {int(tot) // 60} min' if tot else "")
                     + (f'<br>{100 * seen_l:.0f}% with the Moon up' if seen_l is not None and seen_l < 0.999 else "")
                     + '</span>')
    elif transit:
        src, sep, top = "", num(r.get("transit_sep_arcsec")), num(r.get("transit_top_alt"))
        seen_t, mx = num(r.get("transit_seen")), str(r.get("max_utc") or "")
        if on_mars:
            mx = f"LMST {r.get('mars_lmst', '')}"
        tip = (f"Transit of {name}: greatest {mx}{'' if on_mars else ' UTC'} at the site, {fmt(sep, 0)}″ from the Sun's centre (Sun's radius "
               f"{fmt(num(r.get('transit_sun_arcsec')), 0)}″); disk {fmt(num(r.get('body_diam_arcsec')), 1)}″. Never look "
               f"at the Sun without a certified solar filter")
        name_mark = (f' <span class="badge kind">{"transit" if r.get("body_event") == "transit" else "grazing transit"}</span>'
                     f'<br><span class="sub">greatest {esc(mx if on_mars else contact_text(mx))}, {fmt(sep, 0)}″ from the centre'
                     + (f'<br>{100 * seen_t:.0f}% with the Sun up' if seen_t is not None and seen_t < 0.999 else "")
                     + (f', Sun up to {top:.0f}°' if top is not None else "")
                     + (f'<br>LTST {esc(str(r.get("mars_ltst") or ""))}, MTC {esc(str(r.get("mars_mtc") or ""))}'
                        if on_mars else "") + '</span>')
    elif sun:
        src, kind = "", str(r.get("body_event") or "")
        cen, mx = num(r.get("eclipse_central_s")), str(r.get("max_utc") or "")
        tip = (f"Solar eclipse, {kind} at this site: maximum {mx} UTC, Sun {fmt(num(r.get('eclipse_max_alt')), 0)}° up, "
               f"magnitude {fmt(num(r.get('eclipse_mag')), 3)}. Never look at the Sun without a certified solar filter")
        name_mark = (f' <span class="badge kind">{esc(kind)} eclipse</span><br><span class="sub">'
                     f'{fmt(None if cov is None else 100 * cov, 0)}% covered, max {esc(contact_text(mx))}'
                     + (f'<br>{"totality" if kind == "total" else "annularity"} {int(cen) // 60} min {cen % 60:.0f} s' if cen else "")
                     + (f'<br>at most {100 * seen:.0f}% with the Sun up' if None not in (seen, cov) and seen < cov - 0.005
                        else "") + '</span>')
    elif body:
        src = ""
        tip = f"{name}: position from JPL, disk {fmt(num(r.get('body_diam_arcsec')), 1)}″, magnitude approximate"
        name_mark = (f' <span class="badge kind">{"planet" if body.startswith("P:") else "moon"}</span>'
                     + (' <span class="badge kind">partial</span>' if r.get("body_event") == "partial" else ""))
    elif str(r.get("graze")).lower() == "true":                 # near the limit: several D/R over the mountains
        n_x = r.get("crossings") or ""
        name_mark = (f' <span class="badge kind" title="graze: the star passes the limb near tangent ({n_x} '
                     f'crossings of the profile here); D is the first disappearance, R the last reappearance">'
                     f'graze</span>')
    else:
        name_mark = ""
    dash, minus = "\u2014", "\u2212"                          # (no backslash inside an f-string's braces: Python < 3.12)
    dur_t = dash if not dur else f"{dur / 60:.1f} min" if dur >= 120 else f"{dur:.1f} s"
    wax_t = "+" if wax else minus
    kept = str(r.get("kept")).lower() == "true"
    keep_btn = ""
    if ref_utc and not transit and not earth:                 # ☆/★: keep it through fresh lists (GUI: MOONMAP_JS)
        keep_tip = ("Kept: stays in the list when a run starts a fresh one; click to unstar" if kept else
                    "Keep this event: it stays in the list when a run starts a fresh one")   # (Python 3.11: no
        keep_btn = (f'<button class="keepbtn{" on" if kept else ""}" type="button" disabled data-star="{esc(name)}" '
                    f'data-site="{esc(site_nm)}" data-d="{esc(ref_utc)}" title="{keep_tip}">'   # multi-line strings
                    f'{"★" if kept else "☆"}</button> ')                                        # inside f-strings)
    return (
        f'<tr{filter_attrs(e)}><td data-s="{esc(name)}" title="{esc(tip)}">{keep_btn}{esc(name)}'
        + (f' <span class="badge kind">{esc(src)}</span>' if src and src != "Gaia" else "") + name_mark + '</td>'
        + f'<td data-s="{esc(site_nm)}">{esc(site_nm)}</td>'
        + (f'<td data-s="{d_ts:.2f}" title="the site\'s Mars Sol Date (a running count of sols; changes at local mean '
           f'midnight)' + (" and the mission's sol" if mission_sol else "") + f'">MSD {esc(str(r.get("mars_sol_date") or ""))}'
           + (f'<br><span class="sub">sol {esc(mission_sol)}</span>' if mission_sol else "") + '</td>' if on_mars else
           f'<td data-s="{d_ts:.2f}" title="date of the disappearance (UT)">{esc(e["when"].strftime("%Y-%b-%d"))}</td>')
        + f'{contact("D")}{contact("R")}'
        f'<td class="num" data-s="{s(dur)}">{dur_t}</td>'
        f'<td class="num mag" data-s="{s(e["mag"])}">{dash if sun or transit or lecl else fmt(e["mag"]) + star_mark(e) + twilight_mark(e)}</td>'
        f'{alt_cell(e, esc("azimuth " + fmt(e["az"], 0) + "°" if e["az"] is not None else ""))}'
        f'<td class="num" data-s="{s(e.get("sun"), 1)}">{fmt(e.get("sun"), 0)}°</td>'
        + (f'<td class="num">{dash}</td>' if transit else
           f'<td class="num" data-s="{s(illum, 1)}" title="{"waxing" if wax else "waning"}">{fmt(illum, 0)}% {wax_t}</td>') +
        f'{tools}</tr>')


def sites_text(r):
    """The observers' sites of an archive event (record obs_sites; a JSON string in the CSV), one per line."""
    s = r.get("obs_sites")
    if isinstance(s, str):
        try:
            s = json.loads(s)
        except ValueError:
            return ""
    lines = []
    for x in s or []:
        pos = (f"{abs(x['lat']):.4f}\u00b0{'N' if x['lat'] >= 0 else 'S'} {abs(x['lon']):.4f}\u00b0{'E' if x['lon'] >= 0 else 'W'}"
               if x.get("lat") is not None and x.get("lon") is not None else "")
        lines.append(f"{x.get('result', '?')}: {x.get('observer', '')}, {x.get('place', '')} {pos}"
                     + (f", {x['alt_m']:.0f} m" if x.get("alt_m") is not None else ""))
    return "\n".join(lines)


def html_row_observed(e):
    """A row of the observed-events layout (the Occult archive, observed.py): date, star, longest chord, chords and
    observers, fit, fitted size, satellite, and (after obs-check) observed minus predicted."""
    r = e.get("rec") or {}
    s = lambda v, nd=3: "" if v is None else f"{v:.{nd}f}"
    n = lambda k: num(r.get(k))
    pos, obs, miss = n("n_positive"), n("n_observers"), n("n_miss")
    maj, mnr = n("fit_major_km"), n("fit_minor_km")
    q = n("fit_quality")
    size = f"{maj:.1f} \u00d7 {mnr:.1f}" if maj and mnr else "\u2014"
    size_tip = esc(f"fitted ellipse {maj:.1f} x {mnr:.1f} km, PA {n('fit_pa_deg') or 0:.0f}\u00b0"
                   + (" (axes assumed, not fitted)" if n("fit_assumed_size") else "")
                   + (f"; shape models: {int(n('shape_fits'))}" if n("shape_fits") else "")
                   + (f", good fits {n('shape_dia_km'):.1f} km" if n("shape_dia_km") else "")
                   + (f"; catalog diameter {2 * e['rad']:.1f} km" if e["rad"] else "")) if maj and mnr else ""
    sat = ""
    if r.get("n_sat") not in (None, "", "0", 0):
        cb = (r.get("sat_cbet") or "").strip()
        sat = (f'<span class="badge kind" title="{esc("satellite " + (r.get("sat_name") or "(unnamed)") + ": " + (r.get("sat_fit") or "") + (", separation " + str(r.get("sat_sep_mas")) + " mas" if r.get("sat_sep_mas") else "") + (", diameter " + str(r.get("sat_dia_km")) + " km" if r.get("sat_dia_km") else ""))}">'
               f'+moon</span>' + (f' <span title="announced in CBET {esc(cb)}">CBET {esc(cb)}</span>' if cb else ""))
    da, dt, ds = n("chk_across_km"), n("chk_along_s"), n("chk_site_dt_s")
    chords = r.get("chk_chords") or []
    if isinstance(chords, str):
        try:
            chords = json.loads(chords)
        except ValueError:
            chords = []
    lines = [f"{c.get('observer', '')}, {c.get('place', '')}: mid-time {c['dt_mid_s']:+.2f} s, {c['dist_km']:.1f} km from "
             f"the center line, duration {c['dur_obs_s']:.2f} s (predicted {c['dur_pred_s']:.2f} s)"
             + (" [visual]" if c.get("method") == "f" else "") + (" [excluded by Occult]" if "x" in (c.get("include") or "") else "")
             for c in chords if "dt_mid_s" in c]
    chk_tip = esc("\n".join(["Observed minus predicted at the observers' sites:"] + lines
                             + ([f"Archive's fitted centre: {da:+.1f} km across, {dt:+.2f} s along"] if da is not None else [])
                             ) if lines else (r.get("chk_note") or ""))
    chk = (f'{ds:+.2f} s <span class="sub">{len(lines)} site' + ("s" if len(lines) != 1 else "") + '</span>'
           if ds is not None else f'{da:+.1f} km \u00b7 {dt:+.2f} s' if da is not None and dt is not None else
           ('<span class="sub">' + esc(r.get("chk_note") or "") + '</span>' if r.get("chk_note") else "\u2014"))
    obs_tip = esc(sites_text(r) or r.get("observers") or "")
    star_tip = esc(" \u00b7 ".join(x for x in (f"Gaia DR3 {e['star']}" if e.get("star") else "", r.get("star_catalog") or "",
                                              r.get("star_flag") or "", r.get("star_double") or "") if x))
    return (
        f'<tr class="obsrow"{filter_attrs(e)}><td class="ast" data-s="{esc(e["tid"])}" title="{esc(r.get("prediction") or "")}">'
        + (f'<a href="{JPL_SBDB}{urllib.parse.quote(sbdb_id(e["tid"]))}" target="_blank" rel="noopener">{esc(e["label"])}</a>'
           if str(e["tid"]).isdigit() else esc(e["label"])) + binary_mark(e["tid"], e) + companion_mark(e) + group_mark(e)
        + '</td>'
        f'<td data-s="{e["when"].timestamp():.3f}" title="{esc(e["utc"])} UTC (the archive\'s reference time)">'
        f'{esc(fmt_time(e["when"]))}</td>'
        f'<td class="num mag" data-s="{s(e["mag"])}" title="{star_tip}">'
        + (f'<a href="{esc(VIZIER_GAIA)}{urllib.parse.quote(str(e["star"]))}" target="_blank" rel="noopener">{fmt(e["mag"])}</a>'
           if e.get("star") or e.get("star_name") else fmt(e["mag"])) + star_mark(e) + '</td>'
        f'<td class="num" data-s="{s(e["dur"])}" title="longest observed chord">{fmt(e["dur"])}</td>'
        f'<td class="num" data-s="{s(pos, 0)}" title="{obs_tip}">{int(pos or 0)} / {int(obs or 0)}'
        + (f' <span class="sub">{int(miss)} miss</span>' if miss else "") + '</td>'
        f'<td data-s="{s(q, 0)}" title="fit code {esc(r.get("fit_code") or "")}">{esc(r.get("fit_quality_text") or "")}</td>'
        f'<td class="num" data-s="{s(maj, 1)}" title="{size_tip}">{size}</td>'
        f'<td data-s="{esc(r.get("sat_cbet") or "")}">{sat}</td>'
        f'<td class="num" data-s="{s(abs(ds) if ds is not None else abs(da) if da is not None else None, 3)}" title="{chk_tip}">{chk}</td>'
        "</tr>")


def start_end_text(e):
    """'; start ~ HH:MM:SS.sss, end ~ HH:MM:SS.sss (...)' for the event-time hover: the closest approach -+ half the
    duration, at the site's own chord when it is inside the shadow (2 sqrt(r^2 - d^2) / v, v = 2 r / the center-line
    duration), else -+ half the center-line duration. '' without a duration."""
    dur, rad, miss = e.get("dur"), e.get("rad"), e.get("miss_p", e.get("miss"))
    if not dur:
        return ""
    if rad and miss is not None and miss < rad:
        half, how = dur / 2.0 * math.sqrt(1.0 - (miss / rad) ** 2), "the chord at your site"
    else:
        half, how = dur / 2.0, "the center-line duration: the site is outside the shadow"
    f = lambda t: t.strftime("%H:%M:%S.") + f"{t.microsecond // 1000:03d}"
    return (f"\nstart \u2248 {f(e['when'] - timedelta(seconds=half))}, end \u2248 {f(e['when'] + timedelta(seconds=half))} "
            f"(\u00b1 {half:.2f} s: {how})")


def orbit_text(e):
    """' · orbit JPL#28' (the solution the prediction used), ' · orbit NIMAv7 (Lucky Star), over JPL#28', '' unknown
    (older records)."""
    o, s = e.get("orbit") or "", e.get("solution") or ""
    t = f" · orbit {o}" + (f", over {s}" if s else "") if o else (f" · orbit {s}" if s else "")
    return t + (f" · {orbit_alt_text(e['orbit_alt'])}" if e.get("orbit_alt") else "")


def sbdb_title(e):
    """The JPL link's hover: its page shows JPL's newest orbit, perhaps not the one of this prediction."""
    s = e.get("solution") or ""
    return esc("JPL's page of the asteroid (it shows JPL's newest orbit solution"
               + (f"; this prediction used {s})" if s else ")"))


def html_row(e):
    size = f"D≈{2 * e['rad']:.1f} km" if e["rad"] is not None else ""
    tip_ast = esc(f"{e.get('full') or e['label']}" + (f" · {e['cls']}" if e.get("cls") else "")
                  + (f" · {size}" + (f", {size_source_text(e['size_src'])}" if e['size_src'] else "") if size else "")
                  + orbit_text(e))
    drop_tip = ""
    if e["m_ast"] is not None:
        before = f"{e['m_before']:.2f} → " if e["m_before"] is not None else ""
        drop_tip = esc(f"{before}{e['m_ast']:.2f} mag during the event (asteroid alone)")
    alt_tip = f"azimuth {e['az']:.0f}°" if e["az"] is not None else ""
    if e["airmass"] is not None:
        alt_tip += f" · airmass {e['airmass']:.2f}" + (f", extinction {e['ext']:.2f} mag" if e["ext"] else "")
    alt_tip = esc(alt_tip)
    mag_tip = esc(f"{e['margin_mag']:+.2f} mag below the observability limit" if e["margin_mag"] is not None
                  and e["margin_mag"] >= 0 else f"{-e['margin_mag']:.2f} mag fainter than the observability limit"
                  if e["margin_mag"] is not None else "")
    moon = e["moon"]
    moon_tip = esc(f"Moon {moon['alt']:.0f}° above horizon, {moon['illum']:.0f}% lit") if moon and moon["illum"] is not None else ""
    s = lambda v, nd=3: "" if v is None else f"{v:.{nd}f}"
    f = e.get("fav")
    if f:                                                        # favorites page: select box, site; no calc time
        site = (e.get("site") or {}).get("name", "?")
        lead = (f'<tr class="obsrow"{filter_attrs(e)}>' if e.get("pick") else   # Observation Manager: a click picks
                f'<tr class="favrow" data-key="{esc(f["key"])}"{filter_attrs(e)}><td><input type="checkbox" class="favsel" '
                f'value="{esc(f["key"])}" aria-label="Select {esc(e["label"])}"></td>')
        mid = f'<td data-s="{esc(site)}">{esc(site)}</td>'
        calc = ""
        memo = ' data-memo="1"' if str(f.get("note") or "").strip() else ""
        tail = (f'<td data-s="{esc(f["status"])}" class="fstat"{memo}>{esc(f["status"])}{note_flag(f["note"])}</td>')
    else:
        lead, mid, tail = f"<tr{filter_attrs(e)}>", "", ""
        if e.get("site_col"):                                    # a list of several sites (Automation): its site
            mid = f'<td data-s="{esc(e.get("site_name") or "")}">{esc(e.get("site_name") or "")}</td>'
        calc = ""                                                # calculation time: in hits_log.csv only
    return (
        lead +
        f'<td class="ast" data-s="{esc(e["tid"])}" title="{tip_ast}">' + (
            f'{esc(e["label"])} <span class="badge kind">{esc(e["kind"] or "body")}</span>' if e.get("body") else
            f'<a href="{JPL_SBDB}{urllib.parse.quote(sbdb_id(e["tid"]))}" target="_blank" rel="noopener" '
            f'title="{sbdb_title(e)}">{esc(e["label"])}</a>')
        + binary_mark(e["tid"], e) + shape_mark(e) + companion_mark(e) + group_mark(e)
        + (f' <span class="sizeest" title="Size estimated from H with an assumed albedo: diameter, duration and shadow '
           f'width are uncertain by a factor of about 1.7 (no measured diameter in SBDB)">size est.</span>'
           if size_estimated(e) else '')
        + owc_line(e)
        + '</td>' + mid +
        f'<td data-s="{e["when"].timestamp():.3f}" title="{esc(e["utc"])} UTC (closest approach to the observer){esc(start_end_text(e))}"'
        + (f' class="evtime" data-utc="{(e["when"] + timedelta(milliseconds=500)).strftime("%Y-%m-%dT%H:%M:%SZ")}" '
           f'data-tz="{esc((e.get("site") or {}).get("tz") or "")}"' if f else "")
        + f'>{esc(fmt_time(e["when"]))}' + orbit_alt_mark(e) + (weather_line(e) if f else '') + '</td>'
        f'<td class="num mag" data-s="{s(e["mag"])}" title="{mag_tip}">'
        + (f'<a href="{esc(VIZIER_GAIA)}{urllib.parse.quote(str(e["star"]))}" target="_blank" rel="noopener" '
           f'title="{esc(e.get("star_name") or "Gaia DR3 " + str(e["star"]))}'
           f'{esc(" (" + e["star_tip"] + ")") if e.get("star_tip") else ""}: Gaia DR3 in VizieR. {mag_tip}">'
           f'{fmt(e["mag"])}</a>' if e.get("star") and e.get("star_release", "Gaia DR3") == "Gaia DR3" else
           f'<span title="{esc(e.get("star_name") or "")}'
           f'{esc(" (" + e["star_tip"] + ")") if e.get("star_tip") else ""}. {mag_tip}">{fmt(e["mag"])}</span>'
           if e.get("star") or e.get("star_name") else fmt(e["mag"]))
        + star_mark(e) + twilight_mark(e) + '</td>'
        f'<td class="num" data-s="{s(e["drop"])}" title="{drop_tip}">{fmt(e["drop"])}{double_mark(e)}</td>'
        f'<td class="num" data-s="{s(e["dur"])}"{frames_tip(e)}>{fmt(e["dur"])}</td>'
        f'{alt_cell(e, alt_tip)}'
        + moon_cell(e, moon, moon_tip) +
        f"{shadow_cell(e)}" + chance_cell(e) + calc + tail +
        f"{map_cell(e)}"
        "</tr>"
    )


def chance_text(e):
    """'62 %' (chance that the shadow covers the site), '<1 %', or '—' for events logged before it existed."""
    p = e.get("p_site")
    if p is None:
        return "\u2014"
    return "<1 %" if 0 < p < 0.005 else f"{100 * p:.0f} %"


def sigma_text(e):
    """The site's distance from the centre line in units of the path's 1-sigma, e.g. '0.4σ'; '' if not known."""
    m = e.get("miss_p", e.get("miss"))                        # the plane distance: sigma is a plane quantity
    if m is None or not e.get("sigma1"):
        return ""
    return f"{m / e['sigma1']:.1f}\u03c3"


def chance_cell(e):
    tip = ""
    if e.get("p_site") is not None and e.get("sigma1") is not None:
        mp = e.get("miss_p", e.get("miss"))
        tip = (f"shadow distance {mp:.1f} km (fundamental plane), shadow radius {e['rad']:.1f} km, path uncertainty "
               f"1 sigma {e['sigma1']:.1f} km ({e['sigma_src'] or '?'}): the site lies {sigma_text(e)} from the "
               f"centre line") if mp is not None and e.get("rad") else ""
    p = e.get("p_site")
    txt = chance_text(e) + (f" \u00b7 {sigma_text(e)}" if sigma_text(e) and p is not None else "")
    return f'<td class="num" data-s="{"" if p is None else f"{p:.4f}"}" title="{esc(tip)}">{esc(txt)}</td>'


def chance_bar_svg(miss_km, rad_km, sigma1_km, p_site=None, width=520, height=64):
    """A bar across the path at the site: green the shadow (+- radius around the centre line), orange out to 1 sigma
    beyond its edges, black ticks at 3 sigma, and a marker where the site is (its distance in km and sigma). None
    when the values are missing. Standard SVG, for the favorites panel."""
    if miss_km is None or not rad_km or not sigma1_km:
        return None
    half = max(rad_km + 3.4 * sigma1_km, abs(miss_km) + rad_km) * 1.08
    x = lambda km: width / 2 + km / half * (width / 2 - 10)
    y0, h = 20, 18
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
         f'font-family="sans-serif" font-size="11">',
         f'<rect x="{x(-half):.1f}" y="{y0}" width="{x(half) - x(-half):.1f}" height="{h}" fill="#e5e7eb"/>',
         f'<rect x="{x(-rad_km - sigma1_km):.1f}" y="{y0}" width="{x(rad_km + sigma1_km) - x(-rad_km - sigma1_km):.1f}" '
         f'height="{h}" fill="#f59e0b"/>',
         f'<rect x="{x(-rad_km):.1f}" y="{y0}" width="{x(rad_km) - x(-rad_km):.1f}" height="{h}" fill="#16a34a"/>']
    for k in (-1, 1):
        xs = x(k * (rad_km + 3 * sigma1_km))
        o.append(f'<line x1="{xs:.1f}" y1="{y0 - 4}" x2="{xs:.1f}" y2="{y0 + h + 4}" stroke="#111" stroke-width="2.5"/>')
        o.append(f'<text x="{xs + 4:.1f}" y="{y0 - 6}" text-anchor="start" fill="#111">3\u03c3</text>' if k < 0 else
                 f'<text x="{xs - 4:.1f}" y="{y0 - 6}" text-anchor="end" fill="#111">3\u03c3</text>')
    o.append(f'<line x1="{x(0):.1f}" y1="{y0}" x2="{x(0):.1f}" y2="{y0 + h}" stroke="#14532d" stroke-width="1"/>')
    xm = x(abs(miss_km))
    sig = abs(miss_km) / sigma1_km
    o.append(f'<polygon points="{xm:.1f},{y0 - 1} {xm - 6:.1f},{y0 - 11} {xm + 6:.1f},{y0 - 11}" fill="#1d4ed8"/>')
    o.append(f'<line x1="{xm:.1f}" y1="{y0}" x2="{xm:.1f}" y2="{y0 + h}" stroke="#1d4ed8" stroke-width="2.5"/>')
    lab = f"site: {abs(miss_km):.1f} km = {sig:.1f}\u03c3" + (f", {100 * p_site:.0f} %" if p_site is not None else "")
    anchor = "end" if xm > width * 0.6 else "start"
    o.append(f'<text x="{xm + (-8 if anchor == "end" else 8):.1f}" y="{y0 - 4}" text-anchor="{anchor}" fill="#1d4ed8">'
             f'{esc(lab)}</text>')
    o.append(f'<text x="{x(0):.1f}" y="{y0 + h + 15}" text-anchor="middle" fill="#14532d">shadow '
             f'{2 * rad_km:.1f} km</text>')
    o.append(f'<text x="{x(-half):.1f}" y="{y0 + h + 15}" text-anchor="start" fill="#b45309">'
             f'1\u03c3 = {sigma1_km:.1f} km</text>')
    o.append("</svg>")
    return "".join(o)


WARN_LABEL = "Warnings"


def warnings_info(run):
    """The run's warnings (search.run_warnings: Horizons down, old orbit files, ...) as one header line, or none."""
    return [(WARN_LABEL, "; ".join(run["warnings"]))] if run.get("warnings") else []


def info_html(info):
    if not info:
        return ""
    return '<dl class="info">' + "".join(
        f"<dt{' class=warn' if k == WARN_LABEL else ''}>{esc(k)}</dt><dd{' class=warn' if k == WARN_LABEL else ''}>"
        f"{esc(v)}</dd>" for k, v in info) + "</dl>"


# ------------------------------------------------------------------------------------------- the filter bar
# Every row carries its values as data-f* attributes (filter_attrs); the bar hides the rows that do not pass and
# counts the rest. Named filter sets are shared by all report pages (Results, Favorites, Planets & Moons): kept by the
# GUI (/api/filters, gui_state.json) when it serves the page, else in the browser (localStorage). The current filter
# of each page is remembered in the browser and applied again when the page loads.
FILTER_FLAGS = (("sup", "⚑ supplement star"), ("unc", "uncertain star"), ("dbl", "⚠ close/double star"),
                ("wds", "WDS pair"), ("var", "variable star"), ("twin", "DR4 twin?"), ("exo", "planet host"),
                ("twi", "☼ twilight"), ("hz", "⛰ horizon"), ("est", "size est."))


def event_key(target_id, utc):
    """An event's key in the pages and exports: 'target|YYYY-MM-DDTHH:MM:SS' (the CSV downloads keep the rows the
    page shows, exports.only_shown)."""
    return f"{str(target_id).strip()}|{str(utc).strip()[:19]}"


def note_flag(note):
    """A favorite's note in the table: a small flag under the status, the note in a bubble on hover or keyboard
    focus; '' without a note."""
    note = str(note or "").strip()
    if not note:
        return ""
    return (f'<span class="nflag" tabindex="0" title="" aria-label="Memo: {esc(note)}">\U0001f5d2</span>'
            f'<span class="nbub" role="tooltip">{esc(note)}</span>')


def filter_attrs(e):
    """The row's filter values: event time (Unix s, UTC), star mag, duration (s), drop, star and Sun altitude, RUWE,
    chance (%), path 1-sigma per path width (OWC's SigPW), flags, orbit class."""
    from pysyzygos import binaries
    flags = [k for k, ok in (
        ("sup", bool(e.get("sflag"))), ("unc", bool(star_uncertain(e) or star_noted(e))), ("dbl", bool(e.get("dhint"))),
        ("wds", bool(e.get("wds"))), ("var", bool(e.get("var"))), ("twin", bool(e.get("twin"))), ("exo", bool(e.get("exo"))),
        ("twi", bool(twilight_text(e.get("sun")))), ("hz", (e.get("hz") or ("",))[0] in ("behind", "near")),
        ("est", not e.get("body") and size_estimated(e)),
        ("moon", not e.get("body") and bool(binaries.short(e["tid"]))),
        ("kept", str((e.get("rec") or {}).get("kept")).lower() == "true")) if ok]
    v = lambda x, nd=3: "" if x is None else f"{x:.{nd}f}"
    dur = e.get("contact_dur") if e.get("body") and e.get("contact_dur") else e.get("dur")
    chance = None if e.get("p_site") is None else 100.0 * e["p_site"]
    sigpw = e["sigma1"] / (2 * e["rad"]) if e.get("sigma1") is not None and e.get("rad") else None
    frames = e.get("frames")
    t = e["when"].timestamp() if e.get("when") is not None else None
    return (f' data-ev="{esc(event_key(e["tid"], e["utc"]))}" data-ftime="{v(t, 0)}"'
            f' data-fmag="{v(e.get("mag"))}" data-fdur="{v(dur)}" data-fdrop="{v(e.get("drop"))}"'
            f' data-falt="{v(e.get("alt"), 1)}" data-fsun="{v(e.get("sun"), 1)}" data-fruwe="{v(e.get("ruwe"), 2)}"'
            f' data-fchance="{v(chance, 2)}" data-fsigpw="{v(sigpw)}" data-fframes="{v(frames, 2)}" data-fflags="{" ".join(flags)}" data-faz="{v(e.get("az"), 1)}"'
            f' data-fcls="{esc(e.get("ccode") or "")}"'
            + (f' data-fevt="{esc(e["grp"])}"' if e.get("grp") else "")
            + (f' data-fnres="{e["nres"]}"' if e.get("nres") is not None else "")
            + (f' data-pick="{esc(e["pick"])}"' if e.get("pick") else "")
            + (f' data-fsite="{esc((e.get("site") or {}).get("name") or "")}"' if e.get("site") else
               f' data-fsite="{esc(e["site_name"])}"' if e.get("site_name") else ""))


def horizon_js(events, meta):
    """The horizons of the page's sites (the run's site; on the favorites page each row's) for the filter's
    'clear of horizon': window.PYO_HZ = {site: [[az, alt], ...]}, window.PYO_HZSITE = the page's site."""
    names = {meta.get("site_name") or ""} | {(e.get("site") or {}).get("name") or "" for e in events}
    try:
        from pysyzygos import db
        hz = {n: p for n, p in db._horizons().items() if n in names}
    except Exception:
        hz = {}
    data = json.dumps(hz).replace("</", "<\\/")
    return (f"<script>window.PYO_HZ={data};window.PYO_HZSITE={json.dumps(meta.get('site_name') or '')};</script>")


def class_select():
    """The bar's orbit class choice: any, a group as in the pick ('g:neo' = APO AMO ATE IEO; 'g:other' = any class
    outside the groups) or one JPL class code."""
    from pysyzygos.picks import GROUPS, GROUP_NAMES, CLASS_NAMES
    opt = lambda v, t: f'<option value="{esc(v)}">{esc(t)}</option>'
    groups = "".join(opt("g:" + k, f"{n} ({', '.join(GROUPS[k])})" if k in GROUPS else n)
                     for k, n in GROUP_NAMES.items())
    classes = "".join(opt(c, f"{c}: {n}") for c, n in CLASS_NAMES.items())
    return ('<label title="JPL orbit class of the asteroid (the pick\'s groups or one class); events without a known '
            'class (older results, planets and moons) pass">class <select data-s="cls">' + opt("", "any")
            + f'<optgroup label="Groups">{groups}</optgroup><optgroup label="Classes">{classes}</optgroup>'
            '</select></label>')


def event_select(groups):
    """The Observation Manager's event choice: the results of one event (several stations or sites)."""
    opt = lambda v, t: f'<option value="{esc(v)}">{esc(t)}</option>'
    multi = [g for g in groups if g[2] > 1]
    single = [g for g in groups if g[2] <= 1]
    body = "".join(opt(g, f"{t} ({n} results)") for g, t, n in multi)
    body = (f'<optgroup label="Several results">{body}</optgroup>' if multi else "") + (
        f'<optgroup label="One result">{"".join(opt(g, t) for g, t, _ in single)}</optgroup>' if single else "")
    return ('<label title="Only the results of one event (same target, times within 10 min): the stations, sites or '
            'reports of one occultation">event <select data-s="evt">' + opt("", "any") + body + '</select></label>')


def filter_bar(groups=None, nres=False, kept=False):
    """The filter bar; the Observation Manager adds the event choice (groups from group_events) and 'results per
    event' (nres); the Moon list 'only kept' (kept)."""
    num = lambda key, label, unit, step, tip: (
        f'<label title="{esc(tip)}">{label} <input type="number" step="{step}" data-f="{key}">{unit}</label>')
    hide = "".join(f'<label><input type="checkbox" data-h="{k}">{esc(t)}</label>' for k, t in FILTER_FLAGS)
    when = lambda key, label, tip: (f'<label title="{esc(tip)}">{label} <input type="datetime-local" data-t="{key}">'
                                    f'</label>')
    return ('<details class="fbar" id="fbar"><summary>Filter <span id="fcount"></span></summary><div class="frow">'
            + when("from", "from (UTC)", "first event time, UTC (the table's times)")
            + when("to", "to", "last event time, UTC (this minute included)")
            + '</div><div class="frow">'
            + num("mag", "G ≤", "", "0.1", "faintest star (Gaia G)")
            + num("dur", "duration ≥", " s", "0.1", "shortest event")
            + num("drop", "drop ≥", " mag", "0.05", "smallest magnitude drop")
            + num("alt", "star alt ≥", "°", "1", "lowest star altitude")
            + num("sun", "Sun ≤", "°", "1", "highest Sun altitude (e.g. -12: no twilight)")
            + num("ruwe", "RUWE ≤", "", "0.1", "Gaia RUWE (stars without a value pass)")
            + num("chance", "chance ≥", " %", "1", "chance that the shadow covers the site")
            + num("sigpw", "σ/path width ≤", "", "0.1", "path uncertainty (1 sigma) in path widths, as OWC's "
                  "SigPW: 0.5 = the 1-sigma error is half the shadow's width (events without a sigma pass)")
            + num("frames", "frames ≥", "", "1", "at least this many detection frames (data points) across the "
                  "drop: the exposure is then the event's duration / frames, and the star must still be bright "
                  "enough for the site's telescope and camera at that exposure (OWC's criterion: "
                  "G + extinction < 5 log10(aperture) + 2.5 log10(duration / frames) + 8.5 + MagAdjust; camera "
                  "dead time ignored). Events without the site's equipment pass")
            + num("hzc", "clear of horizon ≥", "°", "1", "star at least this high above your site's horizon "
                  "(sites.py horizon); sites without a horizon pass")
            + class_select()
            + '<label title="Only the events of one site (a results list can hold several sites: Automation, '
              'searches at several sites); empty: all sites">site <select data-s="site"><option value="">all'
              '</option></select></label>'
            + ('</div><div class="frow">' + (event_select(groups) if groups else "")
               + (num("nres", "results per event ≥", "", "1", "events with at least this many results (chords: "
                      "stations, sites or reports; the archive: observers); 2 = multi-chord events") if nres else "")
               if groups or nres else "")
            + '</div><div class="frow"><span class="flab">hide:</span>' + hide
            + '<span class="flab">only:</span><label><input type="checkbox" data-o="moon">+moon</label>'
            + ('<label title="only the starred (kept) events"><input type="checkbox" data-o="kept">★ kept</label>'
               if kept else '') + '</div>'
            '<div class="frow"><select id="fset" aria-label="Saved filter sets"></select>'
            '<button class="mapbtn" id="fsave" type="button">Save as…</button>'
            '<button class="mapbtn" id="fdel" type="button">Delete</button>'
            '<button class="mapbtn" id="fclear" type="button">Clear</button>'
            '<span class="fnote">empty fields and unknown values pass; saved sets are '
            + ('kept in this browser' if groups or nres else 'shared by Results and Favorites')
            + '</span></div></details>')


FILTER_CSS = """
.sqlnote{margin:0 0 8px;padding:4px 10px;border-left:3px solid var(--accent);background:var(--card);font-size:.9rem}
.fbar{margin:0 0 10px;border:1px solid var(--line);border-radius:8px;padding:6px 10px;background:var(--card)}
.fbar summary{cursor:pointer;font-weight:600}.fbar.factive summary{color:var(--accent)}
.frow{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:6px 0}
.frow label{white-space:nowrap;font-size:.9rem}.frow input[type=number]{width:5.2em;margin-left:4px}
.frow input[type=datetime-local]{margin-left:4px;font:inherit;font-size:.85rem}
.flab{color:var(--muted);font-size:.85rem}.fnote{color:var(--muted);font-size:.8rem}#fcount{font-weight:normal}
.fbar button{font:inherit;font-size:.85rem;padding:2px 10px;border:1px solid var(--line);border-radius:6px;
 background:var(--head);color:var(--ink);cursor:pointer}.fbar button:hover{border-color:var(--accent);color:var(--accent)}
.fbar select{font:inherit;font-size:.85rem}.fbar select[data-s=evt]{max-width:28em}
"""

FILTER_JS = """<script>
(function(){var bar=document.getElementById('fbar');if(!bar)return;
var rows=[].slice.call(document.querySelectorAll('table tbody tr')),sel=document.getElementById('fset');
var PK='pyo_filter:'+location.pathname,SK='pyo_filter_sets',served=location.protocol!=='file:',sets={};
var LIM={mag:-1,dur:1,drop:1,alt:1,sun:-1,ruwe:-1,chance:1,sigpw:-1,frames:1,nres:1},GRP=__GROUPS__;
function clsOk(c,want){if(!c||!want)return true;if(want.slice(0,2)!=='g:')return c===want;want=want.slice(2);
 if(want!=='other')return (GRP[want]||[]).indexOf(c)>=0;
 for(var g in GRP)if(GRP[g].indexOf(c)>=0)return false;return true;}
function tsec(v,end){var t=Date.parse(v+'Z');return isNaN(t)?NaN:t/1000+(end?59.999:0);}
function spec(){var s={},h=[],o=[];
 bar.querySelectorAll('input[data-t]').forEach(function(i){if(i.value&&!isNaN(tsec(i.value)))s[i.dataset.t]=i.value;});
 bar.querySelectorAll('input[data-f]').forEach(function(i){if(i.value!==''&&!isNaN(parseFloat(i.value)))s[i.dataset.f]=parseFloat(i.value);});
 bar.querySelectorAll('select[data-s]').forEach(function(i){if(i.value)s[i.dataset.s]=i.value;});
 bar.querySelectorAll('input[data-h]').forEach(function(i){if(i.checked)h.push(i.dataset.h);});
 bar.querySelectorAll('input[data-o]').forEach(function(i){if(i.checked)o.push(i.dataset.o);});
 if(h.length)s.hide=h;if(o.length)s.only=o;return s;}
function setForm(s){s=s||{};
 bar.querySelectorAll('input[data-t]').forEach(function(i){i.value=s[i.dataset.t]||'';});
 bar.querySelectorAll('input[data-f]').forEach(function(i){i.value=(s[i.dataset.f]!==undefined)?s[i.dataset.f]:'';});
 bar.querySelectorAll('select[data-s]').forEach(function(i){i.value=s[i.dataset.s]||'';});
 bar.querySelectorAll('input[data-h]').forEach(function(i){i.checked=(s.hide||[]).indexOf(i.dataset.h)>=0;});
 bar.querySelectorAll('input[data-o]').forEach(function(i){i.checked=(s.only||[]).indexOf(i.dataset.o)>=0;});}
var HZ=window.PYO_HZ||{},HZ0=window.PYO_HZSITE||'';
function hzAlt(site,az){var p=HZ[site];if(!p||!p.length)return null;az=((az%360)+360)%360;var b=null;   // horizon.altitude
 for(var i=0;i+1<p.length;i++){var a0=p[i][0],h0=p[i][1],a1=p[i+1][0],h1=p[i+1][1];
  if(a0<=az&&az<=a1){var h=(a1===a0)?Math.max(h0,h1):h0+(h1-h0)*(az-a0)/(a1-a0);b=(b===null)?h:Math.max(b,h);}}
 return b===null?0:b;}
function pass(r,s){var tm=parseFloat(r.dataset.ftime);
 if(s.hzc!==undefined){var az=parseFloat(r.dataset.faz),al=parseFloat(r.dataset.falt),h=hzAlt(r.dataset.fsite||HZ0,az);
  if(h!==null&&!isNaN(az)&&!isNaN(al)&&al-h<s.hzc)return false;}
 if(!clsOk(r.dataset.fcls||'',s.cls))return false;if(s.evt&&r.dataset.fevt!==s.evt)return false;
 if(s.site&&(r.dataset.fsite||'')!==s.site)return false;
 if(!isNaN(tm)){if(s.from&&tm<tsec(s.from))return false;if(s.to&&tm>tsec(s.to,true))return false;}
 for(var k in LIM){if(s[k]===undefined)continue;var v=r.dataset['f'+k];if(v===undefined||v==='')continue;
  v=parseFloat(v);if(LIM[k]<0?v>s[k]:v<s[k])return false;}
 var fl=(r.dataset.fflags||'').split(' ');
 for(var i=0;i<(s.hide||[]).length;i++)if(fl.indexOf(s.hide[i])>=0)return false;
 for(var j=0;j<(s.only||[]).length;j++)if(fl.indexOf(s.only[j])<0)return false;return true;}
function apply(){var s=spec(),n=0,act=Object.keys(s).length>0;
 rows.forEach(function(r){var ok=pass(r,s);r.style.display=ok?'':'none';if(ok)n++;});
 document.getElementById('fcount').textContent=act?('\\u00b7 showing '+n+' of '+rows.length):'';
 bar.classList.toggle('factive',act);
 try{localStorage.setItem(PK,JSON.stringify({spec:s,name:sel.value}));}catch(e){}
 document.dispatchEvent(new Event('pyofilter'));}
function fill(cur){while(sel.firstChild)sel.removeChild(sel.firstChild);
 var o=document.createElement('option');o.value='';o.textContent='\\u2014 saved filters \\u2014';sel.appendChild(o);
 Object.keys(sets).sort().forEach(function(n){var p=document.createElement('option');p.value=n;p.textContent=n;sel.appendChild(p);});
 sel.value=(cur&&sets[cur])?cur:'';}
function local(){try{sets=JSON.parse(localStorage.getItem(SK)||'{}')||{};}catch(e){sets={};}}
function keepLocal(){try{localStorage.setItem(SK,JSON.stringify(sets));}catch(e){}}
function load(done){if(!served){local();done();return;}
 fetch('/api/filters').then(function(r){return r.json();}).then(function(j){sets=j.sets||{};done();})
 .catch(function(){local();done();});}
function store(url){if(!served){keepLocal();return;}
 fetch(url).then(function(r){return r.json();}).then(function(j){if(!j.ok)pyoToast(j.msg,true);})
 .catch(function(){keepLocal();});}
bar.querySelectorAll('input,select[data-s]').forEach(function(i){i.addEventListener('input',function(){sel.value='';apply();});
 i.addEventListener('change',function(){sel.value='';apply();});});
sel.addEventListener('change',function(){if(sel.value&&sets[sel.value])setForm(sets[sel.value]);apply();});
document.getElementById('fclear').addEventListener('click',function(){setForm({});sel.value='';apply();});
document.getElementById('fsave').addEventListener('click',function(){var s=spec();
 if(!Object.keys(s).length){pyoToast('Set a filter first');return;}
 pyoAsk('Name of this filter set (shared by Results and Favorites):','Save',function(n){
  sets[n]=s;fill(n);store('/api/filters/save?'+new URLSearchParams({name:n,spec:JSON.stringify(s)}));apply();
  pyoToast('Filter set \\u201c'+n+'\\u201d saved');},sel.value||'');});
document.getElementById('fdel').addEventListener('click',function(){var n=sel.value;
 if(!n){pyoToast('Choose a saved filter set first');return;}
 pyoAsk('Delete the filter set \\u201c'+n+'\\u201d?','Delete',function(){
  delete sets[n];fill('');store('/api/filters/delete?'+new URLSearchParams({name:n}));apply();});});
(function(){var ss=bar.querySelector('select[data-s="site"]');if(!ss)return;var seen={};   // the sites of the rows
 rows.forEach(function(r){var n=r.dataset.fsite;if(n)seen[n]=(seen[n]||0)+1;});
 Object.keys(seen).sort().forEach(function(n){var o=document.createElement('option');o.value=n;
  o.textContent=n+' ('+seen[n]+')';ss.appendChild(o);});
 if(!Object.keys(seen).length)ss.closest('label').style.display='none';})();
var last={};try{last=JSON.parse(localStorage.getItem(PK)||'{}')||{};}catch(e){}
setForm(last.spec);apply();if(last.spec&&Object.keys(last.spec).length)bar.open=true;
load(function(){fill(last.name);});})();
</script>"""
from pysyzygos.picks import GROUPS as _GROUPS                   # the class filter's groups (picks.py: stdlib only)
FILTER_JS = FILTER_JS.replace("__GROUPS__", json.dumps({k: list(v) for k, v in _GROUPS.items()}))


def frames_tip(e):
    """Hover of the duration: the most detection frames the site's equipment allows (frames_max), '' if unknown."""
    n = e.get("frames")
    if n is None or not e.get("dur"):
        return ""
    t = (f"up to {n:.0f} detection frames across the drop with the site's telescope and camera "
         f"(exposure {e['dur'] / max(n, 1e-9):.2f} s each)" if n >= 1 else
         "the star is too faint for this equipment even with the whole duration as one exposure")
    return f' title="{esc(t)}"'


def frames_fill(events, meta):
    """frames_max (screen.frames_max) for events of older searches without it: from the equipment of the row's site
    (favorites) or of the page's run (meta 'equipment': aperture_cm, mag_adjust)."""
    from pysyzygos import screen
    for e in events:
        if e.get("frames") is not None or e.get("dur") is None or e.get("mag") is None:
            continue
        s = e.get("site") if (e.get("site") or {}).get("aperture_cm") else meta.get("equipment") or {}
        if s.get("aperture_cm"):
            e["frames"] = screen.frames_max(e["dur"], e["mag"], e.get("ext") or 0.0,
                                            dict(aperture=float(s["aperture_cm"]), mag_adjust=float(s.get("mag_adjust") or 0)))


def to_html(events, meta):
    NO_MOON[0] = bool(events) and all(off_earth(e) for e in events)    # (Mars, space: no Moon column)
    frames_fill(events, meta)
    on = lambda key: ' sorted-asc' if meta.get("sort", "date") == key else ""
    fav, pick = meta.get("favorites"), meta.get("pick")
    # results of several sites in one list (Automation, searches at several sites): a Site column as the favorites'
    site_col = (not fav and meta.get("layout") not in ("observed", "bodies", "moon")
                and len({e.get("site_name") or "" for e in events}) > 1)
    for e in events:
        e["site_col"] = site_col
    head = (('' if pick or not fav else '<th><input type="checkbox" id="favall" aria-label="Select all"></th>')
            + '<th data-k>Asteroid</th><th data-k title="Site the event was predicted for">Site</th>'
            if fav or site_col else '<th data-k>Asteroid</th>') + (
            f'<th class="{on("date").strip()}" data-k id="evtimehead">Event time (UT)</th>'
            f'<th class="num{on("mag")}" data-k title="Gaia G magnitude of the star">Star mag</th>'
            '<th class="num" data-k title="Magnitude drop with the star fully covered">Mag drop</th>'
            '<th class="num" data-k title="Maximum duration (centre line), seconds">Max dur (s)</th>'
            '<th data-k title="Star altitude and compass direction at closest approach">Altitude' + AZ_SWITCH + '</th>'
            + ('' if NO_MOON[0] else '<th data-k title="Moon distance from the star; shown while the Moon is up">Moon dist</th>') +
            '<th class="num" data-k title="Distance of the observer from the shadow centre line (' + DIST_HEAD[DISTANCE] + ')">Shadow dist</th>'
            '<th class="num" data-k title="Chance that the shadow covers your site, from the shadow distance, the shadow '
            'radius and the 1-sigma path uncertainty">Chance</th>'
            + ('<th data-k title="Status; the note flag marks events with a note (hover it)">Status</th>'
               if fav else "")
            + '<th title="☆ favorites and KStars (when opened from the GUI), Map: shadow path, Preview: star field, '
            'KML: ground track for Google Earth">Tools</th>')
    if meta.get("layout") == "observed":                         # the Occult archive: observed events
        head = ('<th data-k>Asteroid</th>'
                f'<th class="{on("date").strip()}" data-k title="The archive\'s reference time, UT">Event time (UT)</th>'
                f'<th class="num{on("mag")}" data-k title="Gaia G magnitude of the star">Star mag</th>'
                '<th class="num" data-k title="Longest observed chord, seconds">Max dur (s)</th>'
                '<th class="num" data-k title="Positive chords / observers (misses)">Chords</th>'
                '<th data-k title="Quality of the fit to the chords">Fit</th>'
                '<th class="num" data-k title="Fitted ellipse, km">Size (km)</th>'
                '<th data-k title="Satellite seen in this event; CBET that announced its discovery">Satellite</th>'
                '<th class="num" data-k title="Observed minus predicted (PySyzygos, obs-check): the chords\' mid-times '
                'at the observers\' sites (median, s; each on hover), else the archive\'s fitted centre">Obs \u2212 pred</th>')
        body = "".join(html_row_observed(e) for e in events)
    elif meta.get("layout") == "moon":                             # lunar occultations: D and R at the site
        head = (f'<th data-k>{"Body" if meta.get("transits") else "Star"}</th>'
                + '<th data-k title="Site the event was computed for; Map…, Graze… and ☆ act on this site\'s row">Site</th>' +
                (f'<th class="{on("date").strip()}" data-k title="The site\'s Mars Sol Date (and the mission\'s sol)">'
                 f'Sol date</th><th data-k title="First contact C1 and C2, local mean solar time at the site">C1 / C2 '
                 f'(LMST)</th><th data-k title="C4 and C3, local mean solar time">C4 / C3 (LMST)</th>'
                 if meta.get("mars_times") == "all" else
                 f'<th class="{on("date").strip()}" data-k title="Date (UT); for a site on Mars its Mars Sol Date">Date '
                 f'(UT) / sol</th><th data-k title="First contact C1 and C2: UT; for a site on Mars its local mean solar '
                 f'time, marked LMST">C1 / C2</th><th data-k title="C4 and C3, as C1 / C2">C4 / C3</th>'
                 if meta.get("mars_times") == "mixed" else
                 f'<th class="{on("date").strip()}" data-k title="Date of the disappearance, UT">Date</th>'
                 '<th data-k title="Disappearance (D): time UT, limb (dark/bright), position angle PA and cusp angle CA '
                 '(+ dark limb, - bright limb; N/S: the nearer cusp); greyed: not observable with the limits">D (UT)</th>'
                 '<th data-k title="Reappearance (R), as D">R (UT)</th>') +
                '<th class="num" data-k title="From D to R">Duration</th>'
                f'<th class="num{on("mag")}" data-k title="Gaia G magnitude of the star (Hipparcos-only stars: from V '
                f'and V-I)">Star mag</th>'
                '<th data-k title="Moon altitude and direction at the listed contact">Altitude' + AZ_SWITCH + '</th>'
                '<th class="num" data-k title="Sun altitude at the listed contact">Sun</th>'
                '<th class="num" data-k title="Illuminated fraction of the Moon; + waxing, − waning">Moon</th>'
                '<th>Tools</th>')
        body = "".join(html_row_moon(e) for e in events)
    elif meta.get("layout") == "bodies":                           # planets & moons: contact times
        head = ('<th data-k>Body</th>'
                f'<th class="{on("date").strip()}" data-k title="Date and disappearance (D) at the site, UT">D (UT)</th>'
                '<th data-k title="Closest approach of the star to the centre, UT">Closest (UT)</th>'
                '<th data-k title="Reappearance (R) at the site, UT">R (UT)</th>'
                '<th class="num" data-k title="From D to R at the site">Duration</th>'
                f'<th class="num{on("mag")}" data-k title="Gaia G magnitude of the star">Star mag</th>'
                '<th data-k title="Star altitude and compass direction at closest approach">Altitude' + AZ_SWITCH + '</th>'
                + ('' if NO_MOON[0] else '<th data-k title="Moon distance from the star; shown while the Moon is up">Moon dist</th>') +
                '<th class="num" data-k title="Distance of the observer from the shadow centre line (' + DIST_HEAD[DISTANCE] + ')">Shadow dist</th>'
                '<th class="num" data-k title="Chance that the shadow covers your site">Chance</th>'
                '<th>Tools</th>')
        body = "".join(html_row_body(e) for e in events)
    else:
        body = "".join(html_row(e) for e in events)
    table = (filter_bar(meta.get("groups"), meta.get("nres"), kept=meta.get("layout") == "moon") + f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
             if events else '<div class="wrap"><div class="empty">No events match.</div></div>')
    if fav and not pick:
        opts = "".join(f"<option>{esc(x)}</option>" for x in meta.get("statuses", ()))
        table = (f'<div class="favbar"><span id="favcount">0 selected</span>'
                 f'<label>status <select id="favstatus">{opts}</select></label>'
                 f'<button class="mapbtn" id="favsetst" type="button">Set status</button>'
                 f'<button class="mapbtn" id="favsetmemo" type="button" title="Write a memo for the selected '
                 f'events (empty: remove it)">Set memo</button>'
                 f'<button class="mapbtn" id="favdel" type="button">Remove selected</button>'
                 f'<button class="mapbtn" id="favpast" type="button" title="Remove every favorite whose event is '
                 f'before today (UTC)">Remove past events</button>'
                 f'<button class="mapbtn" id="favobs" type="button" title="Move every past event marked observed (any '
                 f'outcome) into a saved list of your choice (Lists in the GUI: load it again any time)">Move past '
                 f'observed to list…</button>'
                 f'<label title="Event times in UT, in this computer\'s time zone (Local), or in the time zone of each '
                 f'event\'s site (Site; looked up once per site), with daylight saving time">times '
                 f'<select id="favtime"><option value="ut">UT</option><option value="local">Local</option>'
                 f'<option value="site">Site</option></select></label>' +
                 f'</div>' + table)
    n_kml = sum(1 for e in events if e["kml"])
    owc_js = OWC_JS if 'class="owc"' in table else ''                 # right-click: look up again (GUI)
    n_moon = 'data-moonsrc="' in table                     # a '+moon?' with Gaia's model: its picture (MOONVIEW_JS)
    n_prev = sum(1 for e in events if e.get("preview") or (e.get("rec") or {}).get("d_preview")
                 or (e.get("rec") or {}).get("r_preview"))
    paths = meta.get("paths") or {}
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(meta['title'])}</title><style>{CSS}{FILTER_CSS}{MAP_CSS if paths or n_prev or n_moon else ''}</style>{LEAFLET_TAGS if paths else ''}</head>
<body><main>
<h1>{esc(meta['title'])}</h1>
<p class="sub">{len(events)} events{esc(meta['span'])} · {esc(meta['observer'])} · {esc(meta.get('times', 'times in UT'))} · generated {esc(meta['generated'])} · {n_kml} map file{'s' if n_kml != 1 else ''}</p>
{info_html(meta.get("info"))}{f'<p class="sqlnote">{esc(meta["sql"])}</p>' if meta.get("sql") else ''}
{table}
<details class="notesbox" id="pyonotes" open><summary>Columns and marks explained</summary>
<ul class="notes">
<li>Star magnitude is Gaia G. The drop assumes the star is fully covered and ignores the star's angular size and diffraction, so bright stars and very small bodies can show a smaller real drop.</li>
<li><b>+moon</b> after an asteroid: it has known satellites (W. R. Johnston's compilation, NASA PDS 2019; "+moon?": only reported in an occultation, not confirmed); hover for their sizes and distances. A satellite casts its own shadow, somewhere within the dotted "satellite zone" lines on the map (its distance from the asteroid plus its radius): observers outside the main path may see a short extra event. Newer discoveries: Johnston's Archive (johnstonsarchive.net).</li>
<li><b>\u26a0</b> after a drop: a close or double star. The number is the drop with the light of neighbours within a few arcseconds, which stays in the camera image when the star is covered; hover for details (neighbours from the local catalog; with the online check also Gaia's double-star hints and neighbours the catalog leaves out).</li>
<li><span class="sizeest">size est.</span> after an asteroid: no measured diameter; its size is estimated from H with an assumed albedo, so diameter, duration and shadow width are uncertain by a factor of about 1.7 (typical for small asteroids, H above ~15).</li>
<li>Chance: the probability that the shadow covers your site, from the shadow distance, the shadow radius and the path uncertainty (1 sigma: JPL Horizons' 3-sigma position uncertainty / 3, else the default). It assumes the size is right; an uncertain size ("size est." after the asteroid) or a far-future event (large uncertainty) makes it a rough guide. Check again as the date approaches: the orbit, and with it the chance, improves.</li>
<li>{DIST_NOTE[DISTANCE]} "Inside" means within the shadow radius; otherwise it is the gap to the shadow edge. Radius comes from the size lookup (hover the asteroid name).</li>
<li>Altitude is the star's altitude at closest approach. The Moon is shown only while above the horizon. Click a column heading to sort.</li>
<li>Map shows the path on an interactive map (needs internet for the map tiles) and links the closest centre-line point in Google Maps. Google Maps itself cannot load a local KML file: use the KML link with Google Earth, or import it in My Maps (Create a new map, then Import).</li>
</ul>
</details>
</main>{DIALOG if paths else ''}<script>{JS}</script>{map_script(paths, meta) if paths else ''}{PREVIEW_DIALOG if n_prev or n_moon else ''}{MOONVIEW_JS if n_moon else ''}{TOAST_JS}{owc_js}{horizon_js(events, meta)}{FILTER_JS}{AZ_JS}{(FAVPAGE_CSS if fav else "") + PICK_JS if pick else FAVPAGE_JS if fav else FAV_JS}{OBS_JS if meta.get("layout") == "observed" and not pick else ""}{MOONMAP_JS if meta.get("layout") == "moon" else ""}{KSTARS_JS.replace("__SITE__", json.dumps(meta.get("site")))}</body></html>
"""


# ---------------------------------------------------------------- Markdown

def to_markdown(events, meta):
    out = [f"# {meta['title']}", "",
           f"{len(events)} events{meta['span']} · {meta['observer']} · {meta.get('times', 'times in UT')} · generated {meta['generated']}", ""]
    out += [f"- **{k}:** {v}" for k, v in (meta.get("info") or [])] + ([""] if meta.get("info") else [])
    out += ["| Asteroid | Event time (UT) | Star mag (G) | Mag drop | Max dur (s) | Altitude | Moon dist | Shadow dist | Chance | Calc (s) | Files |",
            "|---|---|---:|---:|---:|---|---|---:|---:|---:|---|"]
    for e in events:
        if e["miss"] is None:
            off = "—"
        elif e["margin"] is not None and e["margin"] <= 0:
            off = f"inside ({e['miss']:.1f} km)"
        else:
            off = f"{e['miss']:.1f} km" + (f" ({e['margin']:.1f} outside)" if e["margin"] is not None else "")
        kml = " ".join(x for x in (f"[KML]({e['kml']})" if e["kml"] else "", f"[Preview]({e['preview']})"
                                   if e.get("preview") else "") if x) or "—"
        from pysyzygos import binaries
        star = " \\*" if size_estimated(e) else ""                      # size from H only (footnote)
        star += f" {binaries.short(e['tid'])}" if binaries.short(e["tid"]) else ""   # known satellites
        dbl = (" \u26a0" + (f" {e['drop_blend']:.2f}" if e.get("drop_blend") is not None else "")) if e.get("dhint") else ""
        sf = (f" \u26a0 star \u00b1{star_uncertain(e):.0f} km ({e['sflag']})" if star_uncertain(e)
              else f" \u2691 {e['sflag']}" if e.get("sflag") else "")
        sf += f" {twilight_text(e.get('sun'))}" if twilight_text(e.get("sun")) else ""
        out.append(f"| {e['label']}{star} | {fmt_time(e['when'])} | {fmt(e['mag'])}{sf} | {fmt(e['drop'])}{dbl} | {fmt(e['dur'])} "
                   f"| {alt_text(e)} | {moon_text(e)} | {off} | {chance_text(e)} | {fmt(e['calc'])} | {kml} |")
    if any(size_estimated(e) for e in events):
        out.append("\n\\* size estimated from H with an assumed albedo (no measured diameter): diameter, duration and "
                   "shadow width uncertain by a factor of about 1.7.")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- main

def load_config_observer(csv_path):
    try:
        from pysyzygos import config as cfg
        return getattr(cfg, "LAT", None), getattr(cfg, "LON", None), getattr(cfg, "map_dir", None)
    except (ImportError, SystemExit, OSError):           # no usable configuration: no observer position
        return None, None, None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Turn PySyzygos hits_log.csv into an HTML or Markdown event list.")
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("csv", help="hits_log.csv written by PySyzygos")
    ap.add_argument("-o", "--output", help="output file (default: hits_report.html / .md next to the CSV)")
    ap.add_argument("--format", choices=("html", "md"), help="default: from the output extension, else html")
    ap.add_argument("--kml-dir", help="folder with the KML files (default: map_dir from pysyzygos_config, else ./maps)")
    ap.add_argument("--lat", type=float, help="observer latitude, deg north (for the compass direction)")
    ap.add_argument("--lon", type=float, help="observer longitude, deg east (negative = west)")
    ap.add_argument("--max-miss", type=float, help="only events whose centre-line distance is below this (km)")
    ap.add_argument("--distance", choices=("ground", "plane"), default=None,
                    help="shadow distance on the ground (default) or in the fundamental plane (GUI: System tab)")
    ap.add_argument("--min-drop", type=float, help="only events with at least this magnitude drop")
    ap.add_argument("--sort", choices=("mag", "date"), default="mag",
                    help="row order: mag = brightest star first (default), date = by event time")
    ap.add_argument("--title", help="page title (default: by layout)")
    ap.add_argument("--layout", choices=["auto", "asteroids", "bodies", "observed", "moon"], default="auto",
                    help="table layout: asteroids, or planets & moons with contact times (auto: bodies if all are)")
    ap.add_argument("--no-embed", action="store_true", help="do not embed the KML paths and map viewer in the HTML page")
    ap.add_argument("--where", help="only events matching this SQL condition on the results database's view hits, e.g. "
                                    "\"mag < 11 AND chance > 30\" (columns: pysyzygos.db HITS; GUI Results: SQL filter)")
    ap.add_argument("--db", help="results database for --where (default: config results_db next to the CSV)")
    ap.add_argument("--list", default="main", help="results list for --where: main (default) or bodies")
    ap.add_argument("--tile-url", default=U.URL_OSM_TILES,
                    help="tile URL template for the embedded map (default: OpenStreetMap, fine for light personal use)")
    a = ap.parse_args(argv)
    global DISTANCE
    DISTANCE = a.distance or DISTANCE

    cfg_lat, cfg_lon, cfg_maps = load_config_observer(a.csv)
    lat = a.lat if a.lat is not None else cfg_lat
    lon = a.lon if a.lon is not None else cfg_lon
    fmt_name = a.format or ("md" if (a.output or "").lower().endswith(".md") else "html")
    out = a.output or os.path.join(os.path.dirname(os.path.abspath(a.csv)), "hits_report." + fmt_name)
    out_dir = os.path.dirname(os.path.abspath(out))
    kml_dir = a.kml_dir or cfg_maps or "maps"
    if lat is None or lon is None:
        print("note: no observer position (pysyzygos_config.py or --lat/--lon): compass directions omitted", file=sys.stderr)

    if os.path.isfile(a.csv):
        rows, skipped = read_log(a.csv)
    elif os.path.isfile(os.path.splitext(a.csv)[0] + ".runs.jsonl"):
        rows, skipped = [], 0                     # the last run found no events: report it (header with the run's site)
        print(f"note: {a.csv} does not exist: the last run logged no events", file=sys.stderr)
    else:
        sys.exit(f"{a.csv} not found")
    events, bad = [], 0
    for r in rows:
        try:
            events.append(build_event(r, lat, lon, kml_dir, out_dir))
        except (KeyError, ValueError) as ex:
            bad += 1
            print(f"skipping unreadable row ({ex!r}): {r.get('target_id', '?')} {r.get('best_utc', '?')}", file=sys.stderr)
    if not (events and all((e["rec"].get("source") or "") == "Occult archive" for e in events)):
        events = dedupe(events)                          # reruns of a search; archive events are each their own
    n_all, sql_note = len(events), ""
    if a.where:                                          # only the events the condition selects (read-only query)
        from pysyzygos import db
        path = a.db
        if not path:
            try:
                from pysyzygos import config as cfg
                path = getattr(cfg, "results_db", db.DEFAULT)
            except Exception:
                path = db.DEFAULT
            path = path if os.path.isabs(path) else os.path.join(os.path.dirname(os.path.abspath(a.csv)), path)
        try:
            keys = {(t.strip(), u[:19]) for t, u in db.where_keys(path, a.where, a.list)}
        except ValueError as ex:
            sys.exit(f"SQL filter not usable: {ex}")
        events = [e for e in events if (e["tid"], e["utc"][:19]) in keys]
        sql_note = f"SQL filter: {a.where} ({len(events)} of {n_all} events)"
        print(sql_note)
    if a.max_miss is not None:
        events = [e for e in events if e["miss"] is not None and e["miss"] <= a.max_miss]
    if a.min_drop is not None:
        events = [e for e in events if e["drop"] is not None and e["drop"] >= a.min_drop]
    if a.sort == "mag":                                  # brightest first, unknown magnitudes last, ties by time
        events.sort(key=lambda e: (e["mag"] is None, e["mag"] if e["mag"] is not None else 0.0, e["when"]))
    else:
        events.sort(key=lambda e: e["when"])

    sites = run_sites(a.csv)                             # each event its own site (planetarium, horizon, equipment)
    last_site = ((read_last_run(a.csv) or {}).get("site") or {}).get("name") or ""
    for e in events:
        if not e.get("site") and e.get("site_name") in sites:
            e["site"] = sites[e["site_name"]]
    paths = {}
    if fmt_name == "html" and not a.no_embed:
        for e in events:
            gk = str(e["rec"].get("graze_kml") or "").strip()     # a Moon event's graze lines (graze.py)
            if gk:
                gk_abs = gk if os.path.isabs(gk) else os.path.join(out_dir, gk)
                if os.path.isfile(gk_abs):
                    try:
                        key = os.path.splitext(os.path.basename(gk_abs))[0]
                        paths[key] = kml_to_data(gk_abs)
                        e["gkey"] = key
                    except (ET.ParseError, ValueError, OSError):
                        pass
            if e["kml_abs"]:
                key = os.path.splitext(os.path.basename(e["kml_abs"]))[0]
                try:
                    paths[key] = kml_to_data(e["kml_abs"])
                    if str((e.get("rec") or {}).get("site_body") or "") == "mars":   # its own tiles (MAP_JS)
                        paths[key]["tiles"] = U.URL_MARS_TILES
                    if e.get("site_name") and e["site_name"] != last_site:
                        paths[key]["othersite"] = True
                    e["pkey"] = key
                except (ET.ParseError, ValueError, OSError) as ex:
                    print(f"could not read {e['kml_abs']} for the map ({ex}); the KML link is kept", file=sys.stderr)

    span = ""
    if events:
        span = f" from {min(e['when'] for e in events):%Y-%m-%d} to {max(e['when'] for e in events):%Y-%m-%d}"
    observer = f"observer {abs(lat):.4f}°{'N' if lat >= 0 else 'S'} {abs(lon):.4f}°{'E' if lon >= 0 else 'W'}" \
        if lat is not None and lon is not None else "observer position not set"
    run = read_last_run(a.csv)
    body = ((run or {}).get("site") or {}).get("body") or "earth"
    if run and (run.get("kind") or "") not in ("moon", "transit") and body == "space":
        observer = f"observer in space: {(run.get('site') or {}).get('observer', '')}"
        lat = lon = None                                          # (no pin on a map)
    times_label, mars_times = "times in UT", ""
    on_mars = [str((e.get("rec") or {}).get("site_body") or "") == "mars" for e in events]
    if run and run.get("kind") == "transit" and any(on_mars) and not all(on_mars):
        times_label, mars_times = "times in UT, on Mars in its local mean solar time (LMST)", "mixed"
    elif run and run.get("kind") == "transit" and (all(on_mars) if events else body == "mars"):   # Mars time (mars.py)
        times_label, mars_times = "times in Mars local mean solar time (LMST)", "all"
        sols = [int(float(e["rec"]["mars_sol_date"])) for e in events if str((e.get("rec") or {}).get("mars_sol_date")
                                                                             or "").strip() not in ("", "None")]
        span = f" from Mars Sol Date {min(sols)} to {max(sols)}" if sols else span
    if run and run.get("site"):                                  # the run's site wins over the current config
        lat, lon = run["site"]["lat"], run["site"]["lon"]
        observer = f"site {run['site']['name']}"
    names = sorted({e.get("site_name") for e in events if e.get("site_name")})
    info = header_info(run, lat, lon)
    if len(names) > 1:                                           # the header's lines are the last run's
        observer = f"{len(names)} sites"
        info = [("Sites", f"{', '.join(names)}. The lines below are those of the last run, at "
                          f"{last_site or 'the last site'}")] + info
    layout = a.layout if a.layout != "auto" else ("bodies" if events and all(e.get("body") for e in events)
                                                     else "asteroids")
    if run and run.get("kind") in ("moon", "transit") or events and all(e["tid"] == "L:Moon" for e in events):
        layout = "moon"
    if run and run.get("kind") == "observed":
        layout = "observed"
        observer = "observed events (Occult archive)"
    a.title = a.title or ("Observed asteroid occultations (IOTA / Occult archive)" if layout == "observed" else
                          "PySyzygos planet and moon occultations" if layout == "bodies" else
                          "PySyzygos transits of the Sun" if (run or {}).get("kind") == "transit" else
                          "PySyzygos lunar occultations, anywhere on Earth" if layout == "moon" and (run or {}).get("scope") == "earth" else
                          "PySyzygos lunar occultations" if layout == "moon"
                          else "PySyzygos asteroid occultation events")
    meta = dict(times=times_label, mars_times=mars_times, title=a.title, layout=layout, transits=(run or {}).get("kind") == "transit", span=span, sort=a.sort, sql=sql_note, info=info, observer=observer, generated=datetime.now().strftime("%Y-%m-%d %H:%M"),
                paths=paths, tiles=a.tile_url, obs=[lat, lon] if lat is not None and lon is not None else None,
                site_name=((run or {}).get("site") or {}).get("name", ""),
                equipment=(run or {}).get("site") or {},
                site=dict(lat=lat, lon=lon, ele=(run or {}).get("site", {}).get("ele", 0.0))
                if lat is not None and lon is not None else None)
    text = to_markdown(events, meta) if fmt_name == "md" else to_html(events, meta)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"{len(events)} events -> {out}" + (f"  ({skipped + bad} unreadable rows skipped)" if skipped + bad else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
