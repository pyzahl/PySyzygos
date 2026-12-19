"""binaries.py - known satellites of asteroids (binary and multiple systems), as reference information with the
asteroid: a note in the report and favorites, and the satellite zone on the event map (where a satellite's shadow
can pass: the primary's shadow +/- the satellite's distance plus its radius). The satellite's position at the event
is not predicted (few satellite orbits are known well enough).

data/binaries.json, a compact extract of two NASA PDS Small Bodies Node archives (public NASA data):
  * Binary Minor Planets Compilation V3.0, W. R. Johnston (2019), doi:10.26033/bb68-pw96: per companion its
    diameter, distance from the primary (semimajor axis, km) and orbital period; complete to 2019-03-31. Newer
    discoveries: Johnston's Archive (URL_JOHNSTON_ASTEROID_MOONS), kept current.
  * Small Bodies Occultations V4.0 (Herald, Dunham et al.), doi:10.26033/ehqs-jp27: satellites seen in occultations
    (date, separation in mas, position angle, size).

data/gaia_dr4_satellites.json, candidates from Gaia DR4 (ESA/Gaia/DPAC, 2026; Performance verification tables
astrometric_satellite_detections and astrometric_satellite_phys_model): asteroids whose light center wobbles as a
satellite would make it, per observation window the wobble period (hours), amplitude (mas), signal-to-noise and the
probability of a noise-only detection, and a physical model (separation in primary radii, size ratio satellite/primary,
each for two possible intervals; pole). Candidates, not confirmed: "+moon?" only when the noise probability is at most
DR4_P_MAX (1 %), the satellite zone from the model where no measured orbit is known.

Best source first: Johnston's satellites (measured orbits), then satellites seen in occultations, then Gaia DR4.

Refresh (maintainers, then commit the JSON):
    python -m pysyzygos.binaries build <binary compilation zip or folder> <occultations zip or folder>
    python -m pysyzygos.binaries dr4 <AstrometricSatelliteDetections.parquet> <AstrometricSatellitePhysModel.parquet>
      (from URL_GAIA_DR4_SATELLITES; needs pyarrow, the optional extra dr4)
"""
from pysyzygos.version import __version__
from pysyzygos import urls as U
import csv, io, json, os, re, sys, zipfile

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "binaries.json")
DR4_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "gaia_dr4_satellites.json")
from pysyzygos.constants import DR4_SAT_P_MAX as DR4_P_MAX   # (constants.py)
_DATA = None
_DR4 = None


def _files(src, want):
    """{basename: bytes} of the files in a zip or folder whose names match the regex want.

    src: str, a zip file or a folder
    want: str, regex on the base names
    Returns: dict {basename: bytes}
    """
    out = {}
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            for n in z.namelist():
                if re.search(want, os.path.basename(n)):
                    out[os.path.basename(n)] = z.read(n)
    else:
        for root, _, fs in os.walk(src):
            for f in fs:
                if re.search(want, f):
                    with open(os.path.join(root, f), "rb") as fh:
                        out[f] = fh.read()
    return out


def _num(x):
    """A table value as float; None for blanks and the -9.99 'no value' marks.

    x: str or number
    Returns: float or None
    """
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v <= -9.9 else v                               # -9.99, -9.999: no value


def read_compilation(src):
    """[dict] of the companions in Johnston's compilation (fixed-width table, layout from its PDS4 label).

    src: str, Johnston's PDS archive (zip or folder)
    Returns: list of dict
    """
    f = _files(src, r"^binarytable\.(tab|xml)$")
    label = f["binarytable.xml"].decode("utf-8", errors="replace")
    fields = {}
    for blk in re.findall(r"<Field_Character>(.*?)</Field_Character>", label, re.S):
        g = lambda t: re.search(rf"<{t}[^>]*>(.*?)</{t}>", blk, re.S).group(1).strip()
        fields[g("name")] = (int(g("field_location")) - 1, int(g("field_length")))
    rows = []
    for line in f["binarytable.tab"].decode("utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        get = lambda k: line[fields[k][0]:fields[k][0] + fields[k][1]].strip()
        rows.append(dict(number=get("AST_NUMBER"), name=get("AST_NAME"), companion=get("COMPANION_DESIGNATION"),
                         d1_km=_num(get("PRIMARY_DIAMETER")), d2_km=_num(get("COMPANION_DIAMETER")),
                         a_km=_num(get("BINARY_SEMIMAJOR_AXIS")), period_d=_num(get("BINARY_ORBITAL_PERIOD"))))
    return rows


def read_occultations(src):
    """[dict] of satellites seen in occultations (Asteroid_<date>.psv of the occultations archive).

    src: str, the occultations archive (zip or folder)
    Returns: list of dict
    """
    f = _files(src, r"^Asteroid_\d.*\.psv$")
    if not f:
        raise ValueError(f"Asteroid_*.psv not found in {src}")
    text = f[sorted(f)[-1]].decode("utf-8", errors="replace")
    out = []
    for r in csv.DictReader(io.StringIO(text), delimiter="|"):
        for k in (1, 2, 3, 4):
            sep = _num(r.get(f"SAT_SEP_{k}"))
            if not sep:
                continue
            out.append(dict(number=(r.get("AST_DESIG") or "").strip(), name=(r.get("AST_NAME") or "").strip(),
                            date=(r.get("OBS_DATE") or "").strip(), satellite=(r.get(f"SAT_NAME_{k}") or "").strip(),
                            sep_mas=sep, pa=_num(r.get(f"SAT_PA_{k}")),
                            major_km=_num(r.get(f"SAT_MAJOR_{k}")), minor_km=_num(r.get(f"SAT_MINOR_{k}"))))
    return out


def build(compilation_src, occultations_src, out=FILE):
    """Write the compact JSON from both archives. Returns the number of systems.

    compilation_src: str, Johnston's archive
    occultations_src: str, the occultations archive
    out: str, the JSON written
    Returns: int
    """
    systems = {}
    for c in read_compilation(compilation_src):
        if not c["number"].isdigit() or c["number"] == "0":
            continue                                               # unnumbered systems: no lookup by number
        s = systems.setdefault(c["number"], dict(name=c["name"], sats=[], occ=[]))
        s["sats"].append({k: c[k] for k in ("companion", "d1_km", "d2_km", "a_km", "period_d")})
    for o in read_occultations(occultations_src):
        if o["number"].isdigit():
            s = systems.setdefault(o["number"], dict(name=o["name"], sats=[], occ=[]))
            s["occ"].append({k: o[k] for k in ("date", "satellite", "sep_mas", "pa", "major_km", "minor_km")})
    data = dict(meta=dict(compilation="Johnston, W. R. (2019), Binary Minor Planets Compilation V3.0, NASA PDS, "
                          "doi:10.26033/bb68-pw96", occultations="Herald, Dunham et al., Small Bodies Occultations "
                          "V4.0, NASA PDS, doi:10.26033/ehqs-jp27", current=U.URL_JOHNSTON_ASTEROID_MOONS,
                          systems=len(systems)), systems=systems)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    os.replace(tmp, out)
    return len(systems)


def _r(x, nd=3):
    """A value rounded to nd decimals; None for None/NaN or what is not a number.

    x: number or None
    nd: int, decimals
    Returns: float or None
    """
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else round(v, nd)                      # NaN -> None


def build_dr4(detections, phys, out=DR4_FILE):
    """Write the compact JSON of Gaia DR4's satellite candidates from the two Parquet tables. Returns the number of
    asteroids.

    detections: str, the satellite detection windows Parquet table
    phys: str, the physical model Parquet table
    out: str, the JSON written
    Returns: int
    """
    import pyarrow.parquet as pq
    det = pq.read_table(detections).to_pylist()
    mod = pq.read_table(phys).to_pylist()
    systems = {}
    for d in det:
        s = systems.setdefault(str(int(d["number_mp"])), dict(r_km=_r(d["radius"], 2), r_err_km=_r(d["radius_error"], 2),
                                                             windows=[], models=[]))
        s["windows"].append([_r(d["wobble_period"]), _r(d["wobble_period_error"]), _r(d["wobble_amplitude"]),
                             _r(d["wobble_amplitude_error"]), _r(d["wobble_snr"], 2), _r(d["p_value"]),
                             _r(d["average_gaia_distance"]), _r(d["average_g_mag"], 2)])
    for m in mod:
        s = systems.setdefault(str(int(m["number_mp"])), dict(r_km=None, r_err_km=None, windows=[], models=[]))
        s["models"].append([_r(m[k]) for k in ("rel_separation1", "rel_separation1_error", "rel_separation2",
                                               "rel_separation2_error", "k1", "k1error", "k2", "k2error",
                                               "pole_long", "pole_lat", "weight")])
    data = dict(meta=dict(source="Gaia DR4 (ESA/Gaia/DPAC, 2026), Performance verification: "
                          "astrometric_satellite_detections, astrometric_satellite_phys_model", url=U.URL_GAIA_DR4_SATELLITES,
                          windows="period_h, period_err_h, amplitude_mas, amplitude_err_mas, snr, p_noise_percent, "
                          "distance_au, g_mag", models="rel_sep1, err, rel_sep2, err, k1, err, k2, err (separation in "
                          "primary radii, size ratio satellite/primary), pole_lon, pole_lat (ecliptic), weight",
                          systems=len(systems)), systems=systems)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    os.replace(tmp, out)
    return len(systems)


def load_dr4(path=DR4_FILE):
    """Gaia DR4's satellite candidates (data/gaia_dr4_satellites.json), loaded once.

    path: str, the JSON
    Returns: dict(systems {number: entry}, ...)
    """
    global _DR4
    if _DR4 is None:
        try:
            with open(path, encoding="utf-8") as f:
                _DR4 = json.load(f)
        except (OSError, ValueError):
            _DR4 = dict(meta={}, systems={})
    return _DR4


def dr4(number):
    """Gaia DR4's satellite candidate entry of an asteroid number ({r_km, windows, models}), or None.

    number: str or int, the asteroid number
    Returns: dict or None
    """
    return load_dr4()["systems"].get(str(number).strip())


def dr4_p(e):
    """The smallest noise-only probability (%) of a DR4 entry's windows, None without windows.

    e: dict, a DR4 entry (r_km, windows, models)
    Returns: float or None, %
    """
    ps = [w[5] for w in (e or {}).get("windows", []) if w[5] is not None]
    return min(ps) if ps else None


def dr4_strong(number):
    """The DR4 entry if its best window's noise-only probability is at most DR4_P_MAX, else None.

    number: str or int, the asteroid number
    Returns: dict or None
    """
    e = dr4(number)
    p = dr4_p(e)
    return e if p is not None and p <= DR4_P_MAX else None


DR4_KINDS = {"orbit": "Gaia DR4: a suspected moon with a model: its distance, size and orbit pole",
             "size": "Gaia DR4: a suspected moon with its distance and size, the orbit pole not known",
             "wobble": "Gaia DR4: wobble only (a moon suspected, no details: period and amplitude of the light "
                       "center's motion)"}


def dr4_kind(e):
    """What Gaia DR4 tells of a candidate: 'orbit' (separation, size ratio and orbit pole), 'size' (separation and size
    ratio, no pole), 'wobble' (the wobble only, no model), or None without an entry.

    e: dict, a DR4 entry (r_km, windows, models) or None
    Returns: str or None
    """
    if not e:
        return None
    ms = [m for m in e.get("models", []) if m and (m[0] or m[2])]
    if not ms:
        return "wobble"
    return "orbit" if any(m[8] is not None and m[9] is not None for m in ms) else "size"


def dr4_zone_km(e):
    """Satellite distance plus radius from DR4's model (the larger of its two intervals; km), or None.

    e: dict, a DR4 entry (r_km, windows, models)
    Returns: float or None, km
    """
    r, best = (e or {}).get("r_km"), None
    if not r:
        return None
    for m in e.get("models", []):
        for sep, k in ((m[0], m[4]), (m[2], m[6])):
            if sep and k is not None:
                w = r * (sep + k)
                best = w if best is None else max(best, w)
    return best


def dr4_text(e):
    """'Gaia DR4 candidate (astrometric wobble): 2 windows, period 13.6 h, 5.7 mas, SNR 6.6, noise 0.0 %;
    satellite ~4.8 primary radii (~1040 km) out, size ratio 0.14 or 0.93' or ''.

    e: dict, a DR4 entry (r_km, windows, models) or None
    Returns: str
    """
    if not e:
        return ""
    ws = sorted(e.get("windows", []), key=lambda w: (w[5] if w[5] is not None else 1e9))
    p = dr4_p(e)
    out = "Gaia DR4 candidate (astrometric wobble"
    out += ", weak signal)" if p is None or p > DR4_P_MAX else ")"
    if ws:
        w = ws[0]
        out += (f": {len(ws)} window{'s' if len(ws) > 1 else ''}, best: period {w[0]:g} h, amplitude {w[2]:g} mas, "
                f"SNR {w[4]:g}, noise probability {w[5]:g} %")
    r = e.get("r_km")
    for m in e.get("models", [])[:1]:
        if m[0] and r:
            seps = " or ".join(f"{s:g}" for s in (m[0], m[2]) if s)
            ks = " or ".join(f"{k:g}" for k in (m[4], m[6]) if k is not None)
            out += (f"; satellite {seps} primary radii out (~{r * m[0]:.0f}-{r * (m[2] or m[0]):.0f} km for R {r:g} km), "
                    f"size ratio {ks}")
    if not any(m[0] or m[2] for m in e.get("models", [])):
        out += "; no physical model from Gaia (separation, size, pole): wobble only"
    return out


def load(path=FILE):
    """The known satellites (data/binaries.json), loaded once.

    path: str, the JSON
    Returns: dict(systems {number: system dict}, ...)
    """
    global _DATA
    if _DATA is None:
        try:
            with open(path, encoding="utf-8") as f:
                _DATA = json.load(f)
        except (OSError, ValueError):
            _DATA = dict(meta={}, systems={})
    return _DATA


_MOONS = None


def moon_numbers():
    """The asteroid numbers with a known or suspected moon in our data: Johnston's satellites, satellites seen in
    occultations and every Gaia DR4 candidate (any noise probability, wobble only too). JPL's own count (SBDB 'sats')
    comes with the pick's asteroid list (has_moon).

    Returns: set of int
    """
    global _MOONS
    if _MOONS is None:
        nums = set(load()["systems"]) | set(load_dr4()["systems"])
        _MOONS = {int(n) for n in nums if str(n).isdigit()}
    return _MOONS


def has_moon(number, sats=0):
    """True for an asteroid with a known or suspected moon: moon_numbers() or JPL's satellite count (SBDB 'sats').

    number: int or str, the asteroid number
    sats: int, SBDB's number of known satellites (pick rows: 'sats')
    Returns: bool
    """
    try:
        return bool(sats) or int(number) in moon_numbers()
    except (TypeError, ValueError):
        return bool(sats)


def lookup(number):
    """The system of an asteroid number ({name, sats, occ}), or None if no satellite is known.

    number: str or int, the asteroid number
    Returns: dict or None
    """
    return load()["systems"].get(str(number).strip())


def zone_km(number):
    """Half-width added to the primary's shadow for the satellite zone: the largest known distance plus that
    satellite's radius (km); without a measured orbit Gaia DR4's model of a flagged candidate; else None.

    number: str or int, the asteroid number
    Returns: float or None, km
    """
    s = lookup(number)
    best = None
    for c in (s or {}).get("sats", []):
        if c.get("a_km"):
            w = c["a_km"] + (c.get("d2_km") or 0.0) / 2.0
            best = w if best is None else max(best, w)
    if best is None:
        best = dr4_zone_km(dr4_strong(number))
    return best


def short(number):
    """'+moon' / '+2 moons' for the asteroid label, '+moon?' if only reported in occultations, '' if none known.

    number: str or int, the asteroid number
    Returns: str
    """
    s = lookup(number)
    if not s:
        return "+moon?" if dr4_strong(number) else ""            # a Gaia DR4 candidate (astrometric wobble)
    if not s["sats"]:
        return "+moon?"                                           # only reported in occultations, not confirmed
    return "+moon" if len(s["sats"]) == 1 else f"+{len(s['sats'])} moons"


def text(number):
    """'Satellites: Linus D 28 km, 1099 km from the primary, period 3.60 d (Johnston 2019); seen in occultations:
    2021-10-02 at 32 mas' (+ Gaia DR4's candidate line) or '' if none known.

    number: str or int, the asteroid number
    Returns: str
    """
    s = lookup(number)
    g = dr4_text(dr4(number))
    if not s:
        return g
    parts = []
    for c in s["sats"]:
        name = re.sub(r"^(I|II|III|IV|V|VI)\s+", "", c["companion"]).strip()
        name = name if name and name != "-" else "unnamed satellite"
        bits = [f"D {c['d2_km']:g} km" if c.get("d2_km") else "",
                f"{c['a_km']:.0f} km from the primary" if c.get("a_km") else "",
                f"period {c['period_d']:.2f} d" if c.get("period_d") else ""]
        parts.append(f"{name} " + ", ".join(b for b in bits if b))
    out = ("Satellites (Johnston 2019): " + "; ".join(parts) if parts else
           "Satellite reported in occultations, not confirmed (not in Johnston's list)")
    if s["occ"]:
        seen = [f"{o['date']} at {o['sep_mas']:g} mas" + (f" ({o['satellite']})" if o["satellite"] else "")
                for o in sorted(s["occ"], key=lambda o: o["date"])]
        out += "; seen in occultations: " + ", ".join(seen)
    return out + (f"; {g}" if g else "")


def main():
    """CLI: python -m pysyzygos.binaries build COMPILATION OCCULTATIONS | dr4 DETECTIONS PHYS.

    Returns: int, 0
    """
    if len(sys.argv) < 4 or sys.argv[1] not in ("build", "dr4"):
        sys.exit(__doc__)
    if sys.argv[1] == "dr4":
        n = build_dr4(sys.argv[2], sys.argv[3])
        print(f"{n} asteroids -> {DR4_FILE}")
        return 0
    n = build(sys.argv[2], sys.argv[3])
    print(f"{n} systems -> {FILE}")


if __name__ == "__main__":
    sys.exit(main())
