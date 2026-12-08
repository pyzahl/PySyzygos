"""Moon contact previews (moonpreview.py): the sunlit part's area equals the illuminated fraction (orthographic
sphere), the SVG has the disk, the track, the camera frame and the magnifier. Pure: hand-made data, no SPICE."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from pysyzygos import moonpreview as MP

r = 950.0                                                  # Moon radius, arcsec
pa = np.arange(0.0, 360.0, 1.0)
c = (-r, 0.0)                                              # the Moon's centre 950" west... (east +): star at its limb
limb_xy = np.stack((c[0] + r * np.sin(np.radians(pa)), c[1] + r * np.cos(np.radians(pa))), axis=1)


def area(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


for frac in (0.1, 0.5, 0.93):
    for sun_pa in (0.0, 75.0, 250.0):
        d = dict(limb_xy=limb_xy, moon_c=c, sun_pa=sun_pa, lit_frac=frac, r_mean=r)
        lit = MP._lit_polygon(d)
        assert abs(area(lit) / (math.pi * r * r) - frac) < 0.01, (frac, sun_pa, area(lit) / (math.pi * r * r))
        # the sunlit side is towards the Sun's PA: its centroid lies that way from the centre
        cen = lit.mean(axis=0) - c
        assert np.cos(np.radians(sun_pa)) * cen[1] + np.sin(np.radians(sun_pa)) * cen[0] > 0

zl = np.stack((c[0] + r * np.sin(np.radians(np.arange(88, 92, 0.01))), c[1] + r * np.cos(np.radians(np.arange(88, 92, 0.01)))), axis=1)
t = np.arange(-60.0, 61.0, 10.0)
d = dict(phase="D", utc="2026-12-21T22:37:58.80", name="65296907494549120 = HIP 17531", g=4.26, limb="D", pa=90.0,
         ca=51.0, cusp="S", alt=61.0, sun_alt=-65.0, illum=93.0, limb_h=1.23, profile="LOLA LDEM_64", graze=False,
         field=1400.0, fov=(462.0, 264.0), moon_c=c, limb_xy=limb_xy, sun_pa=250.0, lit_frac=0.93, r_mean=r,
         track=np.stack((t * 0.5, t * 0.0), axis=1), track_t=t,
         zoom=dict(field=40.0, limb=zl, track=np.stack((np.arange(-10, 11, 1.0) * 0.5, np.zeros(21)), axis=1),
                   t=np.arange(-10, 11, 1.0)),
         stars=dict(x=np.array([100.0, -300.0]), y=np.array([50.0, 200.0]), g=np.array([8.0, 11.0]),
                    bp_rp=np.array([np.nan, np.nan])), arcsec_km=1.86, site="Test site", vn=-0.5)
svg = MP.render_svg(d)
assert svg.startswith("<svg") and svg.endswith("</svg>")
for want in ("Disappearance (D)", "dark limb", "camera 7.7′ × 4.4′", "limb 40″ (true scale)", "LOLA LDEM_64",
             "HIP 17531", "<polyline", "<polygon"):
    assert want in svg, want
assert svg.count("<circle") >= 2 + len(t)                  # stars + track ticks
print("MOONPREVIEW TESTS PASSED")
