"""The Numba kernels of fastkernels.py (imported only when Numba is installed). Each mirrors a NumPy function of
shadowtrack.py step by step (same formulas, same order, same float32 places) as a loop over events; the tests
(tests/test_fastkernels.py) and the verify mode compare them with it."""
from pysyzygos.constants import KM_PER_DEG   # (constants.py)
import math
import numpy as np
from numba import njit, prange
from pysyzygos.shadowtrack import EARTH_R_KM


@njit(cache=True, inline="always")
def ground_reach(sin_h, rho_km, sin_min):              # = shadowtrack.ground_reach, one value
    R = EARTH_R_KM
    q = rho_km / R
    cA = math.sqrt(max(1.0 - sin_h * sin_h, 0.0))
    c_lo, c_hi = cA - q, cA + q
    s_hi = 1.0 if c_lo <= 0.0 else math.sqrt(max(1.0 - c_lo * c_lo, 0.0))
    s_lo = max(-1.0 if c_hi >= 1.0 else math.sqrt(max(1.0 - c_hi * c_hi, 0.0)), sin_min)
    d = max(max(s_hi - sin_h, sin_h - s_lo), 0.0)
    chord = math.sqrt(rho_km * rho_km + (R * d) ** 2)
    return 2.0 * R * math.asin(min(chord / (2.0 * R), 1.0))


@njit(cache=True, parallel=True)
def near_site(lat_lo, lat_hi, lon_w, lon_width, sin_lo, sin_hi, rho, sin_min, lat, lon, n_pad):
    """= shadowtrack.near_site with _reach_pad (n_pad points + 3 %), per event."""
    c = len(rho)
    out = np.zeros(c, np.bool_)
    for i in prange(c):
        span = sin_hi[i] - sin_lo[i]                    # float32, as b["sin_hi"] - b["sin_lo"]
        best = -np.inf
        for k in range(n_pad):
            u = k / (n_pad - 1)
            sh = float(sin_lo[i]) + float(span) * u
            sh = min(max(sh, -1.0), 1.0)
            g = ground_reach(sh, rho[i], sin_min)
            if g > best or math.isnan(g):
                best = g
        km = 1.03 * best + 1.0
        dlat = km / KM_PER_DEG
        edge = min(abs(lat) + dlat, 89.0)
        dlon = km / (KM_PER_DEG * max(math.cos(math.radians(edge)), 0.02))
        ok = (lat_lo[i] - dlat <= lat) and (lat_hi[i] + dlat >= lat)
        if not ok:
            continue
        rel = (np.float32(lon) - lon_w[i]) % np.float32(360.0)   # float32, as NumPy 2 computes it there
        out[i] = (rel <= lon_width[i] + dlon) or (rel >= 360.0 - dlon)
    return out

@njit(cache=True, inline="always")
def interp3(g, t0, step, t, out):                       # = shadowtrack.interp (cubic Lagrange), one time
    x = (t - t0) / step
    j = int(math.floor(x)) - 1
    j = min(max(j, 0), g.shape[0] - 4)
    s = x - j
    w0 = -(s - 1) * (s - 2) * (s - 3) / 6
    w1 = s * (s - 2) * (s - 3) / 2
    w2 = -s * (s - 1) * (s - 3) / 2
    w3 = s * (s - 1) * (s - 2) / 6
    for a in range(3):
        out[a] = w0 * g[j, a] + w1 * g[j + 1, a] + w2 * g[j + 2, a] + w3 * g[j + 3, a]

@njit(cache=True, parallel=True)
def site_mask(et, half, x0, y0, vx, vy, ax, ay, sdir, ex, ny, thr, lin, pos, up, g0, gstep, sun, s0, sstep,
              sin_alt, sin_sun):
    """= shadowtrack.site_mask's loop body, per event: the first segment between samples that comes within thr
    while the star is up and the Sun down at one of its ends ends the event's test."""
    c = len(et)
    n = len(lin)
    keep = np.zeros(c, np.bool_)
    for i in prange(c):
        S = np.empty(3)
        U = np.empty(3)
        Z = np.empty(3)
        prx = pry = 0.0
        pok = False
        for k in range(n):
            tau = et[i] + half[i] * lin[k]
            dt = tau - et[i]
            px = x0[i] + vx[i] * dt + ax[i] * dt * dt
            py = y0[i] + vy[i] * dt + ay[i] * dt * dt
            interp3(pos, g0, gstep, tau, S)
            interp3(up, g0, gstep, tau, U)
            nu = math.sqrt(U[0] * U[0] + U[1] * U[1] + U[2] * U[2])
            for a in range(3):
                U[a] /= nu
            rx = px - (S[0] * ex[i, 0] + S[1] * ex[i, 1] + S[2] * ex[i, 2])
            ry = py - (S[0] * ny[i, 0] + S[1] * ny[i, 1] + S[2] * ny[i, 2])
            star_up = U[0] * sdir[i, 0] + U[1] * sdir[i, 1] + U[2] * sdir[i, 2]
            interp3(sun, s0, sstep, tau, Z)
            sun_up = U[0] * Z[0] + U[1] * Z[1] + U[2] * Z[2]
            ok = (star_up > sin_alt) and (sun_up < sin_sun)
            if k > 0 and (ok or pok):
                dx, dy = rx - prx, ry - pry
                u = -(prx * dx + pry * dy) / max(dx * dx + dy * dy, 1e-12)
                u = min(max(u, 0.0), 1.0)
                if math.hypot(prx + u * dx, pry + u * dy) <= thr[i]:
                    keep[i] = True
                    break
            prx, pry, pok = rx, ry, ok
    return keep


@njit(cache=True, inline="always")
def _d2(S, U, D2, i, j):                                # = corridor.find_candidates' squared plane distance
    return max(2.0 - 2.0 * (S[i, 0] * U[j, 0] + S[i, 1] * U[j, 1] + S[i, 2] * U[j, 2]), 0.0) * D2[j]


@njit(cache=True)
def _scan_star(S, U, D2, mc2, i, out_j, k0):
    """Local minima of star i's squared distance along the path below mc2 (corridor.find_candidates' rule: <= the
    previous sample, < the next, the path's ends padded with inf). Writes their sample indices from out_j[k0] when
    out_j is not empty; returns how many."""
    m = U.shape[0]
    prev = np.inf
    cur = _d2(S, U, D2, i, 0)
    k = 0
    for j in range(m):
        nxt = _d2(S, U, D2, i, j + 1) if j + 1 < m else np.inf
        if cur <= prev and cur < nxt and cur < mc2:
            if len(out_j):
                out_j[k0 + k] = j
            k += 1
        prev = cur
        cur = nxt
    return k


@njit(cache=True, parallel=True)
def scan_minima(S, U, D2, mc2):
    """All (star, sample) local minima of corridor.find_candidates, star by star (no (stars x samples) arrays):
    pairs (k, 2) ordered by star, then sample."""
    n = S.shape[0]
    counts = np.zeros(n, np.int64)
    none = np.empty(0, np.int64)
    for i in prange(n):
        counts[i] = _scan_star(S, U, D2, mc2, i, none, 0)
    start = np.zeros(n + 1, np.int64)
    for i in range(n):
        start[i + 1] = start[i] + counts[i]
    js = np.empty(start[n], np.int64)
    for i in prange(n):
        if counts[i]:
            _scan_star(S, U, D2, mc2, i, js, start[i])
    out = np.empty((start[n], 2), np.int64)
    for i in prange(n):
        for k in range(start[i], start[i + 1]):
            out[k, 0] = i
            out[k, 1] = js[k]
    return out


@njit(cache=True, parallel=True)
def in_discs(S, C, cosr):                               # = gaia_local.near_path_mask's disc test (S @ C.T >= cosr)
    n = S.shape[0]
    out = np.zeros(n, np.bool_)
    for i in prange(n):
        x, y, z = S[i, 0], S[i, 1], S[i, 2]
        for k in range(C.shape[0]):                     # the first disc that holds the star ends its loop
            if x * C[k, 0] + y * C[k, 1] + z * C[k, 2] >= cosr[k]:
                out[i] = True
                break
    return out

