"""shapemodels.py - asteroid shape models (3D meshes with their spin) from published collections, kept in one own
format for the shape picture at an event (shapeview.py). Optional: each source is switched on in the System tab
(or `pysyzygos shapes add|remove|status|fetch`); nothing is downloaded otherwise.

Sources (private-docs/shape_model_sources.md lists all known ones and what answered on 2026-12-31):
  jpl_radar  JPL's radar models compiled by Lawrence & Benner (2020, PDS, doi 10.26033/xtkf-wz81): 11 near-Earth
             asteroids, km, spin state with its uncertainties; one 0.6 MB zip.
  damit      DAMIT (Durech et al., damit.cuni.cz, CC BY 4.0): ~38,000 lightcurve-inversion models of ~24,000
             asteroids; the list of asteroids (1.4 MB) when switched on, each asteroid's models fetched the first time
             its picture is asked for. Most are scaled to unit volume (drawn at the event's size); no period errors.

Own format: HOME/shapes/<source>/<model_id>/model.json + mesh.npz (vertices float32 (n, 3), facets int32 (m, 3),
counter-clockwise seen from outside). model.json: source, model_id, target (number as str), name, label (pole
solution, component), units 'km' | 'unit_volume', d_km (when the source gives one), spin {lambda_deg, beta_deg,
period_h, t0_jd, phi0_deg, sigma_lambda_deg, sigma_beta_deg, sigma_period_h (None when not given), time_scale},
convex, reference, licence, url, fetched, pysyzygos (the version that stored it); DAMIT models also version (the
model's release date), quality, d_sigma_km, refs (short citations).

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
from pysyzygos.constants import OBLIQUITY_J2000_ARCSEC, SHAPE_PHASE_LOST_DEG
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
}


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

    text: str
    Returns: (V (n, 3) float, F (m, 3) int, 0-based); raises ValueError without vertices or facets
    """
    v, f = [], []
    for line in text.splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "v" and len(p) >= 4:
            v.append([float(p[1]), float(p[2]), float(p[3])])
        elif p[0] == "f" and len(p) >= 4:
            idx = [int(x.split("/")[0]) for x in p[1:]]
            for k in range(1, len(idx) - 1):                     # polygons as fans of triangles
                f.append([idx[0], idx[k], idx[k + 1]])
    if not v or not f:
        raise ValueError("no vertices or facets")
    V, F = np.array(v, float), np.array(f, int)
    F = np.where(F < 0, F + len(V) + 1, F) - 1                   # negative indices count from the end
    if F.min() < 0 or F.max() >= len(V):
        raise ValueError("facet index out of range")
    return V, F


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
    for name in [STATE, DAMIT_LIST] + list(SOURCES):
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


def add(root, source, log=print):
    """Switch a source on: download what it needs now (JPL radar: all; DAMIT: the list).

    root: str, the data folder
    source: str
    log: callable(str)
    Returns: int, models (JPL radar) or asteroids (DAMIT) available
    """
    if source not in SOURCES:
        raise KeyError(f"unknown source {source!r} (known: {', '.join(SOURCES)})")
    n = install_jpl_radar(root, log=log) if source == "jpl_radar" else install_damit(root, log=log)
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
    days = jd - float(spin["t0_jd"])
    return (float(spin["phi0_deg"]) + 360.0 * days * 24.0 / float(spin["period_h"])
            + math.degrees(0.5 * float(spin.get("yorp_rad_d2") or 0.0) * days * days))


# Math: SM.2 (slide SM): r_ecl = Rz(lambda) Ry(90 - beta) Rz(phi) r_body; r_J2000 = Rx(eps) r_ecl
def body_to_j2000(spin, jd, phase_offset_deg=0.0):
    """The rotation matrix from the body frame to J2000 (equatorial) at a time.

    spin: dict, the own format's spin
    jd: float, Julian date of the event minus the light time
    phase_offset_deg: float, deg added to the rotation angle (the phase envelope)
    Returns: (3, 3) float
    """
    phi = math.radians(phase_deg(spin, jd) + phase_offset_deg)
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
    hours = (jd - float(spin["t0_jd"])) * 24.0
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
        return float(meta["d_km"]) / 2.0 / r_eq, f"scaled to DAMIT's D {float(meta['d_km']):g} km"
    if not r_km:
        return 1.0, "no size"
    r_eq = (3.0 * abs(volume(V, F)) / (4.0 * math.pi)) ** (1.0 / 3.0)
    return float(r_km) / r_eq, f"scaled to the event's D {2 * float(r_km):.1f} km (volume-equivalent)"


# ------------------------------------------------------------------------------------------------- CLI
def main(argv=None):
    """CLI: pysyzygos shapes [status | add SOURCE | remove SOURCE | fetch NUMBER]."""
    import argparse
    import sys
    from pysyzygos.home import HOME
    ap = argparse.ArgumentParser(prog="pysyzygos shapes", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("action", nargs="?", default="status", choices=("status", "add", "remove", "fetch"))
    ap.add_argument("name", nargs="?", help=f"source ({', '.join(SOURCES)}) or asteroid number (fetch)")
    a = ap.parse_args(argv)
    root = HOME
    if a.action == "status":
        for _, _, text in status(root):
            print(text)
        return 0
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
