# Simulation viewer

Plain canvas and DOM viewer for the simulator's traces (`../sim/SCHEMA.md`, `proximesh.simtrace/1`). No dependencies, no
build step; it reads the traces and draws them, it never computes anything. Every trace is labelled SIMULATED (real C
coordination code in the loop) or ILLUSTRATIVE (model only), and the stamp, the one-line claim and the assumptions
panel are always available. Nothing it shows is a measurement.

## Run

Open `index.html` directly (works from `file://`), or serve the `presentation/` folder (`python presentation/deck/serve.py`)
and open http://localhost:8080/sim-view/. The page needs `../tokens.css` and `../assets/` and does not depend on the deck.

## Data

`data/index.js` (written by the simulator) sets `PM_SIM.order` (the tabs, in order) and `PM_SIM.titles` (their labels); each
`data/<scenario>.js` sets `PM_SIM.traces["<scenario>"]`. A trace file is loaded when its scenario is first selected, not at
start, so the page does not parse the large traces (over 1 MB each) it may never show; without `PM_SIM.titles` the tabs are
labelled with the ids until the trace is loaded. If `PM_SIM.order` is empty or missing, the viewer shows `data/_sample.js`,
a small hand-made ILLUSTRATIVE trace titled "Viewer sample".

## Controls

| Input | Action |
|---|---|
| Space | play / pause |
| 1 to 9, 0 | pick scenario (0 is the tenth) |
| A, Assumptions button | toggle the assumptions panel |
| Left / Right, Home / End | seek 2 s back / forward, restart, jump to end (standalone only) |
| 1x 2x 4x 8x | playback speed |
| Click an event in the log or the timeline | seek (log) / drag the timeline (scrub) |

URL parameters: `scenario=<id>`, `t=<seconds>`, `speed=<n>`, `autoplay=1`, `embed=1`, `asm=1` (panel open).

## Embedding

`?embed=1` drops the page title and fills the iframe (the layout scales to the window). The deck can send
`{type: 'proximesh-deck', cmd, value}` with `cmd` one of `play`, `pause`, `live`, `replay`, `scenario` (`value` = id),
and also `speed` and `seek`. ArrowLeft, ArrowRight, PageUp, PageDown, Home, End, Escape, `o` and `f` are forwarded to the
parent as `{type: 'proximesh-key', key}` so a clicker keeps working while the embed has focus.

## Large scenarios

A trace with more than 40 nodes or more than 35 agents is drawn with less detail so it stays smooth in the deck's iframe:
node shapes and sprites shrink with the world (the text does not), node shadows are dropped, only the bridge,
coordinators, anchors, named nodes and failed nodes are labelled, an agent is labelled only while waiting, stopped, in a
zone or faulty (waiting agents are labelled when there are at most 35), at most about 90 messages are drawn at once (every
n-th), and the alert pulse of a paused view is redrawn at about 15 frames per second. Every scenario benefits from two
caches: the areas, paths and scale bar are drawn once per size, and the timeline (sparkline, axis, event markers) is drawn
once per size and copied each frame with the playhead. With more than 120 events the routine markers (grant, info, release,
wait) are thinned to one per 8 px of the timeline.

`PMViewer.redraw()` draws one frame (used to time the rendering).

## Sprites

Original SVG sprites live in `../assets/stickers/svg/` (`sim-car`, `sim-ugv`, `sim-robot`, `sim-person`, `sim-handheld`,
`sim-anchor`, `sim-mesh-node`). Their line work is drawn as neutral ink (colour removed on the canvas, the SVGs are
unchanged). Agents are drawn top-down facing +x, rotated by heading and tinted by state (WAITING amber, IN_ZONE green,
STOPPED red, FAULT ink, DONE faded).

## Trace assumptions made by the viewer

- State names are read from `states.*`; the viewer recognises WAITING, STOPPED, IN_ZONE, FAULT, DONE (agents), HELD,
  NO_COORDINATOR (zones) and DOWN, ALERT (nodes). Other names are drawn untinted.
- `frames.zones[id].lease_ms` is scaled against its own maximum for the lease ring.
- A message hop is drawn for 0.35 s of simulated time and fades over 1.2 s; hop endpoints are node ids from
  `world.nodes` or agent ids, positioned at the time the hop is drawn.
- Waiting tile counts agents in WAITING or STOPPED; nodes up counts nodes not in DOWN.
