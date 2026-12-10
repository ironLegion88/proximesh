# Simulation trace format (`proximesh.simtrace/1`)

The simulator (`presentation/sim`) writes one trace per scenario; the viewer (`presentation/sim-view`) only reads
traces. Every trace is a SIMULATION or an ILLUSTRATION and says so in `label`; nothing in it is a measurement.

## Files

Traces are JavaScript files, so the viewer works from `file://` as well as over HTTP:

```
presentation/sim-view/data/index.js         PM_SIM.order = ["crossroads", "warehouse", ...];  PM_SIM.titles = {"crossroads": "Crossroads", ...};
presentation/sim-view/data/<scenario>.js     PM_SIM.traces["<scenario>"] = { ...trace... };
```

Each file starts with `window.PM_SIM = window.PM_SIM || {order: [], traces: {}};`. The simulator also writes the
same objects as `presentation/sim/out/<scenario>.json` (git-ignored) for tests and inspection.

## Trace object

```js
{
  "schema": "proximesh.simtrace/1",
  "scenario": "crossroads",                      // id, also the file name
  "title": "Crossroads",                         // tab label
  "subtitle": "8 vehicles, one shared zone, the coordinator unplugged at 40 s",
  "label": "SIMULATED",                          // SIMULATED (core in the loop) or ILLUSTRATIVE (model only)
  "core_in_loop": ["core/coord pm_zone", "core/coord pm_coord", "core/coord pm_client"],  // [] for ILLUSTRATIVE
  "seed": 1,
  "duration_s": 90.0,
  "generated_by": "proximesh_sim 0.1.0",
  "core_rev": "abc1234",                         // git short SHA of the C core used, or null
  "assumptions": [{"k": "Radio", "v": "per hop 4 ms +/- 2 ms, 2 % loss"}, ...],   // shown in the assumptions panel
  "claim": "Shows the lease rule at city scale; not a capacity or timing prediction.",  // one line, always shown

  "world": {                                     // metres, origin top-left, y down
    "w": 24.0, "h": 14.0,
    "areas":  [{"id": "road-ns", "kind": "road|aisle|shelf|room|wall|hazard|floor", "poly": [[x, y], ...], "label": null}],
    "paths":  [{"id": "route-1", "pts": [[x, y], ...]}],              // drawn dashed
    "zones":  [{"id": 1, "poly": [[x, y], ...], "label": "Zone 1"}],  // drawn hatched
    "stop_lines": [{"zone": 1, "a": [x, y], "b": [x, y]}],
    "nodes":  [{"id": "C", "kind": "coordinator|relay|bridge|anchor|sensor|gateway", "x": 12.0, "y": 7.0, "label": "COORD"}]
  },

  "agents": [{"id": "v3", "kind": "car|ugv|robot|person|handheld", "label": "V3"}],

  "states": {                                    // state codes index these arrays
    "agent": ["MOVING", "WAITING", "IN_ZONE", "STOPPED", "DONE", "FAULT"],
    "zone":  ["FREE", "HELD", "NO_COORDINATOR"],
    "node":  ["DOWN", "UP", "ALERT"]
  },

  "frames": {                                    // columnar, one sample every dt seconds
    "dt": 0.1,
    "t": [0.0, 0.1, ...],
    "agents": {"v3": {"x": [...], "y": [...], "h": [...], "s": [...]}},   // h: heading in radians; s: agent state code
    "zones":  {"1": {"s": [...], "holder": ["v3", null, ...], "lease_ms": [1800, null, ...]}},
    "nodes":  {"C": {"s": [...]}}
  },

  "events": [{"t": 40.0, "kind": "fault|recover|grant|wait|expire|release|alert|deliver|drop|info", "who": "C", "text": "Coordinator unplugged"}],

  "messages": [{"t": 12.30, "kind": "request|grant|wait|renew|release|status|alert|data|ack", "path": ["v3", "R2", "C"], "ok": true}],
  // path: agent or node ids, first hop first; the viewer animates the hops; ok false = lost on the last hop shown

  "metrics": {
    "series":  [{"id": "waiting", "label": "Vehicles waiting", "v": [...]}],   // one value per frame
    "summary": [{"label": "Zone grants", "value": "42"}, {"label": "Unsafe entries", "value": "0"}]
  }
}
```

Rules:
- Numbers are rounded to 2 decimals (positions, times) to keep files small; a trace should stay under about 1.5 MB (the large
  scenarios reach 1.3 MB).
- `index.js` lists every scenario for which a file exists. The viewer takes the tab labels from `PM_SIM.titles` and loads a
  trace file when its scenario is first selected.
- The same seed gives byte-identical output.
- Every series and every frame column has `len(frames.t)` entries.
- An ILLUSTRATIVE trace has `core_in_loop: []`; a SIMULATED trace lists the C units it ran.
