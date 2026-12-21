"""occelmnt.py - favorites as an Occult elements file (.occelmnt, Occult's XML format), for OccultWatcher Cloud's
"Upload Events" page (by hand: OWC has no upload API) and any program that reads Occult's elements (Occult, Astrid).

  pysyzygos occelmnt KEY [KEY ...] -o events.occelmnt      favorites by key (the GUI's Favorites button: the ticked)

Format: Occult's help page "Occelmnt files" (XML: <Occultations><Event> with <Elements>, <Earth>, <Star>, <Object>,
<Orbit>, <Errors>, <ID>; comma-separated values) and a real OWC file as the model for the number formats. Per event:
- Elements: the Besselian elements at the closest approach to the Earth's center: x, y (Earth radii, WGS84 a) of the
  shadow axis on the fundamental plane, axes of date (x along the true equator of date, ERFA pnm06a: OWC's and
  Occult's; checked on (4209) Briggs 2026-10-20 against OWC: 0.6 km), and the cubic x(t) = X + dX t + d2X t^2 + d3X t^3
  (t in hours), fitted over the span the shadow needs to cross the Earth; the star direction is the record's corrected
  one (as the search's paths), the asteroid's orbit the cached file the search used (remaps.Redraw), else today's.
- Earth: the substellar point (star's apparent RA of date minus Greenwich apparent sidereal time, apparent Dec) and
  the subsolar point.
- Star, Object, Errors from the record (G for all three magnitudes: the catalog has no B/V/R); Orbit: osculating
  elements at the event (SPICE oscelt; low precision, for charts only).
Standard library + SPICE/ERFA in the export process; pure formatting helpers for tests.
"""
from pysyzygos.version import __version__
import argparse, json, math, os, re, sys, time
from xml.sax.saxutils import escape

from pysyzygos.constants import AU_KM, ARCSEC_PER_RAD, GM_KM3_S2, WGS84_A_KM as RE_KM

MAX_EVENTS = 100                     # OWC's upload page: 100 events a month
SPAN_RE = 1.3                        # the fit covers the time the shadow axis needs for +-1.3 Earth radii
SPAN_MIN_H, SPAN_MAX_H = 0.05, 8.0   # hours, each side
N_FIT = 41                           # samples of the fit


# ------------------------------------------------------------------------------------------- formatting (pure)
def fnum(v, nd):
    """A number with nd decimals ('' for None or NaN).

    v: float or None
    nd: int, decimals
    Returns: str
    """
    try:
        x = float(v)
    except (TypeError, ValueError):
        return ""
    return "" if math.isnan(x) else f"{x:.{nd}f}"


def star_identifier(rec):
    """The star's name as Occult and OWC write it: HIP n, else TYC t1-t2-t3, else UCAC4 zzz-nnnnnn, else the Gaia id.

    rec: dict, the event's record
    Returns: str
    """
    h, t, u = (str(rec.get(k) or "").strip() for k in ("star_hip", "star_tyc", "star_ucac4"))
    if h.endswith(".0"):
        h = h[:-2]
    if h:
        return f"HIP {h}"
    if t:
        return f"TYC {t}"
    if u:
        return f"UCAC4 {u}"
    rel = str(rec.get("star_release") or "Gaia DR3").strip() or "Gaia DR3"
    return f"{rel} {str(rec.get('star') or '').strip()}".strip()


def event_id(utc, ident, mjd_now):
    """Occult's <ID>: 'yyyymmdd_' + the end of the star's identifier, and the MJD of the calculation.

    utc: str, the closest approach's UTC 'YYYY-MM-DDTHH:MM:SS...'
    ident: str, star_identifier()
    mjd_now: float, MJD of the calculation
    Returns: str
    """
    tail = re.sub(r"\s+", "", ident.split(" ", 1)[-1])[-6:]
    return f"{utc[:10].replace('-', '')}_{tail},{mjd_now:.2f}"


def double_code(rec):
    """Occult's double star code: 1 WDS, 2 double in other sources (our double hint), 4 variable (sum).

    rec: dict
    Returns: int
    """
    c = 1 if str(rec.get("wds") or "").strip() else 0
    c += 2 if str(rec.get("double_hint") or "").strip() else 0
    c += 4 if str(rec.get("var") or "").strip() else 0
    return c


def event_xml(parts):
    """One <Event> block.

    parts: list of (tag, list of values) in the file's order
    Returns: str
    """
    lines = ["  <Event>"]
    for tag, vals in parts:
        lines.append(f"    <{tag}>{escape(','.join(str(v) for v in vals))}</{tag}>")
    lines.append("  </Event>")
    return "\n".join(lines)


def document(events):
    """The whole file: <Occultations> around the events.

    events: list of str, event_xml() blocks
    Returns: str
    """
    return "<Occultations>\n" + "\n".join(events) + "\n</Occultations>\n"


def parse(text):
    """The events of an occelmnt file as dicts {tag: [values]} (for tests and the check).

    text: str
    Returns: list of dict
    """
    out = []
    for ev in re.findall(r"<Event>(.*?)</Event>", text, re.S):
        out.append({t: v.split(",") for t, v in re.findall(r"<(\w+)>([^<]*)</\1>", ev)})
    return out


def shadow_xy(elements, t_h):
    """The shadow axis on the plane from an <Elements> line (as Occult, Astrid read it).

    elements: list of str, the Elements values
    t_h: float, hours from the closest approach
    Returns: (x, y) Earth radii
    """
    e = [float(v) for v in elements[6:14]]
    x = e[0] + e[2] * t_h + e[4] * t_h ** 2 + e[6] * t_h ** 3
    y = e[1] + e[3] * t_h + e[5] * t_h ** 2 + e[7] * t_h ** 3
    return x, y


# ------------------------------------------------------------------------------------------- geometry (SPICE)
def _jd_tt(spice, et):
    return 2451545.0 + float(spice.unitim(et, "TDB", "TT")) / 86400.0


def _gast_deg(spice, et):
    """Greenwich apparent sidereal time (deg) at et (UT1 from astropy's IERS table, else UTC)."""
    import erfa
    tt = _jd_tt(spice, et)
    utc = spice.et2utc(et, "ISOC", 6)
    try:
        from astropy.time import Time
        u = Time(utc, scale="utc").ut1
        ut1a, ut1b = u.jd1, u.jd2
    except Exception:
        ut1a, ut1b = 2451545.0, (et - float(spice.deltet(et, "ET"))) / 86400.0
    return math.degrees(erfa.gst06a(ut1a, ut1b, tt, 0.0)) % 360.0


def date_axes(spice, et, s):
    """The fundamental plane's axes in J2000 for the axes of date: x along the plane's intersection with the true
    equator of date (ERFA pnm06a, IAU 2006/2000A), y toward its north, as Occult's and OWC's elements.

    spice: module, spiceypy
    et: float, ET
    s: (3,) float, J2000 unit vector toward the star
    Returns: ((3,) x, (3,) y) J2000 unit vectors
    """
    import erfa
    import numpy as np
    R = erfa.pnm06a(_jd_tt(spice, et), 0.0)
    zt = R @ s
    xt = np.cross([0.0, 0.0, 1.0], zt)
    xt /= np.linalg.norm(xt)
    return R.T @ xt, R.T @ np.cross(zt, xt)


def closest(spice, target, s, et_guess, window_s=4 * 3600.0):
    """The closest approach of the shadow axis to the Earth's center: min over t of the asteroid's geocentric
    distance from the line through the Earth's center along s.

    spice: module
    target: str, SPICE name of the asteroid
    s: (3,) float, J2000 unit vector toward the star
    et_guess: float, ET near the event
    window_s: float, s, searched each side
    Returns: float ET
    """
    import numpy as np
    from scipy.optimize import minimize_scalar

    def perp(t):
        a = np.asarray(spice.spkpos(target, t, "J2000", "CN", "EARTH")[0])
        return float(np.linalg.norm(a - (a @ s) * s))
    grid = np.linspace(-window_s, window_s, 241)
    d = [perp(et_guess + g) for g in grid]
    i = int(np.argmin(d))
    step = grid[1] - grid[0]
    m = minimize_scalar(lambda dt: perp(et_guess + dt), bounds=(grid[i] - step, grid[i] + step), method="bounded",
                        options=dict(xatol=1e-4))
    return et_guess + float(m.x)


def elements(spice, target, s, et_guess):
    """Besselian elements of the event in Occult's form.

    spice: module
    target: str, SPICE name
    s: (3,) float, J2000 unit vector toward the star
    et_guess: float, ET near the event
    Returns: dict(tc ET, x, y, dx, dy, d2x, d2y, d3x, d3y (Earth radii, hours), span_h, rms_km, xa, ya axes)
    """
    import numpy as np
    tc = closest(spice, target, s, et_guess)
    xa, ya = date_axes(spice, tc, s)

    def xy(t):
        a = np.asarray(spice.spkpos(target, t, "J2000", "CN", "EARTH")[0])
        return a @ xa / RE_KM, a @ ya / RE_KM
    x1, y1 = xy(tc + 30.0)
    x0, y0 = xy(tc - 30.0)
    speed = math.hypot(x1 - x0, y1 - y0) * 60.0                      # Earth radii per hour
    span = min(max(SPAN_RE / max(speed, 1e-9), SPAN_MIN_H), SPAN_MAX_H)
    th = np.linspace(-span, span, N_FIT)
    pts = np.array([xy(tc + h * 3600.0) for h in th])
    cx, cy = np.polyfit(th, pts[:, 0], 3)[::-1], np.polyfit(th, pts[:, 1], 3)[::-1]
    fit = np.stack([np.polyval(cx[::-1], th), np.polyval(cy[::-1], th)], axis=1)
    rms = float(np.sqrt(np.mean(np.sum((fit - pts) ** 2, axis=1)))) * RE_KM
    return dict(tc=tc, x=cx[0], y=cy[0], dx=cx[1], dy=cy[1], d2x=cx[2], d2y=cy[2], d3x=cx[3], d3y=cy[3],
                span_h=span, rms_km=rms, xa=xa, ya=ya)


def sub_points(spice, ra_deg, dec_deg, tc):
    """The substellar and subsolar points at tc, and the star's apparent place of date.

    spice: module
    ra_deg, dec_deg: float, the star's J2000 (ICRS) direction, deg
    tc: float, ET
    Returns: dict(star_lon, star_lat, sun_lon, sun_lat (deg, east lon), ra_app_h, dec_app)
    """
    import erfa
    import numpy as np
    from pysyzygos import pointing
    utc = spice.et2utc(tc, "ISOC", 3)
    ra_app, dec_app = pointing.apparent(ra_deg, dec_deg, pointing._utc(utc))
    g = _gast_deg(spice, tc)
    sun = np.asarray(spice.spkpos("SUN", tc, "J2000", "LT+S", "EARTH")[0])
    v = erfa.pnm06a(_jd_tt(spice, tc), 0.0) @ (sun / np.linalg.norm(sun))
    sun_ra, sun_dec = math.degrees(math.atan2(v[1], v[0])), math.degrees(math.asin(v[2]))
    wrap = lambda x: (x + 180.0) % 360.0 - 180.0
    return dict(star_lon=wrap(ra_app - g), star_lat=dec_app, sun_lon=wrap(sun_ra - g), sun_lat=sun_dec,
                ra_app_h=(ra_app % 360.0) / 15.0, dec_app=dec_app)


def orbit_values(spice, target, tc, H, G):
    """Occult's <Orbit>: osculating heliocentric elements (ecliptic J2000) at the event's date, low precision.

    spice: module
    target: str, SPICE name
    tc: float, ET
    H, G: float or None, magnitude constants
    Returns: list of str (equinox 0 = J2000, MA, year, month, day, peri, node, i, e, a, q, H0, coeff log R, G)
    """
    utc = spice.et2utc(tc, "ISOC", 0)
    day0 = float(spice.str2et(utc[:10] + "T00:00:00"))
    st = spice.spkezr(target, day0, "ECLIPJ2000", "NONE", "SUN")[0]
    q, e, inc, node, argp, m0 = (float(v) for v in spice.oscelt(st, day0, GM_KM3_S2["SUN"])[:6])
    a = q / (1.0 - e) if e < 1.0 else float("nan")
    deg = math.degrees
    return ["0", fnum(deg(m0) % 360.0, 4), utc[:4], str(int(utc[5:7])), str(int(utc[8:10])), fnum(deg(argp) % 360.0, 4),
            fnum(deg(node) % 360.0, 4), fnum(deg(inc), 4), fnum(e, 5), fnum(a / AU_KM, 5), fnum(q / AU_KM, 5),
            fnum(H, 2), "5.0", fnum(0.15 if G is None else G, 2)]


def _f(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def _phys(entry, key):
    v = (entry.get("phys") or {}).get(key)
    return _f(v[0] if isinstance(v, (list, tuple)) else v)


def event_parts(spice, entry, target, el=None, sub=None, orbit=None, now=None):
    """The <Event> parts of a favorite (record fields + the computed geometry).

    spice: module
    entry: dict, the favorite (record, phys)
    target: str, SPICE name of the asteroid
    el, sub, orbit: the precomputed elements(), sub_points(), orbit_values() (None: computed here)
    now: float or None, Unix s of the calculation (tests)
    Returns: list of (tag, values)
    """
    import numpy as np
    r = entry["record"]
    ra, dec = float(r["star_ra"]), float(r["star_dec"])
    s = np.array([math.cos(math.radians(dec)) * math.cos(math.radians(ra)),
                  math.cos(math.radians(dec)) * math.sin(math.radians(ra)), math.sin(math.radians(dec))])
    el = el or elements(spice, target, s, float(r["best_et"]))
    sub = sub or sub_points(spice, ra, dec, el["tc"])
    orbit = orbit or orbit_values(spice, target, el["tc"], _phys(entry, "H"), _phys(entry, "G"))
    utc = spice.et2utc(el["tc"], "ISOC", 6)
    ut_h = int(utc[11:13]) + int(utc[14:16]) / 60.0 + float(utc[17:]) / 3600.0
    now = time.time() if now is None else now
    mjd_now = now / 86400.0 + 40587.0
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    sol = str(r.get("orbit_solution") or "").strip() or "JPL"
    elements_v = [f"{sol}@{today}[PySyzygos]", fnum(_f(r.get("max_duration_s")), 2), utc[:4], str(int(utc[5:7])),
                  str(int(utc[8:10])), fnum(ut_h, 6)] + [fnum(el[k], 6) for k in
                                                         ("x", "y", "dx", "dy", "d2x", "d2y", "d3x", "d3y")]
    g = _f(r.get("mag"))
    drop = fnum(_f(r.get("mag_drop")), 2)
    ident = star_identifier(r)
    star_v = [ident, fnum(ra / 15.0, 8), fnum(dec, 7), fnum(g, 2), fnum(g, 2), fnum(g, 2),
              fnum(_f(r.get("star_diam_mas")) or 0.0, 1), str(double_code(r)), "", fnum(sub["ra_app_h"], 8),
              fnum(sub["dec_app"], 7), drop, drop, "0", "-1", "-1"]
    r_km, dist = _f(r.get("r_km")), _f(r.get("dist_au"))
    unc = (_f(r.get("r_max_km")) or 0.0) - (_f(r.get("r_min_km")) or 0.0) if r.get("r_max_km") else None
    mra, mde = _f(r.get("motion_ra_ash")), _f(r.get("motion_dec_ash"))
    dra_s = mra / math.cos(math.radians(dec)) / 15.0 if mra is not None else None
    tid = str(r.get("target_id", "")).strip().split("+")[0]
    name = str(r.get("target_name") or "").strip()
    name = re.sub(r"\s*\([^)]*\)\s*$", "", re.sub(r"^\(?\d+\)?\s*", "", name)) or tid   # no designation
    from pysyzygos import binaries
    sats = len((binaries.lookup(tid) or {}).get("sats") or []) if tid.isdigit() else 0
    object_v = [tid, name.replace(",", " "), fnum(_f(r.get("m_ast")), 2), fnum(2 * r_km if r_km else None, 1),
                fnum(dist, 4), "0", str(sats), fnum(dra_s, 3), fnum(mde, 2), "", fnum(unc, 1), "0"]
    sig_km = _f(r.get("path_sigma1_km"))
    km_per_arcsec = dist * AU_KM / ARCSEC_PER_RAD if dist else None
    pw = sig_km / (2 * r_km) if sig_km is not None and r_km else None
    sig_as = sig_km / km_per_arcsec if sig_km is not None and km_per_arcsec else None
    maj, mi = _f(r.get("ast_err_smaa_mas")), _f(r.get("ast_err_smia_mas"))
    basis = "Known errors" if maj is not None else "Star+Assumed"
    ruwe = _f(r.get("star_ruwe")) or _f(r.get("gaia_ruwe"))
    pms = str(r.get("star_pm_source") or "").lower()
    nongaia = 1 if pms and "gaia" not in pms else 0
    ucac = 1 if "ucac4" in str(r.get("star_pm_source") or "").lower() else 0
    errors_v = [fnum(pw, 3), fnum(maj / 1000.0 if maj is not None else None, 4),
                fnum(mi / 1000.0 if mi is not None else None, 4), fnum(_f(r.get("ast_err_pa_deg")), 0),
                fnum(sig_as, 4), basis, fnum(ruwe, 2) if ruwe is not None else "-1",
                "1" if str(r.get("gaia_dup") or "") in ("1", "True", "true") else "0", str(nongaia), str(ucac)]
    earth_v = [fnum(sub["star_lon"], 4), fnum(sub["star_lat"], 4), fnum(sub["sun_lon"], 2), fnum(sub["sun_lat"], 2),
               "False"]
    return [("Elements", elements_v), ("Earth", earth_v), ("Star", star_v), ("Object", object_v), ("Orbit", orbit),
            ("Errors", errors_v), ("ID", [event_id(utc, ident, mjd_now)])]


# ------------------------------------------------------------------------------------------- export (process)
def export(keys, out, log=print, refresh=False):
    """Write the favorites with these keys as one occelmnt file (in the order given).

    keys: list of str, favorite keys
    out: str, the file to write
    log: callable(str)
    refresh: bool, today's orbit from JPL instead of the cached file the search used
    Returns: (int events written, list of str problems)
    """
    from datetime import datetime, timedelta
    from pysyzygos import favorites, remaps
    favs = {f["key"]: f for f in favorites.load()}
    want = [favs[k] for k in keys if k in favs]
    problems = [f"{k}: no such favorite" for k in keys if k not in favs]
    if len(want) > MAX_EVENTS:
        problems.append(f"{len(want)} favorites: OWC takes {MAX_EVENTS} a month; only the first {MAX_EVENTS} written")
        want = want[:MAX_EVENTS]
    R = remaps.Redraw(refresh=refresh)
    blocks = []
    for f in want:
        r = f["record"]
        tid = str(r.get("target_id", "")).strip()
        label = f"{r.get('target_name') or tid} {str(r.get('best_utc'))[:16]}"
        if not tid.isdigit():
            problems.append(f"{label}: only numbered asteroids (not '{tid}')")
            continue
        try:
            t0 = datetime.fromisoformat(str(r["best_utc"])[:10])
            R.span[tid] = (t0 - timedelta(days=2), t0 + timedelta(days=3))
            R.target(dict(record=r))
            parts = event_parts(R.spice, f, tid)
            blocks.append(event_xml(parts))
            el = parts[0][1]
            log(f"{label}: closest approach {el[2]}-{int(el[3]):02d}-{int(el[4]):02d} {float(el[5]):.6f} h UT, "
                f"x {el[6]} y {el[7]} (Earth radii)")
        except remaps.Skip as ex:
            problems.append(f"{label}: {ex}")
        except Exception as ex:
            problems.append(f"{label}: {type(ex).__name__}: {str(ex)[:160]}")
    if blocks:
        tmp = out + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\r\n") as fh:
            fh.write(document(blocks))
        os.replace(tmp, out)
    return len(blocks), problems


def main(argv=None):
    """pysyzygos occelmnt KEY... -o FILE [--refresh-orbits]"""
    ap = argparse.ArgumentParser(prog="pysyzygos occelmnt", description="Favorites as an Occult elements file "
                                 "(.occelmnt) for OccultWatcher Cloud's Upload Events page or Occult.")
    ap.add_argument("keys", nargs="+", help="favorite keys")
    ap.add_argument("-o", "--out", required=True, help="the .occelmnt file to write")
    ap.add_argument("--refresh-orbits", action="store_true", help="today's orbits from JPL Horizons")
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    a = ap.parse_args(argv)
    n, problems = export(a.keys, a.out, refresh=a.refresh_orbits)
    for p in problems:
        print(f"WARNING: {p}")
    print(f"OCCELMNT={os.path.abspath(a.out) if n else ''}")
    print(f"{n} event(s) written" + (f" to {a.out}" if n else ""))
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
