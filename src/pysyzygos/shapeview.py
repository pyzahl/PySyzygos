"""shapeview.py - an asteroid's shape model at an event, seen on the fundamental plane from the observer (telescope
view) or from the star (planeview.py), shaded inside its outline, with the site's chord across it: where the star
disappears and reappears for this shape and orientation, and how long, beside the circle of the prediction.

Made on click (GUI /api/shape.svg, report link '3D'); the models come from shapemodels.py. No SPICE: the GUI process
draws it (the Sun's direction from a low-precision solar formula, enough for shading).

Light (System tab, gui_state 'shape_light', env PYSYZYGOS_SHAPE_LIGHT): 'artificial' (default: from the viewer's
side, upper left, for the shape's structure) or 'sun' (the real illumination at the event: the terminator, the night
side dark).
"""
import datetime as dt
import json
import math
import os
import re

import numpy as np

from pysyzygos import planeview
from pysyzygos import shapemodels as SM
from pysyzygos.constants import AU_KM, C_KM_S, OBLIQUITY_J2000_ARCSEC, SHAPE_PHASES, TDB_MINUS_UTC_S
from pysyzygos.version import __version__  # noqa: F401  (every module records the version it belongs to)

SHOW = {"latest": "the newest two models", "all": "all models"}
SHOW_DEFAULT = "latest"
SHOW_N = 2                               # models drawn with 'latest' (DAMIT's mirror pole pair is often two)
PER_ROW = 3                              # panels per row with 'all'
LIGHTS = {"artificial": "artificial light (shape's structure)", "sun": "the Sun (real illumination)"}
LIGHT_DEFAULT = "artificial"
ENV = "PYSYZYGOS_SHAPE_LIGHT"
STATE_KEY = "shape_light"
NIGHT_FRAC = 0.25                        # star view with Sun light: less of the visible side lit -> artificial light
ART_LIGHT = (-0.45, 0.55, 0.70)          # artificial light in screen axes (right, up, toward the viewer)
AMBIENT = 0.18                           # brightness of facets turned away from the light
PANEL = 340                              # px per model panel
BASE_RGB = (222, 214, 204)               # surface color at full light
N_CHORD = 1600                           # samples along the chord
N_CHORD_ENV = 300                        # samples per phase of the envelope
MIN_PX = 2.5                             # px: smaller bodies are drawn as a marker of this radius
CAND_COLORS = {"A": "#a78bfa", "B": "#fb923c"}   # Gaia DR4 candidate solutions, as moonview's A/B (lighter on dark)
CAND_GHOSTS = 8                          # possible places drawn on each candidate orbit
MIN_W = 640                              # px, the picture's least width
TINY_PX = 6.0                            # px: a moon drawn smaller than this gets its own zoom panel
SEP_FACTOR = 8.0                         # moons farther than this x the primary's size: overview + zoom panels
FAR_FACTOR = 2.5                         # a track farther than this x the picture's half width: arrow only
WRAP = 52                                # characters per text line under a panel


def light_mode(folder=None):
    """The light to draw with: env PYSYZYGOS_SHAPE_LIGHT, else gui_state.json's 'shape_light', else artificial.

    folder: str or None, the data folder holding gui_state.json (None: pysyzygos.home.HOME)
    Returns: str, 'artificial' or 'sun'
    """
    v = os.environ.get(ENV, "").strip().lower()
    if v in LIGHTS:
        return v
    try:
        if folder is None:
            from pysyzygos import home
            folder = home.HOME
        with open(os.path.join(folder, planeview.STATE_FILE), encoding="utf-8") as f:
            v = str(json.load(f).get(STATE_KEY) or "")
    except (OSError, ValueError, AttributeError):
        v = ""
    return v if v in LIGHTS else LIGHT_DEFAULT


def show_mode(folder=None):
    """Which models a picture shows: env PYSYZYGOS_SHAPE_MODELS, else gui_state.json's 'shape_models', else latest.

    folder: str or None, the data folder (None: pysyzygos.home.HOME)
    Returns: str, 'latest' or 'all'
    """
    v = os.environ.get("PYSYZYGOS_SHAPE_MODELS", "").strip().lower()
    if v in SHOW:
        return v
    try:
        if folder is None:
            from pysyzygos import home
            folder = home.HOME
        with open(os.path.join(folder, planeview.STATE_FILE), encoding="utf-8") as f:
            v = str(json.load(f).get("shape_models") or "")
    except (OSError, ValueError, AttributeError):
        v = ""
    return v if v in SHOW else SHOW_DEFAULT


def release(meta):
    """A model's release date (DAMIT's 'version', YYYY-MM-DD), '' when it has none.

    meta: dict, model.json
    Returns: str
    """
    v = str(meta.get("version") or "")
    return v if len(v) == 10 and v[4] == "-" and v[7] == "-" else ""


def _f(v):
    """A float or None (empty, NaN, text).

    v: any
    Returns: float or None
    """
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _jd(utc):
    """Julian date of an ISO UTC time.

    utc: str, 'YYYY-MM-DDTHH:MM:SS[.fff]'
    Returns: float
    """
    t = dt.datetime.fromisoformat(str(utc).strip().replace("Z", "")[:26]).replace(tzinfo=dt.timezone.utc)
    return 2440587.5 + t.timestamp() / 86400.0


# Math: SM.4 (slide SM): the Sun's geocentric ecliptic longitude L = L0 + C (mean longitude, equation of center;
# Astronomical Almanac low-precision formula, ~0.01 deg), distance R au; J2000 by the obliquity
def sun_geocentric(jd):
    """The Sun's geocentric position in J2000 (au), low precision (~0.01 deg): for the shading only.

    jd: float, Julian date
    Returns: (3,) float, au
    """
    n = jd - 2451545.0
    g = math.radians((357.528 + 0.9856003 * n) % 360.0)
    lon = math.radians((280.460 + 0.9856474 * n) % 360.0 + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    r = 1.00014 - 0.01671 * math.cos(g) - 0.00014 * math.cos(2 * g)
    eps = math.radians(OBLIQUITY_J2000_ARCSEC / 3600.0)
    return r * np.array([math.cos(lon), math.cos(eps) * math.sin(lon), math.sin(eps) * math.sin(lon)])


def plane_axes(ra_deg, dec_deg):
    """The fundamental plane's axes: z toward the star, x east = (0,0,1) x z, y north = z x x.

    ra_deg, dec_deg: float, deg, the star (corrected direction)
    Returns: (ex, ny, z) each (3,) float
    """
    ra, de = math.radians(ra_deg), math.radians(dec_deg)
    z = np.array([math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de)])
    ex = np.cross([0.0, 0.0, 1.0], z)
    ex /= np.linalg.norm(ex)
    return ex, np.cross(z, ex), z


def track(record):
    """The observer's place and the shadow's motion on the plane at the event.

    record: dict, the event's record (offset_east_km/offset_north_km: axis minus observer, km; motion_ra_ash/
        motion_dec_ash; speed_kms)
    Returns: (observer (east, north) km relative to the body's center, motion (east, north) unit, speed km/s) with
        None where the record lacks the numbers
    """
    from pysyzygos import moonpos
    dx, dy = _f(record.get("offset_east_km")), _f(record.get("offset_north_km"))
    obs = None if dx is None or dy is None else np.array([-dx, -dy])
    m = moonpos.track_direction(record)
    return obs, (np.array(m, float) if m is not None else None), _f(record.get("speed_kms"))


def _inside(P, tri):
    """Which points lie inside any of the triangles (2D).

    P: (n, 2) float, points
    tri: (m, 3, 2) float, triangles
    Returns: (n,) bool
    """
    out = np.zeros(len(P), bool)
    for k in range(0, len(tri), 4000):                           # blocks: n x 4000 at a time
        t = tri[k:k + 4000]
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        v0, v1 = c - a, b - a
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        den = d00 * d11 - d01 * d01
        ok = np.abs(den) > 1e-18
        v2 = P[:, None, :] - a[None, :, :]
        d02, d12 = (v2 * v0).sum(2), (v2 * v1).sum(2)
        with np.errstate(divide="ignore", invalid="ignore"):
            u = (d11 * d02 - d01 * d12) / den
            w = (d00 * d12 - d01 * d02) / den
        out |= ((u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9) & ok).any(1)
    return out


# Math: SM.5 (slide SM): the observer at time tau after the event: o - m v tau on the plane; D/R where it enters/leaves
# the projected body (o = observer minus the body's center, m the shadow's motion relative to the observer)
def chord(tri, obs, mot, speed, span_km, n=N_CHORD, bodies_tri=None):
    """Where the observer's track crosses the projected body: the in/out points and their times.

    tri: (m, 3, 2) float, the projected facets (east, north) km
    obs: (2,) float, the observer relative to the center at the event (km)
    mot: (2,) float, unit motion of the shadow
    speed: float or None, km/s
    span_km: float, half length of the track examined
    n: int, samples
    bodies_tri: list of (name, (k, 3, 2) triangles) or None: which body each crossing belongs to
    Returns: list of dict(enter_km, leave_km (along -mot from obs), dur_s, d_s, r_s (s after the event, None without
        speed), body (name or ''))
    """
    s = np.linspace(-span_km, span_km, n)                  # along the observer's motion relative to the body
    P = obs[None, :] - s[:, None] * mot[None, :]
    ins = _inside(P, tri)
    out, i = [], 0
    step = s[1] - s[0]
    while i < len(s):
        if ins[i]:
            j = i
            while j + 1 < len(s) and ins[j + 1]:
                j += 1
            a = s[i] - (0.5 * step if i > 0 else 0.0)            # the edges halfway between samples
            b = s[j] + (0.5 * step if j < len(s) - 1 else 0.0)
            v = speed if speed else None
            mid = obs - 0.5 * (a + b) * mot
            body = next((nm for nm, t in (bodies_tri or []) if len(t) and _inside(mid[None, :], t)[0]), "")
            out.append(dict(enter_km=float(a), leave_km=float(b), dur_s=(b - a) / v if v else None,
                            d_s=a / v if v else None, r_s=b / v if v else None, body=body))
            i = j + 1
        else:
            i += 1
    return out


def silhouette(F, vis):
    """The outline's edges: those between a facet facing the viewer and one facing away.

    F: (m, 3) int, facets
    vis: (m,) bool, facing the viewer
    Returns: (k, 2) int, vertex pairs
    """
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    fv = np.concatenate([vis, vis, vis])
    key = np.sort(e, axis=1)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    nvis = np.bincount(inv, weights=fv.astype(float), minlength=len(uniq))
    ntot = np.bincount(inv, minlength=len(uniq))
    return uniq[(nvis > 0) & (nvis < ntot)]


def sphere_mesh(r_km, n=14):
    """A UV sphere (counter-clockwise from outside): a moon known by its size only.

    r_km: float, km
    n: int, latitude bands
    Returns: (V (k, 3) float km, F (m, 3) int)
    """
    th = np.linspace(0.0, math.pi, n + 1)[1:-1]
    ph = np.linspace(0.0, 2.0 * math.pi, 2 * n, endpoint=False)
    V = np.vstack([[0.0, 0.0, r_km], np.array([[r_km * math.sin(t) * math.cos(q), r_km * math.sin(t) * math.sin(q),
                                                  r_km * math.cos(t)] for t in th for q in ph]), [0.0, 0.0, -r_km]])
    m, F = len(ph), []
    for k in range(m):
        F.append([0, 1 + k, 1 + (k + 1) % m])
    for i in range(len(th) - 1):
        for k in range(m):
            a, b = 1 + i * m + k, 1 + i * m + (k + 1) % m
            F += [[a, a + m, b], [b, a + m, b + m]]
    last = 1 + (len(th) - 1) * m
    for k in range(m):
        F.append([last + k, len(V) - 1, last + (k + 1) % m])
    return V, np.array(F, int)


def _event_time(record):
    """The event's time minus the light time (the body as it was), JD; None without a time.

    record: dict
    Returns: float or None
    """
    utc = record.get("best_utc")
    if not utc:
        return None
    return _jd(utc) - ((_f(record.get("dist_au")) or 0.0) * AU_KM / C_KM_S) / 86400.0


def place(record, moon):
    """A placed moon's center in J2000 relative to the predicted point (km): east, north on the plane, line of sight.

    record: dict, the event's record (star_ra, star_dec)
    moon: dict (east_km, north_km, los_km: + away from the observer, toward the star)
    Returns: (3,) float, km
    """
    ex, ny, z = plane_axes(_f(record["star_ra"]), _f(record["star_dec"]))
    return (_f(moon.get("east_km")) or 0.0) * ex + (_f(moon.get("north_km")) or 0.0) * ny + \
        (_f(moon.get("los_km")) or 0.0) * z


def moon_bodies(record, moons, secondary=None):
    """The moons as bodies of the scene: a radar model of the secondary when there is one (and one moon), else a
    sphere of the moon's radius; moons without a radius are left out.

    record: dict, the event's record
    moons: list of dict (moonpos: name, east_km, north_km, los_km, r_km, note)
    secondary: (meta, V, F) or None, a stored model of the secondary (shapemodels, component 'secondary')
    Returns: (bodies [dict(name, W (k, 3) km J2000, F, kind 'moon', r_km, mesh 'model'|'sphere')], skipped [names])
    """
    jd = _event_time(record)
    out, skipped = [], []
    real = [m for m in moons if not str(m.get("note") or "").startswith("primary")]
    for m in real:
        off = place(record, m)
        if secondary is not None and len(real) == 1:
            meta, V, F = secondary
            if meta["spin"].get("kind") == "locked":                # DART's Dimorphos: long axis to the primary
                R = SM.locked_to_j2000(np.asarray(record.get("_primary_off", np.zeros(3)), float) - off,
                                       SM.pole_vector(meta["spin"]))
            else:
                R = SM.body_to_j2000(meta["spin"], jd)
            W = V @ R.T + off
            r = (3.0 * abs(SM.volume(V, F)) / (4.0 * math.pi)) ** (1.0 / 3.0)
            out.append(dict(name=m.get("name") or "moon", W=W, F=F, kind="moon", r_km=r, mesh="model"))
        elif _f(m.get("r_km")):
            V, F = sphere_mesh(_f(m["r_km"]))
            out.append(dict(name=m.get("name") or "moon", W=V + off, F=F, kind="moon", r_km=_f(m["r_km"]),
                            mesh="sphere"))
        else:
            skipped.append(m.get("name") or "moon")
    return out, skipped


def components_kind(record):
    """'primary' / 'satellite I' / ... when the event predicts a binary's body ('617+S1'), else ''.

    record: dict
    Returns: str
    """
    from pysyzygos import components
    k = components.kind_of(str(record.get("target_id", "")).strip())
    return k if k and k != "primary" else ""


def primary_offset(record, moons):
    """Where the primary is relative to the predicted point: JPL's system point lists the primary among the moons
    (note 'primary; ...'); else the prediction is the primary itself.

    record: dict
    moons: list of dict or None
    Returns: (3,) float, km J2000
    """
    pm = next((m for m in (moons or []) if str(m.get("note") or "").startswith("primary")), None)
    return place(record, pm) if pm is not None else np.zeros(3)


def project(meta, V, F, record, light="artificial", view=None, phase_offset_deg=0.0, n_chord=N_CHORD,
            moons=None, center=None, primary=True):
    """One model at the event on the plane, with the moons placed around it: facets, shading, outline, the chord.

    meta: dict, model.json
    V: (n, 3) float, vertices
    F: (m, 3) int, facets (counter-clockwise from outside)
    record: dict, the event's record (star_ra, star_dec, best_utc, dist_au, r_km, offsets, motion, speed_kms)
    light: str, 'artificial' or 'sun'
    view: str or None, planeview's view
    phase_offset_deg: float, deg added to the rotation angle (the envelope)
    n_chord: int, samples along the chord
    moons: list of dict or None, moon_bodies() bodies (placed); with JPL's system point the primary moves by
        primary_offset (record key '_primary_off' set by the caller)
    center: (2,) float or None, km on the plane: the panel's center (a zoom on one body)
    primary: bool, draw the primary (False: the moons only)
    Returns: dict (pts (n, 2) east/north km from the panel center, F, order, shade, vis, edges, scale, how, chords,
        jd, obs, mot, speed, ext, bodies [dict(name, kind, center (2,), r_km, mesh)], phase_sigma, lost, night (star
        view with Sun light: its night side drawn in artificial light)) or None when the record lacks the star or the
        time
    """
    ra, de = _f(record.get("star_ra")), _f(record.get("star_dec"))
    jd = _event_time(record)
    if ra is None or de is None or jd is None:
        return None
    dist = _f(record.get("dist_au"))
    k, how = SM.scale_to_km(meta, V, F, _f(record.get("r_km")))
    ex, ny, z = plane_axes(ra, de)
    bodies = []
    if primary:
        R = SM.body_to_j2000(meta["spin"], jd, phase_offset_deg)
        off = np.asarray(record.get("_primary_off", np.zeros(3)), float)
        r_p = (3.0 * abs(SM.volume(V * k, F)) / (4.0 * math.pi)) ** (1.0 / 3.0)
        bodies.append(dict(name=str(record.get("_primary_name") or record.get("target_name") or "primary"), W=(V * k) @ R.T + off, F=F,
                           kind="primary", r_km=r_p, mesh="model"))
    bodies += list(moons or [])
    c0 = np.zeros(2) if center is None else np.asarray(center, float)
    Ws, Fs, base = [], [], 0
    for b in bodies:
        Ws.append(b["W"])
        Fs.append(np.asarray(b["F"]) + base)
        base += len(b["W"])
    W, Fa = np.vstack(Ws), np.vstack(Fs)
    east = planeview.east(view)
    pts = np.stack([W @ ex, W @ ny], axis=1) - c0
    a, b_, c = W[Fa[:, 0]], W[Fa[:, 1]], W[Fa[:, 2]]
    n = np.cross(b_ - a, c - a)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
    toward = east * (n @ z)                     # telescope (east -1): toward the observer = -z; star view: +z
    vis = toward > 0
    ns = np.stack([east * (n @ ex), n @ ny, toward], axis=1)       # normals in screen axes (right, up, to viewer)
    sun_dir = None
    if light == "sun":
        sv = sun_geocentric(jd) - (dist or 1.0) * z                 # the body lies (almost) on the star's line
        sun_dir = sv / np.linalg.norm(sv)
        L = np.array([east * (sun_dir @ ex), sun_dir @ ny, east * (sun_dir @ z)])
    else:
        L = np.array(ART_LIGHT, float)
    L = L / np.linalg.norm(L)
    night = False
    if sun_dir is not None and east > 0 and vis.any() and (ns[vis] @ L > 0.05).mean() < NIGHT_FRAC:
        L = np.array(ART_LIGHT, float) / np.linalg.norm(ART_LIGHT)      # the star side is (mostly) night
        night = True
    shade = AMBIENT + (1.0 - AMBIENT) * np.clip(ns @ L, 0.0, 1.0)
    depth = east * (((a + b_ + c) / 3.0) @ z)                       # larger = nearer the viewer
    order = np.argsort(depth)
    order = order[vis[order]]
    obs, mot, speed = track(record)
    if obs is not None:
        obs = obs - c0
    info, bt, base = [], [], 0
    for bd in bodies:
        nf = len(bd["F"])
        idx = np.arange(base, base + nf)
        base += nf
        cen = np.array([bd["W"].mean(0) @ ex, bd["W"].mean(0) @ ny]) - c0
        info.append(dict(name=bd["name"], kind=bd["kind"], center=cen, r_km=bd["r_km"], mesh=bd.get("mesh")))
        bt.append((bd["name"], pts[Fa[idx[vis[idx]]]]))
    ext = float(np.abs(pts).max()) if len(pts) else 1.0
    chords = []
    if obs is not None and mot is not None:
        chords = chord(pts[Fa[vis]], obs, mot, speed, span_km=float(np.hypot(*obs)) + 2.5 * ext, n=n_chord,
                       bodies_tri=bt if len(bodies) > 1 else None)
    return dict(pts=pts, F=Fa, order=order, shade=shade, vis=vis, edges=silhouette(Fa, vis), scale=k, how=how,
                chords=chords, jd=jd, obs=obs, mot=mot, speed=speed, ext=ext, sun_dir=sun_dir, bodies=info,
                phase_sigma=SM.phase_sigma_deg(meta["spin"], jd), lost=SM.phase_lost(meta["spin"], jd), night=night)


def envelope(meta, V, F, record, view=None, n=SHAPE_PHASES, center=None):
    """The outlines over a whole rotation (the phase not known): one silhouette per phase, and the chords' range.

    meta, V, F, record, view: as project()
    n: int, phases
    center: (2,) float or None, the panel's center (km), as project()
    Returns: dict(outlines [list of (k, 2, 2) segments km], dur_min_s, dur_max_s, miss_all bool)
    """
    outs, durs = [], []
    for i in range(n):
        p = project(meta, V, F, record, view=view, phase_offset_deg=360.0 * i / n, n_chord=N_CHORD_ENV, center=center)
        if p is None:
            continue
        outs.append(p["pts"][p["edges"]])
        durs.append(sum(c["dur_s"] or 0.0 for c in p["chords"]))
    return dict(outlines=outs, dur_min_s=min(durs) if durs else None, dur_max_s=max(durs) if durs else None,
                miss_all=bool(durs) and max(durs) == 0.0)


# ------------------------------------------------------------------------------------------------- drawing
def _esc(s):
    """Text for SVG.

    s: any
    Returns: str
    """
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _fmt_s(x):
    """Seconds with a sign, or '?'.

    x: float or None
    Returns: str
    """
    return "?" if x is None else f"{x:+.2f} s"


def panel_half(p, record):
    """The half width (km) a panel needs: the body, the prediction's circle and a near track.

    p: dict, project()
    record: dict, the event's record
    Returns: (half km, across km or None: the track's distance from the center, far bool: the track off the picture)
    """
    r = _f(record.get("r_km")) or p["ext"]
    obs = p["obs"]
    half = max(p["ext"], r) * 1.35
    for sol in (p.get("cand") or {}).get("solutions", []):       # a Gaia DR4 candidate's orbits in the picture
        if sol["a_km"] <= SEP_FACTOR * max(p["ext"], r):
            half = max(half, (sol["a_km"] + sol["rs_km"]) * 1.1)
    across, far = None, False
    if obs is not None and p["mot"] is not None:
        across = float(obs @ np.array([-p["mot"][1], p["mot"][0]]))
        if abs(across) <= FAR_FACTOR * half:                      # near: the picture takes the track in
            half = max(half, abs(across) + 0.25 * r)
        else:                                                     # far: the body stays large, an arrow points away
            far = True
    return half, across, far


def short_name(name):
    """A body's name for labels: Horizons' part names such as '(PRIMARY BODY center)' left out.

    name: str, e.g. '65803 Didymos (PRIMARY BODY center)'
    Returns: str, e.g. '65803 Didymos'
    """
    return re.sub(r"\s*\((?:PRIMARY|SECONDARY|SATELLITE)\b[^)]*\)", "", str(name), flags=re.I).strip() or str(name)


def site_text(record):
    """The place named in a picture's title: the site, or for an anywhere-on-Earth event its own ground point.

    record: dict, the event's record (scope, ground_lat, ground_lon, site_name)
    Returns: str
    """
    if str(record.get("scope") or "") == "earth":
        lat, lon = _f(record.get("ground_lat")), _f(record.get("ground_lon"))
        if lat is not None and lon is not None:
            from pysyzygos import geo
            return f"anywhere on Earth (best at {geo.earth_site(lat, lon)['name']})"
        return "anywhere on Earth"
    return str(record.get("site_name") or "")


def name_spot(bx, by, gap, width, marks, track, taken, x0, top, W):
    """A place for a body's name beside it that covers no chord mark (D/R and their letters), not the site's track
    and no other name; the first free of right, left, above, below, then the same a little farther out (else the
    least covered of them: the panel's edge and letters count most, the track least).

    bx, by: float, px, the body's center on the screen
    gap: float, px, from the center to the name (the body's radius + a margin)
    width: float, px, the name's estimated width
    marks: list of (x, y), px, chord points (their letters sit up right of them)
    track: ((x, y), (x, y)) or None, two points of the site's track line
    taken: list of (x0, y0, x1, y1), boxes of names already placed (the new one is added)
    x0, top, W: float, px, the panel's left, top and size
    Returns: (x, y, text-anchor)
    """
    def box(x, y, anchor):
        lo = x - width if anchor == "end" else x - width / 2 if anchor == "middle" else x
        return (lo, y - 10, lo + width, y + 2)

    def cost(b):                                                  # 0 = free; edges and letters weigh most
        c = 100 if (b[0] < x0 + 6 or b[2] > x0 + W - 6 or b[1] < top + 30 or b[3] > top + W - 20) else 0
        for mx, my in marks:                                      # point r 3 and its letter (12 x 12 up right)
            if b[0] - 4 < mx + 17 and mx - 4 < b[2] and b[1] - 4 < my + 4 and my - 17 < b[3]:
                c += 10
        for t in taken:
            if b[0] < t[2] and t[0] < b[2] and b[1] < t[3] and t[1] < b[3]:
                c += 10
        if track is not None:                                     # the track's distance from the box's corners
            (ax, ay), (cx, cy) = track
            dx, dy = cx - ax, cy - ay
            n = math.hypot(dx, dy) or 1.0
            ds = [((px - ax) * dy - (py - ay) * dx) / n for px in (b[0], b[2]) for py in (b[1], b[3])]
            if min(ds) < 3 and max(ds) > -3:                      # the line passes through (or touches) the box
                c += 1
        return c
    best = None
    for g in (gap, gap + 14, gap + 30):                           # nearest first, then a little farther out
        for x, y, a in ((bx + g, by - 3, "start"), (bx - g, by - 3, "end"), (bx, by - g - 2, "middle"),
                        (bx, by + g + 10, "middle"), (bx + g, by + 12, "start"), (bx - g, by + 12, "end"),
                        (bx + g, by - 14, "start"), (bx - g, by - 14, "end")):
            c = cost(box(x, y, a))
            if c == 0:
                taken.append(box(x, y, a))
                return x, y, a
            if best is None or c < best[0]:
                best = (c, x, y, a)
    _, x, y, a = best                                             # nothing free: the least covered spot
    taken.append(box(x, y, a))
    return x, y, a


def panel_svg(meta, p, env, record, x0, view=None, light="artificial", half=None, note="", y0=0.0, head=None,
              circle=True):
    """One model's panel.

    meta: dict, model.json
    p: dict, project()
    env: dict or None, envelope() when the phase is lost or not known
    record: dict, the event's record
    x0: float, px, the panel's left edge
    view: str or None, planeview's view
    light: str
    half: float or None, km, the half width shared by all panels (one scale); None: this panel's own
    note: str, a line under the model's name (e.g. 'newest of 2')
    y0: float, px, the panel's top (rows of panels)
    head: list of str or None, the text lines about the body (None: the model's: source, version, pole, ...)
    circle: bool, draw the prediction's circle (not in a moon's zoom)
    Returns: (svg str, height px from y0)
    """
    east = planeview.east(view)
    top = y0 + 30
    r = _f(record.get("r_km")) or p["ext"]
    obs = p["obs"]
    own, across, far = panel_half(p, record)
    half = half or own
    far = across is not None and abs(across) > FAR_FACTOR * half
    W = PANEL
    sc = (W / 2 - 14) / half
    cx, cy = x0 + W / 2, top + W / 2

    def X(e):
        return cx + east * e * sc

    def Y(nn):
        return cy - nn * sc
    cid = f"sv{int(x0)}_{int(y0)}"
    out = [f'<clipPath id="{cid}"><rect x="{x0 + 4}" y="{top}" width="{W - 8}" height="{W}" rx="4"/></clipPath>',
           f'<rect x="{x0 + 4}" y="{top}" width="{W - 8}" height="{W}" fill="#0b0f19" rx="4"/><g clip-path="url(#{cid})">']
    if circle:
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * sc:.1f}" fill="none" stroke="#64748b" '
                   'stroke-dasharray="4 4" stroke-width="1"/>')
    if env:
        for seg in env["outlines"]:
            d = " ".join(f"M{X(a[0]):.1f},{Y(a[1]):.1f}L{X(b[0]):.1f},{Y(b[1]):.1f}" for a, b in seg)
            out.append(f'<path d="{d}" stroke="#94a3b8" stroke-width="0.6" opacity="0.45" fill="none"/>')
    cand = p.get("cand")
    for sol in (cand or {}).get("solutions", []):                 # possible orbits and places: behind the primary
        col = CAND_COLORS.get(sol["name"], "#a855f7")
        fp = np.asarray(sol["fp"], float)
        d = "M" + "L".join(f"{X(e):.1f},{Y(nn):.1f}" for e, nn in fp)
        out.append(f'<path d="{d}" stroke="{col}" stroke-width="1.2" stroke-dasharray="5 3" fill="none" opacity="0.9"/>')
        for k in range(CAND_GHOSTS):
            e, nn = fp[int(k * (len(fp) - 1) / CAND_GHOSTS)]
            out.append(f'<circle cx="{X(e):.1f}" cy="{Y(nn):.1f}" r="{max(sol["rs_km"] * sc, MIN_PX):.1f}" '
                       f'fill="{col}" fill-opacity="0.18" stroke="{col}" stroke-width="0.8"/>')
    pts = p["pts"]
    F = p["F"]
    polys = []
    for i in p["order"]:
        t = pts[F[i]]
        g = p["shade"][i]
        col = "#%02x%02x%02x" % tuple(int(min(255, c * g)) for c in BASE_RGB)
        polys.append(f'<path d="M{X(t[0, 0]):.1f},{Y(t[0, 1]):.1f}L{X(t[1, 0]):.1f},{Y(t[1, 1]):.1f}'
                     f'L{X(t[2, 0]):.1f},{Y(t[2, 1]):.1f}Z" fill="{col}" stroke="{col}" stroke-width="0.4"/>')
    out += polys
    d = " ".join(f"M{X(pts[a][0]):.1f},{Y(pts[a][1]):.1f}L{X(pts[b][0]):.1f},{Y(pts[b][1]):.1f}" for a, b in p["edges"])
    out.append(f'<path d="{d}" stroke="#fde68a" stroke-width="1.1" fill="none"/>')
    marks = []                                                    # the chord's D/R points on the screen
    track = None                                                  # the site's track: two screen points
    if obs is not None and p["mot"] is not None:
        m = p["mot"]
        foot = obs - float(obs @ m) * m
        track = ((X(foot[0]), Y(foot[1])), (X((foot - m * half)[0]), Y((foot - m * half)[1])))
        for c in p["chords"]:
            for q in (obs - m * c["enter_km"], obs - m * c["leave_km"]):
                marks.append((X(q[0]), Y(q[1])))
    names = []
    for bd in p.get("bodies") or []:                              # specks too small to see: a marker; moons named
        bx, by = X(bd["center"][0]), Y(bd["center"][1])
        if (bd["r_km"] or 0.0) * sc < MIN_PX:
            out.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{MIN_PX}" fill="#fde68a"/>')
        if bd["kind"] == "moon" or len(p.get("bodies") or []) > 1:
            gap = max(MIN_PX, (bd["r_km"] or 0) * sc) + 3
            label = short_name(bd["name"])
            tx, ty, anchor = name_spot(bx, by, gap, len(label) * 5.6, marks, track, names, x0, top, W)
            out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="10" '
                       f'fill="#fef3c7" text-anchor="{anchor}">{_esc(label)}</text>')
    if obs is not None and p["mot"] is not None:                 # the site's chord: observer track, -motion
        m = p["mot"]
        foot = obs - float(obs @ m) * m                           # the track's point nearest the panel's center
        a0, a1 = foot + m * 3 * half, foot - m * 3 * half
        out.append(f'<line x1="{X(a0[0]):.1f}" y1="{Y(a0[1]):.1f}" x2="{X(a1[0]):.1f}" y2="{Y(a1[1]):.1f}" '
                   'stroke="#38bdf8" stroke-width="1.2" stroke-dasharray="6 3"/>')
        for c in p["chords"]:
            e0, e1 = obs - m * c["enter_km"], obs - m * c["leave_km"]
            out.append(f'<line x1="{X(e0[0]):.1f}" y1="{Y(e0[1]):.1f}" x2="{X(e1[0]):.1f}" y2="{Y(e1[1]):.1f}" '
                       'stroke="#ef4444" stroke-width="2.4"/>')
            for q, lab in ((e0, "D"), (e1, "R")):
                out.append(f'<circle cx="{X(q[0]):.1f}" cy="{Y(q[1]):.1f}" r="3" fill="#ef4444"/>'
                           f'<text x="{X(q[0]) + 5:.1f}" y="{Y(q[1]) - 4:.1f}" font-size="11" fill="#fecaca">{lab}</text>')
        if not far:
            tip = obs - m * 0.9 * half                             # where the site goes (relative to the body)
            left = X(tip[0]) < X(obs[0])                           # where the site goes on the screen
            out.append(f'<text x="{X(tip[0]):.1f}" y="{Y(tip[1]):.1f}" font-size="10" fill="#7dd3fc" '
                       f'text-anchor="{"start" if left else "end"}">{"← site" if left else "site →"}</text>')
        else:                                                      # an arrow toward the far-off track
            u = np.array([-m[1], m[0]]) * (1.0 if across > 0 else -1.0)
            b0, b1 = u * 0.55 * half, u * 0.92 * half
            out.append(f'<line x1="{X(b0[0]):.1f}" y1="{Y(b0[1]):.1f}" x2="{X(b1[0]):.1f}" y2="{Y(b1[1]):.1f}" '
                       'stroke="#38bdf8" stroke-width="1.6" marker-end="url(#svarr)"/>'
                       f'<text x="{X(b1[0] * 0.8):.1f}" y="{Y(b1[1] * 0.8) - 6:.1f}" font-size="10" fill="#7dd3fc" '
                       f'text-anchor="middle">site track {abs(across):,.0f} km</text>')
    out.append("</g>")                                            # end of the clipped picture
    # compass and scale
    out.append(f'<text x="{x0 + 12}" y="{top + 14}" font-size="10" fill="#cbd5e1">N ↑</text>'
               f'<text x="{x0 + (W - 40 if east > 0 else 12)}" y="{top + 28}" font-size="10" fill="#cbd5e1">'
               f'{"E →" if east > 0 else "← E"}</text>')
    raw = max(half / 2.5, 1e-3)
    mag = 10 ** math.floor(math.log10(raw))
    bar = max(x * mag for x in (1, 2, 5) if x * mag <= raw)
    out.append(f'<line x1="{x0 + W - 18 - bar * sc:.1f}" y1="{top + W - 12}" x2="{x0 + W - 18}" y2="{top + W - 12}" '
               f'stroke="#e2e8f0" stroke-width="2"/><text x="{x0 + W - 18}" y="{top + W - 16}" font-size="10" '
               f'fill="#e2e8f0" text-anchor="end">{bar:g} km</text>')
    sp = meta["spin"]
    lines = list(head) if head is not None else [f"{SM.SOURCES[meta['source']]['credit']}: model {meta['model_id']}"
             + (f" ({meta['label']})" if meta.get("label") else "")
             + (f", version {release(meta)}" if release(meta) else ""),
             note,
             "; ".join(meta.get("refs") or []) if meta.get("source") in ("damit", "dart") else "",
             ", ".join(x for x in (("non-convex" if meta.get("convex") is False else "convex")
                                   if meta.get("source") == "damit" else "",
                                   f"quality flag {meta['quality']}" if meta.get("quality") is not None else "",
                                   f"D {meta['d_km']:g} ± {meta['d_sigma_km']:g} km" if meta.get("d_km") and
                                   meta.get("d_sigma_km") else "") if x),
             (f"pole RA {sp['ra_deg']:.1f}° Dec {sp['dec_deg']:.1f}° (J2000), P {sp['period_h']:.4f} h"
              if sp.get("kind") == "iau" else f"pole λ {sp['lambda_deg']:g}° β {sp['beta_deg']:g}°, "
              f"P {sp['period_h']:g} h"), p["how"]]
    if p.get("night"):
        lines.append("seen from the star: its night side (the Sun is behind the observer), drawn in artificial light")
    lines = [x for x in lines if x]
    if head is not None:
        pass
    elif p["phase_sigma"] is None:
        lines.append("rotation phase: uncertainty not given by the source")
    elif p["lost"]:
        lines.append(f"rotation phase lost (±{p['phase_sigma']:.0f}°): gray = all phases")
    else:
        lines.append(f"rotation phase ±{p['phase_sigma']:.0f}°")
    dur = sum(c["dur_s"] or 0.0 for c in p["chords"]) if p["speed"] else None
    circ = _f(record.get("max_duration_s"))
    if p["chords"] and any(c.get("body") for c in p["chords"]):     # several bodies: each crossing named
        for c in p["chords"]:
            lines.append(f"chord {short_name(c.get('body') or '')}: " + (f"{c['dur_s']:.2f} s (D {_fmt_s(c['d_s'])}, R "
                                                             f"{_fmt_s(c['r_s'])})" if p["speed"] else "crosses"))
    elif p["chords"]:
        c0, c1 = p["chords"][0], p["chords"][-1]
        lines.append(f"site's chord: {dur:.2f} s" if dur is not None else "site's chord: crosses")
        lines[-1] += f" (D {_fmt_s(c0['d_s'])}, R {_fmt_s(c1['r_s'])} from the event)" if p["speed"] else ""
    else:
        lines.append("site's track misses this outline" + (f" ({abs(across):,.0f} km from the center)"
                                                            if across is not None else ""))
    if env and env.get("dur_max_s") is not None and not env.get("miss_all"):
        lines.append(f"over all phases: {env['dur_min_s']:.2f}-{env['dur_max_s']:.2f} s")
    if circ and circle:
        lines.append(f"prediction's circle (dashed): central {circ:.2f} s")
    if cand:
        oa = cand.get("observer_across_km")
        for sol in cand["solutions"]:
            lo, hi = sol["band"]
            inside = oa is not None and lo <= oa <= hi
            lines.append(f"possible moon {sol['name']} (Gaia DR4): {sol['a_km']:.0f} km out, ~{2 * sol['rs_km']:.0f} km "
                         f"across; place on the orbit unknown; your track "
                         + ("inside" if inside else "outside" if oa is not None else "?") + " its shadow band")
    import textwrap
    lines = [w for x in lines for w in textwrap.wrap(x, WRAP)]
    txt = "".join(f'<text x="{x0 + 8}" y="{top + W + 16 + 15 * i}" font-size="11" fill="#334155">{_esc(s)}</text>'
                  for i, s in enumerate(lines))
    return "".join(out) + txt, 30 + W + 16 + 15 * len(lines) + 6


def site_result(p, env):
    """The site's result for one model: a chord at every rotation phase, a miss at every phase, or it depends.

    p: dict, project's result (chords at the drawn phase)
    env: dict or None, envelope's result (None: the phase is known, the drawn one counts)
    Returns: str 'hit' | 'miss' | 'depends'
    """
    if env is None:
        return "hit" if p.get("chords") else "miss"
    if env.get("miss_all"):
        return "miss"
    return "hit" if (env.get("dur_min_s") or 0.0) > 0.0 else "depends"


POLE_PAIR_DEG = 60.0                      # poles further apart than this with one study's period: alternative solutions
PERIOD_SAME = 1e-4                        # relative: periods this close count as the same study's


def pole_solutions(metas):
    """Alternative pole solutions of one study (lightcurve inversion often fits two poles about 180 deg apart in
    ecliptic longitude equally well): models of one source, one release date and one period whose poles are more than
    POLE_PAIR_DEG apart.

    metas: list of dict, model.json of each model
    Returns: dict {id(meta): (k int, n int)}: solution k of n (by model id); models without such a twin left out
    """
    groups = {}
    for m in metas:
        sp = m.get("spin") or {}
        if sp.get("lambda_deg") is None or sp.get("beta_deg") is None or not sp.get("period_h"):
            continue
        groups.setdefault((m.get("source"), release(m)), []).append(m)
    out = {}
    for ms in groups.values():
        ms = sorted(ms, key=lambda m: str(m.get("model_id")))
        used = set()
        for i, a in enumerate(ms):
            if id(a) in used:
                continue
            sol = [a]
            for b in ms[i + 1:]:
                pa, pb = float(a["spin"]["period_h"]), float(b["spin"]["period_h"])
                if id(b) in used or abs(pa - pb) > PERIOD_SAME * pa:
                    continue
                if all(_pole_sep(c, b) > POLE_PAIR_DEG for c in sol):
                    sol.append(b)
            if len(sol) > 1:
                for k, m in enumerate(sol, 1):
                    out[id(m)] = (k, len(sol))
                    used.add(id(m))
    return out


def _pole_sep(a, b):
    """Angle between two models' poles (ecliptic), deg."""
    def vec(m):
        lam, bet = math.radians(m["spin"]["lambda_deg"]), math.radians(m["spin"]["beta_deg"])
        return np.array([math.cos(bet) * math.cos(lam), math.cos(bet) * math.sin(lam), math.sin(bet)])
    return math.degrees(math.acos(max(-1.0, min(1.0, float(vec(a) @ vec(b))))))


def svg(record, models, light="artificial", view=None, show="latest", moons=None, moon_label=""):
    """The shape picture: one panel per model (newest first; with show 'latest' the newest two and a note naming the
    others), the event's title, light and view named.

    record: dict, the event's record
    models: list of (meta, V, F), shapemodels.models_for
    light: str, 'artificial' or 'sun'
    view: str or None, planeview's view
    show: str, 'latest' or 'all'
    moons: list of dict or None, the moons placed at the event (moonpos: name, east_km, north_km, los_km, r_km,
        note); drawn with the primary when near, else an overview with every body as a speck and a zoom panel each
    moon_label: str, where the moons' places come from (named in the picture)
    Returns: str (SVG) or None when nothing can be drawn
    """
    panels, h, done = [], 0, []
    secondary = next((m for m in models if m[0].get("component") == "secondary"), None)
    models = [m for m in models if m[0].get("component") != "secondary"]   # moons: drawn where moonpos places them
    record = dict(record, _primary_off=primary_offset(record, moons)) if moons else record
    pm = next((m for m in (moons or []) if str(m.get("note") or "").startswith("primary") and m.get("name")), None)
    if pm is not None and components_kind(record):                # the event predicts a moon: name the primary
        record = dict(record, _primary_name=pm["name"])
    mb, skipped = moon_bodies(record, moons or [], secondary) if moons else ([], [])
    cand = candidate(record) if not mb else None                 # a Gaia DR4 candidate: orbits, place unknown
    models.sort(key=lambda m: (release(m[0]), m[0].get("units") == "km",       # newest first; on one
                               m[0].get("quality") or 0), reverse=True)    # date: real size, then quality flag
    hidden = models[SHOW_N:] if show != "all" else []
    shown = models[:SHOW_N] if show != "all" else models
    far = False
    if mb and shown:                                              # near moons: in the panel; far: overview + zooms
        p0 = project(*shown[0], record, light=light, view=view)
        if p0 is not None:
            size = max(p0["bodies"][0]["r_km"], _f(record.get("r_km")) or 0.0)
            bs = project(*shown[0], record, view=view, moons=mb)["bodies"]
            sep = max(float(np.hypot(*(b["center"] - bs[0]["center"]))) for b in bs[1:])   # moon to primary
            far = sep > SEP_FACTOR * size
    extra_panels = []
    if far:
        meta0, V0, F0 = shown[0]
        ov = project(meta0, V0, F0, record, light=light, view=view, moons=mb, n_chord=N_CHORD * 4)
        extra_panels.append(("overview", meta0, ov, None, None))
        pc = ov["bodies"][0]["center"]
        for bd, mo in zip(ov["bodies"][1:], mb):
            pm = project(meta0, V0, F0, record, light=light, view=view, moons=[mo], center=bd["center"],
                         primary=False)
            extra_panels.append(("moon", meta0, pm, None, bd))
    for meta, V, F in shown:
        cen = None
        if far:
            cen = project(meta, V, F, record, view=view)["bodies"][0]["center"] if np.any(record.get(
                "_primary_off", 0)) else None
        p = project(meta, V, F, record, light=light, view=view, moons=None if far else mb, center=cen)
        if p is None:
            continue
        env = envelope(meta, V, F, record, view=view, center=cen) if (p["lost"] or p["phase_sigma"] is None) else None
        if cand:
            p["cand"] = cand
        done.append((meta, p, env))
    half = max((panel_half(p, record)[0] for _, p, _ in done), default=None)   # one scale: sizes comparable
    if mb and not far and done and half:                          # near but too small to see: a zoom each
        meta0, V0, F0 = shown[0]
        bodies0 = done[0][1]["bodies"]
        for bd, mo in zip(bodies0[1:], mb):
            if (bd["r_km"] or 0.0) * (PANEL / 2 - 14) / half < TINY_PX:
                pm = project(meta0, V0, F0, record, light=light, view=view, moons=[mo], center=bd["center"],
                             primary=False)
                extra_panels.append(("moon", meta0, pm, None, bd))
    dated = [m for m, _, _ in done if release(m)]
    newest = release(dated[0]) if dated else None
    n_all = len(done) + len(hidden)
    sols = pole_solutions([m for m, _, _ in done] + [m for m, _, _ in hidden])
    rows, row_h = [], 0
    items = []
    for kind, meta, p, env, bd in [x for x in extra_panels if x[0] == "overview"]:   # the overview first
        sep = max(float(np.hypot(*b["center"])) + (b["r_km"] or 0) for b in p["bodies"])
        items.append((meta, p, None, dict(half=sep * 1.15, head=[
            "overview: every body at one scale (specks)", f"moons' places: {moon_label}" if moon_label else ""])))
    for meta, p, env in done:
        note = ""
        if n_all > 1 and release(meta):
            note = ("newest" if release(meta) == newest else "older") + f" (of {n_all} models)"
        if id(meta) in sols:
            k, n = sols[id(meta)]
            note = f"pole solution {k} of {n} (one study; only one is real)" + (
                "" if release(meta) == newest or not release(meta) else ", older study")
        items.append((meta, p, env, dict(half=half, note=note)))
    for kind, meta, p, env, bd in [x for x in extra_panels if x[0] == "moon"]:   # a zoom per moon, own scale
        mo = next(m for m in mb if m["name"] == bd["name"])
        items.append((meta, p, None, dict(half=max(bd["r_km"] * 2.2, 0.05), circle=False, head=[
            f"moon {bd['name']}: " + ("radar model of the secondary" if mo["mesh"] == "model" else
                                      f"sphere of radius {bd['r_km']:g} km (size only)"),
            f"place: {moon_label}" if moon_label else ""])))
    if mb and not far and moon_label:
        items[0][3]["note"] = ((items[0][3].get("note") or "") + "; " if items[0][3].get("note") else "") + \
            f"moons' places: {moon_label}"
    for k, (meta, p, env, kw) in enumerate(items):
        col = k % PER_ROW
        if col == 0 and k:
            rows.append(row_h)
            row_h = 0
        kw = dict(kw)
        if kw.get("head") is not None:
            kw["head"] = [x for x in kw["head"] if x]
        s, hh = panel_svg(meta, p, env, record, col * PANEL, view=view, light=light, y0=sum(rows), **kw)
        panels.append(s)
        row_h = max(row_h, hh)
    h = sum(rows) + row_h
    if not panels:
        return None
    w = max(PANEL * min(len(panels), PER_ROW), MIN_W)          # (one panel: room for the title)
    if skipped:
        h += 16
        extra_moon = (f'<text x="8" y="{h - 4}" font-size="11" fill="#92400e">not drawn (no size known): '
                      f'{_esc(", ".join(skipped))}</text>')
    else:
        extra_moon = ""
    name = short_name(record.get("target_name") or record.get("target_id") or "")
    extra = ""
    if hidden:                                                    # the older ones: named, drawn with 'all models'
        names = ", ".join(f"{m.get('model_id')}" + (f" ({release(m)})" if release(m) else "")
                          for m, _, _ in hidden)
        h += 16
        extra = (f'<text x="8" y="{h - 4}" font-size="11" fill="#92400e">{len(hidden)} older model(s) not shown: '
                 f'{_esc(names)} · System tab, Shape models: show all models</text>')
    shown_sols = [(sols[id(m)], site_result(p, env)) for m, p, env in done if id(m) in sols]
    if shown_sols:                                                # explain the alternative poles once
        import textwrap
        res = {k: r for (k, n), r in shown_sols}
        txt = ("Pole solutions: lightcurve inversion often fits two (or more) orientations of the pole equally well, "
               "about 180° apart in ecliptic longitude, with near mirror-image shapes; the source publishes each. "
               "Only one is the real asteroid; chords of an occultation (or other data) tell them apart.")
        hits = [k for k, r in sorted(res.items()) if r == "hit"]
        misses = [k for k, r in sorted(res.items()) if r == "miss"]
        if hits and misses:
            txt += (f" At your site: a chord with solution {', '.join(map(str, hits))}, a miss with solution "
                    f"{', '.join(map(str, misses))} (at any rotation phase): this event can decide between them.")
        elif len(set(res.values())) > 1:
            txt += (" At your site a chord or a miss depends on the solution and on the rotation phase: this event "
                    "may tell them apart.")
        h += 4
        for ln in textwrap.wrap(txt, max(60, int(w / 6.3))):
            h += 15
            extra += f'<text x="8" y="{h - 4}" font-size="11" fill="#1e3a8a">{_esc(ln)}</text>'
    h += 16
    title = f'{name} · {str(record.get("best_utc") or "")[:19]} UT · {site_text(record)}'
    fs = max(9.0, min(14.0, (w - 16) / (0.6 * max(len(title), 1))))     # a long title: smaller, never cut
    head = extra + extra_moon + (f'<text x="8" y="19" font-size="{fs:.1f}" font-weight="600" fill="#0f172a">'
            f'{_esc(title)}</text>'
            f'<text x="8" y="{h - 6}" font-size="10" fill="#64748b">'
            f'{_esc(planeview.caption(view))} · light: {_esc(LIGHTS.get(light, light))} · one scale for all panels · '
            f'dashed circle: the prediction\'s size</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'font-family="sans-serif"><defs><marker id="svarr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10Z" fill="#38bdf8"/></marker></defs>'
            f'<rect width="{w}" height="{h}" fill="#f8fafc"/>{head}{"".join(panels)}</svg>')


def find_record(tid, utc="", site="", key="", root="."):
    """The event's record: a favorite by key, else the results database's row of that target, time and site.

    tid: str
    utc: str, best_utc
    site: str, the site's name ('' any)
    key: str, a favorite's key ('' none)
    root: str, the data folder
    Returns: dict or None
    """
    from pysyzygos import db, favorites
    rec = None
    if key:
        fe = next((x for x in favorites.load() if x.get("key") == key), None)
        rec = fe.get("record") if fe else None
    if rec is None and utc:
        try:
            from pysyzygos import config as cfg
            res_db = getattr(cfg, "results_db", db.DEFAULT)
        except Exception:
            res_db = db.DEFAULT
        path = os.path.join(root, res_db)
        if os.path.isfile(path):
            con = db.connect(path)
            try:
                for prefix in (favorites.utc_id(utc), utc[:16]):
                    rec, _ = db.find_event_run(con, tid, prefix, site=site.strip() or None)
                    if rec is not None:
                        break
            finally:
                con.close()
    if rec is None or str(rec.get("target_id", "")).strip() != str(tid).strip():
        return None
    return {k: db._cell(v) for k, v in rec.items()}


def candidate(record):
    """A Gaia DR4 satellite candidate's possible orbits at the event (moonview.geometry: solutions A/B with their
    orbit on the plane, the moon's radius and the band across the track its shadow can sweep); the moon's place on
    the orbit is not known.

    record: dict, the event's record
    Returns: dict (moonview.geometry) or None without a candidate model
    """
    from pysyzygos import binaries, components, moonview
    tid = components.system(str(record.get("target_id", "")).strip())
    if not tid.isdigit():
        return None
    try:
        g = moonview.geometry(record, binaries.dr4(tid))
    except Exception:
        return None
    return g if g and g.get("solutions") else None


MOON_CACHE = {}                          # moons placed at earlier clicks: (tid, utc, site, source) -> compute() result


def dart_moons(record, models):
    """The moon's place from a stored orbit (DART's Dimorphos around Didymos), as moonpos gives places: relative to
    the body the event predicts ('65803+P' Didymos, '65803+S1' Dimorphos, '65803' the system point: then the primary
    is listed too, by the mass ratio).

    record: dict, the event's record (target_id, best_utc, dist_au, star_ra, star_dec)
    models: list of (meta, V, F), shapemodels.models_for
    Returns: (moons list of dict(name, east_km, north_km, los_km, r_km, note), label str) or None without such a model
    """
    from pysyzygos import components
    sec = next((m for m in models if m[0].get("component") == "secondary" and m[0].get("orbit")), None)
    jd = _event_time(record)
    if sec is None or jd is None or record.get("star_ra") in (None, "") or record.get("star_dec") in (None, ""):
        return None
    meta, V, F = sec
    et = (jd - 2451545.0) * 86400.0 + TDB_MINUS_UTC_S
    try:
        r, how, sig = SM.orbit_rel(meta, et)
    except (OSError, KeyError, ValueError):
        return None
    ex, ny, z = plane_axes(_f(record["star_ra"]), _f(record["star_dec"]))

    def entry(name, v, r_km, note):
        return dict(name=name, east_km=float(v @ ex), north_km=float(v @ ny), los_km=float(v @ z), r_km=r_km,
                    note=note)
    prim = next((m for m in models if m[0].get("component") == "primary" and m[0].get("source") == meta["source"]),
                None)
    r_moon = (3.0 * abs(SM.volume(V, F)) / (4.0 * math.pi)) ** (1.0 / 3.0)
    r_prim = (3.0 * abs(SM.volume(prim[1], prim[2])) / (4.0 * math.pi)) ** (1.0 / 3.0) if prim else None
    pname, mname = (prim[0].get("name") if prim else "") or "primary", meta.get("name") or "moon"
    kind = components.kind_of(str(record.get("target_id", "")).strip())
    q = float(meta["orbit"].get("mass_ratio") or 0.0)
    if kind == "primary":
        moons = [entry(mname, r, r_moon, "satellite I, DART's orbit")]
    elif kind:
        moons = [entry(pname, -r, r_prim, f"primary; the event is {mname}"), entry(mname, 0 * r, r_moon,
                                                                                    "satellite I, DART's orbit")]
    else:
        moons = [entry(pname, -q * r, r_prim, "primary; the event is the system point"),
                 entry(mname, (1.0 - q) * r, r_moon, "satellite I, DART's orbit")]
    orb = meta["orbit"]
    label = {"table": f"DART's orbit of {mname} (to {orb['end_utc'][:10]})",
             "before": f"DART's orbit of {mname} before the impact (2022-09-26), carried back",
             "after": f"DART's orbit of {mname} carried forward from {orb['end_utc'][:10]}"
                      + (f" (place on the orbit ±{sig:.0f}°)" if sig is not None else "")}[how]
    return moons, label


def moons_at(record, key="", root=".", log=print, models=None):
    """The moons' places at the event: a favorite's computed places (the first source with moons, moonpos.ORDER),
    else the source a click may ask now (moonpos.live_source: JPL's bodies, Occult's elements), else none.

    record: dict, the event's record
    key: str, a favorite's key ('' none)
    root: str, the data folder
    log: callable(str)
    models: list of (meta, V, F) or None; a stored orbit of the moon among them (DART) comes first
    Returns: (moons list of dict, label str) ([] and '' without moons)
    """
    from pysyzygos import favorites, moonpos
    got = dart_moons(record, models or [])
    if got:
        return got
    res = None
    if key:
        fe = next((x for x in favorites.load() if x.get("key") == key), None)
        res = (fe or {}).get("moons") or None
    for src in moonpos.ORDER:
        r = (res or {}).get(src)
        if r and r.get("moons"):
            return r["moons"], r.get("label") or src
    tid = str(record.get("target_id", "")).strip()
    try:
        src = moonpos.live_source(tid)
    except Exception:
        src = None
    if not src:
        return [], ""
    ck = (tid, favorites.utc_id(record.get("best_utc")), str(record.get("site_name") or ""), src)
    if ck not in MOON_CACHE:
        try:
            MOON_CACHE[ck] = moonpos.compute(record, src)
        except Exception as ex:                                     # network, missing data: the primary alone
            log(f"shapes: moons of {tid} not placed ({type(ex).__name__}: {str(ex)[:100]})")
            MOON_CACHE[ck] = dict(moons=[], label=src)
    r = MOON_CACHE[ck]
    return r.get("moons") or [], r.get("label") or src


def event_svg(tid, utc="", site="", key="", root=".", log=print, view=None):
    """The shape picture of an event for the GUI's /api/shape.svg (models fetched now where a source allows).

    tid: str, the target id
    utc: str, best_utc
    site: str, the site's name
    key: str, a favorite's key
    root: str, the data folder
    log: callable(str)
    view: str or None, 'telescope' or 'star' (the popup's switch); None: planeview.current
    Returns: str (SVG; a one-line note when no model can be drawn) or None when no such event exists
    """
    rec = find_record(tid, utc, site, key, root)
    if rec is None:
        return None
    if not rec.get("site_name") and site and str(rec.get("scope") or "") != "earth":
        rec["site_name"] = site
    number = str(tid).split("+")[0].strip()
    models = SM.models_for(root, number, fetch=True, log=log)
    moons, label = moons_at(rec, key, root, log, models) if models else ([], "")
    out = svg(rec, models, light=light_mode(root), view=view or planeview.current(root),
              show=show_mode(root), moons=moons or None, moon_label=label) if models else None
    if out is None:
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="520" height="40"><text x="10" y="25" '
                'font-family="sans-serif" font-size="14">No shape model of this asteroid in the sources switched on '
                '(System tab, Shape models)</text></svg>')
    return out
