"""test_extras.py - the optional extras table and the add/remove command per install kind (stand-ins: no installs)."""
import _testtmp  # noqa: F401  (temporary files in one folder, removed at exit)
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from pysyzygos import extras as E, selfupdate as SU  # noqa: E402

# the table: every pyproject extra described, keys as in pyproject.toml
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
py = open(os.path.join(root, "pyproject.toml"), encoding="utf-8").read()
for k in E.KEYS:
    assert f"\n{k} = [" in py, k
    i = E.info(k)
    assert i["title"] and len(i["text"]) > 60 and i["size"] and i["dists"], i
try:
    E.info("nope")
    raise AssertionError("unknown extra accepted")
except KeyError:
    pass
for s in E.status():
    assert isinstance(s["installed"], bool) and (s["version"] or not s["installed"]), s


def kind(repo=None, src=None, inst="pypi", ref=None, winsetup=None):
    """Stand-ins for selfupdate's install detection."""
    SU.repo_dir = lambda: repo
    SU.source_dir = lambda: src
    SU.install_kind = lambda: inst
    SU.main_ref = lambda du=None: ref
    SU.windows_setup = lambda prefix=None, environ=None, platform=None: winsetup


E.shutil = types.SimpleNamespace(which=lambda n: f"/bin/{n}")
E.importlib.util.find_spec = (lambda real: (lambda m, *a: types.SimpleNamespace() if m == "pip" else real(m, *a)))(
    E.importlib.util.find_spec)

# a uv-managed clone: uv sync with all wanted extras (removing = leaving one out)
clone = tempfile.mkdtemp()
open(os.path.join(clone, "uv.lock"), "w").close()
kind(repo=clone)
real_prefix = sys.prefix
sys.prefix = os.path.join(clone, ".venv")
cmd, cwd, note = E.command(["space", "fast"])
assert cmd == ["/bin/uv", "sync", "--extra", "fast", "--extra", "space"] and cwd == clone, cmd
cmd, _, _ = E.command([], remove=["fast"])
assert cmd == ["/bin/uv", "sync"], cmd
# a clone with its own pip venv: pip install -e, pip uninstall to remove
sys.prefix = os.path.join(tempfile.mkdtemp(), "venv")
cmd, _, _ = E.command(["dr4"])
assert cmd[-3:] == ["install", "-e", clone + "[dr4]"], cmd
cmd, _, _ = E.command([], remove=["fast"])
assert cmd[-4:] == ["uninstall", "-y", "numba", "llvmlite"], cmd
# PyPI: uv tool / pipx rebuild the environment with the version installed; pip adds or uninstalls
kind()
cmd, _, _ = E.command(["space"], prefix="/home/u/.local/share/uv/tools/pysyzygos")
assert cmd[:4] == ["/bin/uv", "tool", "install", "--force"] and cmd[4] == f"pysyzygos[space]=={E.__version__}", cmd
cmd, _, _ = E.command([], prefix="/home/u/.local/pipx/venvs/pysyzygos")
assert cmd[1:3] == ["install", "--force"] and cmd[3] == f"pysyzygos=={E.__version__}", cmd
cmd, _, _ = E.command(["fast"], prefix="/opt/venv")
assert cmd[-2:] == ["install", f"pysyzygos[fast]=={E.__version__}"], cmd
cmd, _, _ = E.command([], remove=["space"], prefix="/opt/venv")
assert cmd[-3:] == ["uninstall", "-y", "tess-point"], cmd
# GitHub main: reinstall that commit with the extras
kind(inst="main", ref="abc1234")
cmd, _, _ = E.command(["fast"], prefix="/opt/venv")
assert any("pysyzygos[fast] @ " in c and "abc1234" in c for c in cmd), cmd
# the Windows setup: not from here
kind(winsetup="C:/x/setup.ps1")
cmd, _, note = E.command(["fast"])
assert cmd is None and "Windows setup" in note, note

# change(): keeps the installed ones, dry run runs nothing, a stand-in run checks the result
sys.prefix = os.path.join(clone, ".venv")
kind(repo=clone)
state = {"fast": True, "dr4": False, "space": False}
E.installed = lambda k: state[k]
ran, out = [], []
assert E.change(add=["space"], dry_run=True, log=out.append, run=lambda *a, **k: ran.append(a)) == 0 and not ran
assert "--extra fast --extra space" in out[0], out


def run_ok(cmd, **kw):
    ran.append(cmd)
    state["space"] = "--extra" in cmd and "space" in cmd
    return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")


out.clear()
assert E.change(add=["space"], log=out.append, run=run_ok) == 0 and state["space"], out
assert ran[-1] == ["/bin/uv", "sync", "--extra", "fast", "--extra", "space"] and "Restart" in out[-1], (ran, out)
fail = lambda cmd, **kw: types.SimpleNamespace(returncode=1, stdout="", stderr="boom")
assert E.change(remove=["fast"], log=out.append, run=fail) == 1 and "failed" in out[-1], out
sys.prefix = real_prefix
print("test_extras: all passed")
