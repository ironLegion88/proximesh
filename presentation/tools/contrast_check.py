"""WCAG contrast audit for the ProxiMesh tokens (scheme A, datasheet; scheme B, PCB) as the deck, the dashboard and the
simulation viewer use them.
Run: python presentation/tools/contrast_check.py   (reads ../tokens.css)
Text pairs must be >= 4.5:1, graphics (lines, marks, borders, wires) >= 3:1. Exit 1 on any failure."""
import os
import re
import sys

here = os.path.dirname(os.path.abspath(__file__))
css = open(os.path.join(os.path.dirname(here), "tokens.css"), encoding="utf-8").read()
V = {k: v for k, v in re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})\b", css)}


def rgb(h): h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
def lin(c): c /= 255; return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
def lum(c): r, g, b = (lin(x) for x in c); return .2126 * r + .7152 * g + .0722 * b
def ratio(a, b): la, lb = sorted((lum(a), lum(b)), reverse=True); return (la + .05) / (lb + .05)
def C(n): return rgb(V[n]) if n in V else rgb(n)


CALLOUT = "#083E25"   # rgba(8,62,37,.92) over the soldermask

# the grid lines are thin and translucent, so text is checked against the paper itself; paper-lo only backs hover states
text, gfx = [], []
for bgn in ("paper", "paper-hi"):
    for fgn in ("ink", "ink-2", "grey", "pen", "dat", "ok", "warn", "bad", "idle"):
        text.append((f"A: {fgn} text on {bgn}", C(fgn), C(bgn)))
for fgn in ("ink", "ink-2"):
    text.append((f"A: {fgn} text on paper-lo", C(fgn), C("paper-lo")))
for bgn in ("ink", "ok", "warn", "bad", "info", "idle", "dat"):
    text.append((f"A: paper-hi text on a {bgn} band", C("paper-hi"), C(bgn)))
text.append(("A: paper text on the dark event log", C("paper"), rgb("#111418")))
for fg in ("#AEB6BF", "#8F99A3", "#EEF1F4", "#D6DCE2", "#97A1AB"):
    text.append((f"A: timing capture text {fg} on its panel", rgb(fg), rgb("#111418")))
for fgn, bgn in (("silk", "mask"), ("gold", "mask"), ("silk-2", "mask"), ("silk", "mask-dk")):
    text.append((f"B: {fgn} text on {bgn}", C(fgn), C(bgn)))
text.append(("B: callout body text on the callout", rgb("#E4EEE8"), rgb(CALLOUT)))
text.append(("B: silk text on the callout", C("silk"), rgb(CALLOUT)))
text.append(("B: mask-dark ref text on gold", rgb("#0A4A2D"), C("gold")))
text.append(("B: gold note text on mask", C("gold"), C("mask")))

for fgn in ("ink", "pwr", "dat", "sig-dk", "pen", "idle"):
    gfx.append((f"A: {fgn} line on paper", C(fgn), C("paper")))
for fgn in ("ok", "warn", "bad"):
    gfx.append((f"A: {fgn} zone outline on paper", C(fgn), C("paper")))
for fg in ("#5AA9FF", "#FF5B4F", "#FFC22E"):
    gfx.append((f"A: logic trace {fg} on the capture panel", rgb(fg), rgb("#111418")))
gfx.append(("B: silk leader line on mask", C("silk"), C("mask")))
gfx.append(("B: gold pad on mask", C("gold"), C("mask")))

fails = 0
for title, pairs, need in (("text (>= 4.5:1)", text, 4.5), ("graphics (>= 3:1)", gfx, 3.0)):
    print(title)
    for name, fg, bg in pairs:
        r = ratio(fg, bg); ok = r >= need; fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {r:5.2f}  {name}")
print("all pairs pass" if not fails else f"{fails} pair(s) below the threshold")
sys.exit(1 if fails else 0)
