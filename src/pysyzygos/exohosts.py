"""exohosts.py - Gaia DR4's exoplanet candidate host stars, as a note at the event star (offline, both catalog
releases: matched by position and brightness, not by source_id).

data/gaia_dr4_exoplanet_hosts.npy: the hosts of gaia_exoplanet_candidates (Gaia DR4, ESA/Gaia/DPAC 2026; Gaia
Collaboration and Sozzetti 2026: candidates from astrometric orbits, radial velocities and transits, including all
Gaia DR3 candidates) with their DR4 position and proper motion (epoch 2017.5) from gaia_source; candidates the
table's comments mark as false positives (REJECTED, SPURIOUS, SB2, EB, ...) are left out. A note only: the prediction
does not change (an astrometric orbit's wobble is the star's light center moving; see ABOUT.md Part 6).

Refresh (maintainers, then commit the file):  python -m pysyzygos.exohosts build   (Gaia archive, QUERY below)
"""
from pysyzygos.version import __version__
import math, os, sys
import numpy as np

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "gaia_dr4_exoplanet_hosts.npy")
from pysyzygos.constants import GAIA_DR4_EPOCH as EPOCH   # (constants.py)
from pysyzygos.constants import EXO_MATCH_ARCSEC as MATCH_ARCSEC   # (constants.py)
from pysyzygos.constants import EXO_MATCH_ARCSEC_NO_PM as MATCH_ARCSEC_NO_PM   # (constants.py)
from pysyzygos.constants import EXO_MATCH_DMAG as MATCH_DMAG   # (constants.py)
KEEP_COMMENTS = ("", "REVIEW")      # other comments name a false positive
QUERY = ("SELECT e.source_id, e.gaia_candidate_id, e.gaia_confirmed_id, e.known_system, e.origin, e.solution_type, "
         "e.comments, g.ra, g.dec, g.pmra, g.pmdec, g.phot_g_mean_mag FROM gaiadr4.gaia_exoplanet_candidates AS e "
         "LEFT JOIN gaiadr4.gaia_source AS g ON g.source_id = e.source_id")
DT = np.dtype([("ra", "<f8"), ("dec", "<f8"), ("pmra", "<f4"), ("pmdec", "<f4"), ("g", "<f4"), ("source_id", "<i8"),
               ("cand", "S16"), ("confirmed", "S16"), ("known", "S32"), ("origin", "S40"), ("solution", "S60")])
ORIGIN_TEXT = {"ExoProba": "exoplanet probability from the orbit and the star", "LowmassProba":
               "a low-mass companion (planet or brown dwarf)", "M2Upper": "companion mass below 30 Jupiter masses",
               "PDark": "a dark companion", "KnownOrbit": "the orbit of a known exoplanet", "Gaia DR3": "Gaia DR3 candidate",
               "Gaia DR4": "Gaia DR4 candidate"}
_DATA = None


def build(rows, out=FILE):
    """Write the file from rows (dicts with QUERY's columns). Returns the number of hosts kept."""
    keep = []
    for r in rows:
        c = str(r.get("comments") or "").strip()
        if c.upper() not in KEEP_COMMENTS or r.get("ra") is None:
            continue
        f = lambda k: float(r[k]) if r.get(k) not in (None, "") and float(r[k]) == float(r[k]) else np.nan
        keep.append((f("ra"), f("dec"), f("pmra"), f("pmdec"), f("phot_g_mean_mag"), int(r["source_id"]),
                     str(r.get("gaia_candidate_id") or ""), str(r.get("gaia_confirmed_id") or ""),
                     str(r.get("known_system") or "")[:32], str(r.get("origin") or "")[:40],
                     str(r.get("solution_type") or "")[:60]))
    a = np.array(sorted(keep), dtype=DT)                          # sorted by RA
    tmp = out + ".tmp.npy"
    np.save(tmp, a)
    os.replace(tmp, out)
    return len(a)


def load(path=FILE):
    global _DATA
    if _DATA is None:
        try:
            _DATA = np.load(path)
        except (OSError, ValueError):
            _DATA = np.zeros(0, DT)
    return _DATA


def _s(b):
    return b.decode() if isinstance(b, bytes) else str(b)


def match(ra, dec, jyear, g=None, data=None):
    """The host row at the star (ra, dec in deg at the event, jyear the event's Julian year), or None."""
    a = load() if data is None else data
    if not len(a):
        return None
    win = (MATCH_ARCSEC_NO_PM + 60.0) / 3600.0 / max(math.cos(math.radians(dec)), 0.01)   # + fast stars
    lo, hi = np.searchsorted(a["ra"], [ra - win, ra + win])
    cand = a[lo:hi] if ra - win >= 0 and ra + win < 360 else a
    best, best_d = None, None
    for r in cand:
        pm_ok = np.isfinite(r["pmra"]) and np.isfinite(r["pmdec"])
        dt = jyear - EPOCH
        dra = (float(r["pmra"]) if pm_ok else 0.0) * dt / 3.6e6 / max(math.cos(math.radians(r["dec"])), 1e-6)
        ddec = (float(r["pmdec"]) if pm_ok else 0.0) * dt / 3.6e6
        x = ((ra - r["ra"] - dra + 180.0) % 360.0 - 180.0) * math.cos(math.radians(dec))
        d = math.hypot(x, dec - r["dec"] - ddec) * 3600.0
        if d > (MATCH_ARCSEC if pm_ok else MATCH_ARCSEC_NO_PM):
            continue
        if g is not None and np.isfinite(r["g"]) and abs(float(g) - float(r["g"])) > MATCH_DMAG:
            continue
        if best is None or d < best_d:
            best, best_d = r, d
    return best


def label(r):
    """'planet' (a confirmed or known planetary system) or 'planet?' (a candidate)."""
    return "planet" if _s(r["confirmed"]) or _s(r["known"]) else "planet?"


def text(r):
    """'Gaia DR4 exoplanet candidate host Gaia-ASOI-00964 (Orbital): a dark companion' and the like."""
    if r is None:
        return ""
    conf, known, cand = _s(r["confirmed"]), _s(r["known"]), _s(r["cand"])
    head = (f"confirmed exoplanet host {conf} ({cand})" if conf else
            f"known planetary system {known} ({cand})" if known else f"exoplanet candidate host {cand}")
    why = [ORIGIN_TEXT.get(o.strip(), o.strip()) for o in _s(r["origin"]).split(";") if o.strip()]
    sol = _s(r["solution"]).replace(";", ", ")
    return (f"Gaia DR4 {head}" + (f" ({sol})" if sol else "") + (f": {'; '.join(why)}" if why else ""))


def fields(ra, dec, jyear, g=None):
    """Record fields for an event star: exo_host ('' none), exo_text."""
    try:
        r = match(float(ra), float(dec), float(jyear), g)
    except (TypeError, ValueError):
        r = None
    return dict(exo_host=label(r) if r is not None else "", exo_text=text(r))


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] != ["build"]:
        sys.exit(__doc__)
    from pysyzygos import doubles
    ok, why = doubles.archive_status()
    if not ok:
        sys.exit(f"The Gaia archive is not available now ({why}).")
    from astroquery.gaia import Gaia                            # never at module level (its import contacts the archive)
    t = Gaia.launch_job_async(QUERY).get_results()
    rows = [{k: (None if np.ma.is_masked(v) else v) for k, v in zip(t.colnames, row)} for row in t]
    print(f"{build(rows)} hosts kept of {len(rows)} candidates -> {FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
