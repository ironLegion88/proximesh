"""Key caps for the Glyph node box: UP, OK, DOWN and BACK.

Each cap is a stem that runs in a guide hole in the lid and a flange under the lid that stops it falling out; the
flange rests 0.2 mm above the push-button actuator. Stem diameter follows the switch body (params.CAP_D). UP,
DOWN and BACK carry an engraved symbol and a flat on the stem (-X side, toward the screen) so they cannot turn.
Printed flange down, no supports. Fit the caps into the lid from inside before the keys board.

Run directly:  python keycaps.py   writes out/keycaps_set.step/.stl (one node) and out/keycaps_x5.stl
"""

from pathlib import Path

from build123d import Circle, Polygon, Pos, Rectangle, export_step, export_stl, extrude

import params as P
from lid import FLAT_KEYS, d_shape

CAP_H = P.CAP_FLANGE_T + P.LID_T + P.CAP_PROTRUDE


def _mark(name):
    """2D symbol for the cap top, centred on the origin, 'up' = +Y (toward the back wall).

    Polygon points run counter-clockwise: a clockwise face has its normal on -Z and would extrude into the cap
    as a hidden void instead of an engraving (make_cap asserts this).
    """
    if name == "UP":
        return Polygon((-1.5, -1.0), (1.5, -1.0), (0.0, 1.4), align=None)
    if name == "DOWN":
        return Polygon((-1.5, 1.0), (0.0, -1.4), (1.5, 1.0), align=None)
    if name == "OK":
        return Circle(1.6) - Circle(1.0)
    # BACK: curved arrow (half ring with a head pointing down on the left)
    ring = (Circle(1.9) - Circle(1.25)) - Pos(0, -1.5) * Rectangle(4.0, 3.0)
    head = Polygon((-2.6, 0.1), (-1.575, -1.3), (-0.55, 0.1), align=None)
    tail = Pos(1.575, -0.35) * Rectangle(0.65, 0.9)
    return ring + head + tail


def make_cap(name):
    """Cap at the origin, flange bottom on Z = 0."""
    flange = extrude(Circle(P.CAP_FLANGE_D / 2), P.CAP_FLANGE_T)
    r = P.CAP_D / 2
    stem_face = d_shape(r, r - P.CAP_FLAT) if name in FLAT_KEYS else Circle(r)
    stem = Pos(0, 0, P.CAP_FLANGE_T - 0.01) * extrude(stem_face, P.LID_T + P.CAP_PROTRUDE + 0.01)
    cap = flange + stem
    top = cap.edges().group_by()[-1]
    cap = cap.chamfer(0.4, None, top)
    sym = _mark(name)
    assert all(f.normal_at().Z > 0 for f in sym.faces()), f"{name} mark is wound clockwise"
    mark = Pos(0, 0, CAP_H - P.CAP_MARK_DEPTH) * extrude(sym, P.CAP_MARK_DEPTH + 0.1)
    return cap - mark


def caps_in_assembly():
    """Caps placed in the lid, flange top against the lid underside."""
    out = {}
    for name, (kx, ky) in P.KEYS.items():
        x, y = P.keys_xy(kx, ky)
        out[name] = Pos(x, y, P.LID_UNDER_Z - P.CAP_FLANGE_T) * make_cap(name)
    return out


def caps_print_set(copies=1):
    """Caps laid out flange-down for printing; `copies` sets of four."""
    pitch = P.CAP_FLANGE_D + 4.0
    parts = []
    for c in range(copies):
        for i, name in enumerate(P.KEYS):
            parts.append(Pos(i * pitch, c * pitch, 0) * make_cap(name))
    out = parts[0]
    for p in parts[1:]:
        out = out + p
    return out


def export(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(exist_ok=True)
    one = caps_print_set(1)
    export_step(one, str(out_dir / "keycaps_set.step"))
    export_stl(one, str(out_dir / "keycaps_set.stl"), tolerance=0.005, angular_tolerance=0.1)
    export_stl(caps_print_set(5), str(out_dir / "keycaps_x5.stl"), tolerance=0.005, angular_tolerance=0.1)


if __name__ == "__main__":
    for n in P.KEYS:
        c = make_cap(n)
        print(f"cap {n}: volume {c.volume:.0f} mm3, height {CAP_H:.1f}, valid {c.is_valid}")
    export(Path(__file__).parent / "out")
