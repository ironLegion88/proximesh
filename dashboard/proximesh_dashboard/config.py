"""Arena geometry shown on the map (demonstration-draft values, millimetres).

The real values come from the registration record at the venue; these are
placeholders so the map is drawable before registration exists.

`nodes` lists the mesh nodes the map labels: `{id, label, role, x_mm, y_mm}` with the node ID the frames carry.
Fixed nodes (every role except `car` and `ugv`) have no UWB radio; their positions come from the survey on
`/calibrate` and are written back to the venue file. Vehicles are tracked live, so their position stays null.
"""
import contextlib
import json
import math
import os
import tempfile
from pathlib import Path

ROLES = ("coordinator", "bridge", "relay", "far", "anchor", "lane_ref", "car", "ugv")
VEHICLE_ROLES = ("car", "ugv")
NODE_ID_MIN, NODE_ID_MAX = 1, 239      # IF-WIRE 4.2: 240 and above are reserved

ARENA = {
    "width_mm": 6000, "height_mm": 4000,
    "anchors": [{"id": "A1", "x_mm": 0, "y_mm": 0},
                {"id": "A2", "x_mm": 6000, "y_mm": 0},
                {"id": "A3", "x_mm": 3000, "y_mm": 4000}],
    # Fixed car route (polyline); ROUTE_1D positions are the along-route s in mm.
    "route": {"id": "R1", "points": [[500, 2000], [5500, 2000]]},
    "zone": {"id": "Z1", "x_min_mm": 2500, "x_max_mm": 3500, "y_min_mm": 1000, "y_max_mm": 3000,
             "s_entry_mm": 2000, "s_exit_mm": 3000, "s_stop_line_mm": 1800},
    # PLACEHOLDER positions; IDs follow apps/common/demo_registration.h for the coordinator, car and UGV.
    "nodes": [
        {"id": 1, "label": "Bridge", "role": "bridge", "x_mm": 500, "y_mm": 3500},
        {"id": 2, "label": "Relay 1", "role": "relay", "x_mm": 2000, "y_mm": 3500},
        {"id": 3, "label": "Relay 2", "role": "relay", "x_mm": 4000, "y_mm": 3500},
        {"id": 4, "label": "Far node", "role": "far", "x_mm": 5500, "y_mm": 3000},
        {"id": 5, "label": "Lane ref", "role": "lane_ref", "x_mm": 3000, "y_mm": 1200},
        {"id": 6, "label": "Car", "role": "car", "x_mm": None, "y_mm": None},
        {"id": 7, "label": "Coordinator", "role": "coordinator", "x_mm": 3000, "y_mm": 3500},
        {"id": 30, "label": "UGV", "role": "ugv", "x_mm": None, "y_mm": None},
    ],
}

_REQUIRED = {
    "": ("width_mm", "height_mm", "anchors", "route", "zone"),
    "route": ("id", "points"),
    "zone": ("id", "x_min_mm", "x_max_mm", "y_min_mm", "y_max_mm", "s_entry_mm", "s_exit_mm", "s_stop_line_mm"),
}


# Where ARENA was loaded from; the node survey writes positions back to this file.
_SOURCE: dict = {"path": None}


def _coord(v, what):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{what} must be a number or null")
    return v


def parse_nodes(raw, where: str = "nodes") -> list[dict]:
    """Validate a venue `nodes` list and return it with every key present (positions None when not surveyed)."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"{where} must be a list")
    out, seen = [], set()
    for n in raw:
        if not isinstance(n, dict):
            raise ValueError(f"{where}: every node must be an object")
        nid = n.get("id")
        if isinstance(nid, bool) or not isinstance(nid, int) or not NODE_ID_MIN <= nid <= NODE_ID_MAX:
            raise ValueError(f"{where}: node id {nid!r} must be an integer {NODE_ID_MIN}..{NODE_ID_MAX}")
        if nid in seen:
            raise ValueError(f"{where}: node id {nid} is repeated")
        seen.add(nid)
        if n.get("role") not in ROLES:
            raise ValueError(f"{where}: node {nid} role {n.get('role')!r} is not one of {', '.join(ROLES)}")
        label = str(n.get("label") or f"N{nid}").strip() or f"N{nid}"
        x, y = _coord(n.get("x_mm"), f"{where}: node {nid} x_mm"), _coord(n.get("y_mm"), f"{where}: node {nid} y_mm")
        if (x is None) != (y is None):
            raise ValueError(f"{where}: node {nid} needs both x_mm and y_mm, or neither")
        out.append({"id": nid, "label": label, "role": n["role"], "x_mm": x, "y_mm": y})
    return out


def node_by_id(arena: dict, node_id) -> dict | None:
    return next((n for n in arena.get("nodes") or [] if str(n["id"]) == str(node_id)), None)


def load_arena(path) -> dict:
    """Replace ARENA in place with the geometry in a JSON file (same keys as ARENA above).

    In place, so every module that imported ARENA sees the venue geometry.
    """
    with open(path, encoding="utf-8") as f:
        arena = json.load(f)
    for section, keys in _REQUIRED.items():
        part = arena[section] if section else arena
        missing = [k for k in keys if k not in part]
        if missing:
            raise ValueError(f"{path}: {section or 'arena'} is missing {', '.join(missing)}")
    for a in arena["anchors"]:
        if not {"id", "x_mm", "y_mm"} <= a.keys():
            raise ValueError(f"{path}: every anchor needs id, x_mm and y_mm")
    arena["nodes"] = parse_nodes(arena.get("nodes"), f"{path}: nodes")
    ARENA.clear()
    ARENA.update(arena)
    _SOURCE["path"] = str(path)
    return ARENA


def arena_path() -> str | None:
    """The venue file the geometry was loaded from, or None while the placeholders are in use."""
    return _SOURCE["path"]


def save_node_position(node_id: int, x_mm: float, y_mm: float, path=None) -> dict:
    """Write a surveyed position into the venue file and into ARENA, leaving the rest of the file as it is.

    The file is replaced atomically, so a failure never leaves a half-written venue file. Vehicles are tracked
    live and are refused.
    """
    path = path or _SOURCE["path"]
    if not path:
        raise ValueError("no venue file: start the dashboard with --arena venue.json to save node positions")
    x, y = _coord(x_mm, "x_mm"), _coord(y_mm, "y_mm")
    if x is None or y is None:
        raise ValueError("x_mm and y_mm are required")
    with open(path, encoding="utf-8") as f:
        arena = json.load(f)
    parse_nodes(arena.get("nodes"), f"{path}: nodes")   # refuse to rewrite a file whose nodes are invalid
    node = next((n for n in arena.get("nodes") or [] if n.get("id") == node_id), None)
    if node is None:
        raise ValueError(f"node {node_id} is not in the venue file")
    if node.get("role") in VEHICLE_ROLES:
        raise ValueError(f"node {node_id} is a vehicle: it is tracked live, not surveyed")
    node["x_mm"], node["y_mm"] = round(x), round(y)
    directory = Path(path).resolve().parent
    fd, tmp = tempfile.mkstemp(prefix=".venue-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(arena, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    live = node_by_id(ARENA, node_id)
    if live is not None:
        live["x_mm"], live["y_mm"] = node["x_mm"], node["y_mm"]
    return live or node
