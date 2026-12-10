"""Build a single-sided in-house PCB from a Python description.

Placement, nets, a grid maze router on B.Cu, a GND pour, DRC and the fabrication outputs used by the lab's
laser-etch process (mirrored copper, engrave and cut SVGs, an unmirrored copper print for toner transfer, 1:1
silkscreen, Gerbers and drill).

Run with KiCad's bundled Python, which provides ``pcbnew``::

    "<KiCad install>/bin/python" hardware/pcb/<board>/build.py

Process rules (same as the node carrier rev A and the UGV controller board): copper on B.Cu only, every part on
the top side, tracks 1.0 mm (wider for power nets), 0.3 mm clearance, bends of 45 degrees, no non-GND copper
within 4 mm of an M3 hole, tracks at least 1.3 mm from the board edge, GND pour with 0.4 mm clearance and 0.5 mm
thermal spokes.
"""
from __future__ import annotations

import heapq
import json
import math
import os
import random
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass, field

import numpy as np
import pcbnew

BIN = os.path.dirname(os.path.abspath(sys.executable))
KICAD_CLI = os.path.join(BIN, "kicad-cli.exe" if os.name == "nt" else "kicad-cli")
STOCK_FP = os.path.normpath(os.path.join(BIN, "..", "share", "kicad", "footprints"))
TOOLS = os.path.dirname(os.path.abspath(__file__))
LOCAL_FP = os.path.join(TOOLS, "ProxiMesh.pretty")

TRACK = 1.0
CLEARANCE = 0.3
EDGE_KEEP = 1.3        # track centre-line distance kept from the board edge, minus half the track width
HOLE_KEEP = 4.0        # no non-GND copper within this distance of an M3 hole centre
MARGIN = 0.13          # grid discretisation margin (half a cell plus a little)
RES = 0.25             # router grid, mm


def mm(v: float) -> int:
    return pcbnew.FromMM(float(v))


def vec(x: float, y: float):
    return pcbnew.VECTOR2I(mm(x), mm(y))


@dataclass
class Part:
    ref: str
    fp: str                  # "Lib:Name" (stock library) or "ProxiMesh:Name" (tools/ProxiMesh.pretty)
    value: str
    x: float
    y: float
    rot: float = 0.0
    pads: dict = field(default_factory=dict)   # pad number -> net name
    note: str = ""


@dataclass
class Keepout:
    x0: float
    y0: float
    x1: float
    y1: float
    name: str = "keep-out"


@dataclass
class Spec:
    name: str
    title: str
    rev: str
    w: float
    h: float
    radius: float
    holes: list
    parts: list
    keepouts: list = field(default_factory=list)
    widths: dict = field(default_factory=dict)     # net -> track width
    gnd: str = "GND"
    order: list = field(default_factory=list)      # nets to route first, in this order
    silk: list = field(default_factory=list)       # (text, x, y, size) on F.Silkscreen
    comments: list = field(default_factory=list)
    route_gnd: bool = False                         # GND normally joins through the pour only
    fixed: dict = field(default_factory=dict)       # net -> list of polylines [(x, y), ...] laid before routing


# ----------------------------------------------------------------------------------------------- board build

def _load_fp(name: str):
    lib, fpname = name.split(":", 1)
    path = LOCAL_FP if lib == "ProxiMesh" else os.path.join(STOCK_FP, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, fpname)
    if fp is None:
        raise RuntimeError(f"footprint not found: {name} in {path}")
    return fp


def _edge_rect(board, w, h, r):
    def seg(a, b):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(*a))
        s.SetEnd(vec(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    def arc(c, start, mid, end):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(vec(*start), vec(*mid), vec(*end))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    k = r * (1 - math.sqrt(0.5))
    seg((r, 0), (w - r, 0))
    seg((w, r), (w, h - r))
    seg((w - r, h), (r, h))
    seg((0, h - r), (0, r))
    arc((w - r, r), (w - r, 0), (w - k, k), (w, r))
    arc((w - r, h - r), (w, h - r), (w - k, h - k), (w - r, h))
    arc((r, h - r), (r, h), (k, h - k), (0, h - r))
    arc((r, r), (0, r), (k, k), (r, 0))


def _rule_area(board, k: Keepout):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetLayer(pcbnew.B_Cu)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    z.SetZoneName(k.name)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((k.x0, k.y0), (k.x1, k.y0), (k.x1, k.y1), (k.x0, k.y1)):
        o.Append(mm(x), mm(y))
    board.Add(z)


def build_board(spec: Spec):
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    nets = {}

    def net(name):
        if name not in nets:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            nets[name] = ni
        return nets[name]

    net(spec.gnd)
    tb = board.GetTitleBlock()
    tb.SetTitle(spec.title)
    tb.SetRevision(spec.rev)
    tb.SetCompany("ProxiMesh")
    for i, c in enumerate(spec.comments[:9]):
        tb.SetComment(i, c)

    _edge_rect(board, spec.w, spec.h, spec.radius)
    for i, (hx, hy) in enumerate(spec.holes):
        fp = _load_fp("MountingHole:MountingHole_3.2mm_M3")
        fp.SetReference(f"H{i + 1}")
        fp.SetValue("M3")
        fp.SetPosition(vec(hx, hy))
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        board.Add(fp)

    for p in spec.parts:
        fp = _load_fp(p.fp)
        fp.SetReference(p.ref)
        fp.SetValue(p.value)
        fp.SetPosition(vec(p.x, p.y))
        fp.SetOrientationDegrees(p.rot)
        fp.Value().SetVisible(False)
        board.Add(fp)
        names = {pad.GetNumber() for pad in fp.Pads()}
        pads = {str(k): v for k, v in p.pads.items()}
        for num in pads:
            if num not in names:
                raise RuntimeError(f"{p.ref}: no pad {num} in {p.fp} (has {sorted(names)})")
        for pad in fp.Pads():
            n = pads.get(pad.GetNumber())
            if n:
                pad.SetNet(net(n))

    for k in spec.keepouts:
        _rule_area(board, k)

    for text, x, y, size in spec.silk:
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetPosition(vec(x, y))
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(max(0.15, size * 0.15)))
        board.Add(t)

    ds = board.GetDesignSettings()
    ds.m_TrackMinWidth = mm(0.5)
    ds.m_MinClearance = mm(0.25)
    ds.m_CopperEdgeClearance = mm(0.45)
    return board, nets


# ----------------------------------------------------------------------------------------------- router

class _Pad:
    __slots__ = ("net", "x", "y", "hx", "hy", "ang", "circle", "ref", "num")

    def __init__(self, pad):
        p = pad.GetPosition()
        s = pad.GetSize(pcbnew.B_Cu) if hasattr(pad, "GetSize") else pad.GetSize()
        self.net = pad.GetNetname()
        self.x, self.y = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
        self.hx, self.hy = pcbnew.ToMM(s.x) / 2, pcbnew.ToMM(s.y) / 2
        self.ang = math.radians(pad.GetOrientation().AsDegrees())
        self.circle = pad.GetShape(pcbnew.B_Cu) == pcbnew.PAD_SHAPE_CIRCLE if _shape_takes_layer() else \
            pad.GetShape() == pcbnew.PAD_SHAPE_CIRCLE
        self.ref = pad.GetParentFootprint().GetReference()
        self.num = pad.GetNumber()

    def dist(self, X, Y):
        dx, dy = X - self.x, Y - self.y
        if self.circle:
            return np.maximum(np.hypot(dx, dy) - self.hx, 0)
        c, s = math.cos(self.ang), math.sin(self.ang)
        lx, ly = dx * c - dy * s, dx * s + dy * c
        qx, qy = np.maximum(np.abs(lx) - self.hx, 0), np.maximum(np.abs(ly) - self.hy, 0)
        return np.hypot(qx, qy)

    def reach(self):
        return max(self.hx, self.hy)


_SHAPE_LAYER = None


def _shape_takes_layer():
    global _SHAPE_LAYER
    if _SHAPE_LAYER is None:
        try:
            pcbnew.PAD(pcbnew.FOOTPRINT(pcbnew.BOARD())).GetShape(pcbnew.B_Cu)
            _SHAPE_LAYER = True
        except TypeError:
            _SHAPE_LAYER = False
    return _SHAPE_LAYER


def _seg_dist(X, Y, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    L2 = vx * vx + vy * vy
    if L2 == 0:
        return np.hypot(X - ax, Y - ay)
    t = np.clip(((X - ax) * vx + (Y - ay) * vy) / L2, 0, 1)
    return np.hypot(X - (ax + t * vx), Y - (ay + t * vy))


DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


class Router:
    def __init__(self, spec: Spec, board):
        self.spec = spec
        self.board = board
        self.nx = int(round(spec.w / RES)) + 1
        self.ny = int(round(spec.h / RES)) + 1
        xs = np.arange(self.nx) * RES
        ys = np.arange(self.ny) * RES
        self.X, self.Y = np.meshgrid(xs, ys)
        self.pads = [_Pad(p) for p in board.GetPads()]
        self.tracks: dict[str, list] = {}          # net -> [(ax, ay, bx, by, w)]
        # hand-placed tracks: laid first on every attempt, the router only completes what they leave open
        self.fixed: dict[str, list] = {}
        for net, lines in spec.fixed.items():
            w = self.width(net)
            self.fixed[net] = [(a[0], a[1], b[0], b[1], w) for line in lines for a, b in zip(line, line[1:])]

    def width(self, net):
        return self.spec.widths.get(net, TRACK)

    # distance from the board edge (rounded rectangle), positive inside
    def _edge_dist(self):
        s, X, Y = self.spec, self.X, self.Y
        r = s.radius
        cx = np.clip(X, r, s.w - r)
        cy = np.clip(Y, r, s.h - r)
        corner = (X < r) | (X > s.w - r)
        corner &= (Y < r) | (Y > s.h - r)
        d = np.minimum(np.minimum(X, s.w - X), np.minimum(Y, s.h - Y))
        dc = r - np.hypot(X - cx, Y - cy)
        return np.where(corner, dc, d)

    def blocked(self, net):
        hw = self.width(net) / 2
        bl = self._edge_dist() < EDGE_KEEP + hw + MARGIN          # track copper >= 1.3 mm from the edge
        for k in self.spec.keepouts:
            bl |= (self.X > k.x0 - hw - MARGIN) & (self.X < k.x1 + hw + MARGIN) & \
                  (self.Y > k.y0 - hw - MARGIN) & (self.Y < k.y1 + hw + MARGIN)
        if net != self.spec.gnd:
            for hx, hy in self.spec.holes:
                bl |= np.hypot(self.X - hx, self.Y - hy) < HOLE_KEEP + hw
        else:
            for hx, hy in self.spec.holes:
                bl |= np.hypot(self.X - hx, self.Y - hy) < 3.2 / 2 + 0.6 + hw
        for p in self.pads:
            if p.net == net and net:
                continue
            infl = hw + CLEARANCE + MARGIN
            sl = self._window(p.x, p.y, p.reach() + infl)
            bl[sl] |= p.dist(self.X[sl], self.Y[sl]) < infl
        for n, segs in self.tracks.items():
            if n == net:
                continue
            for ax, ay, bx, by, w in segs:
                infl = hw + CLEARANCE + w / 2 + MARGIN
                sl = self._window_seg(ax, ay, bx, by, infl)
                bl[sl] |= _seg_dist(self.X[sl], self.Y[sl], ax, ay, bx, by) < infl
        return bl

    def _window(self, x, y, r):
        i0 = max(int((y - r) / RES) - 1, 0)
        i1 = min(int((y + r) / RES) + 2, self.ny)
        j0 = max(int((x - r) / RES) - 1, 0)
        j1 = min(int((x + r) / RES) + 2, self.nx)
        return (slice(i0, i1), slice(j0, j1))

    def _window_seg(self, ax, ay, bx, by, r):
        x0, x1 = min(ax, bx) - r, max(ax, bx) + r
        y0, y1 = min(ay, by) - r, max(ay, by) + r
        return (slice(max(int(y0 / RES) - 1, 0), min(int(y1 / RES) + 2, self.ny)),
                slice(max(int(x0 / RES) - 1, 0), min(int(x1 / RES) + 2, self.nx)))

    def _pad_cells(self, p, bl):
        sl = self._window(p.x, p.y, p.reach())
        inside = p.dist(self.X[sl], self.Y[sl]) <= 0.0
        ii, jj = np.nonzero(inside & ~bl[sl])
        return {(i + sl[0].start, j + sl[1].start) for i, j in zip(ii, jj)}

    def _track_cells(self, net):
        cells = set()
        for ax, ay, bx, by, _ in self.tracks.get(net, []):
            n = max(int(math.hypot(bx - ax, by - ay) / (RES / 2)), 1)
            for t in range(n + 1):
                x = ax + (bx - ax) * t / n
                y = ay + (by - ay) * t / n
                cells.add((int(round(y / RES)), int(round(x / RES))))
        return cells

    def _astar(self, sources, targets, bl, turn_cost=1.5, max_pops=250000):
        if not sources or not targets:
            return None
        tlist = list(targets)
        tarr = np.array(tlist)

        def h(i, j):
            di = np.abs(tarr[:, 0] - i)
            dj = np.abs(tarr[:, 1] - j)
            d = np.minimum(di, dj) * 1.4142 + np.abs(di - dj)
            return float(d.min())

        if len(tlist) > 64:
            ci, cj = tarr.mean(axis=0)
            rad = float(np.max(np.hypot(tarr[:, 0] - ci, tarr[:, 1] - cj)))

            def h(i, j, ci=ci, cj=cj, rad=rad):  # noqa: F811
                return max(math.hypot(i - ci, j - cj) - rad, 0.0)

        openq = []
        best = {}
        came = {}
        for (i, j) in sources:
            if bl[i, j] and (i, j) not in targets:
                continue
            st = (i, j, -1)
            best[st] = 0.0
            heapq.heappush(openq, (h(i, j), 0.0, st))
        ny, nx = bl.shape
        pops = 0
        while openq:
            f, g, st = heapq.heappop(openq)
            pops += 1
            if pops > max_pops:
                return None
            if g > best.get(st, 1e18) + 1e-9:
                continue
            i, j, d = st
            if (i, j) in targets:
                path = [(i, j)]
                while st in came:
                    st = came[st]
                    path.append((st[0], st[1]))
                return path[::-1]
            for k, (dj, di) in enumerate(DIRS):
                ni, nj = i + di, j + dj
                if not (0 <= ni < ny and 0 <= nj < nx) or bl[ni, nj]:
                    continue
                if di and dj and (bl[i, nj] or bl[ni, j]):
                    continue
                step = 1.4142 if di and dj else 1.0
                if d >= 0 and d != k:
                    diff = min((k - d) % 8, (d - k) % 8)
                    if diff > 1:
                        continue                  # only 45 degree bends
                    step += turn_cost
                ng = g + step
                ns = (ni, nj, k)
                if ng < best.get(ns, 1e18):
                    best[ns] = ng
                    came[ns] = st
                    heapq.heappush(openq, (ng + h(ni, nj), ng, ns))
        return None

    def _segments(self, path, w):
        pts = [(j * RES, i * RES) for i, j in path]
        out = []
        start = pts[0]
        prev = pts[0]
        pdir = None
        for p in pts[1:]:
            d = (round((p[0] - prev[0]) / RES), round((p[1] - prev[1]) / RES))
            if pdir is not None and d != pdir:
                out.append((start[0], start[1], prev[0], prev[1], w))
                start = prev
            pdir = d
            prev = p
        if prev != start:
            out.append((start[0], start[1], prev[0], prev[1], w))
        return out

    def route_net(self, net):
        pads = [p for p in self.pads if p.net == net]
        fixed = self.fixed.get(net)
        if len(pads) < 2 and not fixed:
            return True
        bl = self.blocked(net)
        w = self.width(net)
        # connect pads one by one to the growing tree, nearest first
        remaining = pads[:]
        if fixed:
            tree = self._track_cells(net)          # the hand-placed tracks and every pad they reach
            for p in pads:
                cells = self._pad_cells(p, bl)
                if cells & tree:
                    tree |= cells
                    remaining.remove(p)
            if not remaining:
                return True
        else:
            start = min(remaining, key=lambda p: (p.x, p.y))
            remaining.remove(start)
            tree = self._pad_cells(start, bl)
        if not tree:
            return False
        segs = []
        ok = True
        while remaining:
            tx = np.mean([j for _, j in tree]) * RES
            ty = np.mean([i for i, _ in tree]) * RES
            remaining.sort(key=lambda p: math.hypot(p.x - tx, p.y - ty))
            p = remaining.pop(0)
            targets = self._pad_cells(p, bl)
            path = self._astar(tree, targets, bl)
            if path is None:
                ok = False
                continue
            new = self._segments(path, w) if len(path) > 1 else []
            segs += new
            self.tracks.setdefault(net, []).extend(new)
            tree |= self._track_cells(net) | self._pad_cells(p, bl)
        if not ok:
            return False
        return True

    def route_all(self, nets, tries=12, seed=1):
        rnd = random.Random(seed)
        best = None
        order = list(nets)
        for attempt in range(tries):
            self.tracks = {n: list(segs) for n, segs in self.fixed.items()}
            failed = [n for n in order if not self.route_net(n)]
            score = len(failed)
            if best is None or score < best[0]:
                best = (score, dict(self.tracks), list(order), failed)
            if score == 0:
                break
            # move failed nets to the front and shuffle the rest a little
            rest = [n for n in order if n not in failed]
            rnd.shuffle(rest)
            order = failed + rest
        self.tracks = best[1]
        return best[3], best[2]


def add_tracks(board, nets, tracks):
    for net, segs in tracks.items():
        for ax, ay, bx, by, w in segs:
            if abs(ax - bx) < 1e-9 and abs(ay - by) < 1e-9:
                continue
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(vec(ax, ay))
            t.SetEnd(vec(bx, by))
            t.SetWidth(mm(w))
            t.SetLayer(pcbnew.B_Cu)
            t.SetNet(nets[net])
            board.Add(t)


def add_gnd_pour(board, spec, gnd_net):
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.B_Cu)
    z.SetNet(gnd_net)
    z.SetLocalClearance(mm(0.4))
    z.SetMinThickness(mm(0.5))
    z.SetThermalReliefGap(mm(0.5))
    z.SetThermalReliefSpokeWidth(mm(0.5))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetZoneName("GND pour")
    o = z.Outline()
    o.NewOutline()
    m = 0.5
    for x, y in ((m, m), (spec.w - m, m), (spec.w - m, spec.h - m), (m, spec.h - m)):
        o.Append(mm(x), mm(y))
    board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


# ----------------------------------------------------------------------------------------------- outputs

def _run(args, cwd=None):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if r.returncode not in (0, 5):          # kicad-cli drc returns 5 when it finds violations
        raise RuntimeError(f"{' '.join(args)}\n{r.stdout}\n{r.stderr}")
    return r


def write_project(spec, outdir):
    """Copy the rev A project settings (design rules, net class) under the new board's name."""
    src = os.path.join(TOOLS, "template.kicad_pro")
    with open(src, encoding="utf-8") as f:
        pro = json.load(f)
    pro["meta"]["filename"] = spec.name + ".kicad_pro"
    classes = pro["net_settings"]["classes"]
    default = classes[0]
    classes[:] = [default]
    for wid in sorted({w for w in spec.widths.values()}):
        c = json.loads(json.dumps(default))
        c["name"] = f"W{wid:g}"
        c["track_width"] = wid
        classes.append(c)
    pro["net_settings"]["netclass_patterns"] = [
        {"netclass": f"W{w:g}", "pattern": n} for n, w in sorted(spec.widths.items())]
    with open(os.path.join(outdir, spec.name + ".kicad_pro"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(pro, f, indent=2)
        f.write("\n")
    # One thermal spoke is enough for a hand-soldered THT pad, and the router cannot always leave room for two.
    with open(os.path.join(outdir, spec.name + ".kicad_dru"), "w", encoding="utf-8", newline="\n") as f:
        f.write('(version 1)\n(rule "single thermal spoke"\n  (constraint min_resolved_spokes 1))\n')
    # So the board opens in KiCad with the ProxiMesh footprints available for "update from library".
    with open(os.path.join(outdir, "fp-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write('(fp_lib_table\n  (version 7)\n  (lib (name "ProxiMesh")(type "KiCad")'
                '(uri "${KIPRJMOD}/../tools/ProxiMesh.pretty")(options "")(descr "ProxiMesh in-house footprints"))\n)\n')


def drc(pcb_path, outdir, name):
    rpt = os.path.join(outdir, "drc.json")
    _run([KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones", "--save-board",
          "-o", rpt, pcb_path])
    with open(rpt, encoding="utf-8") as f:
        d = json.load(f)
    ignore = {"silk_overlap", "silk_over_copper", "silk_edge_clearance", "courtyards_overlap", "text_height",
              "text_thickness", "lib_footprint_mismatch", "lib_footprint_issues", "footprint_type_mismatch"}
    viol = [v for v in d.get("violations", []) if v.get("type") not in ignore]
    unconn = d.get("unconnected_items", [])
    lines = [f"DRC for {name}.kicad_pcb (KiCad {pcbnew.Version()}), zones refilled",
             f"violations (excluding silkscreen, courtyard, text size and library checks): {len(viol)}",
             f"unconnected items: {len(unconn)}"]
    for v in viol + unconn:
        items = "; ".join(i.get("description", "") for i in v.get("items", []))
        lines.append(f"- {v.get('type')}: {v.get('description')} [{items}]")
    with open(os.path.join(outdir, "drc.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.remove(rpt)
    return viol, unconn


def fab_outputs(spec, pcb_path, outdir):
    fab = os.path.join(outdir, "fab")
    if os.path.isdir(fab):
        shutil.rmtree(fab)
    ger = os.path.join(fab, "gerbers")
    os.makedirs(ger)
    n = spec.name
    common = ["--exclude-drawing-sheet", "--page-size-mode", "2", "--black-and-white", "--mode-single"]
    _run([KICAD_CLI, "pcb", "export", "svg", "-l", "B.Cu,Edge.Cuts", "--mirror", *common,
          "-o", os.path.join(fab, f"{n}-copper-mirrored.svg"), pcb_path])
    _run([KICAD_CLI, "pcb", "export", "svg", "-l", "B.Cu,Edge.Cuts", "--mirror", "--negative", *common,
          "-o", os.path.join(fab, f"{n}-engrave.svg"), pcb_path])
    _run([KICAD_CLI, "pcb", "export", "pdf", "-l", "B.Cu,Edge.Cuts", "--mirror", "--black-and-white",
          "--mode-single", "-o", os.path.join(fab, f"{n}-copper-mirrored.pdf"), pcb_path])
    # Toner transfer mirrors the print once more when it is ironed on, so B.Cu goes out as seen from the front.
    _run([KICAD_CLI, "pcb", "export", "pdf", "-l", "B.Cu,Edge.Cuts", "--black-and-white",
          "--mode-single", "-o", os.path.join(fab, f"{n}-copper-toner.pdf"), pcb_path])
    _run([KICAD_CLI, "pcb", "export", "pdf", "-l", "F.Silkscreen,F.Fab,Edge.Cuts", "--black-and-white",
          "--mode-single", "-o", os.path.join(fab, f"{n}-silkscreen-1to1.pdf"), pcb_path])
    _run([KICAD_CLI, "pcb", "export", "gerbers", "-l", "B.Cu,B.Mask,F.Silkscreen,Edge.Cuts", "--no-protel-ext",
          "-o", ger + os.sep, pcb_path])
    _run([KICAD_CLI, "pcb", "export", "drill", "--format", "excellon", "--generate-map", "--map-format", "pdf",
          "-o", ger + os.sep, pcb_path])
    with zipfile.ZipFile(os.path.join(fab, f"{n}-gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(os.listdir(ger)):
            z.write(os.path.join(ger, fn), fn)
    _cut_svg(spec, pcb_path, os.path.join(fab, f"{n}-cut.svg"))
    docs = os.path.join(outdir, "docs")
    os.makedirs(docs, exist_ok=True)
    _run([KICAD_CLI, "pcb", "export", "step", "--subst-models", "--force", "-o",
          os.path.join(docs, f"{n}.step"), pcb_path])


def _cut_svg(spec, pcb_path, out):
    """Outline and every hole as red hairlines, mirrored (as seen from the copper side), like rev A."""
    board = pcbnew.LoadBoard(pcb_path)
    w, h, r = spec.w, spec.h, spec.radius
    lines = ['<?xml version="1.0" standalone="no"?>',
             f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{w:g}mm" height="{h:g}mm" '
             f'viewBox="0 0 {w:g} {h:g}">',
             f'<title>ProxiMesh {spec.name}: laser cut file (outline and every hole), mirrored as seen from the '
             'copper side</title>',
             '<g style="fill:none; stroke:#FF0000; stroke-width:0.1000; stroke-opacity:1; stroke-linecap:round; '
             'stroke-linejoin:round;">',
             f'<path d="M{r:g} 0 H{w - r:g} A{r:g} {r:g} 0 0 1 {w:g} {r:g} V{h - r:g} A{r:g} {r:g} 0 0 1 {w - r:g} '
             f'{h:g} H{r:g} A{r:g} {r:g} 0 0 1 0 {h - r:g} V{r:g} A{r:g} {r:g} 0 0 1 {r:g} 0 Z" />']
    for pad in board.GetPads():
        d = pad.GetDrillSize()
        if d.x <= 0:
            continue
        p = pad.GetPosition()
        x, y = w - pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
        lines.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{pcbnew.ToMM(d.x) / 2:.3f}" />')
    lines += ["</g>", "</svg>", ""]
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def netlist_md(spec):
    """Markdown table of every part and pad net, the source of truth the schematic mirrors."""
    rows = ["| Ref | Part | Footprint | Pads |", "|---|---|---|---|"]
    for p in spec.parts:
        pads = ", ".join(f"{k}: {v}" for k, v in sorted(p.pads.items(), key=lambda kv: _padkey(kv[0])))
        rows.append(f"| {p.ref} | {p.value} | `{p.fp}` | {pads} |")
    return "\n".join(rows)


def _padkey(k):
    k = str(k)
    return (0, int(k)) if k.isdigit() else (1, k)


def build(spec: Spec, outdir: str, route=True, tries=6, fab=True):
    os.makedirs(outdir, exist_ok=True)
    board, nets = build_board(spec)
    failed = []
    if route:
        r = Router(spec, board)
        names = sorted({p.net for p in r.pads if p.net})
        first = [n for n in spec.order if n in names]
        rest = [n for n in names if n not in first and n != spec.gnd]
        nets_to_route = first + rest + ([spec.gnd] if spec.route_gnd else [])
        failed, order = r.route_all(nets_to_route, tries=tries)
        add_tracks(board, nets, r.tracks)
    add_gnd_pour(board, spec, nets[spec.gnd])
    pcb_path = os.path.join(outdir, spec.name + ".kicad_pcb")
    pcbnew.SaveBoard(pcb_path, board)
    for pad in board.GetPads():
        if pad.GetNetname() == spec.gnd or pad.GetParentFootprint().GetReference().startswith("H"):
            continue
        p = pad.GetPosition()
        s = pad.GetSize(pcbnew.B_Cu)
        reach = max(pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)) / 2
        for hx, hy in spec.holes:
            d = math.hypot(pcbnew.ToMM(p.x) - hx, pcbnew.ToMM(p.y) - hy) - reach
            if d < HOLE_KEEP:
                failed.append(f"pad {pad.GetParentFootprint().GetReference()}.{pad.GetNumber()} "
                              f"{d:.2f} mm from hole ({hx}, {hy})")
    write_project(spec, outdir)
    viol, unconn = drc(pcb_path, outdir, spec.name)
    with open(os.path.join(outdir, "netlist.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# {spec.title} rev {spec.rev}: parts and pad nets\n\nGenerated by build.py; "
                "edit build.py, not this file.\n\n" + netlist_md(spec) + "\n")
    if fab:
        fab_outputs(spec, pcb_path, outdir)
    return pcb_path, failed, viol, unconn


def dump_geometry(pcb_path, out_json):
    """Pads, tracks, zones' filled polygons, outline and part labels as JSON for preview.py."""
    board = pcbnew.LoadBoard(pcb_path)
    data = {"pads": [], "tracks": [], "fills": [], "parts": [], "keepouts": []}
    for pad in board.GetPads():
        p = pad.GetPosition()
        s = pad.GetSize(pcbnew.B_Cu)
        data["pads"].append({"x": pcbnew.ToMM(p.x), "y": pcbnew.ToMM(p.y), "w": pcbnew.ToMM(s.x),
                             "h": pcbnew.ToMM(s.y), "net": pad.GetNetname(),
                             "rot": pad.GetOrientation().AsDegrees(),
                             "circle": pad.GetShape(pcbnew.B_Cu) == pcbnew.PAD_SHAPE_CIRCLE,
                             "drill": pcbnew.ToMM(pad.GetDrillSize().x), "num": pad.GetNumber(),
                             "ref": pad.GetParentFootprint().GetReference()})
    for t in board.GetTracks():
        data["tracks"].append({"ax": pcbnew.ToMM(t.GetStart().x), "ay": pcbnew.ToMM(t.GetStart().y),
                               "bx": pcbnew.ToMM(t.GetEnd().x), "by": pcbnew.ToMM(t.GetEnd().y),
                               "w": pcbnew.ToMM(t.GetWidth()), "net": t.GetNetname()})
    for z in board.Zones():
        if z.GetIsRuleArea():
            bb = z.GetBoundingBox()
            data["keepouts"].append([pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()),
                                     pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())])
            continue
        poly = z.GetFilledPolysList(pcbnew.B_Cu)
        for i in range(poly.OutlineCount()):
            o = poly.Outline(i)
            data["fills"].append([[pcbnew.ToMM(o.CPoint(k).x), pcbnew.ToMM(o.CPoint(k).y)]
                                  for k in range(o.PointCount())])
            for h in range(poly.HoleCount(i)):
                hh = poly.Hole(i, h)
                data["fills"].append([[pcbnew.ToMM(hh.CPoint(k).x), pcbnew.ToMM(hh.CPoint(k).y)]
                                      for k in range(hh.PointCount())] + [None])
    for fp in board.GetFootprints():
        p = fp.GetPosition()
        bb = fp.GetBoundingBox(False)
        data["parts"].append({"ref": fp.GetReference(), "value": fp.GetValue(),
                              "cx": pcbnew.ToMM(bb.GetCenter().x), "cy": pcbnew.ToMM(bb.GetCenter().y),
                              "x0": pcbnew.ToMM(bb.GetX()), "y0": pcbnew.ToMM(bb.GetY()),
                              "x1": pcbnew.ToMM(bb.GetRight()), "y1": pcbnew.ToMM(bb.GetBottom())})
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f)
