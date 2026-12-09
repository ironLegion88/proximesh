"""Print time and filament estimates from OrcaSlicer's command line, K1C 0.4 mm profile, PETG.

Usage:  python slice_estimate.py <path to orca-slicer executable> [stl ...]
Without STL arguments it slices the printable files in out/. Writes out/print_estimates.md.

The stock Creality K1C profiles shipped with OrcaSlicer use `inherits` chains that the command line does not
resolve, so this script flattens "Creality K1C 0.4 nozzle", "0.20mm Standard @Creality K1C" and
"Creality Generic PETG @K1-all" from the install's resources/profiles folder, then applies the settings that the
README recommends (OVERRIDES below). The times are OrcaSlicer's own estimates, not measured prints.
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "out"

MACHINE = "Creality K1C 0.4 nozzle"
PROCESS = "0.20mm Standard @Creality K1C"
FILAMENT = "Creality Generic PETG @K1-all"

PROCESS_OVERRIDES = {
    "layer_height": "0.2",
    "initial_layer_print_height": "0.2",
    "wall_loops": "4",
    "top_shell_layers": "4",
    "bottom_shell_layers": "4",
    "sparse_infill_density": "15%",
    "sparse_infill_pattern": "grid",
    "enable_support": "0",
    "brim_type": "no_brim",
}
FILAMENT_OVERRIDES = {
    "nozzle_temperature": ["240"],
    "nozzle_temperature_initial_layer": ["245"],
    "hot_plate_temp": ["75"],
    "hot_plate_temp_initial_layer": ["75"],
    "textured_plate_temp": ["75"],
    "textured_plate_temp_initial_layer": ["75"],
    "filament_density": ["1.27"],
}

DEFAULT_STLS = ["base_rocker.stl", "lid_coordinator.stl", "keycaps_set.stl", "keycaps_x5.stl"]


def _load(profiles, kind, name):
    for f in (profiles / "Creality" / kind).rglob("*.json"):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if j.get("name") == name:
            if j.get("inherits"):
                base = _load(profiles, kind, j["inherits"])
                base.update(j)
                j = base
            return j
    raise KeyError(f"{kind} profile '{name}' not found under {profiles}")


def flatten(profiles, tmp):
    m = _load(profiles, "machine", MACHINE)
    p = _load(profiles, "process", PROCESS)
    f = _load(profiles, "filament", FILAMENT)
    p.update(PROCESS_OVERRIDES)
    f.update(FILAMENT_OVERRIDES)
    for j in (m, p, f):
        j.pop("inherits", None)
        j["from"] = "system"  # the CLI only accepts these as compatible when marked as system presets
    p["compatible_printers"] = [m["name"]]
    f["compatible_printers"] = [m["name"]]
    paths = []
    for tag, j in (("machine", m), ("process", p), ("filament", f)):
        path = Path(tmp) / f"{tag}.json"
        path.write_text(json.dumps(j, indent=1), encoding="utf-8")
        paths.append(path)
    return paths


def slice_one(exe, settings, stl, tmp):
    m, p, f = settings
    od = Path(tmp) / stl.stem
    od.mkdir(exist_ok=True)
    cmd = [str(exe), "--slice", "0", "--load-settings", f"{m};{p}", "--load-filaments", str(f),
           "--arrange", "1", "--orient", "0", "--outputdir", str(od), str(stl)]
    subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    gc = sorted(od.glob("*.gcode"))
    if not gc:
        return None
    head = gc[0].read_text(encoding="utf-8", errors="ignore")
    t = re.search(r"; estimated printing time \(normal mode\) = (.+)", head)
    g = re.search(r"; total filament used \[g\] = ([\d.]+)", head)
    mm = re.search(r"; filament used \[mm\] = ([\d.]+)", head)
    lay = re.search(r"; total layers count = (\d+)", head)
    return {
        "time": t.group(1).strip() if t else "?",
        "grams": float(g.group(1)) if g else None,
        "metres": float(mm.group(1)) / 1000 if mm else None,
        "layers": int(lay.group(1)) if lay else None,
    }


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    exe = Path(sys.argv[1])
    profiles = exe.parent / "resources" / "profiles"
    stls = [Path(a) for a in sys.argv[2:]] or [OUT / s for s in DEFAULT_STLS]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        settings = flatten(profiles, tmp)
        for stl in stls:
            r = slice_one(exe, settings, stl, tmp)
            print(stl.name, r)
            rows.append((stl.name, r))
    lines = [
        "# Print estimates",
        "",
        "OrcaSlicer command-line estimates (`slice_estimate.py`), K1C 0.4 mm nozzle, stock \"0.20mm Standard\" "
        "process and \"Creality Generic PETG @K1\" filament profile (max volumetric speed 9 mm3/s) with: "
        + ", ".join(f"{k} = {v}" for k, v in PROCESS_OVERRIDES.items())
        + "; nozzle 240 C (245 C first layer), bed 75 C, density 1.27 g/cm3. Estimates, not timed prints; "
        "the time excludes heating and the K1C's auto-levelling.",
        "",
        "| file | time | filament g | filament m | layers |",
        "|---|---|---|---|---|",
    ]
    for name, r in rows:
        if r is None:
            lines.append(f"| {name} | slicing failed | | | |")
        else:
            lines.append(f"| {name} | {r['time']} | {r['grams']:.1f} | {r['metres']:.2f} | {r['layers']} |")
    (OUT / "print_estimates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
