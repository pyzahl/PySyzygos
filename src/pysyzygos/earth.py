"""earth.py - the reference ellipsoid for geodetic coordinates: WGS84, as GPS positions and Occult's paths use.

Geodetic longitude, latitude and height (sites, shadow paths) are always converted with these constants, not with the
SPICE kernel's Earth radii (pck00010: a = 6378.1366 km, c = 6356.7519 km, the IAU values, each ~0.4 m off WGS84).
Shadow paths are the points on this ellipsoid's surface (height 0 m), like Occult's default output.
"""
from pysyzygos.constants import WGS84_A_KM as A_KM   # (constants.py)
from pysyzygos.constants import WGS84_F as F   # (constants.py)
from pysyzygos.constants import WGS84_C_KM as C_KM   # (constants.py)
NAME = "WGS84"
