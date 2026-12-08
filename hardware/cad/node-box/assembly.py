"""Assembly of the Glyph node box and its fit checks.

Checks, all with boolean intersections at the parameters in params.py:
  1. overlap: every printed part against every component solid, every pair of components from different
     groups, and the printed parts against each other must have zero common volume;
  2. clearance: the same pairs with the component grown by MIN_CLEAR must also have zero common volume, except
     the contacts listed in CONTACTS (a boss on a board, a screw in its hole, a cap resting over its button);
  3. antenna keep-out: distance from the Glyph antenna to metal, copper and battery parts (inputs: 10 mm).

Run directly:  python assembly.py   prints the report and writes out/checks.md and out/assembly.step
"""

import time
from pathlib import Path

from build123d import Compound, export_step

import components as C
import params as P
from base import make_base
from keycaps import caps_in_assembly
from lid import make_lid

VOL_TOL = 1e-3  # mm3

# designed contacts (printed part or component group, component group or group.sub); clearance is not required,
# zero overlap still is
CONTACTS = {
    ("base", "ups.pcb"): "posts, wedge lips, hooks and fences hold the HW-465A",
    ("base", "carrier.pcb"): "carrier posts",
    ("base", "switch"): "switch held in its wall cut-out",
    ("base", "screws_lid"): "screw heads in the pockets, shanks in their holes",
    ("base", "screws_carrier"): "screws in the post inserts",
    ("lid", "tft.pcb"): "bosses on the TFT PCB",
    ("lid", "tft.glass"): "glass in its pocket",
    ("lid", "keys.pcb"): "bosses on the keys board",
    ("lid", "carrier.pcb"): "columns 0.1 mm above the carrier's right corners (clamp)",
    ("lid", "screws_lid"): "screws in the inserts",
    ("lid", "screws_tft"): "screws in the bosses",
    ("lid", "screws_keys"): "screws in the bosses",
    ("caps", "keys.sw_UP"): "cap rests 0.2 mm over the button",
    ("caps", "keys.sw_OK"): "cap rests 0.2 mm over the button",
    ("caps", "keys.sw_DOWN"): "cap rests 0.2 mm over the button",
    ("caps", "keys.sw_BACK"): "cap rests 0.2 mm over the button",
    ("jumpers_tft", "tft.housings"): "jumpers leave the TFT header housings",
    ("jumpers_tft", "carrier.j2_housings"): "jumpers enter the J2 housings",
    ("jumpers_touch", "tft.housings"): "jumpers leave the TFT header housings",
    ("jumpers_touch", "carrier.j5_housings"): "jumpers enter the J5 housings",
    ("jumpers_keys", "carrier.j4_housings"): "jumpers enter the J4 housings",
    ("jumpers_keys", "keys"): "leads soldered to the keys board pads",
    ("screws_tft", "tft"): "screws through the TFT holes",
    ("screws_keys", "keys"): "screws through the keys board holes",
    ("screws_carrier", "carrier"): "screws through the carrier holes",
    ("screws_lid", "carrier.pcb"): "right lid screws pass the carrier holes",
    ("plug_ups", "ups.usbc"): "plug in the receptacle",
    ("plug_glyph", "carrier.glyph_usbc"): "plug in the receptacle",
}

# what counts as metal, copper or battery near the antenna, and who places it
KEEPOUT_ITEMS = [
    ("ups", None, "enclosure layout"),
    ("tft", "pcb", "enclosure layout"),
    ("keys", "pcb", "enclosure layout"),
    ("keys", "leads", "enclosure layout"),
    ("screws_lid", None, "enclosure layout"),
    ("screws_carrier", None, "enclosure layout"),
    ("screws_keys", None, "enclosure layout"),
    ("screws_tft", None, "enclosure layout"),
    ("switch", None, "enclosure layout"),
    ("jumpers_tft", None, "route (enclosure), ends at J2 (carrier layout)"),
    ("jumpers_touch", None, "route (enclosure), ends at J5 (carrier layout)"),
    ("jumpers_keys", None, "route (enclosure), starts at J4 (carrier layout)"),
    ("carrier", "j2_header", "carrier layout"),
    ("carrier", "j2_housings", "carrier layout"),
    ("carrier", "j5_header", "carrier layout"),
    ("carrier", "j5_housings", "carrier layout"),
    ("carrier", "j4_header", "carrier layout"),
    ("carrier", "j4_housings", "carrier layout"),
    ("carrier", "j1_uwb", "carrier layout"),
    ("carrier", "j3_ups", "carrier layout"),
    ("carrier", "d2", "carrier layout"),
]


def _contact(a, b, bsub):
    for key in ((a, b), (a, f"{b}.{bsub}"), (b, a), (f"{b}.{bsub}", a)):
        if key in CONTACTS:
            return CONTACTS[key]
    return None


def _contact_cc(ga, sa, gb, sb):
    for key in ((ga, gb), (ga, f"{gb}.{sb}"), (f"{ga}.{sa}", gb), (f"{ga}.{sa}", f"{gb}.{sb}"),
                (gb, ga), (gb, f"{ga}.{sa}"), (f"{gb}.{sb}", ga), (f"{gb}.{sb}", f"{ga}.{sa}")):
        if key in CONTACTS:
            return CONTACTS[key]
    return None


def _bb_hit(a, b, g=0.0):
    A, B = a.bounding_box(), b.bounding_box()
    return not (A.max.X + g < B.min.X or B.max.X + g < A.min.X or A.max.Y + g < B.min.Y or B.max.Y + g < A.min.Y
                or A.max.Z + g < B.min.Z or B.max.Z + g < A.min.Z)


def _common(a, b):
    if not _bb_hit(a, b):
        return 0.0, None
    i = a & b
    v = i.volume if i is not None else 0.0
    return v, (i.bounding_box() if v > VOL_TOL else None)


def build_printed(label=None, switch=None):
    caps = caps_in_assembly()
    cap_all = None
    for c in caps.values():
        cap_all = c if cap_all is None else cap_all + c
    return {"base": make_base(switch), "lid": make_lid(label), "caps": cap_all}


def run_checks(printed, switch=None, log=print):
    t0 = time.time()
    nom = C.all_components(0.0, switch)
    grown = C.all_components(P.MIN_CLEAR, switch)
    rows, fails = [], []

    def rec(a, b, kind, vol, note, bb=None):
        ok = vol <= VOL_TOL
        where = ""
        if bb is not None:
            where = f"X {bb.min.X:.1f}..{bb.max.X:.1f} Y {bb.min.Y:.1f}..{bb.max.Y:.1f} Z {bb.min.Z:.1f}..{bb.max.Z:.1f}"
        rows.append((a, b, kind, vol, ok, note or "", where))
        if not ok:
            fails.append(rows[-1])

    # printed parts against components
    for pname, part in printed.items():
        for g, subs in nom.items():
            for s, solid in subs.items():
                vol, bb = _common(part, solid)
                rec(pname, f"{g}.{s}", "overlap", vol, None, bb)
                note = _contact(pname, g, s)
                if note is None:
                    vol, bb = _common(part, grown[g][s])
                    rec(pname, f"{g}.{s}", f"clearance {P.MIN_CLEAR}", vol, None, bb)
                else:
                    rows.append((pname, f"{g}.{s}", "contact", 0.0, True, note, ""))
    # printed parts against each other
    names = list(printed)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            vol, bb = _common(printed[a], printed[b])
            rec(a, b, "overlap", vol, "printed parts", bb)
    # components of different groups
    groups = list(nom)
    for i, ga in enumerate(groups):
        for gb in groups[i + 1:]:
            for sa, a in nom[ga].items():
                for sb, b in nom[gb].items():
                    if not _bb_hit(a, b, P.MIN_CLEAR + 0.01):
                        continue
                    vol, bb = _common(a, b)
                    rec(f"{ga}.{sa}", f"{gb}.{sb}", "overlap", vol, None, bb)
                    note = _contact_cc(ga, sa, gb, sb)
                    if note is None:
                        vol, bb = _common(a, grown[gb][sb])
                        rec(f"{ga}.{sa}", f"{gb}.{sb}", f"clearance {P.MIN_CLEAR}", vol, None, bb)
    # antenna keep-out
    ant = C.antenna_zone()
    keep = []
    for g, sub, owner in KEEPOUT_ITEMS:
        solids = nom[g].items() if sub is None else [(sub, nom[g][sub])]
        dmin = min(ant.distance_to(s) for _, s in solids)
        keep.append((g if sub is None else f"{g}.{sub}", dmin, dmin >= P.ANTENNA_KEEPOUT, owner))
    routes = C.jumper_routes()
    log(f"checks done in {time.time() - t0:.0f} s: {len(rows)} rows, {len(fails)} failures")
    return {"rows": rows, "fails": fails, "keepout": keep, "routes": routes}


def report_md(variants):
    """variants: list of (switch kind, result of run_checks)."""
    lines = [
        "# Node box fit check",
        "",
        "Generated by `assembly.py` / `build_all.py` from the parameters in `params.py`. Boolean intersections of "
        "the CAD models: checked in CAD, not on printed parts, and only as good as the MEASURE values.",
        "",
        f"- Clearance demanded where parts must not touch: {P.MIN_CLEAR} mm.",
    ]
    for switch, res in variants:
        lines.append(f"- Base with the `{switch}` switch: {len(res['rows'])} pairs checked, {len(res['fails'])} failures.")
    res0 = variants[0][1]
    lines += ["", "## Jumper routes", "",
              "Shortest practical route of each bundle, housing to housing (or pad). Slack from longer jumpers folds "
              "into the bay below the U-turns.", "",
              "| bundle | wires | route mm | longest wire mm | pin order |", "|---|---|---|---|---|"]
    wires = {"tft": "TFT 1-9 to J2", "touch": "TFT 10-14 to J5", "keys": "J4 to keys board J1"}
    for name, r in res0["routes"].items():
        order = "reversed: the wires cross once" if r["crossover"] else "same order, no crossover"
        lines.append(f"| {name} | {wires[name]} | {r['length']:.0f} | {r['longest']:.0f} | {order} |")
    lines.append("")
    for switch, res in variants:
        if res["fails"]:
            lines += [f"## Failures ({switch})", "", "| A | B | check | volume mm3 | where |", "|---|---|---|---|---|"]
            for a, b, k, v, ok, note, where in res["fails"]:
                lines.append(f"| {a} | {b} | {k} | {v:.3f} | {where} |")
            lines.append("")
    lines += ["## Antenna keep-out", "",
              f"Distance from the Glyph PCB antenna (board y 15.2 to 28) to metal, copper or battery; the inputs ask "
              f"for {P.ANTENNA_KEEPOUT:.0f} mm.", "",
              "| item | distance mm | meets 10 mm | placed by |", "|---|---|---|---|"]
    for name, d, ok, owner in res0["keepout"]:
        lines.append(f"| {name} | {d:.1f} | {'yes' if ok else 'no'} | {owner} |")
    lines += ["", "## Designed contacts (zero overlap checked, clearance not required)", "",
              "| A | B | reason |", "|---|---|---|"]
    seen = set()
    for a, b, k, v, ok, note, where in res0["rows"]:
        if k == "contact" and (a, b) not in seen:
            seen.add((a, b))
            lines.append(f"| {a} | {b} | {note} |")
    for switch, res in variants:
        lines += ["", f"## Overlap and clearance results ({switch})", "",
                  "Pairs whose bounding boxes do not come within the clearance are skipped.", "",
                  "| A | B | check | volume mm3 | result |", "|---|---|---|---|---|"]
        for a, b, k, v, ok, note, where in res["rows"]:
            if k != "contact":
                lines.append(f"| {a} | {b} | {k} | {v:.3f} | {'pass' if ok else 'FAIL'} |")
    return "\n".join(lines) + "\n"


def assembly_compound(printed, switch=None):
    nom = C.all_components(0.0, switch)
    kids = []
    for name, part in printed.items():
        part.label = name
        kids.append(part)
    for g, subs in nom.items():
        f = C.fused(subs)
        f.label = g
        kids.append(f)
    return Compound(children=kids, label="node_box")


if __name__ == "__main__":
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    pr = build_printed()
    res = run_checks(pr)
    (out / "checks.md").write_text(report_md([(P.PWR_SW, res)]), encoding="utf-8")
    for f in res["fails"]:
        print("FAIL", f)
    for k in res["keepout"]:
        print("keepout", k)
    export_step(assembly_compound(pr), str(out / "assembly.step"))
