# Changelog

All notable changes to PySyzygos. Newest first. Format: [Keep a Changelog](https://keepachangelog.com), versions:
[semantic versioning](https://semver.org) (MAJOR.MINOR.PATCH). The version and its code name live in
`src/pysyzygos/version.py`; the code name changes at major milestones. Details of the computations: `ABOUT.md`.

## [1.11.2] - 2026-12-31

### Added
- Unused map files removed: the KML, preview, globe and path files in map_dir of events in no current results list
  (any list: results, planets, Earth, Moon, transits, OWC check), no favorite and no saved list (older lists and
  reruns left them: 5.9 of 7.4 GB in one data folder). The first GUI start that finds such files asks once (delete them
  and from now on at every start / delete them now / keep them); System tab "Unused map files": ask at start, delete
  at every start, keep, and "Remove now" (asks first); config `maps_autoclean` False: never. Files younger than a day
  and names without an event stamp stay. `pysyzygos cleanup --maps [--yes]`.
- Shape pictures: a body's name is put beside it where it covers no D/R mark, the site's track or another name.
- Shape and moon pictures: a "View from the star side" button in the picture's window redraws it from the star: the
  far hemisphere with its own shading, east right, a moon behind the asteroid in front; "View from the telescope"
  back (each opening starts in the System tab's plane view; /api/shape.svg and /api/moonview.svg take view= and
  answer X-Plane-View). The star side's night half (Sun behind the observer) is drawn in artificial light, said in the
  panel. The site's arrow ("← site" / "site →") now points the way the site moves on the screen (it always said →).
- Shape pictures: alternative pole solutions of one study (one source, release date and period, poles > 60 deg
  apart: lightcurve inversion's near-mirror pair) are labeled "pole solution k of n (one study; only one is real)"
  instead of "newest", with a line under the picture explaining them; when the site gets a chord with one solution
  and a miss with another at any rotation phase, it says this event can decide between them.
- Shape models from recipes: further sources as small JSON files in shapes/recipes/ (shipped ones in
  data/shape_recipes/): the asteroid list, the mesh, spin and info pages as URL templates and which parser reads them;
  no code. New `shapeformats.py`: OBJ, DAMIT's shape.txt, bare vertex/facet tables, ASCII PLY, Gaskell's ICQ, found by
  their content; spin from DAMIT's spin.txt, key = value lines or values on a page; checks before a model is stored
  (closed, centered, volume; unit km / m / unit volume guessed); large meshes thinned for the picture. A recipe source
  gets its switch in the System tab and its models in the shape picture like the built-in ones. `pysyzygos shapes
  discover URL` (or System tab "Discover") drafts a recipe from a page, a shape file or a zip (shapes/recipes/
  <key>.draft.json, never used): the GUI opens it in an editor (the report, the JSON, Check, Save as recipe only
  without gaps, Delete draft). `shapes check FILE|URL [--diameter KM]`, `shapes recipes`.
- Manual: the DART figure (Didymos and Dimorphos, one chord each) in the shape section.
- Shape models (3D): System tab "Shape models (3D)" switches sources on: JPL's radar models (Lawrence & Benner 2020,
  NASA PDS: 11 near-Earth asteroids, km, with pole and period uncertainties) and DAMIT (Durech et al., CC BY 4.0:
  ~38,000 lightcurve models of ~24,000 asteroids; each asteroid's models fetched the first time its picture opens).
  Rows of such an asteroid get a "3D" link in Results and Favorites: the shape turned to the event's time and seen on
  the fundamental plane (the plane-view setting), shaded inside the outline by artificial light or the Sun (System tab
  "Light in the shape pictures"), with the site's chord across it: D and R for this shape and orientation, their times
  from the predicted event, beside the prediction's circle. Rotation phases uncertain by more than 90 deg (or without a
  given uncertainty) also show the outlines over a whole rotation and the range of durations. Models newest first with
  their release date, references (DAMIT's references table), quality flag and size, all panels on one scale; "Models in
  a shape picture": the newest two (others named below) or all. Moons drawn with the primary where their places at
  the event are known (a favorite's computed places, JPL's bodies or Occult's elements): one scale, a chord per body,
  the primary at JPL's system point offset; too far apart: an overview of specks with the chord plus a zoom panel of
  each body; tiny moons get a zoom too. Moons are spheres of their size, or the radar model of the secondary. A Gaia
  DR4 moon candidate (orbit known, place unknown): its orbits A/B and possible places behind the primary, and whether
  the site's track lies inside its shadow band. CLI `pysyzygos shapes
  [status | add SOURCE | remove SOURCE | fetch NUMBER]`. Own format in HOME/shapes/ (mesh + spin). Slide SM.
- Shape models: a third source, "DART: Didymos and Dimorphos (NASA)": both bodies' spacecraft shapes from NAIF's DART
  SPICE archive (resampled to 5,120 facets), Didymos's rotation and Dimorphos's orbit around Didymos (DART's solution
  to 2024-12-30, kept as a 10-minute table; before the impact and after the table carried by Kepler pieces, the place
  on the orbit with its uncertainty from the period's +- 1.5 s). Dimorphos keeps its long axis toward Didymos. Rows of
  Didymos (65803+P), Dimorphos (65803+S1) or the system point show both bodies with the site's chord through each;
  ~65 MB downloaded once, ~3 MB kept. Slide SM.6-SM.8.
- System tab "Optional extras": the three optional packages (fast: Numba, dr4: pyarrow, space: tess-point) with what
  each provides, its size and whether it is installed; Install / Remove runs the installer of this installation (uv
  sync in a clone, uv tool, pipx or pip; shown before it runs), then offers the restart. CLI `pysyzygos extras
  [status | add NAME | remove NAME] [--dry-run]`. The "not installed" messages point there.
- Archive pick (optional): occultations that TESS's cameras may have recorded. Site tab: a site in space with the
  spacecraft TESS shows "Camera field (archive pick)" in place of the horizon block; "TESS cameras (archive)" there
  (site key `instrument`) makes its picks archive picks, the Pick tab's dates choosing the sectors (a line names
  them; the table gets the archive columns). Command line: `pysyzygos pick --instrument TESS [--sector N]`. The
  observer is TESS (its tracked trajectory), the sectors those with full-frame images in the window (MIT's table),
  and an event counts only if the star was on one of the 16 CCDs while a full-frame image was taken. Each
  event gets camera, CCD, pixel, the exposure (1800/600/200 s), its file name, the seconds into the exposure, momentum
  dumps, the chord, an upper dip estimate and a TESScut link. Needs tess-point (MIT), the new optional extra
  `space` (`pip install "pysyzygos[space]"`); nothing changes without it. Instrument data of space cameras in
  data/space_instruments.json; the TESS CCD in the Site tab's camera list. Checked on (934) Thuringia 2025-05-26:
  time, miss, camera, CCD and FFI as reported (VERIFICATION 9.6). The camera field also sets the site's equipment to
  the TESS camera (10.5 cm, 147 mm, one camera's 2 x 2 CCDs, 200-s exposure, stars to G 14), greyed out in the Site
  tab ('none' frees it), and the Search applies it: a TESS site with the camera field finds only events in TESS's
  images, each record with the pick's archive fields at its end. Sites in space show a small drawing of the spacecraft
  in place of the map (schematic, own drawings; the map stood at 0, 0).

### Fixed
- Shape and moon pictures: an anywhere-on-Earth event named the report page's site in the title; now "anywhere on
  Earth (best at <its ground point>)". Body labels leave out Horizons' '(PRIMARY BODY center)' and, when no spot
  beside a body is free, take one a little farther out or the least covered one (a long name ran off the panel).
  A long title gets a smaller font instead of being cut.
- The picture popup (moon picture, shape picture) showed the previous picture until the new one arrived: it now
  shows "Drawing …" at once, and the last click wins.
- TESS's trajectory from Horizons counted as "how far measured unknown" (a Warnings line on every TESS run):
  its record's "Last tracking data used is ..." is now read.

## [1.11.1] - 2026-12-18

### Added
- Favorites "Export .occelmnt" (and `pysyzygos occelmnt KEY... -o FILE`): the ticked favorites as one Occult elements
  file (Occult's XML format), e.g. for OccultWatcher Cloud's Upload Events page (by hand; 100 events a month) or
  Occult. Per event the Besselian elements at the closest approach to the Earth's center (axes of date, as OWC and
  Occult; a cubic over the Earth crossing), the substellar and subsolar points, star, asteroid, orbit and
  uncertainties, computed anew from the record and the orbit the search used. Checked against OWC's own elements of
  (4209) Briggs 2026-10-20 (same orbit): 0.6 km, 0.1 s (VERIFICATION 11).
- System tab "OccultWatcher": your own API key for OccultWatcher Cloud's My Events (the events you have announced a
  station for), as the Observation Manager's IOTA Hub key: kept in the settings folder (owc.json, readable by you
  only), shown masked, Save / Remove / Test (one request).
- "Check OWC Feeds" (Results, Favorites) works again, from your My Events: one request (at most once an hour, else the
  last copy), matched by asteroid, time and the star's position; the OWC line under the asteroid shows the feed, every
  station announced on the event (distance from the center line, inside/1σ/3σ, report) and OWC's path uncertainty,
  linked to the OWC event page. The exact OWC event id goes into Tangra reports. What it finds (or not) is kept:
  later clicks ask OWC only for events never looked up (none new: no request at all), until "Clear OWC info" (System
  tab, OccultWatcher). A right-click on an event's OWC line asks (dialog) and then looks that one event up again. OWC shares only the events you
  announced; its per-asteroid lookup needs a login since December 2026 and is not made with the key (OWC's rules).
- The moon picture from the list of observed events (Occult archive): the moon drawn where that occultation's chords
  put it (Occult's separation and position angle at the asteroid's distance), beside Gaia DR4's possible orbits; the
  asteroid's direction of motion is fetched from JPL Horizons at the click (the archive does not keep it). Before, a
  click there found no event. The Observation Manager's events pages (favorites, lists, archive) open it too.
- A moon seen in occultations or listed by Johnston that Gaia DR4 also modeled now says so on its bubble ("+moon? DR4
  orbit", "+moon DR4 size"), e.g. (4337) Arecibo; before, only DR4-only candidates showed the category. A click opens
  the moon picture as before.
- System tab "Fundamental plane drawn as": the telescope view (north up, east left: the sky as the observer sees it,
  as Occult draws its profiles; default) or the star view (east right: from the star onto the Earth, like a map of the
  shadow path, as some published chord plots are drawn, e.g. Buie et al. 2020). Used by the moon picture and the
  Observation Manager's chord plot; both name the view at the bottom (env `PYSYZYGOS_PLANE_VIEW` for one run).
- Every event records the orbit solution it was computed with (`orbit_solution`, e.g. "JPL#28", read from the orbit
  file JPL Horizons sent). The asteroid's hover in Results and Favorites shows it, the favorites' event summary names it
  under Object (older events: "not recorded" and JPL's newest when the favorite was added), the globe page too, and the SQL filter has it as `orbit`. JPL's page behind the asteroid's link shows only the newest
  solution, so this tells which one a prediction used (e.g. the orbit a campaign agreed on). Events of earlier searches
  have no such field.
- Two orbits side by side: for objects NIMA has (TNOs, Centaurs, some Trojans), every event is computed with both JPL's
  and NIMA's orbit. The one chosen in the System tab drives the prediction; the other is compared with it (setting
  `orbit_compare`, default on). The asteroid's hover and the favorites' summary ("Other orbit") say how much later or
  earlier the other orbit puts the event and how far its path lies, with both orbits' uncertainties together. When the
  two events are 1 s or more apart, the event time carries a note such as "orbits +10 s", whose hover says how to widen
  the recording window; it turns red when the orbits disagree (more apart than their combined 1 sigma). On the map,
  when the paths lie more than a tenth of the shadow width apart, the other orbit's center line is drawn (gray, dashed)
  and both orbits' shadow paths are shaded, darker where they overlap. SQL columns `orbit_alt`, `orbit_alt_dt`,
  `orbit_alt_km`, `orbits_disagree`. If the NIMA site cannot be reached, the run's Warnings line says the comparison
  was left out.
- A picture of a possible moon in a favorite's panel, for asteroids with a Gaia DR4 satellite candidate (718
  asteroids): left the moon's orbit projected onto the fundamental plane as the shadows fall, with the bands across
  the track where its shadow can pass (both of Gaia's solutions) and your site's track; right the system from above
  the orbit pole, with the direction toward the star; the pole is marked at the asteroid (solid where it points toward
  us). The moon's place on its orbit is unknown: numbered possible places, the same in both views. For about a third of
  its candidates Gaia gives only the wobble, no model: no picture then, and the Satellites line says so.
- Pick: "only with moons" beside the asteroid groups (unticked by default; `pick --moons`): only asteroids with a
  known or suspected moon (JPL's satellite count, Johnston's list, satellites seen in occultations, every Gaia DR4
  candidate). About 1,100 asteroids below H 17; a pick of the rarer groups with moons takes seconds.
- The "+moon?" bubble of a Gaia DR4 candidate (Results, Favorites, other result lists) says what Gaia gives: "+moon?
  orbit" (the moon's distance, size and orbit pole), "+moon? size" (no pole), "+moon? wobble" (only the wobble). With a
  model, clicking it in the GUI opens the moon picture in a window. The manual (Reviewing an event) and the math slides
  (slide MV, formulas MV.1-MV.3) show it with (396) Aeolia's event of 2026-12-20.
- Moons at the event (favorites panel, on request): for an asteroid with a known or suspected moon the panel lists
  the sources that can place its moons on their orbits at the event: JPL Horizons (each body's own ephemeris, 7
  systems), IMCCE's Miriade service (Genoide database, e.g. Kalliope, Sylvia, Eugenia, Daphne, Patroclus) and Occult's
  orbit elements (49 moons, with the Occult data add-on; the epoch's age in orbits is shown). Compute gives each moon's
  offset from the predicted body across and along the track, the time its shadow passes, and whether it covers your
  site (disappearance and reappearance); the moon picture shows the moons where they are, one color per source, with
  a side view (which body is nearer to us). Kept with the favorite; the favorite's "+moon" bubble opens the picture.
  Checked: Menoetius from JPL against the search's own prediction of that body (2026-12-04), middle 3 ms and miss
  0.3 km apart; JPL and Miriade 4 km apart for Patroclus-Menoetius; Occult's elements and Miriade 8 km apart for
  Daphne-Peneius after 6,000 orbits, older orbits much more (Sylvia-Romulus ~1,000 km). Manual and slide MP.
- Binaries searched body by body (Patroclus, Quaoar, Orcus, Salacia, Haumea, Eris, ...): when one body covers your
  site, the system's other bodies on that star are listed too, marked "other body, misses your site by N km" (e.g.
  Patroclus 2026-01-04 at a site under its moon Menoetius' shadow: Patroclus' own shadow passes ~700 km away on the
  ground). Before, only the body that hit was listed. Setting `binary_companions` (default on). Such rows (and any
  asteroid whose moons a local source places: JPL's per-body systems, Occult's elements) carry a "system" / "+moon"
  link: a click computes where the bodies are at that event and opens the picture.

### Fixed
- `report.py` did not compile on Python 3.11 since 1.9.x (a line break and a backslash inside f-string expressions,
  allowed only from Python 3.12): reports, the GUI's result pages and favorites failed there. Fixed, also in the new
  moon picture; a test now compiles every file with Python 3.11 (when one is installed).
- The moon picture's motion arrow pointed the wrong way (east is drawn to the left); the picture's track direction
  now includes the site's motion (Earth's rotation), as the site pass does.

### Changed
- Favorites keep every prediction of an event: the same event searched again with another catalog (DR3 / DR4), the
  other orbit (JPL / NIMA) or a newer orbit is starred as a favorite of its own beside the earlier ones (before, the
  star showed as already set and toggling it replaced the favorite). The star's hover counts the other predictions; the
  new favorite's memo says what it was computed with and how its time differs; Map of all draws them together, labeled
  by catalog and orbit. The same prediction again stays one favorite.
- Search tab: "Targets from the saved pick of this site" works for "Anywhere on Earth" too (it was locked there): the
  pick's targets are searched anywhere on Earth, without the site's limits.

## [1.11.0] "Beyond Horizons" - 2026-12-17

In short, since the release 1.10.0 (details below and in 1.10.1 to 1.10.6):
- **Observers off the Earth**: pick and search from a site on Mars (paths on Mars) or from a spacecraft or your own
  orbit; transits of Phobos, Deimos, Mercury, Venus, the Earth and the Moon seen from Mars.
- **Pick**: ranked by the chance that the shadow covers you, 200 targets by default; target lists can be rebuilt and
  combined without picking again; picks and pre-screen builds are much faster with Numba.
- **Observation Manager**: recordings by reference (your movie folders stay the master), reports from PyStarLight with
  all their files, and drafts to IOTA Hub that the Hub accepts.
- **`pysyzygos maps`** draws maps of saved results again; lists of several sites show each event with its own site.
- **Updates**: installed copies can follow the developer version without git.

### Added
- `pysyzygos maps`: draws the map files (path, globe, preview) of saved results again, without a new search: those of
  the last search, of any run (`--runs`, `--run N`), of the whole results list (`--all`), or of single events
  (`pysyzygos maps 166@2026-12-17`). `--missing` makes only the files that are not there, so a search can run without
  maps (`write_maps = False`) and they can follow later. It uses the orbits of the search; `--refresh-orbits` takes
  JPL's newest. Events whose saved place no longer fits the orbit are named.

- IOTA Hub draft: uploads everything PyStarLight wrote for the recording (new: its own analysis `.event.json`, the PDF
  plots, the movie copy `.mp4`/`.mkv`, the stacked field, the full light curve table, the plate solution and star
  files), and offers the movie folder's other files, e.g. plots saved by hand. Each file has a check box; the window
  counts the attachments (the Hub takes 25) and the choice is remembered per recording. A file still being written is
  held back; a kind of file the Hub refuses is left out with a message instead of failing the draft.

- Observation Manager: the prediction is checked by itself when a report with D and R is opened or an analysis is taken
  over (switch "automatically" beside "Check prediction"; a search of the last 7 days is used again). The result is
  colored: green when the observed time agrees within 1 sigma along the track, orange when it does not, when the chord is
  longer than the asteroid or the station was predicted on the other side of the shadow's edge, red when it is far off.
  The IOTA Hub window repeats an orange or red result. The sigma along the track includes the timing error.
- "Check prediction" puts the prediction's pictures beside the recording (`checkfiles.py`): the star field as SVG and PDF,
  with the camera's field from the recording's plate solution, and a map of the shadow path near the station (PNG, drawn
  from OpenStreetMap tiles without a browser). They are listed and uploaded like PyStarLight's files. These three
  (`<movie>-pysyzygos-...`) are the only files PySyzygos writes into a movie folder. The PDF is made by rsvg-convert,
  Inkscape, Chrome or Edge, whichever is there.
- Star-field preview: names the target star and the brightest stars, five inside the camera frame and five around it
  (`preview_star_labels`), each with the first name it has of HIP, TYC, UCAC4 and Gaia. Hovering a star shows its
  name too. The System tab's "Star names in the preview" (default on) turns them off for the next searches. Saved events
  get them with `pysyzygos maps --kinds preview`.
- Tangra JSON report: the OWC event number, when an earlier "Check OWC Feeds" found it.

### Changed
- "Check OWC Feeds": OccultWatcher Cloud no longer answers event look-ups without a login (seen 2026-12-17). The button now
  says so after the first request, instead of asking for every event. What was found before stays shown.
- Observation Manager, Events: a click on a recording's or report's row chooses it (before: only its check box).
- System tab, installed from PyPI and up to date: a newer developer version on GitHub is named, with the command that
  switches to it. Update itself stays with the releases.

### Fixed
- Windows: switching to the developer version (`pysyzygos update --channel main`) did nothing when PySyzygos had been
  installed or updated with the 1.10.0 setup file: its saved script does not know the option, ignored it and looked for a
  newer release. Update now brings the saved script up to date first. From 1.10.0 or 1.10.1, switch once with the setup
  file of this release: `PySyzygos-Setup.cmd -Channel main`.
- Searches while VizieR is down (its server and the mirror): every event star waited for both servers' timeouts, twice; a
  search with 190 events could take more than an hour longer. After three requests without an answer the others are
  skipped for five minutes; the run's Warnings and the stars' "pm ?" mark say what was not checked.
- Site tab: saving a site (a run also saves it) lost what the form does not show: `mag_limit`, a spacecraft's
  `sun_elong_min` / `sun_elong_max` / `step_min`, any key of your own. They are kept now.
- Site tab: the numbers of an own orbit in space were rounded to six digits when the site was opened, and saved so.
- Site tab: a new site added while a reference station was shown counted as one of the stations, and would have been
  removed with them. Sites added this way before: delete the key `reference` from them in `sites.py`.
- Pick at a site on Mars, the first time: every worker process downloaded the Mars kernel into the same file. It is
  now fetched once, before they start.
- Spacecraft: when JPL Horizons does not answer, the cached trajectory is kept and used, with a line in the run's
  Warnings (before: deleted first, and the run ended).
- Observation Manager: correcting the date or the asteroid's number by hand no longer drops the rest of the report that
  PyStarLight sent (further events, its own data).
- Transits of sites on the Earth and on Mars in one list: the column headings said Mars time for all rows.
- Windows setup: installing again after an uninstall could do nothing when the developer version had been installed.
- `search_mode = "windows"`: stopped with an error at the first event.
- GUI log: special characters at the edge of a block of output could be damaged.
- Observation Manager, "Check prediction" of a binary asteroid: the report was compared with the first body found on the star
  (Patroclus for a report on Menoetius). Now the body the report names is taken, else the one nearest the observed time;
  the other bodies are listed below the table. An observed time far from the prediction is pointed out (clouds?). New
  button "Use this prediction in the report" for prediction fields from an older prediction.
- "Check prediction" with an R time just before D (a failed analysis) showed a duration of a day; it now says so.
- Map of an event on Mars opened after one on the Earth: it did not center on the observer ("Zoom to observer" did).
- Map of an event on Mars: no "Closest center-line point in Google Maps" link (it opened a place on the Earth).
- Report header: a site whose description equals its name was named twice ("Home (Home)").
- The globe's footer names the orbit used: NIMA's where it was (before: always JPL Horizons).
- Results of several sites in one list (Automation): the page took the last run's site for every event. With a site on
  Mars searched last, all events were drawn on a Mars map. Each event now has its own map and pin, and KStars,
  Stellarium, the "clear of horizon" filter and the detection frames use its own site (before: the last run's, for any
  list of several sites). No KStars or Stellarium buttons for events seen from Mars or space. The page header names all
  sites. The predictions themselves were right.
- Favorites, "Map of all": events on the Earth and on Mars together are refused with a message naming the ones on
  Mars (before: all drawn on the Earth's map); only Mars' events are drawn on the Mars map.

## [1.10.6] "Beyond Horizons" - 2026-12-16

### Added
- Observation Manager: the report form and the report defaults have **Timing (IOTA Hub)** and **Timing device (IOTA
  Hub)** (Tangra JSON `reportData.timing.source` / `.device`, required by IOTA Hub): filled from the recording's time
  source, from PyStarLight's `<movie>.report.json` (beside the analysis, or uploaded), else from the defaults.
- Observation Manager: a Tangra JSON report (`<movie>.report.json`) can be loaded into the report form.
- Observation Manager: **recordings by reference** (`recordings.py`). Your movie folders stay the master: PySyzygos
  keeps the name of a recording folder (System tab, set once per computer) and the relative path, and copies only the
  small files (report, analysis, light curve, log). One entry per recording with its earlier analyses; moved archives
  are found again by changing one path, moved folders by **Locate…** or **Find moved recordings**, checked by content.
  The Report tab shows every file and its state. New API route `/api/obs/v1/reference`; reports sent with their files
  become references too when the same files lie in a recording folder.
- IOTA Hub draft: also uploads the aperture record (Tangra `.lc`, PyMovie `.pymovie`) and the plots, each can be
  unticked; large files are streamed from disk. What was uploaded (with hashes) is noted in the recording.

### Changed
- Observation Manager: "Received from PyStarLight" is now "Recordings from PyStarLight"; the Report tab's "PyStarLight
  folder(s)" setting became the named recording folders (taken over). **Take over the old inbox…** (System tab) turns
  earlier entries into recordings; the old folders are moved to `observations/inbox/merged/`, nothing is deleted.

### Fixed
- Observation Manager: reports PyStarLight sent with their light curve, log and plots were stored but not shown.
  They are listed now; opening one fills the report form, and the Tangra JSON report and the
  IOTA Hub draft take its values, light curve and log. Fields changed by hand in the form win over the received ones.
- IOTA Hub draft: the Hub refused every upload ("422 validation_error"): the files' checksums were sent as hex, the
  Hub expects base64. An error now names the field the Hub complains about. The same files can be uploaded again
  after their draft was deleted.
- Observation Manager: the timing source and device were missing in the Tangra JSON report when the PyStarLight
  analysis had been uploaded through the browser or the report was opened again later.

## [1.10.5] "Beyond Horizons" - 2026-12-15

### Changed
- Code structure: search.py split. It keeps the search itself (kernels, observer, the exact solver, handle_star, the
  drivers, the run summary); its helpers moved, unchanged, into import-safe modules: `targetorbits` (JPL Horizons
  orbit files, NIMA, a binary's bodies), `targetinfo` (names, sizes, orbit class, magnitude), `pathsigma` (path
  uncertainty, reach from the n-sigma limit), `searchstars` (the windows mode's Gaia cone, the double-star and WDS/VSX
  checks after a run), `searchmaps` (preview, globe, path arrays, a binary's other bodies' lines); the run state they
  share in `searchstate`. Checked: every function identical, the reference searches (site, high site, anywhere on
  Earth) give identical results and files.
- Code documentation: every function of the search modules and of lunar, astrometry, paths, corridor, observer,
  screen, eclipse, lunareclipse, moonbodies, beads, graze and mars lists its arguments (type, shape, units) and what it
  returns.
- Math slides' code references: CA.2 and OV.1-OV.3 point to search.handle_star (before: with_nss_sigma, the function
  under its comment), the size formulas SZ.1-SZ.3 to targetinfo.get_asteroid_size.

## [1.10.4] "Beyond Horizons" - 2026-12-13

### Changed
- Documentation: the user manual is linked at the top of the README and on the PyPI page (always the latest
  release's PDF); GETTING_STARTED.md is retired, its walk-through lives on in the manual's chapters "Installing
  PySyzygos" and "Your first prediction".

### Added
- Transits of Mercury, Venus, the Earth and the Moon across the Sun seen from a site on Mars (Planets & Moons >
  Transits of the Sun with a Mars site, `pysyzygos transits`; with Phobos and Deimos, in Mars time): the transit
  search scans from the observer's body (`transit.search(center=)`), the Earth and the Moon as bodies in front of the
  Sun (`MARS_PLANETS`), transits up to 16 h. The Track picture of a transit of the Earth shows the Moon at the same
  times (dashed path, its disk at the contacts), and the Moon's the Earth. Checked against JPL Horizons (Mercury seen
  from Mars' centre: 2014-06-04 and 2023-10-25 to the hour; the dates NASA's releases give for Curiosity and
  Perseverance, June 3 and October 28, are not the transits' UTC dates) and the published dates of the Earth's
  transits seen from Mars (1905 May 8, 1984 May 11, 2084 Nov 10, 2163 Nov 14/15, 2189 May 10: all found;
  VERIFICATION 9.4). Mercury from Mars: all dates of the list 2003-2024 found.

## [1.10.3] "Beyond Horizons" - 2026-12-12

### Added
- Observers off the Earth for the asteroid pick and search: a site on Mars (paths drawn on Mars, Mars map tiles in the
  report), or an observer in space (Site tab, Planet "Space"): a spacecraft by preset (Hubble, Webb, Euclid, Gaia,
  TESS, Lucy, Psyche, New Horizons) or any JPL Horizons id, or an own orbit (center body, epoch, position and
  velocity; two-body around the center or a straight line). `spacecraft.py` builds the observer's ephemeris (SPK)
  for each run's window; `observer.Space`: no horizon, the star must lie inside the instrument's Sun-elongation
  range (Hubble >= 50 deg, Webb 85-135 deg; site keys sun_elong_min/max) and not behind the Earth, the Moon or the
  body it orbits; no ground track (the sky view only). Picks off the Earth screen all asteroids (the shared
  pre-screens hold events on the Earth only). The path uncertainty is still JPL Horizons' as seen from the Earth (km
  at the asteroid): noted in the run's Warnings. How far the spacecraft's trajectory is measured is read from
  Horizons with each download (Hubble: public two-line elements, reliable days ahead; Webb: the definitive solution to
  about a week ago, then a prediction and the 5-year schedule; Lucy, Psyche, New Horizons: the navigation fit, then the
  flight plan): each event records it (`observer_ephem`: measured, prediction N d, unknown), the run's Warnings and the
  pick's header name events beyond the measured part, and such a window is fetched again after a day (offline runs never
  fetch). User manual: new chapter "Off the Earth: Mars and space". Results of an observer off the Earth: no "Moon
  dist" column (the Earth's Moon means nothing there; empty for such rows on a mixed page); maps of Mars events in the
  report, on the favorites page and in the Favorites tab show Mars (each event its own tiles). Checked on Webb's occultation by Chariklo's rings (2022 Oct 18,
  Gaia DR3 6873519665992128512, G 17.5): pick and search find the star; with NIMA's orbit 13:37:41.6 UT at 149 km
  from Chariklo's center, observed 13:37:42.2 UT at 132 km (VERIFICATION 9.5; math slide SC). Earth results
  unchanged (owc_refs/observer_baseline).
- Sites on Mars (`mars.py`): the Site tab's new "Planet" choice (Earth / Mars; the map shows Mars, from
  OpenPlanetaryMap) marks a site as one on Mars (site key `body: "mars"`; planetocentric latitude, east longitude,
  height above the IAU ellipsoid). Planets & Moons > "Transits of the Sun" (`pysyzygos transits`) then lists Phobos and
  Deimos crossing the Sun at it: C1-C4 with light times from the site, each moon as the circle of equal area to its
  outline seen from there. Times in Mars time only (NASA's Mars24 definitions; only the search window starts at an
  Earth UTC date): the site's Mars Sol Date, the mission's sol for landers (site key `landing_utc`), each contact in
  local mean solar time (LMST), and at greatest transit also local true solar time (LTST) and Coordinated Mars Time
  (MTC). The records keep the UTC instants (spacecraft event time). The Track picture shows Phobos at its true size (about half the Sun). NAIF's mar099s.bsp (64 MB,
  1995-2050) is downloaded on first use; mar099.bsp (1600-2600) is used if present. Checked against the transits the
  rovers filmed: Curiosity sols 2350 (Deimos) and 2359, Perseverance sols 397, 1056, 1285 and 1948 all have their
  transit (VERIFICATION 9.4; math slide MA). A year takes ~6 s.
- Pick tab: "Rebuild target list" makes a new target list for the selected saved pick from its events, without picking
  again: the best "Targets (top)" asteroids ranked by "Rank by" (pick.py's rules: each asteroid by its best event).
  The info line now gives the pick's events and asteroids, so the top can be set to all of them. Header and settings
  of the pick are kept; searches with the pick use the new list. Command line: `pysyzygos picks retarget PY --top N
  --sort ...`. (Rebuilt with the pick's own settings it gives exactly the original list.) "Add to target list" keeps
  the current list and adds the new top asteroids not yet in it (no duplicates), so one list can combine several
  rankings: e.g. the top 400 by brightest star, then the top 100 by longest duration and by highest star (on a real
  pick: 400 + 92 + 54). Command line: `--add`.
- Pick: three more rankings, "longest duration" (`--sort duration`), "highest star" (`--sort alt`) and "highest
  chance" (`--sort chance`), for the pick and for rebuilding a target list; the Rank by list shows names instead of
  codes. The chance (new pick CSV columns `sigma_km`, `chance` at the end; Pick table column "Chance") is the pick's
  rough estimate that the shadow covers the site: the search's formula (math slide CA.4) with the miss distance, the
  nominal size and a typical path uncertainty: outside the main belt the sigma table's, in the main belt the median
  of Horizons' values by number (`reach.MAIN_SIGMA_MAS`: 3 mas below 50,000 up to 64 mas above 700,000, from 712
  search results; the pick's reach keeps its safe 200 mas). For quick scouting without searching everything: a
  3-day pick's top events by chance were 4-5 km from small asteroids' center lines (73 %, 53 %), where the safe
  200 mas had ranked an 83-km asteroid 162 km away first.
- Reference stations: the landing sites of Perseverance, Curiosity, Zhurong, InSight, Opportunity and Spirit (System
  tab, group "Mars landers and rovers").

### Changed
- Internal: every physical and astronomical constant, body size, catalog epoch and the searches' default distances,
  margins and tolerances in one file (`constants.py`, each with its comment); the modules take them from there. All
  values unchanged (compared bit for bit), except arcseconds per radian, which was written three ways (206265.0,
  206264.806, 206264806.2 mas) and is now the exact value everywhere (differences ~1e-6 relative: Moon preview
  pictures, a few size and separation conversions).
- Internal: one observer for all searches (`observer.py`: a site on a body's surface with the body's ellipsoid,
  WGS84 for the Earth, the IAU ellipsoid for Mars and others, or a body's center). The asteroid search, the pick's
  screen, the paths, the star corrections, the Moon and transit searches use it instead of six separate classes and
  the Earth written into them. Checked against a stored baseline of ten reference runs (searches at two sites and
  anywhere on Earth, a pick, Moon at a site and anywhere, transits on Earth and from Mars, the path self-check, the
  tests): bit-identical results. The old search's "windows" mode uses the WGS84 radius for its margin (6378.137 km,
  was 6378).
- Pick: the target list is now ranked by "highest chance" by default, and holds 200 asteroids instead of 400 (GUI
  Targets (top) / Rank by, `pick --top --sort`): the likely events come first, so fewer targets keep them; add the
  rare far bright-star events with "Add to target list" (top 20 by brightest star).
- Pick, search and the Moon search refuse a site on Mars with a message (they need a site on Earth).
- Moon/transit reports: durations under two minutes in seconds; the transits table's first column is "Body".

## [1.10.2] "Beyond Horizons" - 2026-12-12

### Changed
- Pick: "Bright-star pass" on by default again (`pick_bright_pass = True`). It runs only with a pre-screen built
  without the brightest stars (before 1.9.1); the shared pre-screen now on the mirror includes them (the older ones
  were withdrawn, 2026-12-12), so picks with it never need the pass.
- Faster star lookup along each path (picks, pre-screen builds, Moon search; `gaia_local.near_path_mask`): the discs
  covering a path are computed with NumPy segment reductions instead of a Python loop per 0.05 deg of path (1.4 ms
  against ~27 ms for a 70-day path, every install), and the stars are tested against them by an optional Numba loop
  that stops at the first disc (`fastkernels.in_discs`; 14 ms against 155-195 ms for 60,000 stars and 578 discs;
  NumPy as before without Numba). The same stars and events (tested against the old loop on random paths, and a
  70-day build sample: 9,412 events, `verify` without a difference). The lookup was ~60 % of a pre-screen build's
  worker time (profile of 150 main-belt asteroids, 70 days: 11.0 of 18.1 s).

### Fixed
- Pick tab, "Download shared": the window now defaults to the pick's plus 7 days (up to the shared pre-screen's end).
  A download of exactly the pick's window no longer fitted the next day's pick ("window not covered": the start date
  follows today's UTC date), so picks failed the check one day later.
- Pre-screen build `--name` holding the window already (`global__2026-12-12_70d_G16`): the window was appended once
  more (`global__2026-12-12_70d_G16__2026-12-12_70d_G16`); now the name is kept as given.
- tests/test_prescreen_manager.py: waits up to 60 s for its short job and its exit line (it failed now and then on a
  loaded machine).

### Documentation
- Numba and pre-screen builds, measured: the 70-day whole-Earth build on the build server took 3 h 46 min against
  24 h 16 min in November (PySyzygos 1.6.0, before Numba; same 14 workers, no swap in either run), the screening
  86,415 s -> 12,594 s. A/B on one machine (762 Trojans, 70 days, 2 workers): Numba 1 min 38 s, NumPy 5 min 19 s, the same
  5,971 events; over 10 days the difference is small (the candidate scan grows with the square of the window).

## [1.10.1] "Beyond Horizons" - 2026-12-12

### Added
- Update channels for installed copies (`selfupdate.py`, Windows setup): the developer version without git, the
  newest commit of GitHub's main, installed from GitHub's archive of that commit (`PySyzygos-Setup.cmd -Channel main`,
  or `pysyzygos update --channel main`; back: `--channel release`). The System tab's Update button follows the install:
  a git clone pulls, a PyPI install upgrades to the newest release, a main install reinstalls the newest commit of
  main (the Windows setup in its own window; else uv tool / pipx / pip, keeping the extras), with the commits since
  the installed one listed. The Windows setup remembers the channel (channel.txt) and the installed commit.

### Fixed
- `pysyzygos catalog nss` without the package pyarrow now says to install it (`uv sync --extra dr4`) instead of
  ending with a traceback.
- Downloads that hung on a trickling connection: ESA's DR4 range requests (catalog build, `catalog nss`) and the UCAC
  zone files now give up after a deadline for the whole request (180 s / 600 s) and retry, with a log line; the
  progress of `catalog nss` counts files as they finish. (A connection sending a byte now and then never reached the
  read timeout, and closing it from a timer did not interrupt the read.)
- GUI log: a long step shows that it is alive. A tool's progress line (the ones that update themselves, e.g. "files
  200/1788") now appears at once and is updated in place (before, the GUI showed it only when the line was
  finished, minutes later); when a job prints nothing for 30 s, a line says it is still running, for how long, and
  that Stop ends it. `catalog nss` reports every 3 s with MB fetched, elapsed time and an estimate of the rest.
- System tab, DR4 catalogs: a "binary-star orbits" line (built, with the counts, or not built) and a button "Build
  binary-star orbits" (runs `catalog nss`, progress in the log; says when pyarrow is missing).

## [1.10.0] "Beyond Horizons" - 2026-12-12

Release (GitHub, Zenodo, PyPI, Windows setup): everything since v1.8.2, the entries 1.8.3 to 1.9.3 below. Highlights:

- **The Moon** (new Moon tab): lunar occultations of stars (Gaia and Hipparcos, so Aldebaran, Antares, Regulus,
  Spica too) on the real lunar limb (LRO LOLA heights), grazes with limit lines, profile diagrams and maps, the
  planets and their moons behind the Moon (four contacts), solar eclipses (contacts, phases, world map with the
  path, Baily's beads with exposure times), lunar eclipses; at the site or anywhere on Earth, windows up to 100 years.
- **Transits of Mercury and Venus** (Planets & Moons tab).
- **Gaia DR4** additions: satellite candidates of asteroids ("+moon?"), exoplanet host stars ("planet?"), the motion
  of binary stars (orbits applied, accelerations as uncertainty), asteroid types and shapes for better sizes.
- **Sizes from the best source**: occultations first, then the infrared surveys, then H with a measured or Gaia-based
  albedo.
- **The brightest stars** for asteroid occultations (Hipparcos/USNO for the stars Gaia lacks).
- Several sites per event in one results list, Planets & Moons anywhere on Earth, the "twin?" mark of DR4 duplicates.
- Checked against NASA's eclipse and transit catalogs, NASA's 1999 eclipse bulletin (1,469 places), IOTA's lunar
  predictions and the lunar occultation archive (VERIFICATION.md 7-10). User manual: chapter on the Moon tab.

## [1.9.3] "Beyond Horizons" - 2026-12-12

### Added
- Verification: the total solar eclipse of 1999 August 11 against the 1,469 places of NASA's bulletin (RP 1398), all
  contacts within an RMS of 0.15-0.19 s (`docs/verification/eclipse_1999_check.py`, VERIFICATION.md 7.5); the 2004
  Venus transit timed at a site against our contacts (VERIFICATION.md 9.1). Manual preface: a photo of that transit.
- Asteroid satellites from Gaia DR4: its 718 satellite candidates (astrometric wobble; `data/gaia_dr4_satellites.json`,
  `python -m pysyzygos.binaries dr4`): "+moon?" where the noise probability is at most 1 % (396 asteroids; only 8 of the
  718 were in our list), the satellite zone on the map from Gaia's model (separation x radius) where no measured orbit
  is known, the details (windows, period, amplitude, separation, size ratio) in the hover and the favorites panel.
  Best source first: Johnston's orbits, occultation sightings, then Gaia. The chord plot and "Predict each body" keep
  to the confirmed systems.
- Exoplanet host stars: an event star hosting a Gaia DR4 exoplanet candidate shows "planet?" ("planet" when confirmed
  or a known system) after its magnitude (`exohosts.py`, `data/gaia_dr4_exoplanet_hosts.npy`: 9,450 hosts with their DR4
  positions, false positives left out; matched by position and G, DR3 and DR4 catalogs; record exo_host/exo_text at
  the end, filter "planet host", SQL column exo_host, CSV, favorites "Planet host"). A note only.
- Binary stars of Gaia DR4 catalogs (`nssorbits.py`, `pysyzygos catalog nss`, also the last step of a DR4 build): the
  7.6 % of stars with non-single-star solutions get their light center's orbit applied (3.1 M astrometric orbits of a
  G 16 catalog; at 2027 61 % applicable, offsets median 0.4 mas, up to ~4 mas) and, for accelerations (2.3 M), a
  position uncertainty instead of an extrapolation (median 6 mas at 2027): extrapolating DR3's accelerations past
  their data made predictions worse (VERIFICATION.md 10.1, `docs/verification/nss_acceleration_check.py`). Record
  field star_nss (end); a DR4 catalog without the file gets a Warnings note. Built in 4 min, 2.9 GB peak.

### Changed
- Pick: the second pass for the brightest stars (Hipparcos/USNO add-on) with a pre-screen built without them is now an
  option, off by default (Pick tab "Bright-star pass", `--bright-pass`, config `pick_bright_pass`): it cost ~2 minutes
  for a 20-day pick, mostly for no events; the log says when it is skipped. A full screen includes those stars anyway.
- Documentation brought up to date: the README has a section "The Moon, eclipses and transits" (with the Moon tab in
  Quick start, the tools table and the commands), MOON.md describes what is built and what is not modelled instead of a
  plan, ABOUT.md Part 6 lists the corrections and known limitations, Part 7 keeps the design notes; no "planned" or
  "not yet" items left for work that is done (Observation Manager, server mode, PyPI page, observation interface,
  VERIFICATION.md). The Moon tab's "Experimental" banner is gone; its accuracy note moved to the tab's info line.
- The reach is a distance in the fundamental plane (unchanged); a note says so at the site's Reach field (tooltip), in
  the manual's reach section, the README's site keys and sites_example.py: on the ground it covers about
  reach / sin(star altitude) (200 km: up to ~690 km at 20 deg), so no event is lost for low stars, but check the shown
  (ground) distance before driving.
- Sizes from the best source (`search.get_asteroid_size`, slide SZ): occultation shape-model diameters and profiles
  (quality 3+) first, then SBDB, then Occult's diameter compilation (add-on), then H with SBDB's albedo, with Gaia DR4's
  taxonomy (`gaiasso.py`, `data/gaia_dr4_sso.npy`: 33 clusters calibrated by measured albedos; sizes from H improve
  from a median factor 1.40 to 1.19), else 0.14; Gaia's elongation b/a widens the size range. Favorites: a "Gaia DR4"
  line (elongation, taxonomy).

## [1.9.2] "Beyond Horizons" - 2026-12-11

### Added
- Transits of Mercury and Venus across the Sun (`transit.py`, `pysyzygos transits`; Planets & Moons tab, "Transits of the
  Sun"): a daytime search over decades (seconds), C1-C4 and greatest transit at the site (the geocentric times of published
  tables beside them), where on the Sun (P, V), the Sun's altitude, a Track picture (the planet's path across the Sun at true
  size, hour marks) and a world map (seen in full / in part). Own list `transits_log.csv`. Against NASA's catalogs 2004-2039:
  within the printed minutes, closest approaches to 0.1". Next: Mercury 2032 Nov 13; Venus 2117.
- Moon: lunar eclipses (`lunareclipse.py`; Moon tab "Lunar eclipses", `pysyzygos moon --lunar-eclipses`, `--no-penumbral`):
  P1-P4, U1-U4, U2-U3, greatest eclipse, umbral and penumbral magnitude, the Moon's altitude at each contact, a Shadow picture
  (the Moon's path through the Earth's penumbra and umbra) and a map of where the Moon is up. Against NASA's Five Millennium
  Catalog (10 eclipses 2021-2029): greatest eclipse within 1.1 s, magnitudes within 0.0002, durations within 0.1 min.
- Moon: planets and their moons on the real limb: with the lunar limb profile installed their C1-C4 follow the LOLA
  mountains and valleys (`moonbodies.on_limb`); the RASC Handbook 2026's planet times +0.1 s median (smooth limb: +1.6 s),
  spread 2.6 s (3.6 s). Previews draw the profile; records keep the smooth times (`c1_smooth_utc`, ...).
- Moon tab "Anywhere on Earth" (`pysyzygos moon --earth`, `moonearth.py`): every star occultation, planet occultation and
  solar or lunar eclipse seen somewhere on Earth, each described at its own point (where it is central; lunar eclipses: the
  Moon overhead) with D/R and altitudes there, world maps for the bright ones; own list `moon_earth_log.csv`. Also for
  transits (`pysyzygos transits --earth`: the Sun overhead).
- Moon tab: windows up to 100 years (was 400 days). Moon and transit runs check the window against the Earth orientation
  files first (1962-2126 with the long-term file; beyond: a clear message instead of a SPICE error) and note in the
  report's Warnings when the clock times rest on the forecast of the Earth's rotation (more than a year ahead).
- Math slides: Planets on the real limb (MB.6, MB.7), Transits (TR.1-TR.4), Lunar eclipses (LE.1, LE.2), Anywhere on
  Earth (ME.1), with their sources (Meeus, Espenak & Meeus, Danjon); the Moon's outputs and checks slides updated.
  VERIFICATION.md section 9.
- About box and the manual's introduction: PySyzygos is mainly an asteroid occultation prediction and verification tool,
  and also covers the other occultation-type events of the Solar System (planets and their moons, the Moon, eclipses,
  transits).
- User manual: lunar eclipses, anywhere on Earth and transits of the Sun, with figures (a transit's Track, a lunar
  eclipse's Shadow), pointers to the math slides and the literature.
- User manual, PyStarLight example: new screenshots of the analysis window (with its toolbar, the Stack button, the
  logarithmic levels with the G magnitude) and of the results (steps numbered D1, D2, R1, R2; the stars' pairing), the
  same scenes as PyStarLight's own manual, which the chapter now points to; the Report form step follows PyStarLight's
  second-star events.

## [1.9.1] "Beyond Horizons" - 2026-12-10

### Added
- User manual: a chapter on the Moon tab (stars, grazes, planets, solar eclipses, Baily's beads, keeping events,
  accuracy).
- Moon: Baily's beads of a total or annular solar eclipse at the site (`beads.py`; report button "Beads…", about 5-10 s;
  needs the lunar limb): the real C2 and C3 on the LOLA limb (Luxor 2027: totality 2.3 s shorter than on the smooth limb),
  simulated frames from 15 s before C2 to 15 s after C3, the limb with the Sun's edge, how long the beads last, and
  exposure times for the site's telescope (F. Espenak's guide).
- The brightest stars for asteroid occultations (`brightstars.py`, `pysyzygos bright`): Gaia lacks Aldebaran, Antares,
  Betelgeuse, Regulus, Spica and others. A small add-on for each release comes with the program (DR3 543 stars, DR4 279): those
  missing and those Gaia measured worse, with positions from the US Naval Observatory (UBAD, UBSC) and Hipparcos-2 and errors
  checked against DR4. Used by the search, the pick (older pre-screens: an extra step, about a minute) and new pre-screens;
  the Moon search takes its better positions too. (319) Leona and Betelgeuse 2023: found, 6.5 km from the 55 observed chords.
  A giant star's own size is marked. Setting `bright_stars`.
- Math slides: a section on the Moon (stars behind the smooth and the real limb, grazes, planets and the Sun as disks, the
  path of totality, the world map), 29 numbered formulas cited in the code.
- Moon: solar eclipses (`eclipse.py`; Moon tab "Solar eclipses", `pysyzygos moon --eclipses`): C1-C4, maximum, coverage,
  duration of totality or annularity at the site; a picture of the phases (totality in front of a real corona: 2024 Apr 8,
  photo by Percy Zahl); a map with coverage lines and the exactly
  computed path. Against NASA's path tables of five eclipses: center line 0.1-0.7 km (median), duration within 0.2 s.
  Setting `sun_radius_arcsec`. Smooth lunar limb: C2 and C3 can differ by a few seconds from the real ones.
- Moon: occultations of the planets and their larger moons (`moonbodies.py`; Moon tab "Planets and their moons",
  `pysyzygos moon --planets`), with a solver of its own: the target moves during the event and is a disk, so four
  contacts C1-C4 (or a partial event), on the smooth limb. Planets of magnitude -1.5 or brighter also by day (setting
  `moon_daylight_mag`). All 112 planet and moon rows of the RASC Handbook 2026 found at 18 stations, +1.6 s median.
  Previews with the disk at true size (its sunlit part, rings at the contacts, the planet's other bodies) and world
  visibility maps with a second line where the disk is fully hidden. No graze diagrams for them yet. Checkbox "Stars" (`--no-stars`): off = planets and moons only.
- Moon list: a ☆ in each row (report opened from the GUI) keeps the event: kept events stay in the list when a
  run starts a fresh one, until they are unstarred (★ -> ☆). Found again by a later run (same star and site,
  within 5 min), the new row takes over the star and the map/graze files made on request. Filter "only: ★ kept";
  record field `kept`; `pysyzygos moon --keep|--unkeep STAR_NAME UTC`; route `/api/moon/keep`. Separate from the
  asteroid favorites.

### Fixed
- Moon: weak Gaia stars were replaced by Hipparcos positions that are mostly worse today; now only where ours are better.
- Moon report: a Site column, and the graze diagram/map titles name their site: the same event at two sites (kept
  events of another site, runs added at another site) looked alike, and the graze map of the other site's row (its
  observer pin) seemed not to follow the new site. Map…, Graze… and ☆ now name the row's site (`--event-site`): before,
  they took the newest row of that star and time, which could be the other site's.
- Results database: connections opening a NEW database file at the same moment (the GUI's start: a background task
  and the page) could fail with "database is locked" while switching it to WAL mode (that step is not covered by
  SQLite's busy timeout); `db.connect` now retries it briefly. The test for it failed about one run in three.

### Added
- Moon: the real lunar limb (`limb.py`, `pysyzygos limb status|add|remove`, System tab "Lunar limb profile"): LRO
  LOLA heights (LDEM_64, 0.47 km grid, NASA PDS) with NAIF's DE440 lunar orientation (545 MB, one download into
  `moon/`). For each contact the limb at the event's libration (the highest terrain along the star's ray, +-6.5 deg
  across the limb); D and R are the crossings of that profile (`lunar.on_profile`), bracketed exactly between the
  contacts of the outer sphere (highest terrain, +10.9 km) and the inner one (lowest, -9.2 km); candidates use the
  outer sphere, so stars only a mountain covers are found too. Near the limits (inner sphere not reached) the event
  is marked **graze** in the report (D = first disappearance, R = last reappearance; planning: later). Used
  whenever installed (Moon tab checkbox "Exact limb (LOLA profile)", remembered; `pysyzygos moon --no-profile`:
  the smooth limb, faster for long windows); the report's header names the limb; records
  d_/r_limb_h_km, graze, crossings, limb_profile. Cost: ~28 ms per contact, a year at a site ~2.5 min.
- Moon contact previews (`moonpreview.py`): for every observable D and R a picture like the asteroid preview (the
  same 560 px field: 3 x the camera field, at least 10', x `moon_preview_scale`), centred on the contact: the
  Moon's limb (the LOLA profile or the smooth limb), its sunlit part to the terminator and the dark part in
  earthshine, the catalog stars (those behind the Moon left out), the star's track relative to the Moon with time
  marks, the camera frame, and a magnifier of the limb at true scale (40": the mountains and valleys at the contact,
  the track with ticks every few seconds). Report: "D" and "R" buttons in each Moon row. Written by `pysyzygos moon`
  into maps/ (`<stem>_<D|R>_<star>.svg`; ~0.25 s each); settings `moon_previews` (True), `moon_preview_scale` (1.0).
  Stars in the asteroid preview's photo style (BP-RP colours, core + halo, spikes on the brightest), including the
  Hipparcos stars Gaia lacks (colour from V-I: BP-RP ~ 1.2 (V-I)) and the occulted star itself.
- Moon visibility maps (`moonmap.py`): for each observable event of a star brighter than `moon_map_gmax` (6) a
  world map of where it is seen, in the report's Map dialog (the same Leaflet map and KML as the asteroid paths;
  Google Earth too): northern and southern limits (dotted where the Moon is below the horizon), D and R with the
  Moon on the horizon, the Sun on the horizon at D, the dark/bright limb boundary, D-time lines, and the areas where
  D and R, only D or only R are seen (filled). It opens zoomed to the visible areas ("Whole path", "Zoom to
  observer" as before). A lat/lon grid (`moon_map_grid_deg` 1) over the whole event in 1-min steps, contours by
  marching squares; ~5 s per map. Moon tab: "Maps for stars G ≤" (remembered; `pysyzygos moon --map-gmax`). Any
  other event's map on request: "Map…" in its row (report opened from the GUI) -> the GUI makes it (`/api/moon/map`
  -> `pysyzygos moon --map-event STAR_NAME D_UTC`: the map from the record, the record gets map_kml, the list is
  exported, the report rebuilt), the page reloads and opens it. The global start and end (the shadow cylinder touching the Earth's outline) are
  in the map's title and the record. The report's map now reads KML polygons (filled areas) too. Checked on Regulus,
  2026 Feb 3: the same band, limits and end curves as in-the-sky.org's map; global start 01:41:15 / end 05:49:41
  UT vs their 01:40 / 05:48 (they likely count refraction at the horizon, ~0.6 deg; ours: geometric).
- Moon grazes (`graze.py`): limit lines (`limit_point`, `limit_line`: where the star's ray just touches the smooth
  limb, on a meridian, WGS84 at a height) and the graze near the site (`analyse`): the limit line at sea level and
  at the site's height, the site's distance from it, and for observers at offsets across it (-4..+4 km, 0.1 km;
  wider to include the site) the exact sequence of disappearances and reappearances on the LOLA profile. The graze
  diagram (SVG: time across, offset up, the star hidden in black = the limb's mountains and valleys as seen across
  the line; the limit line, the outermost event, the site) and the lines as KML (report: "Graze map"). On request in
  the report: "Graze…" in rows near a limit (graze flag, or the star passing < 20 km inside the limb), via the GUI
  (`/api/moon/graze` -> `pysyzygos moon --graze-event STAR_NAME D_UTC`, ~20 s), then "Graze" (diagram) and "Graze
  map". Records: star_dir (the corrected direction), graze_svg, graze_kml, graze_dist_km, graze_side, graze_band.
  Checked against IOTA's 150 graze lines of 2026 (RASC Observer's Handbook, `nam26grz.txt`): with the smooth limb of
  1738.09 km (Occult's) our lines lie +13 m (median) from theirs, 136 m MAD, on 1,477 points (northern -56 m,
  southern +30 m), times +1.1 s; with LOLA's 1737.4 km they lie 0.64 km off: IOTA's graze lines use 1738.09 km.
- Grazes within the site's reach: Moon tab "Grazes within the site's reach" (remembered; `pysyzygos moon --grazes`,
  `--graze-reach KM` instead of the site's reach_km). The search then also takes stars whose ray passes within the
  reach of the limb (in the sky plane, at most the distance on the ground) and, where the star is not covered at the
  site, finds the nearest point of the limit line (`lunar.graze_near`: exact limit points on the site's meridian and
  at the perpendicular's foot, the site's height) and checks the Moon, the Sun and the limb there (`_graze_event`).
  Their rows join the Moon list (fresh or added, as the occultations): the time at the line, "graze dark/bright",
  distance and direction from the site ("48 km NW"), northern/southern limit, the nearest point, PA, CA; Map… and
  Graze… work for them (the diagram at that line). Records: graze_only, graze_line_dist_km/_bearing/_dir/_lat/_lon/
  _side; d_utc/r_utc empty. Cost: a 30-day search with 150 km reach 37 s instead of 35 s (9 grazes at Home Front).
- Checks of the profile: at 377 observed contacts of the Lunar Occultation Archive our limb heights equal Occult's
  to 14 m (MAD) after a constant 0.685 km (Occult measures them from 1738.09 km = 0.2725076 x 6378.14 km), and the
  observed stars sit 27 m (median, 19 m MAD) above our profile limb (829 m MAD with the smooth limb). Against the
  RASC Observer's Handbook 2026 (Halifax, Montreal, Toronto, all 117 events): ours - Handbook +0.3 s median, 1.7 s
  std (= the table's 0.1 min rounding), largest 3.4 s, all within 6 s (smooth limb: +1.2 s, 4.1 s, 17.4 s).

## [1.9.0] "Beyond Horizons" - 2026-12-07

Intermediate version (not released yet): Earth's Moon, first part (lunar occultations of stars; details
in MOON.md).

### Added
- Earth's Moon, first step (experimental): `pysyzygos moon --start D --days N` lists the lunar occultations of
  catalog stars at the site (`lunar.py`): disappearance and reappearance times, position angle, cusp angle (Occult's
  sign: + dark limb, - bright limb), bright or dark limb, Moon and Sun altitude, illumination (+ waxing, - waning),
  the limb's speed across the star and how far inside the limb the star passes. Totals only: the limb is a sphere of
  1737.4 km (no limb profile, no grazes yet). Limits `moon_gmax`, `moon_bright_gmax`, `moon_min_alt`,
  `moon_max_sun_alt` in `pysyzygos_config.py`. The observer is an object (position and local vertical over time), so
  observers off the Earth can follow later. Checked: the contacts sit on the limb to 0.0 m with SPICE (astrometric
  Moon and star); compared on apparent places (astropy, or SPICE with stellar aberration) the star is ~90 m outside,
  which is the aberration's stretch of angles (v/c over the Moon's radius), not an error.
- Hipparcos stars for the brightest stars (`hipparcos.py`, `pysyzygos hipparcos status|add|remove`): Aldebaran,
  Spica, Antares, Regulus and Pollux are not in Gaia DR3 at all, and many stars brighter than G ~ 5 are 2-parameter
  solutions there. One download from VizieR (Hipparcos-2 positions, motions, parallaxes + V, V-I and HD of the
  original catalog; 117,955 stars, 8 MB, fetched at the first Moon search) into `hipparcos/`. G from V and V-I by a
  polynomial fitted to 87,868 Hipparcos stars with a Gaia match (RMS 0.05 mag). The Moon search matches each
  Hipparcos star near the Moon's path to the Gaia stars (the catalog's HIP number, else within 2" and 1 mag): not in
  Gaia -> added as "HIP n"; matched to a Gaia star with weaker astrometry (2-parameter or high RUWE, by the position
  error at the date) -> Hipparcos' position and motion; else Gaia's, named "<Gaia id> = HIP n".
- **Moon** tab (after Planets & Moons; `gui_moon.py`): start date, days, star limits at the dark and the bright limb,
  "Start a fresh list", Run / Stop / Rebuild report / CSV; the choices are remembered. The Moon search saves its
  events as their own results list `moon` (`moon_log.csv` + `.runs.jsonl`; D and R as contacts) and the report has a
  Moon layout (`report --layout moon`, `moon_report.html`): star (Gaia id = HIP n, or HIP n; a badge when Hipparcos'
  astrometry is used), date, D and R (time, dark/bright limb, PA, CA; greyed when not observable with the limits),
  duration, star magnitude, Moon altitude, Sun, illumination; header with site, limits, the limb used and the run.
  `pysyzygos moon` saves by default (`--fresh`: a new list, `--no-save`: print only).
- System tab: **Hipparcos stars** (tick to download, untick to delete; status line).
- System tab: **Reference stations**: the 18 North American standard stations of IOTA's lunar occultation tables
  (RASC Observer's Handbook; Halifax ... Honolulu, positions to 0.1 deg as published, height 0) as optional sites
  "IOTA <station>" (`refsites.py`, `data/reference_stations.json`): tick to add them to sites.py, untick to remove
  exactly these again (marked with the site key `reference`; a user's own site of the same name is left alone).
- Lunar predictions use the mean height of the observed limb: 1.42 km above the 1737.4 km sphere (`MEAN_LIMB_KM`),
  until the limb profile. Measured with the new check against the Lunar Occultation Archive (Herald & Gault, IOTA;
  VizieR VI/132C; `docs/verification/lunar_archive_check.py`): 377 video timings 2016-2021 on Gaia EDR3 stars. Our
  star heights above the limb agree with the archive's reductions (Occult's O-C + LOLA limb height) to 12 m (MAD,
  ~0.006"; about 25 ms) after a constant 0.771 km (the reference radius of Occult's limb heights), with no trend with
  position angle or Moon altitude. The observed limb lies 1.45 km (median) above the sphere, spread 1.31 km: with the
  bare sphere the predicted times were ~2-3 s off; now the spread (~2 s, 1 sigma) remains until the profile.
- Moon predictions checked against IOTA's published predictions (RASC Observer's Handbook 2026, D. Dunham and D.
  Herald with Occult4; the tables of all 18 North American standard stations, every star event of the year): all
  593 found, same stars, phases and limbs, cusp angles within 1 deg; times ours minus Handbook +1.6 s median, MAD
  2.3 s, 4.3 s spread (the Handbook rounds to 0.1 min, +-3 s), 496 within 6 s; the largest, 26 s, near a cusp
  (CA 8 deg) and during the total lunar eclipse of Mar 3.

### Fixed
- Moon search: only one occultation per star and window was found (each star's closest grid point of the whole
  window); the Moon passes a star again every ~27 days, so a 30-day window could lose one and a year lost most (the
  Pleiades ~13 times). Now every pass is a candidate (`lunar.approach`, k-d tree on the Moon's track). The Hipparcos
  stars near the path were picked from ~400 thinned track points (a year: one per ~22 h) and missed bright stars on
  long windows; now every track point (`hipparcos.near_path`, k-d tree). Found by the check against the RASC
  Observer's Handbook 2026 (below).
- The GUI did not open ("Server error", ValueError: could not convert string to float: '') when the saved pick had
  an event on a high-RUWE star without a RUWE value (DR4 stars without one are of that kind): `gaia_local.star_flag`
  now takes an empty RUWE as unknown ("RUWE >= 1.4").

### Changed
- Observation report from PyStarLight: the second star's events go into "More events" as d / r (PyStarLight's star
  labels), the main star's as D / R.

## [1.8.5] "Beyond Horizons" - 2026-12-06

### Fixed
- Results lists with the same event at several sites (Automation, searches at several sites): the ☆ button starred
  the event of the LAST site searched, whatever row it was clicked in (the favorite got that site's chance, distance,
  duration and map), and the same event could not be starred for a second site. Now the button sends its row's site
  (`db.find_event_run(..., site=)`), and every site gets its own favorite (key `<event>_at-<site>` for the second
  and later ones) with its own weather forecast, status and memo.
- Map files (KML, preview, globe) of the same event at several sites overwrote each other (the last site's files
  showed in every row). They are now named `<target>_<YYYYMMDDTHHMM>_at-<site>.*` (`report.map_stem`), and
  `report.find_kml(..., site=)` takes the row's own files (else ones from older runs without a site, never another
  site's).

### Added
- A new favorite's memo names the other sites of its list that have the event, highest chance first: "also at:
  Site 3 85 %, Site 4 1 %" (`db.other_sites`, `favorites.also_text`). Only when the memo is empty. An unchanged
  automatic memo does not count as an edit, so removing the favorite with ☆ does not ask first.
- Results: a **Site** column, as in the Favorites, when the list holds several sites. The site filter works on it
  as before. CSV download of Results: column "Site" (template `csv_exports.py`; a user's own `results` list keeps its
  columns).

## [1.8.4] "Beyond Horizons" - 2026-12-05

### Added
- Planets & Moons tab: **At the site / Anywhere on Earth**, as in the Search tab: every event of the ticked bodies
  whose shadow touches the Earth, D and R at the event's center-line point; own results list `bodies_earth`
  (`bodies_earth_log.csv`, `bodies_earth_report.html`), the switch shows that list's report (remembered). Checked on
  an announced event: Leda occults a G 13.1 star on 2027-02-02 at 04:13:47 UT (announced 04:00-04:19 UT).
- Gaia DR4: events on probable duplicate detections are marked "twin?" (`starcat_dr4.twin_of`): DR4 lists some
  companions of bright stars twice, a plausible entry and, 0.3-0.5" away, one with a RUWE of 300-400 and impossible
  astrometry. Kept (the companion is real) and marked; the hover names the partner. Record field `star_twin`, results
  column `twin`, filter-bar flag "DR4 twin?", CSV star magnitude " twin?".

### Changed
- Position uncertainty of high-RUWE stars: with DR4's own proper-motion errors, position and motion over the years
  scaled by sqrt(RUWE) (was: position error per year x RUWE); every high-RUWE star at most 1" (`RUWE_SIGMA_CAP_MAS`).
  A search found DR4 stars with RUWE 334-420 at +-43,000-58,000 km 1 sigma; now at most ~1,600 km, and a real
  RUWE-77 star 208 km instead of 2,360 km.
- Event previews draw at most the 50,000 brightest stars (`preview.MAX_STARS`; the header line names the cut). A
  test with `preview_field_factor = 30` (a 26-degree field) put 3 million stars into each preview: 55-95 s per hit
  and SVG files that crashed the browser; now 1.5 s and 3.4 MB.

### Fixed
- Previews of point-like moons (disk < 1", no other body of the system within 15', e.g. Leda): the camera-based field
  and the magnifier, as for asteroids. The planet zoom left a 2' field with no star but the occulted one. Body
  previews give durations under 2 min in seconds (was "0.0 min").
- Sizes of Jupiter's and Saturn's irregular moons: the measured NEOWISE diameters (Grav et al. 2015,
  `data/moon_sizes.json`) before NAIF's planet constants, whose values are older estimates (Leda: 10 km diameter
  instead of 21.5 +- 1.7 km; durations were half of OWC's). 13 moons; Albiorix and Siarnaq can now be searched. Found
  comparing the Leda event of 2027-02-02 with OWC: 1.135 s vs OWC's 1.16 s now.

## [1.8.3] "Beyond Horizons" - 2026-12-04

### Fixed
- The GUI failed on every page with `TypeError: get_logger() takes 1 positional argument` in installs made on
  2026-12-04: opentelemetry-api 1.46.0 (released that day, pulled in by NiceGUI's FastAPI) changed `get_logger`.
  That version is now excluded (`opentelemetry-api!=1.46.0`); 1.46.1 fixed it upstream a few hours later. Affected
  installs: run Update (Windows: Start menu → PySyzygos → Update, or the setup again; else `uv tool upgrade
  pysyzygos` / `pip install -U pysyzygos`).

## [1.8.2] "Beyond Horizons" - 2026-12-03

A release for Gaia DR4 (published by ESA on 2026-12-02), still EXPERIMENTAL: a ready-made Gaia DR4 G 16 catalog
on the project's mirror (download it in the System tab), DR4 catalogs with star names, event previews drawn after
ESA's DR4 star-field renderings, and re-running the found events with another catalog or at a nearby site. In a
first comparison DR4 agrees with DR3 to 0.6 mas for ordinary stars and moves the predictions of stars DR3 measured
poorly (binaries, high RUWE, two-parameter solutions) by up to tens of kilometers. 1.8.1 (DR4 catalog builds,
per-catalog epoch, the DR3-id dependencies) is part of it.

### Added
- Results tab: "Copy targets" (the asteroid numbers of the events the table shows, its filter, each once, to the
  clipboard) and "Search these targets" (into the Search tab's target list, saved-pick switch off, tab opened): e.g.
  to run the same events again with another star catalog (DR3 or DR4).
- Event previews look like a telescope image, after ESA's Gaia DR4 star-field renderings (ESA/Gaia/DPAC, GaiaStars
  renderer): each star colored by its Gaia BP-RP (blue-white to orange; reddened stars warm), drawn as a Moffat
  core with a faint halo, thin diffraction spikes on the field's brightest stars; the magnifier likewise; the
  color in the hover text. Works with DR3 and DR4 catalogs that have the extras part (else neutral white). Config
  `preview_style` "photo" (default) or "classic" (the white dots before).
- Ready-made Gaia DR4 G 16 catalog on the project's mirror (3.9 GB in four parts): System tab, "Check online"
  under Ready-made catalogs lists it, Download installs it in the background; `pysyzygos catalog fetch --release dr4
  --dir gaia_dr4_g16 --groups quality,xref`. The mirror's `catalogs.json` (written by `catalog publish`) is read;
  each archive's size and `.sha256` on the mirror must match the list (it can arrive before the archives), then
  SHA-256 check and unpack as for the DR3 downloads.
- Star names (UCAC4 / Tycho-2 / HIP) for DR4 catalogs, without coordinate matching: ESA's `dr3_neighbourhood` table
  (its probable matches; 3 columns, ~16 GB fetched) gives each DR4 star its DR3 id, and the xref part of a DR3
  catalog with names (G limit at least the DR4 one's) gives the names. A step of the DR4 build ("star names" ticked)
  and `pysyzygos catalog xref --dir <dr4 catalog> [--dr3 <dr3 catalog>]`; resumable (checkpoint).
- `pysyzygos catalog publish --dir <catalog> [--synced <mirror folder>]`: a finished catalog to the mirror through
  its Nextcloud-synced folder (default: the parent of the pre-screen manager's share folder). Packs each part
  (`<stem>_<part>.tar.xz` + `.sha256`, DR4 stems `gaia_dr4_g16_v1`) locally, moves them in under hidden names (the sync
  client skips those), writes `catalog_<release>_<date>/catalog_release.json` and the mirror's `catalogs.json`.
  Refuses partial-sky test builds and a DR4 build without its NSS step; never replaces a published build in place.
- User manual: "Re-using the events" (Results chapter: a nearby site, another catalog, other uses, the reach
  needed for a second site), the new preview look, and new screenshots of the preview (Didymos with a Gaia DR4
  catalog), the Results filter bar and the Search tab; README likewise.

### Fixed
- Search tab: "Start a fresh results list" is remembered (gui_state). A page rebuilt after a long disconnect (a long
  search with a stalled or swapped-out browser) came back with it ticked, so the next search replaced the list.
  Likewise the Automation tab's checkbox.
- Results added to a list with another catalog (DR3 then DR4, "Start a fresh results list" off) were in the
  database but the report showed one row per event: its rerun merge (same asteroid, star id, site and time) took
  the DR4 row for a rerun of the DR3 one (most DR4 stars keep their DR3 id). The Gaia release is now part of that
  rule: both rows show, DR4 ones with a blue "DR4" mark after the magnitude (also in the CSV export).
- The GUI stays responsive while a pick or search runs (tabs could not be switched until it ended): the log boxes
  are a light `FastLog` (one text block, lines appended in batches 4 times a second, trimmed in the browser) instead
  of NiceGUI's ui.log, which made a page element per line and re-sent its 3,000 children on every new line.
- A finished search switches to the Results tab only when you are still on the Search tab; on another tab a notice
  says it is done (before, it pulled you to Results from wherever you were).
- GUI build fixes: a stopped build (an ended process not yet collected) no longer blocks the next build; the build
  form remembers its release, G limit and downloads; an unfinished DR4 build's folder is offered again instead of a
  new `_v2` one; the DR4 NSS step ~4000x faster (binary search instead of np.isin per file).

## [1.8.1] "Beyond Horizons" - 2026-12-02

### Added
- GUI About box: a link to the user manual (PDF of the latest release).
- The event preview's header and the favorites' "Data sources" line name the catalog's Gaia release (DR4 stars
  were shown as "Gaia DR3 <id>" there).
- Gaia DR4 star catalogs, EXPERIMENTAL (DR4 released 2026-12-02): `pysyzygos catalog build --release dr4` and the
  System tab's catalog build (Release "Gaia DR4 (experimental)", with a note). ESA's DR4 files are Parquet: only the
  needed columns are fetched by range requests (~31 % of 581 GB for the whole sky; the new optional extra `dr4` =
  pyarrow), filtered by G batch by batch. ESA's known issue (~3.5 M binary-star sources without proper motion in
  gaia_source) is filled from its NSS tables. DR4 kinds: no RUWE (binary and source-environment solutions) counts
  as normal, `unreliable_astrometry` as high RUWE. `--max-files N` builds a partial sky for tests. Left out for DR4
  for now: UCAC proper motions of 2-parameter stars, star names (UCAC4/Tycho-2/HIP), the radial-velocity table,
  the Gaia archive check, Occult/OWC star-id matches.
- Each catalog carries its Gaia release and reference epoch (catalog.json `release`, `ref_epoch`); opening one sets
  them for every propagation (`corridor.set_catalog`: pick, pre-screens, search, previews, proper-motion check,
  path check). The EDR3 bright-star proper-motion bias and the DR3 radial-velocity table apply to DR3 catalogs only.
  Records get `star_release` and `star_epoch` (end); the report names DR4 stars "Gaia DR4 <id>" (no DR3 VizieR
  link); the run summary names the catalog; a DR4 catalog adds an orange run warning; the header's catalog list
  marks it "DR4 experimental" (and "part of the sky").
- DR4 catalogs use their own radial velocities (extras part) for the perspective acceleration of fast nearby stars
  (DR3: the table of DR3 ids, `data/gaia_dr3_rv_fast.npy`). Observation reports of a DR4 event leave the Gaia DR3
  field empty (Tangra JSON has no "Gaia DR4"), so the report's check asks for the star. README and manual: section
  "Gaia DR4 catalogs (experimental)" with what needs Gaia DR3 ids.
- Catalog builds keep at most workers + 1 files in flight and start no new file while little memory is available
  (`starcat.throttled`, `low_memory`); DR4 builds size their workers from the free memory (a first test build let
  systemd-oomd kill Firefox).
- User manual, chapter 10: a worked example for Step 1, a PyStarLight session on (709) Fringilla 2025-01-16
  (open, star field from the recording, Auto ap, Run, light curve, diffraction fit of the double star, Send) with
  five screenshots (`docs/manual/figures/psl_*.jpg`), and "The example, continued" through Steps 2-4.

## [1.8.0] "Beyond Horizons" - 2026-12-01

Highlights: the Automation tab (pick and search for several sites in one job), the Observation Manager's
IOTA Hub link (Tangra JSON reports, drafts, "Check prediction"), the user manual, optional Numba speed-ups
of the pick, and 400 pick targets by default.

### Added
- **Results: filter by site.** A results list can hold several sites (Automation, searches at several sites): the
  filter bar's **site** select (all, or one site with its number of events; listed from the events shown), also in
  saved filter sets and as `site = '...'` in the SQL filter. Each event's site comes from its run (`site_name`,
  added by the CSV export, also for older events); **Rebuild report** writes the CSV fresh from the database first.
- **Favorites: memos.** The favorite's note is now its memo: a memo icon 🗒 next to the status when it has one, the
  memo in a bubble when hovering the status cell; **Set memo** beside **Set status** writes one memo (several lines)
  for all selected favorites, empty removes it (`/api/favorites/update?note=`). The panel's field is named Memo.
- **Automation tab** (search GUI): one job that runs, for every site ticked **Use for automation** (Site tab;
  sites.py key `automation`), a pick with the Pick tab's settings and then a search with that pick's targets and the
  Search tab's settings, one site after the other, all added to the current results list (option: start a fresh list
  first); each site's own star limit; the report at the end. A queue table shows each site's status, pick events,
  targets, search hits and time, with a progress bar and "Site n of m: <site> — pick/search · k site(s) to go";
  Stop ends the current step and the queue (`gui_automation.py`).
- **Observation reports as Tangra JSON reports** (format version 1, H. Pavlov's spec, accepted by IOTA Hub):
  `tangra_report.py` checks a report against the spec (required members, closed lists, event times and errors),
  completes the members a sender left empty from the matching favorite, its site and the observer's settings (with
  the origin of every value; never overwriting the sender's), and stores pushed reports. The Observation Manager
  takes them at `POST /api/obs/v1/report` (multipart: report, lightcurve, log, attachments), for PyStarLight and any
  other program (docs/observation_interface.md 2c).
- **Observation Manager: System tab.** "Report defaults": the report fields that neither the recording, the
  analysis nor the prediction gives (observers, e-mail, station, nearest city, datum, telescope, camera, method,
  exposure, conditions, ...) and the IOTA region; filled into a report where its field is empty (opening an event,
  a PyStarLight analysis or a pushed report), marked "from your defaults". "IOTA Hub": the API key (masked, Save,
  Remove, Test). The report form marks with ◆ the fields that go into the Tangra JSON report (hover: where).
- **Report form: IOTA Hub and Tangra JSON** (Observation Manager). **Tangra JSON (.json)** downloads the report as a
  Tangra JSON report (`tangra_report.from_fields`: the form's fields as the spec's words; a `<movie>.report.json`
  PyStarLight wrote beside its analysis wins where it has values; completed from the favorite and the defaults;
  what is still missing is shown). **IOTA Hub draft** uploads it with the light curve and the log found beside the
  analysis as a draft (asks first; refuses while required members are missing) and shows the Hub's checks, with
  Refresh, Open on iota-hub.com, Submit to IOTA Hub (asks again) and Delete draft. The Status tab is gone.
- **Report form: "Check prediction"** (Observation Manager). Searches the reported event again at the report's
  station with today's orbit (the same search as the archive check, `obscheck.search_at`) and compares: observed
  D/R and duration, the mid-time minus the predicted closest approach (s and km along the track), the duration
  against the predicted chord, the distance from the center line the observed chord implies (either side) against
  the predicted one in km and path sigmas, a miss against the prediction, and how far the prediction moved since
  the favorite's, shown as one table (predicted | observed | observed − predicted | the favorite's prediction).
  The form's empty prediction fields are filled from it (marked: from the prediction). Map, preview and globe of this prediction and check.json are kept in
  observations/checks/<event>/ (`obscheck.check_report`, `compare_report`; tests/test_check_report.py).
- **IOTA Hub client** (`iotahub.py`, standard library): read events and observations, check for duplicates, create
  a draft from a report's files (S3 upload, finalize) and submit it; the API key in the user's settings folder
  (`iota_hub.json`, mode 600). Not in the GUI yet.
- **User manual** (`docs/manual/`, LaTeX with IBM Plex fonts; `make` there builds `pysyzygos_manual.pdf`): the
  workflow from the site setup to a first search, then every tab's options and filters in working order (site and
  horizon, pick with groups, ranking and pre-screens, search, results filters and SQL, event review with map,
  preview, globe and pointing tools, favorites, shadow paths and their export), and a command-line and settings
  reference. It recommends 300-500 pick targets instead of the default 40 (measured: the 40 brightest-star events
  missed most of the events near the site).
- **"Build the sigma table" next to the orange "no sigma table" warning** (Pick and Search tabs): one click starts
  the same job as the System tab's "Path uncertainties" (JPL Horizons, about 1 hour, shown in the log; Stop keeps
  what it has); when it is done, a message says to run the pick again. Shown only while the table is missing and
  the pick carries that warning (`gui_common.sigma_needed`, tests/test_sigma_needed.py).

- **Whole-Earth pre-screens kept in slices locally** (`prescreen split FILE --local`, Pick tab button "Keep in
  slices"): `prescreen/<name>.slices/` is a pre-screen of its own; a pick reads only the slices up to its star limit
  and H (a 20-day pick at G 15 on the 70-day file: 0.52 instead of 2.64 GB). The GUI then offers to delete the
  merged file. When several pre-screens fit, "auto" now prefers, at equal build and window, the one with the fewest
  bytes to read (a sliced or smaller downloaded copy before the full file).
- **Busy Stop buttons**: while a job runs, its Stop button (Pick, Search, Planets & Moons; the Favorites tab's for
  its own tasks) shows moving red stripes, so a long step without new log lines does not look stalled (still stripes
  without motion when the system asks for reduced motion).
- **Progress during the pick's site test** on a whole-Earth pre-screen (reading, index test, site geometry, every few
  seconds) and a warning when free memory is short for the window: a big pick no longer looks hung.

- **Optional compiled site test (Numba)**: `pip install "pysyzygos[fast]"` / `uv sync --extra fast`. The pick's site
  test on a whole-Earth pre-screen runs ~12x faster (20-day pick on the 70-day file: 46 s -> 3.7 s, 9 s on the first
  run while it compiles). The NumPy functions stay the reference and the fallback; the Numba ones
  (`fastkernels.py`, `_nbkernels.py`) give identical results (tests on 72,000 random events at six sites; the real
  pick: the same 2,512 asteroids). Config `numba` / env `PYSYZYGOS_NUMBA`: `auto`, `off`, `verify` (both, NumPy's
  result, any difference becomes a run warning). The GUI's Update keeps the extra. Intel Macs: left out (no current
  Numba wheels), NumPy as before.
  Also the screens' candidate scan (`corridor.find_candidates`, used by the pick's screen and pre-screen builds; the
  search's own scan is unchanged): identical candidates (29,296 in the tests; 600 real asteroids in verify mode, the
  same 157 events), the pick's screen step ~2.2x faster (15.0 -> 6.7 s for 600 asteroids). Worker processes get one
  Numba thread each (`NUMBA_NUM_THREADS`, like BLAS) and the parent's mode.

### Changed
- **Pick: 400 targets by default** (GUI "Targets (top)", `pick --top`; was 40). The 40 events with the brightest
  stars missed most events near the site: in a 20-day pick (998 events) only 2 of the 22 events whose center line
  passed within 15 km were among the top 40 (bright-star events are kept from far away). A search costs ~0.1-1 s
  per target, so 400 is cheap; the Results filters do the choosing with exact numbers.

### Fixed
- **The same event at two sites showed only once** in Results: the report's duplicate check (reruns) now compares
  the site too.
- **GUI "reset" to the Site tab after a long run** (reported for searches of 500+ targets; reproduced here at the
  end of a 938-target search with the swap full): a browser stalled longer than the reconnect window (60 s) got a
  new page, which opens on Site. Now both GUIs wait 5 minutes (`reconnect_timeout=300`; the Observation Manager had
  NiceGUI's 3 s), and a rebuilt page opens on the tab shown last (gui_state `last_tab`). The server process itself
  never restarted.
- **Favorites panel: the horizon photo of the right site.** Sites at the same position (e.g. a summer and a fall
  variant of one site, each with its own photo and horizon) showed the first site's photo; the panel now takes the
  site named like the favorite's site, and the position only as a fallback.
- **A pick on the 70-day whole-Earth pre-screen could make the machine swap and freeze the GUI** (Stop and Quit did
  not react; 2026-11-28, all asteroid groups, G 15). Reading the window took ~6.9 GB: `np.searchsorted` on the
  memory-mapped file's time column copied the whole column and so read every page of the 6.4 GB file, and the
  window was then gone through several times. It now finds the window by bisection (~27 rows read) and reads it once
  in chunks of 2 M rows with plain reads: ~1.1 GB, same result, a little faster.
- **Report map legend: binary systems' lines were missing.** The legend under the shadow path map was fixed text
  (center line, limits, 1σ, 3σ); it is now built from the lines each event's map draws, in their own color and
  dash: for a binary (Didymos, Patroclus, ...) the hit's body and each other body by name ("(65803) Didymos center
  line", "Dimorphos (Didymos I) limits"), plus the site-height line, satellite zone and proper-motion lines when shown.
- **Windows setup update failed right after a new PyPI version** ("no version of pysyzygos==1.7.1"): uv used its
  cached PyPI listing from the last install; the setup now refreshes it for pysyzygos (`--refresh-package`).
- **Windows setup: a failed update left PySyzygos closed** (the System tab's Update ends it first); the setup now
  starts the installed version again when the update fails.
- **Catalog download: no progress while unpacking.** Progress was reported only between the archive's files, and
  the core's files are GBs each: on a slow PC the log and the System tab stood at "unpacking ..." for minutes. The
  files are now unpacked in 16 MB pieces with progress (GB, MB/s, ETA) every 10 s. tests/test_unpack_archive.py.
- **System tab on Windows: the catalog job's Log and progress line were empty.** The log's Windows line ends
  (`\r\n`) met the handling of rewritten progress lines (text after the last `\r`), which kept nothing of each line.
  tests/test_log_tail.py.
- **"Catalog ... is incomplete" after a download in the running GUI:** the list of complete catalogs was made when
  the page opened, so Pick and Search refused a catalog downloaded or built since, until a restart. They now check
  the data folder again before refusing, and a finished download or build updates the list.

## [1.7.1] "Beyond Horizons" - 2026-11-27

### Fixed
- **System tab without a star catalog:** the catalog section stopped at "No catalog: pysyzygos setup", so the
  ready-made download (Zenodo, mirror) and the build were not shown, just when a new install needs them. They show
  now, with a hint; the first catalog downloaded or built is selected in the header at once.
- **Windows setup (`PySyzygos-Setup.cmd`):**
  - a data folder without a complete star catalog no longer counts as set up: the data setup runs (it resumes and
    asks only for what is missing), and the closing message says how to get the catalog if it is still missing;
  - the data setup runs attached to the setup's window: before, PowerShell held back its output, so its questions
    would not have shown;
  - PySyzygos opens after the first install even without a catalog (the System tab downloads one).

## [1.7.0] "Beyond Horizons" - 2026-11-27

### Added
- **Windows setup file `PySyzygos-Setup.cmd`** (double-click, for the user, no administrator rights): a private
  uv and Python, PySyzygos from PyPI, Start menu folder (PySyzygos, Observation Manager, Data setup, command prompt,
  Data folder, Check installation, Update, Uninstall) and a desktop icon; the first time it runs `pysyzygos setup`
  in its window and then opens PySyzygos. Update: Start menu or the file again; uninstall keeps the data folder.
  Built by `scripts/build_windows_setup.py` from `windows/setup.ps1`; `.github/workflows/windows-setup.yml` tests it
  on Windows and attaches it to each published release (README link `releases/latest/download/PySyzygos-Setup.cmd`).
  Tested on Windows Server 2025 (install, web page, update with restart, uninstall).
- **System tab Update on a Windows setup install** (`selfupdate.windows_setup`): opens the setup's update window,
  which ends PySyzygos, installs the new version and starts it again (its uv is private, and Windows cannot replace
  the files of a running program).
- **Shared pre-screens in slices, downloaded on demand.** A 70-day whole-Earth pre-screen is ~9 GB (7 GB packed). It
  is now also published in disjoint slices by star magnitude (G up to 13, 13-14, 14-15, 15-16) and asteroid H (below
  17, 17 and above), each sorted by time, with a day table and SHA-256 per block (`prescreen split`, mirror list
  `prescreen_slices.json`; the old list is unchanged for older versions). `prescreen fetch --start --days --gmax
  --hmax` downloads only the slices up to your limits and only the days of your window (byte ranges, resumable) and
  merges them into one ordinary local pre-screen. Checked on a real 40-day file: the merged file equals filtering the
  original exactly (4.6 M events), 0.62 of 2.3 GB downloaded. The pre-screen manager publishes slices (setting
  `publish_mode` both / slices / archive; key `p` asks which), lists both forms, and withdraws both. GUI Pick tab,
  **Pre-screens → Download shared**: sliced pre-screens are offered with the pick's window, star G limit and H filled
  in (editable) and the download size shown live; the whole packed files are listed below.
- **Site tab: choose the star altitude limit** ("Star altitude limit" next to Min.): *user horizon* (default once a
  horizon is loaded: the horizon line replaces the minimum altitude, as since 1.6.0) or *fixed min.* (the minimum
  altitude applies and the horizon only marks events ⛰). Saved per site (`sites.py` `alt_limit = "fixed"`). It applies
  to the site's own pick and search only; pre-screens stay cut at the geometric horizon.
- **Pre-screen manager for a build server** (`pysyzygos prescreen manage`): a terminal screen (curses, works over
  ssh) for whole-Earth pre-screens: local files, running and stopped builds with progress, the mirror's list (the
  mirror's folder synced to the machine, `--share DIR`), and the next maintenance step. Keys start a build, resume,
  stop, publish, delete or withdraw, merge the sync client's conflict copies of `prescreens.json`, show a log, edit
  the settings. `--auto` does one step without the screen (for cron or a systemd timer): publish a finished build,
  delete and withdraw pre-screens whose window is over or that a newer build covers (the newest is kept), and start
  the next build when fewer than 21 days ahead are covered, but not when memory, swap or disk are short. New:
  `prescreen publish --synced` (the share folder is the mirror's own folder) and `prescreen.withdraw`.
- **Search with local data only** (Search tab checkbox "Local data only (no network)", config `local_only`, env
  `PYSYZYGOS_LOCAL_ONLY=1`): no look-up at all, not even a try. The run refuses every internet connection from the
  start (curl too), so orbits, sizes and the rest come from the caches and the offline copies at once, without
  waiting for timeouts. Also skipped: the Gaia online check, VizieR (WDS/VSX from the local copies only; the
  proper-motion check marked "pm ?"), the leap-second and Earth orientation refresh, and astropy's IERS download.
  The Warnings line says so. Checked on a 40-target, 20-day search with network present: no connection attempted,
  the same 10 events as online, chances within 0.3 %.

### Fixed
- **Pre-screen manager on Windows:** its alive check used `os.kill(pid, 0)` where there is no `/proc`; on Windows that
  ends the process, so looking at a running build stopped it. Windows now asks `tasklist`. Jobs start without
  `/bin/sh` (a Python wrapper writes the exit-code line), Stop uses `taskkill`, and `reap()` no longer fails there
  (no `os.WNOHANG`).
- **A pick with a large regional pre-screen looked hung** (reported from a 300 km pre-screen of 8.7 M events,
  1.1 GB): the lookup of the pre-screen's asteroids in the window went through the time index, which reads the rows
  in random order (37 s with the file in memory, many minutes from a disk, with no output meanwhile). It now reads
  the table straight through (4.6 s in the same test), in blocks with percent and ETA every few seconds on slow
  drives.
- **Pick without a sigma table:** the warning that NEOs, Mars-crossers, Trojans, Centaurs and TNOs get the fixed
  allowance (thousands of km) is now printed in the pick's log too, not only kept in the pick's header.
- **Path uncertainties without JPL Horizons** (outage, offline, local only): from the cached Horizons answer of the
  same asteroid nearest in date (within 30 days, scaled to the distance), else the sigma table, else the default.
  Before, every such hit got the default (10 km 3-sigma), which changed its chance and reach. Each hit's Horizons
  answer is now cached too, so a rerun without network gets the same values.
- **Gaia archive down:** the search asks the archive's availability first (one small request, 15 s). When it is
  down (2026-11-25: "Archive down for maintenance"), the online double check is skipped at once with that reason in
  the run's Warnings line. Before, astroquery printed the archive's whole maintenance page (~240 KB of HTML) into the
  run log and the check failed with "1:0: syntax error". The same check guards the favorites' star error ellipses,
  the old windows mode and the catalog's Tycho/Hipparcos cross-match.

## [1.6.0] "Beyond Horizons" - 2026-11-25

First release on PyPI (`uv tool install pysyzygos`, `pipx install pysyzygos`).

### Changed
- **A site's horizon replaces its minimum star altitude.** With a horizon (UserHorizon.txt or from a 360° photo) the
  pick and the search keep an event when the star is above the horizon line at its azimuth, whatever Min. star
  altitude says (before: both applied, so a 10° star under a 5° horizon was still dropped by a 20° minimum, and stars
  behind the horizon were only marked). Config `horizon_limit = False` restores the old behavior. Pre-screens stay
  cut at the geometric horizon only (star above 0°, Sun below 0°); building or publishing a whole-Earth (shareable)
  pre-screen with other limits is refused. The pick's targets.py header names the altitude limit used; the report's Limits line says "star above
  the site's horizon". The Site tab's "leave out events behind it" box is gone (no longer needed).
- **Site tab: "Lower of photo and points".** With a photo and horizon points (e.g. a loaded UserHorizon.txt), the
  horizon becomes the lower of the two per degree of azimuth: clouds on a hill that the photo's sky detection took
  for ground are cut off.
- **Site tab: the horizon margin can be negative.** -3° keeps stars up to 3° behind the horizon line (marked ⛰
  yellow), for a rough horizon; a positive margin marks stars closer than it, as before. Margin 0 is now kept as 0
  (it used to fall back to 15°).
- **The pick uses no atmospheric extinction.** It had made low stars count as fainter in the brightness test; the
  pick (like the pre-screens) now keeps them, and the search records the extinction per event as before (it never
  left events out for it). `pick --extinction` is accepted and ignored.
- **Pick tab: Main belt unticked at first.** A first start of the GUI screens all groups but the main belt (Jupiter
  Trojans, NEOs, Mars-crossers, TNOs, the rest: ~15,000 asteroids, seconds); tick **Main belt** for a full pick.
  A choice made before is kept. The command-line `pysyzygos pick` still screens all groups without `--groups`.
- **Search tab: the saved pick's targets are shown in the Targets box.** With "Targets from the saved pick of this
  site" on, the box lists that pick's asteroid numbers (read only, can be copied). A pick belongs to its site; to
  search the same targets at another site, switch it off: the list stays and can be edited, and changing the site
  keeps it.
- **Site tab: the event limits grouped and highlighted.** Min. star altitude, max. Sun altitude, min. duration,
  reach and reach from the n-σ limit sit together in a light amber box ("Event limits: check these first") below the
  equipment, with the faintest star the equipment reaches ("Stars searched to G ..."): the settings that decide
  whether an event is kept, at a glance.

### Fixed
- **The site's minimum duration (`min_dur_s`) applies to the search again.** Since 1.5.1 the pick and the
  pre-screens keep any short dip (on purpose), but no step applied the limit any more, although the Site tab and the
  report header ("duration ≥ 0.4 s") named it. The search now leaves out events whose nominal central duration
  (the "Max dur" shown) is shorter; the pick and the pre-screens still keep them, so lowering the limit needs no new
  pick. Found with a 0.27 s event kept at a site with 0.4 s.

## [1.5.5] "Beyond Horizons" - 2026-11-21

### Added
- **Double and variable stars at each result's star**: the Washington Double Star Catalog (WDS) and the AAVSO
  Variable Star Index (VSX), looked up after every search (System tab checkbox; config `star_info` auto | local |
  online | off). Badges after the star's magnitude ("WDS 1.2″", "var 0.8"; the catalog lines on hover), filter-bar
  flags "WDS pair" / "variable star", SQL columns wds, wds_sep, wds_dmag, var, var_type, var_amp; record fields at
  the end. Online: one VizieR request per event star (~0.1-0.4 s, 3 at a time; at most 500 per search). Optional
  local copies (System tab, `pysyzygos star-info add wds vsx`): GSU's current WDS (12 MB) and the VSX variables
  brighter than mag 17 (6.0 M of 10.3 M, 0.29 GB; a 2.2 GB download, ~2 min), < 1 ms per star, offline.
  Reference only: the predictions do not use them.
- **Ready for PyPI** (`pip install pysyzygos`, from the 1.6.0 release on): a short PyPI page (`PYPI_README.md`,
  absolute links, pointing to the full README), project links, the license as an SPDX expression
  (`GPL-3.0-or-later`), and a GitHub workflow that publishes each x.y.0 release (with its Zenodo DOI) to PyPI.
  The developer version stays the git clone.

### Changed
- **Updates for every way of installing**: the System tab and `pysyzygos update` recognize a git clone (pull, as
  before), a PyPI install (the newest release there and its changelog; the update runs `uv tool upgrade`,
  `pipx upgrade` or `pip install -U`, whichever made the install) and a folder without git (a ZIP: the release
  link, and how to switch to git or PyPI). Before, a PyPI install would have been taken for a ZIP.
- **Python 3.11 or newer** (tested 3.11 to 3.14); 3.10 reached its end of life in October 2026.

### Fixed
- **Exports on Python 3.11**: an f-string form that only Python 3.12 accepts stopped the CSV exports there.
- **VizieR error pages taken for answers**: CDS and CfA have answered with status 200 and an error page ("Page
  unavailable", a database error) when down; the proper-motion and double-star checks then found nothing. Such an
  answer now counts as no answer, and the mirror is asked (`net.asu_ok`).

## [1.5.4] "Beyond Horizons" - 2026-11-15

### Added
- **The σ table is offered when missing**: the GUI asks at the first pick without `sigma_table.json` (build it now,
  then pick; or pick without it), `pysyzygos setup` asks in a terminal (`--sigmas` builds it), and `setup --status`
  lists it. Before, a new computer only showed an orange warning ("fixed allowance") in the pick and search.
- **The reach counts from the path's n-sigma limit** (site key / config `reach_sigma`, n = 0..3, default 1; GUI
  Site tab "Reach from n-σ limit"; pick `--reach-sigma`; pre-screen build `--reach-sigma`): an event is kept if the
  site lies within r + n σ + reach of the center line, where it was r + reach before (n = 0 gives that back), for
  every target. Why: a Horizons sample of numbered asteroids gave 3 σ > 50 km for ~90 % of the main-belt asteroids
  below 50 km (median 241 km), all NEOs and Trojans sampled, thousands of km for TNOs (ABOUT 2.7.1); (612533) 2002
  XV93 on 2026-11-11 (shadow 406 km, 1 σ 2,810 km) was dropped at a site 2,061 km from the line, inside 1 σ. The
  results keep the distance from the center line; new record fields `reach_n`, `reach_from_km`, `reach_dist_km`
  (SQL columns reach_n, reach_dist); the shadow column marks such events "in 1σ" (or "x km past 1σ").
- **Nothing cut outside the main belt**: the search takes each target's σ (NIMA, else Horizons; queried in the
  background during pass 1, cached per target and day), uncapped outside the main belt. The pick screens every NEO,
  Mars-crosser, Trojan, Centaur and TNO (past any pre-screen) with its own Horizons σ from the new **σ table**
  (`pysyzygos sigmas build|status`, System tab "Path uncertainties", `sigma_table.json`; ~1 h the first time, then
  entries older than 30 days; the first build: 24,983 asteroids in 70 min, 78 of them beyond the fixed allowance),
  else a generous allowance (5,000 km per σ; Centaurs and TNOs 150,000 km). Whole-Earth
  pre-screens keep their events out to 3 σ off the Earth's disk. The main belt (98.6 % of all events) uses a fixed
  200 mas and the 200 km pre-screen edge: the documented compromise (ABOUT 2.7.1).
- **Results filter "frames ≥ N"**: at least N detection frames (data points) across the drop. The exposure is then
  the event's duration / N, and the star must still pass OWC's criterion with the site's telescope and camera at
  that exposure (camera dead time ignored). Record field `frames_max` (end; older results: from the run's
  equipment), SQL column `frames_max`; the duration's hover shows it ("up to 20 detection frames ... 0.10 s each").
- **The whole-Earth pre-screen's edge in the GUI**: Pick tab, Pre-screens, "Reach / edge (km)" (command line
  `prescreen build --global --reach KM`, default 200): how far beyond the Earth's edge main-belt events are kept,
  e.g. 1000 for their n-sigma band (each 100 km ~1.5 % more events); shown as "edge ... km" in the list.
- **The reach on the Site tab's map**: a dotted circle of the reach around the site, redrawn as the position or the
  reach changes (the site's reach_km, else max_shadow_dist).
- **"pm ?" after the star magnitude** when a 2-parameter star's proper-motion check (VizieR: UCAC5, UCAC4) was not
  done in that search (VizieR did not answer): before, only the run's Warnings line said so; now the event itself
  carries it (hover: what it means), also in the favorites panel ("Proper motion") and the CSV. Record field
  `star_pm_check` (end).

### Changed
- **VizieR falls back to its CfA mirror** (vizier.cfa.harvard.edu) when CDS does not answer: the proper-motion check
  (`pmcheck`) and the favorites' VizieR double-star check; the next query starts at the server that answered.
- **The path's σ is the part across the track** (map lines, chance, reach): the asteroid's error ellipse plus the
  star's, perpendicular to the asteroid's motion, instead of Horizons' whole-ellipse RSS, which is mostly along the
  track (a time shift). About half the RSS (median); bands narrower, chances higher. The record keeps both
  (`path_sigma1_km` across, new `path_sigma_rss_km`). Cost on a 400-target, 3-day search: 25 s with the σ cached;
  hits 200 -> 226.

### Fixed
- **Pick with a whole-Earth pre-screen: memory and time.** The site test ran over every event in the window and
  built its index test for all of them at once (up to ~14 GB with the n-sigma reach: the system killed the
  browser). It now tests only the asteroids the group and range filters keep and that are not screened anyway,
  in blocks (2.5 GB, 77 s instead of 120 s for all groups), and skips it when nothing is left (e.g. groups outside
  the main belt with a pre-screen from before 1.5.4: 205 s saved).

## [1.5.2] "Beyond Horizons" - 2026-11-02

### Added
- **Chord plot** (Observation Manager, tab Chords; `pysyzygos chords`): all stations of one event in the
  fundamental plane as Occult draws them, from the Occult archive (past events) or from our saved reports of all
  stations (fresh data: PyStarLight's analysis per station). D and R with their timing accuracy, misses, an ellipse
  (circle, fixed size) fitted to the chord ends, O−C per chord, the predicted size and, for archive events, Occult's
  fit for comparison; chords switched off refit at once; SVG download. Satellite chords (Occult codes G/B, e.g.
  (617) Patroclus 2026-01-04: Menoetius) and chords on a double's 2nd star (d/r) are read too, the satellite with its
  own fitted outline. One-sided chords (only D or only R) count as outline points; planets and moons of the archive
  (Ganymede 2025-10-14: center within 1.2 km of Occult's) are fitted at their known size. Binary asteroids: JPL's
  own ephemerides of each body (Horizons 9200xxxxx primary, 1200xxxxx satellite) are marked in the plot, with the
  observed minus predicted against each body (the asteroid's orbit is the system's, between the bodies). The fit's
  'auto' checks itself: an ellipse (or circle) the chords cannot determine falls back to a circle (or the expected
  size), noted; one chord at a fixed size takes the side nearer the body's own prediction (Patroclus 2024-10-18:
  center equal to Occult's within 0.3 km). Checked on (135) Hertha 2008 Dec 11: 101.9 ×
  60.7 km, PA 41.7° vs Occult's 103.6 × 59.9 km, PA 40.6°, centers within 0.4 km.
- **Anywhere-on-Earth favorites get the event's own point as their site** (where the shadow's center is best seen:
  "39.30° S, 22.74° E (ocean)"; land or ocean from the bundled Natural Earth outlines, offline), not the site chosen in
  the header; favorites starred before are corrected at GUI start.
- **Catalog build: each step on its own, with a retry.** The proper motions of the 2-parameter stars (CDS
  XMatch) and the star names (UCAC4 zone files, Tycho-2/Hipparcos) no longer wait on each other; the UCAC4 zone files
  come from CDS's mirror at CfA when CDS is down. The System tab lists every step (done / pending, with counts) and
  offers **Retry the missing steps**; the build's last lines list them too (`starcat.build_steps`). Before, a CDS
  outage at the end of a build ended with a traceback, and the GUI would have proposed a new folder.
- **Ready-made G <= 18.7 catalog on Zenodo** (476.4 M stars; core 12.1 GB, quality 6.8, extras 2.2, star names
  0.2 GB; 35 GB on disk): `pysyzygos catalog fetch --gmax 18.7`, setup's limit question, and the System tab's
  background build downloads it instead of building from ESA's files (G 16 likewise).
- **NIMA orbits for TNOs and Centaurs** (Lucky Star project, LESIA): System tab "Orbits of TNOs and Centaurs":
  JPL Horizons (default), NIMA when its fit has the newer last observation, or NIMA whenever it has the object
  (`pysyzygos/nima.py`; config `orbit_nima`). The NIMA .bsp is loaded over JPL's (same body id), the path uncertainty
  comes from NIMA's table, records carry `orbit_source` / `orbit_choice`, the run summary `orbits_nima`, the hover
  names the orbit. Binaries searched body by body: every body moved with NIMA (the moons keep their JPL offsets).
  Checked 2026-11-06: 2007 JJ43 (NIMA a year more data) moves 1,700 km (events ~34 s earlier, 13-15 deg north),
  1 sigma 554 km instead of 2,876; Quaoar 140 km instead of 450.
- **System tab: ready-made catalogs.** A list of the published catalogs (G <= 16, G <= 18.7, and any limit a newer
  Zenodo version adds, found by the archive names) with the size of each part, **Check online** (Zenodo's newest
  version and the mirrors, ~3 s) and **Download** with a choice of parts into a new folder in the background
  (progress, Stop; Retry resumes a stopped download). `catalog fetch` takes any published limit.
- **Catalog build without CDS XMatch.** When CDS XMatch does not answer (probed first), the proper motions of the
  2-parameter stars come from the UCAC5 zone files (900 files, 5.5 GB streamed from CDS or CfA, none kept; Gaia DR1
  position within 0.2", G within 0.5 mag, as the cross-match) and the UCAC4 zone files (J2000 + own motion within
  0.5" at 2016, 1 mag; a position match of its own: the star names give each UCAC4 star to one Gaia star only, and
  a 2-parameter star is often the fainter one of a pair), checkpointed every 25 zones. G18.7 (2026-11-05): to G 16
  about the same as the G16 catalog's CDS run (no motion: 94,295 vs 95,972 stars). Stars that already have an epoch
  motion take a UCAC one only where its error is smaller. Fixed with it: Retry on a finished catalog with a pending
  step said "holds a catalog of the old format".
- **Fixed: the star-name step (xref) of a large catalog ran out of memory** (G 18.7, 476 M stars, 31 GB of RAM: it
  sorted all source_ids and built the whole table in memory, ~14 GB more at the end). It now looks up the
  Tycho-2/Hipparcos stars by a block scan, writes `xref.npy` through a memory map and keeps a checkpoint
  (`xref.partial.npz`) after the UCAC4 zones and after the Tycho-2/Hipparcos queries, so an interrupted run does not
  download them again.
- **Fixed: the candidate scan's memory with a deep catalog** (`corridor.find_candidates`, used by pick, pre-screens
  and search): it compared all stars near a path with at least 20 path samples at once, so a path with millions of
  stars (G 18.7: a fast asteroid across the Milky Way) took several GB per worker. The stars are now scanned in
  blocks within the same budget (`block_cells`); the candidates are identical.
- **Fixed:** the path debug files (`debug_save_paths`) of a binary's body were not written (the other bodies' lines).
- **Catalog of another limit, built in the background** (System tab, Star catalog): G limit, folder, downloads at
  once, star names; a process of its own (`pysyzygos catalog build ... --xref`, new option: the star names and epoch
  proper motions too), detached from the GUI, progress on the page every 10 s (files done, the build's rate and time
  left), Log, Stop (resumable).
- **Binary asteroids: each body.** JPL's orbit of a binary (e.g. (617) Patroclus) is the system's, a point between
  the bodies. For the 7 binaries with JPL ephemerides of each body (Horizons 9200xxxxx primary, 1200xxxxx
  satellites: Patroclus, Quaoar, Orcus, Salacia, Haumea, Eris, Kagara; 185 binaries checked) the search takes each
  body as a target of its own ('617+P', '617+S1'; Johnston's sizes, the system's H shared by area; ~2 s per body):
  a body within the reach is a hit, marked primary / satellite in the tables, and its map shows all bodies; the pick
  widens its margin for them by the moons' distance (config `binary_bodies`). For any favorite with a known
  satellite, **Predict each body (binary)** in its panel computes each body on request (`pysyzygos binary <key>`;
  `--list` asks JPL which binaries have them).
  Patroclus 2026-01-04 at Seewis: Menoetius predicted D 22:43:41 R 22:44:05, observed 22:44:03-22:44:23.
- **Archive record** button (Observation Manager, Events tab, next to Chord plot): the event's whole record in the
  Occult archive, the same dialog as the search GUI's Results tab (now shared: `gui_observed.py`); also for a
  favorite, report or analysis whose event the archive has.
- **Observation Manager, Events tab: the Results table with its filter bar** (favorites, saved lists, the Occult
  archive), plus two filters found only here: **event** (the results of one event: same target, times within 10
  min, e.g. several stations or sites; the "n results" button beside the target sets it) and **results per event
  ≥** (multi-chord events: the number of results of the event, in the archive its observers). A click on a row
  chooses it. Without a search the archive shows its newest 3,000 events (all 17,000: ~15 s in the browser).
- **☆ Star all shown** on the Results page (below the filter bar): adds every event the table shows after the filter to the favorites, asked once, one after another, with a count at the end.
- **Observation GUI** (`pysyzygos gui-observation`, port 8081; a separate app beside the search GUI): Status, Events
  (favorites marked observed, saved lists, the Occult archive and its observers, saved reports) and Report: an
  observation report with the fields of the IOTA-ES report form, prefilled from the event (asteroid, star, predicted
  time and D/R at the site, site, prediction details), filled from a PyStarLight analysis (`<movie>.event.json`: D/R
  times with errors, recording, camera, site) or an IOTA-ES report form, saved in `observations/` and written as
  report form text for the submission. `obsreport.py`; tests/test_obsreport.py. Documented in `OBSERVATION-MANAGER.md`
  (the Observation Manager; PyStarLight's automated video analysis imported directly). Every field shows its origin (the
  recording: GPS site and time, camera, telescope, observers; the analysis; the prediction; edited by hand), the
  report form's first line names the PySyzygos and PyStarLight versions, and PySyzygos' own extra lines can be
  switched off. PyStarLight can send its analyses over the network (`POST /api/obs/v1/analysis`, with a program
  token from another computer); `docs/observation_interface.md` lists what the camera tool and PyStarLight provide.
  On one computer the connection sets itself up: a connection file with address, inbox and a key made at the first
  start (`observation_api.json` in the PySyzygos settings folder, mode 600), read by PyStarLight. The search GUI's
  Favorites tab has an **Observations** button that starts the observation GUI if needed and opens it, also in
  server mode (same address and login; the connection file's key then works from this computer only).
- **Unnumbered asteroids as search targets** by their provisional designation, e.g. the newly found TNO **2026 ED138**:
  type `2026 ED138` (or `2026_ED138`, `2026ED138`) in the Search tab's target list, or in `targets` of the config.
  Orbit from JPL Horizons and size from SBDB as for numbered ones; maps, previews, globes and the report work. The
  pick still covers numbered asteroids only (SBDB's bulk list), and OWC is not asked for them (it searches by number).
- **Asteroid class in the results filter**: the filter bar of Results, Favorites and the other result pages has a
  "class" choice: a group as in the pick (NEO, Main belt, Jupiter Trojans, Mars-crossers, TNO, everything else) or one
  JPL orbit class (APO, TJN, ...). Saved filter sets keep it, and the SQL box takes it over ("(class IS NULL OR class
  IN (...))"). Events without a known class (results from before 1.5.0, planets and moons) pass, as for every field
  of the bar. Favorites added earlier get their class from SBDB once at the next GUI start.
- **Path uncertainty in path widths (OWC's "SigPW") in the results filter**: "σ/path width ≤" keeps events whose
  1-sigma path uncertainty is at most that many shadow widths (1-sigma / (2 x radius); 0.5 = half a width). Events
  without a sigma pass; the SQL box gets "sigma <= v * 2 * radius".
- **Favorites lists**: Favorites tab "Lists" saves the current favorites under a name (default: "favorites" and the
  date of the last added one) and loads a saved list again, replacing the current favorites (which are kept as the
  list "before last load") or adding its events to them. Replacing asks first only when the current favorites are
  not saved as a list (new or changed since). Each list keeps its own copies of the maps and previews
  (favorites/lists/). "Move past observed" moves every past event marked observed (any outcome) into a list of
  your choice (default "observed", the name is remembered), added to the events it already holds (or copies them,
  keeping them in the favorites). The same action is on the favorites page itself: "Move past observed to list…"
  next to "Remove past events" asks for the list's name.
- **Map of all favorites**: Favorites tab "Map of all" opens one map with every favorite's path (center line, shadow
  and 1-sigma limits from its KML), each in its own color and labeled with target and date; a list beside it hides or
  zooms to single events. The table's filter decides which favorites are drawn.

### Fixed
- **Shared pre-screen list**: publishing dropped a pre-screen from the mirror's list when its archive could not be
  checked at all (timeout, network or server error), not only when it was deleted there. Now only a clear "not
  found" (HTTP 404/410) leaves it out; one that cannot be checked stays, with a warning, and publish prints what it
  kept from the mirror's list.
- Globe plot of an asteroid whose full name has no number ("(2026 ED138)"): it failed with "list index out of range".

### Changed
- **Install with git, not the ZIP**: README and GETTING_STARTED now recommend git (on Windows: Git for Windows first,
  `winget install --id Git.Git -e --source winget`), since a git checkout updates with one click in the System tab
  and gets the patch versions between releases. New README section "Installed from the ZIP? Switch to git": five
  commands turn an unpacked ZIP into a git checkout in place, keeping sites, settings, catalog, results and
  favorites. The System tab says so for a ZIP install.
- **Favorites table without a Note column**: a favorite with a note shows a small amber "note" flag under its status;
  hovering it (or tabbing to it) shows the whole note in a bubble. The note stays in the panel, the CSV and the lists.
- **Favorites table without the "Added (UT)" column**. The detail panel now says when the prediction was computed
  (the search run) and from which orbit: "predicted 2026-10-30 01:47 UT (search run), orbit JPL#1029 of 2026-10-28;
  added ...". The added date stays in the CSV and the saved lists (list names default to the last added date).
- **A stopped run says so**: its last log line reads "--- stopped after 107 s (Stop button, exit code -15)" (or Quit,
  Restart) instead of "finished with exit code -15", which looked like a failure.

## [1.5.1] "Beyond Horizons" - 2026-10-30

The first release since 1.4.0: it includes all of 1.5.0 below (1.5.0 was not released on its own).

### Added
- **Cloud forecast for the favorites** (Favorites tab, "Cloud forecast"): Open-Meteo's hourly forecast (free,
  worldwide, the best model for each place, e.g. HRRR in the US, ICON-D2 in central Europe; 16 days) for every
  favorite's site and time. The table shows a sky symbol with the total cloud cover under the event time, hover for
  low/mid/high cloud, rain chance and visibility; the panel shows the hours around the event (UTC, local time on
  hover). One request per site, on click only; kept in `weather_cache.json` (`pysyzygos/weather.py`).

### Fixed
- **Shared pre-screens: a deleted one stayed in the list** (`prescreens.json`). `pysyzygos prescreen publish` and
  `merge` now start from the mirror's list, leave out every pre-screen whose archive is no longer on the mirror,
  and add only those packed locally and not uploaded yet; before, every list was merged, so a withdrawn pre-screen
  came back each time. `prescreen merge --drop NAME` leaves one out by hand.
- **Pick and pre-screens missed events of asteroids with small perihelion distances.** Their own orbit integration
  (fixed 0.5-day steps, no relativity) drifted through a close perihelion: (3200) Phaethon (q 0.14 AU, perihelion
  2026-09) was 9,200 km off at its 2026-11-02 events, so the pick dropped them while a search of 3200 found them.
  The step now shrinks with the perihelion distance (unchanged for q > 1 AU; 59 numbered asteroids have q < 0.5
  AU), and the Sun's relativistic term is included (Phaethon: 104 km -> 1 km at the site, now as the search).
  Pre-screens built before this miss such events: rebuild them for NEOs (or the whole list).

### Changed
- **The pick no longer rejects short events** (minimum duration): any short dip is kept; `--min-dur` and the site's
  `min_dur_s` are only recorded. The OWC observability criterion (star brightness vs duration, aperture, frames)
  still applies.
- **`pick --prescreen all`** (also `none`) runs the full screen of all asteroids and ignores existing pre-screens
  (they are kept); before, only leaving out the option did. GUI Pick "Asteroids" label says so.

## [1.5.0] "Beyond Horizons" - 2026-10-28

### Added
- **Server mode: the GUI from the observatory computer or a phone** ([SERVER_MODE.md](SERVER_MODE.md)). `pysyzygos gui --set-password` once, then
  `pysyzygos gui --host 0.0.0.0`: the GUI on a home server, reachable from other devices on the network, with a
  login (HTTP Basic once, then a 30-day session cookie; the password stored hashed in `server_auth.json` in the
  data folder). KStars and Stellarium buttons and Quit are off there (they would act on the server). Running it as a
  systemd service (`deploy/`), HTTPS with Caddy, and reaching it from outside through Tailscale or a VPN.
  The local mode (127.0.0.1) is unchanged.
- **Favorites API for other programs** (e.g. a camera app pointing the telescope): read-only JSON under `/api/v1/`
  (`favorites`, `favorites/next`, `favorites/<key>`; filters from, to, status, site, limit) with the event time,
  shadow window, the star's names and position for pointing (ICRS/J2000 at the event and the apparent place of date,
  "JNow"), altitude and azimuth at the site. In server mode with a read-only token per program
  (`pysyzygos gui --new-token NAME`, `--list-tokens`, `--revoke-token`).
- **System tab "Refresh Earth orientation"** (`pysyzygos setup --refresh-earth`): downloads
  earth_latest_high_prec.bpc again now, whatever its age, and the newest long-term file if one is used.
- **Searches and picks beyond the Earth orientation prediction**: past the end of earth_latest_high_prec.bpc (~3
  months ahead) NAIF's long-term prediction (earth_1962_*_combined.bpc, fetched when missing) is used, up to one
  year after its last measured value (UT1 within ~0.01 s at 6 months: a few meters on the ground). The run then
  says so in the orange Warnings line; the pick in its warnings. Before, the search stopped, and the pick used the
  long-term file without saying so.
- **Shadow distance on the ground** (default in Results and Favorites): the site's distance from the shadow's center
  line across the track on the ground, the shadow cylinder's footprint stretched by up to 1 / sin(star altitude)
  (FP.3; within 7 m of the drawn center line at 100 km). Hover shows both distances; **System** tab "Shadow distance
  in Results and Favorites" switches back to the fundamental plane (`pysyzygos report --distance plane`). Record
  fields `ground_dist_km`, `ground_margin_km`, `ground_scale`; SQL column `ground_dist`. The chance stays in the
  plane, as its uncertainty.

### Fixed
- **Long picks no longer crash for lack of memory** (`BrokenProcessPool`): chunk size and workers now follow the free
  memory, as for pre-screen builds; a fixed 2000 asteroids per chunk took ~8 GB per worker for 100 days.
- **Other web pages can no longer drive the GUI**: a page of another site open in the same browser could call the
  GUI's interface on 127.0.0.1 (e.g. remove favorites); such requests are now refused, in both modes.
- **Map limit lines are the true path limits**: the shadow edges, 1- and 3-sigma and satellite lines were offset across
  the shadow's geocentric motion; a site on them passes closer, as the ground turns with the Earth (Phaethon: 0.9 m
  at the 3 km edge, 306 m at 500 km; ~0.7 % of the offset for slow shadows). Now across the motion relative to each
  ground point (within 2 cm). Maps take ~0.1 s more per hit.

### Changed
- **Results and favorites pages: the explanations below the table can be folded away** ("Columns and marks
  explained"; open by default, the browser remembers the last choice for all these pages).

## [1.4.1] "Beyond Horizons" - 2026-10-27

### Added
- **The asteroid's orbit class in the results**: the asteroid's hover in Results and Favorites shows JPL's orbit class
  (e.g. "Jupiter Trojan (TJN)", "Mars-crossing Asteroid (MCA)"); record fields `ast_class`, `ast_class_name`, SQL
  filter column `class` (e.g. `class IN ('TJN', 'TNO')`). For events found from now on; the size cache fetches each
  asteroid's SBDB entry once more to get it.
- **Pre-screens of some asteroids only**: `prescreen build --groups/--a-min/--a-max/--a-exclude`, and the GUI's
  "Build pre-screen" with the Pick tab's asteroid selection, as the pick. A whole-Earth pre-screen of Jupiter Trojans,
  NEOs and TNOs holds ~12,000 asteroids (H < 17; ~15 s per day to build). Its selection is stored with it (name,
  description, table, shared list); a pick uses it only when its own selection lies inside, else it is refused with
  the reason (e.g. "built for Jupiter Trojans, NEO, TNO only").
- **Warnings kept with the results, in orange**: every automatic fallback or skip of a search is now listed in a
  "Warnings" line of the results page header (below "Run") and in the run summary, not only in the log, where it was
  easily overlooked. It covers: JPL Horizons down or answering with a server error; orbits from older cached files
  (with their dates); asteroids skipped without an orbit or size data; planets/moons skipped; size data from an older
  cache or the offline copy; default path uncertainties; the Gaia online double-star check or the VizieR
  proper-motion check not done. A pick that had to use an older asteroid list (JPL SBDB not answering) saves this
  with the pick: shown in orange in the Pick tab and the Search tab, and carried into the warnings of a search that
  uses that pick.
- **Asteroid groups in the pick**: checkboxes in the Pick tab (and `pick --groups`) to include or exclude Main belt,
  Jupiter Trojans, Mars-crossers, NEO, TNO and Everything else, by JPL's orbit class. Without the main belt a pick
  screens ~15,000 instead of ~465,000 asteroids (H < 17): a 7-day pick at G 13.5 took 14 s. Every pick event carries
  its class, PHA flag and number of known satellites (from JPL); a saved pick names its groups. A semi-major-axis
  range (a from / to, AU; `--a-min`, `--a-max`) narrows it further, e.g. the Hildas at 3.7-4.2 AU (4,072
  asteroids, a 7-day pick in 12 s), or excluded (`--a-exclude`); a table of the usual bands in the Pick tab fills
  the range on a click, and a live count says how many asteroids the settings screen.
- **The 360° photo's time from its EXIF data**: GPS time (UTC), the camera time with its time zone, or the camera
  time alone (taken as the site's local time); filled into "Sun at" and, with the Sun visible in the photo, the
  photo is aligned by the Sun at once on loading. Kept with the photo, shown again with the site. A GPS position in
  the photo is offered for the site (dialog with both positions and the distance) when it differs by over 100 m.
- **Start and end on hover**: hovering over an event time (Results, Favorites) shows the estimated start and end
  (HH:MM:SS.sss): the closest approach -+ half the duration, of the site's own chord when it is inside the shadow,
  else of the center line.
- **Observed occultations as a results list**: with the Occult add-on's `observations` dataset, all 17,218
  events of the IOTA / Occult archive (D. Herald) become a database in PySyzygos's own format
  (`occult_data/observations.db`, built when downloaded; `pysyzygos observed`). **Results → Show: Observed events**
  lists them with star, longest chord, chords / observers, fit, fitted size, satellites with the **CBET** that
  announced them, and every observer's site on hover; filter bar and SQL filter work on them (new columns
  `chords`, `observers`, `fit_quality`, `cbet`, `dx_across`, `dt_along`). A click on a row shows the whole record
  with every observer's site, times and our prediction there (`pysyzygos observed show <n> --date <d>` as text),
  and **Check at the sites → favorites**: a search at every observer's site, each added as a favorite (site = place
  and observer, status observed, note = observed vs predicted) with map, preview and globe.
- **Our predictions checked against the measured data of every observed event**: **System → Check our
  predictions** (`pysyzygos obs-check`): every observer's measured disappearance and reappearance at the observer's
  coordinates against PySyzygos's prediction at exactly that site (today's JPL orbit, Gaia DR3 star with the
  search's corrections): chord mid-time (independent of size), duration with the catalog size and with the best
  size known for the event (the fitted ellipse on our predicted path: tests our cross-track position), and every
  miss. The archive's fitted centre only as a secondary reference. Shown per event (Results, "Obs - pred", each site
  on hover) and summarised by method, accuracy, year and star (`obs_check.md`). Resumable; one Horizons request per
  asteroid; kept when the dataset is removed or updated.
- **Search anywhere on Earth**: **Search → Where: Anywhere on Earth** (config `search_scope = "earth"`) finds every
  event of the listed asteroids whose shadow touches the Earth, without a site or Sun / altitude / reach limits;
  each described at its center-line point at the closest approach to the Earth's centre; own results list.
- **Magnifier in the event preview**: a zoom on the target star in the preview's top right corner (10-50″: 3 x the
  nearest neighbour's distance, 30″ without one) shows close pairs and companions clearly. Every catalog star there
  is a sharp core plus a halo of the seeing's size (2″, `preview_seeing_arcsec`): where halos overlap, the stars
  blend in a camera. Neighbours up to 6 mag fainter are labelled with their G difference and separation; on hover:
  position angle, when the asteroid passes it (s from the event) and how far its shadow path lies from the target
  star's. The asteroid's track there is the one seen from your site (the geocentric one is off by the parallax,
  arcseconds at this scale), with dots every few seconds, and its apparent diameter (mas). Config `preview_zoom`,
  `preview_zoom_arcsec`.

- **Updates from the GUI**: the System tab shows whether a newer version is available (when the tab is opened,
  nowhere else), with its changelog, and updates a git install with one button (`git pull --ff-only`, the packages
  if they changed, restart); refused with the reason on local changes or a diverged checkout. ZIP installs: the
  newest release's link. `pysyzygos update [--check]`.

### Fixed
- **Questions on the results and favorites pages in the page's own style**: removing favorites (selected, past
  events, an edited one), saving and deleting filter sets asked through the browser's own box, titled
  "127.0.0.1:8081 says" at the top edge; now a small dialog in the middle of the page (`report.pyoAsk`).
- **Whole-Earth search: the map pin is now on the center line.** The pin's ground point gets its own light time,
  exactly as every path line (one shared function, `paths.ground_point`); before it used the light time from the
  Earth's center and lay up to ~0.4 km beside the center line (now within 1.4 m in the test events). The ground-track
  direction of the site-height line uses the same function.
- **JPL Horizons server errors**: when Horizons answers with an internal error instead of an orbit file (2026-10-26:
  "wldini(): missing required file LTKERNL ... Var not declared: IP_ADDR" for every request), the search now treats
  Horizons as down for the run: one warning, no further requests, orbits from cached files that cover the window (any
  age, dated in the log). Before, every target was asked for again and skipped, also when an older orbit file existed.
- **Site tab: no more mixed-up sites.** Switching to another site with unsaved changes asks first (save /
  discard / cancel; before, the changes were dropped without a word); the save button turns amber ("Save changes")
  while there are any. **Add site** no longer copies the shown site's description, horizon and photo (only what was
  changed in the form). A photo loaded into the form gets its own file, so it never replaces the photo a saved site
  uses. Lookups that finish after a site switch (height, place, photo processing, Sun) are dropped instead of
  landing in the other site's form.
- **Previews missing for short search windows late in the day**: the orbit file ended at midnight after the window
  (dates round down), so a slow asteroid's preview track (+-12 h) ran past it and no preview was written. The orbit
  now spans at least a day after the window, and track points beyond it are left out.
- **Asteroid numbers that are also SPICE body codes**: a search makes each target's number a SPICE name, so with
  asteroid 5, 6, 10 or 399 among the targets, "5" (our name for Jupiter's barycentre in the light deflection), "6"
  (Saturn), "10" (the Sun) or "399" (the Earth) meant that asteroid for the rest of the run: the light deflection
  (and with 399 every geocentric position) was computed with the wrong body. The code now names these bodies (SUN,
  JUPITER BARYCENTER, SATURN BARYCENTER, EARTH) and reads radii by code. Found by the check against the observed
  events (3,000 of them failed after asteroid 5 had been checked). None of the saved picks here had these targets.

## [1.4.0] "Beyond Horizons" - 2026-10-23

Result lists you can filter (filter bar, named sets, SQL), the horizon from an ordinary 360° photo aligned by the
Sun, the star marked in Stellarium and KStars, the center line at the site's height, and path lines that agree with
the site solve to millimeters (a self-consistency check of the geodetic path).

### Added
- **The star marked in Stellarium and KStars**: the report's Stellarium button now also selects the star (by its HIP
  or Gaia DR3 name, Stellarium's selection marker; the view stays as set). KStars labels it when it knows the star's
  name, which is only the case for bright stars with a proper or Bayer name. The message says which name was marked.
  For KStars, a crosshair FOV symbol of your own marks the star at the center of the map (README: "Marking the star
  in KStars"). Stellarium's first click after a time-zone change no longer lands elsewhere.
- **Filters for the result lists**: a filter bar above the Results, Favorites and Planets & Moons tables (a time
  window from / to in UTC, clearance above the site's horizon (applied afterwards, also to searches run without
  it), faintest star, duration, drop, star and Sun altitude, RUWE, chance; hide supplement, uncertain or double
  stars, twilight, horizon, estimated sizes; only asteroids with a satellite), instant, with named filter sets shared
  by the pages.
  **SQL filter** on the Results tab for any condition (`mag < 11 AND chance > 30`), with field suggestions, a field
  list, examples and saved conditions; read-only on a new database view `hits`; also `report --where`.
  The SQL box starts with the filter bar's settings written as SQL, to edit from there. `horizon_alt(star_az)` in a
  condition gives the site's horizon altitude in the star's direction: `star_alt > horizon_alt(star_az) + 5`.
  The CSV downloads export what the table shows: its filter and sort order. The Results tab shows the last report
  as soon as the GUI starts.
- **Horizon from an ordinary 360° photo**: with a reasonably clear blue sky the horizon line is now found
  automatically (before, the sky had to be made transparent first); a few clouds are fine, blue roofs or water below
  the skyline are not taken for sky. Check the drawn line; **Horizon from the photo** then makes the horizon points.
  **Align by the Sun**: type when the photo was taken, and the photo is turned so that the Sun's disk in it sits at
  the Sun's computed position (azimuth ticks every 5° and 10° on the picture).
- **Shared pre-screens from several machines**: `prescreen publish` starts its list (`prescreens.json`) from the
  mirror's current one, so a build published on another machine stays listed; `pysyzygos prescreen merge [lists]
  --check` combines lists without repacking and checks that every archive is on the mirror.
- **Center line at the site's height**: maps and KML get a dashed light-green line, the center line on a surface
  raised by the site's height (the other lines stay at height 0 on WGS84, as Occult's). It lies about
  h / tan(star altitude) towards the star's azimuth (2000 m at 30°: 3.5 km). The record field `height_shift_km`
  (signed: + towards limit A) gives the shift across the track at the site; shown on hover over the shadow distance
  and in the favorites' event summary. Distances and chances were always computed for the site in 3-D.
- **The math as slides (PDF) with each release**: `pysyzygos_math.pdf`, built from `docs/math` (`make`), the
  computations step by step with numbered formulas and an appendix of code cross-references (which function
  implements which formula, checked at every build). Attached to the GitHub release; not kept in git.
- **Sort order remembered**: the Results, Favorites and Planets & Moons tables keep the column you sorted last (and
  its direction), also after the report is rebuilt or the page reloaded.

### Changed
- **Documentation**: the math slides (`docs/math`) got section pages with their contents, numbered formulas in
  boxes, the Besselian frame at the start of "How it works", a slide on the asteroid's size from H and the albedo
  (SZ), the asteroid's astrometry and "what the observer sees" on two slides each, the observer's fundamental plane
  named as such, and full references (Cantat-Gaudin & Brandt, Klioner, Lindegren, Pravec & Harris, WGS84, EGM96,
  IERS, Brent). ABOUT.md: running PySyzygos as a web service, noted as a far-future plan.

### Fixed
- **Path lines and the site solve agree to millimeters**: each path point's light time now uses the distance to
  where that point sees the asteroid (before: where the Earth's center sees it, up to 5 cm off on the ground, largest
  with the star high; at most about 6 cm for any asteroid). Self-consistency check on (3200) Phaethon 2019-07-29:
  all 7454 points of all path lines, put as sites into the search's own observer-plane solve, lie within 3.1 mm of
  their line's offset; the comparison with Occult's path is unchanged (VERIFICATION.md sections 3 and 4).

## [1.3.4] "Beyond Horizons" - 2026-10-21

### Changed
- **Orbit files kept a week, and a JPL Horizons outage no longer stalls a search**: cached orbit files are reused for
  up to 7 days (`orbit_max_age_days`, was 1), also those of an earlier search whose window covers this one. A search
  first checks whether Horizons answers (10 s); if not, it says so and takes the cached orbit files that cover the
  window, however old (each named with its download date in the log), and the default path uncertainty, instead of
  waiting about a minute per target (on 2026-10-21 Horizons refused connections for hours: a 40-target search sat in
  pass 1). The log now says when it asks JPL SBDB and Horizons and which requests got no answer. *Download orbits
  again* (System tab) still fetches today's orbits.
- **Whole-Earth pre-screens fit any reach**: a site with a reach above 200 km no longer falls back to screening all
  asteroids. Inside the Earth's disk such a pre-screen holds every event at any reach; its 200 km (`EDGE_KM`) is only
  the margin beyond the Earth's edge and the day/night line. Regional pre-screens still check the reach (it widens
  their box). The Pick tab and the shared list no longer show a reach for whole-Earth pre-screens.
- **GUI code split by tab** (no change in what it does): `gui.py` (start-up, page frame, restart and quit) and one
  module per tab (`gui_site`, `gui_pick`, `gui_bodies`, `gui_search`, `gui_results`, `gui_favorites`,
  `gui_system`) plus `gui_common` (runs, run logs, GUI state); the served page is identical to the one before.

## [1.3.3] "Beyond Horizons" - 2026-10-19

### Added
- **Occult data, an optional add-on** (`occultdata.py`, `pysyzygos occult-data`, GUI System tab "Occult data"):
  asteroid data that D. Herald maintains for Occult, downloaded from IOTA's server per dataset (or copied from an
  Occult installation): infrared diameters (weighted mean and per survey, with albedos), H and G in two colours for
  ~122,000 asteroids, asteroid satellites with orbits, the occultation results archive and Gaia DR3 non-single stars.
  The favorites panel shows what they know about the asteroid and the star; with the archive installed, "earlier
  occultations" come from it (updated continuously) instead of the yearly NASA PDS extract. "Check for updates"
  compares the installed files with the server. Reference data only: the predictions do not use them yet.
  `pysyzygos info` and the System tab's "Data in use" list them; `pysyzygos cleanup` removes them.
- **Run summary and run logs**: pick, search and pre-screen build end with a table of their steps (time, share,
  count; `steps.py`), e.g. for a search: start-up, setup, orbits, sizes, corridor plans, star scan, early gate, star
  motion, corrections, exact solves, and per hit the path uncertainty (JPL Horizons), event data and maps, then the
  online double check and the results. The GUI shows it as a table under the log, and saves every run's output to
  `logs/<date>-<time>_<command>.log` (30 days; `cleanup` removes the folder).
- **Catalog data version 2.1 on Zenodo** (doi:10.5281/zenodo.23428079): the G <= 16 catalog with the epoch proper
  motions (core, quality, extras, star names), checked against the SHA-256 sums built into PySyzygos; the old-format
  archives stay in it for versions before 1.3.0. Setup and catalog updates now find it on Zenodo as well as on the
  mirror.
- **Shared world pre-screens** (`pysyzygos prescreen remote | fetch [name|latest] | publish`, Pick tab
  "Pre-screens -> Download shared"): whole-Earth pre-screens on the mirror (`URL_PRESCREEN_MIRRORS`, folder
  `world-prescreens/` with `prescreens.json`), downloaded instead of built (hours): one `<name>.tar.xz` +
  `.sha256`, resumable, SHA-256 checked, only the listed files unpacked and checked again, the meta file last. The first: 2026-10-01 + 40 days, G <= 16.

### Changed
- **Faster searches, same results**: the path uncertainties from JPL Horizons (one query per hit, the largest part of a
  search) now run 2 at a time after the exact solves (the hits are completed afterwards, in order); the asteroid sizes
  from SBDB are fetched 4 at a time while the orbits download. A 200-asteroid search: path uncertainties 48 s instead
  of 103 s; all 201 events identical field by field. A busy Horizons (HTTP 503) is asked again after a pause instead
  of falling back to the default uncertainty.

- **"Check OWC Feeds" on by default** (GUI Results and Favorites, renamed from "Check OWC"): looks the events up
  in OccultWatcher Cloud (prediction feeds, signed-up stations), on click only, one request per second. Config
  `owc_feeds` (True; False hides the buttons); the old experimental `owc_lookup` is ignored.
- **Path check, step by step**: the asteroid section also gives the geometric barycentric state at t (asteroid
  position and velocity, the Earth's position, asteroid minus Earth; no light time), for checks against an
  ephemeris without the light-time iteration (asked for by S. Preston).

### Fixed
- **Searches of more than about 160 asteroids** stopped with SPICE(TOOMANYPAIRS) ("no room available for adding ...
  to the list of name/code pairs"): each asteroid number was registered as a SPICE body name with `boddef`, and this
  SPICE version keeps only 853 names, about 692 of them built in. The names now go into SPICE's kernel pool
  (`kernels.body_alias`, as a text kernel would define them), which takes thousands; planets and moons and the path
  check use it too.
- **Start-up time of runs started from the GUI**: the run summary (and the pick's timing line) counted from when
  the GUI was started, e.g. "start-up 186129 s" after two days; each run now gets its own start time.


## [1.3.2] "Beyond Horizons" - 2026-10-19

1.3.1 (version number set on 2026-10-17) was never released; its changes are part of this release.

### Added
- **Favorites tasks run beside a search, pick or pre-screen**: the path verification (compute our path, compare,
  step by step, export, keep) has its own job slot and its own log on the Favorites tab, which shows only those
  tasks; searches, picks, pre-screens and setup still run one at a time.
- **Proper-motion estimates for 2-parameter stars, per event** (`pmcheck.py`, config `pm_alternatives`): the search
  asks VizieR for the star's UCAC5 and UCAC4 rows and computes all four estimates (UCAC5, UCAC4, UCAC4 epoch to Gaia,
  UCAC4 J2000 to Gaia as Occult uses). Their spread becomes the star's uncertainty when larger than the quoted error
  (path sigma lines, chance), the map draws the centre line for each, the badge's hover lists them, the favorites
  panel shows "Other estimates". New amber badge "star ±X km" when the star's uncertainty is over half the asteroid's
  radius (red over the radius, as before). (4089) Galbraith: ±46 km instead of ±27; the line "as Occult" lies on
  Occult's centre line to 0.2 km.
- **Catalog data versions and updates**: each catalog shows its data version (System tab, header list, `setup
  --status`): v2.1 (epoch proper motions, 1.3.2), v2.0 (as published with 1.3.0), old format. A v2.0 catalog can
  be updated in place: System tab **Update to 2.1** or `pysyzygos setup --update-catalog` downloads only the changed
  parts (core, quality, xref), copies extras, and swaps (`starcat.data_version`, `update_available`, `update`).
- **Which proper motion a star has**: new record fields `star_pmra`, `star_pmdec`, `star_pm_err`, `star_pm_source`
  (Gaia DR3, UCAC5, UCAC4, UCAC4 epoch to Gaia, none); the favorites panel shows a "Proper motion" row, the ⚑ flag's
  hover text and the path verification's step-by-step name the source.
- **The ☆ in the results toggles**: a filled ★ removes the event from the favorites again (it asks first only when
  you gave the favorite a note or a status other than "planned"); the Favorites tab follows at once.
- **Your site's 360° photo** (Site tab, Horizon): an equirectangular photo (2:1, a 360° camera or a phone's photo
  sphere) shows the horizon line and the margin over the real view, and the favorites panel shows the star at the
  event time on it. The azimuth reference is set by hand or fitted to the horizon points; with the sky made
  transparent (PNG), the horizon line is read from the photo (`panorama.py`) and can be downloaded as
  `UserHorizon.txt` for OccultWatcher. Kept as a small copy in `horizons/` (private). New dependency: Pillow.
- **Path comparison input** (`pathcheck.parse_listing`): any path table works, not only Occult's exact layout:
  only the centre's longitude, latitude and UT are needed, other columns are ignored. Tables with a header row are
  read by column names (CSV, tab, semicolon, spaces; decimal or d m s, ° ′ ″, N/S/E/W, decimal commas; hh:mm:ss, ISO
  date-times, decimal hours); Occult's layouts also without the limit or altitude columns. A missing star altitude
  is computed, times near midnight go to the event's day. Occult's own listings read exactly as before.
- **UserHorizon.txt**: the horizon now belongs to the site in the form (the "Station in the file" select is gone; a
  file with several stations: the one named like the site); files saved with a byte-order mark (Windows editors,
  OccultWatcher's own) load, which failed before.
- **Better proper motions for 2-parameter stars** (`pysyzygos catalog pm-epoch`, and in the same pass as the `xref`
  part): a third estimate, from UCAC4's measured position (its central epoch, ~1998, with its error) to Gaia's 2016.0
  one; each star keeps the one with the smallest error among UCAC5, UCAC4 and this (new kind 5, "2-param, pm UCAC4
  epoch to Gaia"). UCAC4's own motions are often worse than they claim (test zone: 23 % beyond 3 sigma), so most of
  them are replaced. Found with (4089) Galbraith: Occult's path, 69 km from ours, uses a motion from UCAC4's J2000
  position, which carries UCAC4's own motion's error.
- **Double-star check (VizieR)**, a button in the favorites panel: the Washington Double Star Catalog's pairs at the
  star (discoverer, separation, position angle, magnitudes, first/last observed, notes; "O" = orbit in ORB6) and
  Gaia DR3's signs of a companion the local catalog does not keep (elongated image `ipd_gof_harmonic_amplitude`,
  position wobble `astrometric_excess_noise` and its significance, colour-window excess, plus RUWE, multi-peak,
  duplicated, NSS), with short readings; kept with the favorite. (4089) Galbraith's star: WDS AG 112 AB, 2.8",
  9.83 / 9.88 mag, observed since 1902; Gaia: two peaks in 41 % of scans, elongated, 19.8 mas excess noise.
- **Restart / Quit** (power button in the GUI header): for a GUI started from a launcher, no process to hunt for.
  Restart starts the same program again (with an installed update) and the page reconnects; Quit ends it. A
  running job is stopped first.
- **Azimuth in degrees**: a checkbox "az°" in the Altitude column's header shows the star's azimuth ("55° az 117°")
  instead of the compass direction ("55° SE"), in the results and favorites tables; remembered in the browser.
- **Your own horizon** (Site tab, "Horizon (optional)"): load OccultWatcher's `UserHorizon.txt` (`horizon.py`: its
  format and rules, several stations per file); a profile shows it; events whose star is behind it are marked ⛰
  yellow, those closer to it than the margin (default 15°, OccultWatcher's threshold) red, in the results, favorites
  and CSV; optionally events behind it are left out. Record fields `horizon_flag`, `horizon_alt`, `horizon_sep_deg`.
- **Chance with sigma**: the Chance column adds the site's distance from the centre line in units of the path's 1σ
  ("33 % · 0.6σ"); the favorites panel shows a bar across the path at the site (green the shadow, orange 1σ beyond
  its edges, black ticks at 3σ, a blue mark for the site with km, σ and chance).
- **Star names: catalog part `xref`** (`pysyzygos catalog xref`, or tick it in the System tab): each star's UCAC4,
  Tycho-2 and Hipparcos numbers. UCAC4 from its 900 zone files (CDS, streamed, none kept): our stars moved back to
  J2000 with Gaia's proper motions, the nearest UCAC4 star within 1" and 1.5 mag, one Gaia star per UCAC4 star (so
  a double like (4089) Galbraith's gets 573-029535 and 573-029536 right); TYC and HIP from Gaia DR3's
  best-neighbour tables. The search stores them with each event (`star_ucac4`, `star_tyc`, `star_hip`, end of the
  record); results, favorites, the Globe page and the CSV name the star "UCAC4 573-029535" instead of the long Gaia
  number, with Gaia DR3, TYC and HIP in the hover text and the event summary. Older favorites are filled in at GUI
  start.
- **System tab, catalog parts**: unticking a part asks first: **switch off, keep the files** (renamed
  `<part>.npy.off`, back at once when ticked again, no download) or **delete** (frees the space; the dialog says
  whether it can come back by download or only by a new build). Command line: `pysyzygos catalog off|on <part>`.
  (Before, unticking deleted the part at once.)
- **System tab, planets and moons offline**: a checkbox per planet system for its NAIF kernel (Jupiter, Saturn,
  Neptune, Pluto, Mars, with file and size): tick downloads it, untick deletes it after asking (positions then from
  JPL Horizons). Command line: `pysyzygos planets [status] | add [system ...] | remove system ...`.
- **Whole-Earth view on an A4 page** (`globe_page = "A4"`, default; `"square"` keeps the view alone): two panels
  below the view, from the event's own values: the geometry at true scale (Earth, target, Sun, Jupiter, Saturn, AU)
  and the light paths (AU along the star's direction, sideways offsets in mas): the star's bent ray, the target on
  it, where it would stand without deflection, and the shift that moves the shadow (e.g. Phaethon 2019-07-29: 6.94
  mas = 4.8 km); the Sun, and Jupiter or Saturn where they deflect the light, marked with their true distance.
  Plain SVG, 210 x 297 mm.

- **Catalog upgrade in the System tab**: for a catalog of the old format, "Upgrade the catalog" with the parts to
  install and "delete the old catalog when the new one is in place" (on by default); a dialog first says what it
  will do (G 16: download; other limits: a 2-hour build from ESA's files; a finished `<folder>.new` is only swapped
  in), the free disk space and the old catalog's size. Setup: `--delete-old` (with `--upgrade-catalog`) deletes the
  old catalog only after the new one is complete and swapped in; parts not chosen are removed from a `.new` built
  with all of them. The header's catalog list updates afterwards.

### Changed
- Results and favorites: an estimated size (from H and an assumed albedo) is marked by a box "size est." instead of
  a small "*"; the asteroid's hover shows its full name and size with a short source ("SBDB diameter (NEOWISE)")
  instead of the star's name and SBDB's raw reference.
- **After a restart the pick does not download the asteroid list again** when offline copies are on (System tab):
  an empty cache (Linux keeps it in memory, `/dev/shm`) is filled from the offline copy if that is younger than
  `sbdb_max_age_days`; the size data likewise.
- **Search start-up 7 s faster**: `import astroquery.gaia` contacted the Gaia archive at every start (status
  messages, 7.2 s; offline: until a timeout); it is now imported only where the old "windows" mode queries the
  archive. Missing orbit files are downloaded two at a time before pass 1 (JPL Horizons answers 503 to more; such
  answers are retried). A 19-target, 20-day search: 8.8 -> 2.6 s with the orbits cached, 23 -> 10 s without.
- Catalog download: each step is reported (asking Zenodo / each mirror with the answer time, speed measurement,
  download with resume, SHA-256 check, unpacking, part done), progress every 10 s in the GUI log (was 30 s); a slow
  mirror gets 90 s to answer (was 30 s: a busy Nextcloud took 23 s and would have been skipped).
- The online Gaia check says in the log why it still runs (stars fainter than the catalog limit - 5 mag: their
  neighbours go beyond the catalog; an old-format catalog; no quality part; high-RUWE stars switched off).

### Fixed
- **Catalog upgrade could drop finished parts**: swapping in an already finished new catalog removed every part not
  ticked in the upgrade choice (default "core + quality"), so a locally built xref or extras part was lost. A
  finished one now keeps all its parts; the choice offers "core + quality + star names" (default) and says what
  "all parts" includes.
- **UCAC4 zone downloads could hang for hours** (xref build): a server sending a few bytes now and then never
  tripped the read timeout; each zone file now has a limit for the whole download (10 min), then it is retried.
- **Stellarium showed the computer's time zone** after moving to the site (a site set by coordinates has no time
  zone in Stellarium): the link now also sets Stellarium's clock to the site's zone (`StelCore.currentTimeZone`, e.g.
  Europe/Zurich with summer time; from the favorites, else looked up once). The instant was right before too.
- **Favorites / results table wider than the window**: the site time's zone, the star warnings and the az° switch
  wrap onto a second line, so all columns fit again.
- Runs started by the GUI hung when setup asked a question: they inherited the terminal the GUI was started from,
  and the question (no line end) never reached the GUI log (seen with "Install the new catalog": it waited after
  "... then swapped in" until Enter was pressed in that terminal). GUI runs now get an empty input, so setup takes
  its defaults.

## [1.3.0] "Beyond Horizons" - 2026-10-16

### Added
- **New star catalog** (`pysyzygos/starcat.py`, `pysyzygos catalog build|fetch|add|remove|status|xmatch|pack`): all
  Gaia DR3 stars to the limit in one catalog, the high-RUWE and 2-parameter stars included (flagged; no separate
  supplement), sorted by 0.25 deg sky cell and G, so searches, picks, pre-screens and previews read one sort order
  and the pick needs no separate star index (1.3-2.8 GB less). Positions stored to 0.0002 mas in 8 bytes. In parts:
  **core** (2.4 GB for G <= 16, needed), **quality** (1.6 GB: RUWE, Gaia's errors, correlations and double-star flags)
  and **extras** (0.8 GB: BP/RP, radial velocity, Teff). G <= 16: 78.0 M stars, built from ESA's files in 1 h 49 min,
  465,590 of the 573,735 2-parameter stars with a UCAC5/UCAC4 proper motion. Checked against the earlier catalogs: the
  same stars, positions within 0.0001 mas, the same events for a 20-day search and a 4-day pick (times within 1 ms);
  search strips 2-7x faster.
- **Catalog mirrors** (`URL_CATALOG_MIRRORS`, env `PYSYZYGOS_CATALOG_MIRROR`, `catalog fetch --mirror`): the archives
  come from the fastest of Zenodo and the mirrors (a speed probe of each), an interrupted download continues from
  another source, and every file is checked against the SHA-256 stored in PySyzygos (`starcat.ARCHIVE_SHA256`).
  First mirror: a temporary folder on BNL's data box; tested end to end (core + quality, 3.2 GB, in 2.8 min).
- **The star's Gaia flags and error ellipse offline**: with the quality part they come from the local catalog for
  every event; the online Gaia check now only asks about stars whose neighbours the catalog may miss (the star less
  than 5 mag brighter than the catalog limit), so for bright stars the run does not wait for the archive.
- **Setup**: new installs get the new catalog (G <= 16 from Zenodo, other limits built from ESA's files),
  `--groups` for the parts, `--upgrade-catalog` for a catalog of the old format (installed next to it as
  `<folder>.new`, swapped in, the old one moved to `<folder>.old` and deleted on request).
- **System tab**: section "Star catalog" with a checkbox per optional part (download / remove), "Install the new
  catalog" for an old one and "Delete" for a leftover `.old` folder; "Data in use" shows the parts, and a new group
  **Planets and moons** (the moons' list, NAIF kernels with their range, Horizons files in the cache).

### Changed
- Zenodo carries the ready-made catalog for G <= 16 only (new archives `gaia_dr3_g16_v2_<part>.tar.xz`); deeper
  catalogs (G 17, 18, ...) are built locally from ESA's files. Catalogs of the old format keep working (marked "old
  format" in the GUI); `--supplement` and `pysyzygos gaia` remain for them.

## [1.2.0] "Beyond Horizons" - 2026-10-16

Released as tag `v1.2.01`: the tag `v1.2.0` was set one commit too early (still version 1.1.1, without the globe fix).

### Added
- **Offline use** (GUI tab **System**, `pysyzygos offline on|off|copy|status|remove`): copies of the pick's asteroid
  list (compressed, 103 MB -> 34 MB for H < 17), of the searches' orbit files and of the size cache in the data
  folder's `offline/`, kept with every download when switched on (the caches in `/dev/shm` are lost at a restart).
  Without network the pick uses the copied (or a stale cached) list, the search a copied orbit file covering its
  window and the copied size data, each with a warning saying how old it is. Tested with the network blocked: the
  Phaethon search gives the same event as online. The System tab also shows the data folder, runs
  `setup --status` and lists the **data in use** (`pysyzygos info`): leap seconds, Earth orientation (measured /
  predicted / valid range), DE440, the catalogs (in use marked), supplement, star indexes, the asteroid data in the
  cache and the copies, picks, pre-screens, results.

### Changed
- **GUI star limit (Pick, Search, Planets & Moons):** a note next to "Star G limit" says where the value comes from
  (the site's aperture, frames, exposure, MagAdjust, or its mag_limit; capped at the catalog's limit) and, in Pick,
  when the first pick would build a deeper star index (minutes, GBs on disk). A value you type is now kept until you
  reset it (↺), also across GUI restarts (gui_state `mag_override`); before, any edit in the Site tab reset it.
  Prompted by a site with 107 cm typed for 10.7 cm, which sent a pick to G 18 and a 10 GB index.
- Pick and pre-screen index progress: elapsed time and ETA as H:MM:SS (were seconds).
- **Orbit files expire:** a search downloads an asteroid's orbit (Horizons SPK) again when the cached file is older
  than `orbit_max_age_days` (new config key, default 1); before, a cached file was reused regardless of age. Without
  network the old file is used, with a warning giving its date. `pysyzygos info` (System tab) shows the oldest
  cached orbit. Why a day: JPL's solutions for main-belt asteroids are months old (median 133 days for H < 17, last
  observation median 306 days, 2026-10-16), but near-Earth asteroids often get a new one daily (11 % within a day),
  and a download costs only seconds. Manually: System tab **Download orbits again** (deletes the cached orbit files)
  and **Empty cache** (also the asteroid list and size data; offline copies kept), `pysyzygos cleanup --orbits` /
  `--cache`.

### Fixed
- Whole-Earth view (globe) missing after short searches (a window of an hour or two): its star-field inset asks for
  the asteroid's position a day before and after the event, past the end of the orbit file downloaded for such a
  window, and the search printed "no globe plot". Now a shorter step is taken there and drawn to a full day.
- `path-check steps`: the star's source_id was read from a mixed table row, i.e. through a float, and printed rounded
  (2637445446884721408 as ...721664); the radial-velocity lookup there used the rounded id too. Now taken from the
  int64 column. The star itself and the search were not affected. The proper-motion row names the proper motion and
  the years; the shift column says "mas, not mas/yr".

### Added
- **Path verification, step by step** (`pysyzygos path-check steps`, GUI: *Step by step* in the Favorites' path
  verification): the event from our side, stage by stage, for comparing with another program's own steps (asked for
  by Steve Preston): the star from the catalog through every correction with its amount, the asteroid (geocentric,
  barycentric, light time, its own deflection), the resulting vectors, the Besselian elements (ICRF axes and axes of
  date; d, mu, UT1 - UTC) at the shadow's touch-down, centre and leaving, and the geodetic points. *Compute our
  path* now removes the target's cached orbit files first, so it really uses today's orbit (the search reuses a
  cached orbit file of the same name however old it is).
- **Leap seconds:** the newest local leap-second kernel (naifNNNN.tls) is used, and NAIF's leap-second directory is
  checked with the weekly Earth orientation refresh: should a last leap second come before leap seconds end
  (2027-05-20), its new file is fetched by itself (`kernels.lsk_file`, `refresh_lsk`; `.lsk_checked`; offline:
  nothing happens).
- **The star's azimuth in the event record** (`star_az`, at the end): computed by the search with SPICE and the
  measured UT1 (equal to astropy/IERS to 0.0001 deg); the report's compass direction uses it. Its own `alt_az`
  (UT1 taken as UTC, no nutation; 0.003 deg off for Phaethon 2019) remains only for older records.
- **Radial velocities of fast nearby stars** in their propagation (perspective acceleration). The local catalog has
  no radial velocities; for nearby fast stars the missing term grows to tens of mas by 2026 (Barnard's star 75 mas,
  others 1-64 mas), tens of km on the ground at typical asteroid distances. `data/gaia_dr3_rv_fast.npy` holds Gaia
  DR3's radial velocity for every star where it moves the position by more than 0.01 mas within 20 years
  (164,602 stars; `starrv.py`, built from a Gaia archive query), used by `corridor.propagate_exact` (config
  `star_rv`, default on; shown in the report header). Checked against the Gaia archive's own propagation
  (EPOCH_PROP_POS): equal to <= 0.002 mas without and <= 0.025 mas with radial velocity (without the table the
  fastest stars were up to 74.8 mas off). Prompted by Paolo Tanga's suggestion
  to compare with the archive.

### Documentation
- ABOUT.md 2.2, "Time scales": how UTC, TDB and UT1 are handled, and why the end of leap seconds (CGPM 2026: UTC
  continuous from 2027-05-20) needs no change.

### Added
- **Path verification against Occult** (`pysyzygos path-check`, GUI Favorites with the "Path verification"
  checkbox): for a favorite, compute our geodetic path fresh (the search for that event only, today's orbit; path and
  orbit files kept with the favorite), export it in Occult's listing layout, and compare it with Occult's listing
  (pasted or loaded, optionally with its plot header): a Markdown report in a popup and a CSV, by the method of
  VERIFICATION.md section 3 (it reproduces the Phaethon numbers there); optionally kept in `owc_refs/occult_paths/`
  with an index line. `pathcheck.py`, `tests/test_pathcheck.py`.
- **Site heights above sea level corrected to the WGS84 ellipsoid.** Elevations from maps, Open-Meteo and most GPS
  displays are above mean sea level (the geoid), but the geometry needs the height above the ellipsoid; they differ by
  -107 to +85 m (the test sites: -32 to +48 m), which moved the path relative to a site by that over tan(star
  altitude) (about 85 m at 20 deg). Each site's geoid height (EGM96, NGA, public domain; `geoid.py` with a 0.5 deg grid
  in `data/egm96_30min.npy`, 0.12 m rms against the 15-minute grid) is looked up once when the site is saved and kept
  in sites.py as `geoid_m`; the config adds it (`ELE = ele + geoid_m`, also with older user config files). GUI Site
  tab: "Elevation is above sea level / above WGS84 ellipsoid" (MPC observatory codes set the latter: `ele_ref`);
  `pysyzygos setup --geoid` fills in all sites; `setup --status` and the report header show the heights. Existing
  sites keep their old behaviour until saved once (the GUI saves an edited or older site before a run). Prompted by
  Occult's author (site elevations are given above mean sea level). Shared sites.py reading and writing:
  `sitesfile.py`.

### Fixed
- `gaia supplement-pm` (and `setup --supplement`) rerun: its record in the supplement's catalog.json counted only that
  run's new matches, so a rerun on a finished supplement reported "0 from UCAC5, 0 from UCAC4" and `setup --status`
  "2-param stars with pm: 0 of 108169", although the proper motions were in the star files. The record now counts
  all stars in the files (465,566 of 573,735 for G <= 16). Data were never affected.

## [1.1.1] "Beyond Horizons" - 2026-10-16

The shadow at each observer is now computed with the asteroid as that observer sees it: the light time from the
observer, not from the Earth's centre. This removed the last systematic difference to Occult's path of (3200)
Phaethon: across the track the two now agree within the listing's rounding (+-30 m), along it within 11 ms
(VERIFICATION.md sections 3 and 5). The OWC regression checks are unchanged (15 of 16, 45 of 50).

### Fixed
- **The asteroid as each observer sees it: light time from the observer, not from the Earth's centre.** An observer
  closer to the asteroid by z = R sin(star altitude) receives its light z/c sooner (up to 21 ms), and in that time the
  asteroid moves with its barycentric velocity; equivalently, in the Earth's frame the shadow runs along the star's
  aberrated direction. PySyzygos used the geocentric light time for every site, which put the shadow up to
  (v/c) R sin(alt), about 0.4-0.9 km for typical velocities, off at the surface: zero at the limb, largest with the
  star high. Site solver (`search.besselian_offsets`: SPICE `spkcpo` with the site fixed in ITRF93, 'CN') and path
  lines (`paths.shadow_path`: per ground point, the axis moved by the asteroid's barycentric velocity x the point's
  light-time difference). Found in the comparison with Occult's Phaethon path: across the track the two paths now
  agree within +-30 m (before +0.17 to +0.47 km), what is left is a constant 11 ms along the track
  (VERIFICATION.md section 3). Checked against a hand-iterated light time with real SPICE (0.0000 m).

## [1.1.0] "Beyond Horizons" - 2026-10-15

More accurate paths, found in a whole-path comparison with Occult ((3200) Phaethon 2019-07-29, VERIFICATION.md
section 3): the light deflection of the asteroid is now computed with the formula for a source at a finite distance
(it was off by up to ~1 km across the track, most near opposition), and Gaia's proper motions of bright stars are
corrected for their known bias. Also: paths that were cut off at one end are complete, and twilight events of bright
stars are kept and marked (default Sun limit 0 deg).
New code name "Beyond Horizons" (before: "New Horizons"): the orbits still come from JPL Horizons, and the
astrometry is now checked beyond them, whole paths across the globe against an independent program.
Zenodo: doi:10.5281/zenodo.23407110 (this release; all versions: 10.5281/zenodo.23149371).

### Added
- **Twilight mark**: events with the Sun above -12 deg at the site get "☼ −8°" next to the star magnitude (Results
  and Planets & Moons pages, Markdown, favorites, CSV exports with a new `sun_alt` value, the GUI Pick table; hover:
  civil or nautical twilight). Only bright stars are seen in twilight (`report.twilight_text`, `TWILIGHT_SUN_ALT`).

- **Gaia proper-motion bias of bright stars**: proper motions of stars brighter than G 13 are corrected for the
  frame spin of Gaia DR3's bright stars (Cantat-Gaudin & Brandt 2021, A&A 649, A124; up to 80 micro-arcsec/yr, up to
  ~0.8 mas in 2026), as Occult does (`astrometry.gaia_pm_bias`, identical to the paper's function; config
  `gaia_pm_bias`, default on; shown in the report header). Not for the UCAC proper motions of 2-parameter stars.

### Changed
- **Default Sun limit 0 deg** (was -6) for sites without their own `max_sun_alt` (config template, GUI Site tab,
  pick, pre-screens): twilight events of bright stars are kept and marked instead of dropped. Prompted by
  (3200) Phaethon on 2019-07-29 (G 7.3 star, Sun at -8 to -13 deg where it was observed), which a -12 deg limit hid.
  Sites that set `max_sun_alt` keep their value.

### Fixed
- **Light deflection of the asteroid** (since 0.10.0): the deflection formula's star form, numerator e - (p.e) p, was
  used for the asteroid too; for a source at a finite distance it is e (p.q) - q (p.e) (Explanatory Supplement;
  IAU SOFA iauLd). The asteroid's deflection was too close to the star's away from elongation ~90 deg, so paths were
  off across the track by up to ~1 km for main-belt asteroids (largest near opposition: 0.43 instead of 0.05 mas at
  150 deg) and 0.3 km for Phaethon 2019. Found with Occult's deflection values (VERIFICATION.md section 3); tested
  against a transcription of iauLd. Results change accordingly.
- **Shadow paths (KML, path files, whole-Earth view) cut off at one end** when the event's time at the observer's
  site lies near one end of the track: the path's time span was centred on that time and covered 1.3 Earth radii of
  motion either side, so the other end could be missing (Phaethon 2019-07-29: the path started 3 minutes late, found
  in the comparison with Occult, VERIFICATION.md section 3). The span is now centred on the shadow axis's closest
  approach to the Earth's centre (`paths.shadow_path`; an explicit `half_span` stays centred on the given time).

## [1.0.0] "New Horizons" - 2026-10-14

PyOccult is now **PySyzygos**. *Syzygos* is Greek for "yoked together", the root of *syzygy*: three celestial bodies
in a straight line, as the observer, the asteroid and the star are during an occultation. The predictions are
unchanged; names, the command and the package are new. Old installations keep working: the old names are still read
for a transition period. The GitHub repository moved to https://github.com/pyzahl/PySyzygos (the old address forwards).
Zenodo: doi:10.5281/zenodo.23381498 (this release; all versions: 10.5281/zenodo.23149371, unchanged).

### Changed
- **Name**: command `pysyzygos` (was `pyoccult`), Python package `pysyzygos` (`src/pysyzygos/`), settings file
  `pysyzygos_config.py`, results database `pysyzygos.db`, environment variables `PYSYZYGOS_HOME`, `PYSYZYGOS_SITE`,
  `PYSYZYGOS_CATALOG`, `PYSYZYGOS_SUPPLEMENT`, data-folder setting in `~/.config/pysyzygos/home` (macOS
  `~/Library/Application Support/PySyzygos/home`, Windows `%APPDATA%\PySyzygos\home`), default data folder
  `~/PySyzygos`, cache files `PySyzygos_*`, logo `pysyzygos_logo.svg/.png` (same design).
- Documentation, GUI About box and CITATION.cff: the name and its origin.
- A source checkout needs a fresh install after updating: `pip install -e .` in the project folder (or
  `linux_install.sh`, or `uv run pysyzygos`, which does it by itself), because the installed package name changed.

### Transition (names before 1.0.0, still read)
- `PYOCCULT_*` environment variables count as `PYSYZYGOS_*` where those are not set.
- The data-folder setting of PyOccult (`~/.config/pyoccult/home` etc.) is copied to the new place once; an existing
  `~/PyOccult` stays the default data folder of an installed copy.
- In the data folder, `pyoccult_config.py` becomes `pysyzygos_config.py` on the first start, with the old names in it
  replaced (the original kept as `pyoccult_config.py.pre-1.0`), and `pyoccult.db` becomes `pysyzygos.db`. A message
  says so.
- `pysyzygos cleanup` also finds the old file and cache names.

## [0.18.0] "New Horizons" - 2026-10-12

More honest predictions for less well-measured stars, and older events. Gaia gives no proper motion for its
"2-parameter" stars; PySyzygos now takes it from UCAC5 or UCAC4 (as OWC does) and puts every supplement star's position
uncertainty into the path, with a red warning where it decides whether the shadow reaches the site (a false "hit" of
(4089) Galbraith, OWC 100+ km away, prompted it). Shadow paths are exactly on the WGS84 ellipsoid at height 0 (as
Occult's default output), events before 2000 work with NAIF's historic Earth orientation, and four near-Earth asteroid
events of 2019-2021 (Phaethon, Apophis) check out. Also: Windows fixes for the first installs, always a decimal point
in the GUI, pick timings, and a debug file of each event's geodetic path.

### Added
- **Historic events before 2000**: the Earth orientation file `earth_latest_high_prec.bpc` starts 2000-01-01; for
  earlier windows PySyzygos loads NAIF's historic `earth_1962_*_combined.bpc` (measured from 1962; ~31 MB; the newest
  by name) before it, so the high-precision file still rules from 2000 on (checked: identical there). A search or pick
  before 2000 downloads it when missing (`pysyzygos setup --historic-earth` beforehand); every search now checks that
  the whole window has Earth orientation (before: only its end) and stops with a clear message otherwise (e.g.
  before 1962). `setup --status`, `cleanup` and the run summary know the file.
- **Proper motions for the supplement's 2-parameter stars** (Gaia DR3 has none for them): `pysyzygos gaia
  supplement-pm` (run automatically by `setup --supplement` and `gaia supplement`) cross-matches them with UCAC5
  (Gaia DR1 2015.0 positions within 0.2", G within 0.5 mag), then UCAC4, through CDS XMatch, as OWC/Occult take them
  from other catalogs. Of 573,735 stars (G <= 16): 294,328 from UCAC5, 171,238 from UCAC4, 108,169 still without
  (2 min). Flags: "2-param, pm UCAC5" / "pm UCAC4" / "NO proper motion".
- **The star's position uncertainty in the path**: for supplement stars the 1-sigma position at the event date
  (2-parameter: position error + proper-motion error, or 10 mas/yr per axis when none is known, times the years
  since 2016; high RUWE: Gaia's errors scaled by RUWE) is converted to km and combined with the orbit's sigma: wider
  1- and 3-sigma lines, an honest "chance at site", a star error ellipse. Record fields `star_sigma_mas`,
  `star_sigma_km`, `ast_sigma1_km`. When it exceeds the asteroid's radius the report shows a red "⚠ star ±157 km"
  (Pick table: "⚠ 2-param, NO proper motion").
- Debug option `debug_save_paths` (config, default off): each event's geodetic shadow path (WGS84, height 0 m) (centre, edges, 1- and
  3-sigma limits, satellite zone; ET, longitude, latitude, duration) together with the event (target, Gaia star, time,
  size, sigma, site, version) as `<map_dir>/<event>_path.npz`, for later verification.
- The pick prints where its time went: `timing: total … = start-up + asteroid list + kernels + pre-screen (or
  asteroid choice) + screen (workers incl.) + output` (start-up measured from the start of the `pysyzygos` command).

### Changed
- Geodetic coordinates use the WGS84 ellipsoid exactly (`pysyzygos/earth.py`): shadow paths are points at height 0 m
  on WGS84 (as Occult's default output, for exact comparisons), and sites, the observer and the globe plot convert
  with it too. Before, the SPICE kernel's Earth radii (pck00010, ~0.4 m off WGS84) were used: paths move by 0.3 m
  (median), up to ~3.6 m near the limb.
- Documentation: VERIFICATION.md section 4 (then 3) with four near-Earth asteroid events (Phaethon 2019 and 2021,
  Apophis 2021 x2): found by the regular search on the right Gaia stars within 1-3 m of the computed centre
  lines; one given time (Phaethon 2021-10-03 "17:30 UT") does not fit any star. README: installing and
  updating the supplement's proper motions; all setup options in one table.

### Fixed
- GUI number fields always use the decimal point (45.12345): Firefox formatted them by the browser's language
  (German: 45,12345), unlike the values, logs and reports. The page now declares English (`lang`) and every number
  field carries `lang="en"`; a pasted number with a decimal comma (45,12345) is converted.
- (4089) Galbraith on 2026-10-13: a predicted "hit" 1.6 km from a site was on a G 9.8 2-parameter Gaia star (a
  resolved double, no proper motion) whose 2016 position was used unchanged; OWC put the path over 100 km away. With
  UCAC5's proper motion the path lies 206 km away (±27 km); without a proper motion the event is now shown with its
  real uncertainty (±157 km, chance 1 %).
- Windows: building the bright-star index failed at the end with `PermissionError: [WinError 32] … being used by
  another process` (in setup and before the first pick), so picks could not run. The index file was still
  memory-mapped (a NumPy view kept the mapping open) when it was renamed into place, which Windows refuses (Linux and
  macOS allow it). The sort now works on copies and releases the mapping first; all finished files (catalog, index,
  pre-screens) are renamed through `gaia_local.replace_file`, which retries for ~10 s on "file in use" (e.g. a virus
  scanner holding a new file). Setup no longer blames the network for such errors. Tests check that no file is
  mapped at its rename.
- Windows: a console with a legacy code page (cp1252) crashed on PySyzygos's symbols (e.g. "✅ All kernels verified" during
  setup: `UnicodeEncodeError`). Console output now replaces characters it cannot show with "?" (every command), and runs
  started by the GUI use Python's UTF-8 mode, so the log shows them all. README: do not install from an administrator
  prompt (it starts in `C:\Windows\System32`).

## [0.17.0] "New Horizons" - 2026-10-11

Events on the stars Gaia measured less well are now predicted, flagged: a high-RUWE supplement of the local catalog
(8.0 M stars with RUWE >= 1.4 or without proper motions, 0.35 GB, ready-made on Zenodo) is merged into picks, searches
and pre-screens, so an event like (86288) 1999 UC45 on 2026-09-30, observed from three sites and missed before, is
found (1.17 s predicted, 1.17 s observed). Also: `pysyzygos cleanup` to start over, coordinates pasted in any usual
format in the Site tab, named regions in the GUI, and clearer documentation.

### Added
- `pysyzygos cleanup`: remove what PySyzygos downloaded and generated (kernels, its cache files, bright-star indexes,
  the supplement, run outputs), keeping the large Gaia catalogs, `owc_refs/`, `private-docs/`, `release/` and `.venv`;
  a dry run with sizes unless `--yes`; `--keep-results`, `--all` (also settings and favorites). For testing a fresh
  install.
- **High-RUWE supplement** of the local catalog (`pysyzygos gaia supplement --dir <catalog> --gmax 16`, into
  `<catalog>/supplement/`): the stars the main catalog leaves out, Gaia RUWE >= 1.4 (often unresolved doubles) and
  2-parameter sources (no parallax or proper motion), about 8 M stars / 0.3 GB to G 16. Picks, searches and
  pre-screens use it when present (GUI header "+ high-RUWE stars", config `gaia_supplement`, env
  `PYSYZYGOS_SUPPLEMENT`); events on such stars are flagged ⚑ ("RUWE 1.65", "2-param") in the results, report,
  favorites, Pick table and CSV (`star_kind`, `star_ruwe`, `star_flag` at the end of the record). Pre-screens record
  whether they were built with it. `pysyzygos setup --supplement` (`--supplement-gmax`) installs it, a first-time
  setup offers it, `setup --status` shows it: ready-made from Zenodo (catalog record version 2,
  doi:10.5281/zenodo.23298192, 0.35 GB, SHA-256 checked) or built from ESA's files (`--source esa`, ~2 h). Motivation: (86288) 1999 UC45 on 2026-09-30, observed by three stations, was not
  predictable (its G 11.7 target has RUWE 1.65); OWC lists such events.
- GUI Site tab: coordinates pasted as text into Latitude, Longitude or Elevation are parsed (`geo.parse_coords`):
  labels in any order (lat/latitude, lon/lng/long/longitude, alt/elevation/height, also German), degrees-minutes-
  seconds, decimal minutes or decimal degrees, N/S/E/W or signs, heights in m/ft/km; without labels latitude first
  (as Google Maps copies them). All three fields are filled, the map marker moves, a missing elevation is looked up.
- GUI Pick tab, Pre-screens panel: the named regions (USA, North/Central/South America, Europe, Africa, Middle East,
  East Asia, Japan, Australia, New Zealand) in the Region selector, with their lat/lon boxes.

### Changed
- Documentation: README sections "If something goes wrong: start over" and
  "Files, copying and sharing" (pre-screens); ABOUT.md 3.8, where a prediction's time goes and what a live search
  engine would keep ready.

## [0.16.0] "New Horizons" - 2026-10-10

Picks in seconds instead of minutes: a pre-screen does the site-independent part of a pick (which asteroids can put
a star's shadow on the Earth at all) once for a window and stores it, for a region or for the whole Earth. A
whole-Earth pre-screen stores each event's shadow path (Besselian-element style), so any site, or any region cut from
it, is tested in seconds; for a 4-day window the pick with it gave exactly the full pick's events in 14 s instead of
210 s. In the GUI, "Asteroids: auto" uses a fitting pre-screen by itself, and a Pre-screens panel builds and lists
them. Picks and builds also run up to 2.4x faster with one math thread per worker.

### Added
- **Pre-screens** (`pysyzygos/prescreen.py`, `pysyzygos prescreen build|list|show|query|extract|index`): the asteroids
  with possible occultations in a window, using the pick's own parts (SBDB elements, orbits, bright-star index,
  candidate scan) for the whole Earth plus each candidate's ground track (161 samples, the Earth's rotation from SPICE).
  Regions: a box around the site (`--around-site KM`), one box around all sites of sites.py (`--around-sites KM`,
  the short way round across the date line), named regions (`--region usa|europe|south-america|...`) or a lat/lon
  box. A strict superset of what any fitting pick finds: every test is widened by what can change between samples,
  and the reach, a distance in the fundamental plane, is turned into the exact largest ground distance of an
  observer (`shadowtrack.ground_reach`: up to 1/sin(star altitude) longer); the orbit grid reaches 12 h beyond the
  window, so events whose track touches it are found. Checked against dense sampling and the exact site test at many
  sites (VERIFICATION.md).
- **Whole-Earth pre-screens** (`prescreen build --global`, new `pysyzygos/shadowtrack.py`): per event the shadow's
  motion across the fundamental plane (star direction, quadratic in time, misfit; 80 bytes) in a time-sorted
  `.global.npy` + `.json`, at about the cost of a region build (~1 GB per month at G 16 for 465k asteroids). An
  **index** (`.idx.npy`, written after the build; `prescreen index` for older files) holds each track's lat/lon box
  and star altitude range, so a site or region query tests only the events that can reach it (14-26 %).
  `prescreen query` (asteroids for the site), `prescreen extract` (a region file, optionally shorter window and
  brighter star limit, e.g. a continent to share).
- **Picks with pre-screens**: `pick --prescreen FILE|auto`; auto takes the newest pre-screen that fits the site,
  window and limits, else screens all asteroids and says why none fits. Only the pre-screen's asteroids with an event
  in the window and a star within the pick's star limit are screened (a whole-Earth file: those passing the site
  test). `targets.py` notes which asteroids were screened. Same events as the full pick (checked).
- **Pre-screen builds fit the free memory and resume**: chunk size and workers from the available memory and a
  measured model of the NumPy arrays; chunks shrink when memory runs low; every chunk is committed to `<name>.partial`
  and the same command resumes after a crash, Ctrl-C or the GUI's Stop (`--fresh` starts over; a build of an older
  format is refused with a clear message). Verbose progress: the plan, then per chunk rate, ETA, free memory, swap
  and worker memory. Stop ends the workers at once. The candidate scan and ground tracks run in bounded blocks.
- GUI Pick tab: "Asteroids" = auto (default) / all (any place and time) / a fitting pre-screen, with a line saying
  what the pick will screen; a "Pre-screens" panel to build one (start, days, region: this site, all my sites, whole
  Earth; box km; Start over) with its progress in the log, and a table of the built ones (window, region, sites
  inside, limits, asteroids/events, age, fits this pick or why not) with delete.

### Fixed
- Pick workers use one NumPy (OpenBLAS) thread each: before, every worker started one thread per CPU (4 workers on
  8 cores: 32 busy threads, each worker at ~40 % of a CPU); a pre-screen build ran 2.4x faster with the fix.

## [0.15.0] "New Horizons" - 2026-10-10

The favorites panel now summarises each event like OccultWatcher Cloud's event page (prediction, event, star,
object; checked against OWC), with the sky-plane uncertainty ellipses of the target, the star and both combined in one
diagram. All verification is in the new VERIFICATION.md, with the full lists of two 50-event OWC comparisons. Also:
the GUI remembers its site and catalog, a target unknown to JPL Horizons no longer stops a search, and maps no
longer show a false second path for tracks across the date line.

### Added
- GUI: the site and catalog chosen at the top right are remembered across restarts (`gui_state.json` in the
  data folder, private); a site or catalog that no longer exists falls back to the default.
- **VERIFICATION.md**: all checks in one place (OWC search results, Occult's star positions, internal and geometric
  checks, what the differences mean), moved out of ABOUT.md Part 5 (now a summary with a link), with a new OWC set
  (Oct 8-11 2026, 50 events: 44 match; two events on Gaia 2-parameter stars the local catalog leaves out, one small
  asteroid's orbit, three drops by the asteroid's brightness) and the full lists of both 50-event sets (matches,
  misses, extras, time differences over 1.5 s marked). ABOUT.md has a table of contents.
- Favorites panel: an **event summary laid out like OccultWatcher Cloud's event page** (Prediction, Event, Target
  star, Object): orbit solution (JPL# and date, from SBDB), path error in path widths and in time, the times the
  shadow is on the Earth (From/To), combined magnitude, solar and Moon elongation, Moon phase, constellation, the
  star's ICRS and apparent (true equator and equinox of date) position, the target's angular diameter, distance and
  motion. Checked on 369152 (Oct 12 2026) against OWC: From/To within 1 s, distance, elongations, star positions
  (apparent within 6 mas) and magnitude as OWC. The search logs the new values with each event (`dist_au`,
  `motion_ra_ash`, `motion_dec_ash`, `sun_elong_deg`, `m_combined`, `shadow_from_utc`, `shadow_to_utc`); older
  favorites get them once from JPL Horizons at GUI start (From/To then from the map's minute marks, marked ≈).
  Not available locally, so not shown: the star's V/R/B magnitudes, its diameter and RUWE (the local catalog keeps
  RUWE < 1.4), and the error ellipse (Horizons gives its RSS size).
- Favorites panel layout: title "<asteroid> occults <Gaia DR3 star> around <time> UT at <site> (lat, lon, height)"; the four
  groups (Prediction, Event, Star, Object) in a larger font, the Object group with H, albedo, shape and rotation and
  the known satellites, the Star group with RUWE and the close/double-star check; the uncertainty-ellipse diagram at the
  bottom left next to status and note. The separate lines for site, size, shape, double star and satellites are
  gone (now in the groups). When Gaia's errors for the star are not at hand (archive not reached, 2-parameter
  source), the diagram uses a typical Gaia DR3 star of that G (Lindegren et al. 2021), marked "!".
- Favorites panel: the **sky-plane 1-sigma uncertainty ellipses** of the event in one diagram, titled "Uncertainty
  ellipses (sky plane, 1σ)", at one scale (as OWC's
  "Error Ellipses", but overlaid): the target's (JPL Horizons SMAA/SMIA/Theta), the star's (Gaia DR3 position and
  proper-motion errors with their correlations, carried to the event date; at true scale usually a dot) and the
  combined one, with the target's motion and the **error across the track** in mas and km (only that part shifts
  the path). Checked on 369152 against OWC: target 28.00 x 22.33 mas @ 94, star 0.28 x 0.26 mas @ 90, combined
  28.00 x 22.33 mas @ 94 (OWC 22.30); with Gaia's correlations, which OWC seems to leave out (without them
  ours equals OWC's), the star's ellipse is 0.30 x 0.22 mas @ 126 (1 % of the target's). The search logs the target's ellipse (`ast_err_*`), the Gaia online check
  the star's (`star_err_*`); older favorites get them once at GUI start (Horizons, one Gaia job, in the
  background). New module `pysyzygos/ellipses.py`.
  The diagram also shows the target's disk at its angular size and the star where it stands as seen from the site
  at closest approach (its ellipse again, dashed, with its track relative to the target): from the logged offsets
  of the shadow axis, so its distance from the centre is the site's distance from the centre line (in mas and km,
  "inside" or "outside" the shadow). A star more than 2 shadow widths outside is not drawn (the diagram does not
  zoom out for it); the legend gives its distance.
- `pysyzygos owc-check --markdown FILE`: the full comparison as a Markdown table, by star magnitude (every OWC event
  and PySyzygos's extra events, marked); `--hits FILE` compares a saved hit list (with `--compare-only`).

### Fixed
- Maps (report, favorites): a shadow path across the date line showed a false second path, a straight band
  along one latitude across the whole map (the step from -179.8 to +178.8 deg drawn the long way round). Longitudes
  are now continuous along each line, placed next to the observer. The KML files themselves were right.
- Gaia online check (close and double stars, now also the star's errors): synchronous queries in chunks instead of
  one asynchronous job, whose status polling hung for minutes (October 2026) while the synchronous query answered
  in seconds.
- Search: a target JPL Horizons does not know (e.g. a mistyped asteroid number) stopped the whole run with a
  traceback. It is now skipped with a one-line reason, the others are searched, and the run summary lists it
  (`skipped_targets`).
- `owc-check`: OWC tag words in capitals (e.g. "IBEROC") are no longer taken as part of the asteroid's name.

## [0.14.0] "New Horizons" - 2026-10-08

**Planets and moons** join the asteroids as occulting bodies: Mars to Neptune, Pluto and 91 of their moons, in
their own GUI tab with disappearance and reappearance times. All results now live in one **results database**
(`pysyzygos.db`). Also new: Stellarium pointing, a column file for the CSV downloads, the star limit per run in the
Search tab, and the search corridor in the previews. Nothing to do after updating: an existing `hits_log.csv` and
`favorites/favorites.json` are imported into the database once.

### Added
- **Planets and moons as targets** (`pysyzygos/bodies.py`): `P:Mars`, `P:Jupiter`, ... `P:Neptune`, `P:Pluto` and
  moons such as `M:Io`, `M:Titan`, `M:Himalia`, `M:Triton`, `M:Charon` in the target list (the prefix keeps them
  apart from asteroid numbers; `python -m pysyzygos.bodies` lists them). Positions from JPL Horizons as a small SPICE
  kernel per search window (cached; the same ephemeris as NAIF's satellite kernels, reproduced to ~1 m), radii from
  the planet constants. Events get **disappearance and reappearance times** at the site (`d_utc`, `r_utc`, also as
  contacts in the database); verified: D and R put the star exactly one Jupiter radius from its centre in
  independent geometry. A star covered by a planet disappears, so planets have no drop limit; moons and Pluto
  follow the asteroid rules (drop limit). The light deflection leaves out the target's own planet.
- Satellite table `src/pysyzygos/data/satellites.json`: all 458 moons of Mars to Pluto known to JPL Horizons, with
  radius and brightness (H with the phase removed, H-G law with G 0.5; within ~0.2 mag of published values for the
  major moons, Phobos ~1 mag). 91 can be searched; a missing size or brightness is estimated as for asteroids
  (marked \*); the rest (mostly tiny, recently found moons of magnitude 22-25) have neither. Rebuilt with
  `python -m pysyzygos.bodies build`. Rough 3-sigma path uncertainty by size (15-200 km) for the sigma lines and
  the chance.
- GUI tab **Planets & Moons** (after Pick): per system the planet and its larger moons (radius 150 km or more) to
  tick, one box for its smaller moons; window, star G limit, the moons' minimum drop, Run. Results right in the
  tab as their own list (`bodies_log.csv`, list "bodies" in the database, apart from the asteroid search) with a
  report layout for major bodies: D, closest approach and R at the site, duration, star, sky, shadow distance,
  chance, tools. Previews show the planet and its moons as disks at their size, zoomed to the system, each moon
  marked with a small cyan **+** whatever its size. File and favorite names use `P-Jupiter` (no ':' for Windows).
- Optional offline ephemeris: `pysyzygos setup --planet-kernels` (also asked on a first-time setup) downloads NAIF's
  satellite kernels (Jupiter `jup365.bsp` 1.1 GB, Saturn `sat441.bsp`, Neptune `nep097.bsp`, Pluto `plu060.bsp`,
  Mars `mar099.bsp`), used instead of Horizons when they cover the search window.
- **Stellarium** button next to KStars in the Results and Favorites tables (`pysyzygos/stellarium.py`, any
  system): through Stellarium's Remote Control plugin (port 8090) it sets the event time with the clock stopped,
  the view on the star and the field, and with "KStars/Stellarium: set its location to the event site" the site.
  Shown whenever the GUI serves the report; a click tries and reports. Also `pysyzygos stellarium`.
- **CSV columns file** `csv_exports.py` in the data folder (`pysyzygos/exports.py`, template
  `templates/csv_exports.py`, created at the first download): which columns the CSV buttons of the Pick, Results,
  Planets & Moons and Favorites tabs export, in which order and with which headings. Default: exactly the table's
  columns and values as shown; any raw field of the event record (`"raw:star"`, ...), all of them (`"*"`) or a
  function can be added. UTF-8 with byte order mark for spreadsheets.
- GUI Search and Planets & Moons tabs: **Star G limit** for one run (as in the Pick tab; default from the site's
  telescope, capped at the selected catalog's limit). A search notes when `gaia_local_gmax` in your
  `pysyzygos_config.py` caps the limit below the catalog's (older configs have 13).
- Event preview: the **search corridor** (the strip searched for stars: Earth radius + body radius + reach, at the
  event distance) as dotted lines on both sides of the track, with its half-width in the legend.

### Changed
- **Results database** (`pysyzygos/db.py`): searches and favorites are stored in `pysyzygos.db` in the data folder
  (SQLite, part of Python): every run with its summary, every event, and the favorites. "Start a fresh hits_log.csv"
  became **Start a fresh results list**: a new list (series) begins, the older ones stay in the database instead of
  being deleted. `hits_log.csv` / `bodies_log.csv` and their `.runs.jsonl` are still written after each search, as
  plain-text copies of the current list with consistent columns (the reports and other tools read them). An
  existing `hits_log.csv` and `favorites/favorites.json` are imported once (the latter kept as
  `favorites.json.migrated`).
- The CSV buttons export the table as shown (see the columns file above) instead of the raw log with all columns;
  Results, Planets & Moons and Favorites are exported from the database. The full files stay: `hits_log.csv`,
  `bodies_log.csv`, `favorites/favorites.csv`.
- The KStars location checkbox of the Results tab is now "KStars/Stellarium: set its location to the event site".

### Fixed
- A minimum drop of 0 stopped the search with "math domain error" (now: no drop limit).
- A star limit set for a planet run was capped by `MAG_MIN` (G 13 with older configs), so faint stars were never
  searched; the separate planet star limit is gone, the run's Star G limit applies.
- The asteroid size lookup (SBDB) is no longer tried for planet and moon targets.

## [0.13.0] "New Horizons" - 2026-10-07

A standard Python package now (`pyproject.toml`, code in `src/pysyzygos/`, one `pysyzygos` command; install with
`pip install -e .` or run with `uv run pysyzygos`): **after updating, run `pip install -e .` once** in your virtual
environment, or use uv. New reference information with each event: close and double stars, known asteroid
satellites, earlier occultations; plus the camera list, the data folder setting and several fixes.

### Changed
- Default Gaia catalog G <= 16 (`gaia_dr3_g16`, 2.1 GB download, ~3 GB on disk; enough for most amateur
  telescopes): template `gaia_local_dir`/`gaia_local_gmax`, setup's limit question (Enter = 16) and the pick's
  default catalog. Before, the template capped the star limit at G 13 (`gaia_local_gmax = 13.0`). G 18 stays
  available (`pysyzygos setup --gmax 18`). Your own `pysyzygos_config.py` keeps its values.
- **Standard Python package** (PEP 517/518/621, src layout as PyMovie and PyOTE use): `pyproject.toml` replaces
  `requirements.txt`; the code moved from the project root into `src/pysyzygos/` with short module names
  (`pysyzygos_pick.py` -> `pysyzygos/pick.py`, `pysyzygos.py` -> `pysyzygos/search.py`, ...); imports are
  `from pysyzygos import ...`. One command, `pysyzygos`, starts everything: `pysyzygos` (web interface),
  `pysyzygos setup`, `pysyzygos pick ...`, `pysyzygos search`, `pysyzygos report hits_log.csv`, `pysyzygos owc-check`,
  `pysyzygos gaia ...`, `pysyzygos picks ...` (`pysyzygos --help`; options unchanged); also `python -m pysyzygos`.
  Your data stays where it is: the project folder is the data folder (`PYSYZYGOS_HOME` chooses another one).
  `pysyzygos_config.py` is now your own file there (not in git): it is created from
  `src/pysyzygos/templates/pysyzygos_config.py` when missing, and settings it lacks keep the template's default.
  `sites_example.py`, the logo and the globe's map data moved into the package. Checked: tests on Python 3.10 and
  3.14, a clean install with uv (Python 3.10), and pick (spawn workers), search, report, setup and the GUI run
  through the new command from another folder.
  **Upgrading an existing install:** `git pull`, then once `pip install -e .` in your virtual environment (or
  `.venv/bin/python -m pip install -e .`); start the GUI with `pysyzygos` (`.venv/bin/pysyzygos`) instead of
  `python pysyzygos_gui.py`. If you changed `pysyzygos_config.py`, keep a copy before pulling (git removes the tracked
  file; PySyzygos then recreates it from the template, so copy your changes back in).
- All download and web addresses moved into one file, `pysyzygos/urls.py`, each with its own name (`URL_NAIF_DE440`,
  `URL_JPL_HORIZONS_API`, `URL_MPC_OBSCODES`, ...), so they are maintained in one place. A separate file rather than
  `pysyzygos_config.py`, which reads `sites.py` when imported: setup and the report need addresses without it.
- GUI Site tab: the site list is now the Minor Planet Center's list of observatory codes (ObsCodes.html, ~2700
  observatories, downloaded once into `data/`, not in git; `pysyzygos.geo.mpc_observatories`), searchable by code or
  name. It replaces Occult's site list of 0.12.0, which turned out to hold mainly reference cities. Positions and
  heights come from the MPC parallax constants (WGS84); for old entries with fewer than 5 decimals the height is
  looked up instead.

- Documentation: README table of contents, how to type the commands (uv, pip, alias), where data and settings
  live (data folder, setting, cache, per system); ABOUT.md 3.5 memory and CPU use of the pick (per worker ~0.5 GB +
  ~55 MB per day of window; NumPy threads per worker), 4.1 what Horizons/SBDB hold vs the occultation archive,
  4.2 asteroid satellites; open items for close and double stars (Part 6).

### Added
- Experimental, off by default: **Check OWC** buttons in the GUI's Results and Favorites tabs (`owc_lookup = True` in
  `pysyzygos_config.py`; no GUI switch). They look the events up in OccultWatcher Cloud through the interface of its
  public event pages (`pysyzygos/owc.py`; one request per second, PySyzygos named as the client, only on click) and
  show the prediction feeds and signed-up stations under the asteroid, e.g. "OWC IBEROC · 2 stations", linked
  to the OWC event page (stations with distance and commitment on hover). Matched by the star's Gaia DR3 id, else
  by time; results cached in `owc_cache.json` in the data folder.
- Results and Favorites tables: a **Chance** column, the probability that the shadow covers your site, from the
  offset, the shadow radius and the 1-sigma path uncertainty (JPL Horizons' 3-sigma position uncertainty / 3, else
  `default_sigma3_km`), like Occult's "Rank" but for your site; sortable, details on hover. New hit-log columns
  `path_sigma1_km`, `sigma_source`, `p_site` (events logged before show "—").
- **Asteroid satellites** (`pysyzygos/binaries.py`, `data/binaries.json`: 325 systems from W. R. Johnston's Binary
  Minor Planets Compilation V3.0, NASA PDS 2019, doi:10.26033/bb68-pw96, plus satellites seen in occultations):
  "+moon" / "+2 moons" ("+moon?": only reported in an occultation) after the asteroid in the Results and Favorites
  tables with sizes, distances and periods on hover, a "Satellites" line in the favorites panel, and a dotted
  **satellite zone** on the event maps (KML, report map, globe plot): the primary's shadow plus the largest known
  moon distance and radius, where a moon's shadow can pass (its position is not predicted). ABOUT.md 4.2.
- Favorites: the close/double-star check also for favorites added before it (filled in once at GUI start from the
  local catalog), shown in the favorites table (⚠ after the drop) and as a "close or double star" line in the
  detail panel.
- **Close and double stars** (`pysyzygos/doubles.py`): each event checks the local catalog for neighbours within
  4" (`companion_radius_arcsec`) whose light stays in the camera image, and recomputes the drop with it
  (`mag_drop_blended`; the report shows e.g. "3.61 ⚠ 3.31" with details on hover when the drop is 0.1 mag or
  more smaller). Optional online check after a search (`gaia_online_check`, default on, GUI Search tab): one query to
  the Gaia DR3 archive for all events adds Gaia's double-star hints for the event star (`non_single_star`,
  `ipd_frac_multi_peak`, `duplicated_source`, `ruwe`) and neighbours the local catalog leaves out; skipped when
  offline. New hit-log columns at the end (`blend_*`, `mag_drop_blended`, `double_hint`, `double_check`, `gaia_*`).
  Still open (ABOUT.md Part 6): known-double catalogs, events on stars the catalog drops (RUWE >= 1.4), step events.
- **Earlier occultations** of an asteroid in the favorites panel, e.g. "Occultations (NASA PDS archive, to 2023-12):
  8 events 1991-2021 (1 reliable size, ...); shape-model diameter 107.8 +- 5.6 km (6 events); best profile
  2008-06-06: 119.1 x 101.7 km". From NASA PDS Small Bodies Node "Small Bodies Occultations" V4.0 (Herald, Dunham et
  al., doi:10.26033/ehqs-jp27): a compact extract ships with PySyzygos (`pysyzygos/occultations.py`,
  `data/occultations_pds.json`, 2903 asteroids, 387 kB). Reference only; the prediction's size source is unchanged.
  ABOUT.md 4.1 explains what Horizons/SBDB holds (no chords) and what the archive adds.
- GUI Site tab: **Sensor (cameras)** list next to the MPC observatory list: 21 sensors common in occultation work, one
  entry each as "Sony IMX174: 11.34 x 7.13 mm, 1936 x 1216 px of 5.86 um (ZWO ASI174MM / MC, QHY174M-GPS, ...,
  DVTI+CAM 174)", with the ZWO, QHY, ASTRID, DVTI+CAM, Seestar and Unistellar cameras built with them, plus analog
  video formats. Searchable by sensor or camera name (e.g. "174", "QHY600", "ASTRID"); picking one fills sensor width
  and height (computed from pixels x pixel size; `pysyzygos/cameras.py`). The Site
  form now has MagAdjust next to the focal length, and sensor width, height and detection frames in one row.
- **uv support** (as PyMovie and PyOTE): `uv run pysyzygos` in the PySyzygos folder installs Python 3.12
  (`.python-version`) and the exact package versions of `uv.lock` (Linux, macOS, Windows) into `.venv` by itself;
  then `uv run pysyzygos setup` and `uv run pysyzygos`. README: install steps for uv on each system (also from the
  GitHub ZIP, without git). The pip way still works.
- README: **Windows, step by step (with uv)**: installing uv, the ZIP (or git), a folder outside OneDrive, setup,
  start, an optional `PySyzygos.bat` start icon, updating and removing. Not yet tested on Windows.
- **Data folder setting** for installed copies (pip/uv without a clone): the first `pysyzygos setup` asks where to keep
  the data (Enter = `~/PySyzygos`) and saves the choice in the system's settings folder (Linux
  `~/.config/pysyzygos/home`, macOS `~/Library/Application Support/PySyzygos/home`, Windows `%APPDATA%\PySyzygos\home`);
  `pysyzygos setup --home <folder>` changes it (for a clone too; files are not moved, setup says if the old folder
  holds your data). A clone keeps using its own folder; `PYSYZYGOS_HOME` still sets it for one run. The folder in use
  and why: `pysyzygos setup --status`, the GUI's About box and start-up line.
- Pick: the asteroid's H in `pick_events.csv`, the saved picks and the Pick tab table (the "H below" limit is the
  most common reason an asteroid is missing from a pick).
- GUI Pick and Results tabs: a **CSV** button downloads the selected saved pick's events, or the search results
  (`hits_log.csv`, downloaded as `hits_<site>__<start>_<days>d.csv` from the last run, like the saved picks).
- GUI Pick tab: **Star G limit** (left of "H below"), the pick's star limit, computed from the site's telescope (as "Stars searched
  to G" in the Site tab) and capped at the selected catalog; it can be changed for one run (`--cam-limit`). Before,
  the GUI pick used the config's `MAG_MIN`, which `gaia_local_gmax` can cap lower than the site allows.
- GUI Site tab: **Add as new site** next to the MPC list: adds what the map and form show as a new site to the site
  selector and saves it at once (it is then selected for all runs).
- GUI Site tab: **Remove site** deletes the site selected at the top right from `sites.py` (asks first, saves at
  once; the last site cannot be removed; if it was the default for command-line runs, another site becomes it).
- Results, Favorites and Pick tables: an **\*** after the asteroid name marks a size estimated from H with an
  assumed albedo (no measured diameter; uncertain by a factor of about 1.7); hover text and a note below the table.
- Favorites detail panel: a **shape and rotation** line (axes from SBDB `extent`, rotation period, pole, taxonomic
  type) where SBDB has them. Favorites get SBDB's full per-object record once (`pysyzygos.sbdb.get_full`; the pick
  tool's bulk rows hold only size fields); older favorites when the GUI starts.
- Site key `mpc_code` (the official MPC observatory code), a **MPC code** field in the GUI Site tab (filled in when
  an MPC observatory is picked), shown in the report header and kept in the run summary.

### Fixed
- A minimum drop of 0 (no drop limit) stopped the search with a math error in the star limit; it now means "no cap".
- Web lookups with Python's standard library (OWC check, place/elevation/IP lookups and the MPC list, the full SBDB
  record for favorites, the pick's SBDB download) failed on Python installations without certificate authorities
  (often macOS: "CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate"), while the browser worked. They
  now use certifi's list (installed with requests) via `pysyzygos/net.py`. OWC check failures name the request and
  the error in the GUI log.
- Results and Favorites tables were wider than the page (the right side looked cut off; its scroll bar was only at
  the table's end): tool buttons and column headings may wrap, the asteroid name and offset too, tighter cell
  padding, the calculation-time column dropped (it stays in `hits_log.csv`), and on windows narrower than about
  1180 px the favorites' Note and Added columns are hidden (both are in the detail panel). Both tables fit a
  1280 px window.
- GUI: the Favorites table's height (drag the corner) was sometimes restored as a sliver after a restart: it was saved
  on every size change, including the box's minimum height while the tab was laid out. Now it is saved only after
  you drag, as a share of the window height, and restored only between 25 and 92 % of the window (else the
  default, 60 %). The Results report (default 75 %) and the Pick table (55 %; all rows in one scrollable box instead
  of pages of 15) got the same resizable box, each remembered separately in the browser.
- Favorites tab: the check boxes' mass actions (**Remove**, **Set status**, the "selected" count) did nothing since
  0.12.0: the times selector's script variable `sel` replaced the selection helper `sel()` of the same script
  (seen as "cannot remove a favorite"). Renamed; the favorites test now guards against it.
- README: the logo at the top pointed to its old place in the project root (moved into `src/pysyzygos/`).
- GUI Favorites tab: the **CSV** download was saved as "true.csv" (the link's `download` attribute); it is now a
  button like in the Pick and Results tabs and saves `favorites_<date>.csv`.
- Pick tool with a star limit above G 15 (now easy to reach with the GUI's **Star G limit** field): the deeper
  bright-star index it needs (`bright_G16.0.v2.npy`, ...) was built by every worker at once, each reading the whole
  catalog into memory, so the system ran into swap and the browser stalled. The pick now builds a missing index once,
  before starting workers, and the build is low-memory (three passes through a memory-mapped file; peak about one
  catalog file or block instead of the whole index). Same index as before (checked on G <= 15: identical).
- GUI: when the browser page was lost during a run (stalled, closed, reloaded), the GUI stopped reading the run's
  output, so the process blocked and every later run was refused as "already in progress". Output is now read to the
  end without the page (results still go to their files, e.g. `picks/`); the page reconnect timeout is 60 s.
- Setup with an unreachable or blocked address (offline, server down, proxy or firewall): instead of a traceback it
  stops with a message (the address, the proxy setting `https_proxy`, rerun to resume, the other catalog source,
  copying files from another computer). Kernel downloads use `curl -f` into a `.part` file (before, a proxy's error
  page or a broken download was saved as the kernel); a failed refresh of the Earth orientation file keeps the older
  copy. The ESA build detects a proxy page instead of the file listing, skips a file that fails after its retries
  (the rerun fetches it) and stops early when the first files all fail.
- Pick tool: events near sunrise or sunset (or near the altitude limit) could be lost. A candidate was kept only if
  the asteroid was visible at the sample of its Earth-centre time estimate, but the event at the site can be 10-40 min
  from it (e.g. 539175 on 2026-10-09: estimate 06:00 UT with the Sun at +4 deg at Test site 3, real event 05:26 UT with
  the Sun at -1.6 deg). A candidate is now kept if the asteroid is visible anywhere in its solver window, as in the
  search; the exact star and Sun altitude at the solved time are checked as before.
- GUI Site tab: after picking a second MPC observatory, the proposed site name kept the first one, so **Add site**
  stored e.g. Trieste's position under "000 Greenwich"; the name now follows each pick (a name you typed is kept).
  Adding a site no longer overwrote its description with the site name.
- `linux_install.sh`: ran `.venv/bin/activate` as a command (no effect), so `pip install` went to the system Python
  (refused as "externally-managed-environment" on Debian/Ubuntu) and setup and GUI ran without their packages. It now
  calls `.venv/bin/python` directly, finds `python3`, stops at the first error, hints at `python3-venv`, and can be
  rerun.

## [0.12.0] "New Horizons" - 2026-10-05

### Fixed
- Pick tool with several workers on Linux with Python 3.13 or older: workers were started with "fork" and inherited
  the parent's open SPICE kernel files, so parallel reads of `de440.bsp` collided (SPICE(RECORDNOTFOUND) "corrupted
  DAF", SPICE(INVALIDRADIUS)); seen with 14 workers on a 28-thread server. Workers now always start with "spawn" and
  open their own kernels (Python 3.14 and macOS were not affected). Reproduced with `--mp-start fork` and 12 workers,
  fixed with the default spawn. `--mp-start` (spawn, forkserver, fork) is kept for diagnosis.
- Results and Favorites tables: sorting by Asteroid is numeric by its number (20 before 100), not alphabetic.

### Added
- GUI Site tab: **Occult/OWC site list**, a searchable list of Occult's ~800 reference places and observatories
  (InstallSites.zip from occultations.org, downloaded once into `data/`, not in git; `pysyzygos_geo.occult_sites`).
  Picking one sets position, elevation and description and proposes it as a new site name (**Add site**).
- Favorites table: a **times** selector shows the event times in UT (default), in this computer's time zone
  (Local) or in each event site's time zone (Site, e.g. "2026-Oct-12 00:47:46 GMT+2 (Zurich)"), with daylight saving
  time; remembered in the browser, sorting unchanged. Site time zones are looked up once per site (Open-Meteo,
  `pysyzygos_geo.timezone`) when a favorite is added, and for older favorites when the GUI starts.

### Changed
- GUI: the start date of the Pick and Search windows defaults to today (UTC) instead of `ct` from
  `pysyzygos_config.py` (which stays the default for command-line runs).

## [0.11.1] "New Horizons" - 2026-10-05

First GitHub release with a Zenodo DOI: 10.5281/zenodo.23149372 (this release; all versions:
10.5281/zenodo.23149371). Tags `V0.11.1-NewHorizons` and `V0.1.11-NewHorizons` (same commit).

### Fixed
- Globe plot, color style: land masses mostly on the far side of the Earth could flood the visible disk with land
  colour (e.g. Africa/Eurasia when the view is centred on the Americas or the Pacific). Land is now drawn with an
  extended orthographic projection (the far side continues beyond the disk edge) clipped to the disk; a land mass
  containing the far-side point is detected by its orientation and filled as the outside of its outline. Checked on
  nine views around the globe and on the reported event (84851, 2026-10-18).

## [0.11.0] "New Horizons" - 2026-10-04

The code name: PySyzygos's orbits come from JPL Horizons, and the New Horizons mission measured its flyby target
Arrokoth beforehand with stellar occultations observed around the globe.

### Added
- Globe plot (`pysyzygos_globe.py`): an Occult-style event plot per event, `maps/<event>_globe.svg`. The whole Earth
  as seen from the star at the event time with the shadow path (centre line, shadow limits, 1- and 3-sigma limits,
  minute marks), the shadow axis off the Earth, the site, and a header with Occult's parameter set (star position as
  used and of date, durations, time per km and per mas, drop, Sun and Moon, 1-sigma error, asteroid size, parallax,
  hourly motion) plus a 2 deg star chart. Style `"color"` (sea, land, night side, like OWC's globe) or `"lines"`
  (black on white, like Occult). Config `write_globes`, `globe_style`. Checked against Occult's plot of 30819.
- `data/ne_110m_earth.json`: coastlines, borders and land from Natural Earth 1:110m (public domain).
- **Globe** button in the Results and Favorites tables, a Globe link in the favorites detail panel; favorites keep
  their own copy (and pick it up from `maps/` for older favorites).
- Links in the tables: the asteroid name to the JPL Small-Body Database, the star magnitude to its Gaia DR3 record
  in VizieR.
- GUI **About** box (header): logo, version and code name, author, purpose, credits, licence, GitHub link. Project
  facts (`__codename__`, `__author__`, `__copyright__`, `__license__`, `__url__`) in `pysyzygos_version.py`.
- `CHANGELOG.md` (this file).

### Changed
- Report and favorites keep the preview (`<event>.svg`) and the globe plot (`<event>_globe.svg`) strictly apart.

## [0.10.0] - 2026-10-04

### Added
- Astrometric corrections of the star direction (`pysyzygos_astrometry.py`), applied once per candidate in the
  search: stellar parallax (Gaia parallax) and the gravitational light deflection by the Sun, Jupiter and Saturn
  (as star minus asteroid). Switches `star_parallax`, `light_deflection` (config and GUI Search tab, both on by
  default; off reproduces the 0.9.0 results exactly). Log columns `corr_parallax_mas`, `corr_deflection_mas`; the
  report header shows which corrections were on. Against Occult's printed star positions the difference dropped
  from 4.52 to 0.90 mas (16556) and is 0.29 mas near opposition (30819). Paths move by up to ~10 km.
- `pysyzygos_owc_check.py --sea-level`: our side at elevation 0, as OWC online computes (it ignores the site
  height; up to ~0.9 km across the track at a 1000 m site).

### Fixed
- `pysyzygos_owc_check.py` silently skipped OWC events marked with the Sun's altitude (twilight events,
  "sun symbol -5 deg"); it now reads them and sets the Sun limit to match.

## [0.9.0] - 2026-10-04

First numbered version (`pysyzygos_version.py`; GUI header, run summary, report, picks, favorites and `--version`
show it). It collects the work since the first commit:

- 2026-09-28: the search script (`pysyzygos.py`): SPICE-based exact closest-approach solver in the fundamental
  plane, Gaia stars, hit log, asteroid name lookups.
- 2026-09-30: configuration file and observing window, Moon information, automatic refresh of the Earth orientation
  kernel, KML shadow paths, the HTML/Markdown report with an embedded map, the all-asteroid pick tool.
- 2026-10-01: the local Gaia DR3 catalog and the corridor search (fast, offline), observing sites in `sites.py`.
- 2026-10-02: run statistics, extinction, automatic site setup, `--gmax`, the NiceGUI web interface, the logo.
- 2026-10-03: the ready-made catalogs on Zenodo (doi:10.5281/zenodo.23113337) with setup asking for the limit and
  the source, saved picks per site and window, KStars pointing (Linux), the favorites list (status, notes, CSV,
  mass actions, map and preview copies), 1-sigma path lines, star-field previews with density dimming, Earth
  orientation coverage in the report header, progress output for long downloads, OWC reference comparisons.
- 2026-10-04: GPL-3.0-or-later licence, `CITATION.cff`, `CONTRIBUTING.md`, references and acknowledgements.

[Unreleased]: https://github.com/pyzahl/PySyzygos/compare/v1.11.0...main
[1.11.2]: https://github.com/pyzahl/PySyzygos/compare/v1.11.0...main
[1.11.1]: https://github.com/pyzahl/PySyzygos/compare/v1.11.0...main
[1.11.0]: https://github.com/pyzahl/PySyzygos/compare/v1.10.0...v1.11.0
[1.10.6]: https://github.com/pyzahl/PySyzygos/compare/v1.10.0...v1.11.0
[1.10.5]: https://github.com/pyzahl/PySyzygos/compare/v1.10.0...v1.11.0
[1.10.4]: https://github.com/pyzahl/PySyzygos/compare/v1.10.0...v1.11.0
[1.10.3]: https://github.com/pyzahl/PySyzygos/compare/v1.10.0...v1.11.0
[1.10.2]: https://github.com/pyzahl/PySyzygos/compare/v1.10.0...v1.11.0
[1.10.1]: https://github.com/pyzahl/PySyzygos/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.9.3]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.9.2]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.9.1]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.9.0]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.8.5]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.8.4]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.8.3]: https://github.com/pyzahl/PySyzygos/compare/v1.8.2...v1.10.0
[1.8.2]: https://github.com/pyzahl/PySyzygos/compare/v1.8.0...v1.8.2
[1.8.1]: https://github.com/pyzahl/PySyzygos/compare/v1.8.0...v1.8.2
[1.8.0]: https://github.com/pyzahl/PySyzygos/compare/v1.7.0...v1.8.0
[1.7.1]: https://github.com/pyzahl/PySyzygos/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/pyzahl/PySyzygos/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/pyzahl/PySyzygos/compare/v1.5.1...v1.6.0
[1.5.2]: https://github.com/pyzahl/PySyzygos/compare/v1.5.1...main
[1.5.1]: https://github.com/pyzahl/PySyzygos/releases/tag/v1.5.1
[1.5.0]: https://github.com/pyzahl/PySyzygos/compare/v1.4.0...v1.5.1
[1.4.1]: https://github.com/pyzahl/PySyzygos/compare/v1.4.0...main
[1.4.0]: https://github.com/pyzahl/PySyzygos/releases/tag/v1.4.0
[1.3.2]: https://github.com/pyzahl/PySyzygos/compare/v1.3.0...main
[1.3.0]: https://github.com/pyzahl/PySyzygos/releases/tag/v1.3.0
[1.2.0]: https://github.com/pyzahl/PySyzygos/releases/tag/v1.2.01
[1.1.1]: https://github.com/pyzahl/PySyzygos/releases/tag/v1.1.1
[1.1.0]: https://github.com/pyzahl/PySyzygos/releases/tag/v1.1.0
[1.0.0]: https://github.com/pyzahl/PySyzygos/releases/tag/v1.0.0
[0.15.0]: https://github.com/pyzahl/PySyzygos/commits/main
[0.14.0]: https://github.com/pyzahl/PySyzygos/commits/main
[0.13.0]: https://github.com/pyzahl/PySyzygos/commits/main
[0.12.0]: https://github.com/pyzahl/PySyzygos/commits/main
[0.11.1]: https://github.com/pyzahl/PySyzygos/releases/tag/V0.11.1-NewHorizons
[0.11.0]: https://github.com/pyzahl/PySyzygos/commit/5abc5f6
[0.10.0]: https://github.com/pyzahl/PySyzygos/commit/0047057
[0.9.0]: https://github.com/pyzahl/PySyzygos/commit/a2d5c21
