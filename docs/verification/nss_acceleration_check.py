"""Does extrapolating a star's Gaia acceleration help? DR3's acceleration solutions (nss_acceleration_astro, epoch
2016.0, data to 2017.4) carried to 2017.5 and compared with the proper motion DR4 measured (data to 2020.2) for the
same stars (gaiadr4.dr3_neighbourhood): DR3's velocity alone, with its acceleration, with its jerk.

Run (Gaia archive; sync queries of up to 2000 rows per source_id range, G < 13):
    .venv/bin/python docs/verification/nss_acceleration_check.py [N_RANGES]
Result of 2026-12-11 (24,000 stars): VERIFICATION.md section 10.
"""
import io, sys
import numpy as np, pandas as pd, requests

TAP = "https://gea.esac.esa.int/tap-server/tap/sync"
MAX_ID = 6917528997577384320
Q = ("SELECT TOP 2000 a.source_id AS dr3, a.nss_solution_type AS sol, a.pmra AS pmra3, a.pmdec AS pmdec3, a.accel_ra, "
     "a.accel_dec, a.deriv_accel_ra, a.deriv_accel_dec, g.pmra AS pmra4, g.pmdec AS pmdec4, g.astrometry_origin AS orig4 "
     "FROM gaiadr3.nss_acceleration_astro AS a JOIN gaiadr4.dr3_neighbourhood AS n ON n.dr3_source_id = a.source_id "
     "JOIN gaiadr4.gaia_source AS g ON g.source_id = n.source_id WHERE n.probable_match = 'true' "
     "AND g.phot_g_mean_mag < 13 AND a.source_id BETWEEN {lo} AND {hi}")


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    parts = []
    for i in range(n):
        q = Q.format(lo=i * (MAX_ID // n), hi=(i + 1) * (MAX_ID // n))
        r = requests.post(TAP, data=dict(REQUEST="doQuery", LANG="ADQL", FORMAT="csv", QUERY=q), timeout=300)
        r.raise_for_status()
        parts.append(pd.read_csv(io.StringIO(r.text)))
        print(f"range {i + 1}/{n}: {len(parts[-1])} stars", flush=True)
    d = pd.concat(parts, ignore_index=True)
    d = d[d.pmra4.notna()]
    dt = 1.5                                                     # 2016.0 -> 2017.5
    j_ra, j_dec = d.deriv_accel_ra.fillna(0), d.deriv_accel_dec.fillna(0)
    lin = np.hypot(d.pmra4 - d.pmra3, d.pmdec4 - d.pmdec3)
    acc = np.hypot(d.pmra4 - (d.pmra3 + d.accel_ra * dt), d.pmdec4 - (d.pmdec3 + d.accel_dec * dt))
    jer = np.hypot(d.pmra4 - (d.pmra3 + d.accel_ra * dt + 0.5 * j_ra * dt ** 2),
                   d.pmdec4 - (d.pmdec3 + d.accel_dec * dt + 0.5 * j_dec * dt ** 2))
    print("| DR4 solution | DR3 type | stars | DR3 velocity | + acceleration | + jerk | acceleration better in |")
    print("|---|---|---|---|---|---|---|")
    for (orig, sol), g in d.groupby([d.orig4, d.sol]):
        if len(g) >= 100:
            i = g.index
            print(f"| {orig} | {sol} | {len(g)} | {lin[i].median():.2f} | {acc[i].median():.2f} | {jer[i].median():.2f} "
                  f"| {100 * (acc[i] < lin[i]).mean():.0f} % |")


if __name__ == "__main__":
    main()
