"""Node survey on /calibrate: fixes from ranging blocks, capture, and saving into the venue file."""
import json
import math
import pathlib
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from proximesh_dashboard import config
from proximesh_dashboard.calibrate import survey as sv
from tests.test_calibrate_page import TAG_Z, TRUE, build

EXAMPLE = pathlib.Path(__file__).resolve().parents[1] / "arena.example.json"
ANCHORS = [{"mac": m, "x": x, "y": y, "z": z, "bias": b} for m, (x, y, z, b) in TRUE.items()]


def ranges_at(x, y, noise=None):
    out = {}
    for m, (ax, ay, az, b) in TRUE.items():
        out[m] = math.hypot(math.hypot(x - ax, y - ay), az - TAG_Z) + b + (noise or {}).get(m, 0.0)
    return out


def block(x, y, noise=None, drop=()):
    return (0.0, [SimpleNamespace(peer=m, ok=m not in drop, range_mm=round(r * 1000))
                  for m, r in ranges_at(x, y, noise).items()])


@pytest.fixture
def restore_arena():
    saved = json.loads(json.dumps(config.ARENA))
    src = config._SOURCE["path"]
    yield
    config.ARENA.clear()
    config.ARENA.update(saved)
    config._SOURCE["path"] = src


# ---- fixes ----
def test_solve_fix_recovers_the_tag_position_and_removes_anchor_bias():
    x, y, rms = sv.solve_fix(ANCHORS, ranges_at(1.7, 1.2), TAG_Z)
    assert (x, y) == (pytest.approx(1.7, abs=0.005), pytest.approx(1.2, abs=0.005))
    assert rms < 0.005


def test_solve_fix_needs_three_ranging_anchors():
    r = ranges_at(1.0, 1.0)
    del r[3]
    assert sv.solve_fix(ANCHORS, r, TAG_Z) is None
    assert sv.solve_fix([], r, TAG_Z) is None
    bad = [dict(a, x=math.nan) if a["mac"] == 1 else a for a in ANCHORS]
    assert sv.solve_fix(bad, ranges_at(1, 1), TAG_Z) is None


def test_fixes_from_blocks_drops_short_and_inconsistent_blocks():
    blocks = [block(2.0, 1.5), block(2.0, 1.5, drop=(2,)), block(2.0, 1.5, noise={1: 5.0})]
    fixes, dropped = sv.fixes_from_blocks(blocks, ANCHORS, TAG_Z)
    assert len(fixes) == 1 and dropped == 2         # two anchors only; and one range 5 m off (with three anchors only a gross error shows in the rms)


def test_summary_is_mean_and_spread_in_millimetres():
    fixes = [(2.00 + d, 1.50, 0.01) for d in (-0.02, -0.01, 0.0, 0.01, 0.02)]
    s = sv.summarize(fixes, 6)
    assert (s["x_mm"], s["y_mm"], s["n_fixes"], s["n_blocks"]) == (2000.0, 1500.0, 5, 6)
    assert s["sd_x_mm"] == pytest.approx(15.8, abs=0.1) and s["sd_y_mm"] == 0
    assert s["spread_mm"] == s["sd_x_mm"] and s["ok"] is True and s["reason"] == ""


def test_summary_flags_too_few_fixes_a_wide_spread_and_nothing():
    few = sv.summarize([(1.0, 1.0, 0.0)] * 3, 3)
    assert few["ok"] is False and "only 3 fixes" in few["reason"]
    wide = sv.summarize([(1.0 + 0.4 * (i % 2), 1.0, 0.0) for i in range(10)], 10)
    assert wide["ok"] is False and "spread" in wide["reason"]
    none = sv.summarize([], 4)
    assert none["x_mm"] is None and none["ok"] is False


# ---- through the page's API with a fake tag ----
def survey_app(tmp_path, pin="1234", with_venue=True, **kw):
    app, rec, cal, tag, car, opened = build(str(tmp_path), pin=pin, **kw)
    cal.cfg["anchors"] = [{"mac": f"0x{m:04x}", "x": x, "y": y, "z": z, "bias": b} for m, (x, y, z, b) in TRUE.items()]
    venue = tmp_path / "venue.json"
    venue.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    if with_venue:
        config.load_arena(venue)
    return app, rec, cal, tag, venue


def test_survey_lists_fixed_nodes_only_and_reports_the_venue_file(tmp_path, restore_arena):
    app, rec, cal, tag, venue = survey_app(tmp_path)
    with TestClient(app) as c:
        sv_state = c.get("/api/cal/state").json()["survey"]
    rec.close()
    assert {n["role"] for n in sv_state["nodes"]}.isdisjoint({"car", "ugv"})
    assert sv_state["venue_file"] == "venue.json" and sv_state["anchors_source"] == "loaded config"
    assert [a["mac"] for a in sv_state["anchors"]] == ["0x0001", "0x0002", "0x0003"]
    assert sv_state["limits"] == {"min_fixes": 5, "max_spread_mm": 150.0}


def test_capture_then_save_writes_the_node_position(tmp_path, restore_arena):
    app, rec, cal, tag, venue = survey_app(tmp_path)
    with TestClient(app) as c:
        assert c.post("/api/cal/survey/capture", json={"node": 2}).status_code == 400          # no tag yet
        assert c.post("/api/cal/tag/connect", json={"port": "TAG1", "pin": "1234"}).status_code == 200
        tag.pos = (2.0, 1.5)
        time.sleep(0.3)
        live = c.get("/api/cal/state").json()["survey"]["live_fix"]
        assert live and abs(live["x_mm"] - 2000) < 120 and abs(live["y_mm"] - 1500) < 120
        assert c.post("/api/cal/survey/capture", json={"node": 99, "secs": 0.5}).status_code == 400
        assert c.post("/api/cal/survey/capture", json={"node": 6, "secs": 0.5}).status_code == 400   # the car is live
        r = c.post("/api/cal/survey/capture", json={"node": 2, "secs": 1.0})
        assert r.status_code == 200, r.text
        cap = r.json()
        assert abs(cap["x_mm"] - 2000) < 60 and abs(cap["y_mm"] - 1500) < 60
        assert cap["n_fixes"] >= sv.MIN_FIXES and cap["spread_mm"] < 100 and cap["ok"] and not cap["saved"]
        assert cap["label"] == "Relay 1" and cap["anchors_source"] == "loaded config"
        before = venue.read_text(encoding="utf-8")
        assert c.post("/api/cal/survey/save", json={"node": 2}).status_code == 403
        assert c.post("/api/cal/survey/save", json={"node": 2, "pin": "no"}).status_code == 403
        assert venue.read_text(encoding="utf-8") == before                                    # nothing written yet
        r = c.post("/api/cal/survey/save", json={"node": 2, "pin": "1234"})
        assert r.status_code == 200, r.text
        assert r.json()["venue_file"] == "venue.json"
        on_disk = {n["id"]: n for n in json.loads(venue.read_text(encoding="utf-8"))["nodes"]}
        assert (on_disk[2]["x_mm"], on_disk[2]["y_mm"]) == (round(cap["x_mm"]), round(cap["y_mm"]))
        assert (on_disk[3]["x_mm"], on_disk[3]["y_mm"]) == (4000, 3500)                       # others untouched
        st = c.get("/api/cal/state").json()["survey"]
        assert st["captures"]["2"]["saved"] is True
        assert [n for n in st["nodes"] if n["id"] == 2][0]["x_mm"] == round(cap["x_mm"])
        assert c.get("/api/snapshot").json()["venue_nodes"]                                   # the map sees the new position
        assert c.post("/api/cal/survey/clear", json={"node": 2}).status_code == 200
        assert c.get("/api/cal/state").json()["survey"]["captures"] == {}
    rec.close()


def test_save_needs_a_capture_a_good_spread_or_force_and_a_venue_file(tmp_path, restore_arena):
    app, rec, cal, tag, venue = survey_app(tmp_path)
    with TestClient(app) as c:
        assert c.post("/api/cal/survey/save", json={"node": 2, "pin": "1234"}).status_code == 400   # nothing captured
        cal.survey_caps[2] = {"node": 2, "x_mm": 2000.0, "y_mm": 1500.0, "ok": False, "reason": "spread 300 mm",
                              "saved": False, "n_fixes": 9}
        r = c.post("/api/cal/survey/save", json={"node": 2, "pin": "1234"})
        assert r.status_code == 409 and "spread 300 mm" in r.text
        assert c.post("/api/cal/survey/save", json={"node": 2, "pin": "1234", "force": True}).status_code == 200
        cal.survey_caps[3] = {"node": 3, "x_mm": None, "y_mm": None, "ok": False, "reason": "none", "saved": False}
        assert c.post("/api/cal/survey/save", json={"node": 3, "pin": "1234", "force": True}).status_code == 400
    rec.close()
    config._SOURCE["path"] = None                                                              # started without --arena
    app, rec, cal, tag, venue = survey_app(tmp_path, with_venue=False)
    config._SOURCE["path"] = None
    with TestClient(app) as c:
        assert c.get("/api/cal/state").json()["survey"]["venue_file"] is None
        cal.survey_caps[2] = {"node": 2, "x_mm": 1.0, "y_mm": 1.0, "ok": True, "reason": "", "saved": False}
        r = c.post("/api/cal/survey/save", json={"node": 2, "pin": "1234"})
        assert r.status_code == 400 and "--arena" in r.text
    rec.close()


def test_survey_is_off_without_a_pin_and_in_mock(tmp_path, restore_arena):
    app, rec, cal, tag, venue = survey_app(tmp_path, pin=None)
    with TestClient(app) as c:
        assert c.post("/api/cal/survey/save", json={"node": 2}).status_code == 403
    rec.close()
    app, rec, cal, tag, venue = survey_app(tmp_path, enabled=False)
    with TestClient(app) as c:
        assert c.post("/api/cal/survey/capture", json={"node": 2}).status_code == 503
        assert c.post("/api/cal/survey/save", json={"node": 2, "pin": "1234"}).status_code == 503
    rec.close()


def test_capture_needs_three_anchors_with_positions(tmp_path, restore_arena):
    app, rec, cal, tag, venue = survey_app(tmp_path)
    cal.cfg["anchors"] = cal.cfg["anchors"][:2]
    with TestClient(app) as c:
        assert c.post("/api/cal/tag/connect", json={"port": "TAG1", "pin": "1234"}).status_code == 200
        r = c.post("/api/cal/survey/capture", json={"node": 2, "secs": 0.3})
        assert r.status_code == 400 and "3 anchors" in r.text
    rec.close()
