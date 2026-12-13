"""The brightest stars for asteroid occultations: Gaia lacks them (its detectors saturate) or measures them poorly. A small
add-on per Gaia release, shipped with the program (data/bright_dr3.npy, data/bright_dr4.npy), matched to that release:

  - stars brighter than GMAX that are not in Gaia (Aldebaran, Antares, Betelgeuse, Regulus, Spica, ...), and
  - stars that are, but whose position at REF_YEAR is known better from the sources below (replaces: their Gaia id).

Astrometry: per star the source with the smallest error at REF_YEAR of
  UBAD  Munn et al. 2022, AJ 163, 131 (VizieR J/AJ/163/131): 364 stars, observed 2016-2021, epoch 2017.0
  UBSC  Zacharias et al. 2022, AJ 164, 36 (J/AJ/164/36): 1,423 stars, new observations with Hipparcos'
  Hip   Hipparcos, new reduction (van Leeuwen 2007, I/311), epoch 1991.25: everything else
moved rigorously to the Gaia release's epoch, so the rows are used like the catalog's own (source_id = -HIP, star_kind
KIND_HIP, starcat.StarCatalog adds them to every lookup; config `bright_stars`). Magnitudes: Gaia G estimated from V, V-I.

Errors: the catalogs' own, times sqrt(chi2 per observation) of the fit where that is above 1 (binaries: a straight line
does not fit their path), and at least the difference between UBAD and UBSC where both have the star. ORBITS: bright
binaries whose orbital motion a linear motion cannot follow at all.

CLI:  pysyzygos bright status | build   (build: the author's step, needs the local catalogs and VizieR)
"""
import argparse
import math
import os
import sys

import numpy as np

from pysyzygos import hipparcos as H
from pysyzygos.version import __version__

KIND_HIP = H.KIND_HIP
from pysyzygos.constants import AU_KM   # (constants.py)
from pysyzygos.constants import BRIGHT_GMAX as GMAX   # (constants.py)
REF_YEAR = 2027.0                    # errors compared (and growth fitted) for this time
GROW_YEARS = 10.0
from pysyzygos.constants import BRIGHT_MATCH_ARCSEC as MATCH_ARCSEC   # (constants.py)
from pysyzygos.constants import BRIGHT_MATCH_DMAG as MATCH_DMAG   # (constants.py)
from pysyzygos.constants import ARCSEC_PER_RAD
from pysyzygos.constants import BRIGHT_BLEND_ARCSEC as BLEND_ARCSEC, BRIGHT_BLEND_DMAG as BLEND_DMAG
SOURCES = {1: "Hipparcos-2", 2: "UBSC", 3: "UBAD"}
ORBITS = {32349: "Sirius", 37279: "Procyon", 71683: "alpha Cen A", 71681: "alpha Cen B"}
from pysyzygos.constants import BRIGHT_ORBIT_MAS as ORBIT_MAS   # (constants.py)
DTYPE = np.dtype([("hip", "<i4"), ("ra", "<f8"), ("dec", "<f8"), ("parallax", "<f4"), ("pmra", "<f4"), ("pmdec", "<f4"),
                  ("g", "<f4"), ("vi", "<f4"), ("source", "u1"), ("pos_err", "<f4"), ("pm_err", "<f4"),
                  ("replaces", "<i8")])
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def path_of(release):
    return os.path.join(HERE, f"bright_{'dr3' if str(release).endswith('DR3') else 'dr4'}.npy")


def load(release):
    """The add-on of a Gaia release ('Gaia DR3', 'Gaia DR4'); empty without the file."""
    p = path_of(release)
    return np.load(p) if os.path.isfile(p) else np.zeros(0, DTYPE)


# ----------------------------------------------------------------------------------------------- sources
UBAD_COLS = "HIP,RAICRS,e_RAICRS,DEICRS,e_DEICRS,pmRA,e_pmRA,pmDE,e_pmDE,used?,chi2-RA,chi2-DE"
UBSC_COLS = "HIP,RA_ICRS,DE_ICRS,plx,pmRA,pmDE,e_RA_ICRS,e_DE_ICRS,e_pmRA,e_pmDE,chi2,Num"


def _catalog(source, cols):
    head, rows = H._table(H._query(source, cols))
    return {int(r[0]): {k: v.strip() for k, v in zip(head, r)} for r in rows if r[0].strip()}


# Math: HS.1 (slide HS): the position error at a date.
def sigma(s0, spm, epoch, year):
    return math.hypot(s0, spm * (year - epoch))


def solutions(hip, ubsc, ubad):
    """Per Hipparcos row the astrometric solutions [(source, epoch, ra, dec, plx, pmra, pmdec, s0, spm)] (mas, mas/yr)."""
    f = float
    out = {}
    for x in hip:
        k = int(x["hip"])
        sol = [(1, H.EPOCH_JYEAR, f(x["ra"]), f(x["dec"]), f(x["plx"]), f(x["pmra"]), f(x["pmdec"]),
                f(np.nan_to_num(np.fmax(x["e_ra"], x["e_dec"]), nan=1.0)),
                f(np.nan_to_num(np.fmax(x["e_pmra"], x["e_pmdec"]), nan=1.0)))]
        plx = f(x["plx"])
        if k in ubsc:
            b = ubsc[k]
            q = math.sqrt(max(1.0, f(b["chi2"]) / max(f(b["Num"]), 1.0)))
            plx = f(b["plx"])
            sol.append((2, H.EPOCH_JYEAR, f(b["RA_ICRS"]), f(b["DE_ICRS"]), plx, f(b["pmRA"]), f(b["pmDE"]),
                        q * max(f(b["e_RA_ICRS"]), f(b["e_DE_ICRS"])), q * max(f(b["e_pmRA"]), f(b["e_pmDE"]))))
        if k in ubad and ubad[k]["used?"] == "1":        # (without Hipparcos in the fit: no useful proper motion)
            a = ubad[k]
            q = math.sqrt(max(1.0, f(a["chi2-RA"]), f(a["chi2-DE"])))
            sol.append((3, 2017.0, f(a["RAICRS"]), f(a["DEICRS"]), plx, f(a["pmRA"]), f(a["pmDE"]),
                        q * max(f(a["e_RAICRS"]), f(a["e_DEICRS"])), q * max(f(a["e_pmRA"]), f(a["e_pmDE"]))))
        out[k] = sol
    return out


def move(sol, epoch):
    """(ra, dec, pmra, pmdec) arrays of solutions at another epoch (rigorous space motion, no radial velocity)."""
    import astropy.units as u
    from astropy.coordinates import SkyCoord
    from astropy.time import Time
    a = np.array([s[1:7] for s in sol], float)
    c = SkyCoord(ra=a[:, 1] * u.deg, dec=a[:, 2] * u.deg, distance=1000.0 / np.clip(a[:, 3], 0.01, None) * u.pc,
                 pm_ra_cosdec=a[:, 4] * u.mas / u.yr, pm_dec=a[:, 5] * u.mas / u.yr,
                 radial_velocity=np.zeros(len(a)) * u.km / u.s, obstime=Time(a[:, 0], format="jyear", scale="tt"))
    n = c.apply_space_motion(new_obstime=Time(epoch, format="jyear", scale="tcb"))
    return n.ra.deg, n.dec.deg, n.pm_ra_cosdec.to_value(u.mas / u.yr), n.pm_dec.to_value(u.mas / u.yr)


def choose(sols, year=REF_YEAR):
    """The solution with the smallest error at year and that error: at least the difference between UBSC and UBAD where
    both are there, ORBIT_MAS for the ORBITS stars. -> (solution, sigma)."""
    best = min(sols, key=lambda s: sigma(s[7], s[8], s[1], year))
    sg = sigma(best[7], best[8], best[1], year)
    two = [s for s in sols if s[0] in (2, 3)]
    if len(two) == 2:
        c = math.cos(math.radians(two[0][3]))
        at = [((s[2] - two[0][2]) * 3.6e6 * c + s[5] * (year - s[1]), (s[3] - two[0][3]) * 3.6e6 + s[6] * (year - s[1]))
              for s in two]
        sg = max(sg, math.hypot(at[0][0] - at[1][0], at[0][1] - at[1][1]) / math.sqrt(2.0))
    return best, sg


# Checked against the stars that Gaia DR4 measured well, all moved to 2027 (docs/verification/bright_star_check.py): the real
# errors are this much larger than the catalogs claim.
REAL = {1: 1.3, 2: 1.65, 3: 1.4}


# Math: HS.2 (slide HS): when our solution is used instead of Gaia's.
def replaces(kind, source, s_ours, s_gaia):
    """Is our solution to be used for a star Gaia has? kind: its star_kind; s_*: errors at REF_YEAR (mas; None: Gaia's are
    tiny). The same check (DR3 against DR4): a Gaia position without a proper motion (kind 2) is worse than any of ours
    (190-880 against 3-55 mas); one with UCAC5's motion (3) when the errors say so; a high RUWE (1) only against UBAD (better
    in 62 %; UBSC 45 %, Hipparcos 13 %); the others (UCAC4 motions) never."""
    if kind == 2:
        return True
    return bool(kind in (1, 3) and s_gaia is not None and np.isfinite(s_gaia) and s_ours < s_gaia
                and (kind == 3 or source == 3))


# ----------------------------------------------------------------------------------------------- build
def build(cat, out=None, home=".", log=print):
    """The add-on for an open starcat.StarCatalog (its release and epoch; the sky must be complete) -> DTYPE array."""
    from scipy.spatial import cKDTree
    from pysyzygos import corridor, gaia_local, starcat
    hip = H.load(home)
    if hip is None:
        hip = H.build(home, log)
    hip = hip[hip["g"] <= GMAX]
    ubsc, ubad = _catalog("J/AJ/164/36/table2", UBSC_COLS), _catalog("J/AJ/163/131/table1", UBAD_COLS)
    log(f"bright stars: {len(hip)} Hipparcos stars G <= {GMAX:g}, {len(ubsc)} in UBSC, {len(ubad)} in UBAD")
    best = [choose(s) for s in solutions(hip, ubsc, ubad).values()]
    ra, dec, pmra, pmdec = move([b[0] for b in best], cat.epoch)
    g = starcat._mag(np.array(cat.core["g"]))
    rows = np.flatnonzero(g <= GMAX + 3.0)
    gaia = cat.frame(rows, full=True)
    gu, gg = corridor._unit(gaia["ra"].to_numpy(), gaia["dec"].to_numpy()), gaia["phot_g_mean_mag"].to_numpy()
    near = cKDTree(gu).query_ball_point(corridor._unit(ra, dec), BLEND_ARCSEC / ARCSEC_PER_RAD)
    out_rows, n = [], dict(missing=0, replaced=0, blend=0)
    for i, (x, (sol, sg)) in enumerate(zip(hip, best)):
        k = int(x["hip"])
        sep = np.linalg.norm(gu[near[i]] - corridor._unit(ra[i], dec[i]), axis=1) * ARCSEC_PER_RAD if near[i] else []
        same = [j for j, s in zip(near[i], sep) if s <= MATCH_ARCSEC and abs(gg[j] - x["g"]) <= MATCH_DMAG]
        rep = 0
        real = REAL[sol[0]]
        if same:
            j = min(same, key=lambda j: np.linalg.norm(gu[j] - corridor._unit(ra[i], dec[i])))
            q = gaia.iloc[j]
            s_g = gaia_local.star_sigma_mas(q["star_kind"], q["ruwe"], q["pos_err"], q["pm_err"], REF_YEAR - cat.epoch)
            if not replaces(int(q["star_kind"]), sol[0], real * sg, s_g):
                continue
            rep = int(q["source_id"])
            n["replaced"] += 1
        elif near[i] and -2.5 * math.log10(sum(10 ** (-0.4 * gg[j]) for j in near[i])) < x["g"] + BLEND_DMAG:
            n["blend"] += 1                              # resolved by Gaia: its stars are there, one by one
            continue
        else:
            n["missing"] += 1
        # sigma(t) as position error at the catalog's epoch and growth, exact there and GROW_YEARS later
        at = lambda y: real * max(sigma(sol[7], sol[8], sol[1], y), sg * (1 if sg > sigma(sol[7], sol[8], sol[1], REF_YEAR)
                                                                         * 1.001 else 0))
        s0, s1 = at(cat.epoch), at(cat.epoch + GROW_YEARS)
        if k in ORBITS:
            s0 = s1 = ORBIT_MAS
        out_rows.append((k, ra[i], dec[i], sol[4], pmra[i], pmdec[i], x["g"], x["vi"], sol[0], s0,
                         math.sqrt(max(s1 ** 2 - s0 ** 2, 0.0)) / GROW_YEARS, rep))
    a = np.array(out_rows, DTYPE)
    a = a[np.argsort(a["g"], kind="stable")]
    log(f"bright stars for {cat.release}: {len(a)} ({n['missing']} not in Gaia, {n['replaced']} instead of a poorer Gaia "
        f"entry; {n['blend']} doubles Gaia resolves left out); from "
        + ", ".join(f"{v} {int((a['source'] == k).sum())}" for k, v in SOURCES.items()))
    out = out or path_of(cat.release)
    np.save(out + ".tmp.npy", a)
    os.replace(out + ".tmp.npy", out)
    return a


# ----------------------------------------------------------------------------------------------- use
def enabled():
    """Env PYSYZYGOS_BRIGHT (0/1, 'only': the add-on's stars without Gaia's, the pick's second step), else config bright_stars when the config is loaded, else on."""
    v = os.environ.get("PYSYZYGOS_BRIGHT")
    if v is not None and v.strip():
        return v.strip() not in ("0", "off", "no")
    c = sys.modules.get("pysyzygos.config")
    return bool(getattr(c, "bright_stars", True))


def only():
    return os.environ.get("PYSYZYGOS_BRIGHT", "").strip() == "only"


# names and measured angular diameters (mas, rounded; interferometry, limb-darkened) of the stars large enough to matter
NAMES = {32349: "Sirius", 30438: "Canopus", 69673: "Arcturus", 71683: "Alpha Centauri A", 71681: "Alpha Centauri B",
         91262: "Vega", 24608: "Capella", 24436: "Rigel", 37279: "Procyon", 27989: "Betelgeuse", 97649: "Altair",
         21421: "Aldebaran", 80763: "Antares", 65474: "Spica", 37826: "Pollux", 113368: "Fomalhaut", 49669: "Regulus",
         36850: "Castor", 25336: "Bellatrix", 26311: "Alnilam", 26727: "Alnitak", 11767: "Polaris", 17702: "Alcyone"}
DIAMETER_MAS = {27989: 43.0, 80763: 41.0, 69673: 21.0, 21421: 20.5, 37826: 8.0, 30438: 6.9, 32349: 6.0, 37279: 5.4,
                91262: 3.3, 97649: 3.3, 24436: 2.7, 113368: 2.2, 49669: 1.4, 65474: 0.9}


def star_name(hip):
    """'Betelgeuse (HIP 27989)' or 'HIP 27989'."""
    k = int(hip)
    return f"{NAMES[k]} (HIP {k})" if k in NAMES else f"HIP {k}"


def rows(a, dtype):
    """The add-on as starcat.ROWS."""
    out = np.zeros(len(a), dtype)
    out["source_id"] = -a["hip"].astype(np.int64)
    for k in ("ra", "dec", "parallax", "pmra", "pmdec"):
        out[k] = a[k]
    out["phot_g_mean_mag"], out["ruwe"], out["kind"] = a["g"], np.nan, KIND_HIP
    return out


def frame(a, columns):
    """The add-on as a DataFrame with the given columns (StarCatalog.frame's)."""
    import pandas as pd
    e = lambda k: a[k].astype(float)
    have = dict(source_id=-a["hip"].astype(np.int64), ra=e("ra"), dec=e("dec"), parallax=e("parallax"), pmra=e("pmra"),
                pmdec=e("pmdec"), phot_g_mean_mag=e("g"), star_kind=KIND_HIP, ruwe=np.nan, pos_err=e("pos_err"),
                pm_err=e("pm_err"), ra_error=e("pos_err"), dec_error=e("pos_err"), pmra_error=e("pm_err"),
                pmdec_error=e("pm_err"), duplicated_source=False, non_single_star=0, ipd_frac_multi_peak=0, ucac4="", tyc="",
                hip=[str(int(k)) for k in a["hip"]], phot_bp_mean_mag=e("g") + 0.6 * e("vi"),
                phot_rp_mean_mag=e("g") - 0.6 * e("vi"))
    df = pd.DataFrame({c: have.get(c, 0.0 if c.endswith("_corr") else np.nan) for c in columns}, index=range(len(a)))
    return df


# ----------------------------------------------------------------------------------------------- pick: which asteroids
def pass_margin_deg(years):
    """Two-body positions against the integrated ones, main belt, this long after the elements' epoch: largest of 4,000
    asteroids 0.03 deg (0.5 yr), 0.05 (0.7), 0.26 (1.5), 1.2 (2.0)."""
    return 0.04 + 0.16 * np.abs(years) ** 3


from pysyzygos.constants import BRIGHT_OTHER_FACTOR as OTHER_FACTOR   # (constants.py)


def near_asteroids(spice, rows, et0, et1, stars, step_days=2.0, block=200_000):
    """Which of the asteroids (pick.build_rows dicts) can pass one of the stars (the add-on's rows) in [et0, et1]: a bool
    array. Two-body motion from the elements, every step_days; kept when the nearest star is within half a step's motion
    plus pass_margin_deg. Near-Earth asteroids always (two-body is too rough near the Earth; few)."""
    from scipy.spatial import cKDTree
    from pysyzygos import orbits as O, reach
    keep = np.array([r.get("group") == "neo" for r in rows], bool)
    wide = np.array([1.0 if reach.is_main(r.get("group"), r.get("a")) else OTHER_FACTOR for r in rows])
    if not len(stars) or not len(rows):
        return keep & bool(len(stars))
    yr = 2000.0 + 0.5 * (et0 + et1) / (365.25 * 86400.0)
    d = yr - 2016.75                                      # (the two releases' epochs: < 1" for all but a few stars)
    dec = stars["dec"] + stars["pmdec"] * d / 3.6e6
    ra = stars["ra"] + stars["pmra"] * d / 3.6e6 / np.maximum(np.cos(np.radians(stars["dec"])), 1e-6)
    tree = cKDTree(H.unit(ra, dec))
    ets = np.linspace(et0, et1, max(2, int(math.ceil((et1 - et0) / 86400.0 / step_days)) + 1))
    earth = np.array([np.asarray(spice.spkpos("EARTH", float(t), "J2000", "NONE", "SUN")[0], float) / AU_KM for t in ets])
    todo = np.flatnonzero(~keep)
    for b in range(0, len(todo), block):
        ix = todo[b:b + block]
        el = {k: np.array([rows[i][k] for i in ix], float) for k in ("a", "e", "i", "om", "w", "ma", "epoch")}
        n = np.degrees(np.sqrt(O.GM_SUN / el["a"] ** 3))
        prev, hit = None, np.zeros(len(ix), bool)
        for t, E in zip(ets, earth):
            jd = 2451545.0 + t / 86400.0
            r, _ = O.elements_to_state(*(el[k] for k in ("a", "e", "i", "om", "w")), el["ma"] + n * (jd - el["epoch"]), 0.0)
            u = r - E
            u /= np.linalg.norm(u, axis=1, keepdims=True)
            if prev is not None:
                half = 0.5 * np.linalg.norm(u - prev, axis=1)
                m = u + prev
                m /= np.linalg.norm(m, axis=1, keepdims=True)
                yrs = (2451545.0 + t / 86400.0 - el["epoch"]) / 365.25
                hit |= tree.query(m)[0] <= half * 1.02 + np.radians(pass_margin_deg(yrs) * wide[ix])
            prev = u
        keep[ix] = hit
    return keep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pysyzygos bright", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("action", nargs="?", default="status", choices=("status", "build"))
    ap.add_argument("--dir", help="build: the catalog folder (default: the config's)")
    a = ap.parse_args(argv)
    if a.action == "build":
        from pysyzygos.starcat import StarCatalog
        if not a.dir:
            from pysyzygos import config as C
            a.dir = C.gaia_local_dir
        build(StarCatalog(a.dir, supplement=True, bright=False))
        return 0
    for rel in ("Gaia DR3", "Gaia DR4"):
        b = load(rel)
        print(f"{rel}: {len(b)} bright stars, {int((b['replaces'] == 0).sum())} not in Gaia, "
              f"{int((b['replaces'] != 0).sum())} better than Gaia's entry; "
              + ", ".join(f"{v} {int((b['source'] == k).sum())}" for k, v in SOURCES.items())
              + (f"; error at {REF_YEAR:.0f} median {np.median(np.hypot(b['pos_err'], b['pm_err'] * 10)):.0f} mas" if len(b) else ""))
    print("used in searches and picks" if enabled() else "switched off (bright_stars, PYSYZYGOS_BRIGHT)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
