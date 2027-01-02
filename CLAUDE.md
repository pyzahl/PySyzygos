# PySyzygos: project notes for Claude Code

Portable occultation predictor in Python. Finds asteroid occultations of Gaia stars for one observer site. Called
PyOccult up to 0.18.0; renamed PySyzygos in 1.0.0 (2026-10-14; Greek sýzygos "yoked together", root of syzygy: observer,
asteroid and star in one line; explained in README top, ABOUT.md intro, GUI About box, CITATION.cff). Never describe it
as a replacement, successor, port or derivative of Occult or OWC; they are only references for comparing results
(VERIFICATION.md, literature). GitHub: github.com/pyzahl/PySyzygos (old PyOccult address forwards). Not "PySyzygy":
rodluger/pysyzygy (transit code) owns that PyPI/import name. Read `ABOUT.md` for the computations and sources,
`README.md` for usage.
- Old names (transition, 1.0.0): `home.legacy_env` (PYOCCULT_* -> PYSYZYGOS_* via setdefault), `home.legacy_pointer`
  (old settings file copied once), `home.LEGACY_DEFAULT` (~/PyOccult kept if it exists), `home.legacy_files(HOME)`
  called by config.py (pyoccult_config.py -> pysyzygos_config.py with names replaced, original as .pre-1.0;
  pyoccult.db(+wal/shm) -> pysyzygos.db), cleanup lists the old names. tests/test_home.py. Remove after a while.

## Files
- Layout (since 2026-10-06): PEP 621 package, src layout like PyMovie/PyOTE. `pyproject.toml` (setuptools, version
  from `pysyzygos.version`, dependencies, entry point `pysyzygos = pysyzygos.__main__:main`); code in `src/pysyzygos/`
  (paths below are relative to `src/`); install `pip install -e .` (later: uv). Imports are `from pysyzygos import x`,
  never file paths. `pysyzygos/home.py`: `HOME` = data folder, first match: env `PYSYZYGOS_HOME`; the saved setting
  `home.POINTER` (Linux `~/.config/pysyzygos/home`, macOS `~/Library/Application Support/PySyzygos/home`, Windows
  `%APPDATA%\PySyzygos\home`; written by `pysyzygos setup --home <dir>` or setup's first-run question); the checkout
  root (pyproject.toml); else `~/PySyzygos` (`home.SOURCE` says which; stdlib only, no platformdirs). The dispatcher
  creates HOME except for `setup`, which chooses it first (`choose_home`, module level, before config). `PKG` (package dir: logo, `data/ne_110m_earth.json`, `templates/`). Every command
  chdirs to HOME, so data paths in the config stay relative (kernels, catalogs, sites.py, maps/, picks/, ...).
  `pysyzygos/__main__.py`: dispatcher `pysyzygos [command] ...` (no command = GUI; `COMMANDS` maps names to modules).
  It imports the module and calls `main()`, so functions sent to spawn workers (pick, gaia build) pickle as
  `pysyzygos.<module>.<fn>`; never run those modules via runpy as `__main__`. Exception: `search` (not import-safe)
  runs via `runpy.run_module(..., run_name="__main__")`. The GUI starts runs as `[sys.executable, "-u", "-m",
  "pysyzygos", <command>, ...]` with `PYSYZYGOS_HOME` and `PYTHONPATH` set. Tests put `src/` on sys.path.
- uv (2026-10-06): `uv run pysyzygos` in a clone (or unpacked ZIP) creates `.venv` with `.python-version` (3.12) and the
  pinned set of `uv.lock` (universal: Linux/macOS/Windows; 94 packages). After any change to `dependencies` run
  `uv lock` and commit `uv.lock`; `uv run --locked ...` fails if the lock is stale. Tested on Linux only so far.
- `pysyzygos/config.py`: loader. Runs `templates/pysyzygos_config.py` (defaults), then the user's `HOME/pysyzygos_config.py`
  (gitignored; copied from the template if missing) into this module's globals, so older user files get new keys.
  Puts HOME on sys.path (sites.py, targets.py) and templates/ (sites_example for old config copies).
- `pysyzygos/version.py`: the one place for `__version__` and `__codename__` ("Beyond Horizons" since 1.1.0, before "New Horizons"; changes at major
  milestones), `__author__`, `__copyright__`, `__license__`, `__url__` (GUI About box). Releases: GitHub tag `vX.Y.Z` (matching
  `__version__`) -> Zenodo DOI automatically; concept DOI 10.5281/zenodo.23149371 (README badge, CITATION.cff `doi`);
  v1.0.0 (first as PySyzygos) = 10.5281/zenodo.23381498; Zenodo followed the GitHub rename by itself.
  v1.1.0 = 10.5281/zenodo.23407110 (2026-10-16; the webhook timed out while Zenodo was down, archived later).
  v1.2.0 was released as tag `v1.2.01` (2026-10-16; tag v1.2.0 points one commit too early, at 1.1.1 code).
  v1.8.2 (2026-12-03): a special intermediate release for Gaia DR4 (user's decision; patch versions are normally
  not released): tag, Zenodo, PyPI, Windows setup and both PDFs like an x.y.0; CHANGELOG [1.8.1] and [1.8.2] both
  compare v1.8.0...v1.8.2 (1.8.1 was not released on its own).
  v1.10.1 (2026-12-12): published to PyPI by hand, out of release (user's decision: Windows setup and PyPI installs
  get the post-release fixes): `gh workflow run pypi.yml --ref main -f target=pypi`, no tag, no GitHub release, no
  Zenodo DOI; CHANGELOG [1.10.1] compares v1.10.0...main. PyPI's project JSON is cached for minutes (the version's own
  /pypi/pysyzygos/<v>/json shows it at once).
  v1.11.0 = 10.5281/zenodo.25315145 (2026-12-17; GitHub, PyPI, Windows setup file and both PDFs checked).
  v1.5.0 was never tagged: v1.5.1 (2026-10-30) is the release after v1.4.0 and carries 1.5.0 (CHANGELOG
  [1.5.0] links the compare v1.4.0...v1.5.1).
  Before each 1.x.0 release (user, 2026-12-03): bring docs/manual and README (+ OBSERVATION-MANAGER,
  SERVER_MODE where affected) in step with the release's CHANGELOG and retake the screenshots of changed GUI parts
  (throwaway GUI + made-up Sardinien site, never real sites or paths; example events: Didymos 2026-04-16).
  Each 1.x.0 GitHub release also carries docs/math/pysyzygos_math.pdf as an asset (`make` in docs/math: formula
  check + build; the PDF is not in git, decided 2026-10-20: a committed PDF goes stale).
  With each such release update the PDF links at the top of ABOUT.md (tag in the URL and the link text; now v1.11.0: the math
  slides and, since 1.8.0, the user manual docs/manual/pysyzygos_manual.pdf; both attached to the release). The README
  links the manual near its top and in its contents through releases/latest/download/pysyzygos_manual.pdf (always
  the newest release's asset: no edit per release).
  GitHub releases (tag -> Zenodo DOI) only for 1.x.0 (user's rule, 2026-10-19: not too often); patch versions
  (1.3.2, ...) are only committed, users get them with git pull / the update.
  PyPI (decided 2026-11-21, first upload with 1.6.0, 2026-11-25): only the x.y.0 releases, with the Zenodo DOI;
  `.github/workflows/pypi.yml` publishes on a GitHub release (trusted publishing, no token; checks tag == version;
  manual run to TestPyPI); the PyPI page is `PYPI_README.md` (pyproject `readme`; absolute links only, short, links
  to the GitHub README). The developer version stays the git clone. Install kinds (`selfupdate.install_kind`):
  git (clone: pull), pypi (site-packages without direct_url.json: `upgrade_command` = uv tool upgrade / pipx
  upgrade / pip -U, or `uv pip --python` where the venv has no pip; status from URL_PYPI_JSON, changelog entries up
  to the PyPI version from URL_CHANGELOG_RAW), zip (a source folder without .git, `source_dir`: release link only). Every version increase gets a
  `CHANGELOG.md` entry (Keep a Changelog style, newest first) (semver; keep CITATION.cff `version` and the README line in step);
  every module imports it, tools have `--version`, GUI header, run summary/report, picks and favorites record it.
- `pysyzygos/search.py`: main search script. Kernel setup runs at import time (not import-safe). Driver is the `__main__` block.
  Split 2026-12-15 (user: keep the search entries and their math, move the helpers out): search.py keeps the
  kernel prologue, the observer set-up, the solver (besselian_offsets, star_test, earth_point, ground_distance,
  observable, event_context/metrics, contact_times), handle_star, finish_pending, wrap_steps, run_summary/warnings,
  the drivers. Helpers in import-safe modules, imported into search.py under the same names (notes below saying
  `search.<fn>` mean these): `targetorbits` (Horizons SPK cache/download/fallbacks, horizons_up, NIMA, search_bodies,
  load_orbit), `targetinfo` (get_asteroid_name, sbdb_phys, get_asteroid_size + _occultation_size/_shape_range,
  asteroid_class, prefetch_sizes, apparent_mag_HG), `pathsigma` (path uncertainty caches, prefetch_sigmas,
  target_sigma1_km, across_sigma_km, reach_widening, reach_for, with_nss_sigma), `searchstars` (windows-mode Gaia
  cone, online_double_check, star_info_check), `searchmaps` (write_preview, write_globe, save_path_debug, site_lle,
  other_bodies). Run state in `searchstate.py`: containers (WARNINGS, NOTED, OLD_ORBITS, SKIPPED, _loaded, NIMA_USED,
  REACH, SIGMA_FUT, BODIES, OBSERVER_EPHEM, ...; imported by name, changed in place, never rebound), `_site`, run_note,
  and the scalars the helpers read as `S.<name>` (config, SITE_BODY, SURFACE, CENTER, SPACE, LOCAL_ONLY, EARTH, LOCAL,
  DB, T_START): search.py's `_share_state()` copies them after every place it sets one. A new scalar a helper needs:
  add it there. Tests import the helper modules and set stand-ins on them (test_orbit_cache, test_local_only,
  test_sizecache, test_designations); test_patch still execs search.py's excerpt with the helpers added to its ns.
  Checked: all 78 functions identical by AST (only the three cache_dir defaults now None -> config cache_path at
  call time); observer baseline A, B, C, I identical (owc_refs/observer_baseline/out_presplit vs out_split).
- `sites.py` (private, not in git, in HOME; layout `pysyzygos/templates/sites_example.py`): named observing sites with view (min_alt, max_sun_alt,
  reach_km) and equipment (aperture_cm, frames, mag_adjust, extinction, ...); `pysyzygos_config.py` derives `LAT`, `LON`,
  `ELE`, `MIN_STAR_ALT`, `MAX_SUN_ALT`, `MAG_MIN`, `pick_*` from `default_site` or env `PYSYZYGOS_SITE`. Never put real coordinates in tracked files.
  Env `PYSYZYGOS_CATALOG=<folder>` overrides `gaia_local_dir` for one run (GUI header selector sets it).
- `pysyzygos_config.py` (user file in HOME, not in git; template `pysyzygos/templates/pysyzygos_config.py`): run config (targets, window, site, thresholds). Optional: `map_dir`, `min_mag_drop`, `search_mode` (`corridor`/`windows`), `corridor_step_s`,
  `gaia_local_dir` (required by corridor mode), `gaia_local_gmax`.
- `pysyzygos/paths.py`: shadow ground track (centre, limits, 3-sigma) as KML. Lines at height 0 on WGS84 (Occult's);
  `height_km=` adds 'center_height' (surfpt on a+h, c+h: the height-h surface to < 1 cm up to 5 km; search passes ELE,
  KML "Center line at site height (N m)", report LINE_STYLES first match wins); `height_shift_km` = h/tan(alt)
  towards the star's azimuth, across the ground track (direction from the axis's ground points at et -+ 30 s) ->
  record `height_shift_km` (end; + = A side), report `height_text` (shadow cell title), favorites "Site height
  shift". Checked 2026-10-22: 0.533 vs 0.535 km measured between the lines (2000 m, alt 75 deg).
  Limit lines (2026-10-27, PD.3): offset across the motion RELATIVE TO THE GROUND POINT (v - v_G), not the geocentric
  n (sites on the old lines passed closer: Phaethon -306 m at 500 km); started from the previous sample's direction
  (`last_n`), refined to 1 cm (LIMIT_PASSES max 5); ~+0.13 s per path. Consistency check part 1b tests the lines'
  closest approach. `ground_point` (PL.2/PL.3, shared with earth_point, height_shift_km), `bary_velocity`.
  Ground distance (FP.3): `paths.ground_scale(v_rel, star, up)` = 1/sqrt(1-(n.u)^2); `search.ground_distance` takes
  it halfway to the center line (7 m at 100 km) -> record ground_scale, ground_dist_km, ground_margin_km (end, in
  finish); report `DISTANCE` ("ground" default | "plane"; --distance; DIST_NOTE/DIST_HEAD; e miss/margin = shown,
  miss_p/margin_p = plane for chance, sigma_text, chord; `dist_text` hover); GUI System `pg.sys_dist` ->
  `pg.set_distance` (gui_state shadow_distance, report.DISTANCE in-process, rebuild both pages), `gui_common.dist_args`
  for report runs; db.HITS ground_dist. Reach stays a plane distance.
- `pysyzygos/reach.py` (1.5.4, 2026-11-14/15, user's request after (612533) 2002 XV93: shadow 406 km, 1 sigma
  ~2,800 km, dropped at a site 2,061 km off): the reach counts from the path's n-sigma limit: kept if min_distance <
  r + n sigma1 + reach (n = config/site `reach_sigma` 0..3, template 1; 0 = the old r + reach), for EVERY target
  (a first size rule was dropped after a Horizons sample: 3 sigma > 50 km for ~90 % of main-belt asteroids < 50 km;
  user: "the only correct way"; and: "only acceptable slips are for the vast number of MBAs, document it": ABOUT
  2.7.1). sigma1 = ACROSS the track (search `across_sigma_km`: Horizons/NIMA ellipse + star circle,
  `ellipses.across_track` on `motion_on_sky`; ~0.5 x RSS) for lines, chance and reach; record path_sigma_rss_km.
  Groups (reach.py): main = compromise (pick PICK_SIGMA_MAS 200 at the distance, search cap CAP_KM 5000, whole-Earth
  pre-screen edge EDGE_KM only); all others never cut: search uncapped (`cap_for(far, group)`), pick screens them past
  any pre-screen and uses `allowance_km` = TABLE_FACTOR 1.5 x the sigma table's value (`sigmatable.py`, `pysyzygos
  sigmas build|status`, HOME/sigma_table.json (gitignored), Horizons RSS/3 per number, 2 threads, resumable, entries
  > 30 d asked again; GUI System button `pg.sys_sigmas`; ~25,000 numbers, ~1 h; missing: GUI `pg.sigma_ask` once
  at the first pick (gui_state sigma_asked), setup `sigma_step` in a tty / `--sigmas`, status line), else NEAR_SIGMA_KM 5000 / far
  (TNO, 'other', a > FAR_AU 5.5) FAR_SIGMA_KM 150000; whole-Earth builds widen non-main rows by N_MAX x allowance
  (r_test; events keep r_km). search: `prefetch_sigmas` (after the orbit downloads, unwrapped paths.path_error,
  cache PySyzygos_path_sigma.json per target|day; `save_sigmas`), `reach_widening` (pass 1: `target_sigma1_km`
  x 1.2 + STAR_CAP_MAS star -> corridor margin), `reach_for(row)` per candidate -> star_test's reach and the map
  condition; finish -> `reach.fields` (end of record). pick and prescreen build: rows 'sig1' from the table (pick
  WARNING without one); pick force-screens non-main rows past a pre-screen only if its meta version < 1.5.4 (first
  table 2026-11-15: 24,983 entries in 70 min, 78 beyond the fixed allowance; force-screening costs ~+25 s),
  site_numbers opt 'widening' {number: allowance at `delta_max_km`} -> per-event reach arrays in near_site /
  site_mask; opt 'only' = the pick's numbers after groups/range minus force-screened ones (none left: no site test),
  near_site in NEAR_BLOCK blocks (2026-11-19: 13.8 GB peak -> 2.5 GB; systemd-oomd had killed Firefox). Regional builds `reach_sigma` (default 3; meta), check(): a smaller n does not fit. Checked 2026-11-15
  (400 targets, 3 d): hits 200 (n 0) -> 246 (RSS) -> 226 (across), 25 s cached. db.HITS reach_n, reach_dist; report
  `reach_badge`; GUI SITE_KEYS reach_sigma. min_distance unchanged. tests/test_reach.py.
- `pysyzygos/report.py`: `hits_log.csv` (+ last run of `hits_log.runs.jsonl` for the header) to HTML/Markdown with an embedded Leaflet map. Standard library only.
- `pysyzygos/pick.py`: event finder over all asteroids (OWC-style) for a window; writes `pick_events.csv` and
  `targets.py`, and saves both per site + window in `picks/` (`pysyzygos/picks.py`; pysyzygos/search.py with
  `targets_source = "auto"` uses the newest saved pick of its site covering the search window; an explicit
  `targets` override sets `"list"`). Engine `pysyzygos/screen.py` (site solve, OWC observability formula; no min duration since 1.5.1, user: keep any short dip, as picks and pre-screens may be shared; the SEARCH applies the site's min_dur_s on the nominal duration (handle_star, after the drop check; 2026-11-23: between 1.5.1 and then no step applied it); `--prescreen all|none` = full screen), orbits `pysyzygos/orbits.py` (SBDB full-precision
  elements + planets, RK4, ~0.01" vs Horizons; 1.5.1: `step_for` halves the 0.5 d step down to 0.5 x (q/1 AU)^1.5
  and the Sun's 1PN term (`_accel(..., v)`): Phaethon q 0.14 was 9,200 km off after its 2026-09 perihelion, the
  pick and all pre-screens missed its events; pre-screens built before miss such events), stars `BrightIndex` (G <= index_gmax(cam_limit) = max(15, ceil(limit)), cells sorted by G; a missing one is
  built by `run_screen` in the parent before the workers start, low-memory via a memmap). Worker processes; chunk
  size and workers from the free memory (`prescreen.plan_chunks`, MEM_FRAC 0.6; 2026-10-27: a fixed 2000 took ~8 GB
  per worker for 100 days and the OOM killer broke the pool).
- Asteroid groups (2026-10-25, user + a colleague's request for high-value targets): `picks.GROUPS` / GROUP_NAMES
  (main MBA/IMB/OMB, trojan TJN, marscross MCA, neo APO/AMO/ATE/IEO, tno TNO, other = any other class), `group_of`,
  `parse_groups` (in the light picks.py: describe() names them; pick.py imports them). SBDB_FIELDS + pha, sats
  (the cache refetches when fields are missing). build_rows rows: cls, group, pha, sats; pick `--groups` filters
  after the pre-screen; pick CSV columns class, pha, sats (end); targets.py header "# asteroid groups:", pick_meta
  groups. Pre-screens (2026-10-26): `picks.selection` (groups or None = all, a_min/a_max/a_exclude), `restricted`,
  `select_rows`, `selection_text`/`_tag`, `selection_covers(built, want)` (groups subset, a range inside; else
  problems) -> prescreen build(selection=) filters rows, meta keys groups/a_*, settings 'selection' only when
  restricted (old partials resume), default name global-<tag>; check() adds selection_covers(meta_selection(meta),
  opt['selection'] (missing = all)); pick passes it; SHARE_KEYS; GUI: no new controls, `pg.selection_args` (pick and
  pre-screen build), `pg.selection_now` (fit check; groups_changed refreshes it). Orbit class in results (2026-10-26): sbdb entry phys '_class' (value code, title
  name, neo, pha; always set by entry_from_api, by entry_from_bulk when the row has 'class'); search sbdb_phys /
  `_phys_fresh` treat entries without '_class' as stale (one refetch); `asteroid_class` -> record ast_class,
  ast_class_name (end, in finish); `picks.CLASS_NAMES`; report `class_text` in the asteroid hover (tip_ast);
  db.HITS column class. GUI Pick checkboxes `pg.p_groups` (gui_state pick_groups); a range `--a-min/--a-max` (`pg.p_amin/p_amax`, gui_state
  pick_a_min/max/exclude, `--a-exclude`; CSV a_au; header/meta/describe); bands table (rowClick -> range); live
  count `picks.count_index(cache json)` (numpy H/a/group of the cached SBDB list, once per file mtime, ~2 s) +
  `picks.count(...)` -> `pg.p_count` (count_update on every filter change). Counts (numbered): main 870,924, trojan 10,633,
  marscross 9,196, neo 3,874, tno 1,049, other 234; unnumbered non-main ~74,000 (not in the pick yet: its bulk list is numbered only; the search takes them, below). Plan for later phases: memory file pick-groups-plan. tests/test_pick_groups.py.
- `pysyzygos/prescreen.py` (0.16.0; FORMAT 3 since 2026-10-10: time grid +-PAD_S 12 h, candidates kept if
  tc +- half touches the window, `numbers` +- HALF_MAX_S; region test via shadowtrack.ground_track; FORMAT 1 builds
  missed ~21 % of a 500 km region's asteroids through 41-sample gaps and axis-only sky tests): pre-screens = per region/window the asteroids with possible events (build:
  pick.fetch_sbdb/build_rows, orbits.propagate, BrightIndex.near_path with Earth radius + r_max + reach, corridor
  find_candidates, then a vectorized ground track per candidate: shadow axis in the fundamental plane -> surface
  point (sphere), J2000->ITRF from pxform on the 10-min grid + spin OMEGA*dt, region box (+ r_max + reach margin,
  lon wrap), Sun and star altitude there). SQLite `prescreen/<name>.db`: events + meta (build limits). pick
  `--prescreen`: PS.check (window, region, limits as loose) else exit 2; rows filtered by PS.numbers(et0, et1).
  GUI Pick "Asteroids" select (prescreen_options: files covering window and site). A superset by design: same
  events as the full pick when it fits. Build memory (2026-10-10): `plan_chunks` from `mem_status()` (/proc/meminfo MemAvailable; else
  half of physical) x mem_frac or --max-mem, model `chunk_bytes` = n x steps x BYTES_PER_STEP (12x3x8, measured ~10)
  + CHUNK_FIXED; workers reduced if MIN_CHUNK does not fit; w+1 chunks in flight, halved when free < 2 chunks.
  find_candidates gets block_cells=SCAN_CELLS (4e6; the corridor default 2.5e7 made a ~730 MB transient for 30-day
  paths), ground tracks in CAND_BLOCK blocks (`_ground_track`; identical events). Checkpoint `<out>.partial` (events
  + `done` numbers + meta 'settings'; resumed only with equal settings, `--fresh` discards), finished -> meta,
  DROP done, VACUUM, os.replace. Worker RSS peak includes the memory-mapped bright index pages (reclaimable); the
  progress line also shows RssAnon after the chunk. SIGTERM (GUI Stop) is handled like Ctrl-C. Use: pick `--prescreen auto`
  -> PS.numbers(et0, et1, gmax=cam_limit) (pick never uses stars fainter than cam_limit: G 13.2 -> ~1/40 of the
  asteroids vs ~1/6 at G 16) -> `best_fit` (newest by meta 'built' among check()==[]; else full screen + reasons); `box_around_all` (CLI
  `--around-sites`, all sites.py sites, widest longitude gap outside; lon width at the poleward edge, so >= km
  everywhere; `box_around` (single site) uses cos(site lat): ~7 % narrower at the north edge for 500 km at 41 N,
  documented, change only between builds: resume compares the stored region); targets.py line "# asteroids screened:".
  GUI Pick tab: p_pre "auto"/"all"/path (PRE_FIXED), `pre_info` line, expansion "Pre-screens" (ps_start, ps_days,
  ps_where site/sites/global, ps_km, ps_reach (1.5.4: --reach; global = the edge beyond the Earth, list "edge N km"), `run_prescreen`, ps_table with fit reasons, `delete_prescreens`);
  prescreen_options() mirrors PS.check without SPICE (`_day_et`: both windows start 00:00 UTC).
- `pysyzygos/shadowtrack.py` (2026-10-10): shadow elements per event (DTYPE 80 B: number, star, et=tc, g, m_ast,
  geo_miss, star dir sx/sy/sz f4, x0/y0/vx/vy/ax/ay f4 quadratic in dt=t-tc over +-half, half, r_km, err = misfit at 9
  points; measured <= 0.3 km), `fit`, `positions`, `ground_track` (shared by build and region test: N_TRACK 161
  samples, all tests widened by `_half_steps` and the sky by (r + reach)/R: strict superset vs 1281 samples),
  `region_mask`, `site_mask` (Site.at on a 1-min grid, segment distances between N_SAMPLES 81 samples, TOL_KM 10,
  TOL_DEG 1), `frames`, `in_box`. Global files: prescreen `<name>.global.npy` sorted by et + `.global.json` meta
  (kind global, n_events, n_asteroids); `PS.select` (searchsorted window +- half, g), `site_numbers`, `extract` ->
  region .db, `remove`, `is_global`; pick uses `site_numbers` for a global file; CLI `query`, `extract`, `index`.
  Reach is a PLANE distance: `ground_reach(sin_h, rho, sin_min)` = exact largest ground distance of an observer
  within rho (plane) of the axis point (|proj| = R cos h; chord^2 = rho^2 + R^2 dsin^2): 210 km -> 280 km at 50 deg,
  730 at 20, 1640 at 0; used for in_box margins and the sky tolerance in `_track` (FORMAT 3). Index
  `<name>.global.idx.npy` (IDX_DTYPE: lat_lo/hi, lon_w, lon_width, sin_lo/hi; `track_bounds` pads only gs + r;
  `near_site`/`hits_box` add `_reach_pad` = max ground_reach over the track's altitude range (not monotonic in h:
  33 points + 3 %) for the query's reach/min_alt, TOL margins; validated 2026-10-10: 0 dropped at all tested
  sites/limits, passes 14-26 % of events). Named regions `REGIONS` / `parse_region`.
  Whole-Earth pre-screens have no reach limit (2026-10-21, user's decision): `check` skips reach_km when the meta has
  no region (inside the disk every event is kept at any reach; reach_km = `EDGE_KM` 200 = the margin beyond the
  Earth's edge and the day/night line only); the site test uses the pick's reach; describe/GUI show no reach for them.
  Shared (1.3.3): `publish` (release/world-prescreens/: <name>.tar.xz via tar + xz -T0 or tarfile, .sha256,
  prescreens.json with SHARE_KEYS settings, catalog_info (catalog.json of the folder or its .new/.old twin), archive,
  archive_bytes/_sha256, files [name, bytes, sha256], meta file last), `remote_list` / `fetch` (URL_PRESCREEN_MIRRORS
  = BNL box world-prescreens/ + env PYSYZYGOS_PRESCREEN_MIRROR, file:// for tests; GL._fetch_resume, only the
  listed members extracted and checked, nothing downloaded if intact). GUI Pick
  "Download shared" (`prescreen_shared`). tests/test_prescreen_share.py. Verified 2026-10-19: global__2026-10-01_40d_G16
  (1.57 GB tar.xz) from the BNL mirror on Linux (identical files) and macOS (interrupted download resumed; pick
  "auto" used it at a newly added site, then search).
  Several build machines (2026-10-22): `publish(..., remote=None)` merges the mirror's current prescreens.json
  (`remote_list`) + the share folder's + the new entry (`merge_manifests`: each name once, the later `published`
  wins; `--no-mirror`). Withdrawing (2026-10-30): the mirror's list is the truth: `on_mirror` drops its entries
  whose archive is not on the mirror (publish and merge), and publish keeps of the share folder's list only entries
  whose archive is in that folder (packed, not uploaded yet); CLI `prescreen merge [lists] [-o] [--check] [--drop
  NAME]` (lists: files, URLs, or names on the mirror; --drop leaves a name out by hand;
  `check_archives` = one-byte GET per archive; 2026-11-02: `archive_state` there/gone/unknown, only GONE_STATUS 404/410 drops an entry, unknown kept with a WARNING, on_mirror logs 'mirror's list: n kept (...)'). The mirror's folder cannot be listed anonymously (Nextcloud
  WebDAV needs login), single files can be read. First use: the 40 d (2026-10-01) + 70 d (2026-10-21) lists merged.
  Tests: publish(remote=[]) (no network), two-machine case via file:// in test_prescreen_share.py.
  Manager (2026-11-26, user's build server, after a desktop froze building with full swap): `pysyzygos/prescreen_manager.py`,
  `prescreen manage [--share DIR] [--status] [--auto [--dry-run]]` (curses screen; stdlib only, POSIX). Share = the
  mirror's world-prescreens/ synced locally (Nextcloud): `publish --synced` (`synced_remote`: file:// of the folder =
  the mirror's list), `PS.withdraw(name, dest)`, `merge_share` (+ conflict copies CONFLICT_GLOB, deleted after).
  `inventory` (local_items, partial_items from the .partial's settings/done, share_items state ok/incomplete/missing,
  orphans) -> `mark` expired (end <= today) / superseded (`_covers`: newer built, window holds the rest, G/H no
  narrower, unrestricted) -> pure `plan(inv, mem)` [(action, target, why)]: merge, publish (one at a time), delete,
  delete_partial, withdraw (newest keep_min protected), build (start today, cfg days, when coverage ahead <
  lead_days) / resume (`resume_args`: stored settings, repr floats, --region=; selection partials by hand) / wait
  (`mem_check`: min_avail_gb, max_swap_frac, min_disk_gb). Jobs: `launch` = detached sh wrapper (start_new_session,
  '--- exit code N' last log line, logs/<stamp>_prescreen_<kind>.log), `scan_processes` (/proc, same cwd: builds
  started by hand or GUI), `alive` (zombie + pid-reuse check), `reap`. State HOME/prescreen_manager.json (settings +
  last 30 jobs; gitignored, cleanup SETTINGS). README "Build server" (timer: daily, not monthly; only one machine
  with auto_build: machines do not see each other's running builds). tests/test_prescreen_manager.py.
  Slices (2026-11-27, after the 70 d all-H build was 8.9 GB raw / 7.1 GB xz; xz gains only 25 %, lossless column
  packing nothing): `pysyzygos/prescreen_slices.py`. Measured shares (40 d file): G<=13 7 %, 13-14 10 %, 14-15 25 %,
  15-16 58 %; H>=17 ~half of an all-H build; region boxes 9-36 % but overlap (221 % summed): not used. `split` (G
  bands G_EDGES via `bands`, H < / >= H_SPLIT from the SBDB bulk list `h_by_number` (unknown H -> small slice);
  disjoint slices SHARE/<name>.slices/<name>.<key>.npy + .idx.npy, keys like G13-14_H-17, sorted by et; entry: offset
  (npy header), day0 + day_rows (row at each UTC day boundary from et0), blocks [[sha ev, sha idx]] per BLOCK_ROWS
  250k; list MANIFEST prescreen_slices.json (old prescreens.json untouched for old clients). `fetch(name, start, days,
  gmax, hmax)`: `choose` slices (meta hmax: entry's if the H>=17 slice is in, else 17), rows from the day table for
  window +- HALF_MAX_S, whole blocks by HTTP Range (`_range`; file:// for tests), SHA per block, cache
  prescreen/.<out>.fetch (resume), merge = exact select() filter (track touches window, g <= gmax) + sort by et ->
  ordinary global file `out_name` global__<start>_<days>d_G<g>[_H<h>] + meta (sliced_from, built of the entry;
  et from the entry's et0 + whole days); an existing finished file of that name and build is kept. CLI `prescreen
  split FILE --to --synced --g-edges --h-split`, `fetch [--start --days --gmax --hmax | --archive]` (sliced if given or
  `_sliced_only`), `remote` lists slices; `PS.withdraw` removes both forms. Manager: publish_mode both/slices/archive,
  plan 'split' before 'publish', items carry archive/sliced state (one row per build), key p asks s/a, merge_share
  merges both lists' conflict copies. Checked 2026-11-27 on the real 40 d file: split 15 s; 20 d at G<=15 fetched =
  select() exactly (4,612,727 events), 0.62 of 2.3 GB. GUI Pick "Download shared" (gui_pick prescreen_shared): sliced
  entries first, one row each (`sliced_row`: start/days via `SL.fit_window` of the pick's window, Star G limit and H
  from the tab, live size from `SL.plan_fetch`, 'installed' by `out_name`) -> `prescreen fetch NAME --start --days
  --gmax [--hmax]`; archives below (builds also sliced left out, fetch --archive). Checked in headless Chrome (CDP:
  0.44 GB -> 0.08 GB at G 13). First real 70 d split (2026-11-27): 8.94 GB in 8 slices (H>=17 ~54 % per band);
  ranged fetch from the BNL mirror works (1 d, G<=12: 52 MB in 4 s; blocks of 250k rows = ~2.5 days of the brightest
  slice, so short windows fetch some extra). Not yet: appending later days to a fetched file. tests/test_prescreen_slices.py.
  Local slices (2026-11-28, after a pick on the 70-day file swapped the machine): `split` writes the entry also as
  <folder>/meta.json (PS.SLICE_META); `PS.is_sliced` (<name>.slices; is_global True, has_index True), read_meta
  (meta.json, else the folder's list entry), list_files (*.slices with meta.json), remove (SL.withdraw), describe
  ("in G/H slices"), publish refuses it, manager local_items skips it; CLI `prescreen split FILE --local` (into
  PS.DIR), GUI Pick `pg.slice_prescreen` ("Keep in slices", then offers to delete the merged file). `PS.select(...,
  hmax=, progress=)`: `_sources` (the file, or SL.choose's slices), `_row_of_et` bisection (never np.searchsorted on
  a memmap field: it copies the strided column = reads the whole file, 6.4 GB RSS), plain reads `_read_rows` in
  SELECT_CHUNK 2 M rows, slices merged by a stable sort on et. `site_numbers(..., log=)` progress every 3 s + a
  memory warning (mem_status < 2 x bytes), site_mask in SITE_BLOCK 100k; pick passes hmax and log. `best_fit` /
  GUI auto by `PS.preference` = (built, -days, -read_bytes) (read_bytes: the needed slices' bytes for a sliced one).
  Measured 2026-11-28 (20 d, G 15, H 17, all groups): merged file 6.9 -> 1.1 GB, slices 0.52 GB read, 2,512 asteroids each.
- `pysyzygos/corridor.py`: per-asteroid path, magnitude cap and vectorized candidate scan; `corridor_candidates(plan, local)`
  takes the stars from `LocalGaia`. No archive access (removed 2026-10-01: archive too slow).
- `linux_install.sh` (user's quick install, Linux/macOS): creates `.venv` with python3, installs the project via
  `.venv/bin/python -m pip install -e .` (never `activate`: sh runs it in a subshell; system pip is refused by PEP 668),
  runs `.venv/bin/pysyzygos setup` then `exec`s `.venv/bin/pysyzygos`; `set -e`, rerunnable. Keep it in step with setup/GUI changes.
- `src/pysyzygos/data/windows_setup.ps1` (until 2026-12-16 windows/setup.ps1) -> `PySyzygos-Setup.cmd` (`scripts/build_windows_setup.py`: cmd header + the script, ASCII, CRLF;
  ported from PyStarLight's tested setup, 2026-11-27): per user, private uv in `%LOCALAPPDATA%\PySyzygos\bin`
  (UV_TOOL_DIR / UV_PYTHON_INSTALL_DIR there, PATH untouched), `uv tool install pysyzygos==<PyPI newest>` with Python
  3.12, Start menu (PySyzygos = `pysyzygos.exe` console: closing it stops the server; Observation Manager, Data setup,
  command prompt, Data folder, Check installation = `setup --status`, Update, Uninstall), desktop icon (.ico made
  from the logo with Pillow), the first time `pysyzygos setup` in its window (no pointer and no default-folder config)
  then starts the GUI; `-Restart -Force` (the GUI's Update: `selfupdate.windows_setup()` detects the install by its
  folder and opens the setup in a new console), `-NoSetup` / `-Wheel` for tests; uninstall keeps the data folder
  (`-Purge`: also `%APPDATA%\PySyzygos`). `.github/workflows/windows-setup.yml`: on release published (and by
  hand): build, test on windows-latest, attach the .cmd to the release. Windows rule: never `os.kill(pid, 0)` (it
  ends the process); `tasklist` / `taskkill` as in gui_system and prescreen_manager.
- `pysyzygos/setup.py`: one-time bootstrap (kernels via `pysyzygos/kernels.py`, local Gaia catalog, bright-star index);
  rerunnable, resumes. `pysyzygos/kernels.py`: the kernel download, also called by pysyzygos/search.py at start-up.
- `pysyzygos/starcat.py` (2026-10-16, catalog format 2, `pysyzygos catalog build|fetch|add|remove|status|xmatch|pack`):
  one catalog of ALL Gaia stars to G (supplement stars included, kind in `flags` bits 0-2, FLAG_DUP, FLAG_NSS), rows
  sorted by 0.25 deg cell (cell_of: dec band * 1440 + ra band) then G (u2 mmag), positions as u4 offsets in the cell
  (SCALE = 0.25/2^32 deg, 0.0002 mas; `encode`/`decode`). Files: catalog.json (format 2, build_id, groups; written
  last), offsets.npy, core.npy (CORE 31 B), hpm.npy (rows), optional quality.npy (QUALITY 20 B: ruwe, errors f2, corr
  i1 x127, nss, multi_peak) and extras.npy (EXTRAS 10 B: bp/rp mmag, rv, rv_error, teff), each with <group>.json
  (build_id, n_stars; `group_ok`). Part `xref` (2026-10-17, XREF 12 B: ucac4 = zone*1e6+number, tyc = (t1*20000+t2)*4+t3,
  hip; `ucac4_name`, `tyc_name`): `build_xref` = `match_ucac4` (+ `records=` -> `choose_pm`: epoch pm, see below; zone files via `_download`: a
  timer closes the connection after ZONE_DEADLINE_S 600 s, as a trickling CDS server once held a zone 20 h) (zones z001..z900 from URL_UCAC4_ZONES, UCAC4_REC 78 B
  little-endian, J2000 vs ours moved back 16 yr with Gaia pm, cKDTree, <= 1" and 1.5 mag, one Gaia star per UCAC4
  star) + `tyc_hip` (gaiadr3.tycho2tdsc_merge_best_neighbour / hipparcos2_best_neighbour by source_id range, async,
  split at the 50k cap; DR3/DR2 have no UCAC4 table, only gaiadr1). Epoch pm (1.3.2): UCAC4_REC full layout
  (sigra/sigdc mas +128, cepra/cepdc 0.01 yr - 1900, pm 0.1 mas/yr); `epoch_pm` = UCAC4 J2000 taken back to its central
  epoch with UCAC4's pm, then to Gaia 2016 (errors hypot(sig, Gaia pos err)/interval, >= EPOCH_MIN_YEARS);
  `choose_pm` replaces where max-axis error < stored (quality pmra/pmdec_error; kind 2 = inf) -> KIND_2P_EPOCH 5
  (KINDS_2P_PM, gaia_local PM_SOURCE); changes the CORE (repack). Record fields star_pmra/star_pmdec/star_pm_err/star_pm_source (end;
  `gaia_local.pm_source(kind)`), favorites `pm_text` row "Proper motion", report `star_flag_tip` names the source. CLI `catalog pm-epoch [--dry-run]` (xref numbers),
  `xref --no-pm-epoch`; catalog.json pm_epoch. Galbraith keeps UCAC5 (1.70 vs 2.32). merge skips groups whose fields are not in PART.
  add_group("xref") builds locally when no archive. `StarCatalog.names`, frame columns ucac4/tyc/hip; search record
  star_ucac4/star_tyc/star_hip (end); `report.star_label(r)` -> (name, other names) for report tips, favorites,
  globe, exports star_name; GUI `local_star_names` -> `favorites.backfill_names`. Build: ESA files -> parts/<stem>.npy (PART, resumable, build.json) -> `merge`
  (memmaps, low memory) -> `xmatch` (UCAC5/4 pm for kind 2, in place). `StarCatalog`: LocalGaia + BrightIndex methods
  (cone with quality/extras columns under Gaia's names, corridor_stars, near_path -> ROWS, high_pm, frame); supplement
  switch filters kind 0. gaia_local hands format-2 folders over (`LocalGaia.__new__`, `open_index`, `status`,
  `has_supplement`); old-format folders keep the old code. `doubles.star_flags` (shared with the online check) gives
  Gaia's flags + error ellipse locally when the cone has the columns. Zenodo: G 16 and (2026-11-05, Zenodo only, no
  mirror) G 18.7 (`ZENODO_STEM` gaia_dr3_g18_7_v2, ARCHIVE_SHA256 with sizes; `pack` stem '.' -> '_'; GUI
  start_build(fetch=, groups=) fetches a ready-made limit into a new folder (state fetch/groups: progress
  "downloading", pending ['download'], Retry resumes); System tab block "Ready-made catalogs" (`pg.cat_ready_draw`,
  `cat_ready_check` -> `starcat.ready_made(online)`: {gmax: {part: size, zenodo, mirrors}}, Zenodo's list once +
  _remote_size per mirror archive, new limits by ARCHIVE_PATTERN; `stem_of(g)`; fetch takes any limit; READY cache,
  `installed(g)`, `cat_ready_get` disk check 2.4x); release/upload_g18_7.sh = new Zenodo version),
  `<stem>_<group>.tar.xz`), other limits are local ESA builds. Upgrade: `staging_dir` (<d>.new) + `swap_in` (old ->
  <d>.old; cleanup lists it). Data versions (2026-10-19): `data_version(d)` (catalog.json data_version, else 2.1 if
  pm_epoch, else 2.0; old format "1"), DATA_LATEST {16: "2.1"}, DATA_TEXT, `update_available`, `update(d)` (fetch
  core + changed parts + xref into .new, copy UNCHANGED parts (extras: same build id), swap_in); setup
  `--update-catalog` (asked in a tty), GUI System tab `cat_update` button, header labels "(G <= 16, v2.1)". setup `catalog_step` (--groups, --upgrade-catalog), GUI System tab "Star catalog"
  (`cat_refresh`, `cat_part`, `cat_upgrade_ask` dialog -> `cat_upgrade` = setup --upgrade-catalog --groups P [--delete-old], then `catalog_options()` refreshes the header select; `cat_delete_old`; parts: untick -> dialog: `disable_group` (rename to `<part>.npy.off`, OFF) / `remove_group`; `enable_group`, `disabled_groups`, CLI `catalog off|on`). Planets offline: `bodies.kernels_status`, `remove_naif`, CLI `pysyzygos planets add|remove|status` (bodies.main), GUI `planets_refresh` / `planet_kernel`. tests/test_starcat.py.
- `pysyzygos/starcat_dr4.py` (2026-12-02, EXPERIMENTAL, DR4 released that day): `catalog build --release dr4
  [--max-files N]` (partial sky for tests; catalog.json partial_sky) and the System tab build (Release select,
  orange note; folders gaia_dr4_*). ESA's DR4 bulk = Parquet (URL_GAIA_DR4_FILES GaiaSource/data/region=.../
  sector_.../*.parquet, list from _data_file_sizes.txt, 2,813 files, 581 GB, one row group each, not sorted by G):
  `read_columns` = footer + the COLUMNS' chunks by range requests into a `RangeFile` (memory, zeros elsewhere),
  iter_batches of BATCH_ROWS filtered by G (`bright`) -> `frame` (DR3 names for starcat.part_rows) -> `part_rows`
  with `dr4_kind` (no pm 2; unreliable_astrometry or RUWE >= 1.4: 1; NO RUWE (NSS and source-environment solutions,
  ~17 % at G <= 14) = 0; astrometry_origin nss* -> FLAG_NSS). `fix_nss` after the merge (also resumed by a rerun):
  ESA's known issue (~3.5 M NSS sources without pm/parallax in gaia_source) filled from NssAccelerationAstro +
  NssTwoBodyOrbit (URL_GAIA_DR4_NSS; catalog.json nss_fix; build_steps shows it instead of the UCAC step). Memory
  (user, 2026-12-02, after systemd-oomd killed Firefox during the first test build): `workers_for` (MEM_FRAC 0.4,
  WORKER_BYTES 0.5 GB; measured 0.39 GB peak on the largest file), starcat `throttled` (<= workers + 1 in flight,
  none added while `low_memory`: < 2 GB or 8 %). Per-catalog epoch: catalog.json release/ref_epoch
  (`starcat.release_of`/`epoch_of`/`is_dr3`); StarCatalog() calls `corridor.set_catalog`; read it as
  corridor.GAIA_EPOCH_YEAR at call time (screen/prescreen/fastkernels/search), `corridor.epoch_time()`,
  `corridor.is_dr3()` gates the EDR3 pm bias, starrv, the Gaia archive check (search online_double_check),
  update_available, xmatch/xref/pm-epoch (CLI refuses), obscheck.find_star, favorites.backfill_errors, owc id match;
  pmcheck/epoch_pm/pathcheck take the epoch. Records star_release, star_epoch (end); report `star_release`
  (star_label "Gaia DR4 <id>", no Gaia name for planetariums, no DR3 VizieR link); run summary star_catalog;
  WARNINGS gaia_dr4; header label "DR4 experimental, part of the sky". Optional extra `dr4` (pyarrow; selfupdate
  keeps it). Test build 2026-12-02: G <= 14, 280 of 2,813 files (9 % of the cells), 1.57 M stars, ~3.5 min, 2.1 GB
  peak RSS (4 workers); vs gaia_dr3_g18_7 at 2026-12-01: 99.93 % matched within 1", median 0.49 mas, G DR4-DR3
  +0.018 mag, pm median 0.06 mas/yr; >20 mas: DR3 RUWE >= 1.4 or 2-parameter stars; same search (Seewis, 5 d,
  G <= 14): all 19 DR4 events paired with DR3's, median 0.08 s / 0.7 km (258365: DR3 UCAC4-epoch pm 33 mas off ->
  88 km). RV: StarCatalog.frame adds radial_velocity (extras) for DR4, propagate_exact uses it (DR3: starrv ids); pathcheck too. Reports: obsreport `_release`/`_dr3_id` (gaia_id empty for DR4), tangra star_of skips DR4 ids (spec has no 'Gaia DR4': check asks). README/manual section 'Gaia DR4 catalogs (experimental)' (ch_more sec:dr4: what needs DR3 ids). Names (2026-12-02): `build_xref_dr4` = ESA Cross_match/Dr3Neighbourhood (URL_GAIA_DR4_XMATCH; NB_COLUMNS source_id, dr3_source_id, probable_match; 1,788 files 27.8 GB, ~59 % fetched) -> dr3 id per row (searchsorted on the sorted DR4 ids; checkpoint NB_CHECKPOINT every 200 files) -> DR3 catalog (`dr3_catalog_for`: complete, xref, gmax >= ours, smallest) xref rows by sorted DR3 ids -> xref.npy (+ xref.json, catalog.json xref_dr4 counts); build --xref and `catalog xref` on DR4 call it; GUI names checkbox shown for DR4. Twins (2026-12-05, user: "could be a very interesting event, should be marked"): DR4 lists
  some companions of bright stars twice (plausible entry RUWE 17-42 + a twin 0.35-0.5" away, RUWE 330-420, wild pm/
  parallax; DR3: one 2-parameter companion or none); `twin_of`/`twin_text` (TWIN_RUWE 100, TWIN_SEP_ARCSEC 1, TWIN_DMAG
  0.6, TWIN_RUWE_RATIO 5) in search handle_star (LOCAL.cone, not DR3) -> record star_twin (end), report `twin_mark`
  ("twin?" swarn2 in star_mark), filter flag twin, db.HITS twin, exports " twin?". High-RUWE sigma
  (gaia_local.star_sigma_mas): with pm_err (StarCatalog.frame gives DR4 kind-RUWE rows their pm error) hypot(pos,
  pm t) x sqrt(RUWE), else the DR3 rule; all capped RUWE_SIGMA_CAP_MAS 1000. Open: gaiadr4 archive check, a
  near-duplicate (< 120 mas) flag, acceleration terms of NSS solutions (linear pm only). tests/test_starcat_dr4.py.
  Publish (2026-12-02): `catalog publish --dir D [--synced ROOT]` (starcat.publish; ROOT default `synced_root()` =
  parent of prescreen_manager.json share_dir, here ~/BNLBox/ZENODO-MIRROR-GAIA): pack in release/catalog_publish,
  copy to ROOT/catalog_<dr3|dr4>_<created date>/ as hidden '.x.copying' then os.replace, MIRROR_ENTRY
  catalog_release.json + ROOT/MIRROR_INDEX catalogs.json (merged by folder). stem_of(gmax, release). No client
  fetch: `starcat.published()` (each `mirror_roots()` root's catalogs.json -> entries + 'base'),
  `choose_published(entries, release, gmax)` (newest), `fetch_published(d, entry, groups)` (remote .sha256 and size
  must equal the list's, then `_install` = the per-archive download/SHA/unpack shared with fetch; core build_id
  check); CLI `catalog fetch --release dr4`; GUI System "Check online" also reads it -> `pg.cat_pub_draw` /
  `cat_pub_get` (start_build fetch + release; Retry passes release). First published 2026-12-02:
  catalog_dr4_2026-12-02/ (gaia_dr4_g16_v1_core 2.03, quality 1.08, extras 0.64, xref 0.12 GB); a real fetch of
  core + xref took 1 min 50 s, files byte-identical to the build.
- `pysyzygos/gaia_local.py`: (old format, before 1.3.0) builds/reads a local G-limited Gaia DR3 copy from ESA's CDN bulk files (`build`, `status`);
  one `.npy` per source file plus `.cells.npy` (1x1 deg cell index) and `.hpm.npy` (pm > 1500 mas/yr). No healpy.
  Ready-made copies (G <= 16, 18; no bright index) on Zenodo, concept DOI 10.5281/zenodo.23113337 (first version
  ...338, packed by `release/pack.sh`, untracked): `fetch_zenodo` (resumable, SHA-256, unpacks into any folder name);
  setup `--source auto|zenodo|esa` (auto: ask, Enter = zenodo; resumes a partial ESA build; esa for other limits).
- Supplement (2026-10-10): `gaia_local` `build(..., supplement=True)` / `pysyzygos gaia supplement --dir D --gmax 16`
  -> `D/supplement/` (catalog.json kind "supplement"; SUPP_DTYPE = DTYPE + ruwe, ra_error, dec_error, kind 1 RUWE /
  2 two-parameter, missing pm/parallax stored 0). `LocalGaia(dir, supplement=None)` merges it (columns star_kind, ruwe
  always present), `open_index` -> `MergedIndex` (COMMON_DTYPE) for pick/prescreen workers; `use_supplement()`: env
  PYSYZYGOS_SUPPLEMENT (GUI header checkbox, every run via run_process) else config gaia_supplement. Records/pick events:
  star_kind, star_ruwe, star_flag (end of record); report `star_mark` (⚑, keep exports.event_shown/pick_shown in step);
  prescreen meta/settings `supplement`, check() refuses a pre-screen without it when the pick uses it. Exec-excerpt
  tests need `gaia_local` in their ns (test_patch). Built 2026-10-10: 8.0 M stars G <= 16, 0.42 GB, 106 min.
  setup.py `supplement_step` (step 3b): `--supplement` builds/resumes, asked on a first-time setup (tty), status line.
  2-parameter pm (2026-10-12): `supplement_pm` (CDS XMatch, URL_CDS_XMATCH): UCAC5 (RAgaia/DEgaia 2015 within
  0.2", |Gmag-g| <= 0.5) then UCAC4 (J2000 + pm to 2016 within 0.5"); kinds 3/4 (PM_SOURCE), SUPP_DTYPE + pm_error,
  .hpm.npy rewritten too (`_as_dtype`; lookups join parts in one layout); catalog.json `pm_xmatch`; setup
  `supplement_pm_step` (3c). `star_sigma_mas` -> search: star_sigma_km combined into path sigma (lines, p_site,
  star_err_* ellipse); report `star_uncertain` red badge when > r_km. Pre-screens built before this used pm 0 for
  2-parameter stars: rebuild. The Zenodo supplement (version 2) has no pm yet: setup adds it locally.
  Catalog record version 2.2 (2026-11-05, doi 10.5281/zenodo.23993894, 22 files: + gaia_dr3_g18_7_v2_* core/
  quality/extras/xref + .sha256, Zenodo only, uploaded by release/upload_g18_7.sh; download checked). Note: the
  2.1 record's metadata was edited by mistake to say 2.2 / "G <= 16 and G <= 18.7" (it holds the G 16 files only).
  Catalog record version 2.1 (published 2026-10-19, doi 10.5281/zenodo.23428079, 14 files: the four
  gaia_dr3_g16_v2_* parts of data version 2.1, checked against ARCHIVE_SHA256, + the version-2 old-format archives
  for PySyzygos < 1.3.0, which reads the newest version). Before:
  On Zenodo since 2026-10-11 (catalog record version 2, doi 10.5281/zenodo.23298192; concept DOI unchanged):
  `gaia_dr3_g18_supplement_g16.tar.xz` (+ .sha256), `ZENODO_SUPPLEMENT`, `fetch_zenodo(dir, 16, supplement=True)`
  unpacks into dir/supplement (works for any catalog folder); setup/`gaia supplement` default to Zenodo, `--source esa`
  builds. Download verified identical to the local build. release/pack.sh packs it separately (`pack.sh supplement`)
  and excludes <catalog>/supplement from the catalog archives.
- `pysyzygos/sbdb.py`: shared per-asteroid SBDB cache (raw diameter/extent/H/G/albedo/name, not derived sizes). Filled by
  `pysyzygos.search.sbdb_phys()` (per-object API) and by `pysyzygos/pick.py` for its top targets (bulk rows: size fields only); `get_full()` fetches the per-object
  record (rotation, pole, extent, type) for favorites; standard library only.
- `pysyzygos/gui.py`: NiceGUI web interface (127.0.0.1 only); runs scripts as subprocesses via `pysyzygos/runner.py`
  (JSON config overrides per run). Split by tab (2026-10-21, no behaviour change; checked: the served page is
  identical to the old one's): `gui.py` = main() (start-up, backfills, API routes), quit/restart, index() (header,
  About/quit dialogs, tab bar, log card, header wiring, page-wide catalog_ok/download_csv/results_db); one module per
  tab, `gui_site`, `gui_pick`, `gui_bodies`, `gui_search`, `gui_results`, `gui_favorites` (incl. path verification),
  `gui_system`, each with `panel(pg)` (controls), `handlers(pg)` (functions and state) and, where needed,
  `connect(pg)` (wiring and first fill); `gui_common` = what they share (Job, run_process/stop_process, run logs,
  gui_state, mag_limit/fov, catalog_options, resizable_box, PRE_FIXED, KSTARS_OPT, today_utc, ...). `pg` (a
  SimpleNamespace made per page load) holds every element and function used by more than one part: a tab's
  function is `pg.<name> = <name>` after its def and is called as `pg.<name>()` anywhere, so the names in these
  notes (show_site, prescreen_options, ...) are attributes of pg. index() calls all panels, then all handlers, then
  the connects in the old order (site, header, search, pick, system, favorites): elements are created in the same
  order as before. A new element or function used by another tab: assign it to pg. `pysyzygos/geo.py`: IP/place/elevation lookups (setup + GUI). `pysyzygos/preview.py`:
  event preview SVG per hit (`maps/<target>_<stamp>.svg`), shown by the report's Preview button. Magnifier
  (2026-10-23, `zoom=` -> `_zoom_svg`, ZOOM_PX 184 top right): `zoom_field_arcsec` (3 x nearest neighbour, 10-50,
  30 default; config preview_zoom/_arcsec/preview_seeing_arcsec), stars = LOCAL.cone 40" without a mag cap, core +
  seeing halo (radialGradient), labels dG/sep (<= ZOOM_DMAG 6), tooltip PA, passing time along/rate, shadow offset
  across x delta_km; track from the SITE (spkcpo; geocentric is off by the parallax, arcsec) in whole-second ticks.
  Planets/moons: none. tests/test_preview.py.
  Star names (2026-12-17, user): `star_name` (first of HIP, TYC, UCAC4, Gaia; source_id < 0 = HIP), `star_labels` /
  `_first_free` (boxes: never over panels, track, target, other names; stars and camera frame give way in three tiers; no
  free spot: no name), 5 in the camera frame + 5 around it (config preview_star_labels, 0 none), the target's always beside
  "G ..."; System tab `pg.sys_names` (gui_state star_names -> env PYSYZYGOS_STAR_NAMES by
  run_process and obscheck._names_env -> `label_count`; 0 = no names at all); names in every star's <title> except the dimmed dots; search passes the cone's id columns (`_star_ids`).
  Photo style (2026-12-02, user: after https://www.cosmos.esa.int/web/gaia/dr4-star-fields): render_svg/_zoom_svg
  style "photo" (config preview_style; "classic" = before): `star_color` (COLOR_TABLE BP-RP -> RGB, NEUTRAL without),
  `_color_bin` (COLOR_BINS shared gradients), `_psf_defs` (radialGradient per bin from `_psf_stops`: Moffat
  MOFFAT_A/BETA + halo HALO_B/LEVEL; + spike gradients), `_spikes` (two rects, not lines: objectBoundingBox
  gradients fail on zero-width lines), SPIKE_G 9.5 / SPIKE_MAX 12; dense fields keep plain coloured dots for the
  faint ones. search passes bp_rp (`_bp_rp`: the cone's extras columns).
- `pysyzygos/bodies.py` (2026-10-08): planets/moons as targets, prefix + name (`P:Jupiter`, `M:Io`; `L:Moon` later),
  REGISTRY (NAIF id, centre = system barycentre, kind, V(1,0), phase coeff, rough sigma3), GROUPS ("jupiter").
  `ensure_kernel`: Horizons VECTORS (CENTER 500@<bary>, 20 min, ICRF) -> SPK type 13 via `spkw13` in cache_path
  (~1 m vs Horizons; Horizons = jup365 ephemeris, so no 1 GB NAIF download), furnsh + `kernels.body_alias(alias)` so all SPICE
  calls take "M:IO". search.py: corridor loop branch (no SBDB/Horizons SPK; size from PCK radii; planets H=None ->
  no drop cap, star limit = MAG_MIN like asteroids (GUI "Star G limit" override; no separate planet limit); moons H from satellites.json, G=MOON_G), deflection without own system
  (`bodies.deflectors`), sigma from REGISTRY, `contact_times` D/R (brentq on |offset|=r; logged d_utc/r_utc,
  duration_s; db contacts), record `kind`. Windows mode skips bodies. Verified 2026-10-08: Jupiter events, D/R at
  exactly the radius by independent topocentric geometry (0.1 km). Report: name + kind badge (no SBDB link).
  Stage 3: results lists in db (`results_list` "main"/"bodies", series per list via meta 'series:<list>', numbers
  unique); GUI tab "Planets & Moons" runs search with results_list=bodies, hits_output_cvs_file=bodies_log.csv,
  report `--layout bodies` (`html_row_body`: D/closest/R); anywhere on Earth (2026-12-05): gui_bodies `pg.b_scope` (gui_state
  bodies_scope; LISTS site 'bodies' / earth 'bodies_earth' -> bodies_earth_log.csv/_report.html, route in gui.py,
  cleanup OUTPUTS; `connect` shows the scope's report) = search_scope earth + max_shadow_dist 0 (engine unchanged); favorites ★ finds events in the db (any list,
  `db.find_event_run`). File/folder names: `report.file_id` (P:Jupiter -> P-Jupiter). Preview: `disks=` (system
  bodies at angular size) and `field_arcmin` zoom (only with a disk >= 1" or another system body within 15';
  point-like moons: camera field + magnifier, 2026-12-05). Optional NAIF kernel (`NAIF_KERNELS`, `naif_kernel`,
  `download_naif`; setup `--planet-kernels`): used if it covers the window (spkcov), else Horizons.
  All systems (2026-10-08): REGISTRY = PLANETS (Mars..Neptune kind planet, Pluto kind dwarf = H rule) + moons from
  `data/satellites.json` (`python -m pysyzygos.bodies build`: Horizons 'MB' list + one OBSERVER query per moon,
  APmag/Ang-diam/r/delta; `phase_correct` with H-G G=MOON_G=0.5 via SPICE phase angle; `fill_estimates`
  radius<->H with albedo, flagged -> D_est/'*'). 458 moons, 91 usable. GROUPS per system (planet + usable moons by
  size), `featured()` = planet + radius >= 150 km vs smaller. `LOADED` = targets with kernels (previews).
  Brightness vs literature: ~0.2 mag (Phobos ~1 mag). Saturn rings not modelled.
  Measured sizes (2026-12-05, user: "use the best source", after Leda 10 vs OWC 21.5 km): data/moon_sizes.json
  (`bodies.MEASURED`, NEOWISE Grav et al. 2015 Table 3: 11 Jupiter + Albiorix, Siarnaq; spacecraft shapes of
  pck00010 kept: not listed) -> registry radius_km, `measured`; size() first (D +- 3 sigma, source 'measured D ...');
  H from the paper only where Horizons has none. Preview disks still use bodvcd (sub-arcsec, no visible effect).
- `pysyzygos/db.py` (2026-10-08): results database `<data folder>/pysyzygos.db` (config `results_db`; sqlite3, WAL,
  30 s busy timeout: GUI and run processes share it). Tables runs (summary JSON), events (kind, target, best_utc,
  record JSON; `series`), contacts (D/R, C1-C4 later), favorites (entry JSON), meta (schema, current series). A
  series = what hits_log.csv was: GUI "Start a fresh results list" / config `results_new_series` starts a new one.
  search.py: `db.start_run` at start (after a one-time `import_log` of an old hits_log.csv + runs.jsonl),
  `db.add_event` per hit, `db.finish_run` + `db.export` in run_summary: hits_log.csv and hits_log.runs.jsonl are
  EXPORTS of the current series (report, CSV button, OWC check and favorites read them). favorites.py load/_save use
  the db next to the favorites folder (favorites.json imported once -> .migrated). owc_check uses owc_check.db.
  View `hits` (2026-10-22, `create_hits_view` in every connect, from `db.HITS` = (column, record field(s) a|b first
  non-empty, kind num/pct/text, unit, meaning): typed columns, numeric text of old CSV imports converted, ''/nan ->
  NULL, chance = p_site x 100; "drop" is an SQL keyword: column mag_drop). `where_keys(path, where, lst)`: current
  series, read-only connection (mode=ro + query_only), no ';', bad SQL -> ValueError; WHERE_MAX_S 10 s via
  set_progress_handler ("took too long"); the condition sits in parentheses after "series = ? AND" (an OR cannot
  leave the list); load_extension "not authorized"; checked: UNION/comment tricks, DROP, ';', endless recursive CTE. report `--where/--db/--list`
  (+ page note .sqlnote); GUI Results "SQL filter (advanced)" (gui_results: sql_in, word suggestions sql_sugg,
  Fields table rowClick inserts, examples, saved conditions gui_state sql_queries, active sql_where used by every
  build_report; gui_results.connect). Report filter bar (all layouts): rows carry data-f* (`report.filter_attrs`:
  mag dur drop alt sun ruwe chance% sigpw (2026-11-02, OWC's SigPW = sigma1 / (2 rad), FILTER_SQL sigpw) frames
  (1.5.4, user: "at least 10 data points": `screen.frames_max(dur, G, ext, opt)` = dur x 10^(0.4 (5 log ap + 8.5 +
  adj - ext - G)) = largest N with OWC's criterion at exposure dur/N; record frames_max (end, nominal max_duration_s),
  older rows `report.frames_fill` from the row's site / meta 'equipment' (run site); data-fframes, LIM frames 1,
  db.HITS frames_max, FILTER_SQL frames; `frames_tip` on the duration cell) flags sup/unc/dbl/twi/hz/est/moon, cls (2026-10-31: `report.class_code` -> data-fcls; bar `class_select` select[data-s=cls]: '' any, 'g:<group>' picks.GROUPS ('g:other' = none of them) or one code; JS GRP from picks.GROUPS, unknown class passes; db.filter_to_sql 'cls'; favorites.backfill_class at GUI start from sbdb.get_full '_class'); data-ftime = Unix s UTC for the time window
  from/to (datetime-local inputs data-t, read as UTC; 'to' includes its minute; SQL utc >= 'from' / <= 'to:59.999')), `filter_bar`/FILTER_JS: instant filter,
  "showing n of m", named sets via GUI `/api/filters|save|delete` (gui_state filters; file:// -> localStorage),
  the page's last filter in localStorage pyo_filter:<path>; favorites select-all and mass actions only on shown
  rows (event 'pyofilter'). GUI start rewrites favorites.html (new page code). CSV = what is shown: rows carry
  data-ev = `report.event_key(target, utc)` ('target|YYYY-MM-DDTHH:MM:SS'); GUI `pg.shown_keys(frame)` reads the
  visible rows' keys from the iframe (ui.run_javascript, getHtmlElement(id).contentDocument; None if unreadable ->
  all rows) -> `exports.only_shown(pairs, keys)` keeps and orders them (hits_csv, fav_csv, bodies_csv; toast says
  how many). Results tab loads the existing hits_report.html at start (gui_results.connect). create_hits_view replaces the view only when its SQL
  differs (BEGIN IMMEDIATE, a concurrent creation tolerated): dropping it on every connect made the GUI start fail
  ("view hits already exists": backfill thread + write_page connecting at once).
  Horizon applied afterwards (2026-10-22): view column `site` (runs.summary site.name via LEFT JOIN), SQL functions
  `horizon_alt(az)` (list's site = last run of the series) / `horizon_alt(az, site)` registered in where_keys
  (`_horizon_functions`: horizon.altitude on sites.py points, `db._horizons()`; NULL without a horizon),
  db.FUNCTIONS for the GUI help (SQL_NAMES in gui_results); bar field `hzc` "clear of horizon >=" (rows data-faz,
  favorites data-fsite; page `report.horizon_js` = window.PYO_HZ of its sites; JS hzAlt = horizon.altitude; no
  horizon -> pass); SQL template "(horizon_alt(star_az, site) IS NULL OR star_alt - horizon_alt(...) >= v)".
  Checked: favorites page vs Python horizon.altitude, same 9 of 20 hidden at 5 deg. `db.filter_to_sql(spec)`
  (FILTER_SQL / FILTER_HIDE_SQL; often-unknown fields as "x IS NULL OR ...", unc = star_sigma <= 0.5 radius, only
  +moon -> /* comment */, no column): the SQL box is filled from the frame's bar when opened empty
  (`sql_from_bar`, also a button); checked equal to the bar's selection on real data for 14 specs. Verified in headless
  Chrome: G <= 12.5 + sort by Max dur -> CSV of the 15 shown rows, longest first. Verified in headless Chrome
  (G <= 12.5: 15 of 29; shared set offered in Favorites; SQL apply/clear). tests/test_db.py, test_report_filter.py.
- `pysyzygos/doubles.py`: close/double stars per event. Local: `companions()` from `LOCAL.cone` (radius
  `companion_radius_arcsec`, <= 5 mag fainter, proper motion to the event date), `blended_drop`, `fields()` (blend_*,
  mag_drop_blended, double_hint only if the drop changes >= 0.1 mag or Gaia flags). Online (`gaia_online_check`):
  `search.online_double_check` after pass 2: one async ADQL job (OR of circles, daemon thread, 120 s timeout) ->
  `online_fields` -> `db.update_events` (this run's events in the results database).
  `archive_status()` (2026-11-25, archive down for maintenance answers status 200 + a 1.5 MB HTML page that astroquery's
  import printed into the log): URL_GAIA_TAP_AVAILABILITY once per process before any astroquery.gaia import
  (fetch_online, fetch_star_errors, search.gaia_cone, starcat._gaia_ids); reason in LAST_SKIP -> run warning.
  New record fields go at the END of the hit record (the log is appended; mixed headers otherwise).
- `pysyzygos/starinfo.py` (1.5.5, 2026-11-21, user's request; `pysyzygos star-info status|add|remove|lookup`): WDS
  (GSU's current wdsweb_summ2.txt, URL_WDS_SUMMARY, fixed columns per wdsweb_format.txt, precise coords 113-130) and
  AAVSO VSX (vsx.dat 209-byte lines, URL_VSX_DAT + CfA mirror, streamed 2.2 GB, numpy fixed-width parse `vsx_block`,
  rows brighter than VSX_MAG_MAX 17 at max and not 'constant': 6.0 M of 10.3 M, 0.29 GB, 2 min, 1 GB peak) at each
  event star. search `star_info_check` after online_double_check -> `starinfo.check` -> db.update_events; mode
  config `star_info` / env PYSYZYGOS_STAR_INFO (GUI System checkbox `pg.si_chk`, gui_state star_info -> run_process
  auto/off): auto = local copy per catalog when installed (HOME/star_info/<name>.npy RA-sorted + .json; gitignored,
  cleanup DOWNLOADS), else VizieR (one ASU cone per star, both tables, ONLINE_THREADS 3, failed ones once more
  alone, ONLINE_MAX 500 -> run warning). Measured 2026-11-21: VizieR 0.12-0.6 s per request; CDS XMatch was
  unreachable and VizieR's WDS copy has no Obs2/Nobs/SpType. Match: WDS primary or companion (last PA/sep) within
  WDS_RADIUS 5", VSX within 3" with G inside the range +- 1.5 (other bands 3), at the event and moved back to J2000
  by the star's pm. Record fields (end): wds, wds_sep_arcsec, wds_dmag, var, var_type, var_amp_mag, star_info;
  db.HITS wds/wds_sep/wds_dmag/var/var_type/var_amp; report `star_info_mark` (span.swds/.svar in star_mark), filter
  flags wds/var (FILTER_HIDE_SQL), exports star_mag " WDS"/" var". System tab block (si_box per catalog: tick =
  download, untick = delete dialog; "Update local copies"). `net.read_first(ok=net.asu_ok)`: VizieR error pages with
  status 200 (CDS "Page unavailable", CfA STDB_ERR) count as no answer (pmcheck, doubles too). tests/test_starinfo.py.
- Orbit solution (1.11.1, 2026-12-18, user: JPL's page shows only the newest): `targetorbits.spk_solution(path)` reads
  'Target body ... {source: Horizons_SPK:JPL#28}' from the SPK's comment area (plain bytes, no SPICE) -> searchstate
  ORBIT_SOLUTION per target at load -> record orbit_solution (end; NIMA keeps orbit_source, then 'over JPL#28') -> report
  `orbit_text` (asteroid hover), `sbdb_title` (the link's hover), favorites `orbit_info` (event_info Object "Orbit"; moved out of Prediction), globe footer, db.HITS orbit.
  Binary bodies ('617+P', own Horizons vectors) and planets: none.
  Two orbits (1.11.1, same day, user: "NIMA always" is blind, show both): config `orbit_compare` (True) -> nima_orbit
  fetches NIMA also when JPL drives (any mode) -> searchstate ORBIT_ALT {kind nima|jpl, label, path, det};
  `targetorbits.other_orbit` (context manager: furnsh NIMA over JPL / unload the loaded NIMA file), `orbit_difference`
  (OD: across/along in the fundamental plane, dt = -along/speed), `alt_line_wanted` (constants ORBIT_ALT_FRAC 0.10 of
  2r, ORBIT_ALT_MIN_KM 1); `pathsigma.compare_orbits` in finish (perr_jpl kept before NIMA's override; each orbit's
  across/along 1 sigma; flag 'disagree') -> record orbit_alt, orbit_alt_across_km, _dt_s, _sigma_km, _sigma_s, _flag,
  _line (end); write_hit_maps: paths orbit_alt (center) + orbit_areas (both edges) -> KML "Other orbit <label>" and
  polygons "Shadow path, orbit <label>" (report LINE_STYLES/AREA_STYLES slate #475569; kml_to_data fit 'areas' only
  without a Centre line); report `orbit_alt_info` (ground via ground_scale), `orbit_alt_text`, `orbit_alt_mark` (time
  cell, ORBIT_ALT_NOTE_S 1 s; red swarn when disagree), favorites "Other orbit", exports event_time, db.HITS orbit_alt*.
  NOTE nima_compare_failed. Not for binary bodies/components, planets; `pysyzygos maps` redraws without it (ORBIT_ALT
  empty). Checked 2026-12-18 on (1172) Aneas (cached NIMAv9): JPL-driven and NIMA-driven runs mirror each other
  (-6.43/+6.43 s, 4.79 km), event times 7 s apart. tests/test_orbit_compare.py.
- OWC's public look-up answers 401 since some time after 2026-11-03 (seen 2026-12-17): owc.LoginNeeded, one request then
  stop; never work around it; ask H. Pavlov. `owc.cached_id` -> Tangra report owcEventId.
- `pysyzygos/owcmy.py` (2026-12-20, user's own key): OWC's documented My Events API (URL_OWC_MY_EVENTS api/v1/,
  header OW-ApiKey; events/list, events/details-list, owc/event/my/<Id>/occelmnts; rules: own announced events only, a
  few fetches a day, each user's own key, never bulk; URL_OWC_API_HELP). Key in home.config_dir()/owc.json (mode 600;
  env PYSYZYGOS_OWC_KEY), `masked`, `looks_valid` (32 hex), `get` (401 -> LoginNeeded), `events`. GUI System
  `owc_panel` (layout of gui_observation.hub_panel; both say: same email for OWC and IOTA Hub, the Hub links the
  accounts by it). "Check OWC Feeds" (gui_results.owc_check, both tabs) = `owcmy.check`: `details` (events/details-list,
  copy HOME/owc_my_events.json, MIN_FETCH_S 3600 unless force; gitignored, cleanup), `match` (number from Object '(n)',
  time within OWC_TIME_TOL_MIN incl. station times, star J2000 within STAR_TOL_ARCSEC 2" -> 'star', no star -> 'time'),
  `summary` -> owc.py's cache format (source 'my events', stations name/ChordOffsetKm/StationPos/Report, sigma1_km,
  my_id) so report owc_line, owc.info, owc.cached_id work. Cache kept (user 2026-12-20: only new/missing, minimize
  calls): check asks only records not in owc_cache.json (unmatched stored with event None); none -> no request;
  `clear` (System 'Clear OWC info') removes the cache and the copy. No key -> notice. Right-click on a line (report
  owc_line data-tid/data-utc, OWC_JS contextmenu -> pyoAsk -> GUI /api/owc/recheck -> `owcmy.find_record` (favorite,
  else results db) + `recheck` (force: one fresh request) -> the line updated in place; favorites page rewritten).
  Checked live 2026-12-20: key valid, 0 announced events (fields per the docs, untested on real data). Next: import into
  Favorites (memory owc-my-events-plan). The per-asteroid lookup is never made with
  this key. Tests set O.key_file to a temp file (else get('', ...) falls back to the user's real key).
- `pysyzygos/occelmnt.py` (2026-12-20, user: favorites to OWC Cloud's Upload Events page, which takes .occelmnt; no
  upload API: by hand): Occult's XML elements (spec: Occult help "FileFormat Occelmnt files", copy in GitHub
  manvalan/IOccultCalc; number formats as a real OWC file, Astrid docs/Configuration.md). `elements` (closest approach
  of the axis to the Earth's center `closest`, `date_axes` = ERFA pnm06a true equator of date, cubic fit over +-SPAN_RE
  1.3 Earth radii, Earth radii WGS84 a, t hours), `sub_points` (star: pointing.apparent - GAST (erfa gst06a, UT1 from
  astropy), Sun LT+S rotated to date), `orbit_values` (oscelt ECLIPJ2000), `event_parts` (record fields; G for B/V/R;
  Errors pathwidths = path_sigma1/2r, ellipse from ast_err_*), `export` (remaps.Redraw for orbits: the search's cached
  file, else today's; MAX_EVENTS 100), CLI `pysyzygos occelmnt`. GUI Favorites "Export .occelmnt" (pg.fav_occelmnt,
  pg.checked_fav_keys = ticked shown rows; fav slot; download from cache_path/pysyzygos_exports). Checked: Briggs vs OWC
  0.6 km/0.1 s, file -> center line 0.4 km, 7 favorites' sites 0.11 km/0.5 s (VERIFICATION 11; owc_refs/event_checks/
  Briggs_2026-10-20_HIP16880/occelmnt_check.py); OWC's upload page accepted a file of 3 (2026-12-20,
  all 3 known to OWC already: nothing added). Substellar longitude decreases with time (east rotation). tests/test_occelmnt.py.
- `pysyzygos/owc.py` (on by default since 1.3.3, user's decision 2026-10-20: low request volume; config `owc_feeds`
  (template True), GUI button "Check OWC Feeds" in Results and Favorites; the old key `owc_lookup` is ignored, since
  every config copy carried `owc_lookup = False`; still say little about it in public docs until IOTA/OWC agree): OccultWatcher Cloud lookup through the public
  event pages' interface `URL_OWC_API` (`events/?astNo=&dt=&bf=` then `event/<id>`; no login; `my-events` needs
  login: not used). Match by Gaia id (`gaia.id`) else time (10 min); 1 s pause, User-Agent PySyzygos; on click only
  (GUI "Check OWC Feeds" in Results/Favorites, `run.io_bound`); cache `<data folder>/owc_cache.json`; report `owc_line()`
  under the asteroid (tags, station count, hover: observer, signed distance km, commitment).
- Observation Manager Events page (2026-11-03): favorites/favall/list:<slug>/archive (`page_source`) as
  report.to_html in an iframe (`events_page`, meta pick=True: no select boxes/favbar, PICK_JS emits obs_pick with
  data-pick (favorite key) or data-ev (archive) -> `picked`; FAVPAGE_CSS for the note flag), served from memory
  (PAGES) at /fav/_obs_<src>.html by the route `fav_files`, which also serves favorites/ read only (the rows' map/
  preview links are relative to favorites/; lists: lists/<slug>/files/<key>). Filters only here:
  `report.group_events` (GROUP_TOL_S 600, same tid; e grp = 'tid|YYYY-MM-DDTHH:MM' of the first, nres) ->
  data-fevt/data-fnres, `filter_bar(groups, nres)` (`event_select`, 'results per event' LIM nres), `group_mark`
  button (PICK_JS toggles the evt select); archive nres = n_observers, `_archive_events` cached by CSV mtime,
  ARCHIVE_PAGE_MAX 3000 without a search (30 MB / ~15 s for all 17k). inbox/reports keep the plain ui.table.
- Anywhere-on-Earth favorites (2026-11-04): favorites.add takes `earth_site_of(record)` (scope 'earth': geo.earth_site
  of ground_lat/lon = name 'lat° N, lon° E' + ' (ocean)' by `geo.on_land` (ray casting on data/ne_110m_earth.json
  land rings), ele 0, scope 'earth') before the run's site; `backfill_earth_sites` at GUI start. tests/test_earth_site.py.
- Background catalog build (2026-11-04, gui_system): `start_build` = detached Popen (start_new_session / Windows
  DETACHED_PROCESS) of `catalog build --dir D --gmax G --workers N [--xref]` (starcat main: build, xmatch, then
  build_xref), output logs/catalog_build_<D>.log, state HOME/catalog_build.json (pid, dir, gmax, log, t0; gitignored,
  cleanup OUTPUTS); `build_progress` (starcat.status done/total from build.json + the log's last line, \r-aware
  `log_tail`), `pid_alive`, `stop_build` (killpg SIGTERM / taskkill /T; the pool exits in a few s), `build_folder`
  (free name: gaia_dr3_g18_v2 when the old one exists; `cds_missing`: a finished catalog of that limit without
  pm_xmatch or xref is offered again). Steps (2026-11-04, CDS down a day): `starcat.build_steps(d)` [(step,
  done|pending|skipped, detail)]; build main runs xmatch and xref each in its own try, prints the steps, exits with
  the failures; GUI `steps_of`/`pending`, `pg.cat_build_steps` lines, `pg.cat_build_retry` (same build again);
  xmatch without CDS (2026-11-05, CDS down 2 days): `cds_up()` probe, else (or on
  RuntimeError per stage) `xmatch_ucac5_local` (UCAC5_REC 52 B zone files URL_UCAC5_ZONES(+_MIRRORS CfA), cKDTree
  k=4 <= 0.2", dG 0.5) and `xmatch_ucac4_local` (own position match, J2000 + pm to 2016 <= 0.5", 1 mag; NOT the
  xref numbers: one Gaia star per UCAC4 star there missed ~48k pair members at G <= 16), `stages=`, checkpoints PM_CHECKPOINT pm_local_<stage>.partial.npz; kind-5 rows take a UCAC pm only with a smaller
  error; pm_xmatch 'source'; `_zone_blob(bases, name)` shared with ucac4_records (`_ZONE_BASE` dict per set);
  UCAC4 zones fall back to `URL_UCAC4_ZONES_MIRRORS` (CfA /ftp/cats/I/322A/UCAC4/u4b/, `_ZONE_BASE` sticks). build_xref low
  memory (2026-11-04, G 18.7 nearly OOM on 31 GB): `_rows_of_ids` block scan (XREF_BLOCK 16 M) instead of argsort of
  all source_ids, xref.npy via open_memmap, checkpoint XREF_CHECKPOINT xref.partial.npz (`_xref_checkpoint`, by
  build_id: ucac, 2-parameter records, then tyc/hip; removed at the end); find_candidates scans stars in blocks of
  block_cells/20 (each star's minima are its own: identical pairs, test_corridor) so a G 18.7 path with millions of
  stars stays within block_cells; pg.cat_build_tick every 10 s (ui.timer in connect): a
  finished build refreshes the header's catalog options once. Checked: a real start (13 files/min with 2 downloads,
  ETA ~4 h for G 18), progress, stop (all processes gone).
- Report map legend (2026-11-28): built per event in MAP_JS `legend(lines, title)` / `lgdName` from the drawn
  lines (KML names, first of each label, LINE_STYLES color + dash as swatch); with 'Body n' lines the Centre/Shadow
  limit entries carry the hit's name from the dialog title (before ' · '), bodies by their KML name. DIALOG has an
  empty `#maplgd`. The filter bar's buttons are `.mapbtn` too: a row's map button is `.mapbtn[data-k]`.
- `pysyzygos/components.py` (2026-11-04, `pysyzygos binary <favorite key> | --list`). Search (user, 2026-11-04,
  after first deciding "on request only"): for KNOWN (7 systems with JPL per-body ephemerides; + cache) each body is a
  target '617+P' / '617+S1' instead of the system (search.search_bodies in pass 1, BODIES, other_bodies -> paths
  'bodies' -> KML 'Body n center/limit <name>'; size `body_size` = Johnston r +-10 %, H shared by area; name, class,
  path uncertainty via components.system(); record system_id/body at the end; config binary_bodies). Pick:
  build_rows bin_km (binaries.zone_km for known()) added to screen margins; known() kept past a pre-screen filter.
  Report `target_label`, `part_badge`, `sbdb_id`; obsreport._name_parts gives the system's number/name.
  Checked: Patroclus 2026-01-04 at Seewis, reach 50 km: Menoetius hit 22:43:53.10, 14.3 km (= binary event), no
  Patroclus hit (408 km). Before that, on request only: `available(number)` (Horizons OBJ_DATA of
  k*1e8+2e7+number, k 9 primary / 1,2,3 satellites; cache_path PySyzygos_components.json, 30 d), `ensure_kernel`
  (Horizons vectors rel. Sun -> type-13 SPK PySyzygos_component_<naif>_*.bsp, alias '617+P' / '617+S1'), `sizes`
  (Johnston d1/d2), `site_pass`, `event` -> favorites/<key>/binary/ bodies.json/.md/.kml + favorite field 'binary'
  (kml relative to favorites/); GUI favorites `pg.fav_binary` (button shown when binaries.short), `pg.f_bin` table,
  draw_fav_map adds the bodies' lines + `pg.f_bin_legend`; report LINE_STYLES 'Body n center/limit' (colors unused
  elsewhere, limits solid); binary_mark hover names the button. tests/test_components.py.
- `pysyzygos/gui_observed.py` (2026-11-03): the archive event dialog (`dialog(key, buttons=)`), shared by
  gui_results.show_observed (adds its obs-check button) and the Observation Manager's "Archive record"
  (`archive_key_for`: archive row, or chords.archive_star of a favorite/report/inbox event; read only).
- `pysyzygos/chords.py` (2026-11-03, `pysyzygos chords archive KEY | reports P.. | fit JSON`, Observation Manager
  tab Chords): stations of one event -> fundamental plane (axes of date: obscheck.date_axes; q(t) = station minus
  predicted asteroid, spkcpo from the station 'CN', heights + EGM96 for WGS84 datums) -> d_xy/r_xy, p_ca, w, t_ca
  -> `fit` (least squares of the D/R radial distances; auto: ellipse >= 3 chords, circle 2, fixed predicted size 1;
  misses as limits; include flags/exclude) -> `svg` (sky view east left, Occult-like; station list; Occult's archive
  fit dotted = geo_x/y minus our geocentric prediction at the ARCHIVE's reference time). Sources: `stations_archive`
  (obs_sites order = Occult's numbers, contacts D/R paired by observer + lat/lon, 'x' -> include False),
  BODIES pairs per code (D/R main, G/B satellite, d/r 2nd star, g/b): one entry per chord, key 'body' (fit(body=),
  data fit_sat, `fit_lines`; ev 'sat' from sat_* fields; 524 archive events have such chords; e/f 'Unseen_Primary_
  event' and N rings -> result 'other'), FORMAT 3 (older chords.json rebuilt by the GUI); `pair_contacts`: a lone
  D or R = one-sided chord (fit uses each end present; Hertha: Dunham, 21 chords);
  `fit` = auto check around `_fit` (either axis sigma > 30 % or > 2.5x expected -> circle -> fixed, 'auto_note');
  `hint` (the body's JPL position, save() passes component primary / satellite I) breaks ties (1 chord: 2 sides).
  `component_offsets` (binaries: ev sat or binaries.short): Horizons vectors of k*1e8+2e7+number (9 primary, 1/2
  satellites I/II; no SPK for them) -> type-13 SPK -> offsets from the system's 'CN' position (ev components; plot
  markers, fit_lines "observed minus its own JPL prediction"). JPL's '617' = the SYSTEM, between the bodies
  (Patroclus +191,+34 / Menoetius -368,+152 km on 2026-01-04); the search predicts the system point too.
  `major_body` (archive names
  'Ganymede' -> bodies.parse M:/P: -> bodies.ensure_kernel, ev body_kind; auto fit = fixed known size; comets/Venus
  -> SystemExit message);
  `stations_reports` (saved reports, `report_group` = same asteroid within 10 min, abs paths; star = the favorite's
  corrected direction, else `archive_star` (local Gaia + corrections); archive fit/size attached when the archive
  has the event). Output observations/chords/<slug>/chords.json + profile.svg; a rebuild keeps fit_opts and include
  flags. GUI: Events "Chord plot" (`chords_job`: archive key / report group / favorite's `reports_of`), subprocess
  build (SPICE), refit in-process on table ticks, shape, misses. Checked: Hertha 2008 Dec 11 (20 chords) 101.9 x 60.7
  km PA 41.7 vs Occult 103.6 x 59.9 PA 40.6, centers within 0.4 km; reports route = archive route within 1 mm.
  tests/test_chords.py. Open: per-chord time shifts, satellites/2nd stars, shape models; RMS 4.2 vs Occult's 1.8 (2008
  slide): Occult may weight or shift chords.
- Observation GUI = "Observation Manager" (user's name; user doc OBSERVATION-MANAGER.md, linked from README and
  ABOUT.md Part 1; keep it in step) (2026-11-02, user's wish: strictly separate from the search GUI): `pysyzygos/gui_observation.py`
  (`pysyzygos gui-observation`, COMMANDS, port 8081, 127.0.0.1 only, server_mode.Guard without auth, own state
  gui_observation_state.json (cleanup SETTINGS); `build_page`: tabs Status (`status_lines`, NOT_YET), Events
  (`sources()`: fav (status observed) / favall / list:<slug> / archive (`archive_rows`: observations.db, read-only, by
  number/name/date, ARCHIVE_LIMIT 300; observer select) / reports), Report (form from obsreport.FIELDS by section,
  W widgets, `set_fields(only_known)` for imports, missing line, Find PyStarLight (roots: state pystarlight_dirs, else
  ../PyStarLight beside the data folder), uploads .event.json / .txt, Save, IOTA-ES .txt download)). Reads
  favorites/lists/archive only. `pysyzygos/obsreport.py` (stdlib): FIELDS (key, label, section, kind, choices) =
  IOTA-ES report form 2.03 (DVTI+CAM template; codes DATUM/TELESCOPE/METHOD/TIME_SOURCE/D_CODES/R_CODES/TRANSPARENCY/
  STABILITY as Occult's <Observer>), `from_favorite` (predicted D/R = best -+ chord/2, chord = dur sqrt(1-(d/r)^2);
  site equipment from sites.py by name), `from_archive(rec, contacts, observer)`, `from_pystarlight` (event.json of
  PyStarLight's viewer: step_fit.events[0] D_utc/R_utc, transitions sigma_s, SNR = step / first level's scatter, more
  events -> extra_events), `find_pystarlight` (os.walk, links not followed: OTEVideo is a link to an external drive),
  `to_iotaes` / `from_iotaes` (round trip; our extra fields PersonalEquationSec, GaiaDR3, TelescopeModel, MoreEvents),
  `save` (observations/<event_key>/<station>.json, created/source kept), `saved`, `missing`. observations/ is in
  cleanup NEVER and .gitignore. Never write into PyStarLight's data folders (read only). tests/test_obsreport.py.
  Round 2 (2026-11-02, user: data must come authentically from the recording): from_pystarlight returns (fields,
  note, origin {field: recording|analysis}); RECORDING_KEYS (metadata -> field, incl. proposed TELESCOPE-TYPE,
  APERTURE-CM, FOCAL-LENGTH-CM, FOCAL-REDUCER (field reducer), MOUNT, DATUM, TIME-SOURCE, EXPOSURE-S, CAMERA-DELAY-S,
  OBSERVER-2, STATION); GUI marks hints (from the recording / analysis / prediction; 'edited <origin>' with the
  given value), saved in the report's origin; `header(sources)` '... 2.03 - PySyzygos <v>; data from PyStarLight <v>'
  (provisional), `to_iotaes(f, extras, origin, sources)` (extras: TelescopeModel, FocalReducer, PersonalEquationSec,
  GaiaDR3, MoreEvents, DataFrom; GUI checkbox, state extras). Inbox: `store_analysis`, `inbox`, `matching` (favorite
  of the same asteroid and night); API (gui_observation.add_api): GET /api/obs/v1/, POST /api/obs/v1/analysis;
  --host/--server/--no-auth with the search GUI's server_auth.json; server_mode.Guard(token_paths, token_post)
  (search GUI default unchanged: read /api/v1/ and /fav/ only). Contract and checklist: docs/observation_interface.md.
  Local handshake (2026-11-02): `obsreport.api_setup(url, inbox, data_folder)` writes home.config_dir()/API_FILE
  observation_api.json at every local start (token 'pyobs_' made once, kept; mode 600; atomic), `api_key_ok` (hmac
  compare); local POST needs it (401), GET status open; server mode: Guard tokens as before. Search GUI Favorites
  button "Observations" (`pg.open_observations`, not in server mode): GET 127.0.0.1:GO.PORT/api/obs/v1/, else
  Popen `-m pysyzygos gui-observation --no-browser` (start_new_session, PYSYZYGOS_HOME, log logs/observation_gui.log),
  waits up to 20 s, refuses a port answering as another app, opens a new tab. Server mode too (user runs the search
  GUI with --host 0.0.0.0): started with GUI_ARGS host/--server/--no-auth, asked with the connection file's key
  (a 401 with realm PySyzygos also counts), opened by JS at location.hostname:8081 (the session cookie is per host,
  not port: one login); Guard(local_key=...) accepts that key only from a loopback client (checked: 401 via the LAN
  address); the connection file is written for 127.0.0.1 and 0.0.0.0 hosts. Port (2026-11-02, first default 8088 is
  held by a root service on 127.0.0.1 here; default now 8081, user's choice): without --port `free_port(host)` = first of PORT..PORT+PORTS-1 that binds
  (`port_free`; 0.0.0.0 conflicts with a 127.0.0.1 listener), explicit busy --port exits; the connection file's url
  carries the port, the button reads it (waits for a file written after its start, gives up when the child exits,
  log logs/observation_gui.log) and strips NICEGUI_* from the child's environment.
  Own power button (Restart/Quit; no Quit in server mode): `restart_app` execs `-m pysyzygos gui-observation` with RUN's
  port/host/--server/--no-auth (checked: same port, page reconnects); `port_free` sets SO_REUSEADDR (not on
  Windows) so a restart's TIME_WAIT does not count as taken. The two apps restart independently. PyStarLight instructions (for the
  user's PyStarLight session) were given as a scratch file, not in the repo.
- Report form "Check prediction" (2026-12-01): gui_observation `check_prediction` -> obscheck.check_report(fields,
  old favorite record, log, keep=observations/checks/<slug>) = search_at (factored out of the archive check's
  per-site search: +-1 h, today's orbit, no limits, geoid for WGS84) + hit on the report's Gaia id + compare_report
  (circular shadow r_km of the search; path_sigma1_km across; implied distance r sqrt(1-(dur/central)^2), side
  unknown). check_event still has its own copy of the search call (could use search_at). 2026-12-17: `choose_hit` (a binary's bodies on one star: the one named, else nearest in time), `level`/`verdict`
  (CHECK_SIGMA 1 along the track = sqrt(rss^2 - across^2) + timing), check.json keeps hits + inputs: reuse within
  REUSE_DAYS; GUI `auto_check` after open_report/take_over (state check_auto; S["check_no"] drops stale answers).
  `checkfiles.py` (user 2026-12-17: the check writes into the movie folder): make() -> <movie>-pysyzygos-preview.svg/.pdf,
  -map.png, atomic, nothing else there ever; camera_field from wcs.json + WIDTH/HEIGHT -> search_at(field=);
  config override preview_reach_km 0. svg_to_pdf: rsvg-convert, inkscape, Chrome/Edge headless (Edge untested).
- `pysyzygos/recordings.py` (2026-12-16, user: movie folders stay the master, no symlinks, relocatable, Win/macOS/Linux):
  named recording folders per computer (`roots_file()` = home.config_dir()/recording_folders.json; GUI System tab
  `folders_panel`, `recording_roots()` seeds it once from the old pystarlight_dirs), entries
  observations/recordings/<key>/recording.json = root name + relative path ("/"), files with sha256 (video:
  `fingerprint` = size + hash of the first MiB = the entry's id), copies of COPY_PARTS only (report, event,
  lightcurve, log), versions/, hub (uploads). `add` (by event.json path; RefError codes), `receive` (pushed files:
  `find_local` the same JSON content in the folders -> add, else copies, root None), `rescan` (new files while the
  analysis is unchanged), `state`, `locate` / `find_moved` (neighbors follow), `hub_files`, `merge_inbox` (old inbox ->
  entries, folders moved to inbox/merged). Only files inside the named folders (realpath): the API's key must not give
  access to others. Never write into movie folders (but checkfiles.py's three pictures). API `/reference` (docs/observation_interface.md 3a); PyStarLight
  does not use it yet (today's `/report` push becomes a reference by itself). Hub upload (2026-12-17): `GENERATED` = every
  PyStarLight output suffix (a new output there: add it), event.json as an attachment, `other_files` (unticked), dicts
  with tick/other, `hub_choice` per entry, WRITE_WAIT_S; iotahub.create_draft drops a blocked_extension. tests/test_recordings.py.
- `pysyzygos/tangra_report.py` + `pysyzygos/iotahub.py` (2026-11-30, user's request; plan in memory iota-hub-plan):
  the report as a Tangra JSON report v1 (spec URL_TANGRA_JSON_SPEC; contract docs/observation_interface.md 2c: the
  measuring program writes events/timing/generator, the Observation Manager `complete`s nulls from favorite/site/
  settings with origins, `check` before upload; prediction.source left out until "PySyzygos" is in the closed list,
  owcEventId + own optionalData.pysyzygos). `store` -> observations/inbox/<stamp>_<name>.report/ (report.json,
  received.json, files), `reports()`. gui_observation `POST /api/obs/v1/report` (multipart report/lightcurve/log/
  attachment; answer favorites + missing). iotahub: key in home.config_dir()/iota_hub.json (save_key mode 600,
  masked), Hub(): pages/events/observations/check, create_draft (declare -> S3 form POST without the key ->
  finalize, Idempotency-Key), submit (user's click only), delete_draft, report_files. Received reports in the GUI (2026-12-15: they were
  stored but never listed): `obsreport.inbox` lists *.event.json and *.report/, `from_received` -> `from_tangra` fills the
  form, S["received"/"received_dir"] feed tangra_now and psl_files; `from_fields(received=, edited=)`: received wins
  except fields edited by hand. Form fields timing_source / timing_device = reportData.timing.source / .device (IOTA
  Hub requires both). Upload and submit: Report tab (hub_draft, hub_submit).
  tests/test_tangra_report.py, test_iotahub.py (stand-in server).
- `pysyzygos/nima.py` (2026-11-06, user's request after a NIMA vs JPL check of our TNO targets: 2007 JJ43 56 mas
  apart, Achlys 103 mas, Quaoar 2.7): Lucky Star's NIMA ephemerides. `index` (URL_NIMA_INDEX page's `var Mtable`:
  [page, name, label, version, updated y/m0/d, last obs y/m0/d, a, H], months from 0; `target_key` number or
  designation; cache PySyzygos_nima_index.json 1 day, old list when offline), `details` (obj.php?p=: bsp path,
  last_obs, n_obs, rms, sigma table [YYYY-MM, s_ra, s_dec] arcsec 1 sigma; cached per page:version), `kernel`
  (PySyzygos_nima_<id>_v<n>.bsp; type 3, Sun-centred, body id = JPL's 20000000+n), `choose(mode, nima_last,
  jpl_last)` (auto: newer last observation, tie or JPL unknown -> NIMA), `jpl_last_obs` (sbdb phys 'orbit' ref),
  `sigma_arcsec` / `path_error`, `shift_components` (binaries: all body states + (NIMA - JPL primary) as type-13 SPKs,
  states taken before loading any). search: `nima_mode()` (env PYSYZYGOS_NIMA from GUI gui_state orbit_nima via
  run_process, else config orbit_nima), `nima_orbit(t, naif)` after the Horizons file in fetch_target_orbit (furnsh
  after: SPICE last loaded wins; id check; failure -> run_note nima_failed), NIMA_USED; search_bodies shifts within
  (PAD_DAYS - 1) d (the bodies' files end on whole days); finish: perr from NIMA, sigma_source "NIMA", record
  orbit_source/orbit_choice at the END; summary orbits_nima; report hover "orbit ...". GUI System `pg.sys_nima`.
  cleanup patterns. tests/test_nima.py. Only TNOs? No: whatever NIMA lists (TNOs, Centaurs, some Trojans).
- `pysyzygos/brightstars.py` (2026-12-09, user: "very rare, but potentially great events"): stars Gaia lacks or measures worse, per
  release data/bright_dr3.npy (543), bright_dr4.npy (279), shipped; rebuilt by `pysyzygos bright build --dir <catalog>`
  (Hipparcos-2 G <= 9 + VizieR UBSC J/AJ/164/36, UBAD J/AJ/163/131; `choose`, REAL factors, `replaces`: only Gaia kind 2, kind 3 by
  error, kind 1 against UBAD; doubles Gaia resolves left out), positions at the release's epoch. StarCatalog(bright=): added in
  near_path, corridor_stars, cone (source_id -HIP, kind 6 KIND_HIP), replaced ids left out; frame/rows stay Gaia's. Switch config
  bright_stars / env PYSYZYGOS_BRIGHT (0, 1, 'only' = the add-on alone, pick's second step). search: record star '' + star_hip,
  star_release 'Hipparcos/USNO', star_diam_mas/_km (end), no pmcheck. pick `bright_events` when the pre-screen's meta has no `bright` AND `a.bright_pass` (2026-12-12: optional, default on again the same day once the mirror held only a bright pre-screen; config pick_bright_pass, --bright-pass/--no-bright-pass, GUI Pick `pg.p_bright`, gui_state pick_bright; ~2 min for 20 d):
  `near_asteroids` (two-body, pass_margin_deg) then run_screen. prescreen meta/SHARE_KEYS bright (partials from before go on without).
  lunar.star_list uses its choice and positions. report star_label, `big_star_mark`. Checks: docs/verification/bright_star_check.py,
  leona_betelgeuse.py; VERIFICATION 8. tests/test_brightstars.py (tests with made-up catalogs: PYSYZYGOS_BRIGHT=0).
- `pysyzygos/lunar.py` (1.9.0, 2026-12-07, Moon tab phase 1; Moon docs: `MOON.md` (details, checks), manual chapter ch_moon (2026-12-10), slides section; README section "The Moon, eclipses and transits" (2026-12-11)): `pysyzygos moon --start
  --days [--site --gmax --bright-gmax --all --csv]`. Import-safe (spice and catalog passed in). `SiteObserver`
  (WGS84 site; pos, target(name, et) = spkcpo 'CN' from the site, alt_az): the observer is an object so phase 4
  (observers in space) is another class. Scan: `track` (Moon from the observer every STEP_S 600 s) ->
  `candidate_rows` (StarCatalog._path_rows within the disk + PAD_DEG, + hpm rows) -> `approach` -> per candidate
  propagate_exact + astrometry.corrected_star_dir(..., "MOON") -> `solve` (minimize the ray's distance from the
  Moon's centre, brentq D/R at MOON_RADIUS_KM 1737.4) -> `contact` (PA, `cusp_angle` CA Occult's sign + dark / -
  bright, limb B/D by the lit limb point, vn_kms, alt/az, Sun alt, elongation, illum) -> `visible` (moon_* limits,
  DEFAULTS; None = site's min_alt / max_sun_alt). Checked 2026-12-07: contacts on the limb to 0.0 m (astrometric);
  on APPARENT places (astropy DE440, SPICE stelab) the star is ~90 m outside: aberration stretches angles by v/c,
  so an apparent-place check must not use asin(R/d) as the disk radius. tests/test_lunar.py.
  Limb: LIMB_RADIUS_KM = MOON_RADIUS_KM 1737.4 + MEAN_LIMB_KM 1.42 (until the LOLA profile). Archive check
  (docs/verification/lunar_archive_check.py, VizieR VI/132C Lunar Occultation Archive: per observation site, time,
  O-C and LimbH from Occult/LOLA; stars by XZ80Q number, I/291/xz80q): ours - (OC + LimbH) = 0.771 km constant
  (Occult's limb reference radius), MAD 12 m, no PA/altitude trend; observed limb 1.445 km above 1737.4 (spread 1.31).
  Archive doc: Herald's limb = LOLA 1/512 grid in a [P,D] frame (P 0.01 deg, D 0.02 deg over +-20 deg, 72 M points),
  refraction below 30 deg alt by raising the site (ES 1969 2E). VizieR CDS was down (404) 2026-12-07: CfA mirror.
  Stars: `star_list` = Gaia rows (frame full, + epoch_jyear, star_source, hip, sigma_mas) merged with
  `pysyzygos/hipparcos.py` (Hipparcos-2 I/311/hip2 + V, V-I, HD of I/239/hip_main; HOME/hipparcos/hip2.npy, cleanup
  DOWNLOADS; `pysyzygos hipparcos status|add|remove|fit`; G = V + FIT_G_MINUS_V(V-I), fitted on 87,868 xref stars,
  RMS 0.05): match by the xref's HIP number, else MATCH_ARCSEC 2" + MATCH_DMAG 1; unmatched -> added (source_id
  -HIP, KIND_HIP 6, "HIP n"); Gaia sigma (gaia_local.star_sigma_mas) > Hipparcos' at the date -> Hipparcos'
  astrometry. Aldebaran, Spica, Antares, Regulus, Pollux are not in Gaia DR3 (Alcyone: 2-parameter). `place` =
  exact position (Gaia: propagate_exact; Hipparcos: hipparcos.propagate from J1991.25). tests/test_hipparcos.py.
  Results: `record` (target_id TARGET 'L:Moon', kind moon, best = D if observable else R, d_/r_ visible, limb, pa,
  ca, cusp, alt, az, sun_alt, vn_kms; star_name, star_source, star_sigma_mas), `summary` (kind 'moon'), `save` ->
  db list LIST 'moon' (contacts D/R) + export CSV moon_log.csv; CLI saves unless --no-save, --fresh. report layout
  'moon' (`html_row_moon`, header_info kind moon, auto by run kind or all tid L:Moon, td.muted), route
  /out/moon_report.html, cleanup OUTPUTS. GUI `gui_moon.py` (tab "Moon" after Planets & Moons: m_start, m_days,
  m_gmax, m_bgmax, m_fresh in gui_state moon_*; run_moon -> `pysyzygos moon ...` with env site/catalog, then
  build_moon_report; moon_csv = the raw CSV). System tab `pg.hip_box` (hip_refresh/hip_toggle). No favorites for
  Moon rows yet (map_cell with fav=True hides the star).
  Candidates: `approach` = every pass (cKDTree on the track, runs of grid points; a window can hold several
  passes of one star); hipparcos.near_path = cKDTree on all track points (thinning missed stars on long windows).
  Checked 2026-12-07 vs the RASC Observer's Handbook 2026 (IOTA, Occult4), all 18 standard stations, every star
  event: 593/593, CA within 1 deg, dt +1.6 s median, MAD 2.3 s (owc_refs/lunar_rasc2026/compare18.py: the table's
  date is its FIRST station's; other stations can be the day before/after).
- `pysyzygos/limb.py` (2026-12-08, Moon phase 2): `pysyzygos limb status|add|remove`, System tab `pg.limb_box`
  (limb_refresh/limb_toggle). moon/: NAIF moon_pa_de440_200625.bpc + moon_de440_250416.tf (FRAME MOON_ME = DE440 in
  DE421 ME = LOLA's), LOLA ldem_64.img (GRIDS, Grid = memmap int16 x 0.5 m above R0_KM 1737.4, pixel centres (j +
  0.5)/ppd from 90 N / 0 E; Heights = layered sources, finest first: now one). `profile(H, R, s, pa)`: max over D
  +-DMAX_DEG 6.5 (step 1 px) of (R0 + h) cos D at u = cos D (cos P n + sin P e) + sin D s; `orientation` at et - lt.
  lunar: `closest`, `contacts(radius)`, `profile_crossings(t_lo, t_hi)` (1 s exact Moon positions -> 0.25 s
  interpolation, profile over the PAs passed at half-pixel steps, brentq, fallback to the interpolated crossing at
  near-tangent sign flips), `on_profile` (bracket between spheres R0 + LIMB_H_MAX_KM 10.9 / R0 + LIMB_H_MIN_KM -9.2;
  inner not reached = graze: whole passage); search(heights=) uses the outer sphere for candidates, skips
  refinement when no sphere contact is visible (unless keep_all). Records limb_profile, graze, crossings,
  d_/r_limb_h_km; report graze badge + header limb. CLI: profile when installed, --no-profile, WARNING otherwise.
  Checks: archive LimbH = ours + 0.685 km (Occult from 1738.09 km), MAD 14 m; Handbook (3 stations) +0.3 s / 1.7 s.
  tests/test_limb.py (synthetic grid, stand-ins).
- `pysyzygos/moonpreview.py` (2026-12-08): per observable contact an SVG (lunar.write_previews after the search,
  unless --no-save; config moon_previews, moon_preview_scale; maps/<report.map_stem>_<D|R>_<star>.svg -> record
  d_/r_preview -> report html_row_moon "D"/"R" prevbtn). `data(spice, obs, cat, ev, phase, heights, fov, ...)`
  (offsets in arcsec from the star at the contact, x east y north; Moon fixed, star track = rel(t) - rel(tc);
  outline profile 1 deg / 2 px, magnifier ZOOM_ARCSEC 40 at half-pixel PA steps; stars behind the limb dropped)
  and pure `render_svg(d)`; `_lit_polygon`: sunward limb half + terminator ellipse w cos t + u cos(alpha) sin t.
  ~0.25 s each. tests/test_moonpreview.py (lit area = illuminated fraction).
- `pysyzygos/moonmap.py` (2026-12-08): lunar visibility map per event (lunar.write_maps for observable events with
  G <= moon_map_gmax 6; config moon_maps, moon_map_grid_deg 1.0; maps/<map_stem>_map_<star>.kml -> record map_kml,
  global_start/end_utc -> report build_event kml_abs -> Map button). `fields(spice, s, et_ref, radius)`: span where
  the axis is within limb + Earth radius, TIME_STEP_S 60 grid; per point (block 6000) distance from the axis in the
  plane, Moon/Sun altitude, D/R by the first/last step inside (linear), alt_d/alt_r/alt_ca/sun_d/limb_d/dmin_km;
  `global` = exact touch of the WGS84 outline (brentq). `contours` (marching squares, NaN cells skipped, zero-length
  segments dropped, joined), `sample` (bilinear), `kml` (areas = contours of min(alt_d, alt_r, lim) etc. with
  padding -> closed rings; limits split solid/dotted by alt_ca; LINE/AREA names = report LINE_STYLES/AREA_STYLES).
  report: kml_to_data reads Polygons (polys, fit 'areas'), MAP_JS draws them (areas group, zoomAreas), legend has
  them; lgdName 'Disappearance at ' -> one entry. tests/test_moonmap.py. On request: report html_row_moon
  `.mkmap` (hidden; MOONMAP_JS shows it over http) -> GUI `/api/moon/map?star=&d=` (gui.main, async subprocesses)
  -> `pysyzygos moon --map-event STAR_NAME D_UTC` (lunar.map_event: record by star_name + d_utc in the current 'moon'
  series, map_kml into the record, export) -> report rebuilt -> sessionStorage pyo_open_map opens it after the
  reload. Moon tab `pg.m_mapg` (gui_state moon_map_gmax) -> --map-gmax.
- `pysyzygos/graze.py` (2026-12-08): `_Site` (WGS84 point as a lunar observer), `closest`, `limit_point` (brentq on
  the latitude of min_t distance = radius; samples re-evaluated before brentq), `limit_line`; REF_RADIUS_KM 1738.09
  (IOTA's/Occult's smooth limb: our lines +13 m median, 136 m MAD vs their 2026 lines; 1737.4 is 0.64 km off);
  `analyse(spice, s, et_ref, site, heights)` (line at h 0 and site height +-150 km, nearest point, perp INTO the
  zone, offsets -4..+4 km (wider for the site, <= 12), rows of profile_crossings per offset, band), `hidden_intervals`,
  `svg` (diagram), `kml` (Graze limit / at height / outermost event + Observer). lunar: record star_dir; `_find_event`,
  `_star_dir`, `graze_event` (CLI --graze-event STAR_NAME D_UTC; GRAZESVG=/MAPKEY= lines) -> GUI `/api/moon/graze`
  -> report "Graze…" (.mkmap data-api=graze; rows with graze or limb_dist_km < 20) / "Graze" (prevbtn) / "Graze map"
  (e gkey from rec graze_kml in report main). tests/test_graze.py. IOTA check: owc_refs/lunar_rasc2026/grazecheck.py.
  Grazes within reach (user's design: one Moon list, a checkbox, the site's reach): search(graze_reach_km=)
  widens the candidate disk by the reach; a star NOT covered at the site with d_min - REF < reach -> `_graze_event`
  (quick Moon/Sun look at the site, `graze_near` = limit_point on the site's meridian + one 0.2 deg east -> the
  perpendicular's foot -> limit_point there; dist <= reach; side N if the line is south of the site) -> ev graze_only
  (D = R = contact at the nearest point, visible there), record graze_only + graze_line_*; report html_row_moon graze
  cells; _find_event matches best_utc when d_utc is empty; no previews for them. CLI --grazes, --graze-reach; GUI
  `pg.m_grazes` (gui_state moon_grazes).
  Kept events (user, 2026-12-08: not the asteroid favorites): record `kept`; report `.keepbtn` (☆/★ in the star
  cell, enabled over http by MOONMAP_JS -> GUI `/api/moon/keep` -> `lunar.set_kept` (newest row; unstar clears older
  copies) + report rebuild; flag 'kept', filter_bar(kept=) "only: ★ kept"); `lunar.save` carries them: `kept_events`
  before start_run, a new event `same_event` (star, site_name, KEEP_TOL_S 300) takes the star + KEEP_CARRY fields
  (old row unstarred), fresh series: the others copied (`_copy_event`, own run_id and contacts). `_find_event` =
  newest match. CLI --keep/--unkeep. Moon report: Site column always (to_html's site_col excludes moon), graze
  titles "from <site>"; buttons carry data-site -> API site= -> CLI --event-site -> `_find_event(..., site=)`
  (the same event at two sites: the row's own site; its run summary gives the position).
- `pysyzygos/moonbodies.py` (2026-12-09; MOON.md "What it covers" / "Not modelled"): planets and their moons
  behind the Moon, a solver beside lunar.py's (untouched): both bodies from the site at every time, sep against rho =
  asin(R/dist): C1/C4 rho_m + rho_t, C2/C3 |rho_m - rho_t|, centre rho_m (`solve`: type total/annular/partial, c1..c4,
  mid_d/mid_r; works for "SUN" too, not listed yet). `scan` (geocentric, hourly, de440 names; BARY) -> `approaches` at
  the site -> `system_targets` by magnitude -> bodies.ensure_kernel (+-1 d; offline: barycentre, no moons, a run
  warning) -> `event` = lunar.search's dict with D = C1, R = C4, ev['body']; `hidden_by_planet`; `visible` (daylight rule
  moon_daylight_mag, DAYLIGHT_ELONG_DEG 15). lunar: `--planets`, record fields body, body_event, body_diam_arcsec,
  body_coverage, max_utc, c1..c4_utc, mid_d/r_utc, d_/r_hidden (end); db contacts C1-C4; summary planets.
  Previews/maps (step D): moonpreview.data with ev['body'] (time = mid_d/mid_r, else et_ca; smooth limb; d['disk'] rings,
  `neighbours`; magnifier 3.2 disks; cat may be None), moonmap.fields(body=(SPICE name, r_km)): direction per point, cone
  of the first touch (`axis`), dmin_km scaled to radius_km = touch, din_km < 0 = hidden -> KML "Fully hidden limit";
  write_maps: planets only, moons via Map… (map_event: `spice_name`); file names `lunar.file_tag`. They have star '' : report.dedupe and lunar.same_event then compare star_name (Jupiter, Io and
  Ganymede within 300 s were one row). GUI `pg.m_planets` (gui_state moon_planets, default on), `pg.m_stars` (moon_stars; off ->
  `--no-stars`: no catalog, Hipparcos or limb loaded; summary star_search). The Handbook's planet
  times are the disk's CENTER. Checks: owc_refs/lunar_rasc2026/planets.py (112/112), planet_limits.py.
  tests/test_moonbodies.py.
- `pysyzygos/eclipse.py` (2026-12-09; step E, F open): solar eclipses in the Moon list: body 'S:Sun', moonbodies.solve with
  moon_km OUTER_KM (k 0.272508) and inner_km INNER_KM (k 0.272281: NASA's convention; LIMB_RADIUS_KM made totality 6 s
  too long), Sun from config sun_radius_arcsec. `search` (new_moons -> approaches), `event` (ev['eclipse']; visible = Sun up,
  no site limits; `seen`), `contact` P/V, record fields eclipse_mag/_max_alt/_max_az/_seen/_seen_utc/_central_s, d_v, r_v,
  path_type (end). `central_point` (surfpt, light times from the ground point), `_limit` (brentq across the track), `path`;
  `make_map` = moonmap.fields(cover=True: cover, vis, et_max) + path -> KML ("Centre line", "Path limit", "Path of",
  "Covered N%", "Maximum at": report LINE_/AREA_STYLES); `phases`/`phases_svg` (views: contact pa/P/V of the touching point, total C2/C3 opposite the Moon's centre; white tick,
  bead glow at total C2/C3, the non-total Moon: `moon_art` = the user's drawing data/moon_sketch.svg (its disk group, ids fmBase/fmClip, fill none) at
  MOON_ART_OPACITY 0.5 over a background disk; MOON_SKETCH ellipses without the file; pyproject package-data data/*.svg) -> d_preview, button "Phases" (totality: the user's own 2024 corona photo
  data/corona_2024.jpg as a data URI, metadata stripped, Sun's north pole up, drawn turned by
  `sun_axis`; pyproject package-data data/*.jpg). lunar:
  --eclipses, write_maps/write_previews/map_event branches; GUI `pg.m_eclipses` (gui_state moon_eclipses, default on).
  Check: docs/verification/eclipse_path_check.py FOLDER (NASA tables). tests/test_eclipse.py.
  Baily's beads (2026-12-10, `beads.py`, on request): g(P) = Sun's far edge - LOLA limb (BB.1) around the contact (WINDOW_DEG
  60, half-pixel PA steps), `real_contact` (BB.2: total max g = 0, annular min g = 0, brentq), `frame` (beads + band binned
  BIN_DEG 0.1 for the picture), `stretches` (beads' phase, total only: longest stretch < half the smooth crescent; annular
  has no single duration), `exposures` (BB.3 Espenak t = N^2/(ISO 2^Q) + airmass), `svg` (frames zoomed ZOOM_DEG, radial
  PX_PER_KM, limb strips around C2 and C3, exposure table: `exposure_columns` = the site's telescope if known + DEFAULT_F
  f/8, f/10 at EXPOSURE_ISOS 100/400, '≤' past 1/8000 s). lunar `beads_event` (--beads-event Sun D_UTC; BEADSSVG=; record beads_svg,
  c2/c3_real_utc, KEEP_CARRY), `site_equipment(name)` (sites.py aperture_cm/focal_mm) -> GUI `/api/moon/beads` -> report
  "Beads…" (mkmap data-api=beads) / "Beads" prevbtn (data-src + ?m=<mtime>: no stale cache; MOONMAP_JS opens by
  data-src^=) + "↻" (mkmap data-lab: rebuild, e.g. after the site's telescope changed). tests/test_beads.py.
- `pysyzygos/transit.py` (2026-12-11, user's request): transits of Mercury and Venus, `pysyzygos transits --start --years
  [--all --earth --add --no-save]`, Planets & Moons tab expansion "Transits of the Sun" (gui_bodies run_transits, pg.tr_*,
  gui_state transit_open/years/scope; route /out/transits_report.html). moonbodies.solve got `front=` (the body in front;
  moon_km = its radius) and `max_s`; transit.solve = planet in front of 'SUN' (type 'annular' = full transit, shown as
  'transit'). `conjunctions` (12 h geocentric scan, < NEAR_DEG 0.40, planet nearer than the Sun: superior conjunctions were
  'transits' once), `GeoObserver` (geocentric contacts = published tables), `on_disk` (x/y solar radii, P, V), event =
  lunar.search-like (D = C1, R = C4) + ev['transit'] -> lunar.record (transit.record_fields: target_id P:Mercury, kind
  'transit', geo_*_utc, transit_*), lunar.save(lst LIST 'transits', CSV transits_log.csv); summary kind 'transit' ->
  report layout moon (title, header_info branch, html_row_moon `transit` branch, button Track, no ☆/Map…). `track_svg`,
  `alt_range`/`areas_kml` (shared with lunareclipse: the body's altitude over a span on a 2 deg grid; areas 'Transit seen
  in full/part', report AREA_STYLES). Check docs/verification/transit_check.py (NASA catalogs; future dates shifted to the
  catalog's predicted Delta T).
- Off-Earth pick and search (1.10.3, 2026-12-13, user: "screens, picks and search can run off earth: Mars,
  spacecraft (Hubble, Webb, ... or custom coordinates/orbits)"): `pysyzygos/spacecraft.py` (PRESETS name -> Horizons
  id, center 399/10, step min, Sun elongation; `load` = Horizons VECTORS in pieces (HORIZONS_MAX_ROWS) or an own
  orbit (`own_states`: prop2b with GM from the pool else constants.GM_KM3_S2, or linear) -> type-13 SPK (cache,
  sha1 key) + body_alias 'OBSERVER <NAME>'); observer.`Space` (kind 'space', center = the alias, frame J2000,
  surface a = 0, blockers [center, EARTH, MOON]) + module `sky_clear` (SC.2) + `from_site(spice, site, et0, et1,
  cache)`. search.py: SITE_BODY earth|mars|space; after the kernel prologue: Mars kernel (mars.load) or SPACE =
  from_site, SURFACE/CENTER from it; obs_loc = EarthLocation (Earth, unchanged) else the obs_geo dict (star_test,
  target_test_corridor accept a dict); `_site` returns SPACE for body space; space: alt 90, sun_alt -90, az 0,
  observable = Space.visible, ground_distance 1; no KML/globe in space, globe Earth only; EARTH scope Earth only;
  records + site_body, observer (end, off Earth only); run summary site body/observer (off Earth only: Earth
  summaries unchanged); run_warnings note on Horizons' Earth-view sigma. Pick: cfg site_dict; off Earth a.site_obs
  -> prescreen 'none' (message), spacecraft SPK built in the parent; workers `_init(..., site, et0, et1, cache)` ->
  `screen.make_site` (Site(body=...) or `SpaceSite` with at() zeros + `visible_grid` vectorized); orbits.astrometric
  (center=); screen per-candidate space test. Moon search and transits refuse space (mars.refuse = any non-Earth).
  Report: header_info Site line for space/Mars, Mars tiles + OPM attribution (MAP_JS), no pin in space. GUI Site:
  Planet Earth/Mars/Space, `pg.space_row` (sc_sel presets/Horizons id/'own', sc_orbit one line -> `parse_orbit`),
  map and position hidden in space. Checks: Webb/Chariklo 2022 (VERIFICATION 9.5), Mars path self-consistency
  < 1 mm, Earth baseline identical. tests/test_space_observer.py. Trajectory record (same day, user: "how up to
  date ... future undefined after manoeuvres"): spacecraft.`trajectory_info` (Horizons OBJ_DATA) -> `parse_record`
  (kind tle | navigation (DEFINITIVE row end, or 'fit/data/tracking ... through DATE') | unknown; measured_to) saved as
  <ephemeris>.json; `_stale` refetch after constants.OBSERVER_MAX_AGE_DAYS when the window passes measured_to; load(
  fetch=False) offline (search passes not LOCAL_ONLY); `LAST`; `quality`/`describe_quality` -> search record
  observer_ephem (end, space only) + OBSERVER_EPHEM worst -> run_warnings; pick WARNINGS for the window end. Manual
  chapter ch_offearth.tex (moved the Mars transit subsection and the off-Earth section out of ch_more).
  Report (user's findings): `report.off_earth(e)` (rec site_body), NO_MOON (to_html: all events off Earth -> no Moon
  dist column; `moon_cell` empty per off-Earth row), MAP_JS tiles per event (d.tiles, else TILES; tlayer/turl swap),
  paths[key]['tiles'] = URL_MARS_TILES for site_body mars (report main, favorites.write_page); gui_favorites
  `fav_tiles(body)` (pg.FAV_TILES) in draw_fav_map. Site tab map stays visible for space sites (hiding it lost
  Leaflet's tiles; only lat/lon/ele hidden).
- Archive pick (1.11.1, 2026-12-22, user: find occultations already recorded in spacecraft images; OPTIONAL, nothing
  to install for ordinary use): `pysyzygos/spacecams.py` + data/space_instruments.json (TESS: cameras, CCID-80, cadences
  ffi_cadence_s by sector, rejection 8 of 10 frames; cameras.py lists the CCD). `pick --instrument TESS --sector N`:
  needs tess-point (extra `space`, module tess_stars2px, MIT; else exit 2 with INSTALL_HINT; selfupdate keeps it);
  window = MIT's FFI times (URL_TESS_FFI_TIMES -> HOME/tess/, MAX_AGE_DAYS 7; gitignored, cleanup DOWNLOADS), observer
  dict(body space, spacecraft TESS), reach and reach_sigma default 0, prescreen none, no horizon, a.site "TESS S92"
  (saved picks). `archive_opt` (plain data to the workers: ranges/dumps as ET) -> screen opt 'footprint': `Footprint`
  (tess-point's TESS_Spacecraft_Pointing_Data(trySector), camera boresights, `coarse` RADIUS_DEG 18 on the grid,
  `pixels` = radec2pix with SPOC offsets), `exposure` (fixed grid from each range's start), `dump_during`; no ground
  observability rule (cap/margin skipped); event fields camera, ccd, col, row, exposure_s, ffi_start_et, ffi_offset_s,
  momentum_dump, chord_s, dip_pct (upper: no frame rejection) -> pick CSV columns (end) + ffi_start_utc, ffi_file
  (`ffi_name`, camera config '*'), tesscut (URL_TESSCUT). spacecraft.parse_record reads "Last tracking data used is".
  Several sectors (same day): `archive_opt(name, spice, folder, sector=None, et0, et1)` -> sectors {s: cadence_s,
  kept, ranges}, dumps, window, skipped (unknown to tess-point -> WARNINGS); `sectors_in`, `describe(arch, span)`;
  worker `Archive` (`archive(arch)` cached): sector_at(et), coarse(U, ets, step) per sector's ranges, event_fields.
  GUI (user: the Site tab's horizon block swapped out): gui_site `pg.camfield_box/_sel/_info` (NOT pg.cam_sel: that is
  the sensor select), `pg.camfield_options(spacecraft)` (spacecams.for_spacecraft), shown for space + preset with
  instruments, hz_exp hidden in space; site key `instrument` (FORM_KEYS; collect only for presets); config site dict ->
  pick: `a.from_site` (archive by the pick's dates, site's reach; reach_sigma 0 unless given); gui_pick ARCHIVE_COLS
  (columns swapped when rows have camera), tesscut slot link, `archive_info` in pre_info (local FFI table only, no
  download), no sigma-table question for archive sites; exports.pick_shown archive fields (cam = sector/camera/ccd).
  Checked: Thuringia 2025-05-26 S92 = the forum's numbers (VERIFICATION 9.6); a throwaway GUI pick of a made-up TESS
  site (Main belt ticked) found it, columns and cutout link shown. Camera field extras (same day, user): instrument
  'site' block in the JSON (`spacecams.site_equipment`: aperture, focal, sensor_mm one camera 62 mm, frames 1,
  max_exp_s 200, mag_limit 14) -> gui_site `pg.equipment_lock(key)` sets + greys the equipment fields and pg.cam_sel
  (LIMIT_KEYS stay free); collect writes them (removing the camera field drops its mag_limit). Space sites:
  `pg.show_art` puts `spacecraft_art.svg` (own schematic drawings per preset; others/own orbit: Earth + orbit) in
  `pg.sc_art` and hides `pg.map_box`/map_hint/occ_sel (shown again: run_map_method invalidateSize redraws the tiles).
  Search: `ARCHIVE` (after the observer set-up; tess-point missing or no sectors -> exit, skipped -> WARNINGS) ->
  handle_star drops events not in an image -> record `spacecams.record_fields` (end: the pick's archive columns;
  test_patch ns ARCHIVE=None). Checked: Thuringia search from a made-up TESS site = the pick (20:13:51.0, 4/2, 65 s).
  The Results report shows no archive columns yet. Not yet: the frame-rejection / noise ranking ("detectable"), K2,
  MAST ObsCore missions, cutout photometry.
  tests/test_spacecams.py (footprint part only with tess-point). Manual ch_offearth sec:archivepick.
- Planet transits from Mars (1.10.4, 2026-12-13): transit.`MARS_PLANETS` (+ P:Earth 399, L:Moon 301), `front()`,
  radius_km via front; conjunctions/solve/search(center=, max_s=) (Earth defaults unchanged: baseline G identical);
  main_mars adds search(targets=MARS_PLANETS, center="MARS", max_s=MARS_MAX_S 16 h) + ev['mars'] = mars.times;
  track(): no UTC geo table for Mars; `_companion` (PAIRS Earth<->Moon: dashed path + disks at the contacts).
  Checks: Horizons 500@499 hourly agrees (2014-06-04, 2023-10-25); NASA/Wikipedia rover dates June 3 / Oct 28 are
  not the UTC transit dates; Earth transits from Mars 1905/1984/2084/2163/2189 all found. Not yet: Horizons sigma from the observer's
  position, a fundamental-plane chart for space, 'anywhere on Mars', transits/Moon from space.
- `pysyzygos/constants.py` (1.10.3, 2026-12-13, user: "all (astro) constants and sizes, default distances, margins
  ... in one file"): physics/units (C_KM_S, AU_KM, PC_KM, DAY_S, GM_SUN, ARCSEC_PER_RAD exact, MAS_PER_RAD,
  MAS_PER_PI), WGS84, Earth's rotation, KM_PER_DEG, Moon radii and k values, Sun, Mars second, catalog epochs,
  star limits and matching radii, the reach/uncertainty allowances, pre-screen margins, result markings, Moon/
  transit/Mars margins. Modules import them under their old names (`from pysyzygos.constants import X as NAME`:
  reach.CAP_KM etc. still work). Rule: a new physical constant, body size, default distance, margin or tolerance goes
  there; software tuning (memory, chunks, workers, timeouts, ports, formats, pixel sizes) and user settings
  (template, sites.py) do not. Moving them changed no value (all 386 module constants compared before/after, bit
  for bit) except arcseconds per radian, written three ways before (206265.0, 206264.806, 206264806.2 mas): now the
  exact 180*3600/pi everywhere.
- `pysyzygos/observer.py` (1.10.3, 2026-12-13, user: housekeeping + "moving the observer off earth"): `Surface`
  (body, center, frame, a, c, f, latitude 'geodetic' | 'planetocentric'; `surface(spice, body)`: earth = WGS84 with
  earth.F itself, frame ITRF93; others = pck RADII (NAIF_CODES, else bodn2c), IAU_<BODY>, planetocentric), `to_rec`,
  `from_rec` (recgeo; elsewhere nearpt + reclat), `Site` (lat/lon deg, h m, body; north 'cross' (lunar/mars) or
  'explicit' (search/screen), trig 'math' or 'numpy' (search): kept so results stay bit-identical; `from_geo` = the
  search's obs_geo dict in radians/km), `Centre`. Aliases: lunar.SiteObserver, mars.MarsObserver(Site, body mars),
  transit/moonearth.GeoObserver = Centre, graze._Site, screen.Site(Site) + at/azimuth. search.py: SITE_BODY, SURFACE,
  CENTER ('EARTH'), `_site(obs_geo)` cache -> observer_j2000, besselian_offsets (spkcpo s.center/s.frame), _up_j2000,
  az_deg, sun/moon, earth_point (SURFACE), ground_distance (from_rec); every 'CN', 'EARTH' -> CENTER;
  astrometry.corrected_star_dir(center=), corridor.asteroid_path/plan_corridor(center=, body_radius_km=), screen
  (site.center, site.surface.a), paths.shadow_path/height_shift_km(surface=), ground_point(far_km=). Windows mode's
  margin 6378 -> SURFACE.a (+137 m). Not generalized on purpose: pre-screens/shadowtrack (shared whole-Earth files),
  orbits.py (pick's own geocentric integrator), the Earth-only checks (obscheck, chords, pathcheck), globe.
  Verified against owc_refs/observer_baseline (each step: identical). Still Earth-only for the asteroid search:
  mars.refuse (Mars asteroid search = the next step: pick orbits, path_error location, ground map).
- `pysyzygos/mars.py` (1.10.3, 2026-12-12, user: "Do Mars", minimal Site tab change): sites on Mars, site key `body: "mars"`
  (+ `landing_utc` = sol 0); Site tab `pg.body` select Earth/Mars beside the coordinates (`pg.set_tiles`: OSM <->
  URL_MARS_TILES OpenPlanetaryMap; Mars: no elevation lookup, no reach circle, ele_ref hidden, derived line says what
  uses it); geoid.fill -> 0 for non-Earth; refsites group `mars_landers` (group 'body', station 'landing_utc' copied by
  site_of). `MarsObserver` (planetocentric lat/east lon, h above the IAU ellipsoid 3396.19/3376.20, up = ellipsoid
  normal; lunar.SiteObserver's interface with itrf = IAU_MARS position, spkcpo obsctr MARS, `pole` = Mars' north for
  pictures/PA: lunar.sky_axes/position_angle got `pole=`). `load` (mar099.bsp, else mar099s.bsp 64 MB 1995-2050
  downloaded). Scan MA.4: `annulus` (moon's axis distance/height range over the window) -> `windows` (Sun direction in
  IAU_MARS on a 30-s grid from hourly samples + Mars' rate, vectorized ray-annulus test) -> `approaches` (geometric
  10-s pass, then moonbodies.closest) -> moonbodies.solve(front=PHOBOS) twice (radius `outline_km` MA.3 = sqrt(p q) of
  edlimb at et_ca) -> transit.event (transit.`front`/`pole_of`) + ev['mars'] (msd, lmst, ltst MA.1/MA.2, sol) ->
  record fields site_body, mars_sol_date (site's MSD, whole), mars_sol, mars_lmst, mars_ltst, mars_mtc, mars_msd,
  mars_c1..c4_lmst, body_outline_km (end, via transit.record_fields). User (2026-12-12): Mars events in Mars time ONLY
  (MSD/sol/LMST/LTST/MTC, `mars.times`); only the search start is Earth UTC: report (date column 'Sol date', C1/C4
  LMST, meta 'times', span in MSD), Track picture (LMST marks in whole Mars seconds, `MARS_S`), CLI; UTC (SCET) stays
  in the record for sorting/db. transit.main -> `main_mars` (no --earth, no world map KML; track_svg large-disk mode).
  `mars.refuse(site, what)` exits 2 in search (import), pick main, lunar main. report header_info transit branch for
  site body mars, LMST/sol in html_row_moon transit name cell; gui_bodies run_transits drops --earth for Mars.
  Checked: every published rover transit sol (VERIFICATION 9.4); open: NASA's "a little over 40 s" (sol 397) vs our
  34.0 s. ~6 s per year. tests/test_mars.py.
- `pysyzygos/lunareclipse.py` (2026-12-11): lunar eclipses in the Moon list (`--lunar-eclipses`, `--no-penumbral`, Moon tab
  pg.m_leclipses, gui_state moon_leclipses): geocentric APPARENT places (ABCORR 'CN+S'; astrometric made greatest 70-90 s
  late) and Danjon's 1.01 pi_moon WITHOUT 0.998340 (NASA's canon; with it -0.0031 mag); SHADOW_RULE / rule="chauvenet".
  solve -> p1,u1,u2,max,u3,u4,p4, umag, pmag; event: body target 'L:Eclipse' (c1..c4 None), ev['leclipse'], D = P1, R = P4
  (Moon alt); record lecl_* (end); `diagram`/`diagram_svg` (button "Shadow", file tag lunar_eclipse), `kml` (Moon up during
  the umbral phase, parallax). Check docs/verification/lunar_eclipse_check.py (10 eclipses: 1.1 s, 0.0002, 0.1 min).
- Planets on the LOLA limb (2026-12-11, Moon step C part 1): `moonbodies.on_limb` (MB.6 disk_edges near/far along rays from
  the Moon's centre, MB.7 min(near - R_L) = 0 for C1/C4, max(far - R_L) = 0 for C2/C3, |c| = R_L for the centre), search
  (heights=) from lunar.main (heights now loaded for --planets too); records *_smooth_utc (end), d_/r_limb_h_km;
  moonpreview keeps the profile for bodies. RASC 2026 center times +0.1 s median (smooth +1.6).
- `pysyzygos/moonearth.py` (2026-12-11, user: "Anywhere on Earth should be available for any search"): `moon --earth`
  (Moon tab pg.m_scope, gui_state moon_scope; list LIST_EARTH moon_earth, moon_earth_log.csv/_report.html, route, cleanup):
  stars (geocentric scan with the disk + Earth radius, then lunar.star_event at the point), planets, solar and lunar
  eclipses; each at `ground_point` (ME.1: line through the front body along -w meets WGS84, else the nearest point) ->
  SiteObserver named geo.earth_site; ev obs/site_name/earth -> write_previews/write_maps per event, record scope 'earth',
  ground_lat/lon, geo_utc; report: header 'anywhere on Earth', no Map…/Graze…/Beads…/☆ (those look up the site list).
  lunar.search's per-candidate part is now `star_event` (checked byte-identical output). transit.search(earth=): the Sun
  overhead.
  Long windows (2026-12-11, user: no 400-day cap for non-asteroid searches): Moon tab Days max 36525; lunar.main and
  transit.main call `kernels.long_range_check(spice, folder, et0, et1)` (window_coverage over earth_kernels: outside ->
  exit 2 with the files' spans; past the long-term file's last datum + LONG_TERM_MAX_DAYS -> a run warning, allowed
  here unlike the asteroid search's long_term_check). 30 years of planets + eclipses, no stars: 310 s search + ~420 s maps.
- `pysyzygos/refsites.py` (2026-12-07): published reference stations as optional sites; data/reference_stations.json
  (group iota_nam: the 18 IOTA/RASC standard stations, 0.1 deg, ele 0); add/remove as a group by the site key
  `reference` (kept by gui_site.collect), never a user's own site of the same name. System tab `pg.ref_box`
  (ref_refresh, ref_toggle: save_sites + header selector options). tests/test_refsites.py.
- `pysyzygos/weather.py` (2026-10-29, user's wish: "will it be clear?"): Open-Meteo forecast (URL_OPEN_METEO, no key,
  hourly cloud_cover + low/mid/high, precipitation_probability, visibility; 16 days, model best_match) per site
  (`site_key` = lat/lon to 0.01 deg) -> <data folder>/weather_cache.json (gitignored, cleanup DOWNLOADS); `check(favs)`
  only for events from PAST_H 6 h ago to 16 d ahead, one request per site, on click (GUI Favorites "Cloud forecast",
  `pg.fav_weather`, errors to fav_log); `info(lat, lon, utc, cache)` linear between hours + strip +-STRIP_H 3 h;
  `symbol` (🌙 <= 20, ⛅ <= 50, 🌥 <= 80, ☁), `level`, `short`, `text`, `strip_html`. report `weather_line(e)` under
  the time in favorites rows (span.wx wx-clear/part/cloudy); panel `pg.f_wx`. tests/test_weather.py.
- Gaia DR4 satellite candidates (2026-12-11): `binaries.DR4_FILE` data/gaia_dr4_satellites.json (`build_dr4` from the PV
  Parquet tables, URL_GAIA_DR4_SATELLITES; windows [period_h, err, amp_mas, err, snr, p_noise_%, dist, G], models
  [rel_sep1, err, rel_sep2, err, k1, err, k2, err, pole]); `dr4`, `dr4_strong` (p <= DR4_P_MAX 1 %), `dr4_zone_km`
  (R x (sep + k), larger interval), `dr4_text`; short() "+moon?" for strong ones without a Johnston/occ entry, zone_km
  falls back to DR4, text() appends the DR4 line. chords and gui_favorites use `binaries.lookup` (confirmed only: no
  Horizons body lookups for candidates); search.py binary_bodies keeps "+moon?" out. tests/test_binaries.py.
- `pysyzygos/moonview.py` (2026-12-19, user: "Gaia moons: projection in FP and top view, disks"): `geometry(record,
  binaries.dr4 entry)` (no SPICE: pole ecliptic -> J2000 `ecliptic_to_j2000` with constants OBLIQUITY_J2000_ARCSEC;
  sky axes east/north at the star; orbit plane u1 = p x z (in the sky plane), u2 = p x u1; circular orbit a = sep x
  Gaia's r_km, satellite k x r_km, solutions A/B; bands across the motion (+ left), observer = -(offset_east/north);
  first model with a pole, n_models named), `svg(g)` (FP panel east left + top view from +pole, star direction down;
  ghost disks N_GHOSTS numbered alike in both; legend wrapped; `_pole_marker`: projected pole at the primary, tip solid
  when pole_z < 0 (toward us), dot/cross near the line of sight), `picture(record)`. 225 of 719 DR4 entries have an EMPTY model row (wobble only: no sep, k, pole; dr4_text says so) -> no picture;
  an own fit (Kepler + density + photocenter f(k)) matched only half of Gaia's models: not used. A model without a
  pole (none in DR4) would get: fp = circle radius a (envelope), band +-(a + rs), top view sizes only, no numbers. Favorites panel `pg.f_moon` (data-URI img
  after f_info; errors to fav_log). "+moon?" bubble (user, same day): `binaries.dr4_kind` orbit|size|wobble +
  DR4_KINDS (hover head), report `binary_mark(tid, e)` adds span.bink with the kind (DR4-only candidates) and, with a
  model and e, data-moonsrc=/api/moonview.svg?tid&utc&site[&key] (gui.main: favorite by key, else db.find_event_run
  utc_id then minute) -> MOONVIEW_JS (http only) opens #prevdlg; to_html n_moon includes PREVIEW_DIALOG + MAP_CSS.
  Pick "only with moons" (user, same day; default off): `binaries.moon_numbers` (binaries.json + DR4 systems, all) +
  `has_moon(number, sats)` (SBDB 'sats' too); pick `--moons` -> `_moon_ok` (global pre-screen `want`, bright_events
  rest, after the groups; header line, meta moons), picks._read/describe, count_index number + sats -> count(moons=);
  GUI `pg.p_moons` (gui_state pick_moons; not in selection_args: pre-screen builds ignore it). JPL-sats-only
  asteroids get no '+moon' bubble (report knows binaries.json/DR4 only). Johnston's known moons (no pole) not drawn. tests/test_moonview.py.
  Moons at the event (user, same day: "on demand only", in the favorites panel): `pysyzygos/moonpos.py` (no SPICE: GUI
  process, run.io_bound): `sources(number)` (jpl components.KNOWN 'online', miriade any named moon 'online', occult
  rows with a phase `_occult_ready` 'ready' + epoch age in orbits, else 'none' with the reason), `moon_list` (Occult
  names first, then Johnston), `occult_vector` (MP.1, ref_frame 1 ecliptic -> R_x(-eps)), `miriade_offsets`
  (URL_MIRIADE_EPHEMCC, name 'a:<number>/<moon>', observer @500; compo_dx/dy arcsec east/north x Dobs, compo_dz km;
  422 'not found' = error line), `jpl_offsets` (Horizons OBSERVER quantities 1,20 per body; reference = the record's
  body, or the system point '617;' then the primary listed too), `track_direction` (MP.2: perpendicular to the site's
  offset at closest approach, sign of the sky motion; central < 0.5 km: sky motion), `site_pass` (MP.3: across/along,
  dt = -along/v, miss, D/R), `compute(record, source)`, `markdown`, `known_for_picture`. Favorites entry field 'moons'
  {source: result}; GUI gui_favorites `pg.f_mpos_*` (box, sources html, select, Compute/Clear, table), `fav_moon_draw`
  (picture + section), `fav_moonpos`, `fav_moonpos_clear`; moonview.geometry(record, entry, known=) draws placed
  moons (SOURCE_COLORS, `_place_labels`), without a Gaia model `_side_panel` (across vs line of sight) instead of the
  top view; `/api/moonview.svg` passes a favorite's moons; favorites page e['fav']['moons'] -> report binary_mark links
  the bubble. Checked: Menoetius JPL route vs the search's 617+S1 record 2026-12-04: 3 ms, miss 30.0 vs 29.7 km
  (the geocentric sky motion gave 22.5: hence MP.2); JPL vs Miriade Menoetius ~4-6 km; Occult vs Miriade: Peneius 8 km
  (6,000 orbits), Linus 178 km, Romulus ~1,050 km (2004 epoch). tests/test_moonpos.py. Slide MP, figure
  moon_at_event.pdf (Patroclus 2026-12-04, made-up site 20 km left), manual fig:moonevent.
  Companions (same day, user: show the main body beside a moon's hit): search BODY_TRIES (system, star id) -> {body:
  handle_star args} in target_test_corridor, BODY_HITS at PENDING.append, `companion_pass()` after pass 2 (not EARTH,
  config binary_companions) -> handle_star(..., companion_of=hitter) with COMPANION_REACH_KM 1e5 -> record
  companion_of (end; '' for bodies' own hits) -> report `companion_mark` (span.cmp, e['margin'] = the shown distance),
  db.HITS companion. Click-time places: `moonpos.live_source(number)` ('jpl' KNOWN, 'occult' with a phase, never
  Miriade) -> report binary_mark: body rows part_badge + sup.bin "system" with data-moonsrc, '+moon' rows linked when
  live; gui `/api/moonview.svg` computes it when no favorite's places (MOON_LIVE cache per tid/utc/site/src; nothing to
  draw -> a one-line SVG note, not 404). Archive rows (2026-12-20): the route falls back to `observed.find` ->
  `moonpos.archive_moons` (MP.4: sat_sep_mas/sat_pa_deg x dist_au -> east/north km, source 'archive' magenta, r =
  sat_dia/2; motion_ra/dec_ash from two Horizons OBSERVER positions +-300 s; MOON_LIVE cache) + live sources. The
  route's body is `moonview.event_svg(tid, utc, site, key, root, cache)`, shared by gui.py and gui_observation.add_api
  (same /api/moonview.svg on the Observation Manager's port; checked live: Arecibo 2024-10-16 200, unknown 404). Checked in a throwaway GUI: Menoetius row -> Patroclus 577 km behind, its
  shadow 10:34:17-22 (the search's 617+P row: 10:34:19.9). Checked: Patroclus 2026-01-04 at Seewis' position: Menoetius 13 km (inside), Patroclus 407 km
  plane / 696 km ground. tests/test_components.py.
  Python 3.11 (same day): report.py had not compiled on 3.11 since 2026-12-08 (multi-line string and backslash inside
  f-string expressions); tests/test_py311_syntax.py compiles every file with a real 3.11 (uv python find 3.11; skips
  without one): 3.12's ast.parse(feature_version=(3,11)) does NOT catch PEP 701 f-strings.
  Docs: slide MV (MV.1 ecliptic_to_j2000, MV.2-MV.3 geometry), figure moon_view.pdf (in docs/manual/figures and
  docs/math/figures; (396) Aeolia 2026-12-20 record + made-up offset 30 km right; manual ch_review fig:moonview).
- `pysyzygos/planeview.py` (2026-12-20, user: Dave Herald found our plane "flipped"): which side the fundamental plane
  is seen from: 'telescope' (default: north up, east LEFT = sky view, Occult's profiles; Herald et al. 2020 captions
  agree with Horizons motions in all 7 cases) or 'star' (east RIGHT, from the star like a map; Buie et al. 2020 Fig. 13
  is drawn so: chords tilt as Arrokoth moved only in this view). `current(folder)` = env PYSYZYGOS_PLANE_VIEW, else
  HOME/gui_state.json 'plane_view' (shared by search GUI, Observation Manager, subprocesses), else telescope; `east()`
  = screen x of east (-1/+1), `caption()`. Used by moonview.svg(g, view) (FP panel, motion arrow, compass, pole
  marker; top/side panels unchanged) and chords.svg(data, f, view) (X, compass, motion arrow, subtitle). GUI System
  `pg.sys_view` -> `pg.set_plane_view` (redraws the favorite shown). Sky pictures (preview, eclipse, transit, globe
  chart) stay sky views. Tests pin env telescope (never the user's choice).
- `pysyzygos/exohosts.py` (2026-12-11, user: "add a note about potential exoplanet hosting star"): data/
  gaia_dr4_exoplanet_hosts.npy (DT, RA-sorted, 9,450 of 9,595 gaia_exoplanet_candidates; KEEP_COMMENTS ''/REVIEW;
  `build` from QUERY via astroquery), `match(ra, dec, jyear, g)` (pm from EPOCH 2017.5, MATCH_ARCSEC 1.5 / 3.0 without
  pm, MATCH_DMAG 1), `fields` -> record exo_host ('planet?'/'planet'), exo_text (end, search finish after star_twin);
  report exo_mark (span.sexo in star_mark), filter flag exo, db.HITS exo_host, exports star_mag, favorites "Planet host".
  test_patch ns needs exohosts. tests/test_exohosts.py.
  System tab: DR4 catalogs show the nss state; `pg.cat_nss` button runs `catalog nss` (pyarrow check first).
- `pysyzygos/nssorbits.py` (2026-12-11, user: "investigate ... and apply correction"): DR4 catalogs' non-single stars
  (FLAG_NSS, 5.86 M of 77.4 M at G 16): catalog files nss_ids.npy (sorted, in memory) + nss.npy (DT, memmap) + nss.json,
  `build_dr4` (column ranges of NssAccelerationAstro + NssTwoBodyOrbit via starcat_dr4.read_columns; vectorized
  per file; orbit wins over acceleration; 4 min, 2.9 GB peak), `pysyzygos catalog nss --dir D`, also in a DR4 build
  after the xref step. Orbits (ORBIT_TYPES, Campbell -> `thiele_innes` NS.1) applied in corridor.propagate_exact
  (`offset`, NS.2) while phase sigma <= PHASE_MAX 0.5 rad; OrbitalPoorlyConstrained and phase-lost: sigma a0;
  accelerations NOT extrapolated (VERIFICATION 10.1: DR3 accel 1.5 yr past its data worse for most stars), sigma
  1/2 |a| tau^2 (NS.3) via search `with_nss_sigma` (reach_for and finish; next to handle_star: test_patch excerpt) ->
  star_sigma_km; record star_nss (end, `describe`). StarCatalog() calls `nssorbits.use(dir, epoch)`. WARNINGS
  nss_missing for a DR4 catalog without it. DR3 catalogs: not applied (single-star astrometry). tests/test_nssorbits.py;
  docs/verification/nss_acceleration_check.py. Slide NS.
- Sizes (2026-12-11, user: "use the best we can from all sources"): search.get_asteroid_size order SIZE_OVERRIDES >
  `_occultation_size` (occultations.lookup: shape_dia, else best q >= OCC_MIN_QUALITY 3: sqrt(a b), range b..a) > SBDB
  diameter > occultdata.diameter (not from_h) > H + SBDB albedo > H + gaiasso.albedo > 0.14; `_shape_range` widens by
  Gaia b/a for every source. `pysyzygos/gaiasso.py`: data/gaia_dr4_sso.npy (+ .json cluster table) from DR4
  sso_source (URL_GAIA_DR4_SSO; taxonomy = 33 data-driven clusters, numbers only: calibrated by SBDB albedos of
  members, membership-weighted log mixture SZ.2, SPREAD 1 sigma: 82 % coverage vs 73 % flat; only b/a used, BA_MIN 0.3:
  c/a and spin unreliable (Ceres c/a 0.12, spin -12 h)); favorites "Gaia DR4" row. Pick screening sizes unchanged
  (superset). tests/test_sizecache.py (stand-in archive/Gaia data). VERIFICATION 10.2.
- `pysyzygos/binaries.py`: known asteroid satellites, `data/binaries.json` from Johnston's PDS compilation V3.0
  (fixed-width `binarytable.tab`, layout read from its PDS4 label) + SAT_* columns of the occultations archive's
  `Asteroid_*.psv` (separation in mas). `short()` "+moon"/"+moon?" (report label, Markdown), `text()` (favorites
  panel, hover), `zone_km()` = max(a + d2/2) -> `shadow_path(sat_km=)` adds 'satellite_plus/minus' -> KML
  "Satellite zone A/B", report LINE_STYLES, globe LINES. Reference only; moon positions not predicted.
- `geo.parse_coords(text, field)` (2026-10-10): pasted site coordinates (labels incl. German, DMS / decimal minutes /
  decimal, N/S/E/W, m/ft/km; unlabeled: hemisphere letters, else lat, lon, ele; lat > 90 with lon <= 90 swapped;
  lon > 180 -> -360). GUI Site tab: number fields drop text, so a `paste` js_handler (PASTE_JS) emits non-numeric
  clipboard text to `on_paste` (fills lat/lon/ele, moves marker, looks up elevation). Verified in headless Chrome
  over CDP (scratch script; no Playwright installed). `tests/test_geo_parse.py`.
- `pysyzygos/geoid.py` (2026-10-16): EGM96 geoid height N (data/egm96_30min.npy, 0.5 deg, int16 cm, bilinear; build
  from GeographicLib's egm96-15.pgm, URL_EGM96_GEOID). sites.py `ele` is above MSL; `geoid_m` (filled by `fill` when
  saved: GUI via `sitesfile.save_sites`, `setup --geoid`, new sites in setup) is added by config.py AFTER both config
  files (ELE = ele + geoid_m, also when the user file sets ELE = site["ele"]); `ele_ref: "ellipsoid"` (MPC codes,
  GUI select) -> geoid_m 0. Run summary site: ele (MSL, for KStars/Stellarium), geoid_m, ele_wgs84, ele_ref.
  `pysyzygos/sitesfile.py`: load_sites/save_sites (moved from gui.py). tests/test_geoid.py.
- `pysyzygos/remaps.py` (2026-12-16, `pysyzygos maps`, CLI only; user: "rebuild for specific events or all of last
  search", ahead of searches that skip maps): redraws KML/globe/preview of saved events from the db record (star_ra/dec
  = corrected direction, best_et, r_km, path_sigma1_km x 3) through `searchmaps.write_hit_maps`, the search's own
  function (kinds kml, globe, preview). `Redraw.setup` per run sets searchstate from the run summary (site, body, reach,
  catalog, T_START) and the camera field from sites.py (not in the summary); orbits = the cached file of the run's window
  at any age (NIMA only where orbit_source says so); `shift_km` > SHIFT_KM: the saved place no longer fits. Other
  proper motions come from the record's text (`pm_alternatives`). Events EVENT@TIME; --run/--runs/--all/--list/--site/
  --kinds/--missing/--refresh-orbits/--offline/--out/--dry-run. A new setting the drawings read: set it in setup() too.
  Checked: 247 events (Earth + Mars runs): globes and previews identical, KML equal but for the last digit of 32.
  Not the Moon list (`moon --map-event`). tests/test_remaps.py.
- `pysyzygos/pathcheck.py` (2026-10-16, `pysyzygos path-check run|export|compare|keep <fav key>`): favorites/<key>/
  pathcheck/: `run` = search subprocess for that event only (ct = event - 1 h, 2 h, relaxed limits, debug_save_paths,
  map_dir/results_db/hits in pathcheck/run), path.npz of the favorite's star, the target's SPK files copied (a later
  compare uses the same orbit), meta.json (version, SBDB orbit id, run_utc). `compare`: parse_listing (Occult layout,
  sign apart), parse_header (JPL#, RA/Dec, Dia), shadow_path at Occult's times, plane offsets via spkcpo per point,
  fit_plane (const; + rotation), markdown -> compare_<UTC stamp>.md/.csv. Input tolerant (2026-10-17): `_table_rows` (header names: `_find_cols` lon/lat/time/
  alt, centre preferred, limits/sun avoided; `angle`, `ut_time` per field) else `_occult_row` (9 numbers required:
  lon/lat d m s + UT; alt/az/sun and limits optional); compare computes a missing star_alt (SPICE), date or nearest
  day to best_utc, w_occ NaN without limits. Old and new parser identical on the Phaethon/Galbraith listings. `export`: shadow_path at 1.45 s in Occult's
  layout (fmt_dms/fmt_ut). `steps`: star catalog -> each correction (amounts) -> direction used (checked against the
  search's), asteroid geo/bary(t - lt)/lt/own deflection + geometric barycentric states at t (asteroid, Earth, difference; S.
  Preston's request 2026-10-20), Besselian elements (ICRF axes and of date via erfa.pnm06a/gst06a,
  d, mu) at touch-down/centre/leaving (bisection on the centre line, minimize for the centre), geodetic points ->
  steps_<stamp>.md/.json. `run` deletes the target's cached SPKs first (search reuses covering cache files up to orbit_max_age_days)
  and keeps only the newly downloaded. GUI: Favorites checkbox `pc_chk` (gui_state path_check), block `f_pc`, dialog,
  expansion `f_pc_steps`. Bodies: not yet.
- `pysyzygos/starrv.py` (2026-10-16): Gaia DR3 radial velocities of fast nearby stars (data/gaia_dr3_rv_fast.npy,
  164,602 stars with pm x |rv| x parallax > 24445: > 0.01 mas within 20 yr), `rv_for(ids)` (0 if unknown) ->
  `corridor.propagate_exact(df, utc, pm_bias, rv)` SkyCoord radial_velocity (perspective acceleration; Barnard 75 mas
  by 2026); config `star_rv`; windows mode takes the archive's radial_velocity. Archive anonymous async jobs cap at
  50000 rows (Gaia.ROW_LIMIT does not lift it): split queries by source_id ranges. Checked: equal to the archive's
  EPOCH_PROP_POS to <= 0.002 mas without, <= 0.025 mas with radial velocity.
- `pysyzygos/offline.py` (2026-10-16, `pysyzygos offline`, GUI tab System): copies in HOME/offline/ when the marker
  offline/enabled exists: sbdb_list.json.gz (pick.fetch_sbdb keep_sbdb after download; on OSError -> sbdb_fallback
  or the stale cache, warning), orbits/*.bsp (search.fetch_target_orbit keep_spk; on RequestException ->
  spk_fallback covering the window), sbdb_phys.json (sbdb.put copies it; search.sbdb_phys -> phys_fallback: copy,
  else the list's row via entry_from_bulk). cleanup removes offline/ only with --all. tests/test_offline.py. Tests that
  download (test_pick, test_sizecache) call `offline.use_dir(tmp)`: the copies are relative to the working folder
  and tests run in the data folder. `pysyzygos/sysinfo.py`: `pysyzygos info [--json]`, the System tab's "Data in use"
  (run as a process: SPICE for the kernels' coverage).
- `pysyzygos/horizon.py` (2026-10-17): OccultWatcher's [User Horizon] format (`parse` -> {station: [(az, alt)]},
  `check` rules, `altitude` (linear, vertical steps: higher side), `assess` -> behind / near (margin, any direction,
  line sampled every 0.5 deg), `svg`, `to_text`). sites.py keys horizon, horizon_name, horizon_margin (15),
  horizon_filter (False). search.handle_star after star_az: record horizon_flag/_alt/_sep_deg (end); behind -> dropped
  (horizon_limit, see Conventions "Altitude limits"). report `horizon_text`/`horizon_mark` (⛰ yellow behind, red near) in `alt_cell`; exports altitude text.
  GUI Site tab expansion (hz_upload: for the form's site, station named like it else the first; hz_set marks
  unsaved; collect/show_site). parse strips a byte-order mark (OW/Windows files have one). tests/test_horizon.py uses OW's own
  example stations (never the user's real file: it names the site).
- `pysyzygos/panorama.py` (2026-10-17): the site's 360-degree photo (equirectangular 2:1; col = az_left + 360 x/W,
  row = 90 - 180 y/H). `profile` (alpha >= OPAQUE = ground; first row with ~0.3 deg ground below: wires ignored; max
  per STEP_DEG 0.25 bin), `points` (whole degrees, ceil of the per-degree max, Douglas-Peucker 1 deg), `fit_az_left`
  (min scatter of differences around their median: constant offsets do not shift it; ~1 deg with whole-degree
  points), `save` -> horizons/<slug>.jpg (1440x720, sky SKY_FILL) + .json (profile, source), `svg` (north left, two
  image copies for the wrap, grid, horizon + dashed margin, star ring). sites.py keys horizon_image (relative),
  horizon_image_az. GUI: Site tab (pano_upload fits az if points exist, hz_az, hz_fit, hz_from, hz_dl, hz_draw),
  favorites `fav_pano` (site by lat/lon in sites.py, the one named like the favorite's site first: seasonal variants share a position; star_alt/star_az, else report.alt_az) -> f_pano. Dependency
  Pillow (uv.lock). horizons/ gitignored, in cleanup SETTINGS. tests/test_panorama.py (synthetic photo). First use:
  Seewis observatory (GoPro MAX, transparent-sky PNG): left edge 195.8 deg, 1.2 deg median vs its UserHorizon.
  `points_lower(prof, az_left, pts)` (2026-11-23, user: clouds over a hill): per whole degree min(photo
  `per_degree`, horizon.altitude(pts)) -> `simplify` (Douglas-Peucker, shared with `points`); GUI Site
  `pg.hz_lower` "Lower of photo and points" (shown with photo profile + points), `pano_lower`.
  Sky detection (2026-10-22) for photos without a transparent sky: `sky_mask(rgb)` (blue: b > r+8, b >= g-5, v > 70;
  or bright grey v > 200, sat < 0.18 (haze, glare); opening; only regions touching the top rows (blue roofs/water
  below do not count); closing; top 3 deg = sky; fill holes (clouds); padded with wrap-around first, else the
  smoothing ate the left/right edges); `ground(im)` -> (mask, 'transparent sky' | 'sky detection') or (None, '')
  under 2 % sky; `profile` uses it; meta `profile_from`; GUI notify says which. Checked on the stored London (Royal
  Observatory, cloudy) and home photos: lines on tree crowns/roof; home vs its 11 OW points: 19-44 vs 23-45 deg where
  low, trees 65-85 vs 80. test_panorama: synthetic sky/cloud/skyline/lake case.
  Aligning by the Sun (2026-10-22): `sun_altaz(lat, lon, utc)` (NOAA solar formulas + refraction; vs astropy <=
  0.01 deg, test uses Greenwich references), `sun_in_photo(jpg)` (largest saturated white blob above -10 deg ->
  (deg from left edge, alt)), svg(sun=) yellow ring + "Sun az", azimuth ticks every 5/10 deg with numbers. GUI Site
  tab: "Sun at (site's local time)" (filled from the photo's EXIF: `photo_time` at upload, before the thumbnail
  drops it: GPS time > DateTimeOriginal+OffsetTimeOriginal > DateTimeOriginal as local; meta 'taken';
  `photo_location` -> meta 'where' -> `photo_where` dialog offers it for the site (> 100 m off; GoPro exports have
  an empty GPS fix, GPSAltitudeRef is a byte); upload with
  the Sun in the photo aligns at once; show_site refills it) (hz_sun: geo.timezone of the form's position, cached pg.HZ_TZ; 16:45:04,
  4:45:04 pm or 2026-10-22 16:45) + "Align by the Sun" (hz_sun_align: hz_az = sun az - disk position). First use:
  Camp photo, Sun at 4:45:04 pm EDT 242.8 deg -> left edge 183.0 deg, disk 1 deg low. A GoPro file name's 13-digit
  number is the file's save time, not the capture time.
- Site tab safety (2026-10-24, after a real mix-up: Add site copied a site's photo/description, a save put another
  place's position into a site): `switch_site` (header selector -> dialog Save <old> / Discard / Cancel when
  saved_site != effective(collect)); `show_unsaved` (label + save_btn amber "Save changes"); `pg.SITE_GEN` counter
  (+1 in show_site) and `site_stale(gen, what)` guard every await that writes the form (elevation, places, IP,
  photo save, timezone, Sun, horizon file); `new_site_from_form` (Add site: HZ_KEYS, description, MPC code only if
  changed); panorama.save names files <site>_<YYYYmmdd-HHMMSS>.jpg (never overwrites a saved site's photo).
  Verified in headless Chrome on a throwaway data folder (edit -> amber; switch -> dialog; cancel/discard/save).
  Reach circle (1.5.4, user's wish): `reach_circle` in update_derived (every position/field change): pg.m
  generic_layer 'circle' (radius reach_km x 1000 m, else config max_shadow_dist; dashArray '2 6', orange, faint fill,
  not interactive), the old layer removed (pg.reach_layer). Checked in headless Chrome (one dashed path, 35 km).
- Optional Numba (2026-11-28, user's wish: optional, the proven NumPy code kept for comparison and fallback):
  `pysyzygos/fastkernels.py` (dispatch, no numba import at module level) + `_nbkernels.py` (@njit cache=True
  parallel=True: near_site with _reach_pad inlined, site_mask's per-event loop with early exit; the same formulas
  and float32 places as shadowtrack: NumPy 2 computes (lon - lon_w) % 360 in float32). `mode()` env PYSYZYGOS_NUMBA
  else config `numba` (only if pysyzygos.config is loaded) auto|off|verify; NOTES (fallbacks) and MISMATCH (verify)
  -> pick WARNINGS; `engine()` in the site-test log lines. NUMBA_CACHE_DIR = HOME/.numba_cache (gitignored, cleanup
  OUTPUTS). pyproject extra `fast` (marker: not Intel macOS; numba 0.62 there needs numpy < 2.4); selfupdate keeps
  it (uv sync --extra fast / pip -e .[fast] when numba is importable). Called from prescreen.site_numbers only;
  shadowtrack.py unchanged. Measured: 46.2 s -> 3.7 s (cached), verify: no differences. tests/test_fastkernels.py
  (SPICE stand-in; without numba: fallback only).
  Star lookup (1.10.2, 2026-12-12; profile of one build chunk: near_path 61 %, of it near_path_mask's Python loop per
  0.05 deg chunk ~800x per path and twice per asteroid with the bright add-on): `gaia_local.path_discs` (np.add/
  minimum/maximum.reduceat, the same discs to 1e-12) + `FK.in_discs` (Numba loop with early exit; NumPy blocks as
  before = `_in_discs_np`): 27 -> 1.4 ms per path, 155-195 -> 14 ms per 60k stars x 578 discs; build sample 9,412
  events either way, verify clean. Warm A/B 150 main-belt x 70 d: Numba 13.6 s vs NumPy 129.5 s (whole chunk).
  Desktop timings are noisy under memory pressure (memmap re-reads): benchmark in one process, engines alternated.
  Next in a chunk: find_candidates (Numba) ~35-40 %, the catalog memmap reads, orbits.
  Builds (measured 2026-12-12): the scan grows ~ window^2, so 70-day builds gain most: server 24 h 16 min (1.6.0) -> 3 h 46 min, 14 workers, no swap; A/B 762 Trojans x 70 d: Numba 98 s vs NumPy 319 s screening, same events; 10 d: no gain.
  find_candidates (same day): `FK.find_candidates` (screen.py and prescreen build; corridor_candidates of the
  search unchanged) = the original's S and margin_c, `scan_minima` (per star, two passes: count, fill) -> pairs put in
  the original order (lexsort: star block block_cells/20, sample block block_cells/stars, star, j) -> the original
  _refine_candidates; verify compares the DataFrames (_same_frame). pick.single_thread_workers also sets
  NUMBA_NUM_THREADS=1 and PYSYZYGOS_NUMBA = the parent's mode (workers do not load the config); verify differences
  inside workers only print a WARNING to the log (FK.MISMATCH is per process). Measured: 600 kept asteroids 15.0 ->
  6.7 s, 0 differences. Profile of screen.screen then (600 asteroids, 23.9 s with cProfile): find_candidates 41 %,
  near_path 29 % (per-cell searchsorted, memmap slices, near_path_mask), propagate 11 %, solve_site 8 % (SPICE),
  pandas ~5 %. Next candidate: starcat near_path.
- Busy Stop buttons (2026-11-28, user's wish): classes pyo-stop-proc / pyo-stop-fav on the Stop buttons; gui.index adds
  gui_common.BUSY_CSS and ui.timer(1 s) -> `busy_tick` (body classes pyo-busy-proc/-fav via run_javascript only on a
  change). Stripes on a ::after overlay: Quasar's button background rule is !important inside a cascade layer and
  beats any page rule on the button itself.
- Lists of several sites (Automation; fixed 2026-12-16: a Mars site searched last put every event on Mars): page-wide
  defaults of the report stay the Earth's (`--tile-url`, MAP_JS TILES); per event paths[key]["tiles"] (Mars) and
  "othersite" (no OBS0 pin), e["site"] from `report.run_sites` (the list's .runs.jsonl) for KStars/Stellarium (none off
  the Earth), horizon filter, frames. Never use `read_last_run`'s site for an event. tests/test_report_sites.py.
  Mars tiles end at zoom 9: before swapping to them setZoom(9, animate false) (report MAP_JS, gui_favorites.fav_tiles,
  gui_site.set_tiles); else Leaflet's own animated zoom-out swallows the following fitBounds.
- report.dedupe (reruns: same tid, star, site_name, within 300 s; the later wins) also compares star_release
  (2026-12-03: a DR4 run added to a DR3 list hid the DR3 rows); `release_mark` (span.srel "DR4" after the magnitude,
  part of star_mark; exports.event_shown star_mag " DR4").
- Pick tab "Rebuild target list" (1.10.3, 2026-12-13, user; replaced a first "Use all" button): `pg.retarget` ->
  `picks.retarget(py, top, sort)` (p_top, p_sort of the form): `picks.ranked` = pick.py's SORT_KEYS/SORT_ASC (moved
  to picks.py, pick imports them; stable sort, NaN last, each asteroid by its best event) over the saved CSV (all
  events; the .py has only the top N) -> rewrites the .py (header kept, order line replaced, pick_meta top/sort +
  retargeted; atomic). Same settings -> identical list (checked on a real 934-event pick). Info line: events of N
  asteroids. CLI `picks retarget PY --top --sort`. tests/test_pick_retarget.py. Rankings (same day): + duration (dur_s, longest first), alt (star_alt,
  highest first); SORT_NAMES = the GUI Rank by labels. "Add to target list" (same day, user: combine rankings): retarget(merge=True)
  keeps the .py's target lines verbatim and appends the new top N not yet in it; meta rankings [[sort, top], ...],
  sort 'mag+duration+...'; a plain rebuild resets rankings; CLI --add. Rank "chance" (same day, user: quick scouting):
  screen.screen events + sigma_km (`reach.sigma1_estimate_km`: main belt `main_sigma_mas(number)` = MAIN_SIGMA_MAS
  medians by number (Horizons across-track, 712 results of the user's db: <50k 3, <100k 5, <200k 15, <400k 43,
  <700k 60, else 64 mas) x distance; PICK_SIGMA_MAS 200 made chance useless (83-km Rhoda 162 km off ranked first);
  else the table value as is, else NEAR/FAR) + chance (`screen.chance` = paths.site_probability's formula, CA.4, nominal D_km/2);
  pick CSV columns sigma_km, chance (end); SORT_ASC may be a list per key (chance desc, star_mag asc); retarget refuses
  'chance' for older CSVs; Pick table/CSV export column Chance (exports.pick_shown).
  Defaults (user, same day): Rank by 'chance', Targets (top) 200 (GUI p_sort/p_top, pick --sort/--top, picks retarget).
- Results tab target buttons (2026-12-03, user: re-run found events with DR3 vs DR4): `pg.res_targets(to_search)`
  from pg.shown_keys(pg.frame) (event keys 'target|utc', filter + order; binary bodies 617+P -> 617) -> clipboard
  (navigator.clipboard in secure contexts, else textarea + execCommand: server mode over http) or pg.s_targets +
  s_use_file False + Search tab.
- GUI progress (2026-12-12, user: "make sure users can see some kind of progress"): run_process reads raw chunks;
  '\r' segments -> `log.progress(text)` (FastLog: replaces the previous progress line, in the buffer or in the
  browser via data-prog), a bare '\n' after them keeps the last state as a line (also in the run log); a normal line
  after a progress line replaces it only when it is that line's end (push(replace=True)); heartbeat task: no output
  for HEARTBEAT_S 30 -> progress "... still running (N min, no new output for S s; Stop ends it)". Log objects
  without progress()/replace (ui.log) fall back to push. Tools: print '\r...' with end="" for progress.
- GUI log boxes = `gui_common.FastLog` (2026-12-03): never ui.log for run output (NiceGUI 3.17's ui.log = a Label
  element per line, and remove(0) past max_lines re-sends all children: a search's output blocked tab switching).
  FastLog: <pre> + deque buffer, ui.timer FLUSH_S 0.25 -> one run_javascript append (trim to max_lines, follow the end
  only when scrolled to it); API push/clear/classes; pg.log and pg.fav_log.
- GUI tab switching and remembered choices (2026-12-03, user: a long search's page rebuild re-ticked "fresh list";
  "locked" tab): gui_state search_fresh / auto_fresh (saved on change); a search's done() switches to Results only
  when `tab_name(pg.tabs.value) == "Search"` (gui_common.tab_name), else a notice. Pages rebuilt after the reconnect
  timeout (300 s) start from defaults: choices meant to survive must be in gui_state.
- GUI job slots (2026-10-19): `Job.proc` = the main job (search, pick, pre-screen, setup, report, catalog: one at a
  time, blocking each other), `Job.fav` = the Favorites tab's path-verification tasks (run, export, compare, steps,
  keep), independent of the main job; `run_process(..., slot="fav")`, `stop_process(log, slot)`. The Favorites tab
  has its own log card (`fav_log`, Clear/Stop) and hides the main log card (tabs.on_value_change). Safe in
  parallel: own processes/SPICE, path-check output in favorites/<key>/pathcheck/run with its own db; it deletes only
  that asteroid's cached SPKs (picks/pre-screens do not use them; a main search of the same asteroid at that moment
  would download it again). `_stop_job` (quit/restart) stops both.
- Server mode (2026-10-28, `pysyzygos/server_mode.py`, deploy/; one name everywhere: server mode, --server,
  MODE["server"], server_auth.json; only systemd's own "service" stays): the GUI on a home server for the observatory computer
  or a phone, one user. `gui --host 0.0.0.0` (non-loopback) or `--server` -> server_mode.MODE["server"]; login
  `gui --set-password` -> HOME/server_auth.json (PBKDF2-SHA256, mode 600, cookie secret; gitignored, cleanup
  SETTINGS); `server_mode.Guard` pure-ASGI middleware (app.add_middleware in gui.main, covers the mounted
  /_nicegui_ws socket): HTTP Basic once -> signed cookie pysyzygos_session (30 d, SameSite=Strict, HttpOnly,
  Secure over https / X-Forwarded-Proto), WebSocket by cookie; `--no-auth` only behind a login proxy. Cross-site
  guard in BOTH modes (`cross_site_refused`: /api and WebSocket same-origin only; other paths allow only
  navigation; Origin vs Host without Sec-Fetch): before, any page could GET /api/favorites/remove on 127.0.0.1.
  Off in server mode: KStars/Stellarium (/api/*/status ok False, show refuses; report .stbtn now asks
  /api/stellarium/status), the Results location checkbox, Quit (restart_app passes --host/--server/--no-auth),
  the browser. User docs: `SERVER_MODE.md` (all of it: setup, systemd, HTTPS, Tailscale for phones outside, never
  an open port; the API and its fields; security notes; keep in step), README only links it; deploy/ = the unit
  file and Caddyfile (+ a short README listing them). Checked 2026-10-28 with curl on the LAN address: 401/200 + cookie, socket.io
  polling and WebSocket 101 with cookie, 403 without/foreign origin. Not yet: several users, phone layout.
  Favorites API for programs (2026-10-28, user's PyStarLight camera app pointing a telescope): `pysyzygos/pointing.py`
  (`event(entry)` JSON: target, utc, shadow window, star name/ids, ra/dec_icrs = record star_ra/dec, ra/dec_app =
  erfa atci13 - eo (= astropy TETE to 0.000"), alt/az, site, /fav files; `select` from/to/status/site/limit),
  routes GET /api/v1/, /api/v1/favorites, /favorites/next, /favorites/{key} (gui.main, Query alias 'from'). Tokens:
  `gui --new-token NAME|--revoke-token|--list-tokens` (auth file 'tokens', SHA-256, kept by --set-password),
  Bearer, GET/HEAD on TOKEN_PATHS /api/v1/, /fav/ only, no cookie; Guard re-reads the file on (inode, mtime_ns)
  change. Keep the v1 field names stable (an outside program reads them). tests/test_server_mode.py.
- GUI header power button: `quit_dialog` -> `restart_app` (os.execv `python -m pysyzygos gui --port P --no-browser`,
  GUI_ARGS) / `quit_app` (app.shutdown); `_stop_job` first. Report: `alt_cell` + AZ_SWITCH/AZ_JS (checkbox in the
  Altitude header, its clicks do not sort; localStorage az_deg); `sigma_text`, chance column "33 % · 0.6σ", `chance_bar_svg` (favorites panel f_bar).
  Sort memory (2026-10-22): report JS stores the last sorted column (heading text) + direction per page
  (localStorage `pyo_sort:<pathname>`: results, favorites, bodies separately) and re-applies it on load (checked in
  headless Chrome: a rebuilt/reloaded page keeps "Max dur" descending).
- `pysyzygos/pmcheck.py` (2026-10-19): per event on a 2-parameter star (kind >= 2, config pm_alternatives): VizieR
  ASU UCAC5 (I/340/ucac5: RAgaia/DEgaia within 1", G 0.5) + UCAC4 (I/322A/out: J2000 + own pm to 2016 within 1",
  mag 1.5; EpRA/EpDE, e_RAJ2000/e_DEJ2000 = position errors at the central epoch) -> `estimates` (UCAC5, UCAC4,
  epoch via starcat.epoch_pm on a built UCAC4_REC, J2000->Gaia "as Occult"; east/north mas offsets at the event vs
  the pm used; ASU via `net.read_first` over URL_VIZIER_ASU + URL_VIZIER_ASU_MIRRORS (CfA), also doubles._vizier),
  `spread_mas` (RMS) -> s_mas = max(quoted, spread) in search; `shifted_dir` -> extra shadow_path per
  alternative, paths["pm_alts"] [(label, centre pts)] -> KML "Proper motion <label>" (report LINE_STYLES pink),
  save_path_debug pm_1.. + pm_labels; record star_pm_alts (summary), star_pm_spread_mas/_km (end). Report amber tier
  `star_noted` (0.5 r < s <= r, span.swarn2), tooltip lists estimates; favorites `alts_text`.
  A failed check per event (1.5.4, user: a "bubble note" at the star): finish compares len(pmcheck.FAILED) before and
  after -> record star_pm_check ('' or 'not done (...)', end) -> report `pm_check_mark` ("pm ?" swarn2 after the
  magnitude, part of star_mark), exports star_mag " pm ?", favorites pm_text note. Galbraith: "as Occult"
  line on Occult's centre to 0.19 km. tests/test_pmcheck.py (stand-in TSV of Galbraith's rows).
- Run warnings (2026-10-26, user's rule: every automatic fallback or critical skip is recorded permanently, not only
  in the log): search.py `WARNINGS` (key -> text), `OLD_ORBITS`, `SKIPPED`, `NOTED` via `run_note(kind, target)`
  (NOTE_TEXT kinds), pmcheck.FAILED -> `run_warnings()` -> run summary "warnings" -> report `warnings_info` row
  "Warnings" (`info_html` class warn, orange). Pick: pick.WARNINGS (older SBDB list) -> pick_meta warnings + header
  "# WARNINGS:" -> picks `warnings_text` (GUI Pick `pg.pick_warn`, Search tab targets line orange) and the search's
  WARNINGS["pick"]. A new fallback anywhere: add it there. tests: test_orbit_cache (run warnings), test_offline.
- Local data only (2026-11-25, user's request: a full search run with local data only): search `LOCAL_ONLY`
  (`local_only()`: env PYSYZYGOS_LOCAL_ONLY, else config `local_only`; GUI Search `pg.s_local` -> run override) at
  import, before the kernels: `net.block(why)` (socket getaddrinfo/create_connection/connect(_ex) for AF_INET/INET6
  raise OSError; AF_UNIX allowed; proxy env -> dead 127.0.0.1:9 for curl; `net._unblock` for tests), astropy iers
  auto_download False + auto_max_age None, `download_kernels(-1, refresh=False)` (no LSK check), horizons_up False
  without a probe (WARNINGS local_only), Gaia online check skipped, star_info how='local'; pmcheck fails fast ->
  'pm ?'. Path uncertainty without Horizons (also outages): `cached_path_error` = PySyzygos_path_sigma.json entry of
  the same system nearest in date (any age, <= SIGMA_NEAR_DAYS 30; sigma3_km x distance ratio via SPICE, 'from'
  'cache <day>'), else sigmatable (x3, no ellipse, 'from' table), else None; used by prefetch_sigmas,
  target_sigma1_km and finish_pending (`_sigma_warning` -> WARNINGS path_error); `save_hit_sigmas` caches each hit's
  answer by event day. Checked with strace: 0 AF_INET connects, same 10 hits as online. tests/test_local_only.py.
- Search hit flow (1.3.3): `handle_star` solves and checks, then for asteroids appends (target, best_utc, finish) to
  `PENDING`; `finish(perr)` (inner function: sigma, chance, star fields, db.add_event, maps) runs in `finish_pending()`
  after pass 2 (corridor and windows mode): `path_error` for all hits PATH_ERROR_WORKERS (2) at a time in threads
  (network only; 3 at once gave ~40 % HTTP 503), None ones once more alone, then each finish in the main thread
  (SPICE). Planets/moons finish at once. DEFER_HITS = False restores the old one-by-one flow. `paths.path_error`
  retries a 503 up to 3 times. `prefetch_sizes` (SBDB, 4 threads, one retry, cache written once in the caller) runs in
  a thread beside `prefetch_orbits`. Verified 2026-10-19: 8 targets with maps and 200 targets: identical records
  (and KML) to the old flow; uncertainties 48 s vs 103 s for 201 hits. tests/test_patch.py calls finish_pending.
- `pysyzygos/steps.py` (1.3.3): `Steps(tool)`: add / step (context) / wrap (timed function: time and calls add up),
  group = parent step (listed under it), placeholders fix the order, "other" = total since PYSYZYGOS_T0 minus the
  top-level steps; `emit` prints a table and the line `PYSYZYGOS-STEPS {json}` (`parse`). Used by pick
  (`print_timing` from T + counts N), search (`STEPS`, `wrap_steps()` in the corridor driver replaces the step
  functions by timed versions: P1/P2 parts, 'hit:' per-hit work; `run_summary` adds passes, maps, results, emits),
  prescreen build. GUI `run_process`: `open_run_log` -> logs/<stamp>_<cmd>.log (LOG_KEEP_DAYS 30; cleanup OUTPUTS,
  .gitignore), the summary line goes to HOOKS["steps"] = `show_steps` (table under the log, not the raw JSON).
  tests/test_steps.py. First numbers (2026-10-19, 8 targets x 10 d): path uncertainty from Horizons 0.5 s per hit
  uncached, maps 0.3 s per hit, exact solve ~5 ms.
- `pysyzygos/cameras.py`: `SENSORS` (sensor, px w, px h, pixel um, camera names) for the Site tab's "Sensor (cameras)"
  list; sizes = pixels x pixel size (`sensor_mm`); one entry per sensor, cameras searchable in the label.
- `pysyzygos/occultations.py`: earlier occultations from NASA PDS "Small Bodies Occultations" V4.0 (doi
  10.26033/ehqs-jp27): compact extract `data/occultations_pds.json` (per numbered asteroid: events, years, quality
  counts, best profile of codes >= 2 with measured size, shape-model diameter; no chords/observers), rebuilt with
  `python -m pysyzygos.occultations build <zip>`. Reference line in the favorites panel only; not a size source yet.
- `pysyzygos/occultdata.py` (1.3.3, optional add-on, `pysyzygos occult-data status|add|remove|update|import|show`, GUI
  System tab "Occult data"): D. Herald's Occult data from IOTA, URL_OCCULT_DATA + <File>.zip (case-sensitive; HEAD
  Last-Modified = server date in occult_data/datasets.json; only the expected member names are extracted). DATASETS:
  diameters (AsteroidDiameters.bin: int16 dia x10 for 1..n, n = size/3, then u1 unc x5 at byte 2n; negative = from
  H; the help page's offsets are the old layout), diameters_all (9-byte records num i4, dia i2, unc u1 x2.5, source,
  albedo x500; the Indiv file swaps the last two), magnitudes (HGsHG1G2_Magnitudes.csv by column position, HV =
  Hg - 0.03 - 0.42 (Hg - Hr)), binaries (CSV with orbits), observations (Asteroid~Observations.xml -> observations.json
  in occultations.py's schema; occultations.load prefers it over the PDS extract), gaia_doubles (Gaia_Doubles.csv +
  gaia_doubles.idx.npy by RA, `gaia_doubles_near`, `star_text` 3"). `import_folder` copies from an Occult "Resource
  Files" folder (server date unknown -> listed by check_updates). Favorites panel `f_ocd` (summary + star_text),
  sysinfo `occult_data`, cleanup DOWNLOADS. Reference only; not used by the predictions yet. Redistribution not
  agreed: never ship these files in data/. tests/test_occultdata.py.
- Update channel 'main' (1.10.1, 2026-12-12, user: the Update button follows the install type): selfupdate
  install_kind 'main' = direct_url.json url matching MAIN_ARCHIVE (GitHub archive/<commit>.zip; uv writes exactly that,
  checked) -> `main_ref`; `main_status` (main_head: URL_GITHUB_MAIN_HEAD + URL_VERSION_RAW; main_commits: URL_GITHUB_COMPARE),
  `update_main` (Windows setup: `_setup_window(... -Channel main)`; else `install_command(main_spec(commit))` = uv tool
  install --force --reinstall / pipx install --force / pip --force-reinstall, extras kept); `pysyzygos update --channel
  main|release`. windows_setup.ps1 -Channel ('' keeps channel.txt; release default), installed.txt
  'release:<v>'/'main:<sha>', Main-Head via the GitHub API, Install-Package $want $commit (archive URL, --reinstall).
  GUI upd_check branch kind 'main'. The script's `# setup-revision: N` (raise it with
  every change of the file): `selfupdate.refresh_setup` replaces an older saved copy (%LOCALAPPDATA%\PySyzygos\setup.ps1)
  before each use; the 1.10.0 setup file's copy has no -Channel (and ignores it silently: the script's param() is no CmdletBinding). pypi_status names a newer main version (text only). tests/test_selfupdate.py. Not yet tested on Windows (VM off): do before 1.11.0.
- Shape models (1.11.1, 2026-12-31, user: Occult-like "sky plane" pictures; sources inventory private-docs/
  shape_model_sources.md): `pysyzygos/shapemodels.py` (SOURCES jpl_radar (one PDS zip URL_JPL_RADAR_SHAPES: .obj km +
  spin_state.csv with sigmas) and damit (URL_DAMIT_*: list exports/table/asteroids -> HOME/shapes/damit_asteroids.json;
  per asteroid the related page -> model ids -> model page (Calibrated Size, D, Nonconvex, Version), spin.txt,
  shape.obj, fetched on the first picture, PAUSE_S between requests; no period errors); own format HOME/shapes/<source>/
  <model>/model.json + mesh.npz (facets turned outward by `volume` SM.1); `body_to_j2000` SM.2 (DAMIT's Rz(l) Ry(90-b)
  Rz(phi), ecliptic -> J2000), `phase_sigma_deg` SM.3, `phase_lost` (constants SHAPE_PHASE_LOST_DEG 90), `scale_to_km`
  (unit volume -> event's r_km), `has_model` (cached for the report), sources.json switches, CLI `pysyzygos shapes`;
  ISAM: server down 2026-12-31, not built) + `pysyzygos/shapeview.py` (no SPICE, GUI process: `project` = plane axes,
  visible facets by planeview east sign, painter order, Lambert shade with ART_LIGHT or the Sun (`sun_geocentric` SM.4
  low precision, from the body S - dist z), `silhouette` edges, `chord` SM.5 via moonpos.track_direction; `envelope`
  over SHAPE_PHASES when lost/not given; `svg` panels per model (secondary components skipped), far tracks: arrow
  (FAR_FACTOR); `light_mode` env PYSYZYGOS_SHAPE_LIGHT / gui_state shape_light; `show_mode` env
  PYSYZYGOS_SHAPE_MODELS / gui_state shape_models latest (SHOW_N 2) | all (PER_ROW 3); newest first by DAMIT 'version'
  (release date), ties: km then quality; one scale (`panel_half` max); `find_record`, `event_svg`). DAMIT meta
  `damit_meta` (version, quality, d_sigma_km, convex, refs from damit_references.json = exports/table/references);
  model.json 'pysyzygos' = the storing version ('version' is DAMIT's date: never overwrite it; a clash did once).
  Moons (same day, user): `moons_at` (favorite's moonpos places by ORDER, else moonpos.live_source -> compute, MOON_CACHE;
  Occult rows need the data folder as occult_base, not occult_data/) -> svg(moons=): `moon_bodies` (radar secondary
  mesh with its spin when one moon, else `sphere_mesh` of r_km; no r_km -> 'not drawn'), `place` (east ex + north ny +
  los z, los + away), `primary_offset` (JPL system point: the 'primary; ...' entry moves the primary, record key
  '_primary_off'); `project(moons=, center=, primary=)` = one scene, chords tagged per body (`chord(bodies_tri=)`);
  far (moon-primary > SEP_FACTOR 8 x size): overview (half = sep x 1.15, specks MIN_PX) + primary zooms + a zoom per
  moon; near with a moon < TINY_PX 6 px: zoom panels added; clip ids per x and y. None of components.KNOWN has a DAMIT
  shape; checked with DAMIT + Occult: (87) Sylvia (Romulus, Remus), (22) Kalliope (Linus). Gaia DR4 candidates
  (no place known): `candidate` = moonview.geometry(record, binaries.dr4) -> p['cand'] -> orbits + CAND_GHOSTS places
  behind the primary (CAND_COLORS), half includes a + rs, band text. Popup (report MOONVIEW_JS, also the moon picture):
  placeholder `pyoNote` at once, fetch -> blob URL, window.pyoPicNo = the last click wins (the old picture stayed). Report
  `shape_mark` (sup.shp '3D', data-moonsrc -> MOONVIEW_JS, hidden on file://), GUI route /api/shape.svg, System tab
  `pg.shp_box`/`shp_refresh`/`shp_toggle` + `pg.shp_light`. cleanup DOWNLOADS shapes, .gitignore /shapes/. Checked:
  sphere chord = 2 sqrt(r^2 - d^2)/v (test), throwaway GUI: 7 real events' 3D links, Eunomia/Parthenope/Iris
  pictures (DAMIT fetched on click), Sun light via gui_state. Manual ch_review sec:shapes, fig shape_view.pdf.
  tests/test_shapes.py. Not yet: PDS spacecraft shapes (IAU frames), Hudson radar (spins from papers), ISAM, timings
  from the outline in the search.
  DART source (same day, user): `install_dart` (subprocess: SPICE; URL_DART_SPICE + DART_FILES: didymos_system_15.tpc,
  _008.tf, didymos_system_s542_v01.bsp (49 MB, SPK type 5 in ECLIPJ2000, to 2024-12-30), coarsest DSKs; kernels in a
  temp folder, deleted) -> `_resample_dsk` (dskxv rays onto `icosphere(DART_ICO 4)`: 5,120 facets; the DSKs have 49k)
  -> didymos_spc_v003 (spin kind 'iau' SM.6: ra/dec/w0/wdot, t0 J2000 TDB, sigma_t0_jd = impact, constants
  DIDYMOS_PERIOD_SIGMA_H) + dimorphos_spc_v004 (component secondary, spin kind 'locked' SM.7 `locked_to_j2000`,
  `pole_vector`; orbit.npz 10-min J2000 states rel. Didymos + model.json orbit: before/after `_kepler_piece` (oscelt
  with the system GM, n fitted to the true longitude over DART_FIT_DAYS 30), mass_ratio, sigma_period_h from
  DIMORPHOS_PERIOD_SIGMA_S). `orbit_rel` (Hermite / before / after + phase sigma), `kepler_rel` SM.8; times: JD
  (UTC) + TDB_MINUS_UTC_S. load_model adds meta['_path'] (not saved). shapeview `dart_moons` (first in moons_at, which
  now takes models): Didymos row moon at q, Dimorphos row primary at -q (note 'primary'), system -mu q / (1-mu) q;
  moon_bodies locked rotation; `components_kind` -> record _primary_name (the primary keeps its name on a moon's row).
  Checked: table 0.3 mm, frames 1e-8 vs SPICE; Kepler carried 60 d 33-64 m; user's 2024-06-30 / 2024-11-07 rows drawn
  (~3.5 s each). Manual fig:shapedidymos (figures/shape_didymos.pdf, the user's test site LS-Test: user's OK, made up).
  Star side (2027-01-01, user: "view from star side ... the 3d shade rendering from the other side"; default
  telescope): report PREVIEW_DIALOG `#prevview` (hidden for .prevbtn previews), MOONVIEW_JS `cur` {src, view, shp} +
  `load()` (&view=, reads X-Plane-View for the label: the OTHER view); gui.py /api/shape.svg + /api/moonview.svg and
  gui_observation /api/moonview.svg take view (planeview.VIEWS, else planeview.current) -> shapeview.event_svg(view=),
  moonview.event_svg/picture(view=). project: star view + Sun light with < NIGHT_FRAC 0.25 of the visible facets lit
  -> ART_LIGHT, p['night'] -> panel line. Site arrow by screen direction (was always "site →").
  Pole solutions (2027-01-01, user was confused by (985) Rosina's two same-date DAMIT models): `pole_solutions(metas)`
  (same source + release + period within PERIOD_SAME 1e-4, poles > POLE_PAIR_DEG 60) -> note "pole solution k of n",
  a blue explanation under the picture; `site_result(p, env)` hit/miss/depends (envelope over phases when the phase
  is lost) -> "this event can decide" only for hit vs miss at every phase.
  Body names: `shapeview.name_spot` (right, left, above, below ... clear of D/R marks + letters, the track, other names).
  Recipes (2027-01-01, user: "prepare for generic new data parsing and discovery"; no runtime AI: recipes are data,
  parsers are ours): `pysyzygos/shapeformats.py` (PARSERS obj/tri/vertfacet/ply (ASCII)/icq (faces merged + each
  oriented outward), `sniff` by content, `read_mesh`, `zip_members`, SPIN_PARSERS damit/keyvalue + `spin_fields`
  (SPIN_ALIASES), `check_mesh` (volume, r_eq, open edges, degenerate, centered, flipped, units guess km/m/unit_volume
  with optional r_km), `thin` (grid clustering to KEEP_FACETS 20k)); `pysyzygos/shaperecipes.py` (FORMAT 1 JSON,
  `validate`, `load` (PACKAGE data/shape_recipes/ then HOME/shapes/recipes/, *.draft.json never), `sources` ->
  shapemodels.`sync_recipes` (SOURCES entries recipe=True; called by enabled, local_models, _signature, add),
  kinds per_object (index -> shapes/<key>_index.json at add; `fetch` on the first picture: models page, mesh, spin
  url+format or page regexes, meta page regexes d_km/version/reference) and archive (zip members by regex), `store`
  (check_mesh must pass; m -> km; thin; model_id <number>_<model>), `discover(url)` (zip / shape file / HTML links:
  tries parsers, `guess_number` (dates and v003 skipped), `template_of`, draft + report) -> `save_draft`;
  validate: any '(fill in' left is a problem). CLI shapes recipes | discover URL | check FILE|URL [--diameter].
  System tab: address + Discover (`pg.shp_discover`, run.io_bound: network only) -> `pg.shp_recipe_edit` (report,
  JSON textarea, Check, Save as recipe -> <key>.json + draft removed, Delete draft), Edit per draft; dialogs and
  notifies inside `pg.shp_box.parent_slot.parent` (shp_refresh deletes the buttons' slots). Checked live: ASV page (no meshes,
  spin table only), a DAMIT shape.obj (obj, unit_volume, closed). tests/test_shaperecipes.py. First real recipe:
  ISAM when its server is back; ASV (spin table, 2014) could give ellipsoids (not built).
- `pysyzygos/extras.py` (1.11.1, 2026-12-23, user: System tab options for the extras): EXTRAS table (key, module,
  dists, title, text, size) = the one list of pyproject's optional extras (fast/dr4/space; selfupdate._extras reads
  it); `installed` (invalidate_caches + find_spec), `status`, `command(want, remove)` per install kind: clone/ZIP with
  its .venv + uv.lock -> uv sync --extra.. (cwd); else pip install -e / pip uninstall; main -> install_command(
  main_spec); PyPI uv tool / pipx -> install --force pysyzygos[..]==version; pip (or uv pip --python) install/
  uninstall dists; Windows setup -> None (not from here). `change` (CLI `pysyzygos extras [status|add|remove]
  [--dry-run]`). GUI System expansion `pg.ext_exp` / `pg.ext_box` (`pg.ext_refresh`, `pg.ext_ask`: dialog with the
  command -> run_process -> restart dialog). spacecams.INSTALL_HINT and fastkernels.missing_text name it. A new
  extra: add its row there (tests/test_extras.py checks pyproject has every key). Not pressed for real in tests (the
  throwaway GUI shares the .venv).
- `pysyzygos/selfupdate.py` (2026-10-23, `pysyzygos update [--check]`, System tab top line): `repo_dir()` = the
  checkout the code runs from (.git); `status()` = git fetch, rev-list ahead/behind vs @{u}, dirty tracked files
  (porcelain, untracked ignored), commits, remote version.py and `changelog_head` (entries above this version) via
  git show; + GitHub latest release (URL_GITHUB_LATEST_RELEASE) for ZIP installs; `update()` = pull --ff-only only
  when behind, clean and not ahead; deps (`uv sync` with uv + .venv + uv.lock, else pip install -e) when
  pyproject.toml/uv.lock changed. GUI: checked once when the System tab is first opened (no other notices, user's
  wish), Update -> run_process + restart dialog (pg.restart_app). tests/test_selfupdate.py (temp bare remote).
- `pysyzygos/observed.py` (2026-10-23, `pysyzygos observed build|status|show`): Occult's Asteroid~Observations.xml
  (occultdata "observations"; `_finish` builds it after download) -> occult_data/observations.db (db.py tables,
  results list "observed", one run with summary kind "observed"; built as .new then os.replace; db.add_event
  commit=False bulk) + observations_log.csv export. `record(ev)`: our field names (target_id, target_name, best_utc
  = ReferenceTime, star = Gaia id, star_ra/dec J2000 deg (RA hours x 15), mag = Mg, r_km = nominal dia/2,
  max_duration_s = longest main-star D..R, star_ruwe/star_flag) + archive fields: fit_* (EllipticFit; quality
  FIT_QUALITY), geo_x_km/geo_y_km (MainBody: observed centre in the geocentric plane, AXES OF DATE), n_chords,
  fit_code, conj_x/y_km + conj_utc (MainAtConjunction = geocentric closest approach, confirmed), sat_* (Satellite
  14 fields, last = CBET; sat_cbet), star_double, n_observers (distinct; an observer appears once per chord),
  n_positive/n_miss/n_cloud, obs_sites (list: observer, place, lon, lat, alt_m, result), prediction; contacts = each
  observer's D/R (codes D/R/G/B/d/r). Format doc: occult_data/FileFormat AsteroidObservations.htm. 17,218 events in
  5 s. Rebuild re-applies obs_check results. db._cell writes lists/dicts as JSON. db.HITS columns chords,
  observers, fit_quality, cbet, dx_across, dt_along, scope. Report: layout "observed" (`html_row_observed`,
  `obscheck.check_event(key)` (CLI `obs-check event`, dialog button): per observer site (details rows, positive/
  miss/clouded) a search subprocess (overrides LAT/LON/ELE(+geoid)/ELE_MSL/GEOID_M, site_name/site = 'Place
  (Observer)', no limits, maps/preview/globe into HOME/obs_checks/<key>/NN, removed after), the hit on the event's
  star -> favorites.add(record as CSV strings via db._cell, key_suffix '_<observer>', status observed/clouded, note);
  favorites.add got key_suffix/status/note (files looked up by the base key).
  `sites_text`; rows class obsrow + OBS_JS: click -> parent.emitEvent('obs_select', data-ev) -> gui_results
  `show_observed` dialog from observed.find(key) + `details(rec, contacts)` (sections + one row per observer/site with
  our chk_chords; CLI `show <n> --date`)), header_info kind observed; archive rows skip dedupe (O(n^2), and it merged 10 real events), KML
  lookups and alt_az (17k rows: 2 min -> 1.7 s); exports.results_rows likewise. tests/test_observed.py.
- `pysyzygos/obscheck.py` (2026-10-23, `pysyzygos obs-check run|report`, System tab "Check our predictions" /
  "Summary"): per observed event with MainBody on a Gaia DR3 star of the local catalog: Horizons SPK per asteroid
  (span of its events +-2 d; `workers` download threads -> queue -> main thread SPICE; file deleted after use),
  star by source_id from LOCAL.cone(30"), `predict` = propagate_exact + corrected_star_dir, asteroid 'CN' geocentric
  at the reference time, plane axes of date (`date_axes`: erfa.pnm06a true pole; precession turns north by ~20"/yr x
  sin RA / cos Dec), `compare` -> chk_across_km (+ left of motion), chk_along_km/_s, chk_mas. Results
  occult_data/obs_check.jsonl (resumed by key target|utc|star; SIGTERM = Ctrl-C), `apply_to_db`, `summarize` ->
  obs_check.md (by fit quality, year, chords, star; largest outliers). Pilot 48 events: medians ~0 (axes right).
  Per-site check (the main one, user's wish: measured data, not Occult's fit): `load_chords` (contacts D/R of the
  main star paired per observer+site; misses from obs_sites), `site_solve` (spkcpo from the site, minimize |xy|;
  returns t_ca, d, v, p0, w), `chord_checks`: dt_mid_s = (D+R)/2 (minus personal equations) - t_ca; dur_pred_s
  (archive nominal circle) and, with `best_size` (fitted ellipse if axes fitted and quality 2/3/4/6, else shape
  dia), `ellipse_chord` -> dur_pred_best_s, dt_mid_best_s; misses dist/outside_km/inside_best. Record chk_v 2,
  chk_chords, chk_misses, chk_site_dt_s (median, all chords incl. Occult-excluded), chk_size_best. Contacts data
  carry datum ('_' WGS84, N NAD27, ...; '*' taken as WGS84), method ('f' visual), pe_s, include ('x' excluded),
  time_adj_s (Occult's, not applied). Height: alt + EGM96 geoid (assumed MSL). occultdata.remove keeps
  obs_check.* (results were lost once when the dataset was re-ticked). Phaethon video chords: mid-times within ~0.01-0.04 s.
- Search anywhere on Earth (2026-10-23): config `search_scope = "earth"` (GUI Search toggle "Anywhere on Earth":
  targets from the list, results_list "earth", hits earth_log.csv, max_shadow_dist 0). search.py `EARTH`,
  `earth_point` (geocentric closest approach over the bracket, ground point via paths.ground_point = each point's own light time, as all path lines (2026-10-26, user: all paths the exact same corrections; pin to center line 0.2-1.4 m, was up to 0.38 km); shadow touches the WGS84 outline: ellipse A x
  sqrt(A^2 sin^2 d + C^2 cos^2 d) + r; ground point on the axis at that time, or just inside the outline), then
  star_test at that ground point; no window_is_observable gate, observable() not rejecting, p_site NaN, no
  horizon; record scope, ground_lat/lon, geo_utc, geo_miss_km, geo_x/y_km (J2000 axes), central; `site_lle(record)`
  replaces config LON/LAT/ELE for KML pin, preview, globe, height line. run summary scope; report header_info scope
  earth. Checked: 15 random observed 2024-26 events all found on the observed star, geo_utc = archive conj_utc to
  ~1-3 s. GUI Results `SOURCES` (site / earth / observed; `source_files`, `where_key` per source in gui_state
  sql_where[_src], results_source), routes /out/earth_report.html, /out/observed_report.html.
- `pysyzygos/globe.py` (0.11.0): whole-Earth view (globe) `maps/<stem>_globe.svg` (written by
  `pysyzygos.write_globe` after the KML; `write_globes`, `globe_style` "color"/"lines"); `globe_data(spice, ...)` +
  pure `render_svg(d)`. Data `data/ne_110m_earth.json` (Natural Earth 110m coast/borders/land, public domain).
  A4 page (1.3.2, `globe_page` "A4" | "square"; PAGES, W x 1448, width/height in mm): `system_data(spice, et, target,
  star_dir)` (bodies in the star-Sun plane, deflection curve y(x) = x (d_star - d(x)) via astrometry.deflect) ->
  `_panel_true_scale` (AU, equal scale), `_panel_light` (x AU, y mas at the target's distance; Sun and, from
  DEFL_SHOWN_MAS, Jupiter/Saturn as edge markers with a broken distance line) (pure; `_Box`, `_frame` axes,
  `_ticks` 1/2/2.5/5 x 10^n, FS/LW sizes, `_Labels` placer with padding and leader lines, `_corner_note`). Report "Globe" button (prevbtn with data-wide); favorites copy it as files["globe"] (+ `backfill_globes` from maps/
  at GUI start). Preview lookups exclude `*_globe.svg`.
- Debug `debug_save_paths` (2026-10-11, default False): search.py `save_path_debug` after `shadow_path` writes
  `<map_dir>/<stem>_path.npz` (np.savez, no pickle): one (n,4) array per path line [et, lon, lat, dur(NaN)], `line_names`,
  `columns`, and the event (target_id/name, star, star_ra/dec/dir, mag, best_utc/et, r_km, sigma3_km,
  min_distance_km, site, version, ellipsoid "WGS84 …", height_m 0). Not in globe.py (its `_land_path` draws coastlines, not the shadow path).
- MPC observatories: `pysyzygos.geo.mpc_observatories()` downloads https://minorplanetcenter.net/iau/lists/ObsCodes.html
  once to `data/ObsCodes.html` (gitignored) and parses the fixed columns (code [0:3], east lon [4:13], rho cos phi'
  [13:21], rho sin phi' [21:30], name [30:]); `mpc_geodetic` turns the parallax constants into WGS84 lat/lon/height
  (ele_ok False below 5 decimals: look the height up). GUI Site tab select (code + name only, so a code search does
  not match coordinates) and the `mpc_code` site key (report header, run summary). Replaced Occult's InstallSites.zip
  (0.12.0: mainly cities) and astropy's EarthLocation registry (no MPC codes).
- `pysyzygos/kstars.py`: KStars D-Bus control (Linux only, `gdbus` with `--` before args, else `dbus-send`; never raises).
  setGPSLocation(site) -> setLocalTime (KStars local time: re-read `tz` from location(), it follows DST of the shown
  date) -> setRaDecJ2000 (RA in hours) -> setTracking -> setApproxFOV. `set_location` (GUI Results checkbox,
  `KSTARS_OPT`): move KStars to the site (message names the old place) or keep it (warn if > 50 km). KStars ignores
  the tz passed to setGPSLocation and picks its own (a US Eastern-time site got -6): label only, UT is right. GUI routes `/api/kstars/status|show`; the report's
  hidden `.ksbtn` buttons appear only if the status call succeeds (not from file://). Verified with KStars 3.6.2.
  Star mark (2026-10-22): buttons send `data-names` (report.`sky_names`: "HIP n|Gaia DR3 id") -> `kstars.mark`:
  getObjectDataXML (unknown: '<xml></xml>') then addLabel, the previous label removed (`LABEL`). KStars 3.6.2 finds
  stars by proper/Bayer name only ("alp Ori"), not HIP/HD/SAO/TYC/Gaia numbers: most occultation stars stay unlabelled
  (message says so). No D-Bus call selects by position (checked the whole interface). The user's solution: a custom
  FOV symbol (Settings > FOV Symbols: "PySyzygos Pointer", 0.5'x0.5', Crosshairs) marks the map center, where the
  star always is (README "Marking the star in KStars"; the no-name message points to it). popupMessage is not in
  exportImage (unverified on screen).
- `pysyzygos/exports.py` (2026-10-08): GUI CSV downloads. Columns from `csv_exports.py` in HOME (template
  `templates/csv_exports.py`, copied at first use; user EXPORTS dict per table over the template's): lists of
  (heading, source), source = shown name | "raw:<field>" | "*" | f(shown, raw). Shown values = the tables' text
  (`event_shown` from report.build_event + report fmt helpers; `pick_shown` is also what the GUI Pick table uses,
  so they cannot drift). results_rows reads db.events(lst) of the current series (raw values via db._cell, as the
  CSV export) with report dedupe + mag sort; favorite_rows from favorites.load(). Written to
  cache_path/pysyzygos_exports, utf-8-sig. Keep event_shown in step with report.html_row / html_row_body.
- `pysyzygos/stellarium.py` (2026-10-08): Stellarium Remote Control plugin (`URL_STELLARIUM_API`, port 8090, HTTP POST
  form fields via `net.urlopen`): location/setlocationfields (if KSTARS_OPT set_location) + stelproperty/set StelCore.currentTimeZone = the
  site's IANA zone (GUI `site_timezone`: favorites' site tz, else geo.timezone, cached; verified live) -> main/time (time = JD
  UT, timerate=0) -> main/view (j2000=[x,y,z]) -> main/fov. Never raises. GUI route `/api/stellarium/show`; report
  `.stbtn` shown whenever served over http (no status check: blind try, toast). Verified with a running Stellarium.
  Star mark (2026-10-22): `stellarium.mark(names)` = main/focus target=<name> mode=mark (answers "true"/"false"; the
  selection marker, view unchanged), first known name wins; none: main/focus without parameters clears the selection.
  Verified live: "HIP 24973" and "Gaia DR3 3383655504436521856" (G 9.8) found, TYC names not. show() clears the
  selection before main/view (a selected, tracked star pulls the view back: "several clicks to get there"); mark()
  asks again for up to 2 s (deeper catalogs load only for the region in view once drawn). View/fov are reported at
  the target at once and stay there through a location change (checked). Stellarium applies a new time/location at
  its next DRAWN frame; idle it drew 0.02-1 frames/s here (screenshots via scripts/direct core.screenshot, saved to
  ~/Pictures/Stellarium), so a view set before that frame could land elsewhere (user: first click at the Pleiades,
  second right; not reproduced on demand): mark() re-sets the view before each retry (up to 3.5 s) and show() sets
  it once more 0.5 s after marking. The user found the trigger: a time-zone change (another site's zone). show() now
  sets StelCore.currentTimeZone only when it differs (`current_time_zone`, GET stelproperty/list) and then sends the
  event time again after 1 s (tests/test_stellarium.py covers both).
- `pysyzygos/favorites.py`: favorites in `favorites/` (private, gitignored): `favorites.json` (entry = hits_log record,
  site and run context from the run summary, status, note) and `favorites/<target>_<YYYYMMDDTHHMM>/` with copies of
  KML and preview SVG. Report: hidden `.favbtn` stars, shown only via the GUI (`/api/favorites/keys|add`; add looks
  the event up in hits_log.csv by target + minute, site from the last run summary). GUI tab Favorites: iframe of
  `favorites/favorites.html` (`write_page`: report `to_html` with `meta["favorites"]`, rows get `e["fav"]`/`e["site"]`;
  select boxes, Site/Status/Note/Added, per-row KStars site) rebuilt after every change; mass actions call
  `/api/favorites/update|remove|cleanup`; row click -> `parent.emitEvent('fav_select', key)` -> detail panel (preview,
  map from the KML copy, size line, status, note). Entry key `phys`: the pysyzygos.sbdb cache data (H, G, diameter,
  diameter_sigma, extent, albedo as (value, ref)) copied at add time (/dev/shm cache is volatile); GUI start
  backfills it for older entries. `favorites.csv` is rewritten by every `_save` (flat: key/status/note/added/site,
  all record columns, sbdb_*, file paths).
  Several sites per event (1.8.5, 2026-12-06, a user's Automation run: ☆ starred the LAST site's event, the maps of
  the sites overwrote each other): map stems `report.map_stem` = <target>_<YYYYMMDDTHHMM>_at-<site_slug> (search),
  `find_kml(..., site=)` own site's files, else ones without a site, never another site's (build_event passes the
  row's site_name; favorites.add, backfill_globes); star button data-site -> /api/favorites/add?site= ->
  `db.find_event_run(..., site=)` + `db.other_sites` -> favorites.add(others=): one favorite per event and site
  (second one key <event>_at-<slug>), entry result_site (`favorites.result_site`), record site_name, memo
  `also_text` "also at: Site 3 85 %, ..." when empty (note_auto: not an edit); /api/favorites/keys 'sites' =
  `favorites.site_keys` ('<event>|<site>|<utc_id>' -> key of that prediction, '<event>|<site>' -> [keys], '*' = any
  site). Results: Site column when the list has several sites (to_html site_col); db.events(site=True); CSV results
  column Site. One favorite per PREDICTION (1.11.1, user: DR3/DR4/NIMA/JPL Leucus paths together): `utc_id` = best_utc
  to the ms tells them apart (same inputs = same ms: refused), further ones key <stem>_p2.. (VARIANT_TAG),
  memo `variant_text` (`prediction_label`: release · orbit); API add finds the row by utc_id first; FAV_JS fk/put/drop/
  same (hover counts the others); glance_data keeps several favorites per event_key (DR3/DR4 in one second) and labels
  them. tests/test_favorites_sites.py.
  Saved lists (2026-11-02, user's wish): `save_list(name=None, overwrite)` -> favorites/lists/<list_slug>/ (list.json:
  name, saved, version, n, span, entries; files/<key>/ copies without LIST_SKIP run/, *.bsp), `default_list_name`
  ('favorites <last added date>'), `lists()`, `load_list(slug, mode replace|add)` (current ones first saved as PREVIOUS
  "before last load"; PREVIOUS can load itself: copied to a temp folder first; replace deletes the folders of the
  favorites not in the list), `delete_list`; `add_to_list(name, entries)` (merge by key, newer wins, sorted by event), `past_observed(now)` (status observed, event over), `archive_observed(move)` -> OBSERVED_LIST 'observed' (dialog: name field gui_state observed_list, button + 'keep them in the favorites too'; page favbar #favobs -> /api/favorites/observed_list (name, n) -> pyoAsk -> /api/favorites/archive?name=). Map of all (`glance_data(keys)`, `write_glance(keys)` ->
  favorites/glance.html: Leaflet, GLANCE_LINES Centre/Shadow limit/1-sigma, GLANCE_COLORS per event, label = target +
  date at the center point nearest the site, `declutter` hides overlapping labels on zoom). GUI Favorites buttons
  "Lists" (`pg.fav_lists` dialog) and "Map of all" (`pg.fav_glance`: pg.shown_keys -> new tab /fav/glance.html).
  tests/test_favorites_lists.py.
  Event summary (0.14.x): `favorites.event_info(entry)` -> [(group, [(label, value)])] like OWC's event page
  (Prediction/Event/Star/Object; astropy TETE for the apparent place, get_constellation), shown as a 4-column
  grid in the GUI panel. Record fields from `search.event_context` (end of the record); `backfill_event` (GUI start)
  fills older favorites from one Horizons OBSERVER query (quantities 3,20,23) + KML minute marks ("~" = approximate).
  sbdb `entry_from_api` keeps the orbit solution as phys "orbit" (PHYS_KEYS); get_full refetches entries without it.
  Error ellipses: `pysyzygos/ellipses.py` (x east, y north, mas; PA north->east; cov/ellipse/add/star_ellipse/
  across_track/svg). Target: `paths.path_error` (Horizons q37: PA = 90 - Theta, verified = OWC) -> record ast_err_*;
  star: Gaia online check (doubles ERROR_COLS) -> star_err_*; favorites `backfill_errors` (GUI start, daemon
  thread: Gaia may hang; `err_checked` once both answered), `error_svg` -> data URI img in the panel.
- OWC twilight events carry the Sun altitude after the time ("☼ -5°"); `read_owc` parses it (`sun_alt_deg`) and then
  sets MAX_SUN_ALT to the brightest + 1 (fixed 2026-10-04: before, such lines were silently skipped).
- OWC online computes at sea level (ignores the site elevation); `pysyzygos/owc_check.py --sea-level` sets ELE = 0 for
  a like-for-like check. Effect up to h x cos(star alt) across the track (958 m: up to 0.9 km).
- `pysyzygos/owc_check.py` + `owc_reference.txt` (private, not in git: names the site): an OWC search result pasted as
  text; the script parses events and filter settings, reruns pysyzygos/search.py at the sites.py site and compares.
- `owc_refs/` (private, not in git): stored OWC search results (`<site>_<date>_<filter>.txt`, `--ref` for
  pysyzygos/owc_check.py) with the matching pick runs (`.pick.csv/.log`) and a README of settings and findings. Keep
  adding sets there; never delete them.
  `owc_refs/occult_paths/consistency/check.py` (2026-10-22): path points (all lines, Phaethon 2019) as sites in
  search.besselian_offsets -> d = line offset within 1 cm (3.1 mm now); `--old REV`, `--occult`. Run it after
  changes to paths.py or the solver.
  `owc_refs/event_checks/<asteroid>_<date>_<star>/` (2026-10-19): single published events compared in detail
  (compare.md + OWC event JSON with Besselian elements + our search output); OWC's x/y/dX/dY are in axes of date.
- `docs/verification/` (2026-10-30, tracked): scripts behind VERIFICATION.md numbers that need no private data
  (`gr_effect.py`: 1PN term per orbit class in orbits.propagate; `horizons_check.py`: orbits.propagate vs Horizons vectors, same solution, 300 d; slide "Sources for the asteroid path" = screen own orbits vs search Horizons SPK). Open from it: Pluto (134340) in the screen feels
  barycenter 9 (its own system, ~2,000 km away): leave out the target's own system barycenter in orbits.py.
- `VERIFICATION.md` (2026-10-08): all validation (OWC sets, Occult star positions, internal/geometric checks, what the
  differences mean); ABOUT Part 5 is a summary with a link. New OWC reference sets: add the numbers there (sites
  unnamed: "Test site 1", "Test site 2", "Test site 3", ...; the key to the real sites only in owc_refs/README.md)
  and the details to `owc_refs/README.md` Full lists:
  `pysyzygos owc-check --markdown <set>.list.md` (`--compare-only --hits <saved csv>` for a stored run); markers ✅ 🟠
  (|dt| > WARN_T 1.5 s) 🔴 🔵.
- `pysyzygos/cleanup.py` (`pysyzygos cleanup`, 2026-10-11): deletes downloads, PySyzygos's own cache files
  (CACHE_PATTERNS in cache_path only), catalog extras (bright_*, supplement/, tmp) and run outputs (OUTPUTS), with
  --all also SETTINGS + home.POINTER; NEVER: owc_refs/, owc_reference.*, private-docs/, release/, run.sh, .venv, git,
  catalog star files. Dry run unless --yes; `--orbits` / `--cache` (`empty_cache`, ORBIT_PATTERNS; System tab buttons) delete at once. Reads cache_path from the config only if pysyzygos_config.py exists (loading
  it would create one). Keep its lists in step when new downloads/outputs are added. `tests/test_cleanup.py`.
  Unused map files (2027-01-01, user: files of dropped lists pile up; 5.9 of 7.4 GB here): `pysyzygos/mapclean.py`
  (stdlib): in use = events of every list's CURRENT series (meta 'series%') in results_db + OTHER_DBS owc_check.db,
  db favorites, favorites.json, saved lists' list.json: keys (file_id(target), minute stamp of every *_utc field;
  L:/S: targets and kind moon/transit also MOON_FILE_ID 'L-Moon') + base names any record names (FILE_EXT); stale =
  STAMP-named files in map_dir older than MIN_AGE_S 1 day not in use, + old *.tmp; names without a stamp kept.
  `run(root, map_dir, results_db, favorites_dir, yes)`, `text`. cleanup `--maps [--yes]` (`map_settings`), GUI start
  daemon thread when config `maps_autoclean` (template True): gui_state `maps_clean` 'auto' deletes, 'off' nothing,
  'ask' (default, user: "a GUI question to confirm once") only counts -> gui.MAPS_PENDING -> index's 3-s timer (<= 1
  min) -> `pg.sys_maps_start` (persistent dialog: auto / once / off / later; once and later ask again next start);
  System tab `pg.maps_mode` select + "Remove now" `pg.sys_maps_ask` (dialog). A new kind of map file: name it by report.map_stem (or store its path in the record), else it is
  deleted a day later. tests/test_mapclean.py.
- GETTING_STARTED.md was retired 2026-12-13 (user): the manual's chapters "Installing PySyzygos" and "Your first
  prediction" replace it; README (top, Quick start) and PYPI_README link the manual (releases/latest/download).
- `docs/math/` (2026-10-20, tracked): the math slides on their own (beamer): `pysyzygos_math.tex` (main),
  `math_slides.tex` (the slides, single source: workflow, need for speed SP (funnel), search corridor CO
  (corridor.py), pre-screens and picks PS (shadowtrack.py), conventions, who computes what, notation, frame choice FR (2026-11-24: ICRS vs classical axes of date/TETE, article Sect. 4.1),
  astrometry ST1 ST2 AS, solver IN OB LT, Besselian figure, FG FP CA OV, shadow path on the map PG (geocentric-plane figure + inputs)
  PT PL PD (paths.shadow_path, height_shift_km; added 2026-10-26); section "Observed events: the chord plot" CH.1-CH.7 (chords.py: plane points, fit,
  O-C; three slides, added 2026-11-03); section "The Moon: occultations and eclipses" (2026-12-09): MO (star, candidates,
  PA/CA), HS (Hipparcos), ML (LOLA limb), GZ (grazes), MB (two disks, C1-C4, coverage), EC + EP (eclipses, path), MM (world
  map), variables and checks slides; "variables and outputs" slides (no ID) after the
  astrometry, solver and PG slides: inputs, intermediate symbols, outputs with record field names (keep in step)), `preamble.tex` (theme, colours, \vv \uv \slideid \eqtag \grp,
  library tags; shared), `figures/` (Besselian elements, CC BY-SA 3.0, credit on its slide), `Makefile`
  (check_xref then latexmk), `check_xref.py` -> `xref_table.tex` (generated appendix "Code references"). The
  private talk (slides/, gitignored) \input's preamble and math_slides from here, and PyStarLight's method slides
  from ../../PyStarLight/docs/math/math_slides.tex (single source there, 2026-11-07); personal slides and the Galbraith
  globe (names the site) stay private. Convention: math slides carry \slideid{ID}; key formulas are numbered
  ID.n (\tag in displays, \eqtag in text lines); the function implementing one gets a comment block right above
  its def: `# Math: FP.1, FP.2 (slide FP): ...` (ranges ST2.1-ST2.3, "slide X" refs). After changing a formula or
  its code, run `python3 docs/math/check_xref.py` (tests/test_math_xref.py fails on references that do not exist).
- `docs/manual/` (2026-11-29, tracked; user's request): the user manual, LaTeX (LuaLaTeX, plex-otf IBM Plex + IBM
  Plex Math, tcolorbox boxes tip/note/caution/weadvise, \gui{label} = exact GUI label, \tab{}, \cmd{}, \key{}),
  `pysyzygos_manual.tex` + one `ch_*.tex` per chapter (intro, install, firstrun, site, pick, search, results, review,
  paths, observe, moon (2026-12-10: Moon tab, grazes, planets, eclipses, beads; figures moon_preview/eclipse_phases/
  eclipse_beads.pdf rendered from our SVGs with rsvg-convert -f pdf, made-up Sardinien site and Luxor), more, reference), `Makefile` (version.tex from version.py, latexmk -lualatex); PDF not in git (like
  docs/math). Keep GUI labels and defaults in step with the gui_*.py files. Pick chapter's top-N advice uses the
  real numbers of a 20-day pick log (2026-11-29, 998 events). Before a release render every page and look at it
  (pdftoppm; a table once ran off page 5; `grep ^Overfull` in the log). `\gui` starts with \leavevmode (table cells).
  Screenshots: headless Chrome over CDP, 1440 px wide, 2400 px files, data folder named PySyzygos (the header shows it).
  Appendix (ch_reference, 2026-12-04, user: "add and maintain a full docu about the settings"): every setting of
  templates/pysyzygos_config.py (grouped as there, site-settable ones marked S), environment variables, every site key;
  a new config setting or site key needs its \key{} line there (tests/test_manual_settings.py fails otherwise).
- `CONTRIBUTING.md`: fork/branch workflow, setup, tests, working with Claude Code, private files, pull requests,
  GPL-3.0-or-later for contributions. `LICENSE` (GPL-3.0 text), `CITATION.cff` (validated with cffconvert).
- `tests/`: stand-in based tests, run each with `python tests/<name>.py` (no SPICE, astropy or network needed).
  Every test imports `_testtmp` first (tests/_testtmp.py, 2026-11-19): its temporary files go to one
  /tmp/pysyzygos-test-* folder (tempfile.tempdir + TMPDIR), removed at exit; a new test must do the same (/tmp is a
  RAM disk here: ~790 leftover folders, 1.9 GB, helped push the machine into the OOM kill).

## Conventions that matter
- Asteroid position: `spkpos(id, et, 'J2000', 'CN', 'EARTH')` (399, not 3 = the Earth-Moon barycentre; by name, see below). `CN` is astrometric (matches Gaia).
  For a site (solver, `besselian_offsets`) the asteroid is taken with the light time FROM THE SITE:
  `spkcpo(id, et, 'J2000', 'OBSERVER', 'CN', site_itrf, 'EARTH', 'ITRF93')`; path lines move the axis per ground point by
  the asteroid's barycentric velocity x (|A| - |A - P|)/c (2026-10-16; geocentric light time for all sites was up to
  ~0.6 km off at the surface, found against Occult). Scans (corridor, pick, pre-screens) stay geocentric (km margins).
- Star direction (0.10.0): `pysyzygos.astrometry.corrected_star_dir` in `handle_star`, once per candidate at et_guess:
  Gaia (propagated) + stellar parallax + light deflection by Sun/Jupiter/Saturn as star MINUS asteroid (asteroid stays
  SPICE 'CN'). Switches `star_parallax`, `light_deflection` (off = old results exactly). Log `star_ra/star_dec` are the
  corrected direction; `corr_parallax_mas`, `corr_deflection_mas`. Not in the pick screen yet.
  `astrometry.deflect` uses the finite-source numerator e (p.q) - q (p.e) (SOFA iauLd; fixed 2026-10-15, before: the
  star form e - (p.e) p for the asteroid too, up to ~1 km wrong near opposition). Gaia proper motions G < 13 corrected
  for the frame spin (`astrometry.gaia_pm_bias` = Cantat-Gaudin & Brandt 2021 edr3ToICRF; `corridor.gaia_pm` skips
  UCAC kinds 3/4; config `gaia_pm_bias`, run summary `corrections`), in `corridor.propagate_exact` and windows mode.
- Fundamental plane: z toward the star, x east = (0,0,1) x z, y north. Miss distance = hypot(dx, dy) in km.
- Observer longitude is east-positive, geodetic, radians inside the solver.
- Geodetic <-> ITRF conversions use WGS84 from `pysyzygos/earth.py` (A_KM, F, C_KM), never `bodvrd('EARTH','RADII')`
  (pck00010 is ~0.4 m off): paths.shadow_path (surfpt/recgeo: height 0 on WGS84, Occult's default), screen.Site,
  search.observer_j2000 / plane offsets, globe. Changed 2026-10-11: paths moved 0.3 m median, <= 3.6 m.
- Never name a real body by a numeric string in SPICE calls ("EARTH", "SUN", "JUPITER BARYCENTER", "SATURN
  BARYCENTER", "MOON"; astrometry.DEFLECTORS; radii with bodvcd(code)): body_alias makes asteroid numbers names, so
  "5", "6", "10", "399" meant asteroids 5, 6, 10, 399 once they were targets (fixed 2026-10-23, found by obs-check).
- Unnumbered targets (2026-10-30, first: TNO 2026 ED138): the provisional designation is the target id ('2026 ED138',
  with the space). `sbdb.is_designation`, `sbdb.split_targets` (GUI Search list, comma separated, user's wish: commas are hard
  boundaries, spaces trimmed; within an item a year + designation token is one target, '2026 218001' stays two;
  '2026_ED138'/'2026ED138' -> '2026 ED138'); search `horizons_command` -> "'DES=2026 ED138;'"
  (quoted, else Horizons: 'missing COMMAND content'), SPK object = JPL's SPK id (54667839); get_asteroid_name,
  sbdb.get_full and favorites.backfill_phys accept designations; owc.lookup skips them (number only); file names
  keep the space (report URLs are quoted). Not in the pick/pre-screens (SBDB bulk list: numbered). tests/test_designations.py.
- Target ids are strings of the asteroid number ('218001'); `fetch_target_orbit` makes it a SPICE name of the SPK's
  object with `kernels.body_alias` (kernel pool NAIF_BODY_NAME/CODE). Never `spice.boddef` for names: CSPICE N0067
  holds 853 name/code pairs, ~692 built in, so boddef fails after ~161 (SPICE(TOOMANYPAIRS); a 400-target search on
  2026-10-19). The pool takes thousands (tests/test_body_alias.py); kclear() empties it, body_alias restores all.
- Altitude limits (2026-11-23, user's rule): a site's horizon REPLACES its min_alt in its pick and search (config
  `horizon_limit`, template True): config.py (after both files) sets `HORIZON`, `MIN_STAR_ALT_SITE` (the site's
  min_alt) and MIN_STAR_ALT = max(0, lowest horizon point) (early gates loose); final tests = the line at the star's
  azimuth: `screen.screen` (opt 'horizon', `Site.azimuth`; pick passes it only for the config site, `--no-horizon`)
  and search handle_star (behind -> dropped; old site key horizon_filter only matters with horizon_limit False).
  Pre-screens never take site limits: cut at the geometric horizon; whole-Earth (shareable) ones exactly
  `prescreen.SHARED_CUTS` (min_alt 0, max_sun_alt 0; build --global and publish refuse others; user 2026-11-23: no
  Sun > 0, the criterion has no sky brightness; a bright-star daytime exemption was offered, not built). owc-check, path-check, obs-check set horizon_limit False. Run summary limits
  horizon_limit (report "star above the site's horizon"), pick header "# star altitude:", pick_meta min_alt/horizon.
  Per site (2026-11-26, user's choice): site key `alt_limit` "fixed" -> config.py sets horizon_limit False for it
  (absent = horizon); GUI Site `pg.alt_mode` (ALT_MODES, beside Min.; 'user horizon' only with a horizon loaded,
  `alt_sync`, pg.ALT want kept across horizon remove/load; Min. disabled in horizon mode); the old horizon_filter is
  ignored with alt_limit fixed (search).
  Negative horizon_margin (GUI -30..45) = allowance below the line (`horizon.allowance`/`limit`; config
  HORIZON_MARGIN; MIN_STAR_ALT = max(0, lowest - allowance); screen opt horizon_margin; search drops only below
  hz_alt - allowance, kept ones flagged 'behind'; no 'near' for margin <= 0).
  User (2026-11-23): the horizon is rough on purpose (no refraction, floor 0, near-margin only marks; ABOUT 2.7);
  no extinction in pick/screens (screen.screen margin without it; pick --extinction ignored), search records only.
  Duration cut on the nominal size (documented, ABOUT 2.7).
- Sun limit default 0 deg (2026-10-15; was -6); events with the Sun above `report.TWILIGHT_SUN_ALT` (-12) are marked
  "☼ −8°" after the star magnitude (`twilight_text`/`twilight_mark`; report rows, Markdown, exports.event_shown and
  pick_shown: keep them in step).
- `observable()` returns a tuple `(ok, star_alt, sun_alt)`; always index it. `if not observable(...)` is always False.
- `mag_drop` is the change in combined brightness (`m_ast - m_before`), never smaller than `m_ast - m_star`.
- Drop of at least `d` needs the star no fainter than `m_ast + 2.5*log10(1/(10^(0.4 d) - 1))` (2.54 mag for 0.1).
- SPICE is not thread-safe: use processes, load kernels per process, never call spice from threads. Start worker
  processes with `spawn` (`mp_context=multiprocessing.get_context("spawn")`), never `fork`: forked workers inherit the
  parent's open kernel files and share their read position, so parallel reads of de440.bsp collide
  (SPICE(RECORDNOTFOUND) "corrupted DAF", SPICE(INVALIDRADIUS)). Linux defaulted to fork up to Python 3.13 (3.14:
  forkserver), macOS uses spawn; found on a 14-worker server with Python 3.13 (2026-10-05). Network-only code
  (Gaia/Horizons fetches) may use a few threads.
- Gaia bulk files: `https://cdn.gea.esac.esa.int/Gaia/gdr3/gaia_source/` (note `esac`); the listing is an S3 bucket at
  `https://gaia.eu-1.cdn77-storage.com/?prefix=Gaia/gdr3/gaia_source/&delimiter=/`. Files are `csv.gz` with `#` comment
  lines and `null` for missing values.
- Gaia archive: synchronous `Gaia.launch_job` silently truncates at 2000 rows (`Gaia.ROW_LIMIT = -1` does not lift
  it). Windows mode (cone searches): `launch_job_async`. Online double check and star errors (doubles.py): synchronous
  in chunks (50 events / 1000 source_ids, far below the cap; a chunk reaching 2000 rows is reported), because the
  async job's status polling hung for minutes in 2026-10 while sync answered in ~5 s.
- GUI numbers always with the decimal point: Firefox localises `type=number` inputs by the element's/page's `lang`
  (no lang: the browser locale, German -> "45,12345"). gui.main: head script `document.documentElement.lang='en'`,
  `ui.number.default_props("lang=en")`, `ui.run(language="en-US")`; paste: a single "45,12345" -> "45.12345".
  Verified 2026-10-12 (Firefox lang=de shows a comma, lang=en a point; CDP: all number inputs lang=en).
- Console output must never crash on a character: `__main__.safe_console()` sets stdout/stderr `errors="replace"`
  (Windows cp1252 consoles crashed on "✅", 2026-10-11); GUI runs get PYTHONUTF8=1 / PYTHONIOENCODING=utf-8 (the log
  decodes UTF-8). Code started outside `pysyzygos.__main__.main` must call `safe_console()` itself.
- A dead server must not be asked once per event: `net.read_first` fails at once for DOWN_S 300 s after DOWN_AFTER 3
  requests in a row without any answer (2026-12-17: VizieR and its mirror down cost a 191-event search > 1 h).
- Standard-library web requests go through `pysyzygos.net.urlopen` (SSL context with certifi's CA list): some Pythons
  (macOS) have no CAs for urllib -> CERTIFICATE_VERIFY_FAILED, while requests (own certifi) works. Never call
  `urllib.request.urlopen` directly; test stand-ins must accept `context=`.
- Every download/web address lives in `pysyzygos/urls.py` (`URL_*` names; no side effects, so setup/geo/kernels/report
  can import it before a sites.py exists). Never hard-code an http(s) address elsewhere; exceptions: XML namespaces
  (SVG, KML) and `pysyzygos.version.__url__`. Tests that exec code excerpts must put `U` (pysyzygos.urls) in their ns.
- Windows: a file must not be memory-mapped (or open) when renamed (WinError 32). Copy blocks out of memmaps
  (`np.array(mm[i:j])`, never `np.asarray`, which is a view keeping the map alive), drop all references before the
  rename, and rename finished files with `gaia_local.replace_file` (retries ~10 s: virus scanners). Tests check
  /proc/self/maps at the rename (test_gaia_local, test_shadowtrack). Found 2026-10-12 in the first Windows install.
- Write cache files atomically (temp file + `os.replace`). Every cache (asteroid SPKs, SBDB bulk list, per-asteroid SBDB size data
  `PySyzygos_sbdb_phys.json`; both SBDB caches refetched after `sbdb_max_age_days`; Horizons orbit SPKs after `orbit_max_age_days`, default 7 (2026-10-21; was 1): search `_fresh_spk` also reuses a file of another window that covers this one; `horizons_up()` probes Horizons once per run (10 s connect; False after a failed connection or a server-fault answer, `HORIZONS_FAULTS` e.g. 'wldini(): missing required file', raised as ConnectionError): when down, no requests, cached covering files of any age with a WARNING line, default path uncertainties (an outage cost ~1 min per target before); tests/test_orbit_cache.py) goes to `config.cache_path`
  (`/dev/shm` if present, else the system temp folder); never hard-code a path. Gaia is not cached: corridor mode
  reads the local catalog, the old windows mode queries the archive uncached.
- Historic Earth orientation (2026-10-12): `kernels.historic_earth_pck` (newest `earth_1962_*_combined.bpc`, NAIF
  pck/ listing, `download_historic_earth_pck`, URL_NAIF_PCK_DIR), loaded BEFORE earth_latest_high_prec.bpc
  (`earth_kernels`, screen.load_kernels; SPICE: last loaded wins, so the latest rules from 2000 on: identical, checked).
  search.py start-up: window start before the latest's start -> fetch it; `window_coverage(spans, et0, et1)` checks
  the whole window (start, gaps). End (2026-10-27, user's decision): past the latest's prediction (~3 months)
  `kernels.long_term_check` allows the combined file's long-term prediction up to LONG_TERM_MAX_DAYS 365 after its last
  measured value (UT1 ~0.01 s at 6 months: ~4 m), fetched when missing, with a run Warning (search EARTH_PCK
  'long_term' -> run_warnings; pick WARNINGS); beyond: exit. Forced refresh: `kernels.refresh_earth_pck`, setup
  `--refresh-earth`, System tab button (`pg.sys_earth`).
  pick: same fetch. setup `--historic-earth`, status line, cleanup pattern. tests/test_kernels_coverage.py.
- Leap seconds (2026-10-16): `kernels.lsk_file(folder)` = newest local naifNNNN.tls (use it, never the literal
  name); `refresh_lsk` checks URL_NAIF_LSK_DIR at most every earth_pck_max_age days (marker .lsk_checked, gitignored),
  called at the end of download_kernels; never raises. Record `star_az` (search.az_deg, SPICE/UT1) feeds the report's
  compass; report.alt_az (UT1 = UTC) only for older records.
- Earth PCK coverage: `pck_comment_dates` reads "Creation date" and "UTC Epoch of last datum" (end of measured EOP)
  from the file's comment block; `pckcov` gives the end of the prediction. Run summary key `earth_pck`; a search window
  past the end exits at start-up.
- Never import `astroquery.gaia` at module level: its import contacts the Gaia archive (status messages, 7 s;
  found 2026-10-16 in every search start). Import it inside the function that queries (search.gaia_cone,
  doubles). search.prefetch_orbits downloads missing SPKs 2 at a time (Horizons answers 503 to more; retried).
- Worker pools call `pick.single_thread_workers()` before starting (OPENBLAS/OMP/MKL_NUM_THREADS=1 via setdefault,
  inherited by spawn): OpenBLAS otherwise starts a thread per CPU in every worker (4 workers on 8 cores: load 24,
  each worker ~40 % CPU; found 2026-10-10 in a pre-screen build).
- SpiceyPy `surfpt` returns only the point and raises `NotFoundError` on a miss.
- Tests use stand-ins for spiceypy/astropy/astroquery that follow the real call contracts; keep them honest when changing
  signatures.
- Function docstrings (user, 2026-12-15): the description, a blank line, then one line per argument in the def's
  order `name: type, shape, unit, meaning` (e.g. `s: (3,) float, J2000 unit vector toward the star`, `et: float, ET
  (TDB seconds past J2000)`) and a `Returns:` line (also None / raises). Docstrings only, no code change; `# Math:`
  comments stay right above the def. Done (2026-12-15): lunar, astrometry, paths, corridor, observer, screen,
  eclipse, lunareclipse, moonbodies, beads, graze, mars, reach, search (after its split) + searchstate, targetorbits,
  targetinfo, pathsigma, searchstars, searchmaps; orbits, ellipses, starrv, geoid, horizon, nssorbits, limb, moonearth,
  shadowtrack, moonmap, moonpreview, transit, spacecraft, nima, kernels, components, bodies, binaries, fastkernels,
  _nbkernels, pick, picks, prescreen, prescreen_slices. Then the rest (low priority); new or changed functions get the
  lines at once.

## Status
- Validated 2026-10-02 (`pysyzygos owc-check`, 16 OWC events at the user's site, Oct 2-9): all 16 found, same
  stars (our G equals OWC's "V" column to 0.01, so OWC shows Gaia G), times within 5.4 s (13 within 3 s). Drops match within
  0.25 mag below 5 mag. Durations match within 10 % wherever both use the same diameter; 4 events differ only by
  diameter (H+albedo estimates, or OWC using another source than NEOWISE). Open: 218001 (OWC drop 1.56 mag, ours 12.97;
  OWC diameter 3.56 km, ours 1.77 km from H). Hypothesis, unverified: the 5.6 mag star's angular diameter makes it
  partial; not modelled yet (idea: Gaia `radius_gspphot`, `distance_gspphot`).
- Corridor search is merged into `pysyzygos/search.py` (`handle_star` shared by both modes, `target_test_corridor`, 2-pass driver;
  `search_mode = "windows"` keeps the old path). The Gaia archive was far too slow for strip queries (2026-10-01), so the
  corridor reads only the local catalog `gaia_dr3_g18` (built 2026-10-01: 280.3 M stars of 1811.7 M, 11.2 GB, 101 min).
  Whole run for 23 asteroids x 20 days: 75 s.
- Verified 2026-10-01 against the old path (23 targets, 2026-10-01 + 20 days, reach 200 km): all 40 old hits with
  G <= 18 found, within 1.4 ms and 0.8 m; 10 extra real hits; the other 28 old hits are G > 18 (beyond the catalog).
- Solver bug fixed 2026-10-01: `star_test` minimised over raw ET, where `minimize_scalar(bounded)` has a ~12 s
  tolerance (sqrt(eps)*|x|); it now solves for the offset from the window centre (`tests/test_solver.py`). Results
  logged before (old `hits_log.csv`, maps) are off by up to ~9 s and ~90 km (median 6 km). The OWC check above uses
  the fixed solver.
- Corridor solver bracket: the scan estimates the Earth-centre closest approach; the observer's can be margin/speed
  (10-20 min) away, so the bracket is `corridor.solver_bracket_s` (+/- 1.3 margin/speed, >= 1 step, <= 4 h).
- Not run against live services: Horizons RSS 3-sigma column names in `pysyzygos/paths.py`.
- Pick tool validated 2026-10-01: blind screen of all 465k asteroids (H < 17), Oct 1 + 8 d, 20 km reach, min alt 5:
  39 events incl. all 13 OWC reference events with H < 17 (same stars, times within 5 s, drops/durations as
  pysyzygos/search.py); 819762 (H 18.45) needs `--all`. 875 s in one process, 318 s with 4 workers, same events.
  SBDB bulk elements MUST be full precision (`full-prec=true`): rounded ones give ~40" errors.
- Report map: OpenStreetMap tiles only (`--tile-url`), so it works through a web server (OSM needs a Referer), not
  from `file://`. Map dialog reopen bug fixed 2026-10-02 (the box was cleared on every open, removing Leaflet's panes).

## Ideas not built yet
- Low-orbit pre-screen (user 2026-12-13: "good for docu at this point"): the shared whole-Earth pre-screens miss events
  of an observer in low orbit (Hubble 530 km): EDGE_KM 200 beyond the limb, and SHARED_CUTS drop day-side events
  (Sun > 0 / star < 0 at the ground point). A build with the edge above the orbit (~800 km) and no cuts would be a
  superset; a pick from a near-Earth spacecraft would take PS.numbers (all asteroids with events in the window, no
  ground-site test) and screen them with SpaceSite.visible_grid. File ~2-4x a normal one; not for Webb/Lucy (full screen).
- Bright stars (brightstars.py, built 2026-12-09), open: star angular diameter in the drop and duration (Betelgeuse 43 mas;
  now only marked, DIAMETER_MAS); orbits of Sirius, Procyon, alpha Cen (ORBITS: 1" error).
- Moon (MOON.md, "Not modelled"): the planets' shapes on the limb (step C part 2), the real
  limb for eclipses in the list itself, Jupiter's moons' mutual events (PHEMU, a season around 2027?), later observers in
  space.
- Python version catch-ups (to-do 2026-11-07): `.python-version` pins 3.12 here and in PyStarLight (a fresh clone
  there picked 3.15, which has no scikit-image wheels). Plan: a check script (`uv pip compile --python-version X
  --python-platform <linux x86_64/aarch64, windows, macOS arm64/x86_64> --only-binary :all:`) naming the newest
  Python every platform resolves with wheels only; then bump `.python-version`, `uv lock --upgrade`, tests,
  CHANGELOG (about yearly; 2026-11: 3.13/3.14 covered, 3.15 partly). CI: none here yet (minimal: uv sync --locked
  + stand-in tests on 3 OS); PyStarLight's ci.yml: add 3.14 + a 3.15 canary. Never cap requires-python from above.
- Maps on demand (user, 2026-10-20): a 400-asteroid search (430 hits) spent 32.7 of 70.6 s on maps (KML, preview,
  globe SVG; ~0.08 s per hit). A switch for big searches to skip them (config write_maps/write_globes exist, but no
  GUI choice), and make them only for favorites (when a hit is starred: KML + preview + globe from the record and the
  saved path, as the favorites copy them now) or on click in the report. Next after that: the VizieR proper-motion
  check (~1.4 s per 2-parameter star) and the online double check (~9 s per run).
- Double / companion stars from more sources (planned 2026-10-17, then put on the list): Gaia resolves pairs from
  ~0.4-0.7"; closer ones only show as RUWE, ipd_frac_multi_peak, duplicated_source, NSS (all in the quality part)
  and three indicators we do not keep yet: ipd_gof_harmonic_amplitude (elongated image), astrometric_excess_noise
  (+ _sig), phot_bp_rp_excess_factor (blend in the 3.5" colour window). Plan: 1) WDS (+ ORB6 orbits) as a small
  local data file like data/binaries.json (VizieR B/wds/wds answers: WDS, Disc, Comp, Obs1/2, Nobs, pa1/2, sep1/2,
  mag1/2, SpType, pm, Notes, RAJ2000/DEJ2000; ~150k pairs; ORB6 table name still to find), matched by position per
  event (offline, < 1 ms); 2) the three Gaia indicators added to the online check's ARCHIVE_COLS now (same single
  query), into the quality part at the DR4 rebuild; 3) Gaia NSS orbit parameters (nss_two_body_orbit) on demand in
  the favorites panel; BUILT 2026-10-17 on demand: `doubles.vizier_check` (VizieR ASU B/wds/wds cone 30" +
  I/355/gaiadr3 by Source: RUWE, IPDfmp, IPDgofha, epsi, sepsi, E(BP/RP), Dup, NSS; hints), `vizier_text`, GUI
  favorites button -> entry "vizier" (`favorites.set_field`); ORB6 has no VizieR table under the tried names (WDS
  Notes 'O' tells an orbit exists); 4) per companion: PA, dG, and where its own shadow falls (separation x distance) relative to
  the site; 5) later perhaps IOTA / D. Herald's catalogue of doubles discovered by occultations.
- Catalog additions for the next rebuild (ideally with Gaia DR4, 2026-12-02): compared with Occult's G16 subset (D.
  Herald, 2026-10-16: 77,951,442 stars, 58 B/star, 4.52 GB, zip 2.64 GB; ours 77,952,398): 1) star diameter from
  Gaia FLAME (`radius_flame`, astrophysical_parameters files on ESA's CDN, join by source_id; + a flag "other
  estimates exist") into extras, for the star-size model (218001); 2) Hip/Tyc2 ids from Gaia's best_neighbour tables;
  3) stars too bright for Gaia from Hipparcos 2 (own kind). A core flag bit "entries in other Gaia files" (2 free).
- Catalog mirrors: BUILT in 1.3.0 (starcat `mirrors`, `sources`: Zenodo + `URL_CATALOG_MIRRORS` + env
  PYSYZYGOS_CATALOG_MIRROR, speed probe, resume across sources, `ARCHIVE_SHA256` stored). First mirror: a temporary
  BNL box share (Nextcloud: direct files at public.php/dav/files/<token>/catalog_v2.1/<name>, Range works; one folder per
  set of checksums: rev2 removed 2026-10-19; catalog_v2.1 = 1.3.2 epoch-pm core/quality + xref; never replace files in place, a release
  checks the SHA-256s built into it). Still to add:
  GitHub Releases or another permanent host; replace the BNL one when it goes.
- Live search engine (timings in ABOUT.md 3.8, 2026-10-10; the idea itself is only here): resident process with kernels, catalog, global
  pre-screen + index, SBDB list and orbits in memory; site test + exact solves in ~1-2 s; maps on demand; rolling
  nightly pre-screen builds. Locally: one combined pick + search run (saves a ~5 s start-up), SBDB rows only for
  the pre-screen's asteroids, per-segment index boxes.
- Star angular-diameter model for the drop and duration.
- Astrometric corrections in the pick screen (built for the search in 0.10.0; pick screen still without).
- Process-level parallelism by target (`ProcessPoolExecutor`; parent does kernel checks, Horizons SPKs and opens the local Gaia catalog;
  workers return records, parent writes the CSV).
- `m_before` / `m_during` columns in the log.
- Favorites, next steps (simple version built 2026-10-04, see Files): re-predict one favorite with the latest orbit
  (single-target search; keep old map/preview versions next to new ones), export (CSV, KML bundle, report page),
  share/pull with Occult Watcher Cloud (campaign events, multi-site chords; how TBD, no known public OWC interface;
  findings 2026-10-06: OWC Cloud is a JS app over a private REST API `https://www.occultwatcher.net/api2/v1/...`
  (login), its profile can issue a per-user API key / OAuth client (undocumented), deep link
  `api2/ext/locate?ast=&tag=&date=` (or `&occelmntId=`: Occult element id); no public export/iCal. Plan: ask H. Pavlov
  for API docs and permission, never scrape with the user's login. Without it: prediction feeds (IBEROC etc., Occult
  elements read by OW desktop) may be public files to mark campaign events; the user plans this with the community),
  observation data per favorite (result, D/R times, chord, link to the SODIS report from DVTI+CAM / ASTRID).

