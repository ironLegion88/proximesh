#!/bin/sh
# Build the positioning library (core/loc plus the ABI check) as a shared library, without CMake or ROS.
# For the UGV's Jetson (Linux aarch64) and any other host with a C compiler (gcc or clang; on Windows, gcc from
# MSYS2 in a POSIX shell, which gives libpmloc.dll).
#
#   sh platform/ros2/proximesh_ros/scripts/build_pmloc.sh [output-dir]       (default: <repository>/build/pmloc)
#   export PM_LOC_LIB=<output-dir>/libpmloc.so
#
# CC selects the compiler (default cc). The library is then loaded once from Python, which also checks that the
# structure sizes of the C headers and of the ctypes mirror in proximesh_ros/pmloc.py agree.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
pkg=$(cd "$here/.." && pwd)
root=$(cd "$pkg/../../.." && pwd)
src="$root/core/loc"
out=${1:-"$root/build/pmloc"}
cc=${CC:-cc}

case "$(uname -s)" in
    Darwin) ext=dylib ;;
    MINGW* | MSYS* | CYGWIN*) ext=dll ;;
    *) ext=so ;;
esac

if ! command -v "$cc" >/dev/null 2>&1; then
    echo "build_pmloc: no C compiler '$cc' (on the Jetson: sudo apt install build-essential)" >&2
    exit 1
fi
[ -f "$src/loc.h" ] || { echo "build_pmloc: $src/loc.h not found: run from a full clone of the repository" >&2; exit 1; }

mkdir -p "$out"
lib="$out/libpmloc.$ext"
"$cc" -shared -fPIC -O2 -std=c99 -Wall -Wextra -I"$src" -o "$lib" \
    "$src/loc_ingest.c" "$src/loc_solve2d.c" "$src/loc_route.c" "$pkg/src/pmloc_abi.c" -lm
echo "built $lib ($("$cc" -dumpmachine 2>/dev/null || uname -m))"

py=${PYTHON:-python3}
command -v "$py" >/dev/null 2>&1 || py=python
(cd "$pkg" && PM_LOC_LIB="$lib" PYTHONPATH=. "$py" -m proximesh_ros.pmloc)
echo "export PM_LOC_LIB=$lib"
