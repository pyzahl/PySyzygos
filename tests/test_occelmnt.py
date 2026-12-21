"""occelmnt.py: the .occelmnt file (Occult's XML elements) from a favorite: field order and formats as a real OWC
file, the star's name, the event id, the double-star code, the cubic of the shadow axis, and the round trip. The
geometry (SPICE, ERFA) is given here; it was checked against OWC on (4209) Briggs 2026-10-20 (0.6 km, 0.1 s)."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import occelmnt as O

assert O.star_identifier(dict(star_hip="16880.0", star_tyc="1-2-1")) == "HIP 16880"
assert O.star_identifier(dict(star_tyc="559-01642-1", star_ucac4="400-1")) == "TYC 559-01642-1"
assert O.star_identifier(dict(star_ucac4="573-029535")) == "UCAC4 573-029535"
assert O.star_identifier(dict(star="249721428798769024")) == "Gaia DR3 249721428798769024"
assert O.star_identifier(dict(star="1", star_release="Gaia DR4")) == "Gaia DR4 1"
assert O.event_id("2023-08-16T08:42:24.6", "TYC 559-01642-1", 60157.392) == "20230816_1642-1,60157.39"   # as OWC's
assert O.double_code(dict(wds="ABC", var="x")) == 5 and O.double_code({}) == 0 and O.double_code(dict(double_hint="y")) == 2
assert O.fnum(None, 2) == "" and O.fnum(float("nan"), 2) == "" and O.fnum(1.23456, 3) == "1.235"


class Spice:
    """Stand-in: only et2utc is used when the geometry is given."""
    @staticmethod
    def et2utc(et, fmt, nd):
        return "2026-10-20T00:46:47.863000"[:20 + nd] if nd else "2026-10-20T00:46:47"


rec = dict(target_id="4209", target_name="4209 Briggs (1986 TG4)", best_utc="2026-10-20T00:47:02.810", best_et=0.0,
           star_ra=54.30840416, star_dec=49.55737675, star_hip="16880", mag=9.938, mag_drop=6.59, m_ast=16.5217,
           r_km=15.6515, r_min_km=15.2, r_max_km=15.6, dist_au=2.2742778, motion_ra_ash=-19.5511, motion_dec_ash=12.1203,
           path_sigma1_km=3.2989, ast_err_smaa_mas=1.87, ast_err_smia_mas=0.1133, ast_err_pa_deg=77.649,
           star_ruwe=1.04, star_pm_source="Gaia DR3", max_duration_s=2.893, orbit_solution="JPL#74")
el = dict(tc=0.0, x=-0.019274, y=-0.030867, dx=-5.045895, dy=3.150967, d2x=-0.002861, d2y=-0.003124, d3x=1e-6, d3y=0.0)
sub = dict(star_lon=14.6003, star_lat=49.6458, sun_lon=164.52, sun_lat=-10.28, ra_app_h=3.65356853, dec_app=49.6458107)
orbit = ["0", "60.0672", "2026", "10", "20", "13.7849", "330.1389", "21.6071", "0.08050", "3.15648", "2.90237", "12.90",
         "5.0", "0.15"]
parts = O.event_parts(Spice, dict(record=rec), "4209", el=el, sub=sub, orbit=orbit, now=1797811200.0)
tags = [t for t, _ in parts]
assert tags == ["Elements", "Earth", "Star", "Object", "Orbit", "Errors", "ID"], tags
d = dict(parts)
E = d["Elements"]
assert E[0] == "JPL#74@2026-12-21[PySyzygos]" and E[1:5] == ["2.89", "2026", "10", "20"], E
assert E[5] == "0.779962" and E[6:10] == ["-0.019274", "-0.030867", "-5.045895", "3.150967"] and len(E) == 14, E
assert d["Earth"] == ["14.6003", "49.6458", "164.52", "-10.28", "False"]
S = d["Star"]
assert S[0] == "HIP 16880" and S[1] == "3.62056028" and S[2] == "49.5573768" and len(S) == 16 and S[8] == "", S
assert S[9] == "3.65356853" and S[11] == S[12] == "6.59" and S[13:] == ["0", "-1", "-1"]
Ob = d["Object"]
assert Ob[:5] == ["4209", "Briggs", "16.52", "31.3", "2.2743"] and Ob[7] == "-2.009" and Ob[8] == "12.12", Ob
assert len(Ob) == 12 and Ob[10] == "0.4"
Er = d["Errors"]
assert Er[0] == "0.105" and Er[1:4] == ["0.0019", "0.0001", "78"] and Er[5] == "Known errors" and Er[6] == "1.04", Er
assert Er[8] == "0" and Er[9] == "0", Er                                          # Gaia proper motion
assert d["ID"] == ["20261020_16880,61395.00"], d["ID"]
# the file and its round trip; the shadow axis from the cubic as Occult and Astrid read it
doc = O.document([O.event_xml(parts), O.event_xml(parts)])
assert doc.startswith("<Occultations>\n  <Event>\n    <Elements>") and doc.rstrip().endswith("</Occultations>")
back = O.parse(doc)
assert len(back) == 2 and back[0]["Earth"] == d["Earth"] and back[1]["Object"][1] == "Briggs"
x, y = O.shadow_xy(back[0]["Elements"], 0.5)
assert abs(x - (-0.019274 - 5.045895 * 0.5 - 0.002861 * 0.25 + 1e-6 * 0.125)) < 1e-9
assert abs(y - (-0.030867 + 3.150967 * 0.5 - 0.003124 * 0.25)) < 1e-9
amp = O.event_xml([("Object", ["1", "A&B"])])
assert "A&amp;B" in amp and O.parse("<Occultations>" + amp + "</Occultations>")[0]["Object"] == ["1", "A&amp;B"]
print("OCCELMNT TESTS PASSED")
