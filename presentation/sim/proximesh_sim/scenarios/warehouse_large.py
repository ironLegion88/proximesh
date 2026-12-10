"""Warehouse large (SIMULATED): forty robots on pick routes, twelve single-lane aisles in two bands joined by
cross-aisles, one zone and one coordinator per aisle. A robot fails inside an aisle in each band.

The real pm_coord and pm_client kernels decide every grant. A failed robot's aisle is never freed by lease
expiry (rule S8); robots that wanted it go to another aisle of their pick list, or to the bypass, until an
operator removes the robot and clears the aisle. Each robot registers only with the four aisles of its pick
list, which bounds PM_ZONE_MAX_MOBILES.
"""
from __future__ import annotations

import math

from .. import core
from ..coordsim import ScaledCoordWorld, Mobile, Path, DT_MS, FRAME_MS, mm, lease_str
from ..core import CL_STOPPED_IN_ZONE, MOB_PLANAR, ZS_UNCERTAIN
from ..trace import (SparseRecorder, rect, pts, A_MOVING, A_WAITING, A_IN_ZONE, A_STOPPED, A_FAULT)

NAME = "warehouse-large"
TITLE = "Warehouse large"
DURATION_S = 130.0
PREROLL_S = 10.0
FAULTS = [(0, 30.0, 85.0), (1, 55.0, 108.0)]   # (band, earliest failure s, operator at s)
W, H = 36.0, 30.0
AISLES_PER_BAND = 6
N_ROBOTS = 40
PICK_LIST = 4                  # aisles registered per robot
AX = [5.0, 10.0, 15.0, 20.0, 25.0, 30.0]
AISLE_HALF = 0.6
LEFT_X, RIGHT_X = 1.2, 33.4
SPUR = 0.8
REG = 1
L_FRONT = L_REAR = 0.3
HALF_W = 0.25
CRUISE, V_MAX, ACCEL, BRAKE, BRAKE_STOP = 1.0, 1.2, 0.8, 1.2, 4.0
PICK_S = 2.0
SPUR_TIMEOUT_MS = 12000
# band geometry: entry corridor (eastbound), aisle extent, return corridor (westbound)
BANDS = [{"top_y": 2.2, "z_top": 4.4, "z_bot": 10.4, "bot_y": 12.4},
         {"top_y": 16.4, "z_top": 18.6, "z_bot": 24.6, "bot_y": 26.6}]
SERVICE_Y = 14.4               # between the bands: the operators push failed robots along it to the repair bay


def zone_of(band, k):
    return band * AISLES_PER_BAND + k + 1


def zone_box(z):
    b, k = divmod(z - 1, AISLES_PER_BAND)
    g = BANDS[b]
    return (AX[k] - AISLE_HALF, g["z_top"], AX[k] + AISLE_HALF, g["z_bot"])


def trip_from_corner(band, k):
    """k: local aisle index, or None for the bypass."""
    g = BANDS[band]
    x = AX[k] if k is not None else RIGHT_X
    return [(LEFT_X, g["bot_y"]), (LEFT_X, g["top_y"]), (x, g["top_y"]), (x, g["bot_y"]), (LEFT_X, g["bot_y"])]


class Robot(Mobile):
    def __init__(self, world, idx):
        super().__init__(world, "r%d" % idx, 20 + idx, "R%d" % idx, L_FRONT, L_REAR, HALF_W)
        self.idx = idx
        self.band = (idx - 1) // (N_ROBOTS // 2)
        j = (idx - 1) % (N_ROBOTS // 2)
        self.picks_list = sorted((j % AISLES_PER_BAND + i) % AISLES_PER_BAND for i in range(PICK_LIST))
        self.path = None
        self.s = 0.0
        self.target = None         # local aisle index, None on the bypass
        self.marks = None
        self.committed = self.exited = self.requested = self.decided = False
        self.dwell_until = None
        self.picked = False
        self.wait_since = None
        self.fault = False
        self.removed = False
        self.picks = 0
        self.reroutes = 0
        self.last_phase = {}
        self.cur_zone = None       # zone whose heartbeat gives motion permission

    def zone(self):
        return zone_of(self.band, self.target) if self.target is not None else None

    def place(self):
        self.x, self.y, self.h = self.path.at(self.s)

    def set_trip(self, way, target):
        """way: waypoints from the current position; target: local aisle index or None (bypass)."""
        g = BANDS[self.band]
        self.path = Path(way)
        self.s = 0.0
        self.target = target
        self.committed = self.exited = self.requested = self.decided = False
        self.dwell_until = None
        self.picked = False
        self.wait_since = None
        self.marks = None
        if target is not None:
            self.cur_zone = zone_of(self.band, target)
            base = self.path.cum[way.index((AX[target], g["top_y"]))]   # the turn into the aisle
            s_stop = base + SPUR
            self.marks = {"dec": s_stop - 2.0, "stop": s_stop, "in": base + (g["z_top"] - g["top_y"]),
                          "out": base + (g["z_bot"] - g["top_y"]),
                          "release": base + (g["z_bot"] - g["top_y"]) + L_REAR,
                          "pick": base + (g["z_top"] - g["top_y"]) + self.w.rng.uniform(1.0, 5.0)}
        else:
            self.cur_zone = zone_of(self.band, self.picks_list[-1])


def geometry(z, ids):
    g = core.Geom()
    g.zone_id, g.reg_version = z, REG
    g.x_min_mm, g.y_min_mm, g.x_max_mm, g.y_max_mm = (mm(v) for v in zone_box(z))
    g.k_x100, g.margin_mm = 245, 100
    g.n_mobiles = len(ids)
    for i, nid in enumerate(ids):
        g.mobile[i] = core.MobileCfg(nid, MOB_PLANAR, mm(L_FRONT), mm(L_REAR), mm(HALF_W), mm(V_MAX), 100, 200)
    return g


class Failure:
    def __init__(self, band, earliest_s, operator_s):
        self.band, self.earliest, self.operator = band, earliest_s, operator_s
        self.robot = None
        self.fault_t = None
        self.op_t = None
        self.op_path = None
        self.op_s = 0.0
        self.cleared = False
        self.zone = None


class WarehouseLarge(ScaledCoordWorld):
    def __init__(self, seed, duration_s=DURATION_S):
        sub = "%d robots, 12 single-lane aisles in two bands with a coordinator each, a robot fails in each band" \
              % N_ROBOTS
        rec = SparseRecorder(NAME, TITLE, sub, "SIMULATED", core.CORE_UNITS, seed, duration_s, None)
        super().__init__(seed, rec)
        rec.offset_s = PREROLL_S
        self.t0 = int(PREROLL_S * 1000)
        self.duration_ms = int(duration_s * 1000) + self.t0
        self.timing = core.default_timing()
        self.robots = [self.add_mobile(Robot(self, i)) for i in range(1, N_ROBOTS + 1)]
        self.zones = list(range(1, 2 * AISLES_PER_BAND + 1))
        self.registered = {}
        for z in self.zones:
            b, k = divmod(z - 1, AISLES_PER_BAND)
            ids = [r.node for r in self.robots if r.band == b and k in r.picks_list]
            self.registered[z] = len(ids)
            g = geometry(z, ids)
            rc = core.config_check(self.timing, g)
            if rc != 0:
                raise RuntimeError("aisle %d configuration rejected: %d" % (z, rc))
            self.add_coord("C%d" % z, z, "A%d" % z, self.timing, g, epoch0=self.rng.randrange(1, 40))
        for r in self.robots:
            for k in r.picks_list:
                z = zone_of(r.band, k)
                cfg = core.ClientCfg(r.node, z, 0, 0, 2000, 9000)
                r.clients[z] = core.ClientKernel(self.timing, cfg, self.rng.getrandbits(32) | 1, r.local(0))
        self._spread()
        self.failures = [Failure(*f) for f in FAULTS]
        self.fail_by_robot = {}
        self._world()

    def _spread(self):
        """Robots start spread along their first trip, never inside an aisle, at least 1.4 m apart."""
        placed = []
        for rb in self.robots:
            k = self.rng.choice(rb.picks_list)
            way = trip_from_corner(rb.band, k)
            rb.set_trip(way, k)
            m = rb.marks
            for _ in range(500):
                s = self.rng.uniform(0.0, rb.path.length - 0.5)
                if m["dec"] - 0.5 < s < m["release"] + 2.5:
                    continue
                rb.s = s
                rb.place()
                if any(math.hypot(rb.x - px, rb.y - py) < 1.4 for px, py in placed):
                    continue
                break
            if rb.s > m["release"]:      # past its aisle: this trip is nearly over
                rb.committed = rb.exited = rb.decided = rb.requested = rb.picked = True
            rb.v = 0.0
            rb.place()
            placed.append((rb.x, rb.y))

    # ------------------------------------------------------------------ scene
    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        areas = [{"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None}]
        for b, g in enumerate(BANDS):
            areas.append({"id": "corridor-top-%d" % (b + 1), "kind": "road",
                          "poly": rect(0.6, g["top_y"] - 0.6, RIGHT_X + 0.6, g["top_y"] + 0.6), "label": None})
            areas.append({"id": "col-left-%d" % (b + 1), "kind": "road",
                          "poly": rect(LEFT_X - 0.6, g["top_y"], LEFT_X + 0.6, g["bot_y"]), "label": None})
            areas.append({"id": "col-right-%d" % (b + 1), "kind": "road",
                          "poly": rect(RIGHT_X - 0.6, g["top_y"], RIGHT_X + 0.6, g["bot_y"]), "label": None})
        areas.append({"id": "cross-aisle", "kind": "road", "poly": rect(0.6, 11.8, RIGHT_X + 0.6, 17.0),
                      "label": "Cross-aisle"})
        areas.append({"id": "corridor-bottom", "kind": "road", "poly": rect(0.6, 26.0, RIGHT_X + 0.6, 27.2),
                      "label": None})
        for b, g in enumerate(BANDS):
            for k in range(AISLES_PER_BAND):
                z = zone_of(b, k)
                areas.append({"id": "aisle-%d" % z, "kind": "aisle", "poly": rect(*zone_box(z)), "label": "A%d" % z})
            xs = [(2.2, AX[0] - AISLE_HALF)] + [(AX[i] + AISLE_HALF, AX[i + 1] - AISLE_HALF)
                                                 for i in range(AISLES_PER_BAND - 1)] + \
                 [(AX[-1] + AISLE_HALF, RIGHT_X - 0.8)]
            for i, (a, c) in enumerate(xs):
                areas.append({"id": "shelf-%d-%d" % (b + 1, i + 1), "kind": "shelf",
                              "poly": rect(a, g["z_top"], c, g["z_bot"]), "label": None})
        areas.append({"id": "repair-1", "kind": "room", "poly": rect(RIGHT_X - 1.4, 13.5, W, 15.3), "label": "Repair bay 1"})
        areas.append({"id": "repair-2", "kind": "room", "poly": rect(RIGHT_X - 1.4, 27.3, W, H), "label": "Repair bay 2"})
        r.world["areas"] = areas
        r.world["paths"] = [{"id": "loop-%d-%s" % (b + 1, "bypass" if k is None else k), "pts": pts(trip_from_corner(b, k))}
                            for b in range(2) for k in (0, None)]
        r.world["zones"] = [{"id": z, "poly": rect(*zone_box(z)), "label": "A%d" % z} for z in self.zones]
        r.world["stop_lines"] = []
        for b, g in enumerate(BANDS):
            for k in range(AISLES_PER_BAND):
                r.world["stop_lines"].append({"zone": zone_of(b, k),
                                              "a": [AX[k] - AISLE_HALF, g["top_y"] + SPUR + L_FRONT],
                                              "b": [AX[k] + AISLE_HALF, g["top_y"] + SPUR + L_FRONT]})
        r.world["nodes"] = [{"id": "C%d" % z, "kind": "coordinator", "x": zone_box(z)[2] + 1.15,
                             "y": zone_box(z)[1] - 0.5, "label": "C%d" % z} for z in self.zones]
        for rb in self.robots:
            r.add_agent(rb.aid, "robot", rb.label)
        for z in self.zones:
            r.add_zone_track(z)
            r.add_node_track("C%d" % z)
        r.add_series("waiting", "Robots waiting at an aisle")
        r.add_series("in_aisle", "Robots in aisles")
        r.add_series("blocked", "Aisles UNCERTAIN (kept reserved)")
        r.add_series("picks", "Picks completed")

    def status_audience(self, zone, mob):
        return mob.zone() == zone and mob.decided and not mob.committed

    # ------------------------------------------------------------------ helpers
    def ahead_gap(self, rb):
        """Distance to the nearest robot in a box ahead of rb (None if clear)."""
        c, s = math.cos(rb.h), math.sin(rb.h)
        best = None
        for o in self.robots:
            if o is rb or o.removed or o.band != rb.band:
                continue
            dx, dy = o.x - rb.x, o.y - rb.y
            if abs(dx) > 1.4 or abs(dy) > 1.4:
                continue
            if abs(s) < 0.5 and abs(math.sin(o.h)) > 0.5:
                continue        # corridor traffic has right of way over a robot merging from an aisle or column
            along, lat = dx * c + dy * s, -dx * s + dy * c
            if 0.0 < along < 1.3 and abs(lat) < 0.5:
                if best is None or along < best:
                    best = along
        return best

    def approaching(self, z, exclude):
        for o in self.robots:
            if o is exclude or o.fault or o.zone() != z or o.committed:
                continue
            if o.marks and o.s >= o.marks["dec"] and o.decided:
                return True
        return False

    def aisle_ok(self, rb, k, t):
        z = zone_of(rb.band, k)
        return rb.clients[z].zs_state != ZS_UNCERTAIN and not self.approaching(z, rb)

    def reroute(self, rb, t, from_spur):
        g = BANDS[rb.band]
        old = rb.target
        x0 = AX[old]
        nxt = None
        for k in rb.picks_list:
            if k > old and self.aisle_ok(rb, k, t):
                nxt = k
                break
        zold = zone_of(rb.band, old)
        cl = rb.clients[zold]
        cl.abort(rb.local(t))
        self.flush_client(t, rb, zold)
        way = [(rb.x, rb.y)] + ([(x0, g["top_y"])] if from_spur else [])
        xt = AX[nxt] if nxt is not None else RIGHT_X
        way += [(xt, g["top_y"]), (xt, g["bot_y"]), (LEFT_X, g["bot_y"])]
        why = "waited %.0f s" % (SPUR_TIMEOUT_MS / 1000) if from_spur else (
            "its heartbeat says UNCERTAIN" if cl.zs_state == ZS_UNCERTAIN else "another robot is waiting for it")
        rb.set_trip(way, nxt)
        rb.reroutes += 1
        self.rec.event(t / 1000.0, "info", rb.aid, "%s skips A%d (%s): %s" % (
            rb.label, zold, why, "goes to A%d" % zone_of(rb.band, nxt) if nxt is not None else "takes the bypass"))

    # ------------------------------------------------------------------ control
    def control(self, t):
        dt = DT_MS / 1000.0
        for rb in self.robots:
            lt = rb.local(t)
            if rb.radio_on:
                for z, cl in rb.clients.items():
                    cl.tick(lt)
                    self.flush_client(t, rb, z)
            if t < self.t0 or rb.fault:
                fl = self.fail_by_robot.get(rb.aid)
                if rb.fault and fl is not None and fl.op_path is not None:
                    self.operator_move(fl, rb, dt)
                continue
            g = BANDS[rb.band]
            m = rb.marks
            z = rb.zone()
            cl = rb.clients[z] if z else None
            perm = rb.clients[rb.cur_zone]
            run = perm.run_enabled(lt)
            if m and not rb.decided and rb.s >= m["dec"]:
                rb.decided = True
                if not self.aisle_ok(rb, rb.target, t):
                    self.reroute(rb, t, False)
                    continue
                cl.request(lt)
                self.flush_client(t, rb, z)
                rb.requested = True
            if m and rb.committed and not rb.exited:
                allowed = cl.may_move_in_zone(lt)
            else:
                allowed = run
            can_enter = bool(m) and not rb.committed and cl.may_enter(lt)
            limit = None
            if m and not rb.committed and not can_enter:
                limit = m["stop"]
            if m and rb.committed and not rb.picked:
                limit = m["pick"] if limit is None else min(limit, m["pick"])
            gap = self.ahead_gap(rb)
            if not allowed:
                v = max(0.0, rb.v - BRAKE_STOP * dt)
            else:
                vt = CRUISE
                if limit is not None:
                    vt = min(vt, math.sqrt(2 * BRAKE * max(0.0, limit - rb.s)))
                if gap is not None:
                    vt = min(vt, math.sqrt(2 * BRAKE * max(0.0, gap - 0.75)))
                v = min(vt, rb.v + ACCEL * dt) if rb.v < vt else max(vt, rb.v - BRAKE_STOP * dt)
            s_new = rb.s + v * dt
            if limit is not None and s_new > limit:
                s_new, v = max(rb.s, limit), 0.0
            if m and not rb.committed and rb.s <= m["stop"] < s_new:
                valid = cl.lease_valid(lt)
                self.entries.append((t, rb.aid, z, valid, can_enter))
                if not (can_enter and valid):
                    self.violation(t, "%s passed the stop line of A%d without permission" % (rb.label, z))
                cl.entered(lt)
                rb.committed = True
                rb.wait_since = None
            rb.s, rb.v = s_new, v
            if m and not rb.committed and rb.s > m["stop"] + 1e-9:
                self.violation(t, "%s past the stop line of A%d" % (rb.label, z))
            if m and not rb.committed and rb.s >= m["stop"] - 0.05:
                if rb.wait_since is None:
                    rb.wait_since = t
                elif t - rb.wait_since >= SPUR_TIMEOUT_MS:
                    self.reroute(rb, t, True)
                    rb.place()
                    continue
            if m and rb.committed and not rb.picked and rb.s >= m["pick"] - 1e-6:
                if rb.dwell_until is None:
                    rb.dwell_until = t + int(PICK_S * 1000)
                elif t >= rb.dwell_until:
                    rb.picked = True
                    rb.picks += 1
            if m and rb.committed and not rb.exited and rb.s >= m["release"]:
                cl.exited(lt)
                self.flush_client(t, rb, z)
                rb.exited = True
            if rb.s >= rb.path.length - 1e-6:
                k = self.rng.choice(rb.picks_list)
                rb.set_trip(trip_from_corner(rb.band, k), k)
            rb.place()
            if cl is not None:
                ph = cl.phase
                if ph != rb.last_phase.get(z) and ph == CL_STOPPED_IN_ZONE:
                    self.rec.event(t / 1000.0, "expire", rb.aid, "%s: lease expired inside A%d: STOPPED_IN_ZONE"
                                   % (rb.label, z))
                rb.last_phase[z] = ph

    # ------------------------------------------------------------------ faults and operators
    def faults(self, t):
        if t == self.t0:
            self.rec.event(t / 1000.0, "info", "C1", "Aisle coordinators running since %.0f s before this trace; "
                           "restart grace over" % PREROLL_S)
        for fl in self.failures:
            if fl.robot is None and t >= self.t0 + fl.earliest * 1000:
                late = t >= self.t0 + (fl.earliest + 20) * 1000
                for rb in self.robots:   # prefer a middle aisle, so robots have aisles to skip to
                    if rb.band == fl.band and not rb.fault and rb.committed and not rb.exited and rb.target is not None \
                            and rb.overlaps(zone_box(rb.zone())) and not rb.picked and rb.dwell_until is None \
                            and rb.s > rb.marks["in"] + 1.0 and (late or rb.target in (2, 3)):
                        self.fail(fl, rb, t)
                        break
            if fl.robot is not None and fl.op_t is None and t >= self.t0 + fl.operator * 1000:
                fl.op_t = t
                rb = fl.robot
                g = BANDS[fl.band]
                x = AX[rb.target]
                y_side = SERVICE_Y if fl.band == 0 else g["bot_y"] + 1.0
                fl.op_path = Path([(rb.x, rb.y), (x, y_side), (RIGHT_X - 0.4, y_side)])
                self.rec.event(t / 1000.0, "info", "C%d" % fl.zone, "Operator pushes %s out of A%d to repair bay %d"
                               % (rb.label, fl.zone, fl.band + 1))
            if fl.op_path is not None and not fl.cleared and fl.robot.y >= BANDS[fl.band]["bot_y"]:
                node = self.coords[fl.zone]
                fl.cleared = True
                st = node.k.state
                node.k.operator_clear(node.local(t))
                node.after_call(t)
                self.rec.event(t / 1000.0, "info", node.nid, "Operator sees %s out of the aisle and presses CLEAR on "
                               "A%d (zone was %s)" % (fl.robot.label, fl.zone, core.ZS_NAMES[st]))

    def fail(self, fl, rb, t):
        fl.robot, fl.fault_t, fl.zone = rb, t, rb.zone()
        self.fail_by_robot[rb.aid] = fl
        rb.fault = True
        rb.v = 0.0
        rb.radio_on = False          # controller halted: its zone clients stop (no RENEW, no RELEASE)
        cl = rb.clients[fl.zone]
        self.rec.event(t / 1000.0, "fault", rb.aid, "%s fails inside A%d holding lease %s: drive and controller stop; "
                       "its position still arrives" % (rb.label, fl.zone, lease_str(cl.lease_id)))

    def operator_move(self, fl, rb, dt):
        if fl.op_s < fl.op_path.length:
            fl.op_s = min(fl.op_path.length, fl.op_s + 0.5 * dt)
            rb.x, rb.y, rb.h = fl.op_path.at(fl.op_s)
            if fl.op_s >= fl.op_path.length:
                rb.removed = True

    # ------------------------------------------------------------------ frames
    def agent_state(self, rb, t):
        if rb.fault:
            return A_FAULT
        lt = rb.local(t)
        z = rb.zone()
        if z and rb.clients[z].phase == CL_STOPPED_IN_ZONE:
            return A_STOPPED
        if rb.v < 0.05 and not rb.clients[rb.cur_zone].run_enabled(lt):
            return A_STOPPED
        if z and rb.overlaps(zone_box(z)):
            return A_IN_ZONE
        if rb.marks and not rb.committed and rb.v < 0.05 and rb.s >= rb.marks["dec"]:
            return A_WAITING
        return A_MOVING

    def record(self, t):
        agents, n_wait, n_in = {}, 0, 0
        for rb in self.robots:
            st = self.agent_state(rb, t)
            n_wait += st == A_WAITING
            n_in += st == A_IN_ZONE
            agents[rb.aid] = (rb.x, rb.y, rb.h, st)
        zones = {str(z): self.zone_frame(z, t) for z in self.zones}
        nodes = {"C%d" % z: self.node_frame(z) for z in self.zones}
        blocked = sum(1 for z in self.zones if self.coords[z].k.state == ZS_UNCERTAIN)
        self.rec.frame(t / 1000.0, agents, zones, nodes,
                       {"waiting": n_wait, "in_aisle": n_in, "blocked": blocked,
                        "picks": sum(r.picks for r in self.robots)})

    def run(self):
        for node in self.coords.values():
            node.boot(0)
        for step in range(self.duration_ms // DT_MS + 1):
            t = step * DT_MS
            self.t = t
            self.faults(t)
            self.localise(t)
            self.deliver_due(t)
            self.tick_coords(t)
            self.control(t)
            self.monitor(t)
            if t % FRAME_MS == 0:
                self.record(t)
        return self

    def trace(self):
        r = self.rec
        tm = self.timing
        r.meta["core_rev"] = core.build_info().get("core_rev")
        times = ["%.1f" % ((f.fault_t - self.t0) / 1000.0) if f.fault_t is not None else "-" for f in self.failures]
        r.assume("Kernels", "core/coord pm_zone, pm_coord and pm_client from the repository, one pm_coord per aisle "
                 "(12) and one pm_client per robot and registered aisle, built with PM_ZONE_MAX_MOBILES raised from "
                 "%d to %d (registration table size only; the hardware build registers at most %d mobiles per zone)"
                 % (core.MAX_MOBILES_CORE, core.MAX_MOBILES, core.MAX_MOBILES_CORE))
        r.assume("Registration", "each robot registers only with the %d aisles of its pick list (consecutive aisles "
                 "of its band, wrapping); %d to %d robots per aisle, within the simulator's table of %d entries (registering every "
                 "robot of a band with every aisle of it would need %d)" % (
                     PICK_LIST, min(self.registered.values()), max(self.registered.values()), core.MAX_MOBILES,
                     N_ROBOTS // 2))
        r.assume("Protocol timing", "kernel defaults: heartbeat %d ms, run_enable %d ms, lease %.0f s renewed at half, "
                 "enter-by %.0f s, clearance K = %d over %d ms, restart grace %.0f s" % (
                     tm.hb_ms, tm.t_ctl_ms, tm.lease_ms / 1000, tm.t_enter_ms / 1000, tm.k_confirm, tm.t_persist_ms,
                     tm.t_grace_ms / 1000))
        r.assume("Kernel calls", "every kernel ticked every %d ms; holder records stored before any coordinator output "
                 "is popped" % DT_MS)
        r.assume("Radio", "robot to aisle coordinator in one hop; 2-6 ms per hop, 2 % loss per hop")
        r.assume("UWB position", "one estimate per robot and registered aisle every 100 ms, always VALID, sigma %.2f m "
                 "per axis, error never beyond 2.45 sigma (A1)" % self.sigma_valid)
        r.assume("Layout", "two bands of six aisles (A1-A6 above, A7-A12 below) between top, cross-aisle and bottom "
                 "corridors; each band has its own loop (entry corridor eastbound, return corridor westbound, left "
                 "column northbound, right bypass southbound); the cross-aisle carries band 1's return lane, a "
                 "service lane for the operators and band 2's entry lane")
        r.assume("Robots", "0.6 m x 0.5 m, cruise %.1f m/s, kernel speed bound %.1f m/s, pick %.0f s at a random point "
                 "in the aisle; they keep 0.75 m from the robot ahead; motion permission from the heartbeat of the aisle "
                 "they head for; robots stay in their band (20 each)" % (CRUISE, V_MAX, PICK_S))
        r.assume("Aisle choice", "random aisle of the pick list per trip; at 2 m before the aisle mouth a robot skips "
                 "the aisle (to the next one east in its list, else the bypass) if its heartbeat says UNCERTAIN or "
                 "another robot is already waiting there; it backs out after waiting %.0f s" % (SPUR_TIMEOUT_MS / 1000))
        r.assume("Failures", "a robot inside an aisle stops in band 1 at %s s and in band 2 at %s s (the first inside "
                 "A3/A4 or A9/A10 after %.0f s and %.0f s): drive and controller halt, so its zone client sends no "
                 "RENEW or RELEASE, while its position estimates keep arriving" % (
                     times[0], times[1], FAULTS[0][1], FAULTS[1][1]))
        r.assume("Operators", "at %.0f s and %.0f s an operator pushes the failed robot out of its aisle at 0.5 m/s "
                 "and presses CLEAR once it is in the return corridor (logged OPERATOR_CLEAR)" % (
                     FAULTS[0][2], FAULTS[1][2]))
        r.assume("Display", "zone HELD covers GRANTED, CLEARING and UNCERTAIN; routine renewals, releases and the "
                 "FREE/GRANTED/CLEARING cycle of a normal pick are not listed in the event log, and heartbeats are "
                 "drawn only to a robot waiting for an aisle")
        r.claim = ("Shows the real zone kernels keeping two failed robots' aisles reserved until operators clear them "
                   "while ten other aisles keep working; not a capacity or timing prediction.")
        st = self.stats
        r.stat("Picks completed", sum(rb.picks for rb in self.robots))
        r.stat("Aisle grants", st["grant_new"])
        r.stat("Coordinator lease expiries (aisles kept reserved)", st["expired"])
        r.stat("Alerts", st["alerts"])
        r.stat("Aisles skipped by robots", sum(rb.reroutes for rb in self.robots))
        r.stat("Stop-line crossings without a valid lease", sum(1 for e in self.entries if not (e[3] and e[4])))
        r.stat("Most robots in one aisle at once", max(self.max_in_zone.values()))
        r.stat("Operator clears", sum(1 for f in self.failures if f.cleared))
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return WarehouseLarge(seed, duration_s).run()
