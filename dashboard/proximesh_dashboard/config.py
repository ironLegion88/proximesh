"""Arena geometry shown on the map (demonstration-draft values, millimetres).

The real values come from the registration record at the venue; these are
placeholders so the map is drawable before registration exists.

`nodes` lists the mesh nodes the map labels: `{id, label, role, x_mm, y_mm}` with the node ID the frames carry.
Fixed nodes (every role except `car` and `ugv`) have no UWB radio; their positions come from the survey on
`/calibrate` and are written back to the venue file. Vehicles are tracked live, so their position stays null.

`room` (optional) is the venue's floor plan in the same zone frame: `walls`, a polygon of `[x, y]` points, and
`items`, the furniture and fixtures, each `{kind, label}` with either a rectangle (`x_min_mm` .. `y_max_mm`) or a
polygon (`points`). The map draws it under everything else; nothing else reads it.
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
ROOM_KINDS = ("table", "bench", "shelf", "door", "window", "pillar")
_RECT_KEYS = ("x_min_mm", "y_min_mm", "x_max_mm", "y_max_mm")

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


def _points(raw, what, least):
    if not isinstance(raw, list) or len(raw) < least:
        raise ValueError(f"{what} must be a list of at least {least} [x, y] points")
    out = []
    for p in raw:
        if not isinstance(p, list) or len(p) != 2:
            raise ValueError(f"{what}: every point must be [x, y]")
        x, y = (_coord(v, f"{what}: point") for v in p)
        if x is None or y is None:
            raise ValueError(f"{what}: point coordinates must be numbers")
        out.append([x, y])
    return out


def parse_room(raw, where: str = "room") -> dict | None:
    """Validate a venue `room` and return it with every item as a polygon: `{walls, items: [{kind, label, points}]}`.

    Rectangles become their four corners, so the map draws one shape. Unknown keys are refused, so a typo is not
    silently left off the map.
    """
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"{where} must be an object")
    extra = set(raw) - {"walls", "items"}
    if extra:
        raise ValueError(f"{where}: unknown key {', '.join(sorted(extra))}")
    if "walls" not in raw:
        raise ValueError(f"{where} needs walls")
    walls = _points(raw["walls"], f"{where}: walls", 3)
    items = raw.get("items", [])
    if not isinstance(items, list):
        raise ValueError(f"{where}: items must be a list")
    out = []
    for i, it in enumerate(items):
        what = f"{where}: item {i}"
        if not isinstance(it, dict):
            raise ValueError(f"{what} must be an object")
        extra = set(it) - {"kind", "label", "points", *_RECT_KEYS}
        if extra:
            raise ValueError(f"{what}: unknown key {', '.join(sorted(extra))}")
        if it.get("kind") not in ROOM_KINDS:
            raise ValueError(f"{what}: kind {it.get('kind')!r} is not one of {', '.join(ROOM_KINDS)}")
        label = it.get("label", "")
        if not isinstance(label, str):
            raise ValueError(f"{what}: label must be text")
        rect = [k for k in _RECT_KEYS if k in it]
        if ("points" in it) == bool(rect):
            raise ValueError(f"{what} needs either points or x_min_mm, y_min_mm, x_max_mm and y_max_mm")
        if rect:
            if len(rect) != 4:
                raise ValueError(f"{what}: a rectangle needs x_min_mm, y_min_mm, x_max_mm and y_max_mm")
            x0, y0, x1, y1 = (_coord(it[k], f"{what}: {k}") for k in _RECT_KEYS)
            if None in (x0, y0, x1, y1) or not (x0 < x1 and y0 < y1):
                raise ValueError(f"{what}: the rectangle needs numbers with x_min_mm < x_max_mm and y_min_mm < y_max_mm")
            pts = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
        else:
            pts = _points(it["points"], f"{what}: points", 3)
        out.append({"kind": it["kind"], "label": label.strip(), "points": pts})
    return {"walls": walls, "items": out}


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
    room = parse_room(arena.pop("room", None), f"{path}: room")
    if room is not None:
        arena["room"] = room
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
