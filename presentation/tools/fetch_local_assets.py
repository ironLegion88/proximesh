"""Copy the Canva-derived stickers and paper tiles from a FleetMesh presentation folder into presentation/assets.

They are third-party and git-ignored here; without them the deck, dashboard and viewer still render, with the
plain paper colour and without the halftone cats.

    python presentation/tools/fetch_local_assets.py <FleetMesh presentation folder>
"""
import pathlib
import shutil
import sys

if len(sys.argv) != 2:
    sys.exit(__doc__)
src = pathlib.Path(sys.argv[1]) / "assets"
dst = pathlib.Path(__file__).resolve().parent.parent / "assets"
n = 0
for pattern, sub in (("stickers/*.webp", "stickers"), ("paper/paper-*.jpg", "paper")):
    for f in sorted(src.glob(pattern)):
        (dst / sub).mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst / sub / f.name)
        n += 1
print(f"copied {n} files into {dst}")
if n == 0:
    sys.exit(f"nothing found under {src}")
