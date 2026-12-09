# Presentation

Final talk deck, simulations and the shared style for the ProxiMesh presentation. The live dashboard lives in
[`../dashboard`](../dashboard/) and uses the same style; the deck embeds it and the simulation viewer, so the talk
runs in one browser tab. Simulated and illustrative content is labelled as such.

| Path | Content |
|---|---|
| `tokens.css`, `fonts.css`, `STYLE.md` | "Red Bold Scrapbook" tokens, bundled fonts, style spec (shared with the FleetMesh deck) |
| `assets/` | Fonts (OFL, Apache 2.0), original SVG stickers, tape and torn-edge textures |
| `deck/` | The talk: `slides.json`, engine, presenter window, `serve.py` |
| `sim/` | Scenario simulator; trace format in `sim/SCHEMA.md` |
| `sim-view/` | Canvas viewer for the simulator's traces |
| `tools/` | Contrast audit, deck screenshots, SVG sticker generator, local asset fetch |
| `RUNBOOK.md` | Demo-day start order, tablet access, rehearsal recording and fallbacks |

## Local-only assets

The halftone cat stickers and the crumpled paper tiles come from a Canva template, so they are git-ignored. Copy
them from a FleetMesh checkout before presenting:

```
python presentation/tools/fetch_local_assets.py <FleetMesh presentation folder>
```

Without them everything still renders, with plain paper and without the cats. Build photos for the deck go in
`assets/photos/` (also git-ignored).

## Ports and pages

| Page | Address |
|---|---|
| Deck | `python presentation/deck/serve.py`, then http://localhost:8080/presentation/deck/ |
| Simulation viewer | http://localhost:8080/presentation/sim-view/ (or open `sim-view/index.html` directly) |
| Dashboard | `python -m proximesh_dashboard ... --host 0.0.0.0` from `dashboard/`, then http://localhost:8000/ (tablet: http://\<laptop IP\>:8000/) |

## Embedding protocol

- An embedded page is opened with `?embed=1` and drops its own title bar.
- Deck to page: `postMessage({type: 'proximesh-deck', cmd, value})`, with `cmd` one of `live`, `replay`, `play`,
  `pause`, `scenario` (`value` = scenario id).
- Page to deck: `parent.postMessage({type: 'proximesh-key', key}, '*')` for ArrowLeft, ArrowRight, PageUp,
  PageDown, Home, End, Escape, `o` and `f`, so a clicker still changes slides when the embed has focus.

## Dashboard command API

Commands follow the 2026-12-09 amendment to WS01 and WS11: bridge-local only, PIN-gated, allow-listed and logged.

- `GET /api/commands` returns `{"enabled": bool, "commands": [{"id": "ping", "label": "Ping a node", "class": "C1", "args": [{"name": "node", "type": "int", "min": 1, "max": 239}]}]}`. `enabled` is false without a PIN or without a serial bridge.
- `POST /api/cmd` with `{"cmd": "ping", "args": {"node": 12}, "pin": "1234"}` returns `{"ok": true, "id": "cmd-000123", "sent": "ping 12"}`; 403 for a wrong PIN, 400 for anything not on the allow-list, 503 without a bridge.
- The bridge's replies arrive as LOG records in the event stream; the snapshot carries the recent commands as `commands: [{"id", "cmd", "t", "status", "reply"}]`.
- The PIN comes from `--pin` or `PROXIMESH_PIN`; commands are off when neither is set.
- Never on the allow-list: zone grants, run_enable, positions, or anything that moves a vehicle (class C3).

## Provenance stamps

LIVE, RECORDED, MOCK, SIMULATED, ILLUSTRATIVE, HOST-TESTED, DESIGNED, PLANNED. Every slide, dashboard view and
simulation carries the stamp for what it shows.
