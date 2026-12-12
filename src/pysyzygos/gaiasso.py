"""gaiasso.py - what Gaia DR4 measured of the asteroids themselves (sso_source, ESA/Gaia/DPAC 2026): a typical albedo
from Gaia's spectral taxonomy (for size estimates from H when no albedo is measured), the shape (b/a, c/a of a
triaxial ellipsoid, from Gaia's photometry), the spin period and pole.

Gaia DR4's taxonomy (Galluccio, Delbo, Cellino; DR4 documentation 12.3.10) is data-driven: N clusters of Gaia's
reflectance spectra numbered 1..N, with a membership probability per cluster, not the classical letter classes. Each
cluster is calibrated here by the measured albedos (SBDB: NEOWISE, AKARI, IRAS, ...) of its members: the median and the
spread of log(albedo). An asteroid's estimate is the probability-weighted mixture of its clusters: mean and standard
deviation of log(albedo). Shapes only where Gaia's photometric inversion is accepted (phot_inversion_flags 0), and of
them only b/a is used: c/a comes out below 0.3 for 17 % of the accepted solutions (implausible for most asteroids; it
is poorly constrained by disk-integrated photometry; Ceres gets 0.12), and the spin periods carry an undocumented sign
(Ceres -12.0 h against 9.07 h measured): spin, pole and c/a are stored but not used or shown.

data/gaia_dr4_sso.npy (DT, sorted by number) and data/gaia_dr4_sso.json (meta, the cluster table).
Refresh (maintainers):  python -m pysyzygos.gaiasso build <folder of SsoSource_*.parquet> <SBDB list cache .json>
  (SsoSource from URL_GAIA_DR4_SSO; the SBDB list cache is pick.fetch_sbdb's, with its albedo column; needs pyarrow)
"""
from pysyzygos.version import __version__
import json, math, os, sys
import numpy as np

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FILE = os.path.join(HERE, "gaia_dr4_sso.npy")
META = os.path.join(HERE, "gaia_dr4_sso.json")
MIN_MEMBERS = 20                     # a cluster needs this many members with a measured albedo to be calibrated
SPREAD = 1.0                         # the albedo range for the size range: mean -+ SPREAD sigma of log(albedo)
DT = np.dtype([("number", "<i4"), ("cls", "<i2"), ("pmax", "<f4"), ("alb", "<f4"), ("alb_lo", "<f4"), ("alb_hi", "<f4"),
               ("ba", "<f4"), ("ca", "<f4"), ("spin_h", "<f4"), ("pole_lon", "<f4"), ("pole_lat", "<f4")])
_DATA = None


def _albedos(sbdb_cache):
    """{number: albedo} from pick.fetch_sbdb's cache (fields + data rows)."""
    with open(sbdb_cache, encoding="utf-8") as f:
        blob = json.load(f)
    fi = blob["fields"]
    i_name, i_alb = fi.index("full_name"), fi.index("albedo")
    out = {}
    for r in blob["data"]:
        try:
            a = float(r[i_alb])
            n = int(str(r[i_name]).strip().split()[0])
        except (TypeError, ValueError, IndexError):
            continue
        if a > 0:
            out[n] = a
    return out


# Math: SZ.2 (slide SZ): the cluster calibration and the mixture of an asteroid's clusters.
def build(sso_dir, sbdb_cache, out=FILE, meta_out=META):
    """Write the data file and the cluster table. Returns (rows, calibrated clusters)."""
    import glob
    import pyarrow.parquet as pq
    cols = ["number_mp", "spin_period", "pole_long", "pole_lat", "ba_ratio", "ca_ratio", "phot_inversion_flags",
            "taxonomic_class", "taxonomic_class_probabilities"]
    recs = []
    for p in sorted(glob.glob(os.path.join(sso_dir, "**", "*.parquet"), recursive=True)):
        t = pq.read_table(p, columns=[c for c in cols if c in pq.read_schema(p).names])
        recs += [r for r in t.to_pylist() if (r.get("number_mp") or 0) > 0]
    alb = _albedos(sbdb_cache)
    # 1. clusters: median and spread of log(albedo) of the members with a measured albedo (weighted by membership)
    n_cls = max((len(r["taxonomic_class_probabilities"] or []) for r in recs), default=0)
    w, x = [[] for _ in range(n_cls)], [[] for _ in range(n_cls)]
    for r in recs:
        pr, a = r.get("taxonomic_class_probabilities"), alb.get(int(r["number_mp"]))
        if pr and a:
            for k, pk in enumerate(pr):
                if pk and pk > 0.05:
                    w[k].append(pk); x[k].append(math.log(a))
    table = []
    for k in range(n_cls):
        if len(x[k]) < MIN_MEMBERS:
            table.append(None)
            continue
        xx, ww = np.array(x[k]), np.array(w[k])
        o = np.argsort(xx)
        c = np.cumsum(ww[o]) / ww.sum()
        q = lambda f: float(xx[o][min(np.searchsorted(c, f), len(xx) - 1)])
        med, s = q(0.5), (q(0.84) - q(0.16)) / 2.0
        table.append(dict(cls=k + 1, members=int(len(xx)), albedo=round(math.exp(med), 4), log_sigma=round(s, 4),
                          p16=round(math.exp(q(0.16)), 4), p84=round(math.exp(q(0.84)), 4)))
    # 2. per asteroid: the mixture of its clusters, and the shape where Gaia's inversion is accepted
    rows = []
    for r in recs:
        pr = r.get("taxonomic_class_probabilities") or []
        mu = var = None
        ws = [(pk, table[k]) for k, pk in enumerate(pr) if pk and k < len(table) and table[k]]
        if ws:
            tot = sum(pk for pk, _ in ws)
            m = sum(pk * math.log(t["albedo"]) for pk, t in ws) / tot
            v = sum(pk * (t["log_sigma"] ** 2 + math.log(t["albedo"]) ** 2) for pk, t in ws) / tot - m * m
            mu, var = m, max(v, 0.0)
        shape_ok = r.get("phot_inversion_flags") == 0 and r.get("ba_ratio") is not None
        if mu is None and not shape_ok:
            continue
        f = lambda v: np.nan if v is None else float(v)
        rows.append((int(r["number_mp"]), int(r["taxonomic_class"] or 0), max(pr) if pr else np.nan,
                     math.exp(mu) if mu is not None else np.nan,
                     math.exp(mu - SPREAD * math.sqrt(var)) if mu is not None else np.nan,
                     math.exp(mu + SPREAD * math.sqrt(var)) if mu is not None else np.nan,
                     f(r.get("ba_ratio")) if shape_ok else np.nan, f(r.get("ca_ratio")) if shape_ok else np.nan,
                     f(r.get("spin_period")) if shape_ok else np.nan, f(r.get("pole_long")) if shape_ok else np.nan,
                     f(r.get("pole_lat")) if shape_ok else np.nan))
    a = np.array(sorted(rows), dtype=DT)
    tmp = out + ".tmp.npy"
    np.save(tmp, a)
    os.replace(tmp, out)
    meta = dict(source="Gaia DR4 (ESA/Gaia/DPAC 2026), sso_source: taxonomic_class(_probabilities), shape, spin, pole",
                calibration="albedo per cluster: SBDB measured albedos of its members (membership-weighted)",
                spread=SPREAD, clusters=[t for t in table if t], rows=int(len(a)), version=__version__)
    with open(meta_out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(meta_out + ".tmp", meta_out)
    return len(a), sum(1 for t in table if t)


def load(path=FILE):
    global _DATA
    if _DATA is None:
        try:
            _DATA = np.load(path)
        except (OSError, ValueError):
            _DATA = np.zeros(0, DT)
    return _DATA


def lookup(number, data=None):
    """The asteroid's row (numpy record) or None."""
    a = load() if data is None else data
    try:
        n = int(str(number).strip())
    except ValueError:
        return None
    i = np.searchsorted(a["number"], n)
    return a[i] if i < len(a) and a["number"][i] == n else None


def albedo(number):
    """(albedo, low, high, text) from Gaia's taxonomy, or None."""
    r = lookup(number)
    if r is None or not np.isfinite(r["alb"]):
        return None
    return (float(r["alb"]), float(r["alb_lo"]), float(r["alb_hi"]),
            f"Gaia DR4 taxonomy cluster {int(r['cls'])} (p {float(r['pmax']):.2f})")


BA_MIN = 0.3                         # b/a below this: not used (a few extreme solutions)


def shape(number):
    """b/a of Gaia's accepted shape solution (>= BA_MIN), or None."""
    r = lookup(number)
    if r is None or not np.isfinite(r["ba"]) or float(r["ba"]) < BA_MIN:
        return None
    return float(r["ba"])


def semi_axes(r_km, ba):
    """Semi-axes a >= b = c (km) of the prolate ellipsoid with b/a = ba and the volume of a sphere of radius r_km."""
    a = r_km / ba ** (2.0 / 3.0)
    return a, a * ba, a * ba


def text(number):
    """'Gaia DR4: elongation b/a 0.78; taxonomy cluster 9 (albedo ~0.07, 0.05-0.10)' or ''."""
    r = lookup(number)
    if r is None:
        return ""
    bits = []
    if shape(number):
        bits.append(f"elongation b/a {float(r['ba']):.2f}")
    if np.isfinite(r["alb"]):
        bits.append(f"taxonomy cluster {int(r['cls'])} (albedo ~{float(r['alb']):.2f}, "
                    f"{float(r['alb_lo']):.2f}-{float(r['alb_hi']):.2f})")
    return "Gaia DR4: " + "; ".join(bits) if bits else ""


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) != 3 or a[0] != "build":
        sys.exit(__doc__)
    n, k = build(a[1], a[2])
    print(f"{n} asteroids, {k} calibrated clusters -> {FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
