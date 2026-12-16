"""limb.py - the Moon's limb profile from LRO LOLA heights (Moon phase 2).

Data (one download each into <data folder>/moon/; `pysyzygos limb status|add|remove`):
- NAIF's lunar orientation: moon_pa_de440_200625.bpc (DE440 principal-axis frame, 1550-2650) and the frame kernel
  moon_de440_250416.tf, whose MOON_ME is DE440's orientation in the DE421 mean-Earth/polar-axis frame: the frame of
  the LOLA grids.
- LOLA's global gridded heights (LRO LOLA GDR, PDS): LDEM_64 = 64 pixels per degree (~0.47 km on the surface), 16-bit
  integers x 0.5 m above the 1737.4 km reference sphere, simple cylindrical from 90 N and 0 E (pixel centres at
  (j + 0.5)/64 deg). Finer grids (128 .. 1024 px/deg; Occult uses the 1/512 grid) can be layered on later: `Heights`
  takes a list of sources, the first covering a point answers.

The profile (`profile`): for a star direction s (the occultation's ray; the star at infinity, so the projection
along s is exact), the Moon's centre of mass at the light-time corrected position and orientation, and position
angles P around the limb (north through east, in the sky plane perpendicular to s): the limb's distance from the
centre at P is the largest (R + h) cos D over the surface points u = cos D (cos P n + sin P e) + sin D s, D within
+-DMAX (the highest terrain along the line of sight; heights up to ~10 km are tangent within ~6 deg of the mean limb).
LOLA's heights are about the centre of mass, so the ~2 km offset between the centres of mass and figure is in it.
"""
import json
import math
import os
import sys
import time

import numpy as np

from pysyzygos.constants import C_KM_S

from pysyzygos import urls as U
from pysyzygos.version import __version__

DIR = "moon"
from pysyzygos.constants import MOON_RADIUS_KM as R0_KM   # (constants.py)
DMAX_DEG = 6.5                         # depth scanned across the limb: 10.8 km peaks are tangent within 6.4 deg
KERNELS = ("moon_pa_de440_200625.bpc", "moon_de440_250416.tf")
FRAME = "MOON_ME"
GRIDS = {64: dict(file="ldem_64.img", lines=11520, samples=23040, bytes=530841600)}   # finer: later (add-ons)
DEFAULT_GRID = 64


def folder(home="."):
    """The limb data's folder in the data folder (moon/).

    home: str, the data folder
    Returns: str
    """
    return os.path.join(home, DIR)


# ----------------------------------------------------------------------------------------------- data
def status(home="."):
    """What is installed: the lunar kernels and each LOLA grid.

    home: str, the data folder
    Returns: dict(kernels bool, grids {ppd int: bool}, ok bool)
    """
    d = folder(home)
    k = [os.path.isfile(os.path.join(d, f)) for f in KERNELS]
    g = {ppd: os.path.isfile(os.path.join(d, x["file"])) and os.path.getsize(os.path.join(d, x["file"])) == x["bytes"]
         for ppd, x in GRIDS.items()}
    return dict(kernels=all(k), grids=g, ok=all(k) and any(g.values()))


def installed(home="."):
    """True if the kernels and at least one grid are installed.

    home: str, the data folder
    Returns: bool
    """
    return status(home)["ok"]


def add(home=".", ppd=DEFAULT_GRID, log=print):
    """Download the lunar kernels and the LOLA grid (resumable; the grid is checked by its size).

    home: str, the data folder
    ppd: int, pixels per degree of the grid (GRIDS key)
    log: callable(str), progress lines
    Returns: None
    """
    from pysyzygos.gaia_local import _fetch_resume
    from pysyzygos import net
    d = folder(home)
    os.makedirs(d, exist_ok=True)
    for name, url in zip(KERNELS, (U.URL_NAIF_MOON_PA, U.URL_NAIF_MOON_FK)):
        p = os.path.join(d, name)
        if not os.path.isfile(p):
            log(f"limb: downloading {name}")
            with net.urlopen(url, timeout=120) as r:
                data = r.read()
            with open(p + ".tmp", "wb") as f:
                f.write(data)
            os.replace(p + ".tmp", p)
    g = GRIDS[ppd]
    p = os.path.join(d, g["file"])
    if not (os.path.isfile(p) and os.path.getsize(p) == g["bytes"]):
        log(f"limb: downloading LOLA {g['file']} ({g['bytes'] / 1e6:.0f} MB)")
        part = p + ".part"
        _fetch_resume(U.URL_LOLA_GDR + g["file"], g["bytes"], part)
        os.replace(part, p)
    with open(os.path.join(d, "limb.json"), "w") as f:
        json.dump(dict(version=__version__, grids=[ppd], kernels=list(KERNELS),
                       built=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), f)
    log(f"limb: ready ({d})")


def remove(home="."):
    """Delete the limb data (the whole moon/ folder).

    home: str, the data folder
    Returns: None
    """
    import shutil
    shutil.rmtree(folder(home), ignore_errors=True)


def load_kernels(spice, home="."):
    """Load the lunar orientation kernels (MOON_ME frame) into SPICE.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    home: str, the data folder
    Returns: None
    """
    for k in KERNELS:
        spice.furnsh(os.path.join(folder(home), k))


# ----------------------------------------------------------------------------------------------- heights
class Grid:
    """A global LOLA grid (simple cylindrical, pixel registered), memory-mapped; heights in km above R0_KM."""

    def __init__(self, path, ppd, lines, samples):
        """Memory-map one LOLA grid file.

        path: str, the .img file (int16 little-endian, 0.5 m units)
        ppd: int, pixels per degree
        lines, samples: int, the grid's rows and columns
        """
        self.ppd, self.lines, self.samples = ppd, lines, samples
        self.a = np.memmap(path, dtype="<i2", mode="r", shape=(lines, samples))

    def height(self, lon_deg, lat_deg):
        """Bilinear height (km) at east longitudes / latitudes in degrees (arrays).

        lon_deg, lat_deg: float or ndarray, deg (east longitude)
        Returns: float ndarray (as the inputs), km above R0_KM
        """
        x = (np.mod(lon_deg, 360.0) * self.ppd) - 0.5                 # sample coordinate (pixel centres)
        y = (90.0 - np.asarray(lat_deg, float)) * self.ppd - 0.5      # line coordinate
        y = np.clip(y, 0.0, self.lines - 1.000001)
        x0 = np.floor(x).astype(np.int64)
        y0 = np.floor(y).astype(np.int64)
        fx, fy = x - x0, y - y0
        x0 %= self.samples
        x1 = (x0 + 1) % self.samples
        y1 = np.minimum(y0 + 1, self.lines - 1)
        a = self.a
        h = ((a[y0, x0] * (1 - fx) + a[y0, x1] * fx) * (1 - fy) + (a[y1, x0] * (1 - fx) + a[y1, x1] * fx) * fy)
        return h * 0.0005                                             # DN x 0.5 m -> km


class Heights:
    """Layered height sources (finest first); now the global grid only."""

    def __init__(self, home=".", ppd=DEFAULT_GRID):
        """The height sources of the data folder (now the one global grid).

        home: str, the data folder
        ppd: int, pixels per degree of the grid
        """
        g = GRIDS[ppd]
        self.sources = [Grid(os.path.join(folder(home), g["file"]), ppd, g["lines"], g["samples"])]
        self.name = f"LOLA LDEM_{ppd}"

    def height(self, lon_deg, lat_deg):
        """Height (km above R0_KM) from the finest source (now the global grid).

        lon_deg, lat_deg: float or ndarray, deg (east longitude)
        Returns: float ndarray, km
        """
        return self.sources[0].height(lon_deg, lat_deg)


_HEIGHTS = {}


def heights(home="."):
    """The Heights of the data folder, opened once per process.

    home: str, the data folder
    Returns: Heights
    """
    if home not in _HEIGHTS:
        _HEIGHTS[home] = Heights(home)
    return _HEIGHTS[home]


# ----------------------------------------------------------------------------------------------- profile
def sky_axes(s):
    """North and east unit vectors in the plane perpendicular to the direction s (as lunar.sky_axes).

    s: (3,) float, J2000 direction (any length)
    Returns: (north, east): two (3,) float unit vectors
    """
    s = np.asarray(s, float) / np.linalg.norm(s)
    e = np.cross([0.0, 0.0, 1.0], s)
    e /= np.linalg.norm(e)
    return np.cross(s, e), e


def orientation(spice, obs, et):
    """J2000 -> MOON_ME rotation at the time the light left the Moon (light time from the observer).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    obs: observer (observer.Site, Centre or Space): obs.target(name, et) -> (3,) float km J2000 vector
        observer -> body, light time 'CN' from the observer
    et: float, ET (TDB seconds past J2000) at the observer
    Returns: (3, 3) float rotation
    """
    M = obs.target("MOON", et)
    lt = float(np.linalg.norm(M)) / C_KM_S
    return np.asarray(spice.pxform("J2000", FRAME, et - lt), float)


# Math: ML.1, ML.2 (slide ML): the limb = the highest terrain along the line of sight, per position angle.
def profile(H, R, s, pa_deg, dmax_deg=DMAX_DEG, d_step_deg=None):
    """Limb radius (km from the centre of mass, in the plane perpendicular to s) at the position angles pa_deg
    (array, deg): max over D of (R0 + h) cos D. R: J2000 -> MOON_ME rotation; s: the star's direction (J2000).

    H: Heights, the layered height sources
    R: (3, 3) float, rotation J2000 -> MOON_ME (orientation)
    s: (3,) float, J2000 unit vector toward the star (corrected direction: astrometry.corrected_star_dir)
    pa_deg: (n,) float, deg, position angles
    dmax_deg: float, deg, the libration-in-depth range searched (+-)
    d_step_deg: float or None, deg, its step (None: one grid pixel)
    Returns: (radius (n,) float km, D (n,) float deg of the highest point)
    """
    pa = np.radians(np.atleast_1d(np.asarray(pa_deg, float)))
    step = d_step_deg or 1.0 / H.sources[0].ppd                     # one grid pixel
    D = np.radians(np.arange(-dmax_deg, dmax_deg + 1e-9, step))
    n, e = sky_axes(s)
    s = np.asarray(s, float) / np.linalg.norm(s)
    # directions u(P, D) in J2000, then in the Moon's frame
    rim = np.cos(pa)[:, None] * n + np.sin(pa)[:, None] * e                          # (P, 3)
    u = np.cos(D)[None, :, None] * rim[:, None, :] + np.sin(D)[None, :, None] * s     # (P, D, 3)
    v = u @ R.T
    lon = np.degrees(np.arctan2(v[..., 1], v[..., 0]))
    lat = np.degrees(np.arcsin(np.clip(v[..., 2], -1, 1)))
    h = H.height(lon, lat)
    rad = (R0_KM + h) * np.cos(D)[None, :]
    k = np.argmax(rad, axis=1)
    return rad[np.arange(len(pa)), k], np.degrees(D[k])


def limb_height(H, R, s, pa_deg):
    """Limb height (km) above the 1737.4 km sphere at the position angle(s).

    H: Heights, the layered height sources
    R: (3, 3) float, rotation J2000 -> MOON_ME (orientation)
    s: (3,) float, J2000 unit vector toward the star (corrected direction: astrometry.corrected_star_dir)
    pa_deg: float or (n,) float, deg
    Returns: float or (n,) float, km
    """
    r, _ = profile(H, R, s, pa_deg)
    return r - R0_KM


# ----------------------------------------------------------------------------------------------- CLI
def main(argv=None):
    """CLI: pysyzygos limb status|add|remove.

    argv: list of str or None (sys.argv[1:])
    Returns: int, 0
    """
    import argparse
    ap = argparse.ArgumentParser(prog="pysyzygos limb", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("action", choices=["status", "add", "remove"], nargs="?", default="status")
    a = ap.parse_args(argv)
    if a.action == "add":
        add(".")
    elif a.action == "remove":
        remove(".")
    st = status(".")
    print(f"limb profile: {'ready' if st['ok'] else 'not installed (pysyzygos limb add)'}; kernels "
          f"{'yes' if st['kernels'] else 'no'}; grids " + ", ".join(f"LDEM_{k} {'yes' if v else 'no'}"
                                                                     for k, v in st["grids"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
