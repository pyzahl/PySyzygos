"""moonpos.py - where an asteroid's moons are at an event, on request (the favorites panel's "Moons at the event").

Sources with a phase (the moon's place on its orbit at a given time), best first:
  jpl      JPL Horizons' own ephemerides of each body (components.KNOWN: 7 systems; components.available asks)
  miriade  IMCCE's Miriade service, moons from the Genoide database (name '<system>/<moon>', e.g. 22/linus):
           the moon's offset from the primary on the sky (arcsec) and along the line of sight (km)
  occult   D. Herald's orbit elements in Occult's BinaryAsteroids.csv (optional Occult data add-on, occultdata.py):
           a, P, e, i, node, peri, mean anomaly at an epoch, ecliptic or equatorial; only rows with all of them
Moons with a period only (Johnston's list, most of Occult's) or Gaia DR4 candidates (no phase) cannot be placed.

Everything here is plain arithmetic and web requests (no SPICE): the favorites panel runs it in the GUI process.
The moon's offset from the predicted body is taken as seen from the Earth's center (the parallax of a site changes
it by far less than a km) and lies in the sky plane, so its shadow falls with the same offset on the fundamental
plane: x east, y north, z toward the star (as everywhere).

    sources(number)                  which sources can place the moons, and why not
    compute(record, source)          dict(source, computed, moons [...], errors [...]) with the site pass of each moon
    occult_offsets(record, rows)     the moons' offsets from Occult's elements (pure)
    site_pass(record, moon)          across/along offset, time shift, miss distance and D/R at the site (pure)
    markdown(results)                the GUI's table
"""
from pysyzygos.version import __version__
from pysyzygos import urls as U
from pysyzygos.constants import AU_KM, ARCSEC_PER_RAD, OBLIQUITY_J2000_ARCSEC
from datetime import datetime, timedelta, timezone
import json
import math
import re

SOURCES = {"jpl": "JPL Horizons (each body's own ephemeris)",
           "miriade": "IMCCE Miriade (Genoide database)",
           "occult": "Occult's orbit elements (D. Herald)"}
ORDER = ("jpl", "miriade", "occult")
OCCULT_KEYS = ("a_km", "period_d", "i", "epoch_jd", "M", "node")   # needed for a phase (e, peri: 0 when empty)
TIMEOUT_S = 40


def _f(v):
    """A value as a float, None for empty or NaN."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def _utc(record):
    """The event's time (closest approach) as an aware datetime.

    record: dict, the event's record (best_utc 'YYYY-MM-DDTHH:MM:SS.sss')
    Returns: datetime (UTC)
    """
    s = str(record.get("best_utc") or "").strip().replace(" ", "T").rstrip("Z")
    return datetime.fromisoformat(s[:26]).replace(tzinfo=timezone.utc)


def _jd(t):
    """Julian date (UTC) of an aware datetime."""
    return 2440587.5 + t.timestamp() / 86400.0


def _clean(name):
    """'I Linus' -> 'Linus'; '-' and '' -> ''."""
    n = re.sub(r"^(I|II|III|IV|V|VI)\s+", "", str(name or "")).strip()
    return "" if n in ("-", "?") else n


def moon_list(number, occult_base=None):
    """The asteroid's known moons with name and radius: Occult's list first (it has the newer names), then
    Johnston's satellites not in it.

    number: str or int, the asteroid number
    occult_base: str or None, the Occult data folder (occultdata.folder's base)
    Returns: list of dict(name, r_km or None, occult row or None)
    """
    from pysyzygos import binaries, occultdata
    out = []
    try:
        rows = occultdata.binaries(number, occult_base)
    except OSError:
        rows = []
    for row in rows:
        name = _clean(row.get("satellite"))
        if name:
            out.append(dict(name=name, r_km=(row.get("dia_km") or 0.0) / 2.0 or None, occult=row))
    have = {m["name"].lower() for m in out}
    for c in (binaries.lookup(number) or {}).get("sats", []):
        name = _clean(c.get("companion"))
        if name and name.lower() not in have:
            out.append(dict(name=name, r_km=(c.get("d2_km") or 0.0) / 2.0 or None, occult=None))
    return out


def _occult_ready(row):
    """True when an Occult row has a phase (all of OCCULT_KEYS)."""
    return bool(row) and all(row.get(k) not in (None, "") for k in OCCULT_KEYS) and (row.get("period_d") or 0) > 0


def sources(number, occult_base=None):
    """Which sources can place the asteroid's moons at an event: [dict(key, label, state, note)], best first. state
    'ready' (local data with a phase), 'online' (a web service to ask: JPL for its 7 systems, Miriade for any moon
    with a name), 'none' (with the reason).

    number: str or int, the asteroid number (a binary's body '617+P' counts as its system)
    occult_base: str or None, the Occult data folder
    Returns: list of dict(key, label, state, note)
    """
    from pysyzygos import components, occultdata
    num = components.system(str(number).strip())
    moons = moon_list(num, occult_base)
    out = []
    if num in components.KNOWN:
        out.append(dict(key="jpl", label=SOURCES["jpl"], state="online", note="each body's own orbit (phase included)"))
    else:
        out.append(dict(key="jpl", label=SOURCES["jpl"], state="none",
                        note="no ephemerides of the bodies (only 7 systems have them)"))
    named = [m["name"] for m in moons]
    out.append(dict(key="miriade", label=SOURCES["miriade"], state="online" if named else "none",
                    note=("asks for " + ", ".join(named) + " (not every moon is in its database)") if named else
                    "no moon name known to ask for"))
    ready = [m for m in moons if _occult_ready(m["occult"])]
    if ready:
        now = _jd(datetime.now(timezone.utc))
        ages = [f"{m['name']}: epoch {_year(m['occult']['epoch_jd'])}, "
                f"~{abs(now - m['occult']['epoch_jd']) / m['occult']['period_d']:,.0f} orbits ago" for m in ready]
        out.append(dict(key="occult", label=SOURCES["occult"], state="ready", note="; ".join(ages)))
    elif not occultdata.installed("binaries", occult_base):
        out.append(dict(key="occult", label=SOURCES["occult"], state="none",
                        note="the Occult data add-on (System tab) is not installed"))
    else:
        out.append(dict(key="occult", label=SOURCES["occult"], state="none",
                        note="no orbit with a phase for this asteroid (period only, or not listed)"))
    return out


def _year(jd):
    """The year of a Julian date (for 'epoch 2017')."""
    return (datetime(2000, 1, 1, 12, tzinfo=timezone.utc) + timedelta(days=jd - 2451545.0)).year


# Math: slide FP: sky axes at the star (x east, y north, z toward the star), as moonview.geometry
def sky_axes(record):
    """The fundamental plane's axes at the event's star.

    record: dict, the event's record (star_ra, star_dec deg)
    Returns: (z, x, y) (3,) float unit vectors, J2000: toward the star, east, north
    """
    a, d = math.radians(float(record["star_ra"])), math.radians(float(record["star_dec"]))
    z = (math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d))
    n = math.hypot(z[0], z[1]) or 1.0
    x = (-z[1] / n, z[0] / n, 0.0)
    y = (z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0])
    return z, x, y


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


# Math: MP.1 (slide MP): Kepler orbit from Occult's elements: M = M0 + 360 (t - t0)/P, E - e sin E = M, true anomaly
# nu, r = a (1 - e cos E), u = nu + omega; position = r (cos Om cos u - sin Om sin u cos i, sin Om cos u + cos Om sin u
# cos i, sin u sin i) in the elements' frame (ecliptic: rotated about x by the obliquity)
def occult_vector(row, jd):
    """The moon's position relative to its primary from Occult's orbit elements.

    row: dict, an occultdata.binaries row (a_km, period_d, e, i, epoch_jd, M, peri, node, ref_frame 1 ecliptic / 2
        equatorial)
    jd: float, Julian date of the event
    Returns: (3,) tuple of float, km, J2000 equatorial
    """
    a, P = float(row["a_km"]), float(row["period_d"])
    e = float(row.get("e") or 0.0)
    inc, node = math.radians(float(row["i"])), math.radians(float(row["node"]))
    w = math.radians(float(row.get("peri") or 0.0))
    M = math.radians((float(row["M"]) + 360.0 * (jd - float(row["epoch_jd"])) / P) % 360.0)
    E = M
    for _ in range(50):
        E -= (E - e * math.sin(E) - M) / (1.0 - e * math.cos(E))
    nu = 2.0 * math.atan2(math.sqrt(1.0 + e) * math.sin(E / 2.0), math.sqrt(1.0 - e) * math.cos(E / 2.0))
    r, u = a * (1.0 - e * math.cos(E)), nu + w
    v = (r * (math.cos(node) * math.cos(u) - math.sin(node) * math.sin(u) * math.cos(inc)),
         r * (math.sin(node) * math.cos(u) + math.cos(node) * math.sin(u) * math.cos(inc)),
         r * math.sin(u) * math.sin(inc))
    if int(row.get("ref_frame") or 2) == 1:                      # ecliptic -> equatorial
        ep = math.radians(OBLIQUITY_J2000_ARCSEC / 3600.0)
        v = (v[0], math.cos(ep) * v[1] - math.sin(ep) * v[2], math.sin(ep) * v[1] + math.cos(ep) * v[2])
    return v


def occult_offsets(record, rows, names=None):
    """The moons' offsets from the primary at the event from Occult's elements (rows with a phase only).

    record: dict, the event's record (best_utc, star_ra, star_dec)
    rows: list of dict, occultdata.binaries rows
    names: dict or None, {name lower: r_km} radii to use (moon_list)
    Returns: list of dict(name, east_km, north_km, los_km, r_km, note)
    """
    z, x, y = sky_axes(record)
    jd = _jd(_utc(record))
    out = []
    for row in rows:
        if not _occult_ready(row):
            continue
        v = occult_vector(row, jd)
        name = _clean(row.get("satellite")) or "satellite"
        orbits = abs(jd - float(row["epoch_jd"])) / float(row["period_d"])
        out.append(dict(name=name, east_km=_dot(v, x), north_km=_dot(v, y), los_km=_dot(v, z),
                        r_km=(row.get("dia_km") or 0.0) / 2.0 or (names or {}).get(name.lower()),
                        note=f"orbit epoch {_year(float(row['epoch_jd']))}, {orbits:,.0f} orbits before"))
    return out


def _get_json(url, params, timeout=TIMEOUT_S):
    """GET a JSON answer (requests); raises on HTTP errors (Miriade's 422 'not found' comes back as a dict)."""
    import requests
    r = requests.get(url, params=params, timeout=timeout)
    if r.status_code == 422:
        try:
            return r.json()
        except ValueError:
            pass
    r.raise_for_status()
    return r.json()


def miriade_offsets(record, moons, fetch=None):
    """The moons' offsets from the primary at the event from IMCCE's Miriade (one request per moon).

    record: dict, the event's record (target_id, best_utc)
    moons: list of dict(name, r_km) (moon_list)
    fetch: callable(url, params) -> dict, or None (the web; tests pass a stand-in)
    Returns: (list of dict(name, east_km, north_km, los_km, r_km, note), list of str errors)
    """
    from pysyzygos import components
    fetch = fetch or _get_json
    num = components.system(str(record.get("target_id", "")).strip())
    t = _utc(record).strftime("%Y-%m-%dT%H:%M:%S.%f")[:23]
    out, errors = [], []
    for m in moons:
        name = m["name"].lower().replace(" ", "")
        try:
            d = fetch(U.URL_MIRIADE_EPHEMCC, {"-name": f"a:{num}/{name}", "-ep": t, "-nbd": "1", "-observer": "@500",
                                               "-mime": "json", "-from": "PySyzygos"})
        except Exception as ex:                                   # network or HTTP: say so, go on with the next
            errors.append(f"Miriade, {m['name']}: {type(ex).__name__}: {str(ex)[:100]}")
            continue
        rows = d.get("data") if isinstance(d, dict) else None
        if not rows or rows[0].get("compo_dx") is None:
            msg = str((d or {}).get("message") or "no answer").strip().split(":")[-1].strip()
            errors.append(f"Miriade, {m['name']}: {msg[:100]}")
            continue
        r = rows[0]
        km = float(r["Dobs"]) * AU_KM / ARCSEC_PER_RAD
        author = (((d.get("sso") or {}).get("parameters") or {}).get("author") or "").strip()
        out.append(dict(name=m["name"], east_km=float(r["compo_dx"]) * km, north_km=float(r["compo_dy"]) * km,
                        los_km=float(r.get("compo_dz") or 0.0), r_km=m.get("r_km"),
                        note=f"Genoide solution {(d.get('sso') or {}).get('solution_id', '?')}"
                             + (f" ({author})" if author else "")))
    return out, errors


def _horizons_radec(cmd, t, fetch):
    """Astrometric RA, Dec (deg) and distance (km) of a body from the Earth's center at t (Horizons OBSERVER)."""
    d = fetch(U.URL_JPL_HORIZONS_API, dict(format="json", COMMAND=f"'{cmd}'", EPHEM_TYPE="OBSERVER", CENTER="'500@399'",
                                           TLIST=f"'{t}'", TIME_TYPE="UT", QUANTITIES="'1,20'", ANG_FORMAT="DEG",
                                           EXTRA_PREC="YES", CSV_FORMAT="YES", OBJ_DATA="NO"))
    text = d.get("result", "") or ""
    if "$$SOE" not in text:
        raise ValueError(text.strip().splitlines()[-1][:100] if text.strip() else "no ephemeris")
    row = [c.strip() for c in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines()[0].split(",")]
    nums = [float(c) for c in row[1:] if re.fullmatch(r"-?\d+(\.\d+)?(E[-+]?\d+)?", c)]
    return nums[0], nums[1], nums[2] * AU_KM


def jpl_offsets(record, fetch=None, bodies=None):
    """The bodies' offsets at the event from JPL's own ephemerides of each body, relative to the body the event
    predicts (a body '617+S1', '617+P', or the system point '617': then the primary is listed too).

    record: dict, the event's record (target_id, best_utc)
    fetch: callable(url, params) -> dict, or None (the web)
    bodies: list of dict(kind, naif, name) or None (components.available)
    Returns: (list of dict(name, east_km, north_km, los_km, r_km, note), list of str errors)
    """
    from pysyzygos import components
    fetch = fetch or _get_json
    tid = str(record.get("target_id", "")).strip()
    num = components.system(tid)
    bodies = bodies if bodies is not None else components.available(num)
    if not bodies:
        return [], ["JPL: no ephemerides of this system's bodies"]
    t = _utc(record).strftime("%Y-%m-%d %H:%M:%S.%f")[:23]
    kind = components.kind_of(tid) if components.is_component(tid) else None
    ref = next((b for b in bodies if b["kind"] == kind), None) if kind else None
    try:
        ra0, de0, d0 = _horizons_radec(ref["naif"] if ref else f"{num};", t, fetch)
    except Exception as ex:
        return [], [f"JPL, reference body: {type(ex).__name__}: {str(ex)[:100]}"]
    sizes = components.sizes(num)
    out, errors = [], []
    for b in bodies:
        if ref is not None and b["naif"] == ref["naif"]:
            continue
        try:
            ra, de, d = _horizons_radec(b["naif"], t, fetch)
        except Exception as ex:
            errors.append(f"JPL, {components.short_name(b, num)}: {type(ex).__name__}: {str(ex)[:100]}")
            continue
        dra = ((ra - ra0 + 180.0) % 360.0) - 180.0
        km = d0 / ARCSEC_PER_RAD
        out.append(dict(name=components.short_name(b, num), east_km=dra * math.cos(math.radians(de0)) * 3600.0 * km,
                        north_km=(de - de0) * 3600.0 * km, los_km=d - d0, r_km=sizes.get(b["kind"]),
                        note=("primary; the event is the system point" if ref is None and b["kind"] == "primary" else
                              f"{b['kind']}, JPL body {b['naif']}")))
    return out, errors


# Math: MP.2 (slide MP): the track's direction at the site: at closest approach the shadow moves perpendicular to
# the site's offset (dx, dy) from the axis, m = +-(-dy, dx)/|d| (Earth's rotation included), the sign from the sky motion
def track_direction(record, central_km=0.5):
    """The shadow's direction of motion relative to the site on the fundamental plane (east, north unit vector):
    perpendicular to the site's offset from the axis at closest approach (so the site's own motion, the Earth's
    rotation, is in it), turned to the side of the asteroid's motion on the sky; for a central event (offset below
    central_km) the sky motion itself.

    record: dict, the event's record (motion_ra_ash, motion_dec_ash "/h; offset_east_km, offset_north_km km)
    central_km: float, km
    Returns: (east, north) floats, or None without the sky motion
    """
    mra, mde = _f(record.get("motion_ra_ash")), _f(record.get("motion_dec_ash"))
    if mra is None or mde is None or not (mra or mde):
        return None
    n0 = math.hypot(mra, mde)
    sky = (mra / n0, mde / n0)
    dx, dy = _f(record.get("offset_east_km")), _f(record.get("offset_north_km"))
    if dx is None or dy is None or math.hypot(dx, dy) < central_km:
        return sky
    d = math.hypot(dx, dy)
    m = (-dy / d, dx / d)
    return m if m[0] * sky[0] + m[1] * sky[1] >= 0 else (-m[0], -m[1])


# Math: MP.3 (slide MP): the moon's shadow at the site: offset q (east, north) on the plane, motion m, n = left of m,
# observer o = -(offset_east, offset_north) at closest approach; miss = |(o - q).n|, time shift dt = -(q.m)/v,
# chord 2 sqrt(r^2 - miss^2)/v
def site_pass(record, moon):
    """Where the moon's shadow passes the site: across and along the track, the time shift from the event, the miss
    distance and, when it covers the site, the disappearance and reappearance times.

    record: dict, the event's record (motion_ra_ash/motion_dec_ash "/h, speed_kms (relative to the site),
        offset_east_km/offset_north_km: the axis minus the observer, best_utc); the direction: track_direction
    moon: dict(east_km, north_km, r_km, ...) of the *_offsets functions
    Returns: dict(across_km (+ left of the motion), along_km (+ ahead), dt_s, miss_km, covered bool, dur_s, d_utc,
        r_utc) (None where the record lacks the numbers)
    """
    v = _f(record.get("speed_kms"))
    m = track_direction(record)
    if m is None:
        return dict(across_km=None, along_km=None, dt_s=None, miss_km=None, covered=False, dur_s=None, d_utc="",
                    r_utc="")
    nl = (-m[1], m[0])
    q = (moon["east_km"], moon["north_km"])
    across, along = q[0] * nl[0] + q[1] * nl[1], q[0] * m[0] + q[1] * m[1]
    dx, dy = _f(record.get("offset_east_km")), _f(record.get("offset_north_km"))
    out = dict(across_km=across, along_km=along, dt_s=-along / v if v else None, miss_km=None, covered=False,
               dur_s=None, d_utc="", r_utc="")
    if dx is None or dy is None:
        return out
    obs_across = -dx * nl[0] - dy * nl[1]
    miss = abs(obs_across - across)
    out["miss_km"] = miss
    r = moon.get("r_km")
    if r and v and miss < r:
        dur = 2.0 * math.sqrt(r * r - miss * miss) / v
        tc = _utc(record) + timedelta(seconds=out["dt_s"])
        fmt = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:22]
        out.update(covered=True, dur_s=dur, d_utc=fmt(tc - timedelta(seconds=dur / 2.0)),
                   r_utc=fmt(tc + timedelta(seconds=dur / 2.0)))
    return out


def live_source(number, occult_base=None):
    """The source for a picture made at a click (the results' bubble, no favorite with computed places): 'jpl' for
    the systems with JPL's per-body ephemerides, 'occult' where Occult's elements give a phase (local), else None
    (Miriade is asked only from the favorites' section: many moons are not in its database).

    number: str or int, the asteroid number or a body target ('617+S1')
    occult_base: str or None, the Occult data folder
    Returns: str or None
    """
    from pysyzygos import components
    num = components.system(str(number).strip())
    if num in components.KNOWN:
        return "jpl"
    try:
        if any(_occult_ready(m["occult"]) for m in moon_list(num, occult_base)):
            return "occult"
    except OSError:
        pass
    return None


def compute(record, source, occult_base=None, fetch=None, bodies=None):
    """The moons' places at the event from one source, each with its pass at the site.

    record: dict, the event's record
    source: str, 'jpl', 'miriade' or 'occult'
    occult_base: str or None, the Occult data folder
    fetch: callable(url, params) -> dict, or None (the web)
    bodies: list or None, JPL's bodies (components.available; tests)
    Returns: dict(source, label, computed (UTC ISO), utc (the event), version, moons [dict(name, east_km, north_km,
        los_km, r_km, note, across_km, along_km, dt_s, miss_km, covered, dur_s, d_utc, r_utc)], errors [str])
    """
    from pysyzygos import components
    num = components.system(str(record.get("target_id", "")).strip())
    moons = moon_list(num, occult_base)
    if source == "occult":
        found = occult_offsets(record, [m["occult"] for m in moons if m["occult"]],
                               {m["name"].lower(): m["r_km"] for m in moons})
        errors = [] if found else ["Occult: no orbit with a phase for this asteroid"]
    elif source == "miriade":
        found, errors = miriade_offsets(record, moons, fetch) if moons else ([], ["no moon name known to ask for"])
    elif source == "jpl":
        found, errors = jpl_offsets(record, fetch, bodies)
    else:
        raise ValueError(f"unknown source {source!r}")
    for m in found:
        m.update(site_pass(record, m))
    return dict(source=source, label=SOURCES[source], computed=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
                utc=str(record.get("best_utc") or ""), version=__version__, moons=found, errors=errors)


def markdown(results):
    """The favorites panel's table of computed moon places: one row per source and moon.

    results: dict {source: compute() result} (the favorite's 'moons')
    Returns: str (Markdown) or ''
    """
    rows = []
    for key in ORDER:
        res = (results or {}).get(key)
        if not res:
            continue
        for m in res.get("moons", []):
            side = ("—" if m.get("across_km") is None else
                    f"{abs(m['across_km']):.0f} km {'left' if m['across_km'] > 0 else 'right'}, "
                    f"{abs(m['along_km']):.0f} km {'ahead' if m['along_km'] > 0 else 'behind'}")
            dt = "—" if m.get("dt_s") is None else f"{m['dt_s']:+.1f} s"
            at = ("**covers your site**: " + m["d_utc"][11:22] + " – " + m["r_utc"][11:22] + f" ({m['dur_s']:.1f} s)"
                  if m.get("covered") else ("—" if m.get("miss_km") is None else f"misses by {m['miss_km']:.0f} km"))
            size = f"{2 * m['r_km']:.0f} km" if m.get("r_km") else "?"
            rows.append(f"| {m['name']} | {key} | {side} | {dt} | {at} | {size} | {m.get('note', '')} |")
        for e in res.get("errors", []):
            rows.append(f"| — | {key} | {e} | | | | |")
    if not rows:
        return ""
    head = ("| Moon | Source | Offset from the predicted body (across, along the track) | Time | At your site | "
            "Size | Orbit |\n|---|---|---|---|---|---|---|\n")
    return head + "\n".join(rows)


# Math: MP.4 (slide MP): the satellite seen in an archived occultation: separation s (mas) at position angle PA
# (north through east) from the primary, at the asteroid's distance D: east = s sin PA, north = s cos PA, times
# D / (1000 * 206265) km per mas
def archive_moons(record, fetch=None, step_s=300.0):
    """The moon of an archived occultation (Occult's satellite fit: sat_sep_mas, sat_pa_deg, sat_dia_km) as a placed
    moon, and the asteroid's motion on the sky at the event from JPL Horizons (the archive does not keep it), so that
    the moon picture can show the observed moon against Gaia DR4's orbits.

    record: dict, the archive's record (target_id, best_utc, dist_au, sat_*)
    fetch: callable(url, params) -> dict, or None (the web)
    step_s: float, s, half the time step for the sky motion
    Returns: (record with motion_ra_ash, motion_dec_ash "/h added (the same record when not fetched), dict(moons=[dict(
        name, east_km, north_km, los_km, r_km, note, across_km, along_km)], errors=[str]))
    """
    errors, moons = [], []
    rec = dict(record)
    num = components_system(str(record.get("target_id", "")).strip())
    if _f(rec.get("motion_ra_ash")) is None and num:
        t0 = _utc(record)
        try:
            (ra1, de1, _), (ra2, de2, _) = (_horizons_radec(f"{num};", (t0 + timedelta(seconds=s_)).strftime(
                "%Y-%m-%d %H:%M:%S.%f")[:23], fetch or _get_json) for s_ in (-step_s, step_s))
            h = 2.0 * step_s / 3600.0
            rec["motion_ra_ash"] = ((ra2 - ra1 + 180.0) % 360.0 - 180.0) * math.cos(math.radians(de1)) * 3600.0 / h
            rec["motion_dec_ash"] = (de2 - de1) * 3600.0 / h
        except Exception as ex:
            errors.append(f"the asteroid's motion (JPL Horizons): {type(ex).__name__}: {str(ex)[:100]}")
    sep, pa, dist = _f(record.get("sat_sep_mas")), _f(record.get("sat_pa_deg")), _f(record.get("dist_au"))
    if sep is None or pa is None or not dist:
        errors.append("no satellite position in the archive's record" if sep is None or pa is None else
                      "no distance in the archive's record")
        return rec, dict(moons=moons, errors=errors)
    km = dist * AU_KM / (1000.0 * ARCSEC_PER_RAD)                 # km per mas
    e, n = sep * math.sin(math.radians(pa)) * km, sep * math.cos(math.radians(pa)) * km
    dia = _f(record.get("sat_dia_km"))
    m = dict(name=str(record.get("sat_name") or "").strip() or "satellite", east_km=e, north_km=n, los_km=None,
             r_km=dia / 2.0 if dia else None,
             note=f"observed: {sep:g} mas at PA {pa:g}°, Occult's fit '{record.get('sat_fit') or ''}'".replace(
                 ", Occult's fit ''", ""))
    mot = track_direction(rec)
    if mot is not None:
        m["across_km"] = e * -mot[1] + n * mot[0]
        m["along_km"] = e * mot[0] + n * mot[1]
    moons.append(m)
    return rec, dict(moons=moons, errors=errors)


def components_system(tid):
    """The system's number of a target id ('617+S1' -> '617'), '' when not numbered."""
    from pysyzygos import components
    num = components.system(tid)
    return num if str(num).isdigit() else ""


def known_for_picture(results):
    """The computed places as moonview's 'known' list (every source, every moon).

    results: dict {source: compute() result} or None
    Returns: list of dict(name, source, east_km, north_km, los_km, r_km, across_km, miss_km, covered)
    """
    out = []
    for key in ORDER + ("archive",):
        for m in ((results or {}).get(key) or {}).get("moons", []):
            out.append(dict(m, source=key))
    return out
