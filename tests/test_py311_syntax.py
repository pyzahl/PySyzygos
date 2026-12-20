"""Every source file must compile on the oldest supported Python (pyproject requires-python >= 3.11). Python 3.12
allows backslashes, nested quotes and line breaks inside f-string expressions (PEP 701), 3.11 does not; 3.12's own
parser accepts them even with feature_version=(3, 11), so this test compiles with a real Python 3.11 (found on PATH or
by uv) and skips with a note when none is installed. Found 2026-12-19: report.py had not compiled on 3.11 since
2026-12-08."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import glob, os, shutil, subprocess, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CHECK = ("import ast, sys\n"
         "bad = []\n"
         "for f in sys.argv[1:]:\n"
         "    try:\n"
         "        ast.parse(open(f, encoding='utf-8').read(), f)\n"
         "    except SyntaxError as e:\n"
         "        bad.append(f'{f}:{e.lineno}: {e.msg}')\n"
         "print('\\n'.join(bad))\n"
         "sys.exit(1 if bad else 0)\n")


def python311():
    """A Python 3.11 interpreter: python3.11 on PATH, else uv's (uv python find 3.11), else None."""
    exe = shutil.which("python3.11")
    if exe:
        return exe
    uv = shutil.which("uv")
    if uv:
        try:
            out = subprocess.run([uv, "python", "find", "3.11"], capture_output=True, text=True, timeout=30)
            if out.returncode == 0 and out.stdout.strip():
                return out.stdout.strip().splitlines()[-1]
        except (OSError, subprocess.SubprocessError):
            pass
    return None


files = sorted(glob.glob(os.path.join(ROOT, "src", "pysyzygos", "**", "*.py"), recursive=True)
               + glob.glob(os.path.join(ROOT, "tests", "*.py")) + glob.glob(os.path.join(ROOT, "docs", "verification", "*.py")))
assert len(files) > 100, len(files)
exe = python311()
if exe is None:
    print("PY311 SYNTAX TEST SKIPPED: no Python 3.11 found (install one: uv python install 3.11)")
    sys.exit(0)
r = subprocess.run([exe, "-c", CHECK] + files, capture_output=True, text=True, timeout=300)
assert r.returncode == 0, "does not compile on Python 3.11:\n" + (r.stdout + r.stderr)
print(f"PY311 SYNTAX TESTS PASSED ({len(files)} files)")
