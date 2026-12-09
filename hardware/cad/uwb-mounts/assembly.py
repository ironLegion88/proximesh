"""Assemblies: kit box with its contents, stand, and both together in the world frame (floor at z = 0, mast
axis on z, box front facing -y)."""

from __future__ import annotations

from build123d import Color, Compound, Part, Pos

import params as P
from clamp_tab import placed_tabs
from layout import BoxLayout, stand_stack
from lid import build_lid
from mast_segment import build_segment
from stand_base import build_base
from stand_head import build_head
from tray import build_tray

ROLE = {"dwm": "anchor", "bu03": "lane"}

PART_COLORS = {
    "printed": (0.93, 0.93, 0.90),
    "stand": (0.80, 0.82, 0.86),
    "ups": (0.20, 0.35, 0.70),
    "cell": (0.85, 0.35, 0.15),
    "pcb": (0.15, 0.50, 0.25),
    "metal": (0.70, 0.70, 0.72),
    "dark": (0.20, 0.20, 0.20),
}

COMPONENT_KIND = {
    "ups_pcb": "ups",
    "ups_holders": "ups",
    "ups_back_parts": "ups",
    "ups_usbc": "metal",
    "cell": "cell",
    "uwb_pcb": "pcb",
    "uwb_antenna": "metal",
    "uwb_usb1": "metal",
    "uwb_usb2": "metal",
    "uwb_header_plastic": "dark",
    "switch_body": "dark",
    "switch_bezel": "dark",
}


def box_items(variant: str, label: str, switch: str = "toggle", with_envelopes: bool = False) -> list[tuple[str, Part, str]]:
    """(name, shape, colour key) in the box frame."""
    lay = BoxLayout(variant)
    items = [("tray", build_tray(variant, switch), "printed"), ("lid", build_lid(variant, label), "printed")]
    for i, tab in enumerate(placed_tabs(lay)):
        items.append((f"clamp_tab_{i + 1}", tab, "printed"))
    for name, solid in lay.components(switch).items():
        if name in COMPONENT_KIND:
            items.append((name, solid, COMPONENT_KIND[name]))
        elif with_envelopes:
            items.append((name, solid, "dark"))
    return items


def stand_items(variant: str, target: float) -> tuple[list[tuple[str, Part, str]], dict]:
    """(name, shape, colour key) in the world frame, and the height stack."""
    st = stand_stack(variant, target)
    items = [("stand_base", build_base(), "stand")]
    z = P.BASE_SHOULDER_Z
    for i in range(st["segments"]):
        items.append((f"mast_segment_{i + 1}", Pos(0, 0, z) * build_segment(st["segment_body"]), "stand"))
        z += st["segment_body"]
    items.append(("stand_head", Pos(0, 0, z) * build_head(st["neck"]), "stand"))
    return items, st


def box_to_world(variant: str, st: dict):
    lay = BoxLayout(variant)
    return Pos(-lay.mount_x_out, -lay.mount_y, st["box_bottom"] + P.WALL)


def full_items(variant: str, label: str, target: float, switch: str = "toggle"):
    stand, st = stand_items(variant, target)
    move = box_to_world(variant, st)
    return stand + [(n, move * s, c) for n, s, c in box_items(variant, label, switch)], st


def to_compound(items, label: str) -> Compound:
    children = []
    for name, shape, colour in items:
        shape.label = name
        shape.color = Color(*PART_COLORS[colour])
        children.append(shape)
    comp = Compound(children=children)
    comp.label = label
    return comp
