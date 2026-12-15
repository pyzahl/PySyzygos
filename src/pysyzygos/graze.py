"""graze.py - grazing lunar occultations: the limit lines and the profile across them (Moon phase 2).

A graze happens near the northern or southern limit of an occultation, where the star's ray just touches the Moon's
limb: the observers there see the star disappear and reappear behind the mountains near the Moon's pole.

- `limit_point(spice, s, lon, lat0, et0, radius)`: on a meridian, the latitude (WGS84, height h) where the smallest
  distance of the star's ray from the Moon's centre (over the passage) equals the limb radius: the limit line of the
  smooth limb, as IOTA's graze tables give it; with the time of that closest approach.
- `limit_line(...)`: those points over a span of longitudes, each starting from the one before.

The star at infinity: the ray from the site along the star's direction s; the Moon from the site (SPICE 'CN',
light time from the site). Standard library + numpy/scipy; SPICE passed in.
"""
import math

import numpy as np

from pysyzygos import lunar


def _Site(spice, lat, lon, h_km=0.0):
    """A point on the WGS84 ellipsoid (lat, lon deg, height km) as a lunar observer (observer.Site).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    lat, lon: float, deg, WGS84 geodetic (east +)
    h_km: float, km, height above the ellipsoid
    Returns: observer.Site
    """
    from pysyzygos.observer import Site
    return Site.from_geo(spice, dict(lat=math.radians(lat), lon=math.radians(lon), alt=h_km), north="cross")


def closest(spice, s, lat, lon, et0, h_km=0.0, half_s=1800.0):
    """(distance km, et) of the closest approach of the star's ray to the Moon's centre, seen from (lat, lon, h).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    s: (3,) float, J2000 unit vector toward the star (corrected direction: astrometry.corrected_star_dir)
    lat, lon: float, deg, WGS84 geodetic (east +)
    et0: float, ET (TDB seconds past J2000), the guess
    h_km: float, km, height
    half_s: float, s, search half width
    Returns: (distance float km, et float ET)
    """
    return lunar.closest(_Site(spice, lat, lon, h_km), s, et0, half_s)[::-1]


# Math: GZ.1 (slide GZ): the latitude of the limit on a meridian.
def limit_point(spice, s, lon, lat0, et0, radius_km=lunar.MOON_RADIUS_KM, h_km=0.0, span_deg=2.0):
    """The limit's latitude on the meridian lon near lat0, and the time of the closest approach there:
    (lat, et) or None (no limit within +-span_deg).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    s: (3,) float, J2000 unit vector toward the star (corrected direction: astrometry.corrected_star_dir)
    lon: float, deg, the meridian
    lat0: float, deg, start latitude
    et0: float, ET (TDB seconds past J2000), the guess for the closest approach
    radius_km: float, km, the smooth limb's radius (REF_RADIUS_KM for IOTA's lines)
    h_km: float, km, height of the line above the ellipsoid
    span_deg: float, deg, latitudes searched either side of lat0
    Returns: (lat float deg, et float ET) or None
    """
    from scipy.optimize import brentq
    et_c = [et0]

    def f(lat):
        d, et = closest(spice, s, lat, lon, et_c[0], h_km)
        et_c[0] = et
        return d - radius_km
    lats = lat0 + np.linspace(-span_deg, span_deg, 9)
    vals = [f(x) for x in lats]
    best = None
    for (a, fa), (b, fb) in zip(zip(lats, vals), zip(lats[1:], vals[1:])):
        if fa * fb <= 0:
            fa, fb = f(a), f(b)                                   # (again: the closest-approach search is iterative)
            if fa * fb > 0:
                continue
            lat = brentq(f, a, b, xtol=1e-7)                      # ~1 cm
            cand = (lat, et_c[0])
            if best is None or abs(lat - lat0) < abs(best[0] - lat0):
                best = cand
    if best is None:
        return None
    lat = best[0]
    d, et = closest(spice, s, lat, lon, best[1], h_km)
    return lat, et


def limit_line(spice, s, lons, lat0, et0, radius_km=lunar.MOON_RADIUS_KM, h_km=0.0):
    """[(lon, lat, et)] along the limit, each point starting from the previous one.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    s: (3,) float, J2000 unit vector toward the star (corrected direction: astrometry.corrected_star_dir)
    lons: iterable of float, deg, the meridians in order
    lat0: float, deg, start latitude
    et0: float, ET (TDB seconds past J2000), the guess
    radius_km: float, km, the smooth limb's radius
    h_km: float, km, height of the line
    Returns: list of (lon, lat float deg, et float ET); meridians without a limit left out
    """
    out, lat, et = [], lat0, et0
    for lon in lons:
        p = limit_point(spice, s, lon, lat, et, radius_km, h_km)
        if p is None:
            continue
        lat, et = p
        out.append((float(lon), float(lat), float(et)))
    return out


# ----------------------------------------------------------------------------------------------- the graze at a site
# IOTA's graze lines are those of the smooth limb of 1738.09 km (k = 0.2725076 x 6378.14 km, Occult): ours with that
# radius agree to +13 m (median, 136 m MAD) on 1,477 points of their 2026 lines (owc_refs/lunar_rasc2026/grazecheck.py);
# the diagram's offsets count from that line.
from pysyzygos.constants import MOON_SMOOTH_LIMB_KM as REF_RADIUS_KM   # (constants.py)
from pysyzygos.constants import KM_PER_DEG as EARTH_KM_DEG   # (constants.py)


def _move(lat, lon, north_km, east_km):
    """A point moved by small north/east distances (local flat Earth, KM_PER_DEG).

    lat, lon: float, deg
    north_km, east_km: float, km
    Returns: (lat, lon): float deg
    """
    return (lat + north_km / EARTH_KM_DEG,
            lon + east_km / (EARTH_KM_DEG * max(math.cos(math.radians(lat)), 1e-6)))


# Math: GZ.2 (slide GZ): the crossings of the real limb at offsets across the limit line.
def analyse(spice, s, et_ref, site, heights, half_km=4.0, step_km=0.1, line_km=150.0, line_step_km=5.0):
    """The graze nearest a site: dict(line (lon, lat, et) at height 0 and line_h at the site's height over
    +-line_km along the limit, nearest (lat, lon, et, dist_km of the site from the line, side 'N'/'S'), perp
    (north, east unit of the direction INTO the occultation zone), offsets (km), rows [[(phase, et, limb_h_km)...]
    per offset] on the LOLA profile, band (innermost/outermost offset with any event)). site: dict lat, lon, h_km.
    None when no limit is near.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    s: (3,) float, J2000 unit vector toward the star (corrected direction: astrometry.corrected_star_dir)
    et_ref: float, ET (TDB seconds past J2000) near the event (D at the site)
    site: dict(lat, lon deg, h_km km)
    heights: limb.Heights (LOLA limb profile)
    half_km: float, km, the offsets' half range (widened to include the site, up to 12 km)
    step_km: float, km, the offsets' step
    line_km: float, km, the limit line's half length along it
    line_step_km: float, km, its point spacing
    Returns: dict (keys as above, + h_km) or None
    """
    lat0, lon0, h = float(site["lat"]), float(site["lon"]), float(site.get("h_km", 0.0))
    # a limit near the site: on its meridian, from the site's own closest approach (the limit within a few deg)
    d_site, et_site = closest(spice, s, lat0, lon0, et_ref, h)
    p = limit_point(spice, s, lon0, lat0, et_site, REF_RADIUS_KM, h, span_deg=4.0)
    if p is None:
        return None
    dlon = line_km / (EARTH_KM_DEG * max(math.cos(math.radians(p[0])), 0.05))
    lons = lon0 + np.arange(-dlon, dlon + 1e-9, line_step_km / (EARTH_KM_DEG * max(math.cos(math.radians(p[0])), 0.05)))
    i0 = int(np.argmin(np.abs(lons - lon0)))
    half1 = limit_line(spice, s, lons[i0:], p[0], p[1], REF_RADIUS_KM, h)
    half0 = limit_line(spice, s, lons[:i0][::-1], p[0], p[1], REF_RADIUS_KM, h)[::-1]
    line_h = half0 + half1
    line0 = limit_line(spice, s, lons, p[0], p[1], REF_RADIUS_KM, 0.0)
    if len(line_h) < 2:
        return None
    # the nearest point of the line to the site (local plane), the line's direction there
    pts = np.array([[(la - lat0) * EARTH_KM_DEG, (lo - lon0) * EARTH_KM_DEG * math.cos(math.radians(lat0))]
                    for lo, la, _ in line_h])                        # (north, east) km from the site
    k = int(np.argmin(np.hypot(pts[:, 0], pts[:, 1])))
    k0, k1 = max(k - 1, 0), min(k + 1, len(pts) - 1)
    tang = pts[k1] - pts[k0]
    tang /= np.linalg.norm(tang)
    perp = np.array([-tang[1], tang[0]])                             # (north, east), sign fixed below
    lon_n, lat_n, et_n = line_h[k]
    la_t, lo_t = _move(lat_n, lon_n, perp[0], perp[1])               # 1 km to one side: inside or outside?
    if closest(spice, s, la_t, lo_t, et_n, h)[0] > REF_RADIUS_KM:
        perp = -perp
    dist = float(-(pts[k] @ perp))                                   # the site's offset (+ inside the zone)
    side = "N" if perp[0] < 0 else "S"                               # inside is south of a northern limit
    # the profile across the line: the star's ray from each offset against the LOLA limb
    if abs(dist) + 1.0 > half_km:                                    # the site in the diagram too (up to +-12 km)
        half_km = min(math.ceil(abs(dist) + 1.0), 12.0)
        step_km = max(step_km, round(2 * half_km / 120.0, 2))
    offsets = np.round(np.arange(-half_km, half_km + 1e-9, step_km), 4)
    rows = []
    for x in offsets:
        la, lo = _move(lat_n, lon_n, x * perp[0], x * perp[1])
        obs = _Site(spice, la, lo, h)
        et_c, dmin = lunar.closest(obs, s, et_n, 600.0)
        outer = lunar.contacts(obs, s, et_c, dmin, lunar.limb_R0() + lunar.LIMB_H_MAX_KM)
        if outer is None:
            rows.append([])
            continue
        xs = lunar.profile_crossings(spice, obs, s, outer[0], outer[1], heights)
        rows.append([(x_["phase"], float(x_["et"]), float(x_["limb_h_km"])) for x_ in xs])
    hit = [x for x, r in zip(offsets, rows) if r]
    band = (float(min(hit)), float(max(hit))) if hit else None
    return dict(line=line0, line_h=line_h, nearest=dict(lat=lat_n, lon=lon_n, et=et_n, dist_km=dist, side=side),
                perp=perp.tolist(), offsets=offsets.tolist(), rows=rows, band=band, h_km=h)


# ----------------------------------------------------------------------------------------------- outputs
def hidden_intervals(row, t_lo, t_hi):
    """[(t0, t1)] where the star is behind the limb, from a row's crossings (D: hidden from it, R: visible again).

    row: list of (phase 'D'|'R', et float ET, limb_h_km float) in time order (analyse's rows)
    t_lo, t_hi: float, ET (TDB seconds past J2000), the diagram's span
        (an R first: hidden from t_lo; a D last: hidden to t_hi)
    Returns: list of (t0, t1) floats, ET
    """
    out, start = [], None
    for ph, t, _ in row:
        if ph == "D":
            start = t
        elif ph == "R":
            out.append((t_lo if start is None else start, t))
            start = None
    if start is not None:
        out.append((start, t_hi))
    return out


def svg(A, title, sub, utc_of, site_name=""):
    """The graze diagram: time across, the offset from the smooth-limb limit up (+ = into the occultation zone),
    the star hidden in black (LOLA profile), the limit line, the site, the outermost event.

    A: dict of analyse
    title: str, first line
    sub: str, second line
    utc_of: callable(ET) -> ISO UTC str
    site_name: str, the site's label
    Returns: str (SVG), or None (no crossings at any offset)
    """
    rows, offs = A["rows"], np.asarray(A["offsets"], float)
    ts = [t for r in rows for _, t, _ in r]
    if not ts:
        return None
    t0, t1 = min(ts), max(ts)
    pad = max(10.0, 0.06 * (t1 - t0))
    t0, t1 = t0 - pad, t1 + pad
    W, H, L, R_, T, B = 860, 560, 70, 20, 70, 60
    pw, ph_ = W - L - R_, H - T - B
    X = lambda t: L + (t - t0) / (t1 - t0) * pw
    step = float(offs[1] - offs[0]) if len(offs) > 1 else 0.1
    Y = lambda x: T + (offs.max() + step / 2 - x) / (offs.max() - offs.min() + step) * ph_
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="system-ui,sans-serif"><rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="12" y="22" font-size="15" font-weight="600" fill="#111827">{_esc(title)}</text>',
         f'<text x="12" y="42" font-size="11.5" fill="#4b5563">{_esc(sub)}</text>',
         f'<text x="12" y="58" font-size="11" fill="#6b7280">black: the star hidden behind the Moon\'s limb (LRO LOLA '
         f'profile) seen from a place that far from the limit line; up = into the occultation zone</text>',
         f'<rect x="{L}" y="{T}" width="{pw}" height="{ph_}" fill="#f8fafc" stroke="#9ca3af"/>']
    for x, r in zip(offs, rows):
        for a, b in hidden_intervals(r, t0, t1):
            o.append(f'<rect x="{X(a):.1f}" y="{Y(x + step / 2):.1f}" width="{max(X(b) - X(a), 0.8):.1f}" '
                     f'height="{max(Y(x - step / 2) - Y(x + step / 2), 0.6):.1f}" fill="#111827"/>')
    # axes: offsets every 0.5 km, times every nice interval
    lab = 0.5 if offs.max() - offs.min() <= 12.0 else 1.0
    for x in np.arange(math.ceil(offs.min() / lab) * lab, offs.max() + 1e-9, lab):
        o.append(f'<line x1="{L - 4}" y1="{Y(x):.1f}" x2="{L}" y2="{Y(x):.1f}" stroke="#6b7280"/>'
                 f'<text x="{L - 7}" y="{Y(x) + 4:.1f}" font-size="10.5" text-anchor="end" fill="#374151">'
                 f'{x:+.1f}</text>')
    span = t1 - t0
    tick = next(v for v in (5, 10, 15, 30, 60, 120, 300, 600) if span / v <= 12)
    for t in np.arange(math.ceil(t0 / tick) * tick, t1, tick):
        o.append(f'<line x1="{X(t):.1f}" y1="{T + ph_}" x2="{X(t):.1f}" y2="{T + ph_ + 4}" stroke="#6b7280"/>'
                 f'<text x="{X(t):.1f}" y="{T + ph_ + 16}" font-size="10.5" text-anchor="middle" fill="#374151">'
                 f'{utc_of(t)[11:19]}</text>')
    o.append(f'<text x="{L + pw / 2:.0f}" y="{H - 18}" font-size="11.5" text-anchor="middle" fill="#111827">UT'
             f'</text><text x="18" y="{T + ph_ / 2:.0f}" font-size="11.5" fill="#111827" '
             f'transform="rotate(-90 18 {T + ph_ / 2:.0f})" text-anchor="middle">km from the limit line '
             f'(+ inside)</text>')
    # the limit line (offset 0), the outermost event, the site
    o.append(f'<line x1="{L}" y1="{Y(0):.1f}" x2="{L + pw}" y2="{Y(0):.1f}" stroke="#15803d" stroke-width="1.5"/>'
             f'<text x="{L + pw - 4}" y="{Y(0) - 4:.1f}" font-size="10.5" text-anchor="end" fill="#15803d">limit '
             f'line (smooth limb, IOTA)</text>')
    if A.get("band"):
        b0 = A["band"][0]
        o.append(f'<line x1="{L}" y1="{Y(b0 - step / 2):.1f}" x2="{L + pw}" y2="{Y(b0 - step / 2):.1f}" '
                 f'stroke="#7c3aed" stroke-dasharray="4 3"/><text x="{L + 4}" y="{Y(b0 - step / 2) + 13:.1f}" '
                 f'font-size="10.5" fill="#7c3aed">outermost event {b0:+.1f} km</text>')
    d = A["nearest"]["dist_km"]
    if offs.min() <= d <= offs.max():
        o.append(f'<line x1="{L}" y1="{Y(d):.1f}" x2="{L + pw}" y2="{Y(d):.1f}" stroke="#dc2626" '
                 f'stroke-dasharray="6 3" stroke-width="1.5"/><text x="{L + 4}" y="{Y(d) - 4:.1f}" font-size="10.5" '
                 f'fill="#dc2626">{_esc(site_name or "site")} ({d:+.2f} km)</text>')
    o.append('</svg>')
    return "".join(o)


def _esc(s):
    """Text escaped for XML/SVG.

    s: any, converted with str()
    Returns: str
    """
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def kml(A, title, site=None):
    """The limit lines (height 0 and the site's height), the outermost event's line (the band's edge on the LOLA
    profile, parallel to the limit at the nearest point's offset) and the site, for the report's map.

    A: dict of analyse
    title: str, the document's name
    site: dict(name, lat, lon deg) or None (no pin)
    Returns: str (KML)
    """
    perp = np.asarray(A["perp"], float)
    pm = []

    def line(name, pts, color, width):
        c = " ".join(f"{lo:.6f},{la:.6f},0" for lo, la in pts)
        pm.append(f'<Placemark><name>{name}</name><Style><LineStyle><color>{color}</color><width>{width}</width>'
                  f'</LineStyle></Style><LineString><tessellate>1</tessellate><coordinates>{c}</coordinates>'
                  f'</LineString></Placemark>')
    line("Graze limit (smooth limb, sea level)", [(lo, la) for lo, la, _ in A["line"]], "ff3d8015", 2)
    if A.get("h_km"):
        line(f"Graze limit at {A['h_km'] * 1000:.0f} m", [(lo, la) for lo, la, _ in A["line_h"]], "ff16a365", 2)
    if A.get("band"):
        b0 = A["band"][0] - 0.5 * (A["offsets"][1] - A["offsets"][0])
        pts = [(_move(la, lo, b0 * perp[0], b0 * perp[1])[1], _move(la, lo, b0 * perp[0], b0 * perp[1])[0])
               for lo, la, _ in A["line_h"]]
        line(f"Graze: outermost event ({b0:+.2f} km)", pts, "ffed3a7c", 2)
    if site:
        pm.append(f'<Placemark><name>Observer</name><description>{_esc(site.get("name", ""))}</description><Point>'
                  f'<coordinates>{site["lon"]:.6f},{site["lat"]:.6f},0</coordinates></Point></Placemark>')
    return ('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f'<name>{_esc(title)}</name>' + "".join(pm) + "</Document></kml>")
