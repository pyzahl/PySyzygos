"""shapeformats.py - the shape-model file formats PySyzygos reads, how it recognizes them, and the checks every
model passes before it is stored (shapemodels.save_model). A new source with a known format needs only a recipe
(shaperecipes.py); a new format needs one parser here (add it to PARSERS and to sniff()).

Formats (mesh: vertices (n, 3) float, triangles (m, 3) int 0-based):
  obj        Wavefront OBJ, also PDS radar 'v x y z' / 'f i j k' (DAMIT's shape.obj, JPL radar)
  tri        DAMIT's shape.txt and similar: a line 'nv nf', nv vertex lines, nf facet lines (1-based)
  vertfacet  bare tables: vertex lines (3 floats), then facet lines (3 ints), with or without a count line first,
             1- or 0-based (many PDS .tab shapes)
  ply        PLY, ASCII only (vertex x y z, face n i j k ...)
  icq        Gaskell's implicitly connected quadrilateral format (q, then 6 (q+1)^2 vertices; PDS spacecraft shapes)
Spin formats (shapemodels' own spin dict):
  damit      'lambda beta P' / 't0 phi0' (DAMIT's spin.txt)
  keyvalue   lines 'name = value' or 'name: value' (names: lambda beta period t0 phi0 and sigma_*; aliases below)
"""
import io
import math
import re
import zipfile

import numpy as np

MESH_EXT = (".obj", ".tri", ".txt", ".tab", ".ply", ".icq", ".shape", ".wf", ".plt", ".mod", ".vert")
MAX_BYTES = 200 * 1024 * 1024            # a mesh file larger than this is refused (memory)
MAX_FACETS = 3_000_000
KEEP_FACETS = 20_000                     # larger meshes are thinned for the picture (shapeview draws every facet)


def _text(data):
    """Bytes or str as str.

    data: bytes or str
    Returns: str
    """
    if isinstance(data, bytes):
        if len(data) > MAX_BYTES:
            raise ValueError(f"file too large ({len(data) / 1e6:.0f} MB)")
        return data.decode("utf-8", "replace")
    return data


def _finish(v, f, one_based=True):
    """Arrays from lists, index base removed, checked.

    v: list of (x, y, z)
    f: list of (i, j, k)
    one_based: bool
    Returns: (V, F); raises ValueError
    """
    if not v or not f:
        raise ValueError("no vertices or facets")
    if len(f) > MAX_FACETS:
        raise ValueError(f"{len(f):,} facets: too many")
    V, F = np.asarray(v, float), np.asarray(f, int)
    if one_based:
        F = np.where(F < 0, F + len(V) + 1, F) - 1
    if F.min() < 0 or F.max() >= len(V):
        raise ValueError("facet index out of range")
    if not np.all(np.isfinite(V)):
        raise ValueError("vertex coordinates not finite")
    return V, F


def read_obj(data):
    """Wavefront OBJ (or the PDS radar 'v x y z' / 'f i j k' tables); polygons as fans of triangles.

    data: bytes or str
    Returns: (V (n, 3) float, F (m, 3) int, 0-based); raises ValueError without vertices or facets
    """
    v, f = [], []
    for line in _text(data).splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "v" and len(p) >= 4:
            v.append([float(p[1]), float(p[2]), float(p[3])])
        elif p[0] == "f" and len(p) >= 4:
            idx = [int(x.split("/")[0]) for x in p[1:]]
            for k in range(1, len(idx) - 1):
                f.append([idx[0], idx[k], idx[k + 1]])
    return _finish(v, f)


def read_tri(data):
    """'nv nf' first, then nv vertex lines and nf facet lines (1-based): DAMIT's shape.txt and similar.

    data: bytes or str
    Returns: (V, F); raises ValueError
    """
    rows = [ln.split() for ln in _text(data).splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    nv, nf = int(rows[0][0]), int(rows[0][1])
    if len(rows) < 1 + nv + nf:
        raise ValueError("fewer lines than the counts say")
    v = [[float(x) for x in r[:3]] for r in rows[1:1 + nv]]
    f = [[int(float(x)) for x in r[:3]] for r in rows[1 + nv:1 + nv + nf]]
    return _finish(v, f, one_based=min(min(r) for r in f) >= 1)


def read_vertfacet(data):
    """Bare tables: vertex lines of 3 floats, then facet lines of 3 integers (a count line first is skipped; facets
    are read as 1-based when none is 0). A leading index column (4 numbers per line) is dropped.

    data: bytes or str
    Returns: (V, F); raises ValueError
    """
    v, f = [], []
    for ln in _text(data).splitlines():
        p = ln.replace(",", " ").split()
        if not p or p[0].startswith(("#", "/")):
            continue
        if len(p) == 4 and re.fullmatch(r"[+-]?\d+", p[0]):           # index column
            p = p[1:]
        if len(p) != 3:
            continue
        if all(re.fullmatch(r"[+-]?\d+", x) for x in p):
            if not v:
                continue                                          # a count line before the vertices
            f.append([int(x) for x in p])
        else:
            if f:
                raise ValueError("vertex after facets")
            v.append([float(x) for x in p])
    if f and len(f) == 1 and f[0][0] == len(v):
        raise ValueError("no facets")
    return _finish(v, f, one_based=bool(f) and min(min(r) for r in f) >= 1)


def read_ply(data):
    """PLY, ASCII: 'element vertex n' (x y z first), 'element face m' (n i j k ...).

    data: bytes or str
    Returns: (V, F); raises ValueError (binary PLY too)
    """
    lines = _text(data).splitlines()
    if not lines or lines[0].strip() != "ply":
        raise ValueError("not PLY")
    nv = nf = 0
    i = 1
    while i < len(lines) and lines[i].strip() != "end_header":
        p = lines[i].split()
        if p[:1] == ["format"] and p[1] != "ascii":
            raise ValueError("binary PLY is not read")
        if p[:2] == ["element", "vertex"]:
            nv = int(p[2])
        elif p[:2] == ["element", "face"]:
            nf = int(p[2])
        i += 1
    body = [ln.split() for ln in lines[i + 1:] if ln.strip()]
    v = [[float(x) for x in r[:3]] for r in body[:nv]]
    f = []
    for r in body[nv:nv + nf]:
        n = int(r[0])
        idx = [int(x) for x in r[1:1 + n]]
        for k in range(1, n - 1):
            f.append([idx[0], idx[k], idx[k + 1]])
    return _finish(v, f, one_based=False)


def read_icq(data):
    """Gaskell's ICQ: q, then 6 faces of (q+1)^2 vertices (x y z, faces of a cube's net); shared edge vertices merged.

    data: bytes or str
    Returns: (V, F); raises ValueError
    """
    rows = [ln.split() for ln in _text(data).splitlines() if ln.strip()]
    q = int(rows[0][0])
    n = q + 1
    if len(rows) < 1 + 6 * n * n:
        raise ValueError("fewer vertices than 6 (q+1)^2")
    P = np.array([[float(x) for x in r[:3]] for r in rows[1:1 + 6 * n * n]])
    key = np.round(P / max(np.abs(P).max(), 1e-12), 9)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    V = np.zeros((len(uniq), 3))
    V[inv] = P
    f = []
    for face in range(6):
        base = face * n * n
        tri = []
        for j in range(q):
            for i in range(q):
                a, b = base + j * n + i, base + j * n + i + 1
                c, d = base + (j + 1) * n + i, base + (j + 1) * n + i + 1
                tri += [[inv[a], inv[b], inv[d]], [inv[a], inv[d], inv[c]]]
        T = np.asarray(tri, int)                                  # each face outward on its own (the layouts'
        x, y, z = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]              # handedness differs between files)
        if np.einsum("ij,ij->i", x, np.cross(y, z)).sum() < 0:
            T = T[:, ::-1]
        f += T.tolist()
    F = np.asarray(f, int)
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]   # cube corners collapse
    return _finish(V.tolist(), F.tolist(), one_based=False)


PARSERS = dict(obj=read_obj, tri=read_tri, vertfacet=read_vertfacet, ply=read_ply, icq=read_icq)


def sniff(data, name=""):
    """The format of a mesh file, from its content (the name only breaks ties).

    data: bytes or str
    name: str, the file name ('' unknown)
    Returns: str (a PARSERS key) or '' when it is none of them
    """
    t = _text(data)[:20000]
    lines = [ln.split() for ln in t.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        return ""
    if lines[0] == ["ply"]:
        return "ply"
    heads = {ln[0] for ln in lines[:200]}
    if "v" in heads and ("f" in heads or len(lines) >= 200):
        return "obj"

    def ints(r):
        return all(re.fullmatch(r"[+-]?\d+", x) for x in r)
    if len(lines[0]) == 1 and ints(lines[0]) and len(lines) > 1 and len(lines[1]) >= 3 and not ints(lines[1][:3]):
        return "icq"
    if len(lines[0]) == 2 and ints(lines[0]):
        return "tri"
    if len(lines[0]) in (3, 4) and not ints(lines[0][-3:]):
        return "vertfacet"
    if len(lines[0]) in (2, 3) and ints(lines[0]) and len(lines) > 1 and not ints(lines[1][-3:]):
        return "vertfacet"                                          # a count line first
    if name.lower().endswith(".obj"):
        return "obj"
    return ""


def read_mesh(data, fmt="auto", name=""):
    """A mesh in any known format.

    data: bytes or str
    fmt: str, a PARSERS key or 'auto' (sniff)
    name: str, the file name (for sniff)
    Returns: (V, F, fmt str); raises ValueError when unknown or broken
    """
    if fmt in ("", "auto", None):
        fmt = sniff(data, name)
        if not fmt:
            raise ValueError(f"unknown mesh format{' (' + name + ')' if name else ''}")
    if fmt not in PARSERS:
        raise ValueError(f"unknown mesh format {fmt!r} (known: {', '.join(PARSERS)})")
    V, F = PARSERS[fmt](data)
    return V, F, fmt


def zip_members(data, pattern=r".*"):
    """The files of a zip archive whose names match a pattern.

    data: bytes, the archive
    pattern: str, a regular expression on the member's name (search)
    Returns: list of (name str, bytes)
    """
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return [(n, z.read(n)) for n in z.namelist() if not n.endswith("/") and re.search(pattern, n)]


# ------------------------------------------------------------------------------------------------- spin
SPIN_ALIASES = dict(lambda_deg=("lambda", "lam", "lambda_deg", "pole_lambda", "l"),
                    beta_deg=("beta", "bet", "beta_deg", "pole_beta", "b"),
                    period_h=("period", "p", "period_h", "per", "rotation_period"),
                    t0_jd=("t0", "jd0", "epoch", "t0_jd"),
                    phi0_deg=("phi0", "phase0", "phi0_deg", "w0"),
                    sigma_lambda_deg=("sigma_lambda", "dlambda", "lambda_err"),
                    sigma_beta_deg=("sigma_beta", "dbeta", "beta_err"),
                    sigma_period_h=("sigma_period", "dperiod", "period_err"))


def spin_damit(data):
    """DAMIT's spin.txt: 'lambda beta P' / 't0 phi0 [YORP]'.

    data: bytes or str
    Returns: dict (the own spin)
    """
    lines = [x.split() for x in _text(data).strip().splitlines() if x.strip()]
    lam, bet, per = (float(x) for x in lines[0][:3])
    t0, phi0 = float(lines[1][0]), float(lines[1][1])
    yorp = float(lines[1][2]) if len(lines[1]) > 2 else 0.0
    return dict(lambda_deg=lam, beta_deg=bet, period_h=per, t0_jd=t0, phi0_deg=phi0, yorp_rad_d2=yorp,
                sigma_lambda_deg=None, sigma_beta_deg=None, sigma_period_h=None, time_scale="JD (DAMIT)")


def spin_fields(values, time_scale="JD"):
    """The own spin from named values (any alias of SPIN_ALIASES, case ignored).

    values: dict {name: number or str}
    time_scale: str
    Returns: dict; raises ValueError when lambda, beta, period, t0 or phi0 is missing
    """
    low = {str(k).strip().lower(): v for k, v in values.items()}
    out = {}
    for key, names in SPIN_ALIASES.items():
        for n in names:
            if n in low and str(low[n]).strip() not in ("", "-", "nan", "None"):
                out[key] = float(low[n])
                break
    missing = [k for k in ("lambda_deg", "beta_deg", "period_h", "t0_jd") if k not in out]
    if missing:
        raise ValueError("spin without " + ", ".join(m.split("_")[0] for m in missing))
    out.setdefault("phi0_deg", 0.0)
    for k in ("sigma_lambda_deg", "sigma_beta_deg", "sigma_period_h"):
        out.setdefault(k, None)
    out["time_scale"] = time_scale
    return out


def spin_keyvalue(data):
    """Lines 'name = value' or 'name: value' (see spin_fields).

    data: bytes or str
    Returns: dict (the own spin); raises ValueError
    """
    vals = {}
    for ln in _text(data).splitlines():
        m = re.match(r"\s*([A-Za-z_][\w]*)\s*[:=]\s*([-+0-9.eE]+)", ln)
        if m:
            vals[m.group(1)] = m.group(2)
    return spin_fields(vals)


SPIN_PARSERS = dict(damit=spin_damit, keyvalue=spin_keyvalue)


# ------------------------------------------------------------------------------------------------- checks
def open_edges(F):
    """Edges used by one facet only (a closed surface has none).

    F: (m, 3) int
    Returns: int
    """
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    _, counts = np.unique(e, axis=0, return_counts=True)
    return int((counts == 1).sum())


def check_mesh(V, F, r_km=None):
    """The checks a model passes before it is stored, and a guess of its unit.

    V: (n, 3) float, vertices
    F: (m, 3) int, 0-based facets
    r_km: float or None, the asteroid's radius from elsewhere (SBDB, occultations) for the unit guess
    Returns: dict(ok bool, problems list of str, notes list of str, volume float (outward), r_eq float (in the
        mesh's unit), units 'km' | 'm' | 'unit_volume', open_edges int, flipped bool, center_off float (centroid
        offset / r_eq))
    """
    problems, notes = [], []
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    vol = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
    flipped = vol < 0
    vol = abs(vol)
    if vol <= 0:
        problems.append("zero volume")
        return dict(ok=False, problems=problems, notes=notes, volume=0.0, r_eq=0.0, units="km", open_edges=0,
                    flipped=False, center_off=0.0)
    r_eq = (3 * vol / (4 * math.pi)) ** (1 / 3)
    oe = open_edges(F)
    if oe:
        (notes if oe < 0.001 * len(F) else problems).append(f"{oe} open edge(s): the surface is not closed")
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    if (area <= 1e-12 * r_eq ** 2).sum() > 0.01 * len(F):
        problems.append("many degenerate facets")
    cen = V.mean(axis=0)
    off = float(np.linalg.norm(cen) / r_eq)
    if off > 0.5:
        problems.append(f"not centered: the vertices' mean is {off:.1f} radii from the origin")
    if flipped:
        notes.append("facets turned inward in the file (turned outward)")
    if r_km:
        ratio = r_eq / r_km
        units = "km" if 0.2 < ratio < 5 else "m" if 200 < ratio < 5000 else "unit_volume" \
            if abs(vol - 1) < 0.5 or 0.3 < r_eq < 1.5 else "km"
        if units == "km" and not 0.2 < ratio < 5:
            notes.append(f"size {2 * r_eq:.3g} km, the asteroid's {2 * r_km:.3g} km: unit unclear, taken as km")
    else:
        units = "unit_volume" if abs(vol - 1) < 0.5 else "m" if r_eq > 2000 else "km"
    if len(F) > KEEP_FACETS:
        notes.append(f"{len(F):,} facets (thinned to about {KEEP_FACETS:,} for the picture)")
    return dict(ok=not problems, problems=problems, notes=notes, volume=vol, r_eq=r_eq, units=units, open_edges=oe,
                flipped=flipped, center_off=off)


def thin(V, F, keep=KEEP_FACETS):
    """A large mesh with about keep facets, by clustering vertices on a grid (the outline stays within a cell).

    V: (n, 3) float
    F: (m, 3) int
    keep: int, facets wanted (about)
    Returns: (V, F) (unchanged when small enough)
    """
    if len(F) <= keep:
        return V, F
    span = float(np.ptp(V, axis=0).max()) or 1.0
    cells = max(8, int(math.sqrt(keep / 2.0) * 0.9))
    for _ in range(12):
        key = np.floor((V - V.min(axis=0)) / (span / cells)).astype(np.int64)
        _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
        inv = inv.reshape(-1)
        nf = inv[F]
        nf = nf[(nf[:, 0] != nf[:, 1]) & (nf[:, 1] != nf[:, 2]) & (nf[:, 0] != nf[:, 2])]
        nf = np.unique(nf, axis=0)
        if len(nf) <= keep * 1.2 or cells <= 8:
            sums = np.zeros((cnt.size, 3))
            np.add.at(sums, inv, V)
            return sums / cnt[:, None], nf
        cells = int(cells * 0.85)
    return V, F
