# PCB generator tools

Every ProxiMesh in-house board is described by a `build.py` next to it, which calls `pcbgen.py` here:

1. Place parts from a `Spec` (outline, M3 holes, parts with pad nets, keep-outs, silkscreen text).
2. Route every net except GND on B.Cu with a grid A* router: 0.25 mm grid, 45 degree bends, 1.0 mm tracks, 0.3 mm
   clearance, nothing within 1.3 mm of the edge, and no non-GND copper within 4 mm of a hole centre. Failed nets
   are moved to the front and the routing is retried. Tracks given in `Spec.fixed` (net to polylines) are laid
   first, kept on every retry, and count as part of their net's tree, so a board can place the lines whose order
   matters by hand and leave the rest to the router.
3. Pour GND on B.Cu (0.4 mm clearance, 0.5 mm thermal spokes) and run KiCad's DRC with zones refilled.
4. Write the fabrication files (mirrored copper, toner copper, engrave and cut SVGs, 1:1 silkscreen PDF, Gerbers,
   drill, STEP) and `netlist.md`.

The copper is on B.Cu, so the right copper print depends on the process. Laser work on the copper face uses the
mirrored files (`-engrave.svg`, `-cut.svg`, and `-copper-mirrored.pdf` as the reference), which show the board as
seen from the copper side. Toner transfer uses `-copper-toner.pdf`, which is not mirrored, because ironing the
print onto the copper mirrors it once more; the mirrored print would give a mirrored board.

Run a board with KiCad's bundled Python, for example:

```
"<KiCad install>/bin/python" hardware/pcb/node-carrier/build.py
```

A board takes 10 to 100 seconds. To look at the result without KiCad, render the geometry it writes:

```
python hardware/pcb/tools/preview.py hardware/pcb/node-carrier/geometry.json carrier.png 46 66
```

(`preview.py` needs matplotlib.)

`make_footprints.py` writes `ProxiMesh.pretty`: headers with 2 mm pads, the 6 mm tactile switch, the Glyph S3
sockets (full and shortened), wire links, and the DRV8833 and MP1584 modules.
- The module footprints (16-pin DRV8833, SmartElex MP1584) are drawn from caliper measurements of the modules in the
  lab; their dimensions are parameters at the top of the script. Check them on the 1:1 print before etching.
- A wire link's two pads are both pad 1 and the footprint marks duplicate pad numbers as jumpers, so DRC treats the
  wire as joining them.
`template.kicad_pro` is the rev A project file whose design rules every board copies.
