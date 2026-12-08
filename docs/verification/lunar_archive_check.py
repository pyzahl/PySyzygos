"""Lunar occultations: our geometry against observed timings of the Lunar Occultation Archive (Herald & Gault, IOTA;
VizieR VI/132C, reduced by Occult with DE440, Gaia EDR3 and LOLA limb heights).

At each observed time (video with time insertion, GPS time, certain, not a graze, single star, star position from Gaia
EDR3) the star's height above the 1737.4 km sphere from lunar.py is compared with the archive's O-C + LimbH (Occult:
the star's height above the LOLA limb, plus that limb's height). Stars by their XZ80Q number (VizieR I/291) matched to
the local Gaia catalog within 3" and 1.5 mag.

Prints: the difference in arcsec and km (median, MAD, spread), by position-angle quadrant and Moon altitude, and the
observed limb's height above the sphere (the MEAN_LIMB_KM of lunar.py).

First run 2026-12-07 (Obs > 2016-01-01, 400 records asked, 377 compared, one bad record left out): difference
0.771 km median (a constant: Occult's reference radius ~1738.17 km against LOLA's 1737.4), MAD 0.012 km, no trend
with PA or altitude; the observed limb 1.445 km (median) above the sphere, spread 1.31 km.

Run from the data folder (kernels, catalog, config):
    python docs/verification/lunar_archive_check.py [--n 400] [--since 2016-01-01] [--out DIR]
Observer names are not printed or stored (the CSV keeps time, star, site datum codes and the numbers).
"""
import argparse
import json
import math
import os
import sys
import urllib.parse
import warnings

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))

import numpy as np                                         # noqa: E402
import pandas as pd                                        # noqa: E402

ARC = 206264.806


def query(params, timeout=300):
    from pysyzygos import net, urls as U
    t = net.read_first([U.URL_VIZIER_ASU] + U.URL_VIZIER_ASU_MIRRORS, urllib.parse.urlencode(params),
                       ok=net.asu_ok, timeout=timeout)
    lines = [l for l in t.splitlines() if l.strip() and not l.startswith("#")]
    head = lines[0].split("\t")
    return [dict(zip(head, [x.strip() for x in l.split("\t")])) for l in lines[3:]]


def dms(s):
    """'+12 34 56.7' or '12.5' -> degrees (hours stay hours: the caller multiplies RA by 15)."""
    s = s.strip()
    if len(s.split()) == 1:
        return float(s)
    sign = -1.0 if s.startswith("-") else 1.0
    d, m, x = (float(v) for v in s.lstrip("+-").split())
    return sign * (d + m / 60.0 + x / 3600.0)


def archive_rows(n, since, cache):
    if os.path.exists(cache):
        return json.load(open(cache))
    cols = ("Obs,CatID,CatNum,WDS,Phen,Limb,Graze,Meth1,Time,Cert,Valid,DupErr,Double,Long,Lat,HDatum,Alt,VDatum,"
            "LimbH,OC,PA,dOC,Scale,RefCat")
    rows = query({"-source": "VI/132C", "-out": cols, "-out.max": str(n), "Obs": f">{since}", "Meth1": "G",
                  "Time": "G", "CatID": "X", "Cert": "1", "Phen": "D"})
    json.dump(rows, open(cache, "w"))
    return rows


def xz_positions(numbers):
    out = {}
    for i in range(0, len(numbers), 200):
        for s in query({"-source": "I/291/xz80q", "-out": "XZ,Vmag,RAICRS,DEICRS,pmRA,pmDE,Epoch",
                        "-out.max": "unlimited", "XZ": ",".join(numbers[i:i + 200])}):
            if s.get("RAICRS", "").strip():
                out[s["XZ"]] = s
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--since", default="2016-01-01")
    ap.add_argument("--out", default="lunar_archive_check")
    a = ap.parse_args(argv)
    import erfa
    warnings.filterwarnings("ignore", category=erfa.ErfaWarning)
    import spiceypy as spice
    from pysyzygos import astrometry, config as C, corridor, geoid, lunar, screen
    from pysyzygos.starcat import StarCatalog
    os.makedirs(a.out, exist_ok=True)
    rows = archive_rows(a.n, a.since, os.path.join(a.out, f"archive_{a.since}_{a.n}.json"))
    rows = [r for r in rows if not (r["Graze"] or r["Valid"] or r["DupErr"] or r["Double"] or r["WDS"])
            and r["RefCat"] == "EDR3"]
    stars = xz_positions(sorted({r["CatNum"] for r in rows}))
    screen.load_kernels(spice, ".")
    cat = StarCatalog(C.gaia_local_dir)
    from pysyzygos import limb
    LH = None
    if limb.installed("."):                              # our LOLA limb heights at the same contacts
        limb.load_kernels(spice, ".")
        LH = limb.heights(".")
    out = []
    for r in rows:
        s = stars.get(r["CatNum"])
        if not s:
            continue
        ra, dec = 15.0 * dms(s["RAICRS"]) if len(s["RAICRS"].split()) > 1 else float(s["RAICRS"]), dms(s["DEICRS"])
        pmra = float(s["pmRA"] or 0) * 150.0 * math.cos(math.radians(dec))      # s/cy -> mas/yr (x cos dec)
        pmde = float(s["pmDE"] or 0) * 10.0                                      # "/cy -> mas/yr
        dt = float(corridor.GAIA_EPOCH_YEAR) - float(s["Epoch"] or 2000.0)
        df = cat.cone(ra + pmra * dt / 3.6e6 / math.cos(math.radians(dec)), dec + pmde * dt / 3.6e6, 3.0 / 3600.0)
        if len(df):
            df = df.assign(dg=(df["phot_g_mean_mag"] - float(s["Vmag"] or 99)).abs()).sort_values("dg")
            df = df[df["dg"] < 1.5]
        if not len(df):
            continue
        row = df.iloc[[0]].copy()
        row["epoch_jyear"], row["star_source"] = float(corridor.GAIA_EPOCH_YEAR), lunar.GAIA_SOURCE
        lon, lat = dms(r["Long"]), dms(r["Lat"])
        h = float(r["Alt"] or 0.0) + (geoid.height(lat, lon) if r["VDatum"] == "M" else 0.0)
        obs = lunar.SiteObserver(spice, lat, lon, h)
        et = spice.str2et(r["Obs"].replace("T", " ") + " UTC")
        sra, sdec = lunar.place(row, r["Obs"])
        sdir, _ = astrometry.corrected_star_dir(spice, corridor._unit(sra, sdec),
                                                float(row["parallax"].fillna(0).iloc[0]), et, lunar.MOON)
        M = obs.target(lunar.MOON, et)
        dist = float(np.linalg.norm(M))
        ours = (np.linalg.norm(lunar.limb_offset(M, sdir)) - lunar.MOON_RADIUS_KM) / dist * ARC
        our_limb = None
        if LH is not None:                               # the limb height at the star's position angle
            off = -lunar.limb_offset(M, sdir)            # centre -> star, perpendicular to the ray
            n_, e_ = limb.sky_axes(sdir)
            pa = math.degrees(math.atan2(float(off @ e_), float(off @ n_)))
            our_limb = float(limb.limb_height(LH, limb.orientation(spice, obs, et), sdir, pa)[0]) / dist * ARC
        out.append(dict(utc=r["Obs"], xz=r["CatNum"], g=float(row["phot_g_mean_mag"].iloc[0]),
                        kind=int(row["star_kind"].iloc[0]), hdatum=r["HDatum"], vdatum=r["VDatum"],
                        ours=ours, occ=float(r["OC"]) + float(r["LimbH"]), oc=float(r["OC"]),
                        limbh=float(r["LimbH"]), pa=float(r["PA"]), scale=float(r["Scale"]), dist=dist,
                        alt=obs.alt_az(et, M)[0], our_limb=our_limb))
    d = pd.DataFrame(out)
    d["diff"] = d["ours"] - d["occ"]
    d["dkm"] = d["diff"] * d["dist"] / ARC
    d.to_csv(os.path.join(a.out, "check.csv"), index=False)
    med = d["dkm"].median()
    bad = (d["dkm"] - med).abs() > 0.3
    g = d[~bad].copy()
    g["r"] = g["dkm"] - g["dkm"].median()
    mad = lambda x: (x - x.median()).abs().median()
    print(f"{len(d)} compared, {int(bad.sum())} left out (> 0.3 km off the median)")
    print(f"ours - (OC + LimbH): {g['diff'].median():.4f}\" median, {mad(g['diff']):.4f}\" MAD; "
          f"{g['dkm'].median():.4f} km median, {mad(g['dkm']):.4f} km MAD, {g['dkm'].std():.4f} km std")
    print("by PA quadrant (km):", g.groupby(g["pa"] // 90)["r"].agg(["count", "median"]).round(4).to_dict("index"))
    print("by Moon altitude (km):", g.groupby(pd.cut(g["alt"], [0, 10, 20, 30, 45, 90]), observed=True)["r"]
          .agg(["count", "median"]).round(4).to_dict("index"))
    hkm = g["ours"] * g["dist"] / ARC
    print(f"observed limb above the {lunar.MOON_RADIUS_KM} km sphere: {hkm.median():.3f} km median, "
          f"{hkm.mean():.3f} mean, {hkm.std():.3f} spread")
    if LH is not None:                                   # our LOLA limb heights vs Occult's
        g["lkm"] = (g["our_limb"] - g["limbh"]) * g["dist"] / ARC
        g["oc_ours"] = g["ours"] - g["our_limb"]          # the star's height above OUR profile limb, arcsec
        g["ockm"] = (g["oc_ours"] - g["oc"]) * g["dist"] / ARC
        print(f"limb height ours ({LH.name}) - archive LimbH: {g['lkm'].median():.4f} km median, "
              f"{mad(g['lkm']):.4f} km MAD, {g['lkm'].std():.4f} km std")
        print(f"O-C with our profile - archive O-C: {g['ockm'].median():.4f} km median, {mad(g['ockm']):.4f} km MAD")
        print(f"O-C with our profile: {(g['oc_ours'] * g['dist'] / ARC).median():.4f} km median, "
              f"{mad(g['oc_ours'] * g['dist'] / ARC):.4f} km MAD (sphere + mean limb before: "
              f"{mad(hkm):.4f} km MAD)")
        g.to_csv(os.path.join(a.out, "check.csv"), index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
