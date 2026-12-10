"""ctypes binding of the zone coordination kernels in core/coord (pm_zone, pm_coord, pm_client).

`build()` copies the kernel sources into presentation/sim/build/src, raises the registration table
size PM_ZONE_MAX_MOBILES (the only change; see MAX_MOBILES), and compiles them with the shim
csrc/pmsim_abi.c into a shared library. `load()` opens it and checks every mirrored structure's
size against the library, like platform/ros2/proximesh_ros/proximesh_ros/pmloc.py does for core/loc.
"""
from __future__ import annotations

import ctypes as C
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(SIM_DIR))
BUILD = os.path.join(SIM_DIR, "build")
SHIM = os.path.join(SIM_DIR, "csrc", "pmsim_abi.c")
CORE_SOURCES = ["core/coord/pm_zone.h", "core/coord/pm_zone.c", "core/coord/pm_coord.h", "core/coord/pm_coord.c",
                "core/coord/pm_client.h", "core/coord/pm_client.c", "protocol/pm_wire/include/pm_wire.h"]
CORE_UNITS = ["core/coord pm_zone", "core/coord pm_coord", "core/coord pm_client"]
# The kernels register at most 4 mobiles per zone (sized for the car and the UGV). The scenarios register
# up to 14 per zone (crossroads-city and warehouse-large cap a zone there), so the simulator build raises
# the table size; no logic changes.
MAX_MOBILES = 14
MAX_MOBILES_CORE = 4

if sys.platform == "win32":
    LIB_NAME = "pmsim_core.dll"
elif sys.platform == "darwin":
    LIB_NAME = "libpmsim_core.dylib"
else:
    LIB_NAME = "libpmsim_core.so"

u8, u16, u32, i32 = C.c_uint8, C.c_uint16, C.c_uint32, C.c_int32

# ---- constants (pm_wire.h, pm_zone.h, pm_coord.h, pm_client.h) ----
NODE_COORDINATOR, NODE_BROADCAST = 254, 255
T_ZONE_REQUEST, T_ZONE_GRANT_WAIT, T_ZONE_RENEW, T_ZONE_RELEASE = 0x31, 0x32, 0x33, 0x35
T_ZONE_CLEARANCE, T_ZONE_STATUS, T_ACK = 0x36, 0x37, 0x3F
MODE_MULTILAT_2D, MODE_ROUTE_1D = 1, 3
STATE_LOST, STATE_DEGRADED, STATE_VALID = 0, 1, 2
ZS_BOOT_GRACE, ZS_FREE, ZS_GRANTED, ZS_CLEARING, ZS_UNCERTAIN = 0, 1, 2, 3, 4
ZS_NAMES = ["BOOT_GRACE", "FREE", "GRANTED", "CLEARING", "UNCERTAIN"]
WAIT_NAMES = ["GRANTED_OTHER", "OCCUPANCY_UNCERTAIN", "REQUESTER_POSE_INVALID", "BOOT_GRACE", "INTRUSION", "QUEUE"]
MOB_ROUTE_1D, MOB_PLANAR = 1, 2
CO_GRANT, CO_WAIT, CO_ACK, CO_CLEARANCE, CO_STATUS, CO_ALERT, CO_EVENT = 1, 2, 3, 4, 5, 6, 7
ALERT_NAMES = {1: "INTRUSION", 2: "HOLDER_LOST", 3: "STUCK_IN_ZONE"}
EV_STATE, EV_GRANT_NEW, EV_GRANT_RENEW, EV_GRANT_EVAC, EV_GRANT_RESEND = 1, 2, 3, 4, 5
EV_DROP_DUP, EV_DROP_STALE, EV_DROP_INVALID, EV_RELEASE_ACCEPT, EV_RELEASE_IGNORED = 6, 7, 8, 9, 10
EV_RELEASE_DECL, EV_OPERATOR_CLEAR, EV_INTRUSION_CLEAR, EV_OUTBOX_FULL = 11, 12, 13, 14
WHY_NAMES = ["boot", "grace_confirmed", "grace_unconfirmed", "grant", "release", "expired", "confirmed_outside",
             "holder_lost", "clear_timeout", "operator", "evacuation"]
CL_IDLE, CL_REQUESTING, CL_WAITING, CL_HELD, CL_INSIDE, CL_STOPPED_IN_ZONE, CL_RELEASING = range(7)
CL_NAMES = ["IDLE", "REQUESTING", "WAITING", "HELD", "INSIDE", "STOPPED_IN_ZONE", "RELEASING"]
REL_EXITED, REL_ABORTED = 1, 2
LEASE_NONE = 0


def lease_epoch(lease):
    return (lease >> 16) & 0xFFFF


def lease_ctr(lease):
    return lease & 0xFFFF


# ---- structure mirrors ----
class Timing(C.Structure):
    _fields_ = [("hb_ms", u32), ("t_cl_ms", u32), ("rto_ms", u32), ("n_r", u8), ("t_occ_ms", u32),
                ("lease_ms", u32), ("t_enter_ms", u32), ("t_cross_max_ms", u32), ("entry_margin_ms", u32),
                ("k_confirm", u8), ("t_persist_ms", u32), ("t_grace_ms", u32), ("t_ctl_ms", u32),
                ("t_req_ms", u32), ("drift_ms", u32), ("t_retry_ms", u32), ("t_clear_ms", u32),
                ("t_queue_ms", u32)]


class MobileCfg(C.Structure):
    _fields_ = [("id", u8), ("kind", u8), ("l_front_mm", i32), ("l_rear_mm", i32), ("half_width_mm", i32),
                ("v_max_mm_s", i32), ("sigma_valid_mm", i32), ("sigma_degraded_mm", i32)]


class Geom(C.Structure):
    _fields_ = [("zone_id", u8), ("reg_version", u8), ("s_stop_mm", i32), ("s_entry_mm", i32), ("s_exit_mm", i32),
                ("x_min_mm", i32), ("x_max_mm", i32), ("y_min_mm", i32), ("y_max_mm", i32), ("k_x100", u16),
                ("margin_mm", i32), ("n_mobiles", u8), ("mobile", MobileCfg * MAX_MOBILES)]


class Rx(C.Structure):
    _fields_ = [("src", u8), ("hop_count", u8), ("age_ms", u16)]


class PoseSum(C.Structure):
    _fields_ = [("mode", u8), ("state", u8), ("x_mm", i32), ("y_mm", i32), ("age_ms", u16)]


class Est(C.Structure):
    _fields_ = [("mode", u8), ("state", u8), ("x_mm", i32), ("y_mm", i32), ("sigma_mm", u32), ("age_ms", u32),
                ("reg_version", u8)]


class Request(C.Structure):
    _fields_ = [("req_id", u32), ("vehicle", u8), ("zone", u8), ("entry_arm", u8), ("exit_arm", u8),
                ("eta_ms", u32), ("dwell_ms", u32), ("held_lease", u32), ("pose", PoseSum), ("req_expiry_ms", u16)]


class Grant(C.Structure):
    _fields_ = [("req_id", u32), ("lease_id", u32), ("lease_ms", u32), ("enter_by_ms", u16),
                ("must_exit_by_ms", u32)]


class Wait(C.Structure):
    _fields_ = [("req_id", u32), ("reason", u8), ("queue_pos", u8), ("retry_after_ms", u16)]


class Renew(C.Structure):
    _fields_ = [("held_lease", u32), ("req_id", u32), ("pose", PoseSum)]


class Release(C.Structure):
    _fields_ = [("lease_id", u32), ("reason", u8), ("pose", PoseSum)]


class Clearance(C.Structure):
    _fields_ = [("lease_id", u32), ("basis", u8), ("time_ms", u32)]


class InputHealth(C.Structure):
    _fields_ = [("node", u8), ("health", u8)]


class Status(C.Structure):
    _fields_ = [("epoch", u16), ("hb_seq", u16), ("zone_state", u8), ("holder", u8), ("lease_id", u32),
                ("lease_remaining_ms", u32), ("run_enable", u8), ("queue_n", u8), ("queue", u8 * 4),
                ("health_n", u8), ("health", InputHealth * 8)]


class Ack(C.Structure):
    _fields_ = [("acked_origin", u8), ("epoch", u8), ("acked_id", u16), ("acked_type", u8), ("status", u8)]


class HolderRec(C.Structure):
    _fields_ = [("holder", u8), ("prev", u32), ("cur", u32)]


class _Alert(C.Structure):
    _fields_ = [("code", u8), ("mobile", u8)]


class _Event(C.Structure):
    _fields_ = [("code", u8), ("a", u8), ("b", u8), ("mobile", u8), ("lease_id", u32), ("value", u32)]


class _CoordOutU(C.Union):
    _fields_ = [("grant", Grant), ("wait", Wait), ("ack", Ack), ("clearance", Clearance), ("status", Status),
                ("alert", _Alert), ("event", _Event)]


class CoordOut(C.Structure):
    _fields_ = [("kind", u8), ("dst", u8), ("type", u8), ("lifetime_ms", u16), ("t_ms", u32), ("u", _CoordOutU)]


class _ClientOutU(C.Union):
    _fields_ = [("request", Request), ("renew", Renew), ("release", Release)]


class ClientOut(C.Structure):
    _fields_ = [("type", u8), ("dst", u8), ("lifetime_ms", u16), ("u", _ClientOutU)]


class ClientCfg(C.Structure):
    _fields_ = [("vehicle", u8), ("zone", u8), ("entry_arm", u8), ("exit_arm", u8), ("eta_ms", u32),
                ("dwell_ms", u32)]


_MIRRORS = [Timing, MobileCfg, Geom, Rx, PoseSum, Est, Request, Grant, Wait, Renew, Release, Clearance, Status,
            Ack, HolderRec, CoordOut, ClientOut, ClientCfg]


# ---- build ----
def _git(*args):
    try:
        r = subprocess.run(["git", "-C", REPO] + list(args), capture_output=True, text=True, check=True)
        return r.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def core_revision():
    """Short SHA of the last commit touching the kernel sources; '-dirty' if they differ from it."""
    paths = ["core/coord", "protocol/pm_wire/include/pm_wire.h"]
    rev = _git("log", "-1", "--format=%h", "--", *paths)
    if not rev:
        return None
    if _git("status", "--porcelain", "--", *paths):
        rev += "-dirty"
    return rev


def build(cc=None, verbose=True):
    """Compile the kernels and the shim into build/<lib>. Returns the library path."""
    cc = cc or os.environ.get("CC") or "gcc"
    src = os.path.join(BUILD, "src")
    if os.path.isdir(src):
        shutil.rmtree(src)
    os.makedirs(src)
    for rel in CORE_SOURCES:
        shutil.copy2(os.path.join(REPO, rel), os.path.join(src, os.path.basename(rel)))
    zh = os.path.join(src, "pm_zone.h")
    with open(zh, encoding="utf-8") as f:
        text = f.read()
    pat = r"#define PM_ZONE_MAX_MOBILES %d\b" % MAX_MOBILES_CORE
    if not re.search(pat, text):
        raise RuntimeError("pm_zone.h no longer defines PM_ZONE_MAX_MOBILES %d; update core.py" % MAX_MOBILES_CORE)
    with open(zh, "w", encoding="utf-8", newline="\n") as f:
        f.write(re.sub(pat, "#define PM_ZONE_MAX_MOBILES %d" % MAX_MOBILES, text))
    out = os.path.join(BUILD, LIB_NAME)
    cmd = [cc, "-std=c99", "-O2", "-Wall", "-Wextra", "-shared", "-I", src, "-o", out,
           os.path.join(src, "pm_zone.c"), os.path.join(src, "pm_coord.c"), os.path.join(src, "pm_client.c"), SHIM]
    if sys.platform == "win32":
        cmd.insert(1, "-static-libgcc")
    else:
        cmd.insert(1, "-fPIC")
    if verbose:
        print(" ".join(os.path.relpath(c, SIM_DIR) if os.path.isabs(c) else c for c in cmd))
    subprocess.run(cmd, check=True)
    info = {"core_rev": core_revision(), "max_mobiles": MAX_MOBILES, "max_mobiles_core": MAX_MOBILES_CORE,
            "sources": CORE_SOURCES}
    with open(os.path.join(BUILD, "build_info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    global _lib, _info
    _lib = None
    _info = None
    return out


# ---- load ----
_lib = None
_info = None


def _stale(path):
    """True when a kernel source or the shim is newer than the built library."""
    t = os.path.getmtime(path)
    srcs = [os.path.join(REPO, rel) for rel in CORE_SOURCES] + [SHIM]
    return any(os.path.isfile(s) and os.path.getmtime(s) > t for s in srcs)


def lib_path():
    return os.environ.get("PM_SIM_CORE_LIB") or os.path.join(BUILD, LIB_NAME)


def build_info():
    global _info
    if _info is None:
        p = os.path.join(BUILD, "build_info.json")
        _info = {"core_rev": None}
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                _info = json.load(f)
    return _info


def load(auto_build=True):
    """Load the library once (building it first if missing) and check the structure sizes."""
    global _lib
    if _lib is not None:
        return _lib
    path = lib_path()
    if not os.path.isfile(path) or (path == os.path.join(BUILD, LIB_NAME) and _stale(path)):
        if not auto_build:
            raise OSError("core/coord library missing or older than its sources; run: python -m proximesh_sim build")
        build(verbose=False)
    lib = C.CDLL(path)
    lib.pmsim_sizeof.restype = C.c_size_t
    lib.pmsim_sizeof.argtypes = [C.c_int]
    for i, cls in enumerate(_MIRRORS):
        if lib.pmsim_sizeof(i) != C.sizeof(cls):
            raise OSError("%s: %s is %d bytes in C, %d here" % (path, cls.__name__, lib.pmsim_sizeof(i), C.sizeof(cls)))
    if lib.pmsim_sizeof(102) != MAX_MOBILES:
        raise OSError("%s: built with PM_ZONE_MAX_MOBILES %d, expected %d; rebuild" % (path, lib.pmsim_sizeof(102),
                                                                                     MAX_MOBILES))
    vp, P = C.c_void_p, C.POINTER
    sig = {
        "pm_zone_timing_default": (None, [P(Timing)]),
        "pm_zone_config_check": (C.c_int, [P(Timing), P(Geom)]),
        "pm_coord_init": (None, [vp, P(Timing), P(Geom), u16, P(HolderRec), u32]),
        "pm_coord_on_estimate": (None, [vp, u32, u8, P(Est)]),
        "pm_coord_on_request": (None, [vp, u32, P(Rx), P(Request)]),
        "pm_coord_on_renew": (None, [vp, u32, P(Rx), P(Renew)]),
        "pm_coord_on_release": (None, [vp, u32, P(Rx), P(Release)]),
        "pm_coord_operator_clear": (None, [vp, u32]),
        "pm_coord_tick": (None, [vp, u32]),
        "pm_coord_persist_pending": (C.c_bool, [vp, P(HolderRec)]),
        "pm_coord_persist_done": (None, [vp]),
        "pm_coord_pop": (C.c_bool, [vp, P(CoordOut)]),
        "pm_client_init": (None, [vp, P(Timing), P(ClientCfg), u32, u32]),
        "pm_client_set_pose": (None, [vp, P(PoseSum), u32]),
        "pm_client_on_status": (None, [vp, u32, P(Rx), P(Status)]),
        "pm_client_on_grant": (None, [vp, u32, P(Rx), P(Grant)]),
        "pm_client_on_wait": (None, [vp, u32, P(Rx), P(Wait)]),
        "pm_client_on_clearance": (None, [vp, u32, P(Rx), P(Clearance)]),
        "pm_client_on_ack": (None, [vp, u32, P(Rx), P(Ack)]),
        "pm_client_request": (None, [vp, u32]),
        "pm_client_entered": (None, [vp, u32]),
        "pm_client_exited": (None, [vp, u32]),
        "pm_client_abort": (None, [vp, u32]),
        "pm_client_tick": (None, [vp, u32]),
        "pm_client_pop": (C.c_bool, [vp, P(ClientOut)]),
        "pm_client_run_enabled": (C.c_bool, [vp, u32]),
        "pm_client_coordinator_fresh": (C.c_bool, [vp, u32]),
        "pm_client_may_enter": (C.c_bool, [vp, u32]),
        "pm_client_may_move_in_zone": (C.c_bool, [vp, u32]),
        "pm_client_lease_valid": (C.c_bool, [vp, u32]),
        "pm_client_lease_remaining_ms": (u32, [vp, u32]),
        "pm_client_phase": (u8, [vp]),
        "pmsim_coord_state": (u8, [vp]),
        "pmsim_coord_epoch": (u16, [vp]),
        "pmsim_coord_record": (None, [vp, P(HolderRec)]),
        "pmsim_coord_lease_end": (u32, [vp]),
        "pmsim_coord_intrusion": (u8, [vp]),
        "pmsim_coord_start": (u32, [vp]),
        "pmsim_client_lease_id": (u32, [vp]),
        "pmsim_client_violations": (u32, [vp]),
        "pmsim_client_zs_state": (u8, [vp]),
    }
    for name, (res, args) in sig.items():
        fn = getattr(lib, name)
        fn.restype = res
        fn.argtypes = args
    _lib = lib
    return lib


def _opaque(nbytes):
    return (C.c_uint64 * ((nbytes + 7) // 8))()


def default_timing():
    t = Timing()
    load().pm_zone_timing_default(C.byref(t))
    return t


def config_check(t, g):
    return load().pm_zone_config_check(C.byref(t), C.byref(g))


class CoordKernel:
    """One pm_coord_t instance (one zone)."""

    def __init__(self, timing, geom, epoch, record, now_ms):
        lib = load()
        self._lib = lib
        self._buf = _opaque(lib.pmsim_sizeof(100))
        self.p = C.cast(self._buf, C.c_void_p)
        rec = C.byref(record) if record is not None else None
        lib.pm_coord_init(self.p, C.byref(timing), C.byref(geom), epoch & 0xFFFF, rec, now_ms & 0xFFFFFFFF)

    def on_estimate(self, now, mobile, est):
        self._lib.pm_coord_on_estimate(self.p, now & 0xFFFFFFFF, mobile, C.byref(est))

    def on_request(self, now, rx, m):
        self._lib.pm_coord_on_request(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def on_renew(self, now, rx, m):
        self._lib.pm_coord_on_renew(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def on_release(self, now, rx, m):
        self._lib.pm_coord_on_release(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def operator_clear(self, now):
        self._lib.pm_coord_operator_clear(self.p, now & 0xFFFFFFFF)

    def tick(self, now):
        self._lib.pm_coord_tick(self.p, now & 0xFFFFFFFF)

    def persist_pending(self):
        rec = HolderRec()
        return rec if self._lib.pm_coord_persist_pending(self.p, C.byref(rec)) else None

    def persist_done(self):
        self._lib.pm_coord_persist_done(self.p)

    def pop(self):
        o = CoordOut()
        return o if self._lib.pm_coord_pop(self.p, C.byref(o)) else None

    @property
    def state(self):
        return self._lib.pmsim_coord_state(self.p)

    @property
    def epoch(self):
        return self._lib.pmsim_coord_epoch(self.p)

    @property
    def record(self):
        r = HolderRec()
        self._lib.pmsim_coord_record(self.p, C.byref(r))
        return r

    @property
    def lease_end(self):
        return self._lib.pmsim_coord_lease_end(self.p)

    @property
    def intrusion(self):
        return bool(self._lib.pmsim_coord_intrusion(self.p))


class ClientKernel:
    """One pm_client_t instance (one vehicle, one zone)."""

    def __init__(self, timing, cfg, nonce, now_ms):
        lib = load()
        self._lib = lib
        self._buf = _opaque(lib.pmsim_sizeof(101))
        self.p = C.cast(self._buf, C.c_void_p)
        lib.pm_client_init(self.p, C.byref(timing), C.byref(cfg), nonce & 0xFFFFFFFF, now_ms & 0xFFFFFFFF)

    def set_pose(self, pose, acq):
        self._lib.pm_client_set_pose(self.p, C.byref(pose), acq & 0xFFFFFFFF)

    def on_status(self, now, rx, m):
        self._lib.pm_client_on_status(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def on_grant(self, now, rx, m):
        self._lib.pm_client_on_grant(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def on_wait(self, now, rx, m):
        self._lib.pm_client_on_wait(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def on_clearance(self, now, rx, m):
        self._lib.pm_client_on_clearance(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def on_ack(self, now, rx, m):
        self._lib.pm_client_on_ack(self.p, now & 0xFFFFFFFF, C.byref(rx), C.byref(m))

    def request(self, now):
        self._lib.pm_client_request(self.p, now & 0xFFFFFFFF)

    def entered(self, now):
        self._lib.pm_client_entered(self.p, now & 0xFFFFFFFF)

    def exited(self, now):
        self._lib.pm_client_exited(self.p, now & 0xFFFFFFFF)

    def abort(self, now):
        self._lib.pm_client_abort(self.p, now & 0xFFFFFFFF)

    def tick(self, now):
        self._lib.pm_client_tick(self.p, now & 0xFFFFFFFF)

    def pop(self):
        o = ClientOut()
        return o if self._lib.pm_client_pop(self.p, C.byref(o)) else None

    def run_enabled(self, now):
        return self._lib.pm_client_run_enabled(self.p, now & 0xFFFFFFFF)

    def may_enter(self, now):
        return self._lib.pm_client_may_enter(self.p, now & 0xFFFFFFFF)

    def may_move_in_zone(self, now):
        return self._lib.pm_client_may_move_in_zone(self.p, now & 0xFFFFFFFF)

    def lease_valid(self, now):
        return self._lib.pm_client_lease_valid(self.p, now & 0xFFFFFFFF)

    def lease_remaining(self, now):
        return self._lib.pm_client_lease_remaining_ms(self.p, now & 0xFFFFFFFF)

    @property
    def phase(self):
        return self._lib.pm_client_phase(self.p)

    @property
    def lease_id(self):
        return self._lib.pmsim_client_lease_id(self.p)

    @property
    def violations(self):
        return self._lib.pmsim_client_violations(self.p)

    @property
    def zs_state(self):
        """Zone state in the latest accepted heartbeat, or None before the first."""
        s = self._lib.pmsim_client_zs_state(self.p)
        return None if s == 0xFF else s
