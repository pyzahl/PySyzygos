"""Transits of Mercury and Venus (transit.py, geocentric contacts) against NASA's transit catalogs (F. Espenak;
eclipse.gsfc.nasa.gov/transit/catalog/MercuryCatalog.html, VenusCatalog.html): contacts I-IV and greatest transit
(UT, to the minute, as printed) and the minimum separation (arcsec).

Run from the data folder: .venv/bin/python docs/verification/transit_check.py
The catalog (2011) gives future times in UT with a PREDICTED Delta T (Espenak & Meeus' polynomial, 2005-2050), we in UTC
with today's TT - UTC (69.184 s, no future leap seconds): ours are shifted by their difference before comparing (2039:
-15 s). Result (2026-12-11): every contact within 1 min of the printed minute (2019, 2032, 2004, 2012 also
within its rounding; 2039, a transit near the edge: C1 and greatest ~10-40 s later), the separations equal to 0.1".
"""
import math
import sys

sys.path.insert(0, "src")

# (planet, day of C1): (I, II, greatest, III, IV as printed, minimum separation ")
NASA = {("P:Mercury", "2019-11-11"): ("12:35", "12:37", "15:20", "18:02", "18:04", 75.9),
        ("P:Mercury", "2032-11-13"): ("06:41", "06:43", "08:54", "11:05", "11:07", 572.1),
        ("P:Mercury", "2039-11-07"): ("07:17", "07:21", "08:46", "10:12", "10:15", 822.3),
        ("P:Venus", "2004-06-08"): ("05:13", "05:33", "08:20", "11:07", "11:26", 626.9),
        ("P:Venus", "2012-06-05"): ("22:09", "22:27", "01:29", "04:32", "04:49", 554.4)}


def delta_t_nasa(year):
    """Delta T (s) of Espenak & Meeus' polynomial for 2005-2050 (NASA's eclipse and transit catalogs)."""
    t = year - 2000.0
    return 62.92 + 0.32217 * t + 0.005589 * t * t


def main():
    import spiceypy as spice
    from pysyzygos import eclipse as E, screen, transit as T
    screen.load_kernels(spice, ".")
    geo = T.GeoObserver(spice)
    bad = 0
    for (planet, day), ref in sorted(NASA.items(), key=lambda x: x[0][1]):
        et0 = spice.str2et(day + " 00:00 UTC")
        conj = T.conjunctions(spice, et0, et0 + 86400.0, planet)
        sol = T.solve(geo, planet, conj[0][0], E.sun_radius_km(), T.radius_km(spice, planet))
        year = int(day[:4])
        shift = -(delta_t_nasa(year) - 69.184) if year > 2026 else 0.0        # (past: Delta T measured, = ours)
        ours = [spice.et2utc(sol[k] + shift, "ISOC", 0)[11:19] for k in ("c1", "c2", "et_ca", "c3", "c4")]
        sep = math.degrees(sol["sep"]) * 3600.0
        ok = all(abs((int(o[:2]) * 60 + int(o[3:5]) + int(o[6:8]) / 60.0) - (int(r[:2]) * 60 + int(r[3:5]))
                     ) % 1440 <= 1.0 for o, r in zip(ours, ref[:5])) and abs(sep - ref[5]) <= 0.15
        bad += not ok
        print(f"{planet[2:]:8s} {day}  ours {' '.join(ours)}  {sep:6.1f}\"   NASA {' '.join(ref[:5])}  {ref[5]:6.1f}\"  "
              f"{'ok' if ok else 'DIFFERS'}")
    print("all within 1 min of the printed times" if not bad else f"{bad} differ")


if __name__ == "__main__":
    main()
