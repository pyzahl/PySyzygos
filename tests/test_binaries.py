"""Known asteroid satellites (pysyzygos.binaries): extract from the two PDS archives, the satellite zone, the labels."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import binaries as B

d = tempfile.mkdtemp()
# Johnston's compilation: fixed-width table, layout in its PDS4 label (1-based field_location)
fields = [("AST_NUMBER", 1, 7), ("AST_NAME", 9, 16), ("COMPANION_DESIGNATION", 26, 20), ("PRIMARY_DIAMETER", 47, 8),
          ("COMPANION_DIAMETER", 56, 8), ("BINARY_SEMIMAJOR_AXIS", 65, 11), ("BINARY_ORBITAL_PERIOD", 77, 11)]
label = "<Table_Character>" + "".join(
    f"<Field_Character><name>{n}</name><field_location unit='byte'>{loc}</field_location>"
    f"<field_length unit='byte'>{ln}</field_length></Field_Character>" for n, loc, ln in fields) + "</Table_Character>"
def row(*vals):
    out = ""
    for (n, loc, ln), v in zip(fields, vals):
        out = out.ljust(loc - 1) + str(v).rjust(ln) if n not in ("AST_NAME", "COMPANION_DESIGNATION") \
            else out.ljust(loc - 1) + str(v).ljust(ln)
    return out
tab = "\n".join([row(22, "Kalliope", "I Linus", "166.20", "28.00", "1.099E+03", "3.596E+00"),
                 row(87, "Sylvia", "I Romulus", "271.00", "10.80", "1.351E+03", "3.650E+00"),
                 row(87, "Sylvia", "II Remus", "271.00", "10.60", "7.020E+02", "-9.99E+00"),
                 row(0, "", "S/2000 X", "1.0", "0.3", "2.0E+00", "1.0")]) + "\n"
os.makedirs(os.path.join(d, "bin"))
open(os.path.join(d, "bin", "binarytable.xml"), "w").write(label)
open(os.path.join(d, "bin", "binarytable.tab"), "w").write(tab)
rows = B.read_compilation(os.path.join(d, "bin"))
assert len(rows) == 4 and rows[0]["companion"] == "I Linus" and rows[0]["a_km"] == 1099.0 and rows[2]["period_d"] is None
# occultations archive: satellites seen in events
os.makedirs(os.path.join(d, "occ"))
open(os.path.join(d, "occ", "Asteroid_2024Mar.psv"), "w").write(
    "SEQ_NUM|OBS_DATE|AST_DESIG|AST_NAME|SAT_NAME_1|SAT_SEP_1|SAT_PA_1|SAT_MAJOR_1|SAT_MINOR_1|SAT_SEP_2\n"
    "1|2006-11-07|22|Kalliope|(22) 1 = Linus|246|10|28|28|\n"
    "2|1977-03-05|6|Hebe||524.3|0|||\n"
    "3|2020-01-01|5|Astraea||0.0|0|||\n")
out = os.path.join(d, "bin.json")
assert B.build(os.path.join(d, "bin"), os.path.join(d, "occ"), out) == 3          # 22, 87, 6 (not 0, not 5)
B._DATA = None
B.load(out)
assert B.short(22) == "+moon" and B.short("87") == "+2 moons" and B.short(6) == "+moon?" and B.short(5) == ""
assert B.zone_km(22) == 1099.0 + 14.0 and B.zone_km(87) == 1351.0 + 5.4 and B.zone_km(6) is None
t = B.text(22)
assert t.startswith("Satellites (Johnston 2019): Linus D 28 km, 1099 km from the primary, period 3.60 d"), t
assert "seen in occultations: 2006-11-07 at 246 mas ((22) 1 = Linus)" in t, t
assert "not confirmed" in B.text(6) and B.text(5) == ""
# Gaia DR4 candidates (data/gaia_dr4_satellites.json layout): flag and zone only for a noise probability <= 1 %
import json
dr4 = os.path.join(d, "dr4.json")
json.dump(dict(meta={}, systems={
    "10": dict(r_km=200.0, r_err_km=5.0, windows=[[13.6, 0.07, 5.7, 0.3, 6.6, 0.0, 2.7, 11.2]],
               models=[[4.0, 0.5, 5.0, 0.7, 0.15, 0.02, 0.9, 0.02, 307.0, -29.0, 1]]),
    "30": dict(r_km=44.0, r_err_km=1.0, windows=[[13.5, 0.08, 3.7, 0.3, 3.8, 1.6, 1.3, 11.0]], models=[]),
    "22": dict(r_km=83.0, r_err_km=1.0, windows=[[20.0, 0.1, 1.0, 0.2, 2.0, 0.1, 2.5, 10.0]], models=[])}), open(dr4, "w"))
B._DR4 = None
B.load_dr4(dr4)
assert B.short(10) == "+moon?" and B.short(30) == "" and B.short(22) == "+moon"         # confirmed ones keep theirs
assert abs(B.zone_km(10) - 200.0 * (5.0 + 0.9)) < 1e-9 and B.zone_km(30) is None
assert B.zone_km(22) == 1099.0 + 14.0                                                    # measured orbit first
assert B.text(10).startswith("Gaia DR4 candidate (astrometric wobble): 1 window") and "size ratio 0.15 or 0.9" in B.text(10)
assert "weak signal" in B.text(30) and "Gaia DR4 candidate" in B.text(22) and B.lookup(10) is None
# a DR4 entry with an empty model row (wobble only) says so; one with a model gives its numbers
_wob = dict(r_km=11.35, windows=[[12.536, 0.167, 0.385, 0.057, 2.19, 0.025, 1.826, 16.4]], models=[[None] * 10 + [1.0]])
assert B.dr4_text(_wob).endswith("no physical model from Gaia (separation, size, pole): wobble only")
_mod = dict(_wob, models=[[4.36, 0.59, 5.32, 0.74, 0.141, 0.018, 0.928, 0.016, 307.0, -29.0, 1.0]])
assert "primary radii out" in B.dr4_text(_mod) and "wobble only" not in B.dr4_text(_mod)
print("BINARY TESTS PASSED")
