"""observer.py - where an observation is made from: a site on a body's surface, or a body's centre.

    Site(spice, lat_deg, lon_deg, h_m, name="", body="earth")     a site on the Earth, Mars, ... (its Surface)
    Site.from_geo(spice, dict(lat=rad, lon=rad, alt=km), body)    the same from the search's obs_geo (radians, km)
    Centre(spice, body="earth")                                    a body's centre (the Earth's: published tables)

Every observer gives target(name, et): the astrometric J2000 vector from it to a body ('CN': light time from the
observer, as Gaia's star places), the J2000 position of the site from its body's centre (pos), the local vertical,
altitude and azimuth (sites only) and the north pole of its sky pictures (pole: None = the celestial pole).

A body's Surface (its reference ellipsoid and the meaning of latitude):
    Earth  WGS84 (earth.py; GPS heights), geodetic latitude, frame ITRF93 (the Earth's real rotation)
    other  the IAU ellipsoid of the planet constants kernel (pck: Mars 3396.19 x 3376.20 km), planetocentric latitude
           (as the rovers' positions are published), east longitude, frame IAU_<BODY>
SPICE's ellipsoid functions take any radii, so a site, a ground point or a path line works the same on every body.

The site's local axes keep the formulas of the code they replace, so results stay identical to the last bit
(owc_refs/observer_baseline): north = up x east (lunar.py, mars.py) or the explicit geodetic formula (search.py,
screen.py: north="explicit"; both are the same vector to ~1e-16).

Import-safe: SPICE is passed in.
"""
import math

import numpy as np


class Surface:
    """A body's reference ellipsoid (a, a, c km) with its body-fixed frame and centre (SPICE names), and how its
    latitude is meant: 'geodetic' (the Earth: the normal of the ellipsoid) or 'planetocentric' (from the centre)."""

    def __init__(self, body, center, frame, a_km, c_km, latitude, f=None):
        self.body, self.center, self.frame = body, center, frame
        self.a, self.c, self.latitude = float(a_km), float(c_km), latitude
        self.f = (self.a - self.c) / self.a if f is None else float(f)     # (the Earth: WGS84's own F, exact)

    @property
    def radii(self):
        return self.a, self.a, self.c

    def __repr__(self):
        return f"Surface({self.body}: {self.a:g} x {self.c:g} km, {self.latitude}, {self.frame})"


_SURFACES = {}
NAIF_CODES = {"mercury": 199, "venus": 299, "moon": 301, "mars": 499, "jupiter": 599, "saturn": 699, "uranus": 799,
              "neptune": 899, "pluto": 999}


def surface(spice, body="earth"):
    """The Surface of a body by name ('earth', 'mars', 'moon', ...): the Earth's WGS84, else the IAU ellipsoid of the
    planet constants kernel (loaded pck) in the frame IAU_<BODY>, planetocentric."""
    b = str(body or "earth").lower()
    if b not in _SURFACES:
        if b == "earth":
            from pysyzygos import earth
            _SURFACES[b] = Surface("earth", "EARTH", "ITRF93", earth.A_KM, earth.C_KM, "geodetic", f=earth.F)
        else:
            code = NAIF_CODES.get(b) or spice.bodn2c(b.upper())
            a, _, c = (float(x) for x in spice.bodvcd(code, "RADII", 3)[1])
            _SURFACES[b] = Surface(b, b.upper(), f"IAU_{b.upper()}", a, c, "planetocentric")
    return _SURFACES[b]


# Math: OB.1 (slide OB): a body-fixed point and its latitude, longitude and height on the body's ellipsoid.
def to_rec(spice, surf, lat, lon, h_km):
    """Body-fixed position (km) of latitude, east longitude (rad) and height above the ellipsoid (km)."""
    if surf.latitude == "geodetic":
        return np.asarray(spice.georec(lon, lat, h_km, surf.a, surf.f), float)
    u = np.asarray(spice.latrec(1.0, lon, lat), float)
    r0 = 1.0 / math.sqrt((u[0] ** 2 + u[1] ** 2) / surf.a ** 2 + u[2] ** 2 / surf.c ** 2)
    p = r0 * u
    return p + np.asarray(spice.surfnm(surf.a, surf.a, surf.c, p), float) * h_km


def from_rec(spice, surf, p):
    """(east longitude, latitude (rad), height above the ellipsoid (km)) of a body-fixed point: geodetic (recgeo)
    on the Earth; planetocentric elsewhere, the height along the normal of the ellipsoid's nearest point."""
    if surf.latitude == "geodetic":
        return spice.recgeo(p, surf.a, surf.f)
    p = np.asarray(p, float)
    near = np.asarray(spice.nearpt(p, surf.a, surf.a, surf.c)[0], float)
    h = float(np.linalg.norm(p - near)) * (1.0 if p @ p >= near @ near else -1.0)
    _, lon, lat = spice.reclat(near)
    return lon, lat, h


class Site:
    """An observer on a body's surface: latitude, east longitude (deg; geodetic on the Earth, planetocentric
    elsewhere) and height above the body's ellipsoid (m). Positions J2000 from the body's centre (km)."""
    kind = "site"

    def __init__(self, spice, lat_deg, lon_deg, h_m, name="", body="earth", north="cross", trig="math"):
        self.spice, self.name = spice, name
        self.lat, self.lon, self.h_m = float(lat_deg), float(lon_deg), float(h_m)
        self._setup(math.radians(lat_deg), math.radians(lon_deg), h_m / 1000.0, body, north, trig)

    @classmethod
    def from_geo(cls, spice, geo, body=None, north="explicit", name="", trig="math"):
        """A site from the search's obs_geo dict (lat, lon in radians, alt in km; optional 'body'), with exactly
        these numbers (no conversion through degrees)."""
        self = cls.__new__(cls)
        self.spice, self.name = spice, name
        self.lat, self.lon = math.degrees(geo["lat"]), math.degrees(geo["lon"])
        self.h_m = geo["alt"] * 1000.0
        self._setup(geo["lat"], geo["lon"], geo["alt"], body or geo.get("body") or "earth", north, trig)
        return self

    def _setup(self, lat, lon, h_km, body, north, trig="math"):
        self.surface = s = surface(self.spice, body)
        self.body, self.center, self.frame = s.body, s.center, s.frame
        if s.latitude == "geodetic":                     # the Earth: WGS84 geodetic (lunar.py, search.py, screen.py)
            cos, sin = (np.cos, np.sin) if trig == "numpy" else (math.cos, math.sin)   # (search.py: numpy's)
            self.itrf = np.asarray(self.spice.georec(lon, lat, h_km, s.a, s.f), float)
            self.up_itrf = np.array([cos(lat) * cos(lon), cos(lat) * sin(lon), sin(lat)])
            self.east_itrf = np.array([-sin(lon), cos(lon), 0.0])
            self.north_itrf = (np.array([-sin(lat) * cos(lon), -sin(lat) * sin(lon), cos(lat)])
                               if north == "explicit" else np.cross(self.up_itrf, self.east_itrf))
        else:                                            # planetocentric on the ellipsoid (mars.py)
            u = np.asarray(self.spice.latrec(1.0, lon, lat), float)
            r0 = 1.0 / math.sqrt((u[0] ** 2 + u[1] ** 2) / s.a ** 2 + u[2] ** 2 / s.c ** 2)   # the ellipsoid along u
            surf = r0 * u
            self.up_itrf = np.asarray(self.spice.surfnm(s.a, s.a, s.c, surf), float)    # the ellipsoid's normal
            self.itrf = surf + self.up_itrf * h_km
            self.east_itrf = np.cross([0.0, 0.0, 1.0], self.up_itrf)
            self.east_itrf /= np.linalg.norm(self.east_itrf)
            self.north_itrf = np.cross(self.up_itrf, self.east_itrf)
        self.radii = (s.a, s.c)

    # ------------------------------------------------------------------ positions
    def _rot(self, et):
        """Body-fixed -> J2000 at et."""
        return np.asarray(self.spice.pxform(self.frame, "J2000", float(et)), float)

    def pos(self, et):
        """The site from its body's centre (J2000, km)."""
        return self._rot(et) @ self.itrf

    def up(self, et):
        """The local vertical (J2000 unit vector)."""
        return self._rot(et) @ self.up_itrf

    def pole(self, et):
        """North of the site's sky pictures and position angles: None on the Earth (the celestial pole), else the
        body's north pole (J2000)."""
        return None if self.body == "earth" else self._rot(et)[:, 2]

    def target(self, name, et):
        """Astrometric (light time 'CN') J2000 vector site -> body (km), light time from the site."""
        v, _ = self.spice.spkcpo(name, float(et), "J2000", "OBSERVER", "CN", self.itrf, self.center, self.frame)
        return np.asarray(v[:3], float)

    def alt_az(self, et, d):
        """Geometric altitude and azimuth (deg; north 0, east 90) of the J2000 direction d (no refraction)."""
        R = self._rot(et)
        d = np.asarray(d, float) / np.linalg.norm(d)
        alt = math.degrees(math.asin(max(-1.0, min(1.0, float(d @ (R @ self.up_itrf))))))
        az = math.degrees(math.atan2(float(d @ (R @ self.east_itrf)), float(d @ (R @ self.north_itrf)))) % 360.0
        return alt, az


class Centre:
    """A body's centre as an observer (the Earth's: the geocentric times of published tables): astrometric
    vectors as Site.target."""
    kind = "geocentre"

    def __init__(self, spice, body="earth"):
        self.spice = spice
        self.center = surface(spice, body).center if str(body).lower() == "earth" else str(body).upper()

    def target(self, name, et):
        return np.asarray(self.spice.spkpos(name, float(et), "J2000", "CN", self.center)[0], float)
