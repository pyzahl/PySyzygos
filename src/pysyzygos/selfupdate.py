"""selfupdate.py - is a newer PySyzygos available, and update it (System tab), for each way it can be installed.

    pysyzygos update            # git: pull --ff-only (+ dependencies); PyPI: pip / uv tool / pipx upgrade
    pysyzygos update --check    # only say what is available

How it was installed (install_kind):
    git   a clone (the folder PySyzygos runs from has .git): the developer version, every commit (below).
    pypi  `pip install pysyzygos`, `uv tool install pysyzygos` or `pipx install pysyzygos`: the newest version on PyPI
          (only the x.y.0 releases go there, with their Zenodo DOI) against this one; the update runs the same tool
          (`uv tool upgrade`, `pipx upgrade`, else `<python> -m pip install -U`, or `uv pip` where the venv has no pip).
    main  installed from GitHub's archive of a commit of main (Windows setup -Channel main, or `uv tool install
          "pysyzygos @ https://github.com/pyzahl/PySyzygos/archive/<commit>.zip"`): the developer version without git;
          the newest commit of main against this one, the update reinstalls that commit (the Windows setup in its own
          window, else uv tool / pip). Switch with `pysyzygos update --channel main|release`.
    zip   an unpacked source folder without .git (GitHub's "Download ZIP" or a release archive): the newest GitHub
          release with its link; no update in place (switch the folder to git, or install from PyPI).

A git checkout (the folder PySyzygos runs from has .git): `git fetch`, then the commits the tracked branch is ahead
by, the version and the CHANGELOG entry there. The update is `git pull --ff-only`: it never merges and never touches
local changes; it refuses when the checkout has changes to tracked files, has diverged, or tracks no branch. When
pyproject.toml or uv.lock changed: `uv sync` (an install made by uv) or `pip install -e .` (the folder's venv).
Without git (a ZIP): the newest GitHub release against this version, with its link. Standard library only.
"""
import argparse, json, os, re, shutil, subprocess, sys

from pysyzygos.version import __version__
from pysyzygos import urls as U

TIMEOUT_S = 30
DIST = "pysyzygos"


def repo_dir():
    """The folder PySyzygos runs from (src/pysyzygos/.. /..) if it is a git checkout, else None."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return root if os.path.exists(os.path.join(root, ".git")) else None


def source_dir():
    """The source folder PySyzygos runs from (src/pysyzygos/../.. holding pyproject.toml), git or not, else None
    (installed into site-packages)."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return root if os.path.isfile(os.path.join(root, "pyproject.toml")) else None


def _direct_url():
    """The installed distribution's direct_url.json (PEP 610: a local folder, a VCS or file URL; absent when installed
    from an index such as PyPI) as a dict; {} if absent; None if PySyzygos is not installed as a distribution."""
    from importlib import metadata
    try:
        d = metadata.distribution(DIST)
    except metadata.PackageNotFoundError:
        return None
    try:
        return json.loads(d.read_text("direct_url.json") or "{}")
    except (ValueError, OSError):
        return {}


MAIN_ARCHIVE = re.compile(r"github\.com/pyzahl/PySyzygos/archive/(?:refs/heads/)?([0-9A-Za-z._-]+?)\.(?:zip|tar\.gz)$")


def main_ref(du=None):
    """The commit (or 'main') of an install from GitHub's archive (direct_url.json's url), else None."""
    du = _direct_url() if du is None else du
    m = MAIN_ARCHIVE.search(str((du or {}).get("url", "")))
    return m.group(1) if m else None


def install_kind():
    """'git' (a clone), 'pypi' (installed from PyPI: pip, uv tool, pipx), 'main' (from GitHub's archive of a commit of
    main) or 'zip' (a source folder without git, or anything else installed from a local folder or file)."""
    if repo_dir():
        return "git"
    if source_dir():                                               # a source folder (ZIP; uv run / pip -e there)
        return "zip"
    du = _direct_url()
    if du == {}:                                                   # from an index; no local folder or file
        return "pypi"
    if main_ref(du):
        return "main"
    return "zip"


def windows_setup(prefix=None, environ=None, platform=None):
    """The Windows setup's own copy (%LOCALAPPDATA%\\PySyzygos\\setup.ps1) when PySyzygos-Setup.cmd made this
    install (its environment in %LOCALAPPDATA%\\PySyzygos\\tools), else None. Such an install updates through the
    setup: its uv is private (not on PATH), and Windows cannot replace the files of the running PySyzygos."""
    import ntpath
    environ = os.environ if environ is None else environ
    if not (platform or sys.platform).startswith("win") or not environ.get("LOCALAPPDATA"):
        return None
    app = ntpath.join(environ["LOCALAPPDATA"], "PySyzygos")
    prefix = ntpath.normcase(ntpath.abspath(prefix or sys.prefix))
    if not prefix.startswith(ntpath.normcase(ntpath.join(app, "tools")) + "\\"):
        return None
    script = ntpath.join(app, "setup.ps1")
    return script if os.path.exists(script) else None


def upgrade_command(prefix=None):
    """The command that upgrades a PyPI install in the way it was made: uv tool / pipx environments by their tool,
    else pip of this Python (uv's own venvs have no pip: 'uv pip install --python <python>')."""
    prefix = os.path.normcase(os.path.abspath(prefix or sys.prefix))
    parts = prefix.replace("\\", "/").split("/")
    if "uv" in parts and "tools" in parts and shutil.which("uv"):
        return [shutil.which("uv"), "tool", "upgrade", DIST]
    if "pipx" in parts and shutil.which("pipx"):
        return [shutil.which("pipx"), "upgrade", DIST]
    import importlib.util
    if importlib.util.find_spec("pip") is None and shutil.which("uv"):
        return [shutil.which("uv"), "pip", "install", "--python", sys.executable, "-U", DIST]
    return [sys.executable, "-m", "pip", "install", "-U", DIST]


def _extras():
    """The optional extras installed now ('fast': Numba, 'dr4': pyarrow, 'space': tess-point), kept by an update."""
    import importlib.util
    return [x for x, mod in (("fast", "numba"), ("dr4", "pyarrow"), ("space", "tess_stars2px")) if importlib.util.find_spec(mod) is not None]


def main_spec(commit, extras=None):
    """'pysyzygos[dr4] @ https://github.com/pyzahl/PySyzygos/archive/<commit>.zip'."""
    ex = _extras() if extras is None else extras
    return f"{DIST}{'[' + ','.join(ex) + ']' if ex else ''} @ {U.URL_GITHUB_ARCHIVE}{commit}.zip"


def install_command(spec, prefix=None):
    """The command that (re)installs spec in the way this install was made (uv tool, pipx, pip; as upgrade_command)."""
    prefix = os.path.normcase(os.path.abspath(prefix or sys.prefix))
    parts = prefix.replace("\\", "/").split("/")
    if "uv" in parts and "tools" in parts and shutil.which("uv"):
        return [shutil.which("uv"), "tool", "install", "--force", "--reinstall", spec]
    if "pipx" in parts and shutil.which("pipx"):
        return [shutil.which("pipx"), "install", "--force", spec]
    import importlib.util
    if importlib.util.find_spec("pip") is None and shutil.which("uv"):
        return [shutil.which("uv"), "pip", "install", "--python", sys.executable, "--reinstall", spec]
    return [sys.executable, "-m", "pip", "install", "--force-reinstall", spec]


def main_head(timeout=15):
    """dict(commit, date, subject, version) of the newest commit of main on GitHub, or None (offline)."""
    from pysyzygos import net
    try:
        with net.urlopen(U.URL_GITHUB_MAIN_HEAD, timeout=timeout) as r:
            d = json.load(r)
        out = dict(commit=d["sha"], date=str(d.get("commit", {}).get("committer", {}).get("date", ""))[:10],
                   subject=str(d.get("commit", {}).get("message", "")).splitlines()[0][:120] if d.get("commit") else "")
        with net.urlopen(U.URL_VERSION_RAW, timeout=timeout) as r:
            m = re.search(r'__version__\s*=\s*"([^"]+)"', r.read().decode("utf-8", "replace"))
        out["version"] = m.group(1) if m else ""
        return out
    except Exception:
        return None


def main_commits(old, new, timeout=15):
    """[(short hash, subject)] of the commits from old to new (GitHub compare), newest first; [] if unknown."""
    from pysyzygos import net
    try:
        with net.urlopen(f"{U.URL_GITHUB_COMPARE}{old}...{new}", timeout=timeout) as r:
            d = json.load(r)
        return [(c["sha"][:7], str(c["commit"]["message"]).splitlines()[0][:120]) for c in d.get("commits", [])][::-1][:50]
    except Exception:
        return []


def main_status(s, fetch=True, head=None, commits=None):
    """status() for an install from main's archive: the newest commit of main against the installed one."""
    ref = main_ref() or ""
    s.update(kind="main", commit=ref)
    s["command"] = ("Start menu -> PySyzygos -> Update PySyzygos" if windows_setup() else "")
    h = head if head is not None else (main_head() if fetch else None)
    s["main"] = h
    if not h:
        s.update(possible=False, behind=0, reason="no answer from GitHub (offline?)")
        return s
    same = bool(ref) and h["commit"].startswith(ref) if len(ref) >= 7 else False
    if same:
        s.update(possible=False, behind=0, remote_version=h["version"],
                 reason=f"up to date (main {h['commit'][:7]}, {h['date']})")
        return s
    cs = commits if commits is not None else (main_commits(ref, h["commit"]) if fetch and len(ref) >= 7 else [])
    s.update(possible=True, behind=len(cs) or 1, commits=cs, remote_version=h["version"], reason="")
    if not s["command"]:
        s["command"] = " ".join(os.path.basename(c) if i == 0 else c
                                for i, c in enumerate(install_command(main_spec(h["commit"]))))
    if fetch:
        from pysyzygos import net
        try:
            with net.urlopen(U.URL_CHANGELOG_RAW, timeout=15) as r:
                s["changelog"] = changelog_head(r.read().decode("utf-8", "replace"))
        except Exception:
            pass
    return s


def latest_pypi(timeout=15):
    """dict(version, url, published) of the newest PySyzygos on PyPI, or None (offline, not published)."""
    from pysyzygos import net
    try:
        with net.urlopen(U.URL_PYPI_JSON, timeout=timeout) as r:
            d = json.load(r)
        v = d["info"]["version"]
        files = d.get("releases", {}).get(v) or [{}]
        return dict(version=v, url=U.URL_PYPI_PAGE + v + "/", published=str(files[0].get("upload_time", ""))[:10])
    except Exception:
        return None


def changelog_between(text, newer_than, upto):
    """changelog_head, without the entries above `upto` (patch versions on GitHub not yet on PyPI)."""
    out, keep = [], True
    for block in re.split(r"(?m)^(?=## \[)", changelog_head(text, newer_than)):
        m = re.match(r"## \[([^\]]+)\]", block)
        if m:
            keep = m.group(1).lower() != "unreleased" and version_tuple(m.group(1)) <= version_tuple(upto)
        if keep and block.strip():
            out.append(block.rstrip())
    return "\n\n".join(out)


def git(*args, repo=None, timeout=TIMEOUT_S):
    """(returncode, stdout, stderr) of a git command in the checkout; never asks for a password."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    try:
        p = subprocess.run(["git", *args], cwd=repo or repo_dir(), capture_output=True, text=True, timeout=timeout,
                           env=env)
        return p.returncode, p.stdout.rstrip(), p.stderr.strip()    # (leading blanks matter: git status)
    except (OSError, subprocess.SubprocessError) as ex:
        return 1, "", str(ex)


def version_tuple(v):
    """(1, 4, 0) from '1.4.0' or 'v1.2.01' (missing parts 0)."""
    nums = [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def changelog_head(text, newer_than=__version__):
    """The CHANGELOG's entries above this version (the newest first): the text up to '## [<this version>]'."""
    out, keep = [], False
    for line in text.splitlines():
        m = re.match(r"## \[([^\]]+)\]", line)
        if m:
            v = m.group(1)
            if v.lower() != "unreleased" and version_tuple(v) <= version_tuple(newer_than):
                break
            keep = True
        if keep:
            out.append(line)
    return "\n".join(out).strip()


def latest_release(timeout=15):
    """dict(tag, name, url, published) of the newest GitHub release, or None (offline, no release)."""
    from pysyzygos import net
    try:
        with net.urlopen(U.URL_GITHUB_LATEST_RELEASE, timeout=timeout) as r:
            d = json.load(r)
        return dict(tag=d.get("tag_name", ""), name=d.get("name", ""), url=d.get("html_url", ""),
                    published=str(d.get("published_at", ""))[:10])
    except Exception:
        return None


def status(fetch=True, repo=None, release=True):
    """What is available: dict(kind 'git' | 'zip', version, and for git: branch, upstream, behind, ahead, dirty
    (changed tracked files), commits [(hash, subject)], remote_version, changelog (the new entries), possible
    (an update can be pulled), reason (why not), error; for a ZIP: release (latest_release), newer (bool)."""
    s = dict(version=__version__, changelog_url=U.URL_CHANGELOG)
    repo = repo or repo_dir()
    kind = "git" if repo else install_kind()
    if kind == "pypi":
        return pypi_status(s, fetch=fetch)
    if kind == "main":
        return main_status(s, fetch=fetch)
    rel = latest_release() if release else None
    s.update(release=rel, release_newer=bool(rel and version_tuple(rel["tag"]) > version_tuple(__version__)))
    if repo is None:
        s.update(kind="zip", possible=False,
                 reason="installed from a folder without git (a ZIP): no update in place. Download the new release, "
                        "or better switch the folder to git (README: 'Installed from the ZIP? Switch to git') or "
                        "install from PyPI (pip install pysyzygos)")
        return s
    s["kind"] = "git"
    if shutil.which("git") is None:
        s.update(possible=False, reason="git is not installed", behind=0)
        return s
    rc, branch, _ = git("rev-parse", "--abbrev-ref", "HEAD", repo=repo)
    rc2, upstream, _ = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", repo=repo)
    s.update(branch=branch, upstream=upstream if rc2 == 0 else "")
    if rc2 != 0:
        s.update(possible=False, reason=f"the branch '{branch}' tracks no remote branch", behind=0)
        return s
    if fetch:
        rc, _, err = git("fetch", "--quiet", repo=repo, timeout=60)
        if rc != 0:
            s.update(possible=False, reason=f"git fetch failed (offline?): {err[:160]}", behind=0, error=err)
            return s
    _, counts, _ = git("rev-list", "--left-right", "--count", "HEAD...@{u}", repo=repo)
    try:
        ahead, behind = (int(x) for x in counts.split())
    except ValueError:
        ahead = behind = 0
    _, dirty, _ = git("status", "--porcelain", "--untracked-files=no", repo=repo)
    _, log, _ = git("log", "--format=%h %s", "HEAD..@{u}", repo=repo)
    s.update(ahead=ahead, behind=behind, dirty=[l[3:] for l in dirty.splitlines() if l.strip()],
             commits=[tuple(l.split(" ", 1)) for l in log.splitlines() if l.strip()][:50])
    if behind:
        _, vtxt, _ = git("show", "@{u}:src/pysyzygos/version.py", repo=repo)
        m = re.search(r'__version__\s*=\s*"([^"]+)"', vtxt)
        s["remote_version"] = m.group(1) if m else ""
        _, ctxt, _ = git("show", "@{u}:CHANGELOG.md", repo=repo)
        s["changelog"] = changelog_head(ctxt)
    reason = ("up to date" if not behind else
              "local changes to tracked files: " + ", ".join(s["dirty"][:5]) if s["dirty"] else
              f"this checkout has {ahead} commit(s) the remote does not have (diverged): update by hand" if ahead else "")
    s.update(possible=bool(behind) and not reason, reason=reason)
    return s


def pypi_status(s, fetch=True, latest=None, head=None):
    """status() for a PyPI install: the newest version there, its changelog entries, the upgrade command; when up to
    date with the releases, also a newer developer version on GitHub (only named: the Update button stays with the
    releases).

    s: dict, filled and returned
    fetch: bool, ask PyPI and GitHub
    latest: dict of latest_pypi() or None
    head: dict of main_head() or None
    Returns: dict s"""
    s.update(kind="pypi", command="Start menu -> PySyzygos -> Update PySyzygos" if windows_setup() else
             " ".join(os.path.basename(c) if i == 0 else c for i, c in enumerate(upgrade_command())))
    p = latest if latest is not None else (latest_pypi() if fetch else None)
    s["pypi"] = p
    if not p:
        s.update(possible=False, behind=0, reason="no answer from PyPI (offline, or not published there yet)")
        return s
    newer = version_tuple(p["version"]) > version_tuple(__version__)
    s.update(remote_version=p["version"], possible=newer, behind=int(newer),
             reason="" if newer else f"up to date (PyPI {p['version']}; the developer version: {U.URL_GITHUB_REPO})")
    if not newer:
        h = head if head is not None else (main_head() if fetch else None)
        if h and h.get("version") and version_tuple(h["version"]) > version_tuple(__version__):
            s["main"] = h
            s["reason"] = (f"up to date with the releases (PyPI {p['version']}). A newer developer version "
                           f"{h['version']} ({h['date']}) is on GitHub, for testers: pysyzygos update --channel main")
    if newer and fetch:
        from pysyzygos import net
        try:
            with net.urlopen(U.URL_CHANGELOG_RAW, timeout=15) as r:
                s["changelog"] = changelog_between(r.read().decode("utf-8", "replace"), __version__, p["version"])
        except Exception:
            pass
    return s


SETUP_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "windows_setup.ps1")


def setup_revision(path):
    """The revision of a Windows setup script.

    path: str, a setup.ps1
    Returns: int (0: from before revisions, or not readable)"""
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            m = re.search(r"^# setup-revision:\s*(\d+)", f.read(), re.M)
    except OSError:
        return 0
    return int(m.group(1)) if m else 0


def refresh_setup(setup, own=SETUP_SCRIPT):
    """Replace the setup script saved at install time by this version's, if that is newer (a script from the 1.10.0
    setup file does not know -Channel and silently ignored it).

    setup: str, the saved script (windows_setup())
    own: str, the script this version brings
    Returns: bool, replaced"""
    if not os.path.isfile(setup) or setup_revision(own) <= setup_revision(setup):
        return False
    try:
        with open(own, "rb") as f:
            blob = f.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        with open(setup + ".new", "wb") as f:
            f.write(blob)
        os.replace(setup + ".new", setup)
        return True
    except OSError as ex:
        print(f"update: the saved setup script could not be replaced ({ex}); using it as it is", flush=True)
        return False


def _setup_window(setup, extra, popen=subprocess.Popen):
    """Start the Windows setup's update in its own console (it ends PySyzygos, updates, starts it again).

    setup: str, the saved setup script (brought up to date first)
    extra: list of str, more options of the script
    popen: callable, subprocess.Popen or a test stand-in
    Returns: None"""
    refresh_setup(setup)
    ps = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "WindowsPowerShell", "v1.0",
                      "powershell.exe")
    popen([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", setup, "-Force", "-Restart", "-Pause"] + extra,
          creationflags=0x00000010)                 # CREATE_NEW_CONSOLE: its own window, outlives this process


def update_main(log=print, run=subprocess.run, popen=subprocess.Popen, channel=None):
    """Reinstall the newest commit of main (or switch: channel 'main' from a PyPI install, 'release' back to PyPI).
    Returns 0 on success."""
    setup = windows_setup()
    if channel == "release":
        if setup:
            _setup_window(setup, ["-Channel", "release"], popen)
            log("update: the setup's window installs the newest release from PyPI and starts PySyzygos again")
            return 0
        cmd = install_command(DIST + ("[" + ",".join(_extras()) + "]" if _extras() else ""))
        log("update: back to the releases (PyPI): " + " ".join(cmd))
    else:
        h = main_head()
        if not h:
            log("update: no answer from GitHub (offline?)")
            return 1
        ref = main_ref() or ""
        if channel is None and len(ref) >= 7 and h["commit"].startswith(ref):
            log(f"update: nothing to do: up to date (main {h['commit'][:7]})")
            return 0
        if setup:
            _setup_window(setup, ["-Channel", "main"], popen)
            log(f"update: the setup's window installs main {h['commit'][:7]} (version {h['version']}) and starts "
                "PySyzygos again (the page reconnects by itself)")
            return 0
        cmd = install_command(main_spec(h["commit"]))
        log(f"update: PySyzygos {__version__} -> main {h['commit'][:7]} (version {h['version']}): " + " ".join(cmd))
    p = run(cmd, capture_output=True, text=True)
    log((p.stdout or "")[-3000:] + (p.stderr or "")[-3000:])
    if p.returncode != 0:
        log("update: the install failed (see above); the installed version is unchanged")
        return 1
    log("update: done. Restart PySyzygos to use it (header: power button, Restart).")
    return 0


def update_pypi(log=print, run=subprocess.run, popen=subprocess.Popen):
    """Upgrade a PyPI install with the tool that made it. Returns 0 on success."""
    s = status(fetch=True)
    if not s.get("possible"):
        log(f"update: nothing to do: {s.get('reason')}")
        return 0 if s.get("pypi") else 1
    setup = windows_setup()
    if setup:                                       # Windows setup: its update window ends PySyzygos, updates, restarts
        _setup_window(setup, [], popen)
        log(f"update: PySyzygos {__version__} -> {s['remote_version']}: the setup's update window ends PySyzygos, "
            "installs the new version and starts it again (the page reconnects by itself)")
        return 0
    cmd = upgrade_command()
    log(f"update: PySyzygos {__version__} -> {s['remote_version']} from PyPI: " + " ".join(cmd))
    p = run(cmd, capture_output=True, text=True)
    log((p.stdout or "")[-3000:] + (p.stderr or "")[-3000:])
    if p.returncode != 0:
        log("update: the upgrade failed (see above); the installed version is unchanged")
        return 1
    log("update: done. Restart PySyzygos to use it (header: power button, Restart).")
    return 0


def update(log=print, repo=None, deps=True):
    """git pull --ff-only, then the dependencies if pyproject.toml / uv.lock changed. Returns 0 on success."""
    repo = repo or repo_dir()
    if repo is None and install_kind() == "pypi":
        return update_pypi(log)
    if repo is None and install_kind() == "main":
        return update_main(log)
    s = status(fetch=True, repo=repo, release=False)
    if s["kind"] != "git" or not s.get("possible"):
        log(f"update: not possible: {s.get('reason')}")
        return 1
    _, old, _ = git("rev-parse", "HEAD", repo=repo)
    log(f"update: {s['behind']} new commit(s) from {s['upstream']}" + (f" (version {s.get('remote_version')})"
                                                                       if s.get("remote_version") else ""))
    rc, out, err = git("pull", "--ff-only", repo=repo, timeout=300)
    log(out or err)
    if rc != 0:
        log("update: git pull failed; nothing changed")
        return 1
    _, changed, _ = git("diff", "--name-only", old, "HEAD", repo=repo)
    changed = changed.splitlines()
    if deps and any(f in ("pyproject.toml", "uv.lock") for f in changed):
        uv = shutil.which("uv")
        import importlib.util                                      # the optional extras ('fast': Numba, 'dr4':
        extras = [x for x, mod in (("fast", "numba"), ("dr4", "pyarrow"), ("space", "tess_stars2px"))   # pyarrow): kept when installed (a plain
                  if importlib.util.find_spec(mod) is not None]             # uv sync would remove them)
        if uv and os.path.isfile(os.path.join(repo, "uv.lock")) and os.path.isdir(os.path.join(repo, ".venv")):
            cmd = [uv, "sync"] + [a for x in extras for a in ("--extra", x)]
        else:
            cmd = [sys.executable, "-m", "pip", "install", "-e", repo + (f"[{','.join(extras)}]" if extras else "")]
        log("update: the dependencies changed: " + " ".join(cmd))
        p = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        log((p.stdout or "")[-2000:] + (p.stderr or "")[-2000:])
        if p.returncode != 0:
            log("update: installing the dependencies failed (see above); the code is updated")
            return 1
    log(f"update: done ({len(changed)} file(s) changed). Restart PySyzygos to use it (header: power button, Restart).")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pysyzygos update", description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"PySyzygos {__version__}")
    ap.add_argument("--check", action="store_true", help="only say what is available")
    ap.add_argument("--channel", choices=["main", "release"], help="switch an installed (not git) PySyzygos: main = "
                    "the newest commit of GitHub's main (the developer version, without git), release = PyPI's "
                    "x.y.0 releases; the Update button then keeps it")
    a = ap.parse_args(argv)
    if a.channel:
        if repo_dir() or install_kind() == "zip":
            sys.exit("update --channel: for installed copies (PyPI, Windows setup, main); a git clone follows its "
                     "branch (git pull), a source folder: switch it to git")
        return update_main(lambda *x: print(*x, flush=True), channel=a.channel)
    if a.check:
        s = status()
        print(json.dumps({k: v for k, v in s.items() if k != "changelog"}, indent=1))
        if s.get("changelog"):
            print(s["changelog"])
        return 0
    return update(lambda *x: print(*x, flush=True))


if __name__ == "__main__":
    sys.exit(main())
