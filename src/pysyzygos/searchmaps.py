"""searchmaps.py - the files of a hit: preview, globe, path arrays, a binary's other bodies' lines, and the point the
event is described for (from search.py; split 2026-12-15).

Import-safe: the run state (config, the observer, warnings) is in searchstate.py, set by search.py.
"""
from datetime import datetime
import math
import os
import re

from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.time import Time
import numpy as np
import spiceypy as spice

from pysyzygos.version import __version__
from pysyzygos import binaries, bodies, brightstars, components, corridor
from pysyzygos.paths import shadow_path, write_shadow_kml
from pysyzygos.searchstate import BODIES, ORBIT_ALT, _site
from pysyzygos.targetorbits import other_orbit
from pysyzygos.targetinfo import get_asteroid_name

from pysyzygos import searchstate as S


KINDS = ("kml", "globe", "preview")


def write_hit_maps(record, target_id, stem, star_dir, sigma3, size, corr, pm_alts=(), kinds=KINDS):
    """The files of one hit in config map_dir: the path lines as KML (with debug_save_paths also as arrays), the globe
    and the preview. Used by the search for a new hit and by `pysyzygos maps` (remaps.py) for a saved one.

    record: dict, the hit's record
    target_id: str, the target's SPICE name (its ephemeris loaded)
    stem: str, file name without extension (report.map_stem)
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    sigma3: float, km, the path's 3-sigma uncertainty (as the lines are drawn)
    size: dict of targetinfo.get_asteroid_size
    corr: dict of astrometry.corrected_star_dir (parallax_mas, deflection_mas)
    pm_alts: list of dict(label, east, north mas), other proper motions of the star (pmcheck)
    kinds: iterable of KINDS ('globe' needs the paths: they are computed for it too)
    Returns: list of str, the kinds written
    """
    cfg, done = S.config, []
    if kinds:
        os.makedirs(cfg.map_dir, exist_ok=True)
    if "kml" in kinds or "globe" in kinds:
        paths = shadow_path(target_id, star_dir, record["best_et"], record["r_km"], sigma3,
                            sat_km=binaries.zone_km(target_id),        # known satellite: its zone on the map
                            height_km=site_lle(record)[2] / 1000.0,       # + the center line at the site's height
                            surface=S.SURFACE)
        paths["center_height_name"] = f"Center line at site height ({site_lle(record)[2]:.0f} m)"
        if components.is_component(target_id):                        # a binary's body: the others too
            paths["bodies"] = other_bodies(target_id, star_dir, record["best_et"], sigma3)
        paths["pm_alts"] = []                                         # the centre line with each other proper motion
        for e in pm_alts:
            if abs(e["east"]) + abs(e["north"]) < 1.0:
                continue
            try:
                from pysyzygos import pmcheck
                alt = shadow_path(target_id, pmcheck.shifted_dir(star_dir, e["east"], e["north"]), record["best_et"],
                                  record["r_km"], sigma3, surface=S.SURFACE)
                paths["pm_alts"].append((e["label"], alt["center"]))
            except Exception as ex:
                print(f" --- no path for proper motion {e['label']}: {ex}")
        if record.get("orbit_alt_line") and str(target_id) in ORBIT_ALT:   # the other orbit's center line (NIMA / JPL)
            try:
                with other_orbit(str(target_id)) as label:
                    alt = shadow_path(target_id, star_dir, record["best_et"], record["r_km"], sigma3, surface=S.SURFACE)
                paths["orbit_alt"] = (label, alt["center"])
                paths["orbit_areas"] = [(record.get("orbit_source") or record.get("orbit_solution") or "JPL",
                                         paths["edge_plus"], paths["edge_minus"]),
                                        (label, alt["edge_plus"], alt["edge_minus"])]   # both shadow paths, shaded
            except Exception as ex:
                print(f" --- no path for the other orbit: {ex}")
    if "kml" in kinds:
        star = str(record.get("star") or "").strip()                  # (none: a star Gaia lacks, its Hipparcos number)
        write_shadow_kml(paths, f"{cfg.map_dir}/{stem}.kml", f"{record['target_name']} / "
                         + (f"Gaia {star}" if star else brightstars.star_name(int(record["star_hip"]))),
                         observer=site_lle(record)[:2])
        done.append("kml")
        if getattr(cfg, "debug_save_paths", False):                   # debug: the geodetic path for later checks
            try:
                save_path_debug(f"{cfg.map_dir}/{stem}_path.npz", paths, record, target_id, star_dir, sigma3)
            except Exception as ex:                                   # never stops the search
                print(f" --- no path debug file: {ex}")
    if "globe" in kinds:
        try:
            write_globe(record, target_id, stem, star_dir, paths, sigma3, size, corr)
            done.append("globe")
        except Exception as ex:                                       # a plot must never stop the search
            print(f" --- no globe plot: {ex}")
    if "preview" in kinds:
        try:
            write_preview(record, target_id, stem)
            done.append("preview")
        except Exception as ex:                                       # a preview must never stop the search
            print(f" --- no preview: {ex}")
    return done


def write_preview(record, target_id, stem):
    """Event preview SVG (preview.py): stars of the local catalog around the target star at the event date,
    camera frame, asteroid track +/- 1 h; a planet or moon as a disk with its system's bodies, zoomed to them.
    Written to <map_dir>/<stem>.svg next to the KML.

    record: dict, the hit's record (best_utc, best_et, star_ra, star_dec deg, mag, r_km, target_name, site
        fields, ...)
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    stem: str, file name without extension (report.map_stem)
    Returns: None (writes the SVG)
    """
    from pysyzygos import preview
    fov = preview.camera_fov_arcmin(S.config.camera_focal_mm, S.config.camera_sensor_mm)
    field = max(S.config.preview_field_factor * max(fov), 10.0)
    et = record["best_et"]
    disks, sub, name, zoom_field = None, None, None, None
    if bodies.is_body(target_id):                        # the planet or moon as a disk, with its system's bodies
        b, disks, name = bodies.parse(target_id), [], bodies.name(target_id)
        for t in [t for t in bodies.GROUPS.get(b["group"], [target_id]) if t in bodies.LOADED]:
            try:                                         # bodies of this run (their kernels are loaded)
                v = np.asarray(spice.spkpos(bodies.parse(t)["alias"], et, 'J2000', 'CN', S.CENTER)[0])
                r_km = float(np.asarray(spice.bodvcd(int(bodies.parse(t)["naif"]), "RADII", 3)[1]).max())
            except Exception:
                continue
            _, a_, d_ = spice.recrad(v)
            disks.append(dict(ra=np.degrees(a_), dec=np.degrees(d_), r_arcsec=np.degrees(r_km / np.linalg.norm(v)) * 3600,
                              label=bodies.name(t), main=(bodies.parse(t)["naif"] == b["naif"]),
                              moon=bodies.parse(t)["kind"] == "moon"))
        # zoom: the system's bodies near the target (within 15'), at least 8 disk diameters, 2' minimum
        u0 = np.array([math.cos(math.radians(record["star_dec"])) * math.cos(math.radians(record["star_ra"])),
                       math.cos(math.radians(record["star_dec"])) * math.sin(math.radians(record["star_ra"])),
                       math.sin(math.radians(record["star_dec"]))])
        seps, near_other = [], False
        for dk in disks:
            u = np.array([math.cos(math.radians(dk["dec"])) * math.cos(math.radians(dk["ra"])),
                          math.cos(math.radians(dk["dec"])) * math.sin(math.radians(dk["ra"])), math.sin(math.radians(dk["dec"]))])
            sep = math.degrees(math.acos(float(np.clip(u @ u0, -1, 1)))) * 60 + dk["r_arcsec"] / 60
            if sep <= 15.0:
                seps.append(sep)
                near_other |= not dk["main"]
        main_r = max([dk["r_arcsec"] for dk in disks if dk["main"]] or [1.0]) / 60
        # a point-like body alone (a small moon: disk < 1", no other body of its system within 15'): the camera-based
        # field and the magnifier as for asteroids (the 2' minimum zoom showed no star but the occulted one)
        if near_other or main_r * 60 >= 1.0:
            zoom_field = float(max(2.4 * max(seps or [0.0]), 16 * main_r, 2.0))
            field = zoom_field
        dur = record.get("duration_s") or 0.0
        sub = (f"{corridor.GAIA_RELEASE} {record['star']} \u00b7 G {record['mag']:.2f} \u00b7 "
               + (f"D {record['d_utc'][11:21]} \u00b7 R {record['r_utc'][11:21]} UT \u00b7 " + (f"{dur / 60:.1f} min" if dur >= 120 else f"{dur:.2f} s")
                  if record.get("d_utc") else f"passes {record['min_distance'] - record['r_km']:.0f} km outside the limb"))
    stars = S.LOCAL.cone(record["star_ra"], record["star_dec"], field / 60 * 0.75, S.config.preview_mag_limit)
    ra, de = corridor.propagate_linear(stars, 2000.0 + et / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
    def radec(t):
        _, a, d = spice.recrad(spice.spkpos(target_id, t, 'J2000', 'CN', S.CENTER)[0])
        return np.degrees(a), np.degrees(d)
    # track span: about a quarter of the field, between 30 min and 12 h each side
    (a0, d0), (a1, d1) = radec(et - 600.0), radec(et + 600.0)
    rate = np.hypot((a1 - a0) * np.cos(np.radians(d0)), d1 - d0) * 60 / 20.0            # arcmin per minute
    span = int(np.clip(field / 4 / max(rate, 1e-9), 30 if zoom_field is None else 2, 720))
    track = []                                       # points beyond the orbit file's span are left out
    for m in np.linspace(-span, span, 13):
        try:
            track.append((m, *radec(et + 60.0 * m)))
        except spice.utils.exceptions.SpiceyError:
            continue
    # the searched strip (corridor.plan_corridor): Earth radius + body radius + reach, at the event distance
    corr_km = corridor.EARTH_R_KM + float(record.get("r_max_km") or record.get("r_km") or 0.0) + float(
        getattr(S.config, "preview_reach_km", S.config.max_shadow_dist))            # (a check searches without a reach)
    delta = float(np.linalg.norm(spice.spkpos(target_id, et, 'J2000', 'CN', S.CENTER)[0]))
    zoom = None
    if getattr(S.config, "preview_zoom", True) and zoom_field is None:   # magnifier on the target star (asteroids,
                                                                       # point-like moons)
        try:
            zs = S.LOCAL.cone(record["star_ra"], record["star_dec"], 40.0 / 3600.0)   # every star of the catalog
            zra, zde = corridor.propagate_linear(zs, 2000.0 + et / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
            zg = zs.phot_g_mean_mag.to_numpy().astype(float)
            sep = np.hypot(((zra - record["star_ra"] + 180.0) % 360.0 - 180.0) * np.cos(np.radians(record["star_dec"])), zde - record["star_dec"]) * 3600
            others = sep[~((sep < 0.05) & (np.abs(zg - record["mag"]) < 0.3))]     # not the target star itself
            fa = preview.zoom_field_arcsec(float(others.min()) if len(others) else None,
                                           getattr(S.config, "preview_zoom_arcsec", None))
            # the track across the box: about 1.2 box widths, ticks in whole seconds
            half = max(1, int(np.ceil(0.6 * fa / max(rate, 1e-6))))   # rate: arcmin/min = arcsec/s
            step_s = next((x for x in (1, 2, 5, 10, 30, 60, 120, 300, 600) if half / x <= 6), 600)
            half = int(np.ceil(half / step_s)) * step_s
            # seen from the site (the geocentric track is off by the parallax, arcseconds at this scale)
            lon_, lat_, ele_ = site_lle(record)
            zsite = _site(dict(lat=math.radians(lat_), lon=math.radians(lon_), alt=ele_ / 1000.0))
            def radec_site(t):
                v = spice.spkcpo(target_id, t, 'J2000', 'OBSERVER', 'CN', zsite.itrf, zsite.center, zsite.frame)[0][:3]
                _, a, d = spice.recrad(v)
                return np.degrees(a), np.degrees(d)
            ztrack = [(float(t_), *radec_site(et + t_)) for t_ in np.arange(-half, half + step_s, step_s)]
            zoom = dict(stars=dict(ra=zra, dec=zde, g=zg, bp_rp=_bp_rp(zs)), field_arcsec=fa, track=ztrack, delta_km=delta,
                        r_km=float(record.get("r_km") or 0.0), seeing_arcsec=getattr(S.config, "preview_seeing_arcsec", 2.0))
        except Exception as ex:                                         # the preview without it
            print(f" --- no zoom in the preview: {ex}")
    own = preview.star_name(record.get("star_hip"), record.get("star_tyc"), record.get("star_ucac4"), record.get("star"),
                            release=corridor.GAIA_RELEASE)
    svg = preview.render_svg(dict(ra=ra, dec=de, g=stars.phot_g_mean_mag.to_numpy(), bp_rp=_bp_rp(stars), **_star_ids(stars)),
                             dict(ra=record["star_ra"], dec=record["star_dec"], g=record["mag"], name=own), track, fov,
                             S.config.preview_field_factor,
                             title=f"{record['target_name']}  {record['best_utc'][:19].replace('T', ' ')} UT",
                             subtitle=sub or (f"{corridor.GAIA_RELEASE} {record['star']} \u00b7 G {record['mag']:.2f} \u00b7 drop "
                                      f"{record['mag_drop']:.2f} mag \u00b7 max {record['max_duration_s']:.2f} s \u00b7 "
                                      f"miss {record['min_distance']:.1f} km"), disks=disks, body_name=name,
                             field_arcmin=zoom_field, corridor_arcsec=np.degrees(corr_km / delta) * 3600, corridor_km=corr_km,
                             zoom=zoom, style=getattr(S.config, "preview_style", "photo"),
                             labels=preview.label_count(getattr(S.config, "preview_star_labels", 5)), release=corridor.GAIA_RELEASE)
    os.makedirs(S.config.map_dir, exist_ok=True)
    with open(f"{S.config.map_dir}/{stem}.svg", "w", encoding="utf-8") as f:
        f.write(svg)


def _bp_rp(df):
    """BP-RP of the cone's stars (the catalog's extras part), NaN where unknown or without that part.

    df: pandas DataFrame of a catalog cone
    Returns: (n,) float, mag
    """
    if "phot_bp_mean_mag" in df and "phot_rp_mean_mag" in df:
        return (df["phot_bp_mean_mag"].to_numpy(float) - df["phot_rp_mean_mag"].to_numpy(float))
    return np.full(len(df), np.nan)


def _star_ids(df):
    """The cone's star numbers for the preview's names (hip, tyc, ucac4: the catalog's names part).

    df: pandas DataFrame of a catalog cone
    Returns: dict of (n,) arrays, only the columns the catalog has
    """
    return {c: df[c].to_numpy() for c in ("hip", "tyc", "ucac4", "source_id") if c in df}


def write_globe(record, target_id, stem, star_dir, paths, sigma3, size, corr):
    """Whole-Earth view of the event (globe.py) as <map_dir>/<stem>_globe.svg.

    record: dict, the hit's record (best_utc, best_et, star_ra, star_dec deg, mag, r_km, target_name, site
        fields, ...)
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    stem: str, file name without extension
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    paths: dict of paths.shadow_path (+ bodies, pm_alts, center_height_name)
    sigma3: float, km, the path's 3-sigma uncertainty
    size: dict of targetinfo.get_asteroid_size
    corr: dict of astrometry.corrected_star_dir (parallax_mas, deflection_mas)
    Returns: None (writes the SVG)
    """
    from pysyzygos import globe
    stars = None
    if S.LOCAL is not None:
        cat = S.LOCAL.cone(record["star_ra"], record["star_dec"], 1.42, min(float(record["mag"]) + 1.5, 13.0))
        ra, de = corridor.propagate_linear(cat, 2000.0 + record["best_et"] / (365.25 * 86400) - corridor.GAIA_EPOCH_YEAR)
        stars = (ra, de, cat.phot_g_mean_mag.to_numpy())
    of_date = None
    try:
        from astropy.coordinates import TETE
        c = SkyCoord(ra=record["star_ra"] * u.deg, dec=record["star_dec"] * u.deg, frame="icrs").transform_to(
            TETE(obstime=Time(record["best_utc"], scale="utc")))
        of_date = (float(c.ra.deg), float(c.dec.deg))
    except Exception:
        pass
    d = globe.globe_data(spice, record, target_id, star_dir, paths, sigma3,
                         site=(*site_lle(record)[:2], "event point" if S.EARTH else S.config.site.get("name", S.config.site_name)), stars=stars,
                         size=size, run_utc=datetime.fromtimestamp(S.T_START).strftime("%Y-%m-%dT%H:%M:%S"),
                         corrections=corr, of_date=of_date, style=getattr(S.config, "globe_style", "color"),
                         page=getattr(S.config, "globe_page", "A4"))
    with open(f"{S.config.map_dir}/{stem}_globe.svg", "w", encoding="utf-8") as f:
        f.write(globe.render_svg(d))


def save_path_debug(fname, paths, record, target_id, star_dir, sigma3):
    """Debug (config debug_save_paths): the event's geodetic shadow path as NumPy .npz, for later verification.
    Arrays: one per line of paths.shadow_path ('center', 'edge_plus', 'edge_minus', 'sigma1_plus', ...), each (n, 4)
    float64: ET (s, TDB), longitude (deg, east +), latitude (deg, geodetic on the WGS84 ellipsoid at height 0 m, as
    Occult's default output; Earth orientation ITRF93), centre-line duration (s,
    NaN where none); and the event: target_id, target_name, star (Gaia DR3 source_id), star_ra / star_dec (deg, the
    corrected direction the path uses), star_dir (J2000 unit vector), mag, best_utc, best_et, r_km, sigma3_km,
    min_distance_km, site (lon, lat, ele m), version; 'center_height' is the centre line at the site's height (ele);
    a binary's other bodies (components.py) as 'body_1', ... with their names in body_labels. Read: d = np.load(fname);
    d['center'][:, 1:3]; str(d['best_utc']).

    fname: str, the .npz file
    paths: dict of paths.shadow_path (+ bodies, pm_alts, center_height_name)
    record: dict, the hit's record (best_utc, best_et, star_ra, star_dec deg, mag, r_km, target_name, site
        fields, ...)
    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    sigma3: float, km
    Returns: None
    """
    plain = {k: v for k, v in paths.items() if k not in ("pm_alts", "bodies", "center_height_name", "orbit_alt",
                                                          "orbit_areas")}
    if paths.get("orbit_alt"):                                        # the other orbit's center line
        plain["orbit_alt"] = paths["orbit_alt"][1]
    plain.update({f"pm_{i}": pts for i, (_, pts) in enumerate(paths.get("pm_alts") or [], 1)})   # other proper motions
    plain.update({f"body_{i}": pts for i, (_, pts) in enumerate(paths.get("bodies") or [], 1)})  # a binary's other bodies
    lines = {name: np.array([(et, lon, lat, np.nan if dur is None else dur) for et, lon, lat, dur in pts], float)
             .reshape(-1, 4) for name, pts in plain.items()}
    np.savez(fname, **lines, line_names=np.array(list(plain)),
             pm_labels=np.array([lab for lab, _ in paths.get("pm_alts") or []] or [""]),
             body_labels=np.array([lab for lab, _ in paths.get("bodies") or []] or [""]), columns=np.array(["et", "lon_deg", "lat_deg", "dur_s"]),
             target_id=np.array(str(target_id)), target_name=np.array(str(record.get("target_name", ""))),
             star=np.array(int(record["star"]), dtype=np.int64), star_ra=float(record["star_ra"]),
             star_dec=float(record["star_dec"]), star_dir=np.asarray(star_dir, float), mag=float(record["mag"]),
             best_utc=np.array(str(record["best_utc"])), best_et=float(record["best_et"]), r_km=float(record["r_km"]),
             sigma3_km=float(sigma3), min_distance_km=float(record["min_distance"]),
             site=np.array(site_lle(record), float), version=np.array(__version__),
             ellipsoid=np.array("WGS84 a=6378.137 km f=1/298.257223563"), height_m=0.0)


def site_lle(record):
    """(lon, lat, ele_m) the event is described for: the site, or (search anywhere on Earth) the event's own point
    on the center line at the closest approach to the Earth's center, at height 0.

    record: dict, the hit's record (best_utc, best_et, star_ra, star_dec deg, mag, r_km, target_name, site
        fields, ...)
    Returns: (lon deg, lat deg, ele m) floats
    """
    if S.EARTH and record.get("ground_lon") is not None:
        return float(record["ground_lon"]), float(record["ground_lat"]), 0.0
    return S.config.LON, S.config.LAT, S.config.ELE


def other_bodies(target_id, star_dir, et, sigma3):
    """The other bodies' path lines of a binary for this hit's map: [(name, points)] as 'Body n center <name>',
    'Body n limit <name> A/B' (n: the body's place, primary 1; report.LINE_STYLES colors).

    target_id: str, the target's SPICE name (an asteroid number aliased by kernels.body_alias, '2026 ED138',
        '617+S1', 'P:Jupiter')
    star_dir: (3,) float, J2000 unit vector toward the star (corrected direction)
    et: float, ET (TDB seconds past J2000) of the hit
    sigma3: float, km, the path's 3-sigma uncertainty
    Returns: list of (name str, points list of (et, lon_deg, lat_deg, dur_s))
    """
    out = []
    for i, (tid, size) in enumerate(BODIES.get(components.system(target_id), []), 1):
        if tid == target_id:
            continue
        try:
            nm = re.sub(r"^\(?\d+\)?\s*", "", get_asteroid_name(tid)).strip() or tid
            bp = shadow_path(tid, star_dir, et, size["r_km"], sigma3, surface=S.SURFACE)
            out += [(f"Body {i} center {nm}", bp["center"]), (f"Body {i} limit {nm} A", bp["edge_plus"]),
                    (f"Body {i} limit {nm} B", bp["edge_minus"])]
        except Exception as ex:
            print(f" --- no path for {tid}: {ex}")
    return out
