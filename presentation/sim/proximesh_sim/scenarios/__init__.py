"""Scenario registry: id -> (module, one-line description). Order is the viewer's tab order."""
from __future__ import annotations

import importlib

SCENARIOS = {
    "crossroads": ("crossroads", "SIMULATED: 8 vehicles share one crossing zone; the coordinator is unplugged and restarted"),
}


def module(sid):
    return importlib.import_module("." + SCENARIOS[sid][0], __name__)


def run(sid, seed):
    """Run one scenario and return its trace object."""
    return module(sid).run(seed).trace()
