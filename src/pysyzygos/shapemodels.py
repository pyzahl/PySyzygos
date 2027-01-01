"""shapemodels.py - asteroid shape models (3D meshes with their spin) from published collections, kept in one own
format for the shape picture at an event (shapeview.py). Optional: each source is switched on in the System tab
(or `pysyzygos shapes add|remove|status|fetch`); nothing is downloaded otherwise.

Sources (private-docs/shape_model_sources.md lists all known ones and what answered on 2026-12-31):
  jpl_radar  JPL's radar models compiled by Lawrence & Benner (2020, PDS, doi 10.26033/xtkf-wz81): 11 near-Earth
             asteroids, km, spin state with its uncertainties; one 0.6 MB zip.
  damit      DAMIT (Durech et al., damit.cuni.cz, CC BY 4.0): ~38,000 lightcurve-inversion models of ~24,000
             asteroids; the list of asteroids (1.4 MB) when switched on, each asteroid's models fetched the first time
             its picture is asked for. Most are scaled to unit volume (drawn at the event's size); no period errors.
  dart       NASA's DART mission (NAIF's DART SPICE archive, PDS4): the shapes of (65803) Didymos and its moon
             Dimorphos from the spacecraft's images (SPC), Didymos's rotation, and Dimorphos's orbit around Didymos
             (solution s542, to 2024-12-30); ~65 MB downloaded once, ~3 MB kept (shapes resampled to 5,120 facets,
             the orbit as a 10-minute table + Kepler elements before the impact and after the table).
  recipes    any further source described by a JSON recipe (shaperecipes.py): where the files are and which of
             shapeformats.py's parsers reads them; no code. `pysyzygos shapes discover URL` drafts one.

Own format: HOME/shapes/<source>/<model_id>/model.json + mesh.npz (vertices float32 (n, 3), facets int32 (m, 3),
counter-clockwise seen from outside). model.json: source, model_id, target (number as str), name, label (pole
solution, component), units 'km' | 'unit_volume', d_km (when the source gives one), spin {lambda_deg, beta_deg,
period_h, t0_jd, phi0_deg, sigma_lambda_deg, sigma_beta_deg, sigma_period_h (None when not given), time_scale},
convex, reference, licence, url, fetched, pysyzygos (the version that stored it); DAMIT models also version (the
model's release date), quality, d_sigma_km, refs (short citations).

Spin kinds: DAMIT's (no 'kind', below); 'iau' (DART's Didymos: pole ra_deg/dec_deg, prime meridian w0_deg +
wdot_deg_d per day from t0_jd TDB, SM.6); 'locked' (DART's Dimorphos: x toward the primary, z along the primary's pole,
SM.7; its place from the model's orbit.npz, orbit_rel, SM.8).

Rotation (DAMIT's convention, Kaasalainen et al. 2001): r_ecl = Rz(lambda) Ry(90 deg - beta) Rz(phi0 + 360 deg
(t - t0)/P) r_body, at t = the event's time minus the light time; ecliptic J2000 to J2000 by the obliquity. The radar
models' "rotational phase at t0" is taken in the same convention (their papers' SHAPE software states its spin as
Euler angles; the phase of the radar models is lost by now anyway, see phase_sigma_deg).
"""
import csv
import datetime as dt
import io
import json
import math
import os
import re
import shutil
import tempfile
import time
import zipfile

import numpy as np

from pysyzygos import net
from pysyzygos import urls as U
from pysyzygos.constants import (DART_IMPACT_UTC, DIDYMOS_PERIOD_SIGMA_H, DIMORPHOS_PERIOD_SIGMA_S,
                                 OBLIQUITY_J2000_ARCSEC, SHAPE_PHASE_LOST_DEG, TDB_MINUS_UTC_S)
from pysyzygos.version import __version__

FOLDER = "shapes"                         # in the data folder
STATE = "sources.json"                    # which sources are switched on
DAMIT_LIST = "damit_asteroids.json"       # {number: DAMIT asteroid id}
DAMIT_REFS = "damit_references.json"      # {reference id: 'Author et al. 2017, Journal 607, A117'}
PAUSE_S = 1.0                             # between requests to one server (DAMIT, PDS answer 429 to bursts)
USER_AGENT = f"PySyzygos/{__version__}"

SOURCES = {
    "jpl_radar": dict(
        title="JPL radar models (Lawrence & Benner 2020)",
        text="Shapes from Arecibo and Goldstone radar of 11 near-Earth asteroids ((2100) Ra-Shalom, (4486) Mithra, "
             "(4660) Nereus, (10115) 1992 SK, (29075) 1950 DA, (33342) 1998 WT24, (54509) YORP, (66391) 1999 KW4, "
             "(136617) 1994 CC, (276049) 2002 CE26, (341843) 2008 EV5), in km, with pole and period uncertainties. "
             "NASA PDS, doi 10.26033/xtkf-wz81.", size="0.6 MB", credit="Lawrence & Benner 2020, NASA PDS"),
    "damit": dict(
        title="DAMIT lightcurve models (Durech et al.)",
        text="About 38,000 models of 24,000 asteroids from lightcurve inversion (Database of Asteroid Models from "
             "Inversion Techniques, Charles University Prague). Switching on downloads the list of asteroids; an "
             "asteroid's models are fetched the first time its shape picture is opened. Most models have no size "
             "(drawn at the event's diameter) and no period uncertainty. CC BY 4.0.",
        size="1.4 MB list, ~0.1 MB per model", credit="DAMIT (CC BY 4.0)"),
    "dart": dict(
        title="DART: Didymos and Dimorphos (NASA)",
        text="The shapes of (65803) Didymos and its moon Dimorphos from NASA's DART spacecraft, with Didymos's "
             "rotation and Dimorphos's orbit (DART's solution, carried forward after 2024-12-30), so pictures of "
             "Didymos events show both bodies with your chord. From NAIF's DART SPICE archive (NASA PDS).",
        size="~65 MB download, ~3 MB kept", credit="NASA DART mission, JHU/APL, NAIF (PDS)"),
}


BUILTIN = tuple(SOURCES)                  # the sources with their own code; the rest come from recipes


def sync_recipes(root="."):
    """Put the usable recipes of the data folder into SOURCES (and take out those no longer there).

    root: str, the data folder
    Returns: None
    """
    from pysyzygos import shaperecipes
    try:
        rec = shaperecipes.sources(root)
    except OSError:
        rec = {}
    for k in [k for k, v in SOURCES.items() if v.get("recipe") and k not in rec]:
        del SOURCES[k]
    SOURCES.update(rec)


def folder(root="."):
    """The shape models' folder in the data folder.

    root: str, the data folder
    Returns: str
    """
    return os.path.join(root, FOLDER)


def enabled(root="."):
    """The sources switched on.

    root: str, the data folder
    Returns: dict {source: bool}
    """
    sync_recipes(root)
    try:
        with open(os.path.join(folder(root), STATE), encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    return {k: bool(st.get(k)) for k in SOURCES}


def _write_json(path, data):
    """Write JSON atomically (temp file + os.replace).

    path: str
    data: JSON-able
    Returns: None
    """
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def _set_enabled(root, source, on):
    """Store one source's switch.

    root: str, the data folder
    source: str
    on: bool
    Returns: None
    """
    st = enabled(root)
    st[source] = bool(on)
    _write_json(os.path.join(folder(root), STATE), st)


def _get(url, timeout=60):
    """GET a URL (bytes), with PySyzygos's User-Agent.

    url: str
    timeout: float, s
    Returns: bytes; raises OSError (urllib errors) on failure
    """
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with net.urlopen(req, timeout=timeout) as r:
        return r.read()


# ------------------------------------------------------------------------------------------------- own format
def read_obj(text):
    """Vertices and triangular facets of a Wavefront OBJ (or the PDS radar 'v x y z' / 'f i j k' tables).

    text: str or bytes
    Returns: (V (n, 3) float, F (m, 3) int, 0-based); raises ValueError without vertices or facets
    """
    from pysyzygos import shapeformats
    return shapeformats.read_obj(text)


# Math: SM.1 (slide SM): volume = sum over facets of v0 . (v1 x v2) / 6 (counter-clockwise seen from outside: > 0)
def volume(V, F):
    """The mesh's signed volume (positive when the facets are counter-clockwise seen from outside).

    V: (n, 3) float, vertices
    F: (m, 3) int, facets
    Returns: float, in the vertices' unit cubed
    """
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def save_model(root, meta, V, F):
    """Store a model in the own format (facets turned outward when the source's run the other way).

    root: str, the data folder
    meta: dict, model.json's fields (source, model_id, target, ...)
    V: (n, 3) float, vertices (km or unit volume)
    F: (m, 3) int, 0-based facets
    Returns: str, the model's folder
    """
    if volume(V, F) < 0:
        F = F[:, ::-1]
    d = os.path.join(folder(root), meta["source"], str(meta["model_id"]))
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "mesh.tmp.npz")
    np.savez_compressed(tmp, vertices=V.astype(np.float32), facets=F.astype(np.int32))
    os.replace(tmp, os.path.join(d, "mesh.npz"))
    meta = {k: v for k, v in meta.items() if not k.startswith("_")}
    meta = dict(meta, fetched=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), pysyzygos=__version__,
                n_vertices=int(len(V)), n_facets=int(len(F)))
    _write_json(os.path.join(d, "model.json"), meta)
    return d


def load_model(path):
    """A stored model.

    path: str, the model's folder
    Returns: (meta dict, V (n, 3) float, F (m, 3) int); raises OSError / ValueError when missing or broken
    """
    with open(os.path.join(path, "model.json"), encoding="utf-8") as f:
        meta = json.load(f)
    meta["_path"] = path                       # where its other files are (orbit.npz); not stored
    with np.load(os.path.join(path, "mesh.npz")) as z:
        return meta, z["vertices"].astype(float), z["facets"].astype(int)


def local_models(root, target):
    """The stored models of a target, every source.

    root: str, the data folder
    target: str, the asteroid's number
    Returns: list of str (model folders), sorted by source then model id
    """
    out = []
    target = str(target).strip()
    sync_recipes(root)
    for src in SOURCES:
        base = os.path.join(folder(root), src)
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base), key=lambda s: (len(s), s)):
            p = os.path.join(base, name, "model.json")
            try:
                with open(p, encoding="utf-8") as f:
                    if str(json.load(f).get("target", "")).strip() == target:
                        out.append(os.path.dirname(p))
            except (OSError, ValueError):
                continue
    return out


# ------------------------------------------------------------------------------------------------- JPL radar
RADAR_LABELS = (("progrademodel", "prograde"), ("retrogrademodel", "retrograde"), ("prograde", "prograde"),
                ("retrograde", "retrograde"), ("primary", "primary"), ("secondary", "secondary"),
                ("alpha", "primary"), ("beta", "secondary"))


def _radar_label(name):
    """The solution or component a radar file name says ('prograde', 'primary', ...; '' none).

    name: str, file name
    Returns: str
    """
    n = name.lower()
    return next((lab for key, lab in RADAR_LABELS if key in n), "")


def radar_spin(line):
    """One row of a radar spin_state.csv: pole ecliptic latitude/longitude +- errors, period +- error (h), phase at
    t0 (deg), t0 as year, month, day, hour, minute, second.

    line: str
    Returns: dict (target, spin dict) ; raises ValueError for a short row
    """
    p = [x.strip() for x in line.split(",")]
    if len(p) < 14:
        raise ValueError("short spin row")
    t0 = dt.datetime(int(p[8]), int(p[9]), int(p[10]), int(p[11]), int(p[12]), int(float(p[13])),
                     tzinfo=dt.timezone.utc)
    jd = 2440587.5 + t0.timestamp() / 86400.0
    target = p[0].split("_")[0]
    return dict(target=target, spin=dict(lambda_deg=float(p[3]), beta_deg=float(p[1]), period_h=float(p[5]),
                                         t0_jd=jd, phi0_deg=float(p[7]), sigma_lambda_deg=float(p[4]),
                                         sigma_beta_deg=float(p[2]), sigma_period_h=float(p[6]),
                                         time_scale="UTC (assumed)"))


def install_jpl_radar(root=".", data=None, log=print):
    """Download JPL's radar models (one zip) and store each model with its spin state.

    root: str, the data folder
    data: bytes or None, the zip itself (tests); None downloads it
    log: callable(str)
    Returns: int, models stored
    """
    data = data if data is not None else _get(U.URL_JPL_RADAR_SHAPES, timeout=120)
    z = zipfile.ZipFile(io.BytesIO(data))
    names = [n for n in z.namelist() if "/data/" in n]
    objs = [n for n in names if n.lower().endswith(".obj")]
    spins = [n for n in names if n.lower().endswith("_spin_state.csv")]
    n_done = 0
    for sp in spins:
        base = os.path.basename(sp)
        num = re.match(r"a(\d+)", base).group(1)
        lab = _radar_label(base)
        row = radar_spin(z.read(sp).decode("utf-8", "replace").strip().splitlines()[0])
        cands = [o for o in objs if re.match(rf"a{num}[_a-z]", os.path.basename(o).lower())]
        same = [o for o in cands if _radar_label(os.path.basename(o)) == lab] if lab else []
        obj = (same or [o for o in cands if not _radar_label(os.path.basename(o))] or cands or [None])[0]
        if obj is None:
            log(f"shapes: no shape file for {base}")
            continue
        V, F = read_obj(z.read(obj).decode("utf-8", "replace"))
        mid = os.path.splitext(os.path.basename(obj))[0] + (f"_{lab}" if lab and lab not in obj.lower() else "")
        save_model(root, dict(source="jpl_radar", model_id=mid, target=num, name="", label=lab,
                              component="secondary" if lab == "secondary" else "primary",
                              units="km", d_km=None, spin=row["spin"], convex=False,
                              reference="Lawrence & Benner 2020, NASA PDS, doi 10.26033/xtkf-wz81",
                              licence="NASA PDS", url=U.URL_JPL_RADAR_SHAPES), V, F)
        n_done += 1
    log(f"shapes: JPL radar models: {n_done} stored")
    return n_done


# ------------------------------------------------------------------------------------------------- DAMIT
def install_damit(root=".", data=None, log=print):
    """Download DAMIT's list of asteroids (number -> DAMIT id); models come per asteroid (damit_fetch).

    root: str, the data folder
    data: bytes or None, the CSV itself (tests)
    log: callable(str)
    Returns: int, asteroids listed
    """
    data_given = data is not None
    data = data if data is not None else _get(U.URL_DAMIT_ASTEROIDS, timeout=120)
    out = {}
    for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig", "replace"))):
        n = (r.get("number") or "").strip()
        if n.isdigit() and (r.get("id") or "").strip().isdigit():
            out[n] = int(r["id"])
    if not out:
        raise ValueError("DAMIT's list of asteroids is empty or unreadable")
    _write_json(os.path.join(folder(root), DAMIT_LIST), out)
    log(f"shapes: DAMIT list: {len(out)} numbered asteroids with models")
    if not data_given:
        install_damit_refs(root)
    return len(out)


def install_damit_refs(root=".", data=None):
    """Download DAMIT's references table as short citations (best effort: the models work without it).

    root: str, the data folder
    data: bytes or None, the CSV itself (tests)
    Returns: int, references stored (0 on failure)
    """
    try:
        data = data if data is not None else _get(U.URL_DAMIT_REFERENCES, timeout=120)
        out = {}
        for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig", "replace"))):
            rid = (r.get("id") or "").strip()
            if not rid.isdigit():
                continue
            who = (r.get("author_short") or r.get("author") or "").strip()
            j = " ".join(x for x in ((r.get("journal") or "").strip(), (r.get("volume") or "").strip()) if x)
            pg = (r.get("page") or "").strip()
            out[rid] = f"{who} {(r.get('year') or '').strip()}".strip() + (f", {j}" if j else "") + \
                (f", {pg}" if pg and j else "")
        if out:
            _write_json(os.path.join(folder(root), DAMIT_REFS), out)
        return len(out)
    except (OSError, ValueError):
        return 0


def damit_refs(root="."):
    """DAMIT's references as short citations.

    root: str, the data folder
    Returns: dict {id str: citation str}, empty when not downloaded
    """
    try:
        with open(os.path.join(folder(root), DAMIT_REFS), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def damit_meta(page_html, refs=None):
    """What a DAMIT model page says beyond spin.txt: size, version, quality, convexity, its references.

    page_html: str, the model's page
    refs: dict or None, damit_refs()
    Returns: dict (units, d_km, d_sigma_km, convex, version, quality, ref_ids, refs)
    """
    text = _page_text(page_html)
    cal = re.search(r"Calibrated Size (\d)", text)
    dm = re.search(r"Calibrated Size \d \((?:Yes|No)\) D ([0-9.]+)(?: σ D ([0-9.]+))?", text)
    nonconvex = re.search(r"Nonconvex (\d)", text)
    ver = re.search(r"Version (\d{4}-\d{2}-\d{2})", text)
    qf = re.search(r"Quality Flag (\d)", text)
    ids = sorted(set(re.findall(r"references/view/(\d+)", page_html)), key=int)
    refs = refs or {}
    return dict(units="km" if cal and cal.group(1) == "1" else "unit_volume",
                d_km=float(dm.group(1)) if dm else None,
                d_sigma_km=float(dm.group(2)) if dm and dm.group(2) else None,
                convex=not (nonconvex and nonconvex.group(1) == "1"), version=ver.group(1) if ver else "",
                quality=int(qf.group(1)) if qf else None, ref_ids=ids,
                refs=[refs.get(i, f"DAMIT reference {i}") for i in ids])


def damit_list(root="."):
    """DAMIT's numbered asteroids (installed list).

    root: str, the data folder
    Returns: dict {number str: DAMIT asteroid id}, empty when not installed
    """
    try:
        with open(os.path.join(folder(root), DAMIT_LIST), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _page_text(html):
    """The visible text of an HTML page (scripts and tags removed, spaces folded).

    html: str
    Returns: str
    """
    import html as H
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", t)))


def damit_spin(text):
    """DAMIT's spin.txt: lambda beta P / t0 phi0 [/ scattering] (YORP rate, if any, on line 2 after phi0).

    text: str
    Returns: dict (the own format's spin)
    """
    lines = [x.split() for x in text.strip().splitlines() if x.strip()]
    lam, bet, per = (float(x) for x in lines[0][:3])
    t0, phi0 = float(lines[1][0]), float(lines[1][1])
    yorp = float(lines[1][2]) if len(lines[1]) > 2 else 0.0
    return dict(lambda_deg=lam, beta_deg=bet, period_h=per, t0_jd=t0, phi0_deg=phi0, yorp_rad_d2=yorp,
                sigma_lambda_deg=None, sigma_beta_deg=None, sigma_period_h=None, time_scale="JD (DAMIT)")


def damit_fetch(root, number, log=print, get=None):
    """Fetch and store DAMIT's models of one asteroid (skipped when stored already).

    root: str, the data folder
    number: str, the asteroid's number
    log: callable(str)
    get: callable(url) -> bytes, or None (_get; tests)
    Returns: list of str, the model folders of this asteroid (DAMIT's)
    """
    get = get or _get
    number = str(number).strip()
    have = [p for p in local_models(root, number) if os.sep + "damit" + os.sep in p]
    if have:                                     # stored; models stored before 2026-12-31 lack version/references
        for p in have:
            try:
                meta, _, _ = load_model(p)
                if "refs" in meta:
                    continue
                if not damit_refs(root) and get is _get:
                    install_damit_refs(root)
                m = damit_meta(get(U.URL_DAMIT_MODEL.format(id=meta["model_id"])).decode("utf-8", "replace"),
                               damit_refs(root))
                meta.update(m, reference="; ".join(m["refs"]) or meta.get("reference", ""))
                _write_json(os.path.join(p, "model.json"), meta)
            except (OSError, ValueError, KeyError):
                continue
        return have
    aid = damit_list(root).get(number)
    if aid is None:
        return []
    page = get(U.URL_DAMIT_RELATED.format(id=aid)).decode("utf-8", "replace")
    ids = sorted({int(x) for x in re.findall(r"asteroid_models/view/(\d+)", page)})
    out = []
    if not damit_refs(root) and get is _get:
        install_damit_refs(root)
    refs = damit_refs(root)
    for mid in ids:
        time.sleep(PAUSE_S)
        m = damit_meta(get(U.URL_DAMIT_MODEL.format(id=mid)).decode("utf-8", "replace"), refs)
        spin = damit_spin(get(U.URL_DAMIT_FILE.format(id=mid, name="spin.txt")).decode("utf-8", "replace"))
        V, F = read_obj(get(U.URL_DAMIT_FILE.format(id=mid, name="shape.obj")).decode("utf-8", "replace"))
        out.append(save_model(root, dict(
            m, source="damit", model_id=str(mid), target=number, name="", label="", component="primary", spin=spin,
            reference="; ".join(m["refs"]) or f"DAMIT model {mid}", licence="CC BY 4.0",
            url=U.URL_DAMIT_MODEL.format(id=mid)), V, F))
    log(f"shapes: DAMIT ({number}): {len(out)} model(s) stored")
    return out


# ------------------------------------------------------------------------------------------------- DART
DART_FILES = dict(pck="pck/didymos_system_15.tpc", fk="fk/didymos_system_008.tf",
                  spk="spk/didymos_system_s542_v01.bsp",
                  primary="dsk/didymos_g_09309mm_spc_0000n00000_v003.bds",
                  secondary="dsk/dimorphos_g_01940mm_spc_0000n00000_v004.bds")
DART_ICO = 4                              # icosphere level of the resampled shapes: 2,562 vertices, 5,120 facets
DART_STEP_S = 600.0                       # orbit table step (Hermite: < 1 mm against SPICE)
DART_FIT_DAYS = 30.0                      # mean motion of the Kepler pieces from this span next to them
DART_PRIMARY, DART_SECONDARY, DART_BARY = 920065803, 120065803, 20065803     # NAIF ids (didymos_system FK)


def icosphere(level):
    """A unit icosphere: the icosahedron's facets split in four `level` times, vertices pushed onto the sphere.

    level: int, splits (0: 12 vertices, 20 facets; 4: 2,562 / 5,120)
    Returns: (V (n, 3) float unit vectors, F (m, 3) int, counter-clockwise from outside)
    """
    t = (1.0 + 5 ** 0.5) / 2.0
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    V = [np.array(v, float) / np.linalg.norm(v) for v in V]
    for _ in range(level):
        mid, out = {}, []

        def m(i, j):
            k = (min(i, j), max(i, j))
            if k not in mid:
                v = V[i] + V[j]
                V.append(v / np.linalg.norm(v))
                mid[k] = len(V) - 1
            return mid[k]
        for a, b, c in F:
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        F = out
    return np.array(V), np.array(F, int)


def _resample_dsk(sp, body, frame, level=DART_ICO):
    """A DSK shape as an icosphere mesh: each vertex where the ray from far out toward the center first meets the
    surface (the outer hull; Didymos and Dimorphos are star-shaped, so it is the shape itself).

    sp: module, spiceypy with the DSK and its frame kernels loaded
    body: str, the body's name ('DIDYMOS')
    frame: str, the DSK's body-fixed frame
    level: int, icosphere level
    Returns: (V (n, 3) float km in the body frame, F (m, 3) int)
    """
    U, F = icosphere(level)
    far = 20.0                                          # km, outside both bodies
    pts, found = sp.dskxv(False, body, [], 0.0, frame, (U * far).tolist(), (-U).tolist())
    found = np.asarray(found, bool)
    if not found.all():
        raise ValueError(f"DART shape of {body}: {int((~found).sum())} rays missed the surface")
    return np.asarray(pts, float), F


def _kepler_piece(sp, body, center, et_ref, et_lo, et_hi, mu, step=DART_STEP_S):
    """Osculating elements of one body around another at et_ref, with the mean motion taken from the body's true
    longitude in its orbit plane over [et_lo, et_hi] (includes the precession: the mean place stays right).

    sp: module, spiceypy with the kernels loaded
    body, center: int, NAIF ids
    et_ref: float, ET of the elements
    et_lo, et_hi: float, ET span of the mean-motion fit
    mu: float, km^3/s^2, the system's GM (the orbit's shape; its timing comes from the fitted mean motion)
    step: float, s
    Returns: dict(a_km, e, inc, node, argp, m0 (rad), et0, n_rad_s, period_h)
    """
    st = np.array(sp.spkgeo(body, et_ref, "J2000", center)[0])
    el = sp.oscelt(st, et_ref, mu)
    h = np.cross(st[:3], st[3:])
    h /= np.linalg.norm(h)
    e1 = st[:3] / np.linalg.norm(st[:3])
    e2 = np.cross(h, e1)
    ts = np.arange(et_lo, et_hi, step)
    r = np.array([sp.spkgps(body, t, "J2000", center)[0] for t in ts])
    lon = np.unwrap(np.arctan2(r @ e2, r @ e1))
    n = float(np.polyfit(ts - et_ref, lon, 1)[0])
    rp, e = float(el[0]), float(el[1])
    return dict(a_km=rp / (1.0 - e), e=e, inc=float(el[2]), node=float(el[3]), argp=float(el[4]), m0=float(el[5]),
                et0=float(et_ref), n_rad_s=n, period_h=2.0 * math.pi / n / 3600.0)


# Math: SM.8 (slide SM): r(t) = Rz(node) Rx(inc) Rz(argp) a (cos E - e, sqrt(1 - e^2) sin E, 0), M = m0 + n (t - t0)
def kepler_rel(el, et):
    """A Kepler piece's position (kepler_piece's elements) at a time.

    el: dict(a_km, e, inc, node, argp, m0, et0, n_rad_s)
    et: float, ET (TDB s past J2000)
    Returns: (3,) float, km J2000 relative to the center body
    """
    M = el["m0"] + el["n_rad_s"] * (et - el["et0"])
    e = el["e"]
    E = M
    for _ in range(30):
        E -= (E - e * math.sin(E) - M) / (1.0 - e * math.cos(E))
    a = el["a_km"]
    v = np.array([a * (math.cos(E) - e), a * math.sqrt(1.0 - e * e) * math.sin(E), 0.0])
    return _rz(el["node"]) @ _rx(el["inc"]) @ _rz(el["argp"]) @ v


_ORBITS = {}                              # orbit.npz per model folder


def orbit_rel(meta, et):
    """The secondary's place relative to the primary at a time: the stored table (cubic Hermite between its states),
    before it the pre-impact Kepler piece, after it the last one carried forward.

    meta: dict, the secondary's model.json (as load_model gives it: orbit, _path)
    et: float, ET (TDB s past J2000)
    Returns: (r (3,) float km J2000, how str 'table' | 'before' | 'after', phase sigma float deg or None)
    """
    orb = meta["orbit"]
    p = meta.get("_path")
    if p not in _ORBITS:
        with np.load(os.path.join(p, "orbit.npz")) as z:
            _ORBITS[p] = (float(z["et0"]), float(z["step"]), z["pos"].astype(float), z["vel"].astype(float))
    et0, h, P, Vv = _ORBITS[p]
    k = (et - et0) / h
    if 0.0 <= k < len(P) - 1:
        i = int(k)
        t = k - i
        h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        return h00 * P[i] + h10 * h * Vv[i] + h01 * P[i + 1] + h11 * h * Vv[i + 1], "table", None
    if k < 0:
        return kepler_rel(orb["before"], et), "before", None
    el = orb["after"]
    hours = (et - (et0 + h * (len(P) - 1))) / 3600.0
    sig = 360.0 * hours * float(orb.get("sigma_period_h") or 0.0) / el["period_h"] ** 2
    return kepler_rel(el, et), "after", abs(sig)


# Math: SM.7 (slide SM): x = unit(r_primary - r_moon), z = unit(p - (p.x) x), y = z x x
def locked_to_j2000(to_primary, pole):
    """The rotation matrix of a tidally locked moon (DART's DIMORPHOS_FIXED): x toward the primary, z along the
    primary's pole (made perpendicular to x).

    to_primary: (3,) float, J2000 vector from the moon to the primary
    pole: (3,) float, J2000 unit vector of the primary's pole
    Returns: (3, 3) float, body frame -> J2000 (columns x, y, z)
    """
    x = np.asarray(to_primary, float)
    x = x / np.linalg.norm(x)
    z = np.asarray(pole, float) - np.dot(pole, x) * x
    z /= np.linalg.norm(z)
    return np.column_stack([x, np.cross(z, x), z])


def pole_vector(spin):
    """The J2000 unit vector of an 'iau' spin's pole.

    spin: dict (ra_deg, dec_deg)
    Returns: (3,) float
    """
    ra, de = math.radians(float(spin["ra_deg"])), math.radians(float(spin["dec_deg"]))
    return np.array([math.cos(de) * math.cos(ra), math.cos(de) * math.sin(ra), math.sin(de)])


def install_dart(root=".", log=print, base=None, get=None):
    """Download DART's kernels, store Didymos and Dimorphos as models (shapes resampled, Didymos's IAU rotation,
    Dimorphos locked with its orbit as a table + Kepler pieces) and delete the kernels again. Uses SPICE: run it as a
    process (pysyzygos shapes add dart), never in the GUI.

    root: str, the data folder
    log: callable(str)
    base: str or None, where the kernels are (tests: file://...); None NAIF's archive
    get: callable(url) -> bytes or None (tests)
    Returns: int, models stored (2)
    """
    import spiceypy as sp
    from pysyzygos import kernels
    base = base or U.URL_DART_SPICE
    get = get or (lambda u: _get(u, timeout=600))
    os.makedirs(folder(root), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".dart_", dir=folder(root))
    try:
        paths = {}
        for key, rel in DART_FILES.items():
            log(f"shapes: DART: downloading {os.path.basename(rel)}")
            paths[key] = os.path.join(tmp, os.path.basename(rel))
            with open(paths[key], "wb") as f:
                f.write(get(base + rel))
            time.sleep(PAUSE_S)
        sp.kclear()
        for k in (kernels.lsk_file(root), paths["pck"], paths["fk"], paths["spk"], paths["primary"],
                  paths["secondary"]):
            sp.furnsh(k)
        ref = (f"NASA DART mission, NAIF DART SPICE archive (PDS4): {os.path.basename(DART_FILES['primary'])}, "
               f"{os.path.basename(DART_FILES['secondary'])}, {os.path.basename(DART_FILES['spk'])}, "
               f"{os.path.basename(DART_FILES['pck'])}")
        # Didymos: shape + IAU rotation
        V, F = _resample_dsk(sp, "DIDYMOS", "DIDYMOS_FIXED")
        pm = sp.gdpool("BODY920065803_PM", 0, 3)
        et_imp = sp.str2et(DART_IMPACT_UTC)
        jd_imp = 2451545.0 + et_imp / 86400.0
        spin = dict(kind="iau", ra_deg=float(sp.gdpool("BODY920065803_POLE_RA", 0, 1)[0]),
                    dec_deg=float(sp.gdpool("BODY920065803_POLE_DEC", 0, 1)[0]), w0_deg=float(pm[0]),
                    wdot_deg_d=float(pm[1]), t0_jd=2451545.0, period_h=360.0 / float(pm[1]) * 24.0,
                    sigma_period_h=DIDYMOS_PERIOD_SIGMA_H, sigma_t0_jd=jd_imp, time_scale="TDB")
        common = dict(source="dart", target="65803", units="km", d_km=None, convex=False, reference=ref,
                      licence="NASA PDS (public domain)", url=base, version="2023-09-21",
                      refs=["Daly et al. 2023, Nature 616, 443", "Naidu et al. 2024, PSJ 5, 74"])
        save_model(root, dict(common, model_id="didymos_spc_v003", name="Didymos", label="DART SPC shape",
                              component="primary", spin=spin), V, F)
        # Dimorphos: shape, locked rotation, orbit table and Kepler pieces
        V2, F2 = _resample_dsk(sp, "DIMORPHOS", "DIMORPHOS_FIXED")
        cov = sp.spkcov(paths["spk"], DART_SECONDARY)
        et_end = sp.wnfetd(cov, sp.wncard(cov) - 1)[1]
        t0 = math.ceil((et_imp + 1.0) / DART_STEP_S) * DART_STEP_S
        ts = np.arange(t0, et_end, DART_STEP_S)
        log(f"shapes: DART: Dimorphos's orbit, {len(ts):,} states")
        S = np.array([sp.spkgeo(DART_SECONDARY, t, "J2000", DART_PRIMARY)[0] for t in ts])
        fit = DART_FIT_DAYS * 86400.0
        mu = float(sp.gdpool("BODY20065803_GM", 0, 1)[0])
        before = _kepler_piece(sp, DART_SECONDARY, DART_PRIMARY, et_imp - 3600.0, et_imp - fit, et_imp - 3600.0, mu)
        after = _kepler_piece(sp, DART_SECONDARY, DART_PRIMARY, float(ts[-1]), float(ts[-1]) - fit, float(ts[-1]), mu)
        q = float(sp.gdpool("BODY120065803_GM", 0, 1)[0]) / mu
        orbit = dict(center="primary", start_utc=sp.et2utc(float(ts[0]), "ISOC", 0),
                     end_utc=sp.et2utc(float(ts[-1]), "ISOC", 0), before=before, after=after, mass_ratio=q,
                     sigma_period_h=DIMORPHOS_PERIOD_SIGMA_S / 3600.0,
                     sigma_ref="Naidu et al. 2024 (orbit period after the impact +- 1.5 s)")
        spin2 = dict(kind="locked", ra_deg=spin["ra_deg"], dec_deg=spin["dec_deg"])
        d = save_model(root, dict(common, model_id="dimorphos_spc_v004", name="Dimorphos", label="DART SPC shape",
                                  component="secondary", spin=spin2, orbit=orbit), V2, F2)
        tmpz = os.path.join(d, "orbit.tmp.npz")
        np.savez_compressed(tmpz, et0=float(ts[0]), step=DART_STEP_S, pos=S[:, :3].astype(np.float32),
                            vel=S[:, 3:].astype(np.float32))
        os.replace(tmpz, os.path.join(d, "orbit.npz"))
        log(f"shapes: DART: Didymos and Dimorphos stored (orbit table {orbit['start_utc'][:10]} to "
            f"{orbit['end_utc'][:10]}, then carried forward)")
        return 2
    finally:
        try:
            sp.kclear()
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)


def available(root, target):
    """Whether a shape picture can be made for a target: a stored model, or one DAMIT can deliver.

    root: str, the data folder
    target: str
    Returns: bool
    """
    target = str(target).strip()
    if not target.isdigit():
        return False
    st = enabled(root)
    if st.get("damit") and target in damit_list(root):
        return True
    from pysyzygos import shaperecipes
    if any(st.get(k) and target in shaperecipes.index(root, k) for k in SOURCES if SOURCES[k].get("recipe")):
        return True
    return bool([p for p in local_models(root, target)
                 if any(st.get(s) and os.sep + s + os.sep in p for s in SOURCES)])


_AVAIL = {}                                # cache for has_model: signature -> set of numbers


def _signature(root):
    """What has_model's cache depends on: the switches, DAMIT's list and the stored models (modification times).

    root: str, the data folder
    Returns: tuple
    """
    base = folder(root)
    sig = [root]
    sync_recipes(root)
    extra = [f"{k}_index.json" for k in SOURCES if SOURCES[k].get("recipe")] + ["recipes"]
    for name in [STATE, DAMIT_LIST] + list(SOURCES) + extra:
        try:
            sig.append(os.stat(os.path.join(base, name)).st_mtime_ns)
        except OSError:
            sig.append(None)
    return tuple(sig)


def has_model(root, target):
    """Like available(), cached for the report (one question per row).

    root: str, the data folder
    target: str
    Returns: bool
    """
    sig = _signature(root)
    if sig not in _AVAIL:
        _AVAIL.clear()
        st = enabled(root)
        nums = set(damit_list(root)) if st.get("damit") else set()
        from pysyzygos import shaperecipes
        for k in SOURCES:
            if SOURCES[k].get("recipe") and st.get(k):
                nums |= set(shaperecipes.index(root, k))
        for src in SOURCES:
            base = os.path.join(folder(root), src)
            if not st.get(src) or not os.path.isdir(base):
                continue
            for name in os.listdir(base):
                try:
                    with open(os.path.join(base, name, "model.json"), encoding="utf-8") as f:
                        m = json.load(f)
                    if m.get("component") != "secondary":
                        nums.add(str(m.get("target", "")).strip())
                except (OSError, ValueError):
                    continue
        _AVAIL[sig] = nums
    return str(target).split("+")[0].strip() in _AVAIL[sig]


def models_for(root, target, fetch=True, log=print):
    """The models of a target from the switched-on sources (DAMIT's fetched now when allowed and not stored).

    root: str, the data folder
    target: str
    fetch: bool, allow the download of DAMIT's models
    log: callable(str)
    Returns: list of (meta, V, F)
    """
    st = enabled(root)
    if fetch and st.get("damit"):
        try:
            damit_fetch(root, target, log=log)
        except (OSError, ValueError) as ex:
            log(f"shapes: DAMIT ({target}) not fetched: {ex}")
    if fetch:
        from pysyzygos import shaperecipes
        for k in [k for k in SOURCES if SOURCES[k].get("recipe") and st.get(k)]:
            try:
                shaperecipes.fetch(root, k, str(target).split("+")[0].strip(), log=log)
            except (OSError, ValueError, KeyError) as ex:
                log(f"shapes: {k} ({target}) not fetched: {ex}")
    out = []
    for p in local_models(root, target):
        if any(st.get(s) and os.sep + s + os.sep in p for s in SOURCES):
            try:
                out.append(load_model(p))
            except (OSError, ValueError):
                continue
    return out


def remove(root, source):
    """Switch a source off and delete its models.

    root: str, the data folder
    source: str
    Returns: None
    """
    _set_enabled(root, source, False)
    shutil.rmtree(os.path.join(folder(root), source), ignore_errors=True)
    if source == "damit":
        try:
            os.remove(os.path.join(folder(root), DAMIT_LIST))
        except OSError:
            pass
    if SOURCES.get(source, {}).get("recipe"):
        from pysyzygos import shaperecipes
        try:
            os.remove(shaperecipes._index_file(root, source))
        except OSError:
            pass


def add(root, source, log=print):
    """Switch a source on: download what it needs now (JPL radar, DART: all; DAMIT: the list).

    root: str, the data folder
    source: str
    log: callable(str)
    Returns: int, models (JPL radar) or asteroids (DAMIT) available
    """
    sync_recipes(root)
    if source not in SOURCES:
        raise KeyError(f"unknown source {source!r} (known: {', '.join(SOURCES)})")
    if SOURCES[source].get("recipe"):
        from pysyzygos import shaperecipes
        n = shaperecipes.install(root, source, log=log)
    else:
        n = dict(jpl_radar=install_jpl_radar, damit=install_damit, dart=install_dart)[source](root, log=log)
    _set_enabled(root, source, True)
    return n


def status(root="."):
    """One line per source: on/off and what is stored.

    root: str, the data folder
    Returns: list of (source, on bool, text)
    """
    st = enabled(root)
    out = []
    for s, info in SOURCES.items():
        base = os.path.join(folder(root), s)
        n = len([x for x in os.listdir(base) if os.path.isfile(os.path.join(base, x, "model.json"))]) \
            if os.path.isdir(base) else 0
        extra = f"; {len(damit_list(root))} asteroids listed" if s == "damit" and st[s] else ""
        if info.get("recipe") and st[s]:
            from pysyzygos import shaperecipes
            k = len(shaperecipes.index(root, s))
            extra = f"; {k} asteroids listed" if k else ""
        if info.get("recipe"):
            extra += " (recipe)"
        out.append((s, st[s], f"{info['title']}: {'on' if st[s] else 'off'}, {n} model(s) stored{extra}"))
    return out


# ------------------------------------------------------------------------------------------------- rotation
def _rz(a):
    """Anticlockwise rotation about z by a (rad).

    a: float, rad
    Returns: (3, 3) float
    """
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _ry(a):
    """Anticlockwise rotation about y by a (rad).

    a: float, rad
    Returns: (3, 3) float
    """
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def _rx(a):
    """Anticlockwise rotation about x by a (rad).

    a: float, rad
    Returns: (3, 3) float
    """
    c, s = math.cos(a), math.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def phase_deg(spin, jd):
    """The rotation angle at a time (DAMIT: phi0 + 360 (t - t0)/P + YORP term 1/2 v (t - t0)^2).

    spin: dict, the own format's spin
    jd: float, Julian date of the event minus the light time
    Returns: float, deg (not reduced)
    """
    if spin.get("kind") == "iau":                    # W = w0 + wdot d, d in TDB days from t0 (SM.6)
        return float(spin["w0_deg"]) + float(spin["wdot_deg_d"]) * (jd + TDB_MINUS_UTC_S / 86400.0
                                                                     - float(spin["t0_jd"]))
    days = jd - float(spin["t0_jd"])
    return (float(spin["phi0_deg"]) + 360.0 * days * 24.0 / float(spin["period_h"])
            + math.degrees(0.5 * float(spin.get("yorp_rad_d2") or 0.0) * days * days))


# Math: SM.2 (slide SM): r_ecl = Rz(lambda) Ry(90 - beta) Rz(phi) r_body; r_J2000 = Rx(eps) r_ecl
# Math: SM.6 (slide SM): IAU spin: r_J2000 = Rz(alpha + 90) Rx(90 - delta) Rz(W) r_body
def body_to_j2000(spin, jd, phase_offset_deg=0.0):
    """The rotation matrix from the body frame to J2000 (equatorial) at a time.

    spin: dict, the own format's spin
    jd: float, Julian date of the event minus the light time
    phase_offset_deg: float, deg added to the rotation angle (the phase envelope)
    Returns: (3, 3) float
    """
    phi = math.radians(phase_deg(spin, jd) + phase_offset_deg)
    if spin.get("kind") == "iau":
        ra, de = math.radians(float(spin["ra_deg"])), math.radians(float(spin["dec_deg"]))
        return _rz(ra + math.pi / 2.0) @ _rx(math.pi / 2.0 - de) @ _rz(phi)
    if spin.get("kind") == "locked":
        raise ValueError("a locked moon's rotation follows its orbit (locked_to_j2000)")
    lam, bet = math.radians(float(spin["lambda_deg"])), math.radians(float(spin["beta_deg"]))
    eps = math.radians(OBLIQUITY_J2000_ARCSEC / 3600.0)
    return _rx(eps) @ _rz(lam) @ _ry(math.pi / 2.0 - bet) @ _rz(phi)


# Math: SM.3 (slide SM): sigma_phi = 360 deg (t - t0) sigma_P / P^2 (t - t0 and P in hours)
def phase_sigma_deg(spin, jd):
    """The 1-sigma uncertainty of the rotation angle at a time from the period's uncertainty.

    spin: dict, the own format's spin
    jd: float, Julian date
    Returns: float (deg) or None when the source gives no period uncertainty
    """
    sp = spin.get("sigma_period_h")
    if sp is None:
        return None
    hours = (jd - float(spin.get("sigma_t0_jd") or spin["t0_jd"])) * 24.0    # from when the period was measured
    return abs(360.0 * hours * float(sp) / float(spin["period_h"]) ** 2)


def phase_lost(spin, jd):
    """True when the rotation phase is not known at the time (1 sigma beyond SHAPE_PHASE_LOST_DEG).

    spin: dict
    jd: float, Julian date
    Returns: bool (False when no uncertainty is given: not known to be lost)
    """
    s = phase_sigma_deg(spin, jd)
    return s is not None and s > SHAPE_PHASE_LOST_DEG


def scale_to_km(meta, V, F, r_km):
    """The factor turning the mesh into km: 1 for km models, else the event's size as the volume-equivalent radius.

    meta: dict, model.json
    V: (n, 3) float
    F: (m, 3) int
    r_km: float or None, the event's radius (km)
    Returns: (factor float, how str)
    """
    if meta.get("units") == "km":
        return 1.0, "model in km"
    if meta.get("d_km"):
        r_eq = (3.0 * abs(volume(V, F)) / (4.0 * math.pi)) ** (1.0 / 3.0)
        src = "DAMIT's" if meta.get("source") == "damit" else "the model's"
        return float(meta["d_km"]) / 2.0 / r_eq, f"scaled to {src} D {float(meta['d_km']):g} km"
    if not r_km:
        return 1.0, "no size"
    r_eq = (3.0 * abs(volume(V, F)) / (4.0 * math.pi)) ** (1.0 / 3.0)
    return float(r_km) / r_eq, f"scaled to the event's D {2 * float(r_km):.1f} km (volume-equivalent)"


# ------------------------------------------------------------------------------------------------- CLI
def main(argv=None):
    """CLI: pysyzygos shapes [status | add SOURCE | remove SOURCE | fetch NUMBER | recipes | discover URL |
    check FILE-OR-URL [--diameter KM]]."""
    import argparse
    import sys
    from pysyzygos.home import HOME
    ap = argparse.ArgumentParser(prog="pysyzygos shapes", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("action", nargs="?", default="status",
                    choices=("status", "add", "remove", "fetch", "recipes", "discover", "check"))
    ap.add_argument("name", nargs="?", help=f"source ({', '.join(SOURCES)}, or a recipe's key), asteroid number "
                                            "(fetch), address (discover) or file / address (check)")
    ap.add_argument("--diameter", type=float, help="check: the asteroid's diameter in km (for the unit guess)")
    a = ap.parse_args(argv)
    root = HOME
    from pysyzygos import shaperecipes as SR
    if a.action == "status":
        for _, _, text in status(root):
            print(text)
        return 0
    if a.action == "recipes":
        rec = SR.load(root, log=print)
        print(f"recipes in {SR.folder(root)} (and shipped): {len(rec)} usable"
              + "".join(f"\n  {k}: {r['title']} ({r['kind']}; {os.path.basename(r['_file'])})" for k, r in rec.items()))
        for d in SR.drafts(root):
            print(f"  draft (not used): {d}")
        return 0
    if a.action in ("discover", "check") and not a.name:
        ap.error("name an address (discover) or a file or address (check)")
    if a.action == "discover":
        try:
            res = SR.discover(a.name)
        except OSError as e:
            print(f"shapes: {a.name} not fetched: {e}", file=sys.stderr)
            return 1
        path = SR.save_draft(root, res)
        print(f"draft recipe: {path}\nRead it, fill in what it asks for and compare it with the source's documentation;"
              f" then rename it to {res['recipe']['key']}.json to see the source in the System tab.")
        return 0 if res["ok"] else 3
    if a.action == "check":
        try:
            data = open(a.name, "rb").read() if os.path.isfile(a.name) else _get(a.name)
        except (OSError, ValueError) as e:
            print(f"shapes: {a.name} not read: {e}", file=sys.stderr)
            return 1
        c = SR.check_file(data, os.path.basename(a.name), a.diameter / 2 if a.diameter else None)
        if not c["format"]:
            print(f"{a.name}: not readable as a mesh ({c['error']})")
            return 3
        k = c["check"]
        print(f"{a.name}: {c['format']}, {c['n_vertices']:,} vertices, {c['n_facets']:,} facets\n"
              f"  volume-equivalent diameter {2 * k['r_eq']:.4g} (file's unit), unit guess: {k['units']}\n"
              f"  closed: {'yes' if not k['open_edges'] else str(k['open_edges']) + ' open edges'}; "
              f"centered: {'yes' if k['center_off'] < 0.1 else 'off by %.2f radii' % k['center_off']}"
              + "".join(f"\n  problem: {x}" for x in k["problems"]) + "".join(f"\n  note: {x}" for x in k["notes"])
              + f"\n  {'passes the checks' if c['ok'] else 'fails the checks'}")
        return 0 if c["ok"] else 3
    if not a.name:
        ap.error("name a source (add/remove) or an asteroid number (fetch)")
    try:
        if a.action == "add":
            add(root, a.name)
        elif a.action == "remove":
            remove(root, a.name)
            print(f"shapes: {a.name} switched off, its models deleted")
        else:
            got = models_for(root, a.name)
            print(f"shapes: ({a.name}): {len(got)} model(s): "
                  + ", ".join(f"{m['source']} {m['model_id']}" for m, _, _ in got))
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 2
    except (OSError, ValueError) as e:
        print(f"shapes: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
