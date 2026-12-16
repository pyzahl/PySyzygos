"""reach.py - the reach measured from the path's n-sigma limit (2026-11-14).

The reach (sites.py reach_km, config max_shadow_dist) is the distance an observer can travel. Before, it counted
from the shadow's edge: an event was kept if the site was within r + reach of the center line. Where the path's
uncertainty is larger than the reach, the shadow may well pass over a site that this missed. Now the reach counts
from the n-sigma limit line (the map's lines at r + n sigma from the center):

    kept if  distance from the center line < r + n * sigma1 + reach        n = 0, 1, 2, 3 (0 = as before)

for every target. A first version (2026-11-14) used it only for targets at least as large as the reach; a Horizons
sample (2026-11-15, 257 numbered asteroids) showed why that was wrong: 3 sigma > 50 km for ~90 % of the main-belt
asteroids below 50 km (median 241 km), all NEOs and Trojans sampled, while the large main-belt ones have ~5 km.
sigma is the path's 1 sigma as the map draws it (Horizons' RSS / 3, with the star's own uncertainty); its part across
the track is smaller (main belt: the error ellipse's minor axis ~0.5 of the major), a later refinement.
The distance from the center line stays as it was in the results (min_distance); the new fields say how far the
site is from the n-sigma limit.
Standard library only (numpy inside pick_widening_km, for arrays).
"""
from pysyzygos.version import __version__
from pysyzygos.constants import AU_KM, MAS_PER_PI

from pysyzygos.constants import REACH_N_MAX as N_MAX   # (constants.py)
from pysyzygos.constants import REACH_CAP_KM as CAP_KM   # (constants.py)
from pysyzygos.constants import STAR_CAP_MAS   # (constants.py)
from pysyzygos.constants import FAR_AU   # (constants.py)
from pysyzygos.constants import FAR_SIGMA_KM   # (constants.py)
FAR_GROUPS = ("tno", "other")
from pysyzygos.constants import NEAR_SIGMA_KM   # (constants.py)
from pysyzygos.constants import SIGMA_TABLE_FACTOR as TABLE_FACTOR   # (constants.py)
MAIN = "main"                # the main belt: the one group with a compromise (PICK_SIGMA_MAS, pre-screen edge); ABOUT 2.7.1
from pysyzygos.constants import PICK_SIGMA_MAS   # (constants.py)


def n_sigma(value):
    """n as an integer 0..N_MAX (None, junk -> 0).

    value: any (config/site reach_sigma)
    Returns: int, 0..N_MAX
    """
    try:
        return max(0, min(N_MAX, int(round(float(value)))))
    except (TypeError, ValueError):
        return 0


def applies(n, *_):
    """Whether the n-sigma reach is used: n > 0 (any target; extra arguments of the first version are ignored).

    n: int, n of the n-sigma limit (0..N_MAX; 0 = the plain reach)
    *_: ignored
    Returns: bool
    """
    return n > 0


def widening_km(n, sigma1_km, cap_km=CAP_KM):
    """How much farther than r + reach an event may pass: n x the 1-sigma uncertainty (capped); 0 if unknown.

    n: int, n of the n-sigma limit (0..N_MAX; 0 = the plain reach)
    sigma1_km: float or None, km, the path's 1 sigma (across the track where known)
    cap_km: float, km, the largest sigma used (cap_for)
    Returns: float, km
    """
    try:
        s = float(sigma1_km)
    except (TypeError, ValueError):
        return 0.0
    if not s > 0:
        return 0.0
    return n * min(s, cap_km)


def is_far(a_au=None, group=None, delta_km=None):
    """A far asteroid (FAR_AU): semi-major axis or distance beyond FAR_AU, or JPL group TNO / 'other' (Centaurs).
    An unknown group alone does not count.

    a_au: float or None, AU, the semi-major axis
    group: str or None, the asteroid group (picks.GROUPS key: 'main', 'trojan', 'neo', 'tno', 'other', ...)
    delta_km: float or None, km, the distance from the observer
    Returns: bool
    """
    try:
        if a_au is not None and float(a_au) > FAR_AU:
            return True
        if delta_km is not None and float(delta_km) > FAR_AU * AU_KM:
            return True
    except (TypeError, ValueError):
        pass
    return bool(group) and str(group) in FAR_GROUPS


def cap_for(far, group=None):
    """The cap on sigma for the search's widening: CAP_KM for the main belt only (a few junk orbits); none for any
    other group or a far asteroid (nothing outside the main belt is cut).

    far: bool, is_far's answer
    group: str or None, the asteroid group (picks.GROUPS key: 'main', 'trojan', 'neo', 'tno', 'other', ...)
    Returns: float, km (inf: no cap)
    """
    if far or (group and str(group) != MAIN):
        return float("inf")
    return CAP_KM


def is_main(group, a_au=None):
    """The main belt (the group with the documented compromise); unknown group: by a (1.78-5.0 AU).

    group: str or None, the asteroid group (picks.GROUPS key: 'main', 'trojan', 'neo', 'tno', 'other', ...)
    a_au: float or None, AU, the semi-major axis
    Returns: bool
    """
    if group:
        return str(group) == MAIN
    try:
        return 1.78 <= float(a_au) <= 5.0
    except (TypeError, ValueError):
        return False


def allowance_km(n, delta_km, group=None, a_au=None, table_sigma1_km=None):
    """The pick's and pre-screens' widening (km) for one asteroid: n x its sigma allowance. Main belt: PICK_SIGMA_MAS at
    the distance (capped; the compromise). Far (TNOs, Centaurs) and near groups (NEOs, Mars-crossers, Trojans):
    TABLE_FACTOR x the sigma table's value when known, else FAR_SIGMA_KM / NEAR_SIGMA_KM. delta_km may be an array.

    n: int, n of the n-sigma limit (0..N_MAX; 0 = the plain reach)
    delta_km: float or ndarray, km, the asteroid's distance from the observer
    group: str or None, the asteroid group (picks.GROUPS key: 'main', 'trojan', 'neo', 'tno', 'other', ...)
    a_au: float or None, AU, the semi-major axis
    table_sigma1_km: float or None, km, the sigma table's 1 sigma (sigmatable.py; NaN/None: unknown)
    Returns: float or ndarray (as delta_km), km
    """
    import numpy as np
    d = np.asarray(delta_km, float)
    if n <= 0:
        return 0.0 * d
    if is_main(group, a_au) and not is_far(a_au, group):
        return n * np.minimum(PICK_SIGMA_MAS * np.pi / MAS_PER_PI * d, CAP_KM)
    if table_sigma1_km is not None and table_sigma1_km == table_sigma1_km and table_sigma1_km > 0:
        return n * TABLE_FACTOR * float(table_sigma1_km) + 0.0 * d
    return n * (FAR_SIGMA_KM if is_far(a_au, group) else NEAR_SIGMA_KM) + 0.0 * d


from pysyzygos.constants import MAIN_SIGMA_MAS   # (constants.py)


def main_sigma_mas(number):
    """The typical across-track 1 sigma (mas) of a numbered main-belt asteroid (MAIN_SIGMA_MAS).

    number: int or str, the asteroid number (not a number: the last band's value)
    Returns: float, mas
    """
    try:
        n = int(number)
    except (TypeError, ValueError):
        return MAIN_SIGMA_MAS[-1][1]
    return next(s for lim, s in MAIN_SIGMA_MAS if lim is None or n < lim)


def sigma1_estimate_km(delta_km, group=None, a_au=None, table_sigma1_km=None, number=None):
    """The pick's estimate of an asteroid's 1-sigma path uncertainty across the track (km) for its chance ranking:
    main belt the typical value for its number (MAIN_SIGMA_MAS) at the distance; else the sigma table's value as it
    is (not TABLE_FACTOR x), else NEAR_SIGMA_KM / FAR_SIGMA_KM. Rough (no orbit covariance in the pick); the search
    takes Horizons' own.

    delta_km: float, km, the asteroid's distance
    group: str or None, the asteroid group (picks.GROUPS key: 'main', 'trojan', 'neo', 'tno', 'other', ...)
    a_au: float or None, AU, the semi-major axis
    table_sigma1_km: float or None, km, the sigma table's 1 sigma (sigmatable.py; NaN/None: unknown)
    number: int or None, the asteroid number (main belt: MAIN_SIGMA_MAS band)
    Returns: float, km
    """
    import math
    if is_main(group, a_au) and not is_far(a_au, group):
        return main_sigma_mas(number) * math.pi / MAS_PER_PI * float(delta_km)
    if table_sigma1_km is not None and table_sigma1_km == table_sigma1_km and table_sigma1_km > 0:
        return float(table_sigma1_km)
    return float(allowance_km(1, delta_km, group, a_au, None))


def pick_widening_km(n, delta_km, far=False):
    """The pick's widening (km) at the asteroid's distance delta_km: n x PICK_SIGMA_MAS there, capped; for a far
    asteroid n x FAR_SIGMA_KM; 0 for n 0. delta_km may be a numpy array.

    n: int, n of the n-sigma limit (0..N_MAX; 0 = the plain reach)
    delta_km: float or ndarray, km, the asteroid's distance from the observer
    far: bool, a far asteroid (FAR_SIGMA_KM)
    Returns: float or ndarray (as delta_km), km
    """
    import numpy as np
    d = np.asarray(delta_km, float)
    if n <= 0:
        return 0.0 * d
    if far:
        return n * FAR_SIGMA_KM + 0.0 * d
    return n * np.minimum(PICK_SIGMA_MAS * np.pi / MAS_PER_PI * d, CAP_KM)


def delta_max_km(a_au, e):
    """An upper bound of the asteroid's distance from the Earth (aphelion + 1 AU), km: for a pre-screen's events,
    which keep no distance.

    a_au: float, AU, semi-major axis
    e: float, eccentricity
    Returns: float, km
    """
    return (float(a_au) * (1.0 + float(e)) + 1.0) * AU_KM


def fields(n, r_km, sigma1_km, min_distance_km, used):
    """The record fields (end of the record): reach_n (the n used; 0 when the rule did not apply), reach_from_km (the
    limit line the reach counts from: r + n sigma1), reach_dist_km (the site's distance beyond it; < 0 = inside).

    n: int, n of the n-sigma limit (0..N_MAX; 0 = the plain reach)
    r_km: float, km, the body's radius
    sigma1_km: float or None, km, the path's 1 sigma used
    min_distance_km: float, km, the site's distance from the center line
    used: bool, the rule applied to this target
    Returns: dict(reach_n int, reach_from_km, reach_dist_km float km (NaN if unknown))
    """
    nn = n if used else 0
    try:
        lim = float(r_km) + nn * float(sigma1_km if nn else 0.0)
        return dict(reach_n=nn, reach_from_km=round(lim, 3), reach_dist_km=round(float(min_distance_km) - lim, 3))
    except (TypeError, ValueError):
        return dict(reach_n=nn, reach_from_km=float("nan"), reach_dist_km=float("nan"))
