"""ctypes binding of the ProxiMesh positioning library (core/loc): range ingest and the 2-D solve.

The library is built from core/loc by this package's CMakeLists.txt. It is found through the
PM_LOC_LIB environment variable, else next to this module (where colcon installs it).
The structures below mirror core/loc/loc.h; load() checks their sizes against the library.
"""
from __future__ import annotations

import ctypes as C
import os
import sys
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

LOC_MAX_REFS = 8
LOC_ING_RESULT_COUNT = 7
LOST, DEGRADED, VALID = 0, 1, 2
VALIDITY_NAMES = {LOST: "lost", DEGRADED: "degraded", VALID: "valid"}
REASONS = ["INIT", "INSUFFICIENT_RANGES", "GEOMETRY_POOR", "RESIDUAL_HIGH", "COVARIANCE_HIGH", "STALE",
           "REGISTRATION", "REF_SUSPECT_USED", "FILTER_DIVERGED", "OUT_OF_BOUNDS", "AMBIGUOUS",
           "CALIBRATION_MISSING"]

u8, u16, u32, f32 = C.c_uint8, C.c_uint16, C.c_uint32, C.c_float


class RangeObs(C.Structure):
    _fields_ = [("ref_id", u8), ("status_ok", u8), ("range_mm", u32), ("t_acq_ms", u32)]


class IngestCfg(C.Structure):
    _fields_ = [("min_mm", u32), ("max_mm", u32), ("max_rate_mm_s", f32), ("min_dt_ms", u32),
                ("max_age_ms", u32), ("resync_after", u8)]


class IngestState(C.Structure):
    _fields_ = [("last_mm", u32 * LOC_MAX_REFS), ("last_t_ms", u32 * LOC_MAX_REFS),
                ("has_last", u8 * LOC_MAX_REFS), ("rate_streak", u8 * LOC_MAX_REFS),
                ("count", u32 * LOC_ING_RESULT_COUNT)]


class Anchor(C.Structure):
    _fields_ = [("x", f32), ("y", f32), ("z", f32), ("registered", u8)]


class Snapshot(C.Structure):
    _fields_ = [("mask", u8), ("range_mm", u32 * LOC_MAX_REFS), ("oldest_age_ms", u32), ("age_spread_ms", u32)]


class SolveCfg(C.Structure):
    _fields_ = [("tag_z_m", f32), ("sigma_r_m", f32), ("hdop_valid", f32), ("hdop_degraded", f32),
                ("resid_valid_m", f32), ("resid_degraded_m", f32), ("r95_valid_m", f32), ("r95_degraded_m", f32),
                ("age_valid_ms", u32), ("age_lost_ms", u32), ("fde_z", f32), ("bounds_enable", u8),
                ("x_min", f32), ("x_max", f32), ("y_min", f32), ("y_max", f32), ("max_iter", u8)]


class FixC(C.Structure):
    _fields_ = [("x", f32), ("y", f32), ("pxx", f32), ("pxy", f32), ("pyy", f32), ("hdop", f32), ("rms_m", f32),
                ("r95_m", f32), ("resid_m", f32 * LOC_MAX_REFS), ("used_mask", u8), ("rejected_mask", u8),
                ("n_used", u8), ("iterations", u8), ("converged", u8), ("validity", C.c_int),
                ("reason_bits", u16)]


_MIRRORS = [RangeObs, IngestCfg, IngestState, Anchor, Snapshot, SolveCfg, FixC]
_lib = None


def _candidates():
    env = os.environ.get("PM_LOC_LIB")
    if env:
        yield env
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("libpmloc.so", "libpmloc.dylib", "libpmloc.dll", "pmloc.dll"):
        yield os.path.join(here, name)


def load():
    """Load the library once and check the structure sizes."""
    global _lib
    if _lib is not None:
        return _lib
    path = next((p for p in _candidates() if os.path.isfile(p)), None)
    if path is None:
        raise OSError("core/loc library not found: build platform/ros2/proximesh_ros with CMake and set PM_LOC_LIB, "
                      "or install the package with colcon")
    lib = C.CDLL(path)
    lib.pmloc_sizeof.restype = C.c_size_t
    lib.pmloc_sizeof.argtypes = [C.c_int]
    for i, cls in enumerate(_MIRRORS):
        if lib.pmloc_sizeof(i) != C.sizeof(cls):
            raise OSError(f"{path}: {cls.__name__} is {lib.pmloc_sizeof(i)} bytes in C, {C.sizeof(cls)} here")
    lib.loc_ingest_cfg_default.argtypes = [C.POINTER(IngestCfg)]
    lib.loc_ingest_init.argtypes = [C.POINTER(IngestState)]
    lib.loc_ingest.argtypes = [C.POINTER(IngestState), C.POINTER(IngestCfg), C.POINTER(RangeObs), u32]
    lib.loc_ingest.restype = C.c_int
    lib.loc_ingest_snapshot.argtypes = [C.POINTER(IngestState), u32, u32, C.POINTER(Snapshot)]
    lib.loc_solve_cfg_default.argtypes = [C.POINTER(SolveCfg), f32]
    lib.loc_solve_2d.argtypes = [C.POINTER(Anchor), C.POINTER(Snapshot), C.POINTER(SolveCfg), C.POINTER(FixC)]
    lib.loc_solve_2d.restype = C.c_int
    _lib = lib
    return lib


@dataclass(frozen=True)
class Fix:
    validity: int  # LOST, DEGRADED or VALID
    x: float  # metres, in the surveyed frame
    y: float
    pxx: float  # covariance, m^2
    pxy: float
    pyy: float
    hdop: float
    rms_m: float
    n_used: int
    used_mask: int  # bit i = reference i used
    reason_bits: int
    oldest_age_ms: int  # age of the oldest range in the solve

    @property
    def validity_name(self) -> str:
        return VALIDITY_NAMES.get(self.validity, "lost")

    @property
    def reasons(self):
        return [n for i, n in enumerate(REASONS) if self.reason_bits >> i & 1]


class Locator:
    """Range ingest and 2-D least-squares fix for up to eight references (ids 0-7)."""

    def __init__(self, anchors: Dict[int, Tuple[float, float, float]], tag_z_m: float,
                 bounds: Optional[Tuple[float, float, float, float]] = None):
        self._lib = load()
        self._icfg = IngestCfg()
        self._lib.loc_ingest_cfg_default(C.byref(self._icfg))
        self._ist = IngestState()
        self._lib.loc_ingest_init(C.byref(self._ist))
        self._anchors = (Anchor * LOC_MAX_REFS)()
        for ref, (x, y, z) in anchors.items():
            if not 0 <= ref < LOC_MAX_REFS:
                raise ValueError(f"reference id {ref} outside 0..{LOC_MAX_REFS - 1}")
            self._anchors[ref] = Anchor(x, y, z, 1)
        self._scfg = SolveCfg()
        self._lib.loc_solve_cfg_default(C.byref(self._scfg), tag_z_m)
        if bounds is not None:
            self._scfg.bounds_enable = 1
            self._scfg.x_min, self._scfg.x_max, self._scfg.y_min, self._scfg.y_max = bounds

    def ingest(self, ref_id: int, ok: bool, range_mm: int, t_acq_ms: int, now_ms: int) -> int:
        """Returns the loc_ingest_result_t code (0 = accepted)."""
        obs = RangeObs(ref_id, 1 if ok else 0, max(0, range_mm) & 0xFFFFFFFF, t_acq_ms & 0xFFFFFFFF)
        return self._lib.loc_ingest(C.byref(self._ist), C.byref(self._icfg), C.byref(obs), now_ms & 0xFFFFFFFF)

    def solve(self, now_ms: int) -> Fix:
        snap = Snapshot()
        self._lib.loc_ingest_snapshot(C.byref(self._ist), now_ms & 0xFFFFFFFF, self._icfg.max_age_ms, C.byref(snap))
        f = FixC()
        self._lib.loc_solve_2d(self._anchors, C.byref(snap), C.byref(self._scfg), C.byref(f))
        return Fix(int(f.validity), f.x, f.y, f.pxx, f.pxy, f.pyy, f.hdop, f.rms_m, f.n_used, f.used_mask,
                   f.reason_bits, snap.oldest_age_ms)

    def ingest_counts(self):
        return list(self._ist.count)


if __name__ == "__main__":  # quick check: python -m proximesh_ros.pmloc
    load()
    print("core/loc library OK:", [C.sizeof(c) for c in _MIRRORS], file=sys.stderr)
