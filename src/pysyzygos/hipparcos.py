"""Hipparcos stars for the brightest stars, which Gaia misses or measures poorly (Aldebaran, Spica, Antares, Regulus,
Pollux are not in Gaia DR3 at all; many stars brighter than G ~ 5 are 2-parameter solutions there).

Data: Hipparcos, the new reduction (van Leeuwen 2007, VizieR I/311/hip2: ICRS position at J1991.25, parallax, proper
motion, errors, Hp) joined with V, V-I and the HD number of the original catalog (ESA 1997, I/239/hip_main). One
download of ~118,000 stars into <data folder>/hipparcos/ (hip2.npy + hip2.json).

G for a star Gaia does not have: g_from_v(V, V-I), a polynomial fitted to the Hipparcos stars with a Gaia DR3
counterpart (FIT_* below).

Used by the Moon search (lunar.py): `near_path` selects the stars near the Moon's path, `frame` gives them in the
column layout of the Gaia rows (source_id = -HIP, star_kind KIND_HIP, epoch EPOCH_JYEAR), `propagate` moves them to
a date, `sigma_mas` is their position error then.

CLI:  pysyzygos hipparcos status|add|remove
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.parse

import numpy as np

from pysyzygos import urls as U
from pysyzygos.version import __version__

DIR = "hipparcos"                    # in the data folder
FILE, META = "hip2.npy", "hip2.json"
from pysyzygos.constants import HIPPARCOS_EPOCH as EPOCH_JYEAR   # (constants.py)
KIND_HIP = 6                         # star_kind of a Hipparcos star (Gaia's kinds are 0..5)
FORMAT = 1
DTYPE = np.dtype([("hip", "<i4"), ("ra", "<f8"), ("dec", "<f8"), ("plx", "<f4"), ("pmra", "<f4"), ("pmdec", "<f4"),
                  ("e_ra", "<f4"), ("e_dec", "<f4"), ("e_plx", "<f4"), ("e_pmra", "<f4"), ("e_pmdec", "<f4"),
                  ("hp", "<f4"), ("vmag", "<f4"), ("vi", "<f4"), ("g", "<f4"), ("hd", "<i4")])
HIP2_COLS = "HIP,RArad,DErad,Plx,pmRA,pmDE,e_RArad,e_DErad,e_Plx,e_pmRA,e_pmDE,Hpmag,V-I"
MAIN_COLS = "HIP,Vmag,V-I,HD"

# G - V as a polynomial in V-I (highest power first, numpy.polyval), fitted 2026-12-07 to Hipparcos stars with a
# Gaia DR3 match (fit_g_minus_v: 87,868 of 90,141 kind-0 stars with G > 4 in gaia_dr3_g16's xref, 3-sigma clipped,
# RMS 0.051 mag); valid for -0.4 < V-I < 3.5, clipped outside.
FIT_G_MINUS_V = [0.05101, -0.31583, 0.00353, -0.01828]
FIT_VI_RANGE = (-0.4, 3.5)


def folder(home="."):
    return os.path.join(home, DIR)


def installed(home="."):
    return os.path.isfile(os.path.join(folder(home), FILE)) and os.path.isfile(os.path.join(folder(home), META))


# ----------------------------------------------------------------------------------------------- download
def _query(source, cols, timeout=300):
    from pysyzygos import net
    q = urllib.parse.urlencode({"-source": source, "-out": cols, "-out.max": "unlimited", "-oc.form": "dec"})
    return net.read_first([U.URL_VIZIER_ASU] + U.URL_VIZIER_ASU_MIRRORS, q, timeout=timeout, ok=net.asu_ok)


def _table(text):
    """Rows (list of lists of str) and header of a VizieR ASU TSV answer (comments, units and dashes skipped)."""
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    head = lines[0].split("\t")
    return head, [l.split("\t") for l in lines[3:]]     # header, units, dashes, then the data


def _num(s, default=np.nan):
    s = s.strip()
    try:
        return float(s) if s else default
    except ValueError:
        return default


def parse(hip2_text, main_text):
    """The DTYPE array of both answers joined by HIP (stars without a hip2 position left out)."""
    h2, rows2 = _table(hip2_text)
    hm, rowsm = _table(main_text)
    main = {}
    for r in rowsm:
        d = dict(zip(hm, r))
        main[int(d["HIP"])] = (_num(d.get("Vmag", "")), _num(d.get("V-I", "")), int(_num(d.get("HD", ""), 0)))
    out = []
    for r in rows2:
        d = dict(zip(h2, r))
        ra, dec = _num(d["RArad"]), _num(d["DErad"])
        if not (np.isfinite(ra) and np.isfinite(dec)):
            continue
        hip = int(d["HIP"])
        v, vi, hd = main.get(hip, (np.nan, np.nan, 0))
        vi2 = _num(d.get("V-I", ""))
        out.append((hip, ra, dec, _num(d["Plx"], 0.0), _num(d["pmRA"], 0.0), _num(d["pmDE"], 0.0),
                    _num(d["e_RArad"]), _num(d["e_DErad"]), _num(d["e_Plx"]), _num(d["e_pmRA"]), _num(d["e_pmDE"]),
                    _num(d["Hpmag"]), v, vi2 if np.isfinite(vi2) else vi, np.nan, hd))
    a = np.array(out, DTYPE)
    a["g"] = g_estimate(a)
    return a


# Math: HS.3 (slide HS): Gaia G from V and V-I.
def g_estimate(a):
    """Gaia G of the stars: V + (G - V)(V-I) with the fitted polynomial; without V: Hp (G ~ Hp within ~0.2 mag)."""
    v, vi = a["vmag"].astype(float), a["vi"].astype(float)
    if FIT_G_MINUS_V is None:
        return np.where(np.isfinite(v), v, a["hp"]).astype(np.float32)
    x = np.clip(np.nan_to_num(vi, nan=0.7), *FIT_VI_RANGE)
    g = v + np.polyval(FIT_G_MINUS_V, x)
    return np.where(np.isfinite(g), g, a["hp"]).astype(np.float32)


def build(home=".", log=print):
    """Download both tables, join, save (atomically)."""
    t0 = time.time()
    log("Hipparcos: downloading I/311/hip2 (positions, motions) from VizieR ...")
    hip2 = _query("I/311/hip2", HIP2_COLS)
    log("Hipparcos: downloading I/239/hip_main (V, V-I, HD) ...")
    main = _query("I/239/hip_main", MAIN_COLS)
    a = parse(hip2, main)
    d = folder(home)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, FILE + ".tmp.npy")
    np.save(tmp, a)
    os.replace(tmp, os.path.join(d, FILE))
    meta = dict(format=FORMAT, n=int(len(a)), built=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                version=__version__, epoch=EPOCH_JYEAR, sources=["VizieR I/311/hip2", "VizieR I/239/hip_main"],
                g_fit=FIT_G_MINUS_V is not None)
    with open(os.path.join(d, META + ".tmp"), "w") as f:
        json.dump(meta, f, indent=1)
    os.replace(os.path.join(d, META + ".tmp"), os.path.join(d, META))
    log(f"Hipparcos: {len(a)} stars in {d} ({time.time() - t0:.0f} s)")
    return a


def remove(home="."):
    for f in (FILE, META):
        p = os.path.join(folder(home), f)
        if os.path.exists(p):
            os.remove(p)


_CACHE = {}


def load(home="."):
    """The DTYPE array (None when not installed); G recomputed with this version's fit."""
    p = os.path.join(folder(home), FILE)
    if not os.path.isfile(p):
        return None
    key = (p, os.path.getmtime(p))
    if key not in _CACHE:
        a = np.load(p)
        a["g"] = g_estimate(a)
        _CACHE.clear()
        _CACHE[key] = a
    return _CACHE[key]


# ----------------------------------------------------------------------------------------------- use
def unit(ra_deg, dec_deg):
    ra, dec = np.radians(np.asarray(ra_deg, float)), np.radians(np.asarray(dec_deg, float))
    return np.stack((np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)), axis=-1)


def linear(a, jyear):
    """(ra, dec) in deg at jyear by the proper motion only (for selections; propagate() is the exact one)."""
    dt = jyear - EPOCH_JYEAR
    dec = a["dec"] + a["pmdec"] * dt / 3.6e6
    ra = a["ra"] + a["pmra"] * dt / 3.6e6 / np.maximum(np.cos(np.radians(a["dec"])), 1e-6)
    return ra % 360.0, dec


def near_path(a, U_path, w_deg, gmax, jyear):
    """Rows of a within w_deg of the path U_path (unit vectors, (T,3)) at jyear, G <= gmax."""
    a = a[a["g"] <= gmax]
    if not len(a) or not len(U_path):
        return a[:0]
    from scipy.spatial import cKDTree
    S = unit(*linear(a, jyear))
    # every point of the path (a year: ~50,000; neighbours ~0.1 deg apart, w covers the gaps) against a tree of stars
    near = cKDTree(S).query_ball_point(np.asarray(U_path, float), 2.0 * math.sin(math.radians(w_deg) / 2.0))
    keep = np.zeros(len(a), bool)
    for ix in near:
        keep[ix] = True
    return a[keep]


def frame(rows):
    """DataFrame of Hipparcos rows in the Gaia rows' layout (+ epoch_jyear, hip, star_source, pos_err, pm_err)."""
    import pandas as pd
    return pd.DataFrame(dict(source_id=-rows["hip"].astype(np.int64), ra=rows["ra"], dec=rows["dec"],
                             parallax=rows["plx"].astype(float), pmra=rows["pmra"].astype(float),
                             pmdec=rows["pmdec"].astype(float), phot_g_mean_mag=rows["g"].astype(float),
                             star_kind=KIND_HIP, ruwe=np.nan,
                             pos_err=np.fmax(rows["e_ra"], rows["e_dec"]).astype(float),
                             pm_err=np.fmax(rows["e_pmra"], rows["e_pmdec"]).astype(float),
                             epoch_jyear=EPOCH_JYEAR, hip=rows["hip"].astype(np.int64), hd=rows["hd"].astype(np.int64),
                             vmag=rows["vmag"].astype(float), vi=rows["vi"].astype(float),
                             star_source="Hipparcos-2"))


# Math: HS.1 (slide HS): the position error at the date.
def sigma_mas(pos_err, pm_err, jyear):
    """1-sigma position error (mas, per axis) at jyear."""
    t = abs(jyear - EPOCH_JYEAR)
    return float(np.hypot(np.nan_to_num(pos_err, nan=1.0), np.nan_to_num(pm_err, nan=1.0) * t))


def propagate(ra, dec, plx, pmra, pmdec, utc, epoch_jyear=EPOCH_JYEAR):
    """(ra, dec) in deg at utc, astropy space motion from epoch_jyear (TT); parallax <= 0 taken as 0.01 mas."""
    import astropy.units as u
    from astropy.coordinates import SkyCoord
    from astropy.time import Time
    sc = SkyCoord(ra=ra * u.deg, dec=dec * u.deg, distance=(1000.0 / max(float(plx), 0.01)) * u.pc,
                  pm_ra_cosdec=pmra * u.mas / u.yr, pm_dec=pmdec * u.mas / u.yr, radial_velocity=0.0 * u.km / u.s,
                  obstime=Time(epoch_jyear, format="jyear", scale="tt"), frame="icrs")
    new = sc.apply_space_motion(new_obstime=Time(utc, scale="utc"))
    return float(new.ra.deg), float(new.dec.deg)


# ----------------------------------------------------------------------------------------------- G fit
def fit_g_minus_v(a, cat, deg=3, log=print):
    """Fit G - V = poly(V-I) on the Hipparcos stars whose Gaia counterpart is in the catalog's xref (kind 0, G > 4:
    good photometry). Returns the coefficients (numpy.polyfit order) and the RMS."""
    if cat.xref is None:
        raise SystemExit("the catalog has no xref part (HIP numbers): pysyzygos catalog add xref")
    hip = np.asarray(cat.xref["hip"])
    rows = np.flatnonzero(hip > 0)
    from pysyzygos.starcat import _mag, kind_of
    core = np.asarray(cat.core[rows][["g", "flags"]])
    g, k, h = _mag(core["g"]), kind_of(core["flags"]), hip[rows]
    by = {int(x): i for i, x in enumerate(a["hip"])}
    idx = np.array([by.get(int(x), -1) for x in h])
    ok = (idx >= 0) & (k == 0) & (g > 4.0)
    idx, g = idx[ok], g[ok]
    v, vi = a["vmag"][idx].astype(float), a["vi"][idx].astype(float)
    m = np.isfinite(v) & np.isfinite(vi) & (vi > FIT_VI_RANGE[0]) & (vi < FIT_VI_RANGE[1])
    y, x = g[m] - v[m], vi[m]
    c = np.polyfit(x, y, deg)
    for _ in range(3):                                     # clip 3-sigma outliers (variables, blends) and refit
        r = y - np.polyval(c, x)
        s = np.std(r)
        keep = np.abs(r) < 3 * s
        c = np.polyfit(x[keep], y[keep], deg)
    r = y[keep] - np.polyval(c, x[keep])
    log(f"G - V fit on {keep.sum()} of {len(x)} stars: coefficients {np.round(c, 5).tolist()}, RMS {np.std(r):.3f} mag")
    return c, float(np.std(r))


# ----------------------------------------------------------------------------------------------- CLI
def status(home="."):
    if not installed(home):
        return "Hipparcos stars: not installed (pysyzygos hipparcos add)"
    m = json.load(open(os.path.join(folder(home), META)))
    return f"Hipparcos stars: {m['n']} (built {m['built']}, epoch J{m['epoch']}, {folder(home)})"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pysyzygos hipparcos", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("action", choices=["status", "add", "remove", "fit"], nargs="?", default="status")
    a = ap.parse_args(argv)
    if a.action == "add":
        build(".")
    elif a.action == "remove":
        remove(".")
    elif a.action == "fit":                                # developer: refit G - V on the local catalog's xref
        from pysyzygos import config as C
        from pysyzygos.starcat import StarCatalog
        fit_g_minus_v(load("."), StarCatalog(C.gaia_local_dir))
    print(status("."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
