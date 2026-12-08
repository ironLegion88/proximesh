"""Small geometry helpers shared by the part scripts (build123d algebra mode)."""

import os

from build123d import (Align, Box, Cylinder, Kind, Polygon, Pos, Rot, export_step,
                       export_stl, extrude, offset)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
MIN = (Align.MIN, Align.MIN, Align.MIN)


def box(x0, x1, y0, y1, z0, z1):
    """Axis-aligned box between two corners."""
    return Pos(min(x0, x1), min(y0, y1), min(z0, z1)) * Box(
        abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), align=MIN)


def cyl_z(x, y, z0, z1, d):
    return Pos(x, y, min(z0, z1)) * Cylinder(d / 2.0, abs(z1 - z0),
                                             align=(Align.CENTER, Align.CENTER, Align.MIN))


def cyl_y(x, z, y0, y1, d):
    """Cylinder along Y from y0 to y1."""
    c = Cylinder(d / 2.0, abs(y1 - y0))
    return Pos(x, (y0 + y1) / 2.0, z) * Rot(90, 0, 0) * c


def cyl_x(y, z, x0, x1, d):
    """Cylinder along X from x0 to x1."""
    c = Cylinder(d / 2.0, abs(x1 - x0))
    return Pos((x0 + x1) / 2.0, y, z) * Rot(0, 90, 0) * c


def chamfered_outline(x0, x1, half_w, ch):
    """Rectangle with chamfered corners in the XY plane (absolute coordinates)."""
    pts = [(x0 + ch, -half_w), (x1 - ch, -half_w), (x1, -half_w + ch), (x1, half_w - ch),
           (x1 - ch, half_w), (x0 + ch, half_w), (x0, half_w - ch), (x0, -half_w + ch)]
    return Polygon(*pts, align=None)


def inset(sketch, amount):
    return offset(sketch, amount=-amount, kind=Kind.INTERSECTION)


def prism(sketch, z0, z1):
    return Pos(0, 0, z0) * extrude(sketch, amount=z1 - z0)


def fuse_all(shapes):
    """Fuse a list of solids in one boolean operation."""
    if len(shapes) == 1:
        return shapes[0]
    return shapes[0].fuse(*shapes[1:]).clean()


def cut_all(part, tools):
    """Subtract a list of solids in one boolean operation."""
    return part.cut(*tools).clean() if tools else part


def export_part(name, part_car, part_print):
    """Write <name>.step in vehicle coordinates and <name>.stl in print orientation."""
    os.makedirs(os.path.join(OUT, "step"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "stl"), exist_ok=True)
    step_path = os.path.join(OUT, "step", f"{name}.step")
    stl_path = os.path.join(OUT, "stl", f"{name}.stl")
    export_step(part_car, step_path)
    export_stl(part_print, stl_path, tolerance=0.02, angular_tolerance=0.15)
    return step_path, stl_path


def on_bed(part):
    """Move a part so its bounding box starts at z = 0 and is centred in X and Y."""
    bb = part.bounding_box()
    return Pos(-(bb.min.X + bb.max.X) / 2.0, -(bb.min.Y + bb.max.Y) / 2.0, -bb.min.Z) * part
