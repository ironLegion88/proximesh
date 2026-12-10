import json
import pathlib

import pytest

from proximesh_dashboard import config
from proximesh_dashboard.geometry import route_at, route_length

EXAMPLE = pathlib.Path(__file__).resolve().parents[1] / "arena.example.json"


@pytest.fixture
def restore_arena():
    saved = json.loads(json.dumps(config.ARENA))
    src = config._SOURCE["path"]
    yield
    config.ARENA.clear()
    config.ARENA.update(saved)
    config._SOURCE["path"] = src


def venue(tmp_path, nodes="keep"):
    arena = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    if nodes != "keep":
        arena["nodes"] = nodes
    f = tmp_path / "venue.json"
    f.write_text(json.dumps(arena), encoding="utf-8")
    return f


def test_example_nodes_parse_and_use_the_demo_ids():
    nodes = config.parse_nodes(json.loads(EXAMPLE.read_text(encoding="utf-8"))["nodes"])
    by_role = {n["role"]: n["id"] for n in nodes}
    assert (by_role["coordinator"], by_role["car"], by_role["ugv"]) == (7, 6, 30)
    assert {n["role"] for n in nodes} <= set(config.ROLES)
    assert all(n["x_mm"] is None for n in nodes if n["role"] in config.VEHICLE_ROLES)


def test_parse_fills_defaults_and_keeps_positions():
    out = config.parse_nodes([{"id": 3, "role": "relay", "x_mm": 100, "y_mm": 200.5},
                              {"id": 4, "label": " Far ", "role": "far"}])
    assert out[0] == {"id": 3, "label": "N3", "role": "relay", "x_mm": 100, "y_mm": 200.5}
    assert out[1] == {"id": 4, "label": "Far", "role": "far", "x_mm": None, "y_mm": None}
    assert config.parse_nodes(None) == []


@pytest.mark.parametrize("bad, text", [
    ("x", "must be a list"),
    ([5], "object"),
    ([{"id": 0, "role": "relay"}], "id"),
    ([{"id": 240, "role": "relay"}], "id"),
    ([{"id": True, "role": "relay"}], "id"),
    ([{"id": "3", "role": "relay"}], "id"),
    ([{"id": 3, "role": "router"}], "role"),
    ([{"id": 3, "role": "relay"}, {"id": 3, "role": "far"}], "repeated"),
    ([{"id": 3, "role": "relay", "x_mm": 5}], "both x_mm and y_mm"),
    ([{"id": 3, "role": "relay", "x_mm": "5", "y_mm": 1}], "number"),
    ([{"id": 3, "role": "relay", "x_mm": float("nan"), "y_mm": 1}], "number"),
])
def test_parse_rejects(bad, text):
    with pytest.raises(ValueError, match=text):
        config.parse_nodes(bad)


def test_load_arena_reads_nodes_and_remembers_the_file(tmp_path, restore_arena):
    f = venue(tmp_path, [{"id": 9, "label": "Relay", "role": "relay", "x_mm": 1000, "y_mm": 2000}])
    same = config.ARENA
    config.load_arena(f)
    assert same is config.ARENA
    assert config.ARENA["nodes"] == [{"id": 9, "label": "Relay", "role": "relay", "x_mm": 1000, "y_mm": 2000}]
    assert config.arena_path() == str(f)


def test_venue_without_nodes_still_loads_anchors(tmp_path, restore_arena):
    arena = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    del arena["nodes"]
    f = tmp_path / "old.json"
    f.write_text(json.dumps(arena), encoding="utf-8")
    config.load_arena(f)
    assert config.ARENA["nodes"] == []
    assert len(config.ARENA["anchors"]) == 3


def test_load_arena_reports_bad_nodes(tmp_path, restore_arena):
    f = venue(tmp_path, [{"id": 3, "role": "router"}])
    with pytest.raises(ValueError, match="venue.json: nodes"):
        config.load_arena(f)


def test_save_node_position_updates_file_and_arena(tmp_path, restore_arena):
    f = venue(tmp_path)
    config.load_arena(f)
    node = config.save_node_position(2, 1234.4, 987.6)
    assert (node["x_mm"], node["y_mm"]) == (1234, 988)
    assert config.node_by_id(config.ARENA, 2)["x_mm"] == 1234
    on_disk = json.loads(f.read_text(encoding="utf-8"))
    assert [(n["x_mm"], n["y_mm"]) for n in on_disk["nodes"] if n["id"] == 2] == [(1234, 988)]
    # everything else in the file is untouched
    original = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert {k: v for k, v in on_disk.items() if k != "nodes"} == {k: v for k, v in original.items() if k != "nodes"}
    assert [n for n in on_disk["nodes"] if n["id"] != 2] == [n for n in original["nodes"] if n["id"] != 2]
    assert not list(tmp_path.glob(".venue-*"))


def test_save_node_position_refusals(tmp_path, restore_arena):
    config._SOURCE["path"] = None
    with pytest.raises(ValueError, match="no venue file"):
        config.save_node_position(2, 1, 1)
    f = venue(tmp_path)
    config.load_arena(f)
    before = f.read_text(encoding="utf-8")
    for args, text in [((99, 1, 1), "not in the venue"), ((6, 1, 1), "vehicle"),
                       ((2, None, 1), "required"), ((2, float("inf"), 1), "number")]:
        with pytest.raises(ValueError, match=text):
            config.save_node_position(*args)
    assert f.read_text(encoding="utf-8") == before


def test_route_length_and_mapping():
    pts = [[0, 0], [1000, 0], [1000, 500]]
    assert route_length(pts) == 1500
    a = route_at(pts, 400)
    assert (a["x_mm"], a["y_mm"], a["ang_rad"], a["clamped"]) == (400, 0, 0, False)
    b = route_at(pts, 1250)
    assert (b["x_mm"], b["y_mm"]) == (1000, 250)
    assert b["ang_rad"] == pytest.approx(1.5707963)
    assert route_at(pts, 1000)["x_mm"] == 1000                      # the corner belongs to the first segment


def test_route_mapping_clamps_and_skips_degenerate_input():
    pts = [[0, 0], [0, 0], [1000, 0]]                               # repeated point: zero-length segment
    assert route_at(pts, 500)["x_mm"] == 500
    lo, hi = route_at(pts, -50), route_at(pts, 5000)
    assert (lo["x_mm"], lo["clamped"], hi["x_mm"], hi["clamped"]) == (0, True, 1000, True)
    assert route_at([[0, 0]], 10) is None and route_at([], 10) is None
    assert route_at(pts, None) is None and route_at(pts, float("nan")) is None
