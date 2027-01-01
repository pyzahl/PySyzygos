"""mapclean: map files of events in no current results list, favorite or saved list are removed; files of current
events (any list, any of their times), named in a record, of favorites and saved lists, young files and names
without an event stamp stay; old .tmp files go; a dry run deletes nothing. In a temporary folder."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import sys, os, json, sqlite3, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import mapclean as M, cleanup as CL

root = tempfile.mkdtemp()
maps = os.path.join(root, "maps")
os.makedirs(maps)
OLD = time.time() - 3 * 86400


def touch(name, old=True):
    p = os.path.join(maps, name)
    with open(p, "wb") as f:
        f.write(b"x" * 100)
    if old:
        os.utime(p, (OLD, OLD))
    return p


con = sqlite3.connect(os.path.join(root, "pysyzygos.db"))
con.executescript("""CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE events (id INTEGER PRIMARY KEY, run_id INTEGER, series INTEGER, kind TEXT, target_id TEXT, best_utc TEXT,
  best_et REAL, star TEXT, record TEXT);
CREATE TABLE favorites (key TEXT PRIMARY KEY, pos INTEGER, entry TEXT);""")
con.executemany("INSERT INTO meta VALUES (?, ?)", [("schema", "1"), ("series", "5"), ("series:moon", "7")])


def ev(series, rec):
    con.execute("INSERT INTO events (series, target_id, best_utc, record) VALUES (?, ?, ?, ?)",
                (series, rec["target_id"], rec["best_utc"], json.dumps(rec)))


ev(5, dict(target_id="218001", best_utc="2026-10-05T01:02:03.4", site_name="Home"))         # current main list
ev(4, dict(target_id="1234", best_utc="2026-09-01T10:00:00.0"))                              # an older list
ev(7, dict(target_id="L:Moon", best_utc="2027-01-20T03:54:10", d_utc="2027-01-20T03:54:10",
           r_utc="2027-01-20T04:40:00", map_kml="maps/odd_name_map.kml"))                    # current Moon list
ev(7, dict(target_id="L:Eclipse", best_utc="2027-02-06T16:00:00", d_utc="2027-02-06T15:10:00"))
con.execute("INSERT INTO favorites VALUES (?, ?, ?)", ("99_x", 0, json.dumps(dict(
    key="99_x", record=dict(target_id="99", best_utc="2025-05-05T05:05:05")))))
con.commit()
con.close()
os.makedirs(os.path.join(root, "favorites", "lists", "trip"))
with open(os.path.join(root, "favorites", "lists", "trip", "list.json"), "w") as f:
    json.dump(dict(name="trip", entries=[dict(key="7_y", record=dict(target_id="7", best_utc="2024-04-04T04:04:04"))]), f)

keep = [touch("218001_20261005T0102_at-Home.kml"), touch("218001_20261005T0102_at-Home_globe.svg"),
        touch("218001_20261005T0102_at-Home_path.npz"),
        touch("L-Moon_20270120T0354_at-Home_D_123.svg"), touch("L-Moon_20270120T0440_at-Home_R_123.svg"),
        touch("odd_name_map.kml"),                                 # named by the record
        touch("L-Moon_20270206T1510_at-Home_map_lunar_eclipse.kml"),   # L:Eclipse files carry L-Moon
        touch("99_20250505T0505.svg"),                             # a favorite
        touch("7_20240404T0404.kml"),                              # a saved list
        touch("1234_20260901T1000.kml", old=False),                # young: a run may still write
        touch("notes.txt")]                                        # no event stamp
gone = [touch("1234_20260901T1000.svg"),                           # older list only
        touch("218001_20261005T0101_at-Home.kml"),                 # a rerun a minute off
        touch("L-Moon_20250101T0000_at-Home_D_5.svg"),
        touch("x.svg.tmp")]

r = M.run(root, "maps")
assert r["files"] == len(gone) and r["deleted"] == 0, r
assert all(os.path.exists(p) for p in keep + gone)                # dry run
assert r["events"] == 3, r                                         # current series only (5 and 7)
r = M.run(root, "maps", yes=True)
assert r["deleted"] == len(gone) and r["deleted_bytes"] == 100 * len(gone), r
missing = [p for p in keep if not os.path.exists(p)]
assert not missing, missing
assert not any(os.path.exists(p) for p in gone)
assert "removed 4 unused map files" in M.text(r), M.text(r)
assert M.run(root, "maps")["files"] == 0
assert M.text(M.run(root, "maps")).startswith("no unused map files")

# stamps and the target's file id
assert M.stamp("2026-10-05T01:02:03.4") == "20261005T0102" and M.stamp("2026-10-05 01:02") == "20261005T0102"
assert M.stamp("") == "" and M.stamp("soon") == ""
assert M.STAMP.match("2026 ED138_20261101T0000.kml").group(1) == "2026 ED138"
assert M.STAMP.match("617+P_20260104T2243_at-X.kml").group(1) == "617+P"
assert M.STAMP.match("20261005T0102.kml") is None

# no map folder, no database: nothing to do
empty = tempfile.mkdtemp()
assert M.run(empty, "maps")["files"] == 0

# the CLI: dry run, then --yes
touch("1234_20260901T1000_again.svg")
cwd = os.getcwd()
os.chdir(root)
try:
    assert CL.main(["--maps"]) == 0 and os.path.exists(os.path.join(maps, "1234_20260901T1000_again.svg"))
    assert CL.main(["--maps", "--yes"]) == 0 and not os.path.exists(os.path.join(maps, "1234_20260901T1000_again.svg"))
finally:
    os.chdir(cwd)
print("test_mapclean OK")
