"""Print time and filament estimates from the OrcaSlicer command line (Creality K1C profile).

The bundled OrcaSlicer system profiles are flattened (their "inherits" chains resolved)
into a temporary folder, because the command line does not resolve them itself:
  printer  "Creality K1C 0.4 nozzle"
  process  "0.20mm Standard @Creality K1C" (0.2 mm layers, 3 walls, 15 % infill, no supports)
  filament "Creality Generic PETG @K1-all" (250 C, 70 C bed, 9 mm3/s, 1.27 g/cm3)
eSUN PETG+ prints on these settings; its density (1.27-1.29 g/cm3) matches within 2 %.

Usage: python slice_estimate.py [path to orca-slicer executable]
The executable is taken from the argument, the ORCA_SLICER environment variable, or PATH.
Writes out/print-estimates.json and out/print-estimates.md; G-code is not kept.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

MACHINE = "Creality K1C 0.4 nozzle"
PROCESS = "0.20mm Standard @Creality K1C"
FILAMENT = "Creality Generic PETG @K1-all"

# Print plates: (plate name, [(stl, copies)], note). Identical parts share a plate because
# the PETG minimum layer time makes small parts slow when printed one at a time.
PLATES = [
    ("body", [("body.stl", 1)], "floor on the bed"),
    ("deck", [("deck.stl", 1)], "top face up"),
    ("deck_spacer", [("deck_spacer.stl", 1)], "flat"),
    ("wheels_and_clamps", [("wheel.stl", 4), ("motor_clamp.stl", 4)], "wheels inner face down, clamps on their side"),
    ("mast", [("mast.stl", 1)], "lying on the plate face"),
    ("cover (optional)", [("cover.stl", 1)], "roof down, posts up"),
]


def find_orca(arg):
    for cand in (arg, os.environ.get("ORCA_SLICER"), shutil.which("orca-slicer"),
                 shutil.which("orca-slicer.exe")):
        if cand and os.path.isfile(cand):
            return cand
    return None


def flatten_profiles(orca_exe, dest):
    root = os.path.join(os.path.dirname(orca_exe), "resources", "profiles")
    index = {}
    for vendor in ("Creality", "OrcaFilamentLibrary"):
        for kind in ("machine", "process", "filament"):
            for f in glob.glob(os.path.join(root, vendor, kind, "**", "*.json"), recursive=True):
                try:
                    with open(f, encoding="utf-8") as fh:
                        d = json.load(fh)
                except (OSError, ValueError):
                    continue
                if "name" in d:
                    index[(kind, d["name"])] = d

    def resolve(kind, name):
        d = index[(kind, name)]
        base = resolve(kind, d["inherits"]) if d.get("inherits") else {}
        merged = dict(base)
        merged.update(d)
        return merged

    paths = {}
    for kind, name in (("machine", MACHINE), ("process", PROCESS), ("filament", FILAMENT)):
        d = resolve(kind, name)
        d["from"] = "system"
        d["name"] = name
        p = os.path.join(dest, f"{kind}.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
        paths[kind] = p
    return paths


def parse_gcode(path):
    text = open(path, encoding="utf-8", errors="ignore").read()
    t = re.search(r"estimated printing time \(normal mode\) = ([^\n]+)", text)
    g = re.search(r"total filament used \[g\] = ([0-9.]+)", text)
    m = re.search(r"filament used \[mm\] = ([0-9.]+)", text)
    secs = 0
    if t:
        for val, unit in re.findall(r"(\d+)([dhms])", t.group(1)):
            secs += int(val) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit]
    return {"time_s": secs, "time": t.group(1).strip() if t else "?",
            "grams": float(g.group(1)) if g else None,
            "metres": round(float(m.group(1)) / 1000, 2) if m else None}


def slice_plate(orca, prof, stls, workdir):
    os.makedirs(workdir, exist_ok=True)
    files = []
    for stl, copies in stls:
        files += [os.path.join(OUT, "stl", stl)] * copies
    cmd = [orca, "--load-settings", f"{prof['machine']};{prof['process']}",
           "--load-filaments", prof["filament"], "--arrange", "1", "--orient", "0",
           "--slice", "0", "--outputdir", workdir] + files
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1800, check=False)
    gcode = glob.glob(os.path.join(workdir, "*.gcode"))
    return parse_gcode(gcode[0]) if gcode else None


def main(argv):
    orca = find_orca(argv[1] if len(argv) > 1 else None)
    if not orca:
        print("OrcaSlicer not found; pass its path or set ORCA_SLICER")
        return 1
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        prof = flatten_profiles(orca, tmp)
        for name, stls, note in PLATES:
            r = slice_plate(orca, prof, stls, os.path.join(tmp, name.split()[0]))
            print(name, r)
            results.append({"plate": name, "parts": [f"{s} x{c}" for s, c in stls],
                            "orientation": note, **(r or {"time": "slice failed"})})
    with open(os.path.join(OUT, "print-estimates.json"), "w", encoding="utf-8") as fh:
        json.dump({"printer": MACHINE, "process": PROCESS, "filament": FILAMENT,
                   "plates": results}, fh, indent=1)
    core = [r for r in results if "optional" not in r["plate"]]
    total_s = sum(r.get("time_s", 0) for r in core)
    total_g = sum(r.get("grams") or 0 for r in core)
    lines = ["# Print estimates (OrcaSlicer command line)", "",
             f"Printer `{MACHINE}`, process `{PROCESS}`, filament `{FILAMENT}`.", "",
             "| Plate | Parts | Orientation | Time | Filament |", "|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['plate']} | {', '.join(r['parts'])} | {r['orientation']} | "
                     f"{r.get('time', '?')} | {r.get('grams', '?')} g |")
    lines.append(f"| total without the optional cover | | | {total_s // 3600} h {total_s % 3600 // 60} m | "
                 f"{total_g:.0f} g |")
    with open(os.path.join(OUT, "print-estimates.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
