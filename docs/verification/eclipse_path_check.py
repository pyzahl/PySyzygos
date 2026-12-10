"""Our eclipse paths (eclipse.py) against NASA's path tables (F. Espenak, eclipse.gsfc.nasa.gov/SEpath, downloaded as
SE<date><type>.html into a folder): central line, limits, Sun's altitude and central duration.

Run from the data folder:  .venv/bin/python docs/verification/eclipse_path_check.py FOLDER
NASA's UT = TD - their Delta T; ours uses the measured Earth rotation: both compared at the same TD, the longitudes
moved by the difference in Delta T (15.041"/s)."""
import glob, math, os, re, sys
sys.path.insert(0, "src")
import erfa, numpy as np, spiceypy as spice
from pysyzygos import eclipse as E, lunar, screen
screen.load_kernels(spice, ".")


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.2, ((a[1] - b[1] + 180) % 360 - 180) * 111.32 * math.cos(math.radians(a[0])))


def off_line(p, line):
    """Distance (km) of p from a polyline of (lat, lon)."""
    q = np.array([((y - p[0]) * 111.2, ((x - p[1] + 180) % 360 - 180) * 111.32 * math.cos(math.radians(p[0]))) for y, x in line])
    d = []
    for a, b in zip(q[:-1], q[1:]):
        v = b - a
        t = np.clip(-(a @ v) / max(v @ v, 1e-12), 0, 1)
        d.append(np.linalg.norm(a + t * v))
    return min(d)


for f in sorted(glob.glob(sys.argv[1] + "/SE*.html")):
    txt = re.sub("<[^>]*>", "", open(f, errors="replace").read())
    dT = float(re.search(r"Delta;T =\s*([\d.]+)", txt)[1])
    y, mon, d = re.match(r"SE(\d{4})(\w{3})(\d\d)", os.path.basename(f)).groups()
    ll = r"(\d+) ([\d.]+)([NS])\s+(\d+) ([\d.]+)([EW])"
    rows = []
    for l in txt.splitlines():
        m = re.match(r"\s*(\d\d):(\d\d)\s+" + ll + r"\s+" + ll + r"\s+" + ll + r"\s+([\d.]+)\s+(\d+)\s+(\d+|-)\s+(\d+)\s+(\d+)m([\d.]+)s", l)
        if m:
            g = m.groups()
            P = [((int(g[i]) + float(g[i + 1]) / 60) * (1 if g[i + 2] == "N" else -1), (int(g[i + 3]) + float(g[i + 4]) / 60) * (1 if g[i + 5] == "E" else -1)) for i in (2, 8, 14)]
            rows.append((f"{g[0]}:{g[1]}", *P, int(g[21]), int(g[23]), int(g[24]) * 60 + float(g[25])))
    # ET = TT (2 ms): NASA's UT + their Delta T
    ut0 = lambda hm: spice.str2et(f"{y}-{mon}-{d} {hm} TDB") + dT
    e0 = ut0(rows[0][0])
    # the measured Delta T: the Earth kernel's rotation against the model's for trial values (1 s = 15.04")
    R = np.asarray(spice.pxform("ITRF93", "J2000", e0))
    tt = 2451545.0 + e0 / 86400.0
    turn = lambda x: abs((erfa.c2t06a(2400000.5, tt - 2400000.5, 2400000.5, tt - 2400000.5 - x / 86400, 0, 0) @ R)[1, 0])
    best = min(np.arange(50, 90, 0.01), key=turn)
    shift = (dT - best) * 15.041 / 3600.0                       # deg: their Earth has turned less
    fine = E.path(spice, e0 + 5400, step_s=60.0)
    lines = {k: [p[k] for p in fine if p[k]] for k in ("north", "south")}
    D = {k: [] for k in ("centre", "north", "south", "alt", "dur")}
    for hm, n, s, c, alt, width, dur in rows:
        et = ut0(hm)
        mv = lambda p: (p[0], p[1] - shift)
        o = E.central_point(spice, et)
        if o is None: continue
        obs = lunar.SiteObserver(spice, *o, 0.0); sol = E.solve(obs, et, 300.0)
        D["centre"].append(km(mv(c), o)); D["dur"].append(sol["c3"] - sol["c2"] - dur); D["alt"].append(obs.alt_az(et, obs.target("SUN", et))[0] - alt)
        if alt >= 10:
            D["north"].append(off_line(mv(n), lines["north"])); D["south"].append(off_line(mv(s), lines["south"]))
    q = lambda k: f"{np.median(D[k]):+.2f} (max {np.max(np.abs(D[k])):.2f})"
    print(f"{y} {mon} {d} {sol['type']}: {len(rows)} rows, their Delta T {dT}, measured {best:.2f}; km: centre {q('centre')}, north {q('north')}, south {q('south')}; duration {q('dur')} s; altitude {q('alt')} deg")
