#!/usr/bin/env python3
"""Copies the library (without tests, tools and examples) into a destination directory, for a firmware
project that vendors it, for example firmware/mesh_lib/ProxiMeshBridge.

    python tools/export_lib.py <destination>
"""
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
LIB = HERE.parent


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    if subprocess.call([sys.executable, str(HERE / "sync_pm_wire.py"), "--check"]) != 0:
        return 1
    dest = pathlib.Path(sys.argv[1])
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    shutil.copytree(LIB / "src", dest / "src")
    for name in ("library.json", "library.properties", "README.md"):
        shutil.copy2(LIB / name, dest / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
