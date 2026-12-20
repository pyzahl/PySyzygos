"""Which side the fundamental plane is drawn from, in the pictures that show it (the moon picture, the chord plot).

The plane (x east, y north, z toward the star) can be looked at from two sides, and both are in print:
- telescope view (default): from the observer toward the star, north up, east LEFT: the sky as a telescope shows it
  (Occult's profile plots, Herald et al. 2020);
- star view: from the star onto the Earth, north up, east RIGHT: like a map of the shadow path (e.g. Buie et al. 2020,
  Fig. 13, by the chords' tilt against Arrokoth's motion).
The choice: env PYSYZYGOS_PLANE_VIEW, else the System tab's setting (gui_state.json 'plane_view' in the data folder,
shared by the search GUI, the Observation Manager and their subprocesses), else telescope. Standard library only.
"""
import json
import os

from pysyzygos.version import __version__  # noqa: F401  (every module records the version it belongs to)

VIEWS = ("telescope", "star")
DEFAULT = "telescope"
ENV = "PYSYZYGOS_PLANE_VIEW"
STATE_KEY = "plane_view"
STATE_FILE = "gui_state.json"
LABELS = {"telescope": "Telescope view (north up, east left)", "star": "Star view (north up, east right)"}
CAPTIONS = {"telescope": "telescope view: north up, east left", "star": "star view: north up, east right"}


def current(folder=None):
    """The view to draw: env PYSYZYGOS_PLANE_VIEW, else gui_state.json's 'plane_view', else 'telescope'.

    folder: str or None, the data folder holding gui_state.json (None: pysyzygos.home.HOME)
    Returns: str, 'telescope' or 'star'
    """
    v = os.environ.get(ENV, "").strip().lower()
    if v in VIEWS:
        return v
    try:
        if folder is None:
            from pysyzygos import home
            folder = home.HOME
        with open(os.path.join(folder, STATE_FILE), encoding="utf-8") as f:
            v = str(json.load(f).get(STATE_KEY) or "")
    except (OSError, ValueError, AttributeError):
        v = ""
    return v if v in VIEWS else DEFAULT


def east(view=None):
    """The screen x direction of east: -1 (left) in the telescope view, +1 (right) in the star view.

    view: str or None, 'telescope' / 'star' (None: current())
    Returns: float, -1.0 or 1.0
    """
    v = view if view in VIEWS else current()
    return -1.0 if v == "telescope" else 1.0


def caption(view=None):
    """A short line naming the view, for the pictures: 'telescope view: north up, east left' or the star view's.

    view: str or None, 'telescope' / 'star' (None: current())
    Returns: str
    """
    return CAPTIONS[view if view in VIEWS else current()]
