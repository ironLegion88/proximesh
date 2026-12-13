"""Read-only analysis of the 2026-12-11 dashboard recordings for the final report.

    python analysis_recordings.py [RECORDINGS_DIR]

RECORDINGS_DIR defaults to dashboard/recordings in this repository. The raw JSONL files are large and
git-ignored, so they stay on the recording laptop; this script writes the derived numbers to
data-recordings.json next to it, and the report reads only that file. Nothing is written to the
recordings directory.

Sessions used (dashboard session ids, UTC):
  L-20261211T090051Z  ring session, relays R1 and R2 on, allowed-link lists in force
  L-20261211T100303Z  arena demonstration, R1 and R2 off, bridge links set to "all"
  tag-demo.jsonl      the UGV-side tag runner log written during the demonstration

In the ring session the car stood on its start mark (s = 0) throughout, so its ROUTE_1D estimates there
are a stationary test against a known position.

The bridge streams every received copy of a mesh frame to the host before its own duplicate check, so
the event counts include flood copies. Distinct reports are counted here by their content
(coordinator heartbeats by epoch and hb_seq; positions by x, y, sigma and reported age).
"""
import collections
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
REC = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "dashboard" / "recordings"
RING, DEMO, TAG = "events-L-20261211T090051Z.jsonl", "events-L-20261211T100303Z.jsonl", "tag-demo.jsonl"
SESSIONS = ["events-L-20261211T081354Z.jsonl", "events-L-20261211T082421Z.jsonl", RING, DEMO]


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def events(name):
    with open(REC / name, encoding="utf-8") as f:
        for line in f:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def session_summary(name):
    n, types, nodes, hops = 0, collections.Counter(), set(), collections.Counter()
    t0 = t1 = None
    for e in events(name):
        n += 1
        types[e["type"]] += 1
        src = e["source"]
        if src.get("node_id") is not None and e["type"] in ("node.status", "node.neighbors", "pose.est", "zone.state"):
            nodes.add(src["node_id"])
        if src["via"].get("hops") is not None:
            hops[src["via"]["hops"]] += 1
        w = e["time"]["host_rx_mono_ns"]
        t0 = w if t0 is None else t0
        t1 = w
    return {"file": name, "events": n, "duration_s": round((t1 - t0) / 1e9, 1), "types": dict(types),
            "nodes": sorted(nodes), "hop_copies": {str(k): v for k, v in sorted(hops.items())}}


def mesh_session(name):
    """Per-origin hop counts, coordinator heartbeat delivery, link quality, and the position streams."""
    hop_by_origin = collections.defaultdict(collections.Counter)
    hb = collections.Counter()
    links = collections.defaultdict(lambda: {"rssi": [], "pdr": []})
    zone_states, health = collections.Counter(), collections.defaultdict(collections.Counter)
    run_enable = collections.Counter()
    pos = collections.defaultdict(dict)  # node -> key -> (first_rx_s, status, x, y, hops-list)
    t0 = None
    for e in events(name):
        t, src = e["type"], e["source"]
        mono = e["time"]["host_rx_mono_ns"] / 1e9
        t0 = mono if t0 is None else t0
        h = src["via"].get("hops")
        if src.get("node_id") is not None and h is not None and t != "ingest.unknown":
            hop_by_origin[src["node_id"]][h] += 1
        p = e.get("payload") or {}
        if t == "zone.state":
            hb[(p["epoch"], p["hb_seq"])] += 1
            zone_states[p["state"]] += 1
            run_enable[bool(p.get("run_enable"))] += 1
            for entry in p.get("health") or []:
                health[entry["node"]][entry["health"]] += 1
        elif t == "node.neighbors":
            for entry in p.get("entries") or []:
                if entry.get("hops") == 1 and entry.get("rssi_dbm") is not None:
                    k = f'{p["node"]}->{entry["node"]}'
                    links[k]["rssi"].append(entry["rssi_dbm"])
                    if entry.get("pdr") is not None:
                        links[k]["pdr"].append(entry["pdr"])
        elif t == "pose.est":
            key = (p.get("x_mm"), p.get("y_mm"), p.get("sigma_mm"), e["time"].get("age_reported_ms"))
            d = pos[src["node_id"]]
            if key not in d:
                d[key] = [round(mono - t0, 3), e["quality"]["status"], p.get("x_mm"), p.get("y_mm"), p.get("mode"), 0,
                          e["time"].get("age_reported_ms")]
            d[key][5] += 1
    out = {"hops_by_origin": {str(k): {str(h): c for h, c in sorted(v.items())} for k, v in sorted(hop_by_origin.items())},
           "min_hops_by_origin": {str(k): min(v) for k, v in sorted(hop_by_origin.items())}}
    if hb:
        by_epoch = collections.defaultdict(list)
        for (ep, s) in hb:
            by_epoch[ep].append(s)
        expected = sum(max(v) - min(v) + 1 for v in by_epoch.values())
        out["heartbeat"] = {"events": sum(hb.values()), "distinct": len(hb), "expected": expected,
                            "epochs": sorted(by_epoch), "delivered_frac": round(len(hb) / expected, 4),
                            "copies": {str(k): v for k, v in sorted(collections.Counter(hb.values()).items())}}
    out["zone_states"] = dict(zone_states)
    out["run_enable"] = {str(k): v for k, v in run_enable.items()}
    out["coordinator_health"] = {str(k): {str(h): c for h, c in sorted(v.items())} for k, v in sorted(health.items())}
    out["links"] = {k: {"rssi_med": statistics.median(v["rssi"]),
                        "pdr_med": round(statistics.median(v["pdr"]), 3) if v["pdr"] else None, "n": len(v["rssi"])}
                    for k, v in sorted(links.items())}
    streams = {}
    for node, d in sorted(pos.items()):
        recs = sorted(d.values())
        if len(recs) < 2:
            continue
        span = recs[-1][0] - recs[0][0]
        st = collections.Counter(r[1] for r in recs)
        ages = [r[6] for r in recs if r[6] is not None]
        streams[str(node)] = {"mode": recs[0][4], "events": sum(r[5] for r in recs), "distinct": len(recs),
                              "span_s": round(span, 1), "distinct_per_s": round(len(recs) / span, 2),
                              "status": dict(st), "copies": {str(k): v for k, v in sorted(collections.Counter(r[5] for r in recs).items())},
                              "age_ms_p50": q(ages, 0.5), "age_ms_p95": q(ages, 0.95), "age_ms_max": max(ages) if ages else None}
    out["position_streams"] = streams
    return out


def tag_runner(name):
    rows = list(events(name))
    t0, t1 = rows[0]["t"], rows[-1]["t"]
    val = collections.Counter(r["validity"] for r in rows)
    reasons = collections.Counter(",".join(r["reasons"]) or "none" for r in rows)
    filt = collections.Counter(r.get("filter") for r in rows)
    n_used = collections.Counter(r["n"] for r in rows)
    hd = [r["hdop"] for r in rows if r["n"] >= 3 and r.get("hdop") is not None]
    rms = [r["rms_m"] for r in rows if r["n"] >= 3 and r.get("rms_m") is not None]
    rms_valid = [r["rms_m"] for r in rows if r["validity"] == "valid"]
    gaps = [b["t"] - a["t"] for a, b in zip(rows, rows[1:])]
    # Track for the figure: filtered positions of VALID fixes, thinned to one point per second.
    track, last = [], None
    for r in rows:
        if r["validity"] == "valid" and (last is None or r["t"] - last >= 1.0):
            track.append([round(r["t"] - t0, 1), round(r["x"], 3), round(r["y"], 3)])
            last = r["t"]
    # Validity per minute for a strip chart.
    per_min = collections.defaultdict(collections.Counter)
    for r in rows:
        per_min[int((r["t"] - t0) // 60)][r["validity"]] += 1
    return {"blocks": len(rows), "duration_s": round(t1 - t0, 1), "blocks_per_s": round((len(rows) - 1) / (t1 - t0), 3),
            "gap_s_p50": round(q(gaps, 0.5), 3), "gap_s_p99": round(q(gaps, 0.99), 3), "gap_s_max": round(max(gaps), 3),
            "validity": dict(val), "reasons": dict(reasons), "filter": dict(filt), "n_used": {str(k): v for k, v in n_used.items()},
            "hdop_p50": q(hd, 0.5), "hdop_p95": q(hd, 0.95), "rms_m_p50": q(rms, 0.5), "rms_m_p95": q(rms, 0.95),
            "rms_valid_m_p50": q(rms_valid, 0.5), "rms_valid_m_p95": q(rms_valid, 0.95),
            "track": track, "validity_per_min": {str(k): dict(v) for k, v in sorted(per_min.items())}}


def ugv_delivery(demo, tag):
    """Share of the runner's non-LOST fixes, inside the dashboard session window, seen at the bridge at least once."""
    from datetime import datetime
    walls = []
    seen = set()
    for e in events(demo):
        if e["type"] == "pose.est" and e["source"]["node_id"] == 30 and e["quality"]["status"] != "LOST":
            p = e["payload"]
            seen.add((p["x_mm"], p["y_mm"], p["sigma_mm"], e["time"].get("age_reported_ms")))
        walls.append(e["time"]["host_rx_wall"])
    t0 = datetime.fromisoformat(walls[0].replace("Z", "+00:00")).timestamp()
    t1 = datetime.fromisoformat(walls[-1].replace("Z", "+00:00")).timestamp()
    rows = [r for r in events(tag) if t0 <= r["t"] <= t1]
    sent = [r for r in rows if r["validity"] != "lost"]
    return {"window_s": round(t1 - t0, 1), "runner_blocks": len(rows), "runner_not_lost": len(sent),
            "bridge_distinct_not_lost": len(seen), "delivered_frac": round(len(seen) / len(sent), 4)}


def car_at_mark(name, node=6):
    """The car's ROUTE_1D estimates while it stood on its start mark (s = 0) for the whole session.

    Distinct estimates are keyed by content as in mesh_session; s is the payload's x_mm."""
    t0, seen, valid_t = None, {}, []
    for e in events(name):
        mono = e["time"]["host_rx_mono_ns"] / 1e9
        t0 = mono if t0 is None else t0
        if e["type"] != "pose.est" or e["source"].get("node_id") != node:
            continue
        p, status = e["payload"], e["quality"]["status"]
        key = (p.get("x_mm"), p.get("sigma_mm"), e["time"].get("age_reported_ms"), status)
        seen.setdefault(key, (status, p.get("x_mm"), p.get("sigma_mm")))
        if status == "VALID":
            valid_t.append(mono - t0)
    valid = [v for v in seen.values() if v[0] == "VALID"]
    s = [abs(v[1]) for v in valid]
    sig = [v[2] for v in valid]
    return {"distinct_by_status": dict(collections.Counter(v[0] for v in seen.values())),
            "valid_first_min": round(valid_t[0] / 60, 1), "valid_last_min": round(valid_t[-1] / 60, 1),
            "valid_span_min": round((valid_t[-1] - valid_t[0]) / 60, 1),
            "abs_s_mm_p50": q(s, 0.5), "abs_s_mm_p95": q(s, 0.95), "abs_s_mm_max": max(s),
            "sigma_mm_p50": q(sig, 0.5), "sigma_mm_p95": q(sig, 0.95)}


def main():
    data = {"source": "dashboard recordings of 2026-12-11 (dashboard session ids in UTC)",
            "sessions": [session_summary(s) for s in SESSIONS],
            "ring": mesh_session(RING), "demo": mesh_session(DEMO), "tag": tag_runner(TAG),
            "ugv_delivery": ugv_delivery(DEMO, TAG), "car_at_mark": car_at_mark(RING)}
    out = HERE / "data-recordings.json"
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
