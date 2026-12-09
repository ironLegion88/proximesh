"""Print-time and filament estimates from the OrcaSlicer command line.

Resolves the Creality K1C 0.4 mm system profiles (machine, process, PETG filament) into flat JSON files,
slices each STL in `out/stl/` on its own and reads the estimated time and filament mass from the G-code
footer. Results go to `out/print_estimates.csv` and are copied into the README by hand.

Usage: python slice_estimate.py [path/to/orca-slicer.exe] [--max-flow=15]
The slicer path can also come from the ORCASLICER environment variable. --max-flow overrides the filament's
max volumetric speed (mm3/s) for a what-if estimate and writes print_estimates_flow<N>.csv instead.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"

MACHINE = "Creality K1C 0.4 nozzle"
PROCESS = "0.24mm Draft @Creality K1C"
FILAMENT = "Creality Generic PETG @K1-all"

# Plates that print several parts at once. Thin parts (mast segments, heads) are limited by the 12 s
# minimum layer time when printed alone, so batching them costs little more than one part.
PLATES = {
    "plate_mast_segments_x6": ["mast_segment_anchor"] * 6,
    "plate_heads_and_tabs": ["stand_head_anchor"] * 3 + ["stand_head_lane"] + ["clamp_tab"] * 12,  # tabs: DWM boxes only
    "plate_lids_A1_A2": ["lid_dwm_A1", "lid_dwm_A2"],
    "plate_lids_A3_LANE": ["lid_dwm_A3", "lid_bu03_LANE"],
    "plate_trays_dwm_x2": ["tray_dwm_rocker"] * 2,
    "plate_trays_dwm_bu03": ["tray_dwm_rocker", "tray_bu03_rocker"],
}

# Overrides applied on top of the system profiles. Kept small and listed in the README.
PROCESS_OVERRIDES = {
    "wall_loops": "2",  # 2 loops each side: every 1.6 mm wall prints solid as 4 lines
    "sparse_infill_density": "15%",
    "enable_support": "0",
    "brim_type": "no_brim",
}
# Per-job additions: the mast segments stand on a 1.26 mm square rim, so they get a brim for adhesion
JOB_OVERRIDES = {
    "mast_segment_anchor": {"brim_type": "outer_only", "brim_width": "5"},
    "plate_mast_segments_x6": {"brim_type": "outer_only", "brim_width": "5"},
}
FILAMENT_OVERRIDES = {
    "filament_density": ["1.27"],  # eSUN PETG+ datasheet value
    "filament_diameter": ["1.75"],
}


def find_slicer(argv: list[str]) -> Path:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if args:
        return Path(args[0])
    env = os.environ.get("ORCASLICER")
    if env:
        return Path(env)
    found = shutil.which("orca-slicer")
    if found:
        return Path(found)
    sys.exit("orca-slicer not found: pass its path or set ORCASLICER")


def load_profile(vendor_dir: Path, kind: str, name: str) -> dict:
    """Load a system profile by name and merge its `inherits` chain (parent first)."""
    index = {}
    for path in (vendor_dir / kind).glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if "name" in data:
            index[data["name"]] = data
    chain = []
    current = index[name]
    while True:
        chain.append(current)
        parent = current.get("inherits")
        if not parent:
            break
        current = index[parent]
    merged: dict = {}
    for item in reversed(chain):
        merged.update(item)
    merged.pop("inherits", None)
    merged["name"] = name
    # Marked as a system preset so the CLI's printer/process compatibility check accepts the flat copy
    merged["from"] = "system"
    merged["instantiation"] = "true"
    return merged


def parse_gcode(gcode: Path) -> tuple[str, float, float]:
    text = gcode.read_text(encoding="utf-8", errors="ignore")
    time_match = re.search(r"; (?:model printing time|estimated printing time \(normal mode\)) = ([^;\n]+)", text)
    grams = re.search(r"; total filament weight \[g\] : ([\d.]+)", text) or re.search(
        r"; filament used \[g\] = ([\d.]+)", text
    )
    metres = re.search(r"; filament used \[mm\] = ([\d.]+)", text)
    return (
        time_match.group(1).strip() if time_match else "?",
        float(grams.group(1)) if grams else float("nan"),
        float(metres.group(1)) / 1000.0 if metres else float("nan"),
    )


def to_minutes(text: str) -> float:
    total = 0.0
    for value, unit in re.findall(r"(\d+)\s*([dhms])", text):
        total += int(value) * {"d": 1440, "h": 60, "m": 1, "s": 1 / 60}[unit]
    return total


def main() -> None:
    slicer = find_slicer(sys.argv)
    vendor = slicer.parent / "resources" / "profiles" / "Creality"
    machine = load_profile(vendor, "machine", MACHINE)
    process = load_profile(vendor, "process", PROCESS)
    filament = load_profile(vendor, "filament", FILAMENT)
    process.update(PROCESS_OVERRIDES)
    filament.update(FILAMENT_OVERRIDES)
    csv_name = "print_estimates.csv"
    for arg in sys.argv[1:]:
        if arg.startswith("--max-flow="):
            # What-if: a higher max volumetric speed than the stock generic PETG profile allows
            filament["filament_max_volumetric_speed"] = [arg.split("=", 1)[1]]
            csv_name = f"print_estimates_flow{arg.split('=', 1)[1]}.csv"

    stls = sorted((OUT / "stl").glob("*.stl"))
    if not stls:
        sys.exit("no STL files in out/stl: run build_all.py first")
    jobs = [(stl.stem, [stl]) for stl in stls]
    jobs += [(name, [OUT / "stl" / f"{part}.stl" for part in parts]) for name, parts in PLATES.items()]

    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        files = {}
        for key, data in (("machine", machine), ("process", process), ("filament", filament)):
            files[key] = tmpdir / f"{key}.json"
            files[key].write_text(json.dumps(data, indent=1), encoding="utf-8")
        for name, inputs in jobs:
            work = tmpdir / name
            work.mkdir()
            process_file = files["process"]
            if name in JOB_OVERRIDES:
                process_file = work / "process.json"
                process_file.write_text(json.dumps({**process, **JOB_OVERRIDES[name]}, indent=1), encoding="utf-8")
            cmd = [
                str(slicer),
                "--slice", "0",
                "--arrange", "1",
                "--load-settings", f"{files['machine']};{process_file}",
                "--load-filaments", str(files["filament"]),
                "--outputdir", str(work),
                *[str(path) for path in inputs],
            ]
            subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
            gcodes = list(work.rglob("*.gcode"))
            if not gcodes:
                print(f"{name}: slicing failed")
                rows.append({"part": name, "time": "failed", "minutes": "", "grams": "", "metres": ""})
                continue
            time_text, grams, metres = parse_gcode(gcodes[0])
            minutes = to_minutes(time_text)
            print(f"{name}: {time_text}, {grams:.1f} g, {metres:.2f} m")
            rows.append(
                {
                    "part": name,
                    "time": time_text,
                    "minutes": f"{minutes:.0f}",
                    "grams": f"{grams:.1f}",
                    "metres": f"{metres:.2f}",
                }
            )

    with (OUT / csv_name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["part", "time", "minutes", "grams", "metres"])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
