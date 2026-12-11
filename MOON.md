# The Moon in PySyzygos (work in progress)

This file collects everything about Earth's Moon while it is being built: plan, decisions, what works, how it was
checked, and the background on the lunar limb profile. The README, the manual and the math slides get their sections
once the Moon tab is complete, tested and working.

Status (1.9.0, 2026-12-07): **experimental**. Lunar occultations of stars at one site, in the GUI's **Moon** tab and
on the command line; the limb is still a sphere (no limb profile, no grazes).

## Contents

- [Plan](#plan)
- [Using it now](#using-it-now)
- [How it computes](#how-it-computes)
- [Stars: Gaia and Hipparcos](#stars-gaia-and-hipparcos)
- [Checks](#checks)
- [The lunar limb profile: background](#the-lunar-limb-profile-background)
- [Timing and height: what precision means](#timing-and-height-what-precision-means)
- [Open items](#open-items)
- [Sources](#sources)

## Plan

| Phase | What | Status |
|---|---|---|
| 1 | Lunar occultations of stars at a site: D/R times, position and cusp angles, bright/dark limb, Moon and Sun data; Hipparcos stars for the brightest; results list, report and the **Moon** tab | done (first version); open items below |
| 2 | Limb profile from LRO LOLA heights: profile-corrected D/R times, graze limit lines, graze diagrams, grazes within reach | done (first version); open items below |
| 2b | Planets and their moons occulted by the Moon (moving disks: four contacts) | done: on the LOLA limb since 2026-12-11 (step C, part 1); shapes open |
| 3 | Solar eclipses: C1-C4, coverage, map with the central path, Baily's beads; lunar eclipses; transits of Mercury and Venus (Planets & Moons tab); anywhere on Earth | done (2026-12-09 to 12-11); open items below |
| 4 | Observers anywhere in space | long term |

Decisions (2026-12-07):

- Phase 1 delivers total occultations first; the limb profile and grazes come as phase 2.
- Limb data: the LOLA global grid first, built so that finer data can be added later as add-ons: layered height
  sources (a global base, finer tiles taking over where installed), one tiled internal format, so a new product only
  needs a converter.
- Hipparcos stars in phase 1 (the brightest lunar stars are not in Gaia).
- The observer is an object (position and local vertical over time), not a latitude/longitude, so phase 4 is a new
  kind of observer, not a rewrite.

## Using it now

**GUI, Moon tab** (after Planets & Moons): start date, days, star limits at the dark and at the bright limb, "Start a
fresh list"; Run, Stop, Rebuild report, Open in a new tab, CSV (the whole `moon_log.csv`). The site and its limits
(Moon altitude = the site's min. altitude, Sun) come from the Site tab and the header's site selector; the catalog from
the header. The choices are remembered (gui_state `moon_*`). The report below shows one row per occultation: star,
date, D and R (time, dark/bright limb, PA, CA; greyed when it cannot be observed with the limits), duration, star
magnitude, Moon altitude at the listed contact, Sun, illumination. Hover a contact for all its numbers.

Each observable contact gets a preview (report buttons "D", "R"): the sky around the contact point at the asteroid
preview's size (x `moon_preview_scale`), the Moon with its lit part, the stars, the star's track with time marks, the
camera frame, and a magnifier of the limb at true scale (40": mountains and valleys at the contact).

Events of stars brighter than `moon_map_gmax` (G 6) get a world visibility map (report: Map): where on Earth D
and R are seen (filled areas), the northern and southern limits, D and R with the Moon on the horizon, the Sun on the
horizon at D, the dark/bright limb boundary, D-time lines; it opens zoomed to the visible areas (`moonmap.py`, ~5 s per
map; Regulus 2026 Feb 3 checked against in-the-sky.org's map). Any other event: "Map…" in its row (report opened
from the GUI): the map is made on request (~5 s) and opens. Moon tab: "Maps for stars G ≤" sets the limit.

**Grazes within reach**: tick "Grazes within the site's reach" in the Moon tab: the search adds the grazes whose
limit line passes within the site's reach (Site tab, reach km), where the star is not covered at the site itself.
Their rows show the time at the line, its distance and direction ("48 km NW"), which limit, and the nearest point;
Graze… gives the diagram there. (Command line: `pysyzygos moon --grazes [--graze-reach KM]`.)

**Planets and their moons**: tick "Planets and their moons" in the Moon tab. They join the same list. They are disks,
so there are four contacts: C1 first touch, C2 fully hidden, C3 first light, C4 last touch (hover: the time of the
disk's center, as published tables give it). "partial": touched, never fully hidden. The magnitude limits are the stars';
planets of magnitude -1.5 or brighter (`moon_daylight_mag`) are also listed by day, not within 15 deg of the Sun. A
planet's moon behind the planet or in its shadow does not count. Always the smooth limb for now: a few seconds.
**D** and **R** open previews: the disk at true size with its sunlit part, at the moment its center is at the limb, dashed
rings at its two contacts, the planet's other bodies as dots. **Map**: where on Earth it is seen; the green line is where
the disk is just touched, the pink one ("Fully hidden limit") bounds the places where all of it disappears. Planets get
their map with the search (about 7 s each), their moons on request ("Map…"). No graze diagrams for them yet. Untick "Stars" to search only the
planets and their moons. (Command line: `pysyzygos moon --planets [--no-stars]`.)

**Solar eclipses**: tick "Solar eclipses" in the Moon tab. Every eclipse with any part above the site's horizon joins the
list: C1 and C4, for total and annular ones also C2 and C3, the maximum, the covered part of the Sun and the duration of
totality (the Site tab's altitude and Sun limits do not apply). P and V: where on the Sun's edge the Moon touches, from
the Sun's north and from its top. **Phases** shows the Sun at each contact and the maximum (the contact marked by a white tick with its P and V below, at
total C2/C3 a bright last / first bead; the Moon at C1/C4 as a drawing, `data/moon_sketch.svg`, half way to the background) with the coverage over time (behind totality a photo of the 2024
Apr 8 corona by Percy Zahl, `data/corona_2024.jpg`: a backdrop turned to the tilt of the Sun's axis at the event, not a prediction of the corona);
**Map** (about 13 s each) where the eclipse is seen, lines of 20, 40, 60 and 80% coverage, the path of totality or
annularity and the center line with a mark every 10 minutes (hover: duration); the path's limits stop a little before its sunrise and
sunset ends. Never look at the Sun without a certified
solar filter. Setting `sun_radius_arcsec`. (Command line: `pysyzygos moon --eclipses [--no-stars]`.)

**Baily's beads** (total and annular eclipses, report opened from the GUI, needs the LOLA limb): **Beads…** (5-10 s)
simulates the contacts on the real limb (`beads.py`): the real C2 and C3 (where the last sunlight vanishes in the deepest
valley, or the ring closes), frames from -15 s to the contact and back (each zoomed on ±20° of the limb, the sunlit band
between the mountains and the Sun's edge exaggerated radially), how long the beads last (total eclipses: from the crescent breaking up), strips of the limb around C2 and C3 with the Sun's edge at each frame, and for total eclipses an exposure table
(F. Espenak's guide, lengthened for the Sun's altitude; ISO 100 and 400, bracket ±2 stops) for the site's telescope
(aperture_cm, focal_mm) and for f/8 and f/10. The record gets c2_real_utc, c3_real_utc. Checks: Luxor 2027 Aug 2 totality 2.3 s shorter
than on the smooth limb (C3 2.1 s earlier; matches the ~2 s found against timeanddate/NASA), Dallas 2024 Apr 8 2.5 s
shorter. **↻** next to **Beads** builds it again (after a change of the site's aperture_cm / focal_mm, or of the limb data).
(Command line, also to rebuild: `pysyzygos moon --beads-event Sun <D time> [--event-site NAME]`.)

**Keeping events**: the ☆ in a row (report opened from the GUI) stars the event: it stays in the Moon list when a
run starts a fresh list, until you unstar it (★). Filter: "only: ★ kept". A later run that finds the same event
again (same star and site) gives its new row the star and keeps the maps and graze diagrams made for it. Not mixed
with the asteroid favorites. (Command line: `pysyzygos moon --keep|--unkeep STAR_NAME UTC`.)

**System tab, "Hipparcos stars"**: tick to download (8 MB), untick to delete.

**Command line**:

```
pysyzygos moon --start 2026-12-20 --days 3            # the config's site
pysyzygos moon --start 2026-12-21T22:00 --days 0.5 --site NAME --gmax 9 --bright-gmax 5 --csv moon.csv
pysyzygos moon ... --all                              # also contacts that cannot be observed (Moon low, daylight)
pysyzygos moon ... --fresh                            # start a fresh Moon results list (else: added to it)
pysyzygos moon ... --no-save                          # print only
pysyzygos report moon_log.csv -o moon_report.html --layout moon
pysyzygos hipparcos status|add|remove                 # the Hipparcos stars (fetched at the first Moon search)
```

One line per contact (D and R apart, as Occult lists them):

| Column | Meaning |
|---|---|
| UTC | time of the disappearance (D) or reappearance (R) |
| Star | Gaia id, `Gaia id = HIP n`, or `HIP n` for a star Gaia lacks |
| G | Gaia G (for Hipparcos-only stars from V and V-I, see below) |
| L | limb at the contact: D dark, B bright (sunlit) |
| PA | position angle of the contact point, north through east |
| CA | cusp angle and the nearer cusp: + on the dark limb, - on the bright limb (Occult's sign) |
| Alt, Az | Moon (= star) altitude and azimuth, no refraction |
| Sun | Sun altitude |
| Ill% | illuminated fraction, + waxing, - waning |
| vn km/s | the limb's speed across the star (- going in, + coming out) |
| in km | how far inside the limb the star passes (central: ~1,740) |

Settings (`pysyzygos_config.py`): `moon_gmax` (10.0, faintest star at the dark limb), `moon_bright_gmax` (6.0, at the
bright limb), `moon_min_alt` and `moon_max_sun_alt` (None: the site's `min_alt` / `max_sun_alt`).

A 3-day search at a site takes ~6 s.

## How it computes

Code: `src/pysyzygos/lunar.py` (import-safe; SPICE and the catalog are passed in).

1. **Track.** The Moon from the observer every 10 min (`spkcpo`, light time from the site, 'CN', DE440).
2. **Stars.** Catalog stars within the Moon's angular radius + 0.05 deg of that track, plus the fast movers, plus the
   Hipparcos stars (`star_list`).
3. **Candidates.** Each star's smallest separation from the track against the disk's radius + half a step's motion.
4. **Exact solution** per candidate: the star's place at the date (proper motion, parallax and radial velocity as in
   the asteroid search; Hipparcos stars from their own epoch), then stellar parallax and light deflection by Sun,
   Jupiter, Saturn (star minus Moon, `astrometry.corrected_star_dir`). The star is occulted while its ray passes the
   Moon's centre closer than the limb radius: the closest approach is minimized, then D and R are found where the
   distance equals the radius (brentq, 0.1 ms).
5. **Contact data** at D and R: position angle, cusp angle (bright limb toward the Sun), bright or dark limb (is the
   limb point under the star lit), altitude, Sun altitude, elongation, illumination, the limb's speed.

Geometry as for asteroids: the star at infinity, its shadow a cylinder. Both the Moon and the star are taken
**astrometric** (no aberration): the occultation happens when the star's light ray passes the limb as the Moon stood
one light time earlier, and that is exactly the barycentric picture without aberration.

**Limb radius.** Until the profile: `LIMB_RADIUS_KM = 1737.4 + 1.42 km`, the mean radius (LOLA's reference sphere)
plus the mean height of the observed limb above it (measured, see Checks).

## Stars: Gaia and Hipparcos

Aldebaran, Spica, Antares, Regulus and Pollux are not in Gaia DR3 at all; Alcyone is there only as a 2-parameter
star (no Gaia proper motion). Many stars brighter than G ~ 5 have weak Gaia astrometry. These are the most watched
lunar events.

`src/pysyzygos/hipparcos.py`: one download from VizieR into `hipparcos/` in the data folder (8 MB, a few seconds):

- Hipparcos, the new reduction (van Leeuwen 2007, I/311/hip2): ICRS position at J1991.25, parallax, proper motion,
  their errors, Hp; 117,955 stars.
- Joined with V, V-I and the HD number of the original catalog (ESA 1997, I/239/hip_main).
- G for a star Gaia lacks: G = V + p(V-I), a cubic fitted to 87,868 Hipparcos stars with a good Gaia match (3-sigma
  clipped, RMS 0.05 mag): coefficients `[0.05101, -0.31583, 0.00353, -0.01828]` (highest power first).

In the Moon search each Hipparcos star near the Moon's path is matched to the Gaia stars there (the catalog's HIP
number, else within 2" and 1 mag at the date):

| Case | Used |
|---|---|
| not in Gaia | added as `HIP n` (Hipparcos' astrometry) |
| matched, Gaia's position error at the date larger than Hipparcos' (2-parameter or high-RUWE Gaia stars) | the Gaia star with Hipparcos' position and motion |
| matched otherwise | Gaia's, named `Gaia id = HIP n` |

Hipparcos-only stars carry their age: errors of ~1 mas/yr over 35 years are tens of mas in 2026, 20-100 ms in time.

## Checks

### The contacts sit on the limb (internal)

With SPICE alone, the star's ray at the computed D and R passes the Moon's centre at exactly the limb radius
(0.0 m).

### Aberration: why an apparent-place check shows ~90 m

A first check with astropy (DE440, apparent places) put every star ~90 m outside the limb at both D and R (0.1-0.2 s).
SPICE with stellar aberration reproduces it exactly, and the Moon positions of SPICE and astropy agree to 1 mas: the
difference is the check, not the prediction. Aberration stretches angles on the sky by up to v/c ~ 1e-4; over the
Moon's 0.27 deg radius that is ~0.1", ~100-170 m at the Moon. A check on apparent places must stretch the Moon's disk
the same way; comparing apparent separations with asin(R/d) does not.

### Against observed timings (Lunar Occultation Archive)

`docs/verification/lunar_archive_check.py` compares our geometry with observed lunar occultations of the Lunar
Occultation Archive (D. Herald & D. Gault, IOTA; VizieR VI/132C: 493,085 timings 1623-2021, reduced with JPL DE440,
Gaia EDR3 / Hipparcos-2 star positions and LOLA limb corrections). Each record has the site, the observed time, and
Occult's reduction: the O-C (the star's height above the LOLA limb) and the limb height LimbH at the contact.

At each observed time our star's height above the 1737.4 km sphere should equal O-C + LimbH. Sample: video with time
insertion, GPS time, certain, disappearances, not grazes, single stars, Gaia EDR3 positions, since 2016-01-01;
stars by their XZ80Q number (VizieR I/291) matched to the local Gaia catalog.

Result (2026-12-07, 377 timings 2016-2021, one bad record left out):

| Quantity | Value |
|---|---|
| ours - (O-C + LimbH) | 0.414" median = **0.771 km**, a constant |
| scatter | **0.0088" MAD = 12 m** (~25 ms), 19 m std |
| trend with position angle | none (quadrants 0-90 and 90-180: -3 and +3 m; 180-360 only 3 events) |
| trend with Moon altitude | none (10-90 deg within 4 m) |
| observed limb above the 1737.4 km sphere | 1.445 km median, 1.421 mean, 1.31 km spread |

What it means:

- Our chain (DE440 Moon, Earth orientation, star positions with all corrections, the solver) agrees with IOTA's
  reductions to ~12 m.
- The constant 0.771 km is the reference radius of Occult's limb heights: about 1738.17 km against LOLA's 1737.4 km
  (the archive documentation does not state it). Computing limb heights from LOLA ourselves (phase 2) and comparing
  them with the archive's LimbH should show it directly.
- The real limb is on average 1.42 km above the mean sphere (the edge seen is the highest terrain along each line of
  sight). With the bare sphere our times were 2-3 s off on average; with 1738.82 km the terrain's spread remains:
  ~1.3 km, ~2 s at 1 sigma, until the profile.

Run (from the data folder: kernels, catalog, config):

```
python docs/verification/lunar_archive_check.py [--n 400] [--since 2016-01-01] [--out DIR]
```

Observer names are not printed or stored. CDS (VizieR Strasbourg) answered 404 on 2026-12-07; the CfA mirror worked.

### Against IOTA's published predictions (RASC Observer's Handbook 2026)

The Handbook's tables of total lunar occultations (D. W. Dunham with D. Herald's Occult4;
https://occultations.org/publications/rasc/2026/lunar26.pdf, and the plain-text tables of all 18 North American
standard stations at https://occultations.org/publications/rasc/2026/nam26grz.htm): times to 0.1 min, cusp angles to
1 deg. Every star event of 2026 (planets and their moons left out for now) against our search for all of 2026 at each
station (height 0, limits off); stars by ZC -> HIP (VizieR XZ80Q), else by magnitude. Reference set and scripts:
`owc_refs/lunar_rasc2026/` (private; `compare18.py`, 9 min for 18 stations x 1 year).

| Quantity | Result (2026-12-07) |
|---|---|
| events found | **593 of 593** at 18 stations, the same stars, phases (D/R), limbs (dark/bright) |
| cusp angle | within 1 deg every time, N/S the same |
| time, ours - Handbook | +1.6 s median, MAD 2.3 s, 4.3 s spread, 496 within 6 s (the tables round to 0.1 min: +-3 s) |
| largest | +26.4 s: Denver, ZC 3508, R at CA 8S (near the cusp); -22.4 / +17.5 s: Honolulu, ZC 1589 during the total lunar eclipse of Mar 3 |

The remaining spread is what the missing limb profile predicts: ~2 s near the centre of the limb, more towards the
cusps, where the limb moves slowly across the star. Stars covered: Gaia stars, Hipparcos-only stars (Regulus:
within 2.5 s) and Gaia stars with Hipparcos' astrometry (Electra HIP 17499, Maia 17573, Alcyone 17702, tau Sco
81266, HIP 66091). The check found two bugs, fixed before these numbers (the first 3-station run found 27 of 117):
only one pass per star per window, and the Hipparcos selection on long windows.

The standard stations are available as sites: System tab, "Reference stations" ("IOTA Halifax", ...).

More reference material there, not used yet: the 150 graze limit lines of 2026 (nam26grz.txt: lon/lat/UT per
event; phase 2, with the limb profile), the Jupiter limit lines of Sep 8 and Oct 6, the planet rows of the station
tables (Venus Jun 17, Jupiter Sep 8 / Oct 6 with Io and Ganymede, Mercury Feb 18/19): for planets as occulted
objects.

### Planets and their moons (2026-12-09)

Smooth limb, `owc_refs/lunar_rasc2026/planets.py` and `planet_limits.py` (private reference files):

| Check | Result |
|---|---|
| Handbook 2026, planet and moon rows (Mercury, Venus, Jupiter, Io, Ganymede) at the 18 stations | **112 of 112** found |
| time of the disk's center at the limb, ours - Handbook (its times are the center's) | +1.6 s median, 3.6 s spread (stars on the same limb: +1.6 / 4.3 s); largest +16.9 s at a near-graze |
| IOTA's inner and outer limit lines of Jupiter (Sep 8, Oct 6), 1,409 points: our touch condition there | 0.1-0.35 km off at the Moon (medians), with the equatorial radius as theirs; the polar one: ~2 km |
| the world map's C1 and C4 against the solver at 1,909 grid points (Venus Jun 17, Jupiter Sep 8 and Oct 6) | 0.2 s median, 95 % within 0.8 s, the rest near the limits (up to 14 s); hidden or partial the same at every point |
| a target at rest without size | the star solver's D and R within 1 ms |
| the solver on the Sun: 2024 Apr 8 Dallas (total), 2023 Oct 14 San Antonio (annular), against timeanddate.com | type and the minutes of C1 and C4 agree; totality 3:58 against 3:52, annularity 4:14 against 4:21 (our smooth limb is larger than the radius usual for C2/C3: step C) |

### Solar eclipses (2026-12-09)

Against NASA's path tables (F. Espenak, https://eclipse.gsfc.nasa.gov/SEpath/SEpath.html; `docs/verification/
eclipse_path_check.py`), every 2 min along the path, at the same dynamical time, longitudes corrected for the difference
between their assumed and the measured rotation of the Earth:

| Eclipse | positions | center line | limits (Sun 10 deg up or more) | central duration |
|---|---|---|---|---|
| 2005 Oct 3 annular | 108 | 0.5 km median | 0.3 km | within 0.2 s |
| 2006 Mar 29 total | 96 | 0.5 km | 0.5 km | within 0.2 s |
| 2008 Aug 1 total | 58 | 0.6 km | 0.4 km | within 0.1 s |
| 2017 Aug 21 total | 96 | 0.1 km | 0.1 km | within 0.1 s |
| 2024 Apr 8 total | 96 | 0.7 km | 0.5 km | within 0.2 s |

Greatest eclipse of both 2027 eclipses against NASA's https://eclipse.gsfc.nasa.gov/OH/OH2027.html: Aug 2 at 10:07:50 TD
(theirs 10:07:50), gamma 0.14210 (0.14209), magnitude 1.0791 (1.0790), 6 min 22.5 s (6:23), width 258 km (258); Feb 6 at
16:00:47.7 TD (16:00:48), gamma -0.29516 (-0.29515), 7 min 50.8 s (7:51), width 281 km (282). Universal times differ by the
assumed Delta T: theirs 76.0 s there and 71.7 s in the path table, ours 69.2 s (measured rotation and its forecast).

Largest center line difference: 3.5 km, with the Sun near the horizon. At cities: totality at Dallas 2024 3:51
(timeanddate.com: 3:52), annularity at San Antonio 2023 4:22 (4:21). Both sides use a smooth Moon: this does not test
the real limb.

### Planets on the real limb, transits, lunar eclipses (2026-12-11)

VERIFICATION.md section 9: the Handbook's planet and moon center times on the LOLA limb +0.1 s median, SD 2.6 s (smooth:
+1.6 s, 3.6 s); transits of Mercury and Venus 2004-2039 within NASA's printed minutes, closest approaches to 0.1"; ten
lunar eclipses 2021-2029 against NASA's canon: greatest eclipse within 1.1 s, magnitudes within 0.0002, durations within
0.1 min (apparent places and Danjon's 1.01 pi_moon are both needed). The refactored star search (star_event for anywhere on
Earth) gives byte-identical results to the one before (5 days at a site, 219 occultations).

### To follow up: eta Leonis graze, 2027-01-24 (a lucky find)

Found 2026-12-08 by the first "Grazes within the site's reach" search at a user's site (PySyzygos 1.9.0, Gaia DR4
catalog, LOLA profile). Kept here to compare against IOTA's 2027 graze list once it is published (RASC Observer's
Handbook 2027, `occultations.org/publications/rasc/2027/nam27grz.htm`; not there on 2026-12-08, the folder holds the
asteroid files only).

| Item | Our prediction |
|---|---|
| star | eta Leonis, HIP 49637, Gaia DR4 3879879704937353984, G 3.88 |
| limit | northern limit, bright limb, CA -11 deg (N cusp side), PA 34.9 deg |
| Moon / Sun | 94.7 % lit, waning; Moon 40.9 deg up (az 235.7); Sun -30.8 deg |
| point on the line | 45.73872 N, 85.9446 W (sea level, smooth limb 1738.09 km) at 2027-01-24 10:16:22.42 UTC |
| occultation anywhere on Earth | 08:11:39 - 12:03:38 UTC |
| graze zone (LOLA) | events from -0.2 to +12 km across the line (into the zone) |

Independent check (2026-12-08, astropy + DE440 via jplephem, no SPICE, at that point): closest approach at
10:16:22.42 UTC (equal to 0.01 s), 1737.87 km from the Moon's center vs our 1738.09 (-0.22 km in the plane,
~0.6 km on the ground; mostly astropy's aberration convention, see "Aberration" above); 1 km north/south of the
point changes the distance by 0.38 km. To do when IOTA's 2027 lines appear: grazecheck.py on this event (line
offset along the whole path, time at their longitudes), and, if observed, the archive's chords.

## The lunar limb profile: background

The limb seen against a star is not the mean sphere: mountains and valleys along the line of sight raise or lower it
by up to a few km, and libration turns different terrain to the edge from month to month. Accurate times and grazes
need the profile at each event's position angle, libration and distance.

**Where Occult's profile comes from.** Occult (D. Herald) computes it from NASA's Lunar Reconnaissance Orbiter laser
altimeter, LOLA, which has measured the Moon's surface heights from orbit since 2009. From the archive's documentation
(VI/132C doc.txt, section 8.5):

- Source: the LOLA gridded elevation model at **1/512 deg** (~60 m on the surface), the LRO data products archived in
  NASA's Planetary Data System (PDS Geosciences node).
- Converted to **72,036,000 points in a limb-oriented frame [P, D]**: P around the limb every 0.01 deg (~0.17" of
  position angle at the mean distance), D across the limb every 0.02 deg from -20 to +20 deg (the band libration can
  bring to the limb).
- Limb height at a contact: at the event's position angle, librations and lunar distance from the observer, the
  point with the **greatest projected distance from the apparent center** of the Moon, interpolated between data
  points (the highest terrain along the line of sight).
- Accuracy: about **0.01"** (~20 m), in the author's estimate.
- The archive's reductions also correct refraction below 30 deg Moon altitude by raising the site's height
  (Explanatory Supplement 1969, section 2E).

From memory, not checked: before LRO, Occult used the Japanese Kaguya (SELENE) laser altimeter, before that the Watts
charts (USNO, 1963), the hand-measured limb profiles all lunar predictions used for decades.

**Our plan (phase 2).** Build our own from the public LOLA data (no Occult files needed), the same way: lunar
orientation from NAIF's lunar kernels (principal-axis frame), heights about the centre of mass (so the ~2 km offset
between the Moon's centre of mass and centre of figure comes out right by itself), per position angle the highest
projected point. Start with a coarser global grid, layered so finer tiles (up to the 1/512 grid of the limb band)
can be added. Test: our LimbH against the archive's, event by event (this also pins down the 0.771 km).

To check before downloading: LOLA product names and sizes at the PDS, the names of NAIF's lunar orientation and frame
kernels.

## Limb profile (2026-12-08)

`src/pysyzygos/limb.py`, `pysyzygos limb status|add|remove`, System tab "Lunar limb profile": NAIF's
moon_pa_de440_200625.bpc (12.9 MB, DE440 orientation 1550-2650) + moon_de440_250416.tf (MOON_ME = DE440 in the DE421
mean-Earth frame = LOLA's frame) and LOLA LDEM_64 (531 MB; 64 px/deg, int16 x 0.5 m above 1737.4 km, simple
cylindrical from 90 N / 0 E, pixel centres at (j + 0.5)/64) in `moon/` (download ~15 s here).

How a contact is computed:
- `limb.profile(H, R, s, pa)`: the limb radius at position angle P = max over D in +-6.5 deg of (1737.4 + h) cos D,
  at u = cos D (cos P n + sin P e) + sin D s (n, e: sky north/east perpendicular to the star's ray s; orthographic
  along s, exact for a star at infinity; D in steps of one grid pixel; the Moon's orientation at the light-time
  corrected epoch). Heights are about the centre of mass, like DE440's Moon.
- `lunar.on_profile`: the true contact lies between the contacts of the outer sphere (1737.4 + 10.9 km, the highest
  terrain) and the inner one (1737.4 - 9.2 km): that bracket (~30 s for a central event) is sampled with exact Moon
  positions every 1 s, interpolated to 0.25 s, against the profile over the position angles passed; each sign change
  is refined with brentq. D = the first disappearance, R = the last reappearance. Inner sphere not reached = a
  **graze**: the whole passage is the bracket, every crossing is kept (record `crossings`, report badge "graze").
- Candidates use the outer sphere, so stars only a mountain covers are found; stars passing above every mountain
  are dropped. Without the profile: the smooth sphere 1738.82 km (mean radius + mean observed limb).
- Speed: ~28 ms per contact (was 550 ms in a first version: the bracket and the profile over just the position
  angles needed); a year at a site ~2.5 min (~2,150 occultations to G 7.5, all contacts).

Checks:

| Check | Result (2026-12-08) |
|---|---|
| our LDEM_64 limb height - the Lunar Occultation Archive's LimbH (377 contacts) | **0.685 km constant**, MAD 14 m, std 29 m |
| the observed star above our profile limb at the observed time | 27 m median, **19 m MAD** (smooth limb: 829 m MAD) |
| our O-C - the archive's O-C | 87 m median, 19 m MAD |
| RASC Handbook 2026, Halifax/Montreal/Toronto, 117 events: ours - Handbook | **+0.3 s median, 1.7 s std, max 3.4 s**, all within 6 s (smooth limb: +1.2 / 4.1 / 17.4 s) |

- 0.685 km = 1738.09 - 1737.4: Occult's limb heights are measured from 0.2725076 x 6378.14 km = 1738.09 km (the
  classical lunar radius), not from LOLA's sphere. With the remaining ~85 m it is the 0.771 km found first.
- The ~85 m (our O-C minus Occult's, and the star 27 m above our limb): candidates: our coarser grid (64 px/deg vs
  Occult's 512 smooths the peaks; finer grids as add-ons will tell), Occult on apparent places (the aberration
  stretch is ~90 m), refraction (the archive's reductions raise the site below 30 deg altitude).
- The Handbook's spread of 1.7 s is its rounding (0.1 min = +-3 s uniform: 1.73 s std): our times agree with Occult's
  within its printed precision.

Available finer grids at the PDS (all global): LDEM_128 2.1 GB (~240 m), LDEM_256 8.5 GB (4 files, ~120 m),
LDEM_512 34 GB (16 tiles, ~60 m: Occult's), LDEM_1024 136 GB (144 tiles). As add-ons: only the limb band (+-~25
deg around the limb's mean great circle and the polar caps) needs keeping.

## Timing and height: what precision means

Estimates for planning:

| Quantity | Size | In time |
|---|---|---|
| 1 m of limb height (central event) | the limb sweeps 0.5-1.0 km/s over the star | 1-2 ms |
| oblique contact, contact angle 60 deg | speed across the limb x cos 60 | 1 m ~ 2-3 ms |
| diffraction (Fresnel scale, sqrt(lambda D / 2)) | ~10 m | ~10-20 ms: the practical floor |
| 1 mas of star position | ~1.9 m at the Moon | a few ms |
| Gaia star position (G < 12) in 2026 | 0.02-0.1 mas | < 0.5 ms |
| Hipparcos-only star in 2026 | tens of mas | 20-100 ms |
| Moon ephemeris (DE440, lunar laser ranging) | about 1 m or better (to be checked) | ~1 ms |
| our geometry vs Occult's reductions (measured) | 12 m MAD | ~25 ms |
| limb profile, Occult's estimate | 0.01" ~ 20 m | ~30 ms |
| no profile, mean limb (now) | 1.3 km (1 sigma) | ~2 s |

The limb speed: the Moon moves ~1.0 km/s against the stars, the Earth's rotation carries the observer the same way
(up to 0.46 km/s x cos latitude). In grazes the speed across the limb goes to zero: height errors move the graze line
on the ground instead of the times. Aim for the profile: ~10 m in heights (the diffraction floor).

## Open items

- Results: the Moon events are their own list `moon` in the results database (`moon_log.csv`, `.runs.jsonl`; one
  record per occultation, listed by D when observable else R; D and R also as contacts). Built since: contact
  previews, visibility maps, the ☆ keep mark (kept events stay through fresh lists; separate from the asteroid
  favorites), the Site column. Not yet: the Results tab's SQL fields for Moon columns, a CSV with chosen columns.
- Preview per contact: BUILT 2026-12-08 (`moonpreview.py`, see the changelog): D and R pictures with the limb
  magnifier; still open from the plan below: the whole-disk overview and, for grazes, the whole graze zone.
- Preview per Moon event (plan, user 2026-12-07): a sketch of the Moon at the event, like the asteroid preview:
  the whole disk with the sunlit part (terminator from the Sun's direction, phase), sky north/east, the star's track
  across the disk, and two zoomed panels of the limb at D and at R (a few arcmin: the limb arc, dark or bright, the
  cusp nearby, PA/CA marked, the star's track and the time ticks every second, the stars of the catalog around
  it); with the limb profile (phase 2) the zoom shows the real profile and the star's path over its mountains and
  valleys (for grazes: the whole graze zone). Report: a Preview button in Moon rows (preview.py style, SVG in maps/).
- Phase 1, still open: a Moon-phase dependent magnitude limit
  (and daylight events of bright stars); lunar data in the events (libration, axis angle, Watts angle with the
  profile); refraction at low altitude (as the archive's reductions); double stars (WDS) at lunar events.
- Phase 2: done: LOLA download, profile-corrected D/R, graze flag; open: profile plot, graze limit lines and
  planning (below), finer grids as add-ons, the ~85 m constant against Occult.
- Grazes: BUILT 2026-12-08 (steps 1, 2 and 5-in-part below; `graze.py`): limit lines checked against IOTA's 150
  lines of 2026 (1738.09 km smooth limb: +13 m median, 136 m MAD, 1,477 points; owc_refs/lunar_rasc2026/
  grazecheck.py), the graze diagram across the line on the LOLA profile (report "Graze…" on request, ~20 s), the
  lines on the map; grazes within the site's reach (4, Moon tab checkbox: the line's distance and direction, the
  nearest point). Open: eta Leonis 2027-01-24 against IOTA's 2027 list (Checks, "To follow up"), station planning (3), check against observed grazes of the archive (5), Fresnel/star size
  marks.
- Grazes (plan, 2026-12-07; phase 2, after the profile): near a limit the star's track relative to the Moon is
  almost tangent and cuts through the limb profile: each mountain gives a D, each valley an R; an observer's offset
  across the limit line shifts that track by the same distance, so the 2-3 km graze zone maps offset -> D/R
  sequence.
  1. Limit lines (northern/southern, mean limb) and the profile- and height-corrected line (h/tan alt) as path lines
     (paths.py machinery: KML, report map, distance from the site); check vs IOTA's 150 lines of 2026
     (owc_refs/lunar_rasc2026/nam26grz.txt).
  2. Graze profile plot: the profile around the graze against time, the star's tracks for offsets across the zone.
  3. Station planning: N stations with a spacing across the zone, or placed on the map; per station its offset,
     predicted D/R sequence with times and the number of events (spread the stations so the profile is sampled
     without gaps).
  4. Grazes within reach: the Moon search lists grazes whose line passes within the site's reach_km (as the
     asteroid search's reach), with the distance to the line.
  5. Check: observed grazes of the Lunar Occultation Archive (groups GZyear/GZnum, D/R per station) against our
     predicted sequence per station offset.
  Marks: Fresnel diffraction (long near-tangent fades, blinks/flashes: archive phases B/F), star diameter and doubles,
  bright limb / Moon low / sunlight along the line (IOTA's B/A/S ends).
- Planets, their moons and the Sun behind the Moon (plan 2026-12-09; user: A and B first). A solver of its own
  (`moonbodies.py`), the star solver unchanged:
  - A. Core: BUILT 2026-12-09. Moving target, finite distances, C1-C4 on the smooth limb.
  - B. Planets and their larger moons in the Moon search, list and tab: BUILT 2026-12-09 (checks above).
  - C. Real limb and shapes: BUILT 2026-12-11 for round disks (`moonbodies.on_limb`, MB.6/MB.7: the disk's near and far
    edges along the rays from the Moon's centre against the profile; records c*_smooth_utc keep the smooth times;
    previews draw the profile). Open: the target's outline against the LOLA profile (C1/C4: the first/last outline point
    touching it; C2/C3: the last point covered, the first one free; annular: the whole lunar limb inside the Sun).
    Around the whole limb the viewing direction differs by ~0.25 deg (8 km on the Moon): `limb.profile` needs the
    direction per position angle. Flattening of Jupiter and Saturn, the lit part only (Venus, Mercury), rings last.
  - D. Results: previews with the disk and the world map with a moving target (outer and "fully hidden" limits): BUILT
    2026-12-09. Planets anywhere on Earth: BUILT 2026-12-11 (`moonearth.py`). Open: exact limit lines near the site,
    partial events within the site's reach.
  - E. Solar eclipses at a site, with map and phases: BUILT 2026-12-09 (`eclipse.py`; in the Moon list, not a list of its
    own; NASA's two lunar radii, the Sun's radius a setting).
  - F. The real limb for C2 and C3 and Baily's beads: BUILT 2026-12-10 on request (`beads.py`, report "Beads…"); open:
    the real C2/C3 in the list itself (now only after Beads…), a check against the 2024 photo series' frame times
    (Lake Francis: smooth C2 19:28:20.9, real 19:28:19.9 UT; C3 19:31:34.7 / 19:31:33.3), eclipses anywhere on Earth,
    limb darkening in the pictures.
- Transits of Mercury and Venus: BUILT 2026-12-11 (`transit.py`, `pysyzygos transits`, Planets & Moons tab "Transits of the
  Sun"; own list transits_log.csv; Track picture, world map; at the site or anywhere on Earth). Open: the black drop,
  Venus' atmosphere, refraction near the horizon.
- Lunar eclipses: BUILT 2026-12-11 (`lunareclipse.py`, `--lunar-eclipses`, Moon tab checkbox; Shadow picture, map where
  the Moon is up). Open: craters entering the umbra, star occultations during totality marked as such, the Danjon scale.
- Anywhere on Earth for the Moon tab: BUILT 2026-12-11 (`moonearth.py`, `--earth`, list moon_earth): stars, planets, both
  eclipse kinds, each at its own point. Open: Map…/Graze…/Beads…/☆ for that list (they look up the site's list now).
- Further outlook: other Moon phenomena seen from Earth; phase 4: observers in space (the observer object already
  separates position from the site; moonearth.GeoObserver is a first non-site observer).
- The 0.771 km reference radius of Occult's limb heights: confirm with our own LOLA heights.
- Archive check: also SAO-numbered stars, bright-limb events, reappearances, Hipparcos-2 positions (RefCat Hip2).
- Docs once complete: README, manual (chapter + the settings appendix already has the `moon_*` keys), math slides,
  VERIFICATION.md, ABOUT.md.

## Sources

- Lunar Occultation Archive, Herald & Gault (IOTA), VizieR VI/132C, with its documentation doc.txt:
  https://vizier.cfa.harvard.edu/ftp/cats/6/132C/doc.txt
- Occultation light curves, Herald et al. 2016 (VizieR B/occ; LRO-LOLA limb slopes):
  https://ui.adsabs.harvard.edu/abs/2016yCat....102033H
- Hipparcos, the new reduction (van Leeuwen 2007): VizieR I/311; the Hipparcos catalogue (ESA 1997): VizieR I/239.
- XZ80Q catalogue (zodiacal stars): VizieR I/291.
- LRO LOLA gridded data (PDS Geosciences node), as named in the archive's ReadMe:
  https://pds-geosciences.wustl.edu/lro/lro-l-lola-3-rdr-v1/lrolol_1xxx/data/lola_gdr/cylindrical/img/
