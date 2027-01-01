# PySyzygos <img src="src/pysyzygos/pysyzygos_logo.svg" alt="" width="96" align="right">
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23149371.svg)](https://doi.org/10.5281/zenodo.23149371)

> **The name.** *Syzygos* (Greek σύζυγος, *sýzygos*) means "yoked together", from *syn* "together" and *zygón*
> "yoke". From it come Late Latin *syzygia* and the astronomers' *syzygy*: three celestial bodies in a straight line.
> An occultation is one: for a few seconds the observer, the asteroid and the star stand in one line. Up to version
> 0.18 the project was called PyOccult.

Python Occultation Searcher by PyZahl (C) 2026, version 1.11.2 “Beyond Horizons”. Free software under the GNU GPL v3 or later (see License below).
The version and its code name (it changes at major milestones) are kept in `pysyzygos/version.py`; the GUI header and
its **About** box show both, the report and `--version` of every tool show the version. What changed in each version:
[CHANGELOG.md](CHANGELOG.md). How the predictions were verified: [VERIFICATION.md](VERIFICATION.md).

An occultation prediction and verification tool, mainly for asteroid occultations of Gaia stars, that also covers
the other occultation-type events of the Solar System: occultations by planets and their moons, lunar occultations and
grazes, solar and lunar eclipses, and transits of Mercury and Venus (seen from Mars also of the Earth, the Moon,
Phobos and Deimos), from a site on the Earth, on Mars or from a spacecraft. Built with Python, Astropy, SpiceyPy and
NiceGUI: a local web interface to plan and run all tasks for easy event exploration. New here? Start with the
[Quick start](#quick-start).

**User manual:** [PDF of the latest release](https://github.com/pyzahl/PySyzygos/releases/latest/download/pysyzygos_manual.pdf), the workflow and every option, filter and
export, step by step. It describes that release; what came after it is in [CHANGELOG.md](CHANGELOG.md), and the
current text can be built from [docs/manual](docs/manual) (`make` there).

## Contents

- [What is it?](#what-is-it)
- [Occultation Data](#occultation-data)
- [Tools in this project](#tools-in-this-project)
- [Quick start](#quick-start)
- [Install](#install)
  - [Windows: the setup file (easiest)](#windows-the-setup-file-easiest)
  - [Releases or the developer version: three ways](#releases-or-the-developer-version-three-ways)
  - [Easiest: with uv (Linux, macOS, Windows)](#easiest-with-uv-linux-macos-windows)
  - [Windows, step by step (with uv)](#windows-step-by-step-with-uv)
  - [Installed from the ZIP? Switch to git](#installed-from-the-zip-switch-to-git)
  - [With pip and a virtual environment](#with-pip-and-a-virtual-environment)
- [Python Virtual Environment Setup Guide](#python-virtual-environment-setup-guide)
  - [1. Create the Virtual Environment](#1-create-the-virtual-environment)
  - [2. Activate the Virtual Environment](#2-activate-the-virtual-environment)
  - [3. Install PySyzygos](#3-install-pysyzygos)
  - [4. One-time data setup](#4-one-time-data-setup)
  - [5. Run it: the web interface](#5-run-it-the-web-interface)
    - [The core command-line tools](#the-core-command-line-tools)
  - [From the observatory or your phone: server mode](#from-the-observatory-or-your-phone-server-mode)
  - [Quick Tips](#quick-tips)
- [If something goes wrong: start over](#if-something-goes-wrong-start-over)
- [Where your data and settings live](#where-your-data-and-settings-live)
- [Site Configuration and Run Setup](#site-configuration-and-run-setup)
- [Star catalog (required)](#star-catalog-required)
  - [Gaia DR4 catalogs (experimental)](#gaia-dr4-catalogs-experimental)
- [Pick tool: choose targets](#pick-tool-choose-targets)
  - [Which asteroids: groups, orbit class and a range](#which-asteroids-groups-orbit-class-and-a-range)
  - [Three ways to choose the asteroids](#three-ways-to-choose-the-asteroids)
  - [How the pick works](#how-the-pick-works)
  - [Pre-screens](#pre-screens)
- [Web interface (GUI)](#web-interface-gui)
- [Observation reports (separate GUI)](#observation-reports-separate-gui)
- [Observation Manager](OBSERVATION-MANAGER.md) (observation reports; PyStarLight's video analysis imported directly; chord plots)
- [Planets and moons](#planets-and-moons)
- [The Moon, eclipses and transits](#the-moon-eclipses-and-transits)
- [Double and variable stars (WDS, AAVSO VSX)](#double-and-variable-stars-wds-aavso-vsx)
- [Occult data (optional add-on)](#occult-data-optional-add-on)
  - [Observed events in the Results tab, and our predictions checked against them](#observed-events-in-the-results-tab-and-our-predictions-checked-against-them)
- [Searching anywhere on Earth](#searching-anywhere-on-earth)
- [Report: event list, maps and previews](#report-event-list-maps-and-previews)
- [User manual (PDF, latest release)](https://github.com/pyzahl/PySyzygos/releases/latest/download/pysyzygos_manual.pdf): the workflow and every option, filter and export (LaTeX source in [docs/manual](docs/manual): `make` there)
- [Server mode](SERVER_MODE.md) (the GUI from the observatory computer or a phone; the favorites API for programs)
- [Contributing](#contributing)
- [License](#license)
- [Acknowledgements](#acknowledgements)
- [References](#references)

## What is it?
Scientific background, start here; International Occultation Timing Association (IOTA):

- IOTA: https://occultations.org

- Background: https://occultations.org/occultations/what-is-an-occultation

- OWC: https://cloud.occultwatcher.net

### What is an Occultation?
An occultation occurs when a solar-system body passes in front of a more distant object (e.g. a star or another solar system body), partially or totally hiding the more distant object and momentarily blocking its light. Each occultation can be seen only at the right time and from a limited part of the Earth.

### Citing from IOTA: Asteroid Occultations
For asteroid occultations the star is usually the brightest component of the occultation. The asteroid is usually several magnitudes fainter than the star and often too faint to be detected in a small telescope.  In an asteroid occultation, the observer must find 
the star to be occulted and monitor the star to watch for any drop in brightness that would signal an occultation.  Asteroid occultation events typically last several seconds but may observers may record much shorter or much longer events in rare cases.  In the following diagram of an asteroid occultation:  As the asteroid moves in its orbit, a shadow is created from light cast by the star about to be occulted. The shadow (equal in size to the asteroid) then moves across the Earth (diagram not to scale).  An observer will only see an event (drop in the brightness of the star) if they are located inside the path of the asteroid’s shadow.  Since asteroids are generally much smaller than the moon, choosing a location for observing an asteroid occultation is more important than location in lunar occultations.  In addition, asteroid subtend a much smaller angular size on the sky and this leads to more uncertainty in the actual location of the asteroid’s shadow.  Asteroid occultation predictions posted by IOTA provide information on the expected location of the shadow path, expected time of the occultation, the level of drop in the star’s light and the expected duration of the occultation event.  An observer can expect to see a single disappearance (or drop in starlight) and a single reappearance though it is possible to see step events.

<img width="599" height="425" alt="image" src="https://github.com/user-attachments/assets/0225ac54-fc17-460e-a2cd-28fff8c801ef" />

## Occultation Data
includes all reported timings of observed asteroid occultation events:

- https://data.nasa.gov/dataset/asteroid-occultations

- https://science.unistellar.com/asteroid-occultations/results/

This is where PySyzygos comes in: it predicts such events for observation planning, so that more of them get observed and every timed event adds to our knowledge of the many small bodies of the Solar System.

# Tools in this project:

The code is the Python package `pysyzygos` in `src/pysyzygos/` (paths below are relative to `src/`). One command starts
everything: `pysyzygos` (the web interface) or `pysyzygos <command>`, e.g. `pysyzygos search`, `pysyzygos pick`,
`pysyzygos setup`, `pysyzygos report hits_log.csv`, `pysyzygos owc-check`, `pysyzygos gaia status`, `pysyzygos picks list`
(`pysyzygos --help` lists them all).

| File | What it does |
|---|---|
| `pysyzygos/search.py` | the search: finds star occultations by your targets (asteroids, planets, moons) for your site; stores them in the results database `pysyzygos.db` and writes the current list as `hits_log.csv` |
| `pysyzygos/bodies.py` | planets and moons as targets (`P:Jupiter`, `M:Io`, ...): the satellite table, ephemeris kernels from Horizons or NAIF, sizes and brightness |
| `pysyzygos/lunar.py` | the Moon tab (`pysyzygos moon`): lunar occultations of stars at the site, with `limb.py` (the LOLA limb profile), `graze.py` (graze limits), `moonbodies.py` (planets behind the Moon), `eclipse.py` and `beads.py` (solar eclipses, Baily's beads), `lunareclipse.py` (lunar eclipses), `moonearth.py` (anywhere on Earth), `moonpreview.py` and `moonmap.py` (pictures and maps) |
| `pysyzygos/transit.py` | transits of Mercury and Venus across the Sun (`pysyzygos transits`; Planets & Moons tab) |
| `pysyzygos/mars.py` | sites on Mars: Phobos and Deimos across the Sun (the same transits search at a Mars site) |
| `pysyzygos/db.py` | the results database (`pysyzygos.db`, SQLite): runs, events, contact times, favorites |
| `pysyzygos/exports.py` | the CSV downloads of the GUI tables, with the columns of `csv_exports.py` |
| `pysyzygos_config.py` | your run configuration (window, targets, limits, output), in the PySyzygos folder; created from `pysyzygos/templates/pysyzygos_config.py` |
| `sites.py` | your observing site(s) with their view and equipment; private, created by `pysyzygos setup` from `pysyzygos/templates/sites_example.py` |
| `pysyzygos/paths.py` | shadow ground track (centre line, limits, 3-sigma) as KML |
| `pysyzygos/report.py` | turns `hits_log.csv` into an HTML (or Markdown) event list with an embedded map |
| `pysyzygos/pick.py` | finds the events at your site for all asteroids (OWC-style), writes `pick_events.csv` and `targets.py`, and saves both per site and window in `picks/` |
| `pysyzygos/picks.py` | the saved picks: which one a search uses, `list`, `import` |
| `pysyzygos/urls.py` | every download and web address PySyzygos uses (NAIF, ESA Gaia, Zenodo, JPL, MPC, Open-Meteo, maps), each with its own name: change them there only |
| `pysyzygos/kstars.py` | points a running KStars at an event (Linux, D-Bus); used by the report's KStars button in the GUI |
| `pysyzygos/stellarium.py` | points a running Stellarium at an event (Remote Control plugin, HTTP); the report's Stellarium button |
| `pysyzygos/favorites.py` | the favorites list (`favorites/`, private): events starred in the report, with copies of map and preview; `list` |
| `pysyzygos/weather.py` | cloud forecast for the favorites' sites and times (Open-Meteo; GUI Favorites "Cloud forecast") |
| `pysyzygos/components.py` | a binary asteroid's bodies, each from JPL's own ephemeris, for one favorite on request (`pysyzygos binary`; GUI Favorites "Predict each body") |
| `pysyzygos/remaps.py` | draws the map files of saved results again (`pysyzygos maps`) |
| `pysyzygos/pathcheck.py` | path verification: a favorite's geodetic path, fresh, compared with Occult's path listing (`pysyzygos path-check`; GUI Favorites) |
| `pysyzygos/setup.py` | one-time setup: SPICE kernels, the star catalog (download or build, its parts, the upgrade of an old one) |
| `pysyzygos/starcat.py` | the star catalog (since 1.3.0): build from ESA's files, Zenodo download, parts, lookups (`pysyzygos catalog`) |
| `pysyzygos/gaia_local.py` | reads catalogs of the old format (before 1.3.0) and hands new ones to `starcat.py` |
| `pysyzygos/gui.py` | local web interface: sites on a map, run search and pick, live log, results (NiceGUI); one module per tab (`gui_site.py`, `gui_pick.py`, ...), shared parts in `gui_common.py` |
| `pysyzygos/owc_check.py` | regression check against an OWC search result you paste into `owc_reference.txt` (private) |
| supporting modules | `pysyzygos/corridor.py` (star corridor), `pysyzygos/screen.py` + `pysyzygos/orbits.py` (pick tool engine), `pysyzygos/preview.py` (event preview image), `pysyzygos/globe.py` (whole-Earth plot), `pysyzygos/doubles.py` (close and double stars), `pysyzygos/binaries.py` (asteroid satellites), `pysyzygos/occultations.py` (earlier occultations), `pysyzygos/sbdb.py` (asteroid size cache), `pysyzygos/cameras.py` (sensor list), `pysyzygos/kernels.py` (kernel download), `pysyzygos/geo.py` (place and IP lookup), `pysyzygos/runner.py` (runs with per-run settings) |

See [ABOUT.md](ABOUT.md) for the computations, data sources and known limitations, and
[VERIFICATION.md](VERIFICATION.md) for how the predictions were checked against OccultWatcher Cloud and Occult
(same stars, times within a few seconds) and the differences found. The computation step by step, as slides with
numbered formulas (each cited in the code that implements it, `# Math: FP.2`): [docs/math](docs/math) (LaTeX
source; the PDF comes with each release, or `make` there with a LaTeX installation).

# Quick start

**New to PySyzygos?** The [user manual](https://github.com/pyzahl/PySyzygos/releases/latest/download/pysyzygos_manual.pdf) walks you from the install (chapter "Installing
PySyzygos") to your first prediction and a look at all its details (chapter "Your first prediction", with
screenshots), and explains why the first runs are slow.

A few commands, one download (about 3 GB), then everything happens in your browser. **We suggest
[uv](https://docs.astral.sh/uv/) for every way of installing:** one small tool that brings the right Python and all
packages by itself, keeps PySyzygos in its own environment, and needs no admin rights (pip and pipx work too, see
[Install](#install)).

**On Windows, the easiest way:** download **[PySyzygos-Setup.cmd](https://github.com/pyzahl/PySyzygos/releases/latest/download/PySyzygos-Setup.cmd)** and double-click it. It installs
everything, guides you through the data setup and opens PySyzygos in your browser (details:
[Windows: the setup file](#windows-the-setup-file-easiest)). Then continue with step 3.

1. **Get it:** install [uv](https://docs.astral.sh/uv/getting-started/installation/), then
   `git clone https://github.com/pyzahl/PySyzygos`. **Use git rather than the ZIP:** with git, updates are one click
   (System tab, **Update**); a ZIP install has to be downloaded and copied over by hand for every update, and patch
   versions come only through git. Windows users: install [Git for Windows](https://git-scm.com/download/win) first,
   then see [Windows, step by step](#windows-step-by-step-with-uv). Without uv on Linux/macOS: `sh linux_install.sh` does
   steps 2 and 3 with pip. Only the releases, without git (from 1.6.0 on): `uv tool install pysyzygos`, then
   `pysyzygos setup` and `pysyzygos` (see [the three ways](#releases-or-the-developer-version-three-ways)).
2. **Set up once**, in the PySyzygos folder: `uv run pysyzygos setup`. It downloads the SPICE kernels and the local
   Gaia catalog (G <= 16, ready-made from Zenodo or a mirror; resumes if interrupted) and asks for your first
   observing site.
3. **Start the web interface:** `uv run pysyzygos` (opens http://127.0.0.1:8080). Work through the tabs from left
   to right:
   * **Site**: your position (map, place name or MPC observatory code) and your telescope and camera.
   * **Pick**: choose a window and **Run pick**: all asteroids are screened for events at your site (a few
     minutes; saved and reused for that window).
   * **Planets & Moons** (optional): tick planets and moons and run; no pick needed. Transits of Mercury and Venus
     are searched here too.
   * **Moon** (optional): lunar occultations of stars and planets, grazes, solar and lunar eclipses.
   * **Search**: **Run search**: exact predictions for the picked asteroids, with maps and previews.
   * **Results**: the event list with Map, Preview, Globe and KML, KStars and Stellarium pointing, and ☆ to keep an
     event.
   * **Favorites**: your starred events, with status and notes.
4. **Next time:** `uv run pysyzygos` again; run a new pick when your window ends. `git pull` updates PySyzygos (uv
   installs new dependencies by itself).

The rest of this README goes into detail: installing with pip, the data folder, sites, the catalog, the pick, the
GUI, planets and moons, the Moon and eclipses, and the report.

# Install

## Windows: the setup file (easiest)

Download **[PySyzygos-Setup.cmd](https://github.com/pyzahl/PySyzygos/releases/latest/download/PySyzygos-Setup.cmd)** and double-click it. Windows may warn about a downloaded file from an
unknown publisher: click **More info**, then **Run anyway** (the file is not code-signed; it is a plain text script
you can read in Notepad).

- **For your user:** no administrator rights, no Python, no git needed. It brings its own copy of
  [uv](https://docs.astral.sh/uv/) and Python, then installs PySyzygos from PyPI, all in
  `%LOCALAPPDATA%\PySyzygos`. It changes neither PATH nor other Python installations.
- **The first time, the data setup follows** (`pysyzygos setup`, in the same window): the data folder (Enter takes
  `%USERPROFILE%\PySyzygos`; keep it out of OneDrive, the catalog is large), your observing site (guessed from your
  internet address, or a place name), the SPICE kernels and the Gaia star catalog (about 3 GB to download, 5 GB on
  disk). It can be stopped and resumed later. Then PySyzygos opens in your browser.
- **Start menu folder PySyzygos:** PySyzygos, PySyzygos Observation Manager, Data setup (site, kernels, star catalog),
  PySyzygos command prompt (with the `pysyzygos` command for the tools in this README), Data folder, Check
  installation, Update PySyzygos, Uninstall PySyzygos. **Desktop icon:** PySyzygos.
- **Using it:** PySyzygos runs in a small window and shows its pages in your browser (http://127.0.0.1:8080). Keep
  that window open while you work; close it to stop PySyzygos. If Windows asks whether Python may use the network,
  allowing private networks is enough.
- **Update:** Start menu → *Update PySyzygos*, or run the setup file again; it installs the newest release from
  PyPI. The System tab's **Update** button does the same (it opens the setup's window,
  which closes PySyzygos, updates it and starts it again).
- **The developer version** (fixes between releases, for testers): run `pysyzygos update --channel main` once in the
  PySyzygos command prompt (or `PySyzygos-Setup.cmd -Channel main`). It installs the newest commit of GitHub's main,
  no git needed; from then on Update keeps doing so. `-Channel release` goes back to the releases.
- **Uninstall:** Start menu → *Uninstall PySyzygos*. Your data folder stays (sites, settings, catalog, results);
  delete it by hand if you no longer need it.

The setup gets the releases (PyPI). For the developer version with every patch, use git:
[Windows, step by step](#windows-step-by-step-with-uv).

> **How to type the commands in this README.** They are written as `pysyzygos …`. Depending on how you installed:
>
> | installed with | type | where |
> |---|---|---|
> | uv | `uv run pysyzygos …` | in the PySyzygos folder |
> | from PyPI with `uv tool` or pipx | `pysyzygos …` | anywhere |
> | the Windows setup file | `pysyzygos …` | in Start menu → PySyzygos → *PySyzygos command prompt* |
> | pip, environment activated (`source .venv/bin/activate`; Windows: `.venv\Scripts\activate`) | `pysyzygos …` | anywhere, in that terminal |
> | pip, not activated | `.venv/bin/pysyzygos …` (Windows: `.venv\Scripts\pysyzygos …`) | in the PySyzygos folder |
>
> Activation lasts for one terminal only. To type just `pysyzygos` in every terminal, add an alias once, e.g. in
> `~/.bashrc`: `alias pysyzygos=~/PySyzygos/.venv/bin/pysyzygos` (with your folder), or with uv
> `alias pysyzygos='uv run --project ~/PySyzygos pysyzygos'`, which also works from any folder.

## Releases or the developer version: the ways to install

| | What you get | Install | Update |
|---|---|---|---|
| **PyPI** (from 1.6.0 on) | the releases (x.y.0, each with its Zenodo DOI) | `uv tool install pysyzygos` (recommended: uv brings its own Python) or `pipx install pysyzygos` (or `pip install pysyzygos` in a venv), then `pysyzygos setup` | `pysyzygos update` or the System tab's **Update**: runs `uv tool upgrade` / `pipx upgrade` / `pip install -U`, whichever made the install |
| **git clone** (below) | the developer version: every fix as soon as it is committed | `git clone`, then `uv run pysyzygos` | System tab **Update** or `pysyzygos update` (`git pull --ff-only`, the packages with it) |
| **main, without git** (testers) | the developer version, as a clone gets it, but installed like a release | Windows: `PySyzygos-Setup.cmd -Channel main`; elsewhere: `pysyzygos update --channel main` from a PyPI install (or `uv tool install "pysyzygos @ https://github.com/pyzahl/PySyzygos/archive/main.zip"`) | System tab **Update** or `pysyzygos update`: reinstalls the newest commit of main (the commits since yours are listed); back to the releases: `--channel release` (Windows: `-Channel release`) |
| ZIP from GitHub (least suggested) | the version of the day you downloaded | unpack, then `uv run pysyzygos` | by hand only: a new ZIP; better [switch it to git](#installed-from-the-zip-switch-to-git) or install from PyPI |

`uv tool` and `pipx` give PySyzygos its own environment and put the `pysyzygos` command on your PATH; plain `pip
install` into the system Python is refused on many current systems ("externally-managed-environment"). The System
tab says which kind of install it is and what is newer. A PyPI install keeps your data in its own data
folder (`~/PySyzygos` unless setup is told otherwise), so moving from PyPI to a clone or back keeps everything: point
the new install at the same folder (`pysyzygos setup --home <folder>`). On Windows, close PySyzygos before an update
from a terminal if the upgrade cannot replace `pysyzygos.exe`.

## Easiest: with uv (Linux, macOS, Windows)

[uv](https://docs.astral.sh/uv/) installs the right Python and all packages by itself, like for PyMovie and PyOTE;
nothing else is needed (no Python installation, no virtual environment by hand, no admin rights).

1. Install uv once:
   * Linux / macOS: `curl -LsSf https://astral.sh/uv/install.sh | sh`
   * Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

   (then open a new terminal, so the `uv` command is found)
2. Get PySyzygos: `git clone https://github.com/pyzahl/PySyzygos.git` (recommended: updates are one click in the
   System tab; on Windows install [Git for Windows](https://git-scm.com/download/win) first). The ZIP from GitHub
   (green "Code" button, "Download ZIP") works too, but every update is then a manual download.
3. In the PySyzygos folder:

   ```bash
   cd PySyzygos
   uv run pysyzygos setup     # one-time: your site, SPICE kernels, Gaia catalog (asks; resumable)
   uv run pysyzygos           # the web interface, in your browser
   ```

The first `uv run` downloads Python 3.12 (`.python-version`) and the packages in the exact versions of `uv.lock`
into `.venv` in the PySyzygos folder (about a minute); later starts are instant. Every tool works the same way:
`uv run pysyzygos pick ...`, `uv run pysyzygos search`, `uv run pysyzygos --help`. To update: `git pull` (or a new ZIP),
then `uv run pysyzygos` as before; uv brings the packages up to date by itself. Your data (sites, settings, kernels,
catalogs, results) stays in the PySyzygos folder, see "Your data folder" below.

*Optional: faster picks with Numba.* The pick's site test on a whole-Earth pre-screen has a compiled version
(Numba), about 10x faster (a 20-day pick on the 70-day pre-screen: 46 s -> 4 s), and the screens' candidate scan
(the pick's screen step ~2x; pre-screen builds gain the more the longer the window, as the scan grows with its square:
a 70-day whole-Earth build took 3 h 46 min instead of 24 h on the same server, a 10-day one gains little), and the
star lookup along each path (since 1.10.2, ~12x for its star test). Install it once with
`uv sync --extra fast` (or `pip install "pysyzygos[fast]"`, or the System tab's "Optional extras" block, which
lists all three extras (fast, dr4, space) with what they provide and installs or removes them; CLI `pysyzygos
extras`); updates keep it. Without it PySyzygos uses the same NumPy
code as before; the results are identical (tested event for event). The first run compiles it (a few seconds, cached
in `.numba_cache`). Config `numba` (or env `PYSYZYGOS_NUMBA`): `auto` (default), `off`, or `verify` (runs both and
reports any difference). Not available on Intel Macs (no current Numba there): they use NumPy.

## Windows, step by step (with uv)

This is the way to the developer version (git). For the releases, the
[setup file](#windows-the-setup-file-easiest) does all of it in one double-click (tested on Windows Server 2025).
This route is less tested on Windows: please report what works and what does not (GitHub issue or e-mail).

> **Use a normal PowerShell or command prompt, not "Run as administrator",** and always `cd` into your PySyzygos folder
> before running anything. An administrator prompt starts in `C:\Windows\System32`, and commands typed there create
> PySyzygos's environment and data inside the Windows system folder (seen in a test install as
> `C:\Windows\System32\.venv`). If that happened: delete that `.venv` folder (as administrator) and start again in your
> own folder, e.g. `C:\PySyzygos`.

1. **Install Git (highly recommended).** With git, PySyzygos updates itself with one click (System tab, **Update**);
   from a ZIP you have to download and copy every new version by hand, and you miss the patch versions in between
   (they are not released as ZIPs). In PowerShell:

   ```powershell
   winget install --id Git.Git -e --source winget
   ```

   or download the installer from https://git-scm.com/download/win and keep all its default choices. Close PowerShell
   and open a new one afterwards (`git --version` shows it).
2. **Install uv.** Open PowerShell (Start menu, type "PowerShell", Enter) and paste:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

   Close PowerShell and open a new one, so the `uv` command is found (`uv --version` shows it).
3. **Get PySyzygos.** With git (step 1), in PowerShell:

   ```powershell
   git clone https://github.com/pyzahl/PySyzygos.git C:\PySyzygos
   ```

   Without git: on https://github.com/pyzahl/PySyzygos click the green "Code" button, then "Download ZIP", unpack it
   (right-click, "Extract All...") and give the folder a simple place and name, e.g. `C:\PySyzygos` (the ZIP's folder
   is called `PySyzygos-main`). You can [switch it to git](#installed-from-the-zip-switch-to-git) any time later.

   Choose a folder that is **not** synced to OneDrive (Documents and Desktop often are): PySyzygos keeps everything
   in this folder, including the Gaia catalog (3 GB, or 11 GB for G 18), which you do not want uploaded to the cloud.
   You need about 5 GB free on that drive for the default catalog.
4. **One-time setup.** In PowerShell:

   ```powershell
   cd C:\PySyzygos
   uv run pysyzygos setup
   ```

   The first run downloads Python and the packages (about a minute), then setup asks for your site (it can guess
   it from your internet address or look up a place name) and the catalog: Enter takes G 16 from Zenodo (2.1 GB
   download). Setup can be stopped and rerun; it resumes.
5. **Start PySyzygos.**

   ```powershell
   cd C:\PySyzygos
   uv run pysyzygos
   ```

   Your browser opens the PySyzygos page (http://127.0.0.1:8080). Keep the PowerShell window open while you use it;
   close it, or press Ctrl+C in it, to stop PySyzygos. If Windows asks whether Python may use the network, allowing
   private networks is enough (the page is only reachable from your own computer).

**A start icon (optional).** In `C:\PySyzygos` create a text file `PySyzygos.bat` (Notepad, "Save as type: All
files") with these two lines, then double-click it (or right-click, "Send to", "Desktop (create shortcut)"):

```bat
cd /d "%~dp0"
uv run pysyzygos
```

**Updating.** With git: one click in the GUI (below), or `cd C:\PySyzygos`, `git pull`. With the ZIP: download it
again and copy its contents over your folder (your own files, `sites.py`, `pysyzygos_config.py`, the catalog, picks, favorites and results, are not
in the ZIP, so they stay). Then start as usual; uv updates the packages by itself. **In the GUI:** the System tab
says whether a newer version is there (looked up when you open the tab; nothing pops up elsewhere), with the
changelog of the new version, and for a git install an **Update** button: `git pull --ff-only` (never merges, never
touches your changes; refused with a reason when the checkout has local changes to tracked files or has diverged),
the packages if they changed (`uv sync` or `pip install -e .`), then Restart. Command line: `pysyzygos update
[--check]`. A ZIP install gets only the link to the newest release: switch it to git (next section) for the
**Update** button.

## Installed from the ZIP? Switch to git

Your ZIP folder can become a git checkout in place, keeping everything of yours (sites, settings, the catalog,
kernels, picks, favorites, results: none of it is part of PySyzygos's own files).

**Install git first:** [git-scm.com/downloads](https://git-scm.com/downloads) has the installers.
* Windows: [Git for Windows](https://git-scm.com/download/win) (keep all default choices), or in PowerShell
  `winget install --id Git.Git -e --source winget`. Open a new PowerShell afterwards.
* macOS: type `git --version` in a terminal; if git is missing, macOS offers to install it (Command Line Tools).
* Linux: from your distribution, e.g. `sudo apt install git` (Debian, Ubuntu) or `sudo dnf install git` (Fedora).

Then close PySyzygos, and in your PySyzygos folder:

```powershell
cd C:\PySyzygos
git init
git remote add origin https://github.com/pyzahl/PySyzygos.git
git fetch origin
git checkout -f -B main --track origin/main
```

This makes PySyzygos's own files those of the newest version (changes you made to them yourself are replaced; your
own files above are not touched). Start as usual: from now on the System tab offers the **Update** button.

**Good to know on Windows:** caches go to the Windows temp folder (`cache_path` in `pysyzygos_config.py` sets
another one); the SPICE kernels are downloaded with `curl`, which is part of Windows 10 and 11; the KStars buttons
are Linux-only and hidden. To remove PySyzygos, delete its folder (and `%APPDATA%\PySyzygos` if it exists); uv itself
can stay (it is small), or see uv's documentation, "Uninstallation" (https://docs.astral.sh/uv/getting-started/installation/).

## With pip and a virtual environment

General steps: clone this repository, change into its folder PySyzygos, set up a Python virtual environment, install
PySyzygos into it (`pip install -e .`, which also installs the packages it needs and the `pysyzygos` command) and run
the setup. PySyzygos is a standard Python package (`pyproject.toml`, code in `src/pysyzygos/`); your data (sites,
settings, kernels, catalogs, results) stays in the PySyzygos folder.

For Linux (and macOS): the script `linux_install.sh` does steps 1-5 below in one go after cloning: it creates the
virtual environment `.venv`, installs the packages into it, runs the one-time setup (it asks for your site and the
catalog) and then starts the GUI:

  ```bash
  git clone https://github.com/pyzahl/PySyzygos.git
  cd PySyzygos
  sh linux_install.sh
  ```

It can be rerun (it reuses `.venv`, and the setup resumes). It needs Python 3 with its venv module (Debian/Ubuntu:
`sudo apt install python3 python3-venv`). Later, start the GUI with `.venv/bin/pysyzygos`.

# Python Virtual Environment Setup Guide

To set up a Python virtual environment and install PySyzygos with its dependencies (listed in `pyproject.toml`), open
your terminal or command prompt in the PySyzygos folder and follow these three steps:

## 1. Create the Virtual Environment
Navigate to your project folder and run the `venv` command. Replacing `.venv` with your preferred environment name is optional, though `.venv` is the standard convention.

* **Windows / macOS / Linux:**
  ```bash
  python -m venv .venv
  ```

## 2. Activate the Virtual Environment
Before installing packages, you must activate the environment. The command depends on your operating system:

* **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  ```
* **Windows (Command Prompt):**
  ```cmd
  .venv\Scripts\activate.bat
  ```
* **Windows (PowerShell):**
  ```powershell
  .venv\Scripts\Activate.ps1
  ```
*Once activated, your terminal prompt will show `(.venv)` at the beginning of the line.*

NOTE: all caches go to `cache_path` in pysyzygos_config.py. It defaults to /dev/shm (RAM, Linux) and to the system temp folder on other platforms; set it to any folder you like.

## 3. Install PySyzygos
With the environment active, install PySyzygos and all the packages it needs into your isolated environment:

```bash
pip install -e .
```

`-e` (editable) runs the code from `src/pysyzygos/` directly, so a later `git pull` takes effect without installing
again (only when `pyproject.toml` gains a new package, run it once more). It also installs the command `pysyzygos`:
`pysyzygos` alone starts the web interface, `pysyzygos <command>` runs a tool (`pysyzygos --help` lists them; options
as before). Without activating the environment, use `.venv/bin/pysyzygos` (Windows: `.venv\Scripts\pysyzygos`).

**Your data folder** (sites, settings, kernels, catalogs, results): see "Where your data and settings live" below.

## 4. One-time data setup

PySyzygos works offline from local data: SPICE kernels for the planets and Earth orientation, and a local copy of the
Gaia star catalog. `pysyzygos/setup.py` installs all of it.

The star catalog holds all Gaia DR3 stars to a magnitude limit (G <= 16 by default: 78 M stars) in three parts:

| Part | G <= 16 | What it holds | Needed? |
|---|---|---|---|
| core | 2.4 GB | positions, parallaxes, proper motions, G, flags (incl. the high-RUWE and 2-parameter stars, marked) | yes |
| quality | 1.6 GB | Gaia's RUWE, errors and correlations, double-star flags: the star's error ellipse and double-star hints without network | recommended (default) |
| extras | 0.8 GB | BP/RP magnitudes (the stars' colors in the previews), radial velocity, Teff | optional |

It can be installed two ways, with the same result:

* **zenodo** (recommended, G <= 16): download the ready-made catalog from Zenodo,
  [doi:10.5281/zenodo.23113337](https://doi.org/10.5281/zenodo.23113337) (CC BY-NC 4.0, the terms of the Gaia data it
  contains), one archive per part. Setup checks each SHA-256 and unpacks it; parts can be added or removed later.
  The concept DOI always leads to the newest version; the current one is catalog data version 2.1
  ([doi:10.5281/zenodo.23428079](https://doi.org/10.5281/zenodo.23428079)).
  The same archives are on mirrors (listed in `pysyzygos/urls.py`, `URL_CATALOG_MIRRORS`; add your own, e.g. a club's
  copy, with `PYSYZYGOS_CATALOG_MIRROR=<folder address>`): setup measures each source and downloads from the fastest,
  continues an interrupted download from another source, and checks every file against the SHA-256 stored in
  PySyzygos, so a mirror cannot hand out a different file.
* **esa**: build it yourself from ESA's Gaia DR3 bulk files: any magnitude limit (e.g. G <= 18 for large apertures),
  753 GB streamed, about 2 h. The parts you choose are built with it (a part can be removed later, but added only by
  another build).

**What you need**

| | Kernels | Catalog G <= 16, zenodo | Catalog, esa |
|---|---|---|---|
| Download | ~120 MB | 3.2 GB (core 2.0 + quality 1.1; extras 0.5) | 753 GB (streamed, not stored) |
| Disk | ~120 MB | 4.0 GB (core + quality; 2.4 GB core only, 4.8 GB all) | G 16: as zenodo; G 18 roughly 4x (~300 M stars) |
| Time | a minute | download time + a few minutes to check and unpack | about 2 h at ~1.4 Gbit/s (CPU-bound), longer on slower lines |

G 16 suits most amateur telescopes (a 25-30 cm telescope with a video camera reaches about G 15-16); build G 17 or 18
for large apertures or long exposures. Also needed: `curl` (for the kernels).

**Before you start**: your observing site goes into `sites.py` (see "Observing sites" below). If it does not exist
yet, `pysyzygos/setup.py` helps you create it: it guesses your position from your IP address (ipinfo.io; city level,
off by 10-100 km, wrong behind a VPN; `--no-geoip` skips it), and you can accept that, look up a city or place name
(Open-Meteo, with elevation), or type latitude, longitude and elevation. A guessed or looked-up position is marked
APPROXIMATE in `sites.py`, and `--status` keeps warning until you replace it with your exact position (GPS or a map;
a shadow can be only a few km wide). Without a terminal, setup copies `src/pysyzygos/templates/sites_example.py` instead. Also check these in
`pysyzygos_config.py`:

* `gaia_local_dir`: where the catalog goes (default `gaia_dr3_g16` in the data folder). Pick a disk with ~8 GB free
  for G 16 (while an archive is unpacked; it is saved next to the folder and deleted afterwards).
* `gaia_local_gmax`: the limit of a new catalog build (default 16), and the cap of the star limit for command-line runs
  that do not give one (see "The star limit: where it comes from"). Set it to the catalog you have (18 with a
  `gaia_dr3_g18` you built). A different catalog limit needs a new folder (`--gmax`, see below).
* `cache_path`: where the smaller caches go (asteroid orbits, SBDB data). Defaults to `/dev/shm` on Linux (RAM, emptied
  on reboot) and to the system temp folder elsewhere.

**Run it**

```bash
pysyzygos setup                  # kernels + star catalog (asks: limit, parts, zenodo or esa)
pysyzygos setup --source zenodo  # the ready-made G <= 16 from Zenodo without asking
pysyzygos setup --source esa     # build the catalog from ESA's files without asking
pysyzygos setup --groups all     # the catalog's parts: quality (default), extras, all, none
pysyzygos setup --upgrade-catalog   # replace a catalog of the old format (PySyzygos before 1.3.0)
pysyzygos setup --no-gaia        # kernels only (e.g. to try the old "windows" search mode)
pysyzygos setup --status         # what is installed
pysyzygos setup --gmax 18        # a catalog to G 18, built from ESA's files (own folder gaia_dr3_g18); --dir to choose
pysyzygos setup --planet-kernels # NAIF kernels for planets and moons, for offline use (Jupiter: 1.1 GB)
pysyzygos setup --sigmas         # path uncertainties outside the main belt (sigma_table.json, ~1 h; asked while missing)
```

All options of `pysyzygos setup` (also `pysyzygos setup --help`):

| Option | What it does |
|---|---|
| (none) | everything that is missing: your site (first run), SPICE kernels, the star catalog; asks where questions are needed |
| `--status` | only show what is installed (data folder, site, kernels, catalog and its parts, planet kernels) |
| `--gmax G` | faintest Gaia G of the catalog (default `gaia_local_gmax`, 16); another limit gets its own folder `gaia_dr3_g<G>` and is built from ESA's files |
| `--dir FOLDER` | the catalog folder (default `gaia_local_dir`, or `gaia_dr3_g<G>` for another `--gmax`) |
| `--source auto\|zenodo\|esa` | where the catalog comes from: `auto` asks (Enter = Zenodo) for G 16 and builds other limits, `zenodo` the ready-made G 16, `esa` a build from ESA's files (any limit, about 2 h) |
| `--groups LIST` | the catalog's optional parts: `quality`, `extras` (comma-separated), `all` or `none`; default: asked in a terminal, else `quality`. On an installed catalog it adds (Zenodo) or removes parts to match |
| `--upgrade-catalog` | replace a catalog of the old format (before 1.3.0) by the new one: installed next to it (`<folder>.new`), swapped in, the old one moved to `<folder>.old` (setup asks to delete it) |
| `--update-catalog` | bring a new-format catalog to the newest published data version (2.0 -> 2.1): the changed parts downloaded next to it, then swapped in |
| `--delete-old` | with `--upgrade-catalog` / `--update-catalog`: delete the old catalog once the new one is complete and swapped in, without asking |
| `--keep-archive` | keep the downloaded Zenodo `.tar.xz` files (deleted after unpacking otherwise) |
| `--workers N` | parallel downloads for an ESA build (default 6) |
| `--no-gaia` | kernels (and site) only, no catalog |
| `--planet-kernels` | download NAIF's kernels for planets and moons (e.g. Jupiter's `jup365.bsp`, 1.1 GB) for offline use; without them positions come from JPL Horizons per search |
| `--sigmas` | build the σ table: each NEO's, Mars-crosser's, Trojan's, Centaur's and TNO's own path uncertainty from JPL Horizons (`sigma_table.json` in the data folder, about 1 h; same as `pysyzygos sigmas build`). Setup asks in a terminal while it is missing, the GUI at the first pick without it; without it these asteroids get a fixed allowance and the pick shows an orange warning. Or copy `sigma_table.json` from another computer's data folder |
| `--no-geoip` | do not guess your site from your IP address (first run) |
| `--historic-earth` | also download NAIF's historic Earth orientation file (`earth_1962_*_combined.bpc`, ~31 MB) for dates before 2000, e.g. to check historic events; a search or pick before 2000 fetches it by itself when online |
| `--home FOLDER` | use FOLDER as the data folder from now on (saved as a setting; files are not moved); see "Where your data and settings live" |
| `--version` | show PySyzygos's version |

The options `--supplement` and `--supplement-gmax` remain for catalogs of the old format only.

The catalog limit defaults to `gaia_local_gmax` (16). Another limit with `--gmax` is built in its own folder
(`gaia_dr3_g<limit>`, or `--dir`); setup then prints the two lines to set in `pysyzygos_config.py` (`gaia_local_dir`,
`gaia_local_gmax`) so the search uses it. Stars fainter than the catalog limit are never searched.

In a terminal, setup asks for the catalog's limit (Enter = 16; `--gmax` skips the question), its parts (Enter = core +
quality; `--groups` skips it) and, for G 16, where it comes from (Enter = Zenodo; `--source` skips it). Without a
terminal it takes the config's limit, core + quality, and Zenodo for G 16. If you already have the archives (downloaded
by hand from the DOI page), put them next to the catalog folder, e.g. `gaia_dr3_g16_v2_core.tar.xz` beside
`gaia_dr3_g16/`; setup then checks and unpacks them without downloading.

The download takes a while, an ESA build longer. To let it run on its own and check on it later (Linux, macOS),
answer setup's questions first and then start only the catalog in the background, with your answers given as options.
In the background setup cannot ask: it would take the example site (New York) and the catalog limit from
`pysyzygos_config.py`.

```bash
pysyzygos setup --no-gaia                                              # in the terminal: your site and the kernels
nohup pysyzygos setup --source zenodo --groups quality > setup.log 2>&1 &   # then the catalog in the background
tail -f setup.log                     # progress with speed and ETA: a new line every 30 s
```

`--gmax 18 --source esa` builds a deeper catalog instead.

It is safe to stop and rerun: a Zenodo download continues where it stopped, and an ESA build skips finished files, so
the same command resumes. `--status` should show `star catalog gaia_dr3_g16 ... parts: core, quality`. The search
(`pysyzygos/search.py`) refuses to run on an incomplete catalog and tells you to rerun the setup. See "Star catalog"
below for what is kept and why.

**Downloads fail (offline, server down, proxy or firewall).** Setup stops with a message naming the address instead
of a traceback; what is already downloaded is kept, so rerun it later. Behind a proxy, tell curl and Python about it
first: `export https_proxy=http://<proxy>:<port> HTTPS_PROXY=http://<proxy>:<port>`. If a proxy blocks one source,
try the other (`--source zenodo` or `--source esa`), or copy the kernel files (`*.tls *.bsp *.tpc *.bpc`) and a
finished catalog folder (e.g. `gaia_dr3_g16`) from another computer. All addresses are listed in
`pysyzygos/urls.py`. An ESA build skips a file that still fails after its retries (a rerun fetches it) and stops early
if the first files all fail.

**Web addresses and mirrors: `pysyzygos/urls.py`.** Every server PySyzygos talks to is named in this one file
(`URL_*`): NAIF kernels, ESA Gaia files, Zenodo and the catalog/pre-screen mirrors, JPL Horizons and SBDB, NIMA,
CDS (VizieR, XMatch, UCAC zone files), MPC, Open-Meteo, OccultWatcher Cloud, map tiles. Where a second server holds
the same data, PySyzygos falls back on its own when the first does not answer:

| Data | First | Fallback |
|---|---|---|
| Ready-made star catalog | Zenodo | catalog mirrors (`URL_CATALOG_MIRRORS`, + env `PYSYZYGOS_CATALOG_MIRROR`); the fastest is used |
| Shared world pre-screens | mirror list (`URL_PRESCREEN_MIRRORS`) | + env `PYSYZYGOS_PRESCREEN_MIRROR` |
| UCAC4 / UCAC5 zone files (catalog build) | CDS | CfA (`URL_UCAC4_ZONES_MIRRORS`, `URL_UCAC5_ZONES_MIRRORS`) |
| Proper-motion check, VizieR double-star check, WDS / VSX look-ups | CDS VizieR | CfA VizieR (`URL_VIZIER_ASU_MIRRORS`) |
| VSX local copy (`vsx.dat`) | CDS archive | CfA (`URL_VSX_DAT_MIRRORS`) |
| Two-parameter star proper motions (catalog build) | CDS XMatch | local match on the UCAC zone files |

To add a mirror of your own, use the environment variables rather than editing `urls.py`: the file is part of the
code, and a changed copy makes `pysyzygos update` stop (it never overwrites local changes).

## 5. Run it: the web interface

Start the GUI and work through its tabs from left to right:

```bash
pysyzygos                 # opens http://127.0.0.1:8080 in your browser (local only)
```

1. **Site**: set your observing site on the map (or by place name / IP address, by pasting coordinates in any usual
   format into Latitude, Longitude or Elevation, e.g. `Lng: -121° 57' 19", Lat: +37° 01' 27", Alt: 132 m`,
   `37.02417, -121.95528` or `37°01'27"N 121°57'19"W`, which fills all three and looks up a missing elevation, or from the Minor Planet Center's list of
   ~2700 observatories with their official MPC codes: type a code or name in **MPC observatory**; the **MPC code**
   field holds your site's code, if it has one) and enter its equipment (**Sensor (cameras)**: pick your camera's sensor, e.g.
   type "174" or your camera's name, to fill the sensor width and height; MM / MC, M / C are a camera's mono and
   color versions). **Add as new site** (next to the list) adds
   what the map and form show as a new site to the site selector, named as in **New site name**, and saves it;
   **Save sites.py** instead stores the form into the site selected at the top right (amber, "Save changes", while
   the form has unsaved changes; switching sites then asks: save, discard or cancel); **Remove site** deletes the
   selected site from `sites.py` (after asking): aperture,
   focal length, sensor size, detection frames, reach (how far you can travel, counted from the path's n-σ limit: `reach_sigma`; drawn as a dotted circle on the map), minimum star altitude, Sun limit.
   The site and the Gaia catalog used by all runs are chosen at the top right.
2. **Pick**: choose a window (start date, today by default, and days), the asteroids (**H below**: an asteroid with a
   larger H is never found by the pick, but the search finds it if you enter its number) and the **Star G limit**
   (from the site's telescope, capped at the catalog; change it for one run), and run the pick: it screens all asteroids (H below 17 by default)
   for actual events at your site and saves the best targets for this site and window. Without a pre-screen this is
   the slow step (several minutes); a saved pick is reused by every later search of the same site and window.
   **Which asteroids to screen**: tick the **asteroid groups** (Main belt, Jupiter Trojans, Mars-crossers, NEO, TNO,
   Everything else; by JPL's orbit class) and optionally a **semi-major axis** range (a band table fills it). At
   first all groups but the main belt are ticked (remembered once changed): without the main belt a pick screens
   ~15,000 instead of ~465,000 asteroids, campaign targets in seconds; tick **Main belt** to screen all. A line shows how
   many asteroids the settings screen. Details: [Which asteroids: groups, orbit class and a
   range](#which-asteroids-groups-orbit-class-and-a-range). **CSV**
   downloads the selected pick's events as a table (the Results tab has the same button for the search results, named
   `hits_<site>__<start>_<days>d.csv`).

   **Faster picks with a pre-screen.** The **Asteroids** selector next to the pick settings decides which asteroids
   the pick screens: **auto** (default) uses a pre-screen that fits this site, window and limits, else all asteroids;
   **all** always screens every asteroid (any place and time, no pre-screen needed, slower); or choose one fitting
   pre-screen by name. The line next to **Run pick** says which will be used. A pre-screen does the part of the work
   that does not depend on your site once for a window, so later picks take seconds instead of minutes, with the
   same events. Build one in the **Pre-screens** panel below the Run button: choose the start date and days (e.g. the
   coming week or month), the **Region** (around this site or around all your sites, with **Box (km)**; a named region
   such as USA, Europe or Australia; or **whole Earth (any site)**, which serves every site and is the most flexible,
   ~1 GB per month) and click **Build pre-screen**. A build takes about as long as a few full picks (roughly an hour or two
   for a month with 4 workers), shows its progress in the log, and can be stopped with **Stop** and resumed by
   clicking **Build pre-screen** again (**Start over** discards a stopped build instead). A build uses the asteroid
   selection above: e.g. Trojans, NEOs and TNOs only for the whole Earth take minutes for a month, and such a
   pre-screen serves picks of those groups only. The table lists the built
   pre-screens with their window, region, the sites inside, limits, size, age (rebuild after a few weeks: orbits
   are those of the build day) and whether each fits the current pick, or why not. Details: "Pick tool: choose
   targets" below.
3. **Planets & Moons** (optional): occultations by the planets Mars to Neptune, Pluto and their moons, with
   disappearance and reappearance times; tick the bodies, choose the window and run. Results in the tab (see
   "Planets and moons" below).
4. **Search**: the exact prediction for the picked targets (JPL Horizons orbits, local Gaia catalog): event times,
   drops, durations, shadow paths (KML maps) and star-field previews. **Star G limit** (default from your telescope)
   and the minimum drop apply to this run. **Where: Anywhere on Earth** finds every event of the listed asteroids
   whose shadow touches the Earth, by day or night, without a site (see "Searching anywhere on Earth" below).
5. **Results**: the event list with a **Map** (shadow path with shadow, 1-sigma and 3-sigma limits and your site),
   a **Preview** (star field and camera frame, with a magnifier on the target star for close pairs and companions), a **Globe** (the whole Earth seen from the star with the path and
   minute marks, and the event parameters) and the **KML** for Google Earth for each event; a
   **Stellarium** button that points Stellarium at the event (any system, Remote Control plugin), on Linux with
   KStars running also a **KStars** button, and a **☆** button that adds the event to your favorites (**☆ Star all shown**, below the filter bar, adds every event the table shows after the filter). **Show**
   switches the tab between your searches at your sites, your searches anywhere on Earth, and the **observed
   events** of the IOTA / Occult archive (with the add-on below); the filter bar and the SQL filter work on each.
6. **Favorites**: the events you starred, from any search and any site, each with its own copy of map and preview
   (later searches do not change them). The table is the Results table (same columns, sorting and tools: KStars,
   Map, Preview, KML) plus a select box, the site and the status (a memo icon 🗒 next to it when the favorite has a
   memo: hover the status to read it). Check rows to set their status (planned / observed / cancelled / clouded),
   **Set memo** for them (one memo for all selected; empty removes it), or remove them; **Remove past events** drops every favorite whose event is before today (UTC); **Move past
   observed to list…** moves every past event marked observed (any outcome) into a saved list of your choice (e.g.
   "my observed events", added to what it holds); **times** switches the event times between UT, your computer's time zone (Local)
   and the time zone of each event's site (Site). Click a row to see its star-field preview and shadow path map side by side
   below the table, then an event summary laid out like OccultWatcher Cloud's event page (Prediction: computed when
   and by which version, orbit solution JPL#, path error in path widths and in time; Event: when the shadow is on
   the Earth (From/To), combined magnitude, duration, drop, shadow width, Moon, solar elongation; Star:
   constellation, ICRS and apparent position, RUWE, close and double stars; Object: diameter, angular size,
   distance, magnitude, motion, H, albedo, shape and rotation, satellites), titled "<asteroid> occults <Gaia DR3 star> around <time>
   UT at <site>", and below it the sky-plane 1-sigma uncertainty ellipses of the target, the star and both combined in one
   diagram at one scale, with the error across the track (the part that shifts the path) in km (without Gaia's
   errors for the star, a typical star of its G, marked "!"); then its size (the diameter and range the search used, its source, H and albedo), its shape and
   rotation where SBDB knows them (axes, rotation period, pole, taxonomic type; fetched once per favorite from the
   SBDB API, as the pick tool's bulk data holds only the size), and to edit its note. **CSV** downloads the favorites
   table (`favorites_<date>.csv`; columns: see "CSV downloads" below); `favorites/favorites.csv`, with all fields,
   is rewritten with every change, for use in other tools or sharing. **Cloud forecast** fetches the forecast
   from [Open-Meteo](https://open-meteo.com) (free, worldwide, the best weather model for each place; one request per
   site) for every favorite in the next 16 days: the total cloud cover at the event under its time (🌙 clear, ⛅
   partly, 🌥 mostly cloudy, ☁ overcast; hover for low/mid/high cloud, rain chance, visibility) and, in the panel,
   the hours around it. Kept in `weather_cache.json`; click again for a newer forecast (trust the last 1-3 days
   only). Drag the bottom-right corner of the table to resize it (remembered
   in your browser; the Results report and the Pick table have the same corner).
   **Lists** saves the current favorites under a name (default: "favorites" and the date of the last one added) and
   loads a saved list again: **Load** replaces the current favorites (it asks only when they are not saved as a list;
   the replaced ones are kept as "before last load" until the next load), **Add** adds the list's events, **Delete**
   removes the list. Each list keeps its own copies of maps and previews (`favorites/lists/`). **Map of all** opens
   one map with every favorite's path (center line, shadow and 1-sigma limits), each in its own color and labeled
   with asteroid and date, the sites as pins, and a list to hide single events or zoom to them; the table's filter
   decides which favorites are drawn (`favorites/glance.html`). The panel's small line under the event says when
   the prediction was computed (the search run) and from which orbit solution, and when the favorite was added.
   **Binary asteroids** ("+moon"): JPL's orbit of a binary is the system's, a point between the bodies, where no
   body need be (for (617) Patroclus the bodies are ~690 km apart). For the few binaries with JPL ephemerides of
   each body (Patroclus, Quaoar, Orcus, Salacia, Haumea, Eris, Kagara; `pysyzygos binary --list` asks JPL anew)
   the search takes each body as its own target instead of that point: a body passing within your reach is a hit
   (marked primary / satellite I in the tables), and every such hit's map shows all bodies' paths; the pick widens
   its margin for them by the moons' distance (config `binary_bodies = False`: the system only). For other events
   **Predict each body (binary)** in the panel computes each body on request: its offset from the system point, its
   closest approach at your site, D and R if you are inside its shadow, and its path on the panel's map.
   **Path verification** (checkbox at the top, off by default): compare a favorite's geodetic path with Occult's
   path listing for the same event, as in VERIFICATION.md section 3. These tasks run beside a search, pick or
   pre-screen; their output goes to the Favorites tab's own log (that tab shows no other log). *Compute our path (fresh)* runs the search for
   this event only, with today's orbit from JPL, and keeps the path and the orbit files with the favorite (so a later
   comparison uses the same orbit). Paste Occult's listing (or load its .txt), optionally its plot header (orbit
   JPL#, star RA/Dec, diameter), and *Compare*. Other path tables work too: only the centre line's longitude,
   latitude and UT are needed. A table with a header row naming them (CSV, tab, semicolon or spaces; any extra
   columns) is read by those names; values may be decimal or degrees-minutes-seconds (spaces, colons or ° ′ ″, signs
   or N/S/E/W), times hh:mm:ss, ISO date-times or decimal hours. Missing star altitudes are computed, missing path
   limits leave out the width check. Then a report pops up (sample points, across and along the track, the fit in
   the fundamental plane, a one-line result; Markdown and CSV kept in `favorites/<event>/pathcheck/`). *Export our
   path* gives our path in Occult's layout for a comparison the other way; *Keep in owc_refs* copies a comparison to
   `owc_refs/occult_paths/` (private) with an index line. *Step by step* shows, in a section below, the event from
   our side for a comparison stage by stage: the star from the Gaia catalog through every correction with its amount
   (proper motion, Gaia's bias, radial velocity, parallax, light deflection of the star and of the asteroid, the
   direction used; the place of date), the asteroid (geocentric and barycentric, light time, its own deflection), the
   Besselian elements in ICRF axes and in axes of date (x, y, rates, d, mu, UT1 - UTC) at the shadow's touch-down,
   centre and leaving, and the geodetic points then. Compute both sides on the same day: orbits change (*Compute our
   path* always downloads today's orbit). On the command line: `pysyzygos path-check run|export|compare|steps|keep
   <favorite key>`.

7. **System**: the data folder, `setup --status` (into the log), **Data in use** (refreshed when the tab is opened;
   `pysyzygos info` on the command line): leap seconds, the Earth orientation (measured to, predicted to, valid
   from), DE440's range, the star catalogs (the one in use marked; stars, size, supplement, star indexes), the
   asteroid data in the cache (list date and age, size data, orbit files), the offline copies (copies of past picks
   and searches), saved picks, pre-screens, planets and moons (the moons' list, NAIF kernels with their range, Horizons
   files in the cache) and the results database; and **offline use**: the pick's asteroid list (JPL
   SBDB) and the searches' orbit files (JPL Horizons) are cached in memory (`/dev/shm`, lost at a restart).
   **Star catalog**: the parts of the catalog selected in the header (tick to add; untick asks: switch off and keep
   the files, or delete), or the upgrade of an old-format catalog. **Planets and moons offline**: a checkbox per
   planet system for its NAIF kernel (tick downloads, untick deletes after asking; without one, positions come from
   JPL Horizons; `pysyzygos planets add|remove|status`). With
   "Keep copies of orbit downloads for use without network" every download is also kept in the data folder's
   `offline/` (the list compressed, ~34 MB for H < 17; orbit files and size data small); without network a pick or
   search then uses these copies and says how old they are. Plan online, observe offline: a search window run once
   online can be run again offline. *Copy now* copies what is in the cache at once. Command line:
   `pysyzygos offline on|off|copy|status|remove`. A search downloads an orbit again when the cached one is older than
   `orbit_max_age_days` (default 7 days; a file of an earlier search whose window covers this one counts too). When JPL
   Horizons does not answer, the search says so at once and takes the cached orbit files that cover the window, however
   old, naming their download date in the log; the path uncertainties then come from the cached Horizons answers
   (nearest day within 30 days), else the sigma table, else the default, as the Warnings line says. **Local data
   only**: the Search tab's checkbox (config `local_only`, env `PYSYZYGOS_LOCAL_ONLY=1`) runs a search with no network
   at all, not even a try: cached orbits and sizes (or the offline copies), cached path uncertainties, the local
   catalog's double-star checks and local WDS/VSX copies; no Gaia archive, VizieR or kernel refresh. *Download orbits again* deletes the cached orbit files at once, *Empty
   cache* also the asteroid list and size data (`pysyzygos cleanup --orbits` / `--cache`; the offline copies stay).
   *Unused map files*: the maps, previews and globes of events in no current results list, no favorite and no saved
   list (left by older lists and reruns). The first GUI start that finds such files asks: delete them and from now
   on at every start, delete them now, or keep them; the choice is changed here (*ask at start*, *delete at every
   start*, *keep*), *Remove now* asks first (config `maps_autoclean`; `pysyzygos cleanup --maps [--yes]`).
   **Orbits of TNOs and Centaurs**: JPL Horizons (default), *NIMA when it has newer data*, or *NIMA whenever it has the
   object*. NIMA is the Lucky Star project's ephemeris (LESIA, Paris Observatory; [list](https://lesia.obspm.fr/lucky-star/nima.php))
   of ~400 TNOs, Centaurs and some Trojans, fitted with stellar-occultation positions and unpublished astrometry; for
   many TNOs it is several times more precise than JPL's, for others JPL has newer observations ("newer data" compares
   the last observation of the two fits; the same date: NIMA). The search names the orbit used per object, the results
   show it in the asteroid's hover, and the path uncertainty then comes from NIMA's own table. For a binary with
   per-body ephemerides (Quaoar, Haumea, ...) NIMA moves the primary and each moon keeps its JPL offset from it.
   Config: `orbit_nima = "off" | "auto" | "always"`.

Settings changed in the GUI apply to that run only; `pysyzygos_config.py` is not changed. Details: "Web interface
(GUI)" below; a walk-through with screenshots: the [user manual](https://github.com/pyzahl/PySyzygos/releases/latest/download/pysyzygos_manual.pdf), chapter "Your first prediction".

### The core command-line tools

Everything the GUI does is also available on the command line (scripts, automation, a remote machine). Type them as
`uv run pysyzygos …` with uv, or `.venv/bin/pysyzygos …` without an activated environment (see "How to type the
commands" at the top of Install). The site is
`default_site` in `sites.py`, or `PYSYZYGOS_SITE=<name>` for one run; settings come from `pysyzygos_config.py`.

| Step | Command | What it does |
|---|---|---|
| once | `pysyzygos setup` | SPICE kernels, the star catalog (Zenodo download or ESA build), `sites.py` |
| monthly | `pysyzygos sigmas build` | the σ table: each NEO's, Mars-crosser's, Trojan's, Centaur's and TNO's own path uncertainty (JPL Horizons; ~1 h the first time, then only entries older than 30 days), so the pick cuts none of them for the reach from the n-σ limit; `pysyzygos sigmas status` |
| choose | `pysyzygos pick --start 2026-10-01 --days 20` | screen all asteroids for events at the site; writes `pick_events.csv`, `targets.py` and the saved pick in `picks/` |
| predict | `pysyzygos search` | exact search for the targets (the saved pick of the site covering the window, else `targets.py`); adds the events to the current results list in `pysyzygos.db`, writes it as `hits_log.csv`, and `maps/` |
| present | `pysyzygos report hits_log.csv` | HTML event list with maps and previews (`hits_report.html`) |
| redraw | `pysyzygos maps` | draw the maps, globes and previews of saved results again, without a new search: the last search's, `--run N` (`--runs` lists them), `--all` (the whole list, e.g. of several sites), single events (`166`, `166@2026-12-17`); `--missing`: only files that are not there, e.g. after a search with `write_maps = False`; then rebuild the report |
| Moon | `pysyzygos moon --start 2027-01-01 --days 30 --planets --eclipses --lunar-eclipses` | lunar occultations, grazes (`--grazes`), planets behind the Moon, solar and lunar eclipses at the site (`--earth`: anywhere on Earth); report `moon_report.html` |
| binary stars | `pysyzygos catalog nss --dir gaia_dr4_g16` | Gaia DR4 catalogs: the binary-star orbits and accelerations (VERIFICATION.md 10) |
| transits | `pysyzygos transits --years 50` | transits of Mercury and Venus at the site (`--earth`: all of them); at a site on Mars Phobos and Deimos |
| planets | `pysyzygos run search '{"targets": ["P:Jupiter", "M:Io"], "results_list": "bodies", "hits_output_cvs_file": "bodies_log.csv"}'` then `pysyzygos report bodies_log.csv -o bodies_report.html --layout bodies` | planets and moons as the Planets & Moons tab runs them |
| point | `pysyzygos stellarium <ra> <dec> <utc> [fov]`, `pysyzygos kstars ...` | point Stellarium or KStars at a position and time |
| check | `pysyzygos owc-check --ref owc_reference.txt` | rerun an OWC search result you saved as text and compare event by event (`--sea-level`: compute at elevation 0, as OWC online does) |
| start over | `pysyzygos cleanup` (then `--yes`) | remove what PySyzygos downloaded and generated, keeping the large Gaia catalogs; see below |

`pysyzygos run <command> '<JSON>'` runs a command with settings changed for that run only (`pysyzygos_config.py`
stays as it is), e.g. `pysyzygos run search '{"ct": "2026-10-01T00:00:00", "days": 8, "MAG_MIN": 15}'`; the GUI starts
every run this way.

Useful options: `pysyzygos pick --hmax 18 --reach 30 --frames 4 --top 300 --workers 4` (see "Pick tool: choose
targets" below), `pysyzygos pick --reach-sigma 2` (the reach from the path's 2-sigma limit; 0 = from the shadow's
edge as before 1.5.4; default the site's `reach_sigma`, 1), `pysyzygos picks list` (saved picks), `PYSYZYGOS_CATALOG=gaia_dr3_g16 pysyzygos search`
(another catalog for one run), `pysyzygos setup --status` (what is installed).

**Starting over** (e.g. to test a fresh install): `pysyzygos cleanup` lists, with sizes, what it would delete in the
data folder: downloads (SPICE and planet kernels, the MPC list), PySyzygos's own cache files in `cache_path` (nothing
else there), for catalogs of the old format their bright-star indexes and high-RUWE supplement, a catalog replaced by an upgrade
(`gaia_dr3_*.old`), and the run outputs (results database,
reports, maps, picks, pre-screens, logs). Nothing is deleted until you add `--yes`. The catalogs' star files (the
large Zenodo downloads) stay, and so do `owc_refs/`, `private-docs/`, `release/`, `run.sh` and `.venv`.
`--keep-results` keeps the run outputs; `--all` also removes your settings (`sites.py`, `pysyzygos_config.py`,
`csv_exports.py`, GUI state, favorites) and the data-folder setting, so `pysyzygos setup` starts like a first install.
Without `--all` your site stays and setup does not ask for it again: **for a from-scratch test use
`pysyzygos cleanup --all --yes`**. Close the GUI first.

A small script does a fresh run and publishes the report on a local web server (here nginx; the map tiles need a
web server, see the report section). Save it as `run.sh` (it is in `.gitignore`, adjust the paths) and make it
executable with `chmod +x run.sh`:

```bash
#!/bin/sh
clear
pysyzygos run search '{"results_new_series": true}'   # a fresh results list (older ones stay in pysyzygos.db)
pysyzygos report hits_log.csv
sudo cp hits_report.html /var/www/html/hits_report.html
```

To include the maps' KML links in the published page, also copy the `maps` folder (`sudo cp -r maps /var/www/html/`).

### From the observatory or your phone: server mode

The GUI can also run on a server at home, used from any browser on your network (the observatory computer, a
phone, a tablet) with a login, and other programs (a camera or mount app) can read your favorites from it to point
the telescope: [SERVER_MODE.md](SERVER_MODE.md). The local mode (`pysyzygos`, 127.0.0.1) is unchanged.

---

## Quick Tips
* **Deactivate:** When you are done working, simply type `deactivate` to exit the virtual environment.
* **Version Control:** Do not upload your `.venv` folder to GitHub (`.gitignore` keeps it out).
* **Updating the list:** if the code needs a new package, add its name to `dependencies` in `pyproject.toml`
  (unpinned, no version numbers, like the others), run `uv lock` to update `uv.lock` (commit both), and
  `pip install -e .` again in a pip-made environment.

* **Install + run:** Quick Start, all of above for Linux:
  ```
  python -m venv .venv
  source .venv/bin/activate
  pip install -e .
  pysyzygos setup        # one-time: kernels + local Gaia catalog (Zenodo download, resumable)
  pysyzygos              # then: Site -> Pick -> Search -> Results in the browser
  ```



## If something goes wrong: start over

A download stopped halfway, setup or a run fails with odd errors, or you just want a clean slate: PySyzygos can remove
what it downloaded and generated and set it up again. Your large Gaia catalog (the Zenodo download) is kept, so
starting over takes minutes, not hours. Go step by step, from the gentlest:

0. **Only fresh orbits or caches**: `pysyzygos cleanup --orbits` (the next search downloads the current orbits) or
   `pysyzygos cleanup --cache` (also the asteroid list and size data); the System tab's buttons do the same.
1. **Run setup again**: `uv run pysyzygos setup` (or `pysyzygos setup`). It checks everything, resumes unfinished
   downloads and builds, and fixes most problems on its own.
2. **Fresh downloads and caches, keep your results**: `uv run pysyzygos cleanup --keep-results --yes`, then
   `uv run pysyzygos setup`. Removes the SPICE kernels, cached orbit and size data (and, for an old-format catalog, its
   bright-star indexes and high-RUWE supplement); keeps your site, settings, results, picks, pre-screens and favorites.
3. **Everything generated, keep your site**: `uv run pysyzygos cleanup --yes`, then `uv run pysyzygos setup`. As 2,
   plus the run outputs (results database, reports, maps, picks, pre-screens, logs).
4. **Like a first install**: `uv run pysyzygos cleanup --all --yes`, then `uv run pysyzygos setup`. As 3, plus your
   settings (`sites.py`, `pysyzygos_config.py`, `csv_exports.py`, the GUI's remembered choices, favorites) and the
   data-folder setting: setup asks for your site again, as on the very first run.

Good to know:
* **Look before you delete**: without `--yes`, `pysyzygos cleanup` only lists what it would delete, with sizes.
* **Close the GUI** (and let running searches or builds finish) before cleaning up.
* **Never deleted**: the Gaia catalogs' star files, `owc_refs/`, `owc_reference.*`, `private-docs/`, `release/`,
  `run.sh`, `.venv` and the program itself.
* **Keep a copy first** of what you want to keep: `favorites/` and `pysyzygos.db` (your results), `sites.py` (your
  sites), and any pre-screens in `prescreen/` (they take an hour or more to build).
* Everything happens in the data folder; `pysyzygos setup --status` shows which one.

## Where your data and settings live

**One data folder holds all your files**, none of them in git:

| what | files |
|---|---|
| your sites and settings | `sites.py`, `pysyzygos_config.py` (created from `src/pysyzygos/templates/pysyzygos_config.py` on first use), `csv_exports.py` (the columns of the CSV buttons; created at the first CSV download) |
| downloaded data | SPICE kernels (`*.bsp`, `*.bpc`, `*.tls`, `*.tpc`, ~120 MB), the star catalog (`gaia_dr3_g16/` 2.4-4.8 GB with its parts; a G 18 build roughly 4x), `data/ObsCodes.html` (MPC observatory list) |
| your results | `pysyzygos.db` (the results database: every search run and its events, kept per "results list", and the favorites), `hits_log.csv` (+ `.runs.jsonl`: the current results list, exported from the database after each search), `hits_report.html`, `maps/` (KML, previews, globe plots), `favorites/` (map and preview copies of the favorites), `picks/` (saved picks), `targets.py`, `pick_events.csv` |

**Which folder is the data folder** (first match wins; `pysyzygos setup --status`, the GUI's About box and its
start-up line show the one in use and why):

1. `PYSYZYGOS_HOME=<folder>`: for a single run (testing, a second setup side by side).
2. The saved setting, written by `pysyzygos setup --home <folder>` or by the first setup of an installed copy.
3. A clone or unpacked ZIP (the folder with `pyproject.toml`): **the PySyzygos folder itself**. This is the usual case
   with `git clone` / ZIP plus uv or pip.
4. Otherwise (an installed copy without a setting): `PySyzygos` in your home folder.

`pysyzygos setup --home <folder>` moves the data folder from now on (also for a clone). Files are not moved: setup
tells you if the old folder holds data of yours; move or link it yourself (big catalog folders can be linked).

**Per system:**

| | Linux | macOS | Windows |
|---|---|---|---|
| default data folder (installed copy) | `~/PySyzygos` | `~/PySyzygos` (`/Users/<you>/PySyzygos`) | `%USERPROFILE%\PySyzygos` (`C:\Users\<you>\PySyzygos`) |
| saved setting (path of the data folder) | `~/.config/pysyzygos/home` (or `$XDG_CONFIG_HOME/pysyzygos/home`) | `~/Library/Application Support/PySyzygos/home` | `%APPDATA%\PySyzygos\home` |
| cache (`cache_path` in `pysyzygos_config.py`): asteroid orbit files, SBDB data | `/dev/shm` (RAM, emptied on reboot) | the system temp folder (`$TMPDIR`, under `/var/folders/...`) | the temp folder (`%TEMP%`) |
| Python environment | `.venv/` in the PySyzygos folder (uv and pip) | same | same |
| uv's own downloads (shared by all uv projects; `uv cache dir`, `uv python dir`) | `~/.cache/uv`, `~/.local/share/uv/python` | same as Linux | `%LOCALAPPDATA%\uv\cache`, `%APPDATA%\uv\python` |

On Windows, choose a data folder that is **not synced to OneDrive** (Documents and Desktop often are): the Gaia
catalog would be uploaded to the cloud. The cache can be set to any folder with `cache_path`; it is refilled when
needed.

**Settings kept in your browser** (per browser, not in the data folder): the GUI's list heights, the favorites'
time display (UT / Local / Site) and similar view choices.

**To remove PySyzygos:** delete the PySyzygos folder (code, `.venv` and, for a clone, your data), the data folder if it
is elsewhere, and the saved setting file above if it exists. The cache empties itself (RAM or temp folder); uv's
downloads can be cleared with `uv cache clean`.

## Site Configuration and Run Setup

All settings live in `pysyzygos_config.py` (a Python file: edit it, keep the names). The search, the pick tool and the
report read it from the project folder.

**Observing sites** are kept apart from the settings, in `sites.py` (yours, not in git). `pysyzygos/setup.py` creates it
on the first run (see step 4), or copy `src/pysyzygos/templates/sites_example.py` to `sites.py` yourself; without `sites.py` the example site
(New York City Hall) is used:

```python
# sites.py
sites = {
    "home":  dict(lat=51.4769, lon=-0.0005, ele=46, name="Home",             # example: Royal Observatory Greenwich
                  aperture_cm=25, min_alt=20),
    "field": dict(lat=51.7600, lon=-1.2600, ele=60, name="Dark-sky field",
                  aperture_cm=35, min_alt=10, max_sun_alt=-12, reach_km=50, mag_adjust=0.5),
}
default_site = "home"
```

`lat`, `lon` (geodetic degrees, longitude east-positive, west is negative) and `ele` (metres above mean sea level) are required. Each site
can also describe its view and its equipment; keys it leaves out take the defaults from `pysyzygos_config.py`:

| Key | Default | Meaning |
|---|---|---|
| `min_alt` | 10 | lowest usable star altitude, deg (trees, houses, haze) |
| `ele_ref`, `geoid_m` | `"msl"`, filled in | `ele` is above mean sea level (maps, Open-Meteo, most GPS displays); the computation needs the height above the WGS84 ellipsoid and adds `geoid_m`, the geoid's height there (EGM96, -107 to +85 m), which the GUI fills in when a site is saved and `pysyzygos setup --geoid` for all sites. `ele_ref="ellipsoid"` for a height already above the ellipsoid (MPC observatory codes, GPS set to ellipsoid height): `geoid_m` 0. A site h metres off in height moves the path by h / tan(star altitude) relative to it |
| `max_sun_alt` | 0 | the Sun must be below this, deg. Events with the Sun above -12 deg (twilight) are marked next to the star magnitude, e.g. "☼ −8°": only bright stars are seen then. Set -12 or lower to leave twilight out (faint stars, small telescopes) |
| `reach_km` | `max_shadow_dist` | how far you can travel from this site, km; measured across the shadow path in the plane facing the star, so on the ground it covers more for low stars (about reach / sin(altitude): 200 km covers up to ~690 km at 20°); no event is lost, check the shown (ground) distance before driving |
| `reach_sigma` | 1 | where the reach counts from: the path's n-sigma limit (n = 0..3; 0 = the shadow's edge, as before 1.5.4). An event is kept if the site is within r + n σ + reach of the center line, for every target (σ across the track; outside the main belt each asteroid's own σ from the σ table, `pysyzygos sigmas build` or the System tab, so nothing there is cut; the main belt: a fixed 200 mas, ABOUT 2.7.1). The path's uncertainty is often larger than the shadow and the reach: a Horizons sample of numbered asteroids (2026-11-15) gave 3 σ > 50 km for ~90 % of the main-belt asteroids below 50 km (median 241 km), for all NEOs and Trojans sampled, and thousands of km for TNOs ((612533) 2002 XV93 on 2026-11-11: shadow 406 km, 1 σ 3,038 km). The results keep the distance from the center line; the shadow column marks such events "in 1σ" |
| `aperture_cm` | 25 | telescope aperture, cm |
| `frames` | 4 | detection frames: video frames the event must cover |
| `mag_adjust` | 0 | OWC's MagAdjust: + for better conditions (dark sky, sensitive camera), - for worse |
| `extinction` | `atm_extinction` (0, off) | atmospheric extinction, mag per airmass (~0.2): recorded per event by the search (`extinction_mag`, `mag_margin`, the "frames" filter); not used by the pick or to leave events out |
| `min_dur_s` | 0.4 | shortest event, s: applied by the search to the nominal central duration; the pick and the pre-screens keep any short dip (since 1.5.1) |
| `max_exp_s` | 0.64 | longest usable exposure, s; sets the faintest star searched |
| `mag_limit` | from the above | faintest star searched (Gaia G), if you want to set it directly |
| `focal_mm` | 100 x `aperture_cm` (f/10) | focal length, mm: with `sensor_mm` gives the camera field of the event preview |
| `sensor_mm` | (5.6, 3.2) | camera sensor width and height, mm |

**The star limit: where it comes from.** The faintest star searched (Gaia G) is, first match wins:

1. the run's own limit: in the GUI the "Star G limit" field of Pick, Search and Planets & Moons (filled from the site,
   your override kept until ↺; every GUI run passes it), on the command line `pysyzygos pick --cam-limit G` or
   `pysyzygos run search '{"MAG_MIN": G}'`;
2. else the site's `mag_limit`, else the OWC criterion from its aperture, frames and longest exposure, at most
   `gaia_local_gmax` (`MAG_MIN` in `pysyzygos_config.py`: plain `pysyzygos search` / `pysyzygos pick`).

Either way at most the catalog's own limit (16 for the ready-made one). Path verification, the archive check at the
observers' sites and the OWC check set their own limit from the event's star.

```bash
pysyzygos search                                        # the site's limit, at most gaia_local_gmax
pysyzygos run search '{"MAG_MIN": 15.5}'                # this run: G <= 15.5
pysyzygos pick --cam-limit 15.5                         # the pick's limit for this run
PYSYZYGOS_CATALOG=gaia_dr3_g18_v2 pysyzygos run search '{"MAG_MIN": 17.5}'   # a deeper catalog, for one run
```

Events are judged with OWC's General Observability Criterion: an event is kept if

    StarMag < 5 log10(aperture_cm) + 2.5 log10(MaxDuration / frames) + 8.5 + mag_adjust

(the search records the extinction loss at the star's altitude, if enabled, in `extinction_mag` and `mag_margin`,
without filtering on it; the pick uses no extinction). The faintest star searched is the one that passes at the
longest usable exposure, `MaxDuration / frames = max_exp_s`: G 15.0 at 25 cm, G 16.5 at 50 cm.

`default_site` is used unless the environment variable `PYSYZYGOS_SITE` names another one, so one site can be run
without editing anything, or several in a batch:

```bash
PYSYZYGOS_SITE=field pysyzygos search
for s in home field; do PYSYZYGOS_SITE=$s pysyzygos pick -o pick_$s.csv --targets-file ""; done
```

**Search window and targets**

| Setting | Example | Meaning |
|---|---|---|
| `ct, days, spn` | `"2026-10-01T00:00:00", 20, 3600` | search start (UTC) and number of days; `spn` (window length, s) is used only by the old `"windows"` mode |
| `targets` | `["218001", "305580"]` | asteroid numbers as strings. Taken from `targets.py` when it exists (written by `pysyzygos/pick.py`), else the list in the `except ImportError:` branch |
| `targets_source`, `picks_dir` | `"auto"`, `"picks"` | `"auto"`: use the saved pick of the site covering the search window if there is one, else `targets`; `"list"`: always `targets` |
| `max_shadow_dist` | `20` | km you can travel: an event is logged if the shadow edge passes within this of your site (0 = only from home); a site's `reach_km` overrides it |
| `search_mode` | `"corridor"` | `"corridor"` (default, fast, needs the local Gaia catalog) or `"windows"` (old per-hour archive queries) |
| `write_globes`, `globe_style`, `globe_page` | `True`, `"color"`, `"A4"` | whole-Earth view (globe) per event (`maps/<event>_globe.svg`, needs `write_maps`): `"color"` (sea, land, night side) or `"lines"` (black on white); `"A4"`: on an A4 page with two geometry panels below (true scale in AU; the light paths with their sideways offsets in mas: where the target stands on the star's bent ray and how far that moves the shadow; the Sun, and Jupiter or Saturn when they deflect the light, marked with their true distance), `"square"`: the view alone |
| `companion_radius_arcsec`, `gaia_online_check` | `4.0`, `True` | close and double stars: neighbours within this radius blend into the star image, so the drop is recomputed with their light (marked with a warning sign in the report); the online check asks the Gaia archive once per run for Gaia's double-star hints and neighbours the local catalog leaves out (GUI Search tab switch; skipped when offline). ABOUT.md Part 6 |
| `star_parallax`, `light_deflection` | `True`, `True` | astrometric corrections of the star: seen from the Earth (Gaia parallax), and the light bending by Sun, Jupiter and Saturn (ABOUT.md Part 6). Off reproduces the results before 0.10.0 |
| `min_mag_drop` | `0.1` | events with a smaller magnitude drop are not logged; also caps the star magnitude searched per asteroid |
| `corridor_step_s` | `600` | path step of the corridor candidate scan, s |
| `gaia_local_dir`, `gaia_local_gmax` | `"gaia_dr3_g16"`, `16.0` | local Gaia catalog folder, and the limit of a new build (also caps `MAG_MIN` for runs that give no limit of their own); the environment variable `PYSYZYGOS_CATALOG=<folder>` chooses another catalog for one run |

**Observer**

| Setting | Example | Meaning |
|---|---|---|
| `LAT`, `LON`, `ELE` | from the site | the chosen site (see "Observing sites" above); `site_name` holds its name |
| `MIN_STAR_ALT`, `MAX_SUN_ALT` | from the site | the site's `min_alt` and `max_sun_alt` |
| `MAG_MIN` | from the site | faintest star (Gaia G) searched: the site's `mag_limit`, else from its aperture; at most `gaia_local_gmax`. Only the default: a run's own limit wins (the GUI always gives one; see "The star limit: where it comes from") |
| `pick_aperture_cm`, `pick_frames`, `pick_mag_adjust`, `pick_extinction`, `pick_min_dur_s` | from the site | the site's equipment (used by the pick tool) |
| `ALT_MARGIN` | `3.0` | the early visibility gate is this much looser than the final test, so it never rejects a real event |
| `atm_extinction` | `0.0` | atmospheric extinction for low altitudes, mag per airmass (0 = off, ~0.2 typical, ~0.3 hazy); a star at altitude h counts as fainter by `atm_extinction * (airmass - 1)`; a site's `extinction` overrides it |

**Pick tool** (`pysyzygos/pick.py`, see below)

| Setting | Example | Meaning |
|---|---|---|
| `pick_hmax` | `17.0` | asteroids with H below this (`--all` ignores it) |
| (equipment) | from the site | aperture, frames, MagAdjust, extinction and limits come from the chosen site |

**Output and caches**

| Setting | Example | Meaning |
|---|---|---|
| `hits_output_cvs_file` | `'hits_log.csv'` | results are appended here |
| `write_maps`, `map_dir` | `True`, `"maps"` | write a KML ground track for every logged event |
| `write_previews` | `True` | write an event preview (SVG) for every hit next to its KML |
| `preview_mag_limit`, `preview_field_factor` | `16.0`, `3.0` | faintest star drawn; preview field = this x the camera field (at least 10′) |
| `preview_zoom`, `preview_zoom_arcsec`, `preview_seeing_arcsec` | `True`, `None`, `2.0` | the preview's magnifier on the target star (top right): on/off; its field (None: 3 x the nearest neighbour's distance, 10-50″, 30″ without one); the seeing drawn as each star's halo |
| `default_sigma3_km` | `10.0` | path uncertainty used when JPL Horizons has none |
| `cache_path` | `/dev/shm` or the temp folder | asteroid orbit files and SBDB downloads (RAM on Linux, emptied on reboot) |
| `sbdb_max_age_days` | `30` | asteroid size and orbit downloads are refreshed after this many days |
| `earth_pck_max_age` | `7` | the Earth orientation kernel (`earth_latest_high_prec.bpc`) is refreshed after this many days |
| `force_cleanup` | `False` | `True` deletes and re-downloads the SPICE kernels at start-up |

**Earth orientation coverage.** `earth_latest_high_prec.bpc` holds measured Earth orientation up to its "last datum"
(about the day NAIF made the file) and a prediction for about three months after that. At start-up `pysyzygos/search.py`
checks the file's age (refreshed after `earth_pck_max_age` days) and prints both dates, e.g.
`Earth PCK of 2026-09-29T17:07:04: measured to 2026-09-29, predicted to 2026-12-26`. The report header repeats them
and says whether the search window uses measured or predicted values. The prediction is accurate to a few
milliseconds of Earth rotation, about a metre on the ground. A search window that ends after the file's coverage
stops at start-up: shorten it, or delete the file and rerun to fetch a newer one.

Results are appended to `hits_log.csv` (a rerun appends again; the report drops duplicates). Each hit also records
`calc_s` (its calculation time), `airmass`, `extinction_mag` and `mag_margin` (magnitudes below OWC's observability
limit, after extinction). At the end of a run `pysyzygos/search.py` prints a summary (total time, start-up, asteroid data
loading, search, maps, time per asteroid and per exact solve, counts) and appends it, with the site, equipment and
limits, as one line to `hits_log.runs.jsonl`; the report shows the latest one in its header.


## Star catalog (required)

The corridor search (the default) needs the Gaia stars along each asteroid's path. The Gaia archive took many minutes
per asteroid for that, or hung, so the stars come from a local, magnitude-limited catalog that you download
ready-made from Zenodo ([doi:10.5281/zenodo.23113337](https://doi.org/10.5281/zenodo.23113337), G <= 16, and
G <= 18.7 for large apertures: 476 M stars, 21 GB download, 35 GB on disk) or build once from ESA's files (any limit).

```
pysyzygos setup                                   # does all of it (kernels, catalog)
pysyzygos catalog fetch --dir gaia_dr3_g16        # the ready-made G <= 16 (core + --groups, default quality)
pysyzygos catalog fetch --dir gaia_dr3_g18_7 --gmax 18.7 --groups quality,extras,xref   # the ready-made G <= 18.7
pysyzygos catalog build --dir gaia_dr3_g18 --gmax 18 --workers 6 --xref   # a build from ESA's files, any limit
pysyzygos catalog add quality                     # optional parts, any time (Zenodo catalog)
pysyzygos catalog remove extras
pysyzygos catalog status
```

**Another limit from the GUI:** System tab, Star catalog, **Build a catalog with another limit**: G limit, folder
(a free one is proposed), downloads at once, star names. The build runs as a process of its own (searches and picks
can run meanwhile; it goes on when the GUI restarts) with its progress on the page (files done, rate, time left;
**Log**, **Stop**; a stopped build resumes). Output in `logs/catalog_build_<folder>.log`. Then choose the catalog in
the header.

**Ready-made catalogs.** The System tab lists the catalogs published on Zenodo (and the mirror) with the size of
each part; **Check online** asks the newest Zenodo version and the mirrors (it also finds limits published after
your version), and **Download** installs one with the parts you choose, in the background like a build (progress,
Stop, Retry resumes a stopped download).

The last two steps need other services: the proper motions of the 2-parameter stars come from CDS XMatch
(Strasbourg; when it does not answer, the build matches the UCAC5 and UCAC4 zone files itself, 5.5 GB streamed from
CDS or its mirror at CfA, the same rules as the cross-match), the star names from the UCAC4 zone files (CDS, else its mirror at CfA) and ESA's Gaia archive. Each runs
on its own, and the page lists every step as done or pending. If a service is down (CDS was unreachable for a day in
November 2026), the stars are complete and usable already; **Retry the missing steps** (or the same `catalog build`
command) later does only what is pending.

**What is in it.** All Gaia DR3 stars to the limit (G <= 16: 78.0 M stars, built in 1 h 49 min from 753 GB of ESA
files), in one sort order (sky cells of 0.25 degrees, by G within a cell), so a search strip, a pick over all
asteroids, a pre-screen and a preview all read only the stars they need, without a separate index. Positions are
stored to 0.0002 mas, parallaxes and proper motions as Gaia gives them (compared with the earlier format: the same
stars, positions within 0.0001 mas, the same events to 1 ms). The parts:

* **core** (31 bytes per star, 2.4 GB for G <= 16): source id, position, parallax, proper motion, G and flags: the
  kind of astrometry (below), duplicated source, non-single star. Enough to find and compute every event.
* **quality** (20 bytes, 1.6 GB): RUWE, the errors and correlations of position, parallax and proper motion, Gaia's
  non-single-star code and multi-peak fraction. With it the search gives each event the star's error ellipse and
  Gaia's double-star hints at once, also without network, and asks the Gaia archive only about neighbours fainter
  than the catalog (stars at least 5 mag brighter than the catalog limit are not asked at all).
* **extras** (10 bytes, 0.8 GB): BP and RP magnitudes (the stars' colors in the previews), radial velocity (used for
  Gaia DR4 catalogs), Teff.
* **xref** (12 bytes): the star's UCAC4, Tycho-2 and Hipparcos numbers, so results and favorites name a star as
  Occult and OccultWatcher do ("UCAC4 573-029535"), with the Gaia DR3 number and the others in the hover text.
  Built here when no ready-made archive is available: `pysyzygos catalog xref` (UCAC4's 900 zone files, ~9 GB,
  streamed from CDS and matched to our stars at J2000; TYC and HIP from Gaia DR3's cross-match tables).

Parts are switched in the GUI's **System** tab (checkboxes) or with `pysyzygos catalog add|remove`. A part belongs to
its build (checked by a build id): a ready-made catalog gets its parts from Zenodo; a catalog you built gets them only
from its own build (which writes all the parts you chose).

**High-RUWE and 2-parameter stars.** About 1 star in 10 (1 in 5 brighter than G 12) has no good single-star
astrometry: Gaia RUWE >= 1.4 (often unresolved doubles: 7.4 M stars to G 16) or only a position (2-parameter, no
parallax or proper motion: 0.57 M). OWC predicts events on them, so they are in the catalog, flagged: for example
(86288) 1999 UC45 on 2026-09-30 05:28 UT, a G 11.7 star with RUWE 1.65, observed from three California sites. For the
2-parameter stars the build looks up proper motions in UCAC5 and UCAC4 through the CDS cross-match service, as
OWC/Occult take them from other catalogs: 294 k from UCAC5, 171 k from UCAC4, 108 k stay without ("NO proper
motion"). The `xref` part adds a third estimate, from UCAC4's measured position (around 1998) to Gaia's (2016), and
each star keeps whichever of them has the smallest error (sources, errors and the choice: ABOUT.md
[2.4.1](ABOUT.md#241-proper-motions-sources-and-the-choice-per-star)). The matching is strict, so a close neighbour cannot be taken by mistake: UCAC5's position (Gaia DR1, 2015)
must lie within 0.2" of Gaia DR3's and G within 0.5 mag (UCAC4: 0.5" and 1 mag; for (4089) Galbraith's star, a double,
the companion 2.9" away is rejected). Every event on such a star is flagged **⚑ RUWE 1.65** or **⚑ 2-param** in the
results, report, favorites and CSV, and the star's position uncertainty is added to the path's sigma lines and chance;
where it is larger than the asteroid, the report shows a red **⚠ star ±… km**: such an event may well not happen at
your site, compare with other predictions before observing. Switch: GUI header **+ high-RUWE stars**, config
`gaia_supplement`. Pre-screens remember whether they were built with them; a pick with them only uses one that was.

**Several catalogs** can sit side by side (e.g. the ready-made `gaia_dr3_g16` and a `gaia_dr3_g18` you built). Choose
one per run with `PYSYZYGOS_CATALOG=gaia_dr3_g18 pysyzygos search` (the pick follows it too), or in the GUI header;
`pysyzygos setup --status` lists the catalogs it finds. Stars fainter than the catalog's own limit are not searched,
whatever `MAG_MIN` says (the search says so and uses the catalog's limit). A half-built catalog is not listed; rerun the
same command, it resumes. A build running in the background (System tab) shows its progress in the GUI, or with
`pysyzygos catalog status --dir gaia_dr3_g18_v2` (files done of 3386).

**Catalog versions.** The System tab and the header's catalog list show each catalog's data version: **v2.1**
(the current one, from PySyzygos 1.3.2: better proper motions for the 2-parameter stars, ABOUT.md 2.4.1, and the
star-name part xref), **v2.0** (as published with 1.3.0), or "old format". When a newer version is published, the
System tab says so and offers **Update to 2.1** (`pysyzygos setup --update-catalog`, add `--delete-old`): only the
parts that changed are downloaded (core, quality and xref, about 3.3 GB), unchanged ones are copied, next to the
installed catalog, which is then swapped. `pysyzygos setup --status` shows the version too.

**Catalogs of the old format** (PySyzygos before 1.3.0: per-file `.npy` stars, a separate high-RUWE supplement and a
bright-star index for the pick) keep working, marked "old format" in the GUI. To change to the new one, run
`pysyzygos setup --upgrade-catalog` (add `--delete-old` to remove the old one when done), or the System tab's
**Upgrade the catalog** (choose the parts; "delete the old catalog when the new one is in place" is on by default; a
dialog first shows where the catalog comes from, how long it takes and the disk space). It installs the new catalog
next to the old one (`gaia_dr3_g16.new`), swaps it in when complete, and deletes the old one (or keeps it as
`gaia_dr3_g16.old`: the System tab has a Delete button for it, and `pysyzygos cleanup` lists it). For G 16 that is the Zenodo
download; another limit is rebuilt from ESA's files.

**Other catalog sources.** The search does not care where a catalog comes from: any folder with the files described at
the top of `pysyzygos/starcat.py` (catalog.json, offsets, core, fast movers, optional parts) is found and can be
selected. A converter for another source only has to write that layout (the Gaia DR4 build below is one).

**The brightest stars.** Gaia lacks Aldebaran, Antares, Regulus, Pollux and others, and measures some bright stars
poorly; PySyzygos adds them from Hipparcos and USNO (`brightstars.py`, shipped; config `bright_stars`), marked
"Hipparcos/USNO" with their size where they are disks (Betelgeuse 43 mas). The search and full picks use them; a
pick with a pre-screen built before them (2026-12-09) adds them in a second pass, **Bright-star pass** in the Pick tab
(on by default; `--no-bright-pass` or config `pick_bright_pass = False` skips it: about 2 minutes for 20 days, rare
events). Pre-screens built since include them, so the pass never runs there; the shared one on the mirror does.

### Gaia DR4 catalogs (experimental)

> **Experimental.** Gaia DR4 was released on 2026-12-02. PySyzygos can build and use a DR4 catalog next to the DR3
> ones; compare its events with a DR3 catalog's before relying on them.

**Download it ready-made** (G 16, from the project's mirror, about 3.9 GB with all parts): System tab, Star catalog,
**Check online** under "Ready-made catalogs": the Gaia DR4 line shows the parts and sizes; choose the parts and
**Download** (it runs in the background like a build). Or `pysyzygos catalog fetch --release dr4 --dir gaia_dr4_g16
--groups quality,xref`. Each archive is checked against the mirror's list and its SHA-256 before it is unpacked.

Or build one yourself in the System tab (**Build a catalog with another limit**, Release **Gaia DR4 (experimental)**, folder
`gaia_dr4_g16`, ...) or with `pysyzygos catalog build --release dr4 --dir gaia_dr4_g16 --gmax 16`; it needs pyarrow
(`pip install pyarrow`, or the extra: `uv sync --extra dr4` / `pip install -e .[dr4]`). Then choose it in the
header's catalog selector ("DR4 experimental"). What is different:

- **ESA's files are Parquet.** Only the columns we keep are fetched (range requests): about 31 % of 581 GB for the
  whole sky, about half an hour at 100 files per minute. G 16 costs the same download as G 14 (every file holds
  every magnitude). `--max-files N` builds a part of the sky for tests.
- **Reference epoch J2017.5** (DR3: J2016.0). Every catalog records its release and epoch, and every propagation
  (pick, pre-screens, search, previews, checks) starts from the epoch of the catalog in use.
- **New source ids.** A DR4 id is not the DR3 id of the same star (they are often equal, but not always). Event
  records keep the release (`star_release`); reports name such stars "Gaia DR4 <id>".
- **ESA's known issue** (about 3.5 million binary-star sources without proper motion and parallax in DR4's main
  table) is fixed during the build from DR4's non-single-star tables.
- **Binary-star solutions count as normal stars** (flagged): DR4 gives no RUWE for them; stars ESA marks
  `unreliable_astrometry` count as high-RUWE stars.
- **Binary-star motion** (7.6 % of a G 16 catalog): DR4 gives these stars' barycentric motion and the orbit or
  acceleration separately. Astrometric orbits are applied (the light center's offset at the event, while the period is
  known well enough for the date); accelerations are not extrapolated (tested: it makes predictions worse,
  VERIFICATION.md 10) but widen the star's position uncertainty. Built with the catalog, or for an existing one:
  `pysyzygos catalog nss --dir gaia_dr4_g16` (about 1 GB fetched from ESA, a few minutes; needs the package pyarrow:
  `uv sync --extra dr4` in a clone, `pip install "pysyzygos[dr4]"` for a release install); without it a search
  notes it in the Warnings line.
- **High-RUWE stars' uncertainty** comes from DR4's own position and proper-motion errors, scaled by the square root
  of the RUWE, at most 1 arcsecond (DR3 stars: the old rule, also at most 1 arcsecond).
- **Duplicate twins, marked "twin?"**: DR4 lists some companions of bright stars twice, a plausible entry and, 0.3-0.5
  arcseconds away, a second one with a RUWE of several hundred and impossible astrometry. An event on such a twin
  (RUWE >= 100, a partner within 1 arcsecond, at most 0.6 mag apart, with a RUWE at least 5 times smaller) is kept,
  since the companion is real, and marked; the hover names the partner. The filter bar can hide or show them.
- **Memory.** The build sizes its workers from the free memory (about 0.4 GB each) and starts no new file while less
  than 2 GB is free.

**What needs Gaia DR3 ids, and what a DR4 catalog does instead.** These parts of PySyzygos look stars up by their
Gaia DR3 source id, or use tables made for DR3:

| Feature | Why it is DR3 | With a DR4 catalog |
|---|---|---|
| Radial velocities (perspective acceleration of fast nearby stars) | the table `data/gaia_dr3_rv_fast.npy` is keyed by DR3 ids | the catalog's own DR4 radial velocities (extras part) are used |
| Bright-star proper-motion correction (G < 13) | calibrated for the (E)DR3 frame (Cantat-Gaudin & Brandt 2021) | off (not assessed for DR4 yet) |
| Gaia archive check after a search (close and double stars) | queries the archive's DR3 tables by DR3 id | skipped; the catalog's quality part has DR4's errors and flags |
| The star's error ellipse added to older favorites | archive query by DR3 id | skipped for DR4 events |
| Star names UCAC4 / Tycho-2 / HIP (part xref) | made from Gaia's DR3 cross-match tables | taken over by id: ESA's DR3-to-DR4 table (`dr3_neighbourhood`, its probable matches, ~16 GB fetched) gives each DR4 star its DR3 id, a DR3 catalog you have gives the names (System tab: tick "star names"; `pysyzygos catalog xref` on a DR4 catalog) |
| Proper motions of 2-parameter stars from UCAC5/UCAC4 | built for DR3's 2-parameter stars | not built (DR4 has far fewer: 847 of 1.57 million at G 14 in a test); the per-event VizieR check still runs |
| "Check our predictions" against the Occult archive | the archive's events name DR3 stars | choose a DR3 catalog for it |
| OWC feeds match | OWC's events carry DR3 ids | matched by time only |
| VizieR link on the star magnitude | VizieR's Gaia table is DR3 | no link for DR4 stars |
| KStars/Stellarium star mark | planetariums know "Gaia DR3 <id>" names | HIP name only |
| Observation reports (IOTA-ES form, Tangra JSON) | their Gaia field is a DR3 id; Tangra JSON has no "Gaia DR4" | the Gaia DR3 field stays empty and the report's check asks for the star: enter its DR3 id or another catalog's number |

Not affected: the pick, pre-screens, the search itself, maps, previews, WDS/VSX lookups (by position) and path checks.

A note on the radial velocity: it is measured from the Doppler shift in Gaia's spectra, not derived from the
distance. What depends on the distance is its effect on the position (perspective acceleration, growing with radial
velocity x parallax x proper motion): up to 75 mas by 2026 for Barnard's star, below 0.02 mas for ordinary stars.

## Pick tool: choose targets

`pysyzygos pick` (the GUI's Pick tab) finds the actual occultation events at your site for all asteroids in a window,
like an OWC/Occult search, and saves the asteroids of the best events as the targets of `pysyzygos search` for that
site and window.

```bash
pysyzygos pick                          # window from pysyzygos_config.py, site and equipment from sites.py, H < 17
pysyzygos pick --start 2026-10-01 --days 14 --top 30
pysyzygos pick --all                    # exhaustive: every numbered asteroid (~900k)
pysyzygos pick --sort date              # ranking: chance (default: highest chance at the site), mag (brightest star), date, margin, drop, duration, alt
pysyzygos pick --prescreen auto         # screen only the asteroids of a fitting pre-screen (see below), else all
pysyzygos pick --groups trojan,neo,tno  # only these asteroid groups (next section)
pysyzygos pick --a-min 3.7 --a-max 4.2  # only a semi-major axis of 3.7-4.2 AU (the Hildas)
```

### Which asteroids: groups, orbit class and a range

The command-line pick screens every numbered asteroid below the H limit by default, ~465,000 at H < 17, nearly all
of them in the main belt; the GUI starts with the main belt unticked (since 1.6.0; your choice is remembered). For campaign targets (Jupiter Trojans for Lucy, TNOs, NEOs, Centaurs) choose the asteroids by their orbit
instead: without the main belt a pick screens ~15,000 asteroids (H < 17) and takes seconds, also with faint stars.

**In the GUI**: Pick tab, box **Which asteroids to screen** (above **Run pick**):

* **Asteroid groups** (ticked = screened), by JPL's orbit class:

  | Group | JPL orbit classes | Numbered asteroids | Command line |
  |---|---|---|---|
  | Main belt | MBA, IMB (with the Hungarias), OMB (with the Hildas) | 870,924 | `main` |
  | Jupiter Trojans | TJN | 10,633 | `trojan` |
  | Mars-crossers | MCA | 9,196 | `marscross` |
  | NEO | APO (Apollo), AMO (Amor), ATE (Aten), IEO (Atira) | 3,874 | `neo` |
  | TNO | TNO | 1,049 | `tno` |
  | Everything else | CEN (Centaurs) and the rest | 234 | `other` |

* **Semi-major axis**: **a from (AU)** / **a to (AU)** (empty: no limit); with **exclude this range** the asteroids
  outside it. A click on a row of the band table fills the range:

  | Band | a (AU) |
  |---|---|
  | Hungarias | 1.78 - 2.0 |
  | Inner / middle / outer main belt | 2.0 - 2.5 / 2.5 - 2.82 / 2.82 - 3.3 |
  | Cybeles | 3.3 - 3.7 |
  | Hildas | 3.7 - 4.2 |
  | Jupiter Trojans | 5.0 - 5.4 |

  The bands are a guide: families are better defined with eccentricity and inclination too. Groups and range
  combine: e.g. Main belt only with a 3.7-4.2 AU gives the Hildas (4,072 at H < 17).
* A line below shows at once how many asteroids the settings screen ("These settings screen 4,073 of 464,740
  asteroids with H < 17"; counted in the stored asteroid list, before a pre-screen and the site and star test; after
  the first pick, which downloads that list).
* The GUI remembers the choice. **Build pre-screen** uses it too (see "Only some asteroids" under Pre-screens).

**Command line**: `pysyzygos pick --groups trojan,neo,tno` (comma-separated keys from the table, or `all`),
`--a-min 3.7 --a-max 4.2`, `--a-exclude` (outside the range); the same options for `pysyzygos prescreen build`.

**Tips**: most NEOs are smaller than H 17: raise **H below** (`--hmax`) or use **all** H (`--all`) for them. Small,
distant targets need faint stars: raise the **Star G limit** up to the catalog's (G 18 for campaign events; RECON
campaign: about half of its Trojan events have stars fainter than G 16).

**Where the class shows up**:

* Pick: each event in the pick's CSV file (`pick_events.csv`, and the saved copy `picks/<site>__<start>_<days>d.csv`)
  carries `class` (JPL code), `pha` (potentially hazardous), `sats` (known satellites) and `a_au`; for the Pick tab's
  **CSV** button add them in `csv_exports.py` in the data folder, e.g. `("Class", "raw:class")`; the saved pick (`targets.py`, `picks/`) names its groups and range in its
  header, and the Search tab's line about the pick names them too.
* Search results and favorites: hover over the asteroid's name for its orbit class, e.g. "Jupiter Trojan (TJN)"
  (record fields `ast_class`, `ast_class_name`; for events found from version 1.4.1 on). In Results, **SQL filter
  (advanced)** has the column `class`: e.g. `class IN ('TJN', 'TNO')` or `class <> 'MBA'`.

### Three ways to choose the asteroids

Most of the work of a pick is site-independent: which of the ~465k asteroids pass close enough to a star for its
shadow to touch the Earth at all. A **pre-screen** does that part once for a window and stores the result, so later
picks only compute the few asteroids that can matter at their site.

| | Full pick ("all") | Region pre-screen | Whole-Earth pre-screen |
|---|---|---|---|
| Build once | nothing | `prescreen build --around-site/--around-sites/--region` | `prescreen build --global` |
| Build time (4 workers) | - | about the same as whole Earth | ~14 min for 4 days, ~1-2 h for a month |
| File | - | a few MB (SQLite `.db`) | ~130 MB for 4 days, ~1 GB per month at G 16 (`.global.npy` + index) |
| Serves | any site, any time | sites inside its region, its window | any site, its window; regions can be cut from it |
| A pick takes | minutes (465k asteroids: ~5 min for 8 days) | ~10 s (20 days) | seconds (a site test on the stored paths, then a few hundred asteroids) |
| Same events as the full pick | yes | yes | yes (checked: 4 days, 12 of 12 events identical, 14 s against 210 s) |

**Suggested workflow:** build a whole-Earth pre-screen for the coming week or month (overnight, or in the GUI's
Pre-screens panel), then pick with **Asteroids: auto** (the GUI default, `--prescreen auto`): every pick at any of
your sites inside that window takes seconds. Outside any pre-screen's window, or with limits looser than it was built
for, auto simply screens all asteroids. Rebuild after a few weeks: the orbits are those of the build day (the search
uses the current JPL Horizons orbit for the final prediction anyway).

### How the pick works

* Asteroids: one bulk download from JPL's Small-Body Database (numbered, H < `pick_hmax`, full-precision orbital
  elements), cached as `PySyzygos_sbdb_cache.json` in `cache_path` and refreshed after `sbdb_max_age_days`.
* Orbits are integrated with the planets' gravity for the whole window (agrees with JPL Horizons to about 0.01").
* The stars are the actual Gaia stars along each path, from the local star catalog (sorted by sky cell and G, so only
  the stars bright enough for the camera are read). Only times when the asteroid is up and the Sun is down are searched.
* Each event is solved for your site and kept if the shadow passes within the asteroid radius + your reach
  (the site's `reach_km`, else `max_shadow_dist`), the reach counted from the path's n-sigma limit (`reach_sigma`,
  default 1: radius + 1 σ + reach).
* Detection follows OWC's General Observability Criterion with the site's equipment (see "Observing sites"):
  `StarMag < 5 log10(aperture_cm) + 2.5 log10(MaxDuration / frames) + 8.5 + mag_adjust` (no extinction in the pick;
  the search records it per event), plus the hard limit `min_mag_drop` (since 1.5.1 no minimum duration in the pick: any short dip is kept; the search then applies the site's `min_dur_s`). Bright stars therefore allow short
  events (a G 5.6 star with a 0.25 s event counts), faint stars need long ones. For asteroids whose size is only
  estimated from H, the duration uses the upper size bound, so they are not dismissed too early.

Speed: 465k asteroids (H < 17) over 8 days in about 5 minutes with 4 worker processes (`--workers`), or seconds with
a pre-screen. Each worker uses one NumPy math thread (more only competed for the CPU).

Memory: per worker about 0.5 GB plus ~55-60 MB per day of the window, so workers x (0.5 GB + 55 MB x days) should
stay well below your free memory (4 workers x 20 days: ~8 GB). The H limit costs time, not memory; the star limit
mainly adds shared, memory-mapped index pages (1.3 GB for G <= 15, ~3.7 GB for G <= 16). For long windows use fewer
workers or split the window. Details: ABOUT.md, section 3.5.

Output:

* a ranked table of the events, and `pick_events.csv` with all of them (time, star, magnitude, drop, duration,
  `mag_margin` = magnitudes below the observability limit, distance from the centre line, altitudes, size)
* `targets.py`: the asteroids of the best `--top` events, best first, importable; each line shows its event; the
  header notes which asteroids were screened (all, or how many from which pre-screen)
* their size data goes to the shared size cache, so the following `pysyzygos/search.py` run needs no SBDB lookups for them
* a saved copy per site and window in `picks/` (`<site>__<start>_<days>d.py` + `.csv`; `--picks-dir`, config
  `picks_dir`; private, in `.gitignore`). A new pick of the same site and window replaces it.

### Pre-screens

```bash
pysyzygos prescreen build --start 2026-11-01 --days 30 --global                 # whole Earth: any site, any region
pysyzygos prescreen build --start 2026-11-01 --days 30 --global --reach 500     # main-belt events out to 500 km beyond the Earth's edge (default 200)
pysyzygos prescreen build --start 2026-11-01 --days 30 --around-sites 300     # one box around all sites of sites.py
pysyzygos prescreen build --start 2026-11-01 --days 30 --around-site 500      # a box 500 km around your site
pysyzygos prescreen build --start 2026-11-01 --days 30 --region europe        # a named region, or lat_min,lat_max,lon_min,lon_max
pysyzygos prescreen build --start 2026-11-01 --days 30 --around-site 500 --reach-sigma 2   # a region for picks up to n = 2 (default 3)
pysyzygos sigmas build                                                        # the σ table first: builds and picks read it
pysyzygos prescreen build --start 2026-11-01 --days 30 --global --groups trojan,neo,tno   # only these groups (small, fast)
pysyzygos prescreen list                                                      # the built ones (window, region, size, age)
pysyzygos pick --start 2026-11-03 --days 7 --prescreen auto                   # the newest fitting one, else all
pysyzygos pick --start 2026-11-03 --days 7 --prescreen prescreen/<name>.db    # this one (refused if it does not fit)
```

**In the GUI** (Pick tab): **Asteroids** = *auto* (default: the newest pre-screen that fits the site, window and
limits, else all asteroids), *all* (any place and time, slower, no pre-screen needed) or one fitting pre-screen by
name; the line next to "Run pick" says which. The **Pre-screens** panel builds one (start, days, region: around this
site, around all your sites, or the whole Earth (any site); box size in km; *Start over* discards a stopped build
instead of resuming it) and lists the built ones: window, region, the sites inside it, limits, asteroids and events,
age (older than 30 days: rebuild), and whether it fits the current pick or why not.

**When a pre-screen fits a pick.** It must cover the pick's window and site and have been built with limits at least
as loose as the pick's: star limit, reach (regional pre-screens only), minimum drop, Sun and star altitude limits, H
limit; and a pre-screen of some asteroids only (below) must hold all of the pick's. The build's defaults are loose (star limit G 16 or the site's, reach 200 km, Sun below 0, star above 0), so it
fits nearly every pick. A whole-Earth pre-screen fits any reach: inside the Earth's disk it holds every event, and its
200 km is only how far beyond the Earth's edge and the day/night line it looks (grazes, edge cases). The
pick checks this and refuses one that does not fit (auto then screens all asteroids). It then screens only the
pre-screen's asteroids with an event in its window and a star within its own star limit: built to G 16, a 500 km
region keeps about 1 asteroid in 6; a pick to G 13.2 then screens about 1 in 40, and a whole-Earth site test
typically a few hundred asteroids.

**Only some asteroids (`--groups`, `--a-min`, `--a-max`, `--a-exclude`).** A pre-screen build takes the same
asteroid filter as the pick (the Pick tab's "Which asteroids to screen": groups and a range, see [Which asteroids:
groups, orbit class and a range](#which-asteroids-groups-orbit-class-and-a-range)): built for, e.g.,
Jupiter Trojans, NEOs and TNOs it holds ~12,000 instead of ~465,000 asteroids (H < 17), a whole-Earth day in ~15 s
instead of minutes, and a much smaller file (`global-trojan-neo-tno__...`). A pick uses it only when its own
selection lies inside (NEO and TNO only: yes; all groups: no, it would miss the main belt's events; then *auto*
takes another or screens all).

**Whole Earth (`--global`).** Finding which stars' shadows touch the Earth at all is the expensive part of a build;
testing a region is cheap. So a whole-Earth build costs about the same as a region build, and instead of testing a
region it stores, per event, the shadow's motion across the fundamental plane (the plane through the Earth's centre
facing the star): the star direction and a quadratic in time fitted to the integrated orbit (its misfit is stored too:
at most 0.3 km in tests). That is the classical idea of Besselian elements (eclipse and occultation geometry), ~80 bytes per event, sorted by time in
`prescreen/<name>.global.npy` (+ `.json`, and an index `.idx.npy`). About 29 events per asteroid per 20 days at G 16,
roughly 1 GB per month for all 465k asteroids; a brighter `--cam-limit` makes it much smaller (~1/13 at G 13.2).
From one such file:

```bash
pysyzygos pick --prescreen auto                                     # any site: tests the stored paths in seconds
pysyzygos prescreen query prescreen/<name>.global.npy              # how many asteroids for the configured site
pysyzygos prescreen extract prescreen/<name>.global.npy --region usa --cam-limit 14   # a region file (to share)
pysyzygos prescreen index prescreen/<name>.global.npy              # (re)build its index (done after every build)
```

The site test puts the site into each event's plane (Earth rotation from SPICE) and keeps the event if the shadow
passes within radius + reach of it while the star is up and the Sun down there. The **index** holds per event the
latitude/longitude box of its track and the star's altitude range along it, so a site or region query tests only the
events that can reach it (about 1 in 5). `extract` cuts a region pre-screen (the same `.db` as a region build), e.g.
a continent with a brighter star limit to share.

**Shared world pre-screens.** A whole-Earth build takes hours, so finished ones are shared on the catalog mirror
(folder `world-prescreens/`): download one instead of building it, in the Pick tab (**Pre-screens → Download shared**) or:

```bash
pysyzygos prescreen remote                 # what the mirror offers (window, limits, size, build date)
pysyzygos prescreen fetch                  # the latest one, into prescreen/ (resumable, SHA-256 checked)
pysyzygos prescreen fetch global__2026-10-01_40d_G16
pysyzygos prescreen fetch --start 2026-12-01 --days 30 --gmax 15 --hmax 17   # a sliced one: only what you need
```

*Slices: download only what your picks use.* A 70-day whole-Earth pre-screen is ~9 GB (7 GB packed), mostly faint
stars (G 15-16: ~58 % of the events) and small asteroids (H 17 and above: about half). Newer ones are therefore also
published in slices, disjoint parts by star magnitude (G up to 13, 13-14, 14-15, 15-16) and asteroid H (below 17,
17 and above), each sorted by time. `prescreen fetch` with `--start/--days/--gmax/--hmax` downloads only the slices up
to your limits and only the days of your window (byte ranges of the files, checked block by block with SHA-256,
resumable), and merges them into one ordinary local pre-screen (`global__<start>_<days>d_G<gmax>[_H<hmax>]`), which
the pick's "auto" uses as before for picks inside that window and those limits. Example (measured on a 40-day file):
20 days at G <= 15 is 0.62 GB of the 2.3 GB; for a 70-day build at G <= 15 and H below 17, a 30-day window is about
0.7 GB instead of 7 GB. `prescreen remote` lists the slices and their sizes; `--archive` takes the packed whole file.

*Keep a big pre-screen in slices locally.* A whole-Earth file you have (built or downloaded whole) can be kept in
slices too: `pysyzygos prescreen split prescreen/<name>.global.npy --local` (GUI Pick tab, pre-screens table: "Keep in
slices") writes `prescreen/<name>.slices/`. A pick then reads only the slices up to its star limit and H, and the
merged file can be deleted (the GUI offers it). Measured on the 70-day file (20-day pick at G <= 15, H below 17): 0.52
GB read instead of 2.64 GB, same asteroids. With a sliced copy and the merged file of the same build, "auto" takes the
one with less to read.

The 40-day one of 2026-10-01 (G <= 16, with the supplement, 19.3 M events of 461,867 asteroids) is about 1.6 GB
compressed. The pick's "auto" uses it like your own. Orbits are those of the build day, so prefer a recent one; the
search always takes the current orbit from JPL Horizons. Maintainers publish a build with `pysyzygos prescreen publish
prescreen/<name>.global.npy`: it writes `<name>.tar.xz`, its `.sha256` and the list `prescreens.json` to
`release/world-prescreens/`; those three files then go to the mirror folder. The list starts from the mirror's current
one, so builds made on different machines all stay listed. To combine lists afterwards without repacking:
`pysyzygos prescreen merge [other lists] --check` (the mirror's list plus files, URLs or names of lists on the
mirror; `--check` confirms every listed archive is there) writes `release/world-prescreens/prescreens.json`.

**Build server: the pre-screen manager.** On a machine that builds the shared pre-screens, `pysyzygos prescreen
manage` is a terminal screen (works over ssh) listing the local pre-screens, running and stopped builds, and the
mirror's list, with what it would do next. Give it the mirror's folder synced to that machine (Nextcloud client) once:
`pysyzygos prescreen manage --share ~/Nextcloud/world-prescreens`. Keys: `n` new whole-Earth build, `r` resume a
stopped one, `s` stop, `p` publish straight into the synced folder, as slices (`prescreen split`, ~1 min for 86 M
events) or as the packed archive, `d` delete / withdraw (both forms), `m` merge the sync client's conflict copies of
`prescreens.json` and `prescreen_slices.json`, `l` log, `c` settings, `a` run the plan. Setting `publish_mode`:
`both` (default, while older PySyzygos versions still read only the archive list), `slices` or `archive`; the slice
edges with `g_edges` (13,14,15,16) and `h_split` (17). The plan: publish a finished current build (slices first), delete local pre-screens whose window is over or that a newer build covers, withdraw those from the
mirror (the newest is always kept), and start the next build (start today, 70 days by default) when fewer than 21
days ahead are covered, resuming a stopped build instead where it can. It does not start a build when memory, swap or
disk are short. Builds run detached: closing the screen or the ssh session does not stop them. Settings in
`prescreen_manager.json` of the data folder (key `c`).

*Hands-off maintenance.* Run one step from a timer, **daily** (not monthly): the plan itself decides when a build is
due, so a run on a day with nothing to do only prints "covered N days ahead". A monthly run would publish a finished
build (about a day on an 8-core machine for 70 days) only at the next run, and could miss the moment coverage drops
below the lead time, so the shared pre-screens could run out before the next one exists. On the server, `crontab -e`
(the data folder and venv of that machine; set `--share` there once and try `--auto --dry-run` first):

    30 3 * * * cd ~/PySyzygos && .venv/bin/pysyzygos prescreen manage --auto >> logs/prescreen_manager.log 2>&1

With the defaults (70-day windows, 21 days lead time) a new build starts about every 7 weeks; when it is published,
the one it supersedes is withdrawn from the mirror and deleted locally. Change the rhythm with `days` and `lead_days`.
Only one machine should build with `--auto` (`auto_build` False on the others): machines do not see each other's
running builds, only the published results. `--auto --dry-run` and `--status` only print.

**Star catalogs on the mirror.** A finished catalog goes to the same mirror with
`pysyzygos catalog publish --dir gaia_dr4_g16` (`--synced <folder>` = the mirror's synced root; default: the parent
of the pre-screen manager's share folder). It packs each part locally, moves the archives into
`catalog_<release>_<date>/` of the synced folder (the sync client uploads them), and lists them in the mirror's
`catalogs.json`. Test builds of part of the sky are refused.

**Regions.** Named: usa, north-america, central-america, south-america, europe, africa, middle-east, east-asia, japan,
australia, new-zealand; or `lat_min,lat_max,lon_min,lon_max`. A region is a latitude/longitude box (a rectangle on the
map), not a circle. *Around this site*: +-km/111.2 degrees of latitude and +-km/(111.2 cos(site latitude)) degrees of
longitude, so km in every direction along the site's meridian and parallel; the poleward edge is a little narrower in
km (meridians converge: 500 km around 41 N gives ~465 km east-west at the north edge). *Around all my sites*: the box
holding all sites plus km, with the longitude width taken at the poleward edge, so at least km everywhere; across the
date line it goes the short way round. An event is kept if its shadow's ground track comes close enough to the box for
an observer inside it within the reach, so the effective region is the box widened by the reach and more (see the
next paragraph).

**Reach is measured in the fundamental plane**, like the pick's miss distance, and on the ground a plane km is
stretched by up to 1/sin(star altitude): 210 km in the plane is 210 km on the ground with the star overhead, ~280 km
at 50 deg, ~730 km at 20 deg, up to ~1600 km at the horizon. Region tests and the index use this exact bound. The
track is sampled (161 points) and every test is widened by what can change between two samples: a strict superset,
checked against dense sampling and against the exact site test at many sites (nothing missed; details in
VERIFICATION.md).

**Building takes a while** (all ~465k asteroids), so a build fits itself to the free memory and survives
interruptions. It prints its plan first (available memory, the NumPy memory per asteroid, workers x chunk size) and
one line per chunk (progress, events, rate, ETA, free memory and swap, worker memory). Each chunk's results are saved
at once in `<name>.partial`; after a crash, Ctrl-C or the GUI's Stop, the same command (or button) resumes there
(`--fresh` or *Start over* begins anew; a stopped build of an older program version cannot be resumed and says so).
`--max-mem GB` or `--mem-frac` (default 0.6 of the available memory) set the budget, `--chunk N` a fixed chunk size;
with a small budget it uses fewer workers, and it shrinks the chunks if the free memory runs low during the build.
Pre-screens built before 2026-10-10 (format 1 and 2) missed events (track sampling gaps, reach taken as ground km):
rebuild them.

**Files, copying and sharing.** Pre-screens live in `prescreen/` in your data folder (private, in `.gitignore`; the
data folder is shown by `python -c "from pysyzygos.home import HOME; print(HOME)"`):

| Kind | Files | Size |
|---|---|---|
| Region (around a site, all sites, a named region or box; also `extract`) | one SQLite file `<name>__<start>_<days>d_G<limit>.db` | a few to tens of MB |
| Whole Earth (`--global`) | `<name>.global.npy` (shadow elements) + `<name>.global.json` (settings: window, limits, build date) + `<name>.global.idx.npy` (index) | ~1 GB + ~0.3 GB per month at G 16 |

To use one on another computer, copy the file(s) into the `prescreen/` folder of that computer's data folder,
keeping the names: one `.db` file for a region; all three files for whole Earth (`rsync -av
prescreen/<name>.global.* otherhost:PySyzygos/prescreen/`). Without the `.json` the whole-Earth file is not found;
without the `.idx.npy` it works but its site test is ~5x slower (`pysyzygos prescreen index FILE` rebuilds it there in
minutes). It is found at once: `pysyzygos prescreen list`, the GUI's Pre-screens table and **Asteroids: auto** use it
(no GUI restart needed). The other computer needs PySyzygos 0.16.0 or later and its own setup (local Gaia catalog, a
G 16 one is enough, SPICE kernels): a pre-screen only says *which* asteroids to screen; the pick there computes them
with its own catalog and orbits. A copy carries the orbits of its build day, so share fresh ones (the table flags
pre-screens older than 30 days). To share a smaller part of a whole-Earth file, cut a region from it:
`pysyzygos prescreen extract FILE --region usa --cam-limit 14 --start ... --days ...` gives one `.db` file.

Why two formats: a whole-Earth file holds millions of events that a pick processes as whole columns, so it is a
NumPy array of fixed 80-byte records, sorted by time and memory-mapped: a window is a binary search and a slice, the
site test runs directly on the columns, and it is about half the size SQLite would need (8 bytes per number plus row
overhead). A region file is small and a pick asks it one question (which asteroids have an event in the window with
a star at most this bright), a single SQL query; one portable file is handy for sharing.

**Saved picks are reused.** Picking is the slow part, so you only need it once per site and window: `pysyzygos/search.py`
(with `targets_source = "auto"`, the default) takes the newest saved pick of its site whose window covers the search
window, e.g. a pick for Oct 1 + 30 d serves any search from Oct 1 to Oct 31 at that site. It prints which one it
uses, and the report header names it. Without one it falls back to `targets.py` or the list in `pysyzygos_config.py`
(`targets_source = "list"` always uses that list). `pysyzygos picks list` shows the saved picks;
`pysyzygos picks retarget <pick .py> --top N --sort mag|date|margin|drop|duration|alt|chance [--add]` makes (or adds to) a target list from a saved
pick's events (GUI: Rebuild target list); `pysyzygos picks import` saves an existing `targets.py` + `pick_events.csv` (from before saved picks) under
the site and window in its header. In the GUI's Search tab, the Targets box shows the numbers of the pick in use;
a pick belongs to its site, so to search the same targets at another (nearby) site switch "Targets from the saved
pick of this site" off: the list stays, can be edited, and is kept when you change the site.

`pysyzygos/search.py` then computes these events exactly (JPL Horizons orbit, exact solver, maps). Run it over the same window
(`ct`, `days` in `pysyzygos_config.py`; the pick tool uses them as its defaults).

Tune it like OWC: with the same aperture, frames and MagAdjust as in OWC you get OWC's selection. Raise `mag_adjust`
for a dark site or a sensitive camera, lower it for light pollution or a less sensitive one.

**How wide is the corridor?** An event is kept when the shadow's centre line passes the site within
**r_max + reach**: r_max is the upper bound of the asteroid's radius, reach is how far you can travel (the site's
**Reach** in the GUI, `reach_km` in `sites.py`, `--reach` on the command line; default `max_shadow_dist`). It is the
same rule `pysyzygos/search.py` uses for logging, and Reach is the only setting for it. Example: reach 25 km and a 10 km
asteroid (r_max about 5 km) keep events whose centre line passes within 30 km of the site, on either side. Both are
measured across the shadow path (in the fundamental plane), which is what you drive to get under the path; along
the ground the path itself is wider than that when the star is low.

* Sigmas: only the size has one. r_max comes from the SBDB diameter + 3 sigma (sigma 15 % of the diameter when SBDB
  gives none); with only H it is the diameter for albedo 0.05 instead of the nominal 0.14 (about 1.7x larger). The
  orbit uncertainty is not added: an event whose path is uncertain by more than your reach can be missed or kept
  wrongly. Raise Reach for such poorly known orbits, and check the 3-sigma lines on the map of the final prediction.
* Positions in the pick are good to about 2 km (orbits integrated from SBDB elements); `pysyzygos/search.py` then computes
  the kept events exactly with the JPL Horizons orbit.
* The stars are first gathered from a wider strip (Earth radius + r_max + reach on each side, plus a margin for proper
  motion). That strip is only a coarse pre-filter before the exact solve for the site and does not change the result;
  the search's previews show it as dotted lines along the track ("search corridor").
* Grazes and near misses are kept: anything within r_max + reach. The **Shadow dist** column says "inside" or how
  many km outside the shadow edge your site is. It is the distance **on the ground**, across the track (from 1.5.0;
  older results: in the fundamental plane): the plane perpendicular to the star is tilted against the ground, so the
  shadow's footprint is stretched where the star is low, up to 1 / sin(star altitude) (1.4x at 45°, 2.9x at 20°).
  Hover the distance for both values. **System** tab, "Shadow distance in Results and Favorites": *in the
  fundamental plane* shows the plane distance instead (as the solver and the chance use it; `pysyzygos report
  --distance plane`). The reach (search range) is a plane distance, so it keeps rather more events than fewer.

Without a saved pick, the search reads `targets.py` (written by the last pick) through `pysyzygos_config.py`, which
imports it when present; or set `targets = ["218001", ...]` there yourself (with `targets_source = "list"`).


## Web interface (GUI)

`pysyzygos/gui.py` is a local web interface (NiceGUI) for everyday use:

```bash
pysyzygos                 # opens http://127.0.0.1:8080 in your browser
pysyzygos --port 8090 --no-browser
```

* **Log and run summary**: every run's output appears in the log under the tabs and is also saved as
  `logs/<date>-<time>_<command>.log` in the data folder (kept 30 days). After a pick, search or pre-screen build, a
  **Run summary** table under the log shows where the time went: each step (asteroid list, orbits, star scan, exact
  solves, per-hit queries such as the path uncertainty from JPL Horizons, maps, ...) with its time, share and count.
  The command line prints the same table at the end of a run.
* **Site for all runs** and **Catalog** (top right, on every tab): the site and the local Gaia catalog the search
  and the pick tool use (every complete catalog in the project folder is offered); the GUI remembers both for the next start (`gui_state.json` in the data folder). The Search and Pick tabs repeat
  the site.
* **Site**: edit the selected site or add one: set its position by clicking the map (the elevation is looked up), by
  searching a place or from your IP address, and edit its view and equipment (the **Sensor (cameras)** list fills the sensor size); the derived star limit and camera field
  are shown, and "unsaved changes" while the form differs from `sites.py`. Runs read `sites.py`, so unsaved changes
  to the selected site are saved automatically when you start a run. **Save sites.py** rewrites `sites.py` (comments
  in it are not kept); "Default for command-line runs" sets `default_site`, used when the scripts run without the GUI.
  **Horizon (optional)**: load OccultWatcher's `UserHorizon.txt` for the site (the same file works in both
  programs). The horizon then **replaces Min. star altitude** for this site's picks and searches: events whose star is
  behind it are left out, those closer to it than the margin (default 15°) are marked ⛰ red. A negative margin
  (e.g. -3°) allows stars up to that far behind the line, for a rough horizon (kept, marked ⛰ yellow) (config `horizon_limit =
  False`: Min. star altitude applies and the horizon only marks, yellow behind / red near, as OccultWatcher does).
  **Planet** (beside the coordinates): Earth, Mars or Space, for an observer on Mars or on a spacecraft (user manual,
  chapter "Off the Earth").
  Pre-screens never use a site's horizon or limits: they stop at the geometric horizon (star above 0°, Sun below 0°),
  and shared (whole-Earth) pre-screens must be built so.
  A **360° photo** of the site (equirectangular, 2:1, as a 360° camera or a phone's photo sphere saves it, taken level
  at the telescope) shows the horizon over the real view, and in the favorites panel the star at the event time on it.
  Set the azimuth at the photo's left edge, or let **Fit to the horizon line** find it. The horizon line is read from
  the photo: from a sky made transparent (PNG), or found automatically when the sky is reasonably clear and blue
  (a few clouds are fine; check the drawn line). To find the azimuth, type the time the photo was taken in **Sun at**
  (the site's local time): the Sun's position then is drawn on the photo, and **Align by the Sun** turns the photo so
  that the Sun's disk in it sits there (it also says how far the disk's height differs: a check that the photo is
  level). The time is read from the photo when it has one (EXIF: GPS time in UTC, or the camera time with its time
  zone, or the camera time alone, then taken as the site's local time: check the camera's clock and zone); with the
  Sun visible in the photo the alignment then happens by itself on loading. A GPS position in the photo (phones,
  many cameras; not GoPro exports) is offered for the site when it is more than 100 m from the site's. Azimuth ticks every 5° and 10° help to
  read directions. **Horizon from the photo** turns the line into
  horizon points; **Lower of photo and points** takes, per degree of azimuth, the lower of the photo's line and the
  points loaded before (e.g. UserHorizon.txt): clouds resting on a hill, which the photo takes for ground, are cut
  off (so are trees where the other points are lower); and
  **UserHorizon.txt** downloads them for OccultWatcher. The photo is kept as a small copy in `horizons/` in the data folder (private, not in git).
* **Pick**: window, H limit or all asteroids, number of targets, workers and ranking, **Which asteroids to screen**
  (asteroid groups by orbit class, a semi-major-axis range, with a live count: see "Which asteroids: groups, orbit
  class and a range"), then **Run pick**; the pick is saved for the selected site and window. **Pre-screens** (below
  Run pick) builds and lists pre-screens, with the same asteroid selection. **Saved picks of this site** lists them (newest window first); the
  selected one's events appear in a sortable table, with the target asteroids marked. **Use for search** sets the
  search window to that pick's window. **Rebuild target list** makes a new target list from the pick's events, without
  picking again: the best "Targets (top)" asteroids by "Rank by" (the line below says how many the pick has);
  **Add to target list** adds the new top ones not yet in the list, to combine several rankings in one list. **Reload** rereads the list (e.g. after a pick on the command line).
* **Planets & Moons**: see "Planets and moons" below.
* **Moon**: see "The Moon, eclipses and transits" below.
* **Search**: window, targets (the saved pick of the selected site that covers the window, or typed in), **Star G
  limit** (default from the site's telescope, capped at the catalog), minimum drop, maps and previews, the astrometric corrections (stellar parallax, light deflection; both on by default),
  then **Run search**. A line says which saved pick the search will use, or that none
  covers the window.
  The report is rebuilt and shown under **Results** when the run finishes.
* **Results**: the HTML report with its maps and previews.
  **Filter** (the bar above the table): a time window (from / to, UTC), faintest star (G), shortest duration,
  smallest drop, lowest star altitude, how far the star must clear your site's horizon (also for searches run
  before the horizon was set: it uses the horizon in `sites.py` now and the star's direction stored per event),
  highest Sun altitude, largest RUWE, smallest chance, the largest path uncertainty in path widths ("σ/path width":
  1-sigma / shadow width, as OccultWatcher's SigPW; since 1.5.4 the part across the track), the least number of
  detection frames across the drop ("frames ≥ N": the exposure becomes the event's duration / N, and the star must
  still pass OWC's criterion with the site's telescope at that exposure; e.g. 10 data points; the duration's hover
  gives each event's largest N; SQL column `frames_max`), the asteroid class (a group as in the pick, e.g. NEO or Jupiter
  Trojans, or one JPL orbit class; events without a known class pass), and checkboxes that hide supplement stars, uncertain stars,
  close/double stars, twilight events, events near or behind your horizon and estimated sizes (or show only asteroids
  with a known satellite). It filters at once and says "showing n of m". **Save as...** keeps the settings under a
  name; the saved sets are shared by Results, Favorites and Planets & Moons (kept by the GUI in `gui_state.json`).
  Each page remembers its last filter and sort order.
  **SQL filter (advanced)**, on the Results tab: a condition on the results database such as
  `mag < 11 AND chance > 30`, `duration >= 1 AND sun_alt < -12` or `name LIKE '%Phaethon%'`. The report is rebuilt
  with the matching events of the current results list (a note says the filter is on; Clear shows all again). Field
  names appear as buttons while you type, the list "Fields" gives all of them with unit and meaning (target, name, utc, mag, mag_drop, duration, star_alt, sun_alt, chance (%), distance, radius, sigma, ruwe, star_flag, horizon, ...),
  and conditions can be saved under a name. Opened while empty, the box starts with the filter bar's settings as SQL
  (**From filter bar** does it any time), e.g. `mag <= 12.5 AND star_flag = ''`: change an AND into an OR, add
  parentheses, and so on. `horizon_alt(star_az)` gives your horizon's altitude in the star's direction for the
  list's site (`horizon_alt(star_az, site)` for each event's own site, or a site name), e.g.
  `star_alt > horizon_alt(star_az) + 5`; it is NULL for a site without a horizon. The database is opened read-only
  for it, a condition is one expression (no `;`), and a
  query that runs longer than 10 s is stopped; a condition that cannot be used shows SQLite's message and changes
  nothing. The same condition works on the
  command line: `pysyzygos report hits_log.csv --where "mag < 11"`; the columns are the view `hits` in
  `pysyzygos.db`, also handy in an SQLite tool.
  On Linux with KStars running, each event also gets a
  **KStars** button: it points KStars at the target star at the event time, seen from the site, with a field like
  the preview's. "KStars: set its location to the event site" (on by default) moves KStars' location to the site;
  a message says from where, so you can switch back in KStars. Off, KStars keeps its location, and the message warns
  if that is more than 50 km from the site (horizon and altitudes are then for that place). KStars picks the time
  zone of a location it is moved to itself, so its local-time label can be off by an hour or two; the sky is
  computed for the right UT. It uses KStars' D-Bus interface (`gdbus` or `dbus-send`,
  both standard on Linux desktops). Elsewhere (macOS, Windows, KStars not running, the report opened as a file) the
  button does not appear.
  **Marking the star in KStars:** the button puts the star exactly in the center of KStars' sky map. KStars can
  label a star only when it knows its proper name ("Betelgeuse", "alp Ori"), which occultation stars rarely have, so
  give the center a marker of its own, once: Settings > FOV Symbols > **New...**, name it e.g. "PySyzygos Pointer",
  field of view 0.5 x 0.5 arcmin, shape **Crosshairs**, a bright color, **OK**, then tick it in the list. KStars
  then draws the crosshair at the center, so on the star after every click (with your camera's FOV symbol next to it
  if you have one).
  A **Stellarium** button (any system) does the same in Stellarium: the event time with the clock stopped, the
  view on the star and the field; with the checkbox "KStars/Stellarium: set its location to the event site" also
  the site and its time zone. It also selects the star (Stellarium's selection marker) by its HIP number or Gaia DR3
  id, when Stellarium's installed star catalogs reach the star; otherwise the view is still centered on it. The button is always shown when the GUI serves the report; a click tries and says if Stellarium did
  not answer. Also `pysyzygos stellarium <ra> <dec> <utc> [fov]`.
  **Stellarium setup (once):** the pointing uses Stellarium's **Remote Control** plugin.
  1. Configuration (F2) > Plugins > **Remote Control**: tick **Load at startup**, then restart Stellarium.
  2. Same place, **configure**: tick **Server enabled** and **Enable automatically on startup**. Port **8090** is
     the default (PySyzygos uses it); leave "Access requires authentication" off. **Save settings**.
* **Favorites**: the starred events of all searches and sites (see "Run it" above).
* **Automation**: a pick and a search for every site ticked for it, in one job.
* **Log**: the live output of the running job, with **Stop**.

**CSV downloads** (Pick, Results, Planets & Moons, Favorites): by default the columns and values exactly as the
table shows them (without the tools column). Results, Planets & Moons and Favorites export the rows the table shows,
in its order: with the filter bar, the SQL filter and the sorting applied. Results, Planets & Moons and Favorites come from the results database
(`pysyzygos.db`), the pick from its saved file. Which columns, in which order and with which headings is set in
`csv_exports.py` in the data folder (created from `src/pysyzygos/templates/csv_exports.py` at the first download):
one list per table of `(heading, source)`, where the source is a value as the table shows it (`"altitude"`,
`"chance"`, ...), a raw field of the event record (`"raw:star"` for the Gaia DR3 id, `"raw:star_ra"`,
`"raw:best_utc"`, ...), `"*"` for all raw fields not listed yet, or a Python function `f(shown, raw)`. A table your
file leaves out keeps the default. The files are UTF-8 with a byte order mark (spreadsheets show ° and the Moon
symbols right). The complete favorites table stays in `favorites/favorites.csv`, the complete search log in
`hits_log.csv` / `bodies_log.csv`.

Settings chosen in the GUI apply to that run only (via `pysyzygos/runner.py`); `pysyzygos_config.py` is not changed.
Each run is its own process. The GUI listens on this computer only (127.0.0.1), because it can start programs.


## Observation reports (separate GUI)

After the night, the **Observation Manager**, a separate web app beside the search GUI, collects your observed events
and writes the observation report of each event and station. **The automated video analysis from PyStarLight is
imported directly**: the D and R times with their accuracy from the light curve, and the recording's own data (GPS
site and time, camera, telescope, observers), each field marked with where it came from. The report is written as an
IOTA-ES report form for the submission, or uploaded as a draft to IOTA Hub. Your movie folders stay the master: PySyzygos
keeps references to them and copies only the small files. The **chord plot** puts all stations of one event (an event of the Occult
archive, or our reports of all its stations) into one profile with a fitted ellipse, as Occult draws it.

```bash
uv run pysyzygos gui-observation          # http://127.0.0.1:8081 (the search GUI stays on 8080; both can run)
```

Or from the search GUI: Favorites tab, **Observations**. Everything about it (the PyStarLight import, the tabs, the
report form, modes and ports): **[OBSERVATION-MANAGER.md](OBSERVATION-MANAGER.md)**; the data interface for
PyStarLight and the camera tool: [docs/observation_interface.md](docs/observation_interface.md).

## Planets and moons

The GUI tab **Planets & Moons** (after Pick) searches occultations by the planets Mars to Neptune, the dwarf
planet Pluto and their moons: per system the planet and its larger moons (radius 150 km or more) to tick, and one
box for its smaller moons; choose the window and run. No pick is needed (only a few bodies). The results are their own
list (`bodies_log.csv`, `bodies_report.html`), apart from the asteroid search, and the report lists for each event
the **disappearance (D)**, the closest approach and the **reappearance (R)** at your site, the duration, the star,
its altitude, the Moon, the shadow distance and the chance, with map, preview (the planet as a disk with its
moons), globe and KML. **At the site / Anywhere on Earth** works as in the Search tab (below): every event of the
ticked bodies whose shadow touches the Earth, with D and R at the event's center-line point, in a list of its own
(`bodies_earth_log.csv`, `bodies_earth_report.html`; the switch shows that list's report). On the command line, give the bodies in the target list with a prefix that keeps them apart
from asteroid numbers: `P:Jupiter`, `M:Io`, `M:Titan`, `M:Himalia`, `P:Pluto`, `M:S2003_J2`, ... (`python -m
pysyzygos.bodies` lists them).

* Sizes: a measured diameter first (`src/pysyzygos/data/moon_sizes.json`: the irregular moons of Jupiter and Saturn
  from NEOWISE, Grav et al. 2015; NAIF's and Horizons' values for them are older estimates, Leda half its size), then
  NAIF's planet constants (spacecraft shapes for the large and inner moons), then the satellite table.
* The satellite table (`src/pysyzygos/data/satellites.json`, 458 moons) comes from JPL Horizons: radius from the
  angular diameter, brightness (H, phase removed with an H-G law, G 0.5; within ~0.2 mag of published values for
  the major moons, Phobos ~1 mag). Where Horizons gives only one of them, the other is estimated like for
  asteroids (marked \* in the tables). 91 moons can be searched; the rest (mostly tiny, recently found moons of
  magnitude 22-25) have neither. The small moons behave like asteroids (faint, narrow paths), but their orbits are
  less certain (rough 3-sigma 50-200 km for the sigma lines and the chance).

* Positions: from JPL Horizons with each search (a small kernel per window, cached), the same ephemeris as NAIF's
  satellite kernels. For offline use, `pysyzygos setup --planet-kernels` downloads NAIF's kernel once (Jupiter:
  `jup365.bsp`, 1.1 GB; setup also asks on a first-time setup); PySyzygos then uses it.
* Brightness: a star covered by a planet disappears, so planets have no drop limit, only the run's star limit
  (**Star G limit** in the tab; how faint you can see a star next to the planet's glare is up to you); moons
  (Jupiter's are about mag 5) need bright stars for a measurable drop (`min_mag_drop`).
* Planets Mars to Neptune use the planet rule; Pluto (point-like, mag ~14.5) follows the asteroid rules (drop
  limit). Saturn's rings and the planets' atmospheres are not modelled (the shadow is the planet's disk).
* Offline kernels (`--planet-kernels`): Jupiter `jup365.bsp`, Saturn `sat441.bsp`, Neptune `nep097.bsp`, Pluto
  `plu060.bsp`, Mars `mar099.bsp`; Uranus only via Horizons (NAIF splits it per moon, up to 2 GB each).
* Earth's Moon, eclipses and transits: next section.

## The Moon, eclipses and transits

The GUI tab **Moon** (after Planets & Moons) predicts what the Moon covers, at the selected site or **anywhere on
Earth**, in a list of its own (`moon_log.csv`, `moon_report.html`; anywhere on Earth: `moon_earth_log.csv`):

* **Stars**: the disappearance (D) and reappearance (R) of each star at the Moon's limb, with position and cusp
  angles, bright or dark limb, the Moon's phase and altitude. Stars from the local Gaia catalog and, for the
  brightest ones Gaia lacks or measures poorly (Aldebaran, Spica, Antares, Regulus, ...), from Hipparcos (System tab).
  With the **lunar limb profile** installed (System tab: LRO LOLA heights, 0.53 GB) the times follow the real limb.
  Against IOTA's predictions in the RASC Observer's Handbook 2026: all 593 events of its 18 stations found, and on the
  profile the times agree to a median of 0.3 s (spread 1.7 s).
* **Grazes**: the graze limit line, a profile diagram of the star's track over the lunar mountains, a map; with
  **Grazes within the site's reach**, also grazes whose limit passes near the site.
* **Planets and their moons** behind the Moon: the four contacts of the disk on the limb profile.
* **Solar eclipses**: C1-C4, magnitude, coverage, the phases as pictures, a world map with the central path, and on
  request Baily's beads on the LOLA limb with exposure times for the site's telescope.
* **Lunar eclipses**: the penumbral and umbral contacts, magnitudes, the Moon's path through the shadow, where it is
  seen.

Each event has a preview (the Moon or the Sun at the contact, with the star's track), and the brightest a map.
Windows of up to 100 years are allowed (planets and eclipses: a few seconds per year; stars with the exact limb about
2.5 minutes per year). **Transits of Mercury and Venus** are in the **Planets & Moons** tab (expansion "Transits of
the Sun"): the four contacts at the site or the Earth's center, a picture of the track across the Sun and a world map
of where it is seen. **Off the Earth**: pick and search also run for a site on Mars (paths on Mars) or an observer in space: a
spacecraft (Hubble, Webb, ... or any JPL Horizons id) or an own orbit around any body (Site tab, Planet "Space";
checked on Webb's occultation by Chariklo's rings, VERIFICATION 9.5; where spacecraft positions come from and
how far ahead they hold: the user manual's chapter "Off the Earth"). **From Mars**: give a site the Planet "Mars" in the Site tab (or add the rovers' landing sites:
System tab, Reference stations); the same search then lists Phobos and Deimos crossing the Sun at it, with the Mars
local times (Mars Sol Date, the mission's sol, local mean and true solar time, Coordinated Mars Time; NASA's Mars24
definitions; only the search start is an Earth date) (checked against the transits Curiosity and Perseverance filmed). Command line:
`pysyzygos moon ...` and `pysyzygos transits ...` (see "The core command-line
tools"). Details, conventions and every check: [MOON.md](MOON.md), the user manual's chapter on the Moon tab, and
VERIFICATION.md sections 7 and 9 (against NASA's eclipse and transit catalogs, NASA's 1999 eclipse bulletin at 1,469
places, IOTA's lunar predictions and the lunar occultation archive).

## Double and variable stars (WDS, AAVSO VSX)

After each search, every event star is looked up in the **Washington Double Star Catalog** (WDS: measured pairs with
separation, position angle, magnitudes, first and last observation, notes) and the **AAVSO International Variable
Star Index** (VSX: type, magnitude range, period). A known pair shows as a small **WDS 1.2″** badge after the star's
magnitude in Results and Favorites (the closest pair's separation), a known variable as **var 0.8** (its amplitude);
hover for the catalog lines. The filter bar can hide either (WDS pair, variable star), and the SQL filter has the
columns `wds`, `wds_sep`, `wds_dmag`, `var`, `var_type`, `var_amp`. The predictions do not use them: a companion
within a few arcseconds shares the star image (the drop is smaller, a step may show), and a variable's magnitude
and drop may differ on the night.

The checkbox in **System → Double and variable stars** switches the look-ups on or off (config `star_info`: `auto`,
`local`, `online`, `off`). Two ways to look up:

| | Online (default) | Local copy |
|---|---|---|
| Source | VizieR (CDS, else CfA): `B/wds/wds`, `B/vsx/vsx` | WDS: GSU's current file; VSX: the VizieR archive's `vsx.dat` |
| Time | one request per event star, ~0.1-0.4 s, 3 at a time: ~10 s per 100 stars (at most 500 per search) | well under 1 ms per star |
| Download | none | WDS 21 MB (12 MB kept); VSX 2.2 GB streamed (~2 min), variables brighter than mag 17 kept: 6.0 M, 0.29 GB |
| Notes | VizieR's WDS lags GSU's and has no last-observation year | works offline; update now and then |

With a local copy installed, `auto` uses it; a catalog without one is asked online.

```bash
pysyzygos star-info                         # status
pysyzygos star-info add wds vsx             # local copies (add again to update); --mag-max 18 keeps fainter variables
pysyzygos star-info lookup 47.04221 40.95567 2.1   # one star: RA, Dec (degrees), G
pysyzygos star-info remove vsx
```

**Exoplanet hosts:** an event star that hosts a Gaia DR4 exoplanet candidate shows **planet?** after its magnitude
(**planet** for a confirmed or known planetary system; hover for the candidate's name and how it was found). Offline,
from a small file shipped with PySyzygos, matched by position and brightness for DR3 and DR4 catalogs. A note only.

## Occult data (optional add-on)

David Herald maintains asteroid data for his program Occult, and IOTA publishes it for download. PySyzygos can use
these files as an optional add-on. Choose the datasets in the GUI's **System** tab (one checkbox each), or on the
command line:

```bash
pysyzygos occult-data                       # status: what is installed, server dates
pysyzygos occult-data add diameters observations
pysyzygos occult-data add all               # all six: 37 MB of downloads, 130 MB on disk
pysyzygos occult-data update                # download the installed ones that changed on the server
pysyzygos occult-data import "/path/to/Occult 4/Resource Files"   # copy from an Occult installation instead
pysyzygos occult-data show 4089             # everything the installed datasets know about an asteroid
pysyzygos occult-data remove gaia_doubles
```

| Dataset | Contents |
|---|---|
| `diameters` | weighted mean diameter and uncertainty per numbered asteroid from the infrared surveys (NEOWISE, AKARI AcuA, IRAS, MSX, TNOs); marked where only estimated from H |
| `diameters_all` | each survey's diameter and albedo |
| `magnitudes` | H and G in two colours (g, r) for about 122,000 asteroids, oblateness and pole for some (A&A 687, A38, 2024); H in V converted from g and r |
| `binaries` | known and suspected asteroid satellites, with orbits |
| `observations` | the occultation results archive: the profile measured in each observed event, updated continuously |
| `gaia_doubles` | Gaia DR3 non-single-star solutions (orbits, accelerations), G < 16 |

The files go to the data folder's `occult_data/`. The favorites panel then shows what they know about the asteroid
and the star: diameters by survey, H in V, satellites, earlier occultations and Gaia's non-single-star solution at
the star. With `observations` installed, the earlier occultations come from this archive, which is updated
continuously, instead of the yearly NASA PDS version shipped with PySyzygos. The data are reference information:
the predictions do not use them yet. **System → Check for updates** compares the installed files with the server.
`pysyzygos cleanup` removes the folder.

### Observed events in the Results tab, and our predictions checked against them

With `observations` installed, every event of the archive (17,218 in October 2026) is also a results list:
**Results → Show: Observed events (Occult archive)**. Each row gives the asteroid, the archive's reference time,
the star (Gaia DR3, flags), the longest chord, positive chords / observers (misses), the quality of the fit, the
fitted size, a satellite seen in the event with the **CBET** that announced its discovery, and, after the check
below, **observed minus predicted**. Hovering over the chords lists every observer's site (place, latitude,
longitude, height, positive or miss); each observer's disappearance and reappearance are kept as the event's
contacts. The filter bar and the SQL filter work as for your searches, with extra columns: `chords`, `observers`,
`fit_quality`, `cbet`, `dx_across` (km), `dt_along` (s), e.g. `cbet <> ''` lists the 41 satellites found by
occultation. **Click a row** for the whole record: event, star, Occult's fit, satellite, our check, and every
observer (site, height, datum, method, reported times with accuracy and personal equation, result, and our
prediction at that site). **Check at the sites → favorites** in that window runs a search at every observer's
site (their coordinates and height; the event's star, ±1 h, no limits) and adds each as a favorite with map,
preview and globe: site = the place and the observer, status "observed", note = what was observed there and what
PySyzygos predicts (`pysyzygos obs-check event "<asteroid>|<UTC>"`). Built into `occult_data/observations.db` (same tables as `pysyzygos.db`) when the dataset
is downloaded; `pysyzygos observed build|status|show <asteroid> [--date YYYY-MM-DD]` (with `--date`: the whole
record as text).

**System → Check our predictions** (`pysyzygos obs-check run`) checks PySyzygos against the measured data: for
every observer of every event (16,605 events of 7,091 asteroids), the observer's own disappearance and reappearance
times at the observer's coordinates (WGS84; height + EGM96 geoid; a visual observer's reported personal equation
applied) against PySyzygos's prediction at exactly that site (today's JPL Horizons orbit, the star as the search
takes it: Gaia DR3, proper motion, radial velocity, parallax, light deflection; the asteroid seen from the site, as
the search's solver):
- **mid-time** (D + R) / 2 observed minus our closest approach at that site: the timing, independent of the size;
- **duration** with the catalog diameter (tests the size) and with the **best size** known for the event (the
  ellipse fitted to its chords, else the shape models), centred on our predicted path: tests our position across
  the track at each site;
- every reported **miss**: our predicted distance from the shadow (inside the best-size ellipse = a conflict).

Nothing of Occult's solution is used for these (chords Occult left out of its fit are included and marked). As a
secondary reference, the archive's fitted centre of the asteroid is compared with our predicted position in the
fundamental plane (axes of date). Per event in the observed list ("Obs − pred": the median of its chords' mid-times,
each site on hover; SQL `dt_site`, `dx_across`, `dt_along`), summarised by method (video / visual), timing accuracy,
year and star in **Summary** (`occult_data/obs_check.md`). One Horizons request per asteroid, two at a time: about
one hour for all; Stop and run again to continue (`--since 2020`, `--asteroids 4337,9`, `--limit 100`). Removing
or updating the dataset keeps the results.

## Searching anywhere on Earth

**Search → Where: Anywhere on Earth** (config `search_scope = "earth"`) finds, for the listed asteroids and the
window, every event whose shadow touches the Earth: no site, no Sun, altitude or reach limits. The solve is the
shadow's closest approach to the Earth's centre (the time the archive calls the conjunction); each event is then
described at its center-line point at that moment (altitudes, Sun, Moon, map pin), with `geo_utc`, `geo_miss_km`
(distance of the shadow axis from the Earth's centre in the fundamental plane), `ground_lat` / `ground_lon` and
`central` (the axis itself meets the Earth). Its own results list: **Results → Show: Search results: anywhere on
Earth**. Checked on 15 observed events of 2024-2026: each found on the observed star, the times as the archive's
conjunction to a few seconds (the observations' correction of the orbit).

The map pin lies on the center line (within a few meters): like every path line, the pin's ground point gets its
own light time, which is up to 21 ms shorter than the Earth center's where the shadow falls; the asteroid moves
~0.3-0.5 km in that time (see ABOUT.md, "Asteroid as the observer sees it"). Up to 1.4.0 the pin used the Earth
center's light time and lay ~0.3 km beside the center line.

The same switch, **At the site / Anywhere on Earth**, is in the Planets & Moons tab (also for the transits) and in the
Moon tab: there each event is described at the point where it is central (the star or planet in line with the Moon's
center, the Sun overhead at a transit's greatest moment, the Moon overhead at a lunar eclipse's).

## Report: event list, maps and previews

The GUI builds and shows the report after every search; this section is about the page itself and the command.
The events are kept in the results database `pysyzygos.db`; after each search the current results list is also
written as `hits_log.csv` (planets and moons: `bodies_log.csv`), a plain-text copy to review or use elsewhere.
`pysyzygos report` turns it into a one-page event list with the columns OWC users expect (asteroid, event time UT, star mag, mag drop, max duration, altitude with compass direction, Moon distance, shadow distance from the centre line) plus **Chance** (the probability that the shadow covers your site, from the shadow distance, the shadow radius and the 1-sigma path uncertainty of JPL Horizons; it falls as the shadow distance grows and is a rough guide for far-future events, whose uncertainty is large) and a **Map** button for each event. Standard library only, no install needed.
Next to the star magnitude, **☼ −8°** marks a twilight event: the Sun is above −12° at the site at the event time
(hover for civil or nautical twilight). Only bright stars are seen then; the default Sun limit (0°) keeps these
events, a site's `max_sun_alt` of −12 or lower leaves them out.
The page header shows the site, its equipment, the magnitude and observing limits, the statistics of the run with the
saved pick its targets came from, and the Earth orientation data it used (from `hits_log.runs.jsonl`); each event's
calculation time is in `hits_log.csv` (`calc_s`). The **Preview** button shows the event preview: the star field
around the target star at the event date (local Gaia catalog), the camera frame (`focal_mm`, `sensor_mm` of the
site), the target star, the asteroid's position and track with the search corridor (dotted), north up and east
left; for planets and moons the bodies of the system as disks at their size, each moon marked with a cyan +.

```bash
pysyzygos report hits_log.csv                           # writes hits_report.html next to the CSV
pysyzygos report hits_log.csv -o hits_report.md         # Markdown instead
pysyzygos report hits_log.csv --kml-dir maps --max-miss 200 --min-drop 0.3 --title "My events"
pysyzygos report hits_log.csv --sort date               # by event time (default --sort mag: brightest star first)
pysyzygos report bodies_log.csv -o bodies_report.html --layout bodies   # planets and moons: D, closest, R
```

* The site (header, compass directions, map pin) comes from the run summary in `hits_log.runs.jsonl`, else from
  `pysyzygos_config.py` (`sites.py`); `--lat`, `--lon` override it. `map_dir` (default `maps`) or `--kml-dir` locate the KML files.
* `--max-miss KM` and `--min-drop MAG` filter the list; `--no-embed` leaves out the embedded map viewer.
* Each event row links to its KML file (`maps/<asteroid>_<YYYYMMDDTHHMM>*.kml`, written by the shadow-path module). The map button opens an embedded Leaflet map with the centre line (green), the shadow limits (red), the 1-sigma limits (purple, dotted: the real shadow edge stays inside them about 2 times in 3), the 3-sigma limits (orange, dashed) and your site, zoomed to the nearest point of the path. A link there opens that point in Google Maps.

**What the lines mean** (map, KML, globe plot):

| Line | Distance from the centre line | Based on |
|---|---|---|
| shadow limits (red) | radius r | the asteroid's **size** (best estimate) |
| 1-sigma limits (purple, dotted) | r + 1 sigma | the **orbit** uncertainty: where the shadow edge may lie |
| 3-sigma limits (orange, dashed) | r + 3 sigma | the **orbit** uncertainty |
| center line at site height (light green, dashed; map and KML) | the center line on a surface raised by your site's height | where an observer at **your height** sees the central event: the other lines are at height 0 on the WGS84 ellipsoid (as Occult's paths); the line moves by about h / tan(star altitude) towards the star's azimuth (2000 m at 30° altitude: 3.5 km) |
| satellite zone (cyan, dotted; only for asteroids with a known moon) | r + the moon's distance + its radius | where a **satellite's** shadow can pass: its position at the event is not predicted, so it can be anywhere in this band; observers outside the main path may see a short extra event |

* The sigma lines are **not** a size uncertainty. Sigma is the uncertainty of the asteroid's **position** (its
  orbit) at the event time: JPL Horizons' 3-sigma value (RSS), converted to km at the asteroid's distance and divided
  by 3; without a Horizons value it is `default_sigma3_km` (10 km, so sigma 3.3 km). The 1-sigma lines enclose the
  real shadow edge about 2 times in 3, the 3-sigma lines almost always.
* **Your site's height**: all lines are drawn at height 0 (WGS84), like Occult's and OccultWatcher's paths. A site
  higher up sees the path moved towards the star by about h / tan(star altitude); the map's dashed light-green line
  is the center line at your site's height, and the shadow distance hint (Results) and the event summary
  (Favorites: "Site height shift") give how far it moves across the track at your site. The shadow distance and the
  chance already include it (the search solves for your site in 3-D).
* The **size** uncertainty (diameter range, e.g. SBDB diameter +/- 3 sigma, or from H with an assumed albedo) is not
  drawn. It sets the search range (largest likely radius + your reach), and the favorites show it in their size line.
  An **\*** after the asteroid name (Results, Favorites, Pick tab) marks a size estimated from H with an assumed
  albedo (no measured diameter, typical for H above ~15): diameter, duration and shadow width are uncertain by a
  factor of about 1.7, so watch from a wider band or expect a shorter or longer event.
* Not included in sigma: the star's position error (small for bright stars, a few km for faint ones), and the
  direction of the error ellipse (the RSS value is its whole size, so the band is right when its long axis lies
  across the track and too wide when it lies along it). See ABOUT.md, section 2.10.
* View it through a web server for reliable maps: copy the report, the `maps` folder (for the KML links) and, e.g.,
  ```bash
  cp hits_report.html /var/www/html/pysyzygos/ && cp -r maps /var/www/html/pysyzygos/
  ```
  and open `http://localhost/pysyzygos/hits_report.html`. Opened straight from disk (`file://`), the OpenStreetMap
  tiles are blocked because the request carries no Referer. `--tile-url` sets another tile server (an `{z}/{x}/{y}`
  URL template). The map needs internet (Leaflet and tiles load from CDNs); the event table does not.
* To refresh the report after every run, add the report command at the end of your batch job.
* **Draw the maps again** without a new search: `pysyzygos maps` (the last search's events; `--run N`, `--all` for the
  whole list, single events `166@2026-12-17`, `--missing` for files that are not there, e.g. after a search with
  `write_maps = False`), then rebuild the report. A list of several sites (Automation) shows each event with its own
  site: its map (Mars for a site on Mars), pin and KStars/Stellarium position.



**Re-using the events (Results tab).** **Copy targets** puts the asteroid numbers of the rows shown (after the
filter bar), each once, on the clipboard: for OccultWatcher, Occult, a spreadsheet or a note. **Search these
targets** puts them into the Search tab's target list (saved-pick switch off) and opens the Search tab. Uses: the
same events for a **nearby site** (switch the site in the header and run: distances, chance, maps and previews are
computed for it, no new pick), or with **another star catalog** (Gaia DR3 vs DR4; with "Start a fresh results list"
off both predictions stand side by side, DR4 rows marked). The list holds only what the first search found at its
site: give the first site a reach that covers the other one too (Site tab, "Reach (km)": the distance between the sites plus the usual reach) before its pick and search, or make the other site's own pick; keep the same search window.

### MAPS

To import a KML file into Google Maps, you must use the Google My Maps platform on a web browser. Standard Google Maps allows you to view these custom maps, but the actual file upload has to take place through the My Maps editor.

- Open the Tool: Navigate directly to Google My Maps in your web browser and ensure you are signed into your Google Account. Or go here: https://www.google.com/maps/d
- Create a Map: Click the Create a New Map button in the top left corner.
- Locate the Import Panel: In the left-hand legend window, find the box labeled Untitled layer and click the Import link directly underneath it.
- Upload Your File: Drag and drop your KML files (maps folder) into the box.



## Contributing

Additions and fixes are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) for forking, branches, the tests, working
with Claude Code (`CLAUDE.md` holds the project notes it reads) and pull requests.

## License

PySyzygos is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any
later version (`GPL-3.0-or-later`). It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See [LICENSE](LICENSE)
for the full text.

The licence covers the code. The data PySyzygos downloads or uses keep their own terms, in particular Gaia DR3
(CC BY-NC 3.0 IGO, see References), and so does the ready-made catalog on Zenodo.

To cite PySyzygos, use [CITATION.cff](CITATION.cff) (GitHub: "Cite this repository") or its Zenodo DOI
[10.5281/zenodo.23149371](https://doi.org/10.5281/zenodo.23149371) (all versions; each release also has its own DOI).

## Acknowledgements

Parts of the code and documentation were developed with the help of Claude (Anthropic), an AI model, using
Claude Code. All results were reviewed and validated by the author, among others against Occult Watcher Cloud
(see [VERIFICATION.md](VERIFICATION.md)). Commits made with this help carry a
`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` line.

Thanks to the IOTA community and the authors of Occult and Occult Watcher Cloud, on whose work and reference
predictions this project builds.

## References
- [Spiceypy] Annex et al., (2020). SpiceyPy: a Pythonic Wrapper for the SPICE Toolkit. Journal of Open Source Software, 5(46), 2050, https://doi.org/10.21105/joss.02050

- [NAIF] https://naif.jpl.nasa.gov/naif

- Acton, C.H.; "Ancillary Data Services of NASA's Navigation and Ancillary Information Facility;" Planetary and Space Science, Vol. 44, No. 1, pp. 65-70, 1996.
DOI 10.1016/0032-0633(95)00107-7
   https://doi.org/10.1016/0032-0633(95)00107-7

- Charles Acton, Nathaniel Bachman, Boris Semenov, Edward Wright; A look toward the future in the handling of space science mission geometry; Planetary and Space Science (2017);
DOI 10.1016/j.pss.2017.02.013
   https://doi.org/10.1016/j.pss.2017.02.013

- [Expl. Suppl.] Urban, S. E., Seidelmann, P. K. (eds.) (2013). Explanatory Supplement to the Astronomical Almanac, 3rd ed. University Science Books, Mill Valley, CA. The chapter on eclipses, transits and occultations: the Besselian fundamental plane and shadow geometry.

- [Meeus] Meeus, J. (1998). Astronomical Algorithms, 2nd ed. (1st ed. 1991). Willmann-Bell, Richmond, VA. Practical recipes for eclipses and their local circumstances.

- [NiceGUI] https://nicegui.io/

### Data

- [Gaia DR3] Gaia Collaboration, Vallenari, A., et al. (2023). Gaia Data Release 3. Summary of the content and survey properties. Astronomy & Astrophysics, 674, A1.
   https://doi.org/10.1051/0004-6361/202243940

- [Gaia] Gaia Collaboration, Prusti, T., et al. (2016). The Gaia mission. Astronomy & Astrophysics, 595, A1.
   https://doi.org/10.1051/0004-6361/201629272

- Gaia acknowledgement, as requested by ESA: "This work has made use of data from the European Space Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium). Funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement."
  Gaia data are distributed under the CC BY-NC 3.0 IGO licence (https://www.cosmos.esa.int/web/gaia-users/license).

- [PySyzygos Gaia catalog] Local G-limited Gaia DR3 catalog in PySyzygos's format (G <= 16, G <= 18), Zenodo.
   https://doi.org/10.5281/zenodo.23113337

- [DE440] Park, R. S., Folkner, W. M., Williams, J. G., Boggs, D. H. (2021). The JPL Planetary and Lunar Ephemerides DE440 and DE441. The Astronomical Journal, 161, 105.
   https://doi.org/10.3847/1538-3881/abd414

- [Horizons] Giorgini, J. D., et al. (1996). JPL's On-Line Solar System Data Service. Bulletin of the American Astronomical Society, 28, 1158. Service: https://ssd.jpl.nasa.gov/horizons/

- [SBDB] JPL Small-Body Database and its APIs (orbital elements, H, G, diameters, albedos): https://ssd.jpl.nasa.gov/tools/sbdb_query.html

- [NEOWISE] Masiero, J. R., et al. (2014). Main-belt asteroids with WISE/NEOWISE: near-infrared albedos. The Astrophysical Journal, 791, 121 (diameters via SBDB; see also the PDS NEOWISE diameters and albedos dataset, Mainzer et al.).
   https://doi.org/10.1088/0004-637X/791/2/121

- [Occultations] Herald, D., Dunham, D. W., et al. Small Bodies Occultations, NASA Planetary Data System, Small
  Bodies Node (V4.0, 2024). https://doi.org/10.26033/ehqs-jp27 , https://sbn.psi.edu/pds/resource/occ.html
  (earlier occultations of an asteroid, shown in the favorites panel).

- [Occult data] Herald, D., Occult (asteroid diameters, magnitudes, binary asteroids, occultation results archive,
  Gaia non-single stars), distributed by IOTA: https://www.occultations.org/sw/occult/ (optional add-on,
  `pysyzygos occult-data`). Magnitudes from: Combined spin orientation and phase function of asteroids, A&A 687, A38
  (2024). Non-single stars from Gaia DR3 Part 3, VizieR I/357.

- [WDS] Mason, B. D., Wycoff, G. L., Hartkopf, W. I., Douglass, G. G., Worley, C. E. (2001). The 2001 US Naval
  Observatory Double Star CD-ROM. I. The Washington Double Star Catalog. The Astronomical Journal, 122, 3466;
  maintained at Georgia State University: https://www.astro.gsu.edu/wds/ (VizieR B/wds).

- [VSX] Watson, C. L., Henden, A. A., Price, A. (2006). The International Variable Star Index (VSX). Society for
  Astronomical Sciences Annual Symposium, 25, 47; AAVSO: https://www.aavso.org/vsx (VizieR B/vsx).

- [Occultation diameters] Herald, D., et al. (2020). Precise astrometry and diameters of asteroids from occultations
  - a data set of observations and their interpretation. Monthly Notices of the Royal Astronomical Society.
  https://arxiv.org/abs/2010.06086

- [Binary asteroids] Johnston, W. R. (2019). Binary Minor Planets Compilation V3.0, NASA Planetary Data System.
  https://doi.org/10.26033/bb68-pw96 ; kept current at Johnston's Archive, "Asteroids with satellites":
  https://www.johnstonsarchive.net/astro/asteroidmoons.html (known moons: "+moon" in the tables, satellite zone on
  the maps).

- [Gaia DR4] Gaia Collaboration (2026), Gaia Data Release 4, ESA/Gaia/DPAC: https://www.cosmos.esa.int/web/gaia/dr4 ;
  the asteroid satellite candidates (astrometric_satellite_detections, astrometric_satellite_phys_model: "+moon?") and
  the exoplanet candidate hosts (gaia_exoplanet_candidates, Gaia Collaboration and Sozzetti 2026: "planet?").

- [OpenStreetMap] Map data © OpenStreetMap contributors, ODbL: https://www.openstreetmap.org/copyright

### Methods

- [Occult] Herald, D., Occult (occultation prediction software, the engine behind Occult Watcher Cloud): http://www.lunar-occultations.com/iota/occult4.htm

- [OWC] Pavlov, H., Occult Watcher Cloud (used for validation): https://cloud.occultwatcher.net

- [MPC observatory codes] Minor Planet Center, list of observatory codes (code, longitude, parallax constants, name),
  downloaded once by the GUI into `data/` (not redistributed): https://minorplanetcenter.net/iau/lists/ObsCodes.html

- [H, G] Bowell, E., et al. (1989). Application of photometric models to asteroids. In: Binzel, R. P., Gehrels, T., Matthews, M. S. (eds.), Asteroids II, University of Arizona Press, pp. 524-556.

- [Diameter from H and albedo] Pravec, P., Harris, A. W. (2007). Binary asteroid population. 1. Angular momentum content. Icarus, 190, 250-259 (D = 1329 km / sqrt(albedo) x 10^(-H/5)).
   https://doi.org/10.1016/j.icarus.2007.02.023

### Software

- [Astropy] Astropy Collaboration, Price-Whelan, A. M., et al. (2022). The Astropy Project: Sustaining and Growing a Community-oriented Open-source Project and the Latest Major Release (v5.0) of the Core Package. The Astrophysical Journal, 935, 167.
   https://doi.org/10.3847/1538-4357/ac7c74

- [astroquery] Ginsburg, A., et al. (2019). astroquery: An Astronomical Web-querying Package in Python. The Astronomical Journal, 157, 98.
   https://doi.org/10.3847/1538-3881/aafc33

- [NumPy] Harris, C. R., et al. (2020). Array programming with NumPy. Nature, 585, 357-362.
   https://doi.org/10.1038/s41586-020-2649-2

- [SciPy] Virtanen, P., et al. (2020). SciPy 1.0: fundamental algorithms for scientific computing in Python. Nature Methods, 17, 261-272.
   https://doi.org/10.1038/s41592-019-0686-2

- [pandas] The pandas development team, pandas-dev/pandas: Pandas (Zenodo): https://doi.org/10.5281/zenodo.3509134

- [Leaflet] Leaflet, an open-source JavaScript library for interactive maps (report and GUI maps): https://leafletjs.com


