"""searchstars.py - stars for the search: the Gaia archive cone of the old windows mode, and the checks after a run
(Gaia archive double-star check, WDS and VSX) (from search.py; split 2026-12-15).

Import-safe: the run state (config, the observer, warnings) is in searchstate.py, set by search.py.
"""
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.time import Time
import numpy as np

from pysyzygos import corridor, db, doubles
from pysyzygos.searchstate import WARNINGS

from pysyzygos import searchstate as S


def gaia_cone(ra_deg, dec_deg, radius_arcmin, mag_limit):
    """Archive cone query, used only by the old "windows" search mode (the corridor mode reads the local Gaia copy).
    Not cached. Async: the sync launch_job silently truncates at 2000 rows.

    ra_deg, dec_deg: float, deg, the cone's center (ICRS)
    radius_arcmin: float, arcmin
    mag_limit: float, G mag
    Returns: pandas DataFrame (source_id, ra, dec, parallax, pmra, pmdec, phot_g_mean_mag, ruwe,
        radial_velocity) or None
    """
    query = f"""
    SELECT 
        source_id, ra, dec, parallax, pmra, pmdec, phot_g_mean_mag, ruwe, radial_velocity
    FROM gaiadr3.gaia_source
    WHERE 1=CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra_deg}, {dec_deg}, {radius_arcmin / 60.0}))
    AND phot_g_mean_mag <= {mag_limit}
    AND pmra IS NOT NULL AND pmdec IS NOT NULL -- Required for propagation
    AND ruwe < 1.4
    """
    ok, why = doubles.archive_status()
    if not ok:
        print(f"An error occurred: {why}")
        return None
    try:
        from astroquery.gaia import Gaia        # here only: importing it contacts the Gaia archive (7 s, 2026-10-16)
        return Gaia.launch_job_async(query).get_results().to_pandas()
    except Exception as e:
        print(f"An error occurred: {e}")
        return None


# fetch_and_propagate_stars(): df = gaia_cone(...).copy(); then your existing SkyCoord /
# apply_space_motion block, unchanged. Never cache that part.
def fetch_and_propagate_stars(
    ra_deg, dec_deg, event_time_str, radius_arcmin=10.0, mag_limit=16.0
):
    """Fetches Gaia DR3 stars and propagates their RA/Dec to a specific event time.

    Parameters:
    ra_deg (float): Center RA in decimal degrees (ICRS)
    dec_deg (float): Center Dec in decimal degrees (ICRS)
    event_time_str (str): Target date/time in ISO format (e.g., '2026-11-05
    12:00:00')
    radius_arcmin (float): Cone search radius in arcminutes
    mag_limit (float): Faintest G-band magnitude to include

    Returns: pandas DataFrame of gaia_cone + ra_YYYYMMDD, dec_YYYYMMDD (deg at the event), or None
    """
    # Parse target time and define reference epochs
    target_time = Time(event_time_str, scale="utc")
    gaia_epoch = Time("2016-01-01T12:00:00", scale="tcb")  # Gaia DR3 J2016.0 reference
    # gaia_cone(...)      -> raw Gaia table (epoch 2016.0)
    # propagate(df, time) -> adds ra_YYYYMMDD / dec_YYYYMMDD, never cached
    
    print(
        f"Querying Gaia DR3 & propagating positions to: {target_time.iso} UTC..."
    )

    df = gaia_cone(ra_deg, dec_deg, radius_arcmin, mag_limit)
    if df is None:
        return None
        
    # Handle missing or negative parallaxes safely by clipping them to 0 (very distant stars)
    #safe_parallax = np.where(
    #    df["parallax"].isna() | (df["parallax"] < 0), 0, df["parallax"]
    #)
    safe_parallax = np.clip(df["parallax"].fillna(0.0).to_numpy(), 0.01, None)   # mas, i.e. 100 kpc max
    
    # Initialize SkyCoord array at the native Gaia J2016.0 epoch
    stars_j2016 = SkyCoord(
        ra=df["ra"].values * u.deg,
        dec=df["dec"].values * u.deg,
        distance=CoordinateDistance(safe_parallax),
        pm_ra_cosdec=corridor.gaia_pm(df, getattr(S.config, "gaia_pm_bias", True))[0] * u.mas / u.yr,
        pm_dec=corridor.gaia_pm(df, getattr(S.config, "gaia_pm_bias", True))[1] * u.mas / u.yr,
        radial_velocity=(np.nan_to_num(df["radial_velocity"].to_numpy(float)) if getattr(S.config, "star_rv", True)
                         and "radial_velocity" in df else np.zeros(len(df))) * u.km / u.s,
        obstime=gaia_epoch,
        frame="icrs",
    )
    
    # Apply 3D space motion propagation to the target event epoch
    # This handles proper motion and positional changes accurately
    stars_target_epoch = stars_j2016.apply_space_motion(
        new_obstime=target_time
    )
    
    # Append the new highly precise computed coordinates back into the table
    df[f"ra_{target_time.datetime.strftime('%Y%m%d')}"] = (
        stars_target_epoch.ra.deg
    )
    df[f"dec_{target_time.datetime.strftime('%Y%m%d')}"] = (
        stars_target_epoch.dec.deg
    )

    print(f"Successfully processed {len(df)} stars.")
    return df


def CoordinateDistance(parallax_mas):
    """Helper to convert parallax safely to distance.

    parallax_mas: (n,) float, mas
    Returns: astropy Quantity (n,), pc (100,000 pc where the parallax is not > 0)
    """
    # Where parallax is 0, place the star effectively at infinity (100,000 parsecs)

    # Create a mask for where the parallax is safe
    condition = parallax_mas > 0

    # Compute safely: out fills the fallback value, where restricts execution
    distance_pc = np.divide(1000.0, parallax_mas, out=np.full_like(parallax_mas, 100000.0), where=condition)
    return distance_pc * u.pc


def online_double_check(records):
    """After the search: Gaia archive check of this run's event stars (doubles.py; config gaia_online_check), one
    query for all; updates their rows in the hit log. Skipped quietly when off, offline or slow.

    records: list of dict, this run's hit records (star_ra, star_dec deg, mag, ...); updated in place
    Returns: None
    """
    if not records or not getattr(S.config, "gaia_online_check", True):
        return
    if S.LOCAL_ONLY:
        print(f"* Gaia online check: local data only, not asked ({len(records)} event star(s))")
        return
    if not corridor.is_dr3():                    # the archive check matches Gaia DR3 source ids
        print(f"* Gaia online check: {corridor.GAIA_RELEASE} catalog (experimental): not asked (the check uses DR3 "
              f"ids); its own flags are in the catalog's quality part ({len(records)} event star(s))")
        return
    # a format-2 catalog with its quality part has the star's flags, and every neighbour that matters (up to DMAG
    # fainter) when it reaches that deep with all stars (supplement on): the archive adds nothing for such events
    local_all = (S.LOCAL is not None and getattr(S.LOCAL, "quality", None) is not None
                 and getattr(S.LOCAL, "sup", False))
    if local_all:
        skip = [r for r in records if float(r["mag"]) + doubles.DMAG <= S.LOCAL.gmax]
        records = [r for r in records if float(r["mag"]) + doubles.DMAG > S.LOCAL.gmax]
        if skip:
            print(f"* Gaia online check: {len(skip)} event star(s) fully covered by the local catalog (G <= "
                  f"{S.LOCAL.gmax:g} with Gaia's flags), not asked")
        if not records:
            return
        why = (f"stars fainter than G {S.LOCAL.gmax - doubles.DMAG:g}: neighbours up to {doubles.DMAG:g} mag "
               f"fainter go "
               f"beyond the catalog's G {S.LOCAL.gmax:g}; Gaia's flags of the stars are local already")
    elif S.LOCAL is not None and hasattr(S.LOCAL, "quality") and S.LOCAL.quality is None:
        why = "the catalog has no quality part: Gaia's flags and neighbours from the archive"
    elif S.LOCAL is not None and hasattr(S.LOCAL, "quality"):
        why = "the high-RUWE stars are switched off: neighbours among them from the archive"
    else:
        why = "an old-format catalog (no Gaia flags in it): flags and neighbours from the archive"
    rad = float(getattr(S.config, "companion_radius_arcsec", 4.0))
    print(f"* Gaia online check of {len(records)} event star(s) (close and double stars; {why}) ...")
    archive = doubles.fetch_online([(r["star_ra"], r["star_dec"]) for r in records], rad)
    if archive is None:
        WARNINGS["online_check"] = (f"Gaia online check of {len(records)} event star(s) not done "
                                    f"({doubles.LAST_SKIP.get('why', 'archive offline or slow')}): close/double-star "
                                    f"notes from the local catalog only")
        return
    upd = doubles.online_fields(records, rad, archive)
    n = db.update_events(S.DB, records, upd, lst=getattr(S.config, "results_list", "main"))
    flagged = sum(1 for u in upd if u["double_hint"])
    print(f"* Gaia online check: {n} event(s) updated, {flagged} with a close or double star note")


def star_info_check(records):
    """After the search: known double stars (WDS) and variables (AAVSO VSX) at the event stars (starinfo.py; config
    star_info / GUI System checkbox), local copies or VizieR; updates their rows in the results database.

    records: list of dict, this run's hit records (star_ra, star_dec deg, mag, ...); updated in place
    Returns: None
    """
    from pysyzygos import starinfo
    how = starinfo.mode()
    if not records or how == "off":
        return
    if S.LOCAL_ONLY:
        how = "local"                                             # the local copies only (none installed: nothing)
    try:
        upd, note = starinfo.check(records, how=how)
    except Exception as ex:                                       # noqa: BLE001 - reference data, never fatal
        upd, note = [], f"WDS/VSX look-up failed ({str(ex)[:120]})"
    if note:
        WARNINGS["star_info"] = note
    if upd:
        for r, u in zip(records, upd):
            r.update(u)
        db.update_events(S.DB, records, upd, lst=getattr(S.config, "results_list", "main"))
