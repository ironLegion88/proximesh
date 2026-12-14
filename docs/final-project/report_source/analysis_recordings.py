"""Read-only analysis of the 2026-12-11 and 2026-12-14 dashboard recordings for the final report.

    python analysis_recordings.py [RECORDINGS_DIR] [--only-1214]

RECORDINGS_DIR defaults to dashboard/recordings in this repository. The raw JSONL files are large and
git-ignored, so they stay on the recording laptop; this script writes the derived numbers to
data-recordings.json next to it, and the report reads only that file. Nothing is written to the
recordings directory. --only-1214 recomputes the 14 December block and keeps the rest of the file.

Sessions used (dashboard session ids, UTC):
  L-20261211T090051Z  ring session, relays R1 and R2 on, allowed-link lists in force
  L-20261211T100303Z  arena demonstration, R1 and R2 off, bridge links set to "all"
  tag-demo.jsonl      the UGV-side tag runner log written during the demonstration
  L-20261214T022428Z  re-recorded arena session, all seven boards, allowed-link lists in force
  tag-fixes-1214*.jsonl, tag-runs-1214.jsonl  the tag runner's fixes and the configuration of each run
  marks-1214.jsonl    operator marks: timed holds on marked points (with their true coordinates) and notes
  session-points.json the marked points; ugv_uwb.arena.*-1214.json and car-range-fit-20261214.json the fits

In the 11 December ring session the car stood on its start mark (s = 0) throughout, so its ROUTE_1D
estimates there are a stationary test against a known position. On 14 December the tag and the car were
held on tape-measured marks for timed holds, which gives errors against known positions.

The bridge streams every received copy of a mesh frame to the host before its own duplicate check, so
the event counts include flood copies. Coordinator heartbeats are counted on (epoch, hb_seq), with the
16-bit hb_seq unwrapped (it wraps every 2.7 h at 150 ms). The recorder keeps no origin sequence number
for positions, so the UGV's positions are matched one to one against the tag runner's own log, which
was written on the same laptop clock (pose_match); car estimates, which have no such log, are counted by content
(s, sigma, reported age and status) and are therefore distinct values, not frames.
"""
import bisect
import collections
import json
import math
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
REC = Path(_args[0]) if _args else REPO / "dashboard" / "recordings"
RING, DEMO, TAG = "events-L-20261211T090051Z.jsonl", "events-L-20261211T100303Z.jsonl", "tag-demo.jsonl"
SESSIONS = ["events-L-20261211T081354Z.jsonl", "events-L-20261211T082421Z.jsonl", RING, DEMO]
S1214, MARKS1214, RUNS1214 = "events-L-20261214T022428Z.jsonl", "marks-1214.jsonl", "tag-runs-1214.jsonl"
CAL1214, PAGEFIT1214, CARFIT1214 = "ugv_uwb.arena.cal-1214.json", "ugv_uwb.arena.pagefit-1214.json", "car-range-fit-20261214.json"
# Arena geometry of 14 December (the firmware's zone_config.h and car_config.h on the bench images).
ARENA1214 = {"top_m": 2.4, "lane_y_m": 1.90, "lane_x0_m": 0.30, "lane_x1_m": 2.00, "zone_m": [1.30, 1.80, 1.65, 2.15],
             "marks_s_m": {"L0": 0.0, "L1": 0.10, "L2": 0.25, "L3": 1.00, "L4": 1.50, "L5": 1.60},
             "mark_roles": {"L0": "start", "L1": "request point", "L2": "stop line", "L3": "zone entry", "L4": "zone exit", "L5": "route end"},
             "bu03_ref_m": [2.35, 1.90], "bu03_z_m": 0.065, "anchor_z_m": 0.085, "tag_z_m": 0.10}


def sigma_mm(r):
    """Standard deviation the coordinator derives from a planar covariance: the square root of its largest eigenvalue."""
    a, b, c = r["pxx"], r["pyy"], r["pxy"]
    return 1000 * math.sqrt((a + b) / 2 + math.sqrt(((a - b) / 2) ** 2 + c * c))


def zone_dist_m(x, y):
    """Distance from a point to the 14 December zone rectangle (0 inside)."""
    x0, x1, y0, y1 = ARENA1214["zone_m"]
    return math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1))


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def new_heartbeat(seen, p, t):
    """True for the first copy of a heartbeat. The 16-bit hb_seq wraps every 2.7 hours at 150 ms, so a key
    seen more than 60 s earlier belongs to an earlier lap of the sequence and starts a new heartbeat."""
    key = (p["epoch"], p["hb_seq"])
    if key in seen and t - seen[key] <= 60:
        return False
    seen[key] = t
    return True


def hb_delivery(samples, stalls=()):
    """Coordinator heartbeats received at the bridge, from (host time, epoch, hb_seq) of every copy.

    Each copy's hb_seq is unwrapped to the value nearest the highest already seen in its epoch. Frames that
    were already buffered when the port opened arrive as a burst in the first second, followed by a forward
    jump of more than 1000 to the live stream; that burst is dropped. stalls are windows in which the host
    received nothing from the bridge; heartbeats missing inside one are counted as lost at the host."""
    by = collections.defaultdict(list)
    for t, ep, s in sorted(samples):
        by[ep].append((t, s))
    copies, distinct, expected, stale, at_host = collections.Counter(), 0, 0, 0, 0
    for ep, rows in by.items():
        for i in range(1, len(rows)):
            if rows[i][0] - rows[0][0] > 1.0:
                break
            if rows[i][1] - rows[i - 1][1] > 1000:
                stale += i
                rows = rows[i:]
                break
        u, vals, first_t = None, collections.Counter(), {}
        for t, s in rows:
            v = s if u is None else s + 65536 * round((u - s) / 65536)
            u = v if u is None or v > u else u
            vals[v] += 1
            first_t.setdefault(v, t)
        distinct += len(vals)
        expected += max(vals) - min(vals) + 1
        copies.update(vals.values())
        seq_t = sorted((t, v) for v, t in first_t.items())
        for a, b in stalls:
            before = [v for t, v in seq_t if t <= a]
            after = [v for t, v in seq_t if t >= b]
            if before and after:
                at_host += after[0] - before[-1] - 1
    return {"distinct": distinct, "expected": expected, "epochs": sorted(by), "delivered_frac": round(distinct / expected, 4),
            "copies": {str(k): v for k, v in sorted(copies.items())}, "stale_dropped": stale, "lost_at_host": at_host,
            "delivered_frac_excl_host": round(distinct / (expected - at_host), 4)}


def pose_match(copies, rows, a, b):
    """End-to-end delivery of the tag runner's non-LOST fixes to the bridge, between wall times a and b.

    copies are (host wall time, status, x_mm, y_mm, sigma_mm, reported age) of every copy of a UGV position
    received at the bridge; rows are the runner's fixes, stamped on the same laptop's clock when computed.
    The recorder keeps no frame sequence number, so copies with identical contents that arrive within 150 ms
    of the first are taken as one message (the flood's copies; the runner produces a fix every 200 ms).
    Fixes are then matched in time order, one to one: a fix counts as delivered when an unused non-LOST
    message with the same x and y (to the millimetre) arrived 0 to 0.5 s after it, and that message cannot
    match another fix. A stationary tag repeats coordinates, so without the one-to-one rule one delivered
    message could account for several fixes. The same match against a window 5 s later estimates how often
    an unrelated message matches by chance."""
    import bisect
    idx, first = collections.defaultdict(list), {}
    n_copies = 0
    for t, st, x, y, sg, age in sorted(copies, key=lambda c: c[0]):
        if st == "LOST" or not (a - 5 <= t <= b + 6):
            continue
        n_copies += 1
        k = (x, y, sg, age)
        if k in first and t - first[k] <= 0.15:
            continue
        first[k] = t
        idx[(x, y)].append(t)
    sent = sorted((r for r in rows if a <= r["t"] <= b and r["validity"] != "lost"), key=lambda r: r["t"])

    def match(lo, hi):
        used, lat = collections.defaultdict(set), []
        for r in sent:
            key = (round(r["x"] * 1000), round(r["y"] * 1000))
            ts = idx.get(key, [])
            i = bisect.bisect_left(ts, r["t"] + lo)
            while i < len(ts) and ts[i] <= r["t"] + hi:
                if i not in used[key]:
                    used[key].add(i)
                    lat.append(1000 * (ts[i] - r["t"]))
                    break
                i += 1
        return lat
    lat, chance = match(0.0, 0.5), match(5.0, 5.5)
    n_msgs = sum(len(v) for v in idx.values())
    return {"window": [hms(a), hms(b)], "runner_not_lost": len(sent), "delivered": len(lat),
            "delivered_frac": round(len(lat) / len(sent), 4), "chance_matches": len(chance),
            "bridge_messages": n_msgs, "bridge_copies": n_copies,
            "latency_ms_p50": round(q(lat, 0.5)), "latency_ms_p95": round(q(lat, 0.95)), "latency_ms_p99": round(q(lat, 0.99))}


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
    hb = []
    links = collections.defaultdict(lambda: {"rssi": [], "pdr": []})
    zone_states, health = collections.Counter(), collections.defaultdict(collections.Counter)
    hb_seen = {}  # health is counted once per heartbeat, not per received copy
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
            hb.append((mono, p["epoch"], p["hb_seq"]))
            zone_states[p["state"]] += 1
            run_enable[bool(p.get("run_enable"))] += 1
            if new_heartbeat(hb_seen, p, mono):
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
        out["heartbeat"] = {"events": len(hb)} | hb_delivery(hb)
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
    """End-to-end delivery of the runner's non-LOST fixes to the bridge over the dashboard session (pose_match)."""
    walls, copies = [], []
    for e in events(demo):
        t = wall(e["time"]["host_rx_wall"])
        if e["type"] == "pose.est" and e["source"]["node_id"] == 30:
            copies.append((t, e["quality"]["status"], e["payload"]["x_mm"], e["payload"]["y_mm"], e["payload"].get("sigma_mm"), e["time"].get("age_reported_ms")))
        walls.append(t)
    rows = list(events(tag))
    t0, t1 = walls[0], walls[-1]
    return {"window_s": round(t1 - t0, 1), "runner_blocks": sum(1 for r in rows if t0 <= r["t"] <= t1)} | pose_match(copies, rows, t0, t1)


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


# ================================================================ 14 December
def wall(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def hms(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M:%S.%f")[:-3]


def jsonl(name):
    with open(REC / name, encoding="utf-8") as f:
        for line in f:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def holds_1214():
    """Completed timed holds from the marks file: (name, true x, true y, true s, start, end)."""
    marks = list(jsonl(MARKS1214))
    out = []
    for i, m in enumerate(marks):
        if m["event"] != "hold_start":
            continue
        end = next((x for x in marks[i + 1:] if x["event"] in ("hold_end", "hold_abort")), None)
        if end and end["event"] == "hold_end":
            out.append({"name": m["name"], "x": m.get("x"), "y": m.get("y"), "s": m.get("s"), "t0": m["wall_s"], "t1": end["wall_s"]})
    notes = [{"t": m["wall_s"], "text": m["text"]} for m in marks if m["event"] == "note"]
    return out, notes


def tag_fix_files_1214():
    """Fix files of the tag runner with the configuration each run used. The first file, written before the
    restart wrapper logged runs, used the starting configuration (the calibrated one did not yet exist)."""
    cfg = {"tag-fixes-1214.jsonl": "start"}
    for r in jsonl(RUNS1214):
        if r["event"] == "start":
            cfg[r["fixes"].replace("\\", "/").split("/")[-1]] = "cal" if "cal-1214" in r["config"] else "start"
    return {f: c for f, c in cfg.items() if (REC / f).exists() and (REC / f).stat().st_size > 0}


def tag_1214(holds):
    files = tag_fix_files_1214()
    rows = sorted((r for f in files for r in jsonl(f)), key=lambda r: r["t"])
    cfg_of = []
    for f, c in files.items():
        ts = [r["t"] for r in jsonl(f)]
        cfg_of.append((min(ts), max(ts), c, f))
    # accuracy per hold on the G/H points (filtered fixes, VALID only), from 1 s after the hold started
    pts = []
    for h in holds:
        if h["x"] is None or h["name"].startswith(("P", "L")):
            continue
        r = [x for x in rows if h["t0"] + 1 <= x["t"] <= h["t1"]]
        v = [x for x in r if x["validity"] == "valid"]
        if not v:
            continue
        ex = [x["x"] - h["x"] for x in v]; ey = [x["y"] - h["y"] for x in v]
        er = [math.hypot(a, b) for a, b in zip(ex, ey)]
        conf = next((c for a, b, c, f in cfg_of if a <= h["t0"] + 1 and h["t1"] <= b + 1), "?")
        pts.append({"name": h["name"], "x": h["x"], "y": h["y"], "start": hms(h["t0"]), "secs": round(h["t1"] - h["t0"]),
                    "config": conf, "fixes": len(r), "valid": len(v), "status": dict(collections.Counter(x["validity"] for x in r)),
                    "bias_x_m": round(statistics.mean(ex), 3), "bias_y_m": round(statistics.mean(ey), 3),
                    "err_m_p50": round(statistics.median(er), 3), "err_m_p95": round(q(er, 0.95), 3), "err_m_max": round(max(er), 3),
                    "sd_x_m": round(statistics.pstdev(ex), 3), "sd_y_m": round(statistics.pstdev(ey), 3),
                    "hdop_p50": q([x["hdop"] for x in v if x.get("hdop") is not None], 0.5),
                    "sigma_mm_p50": round(statistics.median(sigma_mm(x) for x in v)), "zone_dist_m": round(zone_dist_m(h["x"], h["y"]), 3),
                    "cloud": [[round(x["x"], 3), round(x["y"], 3)] for x in v[::3]]})
    # the longest continuous calibrated run, for rate and validity
    a, b, c, f = max(((a, b, c, f) for a, b, c, f in cfg_of if c == "cal"), key=lambda z: z[1] - z[0])
    run = [r for r in jsonl(f)]
    val = collections.Counter(r["validity"] for r in run)
    gaps = [y["t"] - x["t"] for x, y in zip(run, run[1:])]
    hd = [r["hdop"] for r in run if r["n"] >= 3 and r.get("hdop") is not None]
    rms = [r["rms_m"] for r in run if r["n"] >= 3 and r.get("rms_m") is not None]
    reasons = collections.Counter(",".join(r["reasons"]) or "none" for r in run)
    return {"points": pts, "runs": [{"file": f, "config": c, "start": hms(a), "end": hms(b)} for a, b, c, f in sorted(cfg_of)],
            "longest_run": {"start": hms(a), "end": hms(b), "duration_s": round(b - a, 1), "blocks": len(run),
                            "blocks_per_s": round((len(run) - 1) / (b - a), 3), "validity": dict(val), "reasons": dict(reasons),
                            "gap_s_max": round(max(gaps), 2), "gaps_over_1s": sum(1 for g in gaps if g > 1.0),
                            "hdop_p50": q(hd, 0.5), "hdop_p95": q(hd, 0.95), "rms_m_p50": q(rms, 0.5), "rms_m_p95": q(rms, 0.95)},
            "all_rows": rows}


def events_1214():
    """One pass over the 14 December dashboard recording."""
    rx = re.compile(r'"type":"([a-z_.]+)"')
    rmono = re.compile(r'"host_rx_mono_ns":(\d+)')
    mprev, allgaps = None, []
    health = collections.defaultdict(collections.Counter)
    hb_seen = {}  # health is counted once per heartbeat, not per received copy
    types = collections.Counter()
    n, first, last_line = 0, None, None
    hb, ugv_copies, hb30 = [], [], []
    trans, lastk = [], None
    clear = {}
    pose = {6: {}, 30: {}}
    zprev, zgaps = None, []
    pgap = {6: [None, []], 30: [None, []]}
    r24, k24 = [], "x"
    seen7 = {}
    min_hops = collections.defaultdict(lambda: 99)
    with open(REC / S1214, encoding="utf-8") as f:
        for line in f:
            n += 1
            m = rx.search(line, 0, 700)
            typ = m.group(1) if m else "?"
            types[typ] += 1
            last_line = line
            mm = rmono.search(line)
            if mm:
                mono = int(mm.group(1)) / 1e9
                if mprev is not None and mono - mprev > 5:
                    allgaps.append([mprev, mono])
                mprev = mono
            if first is None:
                first = json.loads(line)
            if typ == "pose.est":
                head = line[:420]
                node = 6 if '"node_id":6,' in head else (30 if '"node_id":30,' in head else None)
                if node is None:
                    continue
            elif typ not in ("zone.state", "zone.clearance", "node.neighbors"):
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            t, p, src = wall(e["time"]["host_rx_wall"]), e["payload"], e["source"]
            h = src["via"].get("hops")
            if src.get("node_id") is not None and h is not None:
                min_hops[src["node_id"]] = min(min_hops[src["node_id"]], h)
            if typ == "zone.state":
                hb.append((e["time"]["host_rx_mono_ns"] / 1e9, p["epoch"], p["hb_seq"]))
                if new_heartbeat(hb_seen, p, e["time"]["host_rx_mono_ns"] / 1e9):
                    for hh in p.get("health") or []:
                        health[(int(t // 60), hh["node"])][hh["health"]] += 1
                        if hh["node"] == 30:
                            hb30.append((t, hh["health"]))
                k = (p["state"], p.get("holder"), p.get("lease_id"), bool(p.get("run_enable")), p["epoch"])
                if k != lastk:
                    trans.append([round(t, 3), p["state"], p.get("holder"), p.get("lease_id"), bool(p.get("run_enable")),
                                  p.get("lease_remaining_ms"), p["epoch"], [hh["health"] for hh in p.get("health") or []]])
                    lastk = k
                if zprev is not None and t - zprev > 5:
                    zgaps.append([round(zprev, 3), round(t, 3)])
                zprev = t
            elif typ == "zone.clearance":
                key = (p.get("lease_id"), p.get("basis"), p.get("time_ms"))
                clear.setdefault(key, round(t, 3))
            elif typ == "pose.est":
                node = src["node_id"]
                if node == 30:
                    ugv_copies.append((t, e["quality"]["status"], p.get("x_mm"), p.get("y_mm"), p.get("sigma_mm"), e["time"].get("age_reported_ms")))
                key = (p.get("x_mm"), p.get("y_mm"), p.get("sigma_mm"), e["time"].get("age_reported_ms"), e["quality"]["status"])
                if key not in pose[node]:
                    pose[node][key] = (round(t, 3), e["quality"]["status"], p.get("x_mm"), p.get("y_mm"), p.get("sigma_mm"),
                                       e["time"].get("age_reported_ms"))
                prev = pgap[node][0]
                if prev is not None and t - prev > 5:
                    pgap[node][1].append([round(prev, 3), round(t, 3)])
                pgap[node][0] = t
            elif typ == "node.neighbors":
                rep = src["node_id"]
                ent = {x["node"]: x for x in p.get("entries") or []}
                if rep == 2:
                    x = ent.get("4")
                    k = x["hops"] if x else None
                    if k != k24:
                        r24.append([round(t, 3), k]); k24 = k
                if rep in (1, 2, 3, 4):
                    x = ent.get("7")
                    k = bool(x) and x["age_ms"] < 3000
                    if seen7.get(rep, (None,))[-1] != k:
                        seen7.setdefault(rep, []).append(k)
                        seen7.setdefault(f"{rep}_t", []).append(round(t, 3))
    lastev = json.loads(last_line)
    t0, t1 = wall(first["time"]["host_rx_wall"]), wall(lastev["time"]["host_rx_wall"])
    m0 = first["time"]["host_rx_mono_ns"] / 1e9
    stalls = [(a, b) for a, b in allgaps]
    allgaps = [[round(t0 + a - m0, 3), round(t0 + b - m0, 3)] for a, b in allgaps]
    return {"t0": t0, "t1": t1, "events": n, "types": dict(types), "hb": hb_delivery(hb, stalls), "ugv_copies": ugv_copies,
            "trans": trans, "clear": clear, "pose": pose, "zgaps": zgaps, "pose_gaps": {k: v[1] for k, v in pgap.items()},
            "route_2_to_4": r24, "seen7": seen7, "min_hops": dict(min_hops), "all_gaps": allgaps,
            "health": health, "hb30": sorted(hb30)}


def wall_of(hms_s, ref):
    """Seconds since the epoch of an HH:MM:SS.fff time on the day of ref."""
    d = datetime.fromtimestamp(ref, timezone.utc).date()
    return datetime.fromisoformat(f"{d}T{hms_s}+00:00").timestamp()


def health_window(health, a, b):
    """Health the coordinator reported for each vehicle in its distinct heartbeats between a and b (whole minutes)."""
    out = collections.defaultdict(collections.Counter)
    for (minute, node), c in health.items():
        if a <= minute * 60 and (minute + 1) * 60 <= b:
            out[str(node)].update(c)
    return {"window": [hms(a), hms(b)], "counts": {k: {str(h): n for h, n in sorted(v.items())} for k, v in out.items()}}


def tag_gaps_1214(E, rows, a, b, outage, leases):
    """The tag's delivery between a and b: gaps of more than 1 s between its positions at the bridge during which
    the tag runner kept producing VALID fixes without a pause of 1 s, the coordinator's LOST reports for the tag
    by what the bridge and the runner showed at the time, and the gap in which each lease lapsed."""
    ug = sorted(c[0] for c in E["ugv_copies"])
    rt = [r["t"] for r in rows]

    def runner_valid(u, v):
        rr = rows[bisect.bisect_left(rt, u):bisect.bisect_right(rt, v)]
        return bool(rr) and all(r["validity"] == "valid" for r in rr) and max([y["t"] - x["t"] for x, y in zip(rr, rr[1:])] + [0]) < 1.0
    gaps = [(u, v) for u, v in zip(ug, ug[1:]) if v - u > 1.0 and a <= u and v <= b and runner_valid(u, v)]
    in_outage = [(u, v) for u, v in gaps if u <= outage[1] and v >= outage[0]]
    other = [(u, v) for u, v in gaps if (u, v) not in in_outage]
    cause = collections.Counter()
    for t, h in E["hb30"]:
        if not a <= t <= b or h != 0:
            continue
        i = bisect.bisect_right(rt, t) - 1
        j = bisect.bisect_right(ug, t) - 1
        if i < 0 or t - rt[i] > 1.0 or rows[i]["validity"] == "lost":
            cause["runner_lost_or_silent"] += 1
        elif j < 0 or t - ug[j] > 0.5:
            cause["bridge_silent_over_0_5s"] += 1
        else:
            cause["bridge_fresh"] += 1
    lapse = {}
    for L in leases.values():
        if L["uncertain"] and not L["clearing"] and not L["run_enable_off"]:
            g = next(((u, v) for u, v in gaps if u <= L["uncertain"] <= v + 1.0 and v - u > 4.0), None)
            if g:
                lapse[L["lease_id"]] = {"gap_start": hms(g[0]), "gap_s": round(g[1] - g[0], 2)}
    return {"window": [hms(a), hms(b)], "gaps_over_1s": len(other), "gaps_over_4s": sum(1 for u, v in other if v - u > 4.0),
            "gap_s_max": round(max(v - u for u, v in other), 2), "outage_gap_s": [round(v - u, 1) for u, v in in_outage],
            "lost_reports": dict(cause), "lease_lapses": lapse}


def session_1214():
    holds, notes = holds_1214()
    T = tag_1214(holds)
    E = events_1214()
    trans, clear = E["trans"], E["clear"]
    car = sorted(E["pose"][6].values())
    ugv = sorted(E["pose"][30].values())
    # car on the L marks: distinct estimates from 1 s after the hold started to its end
    marks = []
    for h in holds:
        if not h["name"].startswith("L") or h["s"] is None:
            continue
        p = [c for c in car if h["t0"] + 1 <= c[0] <= h["t1"]]
        v = [c for c in p if c[1] == "VALID"]
        err = [c[2] / 1000 - h["s"] for c in v]
        if not err:
            continue
        ae = [abs(x) for x in err]
        marks.append({"name": h["name"], "s": h["s"], "start": hms(h["t0"]), "secs": round(h["t1"] - h["t0"]),
                      "estimates": len(p), "status": dict(collections.Counter(c[1] for c in p)),
                      "err_mm_mean": round(1000 * statistics.mean(err)), "err_mm_sd": round(1000 * statistics.pstdev(err)),
                      "abs_mm_p50": round(1000 * statistics.median(ae)), "abs_mm_p95": round(1000 * q(ae, 0.95)),
                      "sigma_mm_p50": statistics.median(c[4] for c in v)})
    seen = set()
    for m in marks:
        m["pass"] = 2 if m["name"] in seen else 1
        seen.add(m["name"])
    # leases: grant, release (CLEARING), clear timeout (UNCERTAIN), end, with the clearance that ended them
    leases = collections.OrderedDict()
    for i, tr in enumerate(trans):
        t, st, holder, lid = tr[0], tr[1], tr[2], tr[3]
        if lid is None:
            continue
        L = leases.setdefault(lid, {"lease_id": lid, "granted": None, "clearing": None, "uncertain": None, "free": None,
                                    "run_enable_off": None, "evacuation": False})
        if st == "GRANTED" and L["granted"] is None:
            L["granted"] = t
            L["evacuation"] = i > 0 and trans[i - 1][1] == "UNCERTAIN"
        if st == "CLEARING" and L["clearing"] is None:
            L["clearing"] = t
        if st == "UNCERTAIN" and L["uncertain"] is None:
            L["uncertain"] = t
        if not tr[4] and L["run_enable_off"] is None:
            L["run_enable_off"] = t
        nxt = trans[i + 1] if i + 1 < len(trans) else None
        if nxt and nxt[1] == "FREE" and L["free"] is None and (nxt[3] in (None, lid)):
            L["free"] = nxt[0]
    cl = [{"lease_id": k[0], "basis": k[1], "coord_ms": k[2], "t": v} for k, v in sorted(clear.items(), key=lambda kv: kv[1])]
    for L in leases.values():
        c = next((c for c in cl if c["lease_id"] == L["lease_id"]), None)
        L["clearance"] = c["basis"] if c else None
        L["clearance_t"] = c["t"] if c else None

    def car_s_at(t):
        best = min(car, key=lambda c: abs(c[0] - t))
        return round(best[2] / 1000, 3)

    for L in leases.values():
        for k in ("granted", "clearing", "uncertain", "free", "clearance_t", "run_enable_off"):
            L[k + "_s"] = car_s_at(L[k]) if L[k] else None
        # where the tag (the UGV) stood relative to the zone: just before the grant and while the lease ran
        if L["granted"]:
            before = [r for r in T["all_rows"] if L["granted"] - 2.0 <= r["t"] <= L["granted"] and r["validity"] != "lost"]
            during = [r for r in T["all_rows"] if L["granted"] + 1.0 <= r["t"] <= L["granted"] + 8.0 and r["validity"] != "lost"]
            if before and during:
                L["tag"] = {"dist_max_before_m": round(max(zone_dist_m(r["x"], r["y"]) for r in before), 3),
                            "dist_med_during_m": round(statistics.median(zone_dist_m(r["x"], r["y"]) for r in during), 3),
                            "sigma_mm_during": round(statistics.median(sigma_mm(r) for r in during))}
    # coordinator outage: the gap in the zone status after which the coordinator came back with a new epoch
    def epoch_at(t, after):
        tr = [x for x in trans if (x[0] >= t if after else x[0] <= t)]
        return (tr[0] if after else tr[-1])[6] if tr else None
    og = next(g for g in E["zgaps"] if epoch_at(g[1], True) != epoch_at(g[0], False))
    after = [tr for tr in trans if tr[0] >= og[1]]
    restart_free = next((tr for tr in after if tr[1] == "FREE"), None)
    restart_cl = next((c for c in cl if og[1] <= c["t"] and c["basis"].startswith("RESTART")), None)
    epoch_before = max(tr[6] for tr in trans if tr[0] <= og[0])
    r24 = [[round(t - og[0], 2), h] for t, h in E["route_2_to_4"] if og[0] - 30 <= t <= og[1] + 30]
    drop7 = {}
    for rep in (1, 2, 3, 4):
        ts, ks = E["seen7"].get(f"{rep}_t", []), E["seen7"].get(rep, [])
        off = next((t for t, k in zip(ts, ks) if not k and og[0] - 5 <= t <= og[1]), None)
        on = next((t for t, k in zip(ts, ks) if k and og[1] - 5 <= t <= og[1] + 60), None)
        drop7[str(rep)] = {"lost_after_s": round(off - og[0], 2) if off else None, "back_after_restart_s": round(on - og[1], 2) if on else None}
    pg = {str(k): [[round(a - og[0], 1), round(b - a, 1)] for a, b in v if a <= og[1] and b >= og[0]] for k, v in E["pose_gaps"].items()}
    # first boot of the session: transitions up to the first FREE
    boot = []
    for tr in trans:
        boot.append([hms(tr[0]), tr[1], tr[3], tr[6]])
        if tr[1] == "FREE":
            break
    # streams and delivery of the UGV positions
    def stream(recs):
        if len(recs) < 2:
            return None
        span = recs[-1][0] - recs[0][0]
        ages = [r[5] for r in recs if r[5] is not None]
        return {"distinct": len(recs), "span_s": round(span, 1), "distinct_per_s": round(len(recs) / span, 2),
                "status": dict(collections.Counter(r[1] for r in recs)), "age_ms_p50": q(ages, 0.5), "age_ms_p95": q(ages, 0.95)}
    rows = T.pop("all_rows")
    lr = T["longest_run"]
    tag_gaps = tag_gaps_1214(E, rows, wall_of(lr["start"], E["t0"]), E["t1"], og, leases)
    ugv_e2e = pose_match(E["ugv_copies"], rows, wall_of(lr["start"], E["t0"]), wall_of(lr["end"], E["t0"]))
    # timeline for the figure: the first two complete cycles
    g3 = leases["58:3"]["granted"] if "58:3" in leases else None
    tl = None
    if g3:
        a, b = g3 - 20, (leases.get("58:4") or {}).get("clearance_t", g3 + 120) + 12
        tl = {"t0": hms(a), "car": [[round(c[0] - a, 2), c[2], c[4], c[1]] for c in car if a <= c[0] <= b],
              "zone": [[round(tr[0] - a, 2), tr[1], tr[3], tr[4]] for tr in trans if a - 30 <= tr[0] <= b],
              "clearances": [[round(c["t"] - a, 2), c["lease_id"], c["basis"]] for c in cl if a <= c["t"] <= b], "span_s": round(b - a, 1)}
    cal = json.loads((REC / CAL1214).read_text(encoding="utf-8"))
    page = json.loads((REC / PAGEFIT1214).read_text(encoding="utf-8"))
    carfit = json.loads((REC / CARFIT1214).read_text(encoding="utf-8"))
    nominal = {a["mac"]: (a["x"], a["y"]) for a in cal["anchors"]}
    page_moves = {a["mac"]: round(math.dist(nominal[a["mac"]], (a["x"], a["y"])), 3) for a in page["anchors"]}
    first_fix = next((r["t"] for r in sorted((r for f, c in tag_fix_files_1214().items() for r in jsonl(f)), key=lambda r: r["t"])
                      if r["validity"] == "valid"), None)
    a3_on = next((n["t"] for n in notes if n["text"] == "A3 on"), None)
    return {
        "session": {"file": S1214, "events": E["events"], "duration_s": round(E["t1"] - E["t0"], 1), "start": hms(E["t0"]),
                    "end": hms(E["t1"]), "types": E["types"], "min_hops_by_origin": {str(k): v for k, v in sorted(E["min_hops"].items())}},
        "heartbeat": E["hb"],
        "arena": ARENA1214,
        "anchors": [{"id": f"A{i + 1}", "x": a["x"], "y": a["y"], "z": a["z"], "bias_m": a["bias"],
                     "rms_m": cal["calibration"]["anchors"][a["mac"]]["rms_m"]} for i, a in enumerate(cal["anchors"])],
        "calibration": {"method": cal["calibration"]["method"], "points": [p["name"] for p in cal["calibration"]["points"]],
                        "page_fit_moves_m": page_moves, "page_fit_failed": {k: v["failed"] for k, v in page["calibration"]["anchors"].items() if "failed" in v}},
        "car_range_fit": {"marks": carfit["marks"], "k": carfit["fit"]["k"], "b_m": carfit["fit"]["b_m"],
                          "residuals_mm": carfit["fit"]["residuals_mm"], "independent_marks": carfit["independent_marks_for_accuracy"]},
        "tag_first_fix_after_a3_s": round(first_fix - a3_on, 1) if first_fix and a3_on else None,
        "tag_points": T["points"], "tag_runs": T["runs"], "tag_longest_run": T["longest_run"],
        "ugv_delivery": ugv_e2e,
        "streams": {"6": stream(car), "30": stream(ugv)},
        "car_marks": marks,
        "transitions": [[hms(tr[0])] + tr[1:] for tr in trans],
        "leases": [{k: (hms(v) if k in ("granted", "clearing", "uncertain", "free", "clearance_t", "run_enable_off") and v else v)
                    for k, v in L.items()} | {"durations_s": {
                        "grant_to_release": round(L["clearing"] - L["granted"], 1) if L["clearing"] and L["granted"] else None,
                        "release_to_uncertain": round(L["uncertain"] - L["clearing"], 1) if L["uncertain"] and L["clearing"] else None,
                        "grant_to_uncertain": round(L["uncertain"] - L["granted"], 1) if L["uncertain"] and L["granted"] else None,
                        "estop_to_uncertain": round(L["uncertain"] - L["run_enable_off"], 1) if L["uncertain"] and L["run_enable_off"] else None}}
                   for L in leases.values()],
        "clearances": [dict(c, t=hms(c["t"])) for c in cl],
        "outage": {"last_status": hms(og[0]), "first_status": hms(og[1]), "gap_s": round(og[1] - og[0], 1),
                   "epoch_before": epoch_before, "epoch_after": after[0][6] if after else None, "state_after": after[0][1] if after else None,
                   "free_after_s": round(restart_free[0] - og[1], 1) if restart_free else None,
                   "clearance": restart_cl and {"basis": restart_cl["basis"], "coord_ms": restart_cl["coord_ms"]},
                   "route_2_to_4": r24, "coordinator_dropped": drop7, "pose_gaps": pg},
        "boot": boot,
        "ingest_gaps": [{"start": hms(a), "gap_s": round(b - a, 1)} for a, b in E["all_gaps"]],
        "zone_status_gaps": [{"start": hms(a), "gap_s": round(b - a, 1)} for a, b in E["zgaps"]],
        "coordinator_health": health_window(E["health"], wall_of(T["longest_run"]["start"], E["t0"]), E["t1"]),
        "tag_gaps": tag_gaps,
        "notes": [{"t": hms(n["t"]), "text": n["text"]} for n in notes],
        "timeline": tl,
    }


def main():
    out = HERE / "data-recordings.json"
    if "--only-1214" in sys.argv:
        data = json.loads(out.read_text(encoding="utf-8"))
    else:
        data = {"sessions": [session_summary(s) for s in SESSIONS],
                "ring": mesh_session(RING), "demo": mesh_session(DEMO), "tag": tag_runner(TAG),
                "ugv_delivery": ugv_delivery(DEMO, TAG), "car_at_mark": car_at_mark(RING)}
    data["source"] = "dashboard recordings of 2026-12-11 and 2026-12-14 (dashboard session ids in UTC)"
    data["s1214"] = session_1214()
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
