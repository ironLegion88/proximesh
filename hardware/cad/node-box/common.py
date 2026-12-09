"""Small geometry helpers shared by the part scripts (build123d algebra mode)."""

from build123d import (
    Box,
    Cylinder,
    Location,
    Plane,
    Pos,
    RectangleRounded,
    Rectangle,
    Polygon,
    extrude,
)

import params as P


def box(x0, x1, y0, y1, z0, z1, g=0.0):
    """Axis-aligned box between two corners, grown by g on every side."""
    x0, x1 = min(x0, x1) - g, max(x0, x1) + g
    y0, y1 = min(y0, y1) - g, max(y0, y1) + g
    z0, z1 = min(z0, z1) - g, max(z0, z1) + g
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def cyl(x, y, z0, z1, d, g=0.0):
    """Vertical cylinder of diameter d from z0 to z1, grown by g radially and at both ends."""
    z0, z1 = min(z0, z1) - g, max(z0, z1) + g
    return Pos(x, y, (z0 + z1) / 2) * Cylinder(d / 2 + g, z1 - z0)


def cyl_x(y, z, x0, x1, d, g=0.0):
    """Cylinder along X."""
    x0, x1 = min(x0, x1) - g, max(x0, x1) + g
    return Location(((x0 + x1) / 2, y, z), (0, 90, 0)) * Cylinder(d / 2 + g, x1 - x0)


def plan(off, z0, z1):
    """Prism of the interior plan outline offset outward by `off` (negative shrinks), from z0 to z1."""
    w, h, r = P.X_IN + 2 * off, P.Y_IN + 2 * off, P.R_IN + off
    return Pos(P.CX, P.CY, z0) * extrude(RectangleRounded(w, h, max(r, 0.2)), z1 - z0)


def rrect_z(xc, yc, w, h, r, z0, z1):
    """Rounded rectangle (w along X, h along Y) extruded along Z."""
    face = RectangleRounded(w, h, r) if r > 0 else Rectangle(w, h)
    return Pos(xc, yc, z0) * extrude(face, z1 - z0)


def rrect_x(yc, zc, wy, hz, r, x0, x1):
    """Rounded rectangle (wy along Y, hz along Z) extruded along X from x0 to x1."""
    face = RectangleRounded(hz, wy, r) if r > 0 else Rectangle(hz, wy)
    return Location((x0, yc, zc), (0, 90, 0)) * extrude(face, x1 - x0)


def rrect_y(xc, zc, wx, hz, r, y0, y1):
    """Rounded rectangle (wx along X, hz along Z) extruded along Y from y0 to y1."""
    face = RectangleRounded(wx, hz, r) if r > 0 else Rectangle(wx, hz)
    return Location((xc, y0, zc), (-90, 0, 0)) * extrude(face, y1 - y0)


def _ccw(points):
    """Return the points in counter-clockwise order (extrude follows the face normal, set by the winding)."""
    a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
    return list(points) if a > 0 else list(reversed(points))


def prism_xz(points, y0, y1):
    """Polygon given in (X, Z) extruded along Y from y0 to y1."""
    face = Polygon(*_ccw([(x, z) for x, z in points]), align=None)
    # Polygon lies in XY; rotate +90 about X so local y becomes global Z, extrusion then runs along -Y
    return Location((0, y1, 0), (90, 0, 0)) * extrude(face, y1 - y0)


def prism_yz(points, x0, x1):
    """Polygon given in (Y, Z) extruded along X from x0 to x1."""
    face = Polygon(*_ccw([(y, z) for y, z in points]), align=None)
    # local x -> Y, local y -> Z, local z (extrusion) -> X
    plane = Plane(origin=(x0, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    return plane.location * extrude(face, x1 - x0)
