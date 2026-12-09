import json
import pathlib

import pytest

from proximesh_dashboard import config

EXAMPLE = pathlib.Path(__file__).resolve().parents[1] / "arena.example.json"


@pytest.fixture
def restore_arena():
    saved = json.loads(json.dumps(config.ARENA))
    yield
    config.ARENA.clear()
    config.ARENA.update(saved)


def test_example_matches_defaults(restore_arena):
    assert json.loads(EXAMPLE.read_text(encoding="utf-8")) == config.ARENA


def test_load_replaces_in_place(tmp_path, restore_arena):
    arena = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    arena["anchors"][0]["x_mm"] = 123
    arena["zone"]["s_stop_line_mm"] = 3000
    f = tmp_path / "venue.json"
    f.write_text(json.dumps(arena), encoding="utf-8")
    same = config.ARENA
    config.load_arena(f)
    assert same is config.ARENA
    assert config.ARENA["anchors"][0]["x_mm"] == 123
    assert config.ARENA["zone"]["s_stop_line_mm"] == 3000


def test_load_rejects_missing_keys(tmp_path, restore_arena):
    arena = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    del arena["zone"]["s_exit_mm"]
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(arena), encoding="utf-8")
    with pytest.raises(ValueError, match="s_exit_mm"):
        config.load_arena(f)
    assert "s_exit_mm" in config.ARENA["zone"]
