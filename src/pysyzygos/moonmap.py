"""moonmap.py - the visibility map of a lunar occultation (where on Earth it is seen), as a KML for the report's map
dialog (Leaflet, the same as the asteroid paths) and Google Earth.

The Moon's shadow for a star (the star at infinity) is a cylinder of the limb's radius (3,478 km across) along the
star's direction; it sweeps over a large part of the Earth in a few hours. On a lat/lon grid (GRID_DEG) the whole
event is followed in TIME_STEP_S steps: the distance of each point from the shadow's axis, the Moon's and the Sun's
altitude, the limb at the contact. Per point: occulted or not, the D and R times (linear between the steps), the
Moon's altitude at D, at R and at the closest approach, the Sun's altitude at D, which limb D is at.

Lines (contours of those fields, `contours`: marching squares): northern and southern limits (solid where the Moon is
up at the closest approach, dotted below the horizon), D and R with the Moon on the horizon, the Sun on the horizon at
D, the dark/bright limb boundary at D, D at whole times (every 10-60 min). Areas: D and R both with the Moon up, D
only, R only. The map opens zoomed to the visible areas. Accuracy: a map, not a graze prediction: the smooth limb,
geocentric light time, the grid's interpolation (~a few km for the limits at 1 deg).

A planet or moon (`body`): no common direction: each point looks at the moving target itself, and the target is a disk.
The limit is where it is just touched, D and R are C1 and C4 (moonbodies.py), and a second line ("Fully hidden limit")
bounds the places where the whole disk disappears.
"""
import math

import numpy as np

GRID_DEG = 1.0                 # default grid (config moon_map_grid_deg)
TIME_STEP_S = 60.0
from pysyzygos.earth import A_KM as EARTH_R_KM   # WGS84 equatorial radius, km (earth.py)
from pysyzygos.constants import KM_PER_DEG as DEG_KM   # (constants.py)


# ----------------------------------------------------------------------------------------------- contours
def contours(f, lat, lon, level=0.0):
    """Iso-lines f = level on the grid f[i, j] at (lat[i], lon[j]) by marching squares: [[(lat, lon), ...], ...].
    Cells with a NaN corner are skipped. Segments are joined into polylines (closed ones end at their start).

    f: (I, J) float, the field (NaN allowed)
    lat: (I,) float, deg; lon: (J,) float, deg (the grid's axes)
    level: float
    Returns: list of polylines, each a list of (lat, lon) floats deg
    """
    f = np.asarray(f, float) - level
    a, b, c, d = f[:-1, :-1], f[:-1, 1:], f[1:, 1:], f[1:, :-1]         # corners: (i,j) (i,j+1) (i+1,j+1) (i+1,j)
    ok = np.isfinite(a) & np.isfinite(b) & np.isfinite(c) & np.isfinite(d)
    case = ((a > 0) * 1 + (b > 0) * 2 + (c > 0) * 4 + (d > 0) * 8) * ok
    ii, jj = np.nonzero((case > 0) & (case < 15))

    def edge(i, j, k):
        """Crossing on edge k of cell (i, j): 0 top (a-b), 1 right (b-c), 2 bottom (d-c), 3 left (a-d)."""
        if k == 0:
            v0, v1, p0, p1 = f[i, j], f[i, j + 1], (i, j), (i, j + 1)
        elif k == 1:
            v0, v1, p0, p1 = f[i, j + 1], f[i + 1, j + 1], (i, j + 1), (i + 1, j + 1)
        elif k == 2:
            v0, v1, p0, p1 = f[i + 1, j], f[i + 1, j + 1], (i + 1, j), (i + 1, j + 1)
        else:
            v0, v1, p0, p1 = f[i, j], f[i + 1, j], (i, j), (i + 1, j)
        t = v0 / (v0 - v1) if v0 != v1 else 0.5
        return (p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1]))

    PAIRS = {1: [(3, 0)], 2: [(0, 1)], 3: [(3, 1)], 4: [(1, 2)], 6: [(0, 2)], 7: [(3, 2)], 8: [(2, 3)],
             9: [(2, 0)], 11: [(2, 1)], 12: [(1, 3)], 13: [(1, 0)], 14: [(0, 3)]}
    segs = []
    for i, j in zip(ii, jj):
        k = int(case[i, j])
        if k in (5, 10):                                                 # saddle: by the cell's centre
            centre = (a[i, j] + b[i, j] + c[i, j] + d[i, j]) / 4.0
            pairs = ([(3, 0), (1, 2)] if (centre > 0) == (k == 10) else [(3, 2), (1, 0)])
        else:
            pairs = PAIRS[k]
        for e0, e1 in pairs:
            segs.append((edge(i, j, e0), edge(i, j, e1)))
    # join: endpoints rounded to a fraction of a cell; zero-length segments (the line through a grid point) dropped
    key = lambda p: (round(p[0], 6), round(p[1], 6))
    segs = [sg for sg in segs if key(sg[0]) != key(sg[1])]
    ends = {}
    for n, (p, q) in enumerate(segs):
        ends.setdefault(key(p), []).append(n)
        ends.setdefault(key(q), []).append(n)
    used = np.zeros(len(segs), bool)
    lines = []
    for n in range(len(segs)):
        if used[n]:
            continue
        used[n] = True
        line = [segs[n][0], segs[n][1]]
        for direction in (1, 0):                                          # grow at the end, then at the start
            while True:
                tip = line[-1] if direction else line[0]
                nxt = next((m for m in ends.get(key(tip), []) if not used[m]), None)
                if nxt is None:
                    break
                used[nxt] = True
                p, q = segs[nxt]
                new = q if key(p) == key(tip) else p
                if direction:
                    line.append(new)
                else:
                    line.insert(0, new)
        lines.append(line)
    # grid indices -> lat, lon
    li, lj = np.arange(len(lat)), np.arange(len(lon))
    return [[(float(np.interp(p[0], li, lat)), float(np.interp(p[1], lj, lon))) for p in ln] for ln in lines]


def sample(f, lat, lon, pts):
    """Bilinear values of the grid f at the (lat, lon) points (NaN outside or where a corner is NaN).

    f: (I, J) float, the field
    lat: (I,) float, deg; lon: (J,) float, deg (the grid's axes)
    pts: iterable of (lat, lon) floats, deg
    Returns: (n,) float
    """
    out = []
    for la, lo in pts:
        y = float(np.interp(la, lat, np.arange(len(lat))))
        x = float(np.interp(lo, lon, np.arange(len(lon))))
        i, j = min(int(y), len(lat) - 2), min(int(x), len(lon) - 2)
        fy, fx = y - i, x - j
        v = (f[i, j] * (1 - fx) * (1 - fy) + f[i, j + 1] * fx * (1 - fy) + f[i + 1, j] * (1 - fx) * fy
             + f[i + 1, j + 1] * fx * fy)
        out.append(float(v))
    return np.array(out)


# ----------------------------------------------------------------------------------------------- fields
def _itrf_grid(lat, lon):
    """WGS84 surface points (km) and their geodetic normals in ITRF for the grid (N = len(lat) x len(lon)).

    lat: (I,) float, deg; lon: (J,) float, deg (the grid's axes)
    Returns: (xyz (I*J, 3) float km, up (I*J, 3) float unit vectors), ITRF93
    """
    from pysyzygos import earth
    la, lo = np.meshgrid(np.radians(lat), np.radians(lon), indexing="ij")
    e2 = earth.F * (2 - earth.F)
    N = earth.A_KM / np.sqrt(1 - e2 * np.sin(la) ** 2)
    xyz = np.stack((N * np.cos(la) * np.cos(lo), N * np.cos(la) * np.sin(lo), N * (1 - e2) * np.sin(la)), axis=-1)
    up = np.stack((np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)), axis=-1)
    return xyz.reshape(-1, 3), up.reshape(-1, 3)


# Math: MB.4 (slide MB): the covered part of the disk, for arrays.
def covered(sep, m, r):
    """moonbodies.coverage for arrays: the covered part of a disk of radius r behind one of radius m.

    sep, m, r: float ndarrays (broadcast), rad: separation, front and back disk radii
    Returns: float ndarray, 0..1
    """
    s = np.maximum(sep, 1e-12)
    a = np.arccos(np.clip((s * s + r * r - m * m) / (2 * s * r), -1, 1))
    b = np.arccos(np.clip((s * s + m * m - r * r) / (2 * s * m), -1, 1))
    part = (r * r * (a - np.sin(2 * a) / 2) + m * m * (b - np.sin(2 * b) / 2)) / (np.pi * r * r)
    return np.where(sep >= m + r, 0.0, np.where(sep <= np.abs(m - r), np.minimum(1.0, (m / r) ** 2), part))


# Math: MM.1-MM.3 (slide MM): the event followed over a grid of places; first and last touch on Earth.
def fields(spice, s, et_ref, radius_km, grid_deg=GRID_DEG, step_s=TIME_STEP_S, block=6000, body=None, cover=False):
    """The grid's fields for a star direction s (J2000 unit vector) around the reference time et_ref (an event's
    time somewhere on Earth), or for body = (SPICE name, radius km): a moving disk, s unused; dmin_km is then the limb's
    distance scaled so that radius_km is the first touch, and din_km < 0 where the disk is fully hidden;
    cover (eclipse.py): also cover (the largest covered part of the disk while it is up), vis (> 0 where any of the event
    is up) and et_max. dict(lat, lon, et (the event's span), and (lat x lon) arrays: occ, et_d, et_r, alt_d,
    alt_r, alt_ca, sun_d, limb_d (+ bright, - dark), dmin_km).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    s: (3,) float or None, J2000 unit vector toward the star (None with body)
    et_ref: float, ET (TDB seconds past J2000) near the event
    radius_km: float, km, the limb radius (LIMB_RADIUS_KM; eclipses: the Moon's outer radius)
    grid_deg: float, deg, the grid step
    step_s: float, s, the time grid
    block: int, grid points per block (memory)
    body: (SPICE name str, radius km float) or None
    cover: bool, eclipse fields (cover, vis, et_max)
    Returns: dict (as above, + global (start, end) ET or None) or None (the shadow misses the Earth)
    """
    if body:
        target = lambda t: np.asarray(spice.spkpos(body[0], float(t), "J2000", "CN", "EARTH")[0], float)
        s = target(et_ref)
    s = np.asarray(s, float) / np.linalg.norm(s)
    e = np.cross([0.0, 0.0, 1.0], s)
    e /= np.linalg.norm(e)
    n = np.cross(s, e)
    moon = lambda t: np.asarray(spice.spkpos("MOON", float(t), "J2000", "CN", "EARTH")[0], float)
    # the span: the shadow's axis within (Earth + limb radius) of the Earth's centre, in the plane
    coarse = et_ref + np.arange(-6 * 3600.0, 6 * 3600.0 + 1, 120.0)
    reach = []


    def axis(t):
        """(Moon, the shadow axis' direction, the shadow's radius at the Earth): for a star the cylinder along s; for a
        body the cone of the first touch (its edge rays cross between the body and the Moon)."""
        M = moon(t)
        if not body:
            return M, s, radius_km
        w = target(t) - M
        far = float(np.linalg.norm(w))
        w = w / far
        return M, w, radius_km + (radius_km + body[1]) * float(M @ w) / far

    for t in coarse:
        M, w, r_sh = axis(t)
        reach.append(np.linalg.norm(M - (M @ w) * w) < r_sh + EARTH_R_KM + 50.0 and float(M @ w) > 0)
    reach = np.array(reach)
    if not reach.any():
        return None
    k0, k1 = np.flatnonzero(reach)[[0, -1]]
    ets = np.arange(coarse[max(k0 - 1, 0)], coarse[min(k1 + 1, len(coarse) - 1)] + 1, step_s)
    T = len(ets)
    Ms = np.array([moon(t) for t in ets])                                  # (T, 3)
    Ss = np.array([np.asarray(spice.spkpos("SUN", float(t), "J2000", "CN", "EARTH")[0], float) for t in ets])
    Rs = np.array([np.asarray(spice.pxform("ITRF93", "J2000", float(t)), float) for t in ets])   # (T, 3, 3)
    Ts = np.array([target(t) for t in ets]) if body else None               # (T, 3)
    m2 = np.stack((Ms @ n, Ms @ e), axis=1)                                 # the axis in the plane (T, 2)
    sun_from_moon = Ss - Ms
    sun_from_moon /= np.linalg.norm(sun_from_moon, axis=1, keepdims=True)
    sun_dir = Ss / np.linalg.norm(Ss, axis=1, keepdims=True)

    lat = np.arange(-90.0, 90.0 + 1e-9, grid_deg)
    lon = np.arange(-180.0, 180.0 + 1e-9, grid_deg)
    xyz, up = _itrf_grid(lat, lon)
    P = len(xyz)
    out = {k: np.full(P, np.nan) for k in ("et_d", "et_r", "alt_d", "alt_r", "alt_ca", "sun_d", "limb_d", "dmin_km")}
    if body:
        out["din_km"] = np.full(P, np.nan)
        if cover:
            out.update({k: np.full(P, np.nan) for k in ("cover", "vis", "et_max")})
    occ = np.zeros(P, bool)
    for b0 in range(0, P, block):
        X, U = xyz[b0:b0 + block], up[b0:b0 + block]
        O = np.einsum("tij,pj->tpi", Rs, X)                                 # (T, B, 3) J2000
        UP = np.einsum("tij,pj->tpi", Rs, U)
        rel = Ms[:, None, :] - O                                            # observer -> Moon
        if body:                                                            # angles between the two disks (T, B)
            tv = Ts[:, None, :] - O
            dm, dt = np.linalg.norm(rel, axis=2), np.linalg.norm(tv, axis=2)
            tv /= dt[..., None]
            sep = 2.0 * np.arcsin(np.minimum(1.0, 0.5 * np.linalg.norm(rel / dm[..., None] - tv, axis=2)))
            rm, rt = np.arcsin(radius_km / dm), np.arcsin(body[1] / dt)
            d = radius_km + (sep - rm - rt) * dm                            # radius_km = the first touch
            out["din_km"][b0:b0 + block] = ((sep - np.abs(rm - rt)) * dm).min(axis=0)
        else:
            o2 = np.stack((O @ n, O @ e), axis=2)
            d = np.linalg.norm(m2[:, None, :] - o2, axis=2)                 # (T, B) distance from the axis
        sin_alt = np.einsum("tpi,tpi->tp", UP, rel) / np.linalg.norm(rel, axis=2)
        sun_alt = np.einsum("tpi,ti->tp", UP, sun_dir)
        g = d - radius_km
        kmin = np.argmin(d, axis=0)
        cols = np.arange(len(X))
        if cover:
            alt_deg = np.degrees(np.arcsin(np.clip(sin_alt, -1, 1)))
            out["cover"][b0:b0 + block] = np.where(sin_alt > 0, covered(sep, rm, rt), 0.0).max(axis=0)
            out["vis"][b0:b0 + block] = np.minimum(-g / DEG_KM, alt_deg).max(axis=0)
            k1 = np.clip(kmin, 1, T - 2)                                    # the minimum between the steps (parabola)
            y0, y1, y2 = d[k1 - 1, cols], d[k1, cols], d[k1 + 1, cols]
            den = y0 - 2 * y1 + y2
            out["et_max"][b0:b0 + block] = ets[k1] + step_s * np.clip(
                0.5 * (y0 - y2) / np.where(den > 1e-9, den, 1e9), -1, 1)
        out["dmin_km"][b0:b0 + block] = d[kmin, cols]
        out["alt_ca"][b0:b0 + block] = np.degrees(np.arcsin(np.clip(sin_alt[kmin, cols], -1, 1)))
        inside = g < 0
        any_in = inside.any(axis=0)
        occ[b0:b0 + block] = any_in
        # D: the first step inside (the one before it outside); R: the last inside (the next outside)
        kd = np.argmax(inside, axis=0)
        kr = T - 1 - np.argmax(inside[::-1], axis=0)
        for key_t, key_a, kk, k_out in (("et_d", "alt_d", kd, kd - 1), ("et_r", "alt_r", kr, kr + 1)):
            valid = any_in & (k_out >= 0) & (k_out < T)
            ko = np.clip(k_out, 0, T - 1)
            g0, g1 = g[ko, cols], g[kk, cols]
            f = np.where(valid, g0 / np.where(g0 - g1 == 0, 1, g0 - g1), np.nan)   # fraction from k_out to kk
            out[key_t][b0:b0 + block] = np.where(valid, ets[ko] + f * (ets[kk] - ets[ko]), np.nan)
            sa = sin_alt[ko, cols] + f * (sin_alt[kk, cols] - sin_alt[ko, cols])
            out[key_a][b0:b0 + block] = np.where(valid, np.degrees(np.arcsin(np.clip(sa, -1, 1))), np.nan)
            if key_t == "et_d":
                su = sun_alt[ko, cols] + f * (sun_alt[kk, cols] - sun_alt[ko, cols])
                out["sun_d"][b0:b0 + block] = np.where(valid, np.degrees(np.arcsin(np.clip(su, -1, 1))), np.nan)
                # the limb at D: the contact point (centre -> star ray) against the Sun's direction from the Moon
                sp = tv[kk, cols] if body else np.broadcast_to(s, (len(X), 3))
                off = rel[kk, cols] - np.einsum("pi,pi->p", rel[kk, cols], sp)[:, None] * sp
                cdir = -off / np.linalg.norm(off, axis=1, keepdims=True)
                out["limb_d"][b0:b0 + block] = np.where(valid, np.einsum("pi,pi->p", cdir, sun_from_moon[kk]), np.nan)
    shape = (len(lat), len(lon))
    res = {k: v.reshape(shape) for k, v in out.items()}
    res.update(lat=lat, lon=lon, occ=occ.reshape(shape), et=(float(ets[0]), float(ets[-1])), radius_km=radius_km)
    # the global start and end: the shadow cylinder touching the Earth's outline (exact, not the grid's points):
    # the axis' distance from the Earth's centre in the plane = limb radius + the outline's radius there (WGS84
    # ellipse seen along s: A at the equator ... C x A / sqrt(A^2 sin^2 + C^2 cos^2) towards the poles)
    from scipy.optimize import brentq
    from pysyzygos import earth

    def gap(t):
        M, w, r_sh = axis(t)
        ee = np.cross([0.0, 0.0, 1.0], w)
        ee /= np.linalg.norm(ee)
        x, y = float(M @ ee), float(M @ np.cross(w, ee))
        nz = w[2]                                                       # the pole's tilt against the plane
        ang = math.atan2(y, x)                                          # direction of the axis' footprint
        sinb = math.sin(ang) * math.sqrt(max(0.0, 1 - nz * nz))         # how far towards the projected pole
        r_out = earth.A_KM * earth.C_KM / math.sqrt(earth.A_KM ** 2 * sinb ** 2 + earth.C_KM ** 2 * (1 - sinb ** 2))
        return math.hypot(x, y) - (r_sh + r_out)
    g = np.array([gap(t) for t in ets])
    ins = np.flatnonzero(g < 0)
    g0 = g1 = None
    if len(ins):
        i0, i1 = ins[0], ins[-1]
        g0 = brentq(gap, ets[i0 - 1], ets[i0]) if i0 > 0 else float(ets[0])
        g1 = brentq(gap, ets[i1], ets[i1 + 1]) if i1 < len(ets) - 1 else float(ets[-1])
    res["global"] = (g0, g1)
    return res


# ----------------------------------------------------------------------------------------------- KML
LINE = {"limit_up": ("Occultation limit", "ff3d8015", 3), "limit_down": ("Occultation limit, Moon below the horizon",
                                                                          "ff3d8015", 1),
        "hidden": ("Fully hidden limit", "ff9d2fd9", 2), "d_hz": ("Disappearance with the Moon on the horizon", "ff2626dc", 2),
        "r_hz": ("Reappearance with the Moon on the horizon", "ffeb6325", 2),
        "sun": ("Sun on the horizon at disappearance", "ff0b9ef5", 2),
        "limb": ("Dark/bright limb boundary at disappearance", "ffed3a7c", 2),
        "time": ("Disappearance at", "ff8a8a8a", 1)}
AREA = {"both": ("Visible: disappearance and reappearance", "80f16663"),     # KML colours: aabbggrr
        "d_only": ("Visible: disappearance only", "60b672f4"),
        "r_only": ("Visible: reappearance only", "60f8bd38")}


def _coords(line):
    """KML coordinate text of a polyline of (lat, lon) points.

    line: list of (lat, lon) floats, deg
    Returns: str
    """
    return " ".join(f"{lo:.4f},{la:.4f},0" for la, lo in line)


def kml(F, title, spice=None, site=None, min_alt=0.0):
    """KML text of the map: areas (polygons), lines, the site (pin 'Observer').

    F: dict of fields()
    title: str, the document's name
    spice: the SPICE module or None (time labels)
    site: dict(name, lat, lon) or None
    min_alt: float, deg, the altitude of the visibility lines
    Returns: str (KML)
    """
    lat, lon = F["lat"], F["lon"]
    occ = F["occ"]
    lim = (F["radius_km"] - F["dmin_km"]) / DEG_KM                       # + inside the band, degrees-ish
    altd = np.where(occ, F["alt_d"] - min_alt, lim)
    altr = np.where(occ, F["alt_r"] - min_alt, lim)
    altd = np.where(np.isfinite(altd), altd, lim)
    altr = np.where(np.isfinite(altr), altr, lim)
    pm = []
    for key, f in (("both", np.minimum(np.minimum(altd, altr), lim)),
                   ("d_only", np.minimum(np.minimum(altd, -altr), lim)),
                   ("r_only", np.minimum(np.minimum(altr, -altd), lim))):
        pad = np.pad(f, 1, constant_values=-1.0)                         # closed rings at the grid's edges
        plat = np.concatenate(([lat[0] - 1e-6], lat, [lat[-1] + 1e-6]))
        plon = np.concatenate(([lon[0] - 1e-6], lon, [lon[-1] + 1e-6]))
        name, col = AREA[key]
        for ring in contours(pad, plat, plon, 0.0):
            if len(ring) < 4:
                continue
            pm.append(f'<Placemark><name>{name}</name><Style><LineStyle><color>{col[:2]}{col[2:]}</color><width>0'
                      f'</width></LineStyle><PolyStyle><color>{col}</color></PolyStyle></Style><Polygon>'
                      f'<outerBoundaryIs><LinearRing><coordinates>{_coords(ring)}</coordinates></LinearRing>'
                      f'</outerBoundaryIs></Polygon></Placemark>')

    def lines(key, f, level=0.0, name=None, split=None):
        nm, col, w = LINE[key]
        for ln in contours(f, lat, lon, level):
            if len(ln) < 2:
                continue
            if split is None:
                parts = [(nm if name is None else name, col, w, ln)]
            else:                                                        # solid where split > 0, thin where not
                v = sample(split, lat, lon, ln) > 0
                parts, cur = [], [ln[0]]
                for p_, ok_prev, ok in zip(ln[1:], v[:-1], v[1:]):
                    cur.append(p_)
                    if ok != ok_prev:
                        parts.append((ok_prev, cur))
                        cur = [p_]
                parts.append((v[-1], cur))
                parts = [(LINE["limit_up" if up_ else "limit_down"][0], col, LINE["limit_up" if up_ else "limit_down"][2],
                          seg) for up_, seg in parts if len(seg) > 1]
            for nm_, col_, w_, seg in parts:
                pm.append(f'<Placemark><name>{nm_}</name><Style><LineStyle><color>{col_}</color><width>{w_}</width>'
                          f'</LineStyle></Style><LineString><tessellate>1</tessellate><coordinates>{_coords(seg)}'
                          f'</coordinates></LineString></Placemark>')

    lines("limit_up", F["radius_km"] - F["dmin_km"], split=F["alt_ca"])
    if F.get("din_km") is not None:                                      # a disk: where it is hidden as a whole
        lines("hidden", np.where(F["alt_ca"] > 0, -F["din_km"], np.nan))
    inside = lambda f: np.where(occ, f, np.nan)
    lines("d_hz", inside(F["alt_d"]))
    lines("r_hz", inside(F["alt_r"]))
    lines("sun", inside(np.where(F["alt_d"] > 0, F["sun_d"], np.nan)))
    lines("limb", inside(np.where(F["alt_d"] > 0, F["limb_d"], np.nan)))
    # D at whole times, where the Moon is up
    t0, t1 = F["global"]
    if t0 is not None and spice is not None:
        span = (t1 - t0) / 60.0
        step = next(v for v in (10, 15, 20, 30, 60) if span / v <= 12)
        td = inside(np.where(F["alt_d"] > 0, F["et_d"], np.nan))
        first = math.ceil(t0 / 60.0 / step) * step * 60.0
        for t in np.arange(first, t1, step * 60.0):
            utc = spice.et2utc(float(t), "ISOC", 0)[11:16]
            lines("time", td, level=float(t), name=f"Disappearance at {utc} UT")
    if site:
        pm.append(f'<Placemark><name>Observer</name><description>{site.get("name", "")}</description><Point>'
                  f'<coordinates>{site["lon"]:.5f},{site["lat"]:.5f},0</coordinates></Point></Placemark>')
    return ('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f'<name>{title}</name>' + "".join(pm) + "</Document></kml>")
