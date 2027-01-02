"""test_shapes.py - shape models (shapemodels.py) and the shape picture (shapeview.py) with made-up data, no network."""
import _testtmp  # noqa: F401  (temporary files in one folder, removed at exit)
import io
import math
import os
import re
import sys
import tempfile
import zipfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
os.environ["PYSYZYGOS_PLANE_VIEW"] = "telescope"
os.environ["PYSYZYGOS_SHAPE_LIGHT"] = "artificial"
from pysyzygos import shapemodels as SM, shapeview as SV, moonview  # noqa: E402


def octahedron(r=1.0):
    V = r * np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
    F = np.array([[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]])
    return V, F


def sphere(r=10.0, n=40):
    """A UV sphere mesh (counter-clockwise from outside)."""
    th = np.linspace(0, math.pi, n + 1)[1:-1]
    ph = np.linspace(0, 2 * math.pi, 2 * n, endpoint=False)
    V = [[0, 0, r]] + [[r * math.sin(t) * math.cos(p), r * math.sin(t) * math.sin(p), r * math.cos(t)]
                       for t in th for p in ph] + [[0, 0, -r]]
    m, F = len(ph), []
    for j in range(m):
        F.append([0, 1 + j, 1 + (j + 1) % m])
    for i in range(len(th) - 1):
        for j in range(m):
            a, b = 1 + i * m + j, 1 + i * m + (j + 1) % m
            F += [[a, a + m, b], [b, a + m, b + m]]
    last = 1 + (len(th) - 1) * m
    for j in range(m):
        F.append([last + j, len(V) - 1, last + (j + 1) % m])
    return np.array(V, float), np.array(F)


# OBJ reading: polygons as fans, negative indices, slashes
V, F = SM.read_obj("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1/1 2/2 3/3 4/4\nf -4 -3 -2\n")
assert V.shape == (4, 3) and F.tolist() == [[0, 1, 2], [0, 2, 3], [0, 1, 2]], F
# volume and orientation: the octahedron's volume 4/3; reversed facets are turned outward when stored
V, F = octahedron()
assert abs(SM.volume(V, F) - 4.0 / 3.0) < 1e-12 and SM.volume(V, F[:, ::-1]) < 0
root = tempfile.mkdtemp()
d = SM.save_model(root, dict(source="damit", model_id="7", target="999", units="unit_volume", component="primary",
                             spin=dict(lambda_deg=0, beta_deg=90, period_h=10, t0_jd=2451545.0, phi0_deg=0,
                                       sigma_period_h=None)), V, F[:, ::-1])
meta, V2, F2 = SM.load_model(d)
assert SM.volume(V2, F2) > 0 and meta["n_facets"] == 8 and meta["pysyzygos"] and "version" not in meta

# radar spin row: pole lat/lon, period, phase, t0 (UTC); JD of 1999-02-03 00:00
row = SM.radar_spin("10115, -3, 5, 99, 5,7.3182,0.0003,243,1999, 2, 3, 0, 0, 0")
assert row["target"] == "10115" and abs(row["spin"]["t0_jd"] - 2451212.5) < 1e-9, row
assert row["spin"]["lambda_deg"] == 99 and row["spin"]["beta_deg"] == -3 and row["spin"]["phi0_deg"] == 243
# the phase is lost after ~28 years with sigma_P 0.0003 h: 360 (t - t0) sigma_P / P^2
sig = SM.phase_sigma_deg(row["spin"], 2451212.5 + 28 * 365.25)
assert 450 < sig < 520 and SM.phase_lost(row["spin"], 2451212.5 + 28 * 365.25), sig
assert SM.phase_sigma_deg(meta["spin"], 2460000.0) is None and not SM.phase_lost(meta["spin"], 2460000.0)

# JPL radar bundle: a made-up zip with prograde/retrograde spins sharing one shape, and a primary + secondary
obj = "\n".join(f"v {x} {y} {z}" for x, y, z in octahedron(0.5)[0]) + "\n" + \
      "\n".join(f"f {a + 1} {b + 1} {c + 1}" for a, b, c in octahedron()[1])
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    base = "gbo.ast.jpl.radar.shape_models_V1_0/data/"
    z.writestr(base + "a4486mithra.obj", obj)
    z.writestr(base + "a4486_prograde_spin_state.csv", "4486, 10, 2, 20, 3, 67.5, 0.1, 0, 2000, 1, 1, 0, 0, 0\n")
    z.writestr(base + "a4486_retrograde_spin_state.csv", "4486, -10, 2, 200, 3, 67.5, 0.1, 0, 2000, 1, 1, 0, 0, 0\n")
    z.writestr(base + "a66391_1999kw4_primary.obj", obj)
    z.writestr(base + "a66391_1999kw4_secondary.obj", obj)
    z.writestr(base + "a66391_alpha_spin_state.csv", "66391_alpha,-65, 3,326, 3,2.7645,0.0003,195,2001, 5,26, 0, 0, 0\n")
    z.writestr(base + "a66391_beta_spin_state.csv", "66391_beta,-65, 3,326, 3,17.42,0.01,0,2001, 5,26, 0, 0, 0\n")
root = tempfile.mkdtemp()
assert SM.install_jpl_radar(root, data=buf.getvalue(), log=lambda s: None) == 4
SM._set_enabled(root, "jpl_radar", True)
got = {m["model_id"]: m for m, _, _ in SM.models_for(root, "4486", fetch=False)}
assert set(got) == {"a4486mithra_prograde", "a4486mithra_retrograde"}, got.keys()
assert got["a4486mithra_retrograde"]["spin"]["lambda_deg"] == 200 and got["a4486mithra_prograde"]["units"] == "km"
kw = {m["label"]: m for m, _, _ in SM.models_for(root, "66391", fetch=False)}
assert kw["primary"]["component"] == "primary" and kw["secondary"]["component"] == "secondary", kw.keys()
assert SM.has_model(root, "4486") and SM.has_model(root, "66391") and not SM.has_model(root, "1")

# DAMIT: the list, then one asteroid's models through stand-in pages
SM.install_damit(root, data="\ufeffid,number,name\n276,934,Thuringia\n5,,\n".encode(), log=lambda s: None)
SM._set_enabled(root, "damit", True)
assert SM.damit_list(root) == {"934": 276} and SM.has_model(root, "934")
PAGES = {
    SM.U.URL_DAMIT_RELATED.format(id=276): b'<a href="/projects/damit/asteroid_models/view/396">396</a>',
    SM.U.URL_DAMIT_MODEL.format(id=396): "<td>Calibrated Size</td><td>1 (Yes)</td><td>D</td><td>147</td><td>σ D</td>"
                                         "<td>14</td><td>Quality Flag</td><td>4</td><td>Nonconvex</td><td>1 (Yes)</td>"
                                         "<td>Version</td><td>2017-09-21</td>"
                                         '<a href="/projects/damit/references/view/171">ref</a>'.encode(),
    SM.U.URL_DAMIT_FILE.format(id=396, name="spin.txt"): b"120 -52 8.16534\n2451045 0\n0.1 0.72 0.1 -0.68\n",
    SM.U.URL_DAMIT_FILE.format(id=396, name="shape.obj"): obj.encode(),
}
SM.PAUSE_S = 0.0
SM.install_damit_refs(root, data=('\ufeff"id","bibcode","author","author_short","year","title","journal","volume","page"\n'
                                  '171,"x","V.","Viikinkoski et al.",2017,"T","Astronomy & Astrophysics 607, A117",,\n'
                                  ).encode())
paths = SM.damit_fetch(root, "934", log=lambda s: None, get=lambda u: PAGES[u])
m396, Vd, Fd = SM.load_model(paths[0])
assert m396["units"] == "km" and m396["d_km"] == 147 and m396["d_sigma_km"] == 14 and not m396["convex"], m396
assert m396["spin"]["period_h"] == 8.16534 and m396["spin"]["sigma_period_h"] is None and m396["quality"] == 4
assert m396["version"] == "2017-09-21" and m396["refs"] == ["Viikinkoski et al. 2017, Astronomy & Astrophysics 607, A117"]
# a model stored before versions were kept gets them at the next look (one page request)
mj = os.path.join(paths[0], "model.json")
old = SM.json.load(open(mj))
for k in ("version", "refs", "quality"):
    old.pop(k)
SM._write_json(mj, old)
SM.damit_fetch(root, "934", log=lambda s: None, get=lambda u: PAGES[u])
assert SM.load_model(paths[0])[0]["version"] == "2017-09-21"
assert SM.damit_fetch(root, "934", log=lambda s: None, get=lambda u: 1 / 0) == paths      # stored: no request
# the picture: newest version first, its date and reference shown, one scale for all panels
older = dict(m396, model_id="196", version="2008-11-14", refs=["Michalowski 2006"], units="unit_volume", d_km=None)
rec9 = dict(target_id="934", target_name="Test", best_utc="2027-01-01T00:00:00", star_ra=100.0, star_dec=10.0,
            dist_au=2.0, offset_east_km=0.0, offset_north_km=0.1, motion_ra_ash=30.0, motion_dec_ash=0.0,
            speed_kms=5.0, r_km=40.0, max_duration_s=16.0, site_name="Test site")
pic = SV.svg(rec9, [(older, Vd, Fd), (m396, Vd * 147 / 2, Fd)])
assert "version 2017-09-21" in pic
assert "older (of 2 models)" in pic and "Viikinkoski et al. 2017" in pic and "one scale for all panels" in pic
assert pic.index("model 396") < pic.index("model 196") and "newest (of 2 models)" in pic
# three models: the newest two drawn, the third named; on one date the model with a real size first
mid = dict(older, model_id="200", version="2008-11-14", units="km")
pic3 = SV.svg(rec9, [(older, Vd, Fd), (m396, Vd * 147 / 2, Fd), (mid, Vd * 40, Fd)])
assert "model 200" in pic3 and "1 older model(s) not shown: 196 (2008-11-14)" in pic3, "hidden note"
assert pic3.count("<clipPath") == 2
picall = SV.svg(rec9, [(older, Vd, Fd), (m396, Vd * 147 / 2, Fd), (mid, Vd * 40, Fd)], show="all")
assert picall.count("<clipPath") == 3 and "not shown" not in picall
assert SV.release(dict(version="1.11.1")) == "" and SV.release(dict(version="2017-09-21")) == "2017-09-21"

# orientation: the body's z axis is the pole (ecliptic lambda, beta) in J2000, at any rotation angle
for lam, bet in ((322.0, -28.0), (10.0, 80.0), (200.0, 5.0)):
    sp = dict(lambda_deg=lam, beta_deg=bet, period_h=5.39, t0_jd=2437962.0, phi0_deg=33.0)
    R = SM.body_to_j2000(sp, 2461000.3)
    assert np.allclose(R @ [0, 0, 1], moonview.ecliptic_to_j2000(lam, bet), atol=1e-12)
    assert np.allclose(R @ R.T, np.eye(3), atol=1e-12)
# a quarter period turns the body by 90 degrees about the pole
sp = dict(lambda_deg=0.0, beta_deg=90.0, period_h=4.0, t0_jd=2451545.0, phi0_deg=0.0)
x0 = SM.body_to_j2000(sp, 2451545.0) @ [1, 0, 0]
x1 = SM.body_to_j2000(sp, 2451545.0 + 1.0 / 24.0) @ [1, 0, 0]
assert abs(float(x0 @ x1)) < 1e-6

# unit-volume scaling to the event's radius: volume-equivalent
k, how = SM.scale_to_km(dict(units="unit_volume"), V, F, 50.0)
assert abs(k * (3 * SM.volume(V, F) / (4 * math.pi)) ** (1 / 3) - 50.0) < 1e-9 and "event" in how

# the Sun: J2000 direction at 2000-01-01 12:00 is RA ~281.3 deg, dec ~ -23.0 deg, ~0.983 au
s = SV.sun_geocentric(2451545.0)
ra, dec = math.degrees(math.atan2(s[1], s[0])) % 360, math.degrees(math.asin(s[2] / np.linalg.norm(s)))
assert abs(ra - 281.3) < 0.2 and abs(dec + 23.0) < 0.2 and abs(np.linalg.norm(s) - 0.9833) < 0.002, (ra, dec)

# the chord across a sphere of 10 km: 2 sqrt(r^2 - d^2) / v, centered on the event
Vs, Fs = sphere(10.0, 60)
meta_s = dict(source="jpl_radar", model_id="s", target="1", units="km", component="primary", label="",
              spin=dict(lambda_deg=0, beta_deg=90, period_h=7.0, t0_jd=2451545.0, phi0_deg=0, sigma_period_h=0.0))
rec = dict(target_id="1", target_name="Test", best_utc="2027-01-01T00:00:00", star_ra=100.0, star_dec=10.0,
           dist_au=2.0, offset_east_km=0.0, offset_north_km=6.0, motion_ra_ash=30.0, motion_dec_ash=0.0,
           speed_kms=5.0, r_km=10.0, max_duration_s=4.0, site_name="Test site")
p = SV.project(meta_s, Vs, Fs, rec)
assert len(p["chords"]) == 1, p["chords"]
c = p["chords"][0]
assert abs(c["dur_s"] - 2 * math.sqrt(100 - 36) / 5.0) < 0.06 and abs(c["d_s"] + c["r_s"]) < 0.06, c
assert p["vis"].sum() > 0.4 * len(Fs) and len(p["edges"]) > 0
# the star view sees the other side: visibility flips, the plane positions stay
q = SV.project(meta_s, Vs, Fs, rec, view="star")
assert np.allclose(p["pts"], q["pts"]) and (p["vis"] != q["vis"]).mean() > 0.9
# a miss: the track 15 km off
far = dict(rec, offset_north_km=15.0)
assert SV.project(meta_s, Vs, Fs, far)["chords"] == []
# the picture: one panel per model, a secondary left out, clipped, names the light and the view
svg = SV.svg(rec, [(meta_s, Vs, Fs), (dict(meta_s, component="secondary"), Vs, Fs)], light="sun")
assert svg.startswith("<svg") and svg.count("<clipPath") == 1 and "the Sun" in svg and "telescope view" in svg
assert "3.20 s" in svg or "3.19 s" in svg or "3.21 s" in svg, "chord duration in the text"
lost = dict(meta_s, spin=dict(meta_s["spin"], sigma_period_h=0.01, t0_jd=2440000.0))
assert "rotation phase lost" in SV.svg(rec, [(lost, Vs, Fs)])
assert SV.light_mode(root) == "artificial"
os.environ["PYSYZYGOS_SHAPE_LIGHT"] = "sun"
assert SV.light_mode(root) == "sun"

# moons: near (one panel, a chord per body), the primary moved by JPL's system point, far (overview + zooms),
# tiny moons (zoom panels added), moons without a size named
Vm, Fm = SV.sphere_mesh(1.0, 12)
mp = dict(meta_s, spin=dict(meta_s["spin"], sigma_period_h=None))
recm = dict(rec, offset_north_km=0.0, r_km=10.0)
near = [dict(name="Moonlet", east_km=-30.0, north_km=0.0, los_km=0.0, r_km=4.0)]
p = SV.project(mp, Vm * 10, Fm, recm, moons=SV.moon_bodies(recm, near)[0])
assert [b["name"] for b in p["bodies"]] == ["Test", "Moonlet"] and len(p["chords"]) == 2, p["chords"]
assert {c["body"] for c in p["chords"]} == {"Test", "Moonlet"}
dmoon = next(c for c in p["chords"] if c["body"] == "Moonlet")["dur_s"]
assert abs(dmoon - 8.0 / 5.0) < 0.05, dmoon                       # 2 r / v through the moon's center
pic = SV.svg(recm, [(mp, Vm * 10, Fm)], moons=near, moon_label="test")
assert pic.count("<clipPath") == 1 and "chord Moonlet" in pic and "moons' places: test" in pic
sysp = [dict(name="Test", east_km=5.0, north_km=0.0, los_km=0.0, r_km=10.0, note="primary; the event is the system point")]
r2 = dict(recm, _primary_off=SV.primary_offset(recm, sysp))
q = SV.project(mp, Vm * 10, Fm, r2)
assert abs(q["bodies"][0]["center"][0] - 5.0) < 1e-6
far_m = [dict(name="Faraway", east_km=-900.0, north_km=0.0, los_km=0.0, r_km=8.0), dict(name="Nosize", east_km=50.0)]
picf = SV.svg(recm, [(mp, Vm * 10, Fm)], moons=far_m, moon_label="test")
assert picf.count("<clipPath") == 3 and "overview: every body" in picf and "moon Faraway" in picf, "far: 3 panels"
assert "not drawn (no size known): Nosize" in picf
assert len(set(re.findall(r'clipPath id="([^"]+)"', picf))) == 3, "clip ids unique per panel"
tiny = [dict(name="Speck", east_km=-60.0, north_km=0.0, los_km=0.0, r_km=0.2)]
pict = SV.svg(recm, [(mp, Vm * 10, Fm)], moons=tiny)
assert pict.count("<clipPath") == 2 and "moon Speck" in pict and "overview" not in pict, "tiny: model + zoom"

# a Gaia DR4 candidate (orbit known, place not): its orbits and possible places drawn, the band named
fake = dict(solutions=[dict(name="A", a_km=40.0, rs_km=3.0, band=(-43.0, 43.0),
                            fp=[[40 * math.cos(t), 10 * math.sin(t)] for t in np.linspace(0, 2 * math.pi, 181)])],
            observer_across_km=0.0)
keep_cand = SV.candidate
SV.candidate = lambda record: fake
try:
    picc = SV.svg(recm, [(mp, Vm * 10, Fm)])
finally:
    SV.candidate = keep_cand
words = " ".join(re.findall(r">([^<>]+)</text>", picc))
assert "possible moon A (Gaia DR4): 40 km out" in words and "inside its shadow band" in words, words[-300:]
assert picc.count('stroke-dasharray="5 3"') == 1 and picc.count('fill-opacity="0.18"') == SV.CAND_GHOSTS

# the report's '3D' link
from pysyzygos import report  # noqa: E402
cwd = os.getcwd()
os.chdir(root)
try:
    html = report.shape_mark(dict(tid="934", utc="2027-01-01T00:00:00.000", site_name="Test site", label="(934)"))
    assert 'data-moonsrc="/api/shape.svg?' in html and "tid=934" in html, html
    assert report.shape_mark(dict(tid="1", utc="x", label="x")) == ""
    assert report.shape_mark(dict(tid="P:Jupiter", utc="x", label="x", body=True)) == ""
finally:
    os.chdir(cwd)
SM.remove(root, "damit")
assert not SM.has_model(root, "934") and SM.has_model(root, "4486")

# DART: IAU spin, locked moon, orbit table + Kepler pieces, places for the three kinds of rows
U, Fi = SM.icosphere(2)
assert len(U) == 162 and len(Fi) == 320 and SM.volume(U, Fi) > 0
spin = dict(kind="iau", ra_deg=69.3, dec_deg=-72.7, w0_deg=10.0, wdot_deg_d=3823.0, t0_jd=2451545.0,
            period_h=360.0 / 3823.0 * 24.0, sigma_period_h=0.0001, sigma_t0_jd=2459849.47)
R = SM.body_to_j2000(spin, 2460492.4)
assert np.allclose(R @ R.T, np.eye(3), atol=1e-12)
assert np.allclose(R[:, 2], SM.pole_vector(spin), atol=1e-12)              # body z = the pole
dW = SM.phase_deg(spin, 2451545.0 + 1.0 - SM.TDB_MINUS_UTC_S / 86400.0) - SM.phase_deg(spin, 2451545.0 -
                                                                                       SM.TDB_MINUS_UTC_S / 86400.0)
assert abs(dW - 3823.0) < 1e-6
assert SM.phase_sigma_deg(spin, 2459849.47) == 0.0                         # counted from when it was measured
Rl = SM.locked_to_j2000([1.0, 0.0, 0.0], SM.pole_vector(spin))
assert np.allclose(Rl[:, 0], [1, 0, 0]) and abs(Rl[:, 2] @ SM.pole_vector(spin)) > 0.2
assert np.allclose(Rl @ Rl.T, np.eye(3), atol=1e-12)
# a circular orbit: a = 1.2 km, period 11 h, in the J2000 equator
n = 2 * math.pi / (11 * 3600.0)
el = dict(a_km=1.2, e=0.0, inc=0.0, node=0.0, argp=0.0, m0=0.0, et0=0.0, n_rad_s=n, period_h=11.0)
assert np.allclose(SM.kepler_rel(el, 0.0), [1.2, 0, 0], atol=1e-12)
assert np.allclose(SM.kepler_rel(el, 11 * 900.0), [0, 1.2, 0], atol=1e-12)  # a quarter later
ddir = os.path.join(root, "shapes", "dart", "dimorphos_test")
os.makedirs(ddir, exist_ok=True)
ts = np.arange(0.0, 86400.0, 600.0)
pos = np.array([SM.kepler_rel(el, t) for t in ts])
vel = np.array([[-1.2 * n * math.sin(n * t), 1.2 * n * math.cos(n * t), 0.0] for t in ts])
np.savez(os.path.join(ddir, "orbit.npz"), et0=0.0, step=600.0, pos=pos, vel=vel)
after = dict(el, et0=float(ts[-1]), m0=n * float(ts[-1]))
mo = dict(orbit=dict(before=el, after=after, mass_ratio=0.01, sigma_period_h=1.5 / 3600, end_utc="2000-01-02T00:00:00"),
          _path=ddir, name="Moonlet", source="dart")
r, how, sig = SM.orbit_rel(mo, 1234.5)
assert how == "table" and np.linalg.norm(r - SM.kepler_rel(el, 1234.5)) < 1e-6, (r, how)
r, how, sig = SM.orbit_rel(mo, -5000.0)
assert how == "before" and sig is None
r, how, sig = SM.orbit_rel(mo, ts[-1] + 30 * 86400.0)
assert how == "after" and np.linalg.norm(r - SM.kepler_rel(el, ts[-1] + 30 * 86400.0)) < 1e-9
assert abs(sig - 360 * 720 * (1.5 / 3600) / 121) < 1e-6
V1, F1 = sphere(0.4, 10)
V2, F2 = sphere(0.08, 6)
models = [(dict(source="dart", component="primary", name="Bigone", units="km", spin=spin, model_id="p"), V1, F1),
          (dict(mo, component="secondary", units="km", spin=dict(kind="locked", ra_deg=69.3, dec_deg=-72.7),
                model_id="s"), V2, F2)]
SM._ORBITS.clear()
rec = dict(target_id="65803+P", target_name="Bigone", best_utc="2000-01-01T12:20:00.000", dist_au=0.0,
           star_ra=40.0, star_dec=10.0, r_km=0.4, offset_east_km=0.0, offset_north_km=0.0)
mp, lab = SV.dart_moons(rec, models)
assert len(mp) == 1 and mp[0]["name"] == "Moonlet" and "DART's orbit" in lab
assert abs(math.hypot(mp[0]["east_km"], mp[0]["north_km"]) ** 2 + mp[0]["los_km"] ** 2 - 1.2 ** 2) < 1e-6
ms, _ = SV.dart_moons(dict(rec, target_id="65803+S1"), models)
assert ms[0]["note"].startswith("primary") and ms[0]["name"] == "Bigone"
assert abs(ms[0]["east_km"] + mp[0]["east_km"]) < 1e-9 and ms[1]["east_km"] == 0.0
msys, _ = SV.dart_moons(dict(rec, target_id="65803"), models)
assert abs(msys[0]["east_km"] + 0.01 * mp[0]["east_km"]) < 1e-9
assert abs(msys[1]["east_km"] - 0.99 * mp[0]["east_km"]) < 1e-9
out = SV.svg(dict(rec, target_id="65803+S1", target_name="Moonlet (Bigone I)"), models, moons=ms, moon_label="x")
names = re.findall(r">([^<>]+)</text>", out)
assert "Bigone" in names and "Moonlet" in names, names                    # the primary keeps its own name
assert SV.moons_at(rec, models=models)[1] == lab                           # the stored orbit comes first
# alternative pole solutions of one study (DAMIT's mirror pair): labeled, explained once
def damit_m(mid, lam, bet, per=3.012735, ver="2026-10-19"):
    return dict(source="damit", model_id=mid, target="1", units="unit_volume", component="primary", label="",
                version=ver, quality=1, convex=True, refs=["Test 2026"],
                spin=dict(lambda_deg=lam, beta_deg=bet, period_h=per, t0_jd=2451545.0, phi0_deg=0.0,
                          sigma_lambda_deg=None, sigma_beta_deg=None, sigma_period_h=None))
a, b = damit_m("16628", 331, 60), damit_m("16629", 160, 48)
sol = SV.pole_solutions([b, a])
assert sol == {id(a): (1, 2), id(b): (2, 2)}, sol
assert SV.pole_solutions([a, damit_m("3", 331, 60)]) == {}                     # same pole: two versions, no pair
assert SV.pole_solutions([a, damit_m("4", 160, 48, per=3.5)]) == {}            # other period: another study
assert SV.pole_solutions([a, damit_m("5", 160, 48, ver="2019-01-01")]) == {}   # other release
assert SV.pole_solutions([a, dict(b, source="jpl_radar")]) == {}
picp = SV.svg(rec, [(a, Vs / 10, Fs), (b, Vs / 10, Fs)])
assert "pole solution 1 of 2" in picp and "pole solution 2 of 2" in picp and "Pole solutions:" in picp
assert "newest (of 2" not in picp
assert "Pole solutions:" not in SV.svg(rec, [(a, Vs / 10, Fs), (damit_m("3", 331, 60, ver="2020-01-01"), Vs / 10, Fs)])
assert SV.site_result(dict(chords=[1]), None) == "hit" and SV.site_result(dict(chords=[]), None) == "miss"
assert SV.site_result({}, dict(miss_all=True)) == "miss"
assert SV.site_result({}, dict(miss_all=False, dur_min_s=0.2)) == "hit"
assert SV.site_result({}, dict(miss_all=False, dur_min_s=0.0)) == "depends"

# the star side: the far hemisphere (its own facets), night side drawn in artificial light, the site's arrow mirrored
rec = dict(target_id="1", target_name="Test", best_utc="2027-01-01T00:00:00", star_ra=100.0, star_dec=10.0,
           dist_au=2.0, offset_east_km=0.0, offset_north_km=6.0, motion_ra_ash=30.0, motion_dec_ash=0.0,
           speed_kms=5.0, r_km=10.0, max_duration_s=4.0, site_name="Test site")
pt = SV.project(meta_s, Vs, Fs, rec, light="sun", view="telescope")
ps = SV.project(meta_s, Vs, Fs, rec, light="sun", view="star")
assert not pt["night"] and ps["night"]                           # star opposite the Sun: the star side is night
assert not np.any(pt["vis"] & ps["vis"])                         # no facet seen from both sides
assert abs(pt["pts"][:, 0].max() + ps["pts"][:, 0].min()) < 1e-9 # east mirrored
sv_star = SV.svg(rec, [(meta_s, Vs, Fs)], light="sun", view="star")
assert "its night side" in sv_star and "its night side" not in SV.svg(rec, [(meta_s, Vs, Fs)], light="sun")
assert not SV.project(meta_s, Vs, Fs, rec, light="artificial", view="star")["night"]
rc0 = dict(rec, offset_north_km=3.0)                              # a track across: the "site" arrow is drawn
arrows = [("← site" in x, "site →" in x) for x in (SV.svg(rc0, [(meta_s, Vs, Fs)], view="telescope"),
                                                   SV.svg(rc0, [(meta_s, Vs, Fs)], view="star"))]
assert arrows[0] != arrows[1] and all(a != b for a, b in arrows), arrows

# picture titles and labels: an anywhere-on-Earth event names its own point, not the page's site
assert SV.short_name("65803 Didymos (PRIMARY BODY center)") == "65803 Didymos"
assert SV.short_name("Dimorphos") == "Dimorphos"
assert SV.site_text(dict(site_name="Test site")) == "Test site"
t = SV.site_text(dict(scope="earth", ground_lat=-17.83, ground_lon=-166.1, site_name=""))
assert t.startswith("anywhere on Earth (best at 17.83° S, 166.10° W"), t
rce = dict(rec, scope="earth", ground_lat=10.0, ground_lon=20.0, site_name="")
out = SV.svg(rce, [(meta_s, Vs, Fs)], view="telescope")
assert "anywhere on Earth (best at 10.00° N, 20.00° E" in out and "Test site" not in out
taken = []                                                        # nothing free: the least covered spot, still placed
x, y, a = SV.name_spot(50, 50, 10, 400, [(60, 50), (40, 50)], None, taken, 0, 0, 100)
assert taken and a in ("start", "end", "middle")

print("test_shapes: all passed")
