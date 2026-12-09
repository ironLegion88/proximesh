"""Derived layout of the kit box and the stand, plus simple solids of the parts that go inside.

Box frame: x to the right and z up as seen from the front (lid side), y from the lid towards the back wall.
The interior spans x 0..W_in, y 0..D_in, z 0..H_in: the lid's inner face is y = 0, the back wall's inner
face is y = D_in. Depths measured from the back wall are written `d` and turned into y with `self.y(d)`.

Columns inside the box (seen from the front): the HW-465A stands on the left with its USB-C end up, the UWB
board on the right with its antenna up. The space under the UWB board takes the power switch, the jumper
wires and, for the BU03-Kit, the USB plug path.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Part, Plane

import params as P
from geom import box, fuse, xcyl, ycyl, zcyl

VARIANTS = {"dwm": P.DWM, "bu03": P.BU03}


@dataclass
class Port:
    kind: str  # "micro" or "c"
    x: float  # mouth centre
    y: float
    z: float
    direction: str  # "+x", "-z" or "+z": the way the plug comes out


class BoxLayout:
    def __init__(self, variant: str):
        if variant not in VARIANTS:
            raise ValueError(f"unknown variant {variant}")
        self.variant = variant
        b = dict(VARIANTS[variant])
        # A board whose USB ports sit on its left edge is laid out as if they were on the right and the whole
        # box is mirrored at the end (place()), so the ports still face an outside wall.
        self.mirrored = b["usb_edge"] == "left"
        if self.mirrored:
            b["usb_edge"] = "right"
            if b["ant_u"] is not None:
                b["ant_u"] = b["w"] - b["ant_u"] - b["ant_w"]
            u0, v0, wu, wv = b["led_window"]
            b["led_window"] = (b["w"] - u0 - wu, v0, wu, wv)
            if "holes" in b:
                b["holes"] = tuple((b["w"] - hu, hv) for hu, hv in b["holes"])
            if "header_u" in b:
                b["header_u"] = tuple(b["w"] - hu for hu in b["header_u"])
            if "support_pad" in b:
                u0, v0, wu, wv = b["support_pad"]
                b["support_pad"] = (b["w"] - u0 - wu, v0, wu, wv)
        self.b = b
        u = self.u = P.UPS

        # Depth stack (from the back wall)
        self.ups_d0 = u["back_h"] + 1.0  # UPS PCB back face
        self.ups_d1 = self.ups_d0 + u["t"]  # UPS component face
        self.ups_front_d = self.ups_d1 + u["front_h"]
        self.b_d0 = b["back_clear"]  # UWB PCB back face
        self.b_d1 = self.b_d0 + b["t"]  # UWB component face
        uwb_front_d = self.b_d1 + b["front_clear"]
        self.D_in = max(self.ups_front_d + P.UPS_LID_GAP, uwb_front_d + 0.5)

        # UPS column
        self.ux0 = P.UPS_WALL_GAP
        self.ux1 = self.ux0 + u["w"]
        self.uz0 = P.MOUNT_PAD_H + 0.5
        self.uz1 = self.uz0 + u["l"]
        self.H_in = self.uz1 + P.UPS_END_GAP
        # A long UWB board needs more height than the UPS so the switch still fits under it: the box grows and
        # the UPS moves up with the top wall (its USB-C end stays UPS_END_GAP below it)
        uwb_min_h = 1.5 + P.SWITCH["rocker_cut"][1] + b["h"] + b["ant_len"] + P.UWB_TOP_AIR
        if uwb_min_h > self.H_in:
            self.H_in = uwb_min_h
            self.uz1 = self.H_in - P.UPS_END_GAP
            self.uz0 = self.uz1 - u["l"]

        # UWB column
        self.col_x0 = self.ux1 + P.PCB_CLEAR + P.FENCE_T
        self.bx0 = self.col_x0 + P.UWB_SIDE_MARGIN
        self.bx1 = self.bx0 + b["w"]
        self.W_in = self.bx1 + P.UWB_SIDE_MARGIN
        self.bz1 = self.H_in - P.UWB_TOP_AIR - b["ant_len"]  # PCB top edge (antenna edge)
        self.bz0 = self.bz1 - b["h"]
        ant_u = b["ant_u"] if b["ant_u"] is not None else (b["w"] - b["ant_w"]) / 2
        self.ant = dict(
            x0=self.bx0 + ant_u,
            x1=self.bx0 + ant_u + b["ant_w"],
            z0=self.bz1,
            z1=self.bz1 + b["ant_len"],
            y0=self.y(self.b_d1 + b["ant_t"]),
            y1=self.y(self.b_d0),
        )
        self.antenna_z = self.bz1 + b["ant_len"] / 2  # reference point for the antenna height

        # Ports
        self.uwb_ports = self._uwb_ports()
        self.ups_port = self._ups_port()

        # Power switch on the right wall, under the UWB board, close to the lid
        sw = P.SWITCH
        self.sw_y = P.LID_LIP_H + 0.8 + sw["rocker_cut"][0] / 2
        # USB plugs that leave through the bottom wall pass under the board: if their path crosses the switch,
        # the switch goes behind it (towards the back wall)
        half = sw["rocker_cut"][0] / 2
        paths = [(p.y - self._overmold(p)[1] / 2, p.y + self._overmold(p)[1] / 2)
                 for p in self.uwb_ports if p.direction == "-z"]
        if any(y0 - 0.5 < self.sw_y + half and y1 + 0.5 > self.sw_y - half for y0, y1 in paths):
            self.sw_y = max(y1 for _, y1 in paths) + 0.5 + half
            if self.sw_y + half > self.D_in:
                raise ValueError("no room for the switch behind the USB plug paths")
        z_lo = 0.5 + sw["rocker_cut"][1] / 2
        z_hi = self.bz0 - 1.0 - sw["rocker_cut"][1] / 2
        if z_hi < z_lo:
            raise ValueError("no room for the switch under the UWB board")
        self.sw_z = (z_lo + z_hi) / 2

        # Lid screw columns (ears) outside the left and right walls
        sw_top = self.sw_z + sw["rocker_bezel"][1] / 2
        right_low = max(P.EAR_Z_MARGIN, sw_top + P.EAR_R + 1.0)
        top = self.H_in - P.EAR_Z_MARGIN
        self.ears = [
            (-P.EAR_OFFSET, P.EAR_Z_MARGIN),
            (-P.EAR_OFFSET, top),
            (self.W_in + P.EAR_OFFSET, right_low),
            (self.W_in + P.EAR_OFFSET, top),
        ]

        # Mount on the bottom wall: as close to the centre of mass as the USB plug paths allow
        self.mount_y = (-P.LID_T + self.D_in + P.BACK_WALL) / 2
        self.mount_x = self._mount_x()
        self.mount_inserts = [(self.mount_x - P.MOUNT_SCREW_DX, self.mount_y), (self.mount_x + P.MOUNT_SCREW_DX, self.mount_y)]

        # Board hold: clamp posts beside the UWB PCB (left and right edges), or standoffs under its mounting holes
        self.hold = b["hold"]
        self.clamps = []
        self.standoffs = []
        if self.hold == "clamps":
            r = P.PCB_CLEAR + P.CLAMP_POST_D / 2
            for v in b["clamp_v"]:
                z = self.bz1 - v
                self.clamps.append(("left", self.bx0 - r, z))
                self.clamps.append(("right", self.bx1 + r, z))
        elif self.hold == "standoffs":
            self.standoffs = [self.board_xz(hu, hv) for hu, hv in b["holes"]]
        else:
            raise ValueError(f"unknown hold {self.hold}")

    # ------------------------------------------------------------------------------------------------------
    def y(self, d: float) -> float:
        """y of a plane at depth d from the back wall's inner face."""
        return self.D_in - d

    def place(self, part: Part) -> Part:
        """Final placement of a solid built in the layout frame (mirrored when the USB edge is "left")."""
        if not self.mirrored:
            return part
        return part.mirror(Plane.YZ.offset(self.W_in / 2))

    def place_x(self, x: float) -> float:
        return self.W_in - x if self.mirrored else x

    @property
    def mount_x_out(self) -> float:
        """Mast axis x in the final (possibly mirrored) box."""
        return self.place_x(self.mount_x)

    def board_xz(self, uu: float, vv: float) -> tuple[float, float]:
        return self.bx0 + uu, self.bz1 - vv

    def _uwb_ports(self) -> list[Port]:
        b = self.b
        y = self.y(self.b_d1 + b["usb_y"])
        proud = b.get("usb_proud", 0.6)  # receptacle mouth beyond the PCB edge
        ports = []
        for pos in b["usb_pos"]:
            if b["usb_edge"] == "right":
                ports.append(Port(b["usb_kind"], self.bx1 + proud, y, self.bz1 - pos, "+x"))
            elif b["usb_edge"] == "bottom":
                ports.append(Port(b["usb_kind"], self.bx0 + pos, y, self.bz0 - proud, "-z"))
            else:
                raise ValueError("usb_edge must be 'right' or 'bottom' (mirror the layout for 'left')")
        return ports

    def _ups_port(self) -> Port:
        u = self.u
        if u["usbc_side"] == "front":
            y = self.y(self.ups_d1 + P.USBC_RECEPTACLE[1] / 2)
        else:
            y = self.y(self.ups_d0 - P.USBC_RECEPTACLE[1] / 2)
        return Port("c", self.ux0 + u["usbc_u"], y, self.uz1 + 0.3, "+z")

    def _mount_x(self) -> float:
        m = P.MASS
        uwb_mass = m["dwm"] if self.variant == "dwm" else m["bu03"]
        shell = 60.0  # rough tray + lid mass for the centring only
        items = [
            (m["cell"] + m["ups"], (self.ux0 + self.ux1) / 2),
            (uwb_mass, (self.bx0 + self.bx1) / 2),
            (m["switch"], self.W_in - 10.0),
            (shell, self.W_in / 2),
        ]
        cg = sum(w * x for w, x in items) / sum(w for w, _ in items)
        self.cg_x_estimate = cg
        limit = math.inf
        plate_half = P.HEAD_PLATE[0] / 2
        for port in self.uwb_ports:
            if port.direction == "-z":
                width = self._overmold(port)[0] + 2 * self.b.get("usb_pos_tol", 0.0)
                limit = min(limit, port.x - width / 2 - 1.0 - plate_half)
                slot_x0 = min(s["x0"] for s in self.uwb_slots())
                limit = min(limit, slot_x0 - 1.0 - P.MOUNT_SCREW_DX - P.MOUNT_PAD_W / 2)
        return min(cg, limit)

    @staticmethod
    def _overmold(port: Port) -> tuple[float, float, float]:
        return P.MICROUSB_OVERMOLD if port.kind == "micro" else P.USBC_OVERMOLD

    @staticmethod
    def _receptacle(port: Port) -> tuple[float, float, float]:
        return P.MICROUSB_RECEPTACLE if port.kind == "micro" else P.USBC_RECEPTACLE

    # ------------------------------------------------------------------------------------------------------
    # Cut-outs
    def uwb_slots(self) -> list[dict]:
        """Wall cut-outs that pass the UWB USB plugs: one slot over all ports in a side wall; in the bottom wall one
        per port, joined when less than a wall's thickness would be left between them."""
        m = P.USB_CUTOUT_MARGIN
        t = self.b.get("usb_pos_tol", 0.0)  # extra along the edge where the port positions are scaled, not measured
        ports = self.uwb_ports
        width, thick, _ = self._overmold(ports[0])
        if ports[0].direction == "+x":
            zs = [p.z for p in ports]
            return [dict(wall="right", y0=ports[0].y - thick / 2 - m, y1=ports[0].y + thick / 2 + m,
                         z0=min(zs) - width / 2 - m - t, z1=max(zs) + width / 2 + m + t)]
        spans = []
        for x in sorted(p.x for p in ports):
            x0, x1 = x - width / 2 - m - t, x + width / 2 + m + t
            if spans and x0 - spans[-1][1] < P.WALL:
                spans[-1][1] = x1
            else:
                spans.append([x0, x1])
        return [dict(wall="bottom", y0=ports[0].y - thick / 2 - m, y1=ports[0].y + thick / 2 + m, x0=x0, x1=x1)
                for x0, x1 in spans]

    def ups_slot(self) -> dict:
        m = P.USB_CUTOUT_MARGIN
        p = self.ups_port
        width, thick, _ = P.USBC_OVERMOLD
        return dict(wall="top", x0=p.x - width / 2 - m, x1=p.x + width / 2 + m, y0=p.y - thick / 2 - m, y1=p.y + thick / 2 + m)

    # ------------------------------------------------------------------------------------------------------
    # Component solids (simple blocks), keyed by name
    def plug_solids(self) -> dict[str, Part]:
        return {k: self.place(v) for k, v in self._plug_solids().items()}

    def _plug_solids(self) -> dict[str, Part]:
        out = {}
        for i, p in enumerate(self.uwb_ports + [self.ups_port]):
            name = f"plug_uwb{i + 1}" if i < len(self.uwb_ports) else "plug_ups"
            width, thick, length = self._overmold(p)
            if p.direction == "+x":
                out[name] = box(p.x, p.x + length, p.y - thick / 2, p.y + thick / 2, p.z - width / 2, p.z + width / 2)
            elif p.direction == "-z":
                out[name] = box(p.x - width / 2, p.x + width / 2, p.y - thick / 2, p.y + thick / 2, p.z - length, p.z)
            else:
                out[name] = box(p.x - width / 2, p.x + width / 2, p.y - thick / 2, p.y + thick / 2, p.z, p.z + length)
        return out

    def uwb_solids(self) -> dict[str, Part]:
        b = self.b
        y = self.y
        out = {}
        out["uwb_pcb"] = box(self.bx0, self.bx1, y(self.b_d0), y(self.b_d1), self.bz0, self.bz1)
        a = self.ant
        out["uwb_antenna"] = box(a["x0"], a["x1"], a["y0"], a["y1"], a["z0"], a["z1"])
        if self.hold == "clamps":
            inset = P.CLAMP_OVERLAP + 0.5
            out["uwb_front_envelope"] = box(self.bx0 + inset, self.bx1 - inset, y(self.b_d1 + b["front_clear"]),
                                            y(self.b_d1), self.bz0 + 1.0, self.bz1 - 1.0)
            c = P.CORNER_PAD + 0.5
            out["uwb_back_envelope"] = fuse([
                box(self.bx0 + c, self.bx1 - c, y(self.b_d0), y(0.2), self.bz0, self.bz1),
                box(self.bx0, self.bx1, y(self.b_d0), y(0.2), self.bz0 + c, self.bz1 - c),
            ])
        else:
            # No clamp tabs on the front: the parts may reach the PCB edges. The back is flat apart from the
            # header and the USB-C shell tabs.
            out["uwb_front_envelope"] = box(self.bx0, self.bx1, y(self.b_d1 + b["front_clear"]), y(self.b_d1),
                                            self.bz0 + 1.0, self.bz1 - 1.0)
            out["uwb_header_plastic"] = self.header_strips(self.b_d0 - b["header_back"], self.b_d0)
            out["uwb_header_pins"] = self.header_strips(self.b_d0 - b["pins_back"], self.b_d0)
            out["uwb_front_pins"] = self.header_strips(self.b_d1, self.b_d1 + b["pins_front"])
            out["uwb_dupont_envelope"] = self.header_strips(self.b_d0 - b["dupont_back"], self.b_d0)
            tab_v, tab_t = b["usb_tabs"]
            out["uwb_usb_tabs"] = box(self.bx0, self.bx1, y(self.b_d0 - tab_t), y(self.b_d0), self.bz0, self.bz0 + tab_v)
        for i, p in enumerate(self.uwb_ports):
            rw, rh, rd = self._receptacle(p)
            if p.direction == "+x":
                out[f"uwb_usb{i + 1}"] = box(p.x - rd, p.x, p.y - rh / 2, p.y + rh / 2, p.z - rw / 2, p.z + rw / 2)
            else:
                out[f"uwb_usb{i + 1}"] = box(p.x - rw / 2, p.x + rw / 2, p.y - rh / 2, p.y + rh / 2, p.z, p.z + rd)
        return out

    def header_strips(self, d0: float, d1: float) -> Part:
        """Blocks over both header rows (one pitch wide, from the first to the last pin) between depths d0 and d1."""
        b = self.b
        half = b["header_pitch"] / 2
        z0 = self.bz1 - b["header_v"][1] - half
        z1 = self.bz1 - b["header_v"][0] + half
        return fuse([box(self.bx0 + hu - half, self.bx0 + hu + half, self.y(d0), self.y(d1), z0, z1)
                     for hu in b["header_u"]])

    def standoff_screw_heads(self) -> dict[str, Part]:
        """M2 socket heads on the PCB component face over the standoffs."""
        top = self.y(self.b_d1)
        return {f"standoff_screw_head{i + 1}": self.place(ycyl(x, z, P.M2_HEAD_D / 2, top - P.M2_HEAD_H, top))
                for i, (x, z) in enumerate(self.standoffs)}

    def ups_solids(self) -> dict[str, Part]:
        u = self.u
        y = self.y
        out = {}
        out["ups_pcb"] = box(self.ux0, self.ux1, y(self.ups_d0), y(self.ups_d1), self.uz0, self.uz1)
        hx0 = (self.ux0 + self.ux1 - u["holder_w"]) / 2
        hz1 = self.uz1 - u["holder_gap_at_usb_end"]
        out["ups_holders"] = box(hx0, hx0 + u["holder_w"], y(self.ups_front_d), y(self.ups_d1), hz1 - u["holder_l"], hz1)
        c = P.CORNER_PAD + 0.5
        out["ups_back_parts"] = box(self.ux0 + c, self.ux1 - c, y(self.ups_d0), y(self.ups_d0 - u["back_h"]),
                                    self.uz0 + c, self.uz1 - c)
        cell_x = hx0 + u["holder_w"] / 4
        cell_y = y(self.ups_d1 + 1.5 + P.CELL["d"] / 2)
        cz = hz1 - u["holder_l"] / 2
        out["cell"] = zcyl(cell_x, cell_y, P.CELL["d"] / 2, cz - P.CELL["l"] / 2, cz + P.CELL["l"] / 2)
        p = self.ups_port
        rw, rh, rd = P.USBC_RECEPTACLE
        out["ups_usbc"] = box(p.x - rw / 2, p.x + rw / 2, p.y - rh / 2, p.y + rh / 2, p.z - rd, p.z)
        return out

    def switch_solids(self, kind: str) -> dict[str, Part]:
        sw = P.SWITCH
        x = self.W_in
        out = {}
        if kind == "rocker":
            cy, cz = sw["rocker_cut"]
            out["switch_body"] = box(x - sw["rocker_depth"], x, self.sw_y - cy / 2, self.sw_y + cy / 2,
                                     self.sw_z - cz / 2, self.sw_z + cz / 2)
            by, bz = sw["rocker_bezel"]
            out["switch_bezel"] = box(x + P.WALL, x + P.WALL + 2.5, self.sw_y - by / 2, self.sw_y + by / 2,
                                      self.sw_z - bz / 2, self.sw_z + bz / 2)
        else:
            ty, tz, td = sw["toggle_body"]
            out["switch_body"] = box(x - td, x, self.sw_y - ty / 2, self.sw_y + ty / 2, self.sw_z - tz / 2, self.sw_z + tz / 2)
            out["switch_bezel"] = xcyl(self.sw_y, self.sw_z, 3.0, x + P.WALL, x + P.WALL + 9.0)
        return out

    def metal_solids(self) -> dict[str, Part]:
        """Inserts and screws, for the RF keep-out check."""
        return {k: self.place(v) for k, v in self._metal_solids().items()}

    def _metal_solids(self) -> dict[str, Part]:
        out = {}
        for i, (x, z) in enumerate(self.ears):
            out[f"lid_insert{i + 1}"] = ycyl(x, z, P.INSERT_OD_M3 / 2, 0.0, P.M3_INSERT_L)
            out[f"lid_screw{i + 1}"] = ycyl(x, z, P.M3_HEAD_D / 2, -P.LID_T - 3.0, 6.0)
        for i, (x, yy) in enumerate(self.mount_inserts):
            out[f"mount_insert{i + 1}"] = zcyl(x, yy, P.INSERT_OD_M3 / 2, -P.WALL, -P.WALL + P.M3_INSERT_L)
        top = self.y(self.b_d1)
        for i, (_, x, z) in enumerate(self.clamps):
            out[f"clamp_screw{i + 1}"] = ycyl(x, z, 2.0, top - P.CLAMP_TAB_T - 2.0, top + 6.0)
        for i, (x, z) in enumerate(self.standoffs):
            out[f"standoff_screw{i + 1}"] = fuse([ycyl(x, z, P.M2_HEAD_D / 2, top - P.M2_HEAD_H, top),
                                                  ycyl(x, z, 1.0, top, top + P.STANDOFF_SCREW_L)])
        return out

    def rf_keepout(self) -> Part:
        a = self.ant
        k = P.RF_KEEPOUT
        return self.place(box(a["x0"] - k, a["x1"] + k, a["y0"] - k, a["y1"] + k, self.bz1, a["z1"] + k))

    def components(self, switch: str = "rocker") -> dict[str, Part]:
        out = {}
        out.update(self.ups_solids())
        out.update(self.uwb_solids())
        out.update(self.switch_solids(switch))
        return {k: self.place(v) for k, v in out.items()}

    # Outer extents of the box (without ears), for reports
    @property
    def outer(self) -> dict:
        return dict(
            x0=-P.WALL - (P.EAR_OFFSET + P.EAR_R - P.WALL),
            x1=self.W_in + P.EAR_OFFSET + P.EAR_R,
            y0=-P.LID_T,
            y1=self.D_in + P.BACK_WALL,
            z0=-P.WALL,
            z1=self.H_in + P.TOP_WALL,
        )


def stand_stack(variant: str, target: float) -> dict:
    """Segment count and lengths that put the antenna centre at `target` above the floor."""
    lay = BoxLayout(variant)
    antenna_above_box = lay.antenna_z + P.WALL  # box bottom face to antenna centre
    fixed = P.BASE_SHOULDER_Z + P.HEAD_PLATE[2]
    rest = target - antenna_above_box - fixed
    if rest < P.HEAD_MIN_NECK:
        raise ValueError(f"target {target} mm is below the lowest stand ({target - rest:.1f} mm)")
    body_max = P.SEGMENT_MAX_H - P.SPIGOT_LEN
    if rest <= P.MIN_SEGMENT_BODY:
        n, body, neck = 0, 0.0, rest
    else:
        n = math.ceil(rest / body_max)
        body, neck = rest / n, 0.0
    box_bottom = P.BASE_SHOULDER_Z + n * body + neck + P.HEAD_PLATE[2]
    return dict(
        variant=variant,
        target=target,
        segments=n,
        segment_body=body,
        segment_total=body + P.SPIGOT_LEN if n else 0.0,
        neck=neck,
        box_bottom=box_bottom,
        antenna=box_bottom + antenna_above_box,
        antenna_above_box=antenna_above_box,
    )
