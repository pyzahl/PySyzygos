"""extras.py - the optional extras of pyproject.toml (fast, dr4, space): what each provides, whether it is installed,
and the command that adds or removes one in the way this PySyzygos was installed (uv sync in a clone, uv tool, pipx,
pip). `pysyzygos extras [status | add NAME.. | remove NAME..] [--dry-run]`; the System tab's "Optional extras" block
runs it. Standard library only.

An extra is only ever installed or removed on the user's click: nothing in PySyzygos needs one.
"""
import importlib
import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys

from pysyzygos import selfupdate
from pysyzygos.version import __version__

# key, module to import, distributions it brings (removed again by pip), title, what it provides, installed size
EXTRAS = [
    ("fast", "numba", ("numba", "llvmlite"), "Numba: faster picks and pre-screens",
     "Compiles the pick's and the pre-screen builds' inner loops (site test, star lookup, candidate scan): the same "
     "events, about 3-10 times faster; most for long windows (a 70-day world pre-screen: 24 h -> under 4 h). Without "
     "it NumPy does the same work. Not for Intel Macs (no current Numba release there).", "about 200 MB"),
    ("dr4", "pyarrow", ("pyarrow",), "pyarrow: Gaia DR4 builds (experimental)",
     "Reads ESA's Gaia DR4 Parquet files: needed to build a DR4 star catalog yourself, its non-single-star orbits "
     "('catalog nss') and its names (Gaia DR3 cross-match). Fetching a ready-made DR4 catalog and searching with it "
     "work without it.", "about 150 MB"),
    ("space", "tess_stars2px", ("tess-point",), "tess-point: TESS archive pick",
     "MIT's TESS sector pointings and camera geometry (C. Burke, A. Levine): the archive pick and the Site tab's "
     "Camera field find the occultations TESS's cameras may have recorded (sector, camera, CCD, pixel, image). "
     "New sectors come with its updates.", "about 1 MB"),
]
KEYS = [e[0] for e in EXTRAS]


def info(key):
    """The table row of an extra.

    key: str, 'fast', 'dr4' or 'space'
    Returns: dict (key, module, dists, title, text, size); raises KeyError for an unknown key
    """
    for k, mod, dists, title, text, size in EXTRAS:
        if k == key:
            return dict(key=k, module=mod, dists=dists, title=title, text=text, size=size)
    raise KeyError(f"unknown extra {key!r} (known: {', '.join(KEYS)})")


def installed(key):
    """True if the extra's module can be imported by this Python (looked up afresh: an install by another process
    since the start counts).

    key: str
    Returns: bool
    """
    importlib.invalidate_caches()
    return importlib.util.find_spec(info(key)["module"]) is not None


def version(key):
    """The installed version of the extra's main distribution, or ''.

    key: str
    Returns: str
    """
    try:
        return importlib.metadata.version(info(key)["dists"][0])
    except importlib.metadata.PackageNotFoundError:
        return ""


def status():
    """Every extra with its state.

    Returns: list of dict (info() + installed bool, version str)
    """
    return [dict(info(k), installed=installed(k), version=version(k) if installed(k) else "") for k in KEYS]


def _venv_of(folder):
    """True if this Python runs from folder/.venv (a uv-managed clone or unpacked ZIP).

    folder: str
    Returns: bool
    """
    venv = os.path.normcase(os.path.abspath(os.path.join(folder, ".venv")))
    return os.path.normcase(os.path.abspath(sys.prefix)) == venv


def command(want, remove=(), prefix=None):
    """The command that leaves exactly the extras `want` installed, in the way this PySyzygos was installed.

    want: list of str, the extras wanted after the change (all of them, not only the new one)
    remove: list of str, the extras to take away (pip installs remove their distributions; the others reinstall
        without them)
    prefix: str or None, the environment (default sys.prefix; tests)
    Returns: (cmd list of str or None, cwd str or None, note str): None with the reason in note where it cannot be
        done from here
    """
    want = [k for k in KEYS if k in want]
    if selfupdate.windows_setup(prefix):
        return None, None, ("installed by the Windows setup: add or remove extras there (PySyzygos-Setup.cmd); its "
                            "private uv is not reachable from here")
    tag = f"[{','.join(want)}]" if want else ""
    folder = selfupdate.repo_dir() or selfupdate.source_dir()
    uv = shutil.which("uv")
    drop = [d for k in remove for d in info(k)["dists"]]
    if folder:                                            # a clone or an unpacked ZIP
        if uv and os.path.isfile(os.path.join(folder, "uv.lock")) and _venv_of(folder):
            return [uv, "sync"] + [a for k in want for a in ("--extra", k)], folder, "uv sync (the clone's .venv)"
        if remove:
            return [sys.executable, "-m", "pip", "uninstall", "-y"] + drop, None, "pip uninstall"
        return [sys.executable, "-m", "pip", "install", "-e", folder + tag], None, "pip install -e (editable)"
    kind = selfupdate.install_kind()
    if kind == "main":                                    # GitHub's archive of a commit: reinstall with the extras
        ref = selfupdate.main_ref()
        if not ref:
            return None, None, "installed from GitHub's main, but its commit is unknown"
        return selfupdate.install_command(selfupdate.main_spec(ref, want), prefix), None, "reinstall from GitHub"
    spec = f"{selfupdate.DIST}{tag}=={__version__}"
    p = os.path.normcase(os.path.abspath(prefix or sys.prefix)).replace("\\", "/").split("/")
    if "uv" in p and "tools" in p and uv:
        return [uv, "tool", "install", "--force", spec], None, "uv tool (the tool's environment is rebuilt)"
    if "pipx" in p and shutil.which("pipx"):
        return [shutil.which("pipx"), "install", "--force", spec], None, "pipx (the environment is rebuilt)"
    no_pip = importlib.util.find_spec("pip") is None and uv
    if remove:
        return ([uv, "pip", "uninstall", "--python", sys.executable] + drop if no_pip else
                [sys.executable, "-m", "pip", "uninstall", "-y"] + drop), None, "pip uninstall"
    return ([uv, "pip", "install", "--python", sys.executable, spec] if no_pip else
            [sys.executable, "-m", "pip", "install", spec]), None, "pip install"


def change(add=(), remove=(), dry_run=False, log=print, run=subprocess.run):
    """Add and/or remove extras, keeping the other installed ones.

    add: list of str, extras to install
    remove: list of str, extras to take away
    dry_run: bool, only print the command
    log: callable(str)
    run: subprocess.run or a stand-in (tests)
    Returns: int, 0 on success
    """
    for k in list(add) + list(remove):
        info(k)                                           # unknown names: KeyError with the list
    now = [k for k in KEYS if installed(k)]
    want = [k for k in KEYS if (k in now or k in add) and k not in remove]
    cmd, cwd, note = command(want, remove=[k for k in remove if k in now])
    if cmd is None:
        log(f"extras: {note}")
        return 1
    log(f"extras: {', '.join(want) or 'none'} wanted ({note}): {' '.join(cmd)}")
    if dry_run:
        return 0
    p = run(cmd, cwd=cwd, capture_output=True, text=True)
    log(((p.stdout or "")[-3000:] + (p.stderr or "")[-3000:]).strip())
    if p.returncode != 0:
        log("extras: the command failed (see above); nothing else changed")
        return 1
    missing = [k for k in add if not installed(k)]
    left = [k for k in remove if installed(k)]
    if missing or left:
        log(f"extras: still {'missing: ' + ', '.join(missing) if missing else ''}"
            f"{'; ' if missing and left else ''}{'installed: ' + ', '.join(left) if left else ''}")
        return 1
    log("extras: done. Restart PySyzygos to use the change (header: power button, Restart).")
    return 0


def main(argv=None):
    """CLI: pysyzygos extras [status | add NAME.. | remove NAME..] [--dry-run]."""
    import argparse
    ap = argparse.ArgumentParser(prog="pysyzygos extras", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("action", nargs="?", default="status", choices=("status", "add", "remove"))
    ap.add_argument("names", nargs="*", help=f"extras: {', '.join(KEYS)}")
    ap.add_argument("--dry-run", action="store_true", help="only print the command")
    a = ap.parse_args(argv)
    if a.action == "status":
        for s in status():
            print(f"{s['key']:6s} {'installed ' + s['version'] if s['installed'] else 'not installed':24s} "
                  f"{s['title']} ({s['size']})")
        _, _, note = command([k for k in KEYS if installed(k)])
        print(f"install kind: {note}")
        return 0
    if not a.names:
        ap.error(f"name one or more extras: {', '.join(KEYS)}")
    try:
        return change(a.names if a.action == "add" else (), a.names if a.action == "remove" else (), a.dry_run)
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
