"""Lunar limb profile (limb.py) and the contacts on it (lunar.profile_crossings / on_profile), on a synthetic LOLA-like
grid: a flat Moon 0.5 km above the 1737.4 km sphere with one 6 km mountain at a known place. The profile's radius,
the mountain seen also from behind the limb (the highest terrain along the line of sight), and D/R on the profile for a
Moon moving in a straight line (analytic times). No SPICE: stand-ins for the observer and pxform."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import limb, lunar

PPD = 4                                                   # 0.25 deg pixels (the real one: 64)
lines, samples = 180 * PPD, 360 * PPD
a = np.full((lines, samples), 1000, "<i2")                # 1000 x 0.5 m = 0.5 km everywhere


def put(lon, lat, km, r=1):
    i = int((90 - lat) * PPD)
    j = int(lon * PPD) % samples
    a[i - r:i + r + 1, j - r:j + r + 1] = int(km / 0.0005)


put(90.0, 10.0, 6.0)                                      # a mountain right on the limb (PA ~80 deg, see below)
put(93.0, -20.0, 6.0)                                     # one 3 deg behind the limb (PA ~110 deg)
path = os.path.join(tempfile.mkdtemp(), "grid.img")
a.tofile(path)


class H:
    sources = [limb.Grid(path, PPD, lines, samples)]
    name = "synthetic"

    @staticmethod
    def height(lon, lat):
        return H.sources[0].height(lon, lat)


# the star direction along +x, the Moon's frame = J2000 (identity): north = +z, east = +y; PA 90 = lon 90, lat 0
s = np.array([1.0, 0.0, 0.0])
R = np.eye(3)
assert abs(H.height(np.array([45.0]), np.array([0.0]))[0] - 0.5) < 1e-9

# flat parts: radius = 1737.4 + 0.5 at D = 0
r, d = limb.profile(H, R, s, [200.0, 300.0])
assert np.allclose(r, limb.R0_KM + 0.5, atol=1e-6) and np.allclose(d, 0.0, atol=0.3), (r, d)

# the mountain on the limb: lat 10 at lon 90 = PA 90 - 10 = 80 deg
r, _ = limb.profile(H, R, s, [80.0])
assert r[0] > limb.R0_KM + 5.9, r
# the mountain 3 deg behind the limb, 6 km high: (R0 + 6) cos 3 deg = R0 + 3.6 km above the flat 0.5 km
r, d = limb.profile(H, R, s, [110.0])
# (the 0.25 deg test pixel puts it 2.75 deg behind; the radius is the peak's, projected: (R0 + 6) cos D)
assert 2.5 < abs(d[0]) < 3.3 and abs(r[0] - (limb.R0_KM + 6.0) * math.cos(math.radians(d[0]))) < 0.05, (r, d)
assert r[0] > limb.R0_KM + 3.5
assert abs(limb.limb_height(H, R, s, [200.0])[0] - 0.5) < 1e-6


# contacts on the profile: the Moon at distance D along x, moving in y (east) at v km/s, star ray offset b in z
class Line:
    def __init__(self, b, v=0.6, D=384400.0, t0=1000.0):
        self.b, self.v, self.D, self.t0 = b, v, D, t0

    def target(self, name, et):
        return np.array([self.D, self.v * (et - self.t0), self.b])


class Spice:
    @staticmethod
    def pxform(a_, b_, et):
        return np.eye(3)


limb.orientation = lambda spice, obs, et: np.eye(3)       # stand-in: the Moon's frame = J2000
for b in (0.0, 1200.0):                                   # central and at PA ~ 225 / 315 (flat parts)
    obs = Line(b)
    et_ca, dmin = lunar.closest(obs, s, 1000.0 + 20.0, 600.0)
    res = lunar.on_profile(Spice, obs, s, et_ca, dmin, H)
    assert res is not None
    D, Rr, xs, graze = res
    half = math.sqrt((limb.R0_KM + 0.5) ** 2 - b ** 2) / obs.v
    assert abs(D["et"] - (1000 - half)) < 1e-2 and abs(Rr["et"] - (1000 + half)) < 1e-2, (b, D, Rr, half)
    assert abs(D["limb_h_km"] - 0.5) < 1e-3 and not graze and len(xs) == 2

# a ray passing above the flat limb but through the on-limb mountain: a graze (inner sphere not reached), D and R
# over the mountain only. The mountain spans PA ~79.7-80.3 deg at the limb; aim the track through it.
pa = math.radians(80.0)
rr = limb.R0_KM + 2.0                                     # 2 km above the flat limb, below the 6 km peak
obs = Line(0.0)


class Tangent:                                            # the star's offset moves along the limb's tangent at PA 80
    def target(self, name, et):
        t = (et - 1000.0) * 0.3                           # km along the tangent
        # centre -> star perpendicular offset = rr*(cos pa, sin pa) + t*(-sin pa, cos pa) in (north z, east y)
        z = rr * math.cos(pa) - t * math.sin(pa)
        y = rr * math.sin(pa) + t * math.cos(pa)
        return np.array([384400.0, -y, -z])               # Moon centre = - (star offset) in the sky plane


tg = Tangent()
et_ca, dmin = lunar.closest(tg, s, 1000.0, 300.0)
res = lunar.on_profile(Spice, tg, s, et_ca, dmin, H)
assert res is not None and res[3] is True, res              # a graze
D, Rr, xs, _ = res
# the test mountain is 3 pixels (0.75 deg, ~23 km) wide: above 2 km for ~25 km of track at 0.3 km/s
assert D["et"] < 1000.0 < Rr["et"] and 50.0 < Rr["et"] - D["et"] < 120.0, (D, Rr)
assert abs(D["limb_h_km"] - 2.0) < 0.1 and abs(Rr["limb_h_km"] - 2.0) < 0.1 and len(xs) == 2
# passing above the mountain too: no occultation
rr = limb.R0_KM + 7.0
assert lunar.on_profile(Spice, Tangent(), s, *lunar.closest(Tangent(), s, 1000.0, 300.0), H) is None
print("LIMB TESTS PASSED")
