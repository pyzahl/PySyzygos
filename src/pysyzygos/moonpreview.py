"""moonpreview.py - the preview of a lunar occultation contact (D or R): the sky around the contact point as the
asteroid preview shows it (preview.py: the same 560 px field, 3 x the camera field, at least 10'; x
config moon_preview_scale), with the Moon's limb (the LOLA profile when installed, else the smooth limb), its
sunlit part to the terminator, the dark part in earthshine, the catalog stars (those behind the Moon left out), the
star's track relative to the Moon with time ticks, and a magnifier of the limb at true scale around the contact
(1" ~ 1.9 km: the mountains and valleys the star passes).

A planet or moon (moonbodies.py): drawn as its disk at true size with its sunlit part, at the moment its center is at the
limb, covered by the Moon; rings show the disk at its two contacts (C1 and C2, or C3 and C4), the other bodies of its
system are dots; the magnifier is as wide as the disk needs; the limb is the one the contacts are computed with
(the LOLA profile when installed).

`data(...)` gathers the numbers (SPICE, catalog, profile); `render_svg(d)` is pure (tests). One file per contact:
<map_dir>/<map_stem>_<D|R>_<star>.svg (several stars can be occulted in the same minute).
"""
import math

import numpy as np

SIZE = 560                    # field, px (as preview.SIZE)
HEAD = 74                     # header height, px
ZOOM_PX = 200                 # magnifier box, px
ZOOM_ARCSEC = 40.0            # its field
from pysyzygos.constants import ARCSEC_PER_RAD as ARC   # (constants.py; was 206264.806)
BODY_COLORS = {"Mercury": "#c9b8a4", "Venus": "#fff3d0", "Mars": "#e58f5e", "Jupiter": "#ead2a8", "Saturn": "#ecd9a2",
               "Uranus": "#a9e0e6", "Neptune": "#82a8f2"}          # moons: BODY_GREY
BODY_GREY = "#dcd6c8"


def bp_rp_from_vi(vi):
    """Gaia BP-RP from Hipparcos' V-I, for the star's colour only (roughly linear, BP-RP ~ 1.2 (V-I)).

    vi: float or ndarray, mag, Hipparcos V-I
    Returns: float ndarray, mag
    """
    return 1.2 * np.asarray(vi, float)


def _esc(s):
    """Text escaped for SVG.

    s: any, converted with str()
    Returns: str
    """
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ----------------------------------------------------------------------------------------------- data
def data(spice, obs, cat, ev, phase, heights=None, fov_arcmin=(7.7, 4.4), field_factor=3.0, scale=1.0,
         mag_limit=14.0, site_name="", jyear=None):
    """Everything the SVG needs for one contact (dict of plain numbers and arrays; offsets in arcsec, x east, y
    north, from the star at the contact).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    cat: starcat.StarCatalog or None (field stars; None: the target alone)
    ev: event dict of lunar.search (or moonbodies/eclipse: ev['body'])
    phase: 'D' or 'R'
    heights: limb.Heights or None (smooth limb)
    fov_arcmin: (w, h) floats, arcmin, the camera's field
    field_factor: float, the picture's field in camera fields
    scale: float, the picture's zoom (config moon_preview_scale)
    mag_limit: float, G mag, the faintest field star
    site_name: str
    jyear: float or None, Julian year for the field stars (None: the event's)
    Returns: dict (phase, utc, name, g, stars, limb outline, lit polygon, track, zoom, disk, ...)
    """
    from pysyzygos import corridor, lunar
    c = ev[phase]
    et = float(c["et"])
    body = ev.get("body")
    if body:                                                      # the moment its centre is at the limb (if ever)
        mid = body["mid_d" if phase == "D" else "mid_r"][0]
        et = float(mid if mid is not None else ev["et_ca"])
        s_of = lambda t: lunar.unit(obs.target(body["spice"], t))
        s = s_of(et)
        ra0, de0 = math.degrees(math.atan2(s[1], s[0])) % 360.0, math.degrees(math.asin(s[2]))
    else:
        ra0, de0 = ev["ra"], ev["dec"]
        s = corridor._unit(ra0, de0)                              # (the star's direction at the event, J2000)
        s = s / np.linalg.norm(s)
        s_of = lambda t: s
    e = np.cross([0.0, 0.0, 1.0], s)
    e /= np.linalg.norm(e)
    n = np.cross(s, e)
    M = obs.target(lunar.MOON, et)
    dist = float(np.linalg.norm(M))
    k = ARC / dist                                                # arcsec per km at the Moon

    def star_rel(t):
        """The star relative to the Moon's centre (arcsec x east, y north) at time t."""
        d = -lunar.limb_offset(obs.target(lunar.MOON, t), s_of(t))
        return float(d @ e) * k, float(d @ n) * k

    sx, sy = star_rel(et)
    cx, cy = -sx, -sy                                             # the Moon's centre relative to the star (contact)
    # the limb all around (coarse; the magnifier gets its own fine profile)
    pa = np.arange(0.0, 360.0, 1.0)                                # the outline: coarse (a few px at this scale)
    if heights is not None:
        from pysyzygos import limb
        R = limb.orientation(spice, obs, et)
        rad, _ = limb.profile(heights, R, s, pa, d_step_deg=2.0 / heights.sources[0].ppd)
    else:
        R, rad = None, np.full(len(pa), lunar.LIMB_RADIUS_KM)
    limb_xy = np.stack((cx + rad * k * np.sin(np.radians(pa)), cy + rad * k * np.cos(np.radians(pa))), axis=1)
    # sunlit part: the terminator (the great circle perpendicular to the Sun's direction from the Moon), its half on
    # the side facing us, projected along s
    sun = obs.target("SUN", et) - M
    sun /= np.linalg.norm(sun)
    a = np.cross(sun, s)
    if np.linalg.norm(a) < 1e-9:
        a = np.cross(sun, n)
    a /= np.linalg.norm(a)
    b = np.cross(sun, a)
    th = np.radians(np.arange(0.0, 360.0, 2.0))
    p = np.cos(th)[:, None] * a + np.sin(th)[:, None] * b
    front = p @ (-s) > 0                                          # towards the observer
    term = np.stack((cx + lunar.MOON_RADIUS_KM * k * (p @ e), cy + lunar.MOON_RADIUS_KM * k * (p @ n)), axis=1)
    term = term[front]
    sun_pa = math.degrees(math.atan2(float(sun @ e), float(sun @ n)))
    lit_frac = 0.5 * (1.0 + float(sun @ (-s)))                    # (1 + cos phase angle) / 2
    # the star's track relative to the Moon, ticks: 10 s steps over the field, 1 s in the magnifier
    vrate = abs(float(c.get("vn_kms") or 0.5)) * k                # arcsec/s across the limb (for the span)
    span = float(np.clip(0.5 * (field_factor * max(fov_arcmin) * scale * 60.0) / max(vrate, 0.05), 30.0, 1800.0))
    ts = np.arange(-span, span + 1e-9, max(1.0, round(span / 60.0)))
    # the Moon drawn fixed at the contact: the star at moon_c + rel(t) = rel(t) - rel(tc)
    track = np.array([star_rel(et + t) for t in ts]) - [sx, sy]
    # fine profile and track for the magnifier
    zf = max(ZOOM_ARCSEC, math.ceil(0.32 * body["diam_arcsec"]) * 10.0) if body else ZOOM_ARCSEC    # 3.2 disks
    zoom = dict(field=zf)
    zpa_half = math.degrees(zf / (lunar.MOON_RADIUS_KM * k)) * 0.75
    pa_c = math.degrees(math.atan2(sx, sy))                        # the contact's position angle
    pa_step = 0.5 / heights.sources[0].ppd if heights is not None else 0.05    # half a grid pixel along the limb
    zpa = np.arange(pa_c - zpa_half, pa_c + zpa_half, pa_step)
    if heights is not None:
        zrad, _ = limb.profile(heights, R, s, zpa)
    else:
        zrad = np.full(len(zpa), lunar.LIMB_RADIUS_KM)
    zoom["limb"] = np.stack((cx + zrad * k * np.sin(np.radians(zpa)), cy + zrad * k * np.cos(np.radians(zpa))), axis=1)
    zspan = float(np.clip(0.6 * zf / max(vrate, 0.05), 3.0, 300.0))
    zstep = next(x for x in (1, 2, 5, 10, 30, 60) if zspan / x <= 12)
    zt = np.arange(-math.ceil(zspan / zstep) * zstep, zspan + 1e-9, zstep)
    zoom["track"] = np.array([star_rel(et + t) for t in zt]) - [sx, sy]
    zoom["t"] = zt
    # catalog stars (at the event date), the ones behind the Moon left out
    field = max(field_factor * max(fov_arcmin), 10.0) * scale       # arcmin
    st = cat.cone(ra0, de0, field / 60.0 * 0.75, mag_limit) if cat is not None else ()
    stars = dict(x=np.zeros(0), y=np.zeros(0), g=np.zeros(0), bp_rp=np.zeros(0))
    if len(st):
        years = (jyear or 2000.0 + et / (365.25 * 86400.0)) - float(corridor.GAIA_EPOCH_YEAR)
        ra, de = corridor.propagate_linear(st, years)
        xi = np.degrees(np.cos(np.radians(de)) * np.sin(np.radians(ra - ra0))) * 3600.0
        eta = np.degrees(np.radians(de - de0)) * 3600.0
        dx, dy = xi - cx, eta - cy                                 # from the Moon's centre
        r_at = np.interp((np.degrees(np.arctan2(dx, dy)) % 360.0), pa, rad, period=360.0) * k
        out = np.hypot(dx, dy) > r_at
        far = np.hypot(xi, eta) > 0.5                              # (the occulted star itself is drawn apart)
        keep = out & far
        bp = (st["phot_bp_mean_mag"].to_numpy(float) - st["phot_rp_mean_mag"].to_numpy(float)
              if "phot_bp_mean_mag" in st and "phot_rp_mean_mag" in st else np.full(len(st), np.nan))
        stars = dict(x=xi[keep], y=eta[keep], g=st["phot_g_mean_mag"].to_numpy(float)[keep], bp_rp=bp[keep])
    # the Hipparcos stars Gaia lacks (Aldebaran, Regulus, ... beside the Moon): colour from V-I
    from pysyzygos import hipparcos
    hip = hipparcos.load(".")
    if hip is not None:
        jy = jyear or 2000.0 + et / (365.25 * 86400.0)
        hra, hde = hipparcos.linear(hip[hip["g"] <= mag_limit], jy)
        hg = hip[hip["g"] <= mag_limit]
        xi = np.degrees(np.cos(np.radians(hde)) * np.sin(np.radians(hra - ra0))) * 3600.0
        eta = np.degrees(np.radians(hde - de0)) * 3600.0
        near = np.hypot(xi, eta) < field * 60.0 * 0.75
        xi, eta, hg = xi[near], eta[near], hg[near]
        if len(hg):
            dx, dy = xi - cx, eta - cy
            r_at = np.interp((np.degrees(np.arctan2(dx, dy)) % 360.0), pa, rad, period=360.0) * k
            have = lambda x, y, g: len(stars["x"]) and bool(np.any((np.hypot(stars["x"] - x, stars["y"] - y) < 3.0)
                                                                    & (np.abs(stars["g"] - g) < 1.5)))
            add = [i for i in range(len(hg)) if np.hypot(dx[i], dy[i]) > r_at[i] and np.hypot(xi[i], eta[i]) > 0.5
                   and not have(xi[i], eta[i], hg["g"][i])]
            if add:
                stars = {k_: np.concatenate((stars[k_], v)) for k_, v in (
                    ("x", xi[add]), ("y", eta[add]), ("g", hg["g"][add].astype(float)),
                    ("bp_rp", bp_rp_from_vi(hg["vi"][add])))}
    disk = None
    if body:
        from pysyzygos import moonbodies
        T = obs.target(body["spice"], et)
        to_sun = lunar.unit(obs.target("SUN", et) - T)
        keys = ("c1", "c2") if phase == "D" else ("c3", "c4")
        rings = [(q.upper(), spice.et2utc(body[q][0], "ISOC", 1)[11:], *(np.array(star_rel(body[q][0])) - [sx, sy]))
                 for q in keys if body[q][0] is not None]
        others = []
        for nm, v, planet in moonbodies.neighbours(obs, body["target"], et):
            u = lunar.unit(v)
            others.append((nm, float(u @ e) * ARC, float(u @ n) * ARC, planet))
        disk = dict(r=0.5 * body["diam_arcsec"], color=BODY_COLORS.get(ev["name"], BODY_GREY),
                    sun_pa=math.degrees(math.atan2(float(to_sun @ e), float(to_sun @ n))),
                    lit_frac=0.5 * (1.0 + float(to_sun @ (-s))), rings=rings, others=others, type=body["type"],
                    coverage=body["coverage"], ref=spice.et2utc(et, "ISOC", 1)[11:], at_limb=mid is not None)
    star_bp = (ev.get("bp_rp") if ev.get("bp_rp") is not None else float("nan"))
    return dict(phase=phase, utc=c["utc"], name=ev.get("name") or str(ev.get("star")), g=float(ev["g"]),
                star_bp_rp=star_bp,
                limb=c["limb"], pa=float(c["pa"]), ca=float(c["ca"]), cusp=c["cusp"], alt=float(c["alt"]),
                sun_alt=float(c["sun_alt"]), illum=float(c["illum"]), limb_h=c.get("limb_h_km"),
                profile=ev.get("profile") or "", graze=bool(ev.get("graze")), field=field * 60.0,
                fov=(fov_arcmin[0] * 60.0, fov_arcmin[1] * 60.0), moon_c=(cx, cy), limb_xy=limb_xy, term=term,
                sun_pa=sun_pa, lit_frac=lit_frac, r_mean=lunar.MOON_RADIUS_KM * k, track=track, track_t=ts,
                zoom=zoom, stars=stars, disk=disk,
                arcsec_km=1.0 / k, site=site_name, vn=c.get("vn_kms"))


# ----------------------------------------------------------------------------------------------- SVG
def _lit_polygon(d):
    """The sunlit part of the disk: the sunward half of the limb (from PA sun-90 through the Sun's PA to sun+90) and
    the terminator back, the ellipse w cos(t) + u cos(alpha) sin(t), t from -pi to 0 (u: towards the Sun on the sky,
    w: perpendicular, alpha: the phase angle; orthographic, the mean radius).

    d: dict with limb_xy ((n, 2) arcsec outline), moon_c (x, y arcsec), sun_pa deg, lit_frac 0..1, r_mean arcsec
    Returns: (n, 2) float, arcsec (x east, y north)
    """
    limb_xy = d["limb_xy"]
    cx, cy = d["moon_c"]
    sp = math.radians(d["sun_pa"])
    u = np.array([math.sin(sp), math.cos(sp)])                     # (east, north) towards the Sun
    w = np.array([math.sin(sp - math.pi / 2), math.cos(sp - math.pi / 2)])
    cos_a = 2.0 * d["lit_frac"] - 1.0
    rel = (np.degrees(np.arctan2(limb_xy[:, 0] - cx, limb_xy[:, 1] - cy)) - d["sun_pa"] + 180.0) % 360.0 - 180.0
    side = np.abs(rel) <= 90.0
    arc = limb_xy[side][np.argsort(rel[side])]                     # PA sun-90 ... sun+90 (= +w ... -w)
    r = d["r_mean"]
    th = np.linspace(-math.pi, 0.0, 91)
    term = (cx, cy) + r * (np.cos(th)[:, None] * w + (cos_a * np.sin(th))[:, None] * u)   # -w ... +w
    return np.concatenate((arc, term))


def _disk_svg(dk, X, Y, sc, min_px):
    """The target's disk at the origin: its dark side, then its sunlit part; at least min_px in radius.

    dk: dict(r arcsec, color, ...): the disk
    X, Y: callable(arcsec) -> px, the picture's axes (east left, north up)
    sc: float, px per arcsec
    min_px: float, px, the smallest radius drawn
    Returns: str (SVG)
    """
    r = max(dk["r"], min_px / sc)
    a = np.radians(np.arange(0.0, 360.0, 2.0))
    c = np.stack((r * np.sin(a), r * np.cos(a)), axis=1)
    lit = _lit_polygon(dict(limb_xy=c, moon_c=(0.0, 0.0), sun_pa=dk["sun_pa"], lit_frac=dk["lit_frac"], r_mean=r))
    return (f'<circle cx="{X(0):.1f}" cy="{Y(0):.1f}" r="{r * sc:.1f}" fill="#3a3630"/>'
            f'<polygon points="{" ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in lit)}" fill="{dk["color"]}"/>')


def render_svg(d):
    """SVG text of one contact's preview (east left, north up, as the asteroid preview).

    d: dict of data()
    Returns: str (SVG)
    """
    field = d["field"]                                             # arcsec
    sc = SIZE / field
    X = lambda x: SIZE / 2 - x * sc
    Y = lambda y: SIZE / 2 - y * sc
    W, H = SIZE, SIZE + HEAD
    ph = "Disappearance" if d["phase"] == "D" else "Reappearance"
    limb = {"D": "dark", "B": "bright"}.get(d["limb"], "?")
    dk = d.get("disk")                                             # a planet or moon instead of a star
    title = f"Moon · {d['name']} · {ph} ({d['phase']}) {d['utc'][:22].replace('T', ' ')} UT"
    sub = (f"G {d['g']:.2f} · {limb} limb · PA {d['pa']:.1f}° · CA {d['ca']:+.0f}°{d['cusp']} · Moon {d['alt']:.0f}° up, "
           f"{d['illum']:.0f}% lit · Sun {d['sun_alt']:.0f}°" + (" · GRAZE" if d.get("graze") else ""))
    sub2 = ((f"limb {d['limb_h']:+.2f} km above 1737.4 km ({d['profile']}) · " if d.get("limb_h") is not None else
             "smooth limb (no profile) · ") + f"{d.get('site') or ''} · field {field / 60:.1f}′ · the star's track "
            f"relative to the Moon")
    if dk:
        title = (f"Moon · {d['name']} · {ph} {d['utc'][:10]} · " +
                 " · ".join(f"{q} {t}" for q, t, _, _ in dk["rings"]) + " UT")
        sub = sub.replace("G ", "mag ", 1) + (f" · PARTIAL, {100 * dk['coverage']:.0f}%" if dk["type"] == "partial" else "")
        sub2 = (f"disk {2 * dk['r']:.1f}″, {100 * dk['lit_frac']:.0f}% lit · {(d['profile'] + ' limb') if d.get('profile') else 'smooth limb'} · {d.get('site') or ''} · field "
                f"{field / 60:.1f}′ · drawn at {dk['ref']} UT, " + ("its center at the limb" if dk["at_limb"] else
                                                                     "deepest moment"))
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="system-ui,sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#0b1020"/>',
         f'<text x="12" y="22" fill="#e5e7eb" font-size="14" font-weight="600">{_esc(title)}</text>',
         f'<text x="12" y="42" fill="#9ca3af" font-size="11.5">{_esc(sub)}</text>',
         f'<text x="12" y="60" fill="#6b7280" font-size="11">{_esc(sub2)}</text>',
         f'<g transform="translate(0,{HEAD})"><clipPath id="fld"><rect width="{SIZE}" height="{SIZE}"/></clipPath>',
         f'<rect width="{SIZE}" height="{SIZE}" fill="#05070f"/><g clip-path="url(#fld)">']
    if dk:                                                         # behind the Moon: drawn before it
        used = [(X(0), Y(0))]                                      # names only where there is room (hover: always)
        mx, my = d["moon_c"]
        for nm, x, y, planet in sorted(dk["others"], key=lambda v: (not v[3], -math.hypot(v[1], v[2]))):
            o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{4 if planet else 2}" fill="{BODY_GREY}"><title>'
                     f'{_esc(nm)}</title></circle>')
            free = all(abs(X(x) - a) > 46 or abs(Y(y) - b) > 16 for a, b in used)
            if free and math.hypot(x - mx, y - my) > d["r_mean"]:
                used.append((X(x), Y(y)))
                o.append(f'<text x="{X(x):.1f}" y="{Y(y) - 7:.1f}" fill="#9ca3af" font-size="9.5" '
                         f'text-anchor="middle">{_esc(nm)}</text>')
        o.append(_disk_svg(dk, X, Y, sc, 2.5))
    disk = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in d["limb_xy"])
    o.append(f'<polygon points="{disk}" fill="#1f2430" stroke="#374151" stroke-width="0.8"/>')   # earthshine
    lit = _lit_polygon(d)
    if len(lit):
        o.append(f'<polygon points="{" ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in lit)}" fill="#d6d3c4" '
                 f'fill-opacity="0.92"/>')
    o.append(_stars_photo(d, X, Y))
    tr = d["track"]
    o.append(f'<polyline points="{" ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in tr)}" fill="none" '
             f'stroke="#f59e0b" stroke-width="1.3" stroke-dasharray="3 3"/>')
    tt = d["track_t"]
    span = float(np.max(np.abs(tt))) if len(tt) else 1.0
    lab_step = next((v for v in (10, 30, 60, 120, 300, 600, 900, 1200, 1800) if span / v <= 3.5), 3600)
    for (x, y), t in zip(tr, tt):
        if abs(t) < 1e-6:
            continue
        big = abs(t) % lab_step < 1e-6
        o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{2.4 if big else 1.1}" fill="#f59e0b"/>')
        if big:
            lab = f"{t / 60:+.0f} min" if lab_step >= 60 else f"{t:+.0f} s"
            o.append(f'<text x="{X(x) - 6:.1f}" y="{Y(y) + 14:.1f}" fill="#f59e0b" font-size="10" '
                     f'text-anchor="middle">{lab}</text>')
    rr = float(np.clip(0.8 + 0.55 * (14.5 - d["g"]), 2.5, 8.0)) + 2
    if dk:
        rr = max(dk["r"] * sc, 2.5) + 5
    o.append(f'<circle cx="{X(0):.1f}" cy="{Y(0):.1f}" r="{rr:.1f}" fill="none" stroke="#22d3ee" stroke-width="1.6"/>')
    fw, fh = d["fov"]
    o.append(f'<rect x="{X(fw / 2):.1f}" y="{Y(fh / 2):.1f}" width="{fw * sc:.1f}" height="{fh * sc:.1f}" fill="none" '
             f'stroke="#38bdf8" stroke-width="1.4" stroke-dasharray="6 4"/>')
    o.append(f'<rect x="{X(fw / 2) + 1:.1f}" y="{Y(fh / 2) - 19:.1f}" width="118" height="16" rx="3" fill="#05070f" '
             f'fill-opacity="0.8"/>')                              # readable over bright stars
    o.append(f'<text x="{X(fw / 2) + 4:.1f}" y="{Y(fh / 2) - 6:.1f}" fill="#38bdf8" font-size="11">camera '
             f'{fw / 60:.1f}′ × {fh / 60:.1f}′</text>')
    o.append('</g>')
    # N / E arrows and scale bar (bottom left)
    bar = next(v for v in (60, 120, 300, 600, 1200) if v * sc >= 60) if field > 0 else 60
    o.append(f'<rect x="8" y="{SIZE - 64}" width="190" height="56" rx="4" fill="#05070f" fill-opacity="0.8"/>')
    o.append(f'<line x1="20" y1="{SIZE - 22}" x2="{20 + bar * sc:.1f}" y2="{SIZE - 22}" stroke="#e5e7eb" '
             f'stroke-width="2"/><text x="20" y="{SIZE - 30}" fill="#e5e7eb" font-size="11">{bar / 60:g}′ '
             f'({bar * d["arcsec_km"]:.0f} km at the Moon)</text>')
    o.append(f'<text x="160" y="{SIZE - 44}" fill="#9ca3af" font-size="11">N ↑  E ←</text>')
    o.append(_zoom_svg(d))
    o.append('</g></svg>')
    return "".join(o)


def _stars_photo(d, X, Y):
    """The stars as the asteroid preview's photo style (preview.py: BP-RP colours, Moffat core + halo, spikes on the
    brightest), the occulted star last, at the centre.

    d: dict of data()
    X, Y: callable(arcsec) -> px, the picture's axes (east left, north up)
    Returns: str (SVG, '' without stars)
    """
    from pysyzygos import preview as P
    st = d["stars"]
    if d.get("disk"):                                              # a planet: only the field stars (its disk is drawn)
        if not len(st["g"]):
            return ""
    g = np.concatenate((np.asarray(st["g"], float), [d["g"]]))
    bp = np.concatenate((np.asarray(st.get("bp_rp", np.full(len(st["g"]), np.nan)), float),
                         [float(d.get("star_bp_rp") if d.get("star_bp_rp") is not None else np.nan)]))
    xs = np.concatenate((np.asarray(st["x"], float), [0.0]))
    ys = np.concatenate((np.asarray(st["y"], float), [0.0]))
    bins = [P._color_bin(b) for b in bp]
    out = [P._psf_defs("m", {b: c for b, c in bins})]
    order = list(np.argsort(-g[:-1])) + ([] if d.get("disk") else [len(g) - 1])   # faint first, the occulted star on top
    for k in order:
        r = float(np.clip(0.8 + 0.55 * (16.5 - g[k]), 0.7, 7.5))
        op = min(1.0, 0.45 + 0.08 * (16.5 - g[k]))
        b, col = bins[k]
        tip = f"G {g[k]:.2f}" + (f", BP\u2212RP {bp[k]:.2f}" if math.isfinite(bp[k]) else "")
        out.append(f'<circle cx="{X(xs[k]):.1f}" cy="{Y(ys[k]):.1f}" r="{2.6 * r + 0.8:.2f}" '
                   f'fill="url(#m{"n" if b < 0 else b})" fill-opacity="{min(1.0, op + 0.15):.2f}"><title>{tip}</title>'
                   f'</circle>')
    for k in [k for k in np.argsort(g) if g[k] < P.SPIKE_G and k in order][:P.SPIKE_MAX]:
        out.append(P._spikes("m", X(xs[k]), Y(ys[k]), float(np.clip(6 + 5.5 * (P.SPIKE_G - g[k]), 6, 55))))
    return "".join(out)


def _zoom_svg(d):
    """The magnifier: the limb at true scale around the contact, the star's track with its ticks.

    d: dict of data()
    Returns: str (SVG)
    """
    z = d["zoom"]
    f = z["field"]
    sc = ZOOM_PX / f
    x0, y0 = SIZE - ZOOM_PX - 10, 10
    X = lambda x: x0 + ZOOM_PX / 2 - x * sc
    Y = lambda y: y0 + ZOOM_PX / 2 - y * sc
    cx, cy = d["moon_c"]
    lim = z["limb"]
    # the Moon's side of the limb: close the profile through the Moon's centre direction (far outside the box)
    far = 4.0 * f
    a0 = math.atan2(lim[0, 0] - cx, lim[0, 1] - cy)
    a1 = math.atan2(lim[-1, 0] - cx, lim[-1, 1] - cy)
    toc = lambda a: (cx + (math.hypot(cx, cy) - far) * math.sin(a), cy + (math.hypot(cx, cy) - far) * math.cos(a))
    poly = np.concatenate((lim, [toc(a1), toc(a0)]))
    lit = d["limb"] == "B"
    o = [f'<g><clipPath id="zbox"><rect x="{x0}" y="{y0}" width="{ZOOM_PX}" height="{ZOOM_PX}"/></clipPath>',
         f'<rect x="{x0}" y="{y0}" width="{ZOOM_PX}" height="{ZOOM_PX}" fill="#05070f" stroke="#e5e7eb" '
         f'stroke-width="1"/><g clip-path="url(#zbox)">', _disk_svg(d["disk"], X, Y, sc, 1.0) if d.get("disk") else "",
         f'<polygon points="{" ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in poly)}" '
         f'fill="{"#d6d3c4" if lit else "#1f2430"}" stroke="{"#f5f5f4" if lit else "#6b7280"}" stroke-width="1"/>']
    tr, tt = z["track"], z["t"]
    o.append(f'<polyline points="{" ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in tr)}" fill="none" stroke="#f59e0b" '
             f'stroke-width="1.2"/>')
    step = tt[1] - tt[0] if len(tt) > 1 else 1
    for (x, y), t in zip(tr, tt):
        o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{2.4 if abs(t) < 1e-6 else 1.6}" '
                 f'fill="{"#22d3ee" if abs(t) < 1e-6 else "#f59e0b"}"/>')
        if abs(t) > 1e-6 and abs(t) % (5 * step) < 1e-6:
            o.append(f'<text x="{X(x) + 4:.1f}" y="{Y(y) - 3:.1f}" fill="#f59e0b" font-size="9">{t:+.0f} s</text>')
    for i, (q, _, x, y) in enumerate((d.get("disk") or {}).get("rings", [])):      # the disk at its contacts
        o.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{max(d["disk"]["r"] * sc, 1.5):.1f}" fill="none" '
                 f'stroke="#22d3ee" stroke-width="1.2" stroke-dasharray="4 2"/>'
                 f'<text x="{X(x) + (-1 if i == 0 else 1) * (d["disk"]["r"] * sc * 0.3 + 4):.1f}" '
                 f'y="{Y(y) - d["disk"]["r"] * sc - 4:.1f}" '
                 f'fill="#22d3ee" font-size="10" text-anchor="middle">{q}</text>')
    o.append('</g>')
    km = d["arcsec_km"]
    bar = next(v for v in (1, 2, 5, 10, 20, 50) if v * sc >= 30)
    o.append(f'<rect x="{x0 + 3}" y="{y0 + 2}" width="{ZOOM_PX - 6}" height="15" fill="#05070f" fill-opacity="0.75"/>'
             f'<rect x="{x0 + 3}" y="{y0 + ZOOM_PX - 27}" width="{max(bar * sc, 78) + 10:.0f}" height="24" '
             f'fill="#05070f" fill-opacity="0.75"/>')                # (just the scale bar and its text)
    o.append(f'<line x1="{x0 + 8}" y1="{y0 + ZOOM_PX - 10}" x2="{x0 + 8 + bar * sc:.1f}" y2="{y0 + ZOOM_PX - 10}" '
             f'stroke="#e5e7eb" stroke-width="2"/><text x="{x0 + 8}" y="{y0 + ZOOM_PX - 15}" fill="#e5e7eb" '
             f'font-size="9.5">{bar}″ = {bar * km:.1f} km</text>')
    o.append(f'<text x="{x0 + 6}" y="{y0 + 13}" fill="#e5e7eb" font-size="10">limb {f:.0f}″ (true scale), '
             f'ticks {step:g} s</text></g>')
    return "".join(o)
