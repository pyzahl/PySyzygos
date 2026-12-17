"""recordings.py: references into the movie folders (named recording folders, relative paths), kept small copies, moved
and unconnected archives, analyses made again, pushes from here and from another computer, the old inbox, IOTA Hub's
files. Made-up files in temporary folders; no network, no SPICE."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import hashlib, json, os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import obsreport as O, recordings as R, tangra_report as TR

R.WRITE_WAIT_S = 0.0                                               # (the files here are new; tested at the end)
tmp = tempfile.mkdtemp()
arch, base = os.path.join(tmp, "Video Archive"), os.path.join(tmp, "data", "observations")


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else json.dumps(data).encode() if isinstance(data, dict) else data.encode())


def movie(folder, stem="20260312_215231", first="21:52:31.572", video=b"V" * 5000, snr=6.7, software="PyStarLight 1.4.0"):
    """A movie folder as PyStarLight leaves it."""
    d = os.path.join(folder, stem)
    ev = dict(software=software, movie=stem + ".adv", object="(3450) Dommanget occ. UCAC4 595-032623",
              recording=dict(date="2026-03-12", first_utc=first, last_utc="21:53:31.5", metadata={}), step_fit=dict(events=[]))
    rep = dict(reportData=dict(formatVersion=1, result="Positive", event=dict(date="2026-03-12"),
                               asteroid=dict(number=3450, name="Dommanget"), events=[dict(
                                   secondStar=False, snr=snr, d=dict(timeUtc="2026-03-12T21:53:00.9239Z", errorSeconds=0.004),
                                   r=dict(timeUtc="2026-03-12T21:53:02.4092Z", errorSeconds=0.005))]),
               optionalData=dict(generator=dict(application="PyStarLight", version="1.4.0"),
                                 recording=dict(startUtc="2026-03-12T" + first[:8] + ".560Z"),
                                 pyStarLight=dict(eventJson=stem + ".event.json")))
    put(d + ".adv", video), put(d + ".event.json", ev), put(d + ".report.json", rep)
    put(d + ".csv", f"t,f\n{snr}\n"), put(d + ".analysis-log.txt", "log"), put(d + "-summary.png", b"png" + stem.encode())
    return d + ".event.json"


def push(ev):
    """What PyStarLight sends today: the report with the light curve, the log and the plots."""
    s = ev[:-len(".event.json")]
    rd = lambda p: open(p, "rb").read()
    n = os.path.basename(s)
    return rd(s + ".report.json"), [("lightcurve", n + ".csv", rd(s + ".csv")), ("log", n + ".analysis-log.txt", rd(
        s + ".analysis-log.txt")), ("attachment", n + "-summary.png", rd(s + "-summary.png"))]


# named folders: unique safe names, the file of this computer; the innermost one counts; none set: None
rf = os.path.join(tmp, "cfg", "folders.json")
assert R.load_roots(rf) is None
ev = movie(os.path.join(arch, "2026", "20260312_(3450) Dommanget"))
roots = R.save_roots([dict(name="Video archive", path=arch), dict(name="", path=arch + os.sep), dict(path="")], rf)
assert [r["name"] for r in roots] == ["Video_archive", "Video_Archive-2"] and R.load_roots(rf) == roots, roots
roots = R.save_roots([dict(name="video", path=arch)], rf)
assert R.to_ref(os.path.dirname(ev), roots) == ("video", "2026/20260312_(3450) Dommanget")
assert R.to_ref(arch, roots) == ("video", "") and R.to_ref(tmp, roots) is None
assert R.to_ref(os.path.dirname(ev), roots + [dict(name="y", path=os.path.join(arch, "2026"))])[0] == "y"

# entered by reference: relative path, small copies only, the movie folder untouched
before = sorted(os.listdir(os.path.dirname(ev)))
e = R.add(ev, base, roots, sha=R.sha256(ev))
assert (e["root"], e["folder"], e["asteroid"], e["sends"]) == ("video", "2026/20260312_(3450) Dommanget", "3450 Dommanget", 1), e
assert arch not in open(os.path.join(e["path"], R.RECORD)).read(), "an absolute path in the entry"
assert sorted(os.listdir(e["path"])) == ["20260312_215231" + x for x in (".analysis-log.txt", ".csv", ".event.json",
                                                                         ".report.json")] + ["recording.json"]
assert sorted(os.listdir(os.path.dirname(ev))) == before
assert {f["part"] for f in e["files"]} == {"report", "event", "lightcurve", "log", "attachment", "movie"}
assert [f["state"] for f in R.state(e, roots)["files"]] == ["found"] * 6

# the same report pushed with its files: found in the recording folder, so one entry, by reference, no plot copied
e = R.receive(*push(ev), base, roots)
assert len(R.entries(base)) == 1 and e["sends"] == 2 and e["root"] == "video" and not e["versions"], e
assert "20260312_215231-summary.png" not in os.listdir(e["path"])
f, note, og = O.from_received(e["path"])
assert f["asteroid_number"] == "3450" and f["d_time"] == "21:53:00.924" and f["snr"] == 6.7 and "PyStarLight 1.4.0" in note
assert [x["path"] for x in O.inbox(base)] == [e["path"]]

# a Tangra .lc made later is found by looking again; the files for IOTA Hub; what was uploaded is noted
put(ev.replace(".event.json", ".lc"), b"L" * 3000)
e = R.rescan(e, base, roots)
assert e["sends"] == 2 and any(f["part"] == "aperture_record" for f in e["files"])
files, left = R.hub_files(e, roots)
assert [f["slot"] for f in files] == ["attachment", "lightcurve", "log", "aperture_record", "attachment"] and left == [], files
assert files[0]["path"] == os.path.join(e["path"], os.path.basename(ev))       # our own analysis file: the kept copy
R.note_hub(e["path"], "o1", "draft", [(f["slot"], f["path"]) for f in files])
R.note_hub(e["path"], "o1", "deleted")
h = R.load(e["path"])["hub"]
assert len(h) == 1 and h[0]["status"] == "deleted" and h[0]["files"][3]["sha256"] == hashlib.sha256(b"L" * 3000).hexdigest()

# analysed again: the kept copies stay those of the report sent, until the new analysis is taken over (a version kept)
time.sleep(0.01)
movie(os.path.dirname(ev), snr=9.9, software="PyStarLight 1.5.0"), os.utime(ev, (1, 1))
e = R.rescan(R.load(e["path"]), base, roots)
st = {f["part"]: f for f in R.state(e, roots)["files"]}
assert st["event"]["state"] == "changed" and st["event"]["path"].startswith(e["path"]) and O.from_received(e["path"])[0]["snr"] == 6.7
e = R.add(ev, base, roots)
assert len(R.entries(base)) == 1 and [v["software"] for v in e["versions"]] == ["PyStarLight 1.4.0"] and e["hub"], e
assert O.from_received(e["path"])[0]["snr"] == 9.9
v = os.path.join(e["path"], "versions", e["versions"][0]["folder"])
assert json.load(open(os.path.join(v, "20260312_215231.report.json")))["reportData"]["events"][0]["snr"] == 6.7

# the drive not connected: the report still opens and uploads from the copies; .lc and plots are left out and named
away = arch + " (moved)"
ev2 = movie(os.path.join(arch, "2026", "other"), stem="20260401_200000", first="20:00:00.0", video=b"W" * 6000)
e2 = R.add(ev2, base, roots)
os.rename(arch, away)
st = R.state(R.load(e["path"]), roots)
assert st["state"] == "offline" and "not connected" in st["text"] and {f["state"] for f in st["files"]} == {"copy", "missing"}
files, left = R.hub_files(R.load(e["path"]), roots)
assert [f["slot"] for f in files] == ["attachment", "lightcurve", "log"] and len(left) == 2, left
assert O.from_received(e["path"])[0]["d_time"] == "21:53:00.924"
# another drive letter or place: only the folder's path changes, every entry is found again
roots = R.save_roots([dict(name="video", path=away)], rf)
assert all(R.state(x, roots)["state"] == "found" for x in R.entries(base))
assert R.state(e, [])["state"] == "offline" and "not set up" in R.state(e, [])["text"]

# folders moved inside the archive: located by hand (checked by content), the neighbor follows; or searched
os.makedirs(os.path.join(away, "old years"))
shutil.move(os.path.join(away, "2026"), os.path.join(away, "old years", "2026"))
assert R.state(R.load(e["path"]), roots)["state"] == "missing"
try:
    R.locate(R.load(e["path"]), os.path.join(away, "old years", "2026", "other"), base, roots)
    raise AssertionError("a wrong folder accepted")
except R.RefError as ex:
    assert ex.code == "changed"
assert R.locate(R.load(e["path"]), os.path.join(away, "old years", "2026", "20260312_(3450) Dommanget"), base, roots) == 2
assert R.load(e2["path"])["folder"] == "old years/2026/other" and R.state(R.load(e2["path"]), roots)["state"] == "found"
shutil.move(os.path.join(away, "old years", "2026", "other"), os.path.join(away, "elsewhere"))
assert R.find_moved(base, roots) == 1 and R.load(e2["path"])["folder"] == "elsewhere" and R.find_moved(base, roots) == 0
# renamed video and folder, sent again: still the same recording (its fingerprint)
d3 = os.path.join(away, "elsewhere")
for n in os.listdir(d3):
    os.rename(os.path.join(d3, n), os.path.join(d3, n.replace("20260401_200000", "renamed")))
js = json.load(open(os.path.join(d3, "renamed.event.json")))
put(os.path.join(d3, "renamed.event.json"), dict(js, movie="renamed.adv"))
assert R.add(os.path.join(d3, "renamed.event.json"), base, roots)["path"] == e2["path"] and len(R.entries(base)) == 2

# refused references: outside the folders, also through '..' or a link; another content; not here; no analysis
out = movie(os.path.join(tmp, "private"), stem="secret")
for p, sha, code in ((out, None, "outside_folders"), (os.path.join(away, "..", "private", "secret.event.json"), None, "outside_folders"),
                     (os.path.join(d3, "renamed.event.json"), "0" * 64, "changed"),
                     (os.path.join(away, "none.event.json"), None, "not_visible"), (rf, None, "not_analysis")):
    try:
        R.add(p, base, roots, sha=sha)
        raise AssertionError(f"accepted: {p}")
    except R.RefError as ex:
        assert ex.code == code, (p, ex.code, code)
try:
    os.symlink(os.path.join(tmp, "private"), os.path.join(away, "link"))
    try:
        R.add(os.path.join(away, "link", "secret.event.json"), base, roots)
        raise AssertionError("a link out of the folder accepted")
    except R.RefError as ex:
        assert ex.code == "outside_folders"
except (OSError, NotImplementedError):                      # Windows without the right to make links
    pass
assert R.folder_of(dict(root="video", folder="../private"), roots) is None
assert R.discover(os.path.join(tmp, "private"), "secret", "../cfg/folders.json")[-1][0] != "movie"

# sent by another computer: copies, one entry per recording, the former report a version; refused files
far = movie(os.path.join(tmp, "far"), stem="20260501_010101", first="01:01:01.2", video=b"X" * 10)
e = R.receive(*push(far), base, roots)
assert e["root"] is None and R.state(e, roots)["state"] == "copies" and os.path.isfile(os.path.join(e["path"], "20260501_010101-summary.png"))
movie(os.path.join(tmp, "far"), stem="20260501_010101", first="01:01:01.2", video=b"X" * 10, snr=3.3)
rep, fs = push(far)
e = R.receive(rep, fs + [("aperture_record", "a.lc", b"LC")], base, roots)
assert len(R.entries(base)) == 3 and len(e["versions"]) == 1 and [x["slot"] for x in R.hub_files(e, roots)[0]] == [
    "lightcurve", "log", "attachment", "aperture_record"], e
for bad in ([("aperture_record", "a.exe", b"")], [("aperture_record", "a.csv", b"")]):
    try:
        R.receive(rep, bad, base, roots)
        raise AssertionError(bad)
    except ValueError:
        pass
# and once the same files lie in a recording folder here: it becomes a reference, the plot's copy goes
shutil.move(os.path.join(tmp, "far"), os.path.join(away, "far"))
e = R.add(os.path.join(away, "far", "20260501_010101.event.json"), base, roots)
assert len(R.entries(base)) == 3 and e["root"] == "video" and "20260501_010101-summary.png" not in os.listdir(e["path"])

# an analysis alone: by reference when the same one lies here (its JSON written anew on the way), else the old inbox
p = R.receive_analysis(json.load(open(os.path.join(away, "far", "20260501_010101.event.json"))), base, roots)
assert p == e["path"]
p = R.receive_analysis(json.load(open(out)), base, roots)
assert p.endswith("_secret.event.json") and [x["path"] for x in O.old_inbox(base)] == [p]

# the old inbox taken over: the same recording sent three times (two analyses) is one entry; folders moved, not deleted
b2 = os.path.join(tmp, "data2", "observations")
old = movie(os.path.join(away, "night"), stem="20260601_020202", first="02:02:02.2", video=b"Y" * 10, snr=1.1)
r1 = push(old)
movie(os.path.join(away, "night"), stem="20260601_020202", first="02:02:02.2", video=b"Y" * 10, snr=2.2)
for rep, fs in (r1, r1, push(old)):
    TR.store(rep, fs, b2)
    time.sleep(1.01)
O.store_analysis(json.load(open(out)), b2)
n, left = R.merge_inbox(b2, roots)
es = R.entries(b2)
assert n == 3 and len(left) == 1 and "secret" in left[0] and len(es) == 1, (n, left, es)
assert es[0]["root"] == "video" and es[0]["sends"] == 3 and len(es[0]["versions"]) == 1 and O.from_received(es[0]["path"])[0]["snr"] == 2.2
assert len(os.listdir(os.path.join(O.inbox_dir(b2), R.MERGED))) == 3 and len(O.inbox(b2)) == 2
assert R.merge_inbox(b2, roots)[0] == 0
# taken over after a newer send: the entry keeps the newer analysis and date, the older one becomes a version
b3 = os.path.join(tmp, "data3", "observations")
TR.store(*r1, b3)
e = R.add(old, b3, roots)
time.sleep(1.01)
e = R._save(dict(e, updated=R._now()))
assert R.merge_inbox(b3, roots) == (1, []) and len(R.entries(b3)) == 1
m = R.entries(b3)[0]
assert m["updated"] == e["updated"] and O.from_received(m["path"])[0]["snr"] == 2.2 and len(m["versions"]) == 1 and m["sends"] == 2, m
v = os.path.join(m["path"], "versions", m["versions"][0]["folder"], "20260601_020202.report.json")
assert json.load(open(v))["reportData"]["events"][0]["snr"] == 1.1
# everything PyStarLight wrote goes to IOTA Hub, the recording itself never (here an .mp4 of the same name as its copy)
b3, d3 = os.path.join(tmp, "d3"), os.path.join(away, "all")
ev3 = movie(d3, stem="run")
js = json.load(open(ev3))
js["movie"] = "run.mp4"
put(ev3, js)
os.remove(os.path.join(d3, "run.adv"))
for s, _ in R.GENERATED:
    put(os.path.join(d3, "run" + s), b"x" * 10 + s.encode())
for n in ("run.pystarlight.toml", "notes.txt", "other.mp4", "run.fits"):               # not PyStarLight's output of this movie
    put(os.path.join(d3, n), "no")
e3 = R.add(ev3, b3, roots)
files, left = R.hub_files(e3, roots)
names = [os.path.basename(f["path"]) for f in files]
assert names[0] == "run.event.json" and "run.mp4" not in names and "run.mkv" in names and "run-stack.fits" in names, names
assert not set(names) & {"run.fits", "run.report.json", "run.pystarlight.toml"}, names
# other files of the folder are offered, not ticked: a plot saved by hand first; nothing of another recording's
assert [os.path.basename(f["path"]) for f in files if f["other"]] == ["notes.txt", "other.mp4"] and not any(
    f["tick"] for f in files if f["other"]), files
put(os.path.join(d3, "run-summary-mag (legend moved).png"), "mine"), put(os.path.join(d3, "run2.event.json"), "{}")
put(os.path.join(d3, "run2-summary.png"), "not ours"), put(os.path.join(d3, "run-summary.png"), "saved again by hand")
e3 = R.rescan(e3, b3, roots)
files, left = R.hub_files(e3, roots)
assert [os.path.basename(f["path"]) for f in files if f["other"]] == ["run-summary-mag (legend moved).png", "notes.txt", "other.mp4"]
assert any(f["path"].endswith("run-summary.png") and f["tick"] for f in files) and left == [], left     # (the new one goes)
# the choice is remembered
R.set_hub_choice(e3["path"], {"run-summary-mag (legend moved).png": True, "run-summary-mag.png": False})
e3 = R.load(e3["path"])
tick = {os.path.basename(f["path"]): f["tick"] for f in R.hub_files(e3, roots)[0]}
assert tick["run-summary-mag (legend moved).png"] and not tick["run-summary-mag.png"] and tick["run-summary.png"], tick
assert R.rescan(e3, b3, roots)["hub_choice"]["run-summary-mag.png"] is False                 # kept when looked at again
atts = [f for f in files if f["slot"] == "attachment"]
assert left == [] and len(files) - len(atts) == 2 and sum(not f["other"] for f in atts) == len(R.GENERATED), (left, names)
assert [f["tick"] for f in atts if not f["other"]] == [i < R.HUB_ATTACHMENTS for i in range(len(R.GENERATED))]
assert [R.file_text("attachment", n) for n in ("a-summary.png", "a.mkv", "a.event.json", "a.pystarlight.csv", "a-stack.png", "x.y")] == [
    "plot", "movie copy", "analysis", "light curve, all columns", "stacked field", "attachment"]
R.WRITE_WAIT_S = 10.0                                              # a file still being written is not sent half
os.utime(os.path.join(d3, "run.mkv"), (time.time() + 1,) * 2)
for n in os.listdir(d3):
    if n != "run.mkv":
        os.utime(os.path.join(d3, n), (time.time() - 60,) * 2)
files, left = R.hub_files(R.rescan(e3, b3, roots), roots)
assert any(x.startswith("run.mkv: still being written") for x in left) and "run.mkv" not in [os.path.basename(f["path"]) for f in files], left
print("test_recordings: ok")
