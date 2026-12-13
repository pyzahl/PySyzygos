"""refsites.py - published reference stations as optional sites (System tab, "Reference stations").

data/reference_stations.json: groups of stations from published predictions, so our results can be set beside
them site by site. First group: the 18 North American standard stations of IOTA's lunar occultation tables in the
RASC Observer's Handbook (positions to 0.1 deg, height 0). Second: the landing sites of Mars landers and rovers
(site key body "mars", landing_utc = sol 0; mars.py). Added to sites.py as "<prefix><station>" (e.g. "IOTA
Halifax") with the key `reference` = the group's id, so they can be removed again as a group; a site of the same
name that is not marked so is never touched.

Standard library only.
"""
import json
import os

from pysyzygos.home import PKG

FILE = os.path.join(PKG, "data", "reference_stations.json")


def groups():
    """{group id: dict(title, source, note, prefix, stations=[dict(station, lat, lon)])}."""
    with open(FILE, encoding="utf-8") as f:
        return json.load(f)["groups"]


def site_name(group, station):
    return groups()[group]["prefix"] + station["station"]


def site_of(group, station):
    """The sites.py entry of one station: position, height 0 above sea level, marked with its group."""
    g = groups()[group]
    out = dict(lat=float(station["lat"]), lon=float(station["lon"]), ele=0.0,
               name=f"{station['station']} ({g['title']}; {g['note']})", reference=group)
    if g.get("body"):                                     # another planet (mars.py: group mars_landers)
        out["body"] = g["body"]
    if station.get("landing_utc"):                        # sol 0 of the mission (mars.sol)
        out["landing_utc"] = station["landing_utc"]
    return out


def installed(sites, group):
    """Names of this group's stations in sites (only those marked as such)."""
    return [n for n, s in sites.items() if s.get("reference") == group]


def add(sites, group):
    """Add the group's stations to sites (in place); names already used by other sites are skipped.
    Returns (added names, skipped names)."""
    added, skipped = [], []
    for st in groups()[group]["stations"]:
        n = site_name(group, st)
        if n in sites and sites[n].get("reference") != group:
            skipped.append(n)
            continue
        sites[n] = site_of(group, st)
        added.append(n)
    return added, skipped


def remove(sites, group):
    """Remove the group's stations from sites (in place). Returns the removed names."""
    gone = installed(sites, group)
    for n in gone:
        del sites[n]
    return gone
