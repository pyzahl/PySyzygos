"""How good are the bright-star add-on's sources (brightstars.py)? Hipparcos-2, UBSC and UBAD against the stars Gaia DR4
measured well, all moved to 2027; then, for the stars DR3 measured poorly, which is closer to DR4: DR3 or ours (the rule
brightstars.replaces and the factors brightstars.REAL come from here). Needs the local catalogs gaia_dr3_g16, gaia_dr4_g16.

Run from the data folder: .venv/bin/python docs/verification/bright_star_check.py"""
import sys, warnings; sys.path.insert(0,"src"); warnings.filterwarnings("ignore")
import numpy as np
from scipy.spatial import cKDTree
from pysyzygos import brightstars as BS, hipparcos as H, starcat, corridor, gaia_local as GL
h=H.load("."); h=h[h["g"]<=BS.GMAX]; sc,ad=BS._catalog("J/AJ/164/36/table2",BS.UBSC_COLS),BS._catalog("J/AJ/163/131/table1",BS.UBAD_COLS)
S=BS.solutions(h,sc,ad); Y=2027.
def gaia(d):
    c=starcat.StarCatalog(d); g=starcat._mag(np.array(c.core["g"])); return c.frame(np.flatnonzero(g<=11),full=True),corridor.GAIA_EPOCH_YEAR
D3,e3=gaia("gaia_dr3_g16"); D4,e4=gaia("gaia_dr4_g16"); G4=D4[D4.star_kind==0].reset_index(drop=True)
lin=lambda f,e,y:(f.ra+f.pmra*(y-e)/3.6e6/np.cos(np.radians(f.dec)),f.dec+f.pmdec*(y-e)/3.6e6)
def xy(ra,de,ra0,de0): return (ra-ra0)*3.6e6*np.cos(np.radians(de0)),(de-de0)*3.6e6
u=corridor._unit; T=cKDTree(u(G4.ra.to_numpy(),G4.dec.to_numpy())); hip=h["hip"]
for src,name in BS.SOURCES.items():
    L=[(int(k),s) for k in hip for s in S[int(k)] if s[0]==src]; m=BS.move([s for _,s in L],e4); d,j=T.query(u(m[0],m[1])); gg=np.array([h["g"][np.searchsorted(hip,k)] if (np.diff(hip)>0).all() else 0 for k,_ in L])
    ok=(d*206265<2)&(abs(G4.phot_g_mean_mag.to_numpy()[j]-gg)<1); t=G4.iloc[j[ok]]; m27=BS.move([s for (_,s),o in zip(L,ok) if o],Y); tr=lin(t,e4,Y); dx,dy=xy(m27[0],m27[1],tr[0].to_numpy(),tr[1].to_numpy()); sg=np.array([BS.sigma(s[7],s[8],s[1],Y) for (_,s),o in zip(L,ok) if o]); r=np.hypot(dx,dy)/2**.5; q=r/sg
    print(f"{name:12s} {ok.sum():6d} stars with good DR4: real error at 2027 per axis median {np.median(r):5.1f} 90% {np.percentile(r,90):6.1f} mas; claimed {np.median(sg):5.1f}; real/claimed median {np.median(q):.2f} (0.83 expected) 90% {np.percentile(q,90):.1f}")
# DR3 weak stars: DR3 itself or ours better at 2027? truth DR4 (good)
T3=cKDTree(u(D3.ra.to_numpy(),D3.dec.to_numpy())); B=[BS.choose(S[int(k)]) for k in hip]; m3=BS.move([b[0] for b in B],e3); d,j=T3.query(u(m3[0],m3[1])); g3=D3.iloc[j].reset_index(drop=True); ok=(d*206265<3)&(abs(g3.phot_g_mean_mag-h["g"])<1.2).to_numpy()&(g3.star_kind>0).to_numpy()
sg3=np.array([np.nan if not o else (GL.star_sigma_mas(k,r,p,q,Y-e3) or np.nan) for o,k,r,p,q in zip(ok,g3.star_kind,g3.ruwe,g3.pos_err,g3.pm_err)]); sb=np.array([b[1] for b in B]); rep=ok&(sb<sg3)
m4=BS.move([b[0] for b in B],e4); d4,j4=T.query(u(m4[0],m4[1])); t=G4.iloc[j4].reset_index(drop=True); good=(d4*206265<2)&(abs(t.phot_g_mean_mag-h["g"])<1.2).to_numpy(); tr=lin(t,e4,Y); m27=BS.move([b[0] for b in B],Y); a=np.hypot(*xy(m27[0],m27[1],tr[0].to_numpy(),tr[1].to_numpy()))/2**.5; l3=lin(g3,e3,Y); b3=np.hypot(*xy(l3[0].to_numpy(),l3[1].to_numpy(),tr[0].to_numpy(),tr[1].to_numpy()))/2**.5
for n,w in (("replace rule says ours",rep&good),("rule keeps DR3",ok&~rep&good)): print(f"DR3 weak, {n}: {w.sum()} with good DR4; real error ours median {np.median(a[w]):.1f} 90% {np.percentile(a[w],90):.0f}; DR3's {np.median(b3[w]):.1f} 90% {np.percentile(b3[w],90):.0f}; ours better in {100*(a[w]<b3[w]).mean():.0f}%; DR3 claimed {np.nanmedian(sg3[w]):.1f}, ours claimed {np.median(sb[w]):.1f}")
for s in (1,2,3):
    w=rep&good&np.array([b[0][0]==s for b in B]); print("   source",BS.SOURCES[s],w.sum(),f"ours {np.median(a[w]):.1f} DR3 {np.median(b3[w]):.1f} better {100*(a[w]<b3[w]).mean():.0f}%" if w.any() else "")
print("\nby Gaia kind (DR3) and our source; K-scaled"); K={1:1.3,2:1.65,3:1.4}; so=np.array([b[0][0] for b in B]); sk=sb*np.array([K[x] for x in so]); kd=g3.star_kind.to_numpy()
for k in (1,2,3,4,5):
    for s in (1,2,3):
        w=ok&good&(kd==k)&(so==s)
        if w.sum()>2: 
            r=w&(sk<sg3); n=w&~(sk<sg3); f=lambda z:f"{z.sum():5d}: ours {np.median(a[z]):6.1f} DR3 {np.median(b3[z]):6.1f} ours better {100*(a[z]<b3[z]).mean():3.0f}%" if z.sum() else "    0"
            print(f"kind {k} {BS.SOURCES[s]:12s} rule replaces {f(r)} | keeps {f(n)}")
