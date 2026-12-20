"""moonpos.py: the moons' places at an event from JPL, Miriade or Occult's elements (stand-ins for the web), their
shadow at the site, the favorites panel's table, and moonview's picture of placed moons."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import math, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import moonpos as MP, moonview as MV, binaries as B, occultdata as OD, components as C
from pysyzygos.constants import OBLIQUITY_J2000_ARCSEC, AU_KM, ARCSEC_PER_RAD

close = lambda a, b, tol=1e-6: abs(a - b) <= tol

# the fundamental plane at a star on the equator at RA 0: z = x axis, east = y axis, north = z axis
z, x, y = MP.sky_axes(dict(star_ra=0.0, star_dec=0.0))
assert all(close(a, b) for a, b in zip(z, (1, 0, 0))) and all(close(a, b) for a, b in zip(x, (0, 1, 0)))
assert all(close(a, b) for a, b in zip(y, (0, 0, 1)))

# Occult's elements: a circular orbit in the equator, node 0, M 0 at the epoch: at (a, 0, 0); a quarter period on at
# (0, a, 0); the same orbit in the ecliptic frame lies in the ecliptic (rotated by the obliquity)
row = dict(satellite="Testmoon", dia_km=10.0, a_km=100.0, period_d=2.0, e=None, i=0.0, epoch_jd=2461000.5, M=0.0,
           peri=None, node=0.0, ref_frame=2.0)
v = MP.occult_vector(row, 2461000.5)
assert close(v[0], 100.0) and close(v[1], 0.0) and close(v[2], 0.0)
v = MP.occult_vector(row, 2461000.5 + 0.5)
assert close(v[0], 0.0, 1e-9) and close(v[1], 100.0)
ep = math.radians(OBLIQUITY_J2000_ARCSEC / 3600.0)
v = MP.occult_vector(dict(row, ref_frame=1.0), 2461000.5 + 0.5)
assert close(v[1], 100.0 * math.cos(ep)) and close(v[2], 100.0 * math.sin(ep))
v = MP.occult_vector(dict(row, e=0.5, peri=90.0), 2461000.5)       # at pericenter: r = a(1-e), along node + 90 deg
assert close(v[0], 0.0, 1e-9) and close(v[1], 50.0)
assert not MP._occult_ready(dict(row, M=None)) and MP._occult_ready(row)

# the event: star at RA 0, Dec 0, motion east, 10 km/s; the shadow axis 30 km south of the site at closest approach
rec = dict(target_id="12345", target_name="(12345) Test", best_utc="2026-10-30T22:15:31.250", star_ra=0.0,
           star_dec=0.0, r_km=20.0, motion_ra_ash=36.0, motion_dec_ash=0.0, speed_kms=10.0, offset_east_km=0.0,
           offset_north_km=-30.0)
# a moon 30 km north (left of an eastward motion) and 10 km east (ahead): its shadow covers the site 1 s early
p = MP.site_pass(rec, dict(east_km=10.0, north_km=30.0, r_km=5.0))
assert close(p["across_km"], 30.0) and close(p["along_km"], 10.0) and close(p["dt_s"], -1.0) and close(p["miss_km"], 0.0)
assert p["covered"] and close(p["dur_s"], 1.0) and p["d_utc"] == "2026-10-30T22:15:29.75" and p["r_utc"] == "2026-10-30T22:15:30.75"
p = MP.site_pass(rec, dict(east_km=0.0, north_km=-40.0, r_km=5.0))   # south: misses by 70 km
assert close(p["miss_km"], 70.0) and not p["covered"] and p["d_utc"] == ""
assert MP.site_pass(dict(rec, motion_ra_ash=""), dict(east_km=1.0, north_km=1.0))["miss_km"] is None

# Occult's offsets of the event: the row's epoch at the event time
ev_jd = MP._jd(MP._utc(rec))
o = MP.occult_offsets(rec, [dict(row, epoch_jd=ev_jd, M=90.0)])
assert len(o) == 1 and close(o[0]["east_km"], 100.0) and close(o[0]["north_km"], 0.0) and o[0]["r_km"] == 5.0
assert "orbit epoch 2026, 0 orbits before" in o[0]["note"]


# Miriade (stand-in): the moon's offset in arcsec on the sky and km along the line of sight; 'not found' answers
def miriade(url, params):
    assert url.endswith("ephemcc.php") and params["-observer"] == "@500" and params["-ep"] == "2026-10-30T22:15:31.250"
    if params["-name"] == "a:12345/testmoon":
        return {"sso": {"solution_id": 2, "parameters": {"author": "A. Uthor"}},
                "data": [{"Dobs": 2.0, "compo_dx": 0.1, "compo_dy": -0.05, "compo_dz": 120.0}]}
    return {"flag": -1, "message": "Miriade.ephemcc -> computeEphemeris: error: satellite x not found in the Genoide database"}


got, err = MP.miriade_offsets(rec, [dict(name="Testmoon", r_km=5.0), dict(name="Other", r_km=None)], miriade)
km = 2.0 * AU_KM / ARCSEC_PER_RAD
assert len(got) == 1 and close(got[0]["east_km"], 0.1 * km) and close(got[0]["north_km"], -0.05 * km)
assert got[0]["los_km"] == 120.0 and "Genoide solution 2 (A. Uthor)" in got[0]["note"]
assert len(err) == 1 and err[0].startswith("Miriade, Other:") and "not found in the Genoide database" in err[0]


# JPL (stand-in Horizons): the satellite 1" east and 0.5" north of the primary at 1 AU, 50 km farther
def horizons(url, params):
    cmd = params["COMMAND"].strip("'")
    ra, de, d = {"920012345": (10.0, 20.0, 1.0), "120012345": (10.0 + 1.0 / 3600 / math.cos(math.radians(20)),
                                                                 20.0 + 0.5 / 3600, 1.0 + 50.0 / AU_KM),
                 "12345;": (10.0, 20.0, 1.0)}[cmd]
    return {"result": f"header\n$$SOE\n 2026-Oct-30 22:15:31.250, , ,{ra:.10f},{de:.10f}, {d:.15f}, 1.0,\n$$EOE\n"}


bodies = [dict(kind="primary", naif=920012345, name="(12345) Test"), dict(kind="satellite I", naif=120012345,
                                                                          name="(12345) Test I Testmoon")]
got, err = MP.jpl_offsets(dict(rec, target_id="12345+P"), horizons, bodies)
km = AU_KM / ARCSEC_PER_RAD
assert not err and len(got) == 1 and got[0]["name"] == "Testmoon"
assert close(got[0]["east_km"], km, 0.01) and close(got[0]["north_km"], 0.5 * km, 0.01) and close(got[0]["los_km"], 50.0, 1e-3)
got, err = MP.jpl_offsets(rec, horizons, bodies)                      # the system point: the primary listed too
assert [g["name"] for g in got][1] == "Testmoon" and "system point" in got[0]["note"]
assert MP.jpl_offsets(rec, horizons, [])[1] == ["JPL: no ephemerides of this system's bodies"]

# sources and compute, with stand-ins for the local lists
old = (OD.binaries, OD.installed, B.lookup, C.KNOWN)
try:
    OD.binaries = lambda n, base=None: [dict(row, epoch_jd=ev_jd, M=90.0)] if str(n) == "12345" else []
    OD.installed = lambda key, base=None: True
    B.lookup = lambda n: {"name": "Test", "sats": [{"companion": "II Second", "d2_km": 4.0}]} if str(n) == "12345" else None
    C.KNOWN = ("12345",)
    names = [m["name"] for m in MP.moon_list("12345")]
    assert names == ["Testmoon", "Second"], names
    s = {x["key"]: x for x in MP.sources("12345")}
    assert s["jpl"]["state"] == "online" and s["miriade"]["state"] == "online" and s["occult"]["state"] == "ready"
    assert "Testmoon, Second" in s["miriade"]["note"] and "Testmoon: epoch 2026" in s["occult"]["note"]
    C.KNOWN = ()
    s = {x["key"]: x for x in MP.sources("99")}
    assert s["jpl"]["state"] == s["miriade"]["state"] == s["occult"]["state"] == "none"
    res = MP.compute(rec, "occult")
    assert res["source"] == "occult" and len(res["moons"]) == 1 and not res["errors"]
    m = res["moons"][0]
    assert close(m["across_km"], 0.0) and close(m["along_km"], 100.0) and close(m["miss_km"], 30.0) and not m["covered"]
    res2 = MP.compute(rec, "miriade", fetch=miriade)
    assert len(res2["moons"]) == 1 and len(res2["errors"]) == 1
    table = MP.markdown({"occult": res, "miriade": res2})
    assert table.startswith("| Moon | Source |") and "| Testmoon | miriade |" in table and "| Testmoon | occult |" in table
    assert "misses by 30 km" in table and "not found in the Genoide database" in table
    assert MP.markdown({}) == "" and MP.markdown(None) == ""
    covered = MP.compute(dict(rec, offset_north_km=0.0, offset_east_km=0.0), "occult")
    assert "covers your site" in MP.markdown({"occult": covered})
    # the picture: placed moons without a Gaia model (side view), and with one (the top view stays)
    old_dr4 = B.dr4
    try:
        B.dr4 = lambda n: None
        svg = MV.picture(rec, {"occult": res, "miriade": res2})
        assert svg and "moons at the event" in svg and "From the side" in svg and "Testmoon (Occult)" in svg
        assert "Testmoon (Miriade)" in svg and "its shadow misses your site by 30 km" in svg
        assert "satellite band" not in svg, "no Gaia bands: no band verdict"
        assert MV.picture(rec, None) is None, "nothing to draw"
        B.dr4 = lambda n: dict(r_km=20.0, windows=[[12.0, 0.1, 1.0, 0.1, 5.0, 0.1, 2.0, 12.0]],
                               models=[[4.0, 0.5, 5.0, 0.6, 0.1, 0.02, 0.9, 0.02, 0.0, 90.0, 1.0]])
        svg = MV.picture(rec, {"occult": res})
        assert "From above the orbit pole" in svg and "Testmoon (Occult)" in svg and "and Gaia DR4's model" in svg
    finally:
        B.dr4 = old_dr4
finally:
    OD.binaries, OD.installed, B.lookup, C.KNOWN = old

# the motion arrow: east is drawn to the left, so a westward motion points to the right
g = MV.geometry(dict(rec, motion_ra_ash=-36.0), None, [dict(name="m", source="occult", east_km=50.0, north_km=0.0,
                                                            r_km=2.0)])
fp = MV._fp_panel(g, 0, 0)
x1, x2 = map(float, re.findall(r'<line x1="([\d.]+)" y1="[\d.]+" x2="([\d.]+)"[^>]*/><polygon[^>]*/><text[^>]*>motion<',
                                fp)[0])
assert x2 > x1, (x1, x2)
# an archived occultation's moon (MP.4): Occult's separation and PA at the distance; the motion from JPL Horizons
calls = []
def horizons(url, params):
    t = params["TLIST"].strip("'")
    calls.append(t)
    ra = 111.0 + (0.001 if t.startswith("2024-10-16 08:42") else 0.0)   # 0.001 deg east in 10 min, no north
    return {"result": "x\n$$SOE\n " + t + ", , , " + f"{ra}, 23.8, 3.2675, 1.0" + "\n$$EOE\n"}
arch = dict(target_id="4337", best_utc="2024-10-16T08:37:26.367", dist_au=3.2675, sat_sep_mas=20.0, sat_pa_deg=90.0,
            sat_dia_km=14.0, sat_fit="offset + size", star_ra=111.4, star_dec=23.8, r_km=9.65)
r2, res = MP.archive_moons(arch, fetch=horizons)
assert len(calls) == 2 and calls[0].startswith("2024-10-16 08:32:26") and not res["errors"], (calls, res)
assert abs(r2["motion_ra_ash"] - 0.001 * math.cos(math.radians(23.8)) * 3600 * 6) < 1e-6 and r2["motion_dec_ash"] == 0
mo = res["moons"][0]
km = 20.0 * 3.2675 * 149597870.7 / (1000 * 180 * 3600 / math.pi)
assert abs(mo["east_km"] - km) < 1e-6 and abs(mo["north_km"]) < 1e-9 and mo["r_km"] == 7.0, mo
assert abs(mo["along_km"] - km) < 1e-6 and abs(mo["across_km"]) < 1e-6       # PA 90 = east = along an eastward motion
assert "20 mas at PA 90" in mo["note"] and "offset + size" in mo["note"]
assert MP.known_for_picture({"archive": res})[0]["source"] == "archive"
_, none = MP.archive_moons(dict(arch, sat_sep_mas=None, motion_ra_ash=1.0, motion_dec_ash=0.0), fetch=horizons)
assert none["moons"] == [] and "no satellite position" in none["errors"][0] and len(calls) == 2
sv = MV.svg(MV.geometry(r2, None, known=MP.known_for_picture({"archive": res})), "telescope")
assert "occultation archive" in sv and MV.SOURCE_COLORS["archive"] in sv
print("MOONPOS TESTS PASSED")
