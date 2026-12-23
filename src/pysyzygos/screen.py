"""screen.py - find the actual occultation events at one site for many asteroids at once (pick tool engine).

For every asteroid (SBDB full-precision elements):
  1. positions every step_s over the window, integrated with the planets (orbits, ~0.01" vs Horizons),
  2. only times when the asteroid is above min_alt at the site and the Sun is below max_sun_alt are searched,
  3. the faintest useful star is set per asteroid by the drop rule (min_drop) and OWC's observability criterion
     (owc_limit: aperture, detection frames, MagAdjust), so small/fast asteroids only search bright stars.
     Durations for these rules use the upper size bound (an H-only size is uncertain by ~1.7x), i.e. an event is
     kept if it CAN be observable,
  4. stars along the visible path come from the bright-star index (gaia_local.BrightIndex),
  5. the corridor candidate scan finds closest approaches to the Earth's centre; each is then solved for the site
     (fundamental plane, observer on the rotating Earth), and kept if the shadow passes within r_max + reach.

Screening accuracy: asteroid positions ~2 km; star proper motion linear (no stellar parallax, like search.py today).
Stars faster than 1500 mas/yr are not searched. Final predictions: search.py with the exact Horizons SPK.

SPICE (not thread-safe): one process at a time per SPICE pool; screen() may run in worker processes, each loading the
kernels itself (load_kernels).
"""
from pysyzygos.version import __version__
import math, os
import pandas as pd
import numpy as np
from pysyzygos import orbits as O
from pysyzygos import reach            # the reach from the n-sigma limit
from pysyzygos.corridor import find_candidates, propagate_linear, pad_for_pm, _unit, EARTH_R_KM
from pysyzygos import corridor
from pysyzygos import fastkernels as FK

AU_KM = O.AU_KM
from pysyzygos.kernels import KERNELS


def load_kernels(spice, folder="."):
    """Load the base kernels (leap seconds, planets, Earth orientation) into this process's SPICE pool.

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    folder: str, the folder holding the kernels (the data folder)
    Returns: None; raises FileNotFoundError when one is missing
    """
    from pysyzygos.kernels import EARTH_PCK, historic_earth_pck
    from pysyzygos.kernels import LSK, lsk_file
    for k in KERNELS:
        p = lsk_file(folder) if k == LSK else os.path.join(folder, k)          # the newest leap-second kernel
        if not os.path.isfile(p):
            raise FileNotFoundError(f"{p} missing: run  pysyzygos setup --no-gaia  (downloads the kernels)")
        if k == EARTH_PCK and historic_earth_pck(folder):   # before 2000: the historic file, loaded first (lower rank)
            spice.furnsh(historic_earth_pck(folder))
        spice.furnsh(p)


# the chance that the shadow covers the site (math slide CA.4): the search's own formula, paths.site_probability
from pysyzygos.paths import site_probability as chance


# ----------------------------------------------------------------------------------------------- detection model
def owc_limit(dur_s, opt):
    """OWC's General Observability Criterion: an event is observable if
    StarMag < 5 log10(Aperture_cm) + 2.5 log10(MaxDuration / DetectionFrames) + 8.5 + MagAdjust.

    dur_s: float or ndarray, s, the event's (maximum) duration
    opt: dict with aperture (cm), frames (int), mag_adjust (mag)
    Returns: float or ndarray, G mag: the faintest observable star
    """
    return (5 * math.log10(opt["aperture"]) + 2.5 * np.log10(np.maximum(dur_s, 1e-9) / opt["frames"]) + 8.5
            + opt.get("mag_adjust", 0.0))


def frames_max(dur_s, star_mag, ext_mag, opt):
    """The largest number of detection frames an event allows with this equipment (owc_limit solved for the frames):
    star_mag + ext_mag < 5 log10(aperture) + 2.5 log10(dur_s / N) + 8.5 + mag_adjust  <=>  N < frames_max. The
    results filter 'detection frames >= N' compares with it (the exposure then is dur_s / N; dead time ignored).

    dur_s: float, s, the event's duration
    star_mag: float, G mag
    ext_mag: float, mag, the extinction loss at the star's altitude
    opt: dict with aperture (cm), frames (int), mag_adjust (mag)
    Returns: float, frames (not rounded)
    """
    k = 5 * math.log10(opt["aperture"]) + 8.5 + opt.get("mag_adjust", 0.0) - ext_mag - star_mag
    return float(dur_s) * 10 ** (0.4 * k)


def airmass(alt_deg):
    """Kasten & Young (1989).

    alt_deg: float or ndarray, deg, altitude
    Returns: float or ndarray, airmass
    """
    h = np.asarray(alt_deg, float)
    return 1.0 / (np.sin(np.radians(h)) + 0.50572 * (h + 6.07995) ** -1.6364)


def extinction_loss(alt_deg, opt):
    """Extra magnitudes lost to the atmosphere at this altitude, relative to the zenith (0 when extinction is off).

    alt_deg: float or ndarray, deg, altitude
    opt: dict with extinction (mag per airmass; 0 or missing: off)
    Returns: float or ndarray, mag
    """
    k = opt.get("extinction", 0.0)
    return k * (airmass(alt_deg) - 1.0) if k else 0.0


def drop_cut(min_drop):
    """A drop >= min_drop needs the star no fainter than m_ast + drop_cut (2.54 mag for 0.1).

    min_drop: float, mag, the smallest drop wanted (> 0)
    Returns: float, mag
    """
    return -2.5 * math.log10(10 ** (0.4 * min_drop) - 1.0)


def hg_mag(H, G, r_au, delta_au, cos_phase):
    """The asteroid's V magnitude by the H-G system.

    H: float, absolute magnitude
    G: float, slope parameter
    r_au: float or ndarray, AU, Sun -> asteroid distance
    delta_au: float or ndarray, AU, observer -> asteroid distance
    cos_phase: float or ndarray, cosine of the phase angle (Sun-asteroid-observer)
    Returns: float or ndarray, V mag
    """
    t = np.tan(np.arccos(np.clip(cos_phase, -1, 1)) / 2)
    phi1, phi2 = np.exp(-3.33 * t ** 0.63), np.exp(-1.87 * t ** 1.22)
    return H + 5 * np.log10(r_au * delta_au) - 2.5 * np.log10((1 - G) * phi1 + G * phi2)


# ----------------------------------------------------------------------------------------------- site
from pysyzygos.observer import Site as _ObserverSite


class Site(_ObserverSite):
    """The pick's site (observer.Site: on the Earth, WGS84, or another body) with the vectorized positions of the
    screen."""

    def __init__(self, spice, lat_deg, lon_deg, alt_m, body="earth"):
        """The pick's site (north 'explicit', as the search's).

        spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
        lat_deg, lon_deg: float, deg (east +)
        alt_m: float, m, height above the body's ellipsoid
        body: str, 'earth', 'mars', ...
        """
        super().__init__(spice, lat_deg, lon_deg, alt_m, north="explicit", body=body)

    def at(self, et):
        """Observer position (km) and local vertical, geocentric J2000, at times et: (T,3), (T,3).

        et: float or (T,) float, ET
        Returns: (pos, up): (T, 3) float km, (T, 3) float unit vectors
        """
        R = np.array([self.spice.pxform(self.frame, "J2000", float(t)) for t in np.atleast_1d(et)])
        return R @ self.itrf, R @ self.up_itrf

    def azimuth(self, et, sdir):
        """Azimuth (deg, north 0, east 90) of the direction sdir (J2000 unit vector) at time et.

        et: float, ET (TDB seconds past J2000)
        sdir: (3,) float, J2000 unit vector
        Returns: float, deg
        """
        R = np.asarray(self.spice.pxform(self.frame, "J2000", float(et)))
        return math.degrees(math.atan2(float(sdir @ (R @ self.east_itrf)), float(sdir @ (R @ self.north_itrf)))) % 360.0


from pysyzygos.observer import Space as _ObserverSpace


class SpaceSite(_ObserverSpace):
    """The pick's observer in space (observer.Space): at its own centre, no horizon."""

    def at(self, et):
        """Zeros: the observer in space is its own center and has no vertical.

        et: float or (T,) float, ET
        Returns: (pos, up): two (T, 3) float zero arrays
        """
        n = len(np.atleast_1d(et))
        return np.zeros((n, 3)), np.zeros((n, 3))

    def azimuth(self, et, sdir):
        """No horizon in space: 0.

        et: float, ET (TDB seconds past J2000)
        sdir: (3,) float, J2000 unit vector
        Returns: 0.0
        """
        return 0.0

    def visible_grid(self, U, ets):
        """(n,T) bool: the asteroid's direction U (n,T,3) at the sky positions ets allowed by the Sun's elongation
        and clear of the bodies (observer.Space.visible, vectorized; stars are tested again one by one).

        U: (n, T, 3) float, unit vectors observer -> asteroid (n asteroids, T times)
        ets: (T,) float, ET of the samples
        Returns: (n, T) bool
        """
        from pysyzygos.constants import SPACE_LIMB_PAD_DEG
        sun = np.asarray(self.spice.spkpos("SUN", ets, "J2000", "CN", self.center)[0])
        cos_e = np.einsum("ntx,tx->nt", U, sun / np.linalg.norm(sun, axis=1, keepdims=True))
        lo, hi = (math.radians(x) for x in self.elong)
        ok = (cos_e <= math.cos(lo) + 1e-12) & (cos_e >= math.cos(hi) - 1e-12)
        from pysyzygos.observer import surface
        for b in self.blockers:
            try:
                v = np.asarray(self.spice.spkpos(b, ets, "J2000", "CN", self.center)[0])
                r = float(surface(self.spice, b.lower()).a)
            except Exception:
                continue
            dist = np.linalg.norm(v, axis=1)
            rho = np.arcsin(np.clip(r / dist, 0.0, 1.0)) + math.radians(SPACE_LIMB_PAD_DEG + 0.5)   # + 0.5: grid
            cos_b = np.einsum("ntx,tx->nt", U, v / dist[:, None])
            ok &= ~((cos_b > np.cos(rho)[None, :]) & (dist[None, :] > r))
        return ok


def make_site(spice, lat_deg, lon_deg, alt_m, site=None, et0=None, et1=None, cache_dir=".", folder="."):
    """The pick's observer: Site on the Earth (site None or body earth: as always), on another body (site key body:
    its kernels loaded, e.g. Mars), or SpaceSite (body 'space': the observer's ephemeris built/loaded).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    lat_deg, lon_deg: float, deg (east +)
    alt_m: float, m, height above the ellipsoid
    site: dict or None, the sites.py entry (key body; space: spacecraft or orbit keys)
    et0, et1: float, ET (TDB seconds past J2000) or None, the window (Mars kernel, the spacecraft's SPK)
    cache_dir: str, the spacecraft SPK cache folder
    folder: str, the kernel folder (Mars kernel)
    Returns: Site or SpaceSite
    """
    body = str((site or {}).get("body", "earth")).lower()
    if body == "earth":
        return Site(spice, lat_deg, lon_deg, alt_m)
    if body == "space":
        from pysyzygos import spacecraft as SCR
        alias = SCR.load(spice, site, et0, et1, cache_dir, log=lambda *a: None)
        return SpaceSite(spice, alias, label=SCR.describe(site), elong=SCR.elong_limits(site), near=SCR.center_body(site))
    if body == "mars":
        from pysyzygos import mars
        if not mars.load(spice, et0 - 86400.0, et1 + 86400.0, folder):
            raise RuntimeError("no Mars kernel covering the window")
    return Site(spice, lat_deg, lon_deg, alt_m, body=body)

# ----------------------------------------------------------------------------------------------- helpers
def _interp(g, ets, t):
    """Cubic Lagrange interpolation of g (T,3) sampled at the uniform times ets, at times t (k,). Returns (k,3).

    g: (T, 3) float, values at the sample times (km)
    ets: (T,) float, uniform sample times (ET), T >= 4
    t: (k,) float, ET to interpolate at
    Returns: (k, 3) float
    """
    step = ets[1] - ets[0]
    x = (np.asarray(t) - ets[0]) / step
    j = np.clip(np.floor(x).astype(int) - 1, 0, len(ets) - 4)
    s = x - j                                                                       # in [1, 2) for interior points
    w = np.stack([-(s - 1) * (s - 2) * (s - 3) / 6, s * (s - 2) * (s - 3) / 2, -s * (s - 1) * (s - 3) / 2,
                  s * (s - 1) * (s - 2) / 6], 1)
    return np.einsum("kq,kqx->kx", w, np.stack([g[j + q] for q in range(4)], 1))


def _plane(sdir):
    """Fundamental-plane basis (x east, y north) for star directions sdir (k,3).

    sdir: (k, 3) float, J2000 unit vectors toward the stars
    Returns: (x, y): two (k, 3) float unit vectors (east, north)
    """
    x = np.cross([0.0, 0.0, 1.0], sdir)
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    return x, np.cross(sdir, x)


def solve_site(spice, site, g_of_t, sdir, t0, half_bracket, iters=6, dt=5.0):
    """Closest approach of the shadow axis to the observer, for k candidates at once. g_of_t(t (k,)) -> (k,3) km
    asteroid positions (astrometric geocentric); sdir (k,3). Newton on the plane offset. Returns t, miss (km),
    offset (k,2) east/north at closest approach, relative speed (km/s).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    site: Site or SpaceSite (at(t) -> observer positions)
    g_of_t: callable((k,) ET) -> (k, 3) float km, the asteroid from the observer's body center
    sdir: (k, 3) float, J2000 unit vectors toward the stars
    t0: (k,) float, ET, start values (the scan's et_guess)
    half_bracket: float or (k,) float, s, t stays within t0 +- this
    iters: int, Newton steps
    dt: float, s, step of the velocity estimate
    Returns: (t (k,) float ET, miss (k,) float km, offset (k, 2) float km east/north, speed (k,) float km/s)
    """
    ex, ny = _plane(sdir)

    def off(t):
        o, _ = site.at(t)
        d = g_of_t(t) - o
        return np.stack([np.sum(d * ex, 1), np.sum(d * ny, 1)], 1)

    t = np.asarray(t0, float).copy()
    lo, hi = t - half_bracket, t + half_bracket
    for _ in range(iters):
        p, q = off(t), off(t + dt)
        v = (q - p) / dt
        step = -np.sum(p * v, 1) / np.maximum(np.sum(v * v, 1), 1e-12)
        t = np.clip(t + step, lo, hi)
    p, q = off(t), off(t + dt)
    return t, np.hypot(p[:, 0], p[:, 1]), p, np.hypot(*(q - p).T) / dt


# ----------------------------------------------------------------------------------------------- the screen
# Math: CO.1-CO.4 (slide CO), the pick of slide PS: own orbits, corridor scan, site solve.
def screen(spice, rows, et0, et1, site, index, opt, step_s=600.0, chunk=1000, progress=None):
    """rows: list of dicts with number, name, H, G, D_km, D_max_km, a, e, i, om, w, ma, epoch (JD TDB).
    opt: reach_km, min_alt, max_sun_alt, min_drop, cam_limit, aperture, frames, mag_adjust (extinction: not used,
    the search applies it), horizon, footprint (the archive pick: spacecams.archive_opt; then the star must be on
    a camera's CCD while an FFI was exposing, the ground observability criterion is not applied, and the events carry
    camera, pixel, exposure and dip_pct). Returns a list of event dicts (one per asteroid/star/time).

    spice: the SPICE module (spiceypy, or a test stand-in), kernels loaded
    et0, et1: float, ET (TDB seconds past J2000), the window
    site: Site or SpaceSite (make_site)
    index: the bright-star index (gaia_local.BrightIndex, starcat.StarCatalog: near_path)
    step_s: float, s, orbit sample step
    chunk: int, asteroids integrated together
    progress: callable(done, total, n_events, n_searched) or None
    Returns: list of dict(number, spkid, name, H, et, star, star_mag, star_ra, star_dec (deg), m_ast, drop, dur_s,
        dur_max_s, D_km, D_est, speed_kms, miss_km, inside, star_alt, sun_alt (deg), mag_margin, cc, star_kind,
        star_ruwe, sigma_km, chance)
    """
    ets = np.arange(et0, et1 + step_s, step_s)
    space = getattr(site, "kind", "") == "space"        # an observer in space: no horizon (SpaceSite)
    obs, up = site.at(ets)
    sun = np.asarray(spice.spkpos("SUN", ets, "J2000", "LT+S", site.center)[0])
    sun_u = sun / np.linalg.norm(sun, axis=1, keepdims=True)
    dark = np.sum(sun_u * up, 1) < math.sin(math.radians(opt["max_sun_alt"]))
    sun_bary = np.asarray(spice.spkpos("SUN", ets, "J2000", "NONE", "0")[0]) / AU_KM
    sin_min = math.sin(math.radians(opt["min_alt"] - 3.0))                          # 3 deg looser than the final test
    pad = pad_for_pm(1500.0, ets)
    years = 2000.0 + ets.mean() / (365.25 * 86400.0) - corridor.GAIA_EPOCH_YEAR
    dm_drop = drop_cut(opt["min_drop"])
    hz = opt.get("horizon") or []                 # the site's horizon [(az, alt)]: replaces min_alt (config horizon_limit)
    if hz:
        from pysyzygos import horizon
    arch = opt.get("footprint")                   # the archive pick (spacecams.py): a camera's sector, e.g. TESS
    if arch:
        from pysyzygos import spacecams
        foot = spacecams.archive(arch)
    events, n_searched = [], 0
    for c0 in range(0, len(rows), chunk):
        part = rows[c0:c0 + chunk]
        el = {k: np.array([r[k] for r in part], float) for k in ("a", "e", "i", "om", "w", "ma", "epoch")}
        r_b, v_b = O.propagate(spice, el, ets)
        g = O.astrometric(spice, r_b, v_b, ets, site.center)                          # (n,T,3) km
        delta = np.linalg.norm(g, axis=2)
        U = g / delta[..., None]
        visible = (site.visible_grid(U, ets) if space else
                   (np.einsum("ntx,tx->nt", U, up) > sin_min) & dark[None, :])
        if arch:                                                                      # in a camera's field
            visible &= foot.coarse(U, ets, step_s)
        visible[:, 1:] |= visible[:, :-1].copy()                                      # one sample of slack each side
        visible[:, :-1] |= visible[:, 1:].copy()
        helio = r_b - sun_bary[None]
        rh = np.linalg.norm(helio, axis=2)
        cos_ph = np.sum(helio * g, 2) / (rh * delta)                               # phase angle at the asteroid
        speed = np.zeros_like(delta)                                                  # geocentric shadow speed, km/s
        speed[:, 1:] = np.linalg.norm(np.diff(U, axis=1), axis=2) / step_s * delta[:, 1:]
        speed[:, 0] = speed[:, 1]
        for k, row in enumerate(part):
            vis = visible[k]
            if not vis.any():
                continue
            m_ast = hg_mag(row["H"], row["G"], rh[k], delta[k] / AU_KM, cos_ph[k])
            # brightest-star rules on the visible part: drop, exposure (with the slowest relative speed ~ v - 0.5).
            # Detectability uses the upper size bound (an H-only size is uncertain by ~1.7x): "can be detectable".
            # No minimum duration here (user, 2026-10-29): any short dip is kept; the search applies min_dur_s
            # (search.handle_star, since 1.5.6 / 2026-11-23; before, no step applied it).
            dur_max = row["D_max_km"] / np.maximum(speed[k][vis] - 0.5, 0.3)
            cap = min(opt["cam_limit"], float(m_ast[vis].max()) + dm_drop,
                      float(owc_limit(dur_max.max(), opt)) if not arch else 99.0)   # archive: no ground criterion
            if cap < 0:
                continue
            # the reach from the n-sigma limit (reach.py): a rough allowance (no orbit uncertainties here), the
            # search applies the real one
            wide = reach.allowance_km(opt.get("reach_sigma", 0), delta[k], row.get("group"), row.get("a"),
                                      row.get("sig1"))
            margin = (site.surface.a + row["D_max_km"] / 2 + opt["reach_km"] + row.get("bin_km", 0.0)   # + moons' reach
                      + float(np.max(wide)))
            w = np.degrees(margin / delta[k]) + pad / 3600.0
            idx = np.where(vis)[0]
            stars = index.near_path(U[k][idx], w[idx], cap)
            n_searched += 1
            if len(stars) == 0:
                continue
            sdf = pd.DataFrame({c: stars[c].astype(float) for c in ("ra", "dec", "pmra", "pmdec", "phot_g_mean_mag")})
            sdf["source_id"] = stars["source_id"]
            names = stars.dtype.names or ()
            kinds = stars["kind"] if "kind" in names else np.zeros(len(stars), np.uint8)       # supplement stars
            ruwes = stars["ruwe"] if "ruwe" in names else np.full(len(stars), np.nan)
            path = dict(ets=ets, u=U[k], delta_km=delta[k], step_s=step_s)
            cands = FK.find_candidates(sdf, path, margin)          # NumPy, or the optional Numba scan (same)
            if len(cands) == 0:
                continue
            # the site's event can be up to margin/speed (often 10-40 min) from the Earth-centre estimate: keep a candidate
            # if the asteroid is visible (up, Sun low enough) at any sample of its solver window, not only at et_guess;
            # the exact star and Sun altitude at the solved time are checked below (as corridor.solver_bracket_s)
            half = np.clip(1.3 * margin / np.maximum(speed[k][cands.j.to_numpy()], 1e-3), step_s, 4 * 3600.0)
            jg = (cands.et_guess.to_numpy() - ets[0]) / step_s
            j0 = np.clip(np.floor(jg - half / step_s).astype(int), 0, len(ets) - 1)
            j1 = np.clip(np.ceil(jg + half / step_s).astype(int), 0, len(ets) - 1)
            cvis = np.concatenate([[0], np.cumsum(vis)])
            keep = (cvis[j1 + 1] - cvis[j0]) > 0
            cands, half = cands[keep], half[keep]
            if len(cands) == 0:
                continue
            ra, de = propagate_linear(sdf.iloc[cands.star.to_numpy()], years)
            sdir = _unit(ra, de)
            gk = g[k]
            t, miss, offs, vrel = solve_site(spice, site, lambda tt: _interp(gk, ets, tt), sdir,
                                             cands.et_guess.to_numpy(), half)
            r_max = row["D_max_km"] / 2 + row.get("bin_km", 0.0)       # a binary searched body by body: its moons too
            wq = reach.allowance_km(opt.get("reach_sigma", 0), np.interp(t, ets, delta[k]), row.get("group"),
                                    row.get("a"), row.get("sig1"))
            for q in np.where(miss <= r_max + opt["reach_km"] + wq)[0]:
                if space:                                            # the Sun's elongation, no body in front
                    if not site.visible(t[q], sdir[q])[0]:
                        continue
                    star_alt, sun_alt = 90.0, -90.0
                    if arch:                                          # on a CCD, and an FFI exposing then
                        extra = foot.event_fields(float(t[q]), float(ra[q]), float(de[q]))
                        if extra is None:
                            continue
                else:
                    o, upv = site.at(t[q])
                    star_alt = math.degrees(math.asin(float(sdir[q] @ upv[0])))
                    s_ = np.asarray(spice.spkpos("SUN", float(t[q]), "J2000", "LT+S", site.center)[0])
                    sun_alt = math.degrees(math.asin(float(s_ @ upv[0] / np.linalg.norm(s_))))
                    if star_alt < opt["min_alt"] or sun_alt > opt["max_sun_alt"]:
                        continue
                if hz and star_alt < horizon.limit(hz, site.azimuth(t[q], sdir[q]), opt.get("horizon_margin", 15.0)):
                    continue                                                  # behind the site's horizon (opt horizon)
                m_s = float(sdf.phot_g_mean_mag.iloc[cands.star.iloc[q]])
                j = int(np.clip(round((t[q] - ets[0]) / step_s), 0, len(ets) - 1))
                m_a = float(m_ast[j])
                drop = 2.5 * math.log10(1 + 10 ** (0.4 * (m_a - m_s)))
                dur = row["D_km"] / max(vrel[q], 1e-6)                                # nominal size
                dur_hi = row["D_max_km"] / max(vrel[q], 1e-6)                         # upper size bound
                # no extinction here (user, 2026-11-23): the pick and the screens stay a superset, the search
                # applies the site's extinction at the star's altitude (search.handle_star)
                margin = float(owc_limit(dur_hi, opt)) - m_s if not arch else opt["cam_limit"] - m_s
                if drop < opt["min_drop"] or (margin <= 0 and not arch):
                    continue
                sig = reach.sigma1_estimate_km(float(np.interp(t[q], ets, delta[k])), row.get("group"), row.get("a"),
                                               row.get("sig1"), row["number"])
                events.append(dict(number=row["number"], spkid=row.get("spkid"), name=row["name"], H=row["H"], et=float(t[q]),
                                   star=int(sdf.source_id.iloc[cands.star.iloc[q]]), star_mag=m_s, star_ra=float(ra[q]),
                                   star_dec=float(de[q]), m_ast=m_a, drop=drop, dur_s=dur, dur_max_s=dur_hi,
                                   D_km=row["D_km"],
                                   D_est=row.get("D_est", False), speed_kms=float(vrel[q]), miss_km=float(miss[q]),
                                   inside=bool(miss[q] <= row["D_km"] / 2), star_alt=star_alt, sun_alt=sun_alt,
                                   mag_margin=margin, cc=row.get("cc"),
                                   star_kind=int(kinds[cands.star.iloc[q]]), star_ruwe=float(ruwes[cands.star.iloc[q]]),
                                   sigma_km=sig, chance=chance(float(miss[q]), row["D_km"] / 2, sig)))
                if arch:                                                      # camera, pixel, exposure, dip estimate
                    chord = dur * math.sqrt(max(0.0, 1.0 - (float(miss[q]) / (row["D_km"] / 2)) ** 2))   # at the miss
                    kept = extra.pop("kept")
                    events[-1].update(extra, chord_s=chord,
                                      dip_pct=spacecams.dip_pct(drop, chord, extra["exposure_s"], kept))
        if progress:
            progress(min(c0 + chunk, len(rows)), len(rows), len(events), n_searched)
    return events
