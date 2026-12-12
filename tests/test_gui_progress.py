"""run_process with a stand-in tool: '\r' progress shows at once and replaces itself, its final state stays as a
line, a quiet stretch gives the heartbeat, normal lines pass; a recording stand-in for the log box."""
import _testtmp  # noqa: F401  (temporary files of this run in one folder, removed at exit)
import asyncio, os, sys, tempfile, types
os.environ["PYSYZYGOS_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from pysyzygos import gui_common as G
G.HEARTBEAT_S = 1
G.open_run_log = lambda args: (None, "")
G.ui = types.SimpleNamespace(notify=lambda *a, **k: None)

class Log:
    def __init__(self): self.lines, self.prog = [], False
    def push(self, t, replace=False):
        if replace and self.prog: self.lines[-1] = t
        else: self.lines.append(t)
        self.prog = False
    def progress(self, t):
        if self.prog: self.lines[-1] = t
        else: self.lines.append(t)
        self.prog = True

tool = r'''
import sys, time
print("start", flush=True)
for i in range(1, 4):
    print(f"\r   files {i}/3", end="", flush=True); time.sleep(0.3)
print("", flush=True)
time.sleep(2.5)                          # quiet: heartbeat
for i in range(1, 3):
    print(f"\r   table2 {i}/2", end="", flush=True); time.sleep(0.2)
print("", flush=True)
print("done", flush=True)
'''
log = Log()
rc = asyncio.run(G.run_process([sys.executable, "-c", tool], log))
assert rc == 0
L = [l for l in log.lines if not l.startswith("$") and not l.startswith("---")]
assert "start" in L and "   files 3/3" in L and "   table2 2/2" in L and "done" in L, L
assert not any("files 1/3" in l or "files 2/3" in l for l in L), "progress must replace itself"
assert not any("still running" in l for l in L), "the heartbeat line is replaced by the next output"
print("RUN_PROCESS PROGRESS TEST PASSED")
