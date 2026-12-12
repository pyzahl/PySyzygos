"""Our contact times (eclipse.py) against the local circumstances of NASA's eclipse bulletin for the total solar eclipse
of 1999 August 11 (F. Espenak and J. Anderson, NASA Reference Publication 1398, 1997; tables 9-36, about 1460 places,
contacts to 0.1 s). The bulletin used JPL DE200, k = 0.2725076 for the exterior and 0.272281 for the interior contacts
(as eclipse.py) and Delta T = 64.6 s.

Text of the PDF first:  pdftotext -layout RP1398.pdf rp1398.txt
Run from the data folder:  .venv/bin/python docs/verification/eclipse_1999_check.py rp1398.txt

Both compared at the same TD (their UT + 64.6 s); their places are moved by the difference between their Delta T and
the measured one (15.041"/s; their Earth has turned less), as in eclipse_path_check.py."""
import math, re, sys
sys.path.insert(0, "src")
import erfa, numpy as np, spiceypy as spice
from pysyzygos import eclipse as E, lunar, screen
screen.load_kernels(spice, ".")

DT = 64.6
DAY = "1999-08-11"
TIME = re.compile(r"^\d\d:\d\d:\d\d\.\d$")
ROW = re.compile(r"^(?P<name>.+?)\s+(?P<lat>\d+)°(?P<latm>\d+)´(?P<ns>[NS])\s+(?P<lon>\d+)°(?P<lonm>\d+)´(?P<ew>[EW])\s+(?P<rest>.*)$")


def contacts(rest):
    """C1..C4 (UT strings or None) from the columns after the longitude: elevation, then C1 (time P V Alt),
    C2 (time P V), C3 (time P V), C4 (time P V Alt); a missing contact is one dash."""
    t = rest.split()
    if not t:
        return None
    elev = 0.0 if t[0] in ("—", "-") else float(t[0])
    i, out = 1, []
    for n in (4, 3, 3, 4):
        if i >= len(t):
            return None
        if t[i] in ("—", "-"):
            out.append(None); i += 1
        elif TIME.match(t[i]):
            out.append(t[i]); i += n
        else:
            return None
    return elev, out


rows = []
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    m = ROW.match(line.strip())
    if not m:
        continue
    c = contacts(m["rest"])
    if not c or not any(c[1]):
        continue
    lat = (int(m["lat"]) + int(m["latm"]) / 60) * (1 if m["ns"] == "N" else -1)
    lon = (int(m["lon"]) + int(m["lonm"]) / 60) * (1 if m["ew"] == "E" else -1)
    rows.append((m["name"].strip(), lat, lon, *c))

td = lambda ut: spice.str2et(f"{DAY} {ut} TDB") + DT            # ET = TT (2 ms): their UT + their Delta T
e0 = td("10:00:00")
R = np.asarray(spice.pxform("ITRF93", "J2000", e0))
tt = 2451545.0 + e0 / 86400.0
turn = lambda x: abs((erfa.c2t06a(2400000.5, tt - 2400000.5, 2400000.5, tt - 2400000.5 - x / 86400, 0, 0) @ R)[1, 0])
best = min(np.arange(55, 75, 0.01), key=turn)                    # the measured Delta T (Earth kernel's rotation)
shift = (DT - best) * 15.041 / 3600.0

D = {k: [] for k in ("c1", "c2", "c3", "c4", "dur")}
worst = []
for name, lat, lon, elev, cs in rows:
    ets = [td(u) if u else None for u in cs]
    known = [e for e in ets if e]
    obs = lunar.SiteObserver(spice, lat, lon - shift, elev)
    sol = E.solve(obs, sum(known) / len(known), 4 * 3600.0)
    for k, e in zip(("c1", "c2", "c3", "c4"), ets):
        if e and sol.get(k) is not None:
            d = sol[k] - e
            D[k].append(d)
            worst.append((abs(d), name, k, d))
    if ets[1] and ets[2] and sol.get("c2") is not None and sol.get("c3") is not None:
        D["dur"].append((sol["c3"] - sol["c2"]) - (ets[2] - ets[1]))

print(f"{len(rows)} places; their Delta T {DT} s, measured {best:.2f} s (places moved {shift * 3600:.1f}\")")
for k, v in D.items():
    v = np.array(v)
    if len(v):
        print(f"  {k:4s} n {len(v):5d}  ours - NASA: median {np.median(v):+.2f} s, RMS {np.sqrt((v ** 2).mean()):.2f} s, "
              f"95 % within {np.percentile(abs(v), 95):.2f} s, largest {abs(v).max():.2f} s")
print("largest:", ", ".join(f"{n} {k} {d:+.1f} s" for _, n, k, d in sorted(worst, reverse=True)[:8]))
