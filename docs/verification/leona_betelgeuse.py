"""(319) Leona and Betelgeuse, 2023 Dec 12: the observed chords (Occult's observation archive, System tab "Occult data") against
our prediction, with the star's position from each source of the bright-star add-on (brightstars.py): Hipparcos alone, UBSC
and UBAD (US Naval Observatory). The chords' mid-times give the shadow's error along the track, their lengths across it its error across.

Run from the data folder: .venv/bin/python docs/verification/leona_betelgeuse.py  (after a search of 319 at that date: its orbit)"""
import glob, math, os, sys, warnings
sys.path.insert(0, "src")
warnings.filterwarnings("ignore")
import numpy as np, spiceypy as spice
from pysyzygos import astrometry, brightstars as B, config as C, corridor, geoid, hipparcos as H, kernels as K, obscheck as O, screen

screen.load_kernels(spice, ".")
f = sorted(glob.glob(os.path.join(C.cache_path, "PySyzygos_asteroid_319_2023-12-1*.bsp")))[0]
spice.furnsh(f)
K.body_alias(spice, "319", int(spice.spkobj(f)[0]))
chords = next(v[0] for k, v in O.load_chords("occult_data/observations.db").items() if k.startswith("319|2023-12-12"))
et0 = spice.str2et("2023-12-12 01:15 UTC")
d_km = float(np.linalg.norm(spice.spkpos("319", et0, "J2000", "CN", "EARTH")[0]))
h = H.load(".")
h = h[h["hip"] == 27989]
sols = {B.SOURCES[s[0]]: s for s in B.solutions(h, B._catalog("J/AJ/164/36/table2", B.UBSC_COLS),
                                                B._catalog("J/AJ/163/131/table1", B.UBAD_COLS))[27989]}
print(f"{len(chords)} chords; 1 mas = {d_km * math.pi / 648e6:.2f} km")
for name, s in sols.items():
    ra, dec, *_ = B.move([s], 2000.0 + et0 / (365.25 * 86400))
    z, _ = astrometry.corrected_star_dir(spice, corridor._unit(float(ra[0]), float(dec[0])), s[4], et0, "319")
    along, across, dur, v_ = [], [], [], []
    for c in chords:
        td, tr = (spice.str2et(c[k].replace("T", " ") + " UTC") for k in ("d_utc", "r_utc"))
        g = geoid.height(c["lat"], c["lon"]) if c["datum"] in ("_", "*") else 0.0
        t, d, v, p0, w = O.site_solve(spice, "319", z, c["lon"], c["lat"], c["alt_m"] + g, 0.5 * (td + tr), 300.0)
        n = np.array([-w[1], w[0]]) / v                          # left of the shadow's motion
        along.append((0.5 * (td + tr) - t) * v)
        across.append(float(p0 @ n))
        dur.append((tr - td) * v)
        v_.append(v)
    along, x, L = np.array(along), np.array(across), np.array(dur)
    ok = (L > 5) & (L < 120) & (np.abs(along - np.median(along)) < 30)
    for _ in range(3):                                           # (chord length)^2 = a + b x + c x^2: an ellipse's chords
        q = np.polyfit(x[ok], L[ok] ** 2, 2)
        r = L ** 2 - np.polyval(q, x)
        ok &= np.abs(r) < 3 * np.std(r[ok])
    mid = -q[1] / (2 * q[0])
    k = d_km * math.pi / 648e6
    print(f"{name:12s} shadow off along {np.median(along[ok]):+7.1f} km ({np.median(along[ok]) / np.median(v_):+.2f} s; scatter "
          f"{np.std(along[ok]):.1f}), across {mid:+7.1f} km; together {math.hypot(np.median(along[ok]), mid) / k:5.1f} mas; "
          f"claimed {B.REAL[s[0]] * B.sigma(s[7], s[8], s[1], 2023.95):.1f} mas per axis; {ok.sum()} chords")
