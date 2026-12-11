"""Baily's beads (beads.py): the sunlit gap between a synthetic lunar limb and the Sun's edge, the real contact moved by a
valley, the frames and their beads, the exposure formula, the picture. No SPICE, no LOLA: a stand-in observer with the
Moon moving across a far Sun, limb profiles as arrays."""
import _testtmp  # noqa: F401
import math, os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import beads as BB, eclipse as E

DIST, V = 370000.0, 0.9                                  # Moon km, km/s sideways (+y: east on the sky here)


class Obs:
    def target(self, name, et):
        return np.array([1.496e8, 0.0, 0.0]) if name == E.SUN else np.array([DIST, V * et, 0.0])


obs = Obs()
c, rho, s = BB.geometry(obs, 0.0)
assert abs(c[0]) < 1e-9 and abs(c[1]) < 1e-9 and 1700 < rho < 1750, (c, rho)  # centred: the Sun's radius at the Moon
pa = np.arange(0.0, 360.0, 0.05)
R_f = rho + 1.0                                          # a smooth Moon 1 km larger than the Sun there: total
assert np.allclose(BB.gap(c, rho, pa, np.full(len(pa), R_f)), -1.0)
# the Moon's centre moves +y; the Sun's centre seen from it -y: sunlight comes back on that side (C3)
t_flat = BB.real_contact(obs, 0.0, pa, np.full(len(pa), R_f), "total", "c3", span=3.0)
c3, _, _ = BB.geometry(obs, t_flat)
assert abs(np.hypot(*c3) - 1.0) < 1e-3, c3                # |c| + rho = R_f
pa_c = math.degrees(math.atan2(c3[0], c3[1])) % 360.0
prof = np.full(len(pa), R_f)
valley = np.abs(((pa - pa_c + 180) % 360) - 180) < 0.3
prof[valley] -= 0.5                                      # a valley 0.5 km deep at the contact: light earlier
t_val = BB.real_contact(obs, 0.0, pa, prof, "total", "c3", span=3.0)
assert t_val < t_flat - 0.3, (t_val, t_flat)
fr = BB.frame(obs, t_val + 0.2, pa, prof, "total")
assert len(fr["beads"]) == 1 and abs(fr["beads"][0][0] - pa_c) < 0.3                 # one bead, in the valley
st = BB.stretches(obs, t_val + 0.2, pa, prof)
assert st[0] == 1 and st[2] == 0.0                     # the smooth limb still covers all: light in the valley only
assert len(BB.frame(obs, t_val - 0.2, pa, prof, "total")["beads"]) == 0
assert BB.segments(np.array([1, 1, 0, 1, 0, 0, 1], bool)) == [(0, 2), (3, 4), (6, 7)]
# exposures: t = N^2 / (ISO 2^Q): f/10, ISO 100, Q 12 -> 1/4096 s -> 1/4000; a low Sun lengthens them
ex = dict(BB.exposures(10.0, isos=(100,), sun_alt=90.0))
assert ex["Baily's beads, diamond ring"][100] == "1/4000 s" and ex["outer corona (4 R)"][100] == "2 s"
low = dict(BB.exposures(10.0, isos=(100,), sun_alt=8.0))
assert low["corona 1 R"][100] != ex["corona 1 R"][100]
# the picture
win = np.abs(((pa - pa_c + 180) % 360) - 180) <= BB.WINDOW_DEG
A = dict(kind="total")
for k, frames in (("c2", BB.FRAMES_C2), ("c3", BB.FRAMES_C3)):
    A[k] = dict(real=t_val, smooth=t_flat, pa_c=pa_c, beads_from=t_val, beads_to=t_val + 1.0, n_max=1)
    A["frames_" + k] = [BB.frame(obs, t_val + dt, pa[win], prof[win], "total") | dict(dt=dt) for dt in frames]
    A["pa_" + k], A["prof_" + k] = pa[win], prof[win]
svg = BB.svg(A, "Baily's <test>", "sub", lambda t: f"2024-04-08T18:40:{t:05.2f}",
             eq=dict(site=("20 cm f/5.0", 5.0), sun_alt=40.0))
import xml.dom.minidom
xml.dom.minidom.parseString(svg)
for want in ("Baily's &lt;test>", "solar filter", "ISO 400", "1/4000 s", "C2 ", "C3 ", "beads 1.0 s", "clipPath",
             "The limb around C2", "The limb around C3", "20 cm f/5.0", ">f/8<", ">f/10<", "Sun at 40°"):
    assert want in svg, want
ann = BB.svg(dict(A, kind="annular"), "a", "b", lambda t: "2023-10-14T16:34:35.00")
assert "never safe" in ann and "Exposures" not in ann
plain = BB.svg(A, "t", "s", lambda t: "2024-04-08T18:40:00.00")      # no site telescope: f/8 and f/10 only
assert ">f/8<" in plain and "f/5.0" not in plain and len(BB.exposure_columns()) == 4 and len(BB.exposure_columns(dict(site=("x", 5.0)))) == 6
print("BEADS TESTS PASSED")
