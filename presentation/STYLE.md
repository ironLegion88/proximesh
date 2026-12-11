# Presentation style spec

One visual language for the deck, the live dashboard (`/` and `/calibrate`) and the simulation viewer, in two
schemes. The tokens and shared components are in `tokens.css`; the fonts are bundled in `assets/fonts` and declared in
`fonts.css`. Nothing loads from the network at run time.

| Scheme | Look | Where |
|---|---|---|
| A, "Datasheet and logic analyzer" (light, the default) | A drawing sheet on grid paper: ink line art, jumper-wire accents, red-pen notes, LED provenance labels, mono numbers, schematic block diagrams and logic-analyzer strips | Every slide except Made in the lab and the car controller PCB, the dashboard, the calibration pages, the simulation viewer. The demo car and the anchor and node boxes are scheme A |
| B, "PCB" (dark) | A board: green soldermask, cream silkscreen, gold pads and traces, callouts with leader lines ending on the part | Two hardware slides only: Made in the lab and the car controller PCB |

No other slide uses scheme B. A page or slide opts in with the class `pcb` (deck: `"scheme": "b"` in `slides.json`).

## 1. Colour (tokens.css)

Scheme A, paper and ink:

| Token | Value | Use |
|---|---|---|
| `--paper` / `--paper-hi` / `--paper-lo` | #F6F4EC / #FFFEFA / #ECE9DF | Sheet, cards and panels, hover |
| `--rule` | #CFCCC4 | Table rules, chart grid |
| `--ink` / `--ink-2` / `--grey` | #17191C / #3C4044 / #62666B | Text and line work, secondary text, captions and axes |
| `--grid-major` / `--grid-minor` | #2A6F82 at 14% / 7% | Grid paper: 120 px major, 24 px minor |
| `--pwr` / `--gnd` / `--sig` / `--dat` | #D62D2A / #1E2023 / #F2B705 / #2364D2 | Jumper wires: red power, black ground, yellow signal, blue data. `--dat` is also the mesh link colour |
| `--sig-dk` | #A87D00 | UWB range lines and amber text-weight marks on paper |
| `--pen` | #D3261E | Red-pen margin notes and their arrows, the sheet number |
| `--ok` / `--warn` / `--bad` / `--info` / `--idle` | #1D7A3A / #8A5A00 / #B8231C / #2364D2 / #4A4F55 | Status fills that carry white text, and status text on paper |

Scheme B (inside `.pcb`): `--mask` #0C5634 (board), `--mask2` #0A4A2D, `--mask-dk` #073D24, `--silk` #F3F1E7 (text
and leader lines), `--silk-2` #C6DCCF, `--gold` #E4B643 (pads, reference chips, notes), `--cu` #C77B3A, `--trace`
#167246.

Contrast: every text pair is at least 4.5:1 and every line or mark at least 3:1; `python
presentation/tools/contrast_check.py` checks the pairs the pages use and exits 1 on a failure.

## 2. Type

| Family | Scheme | Use |
|---|---|---|
| IBM Plex Sans Condensed 500-700 | A | Titles, card headings, labels (`--font-title`) |
| IBM Plex Sans 400-600 | A | Body text (`--font-body`) |
| IBM Plex Mono 400-600 | A | Numbers, part codes, LED labels, axes, logs (`--font-mono`); numbers are tabular |
| Caveat 600-700 | A | Red-pen notes only (`--font-pen`), a few words each, slightly rotated |
| Chakra Petch 500-700 | B | Titles and callout headings |
| B612, B612 Mono | B | Body text; reference designators and numbers |

Slide sizes at 1920 x 1080: sheet title 68-70 px, lead 29 px, body 24-30 px, captions and legends 19-21 px, nothing
below 15 px. Titles are in sentence case.

## 3. Scheme A elements

- **Sheet frame:** a 2.5 px ink border inset 36 px, zone letters and numbers in the margin, a running header (project
  name left; course, revision and date right, after the evidence chips), and a title block bottom right (PROJECT,
  DRAWN, REV, TITLE, SHEET NN/NN with the sheet number in red pen). An optional slide adds OPTIONAL SHEET above it.
- **Heading:** a boxed part number (`PM-04`), the title, and the slide's provenance LEDs on the right.
- **LED provenance labels** (`.led` plus `l-live`, `l-rec`, `l-sim`, `l-ill`, `l-host`, `l-des`, `l-mock`, `l-plan`):
  LIVE green, RECORDED amber, SIMULATED blue, ILLUSTRATIVE grey, HOST-TESTED cyan, DESIGNED violet, MOCK pink,
  PLANNED unlit with a dashed ring. The colour is in the LED; the label stays ink, so it reads in greyscale.
- **Jumper wires** (`.wire.w-pwr|w-gnd|w-sig|w-dat`, and the wiring figure on the cover): colour by net role only.
- **Red pen** (`.pen`, `.ink-pen` for SVG arrows): margin notes that point at one thing. At most two per slide.
- **Line art** (`deck/js/art.js`): 3 px ink outlines, light hatch for zones, no shading or shadows. Mesh links blue,
  UWB ranges dashed amber, USB grey, numbered balloons for callouts on schematics.
- **Logic-analyzer strip:** a dark panel (#111418) with channel labels D0-D2, square-wave traces in blue, red and
  amber, cursors A and B and a measured interval. Always labelled "drawn to spec, not a recording" unless it is one.
- **Cards and tiles** (`.card`, `.tile`): paper-hi with a 2.5 px ink border, square corners; `.dark` / `.hot` for the
  one card that carries the point. Tables (`table.ds`) have an ink header row in mono caps.
- **Buttons and switches:** ink fill with paper text; ghost buttons are paper with an ink outline; a segmented
  switch marks the active item with an ink fill.

## 4. Scheme B elements

- **Board:** soldermask background with faint traces, plated mounting holes in the corners and fiducials.
- **Heading:** a silkscreen-white number pad, the title in Chakra Petch, provenance as an LED on a pad (`.tag`).
- **Renders:** CAD and board renders on the mask with a soft drop shadow (in scheme A the `hw` layout puts CAD renders on paper with a faint ink shadow, ink-bordered paper-hi callouts with an ink reference chip, ink leader lines ending in a ring and dot on the part, a LED instead of the tag, and the note in grey mono bottom left). Renders of designed parts carry DESIGNED;
  stand-in modules are size-approximate and the slide's note says so.
- **Callouts:** dark-green boxes with a silk border and 8 px corners, a gold reference chip (`U1`, `J8`, `PRINT`), a
  name and one short line. Leader lines are silk, end in a gold ring with a dot on the part, and start from the box
  edge; side callouts stack by measured height so they never overlap. Points come from the render's JSON.
- **Footer:** REV A, project and sheet number, OPTIONAL for an optional slide, evidence chips, and the note in gold
  mono caps on the right.

## 5. Motion

Slides cross-fade with a short slide (700 ms, `--ease-slide`); content enters with `.a-up` (rise and fade) and `.a-fade`,
staggered by `--stagger`; line art draws in with `.a-draw`. Static, print and reduced-motion modes show the final
state with no animation.

## 6. Rules

1. One idea per slide; every number comes from a repository file or a command on a cited commit (see `deck/README.md`).
2. Every slide, dashboard view and simulation shows the LED for what it is. Simulated or illustrative content is never
   shown as live or recorded.
3. Colour encodes meaning (net role, status, provenance) and is never the only cue: LEDs have labels, statuses have
   words.
4. Keep red pen for annotation, not decoration; keep scheme B for hardware.
5. Everything is local: fonts, renders and sprites are in `assets/`; nothing loads from the network.
