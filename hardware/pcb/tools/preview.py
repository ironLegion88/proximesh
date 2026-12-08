"""Render a board preview PNG from pcbgen.dump_geometry JSON (run with a Python that has matplotlib)."""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle

src, out, w, h = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
d = json.load(open(src))
scale = 0.12  # inches per mm
fig, ax = plt.subplots(figsize=((w + 4) * scale, (h + 4) * scale), dpi=150)
fig.subplots_adjust(0, 0, 1, 1)
PT = scale * 72  # points per mm
ax.add_patch(Rectangle((0, 0), w, h, fill=False, ec="k", lw=1))
for poly in d["fills"]:
    hole = poly and poly[-1] is None
    pts = [p for p in poly if p]
    ax.add_patch(Polygon(pts, closed=True, fc="white" if hole else "#cfe8cf", ec="none", zorder=1 if not hole else 2))
for k in d["keepouts"]:
    ax.add_patch(Rectangle((k[0], k[1]), k[2] - k[0], k[3] - k[1], fill=False, ec="orange", hatch="//", lw=0.5, zorder=3))
cols = {}
pal = plt.get_cmap("tab20")
for t in d["tracks"]:
    c = cols.setdefault(t["net"], pal(len(cols) % 20))
    ax.plot([t["ax"], t["bx"]], [t["ay"], t["by"]], color=c, lw=t["w"] * PT, solid_capstyle="round", zorder=4)
for p in d["pads"]:
    c = cols.get(p["net"], "#888888") if p["net"] else "#bbbbbb"
    if p["circle"]:
        ax.add_patch(Circle((p["x"], p["y"]), p["w"] / 2, fc=c, ec="k", lw=0.3, zorder=5))
    else:
        ax.add_patch(Rectangle((p["x"] - p["w"] / 2, p["y"] - p["h"] / 2), p["w"], p["h"], fc=c, ec="k", lw=0.3, zorder=5))
    if p["drill"]:
        ax.add_patch(Circle((p["x"], p["y"]), p["drill"] / 2, fc="white", ec="none", zorder=6))
    ax.text(p["x"], p["y"], p["net"][:6], fontsize=2.5, ha="center", va="center", zorder=7)
for q in d["parts"]:
    ax.add_patch(Rectangle((q["x0"], q["y0"]), q["x1"] - q["x0"], q["y1"] - q["y0"], fill=False, ec="#4444aa", lw=0.3, ls=":", zorder=3))
    ax.text(q["x0"], q["y0"] - 0.3, q["ref"], fontsize=4, color="#2222aa", zorder=8)
ax.set_xlim(-2, w + 2)
ax.set_ylim(h + 2, -2)
ax.set_aspect("equal")
ax.set_title("component side view (copper on the back)", fontsize=6)
fig.savefig(out)
