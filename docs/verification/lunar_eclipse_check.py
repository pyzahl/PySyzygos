"""Lunar eclipses (lunareclipse.py) against NASA's Five Millennium Catalog of Lunar Eclipses (F. Espenak, J. Meeus;
eclipse.gsfc.nasa.gov/LEcat5/LE2001-2100.html; "Permission is freely granted to reproduce this data when accompanied by
an acknowledgment"): greatest eclipse (TD), penumbral and umbral magnitude, durations of the phases (min).

Run from the data folder: .venv/bin/python docs/verification/lunar_eclipse_check.py [--rule chauvenet]
Result (2026-12-11, Danjon): magnitudes within 0.0001, durations within 0.1 min, greatest eclipse within 1.1 s.
"""
import argparse
import sys

sys.path.insert(0, "src")

# date: (TD of greatest eclipse, pen. mag, umbral mag, pen. min, partial min, total min)   (NASA, as printed)
NASA = {"2021-05-26": ("11:19:53", 1.9540, 1.0095, 302.0, 187.4, 14.5),
        "2022-11-08": ("11:00:22", 2.4143, 1.3589, 353.9, 219.8, 85.0),
        "2023-05-05": ("17:24:05", 0.9636, -0.0457, 257.5, None, None),
        "2024-03-25": ("07:13:59", 0.9557, -0.1325, 279.1, None, None),
        "2025-03-14": ("06:59:56", 2.2595, 1.1784, 362.6, 218.3, 65.4),
        "2025-09-07": ("18:12:58", 2.3440, 1.3619, 326.7, 209.4, 82.1),
        "2026-03-03": ("11:34:52", 2.1838, 1.1507, 338.6, 207.2, 58.3),
        "2026-08-28": ("04:14:04", 1.9645, 0.9299, 337.8, 198.1, None),
        "2028-12-31": ("16:53:15", 2.2742, 1.2463, 336.2, 208.8, 71.3),
        "2029-06-26": ("03:23:22", 2.8266, 1.8436, 335.1, 219.5, 101.9)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rule", default="danjon", choices=["danjon", "chauvenet"])
    a = ap.parse_args()
    import spiceypy as spice
    from pysyzygos import lunareclipse as LE, screen
    screen.load_kernels(spice, ".")
    worst = dict(t=0.0, mag=0.0, dur=0.0)
    print(f"{'date':10s} {'dt max s':>8s} {'d pmag':>7s} {'d umag':>7s} {'d pen':>6s} {'d par':>6s} {'d tot':>6s}  (ours - NASA)")
    for day, (td, pm, um, pen, par, tot) in sorted(NASA.items()):
        et = spice.str2et(f"{day} {td} TDB")
        s = LE.solve(spice, et, rule=a.rule)
        d = lambda x, y: None if x is None or y is None else x - y
        dur = lambda k1, k2: None if s[k1] is None else (s[k2] - s[k1]) / 60.0
        row = [s["max"] - et, s["pmag"] - pm, s["umag"] - um, d(dur("p1", "p4"), pen), d(dur("u1", "u4"), par),
               d(dur("u2", "u3"), tot)]
        worst["t"] = max(worst["t"], abs(row[0]))
        worst["mag"] = max(worst["mag"], abs(row[1]), abs(row[2]))
        worst["dur"] = max([worst["dur"]] + [abs(x) for x in row[3:] if x is not None])
        f = lambda x, n: "     -" if x is None else f"{x:+.{n}f}"
        print(f"{day} {row[0]:+8.1f} {row[1]:+7.4f} {row[2]:+7.4f} {f(row[3], 1):>6s} {f(row[4], 1):>6s} {f(row[5], 1):>6s}")
    print(f"largest: greatest eclipse {worst['t']:.1f} s, magnitude {worst['mag']:.4f}, duration {worst['dur']:.1f} min")


if __name__ == "__main__":
    main()
