# ProxiMesh deck

Single-page, offline presentation (plain HTML, CSS and JS, no build, no CDN). Style: `../STYLE.md`.

## Run

```
python presentation/deck/serve.py [port]
```

Then open http://localhost:8080/presentation/deck/ . Serving over HTTP is required for `slides.json`. `serve.py` serves
the repository root but only `/presentation/` and `/hardware/`, so the deck can show the board and CAD renders
(`../../hardware/...`) and embed the simulation viewer at `../sim-view/` from one origin. Fonts are in `../assets/fonts`
(licences there). The deck links `../tokens.css`, `../fonts.css` and `../assets/`.

## Keys

Arrows, Space, PageUp, PageDown, Backspace (step); digits then Enter (jump); Home and End; O or G (overview); F
(fullscreen); S (presenter window: notes, timer, next-slide preview, pace band, synced by BroadcastChannel); R (replay
the builds); Shift+P (print mode, see below).

## Editing

- `slides.json` holds all text, notes, stamps and layout fields. Budgets are in seconds and add to exactly 900 (15:00
  of talk); `meta.qa_seconds` adds the 5:00 of questions clocked after the last slide. Each note starts with
  `[m:ss, start-end, max N words]`, N being about 2.7 words per budgeted second.
- Layouts (`js/layouts.js`): `cover`, `split`, `art`, `lab` (polaroids), `cards`, `scene`, `limits`, `closing`,
  `thanks`. Native drawings are in `js/art.js` (car, UGV, anchors on stands, mesh nodes, coordinator, zone tape, stop
  line); the halftone cat stickers come from `../assets/stickers` (local only, see `../README.md`).
- Every slide carries a stamp (`tags`: type and text): LIVE, RECORDED, MOCK, SIMULATED, ILLUSTRATIVE, HOST-TESTED,
  DESIGNED, PLANNED. Stamp styles are in `css/deck.css`.
- `ev` (evidence chips, the source in the tooltip) and `limit` (one line, bottom right) back the claim slides. Every
  number on a slide comes from a repository file or a command run on the commit cited, and its source is in `ev` or the
  notes.
- `lab` items take a build photo from `../assets/photos/<name>.jpg` (git-ignored) and fall back to the render named in
  `render` when the file is missing.

## Embeds

Scene slides hold an iframe and probe its address first. If it does not answer, a fallback panel with Retry appears.

| Slide | Address |
|---|---|
| Leases, Not Locks | `../sim-view/?embed=1&scenario=crossroads&autoplay=1` |
| Live Demo | `http://localhost:8000/?embed=1` (Replay adds `replay_param`, `mode=replay`) |
| Calibrate in Place | `http://localhost:8000/calibrate?embed=1` |
| Applications | `../sim-view/?embed=1`, scenario tabs post `scenario` |

`?dash=<url>` and `?sim=<url>` override the dashboard and viewer addresses for testing on other ports.

Messages follow `../README.md`: the deck posts `{type: 'proximesh-deck', cmd, value}` to the page (`live`, `replay`,
`play`, `pause`, `scenario`); a page forwards clicker keys with `parent.postMessage({type: 'proximesh-key', key}, '*')`.
A scene slide's `switch` list is either mode buttons (`{label, m}`, reload with the replay parameter) or command buttons
(`{label, cmd, value}`, a message with no reload). The deck takes keyboard focus back from the iframe after clicks.

## Print and PDF

Shift+P, or `index.html?print=1` and Save as PDF, or headless:
`msedge --headless --print-to-pdf=deck.pdf "http://localhost:8080/presentation/deck/index.html?print=1"`. In print mode
a scene slide shows a captured image (`print_image` and `print_caption` in `slides.json`, files in
`../assets/print/`); without the file the placeholder panel stays. Capture at 1920x1080 and quantise to stay small.

## Pace test

`index.html?pacetest=20`, press S: the presenter window runs a 20x clock. The pace band shows elapsed time, talk left
(to 15:00), AHEAD / ON PACE / BEHIND, a per-slide countdown and the Q&A end.

## Screenshots

With the deck served on port 8080: `node presentation/tools/deck-shots.mjs <outdir> [first] [last]` (headless Edge,
static render at 1920x1080, with an overflow check). `LIVE_SCENES=1` renders scene slides live so the fallback panels
show as they do on stage. The talk structure is in `../final-structure.md`.
