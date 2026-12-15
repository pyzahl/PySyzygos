"""observer.py - where an observation is made from: a site on a body's surface, or a body's center.

    Site(spice, lat_deg, lon_deg, h_m, name="", body="earth")     a site on the Earth, Mars, ... (its Surface)
    Site.from_geo(spice, dict(lat=rad, lon=rad, alt=km), body)    the same from the search's obs_geo (radians, km)
    Centre(spice, body="earth")                                    a body's center (the Earth's: published tables)

Every observer gives target(name, et): the astrometric J2000 vector from it to a body ('CN': light time from the
observer, as Gaia's star places), the J2000 position of the site from its body's center (pos), the local vertical,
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
    """A body's reference ellipsoid (a, a, c km) with its body-fixed frame and center (SPICE names), and how its
    latitude is meant: 'geodetic' (the Earth: the normal of the ellipsoid) or 'planetocentric' (from the center)."""

    def __init__(self, body, center, frame, a_km, c_km, latitude, f=None):
        """A body's surface.

        body: str, lower-case name ('earth', 'mars', 'space')
        center: str, SPICE name of its center ('EARTH', 'MARS', a spacecraft alias)
        frame: str, its body-fixed frame ('ITRF93', 'IAU_MARS', 'J2000' in space)
        a_km, c_km: float, km, equatorial and polar radius (0 in space)
        latitude: str, 'geodetic', 'planetocentric' or 'none'
        f: float or None, flattening (None: (a - c) / a; the Earth passes WGS84's own)
        """
        self.body, self.center, self.frame = body, center, frame
        self.a, self.c, self.latitude = float(a_km), float(c_km), latitude
        self.f = (float(f) if f is not None else (self.a - self.c) / self.a if self.a else 0.0)   # (Earth: WGS84's F)

    @property
    def radii(self):
        """The ellipsoid's semi-axes for SPICE's ellipsoid functions.

        Returns: (a, a, c) floats, km
        """
        return self.a, self.a, self.c

    def __repr__(self):
        """Short text for logs.

        Returns: str
        """
        return f"Surface({self.body}: {self.a:g} x {self.c:g} km, {self.latitude}, {self.frame})"


_SURFACES = {}
NAIF_CODES = {"mercury": 199, "venus": 299, "moon": 301, "mars": 499, "jupiter": 599, "saturn": 699, "uranus": 799,
              "neptune": 899, "pluto": 999}


def surface(spice, body="earth"):
    """The Surface of a body by name ('earth', 'mars', 'moon', ...): the Earth's WGS84, else the IAU ellipsoid of the
    planet constants kernel (loaded pck) in the frame IAU_<BODY>, planetocentric.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
        (a pck with the body's RADII for bodies other than the Earth)
    body: str, body name (case ignored; None = 'earth')
    Returns: Surface (cached per body)
    """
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
    """Body-fixed position (km) of latitude, east longitude (rad) and height above the ellipsoid (km).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    surf: Surface
    lat, lon: float, rad (geodetic or planetocentric as surf.latitude; east longitude)
    h_km: float, km, height above the ellipsoid
    Returns: (3,) float, km, body-fixed (surf.frame)
    """
    if surf.latitude == "geodetic":
        return np.asarray(spice.georec(lon, lat, h_km, surf.a, surf.f), float)
    u = np.asarray(spice.latrec(1.0, lon, lat), float)
    r0 = 1.0 / math.sqrt((u[0] ** 2 + u[1] ** 2) / surf.a ** 2 + u[2] ** 2 / surf.c ** 2)
    p = r0 * u
    return p + np.asarray(spice.surfnm(surf.a, surf.a, surf.c, p), float) * h_km


def from_rec(spice, surf, p):
    """(east longitude, latitude (rad), height above the ellipsoid (km)) of a body-fixed point: geodetic (recgeo)
    on the Earth; planetocentric elsewhere, the height along the normal of the ellipsoid's nearest point.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    surf: Surface
    p: (3,) float, km, body-fixed point
    Returns: (lon, lat, h): float rad, float rad, float km
    """
    if surf.latitude == "geodetic":
        return spice.recgeo(p, surf.a, surf.f)
    p = np.asarray(p, float)
    near = np.asarray(spice.nearpt(p, surf.a, surf.a, surf.c)[0], float)
    h = float(np.linalg.norm(p - near)) * (1.0 if p @ p >= near @ near else -1.0)
    _, lon, lat = spice.reclat(near)
    return lon, lat, h


class Site:
    """An observer on a body's surface: latitude, east longitude (deg; geodetic on the Earth, planetocentric
    elsewhere) and height above the body's ellipsoid (m). Positions J2000 from the body's center (km)."""
    kind = "site"

    def __init__(self, spice, lat_deg, lon_deg, h_m, name="", body="earth", north="cross", trig="math"):
        """A site on a body's surface.

        spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
        lat_deg, lon_deg: float, deg (east +; geodetic on the Earth, planetocentric elsewhere)
        h_m: float, m, height above the body's ellipsoid (the Earth: WGS84, so MSL + geoid)
        name: str, the site's name
        body: str, 'earth', 'mars', ...
        north: 'cross' (up x east) or 'explicit' (geodetic formula): kept per origin for bit-identical results
        trig: 'math' or 'numpy' trig functions (the same reason)
        """
        self.spice, self.name = spice, name
        self.lat, self.lon, self.h_m = float(lat_deg), float(lon_deg), float(h_m)
        self._setup(math.radians(lat_deg), math.radians(lon_deg), h_m / 1000.0, body, north, trig)

    @classmethod
    def from_geo(cls, spice, geo, body=None, north="explicit", name="", trig="math"):
        """A site from the search's obs_geo dict (lat, lon in radians, alt in km; optional 'body'), with exactly
        these numbers (no conversion through degrees).

        spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
        geo: dict(lat, lon float rad, alt float km[, body str])
        body: str or None (None: geo's, else 'earth')
        north, trig, name: as Site()
        Returns: Site
        """
        self = cls.__new__(cls)
        self.spice, self.name = spice, name
        self.lat, self.lon = math.degrees(geo["lat"]), math.degrees(geo["lon"])
        self.h_m = geo["alt"] * 1000.0
        self._setup(geo["lat"], geo["lon"], geo["alt"], body or geo.get("body") or "earth", north, trig)
        return self

    def _setup(self, lat, lon, h_km, body, north, trig="math"):
        """The body-fixed position and local axes (called by __init__ and from_geo).

        lat, lon: float, rad
        h_km: float, km
        body: str
        north, trig: as Site()
        Returns: None (sets surface, body, center, frame, itrf, up_itrf, east_itrf, north_itrf, radii)
        """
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
        """Body-fixed -> J2000 at et.

        et: float, ET (TDB seconds past J2000)
        Returns: (3, 3) float rotation
        """
        return np.asarray(self.spice.pxform(self.frame, "J2000", float(et)), float)

    def pos(self, et):
        """The site from its body's center (J2000, km).

        et: float, ET (TDB seconds past J2000)
        Returns: (3,) float, km
        """
        return self._rot(et) @ self.itrf

    def up(self, et):
        """The local vertical (J2000 unit vector).

        et: float, ET (TDB seconds past J2000)
        Returns: (3,) float
        """
        return self._rot(et) @ self.up_itrf

    def pole(self, et):
        """North of the site's sky pictures and position angles: None on the Earth (the celestial pole), else the
        body's north pole (J2000).

        et: float, ET (TDB seconds past J2000)
        Returns: (3,) float or None
        """
        return None if self.body == "earth" else self._rot(et)[:, 2]

    def target(self, name, et):
        """Astrometric (light time 'CN') J2000 vector site -> body (km), light time from the site.

        name: str, SPICE name of the body ('MOON', 'SUN', an asteroid alias)
        et: float, ET (TDB seconds past J2000) at the observer
        Returns: (3,) float, km
        """
        v, _ = self.spice.spkcpo(name, float(et), "J2000", "OBSERVER", "CN", self.itrf, self.center, self.frame)
        return np.asarray(v[:3], float)

    def alt_az(self, et, d):
        """Geometric altitude and azimuth (deg; north 0, east 90) of the J2000 direction d (no refraction).

        et: float, ET (TDB seconds past J2000)
        d: (3,) float, J2000 direction (any length)
        Returns: (alt, az): float deg, float deg
        """
        R = self._rot(et)
        d = np.asarray(d, float) / np.linalg.norm(d)
        alt = math.degrees(math.asin(max(-1.0, min(1.0, float(d @ (R @ self.up_itrf))))))
        az = math.degrees(math.atan2(float(d @ (R @ self.east_itrf)), float(d @ (R @ self.north_itrf)))) % 360.0
        return alt, az


class Centre:
    """A body's center as an observer (the Earth's: the geocentric times of published tables): astrometric
    vectors as Site.target."""
    kind = "geocentre"

    def __init__(self, spice, body="earth"):
        """The center of a body as the observer.

        spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
        body: str, body name ('earth' -> 'EARTH'; others upper-cased as SPICE names)
        """
        self.spice = spice
        self.center = surface(spice, body).center if str(body).lower() == "earth" else str(body).upper()

    def target(self, name, et):
        """Astrometric (light time 'CN') J2000 vector center -> body (km).

        name: str, SPICE name of the body
        et: float, ET (TDB seconds past J2000)
        Returns: (3,) float, km
        """
        return np.asarray(self.spice.spkpos(name, float(et), "J2000", "CN", self.center)[0], float)


class Space:
    """An observer in space: a spacecraft or an own orbit, as a SPICE body (spacecraft.load gives its name). It is
    its own center: position 0 in the frame J2000, light times from it. No surface, no horizon: altitudes are 90 deg,
    visibility is the Sun's elongation within [elong_min, elong_max] and the line of sight clear of the Earth, the
    Moon and the body it orbits (`visible`)."""
    kind = "space"
    body = "space"
    frame = "J2000"

    def __init__(self, spice, name, label="", elong=(0.0, 180.0), near="EARTH"):
        """An observer in space.

        spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
        name: str, SPICE name of the observer (spacecraft.load's alias, e.g. 'OBSERVER JWST')
        label: str, name shown in results (default name)
        elong: (min, max) floats, deg, the Sun elongations it may observe at
        near: str, SPICE name of the body it orbits (blocks the view besides the Earth and the Moon)
        """
        self.spice, self.center, self.name = spice, name, label or name
        self.surface = Surface("space", name, "J2000", 0.0, 0.0, "none")
        self.itrf = np.zeros(3)
        self.elong = (float(elong[0]), float(elong[1]))
        self.blockers = list(dict.fromkeys([str(near).upper(), "EARTH", "MOON"]))
        self.lat = self.lon = self.h_m = 0.0

    def _rot(self, et):
        """Identity: the observer's frame is J2000.

        et: float, ET (TDB seconds past J2000)
        Returns: (3, 3) float identity
        """
        return np.eye(3)

    def pos(self, et):
        """Zero: the observer is its own center.

        et: float, ET (TDB seconds past J2000)
        Returns: (3,) float zeros
        """
        return np.zeros(3)

    def pole(self, et):
        """None: sky pictures use the celestial pole.

        et: float, ET (TDB seconds past J2000)
        Returns: None
        """
        return None

    def target(self, name, et):
        """Astrometric (light time 'CN') J2000 vector observer -> body (km).

        name: str, SPICE name of the body
        et: float, ET (TDB seconds past J2000)
        Returns: (3,) float, km
        """
        return np.asarray(self.spice.spkpos(name, float(et), "J2000", "CN", self.center)[0], float)

    def alt_az(self, et, d):
        """No horizon in space: always (90, 0).

        et: float, ET (TDB seconds past J2000)
        d: (3,) float, J2000 direction (any length)
        Returns: (90.0, 0.0)
        """
        return 90.0, 0.0

    def visible(self, et, d):
        """(ok, sun elongation deg, blocked by: body name or ''): the star direction d (J2000) seen from here.

        et: float, ET (TDB seconds past J2000)
        d: (3,) float, J2000 direction (any length)
        Returns: (ok bool, elongation float deg, blocker str)
        """
        return sky_clear(self.spice, self.center, et, d, self.elong, self.blockers)


# Math: SC.2 (slide SC): visible from space: the Sun's elongation and no body in front.
def sky_clear(spice, center, et, d, elong, blockers):
    """(ok, sun elongation deg, blocked by: body name or ''): the star direction d (J2000) seen from the observer
    center (SPICE name) at et: the Sun's elongation inside elong (min, max deg), no body of blockers in front
    (angular radius + SPACE_LIMB_PAD_DEG).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    center: str, SPICE name of the observer
    et: float, ET (TDB seconds past J2000)
    d: (3,) float, J2000 direction (any length)
    elong: (min, max) floats, deg
    blockers: list of str, SPICE names of bodies that can be in front
    Returns: (ok bool, elongation float deg, blocker str)
    """
    from pysyzygos.constants import SPACE_LIMB_PAD_DEG
    d = np.asarray(d, float) / np.linalg.norm(d)
    look = lambda b: np.asarray(spice.spkpos(b, float(et), "J2000", "CN", center)[0], float)
    sun = look("SUN")
    e = math.degrees(math.acos(max(-1.0, min(1.0, float(d @ sun) / float(np.linalg.norm(sun))))))
    if not (elong[0] <= e <= elong[1]):
        return False, e, ""
    for b in blockers:
        try:
            v = look(b)
            r = float(surface(spice, b.lower()).a)
        except Exception:                             # (a body without radii or ephemeris here: not in the way)
            continue
        dist = float(np.linalg.norm(v))
        if dist <= r:
            continue
        ang = math.degrees(math.acos(max(-1.0, min(1.0, float(d @ v) / dist))))
        if ang < math.degrees(math.asin(r / dist)) + SPACE_LIMB_PAD_DEG and float(d @ v) > 0:
            return False, e, b
    return True, e, ""


def from_site(spice, site, et0=None, et1=None, cache_dir=".", name="", log=print, north="cross", trig="math",
              fetch=True):
    """The observer of a sites.py entry: Site on the Earth or another body (key body), or Space (body 'space':
    spacecraft or orbit; its SPK is built and loaded for [et0, et1]).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    site: dict, a sites.py entry (lat, lon deg, ele / ele_wgs84 m, body; space: spacecraft or orbit keys)
    et0, et1: float, ET (TDB seconds past J2000) or None, the window (space: the span of its SPK)
    cache_dir: str, folder of the spacecraft SPK cache
    name: str, the observer's name
    log: callable(str), progress lines
    north, trig: as Site()
    fetch: bool, space: may ask JPL Horizons (False: cached files only)
    Returns: Site or Space
    """
    body = str(site.get("body", "earth")).lower()
    if body == "space":
        from pysyzygos import spacecraft as SC
        alias = SC.load(spice, site, et0, et1, cache_dir, log=log, fetch=fetch)
        return Space(spice, alias, label=name or SC.describe(site), elong=SC.elong_limits(site),
                     near=SC.center_body(site))
    h = float(site.get("ele_wgs84", site.get("ele", 0.0)) or 0.0)
    return Site(spice, float(site["lat"]), float(site["lon"]), h, name=name, body=body, north=north, trig=trig)
