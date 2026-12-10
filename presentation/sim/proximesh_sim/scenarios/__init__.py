"""Scenario registry: id -> (module, one-line description). Order is the viewer's tab order."""
from __future__ import annotations

import importlib

SCENARIOS = {
    "crossroads": ("crossroads", "SIMULATED: 8 vehicles share one crossing zone; the coordinator is unplugged and restarted"),
    "warehouse": ("warehouse", "SIMULATED: 10 robots, 4 single-lane aisles with a coordinator each; a robot fails in an aisle"),
    "mesh-failure": ("mesh_failure", "ILLUSTRATIVE: 20 fixed nodes send telemetry to a bridge; two relays fail, routes recover"),
    "emergency": ("emergency", "ILLUSTRATIVE: a hazard alert floods the mesh; nearby vehicles stop or avoid the area"),
    "proximity-share": ("proximity_share", "ILLUSTRATIVE: handhelds share files only within 2 m on fresh UWB ranges"),
    "crossroads-city": ("crossroads_city", "SIMULATED: 40 vehicles on a 3 x 3 grid of intersection zones; the centre coordinator is unplugged and restarted"),
    "warehouse-large": ("warehouse_large", "SIMULATED: 40 robots, 12 aisles in two bands with a coordinator each; two robots fail, operators clear the aisles"),
    "mesh-failure-large": ("mesh_failure_large", "ILLUSTRATIVE: about 120 fixed nodes; relays fail, one failure partitions the mesh and it heals"),
    "emergency-large": ("emergency_large", "ILLUSTRATIVE: an 80-node factory floor with two hazards; alerts flood the mesh, vehicles stop or detour, workers evacuate"),
    "proximity-share-large": ("proximity_share_large", "ILLUSTRATIVE: 30 handhelds in a hall share files only within 2 m on fresh UWB ranges; refusals, deliveries, aborts"),
}


def module(sid):
    return importlib.import_module("." + SCENARIOS[sid][0], __name__)


def run(sid, seed):
    """Run one scenario and return its trace object."""
    return module(sid).run(seed).trace()
