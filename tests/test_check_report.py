"""obscheck.compare_report: observed D/R of an own report against a fresh prediction at the station (mid-time,
along-track km, predicted chord, implied distance from the center line in km and sigma, a miss, the shift since the
favorite's prediction). No search here: a stand-in record."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import obscheck as OC

hit = dict(best_utc="2026-11-29T08:38:44.487", r_km="2.56", min_distance="1.43", max_duration_s="0.925",
           path_sigma1_km="3.49", p_site="0.5")
f = dict(date="2026-11-29", d_time="08:38:44.200", r_time="08:38:45.000", outcome="POSITIVE")
r = OC.compare_report(f, hit, old=dict(best_utc="2026-11-29T08:38:44.000", min_distance="2.00"))
v = 2 * 2.56 / 0.925
assert abs(r["obs_dur_s"] - 0.8) < 1e-9 and abs(r["dt_mid_s"] - 0.113) < 1e-6 and abs(r["along_km"] - 0.113 * v) < 1e-6
assert abs(r["pred_chord_s"] - 0.925 * (1 - (1.43 / 2.56) ** 2) ** 0.5) < 1e-9
assert abs(r["implied_dist_km"] - 2.56 * (1 - (0.8 / 0.925) ** 2) ** 0.5) < 1e-9
assert abs(r["old_shift_s"] - 0.487) < 1e-6 and r["sigma1_km"] == 3.49
assert any("1σ" in x for x in r["lines"]) and any("moved +0.49 s" in x for x in r["lines"]), r["lines"]
# a chord longer than the central duration; a miss inside / outside the predicted shadow; D/R across midnight
long = OC.compare_report(dict(f, r_time="08:38:45.500"), hit)
assert "implied_dist_km" not in long and any("larger" in x for x in long["lines"])
miss = OC.compare_report(dict(date="2026-11-29", outcome="NEGATIVE"), hit)
assert any("inside the shadow" in x for x in miss["lines"])
out = OC.compare_report(dict(date="2026-11-29", outcome="NEGATIVE"), dict(hit, min_distance="5.0"))
assert any("agrees" in x for x in out["lines"])
mn = OC.compare_report(dict(date="2026-11-30", d_time="23:59:59.900", r_time="00:00:00.500", outcome="POSITIVE"),
                       dict(hit, best_utc="2026-11-30T00:00:00.200"))
assert abs(mn["obs_dur_s"] - 0.6) < 1e-6 and abs(mn["dt_mid_s"]) < 1e-6, mn
print("test_check_report: ok")
