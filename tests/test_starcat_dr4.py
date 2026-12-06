"""starcat_dr4.py (EXPERIMENTAL Gaia DR4 catalog build) and the per-catalog epoch: a build from made-up DR4 Parquet
files served by a stand-in for the range requests (no network): only the needed column chunks are fetched, rows
filtered by G batch by batch, DR4 kinds (no RUWE = main, unreliable = RUWE, no pm = 2-parameter), the NSS known issue
filled from a made-up NSS file, catalog.json release/epoch, the catalog's epoch reaching corridor (propagation, no
DR3-only corrections), the memory throttle, report star names. Skipped (with a note) without pyarrow."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import io, json, math, os, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
import pandas as pd
from pysyzygos import starcat as SC, corridor, report

# ---- the epoch switch (no pyarrow needed)
corridor.set_catalog("Gaia DR4", 2017.5)
assert corridor.GAIA_EPOCH_YEAR == 2017.5 and not corridor.is_dr3()
try:
    t = corridor.epoch_time()
    assert abs(t.jd - (2451545.0 + 17.5 * 365.25)) < 1e-9 and t.scale == "tcb"
    corridor.set_catalog()
    assert abs(corridor.epoch_time().jd - 2457389.0) < 1e-9                 # J2016.0 = 2016-01-01T12:00 TCB
except ImportError:
    pass                                                                     # no astropy here
corridor.set_catalog("Gaia DR4", 2017.5)
d = pd.DataFrame(dict(pmra=[5.0], pmdec=[-3.0], ra=[10.0], dec=[20.0], phot_g_mean_mag=[9.0]))
assert corridor.gaia_pm(d, True) == (d.pmra.to_numpy(), d.pmdec.to_numpy()) or \
    np.allclose(corridor.gaia_pm(d, True), (d.pmra.to_numpy(), d.pmdec.to_numpy()))   # no EDR3 bias for DR4
corridor.set_catalog()
assert corridor.is_dr3() and corridor.GAIA_EPOCH_YEAR == 2016.0

# ---- names, steps, kinds, memory throttle (no pyarrow needed)
assert SC.stem("data/region=0012/sector_001/GaiaSource_0012_001_001.parquet") == "GaiaSource_0012_001_001"
assert SC.stem("GaiaSource_000000-003111.csv.gz") == "GaiaSource_000000-003111"
r = dict(star="123", star_release="Gaia DR4")
assert report.star_label(r)[0] == "Gaia DR4 123" and report.sky_names(r) == ""
assert report.star_label(dict(star="123"))[0] == "Gaia DR3 123" and report.sky_names(dict(star="123")) == "Gaia DR3 123"
assert SC.low_memory((1.0e9, 32e9)) and not SC.low_memory((10e9, 32e9)) and SC.low_memory((2.2e9, 32e9))
assert not SC.low_memory((None, None))

from concurrent.futures import ThreadPoolExecutor
state = {"low": True, "running": 0, "max": 0}
lock = threading.Lock()


def job(n, k):
    with lock:
        state["running"] += 1
        state["max"] = max(state["max"], state["running"])
    time.sleep(0.02)
    with lock:
        state["running"] -= 1
    return n * k


calls = []


def low():
    calls.append(1)
    if len(calls) > 3:                                                       # memory comes back after a while
        state["low"] = False
    return state["low"]


with ThreadPoolExecutor(4) as ex:
    got = sorted(f.result() for _, f in SC.throttled(ex, job, list(range(10)), (2,), 3, low=low, wait_s=0.01))
assert got == [2 * i for i in range(10)] and state["max"] <= 3, (got, state)
try:
    import pyarrow  # noqa: F401
    import pyarrow as pa, pyarrow.parquet as pq
except ImportError:
    print("test_starcat_dr4: pyarrow not installed: the Parquet part skipped (pip install pyarrow)")
    sys.exit(0)
from pysyzygos import starcat_dr4 as D4
assert D4.workers_for(6, mem=10e9) == 6 and D4.workers_for(6, mem=2e9) == 1 and D4.workers_for(6, mem=3e9) == 2

# ---- made-up DR4 files
rng = np.random.default_rng(4)
N = 5000
ra, dec = rng.uniform(30, 31, N), rng.uniform(10, 11, N)
g = rng.uniform(5, 20, N)
kind_in = rng.choice(["ok", "noruwe", "unrel", "highruwe", "twop", "nssbug"], N, p=[.6, .1, .05, .1, .05, .1])
pm = rng.normal(0, 10, (N, 2))
ruwe = np.where(kind_in == "highruwe", 3.0, np.where(np.isin(kind_in, ["noruwe", "nssbug"]), np.nan, 1.0))
nopm = np.isin(kind_in, ["twop", "nssbug"])
origin = np.where(np.isin(kind_in, ["noruwe", "nssbug"]), "nss_two_body_orbit", "all_source_astrometry")
cols = dict(solution_id=np.zeros(N, np.int64), source_id=np.arange(N, dtype=np.int64) * 7 + 1000,
            ra=ra, dec=dec, parallax=np.where(nopm, np.nan, 1.0), pmra=np.where(nopm, np.nan, pm[:, 0]),
            pmdec=np.where(nopm, np.nan, pm[:, 1]), phot_g_mean_mag=g.astype(np.float32), ruwe=ruwe.astype(np.float32),
            astrometry_origin=origin, unreliable_astrometry=kind_in == "unrel", ref_epoch=np.full(N, 2017.5),
            designation=np.array([f"Gaia DR4 {i}" for i in range(N)]), l=rng.uniform(0, 360, N),
            b=rng.uniform(-90, 90, N), big_unused=rng.normal(0, 1, N))        # columns we never fetch
for c in SC.ERR_COLS:
    cols[c] = np.full(N, 0.02, np.float32)
for c in SC.CORR_COLS:
    cols[c] = np.full(N, 0.1, np.float32)
tab = pa.table(cols)
buf = io.BytesIO()
pq.write_table(tab, buf, row_group_size=1500, compression="zstd")           # several row groups
FILES = {D4.U.URL_GAIA_DR4_FILES + "data/region=0012/sector_001/GaiaSource_0012_001_001.parquet": buf.getvalue()}
nss = pa.table(dict(source_id=cols["source_id"][kind_in == "nssbug"], solution_type=["Orbital"] * int((kind_in == "nssbug").sum()),
                    parallax=np.full(int((kind_in == "nssbug").sum()), 2.0), parallax_error=np.full(int((kind_in == "nssbug").sum()), 0.03),
                    pmra=np.full(int((kind_in == "nssbug").sum()), 7.0), pmra_error=np.full(int((kind_in == "nssbug").sum()), 0.04),
                    pmdec=np.full(int((kind_in == "nssbug").sum()), -7.0), pmdec_error=np.full(int((kind_in == "nssbug").sum()), 0.05)))
nb = io.BytesIO()
pq.write_table(nss, nb)
eb = io.BytesIO()
pq.write_table(nss.slice(0, 0), eb)                                          # the acceleration table: none of them
for t in D4.NSS_TABLES:
    FILES[D4.U.URL_GAIA_DR4_NSS + t + "/data/region=0012/sector_001/x.parquet"] = (
        nb.getvalue() if t == "NssTwoBodyOrbit" else eb.getvalue())
fetched = {"bytes": 0, "requests": 0}


def get(url, a, b):
    data = FILES[url]
    if a is None:
        return len(data)
    fetched["bytes"] += b - a + 1
    fetched["requests"] += 1
    return data[a:b + 1]


D4._range = lambda url, a, b, get_=None: get(url, a, b)                       # the stand-in for every range request
D4.list_files_at = lambda base, text=None: [(u[len(base):], len(v)) for u, v in FILES.items()
                                            if u.startswith(base) and u[len(base):].startswith("data/")]

# only the needed columns: far less than the file (no merging of nearby chunks in a file this small)
D4.MERGE_GAP = 0
url = next(iter(FILES))
size = len(FILES[url])
t14 = D4.read_columns(url, size, gmax=14.0)
assert t14.num_rows == int((g <= 14.0).sum()) and int(t14.schema.metadata[b"rows_in_file"]) == N
assert "big_unused" not in t14.column_names and fetched["bytes"] < 0.8 * size, (fetched, size)

# a whole build (serial), the NSS step, the catalog's epoch
out = os.path.join(tempfile.mkdtemp(), "gaia_dr4_t")
name = url[len(D4.U.URL_GAIA_DR4_FILES):]
st = SC.build(out, gmax=16.0, workers=0, files=[(name, size)], release="dr4")
man = json.load(open(os.path.join(out, "catalog.json")))
assert st["complete"] and man["release"] == "Gaia DR4" and man["ref_epoch"] == 2017.5
assert man["nss_fix"]["wanted"] == man["nss_fix"]["filled"] == int(((kind_in == "nssbug") & (g <= 16)).sum())
C = SC.StarCatalog(out)
assert C.release == "Gaia DR4" and corridor.GAIA_EPOCH_YEAR == 2017.5 and not SC.is_dr3(out)
core = np.asarray(C.core)
sid = core["source_id"]
i = (sid - 1000) // 7
k = SC.kind_of(core["flags"])
want = np.select([kind_in[i] == "twop", np.isin(kind_in[i], ["unrel", "highruwe"])], [2, 1], 0)
assert np.array_equal(k, want), (np.unique(k[k != want]), np.unique(kind_in[i][k != want]))
bug = kind_in[i] == "nssbug"
assert np.allclose(core["pmra"][bug], 7.0) and np.allclose(core["parallax"][bug], 2.0)
assert np.all((core["flags"][np.isin(kind_in[i], ["noruwe", "nssbug"])] & SC.FLAG_NSS) > 0)
assert len(core) == int((g <= 16).sum())
steps = SC.build_steps(out)
assert steps[1][1] == "done" and steps[2][1] == "pending" and SC.update_available(out) is None
assert SC.build_steps(out, xref=False)[2][1] == "skipped"
# star names: DR4 id -> (stand-in dr3_neighbourhood) -> DR3 id -> a stand-in DR3 catalog's xref part
import shutil
d3 = os.path.join(tempfile.mkdtemp(), "gaia_dr3_g16")
shutil.copytree(out, d3)
m3 = json.load(open(os.path.join(d3, "catalog.json")))
m3.update(release="Gaia DR3", ref_epoch=2016.0)
m3.pop("nss_fix", None)
c3 = np.load(os.path.join(d3, "core.npy"))
c3["source_id"] = c3["source_id"] * 3 + 5                                     # DR3 ids differ from DR4's
rng3 = np.random.default_rng(9)
perm = rng3.permutation(len(c3))                                              # and the DR3 rows are in another order
c3 = c3[perm]
np.save(os.path.join(d3, "core.npy"), c3)
x3 = np.zeros(len(c3), SC.XREF)
x3["ucac4"] = np.arange(len(c3)) + 1
x3["hip"] = np.where(np.arange(len(c3)) % 10 == 0, np.arange(len(c3)) + 7, 0)
np.save(os.path.join(d3, "xref.npy"), x3)
json.dump(dict(group="xref", build_id=m3["build_id"], n_stars=m3["n_stars"]), open(os.path.join(d3, "xref.json"), "w"))
m3["groups"] = ["core", "quality", "extras", "xref"]
json.dump(m3, open(os.path.join(d3, "catalog.json"), "w"))
assert SC.is_dr3(d3) and "xref" in SC.groups_present(d3)
ids4 = np.asarray(SC.StarCatalog(out).core["source_id"])
prob = rng3.uniform(0, 1, len(ids4)) > 0.1                                    # 10 % without a probable match
nb = pa.table(dict(source_id=ids4, dr3_source_id=ids4 * 3 + 5, angular_distance=np.zeros(len(ids4), np.float32),
                   magnitude_difference=np.zeros(len(ids4), np.float32), proper_motion_propagation=np.ones(len(ids4), bool),
                   probable_match=prob))
nbb = io.BytesIO()
pq.write_table(nb, nbb)
FILES[D4.U.URL_GAIA_DR4_XMATCH + D4.NB_TABLE + "/data/region=0012/sector_001/nb.parquet"] = nbb.getvalue()
got = D4.build_xref_dr4(out, dr3=d3)
x4 = np.load(os.path.join(out, "xref.npy"))
assert "xref" in SC.groups_present(out) and got["with_dr3_id"] == int(prob.sum())
row3 = {int(v): i for i, v in enumerate(c3["source_id"])}
want_u = np.array([x3["ucac4"][row3[int(v) * 3 + 5]] if p else 0 for v, p in zip(ids4, prob)])
want_h = np.array([x3["hip"][row3[int(v) * 3 + 5]] if p else 0 for v, p in zip(ids4, prob)])
assert np.array_equal(x4["ucac4"], want_u) and np.array_equal(x4["hip"], want_h)
assert SC.build_steps(out, xref=True)[2][1] == "done"
corridor.set_catalog("Gaia DR4", 2017.5)

# publish to a synced mirror folder (pack, hidden copies, entry + index; again = nothing new; refusals)
root, work = tempfile.mkdtemp(), tempfile.mkdtemp()
dest = SC.publish(out, root, work=work, log=lambda *a: None)
entry = json.load(open(os.path.join(dest, SC.MIRROR_ENTRY)))
idx = json.load(open(os.path.join(root, SC.MIRROR_INDEX)))
assert os.path.basename(dest).startswith("catalog_dr4_") and entry["release"] == "Gaia DR4" and entry["experimental"]
assert {f["part"] for f in entry["parts"]} == set(SC.groups_present(out)) and len(idx["catalogs"]) == 1
assert all(os.path.isfile(os.path.join(dest, f["archive"] + ".sha256")) for f in entry["parts"])
assert not [f for f in os.listdir(dest) if f.startswith(".")] and entry["parts"][0]["archive"].startswith("gaia_dr4_g16_v1_")
mt = {f: os.path.getmtime(os.path.join(dest, f)) for f in os.listdir(dest) if f.endswith(".xz")}
SC.publish(out, root, work=work, log=lambda *a: None)                         # again: the archives stay
assert mt == {f: os.path.getmtime(os.path.join(dest, f)) for f in os.listdir(dest) if f.endswith(".xz")}
assert len(json.load(open(os.path.join(root, SC.MIRROR_INDEX)))["catalogs"]) == 1
# ... and from the mirror again: its list, the newest DR4 entry, download + checks + unpack into a new folder
from pysyzygos import gaia_local as GL
GL._fetch_resume = lambda url, size, dst, tries=6: shutil.copyfile(url[len("file://"):], dst)
ents = SC.published(roots=["file://" + root + "/"])
e = SC.choose_published(ents, "dr4", 16)
assert e and e["base"].endswith(os.path.basename(dest) + "/") and SC.choose_published(ents, "dr4", 18) is None
d5 = os.path.join(tempfile.mkdtemp(), "gaia_dr4_g16")
SC.fetch_published(d5, e, ("quality", "xref"))
assert SC._manifest(d5)["build_id"] == SC._manifest(out)["build_id"] and not SC.is_dr3(d5)
assert set(SC.groups_present(d5)) == {"core", "quality", "xref"}
assert np.array_equal(np.load(os.path.join(d5, "core.npy")), np.load(os.path.join(out, "core.npy")))
assert np.array_equal(np.load(os.path.join(d5, "xref.npy")), np.load(os.path.join(out, "xref.npy")))
bad = dict(e, parts=[dict(p, sha256="0" * 64) if p["part"] == "extras" else p for p in e["parts"]])
try:                                                                        # list and mirror disagree: refused
    SC.fetch_published(d5, bad, ("extras",))
    raise AssertionError("a mismatching archive was installed")
except SystemExit:
    pass
man["partial_sky"] = True
json.dump(man, open(os.path.join(out, "catalog.json"), "w"))
try:
    SC.publish(out, root, work=work, log=lambda *a: None)
    raise AssertionError("a partial-sky catalog was published")
except SystemExit:
    pass
corridor.set_catalog()

# --- high-RUWE stars: sigma with Gaia's pm error (DR4) scaled by sqrt(RUWE), capped; DR3 rule unchanged below the cap
import pandas as pd
from pysyzygos import gaia_local as GL, starcat_dr4 as D4
s = GL.star_sigma_mas(GL.KIND_RUWE, 77.06, 2.83, 2.17, 9.5)                  # 13281 Aliciahall's DR4 star
assert abs(s - math.hypot(2.83, 2.17 * 9.5) * math.sqrt(77.06)) < 1e-6 and 150 < s < 200, s
assert GL.star_sigma_mas(GL.KIND_RUWE, 371.5, 10.4, 5.79, 9.5) == GL.RUWE_SIGMA_CAP_MAS   # the duplicate: capped
e = 0.3 * 2.0                                                                 # DR3 (no pm error): as before
assert abs(GL.star_sigma_mas(GL.KIND_RUWE, 2.0, 0.3, None, 10.0) - math.hypot(e, e * 10.0)) < 1e-9
assert GL.star_sigma_mas(GL.KIND_RUWE, 191.0, 5.0, None, 10.0) == GL.RUWE_SIGMA_CAP_MAS
assert GL.star_sigma_mas(GL.KIND_MAIN, 1.0, 0.01, 0.01, 10.0) is None

# --- DR4 duplicate twins (the 429835 case of 2026-12-24: bright star, plausible companion, its RUWE-371 twin)
star = dict(source_id=2802338552866909824, ra=12.82064420704723, dec=22.854051166935232, g=13.17, ruwe=371.5)
cos = math.cos(math.radians(star["dec"]))
near = pd.DataFrame(dict(
    source_id=[2802338552866909952, 2802338552867468032, star["source_id"]],
    ra=[star["ra"] + 0.45 / 3600 / cos, star["ra"] + 0.20 / 3600 / cos, star["ra"]],
    dec=[star["dec"] + 0.4 / 3600, star["dec"] - 0.29 / 3600, star["dec"]],
    phot_g_mean_mag=[8.46, 12.97, 13.17], ruwe=[1.03, 41.56, 371.5]))
t = D4.twin_of(star, near)
assert t and t["source_id"] == 2802338552867468032 and abs(t["sep_arcsec"] - math.hypot(0.2, 0.29)) < 0.01, t
assert "duplicate of Gaia DR4 2802338552867468032" in D4.twin_text(t) and "RUWE 41.6" in D4.twin_text(t)
assert D4.twin_of(dict(star, ruwe=77.0), near) is None                        # RUWE below TWIN_RUWE: no twin
assert D4.twin_of(star, near.iloc[[0, 2]]) is None                           # only the bright star (5 mag apart)
far = near.copy(); far.loc[1, "dec"] = star["dec"] + 1.5 / 3600
assert D4.twin_of(star, far) is None                                         # partner farther than 1"
bad = near.copy(); bad.loc[1, "ruwe"] = 200.0
assert D4.twin_of(star, bad) is None                                         # partner not much better
assert D4.twin_text(None) == ""
print("test_starcat_dr4: ok")
