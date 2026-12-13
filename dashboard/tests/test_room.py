import json
import pathlib
import re

import pytest
from fastapi.testclient import TestClient

from proximesh_dashboard import config
from proximesh_dashboard.app import create_app
from proximesh_dashboard.events import EventFactory
from proximesh_dashboard.ingest.mock import MockSource
from proximesh_dashboard.recorder import Recorder

DASH = pathlib.Path(__file__).resolve().parents[1]
EXAMPLE = DASH / "arena.example.json"
VENUE = DASH / "venue.json"
ZONE_CONFIG = DASH.parent / "apps" / "coordinator" / "main" / "zone_config.h"

WALLS = [[0, 0], [6000, 0], [6000, 4000], [0, 4000]]


@pytest.fixture
def restore_arena():
    saved = json.loads(json.dumps(config.ARENA))
    src = config._SOURCE["path"]
    yield
    config.ARENA.clear()
    config.ARENA.update(saved)
    config._SOURCE["path"] = src


def write(tmp_path, room):
    arena = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    if room is not None:
        arena["room"] = room
    f = tmp_path / "venue.json"
    f.write_text(json.dumps(arena), encoding="utf-8")
    return f


def test_absent_room_is_none():
    assert config.parse_room(None) is None


def test_rectangles_become_polygons_and_polygons_are_kept():
    room = config.parse_room({"walls": WALLS, "items": [
        {"kind": "table", "label": " Arena ", "x_min_mm": 100, "y_min_mm": 200, "x_max_mm": 300, "y_max_mm": 500},
        {"kind": "pillar", "points": [[0, 0], [100, 0], [50, 80.5]]}]})
    assert room["walls"] == WALLS
    assert room["items"][0] == {"kind": "table", "label": "Arena",
                                "points": [[100, 200], [300, 200], [300, 500], [100, 500]]}
    assert room["items"][1] == {"kind": "pillar", "label": "", "points": [[0, 0], [100, 0], [50, 80.5]]}
    assert config.parse_room({"walls": WALLS}) == {"walls": WALLS, "items": []}


def test_every_kind_is_accepted():
    items = [{"kind": k, "points": [[0, 0], [1, 0], [1, 1]]} for k in config.ROOM_KINDS]
    assert [i["kind"] for i in config.parse_room({"walls": WALLS, "items": items})["items"]] == list(config.ROOM_KINDS)


@pytest.mark.parametrize("bad, text", [
    ([], "must be an object"),
    ({"walls": WALLS, "doors": []}, "unknown key doors"),
    ({"items": []}, "needs walls"),
    ({"walls": [[0, 0], [1, 1]]}, "at least 3"),
    ({"walls": [[0, 0], [1, 1], [2]]}, r"\[x, y\]"),
    ({"walls": [[0, 0], [1, 1], ["2", 0]]}, "number"),
    ({"walls": [[0, 0], [1, 1], [True, 0]]}, "number"),
    ({"walls": [[0, 0], [1, 1], [None, 0]]}, "number"),
    ({"walls": WALLS, "items": {}}, "items must be a list"),
    ({"walls": WALLS, "items": [5]}, "object"),
    ({"walls": WALLS, "items": [{"kind": "sofa", "points": WALLS}]}, "kind"),
    ({"walls": WALLS, "items": [{"kind": "table", "points": WALLS, "colour": "red"}]}, "unknown key colour"),
    ({"walls": WALLS, "items": [{"kind": "table", "label": 3, "points": WALLS}]}, "label"),
    ({"walls": WALLS, "items": [{"kind": "table"}]}, "either points or"),
    ({"walls": WALLS, "items": [{"kind": "table", "points": WALLS, "x_min_mm": 0}]}, "either points or"),
    ({"walls": WALLS, "items": [{"kind": "table", "x_min_mm": 0, "y_min_mm": 0, "x_max_mm": 1}]}, "rectangle needs"),
    ({"walls": WALLS, "items": [{"kind": "table", "x_min_mm": 5, "y_min_mm": 0, "x_max_mm": 1, "y_max_mm": 1}]},
     "x_min_mm < x_max_mm"),
    ({"walls": WALLS, "items": [{"kind": "door", "points": [[0, 0], [1, 0]]}]}, "at least 3"),
])
def test_bad_rooms_are_refused(bad, text):
    with pytest.raises(ValueError, match=text):
        config.parse_room(bad)


def test_load_keeps_the_room_and_drops_an_old_one(tmp_path, restore_arena):
    config.load_arena(write(tmp_path, {"walls": WALLS, "items": [
        {"kind": "door", "label": "Door", "x_min_mm": 0, "y_min_mm": 0, "x_max_mm": 100, "y_max_mm": 900}]}))
    assert config.ARENA["room"]["items"][0]["points"][2] == [100, 900]
    config.load_arena(write(tmp_path, None))
    assert "room" not in config.ARENA


def test_a_bad_room_leaves_the_loaded_geometry_alone(tmp_path, restore_arena):
    before = json.loads(json.dumps(config.ARENA))
    with pytest.raises(ValueError, match="room"):
        config.load_arena(write(tmp_path, {"walls": WALLS, "items": [{"kind": "sofa", "points": WALLS}]}))
    assert config.ARENA == before


def test_api_config_carries_the_room(tmp_path, restore_arena):
    config.load_arena(write(tmp_path, {"walls": WALLS}))
    app = create_app(MockSource(seed=1, speed=500, loop=False), EventFactory("S-room", "MOCK", "mock"),
                     Recorder(tmp_path, "S-room"))
    with TestClient(app) as c:
        assert c.get("/api/config").json()["room"] == {"walls": WALLS, "items": []}


def test_lab_venue_loads_and_keeps_the_built_zone(restore_arena):
    arena = config.load_arena(VENUE)
    z = arena["zone"]
    built = re.search(r"\.x_min_mm = (\d+), \.x_max_mm = (\d+), \.y_min_mm = (\d+), \.y_max_mm = (\d+)",
                      ZONE_CONFIG.read_text(encoding="utf-8"))
    assert [z["x_min_mm"], z["x_max_mm"], z["y_min_mm"], z["y_max_mm"]] == [int(v) for v in built.groups()]
    (sx, sy), (ex, ey) = arena["route"]["points"]
    assert sy == ey and z["y_min_mm"] < sy < z["y_max_mm"]                     # straight along +x through the square
    assert z["s_entry_mm"] == z["x_min_mm"] - sx and z["s_exit_mm"] == z["x_max_mm"] - sx
    assert z["s_entry_mm"] - z["s_stop_line_mm"] > 688                          # X-02 stop gap
    assert ex - sx > z["s_exit_mm"]                                             # the lane runs on past the exit
    vehicles = [n for n in arena["nodes"] if n["role"] in ("car", "ugv")]
    assert vehicles and all(n["x_mm"] is None and n["y_mm"] is None for n in vehicles)  # placed by their own estimates
    placed = [(n["x_mm"], n["y_mm"]) for n in arena["nodes"] if n["x_mm"] is not None]
    xs = [p[0] for p in arena["room"]["walls"]]
    ys = [p[1] for p in arena["room"]["walls"]]
    for x, y in [(sx, sy), (ex, ey)] + [(a["x_mm"], a["y_mm"]) for a in arena["anchors"]] + placed:
        assert min(xs) < x < max(xs) and min(ys) < y < max(ys)
