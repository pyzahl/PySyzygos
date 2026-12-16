"""selfupdate.py on throwaway repositories (no network): a 'release' remote, an install cloned from it, a new version
pushed; status sees it (commits, version, CHANGELOG entry), update fast-forwards; local changes and a diverged
checkout are refused and left untouched. Needs git."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from pysyzygos import selfupdate as S

if shutil.which("git") is None:
    print("SELFUPDATE TESTS SKIPPED (no git)"); sys.exit(0)
assert S.version_tuple("v1.2.01") == (1, 2, 1) and S.version_tuple("1.4") == (1, 4, 0)
log = "# Changelog\n\n## [Unreleased]\n- x\n\n## [1.5.0] \"B\" - 2026-11-01\n- new\n\n## [1.4.0] \"B\"\n- old\n"
assert S.changelog_head(log, "1.4.0").splitlines() == ["## [Unreleased]", "- x", "", '## [1.5.0] "B" - 2026-11-01', "- new"]

T = tempfile.mkdtemp()
run = lambda *a, cwd=T: subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True)
env_git = ["-c", "user.email=t@t", "-c", "user.name=t"]
def write(repo, version, entry):
    os.makedirs(os.path.join(repo, "src", "pysyzygos"), exist_ok=True)
    open(os.path.join(repo, "src", "pysyzygos", "version.py"), "w").write(f'__version__ = "{version}"\n')
    open(os.path.join(repo, "CHANGELOG.md"), "w").write(f"# Changelog\n\n{entry}## [1.4.0] \"B\"\n- old\n")
run("git", "init", "-q", "--bare", "-b", "main", "remote.git")
run("git", "clone", "-q", "remote.git", "dev")
dev = os.path.join(T, "dev")
write(dev, "1.4.0", "")
run("git", "add", "-A", cwd=dev); run("git", *env_git, "commit", "-qm", "1.4.0", cwd=dev); run("git", "push", "-q", "origin", "main", cwd=dev)
run("git", "clone", "-q", "remote.git", "inst")
inst = os.path.join(T, "inst")
s = S.status(repo=inst, release=False)
assert s["kind"] == "git" and s["behind"] == 0 and not s["possible"] and s["reason"] == "up to date", s
# far above any real version: the CHANGELOG lines newer than the running one
write(dev, "99.0.0", "## [99.0.0] \"B\" - 2026-11-01\n- new feature\n\n")
run("git", "add", "-A", cwd=dev); run("git", *env_git, "commit", "-qm", "99.0.0: new feature", cwd=dev); run("git", "push", "-q", "origin", "main", cwd=dev)
s = S.status(repo=inst, release=False)
assert s["behind"] == 1 and s["possible"] and s["remote_version"] == "99.0.0" and "new feature" in s["changelog"], s
assert s["commits"][0][1] == "99.0.0: new feature"
# local change to a tracked file: refused, untouched
open(os.path.join(inst, "CHANGELOG.md"), "a").write("my note\n")
s = S.status(repo=inst, release=False)
assert not s["possible"] and s["dirty"] == ["CHANGELOG.md"] and "local changes" in s["reason"], s
assert S.update(lambda *a: None, repo=inst) == 1 and "my note" in open(os.path.join(inst, "CHANGELOG.md")).read()
run("git", "checkout", "--", "CHANGELOG.md", cwd=inst)
open(os.path.join(inst, "sites.py"), "w").write("private = 1\n")              # untracked files do not block
msgs = []
assert S.update(msgs.append, repo=inst, deps=False) == 0, msgs
assert '99.0.0' in open(os.path.join(inst, "src", "pysyzygos", "version.py")).read() and os.path.isfile(os.path.join(inst, "sites.py"))
assert S.status(repo=inst, release=False)["behind"] == 0
# diverged: a local commit plus a new remote one: refused
write(dev, "1.6.0", "## [1.6.0]\n- more\n\n")
run("git", "add", "-A", cwd=dev); run("git", *env_git, "commit", "-qm", "1.6.0", cwd=dev); run("git", "push", "-q", "origin", "main", cwd=dev)
open(os.path.join(inst, "mine.txt"), "w").write("x")
run("git", "add", "mine.txt", cwd=inst); run("git", *env_git, "commit", "-qm", "mine", cwd=inst)
s = S.status(repo=inst, release=False)
assert not s["possible"] and s["ahead"] == 1 and "diverged" in s["reason"], s
shutil.rmtree(T)

# install kinds (stand-ins for the folder checks and the installed metadata)
orig = (S.repo_dir, S.source_dir, S._direct_url)
try:
    S.repo_dir, S.source_dir, S._direct_url = (lambda: "/r"), (lambda: "/r"), (lambda: {})
    assert S.install_kind() == "git"
    S.repo_dir = lambda: None
    assert S.install_kind() == "zip"                               # source folder without git (ZIP, uv run there)
    S.source_dir = lambda: None
    assert S.install_kind() == "pypi"                              # site-packages, no direct_url.json: from PyPI
    S._direct_url = lambda: {"url": "file:///tmp/pysyzygos-1.5.5-py3-none-any.whl", "archive_info": {}}
    assert S.install_kind() == "zip"                               # a local wheel or folder
    # PyPI: status from a given 'latest', changelog only up to the PyPI version, the upgrade by the install's tool
    st = S.pypi_status(dict(version=S.__version__), fetch=False, latest=dict(version="99.0.0", url="u", published=""))
    assert st["kind"] == "pypi" and st["possible"] and st["remote_version"] == "99.0.0", st
    st = S.pypi_status(dict(), fetch=False, latest=dict(version=S.__version__, url="u", published=""))
    assert not st["possible"] and st["reason"].startswith("up to date"), st
    # ... a newer developer version on GitHub is named, the update stays with the releases
    now = dict(version=S.__version__, url="u", published="")
    st = S.pypi_status(dict(), fetch=False, latest=now, head=dict(commit="a" * 40, date="2026-12-16", version="99.0.1"))
    assert not st["possible"] and not st["behind"] and "99.0.1" in st["reason"] and "--channel main" in st["reason"], st
    st = S.pypi_status(dict(), fetch=False, latest=now, head=dict(commit="a" * 40, date="2026-12-16", version=S.__version__))
    assert "main" not in st and "developer version 9" not in st["reason"], st
    # the setup script saved at install time: replaced by a newer one of this version, never by an older one
    import tempfile
    d = tempfile.mkdtemp(); old, own = os.path.join(d, "setup.ps1"), os.path.join(d, "own.ps1")
    open(old, "w").write("param([switch]$Force)\n"); open(own, "w").write("# setup-revision: 5\nparam($Channel)\n")
    assert S.setup_revision(old) == 0 and S.refresh_setup(old, own) and S.setup_revision(old) == 5
    assert open(old, "rb").read().count(b"\r\n") == 2                    # Windows line ends
    open(old, "w").write("# setup-revision: 6\n")
    assert not S.refresh_setup(old, own) and S.setup_revision(old) == 6
    assert S.setup_revision(S.SETUP_SCRIPT) >= 3 and "$Channel" in open(S.SETUP_SCRIPT).read()   # in the package
    assert not S.pypi_status(dict(), fetch=False, latest=None)["possible"]
    t = "# C\n\n## [99.7.2] x\n- patch\n\n## [99.7.0] x\n- minor\n\n## [0.0.1]\n- old\n"
    assert S.changelog_between(t, "0.0.1", "99.7.0") == "## [99.7.0] x\n- minor"
    which = shutil.which
    S.shutil.which = lambda n: f"/bin/{n}"
    assert S.upgrade_command("/home/u/.local/share/uv/tools/pysyzygos")[1:] == ["tool", "upgrade", "pysyzygos"]
    assert S.upgrade_command("/home/u/.local/share/pipx/venvs/pysyzygos")[1:] == ["upgrade", "pysyzygos"]
    S.shutil.which = which
    ran = []
    class P: returncode, stdout, stderr = 0, "Successfully installed pysyzygos-99.0.0", ""
    st_orig = S.status
    S.status = lambda **k: dict(possible=True, remote_version="99.0.0", pypi={"version": "99.0.0"})
    assert S.update_pypi(log=lambda *a: None, run=lambda cmd, **k: ran.append(cmd) or P()) == 0 and ran
    S.status = lambda **k: dict(possible=False, reason="up to date", pypi={"version": "1"})
    assert S.update_pypi(log=lambda *a: None, run=lambda cmd, **k: 1 / 0) == 0      # nothing run
    # Windows setup install (PySyzygos-Setup.cmd): detected by its folder; the update runs the setup's copy
    env = {"LOCALAPPDATA": "C:\\Users\\u\\AppData\\Local"}
    ex = os.path.exists
    S.os.path.exists = lambda p: p.endswith("setup.ps1") or ex(p)
    tool = "C:\\Users\\u\\AppData\\Local\\PySyzygos\\tools\\pysyzygos"
    assert S.windows_setup(tool, env, "win32") == "C:\\Users\\u\\AppData\\Local\\PySyzygos\\setup.ps1"
    assert S.windows_setup("C:\\Users\\u\\AppData\\Roaming\\uv\\tools\\pysyzygos", env, "win32") is None
    assert S.windows_setup(tool, env, "linux") is None
    S.os.path.exists = ex
    ws = S.windows_setup
    S.windows_setup = lambda *a, **k: "C:\\setup.ps1"
    S.status = lambda **k: dict(possible=True, remote_version="99.0.0", pypi={"version": "99.0.0"})
    started = []
    assert S.update_pypi(log=lambda *a: None, run=lambda cmd, **k: 1 / 0,
                         popen=lambda cmd, **k: started.append(cmd)) == 0
    assert started and started[0][-4:] == ["C:\\setup.ps1", "-Force", "-Restart", "-Pause"], started
    assert S.pypi_status(dict(), fetch=False, latest=None)["command"].startswith("Start menu")
    S.windows_setup = ws
    S.status = st_orig
    # 'main': installed from GitHub's archive of a commit of main (the developer version without git)
    S.repo_dir, S.source_dir = (lambda: None), (lambda: None)
    sha = "0123456789abcdef0123456789abcdef01234567"
    S._direct_url = lambda: {"url": f"https://github.com/pyzahl/PySyzygos/archive/{sha}.zip", "archive_info": {}}
    assert S.install_kind() == "main" and S.main_ref() == sha
    assert S.main_ref({"url": "https://github.com/pyzahl/PySyzygos/archive/refs/heads/main.zip"}) == "main"
    assert S.main_ref({"url": "file:///tmp/x.whl"}) is None
    S.windows_setup = lambda *a, **k: None
    head = dict(commit=sha, date="2026-12-12", subject="x", version="99.1.0")
    st = S.main_status(dict(), fetch=False, head=head)
    assert st["kind"] == "main" and not st["possible"] and st["reason"].startswith("up to date"), st
    new = dict(head, commit="fedcba9876543210fedcba9876543210fedcba98", version="99.1.1")
    st = S.main_status(dict(), fetch=False, head=new, commits=[("fedcba9", "a fix"), ("aaaaaaa", "another")])
    assert st["possible"] and st["behind"] == 2 and st["remote_version"] == "99.1.1" and "fedcba98" in st["command"], st
    assert S.main_spec("abc", extras=["dr4"]) == "pysyzygos[dr4] @ https://github.com/pyzahl/PySyzygos/archive/abc.zip"
    S.shutil.which = lambda n: f"/bin/{n}"
    assert S.install_command("X @ u", "/home/u/.local/share/uv/tools/pysyzygos")[1:] == ["tool", "install", "--force",
                                                                                         "--reinstall", "X @ u"]
    S.shutil.which = which
    # update: a newer commit -> reinstall it (uv/pip), or the Windows setup with -Channel main; up to date -> nothing
    mh = S.main_head
    S.main_head = lambda timeout=15: new
    ran = []
    assert S.update_main(log=lambda *a: None, run=lambda cmd, **k: ran.append(cmd) or P()) == 0
    assert ran and ran[0][-1].endswith("fedcba9876543210fedcba9876543210fedcba98.zip"), ran
    S.main_head = lambda timeout=15: head
    assert S.update_main(log=lambda *a: None, run=lambda cmd, **k: 1 / 0) == 0          # up to date: nothing run
    S.windows_setup = lambda *a, **k: "C:\\setup.ps1"
    S.main_head = lambda timeout=15: new
    started = []
    assert S.update_main(log=lambda *a: None, run=lambda cmd, **k: 1 / 0, popen=lambda cmd, **k: started.append(cmd)) == 0
    assert started[0][-2:] == ["-Channel", "main"], started
    started = []                                                    # back to the releases
    assert S.update_main(log=lambda *a: None, run=lambda cmd, **k: 1 / 0, popen=lambda cmd, **k: started.append(cmd),
                         channel="release") == 0 and started[0][-2:] == ["-Channel", "release"]
    S.main_head, S.windows_setup = mh, ws
finally:
    S.repo_dir, S.source_dir, S._direct_url = orig
print("SELFUPDATE TESTS PASSED")
