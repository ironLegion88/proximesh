"""Figures for the final report. Numbers come from data-recordings.json, the simulator trace in
presentation/sim-view/data and the generated hardware renders; photos and the dashboard screenshot are in photos/."""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FIG = HERE / "figures"
FIG.mkdir(exist_ok=True)
INK, MUTE, BLUE, GOLD, GREEN, RED = "#222222", "#666666", "#1f4e79", "#8a6d1d", "#2e7d32", "#c0392b"
VAL = {"valid": "#2e7d32", "degraded": "#e6a700", "lost": "#c0392b"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTE, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 220, "figure.dpi": 100})


def save(fig, name, ext="png"):
    kw = {"pil_kwargs": {"quality": 88}} if ext == "jpg" else {}
    fig.savefig(FIG / f"{name}.{ext}", bbox_inches="tight", facecolor="white", **kw)
    plt.close(fig)


def bx(ax, x, y, w, h, text, fc="#ffffff", ec=BLUE, fs=8.5, lw=1.2, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.012", fc=fc, ec=ec, lw=lw, zorder=3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if bold else "normal", linespacing=1.25, zorder=4)


def arr(ax, p, q, ls="-", color=MUTE, style="-|>", rad=0.0, lw=1.1, conn=None):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=9, lw=lw, color=color, linestyle=ls,
                                 connectionstyle=conn or f"arc3,rad={rad}", shrinkA=1, shrinkB=1, zorder=2))


def lab(ax, x, y, text, ha="center", color=MUTE, fs=6.8, bg=True):
    ax.text(x, y, text, ha=ha, va="center", fontsize=fs, color=color, linespacing=1.2, zorder=5,
            bbox=dict(fc="white", ec="none", pad=1.0) if bg else None)


# ---------------------------------------------------------------- architecture
def architecture():
    fig, ax = plt.subplots(figsize=(9.6, 6.0))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    for y0, h, text, fc in [(0.85, 0.14, "1  Ranging\n    stock vendor\n    firmware", "#eaf1f8"),
                            (0.47, 0.36, "2  Positions,\n    on the\n    vehicles", "#f3f7ee"),
                            (0.17, 0.28, "3  Mesh\n4  Coordination", "#fbf5e6"),
                            (0.01, 0.15, "5  Observer", "#f4f4f4")]:
        ax.add_patch(Rectangle((0.0, y0), 1.0, h, fc=fc, ec="none", zorder=0))
        ax.text(0.01, y0 + h / 2, text, ha="left", va="center", fontsize=7.6, color=MUTE, fontweight="bold", linespacing=1.3)
    # ranging references
    bx(ax, 0.18, 0.87, 0.32, 0.09, "Qorvo DWM3001CDK anchors A1, A2, A3\nDS-TWR, channel 9, a block every 200 ms", fs=7.8)
    bx(ax, 0.62, 0.87, 0.32, 0.09, "Ai-Thinker BU03-Kit lane reference\nat the end of the car's lane", fs=7.8)
    # UGV
    ax.add_patch(FancyBboxPatch((0.17, 0.485), 0.37, 0.33, boxstyle="round,pad=0.003,rounding_size=0.012", fc="none", ec=GOLD, lw=1.2, ls="--", zorder=1))
    ax.text(0.53, 0.795, "UGV (built separately)", ha="right", fontsize=7.8, color=GOLD, fontweight="bold")
    bx(ax, 0.19, 0.655, 0.13, 0.085, "Qorvo tag\nDWM3001CDK", fs=8)
    bx(ax, 0.37, 0.64, 0.15, 0.115, "Jetson: parse,\n2-D solve, filter", ec=GOLD, fs=8)
    bx(ax, 0.27, 0.50, 0.25, 0.08, "UGV Glyph S3, node 30\nmotor hold on run_enable", ec=GOLD, fs=8)
    arr(ax, (0.32, 0.6975), (0.37, 0.6975)); lab(ax, 0.345, 0.722, "USB")
    arr(ax, (0.445, 0.64), (0.445, 0.58)); lab(ax, 0.47, 0.61, "USB")
    arr(ax, (0.255, 0.87), (0.255, 0.74), ls=(0, (3, 2)), color=BLUE, style="<|-|>"); lab(ax, 0.255, 0.80, "UWB", color=BLUE)
    # car
    ax.add_patch(FancyBboxPatch((0.58, 0.485), 0.405, 0.33, boxstyle="round,pad=0.003,rounding_size=0.012", fc="none", ec=GREEN, lw=1.2, ls="--", zorder=1))
    ax.text(0.975, 0.795, "Demo car (4WD, printed chassis)", ha="right", fontsize=7.8, color=GREEN, fontweight="bold")
    bx(ax, 0.61, 0.655, 0.14, 0.085, "BU03-Kit tag\non the mast", fs=8)
    bx(ax, 0.60, 0.50, 0.18, 0.11, "Car controller PCB\n2 x DRV8833, 4 x N20,\n3 x MP1584, kill switch", ec=GREEN, fs=7.4)
    bx(ax, 0.82, 0.50, 0.15, 0.24, "Car Glyph S3\nnode 6\n\nROUTE_1D:\nrange + encoders\n\nlease client", ec=GREEN, fs=8)
    arr(ax, (0.75, 0.6975), (0.82, 0.6975)); lab(ax, 0.785, 0.722, "UART")
    arr(ax, (0.78, 0.555), (0.82, 0.555), style="<|-|>")
    arr(ax, (0.68, 0.87), (0.68, 0.74), ls=(0, (3, 2)), color=BLUE, style="<|-|>"); lab(ax, 0.68, 0.80, "UWB", color=BLUE)
    # mesh
    ax.add_patch(FancyBboxPatch((0.17, 0.19), 0.815, 0.22, boxstyle="round,pad=0.003,rounding_size=0.012", fc="#fffdf7", ec=GOLD, lw=1.2, zorder=1))
    bx(ax, 0.20, 0.255, 0.11, 0.09, "Relay R1\nnode 2", ec=GOLD, fs=8)
    bx(ax, 0.34, 0.255, 0.11, 0.09, "Relay R2\nnode 3", ec=GOLD, fs=8)
    bx(ax, 0.48, 0.255, 0.15, 0.09, "Node F, node 4\ne-stop button", ec=GOLD, fs=8)
    bx(ax, 0.67, 0.245, 0.29, 0.11, "Zone coordinator, node 7\nleases; ZONE_STATUS with\nrun_enable every 150 ms", ec=RED, fs=8)
    ax.text(0.575, 0.215, "ESP-NOW on fixed channel 1: duplicate suppression, flooding, reverse-path unicast, acknowledged commands",
            ha="center", va="center", fontsize=7.2, color=GOLD)
    for x in (0.395, 0.895):
        arr(ax, (x, 0.50), (x, 0.41), style="<|-|>")
        lab(ax, x - 0.012, 0.455, "down: positions, requests\nup: grants, ZONE_STATUS", ha="right", fs=6.6)
    # observer
    bx(ax, 0.17, 0.035, 0.14, 0.09, "Bridge B, node 1\nGlyph S3", ec=MUTE, fs=8)
    bx(ax, 0.42, 0.025, 0.54, 0.11, "Laptop dashboard: map, zone card, event log, JSONL recorder,\nreplay, in-place calibrators. It watches; it never grants,\nnever sends run_enable or positions", ec=MUTE, fs=7.8)
    arr(ax, (0.235, 0.19), (0.235, 0.125)); lab(ax, 0.245, 0.157, "hears every frame", ha="left", bg=False)
    arr(ax, (0.31, 0.08), (0.42, 0.08)); lab(ax, 0.365, 0.10, "USB")
    save(fig, "fig-architecture")


# ---------------------------------------------------------------- mesh on the boards
def mesh_ring(R):
    ring = R["ring"]
    fig, (ax, bx2) = plt.subplots(1, 2, figsize=(8.0, 3.2), gridspec_kw={"width_ratios": [2.3, 1], "wspace": 0.30})
    ax.set_xlim(-0.23, 1.89); ax.set_ylim(-0.12, 1.14); ax.axis("off")
    pos = {"1": (0.0, 0.5), "2": (0.40, 0.88), "3": (0.40, 0.12), "7": (1.04, 0.88), "4": (1.04, 0.12),
           "6": (1.66, 0.42), "30": (1.66, 1.02)}
    name = {"1": "Bridge B", "2": "Relay R1", "3": "Relay R2", "7": "Coordinator", "4": "Node F", "6": "Car", "30": "UGV"}
    links = ring["links"]  # "a->b": a's neighbour report lists b
    drawn = set()
    tpos = {("4", "7"): 0.28}
    for k in links:
        a, b = k.split("->")
        pair = tuple(sorted((a, b), key=int))
        if pair in drawn:
            continue
        drawn.add(pair)
        back = f"{b}->{a}" in links
        pa, pb = pos[pair[0]], pos[pair[1]]
        if back or pair == ("7", "30"):
            rssi = max(links[x]["rssi_med"] for x in (k, f"{b}->{a}") if x in links)
            ax.plot([pa[0], pb[0]], [pa[1], pb[1]], color=BLUE, lw=2.0, zorder=1)
            t = tpos.get(pair, 0.5)
            dy = {("2", "7"): 0.06, ("3", "4"): 0.06, ("7", "30"): -0.065}.get(pair, 0.0)
            ax.text(pa[0] + (pb[0] - pa[0]) * t, pa[1] + (pb[1] - pa[1]) * t + dy, f"{rssi:.0f} dBm", fontsize=6.6, color=BLUE,
                    ha="center", va="center", bbox=None if dy else dict(fc="white", ec="none", pad=0.6), zorder=2)
        else:
            ax.plot([pa[0], pb[0]], [pa[1], pb[1]], color="#bbbbbb", lw=0.8, ls=(0, (2, 2)), zorder=0)
    mh = ring["min_hops_by_origin"]
    for n, (x, y) in pos.items():
        fc = "#fde2df" if n == "7" else ("#eef3e8" if n in ("6", "30") else "#ffffff")
        ax.add_patch(FancyBboxPatch((x - 0.20, y - 0.085), 0.40, 0.17, boxstyle="round,pad=0.005,rounding_size=0.02", fc=fc, ec=INK, lw=1.0, zorder=3))
        sub = "bridge" if n == "1" else f"{mh[n] + 1} link{'s' if mh[n] else ''} to B"
        ax.text(x, y + 0.025, name[n], ha="center", va="center", fontsize=7.0, fontweight="bold", zorder=4)
        ax.text(x, y - 0.04, sub, ha="center", va="center", fontsize=6.6, color=MUTE, zorder=4)
    ax.text(0.83, -0.11, "solid: links in the allowed-link lists, median RSSI from the neighbour reports\n"
            "dotted: frames the car heard that the lists exclude", ha="center", fontsize=7.0, color=MUTE, linespacing=1.3)
    order = ["2", "3", "7", "4", "6", "30"]
    H = ring["hops_by_origin"]
    cols = ["#1f4e79", "#4f81bd", "#9dc3e6", "#d9e7f5", "#f2f2f2"]
    for i, n in enumerate(order):
        tot = sum(H[n].values()); left = 0
        for h in range(5):
            c = H[n].get(str(h), 0) / tot
            if c:
                bx2.barh(i, c, left=left, color=cols[h], edgecolor="white", height=0.62)
                if c > 0.07:
                    bx2.text(left + c / 2, i, str(h), ha="center", va="center", fontsize=7, color="white" if h < 2 else INK)
                left += c
    bx2.set_yticks(range(len(order))); bx2.set_yticklabels([name[n] for n in order], fontsize=8)
    bx2.invert_yaxis(); bx2.set_xlim(0, 1); bx2.set_xlabel("share of copies that reached the bridge", fontsize=8)
    bx2.set_title("Relays each copy passed (number in bar)", fontsize=8.5, color=INK)
    save(fig, "fig-mesh-ring")


# ---------------------------------------------------------------- arena: accuracy against marked points (14 December)
def arena_frame(ax, A):
    """Arena top, zone, lane with its marks, the BU03 lane reference and the anchors, from the s1214 block."""
    g = A["arena"]
    ax.add_patch(Rectangle((0, 0), g["top_m"], g["top_m"], fc="#f7f7f7", ec=INK, lw=1.0, zorder=0))
    x0, x1, y0, y1 = g["zone_m"]
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#fde2df", ec=RED, lw=1.0, hatch="//", alpha=0.8, zorder=1))
    ax.text((x0 + x1) / 2, y1 + 0.05, "shared zone", fontsize=6.5, color=RED, ha="center")
    ly = g["lane_y_m"]
    ax.plot([g["lane_x0_m"], g["lane_x1_m"]], [ly, ly], color=GREEN, lw=2.0, solid_capstyle="butt", zorder=2)
    for name, sm in g["marks_s_m"].items():
        x = g["lane_x0_m"] + sm
        ax.plot([x, x], [ly - 0.04, ly + 0.04], color=GREEN, lw=1.0, zorder=2)
    ax.text(g["lane_x0_m"], ly - 0.13, "car lane, L0 to L5", fontsize=6.3, color=GREEN, ha="left")
    rx, ry = g["bu03_ref_m"]
    ax.plot([rx], [ry], marker="s", color=GREEN, ms=5.5, zorder=3)
    ax.text(rx - 0.04, ry - 0.10, "BU03\nreference", fontsize=6.0, color=GREEN, ha="right", va="top", linespacing=1.1)
    for an in A["anchors"]:
        left = an["x"] < 1.0
        ax.plot(an["x"], an["y"], marker="^", color=BLUE, ms=8, zorder=5)
        ax.text(an["x"] + (0.07 if left else -0.07), an["y"] + (-0.12 if an["y"] > 1.0 else 0.08), an["id"], fontsize=7.5,
                color=BLUE, fontweight="bold", ha="left" if left else "right")


def accuracy(R):
    A = R["s1214"]
    fig, (ax, bx2) = plt.subplots(1, 2, figsize=(8.0, 3.8), gridspec_kw={"width_ratios": [1.0, 1.1], "wspace": 0.30})
    arena_frame(ax, A)
    for p in A["tag_points"]:
        if p["config"] != "cal":
            continue
        cx, cy = zip(*p["cloud"])
        ax.scatter(cx, cy, s=1.2, color=GOLD, alpha=0.35, lw=0, zorder=4)
        mx, my = p["x"] + p["bias_x_m"], p["y"] + p["bias_y_m"]
        ax.plot([p["x"], mx], [p["y"], my], color=INK, lw=0.9, zorder=6)
        ax.plot(p["x"], p["y"], marker="+", color=INK, ms=7, mew=1.1, zorder=6)
        ax.plot(mx, my, marker="o", color=GOLD, ms=3.2, mec=INK, mew=0.5, zorder=7)
        dy = -0.13 if p["name"] not in ("G7", "G8", "G9") else 0.09
        ax.text(p["x"], p["y"] + dy, f'{p["name"]} {100 * p["err_m_p50"]:.0f}', fontsize=6.4, ha="center", color=INK, zorder=8,
                bbox=dict(fc="white", ec="none", pad=0.4, alpha=0.8))
    ax.set_xlim(-0.15, 2.55); ax.set_ylim(-0.15, 2.55); ax.set_aspect("equal")
    ax.set_xlabel("x (m), arena frame"); ax.set_ylabel("y (m)")
    ax.set_title("Qorvo tag: true (+), mean fix (o), median error (cm)", fontsize=7.6)
    # the car on its lane marks
    roles = A["arena"]["mark_roles"]
    fit = {"L0", "L3", "L5"}
    for pas, off, mk in [(1, -0.012, "o"), (2, 0.012, "s")]:
        ms_ = [m for m in A["car_marks"] if m["pass"] == pas]
        xs = [m["s"] + off for m in ms_]
        ys = [m["err_mm_mean"] for m in ms_]
        es = [m["err_mm_sd"] for m in ms_]
        bx2.errorbar(xs, ys, yerr=es, fmt=mk, ms=4.5, color=BLUE if pas == 1 else GOLD, ecolor=MUTE, elinewidth=0.8, capsize=2,
                     label=f"pass {pas}: mean and SD of the VALID estimates")
    bx2.axhline(0, color=INK, lw=0.7)
    z = A["arena"]["marks_s_m"]
    bx2.axvspan(z["L3"], z["L4"], color="#fde2df", zorder=0)
    bx2.text((z["L3"] + z["L4"]) / 2, -150, "zone", fontsize=6.5, color=RED, ha="center")
    for name, sm in z.items():
        ha, dx = {"L0": ("right", -0.012), "L1": ("left", 0.012), "L4": ("right", -0.012), "L5": ("left", 0.012)}.get(name, ("center", 0.0))
        bx2.text(sm + dx, -195, name + ("*" if name in fit else ""), fontsize=7, ha=ha, color=INK)
    bx2.set_ylim(-215, 310); bx2.set_xlim(-0.1, 1.7)
    bx2.set_xlabel("true position along the route, s (m)"); bx2.set_ylabel("estimate minus true s (mm)")
    bx2.set_title("Car ROUTE_1D on its lane marks (* used in the fit)", fontsize=7.6)
    bx2.legend(fontsize=6.6, loc="upper center", bbox_to_anchor=(0.62, 1.0), frameon=False)
    save(fig, "fig-accuracy")


# ---------------------------------------------------------------- arena: two lease cycles on real positions
# The coordinator's occupancy test for the car (core/coord/pm_zone.c with apps/coordinator/main/zone_config.h): the car
# is outside when [s - l_rear - d, s + l_front + d] misses [entry, exit], with d = 2.45 sigma + v_max * age + margin.
CAR_L_FRONT, CAR_L_REAR, CAR_VMAX, ZONE_MARGIN, ENTRY, EXIT = 0.120, 0.080, 0.300, 0.050, 1.000, 1.500


def car_outside_limits(T, age_s=0.010):
    """s below lo or above hi passes the outside test, for the car's median reported sigma in the timeline window."""
    vals = sorted(p[2] for p in T["car"] if p[3] == "VALID")
    sig = vals[len(vals) // 2] / 1000
    d = 2.45 * sig + CAR_VMAX * age_s + ZONE_MARGIN
    return ENTRY - CAR_L_FRONT - d, EXIT + CAR_L_REAR + d


def lease_run(R):
    T = R["s1214"]["timeline"]
    g = R["s1214"]["arena"]["marks_s_m"]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8.0, 3.6), sharex=True, gridspec_kw={"height_ratios": [2.6, 1], "hspace": 0.10})
    a1.axhspan(g["L3"], g["L4"], color="#fde2df", zorder=0)
    a1.text(1.5, (g["L3"] + g["L4"]) / 2, "zone", fontsize=6.8, color=RED, va="center")
    lo, hi = car_outside_limits(T)
    for y, txt in [(lo, f"confirmable outside below {lo:.2f} m"), (hi, f"confirmable outside above {hi:.2f} m (beyond the lane)")]:
        a1.axhline(y, color=GREEN, lw=0.8, ls=(0, (4, 2)))
        a1.text(1.5 if y > 1 else 86, y + 0.03, txt, fontsize=6.4, color=GREEN, va="bottom")
    a1.axhline(g["L5"], color=MUTE, lw=0.6, ls=":"); a1.text(T["span_s"] - 1, g["L5"] + 0.03, "route end", fontsize=6.3, color=MUTE, ha="right")
    a1.axhline(g["L2"], color=MUTE, lw=0.6, ls=":"); a1.text(T["span_s"] - 1, g["L2"] + 0.03, "stop line", fontsize=6.3, color=MUTE, ha="right")
    c = [p for p in T["car"] if p[3] == "VALID"]
    a1.plot([p[0] for p in c], [p[1] / 1000 for p in c], color=BLUE, lw=1.1, marker=".", ms=2.2, zorder=3, label="car estimate s (VALID)")
    a1.set_ylabel("car s (m)"); a1.set_ylim(-0.1, 2.0)
    for t, lid, basis in T["clearances"]:
        a1.axvline(t, color=GREEN, lw=0.9)
    marks = []
    for t, st, lid, re_ in T["zone"]:
        if st == "GRANTED":
            marks.append((t, f"GRANT {lid}"))
        elif st == "CLEARING":
            marks.append((t, "RELEASE"))
    for i, (t, txt) in enumerate(marks):
        if 0 <= t <= T["span_s"]:
            a1.axvline(t, color=INK, lw=0.6, ls=":")
            a1.annotate(txt, (t, 1.0), xycoords=("data", "axes fraction"), xytext=(2, 2 + 9 * (txt == "RELEASE")), textcoords="offset points",
                        fontsize=6.4, color=INK, ha="left", va="bottom", annotation_clip=False)
    col = {"GRANTED": "#9dc3e6", "CLEARING": "#f5d78e", "FREE": "#a9d18e", "UNCERTAIN": "#f4a9a0", "BOOT_GRACE": "#d9d9d9"}
    zs = T["zone"] + [[T["span_s"], None, None, None]]
    for (t0, st, lid, _), (t1, *_r) in zip(zs, zs[1:]):
        a, b = max(t0, 0), min(t1, T["span_s"])
        if b <= a or st is None:
            continue
        a2.add_patch(Rectangle((a, 0.2), b - a, 0.5, fc=col.get(st, "#ffffff"), ec=INK, lw=0.5))
        if b - a > 10:
            a2.text((a + b) / 2, 0.45, st, ha="center", va="center", fontsize=6.2)
    a2.set_ylim(0, 1); a2.set_yticks([]); a2.spines["left"].set_visible(False)
    a2.text(0.5, 0.88, "zone state at the coordinator", fontsize=6.6, color=MUTE, va="center")
    a2.legend(handles=[Rectangle((0, 0), 1, 1, fc=col[k], ec=INK, lw=0.5, label=k) for k in ("GRANTED", "CLEARING", "UNCERTAIN", "FREE")],
              fontsize=6.4, ncol=4, loc="upper right", bbox_to_anchor=(1.0, 1.12), frameon=False, handlelength=1.2)
    a2.set_xlim(0, T["span_s"]); a2.set_xlabel(f"time (s) from {T['t0'][:8]} UTC, 14 December")
    save(fig, "fig-lease-run")


# ---------------------------------------------------------------- lease state machine
def lease_machine():
    fig, ax = plt.subplots(figsize=(5.8, 2.8))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    W, H = 0.19, 0.11
    S = {"BOOT_GRACE": (0.10, 0.50), "FREE": (0.34, 0.50), "GRANTED": (0.60, 0.88), "CLEARING": (0.895, 0.50), "UNCERTAIN": (0.60, 0.12)}
    fc = {"BOOT_GRACE": "#f2f2f2", "FREE": "#e3f1e0", "GRANTED": "#dce8f5", "CLEARING": "#fbf0d5", "UNCERTAIN": "#fde2df"}
    for s, (x, y) in S.items():
        bx(ax, x - W / 2, y - H / 2, W, H, s.replace("_", " "), fc=fc[s], ec=INK, fs=7.8, bold=True)
    c = "#444444"; L = 7.2
    arr(ax, (0.195, 0.50), (0.245, 0.50), color=c)
    lab(ax, 0.22, 0.645, "grace over; all\nconfirmed outside", color=c, fs=L)
    arr(ax, (0.10, 0.445), (0.505, 0.12), color=c, conn="angle,angleA=-90,angleB=180,rad=0")
    lab(ax, 0.02, 0.03, "grace over; a vehicle not confirmed outside (LOST counts as inside)", ha="left", color=c, fs=L)
    arr(ax, (0.38, 0.555), (0.505, 0.86), color=c)
    lab(ax, 0.44, 0.80, "REQUEST at queue\nhead; all others\ntest OUTSIDE", ha="right", color=c, fs=L)
    arr(ax, (0.695, 0.86), (0.86, 0.555), color=c)
    lab(ax, 0.78, 0.80, "RELEASE of the\ncurrent lease", ha="left", color=c, fs=L)
    arr(ax, (0.80, 0.50), (0.435, 0.50), color=c)
    lab(ax, 0.72, 0.59, "holder outside:\n3 VALID fixes\nover 300 ms", color=c, fs=L, bg=False)
    arr(ax, (0.58, 0.825), (0.58, 0.175), color=c)
    lab(ax, 0.57, 0.66, "lease\nexpired", ha="right", color=c, fs=L)
    arr(ax, (0.62, 0.175), (0.62, 0.825), color=c)
    lab(ax, 0.63, 0.32, "evacuation\nlease", ha="left", color=c, fs=L)
    arr(ax, (0.865, 0.445), (0.695, 0.13), color=c)
    lab(ax, 0.84, 0.24, "holder stale,\nor 3 s without\nconfirmation", ha="left", color=c, fs=L)
    arr(ax, (0.505, 0.15), (0.36, 0.445), color=c)
    lab(ax, 0.40, 0.24, "holder released\nand outside, or\noperator clear", ha="right", color=c, fs=L)
    save(fig, "fig-lease")


# ---------------------------------------------------------------- coordinator loss in the simulator
def sim_timeline():
    s = (REPO / "presentation" / "sim-view" / "data" / "crossroads.js").read_text(encoding="utf-8")
    key = 'PM_SIM.traces["crossroads"] = '
    j = json.loads(s[s.index(key) + len(key):s.rindex("}") + 1])
    t = j["frames"]["t"]; dt = j["frames"]["dt"]
    t0, t1 = 34.0, 74.0
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8.0, 3.4), sharex=True, gridspec_kw={"height_ratios": [2.4, 1], "hspace": 0.12})
    for a in (a1, a2):
        a.axvspan(41.34, 56.34, color="#efefef", zorder=0); a.axvspan(56.34, 65.34, color="#fbf0d5", zorder=0, alpha=0.7)
    idx = [i for i, tt in enumerate(t) if t0 <= tt <= t1]
    for aid, d in j["frames"]["agents"].items():
        xs, ys = d["x"], d["y"]
        sp = [math.nan] + [math.hypot(xs[i] - xs[i - 1], ys[i] - ys[i - 1]) / dt for i in range(1, len(xs))]
        sp = [x if x < 2.0 else math.nan for x in sp]  # a vehicle that leaves the map re-enters at its start: not motion
        hi = aid == "v4"
        a1.plot([t[i] for i in idx], [sp[i] for i in idx], color=RED if hi else "#9aa5b1", lw=1.7 if hi else 0.8, zorder=3 if hi else 2,
                label="V4, inside the zone at the fault" if hi else None)
    a1.plot([], [], color="#9aa5b1", lw=0.8, label="the other seven vehicles")
    a1.set_ylabel("speed (m/s)"); a1.set_ylim(-0.05, 1.32)
    a1.legend(fontsize=7, loc="center", bbox_to_anchor=(0.39, 0.55), frameon=False, ncol=1)
    for x, txt, row in [(41.34, "unplugged", 0), (41.79, "all stop, +0.45 s", 1), (47.63, "V4 lease expires", 0),
                        (56.34, "power back", 0), (65.34, "evacuation lease", 0), (69.10, "normal grants", 1)]:
        a1.axvline(x, color=MUTE, lw=0.6, ls=":")
        a1.annotate(txt, (x, 1.0 + 0.075 * row), xycoords=("data", "axes fraction"), xytext=(2, 3), textcoords="offset points",
                    fontsize=6.8, color=INK, ha="left", va="bottom", annotation_clip=False)
    segs, cur, tc = [], "GRANTED", t0
    for e in j["events"]:
        if not (t0 <= e["t"] <= t1):
            continue
        if e["kind"] == "fault":
            segs.append((tc, e["t"], cur)); cur, tc = "NO COORDINATOR", e["t"]
        elif e["kind"] == "recover" and "boots" in e["text"]:
            segs.append((tc, e["t"], cur)); cur, tc = "BOOT_GRACE", e["t"]
        elif e["who"] == "C" and "->" in e["text"] and e["text"].startswith("Zone 1:"):
            segs.append((tc, e["t"], cur)); cur, tc = e["text"].split("->")[1].split("(")[0].strip(), e["t"]
    segs.append((tc, t1, cur))
    col = {"GRANTED": "#9dc3e6", "CLEARING": "#f5d78e", "FREE": "#a9d18e", "UNCERTAIN": "#f4a9a0", "BOOT_GRACE": "#d9d9d9", "NO COORDINATOR": "#ffffff"}
    for a, b, st in segs:
        a2.add_patch(Rectangle((a, 0.2), b - a, 0.5, fc=col.get(st, "#ffffff"), ec=INK, lw=0.5))
        if b - a > 2.6:
            a2.text((a + b) / 2, 0.45, st.replace("_", " "), ha="center", va="center", fontsize=6.4)
    a2.annotate("UNCERTAIN for 0.05 s", (65.36, 0.7), xytext=(61.0, 0.88), fontsize=6.4, color=INK, ha="center", va="center",
                arrowprops=dict(arrowstyle="-", lw=0.6, color=INK))
    a2.set_ylim(0, 1); a2.set_yticks([]); a2.spines["left"].set_visible(False)
    a2.set_xlabel("simulated time (s)"); a2.set_xlim(t0, t1)
    a2.text(t0 + 0.2, 0.88, "zone state at the coordinator", fontsize=6.8, color=MUTE, va="center")
    save(fig, "fig-sim-timeline")


# ---------------------------------------------------------------- images
def crop_dark(im, thr=24, pad=12):
    g = im.convert("L").point(lambda p: 255 if p > thr else 0)
    b = g.getbbox()
    return im.crop((max(b[0] - pad, 0), max(b[1] - pad, 0), min(b[2] + pad, im.width), min(b[3] + pad, im.height))) if b else im


def whiten_background(im, thresh=28):
    im = im.convert("RGB")
    for xy in [(0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1)]:
        if sum(im.getpixel(xy)) < 3 * thresh:
            ImageDraw.floodfill(im, xy, (255, 255, 255), thresh=thresh)
    return im


def shrink(im, max_w=1500):
    return im if im.width <= max_w else im.resize((max_w, int(im.height * max_w / im.width)), Image.LANCZOS)


def image_panels(ims, labels, name, width=9.6, ext="png"):
    ratios = [im.width / im.height for im in ims]
    h = width / (sum(ratios) + 0.04 * (len(ims) - 1))
    fig, axs = plt.subplots(1, len(ims), figsize=(width, h + 0.3), gridspec_kw={"width_ratios": ratios, "wspace": 0.04})
    for a, im, l in zip(axs, ims, labels):
        a.imshow(im); a.set_xticks([]); a.set_yticks([])
        for s in a.spines.values():
            s.set_visible(False)
        a.set_xlabel(l, fontsize=8.5, color=INK, labelpad=4)
    save(fig, name, ext)


def images():
    pcb = REPO / "hardware" / "pcb" / "car-controller" / "docs"
    ph = HERE / "photos"
    image_panels([shrink(crop_dark(Image.open(pcb / f"car-controller-{s}.png").convert("RGB"))) for s in ("top", "bottom")]
                 + [shrink(Image.open(ph / "node-boards.jpg"))],
                 ["(a) car controller, component side", "(b) car controller, copper side", "(c) node carrier boards,\nnot populated"],
                 "fig-pcb", ext="jpg")
    exploded = whiten_background(Image.open(REPO / "presentation" / "assets" / "renders" / "car-exploded.png"))
    image_panels([shrink(exploded), shrink(Image.open(ph / "car-built.jpg"))],
                 ["(a) exploded CAD model", "(b) as built, with the BU03 mast"], "fig-car", ext="jpg")
    image_panels([shrink(Image.open(ph / "anchors-and-car.jpg")), shrink(Image.open(ph / "anchor-box-back.jpg"))],
                 ["(a) anchor boxes A1 to A3 beside the car", "(b) the back of an anchor box"], "fig-anchors", ext="jpg")
    image_panels([shrink(Image.open(ph / "arena-bu03-lane.jpg")), shrink(Image.open(ph / "tag-on-plate.jpg"))],
                 ["(a) car BU03 on the lane (right), lane reference at the far edge (left)", "(b) the Qorvo tag on a printed plate"],
                 "fig-arena-photos", ext="jpg")
    # the arena map and the zone card, without the header, positions table and footer
    Image.open(ph / "dashboard-route-end-uncertain.png").convert("RGB").crop((18, 86, 1582, 802)).save(FIG / "fig-dashboard.png")


def all_figs():
    R = json.loads((HERE / "data-recordings.json").read_text(encoding="utf-8"))
    architecture(); mesh_ring(R); accuracy(R); lease_run(R); lease_machine(); sim_timeline(); images()


if __name__ == "__main__":
    all_figs()
