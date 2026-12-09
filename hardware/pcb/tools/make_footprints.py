"""Write the ProxiMesh footprints that the stock KiCad libraries do not have.

Run with any Python 3 (no KiCad module needed); writes into ``ProxiMesh.pretty`` next to this file. Module
footprints (DRV8833, MP1584) are drawn from caliper measurements of the lab's modules; check them against the
real modules on the 1:1 silkscreen print before etching. Their pin positions are parameters at the top of the file.
"""
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ProxiMesh.pretty")
PAD = 2.0      # header pad diameter for the in-house process
DRILL = 1.0

# ----------------------------------------------------------------------------- module dimensions (measured)
# DRV8833 two-channel module in the 16-pin TB6612-style layout (red board, 21 x 18 mm): two rows of 8 pins,
# 2.54 mm pitch, rows DRV_ROW apart. Pin names top to bottom as seen from the component side, the input row on
# the left. Read from the module's back silkscreen, which lists them left to right as
# GND NC BIN2 BIN1 STBY AIN1 AIN2 NC / GND BO1 BO2 AO2 AO1 GND NC VM.
# None leaves that position without a pad: the module's last input-row pin (NC) is not fitted, so a board track
# can pass under it.
DRV_ROW = 15.0                                                           # caliper-measured
DRV_LEFT = ["GND", "NC1", "BIN2", "BIN1", "STBY", "AIN1", "AIN2", None]   # input row
DRV_RIGHT = ["GND", "BO1", "BO2", "AO2", "AO1", "GND", "NC2", "VM"]       # output row
DRV_BODY = (18.0, 21.0)                                                   # across x along the rows, measured

# SmartElex MP1584 buck module, 22.2 x 17.0 mm. Each terminal is a pair of holes 2.54 mm apart in a corner. Seen
# from the component side with the input on the left: IN- top left, IN+ bottom left, OUT- top right, OUT+ bottom
# right (the back silkscreen shows the mirror image).
MP_W, MP_H = 22.2, 17.0          # outline, caliper-measured
MP_PX = 19.0                     # hole column spacing across the long side, IN to OUT (caliper-measured)
MP_PY = (4.46, 7.0)              # inner and outer hole rows above and below the centre: outer rows 14.0 apart


def _hdr(name, descr, tags):
    return [f'(footprint "{name}"', '  (version 20240108)', '  (generator "proximesh_make_footprints")',
            '  (layer "F.Cu")', f'  (descr "{descr}")', f'  (tags "{tags}")',
            f'  (property "Reference" "REF**" (at 0 -3 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))',
            f'  (property "Value" "{name}" (at 0 -4.5 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))',
            '  (attr through_hole)']


def _rect(x0, y0, x1, y1, layer, w=0.15):
    return f'  (fp_rect (start {x0:.3f} {y0:.3f}) (end {x1:.3f} {y1:.3f}) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}"))'


def _text(t, x, y, layer="F.SilkS", size=0.8):
    return f'  (fp_text user "{t}" (at {x:.3f} {y:.3f}) (layer "{layer}") (effects (font (size {size} {size}) (thickness 0.12))))'


def _pad(num, x, y, size=PAD, drill=DRILL, shape=None):
    shape = shape or ("rect" if num == "1" else "circle")
    return (f'  (pad "{num}" thru_hole {shape} (at {x:.3f} {y:.3f}) (size {size} {size}) (drill {drill}) '
            '(layers "*.Cu" "*.Mask"))')


def _save(name, lines):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".kicad_mod"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines + [")"]) + "\n")


def header(n, kind="Header"):
    name = f"{kind}_1x{n:02d}_P2.54mm_2mmPads"
    lines = _hdr(name, f"1x{n} 2.54 mm {kind.lower()} position, 2.0 mm pads with 1.0 mm drill for in-house etching",
                 "header 2.54mm in-house")
    lines.append(_rect(-1.27, -1.27, 1.27, (n - 1) * 2.54 + 1.27, "F.SilkS"))
    lines.append(_rect(-1.6, -1.6, 1.6, (n - 1) * 2.54 + 1.6, "F.CrtYd", 0.05))
    for i in range(n):
        lines.append(_pad(str(i + 1), 0, i * 2.54))
    _save(name, lines)


def tactile():
    name = "SW_Tactile_6x6mm_THT"
    lines = _hdr(name, "6 x 6 mm THT tactile switch. Pads 1 and 2 carry the switch; the other two legs are the "
                       "internal duplicates and are left unconnected", "switch tactile 6mm")
    lines.append(_rect(0.25, -0.75, 6.25, 5.25, "F.SilkS"))
    lines.append(_rect(-1.25, -1.25, 7.75, 5.75, "F.CrtYd", 0.05))
    lines.append(f'  (fp_circle (center 3.25 2.25) (end 4.95 2.25) (stroke (width 0.15) (type solid)) (fill no) (layer "F.SilkS"))')
    lines.append(_pad("1", 0, 0, 2.0, 1.1, "circle"))
    lines.append(_pad("2", 0, 4.5, 2.0, 1.1, "circle"))
    lines.append('  (pad "" thru_hole circle (at 6.5 0) (size 2 2) (drill 1.1) (layers "*.Cu" "*.Mask"))')
    lines.append('  (pad "" thru_hole circle (at 6.5 4.5) (size 2 2) (drill 1.1) (layers "*.Cu" "*.Mask"))')
    _save(name, lines)


def drv8833():
    name = "DRV8833_Module_2x8"
    lines = _hdr(name, "DRV8833 two-channel motor driver module, 16-pin TB6612-style layout: two rows of 8, "
                       f"2.54 mm pitch, rows {DRV_ROW} mm apart, no pad for the input row's last pin (NC). "
                       "Check against the module on the 1:1 print before etching", "DRV8833 module")
    w, h = DRV_BODY
    cx, cy = DRV_ROW / 2, 3.5 * 2.54
    lines.append(_rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, "F.SilkS"))
    lines.append(_rect(cx - w / 2 - 0.5, cy - h / 2 - 0.5, cx + w / 2 + 0.5, cy + h / 2 + 0.5, "F.CrtYd", 0.05))
    for i, n in enumerate(DRV_LEFT):
        if n is None:
            lines.append(_text("x", 0, i * 2.54, size=0.7))
            continue
        lines.append(_pad(n, 0, i * 2.54, shape="rect" if i == 0 else "circle"))
        lines.append(_text(n, 2.8, i * 2.54, size=0.7))
    for i, n in enumerate(DRV_RIGHT):
        lines.append(_pad(n, DRV_ROW, i * 2.54, shape="circle"))
        lines.append(_text(n, DRV_ROW - 2.8, i * 2.54, size=0.7))
    _save(name, lines)


def mp1584():
    name = "MP1584_Module"
    lines = _hdr(name, "SmartElex MP1584 buck module, a pair of holes per terminal in each corner. Hole positions "
                       "are caliper-measured: check against the module on the 1:1 print before etching",
                 "MP1584 buck module")
    lines.append(_rect(-MP_W / 2, -MP_H / 2, MP_W / 2, MP_H / 2, "F.SilkS"))
    lines.append(_rect(-MP_W / 2 - 0.5, -MP_H / 2 - 0.5, MP_W / 2 + 0.5, MP_H / 2 + 0.5, "F.CrtYd", 0.05))
    x = MP_PX / 2
    corners = {"IN-": (-x, -1), "IN+": (-x, 1), "OUT-": (x, -1), "OUT+": (x, 1)}
    for n, (px, sy) in corners.items():
        for dy in MP_PY:
            lines.append(_pad(n, px, sy * dy, 2.2, 1.1, "circle"))
        lines.append(_text(n, px + (3.4 if px < 0 else -3.8), sy * (MP_PY[0] + MP_PY[1]) / 2, size=0.7))
    _save(name, lines)


def glyph_short():
    """Glyph S3 on shortened sockets (1x10 + 1x15): no pads for EN (11), BAT (12) and RST (13).

    Those three Glyph pins hang free above the board. Leaving their pads out opens a routing gap below each
    header row, which a single copper layer needs to get tracks out from under the module.
    """
    src = os.path.join(OUT, "Glyph_S3_Sockets.kicad_mod")
    with open(src, encoding="utf-8") as f:
        lines = f.read().splitlines()
    out = []
    for ln in lines:
        t = ln.strip()
        if t.startswith('(pad "11"') or t.startswith('(pad "12"') or t.startswith('(pad "13"'):
            continue
        ln = ln.replace('"Glyph_S3_Sockets"', '"Glyph_S3_Sockets_Short"')
        ln = ln.replace("on female headers: 1x16 + 1x12", "on shortened female headers: 1x15 (pins 14-28) + 1x10 "
                        "(pins 1-10), no pads for EN, BAT and RST (11-13); full rows are 1x16 + 1x12")
        ln = ln.replace('"1x16"', '"1x15"').replace('"1x12"', '"1x10"')
        out.append(ln)
    if out and out[-1].strip() == ")":
        out.pop()
    _save("Glyph_S3_Sockets_Short", out)


def wire_link(pitch):
    name = f"WireLink_P{pitch:.2f}mm"
    lines = _hdr(name, f"Solid wire link on the top side, {pitch} mm pitch. Both pads are pad 1, joined by the "
                       "wire", "wire link jumper")
    lines.insert(-1, "  (duplicate_pad_numbers_are_jumpers yes)")
    lines.append(f'  (fp_line (start 0 0) (end {pitch} 0) (stroke (width 0.3) (type solid)) (layer "F.SilkS"))')
    lines.append(_pad("1", 0, 0, 2.0, 1.0, "circle"))
    lines.append(_pad("1", pitch, 0, 2.0, 1.0, "circle"))
    _save(name, lines)


if __name__ == "__main__":
    for n in (2, 3, 4, 5, 6, 9, 14):
        header(n)
    glyph_short()
    tactile()
    drv8833()
    mp1584()
    for p in (5.08, 7.62, 10.16, 12.7, 15.24):
        wire_link(p)
    print("written to", OUT)
