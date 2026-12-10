"""Trace assembly and output (format: presentation/sim/SCHEMA.md, `proximesh.simtrace/1`)."""
from __future__ import annotations

import json
import math
import os

from . import GENERATED_BY

SCHEMA = "proximesh.simtrace/1"
AGENT_STATES = ["MOVING", "WAITING", "IN_ZONE", "STOPPED", "DONE", "FAULT"]
ZONE_STATES = ["FREE", "HELD", "NO_COORDINATOR"]
NODE_STATES = ["DOWN", "UP", "ALERT"]
A_MOVING, A_WAITING, A_IN_ZONE, A_STOPPED, A_DONE, A_FAULT = range(6)
Z_FREE, Z_HELD, Z_NO_COORD = range(3)
N_DOWN, N_UP, N_ALERT = range(3)
EVENT_KINDS = ("fault", "recover", "grant", "wait", "expire", "release", "alert", "deliver", "drop", "info")
MESSAGE_KINDS = ("request", "grant", "wait", "renew", "release", "status", "alert", "data", "ack")


def r2(x):
    """Round to 2 decimals; -0.0 becomes 0.0 so equal states print equally."""
    v = round(float(x), 2)
    return 0.0 if v == 0 else v


def pts(points):
    return [[r2(x), r2(y)] for x, y in points]


def rect(x0, y0, x1, y1):
    return [[r2(x0), r2(y0)], [r2(x1), r2(y0)], [r2(x1), r2(y1)], [r2(x0), r2(y1)]]


class Recorder:
    """Collects frames, events, messages and series while a scenario runs; `trace()` assembles the object."""

    def __init__(self, scenario, title, subtitle, label, core_in_loop, seed, duration_s, core_rev, dt=0.1):
        self.meta = {"scenario": scenario, "title": title, "subtitle": subtitle, "label": label,
                     "core_in_loop": list(core_in_loop), "seed": seed, "duration_s": r2(duration_s),
                     "core_rev": core_rev}
        self.dt = dt
        self.n_frames = int(round(duration_s / dt)) + 1
        self.t = []
        self.world = {"w": 0.0, "h": 0.0, "areas": [], "paths": [], "zones": [], "stop_lines": [], "nodes": []}
        self.agents = []
        self.agent_cols = {}
        self.zone_cols = {}
        self.node_cols = {}
        self.events = []
        self.messages = []
        self.series = []
        self.series_cols = {}
        self.summary = []
        self.assumptions = []
        self.claim = ""
        self.offset_s = 0.0   # simulated time before this is a pre-roll: not recorded

    # -- static description
    def add_agent(self, aid, kind, label):
        self.agents.append({"id": aid, "kind": kind, "label": label})
        self.agent_cols[aid] = {"x": [], "y": [], "h": [], "s": []}

    def add_zone_track(self, zid):
        self.zone_cols[str(zid)] = {"s": [], "holder": [], "lease_ms": []}

    def add_node_track(self, nid):
        self.node_cols[nid] = {"s": []}

    def add_series(self, sid, label):
        self.series.append({"id": sid, "label": label})
        self.series_cols[sid] = []

    def assume(self, k, v):
        self.assumptions.append({"k": k, "v": v})

    # -- per frame
    def frame(self, t, agents, zones=None, nodes=None, series=None):
        """agents: {id: (x, y, heading, state)}; zones: {id: (state, holder, lease_ms)}; nodes: {id: state};
        series: {id: value}. Every registered track must be given every frame."""
        t -= self.offset_s
        if t < -1e-9 or len(self.t) >= self.n_frames:
            return
        self.t.append(r2(t))
        for aid, cols in self.agent_cols.items():
            x, y, h, s = agents[aid]
            cols["x"].append(r2(x))
            cols["y"].append(r2(y))
            cols["h"].append(r2(math.atan2(math.sin(h), math.cos(h))))
            cols["s"].append(int(s))
        for zid, cols in self.zone_cols.items():
            s, holder, lease = zones[zid]
            cols["s"].append(int(s))
            cols["holder"].append(holder)
            cols["lease_ms"].append(None if lease is None else int(lease))
        for nid, cols in self.node_cols.items():
            cols["s"].append(int(nodes[nid]))
        for sid, col in self.series_cols.items():
            v = series[sid]
            col.append(r2(v) if isinstance(v, float) else v)

    def event(self, t, kind, who, text):
        assert kind in EVENT_KINDS, kind
        t -= self.offset_s
        if t >= -1e-9:
            self.events.append({"t": r2(t), "kind": kind, "who": who, "text": text})

    def message(self, t, kind, path, ok=True):
        """Returns the entry, so a later loss can set its ok flag."""
        assert kind in MESSAGE_KINDS, kind
        m = {"t": r2(t - self.offset_s), "kind": kind, "path": list(path), "ok": bool(ok)}
        if t - self.offset_s >= -1e-9:
            self.messages.append(m)
        return m

    def stat(self, label, value):
        self.summary.append({"label": label, "value": str(value)})

    def trace(self):
        m = self.meta
        events = sorted(self.events, key=lambda e: e["t"])  # stable: equal times keep their order
        messages = sorted(self.messages, key=lambda e: e["t"])
        return {
            "schema": SCHEMA,
            "scenario": m["scenario"],
            "title": m["title"],
            "subtitle": m["subtitle"],
            "label": m["label"],
            "core_in_loop": m["core_in_loop"],
            "seed": m["seed"],
            "duration_s": m["duration_s"],
            "generated_by": GENERATED_BY,
            "core_rev": m["core_rev"],
            "assumptions": self.assumptions,
            "claim": self.claim,
            "world": self.world,
            "agents": self.agents,
            "states": {"agent": AGENT_STATES, "zone": ZONE_STATES, "node": NODE_STATES},
            "frames": {"dt": self.dt, "t": self.t, "agents": self.agent_cols, "zones": self.zone_cols,
                       "nodes": self.node_cols},
            "events": events,
            "messages": messages,
            "metrics": {"series": [dict(s, v=self.series_cols[s["id"]]) for s in self.series],
                        "summary": self.summary},
        }


class SparseRecorder(Recorder):
    """Recorder for the large SIMULATED scenarios: routine kernel traffic is counted but not listed.

    Events dropped: lease renewals, accepted releases and the FREE/GRANTED/CLEARING round trip of a normal
    crossing (grants, expiries, UNCERTAIN, boots, waits other than the routine ones and alerts stay).
    Messages dropped: a REQUEST or WAIT repeated for the same pair within RETRY_S of the last one listed.
    """

    ROUTINE = ("renewed for", "RELEASE of lease", "FREE -> GRANTED (grant)", "GRANTED -> CLEARING (release)",
               "CLEARING -> FREE (confirmed_outside)")
    RETRY_S = 2.0

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._last = {}

    def event(self, t, kind, who, text):
        if kind in ("grant", "release", "info") and any(p in text for p in self.ROUTINE):
            return
        super().event(t, kind, who, text)

    def message(self, t, kind, path, ok=True):
        if kind in ("request", "wait"):
            key = (kind, path[0], path[-1])
            last = self._last.get(key)
            if last is not None and t - last < self.RETRY_S:
                return {"t": t, "kind": kind, "path": list(path), "ok": bool(ok)}   # not listed
            self._last[key] = t
        return super().message(t, kind, path, ok)


def dumps(trace):
    return json.dumps(trace, separators=(",", ":"), ensure_ascii=False)


PRELUDE = "window.PM_SIM = window.PM_SIM || {order: [], traces: {}};\n"


def write(trace, data_dir, out_dir):
    """Write data/<scenario>.js for the viewer and out/<scenario>.json for tests and inspection."""
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    body = dumps(trace)
    sid = trace["scenario"]
    with open(os.path.join(data_dir, sid + ".js"), "w", encoding="utf-8", newline="\n") as f:
        f.write(PRELUDE + "PM_SIM.traces[%s] = %s;\n" % (json.dumps(sid), body))
    with open(os.path.join(out_dir, sid + ".json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(body + "\n")
    return len(body.encode("utf-8"))


def write_index(order, data_dir, titles=None):
    """data/index.js: PM_SIM.order (the tabs, in order) and PM_SIM.titles (tab labels, so the viewer can load a
    trace only when it is selected)."""
    present = [s for s in order if os.path.isfile(os.path.join(data_dir, s + ".js"))]
    with open(os.path.join(data_dir, "index.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write(PRELUDE + "PM_SIM.order = %s;\n" % json.dumps(present))
        if titles:
            f.write("PM_SIM.titles = %s;\n" % json.dumps({s: titles[s] for s in present if s in titles}))
    return present
