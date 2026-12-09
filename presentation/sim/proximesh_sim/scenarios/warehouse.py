"""Warehouse (SIMULATED): ten robots on pick routes, four single-lane aisles, one zone and one
coordinator per aisle. A robot fails inside an aisle while holding it.

The real pm_coord and pm_client kernels decide every grant. The failed robot's aisle is never
freed by lease expiry (rule S8); robots that wanted it go to other aisles until an operator
removes the robot and clears the aisle.
"""
from __future__ import annotations

import math

from .. import core
from ..coordsim import CoordWorld, Mobile, Path, DT_MS, FRAME_MS, mm, lease_str
from ..core import CL_STOPPED_IN_ZONE, MOB_PLANAR, ZS_UNCERTAIN
from ..trace import (Recorder, rect, pts, A_MOVING, A_WAITING, A_IN_ZONE, A_STOPPED, A_FAULT)

NAME = "warehouse"
TITLE = "Warehouse"
DURATION_S = 120.0
PREROLL_S = 10.0
FAULT_AFTER_S = 30.0
OPERATOR_AT_S = 92.0
W, H = 24.0, 14.0
AISLE_X = [5.0, 10.0, 15.0, 20.0]
AISLE_HALF = 0.6
Z_TOP, Z_BOT = 4.4, 10.4
TOP_Y, BOT_Y = 2.2, 12.4      # corridor centrelines: top eastbound, bottom westbound
LEFT_X, RIGHT_X = 1.2, 22.8   # left column northbound, right bypass southbound
SPUR = 0.8                    # stop point this far into the aisle mouth, off the corridor
REG = 1
L_FRONT = L_REAR = 0.3
HALF_W = 0.25
CRUISE, V_MAX, ACCEL, BRAKE, BRAKE_STOP = 1.0, 1.2, 0.8, 1.2, 4.0
PICK_S = 2.0
SPUR_TIMEOUT_MS = 12000
N_ROBOTS = 10


def zone_box(k):
    x = AISLE_X[k - 1]
    return (x - AISLE_HALF, Z_TOP, x + AISLE_HALF, Z_BOT)


class Robot(Mobile):
    def __init__(self, world, idx):
        super().__init__(world, "r%d" % idx, 20 + idx, "R%d" % idx, L_FRONT, L_REAR, HALF_W)
        self.idx = idx
        self.path = None
        self.s = 0.0
        self.target = None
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
        self.cur_zone = None     # aisle whose heartbeat gives motion permission

    def place(self):
        self.x, self.y, self.h = self.path.at(self.s)

    def set_trip(self, way, target):
        """way: waypoints from the current position; target: aisle 1-4 or None (bypass)."""
        self.path = Path(way)
        self.s = 0.0
        self.target = target
        self.committed = self.exited = self.requested = self.decided = False
        self.dwell_until = None
        self.picked = False
        self.wait_since = None
        self.marks = None
        if target is not None:
            self.cur_zone = target
            base = self.path.cum[way.index((AISLE_X[target - 1], TOP_Y))]   # the turn into the aisle
            s_stop = base + SPUR
            self.marks = {"dec": s_stop - 2.0, "stop": s_stop, "in": base + (Z_TOP - TOP_Y),
                          "out": base + (Z_BOT - TOP_Y), "release": base + (Z_BOT - TOP_Y) + L_REAR,
                          "pick": base + (Z_TOP - TOP_Y) + self.w.rng.uniform(1.0, 5.0)}


def trip_from_corner(k):
    x = AISLE_X[k - 1] if k else RIGHT_X
    return [(LEFT_X, BOT_Y), (LEFT_X, TOP_Y), (x, TOP_Y), (x, BOT_Y), (LEFT_X, BOT_Y)]


def geometry(k, ids):
    g = core.Geom()
    g.zone_id, g.reg_version = k, REG
    g.x_min_mm, g.y_min_mm, g.x_max_mm, g.y_max_mm = (mm(v) for v in zone_box(k))
    g.k_x100, g.margin_mm = 245, 100
    g.n_mobiles = len(ids)
    for i, nid in enumerate(ids):
        g.mobile[i] = core.MobileCfg(nid, MOB_PLANAR, mm(L_FRONT), mm(L_REAR), mm(HALF_W), mm(V_MAX), 100, 200)
    return g


class Warehouse(CoordWorld):
    def __init__(self, seed, duration_s=DURATION_S, power_loss=False):
        sub = "10 robots, 4 single-lane aisles with a coordinator each, a robot fails inside an aisle"
        rec = Recorder(NAME, TITLE, sub, "SIMULATED", core.CORE_UNITS, seed, duration_s, None)
        super().__init__(seed, rec)
        rec.offset_s = PREROLL_S
        self.t0 = int(PREROLL_S * 1000)
        self.duration_ms = int(duration_s * 1000) + self.t0
        self.power_loss = power_loss
        self.timing = core.default_timing()
        self.robots = [self.add_mobile(Robot(self, i)) for i in range(1, N_ROBOTS + 1)]
        ids = [r.node for r in self.robots]
        for k in range(1, 5):
            g = geometry(k, ids)
            rc = core.config_check(self.timing, g)
            if rc != 0:
                raise RuntimeError("aisle %d configuration rejected: %d" % (k, rc))
            self.add_coord("C%d" % k, k, "Aisle %d" % k, self.timing, g, epoch0=self.rng.randrange(1, 40))
        for r in self.robots:
            for k in range(1, 5):
                cfg = core.ClientCfg(r.node, k, 0, 0, 2000, 9000)
                r.clients[k] = core.ClientKernel(self.timing, cfg, self.rng.getrandbits(32) | 1, r.local(0))
        # start in a convoy on the bottom corridor and the left column, heading for the top corridor
        slots = [(LEFT_X, BOT_Y - 1.5 * i) for i in range(1, 6)] + [(LEFT_X + 1.6 * i, BOT_Y) for i in range(1, 6)]
        for r, (x, y) in zip(self.robots, slots):
            k = self.rng.randint(1, 4)
            way = [(x, y)] + ([(LEFT_X, BOT_Y)] if y == BOT_Y else []) + trip_from_corner(k)[1:]
            r.set_trip(way, k)
            r.v = 0.0
            r.place()
        self.failed = None
        self.fault_t = None
        self.op_t = None
        self.op_cleared = False
        self.op_path = None
        self._world()

    # ------------------------------------------------------------------ scene
    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        areas = [{"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None},
                 {"id": "corridor-top", "kind": "road", "poly": rect(0.6, TOP_Y - 0.6, RIGHT_X + 0.6, TOP_Y + 0.6),
                  "label": "Top corridor (eastbound)"},
                 {"id": "corridor-bottom", "kind": "road", "poly": rect(0.6, BOT_Y - 0.6, RIGHT_X + 0.6, BOT_Y + 0.6),
                  "label": "Bottom corridor (westbound)"},
                 {"id": "pack", "kind": "room", "poly": rect(0.0, 5.0, 0.6, 9.0), "label": "Packing"}]
        for i, x in enumerate(AISLE_X):
            areas.append({"id": "aisle-%d" % (i + 1), "kind": "aisle", "poly": rect(x - AISLE_HALF, Z_TOP, x + AISLE_HALF, Z_BOT),
                          "label": "Aisle %d" % (i + 1)})
        shelf_x = [(2.2, AISLE_X[0] - AISLE_HALF)] + [(AISLE_X[i] + AISLE_HALF, AISLE_X[i + 1] - AISLE_HALF)
                                                       for i in range(3)] + [(AISLE_X[3] + AISLE_HALF, RIGHT_X - 0.8)]
        for i, (a, b) in enumerate(shelf_x):
            areas.append({"id": "shelf-%d" % (i + 1), "kind": "shelf", "poly": rect(a, Z_TOP, b, Z_BOT), "label": None})
        areas.append({"id": "repair", "kind": "room", "poly": rect(RIGHT_X - 1.4, BOT_Y + 0.7, W, H), "label": "Repair bay"})
        r.world["areas"] = areas
        r.world["paths"] = [{"id": "loop-%d" % k, "pts": pts(trip_from_corner(k))} for k in range(1, 5)] + \
                           [{"id": "bypass", "pts": pts(trip_from_corner(0))}]
        r.world["zones"] = [{"id": k, "poly": rect(*zone_box(k)), "label": "Aisle %d" % k} for k in range(1, 5)]
        r.world["stop_lines"] = [{"zone": k, "a": [AISLE_X[k - 1] - AISLE_HALF, TOP_Y + SPUR + L_FRONT],
                                  "b": [AISLE_X[k - 1] + AISLE_HALF, TOP_Y + SPUR + L_FRONT]} for k in range(1, 5)]
        r.world["nodes"] = [{"id": "C%d" % k, "kind": "coordinator", "x": AISLE_X[k - 1] + 1.3, "y": Z_TOP - 0.5,
                             "label": "C%d" % k} for k in range(1, 5)]
        for rb in self.robots:
            r.add_agent(rb.aid, "robot", rb.label)
        for k in range(1, 5):
            r.add_zone_track(k)
            r.add_node_track("C%d" % k)
        r.add_series("waiting", "Robots waiting at an aisle")
        r.add_series("in_aisle", "Robots in aisles")
        r.add_series("blocked", "Aisles not FREE or GRANTED (UNCERTAIN)")
        r.add_series("picks", "Picks completed")

    def status_audience(self, zone, mob):
        return mob.cur_zone == zone

    # ------------------------------------------------------------------ helpers
    def ahead_gap(self, rb):
        """Distance to the nearest robot in a box ahead of rb (None if clear)."""
        c, s = math.cos(rb.h), math.sin(rb.h)
        best = None
        for o in self.robots:
            if o is rb or o.removed:
                continue
            dx, dy = o.x - rb.x, o.y - rb.y
            along, lat = dx * c + dy * s, -dx * s + dy * c
            if 0.0 < along < 1.3 and abs(lat) < 0.5:
                if best is None or along < best:
                    best = along
        return best

    def approaching(self, k, exclude):
        for o in self.robots:
            if o is exclude or o.fault or o.target != k or o.committed:
                continue
            if o.marks and o.s >= o.marks["dec"] and o.decided:
                return True
        return False

    def aisle_ok(self, rb, k, t):
        st = rb.clients[k].zs_state
        return st != ZS_UNCERTAIN and not self.approaching(k, rb)

    def reroute(self, rb, t, from_spur):
        x0 = AISLE_X[rb.target - 1]
        nxt = None
        for k in range(rb.target + 1, 5):
            if self.aisle_ok(rb, k, t):
                nxt = k
                break
        old = rb.target
        cl = rb.clients[old]
        cl.abort(rb.local(t))
        self.flush_client(t, rb, old)
        if from_spur:
            way = [(rb.x, rb.y), (x0, TOP_Y)]
        else:
            way = [(rb.x, rb.y)]
        xt = AISLE_X[nxt - 1] if nxt else RIGHT_X
        way += [(xt, TOP_Y), (xt, BOT_Y), (LEFT_X, BOT_Y)]
        rb.set_trip(way, nxt)
        if nxt is None:
            rb.cur_zone = 4
        rb.reroutes += 1
        why = "waited %.0f s" % (SPUR_TIMEOUT_MS / 1000) if from_spur else (
            "its heartbeat says UNCERTAIN" if cl.zs_state == ZS_UNCERTAIN else "another robot is waiting for it")
        self.rec.event(t / 1000.0, "info", rb.aid, "%s skips Aisle %d (%s): %s" % (
            rb.label, old, why, "goes to Aisle %d" % nxt if nxt else "takes the bypass"))

    # ------------------------------------------------------------------ control
    def control(self, t):
        dt = DT_MS / 1000.0
        for rb in self.robots:
            lt = rb.local(t)
            if rb.radio_on:
                for k, cl in rb.clients.items():
                    cl.tick(lt)
                    self.flush_client(t, rb, k)
            if t < self.t0 or rb.fault:
                if rb.fault and self.op_path is not None and rb is self.failed:
                    self.operator_move(rb, t, dt)
                continue
            m = rb.marks
            z = rb.target
            cl = rb.clients[z] if z else None
            perm = rb.clients[rb.cur_zone or 1]
            run = perm.run_enabled(lt)
            if m and not rb.decided and rb.s >= m["dec"]:
                rb.decided = True
                if not self.aisle_ok(rb, z, t):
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
                    self.violation(t, "%s passed the stop line of Aisle %d without permission" % (rb.label, z))
                cl.entered(lt)
                rb.committed = True
                rb.wait_since = None
                self.rec.event(t / 1000.0, "info", rb.aid, "%s enters Aisle %d (lease %s)" % (
                    rb.label, z, lease_str(cl.lease_id)))
            rb.s, rb.v = s_new, v
            if m and not rb.committed and rb.s > m["stop"] + 1e-9:
                self.violation(t, "%s past the stop line of Aisle %d" % (rb.label, z))
            # waiting in the aisle mouth
            if m and not rb.committed and rb.s >= m["stop"] - 0.05:
                if rb.wait_since is None:
                    rb.wait_since = t
                elif t - rb.wait_since >= SPUR_TIMEOUT_MS:
                    self.reroute(rb, t, True)
                    rb.place()
                    continue
            # pick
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
                k = self.rng.randint(1, 4)
                rb.set_trip(trip_from_corner(k), k)
            rb.place()
            if cl is not None:
                ph = cl.phase
                if ph != rb.last_phase.get(z) and ph == CL_STOPPED_IN_ZONE:
                    self.rec.event(t / 1000.0, "expire", rb.aid, "%s: lease expired inside Aisle %d: STOPPED_IN_ZONE"
                                   % (rb.label, z))
                rb.last_phase[z] = ph

    # ------------------------------------------------------------------ fault and operator
    def faults(self, t):
        if t == self.t0:
            self.rec.event(t / 1000.0, "info", "C1", "Aisle coordinators running since %.0f s before this trace; "
                           "restart grace over" % PREROLL_S)
        if self.failed is None and t >= self.t0 + FAULT_AFTER_S * 1000:
            late = t >= self.t0 + (FAULT_AFTER_S + 20) * 1000
            for rb in self.robots:   # prefer a middle aisle, so robots have aisles to skip to
                if rb.committed and not rb.exited and rb.overlaps(zone_box(rb.target)) and not rb.picked \
                        and rb.dwell_until is None and rb.s > rb.marks["in"] + 1.0 and (late or rb.target in (2, 3)):
                    self.fail(rb, t)
                    break
        if self.failed is not None and self.op_t is None and t >= self.t0 + OPERATOR_AT_S * 1000:
            self.op_t = t
            rb = self.failed
            x = AISLE_X[rb.target - 1]
            self.op_path = Path([(rb.x, rb.y), (x, BOT_Y + 1.0), (RIGHT_X - 0.4, BOT_Y + 1.0)])
            self.op_s = 0.0
            self.rec.event(t / 1000.0, "info", "C%d" % rb.target, "Operator pushes %s out of Aisle %d to the repair bay"
                           % (rb.label, rb.target))
        if self.op_path is not None and not self.op_cleared and self.failed.y >= BOT_Y:
            node = self.coords[self.failed.target]
            self.op_cleared = True
            st = node.k.state
            node.k.operator_clear(node.local(t))
            node.after_call(t)
            self.rec.event(t / 1000.0, "info", node.nid, "Operator sees %s out of the aisle and presses CLEAR on "
                           "Aisle %d (zone was %s)" % (self.failed.label, node.zone, core.ZS_NAMES[st]))

    def fail(self, rb, t):
        self.failed, self.fault_t = rb, t
        rb.fault = True
        rb.v = 0.0
        rb.radio_on = False          # controller halted: its zone clients stop (no RENEW, no RELEASE)
        if self.power_loss:
            rb.est_on = False        # variant: the whole robot loses power, positions stop too
        cl = rb.clients[rb.target]
        self.rec.event(t / 1000.0, "fault", rb.aid, "%s fails inside Aisle %d holding lease %s: drive and controller "
                       "stop%s" % (rb.label, rb.target, lease_str(cl.lease_id),
                                   "; its position stops too" if self.power_loss else "; its position still arrives"))

    def operator_move(self, rb, t, dt):
        if self.op_s < self.op_path.length:
            self.op_s = min(self.op_path.length, self.op_s + 0.5 * dt)
            rb.x, rb.y, rb.h = self.op_path.at(self.op_s)
            if self.op_s >= self.op_path.length:
                rb.removed = True

    # ------------------------------------------------------------------ frames
    def agent_state(self, rb, t):
        if rb.fault:
            return A_FAULT
        lt = rb.local(t)
        if rb.target and rb.clients[rb.target].phase == CL_STOPPED_IN_ZONE:
            return A_STOPPED
        if rb.v < 0.05 and not rb.clients[rb.cur_zone or 1].run_enabled(lt):
            return A_STOPPED
        if rb.target and rb.overlaps(zone_box(rb.target)):
            return A_IN_ZONE
        if rb.marks and not rb.committed and rb.v < 0.05 and rb.s >= rb.marks["dec"]:
            return A_WAITING
        return A_MOVING

    def record(self, t):
        agents, n_wait, n_in = {}, 0, 0
        for rb in self.robots:
            st = self.agent_state(rb, t)
            n_wait += st == A_WAITING
            n_in += any(rb.overlaps(zone_box(k)) for k in range(1, 5))
            agents[rb.aid] = (rb.x, rb.y, rb.h, st)
        zones = {str(k): self.zone_frame(k, t) for k in range(1, 5)}
        nodes = {"C%d" % k: self.node_frame(k) for k in range(1, 5)}
        blocked = sum(1 for k in range(1, 5) if self.coords[k].k.state == ZS_UNCERTAIN)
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
        ft = (self.fault_t - self.t0) / 1000.0 if self.fault_t is not None else None
        r.assume("Kernels", "core/coord pm_zone, pm_coord and pm_client from the repository, one pm_coord per aisle and "
                 "one pm_client per robot and aisle, built with PM_ZONE_MAX_MOBILES raised from %d to %d "
                 "(registration table size only)" % (core.MAX_MOBILES_CORE, core.MAX_MOBILES))
        r.assume("Protocol timing", "kernel defaults: heartbeat %d ms, run_enable %d ms, lease %.0f s renewed at half, "
                 "enter-by %.0f s, clearance K = %d over %d ms, restart grace %.0f s" % (
                     tm.hb_ms, tm.t_ctl_ms, tm.lease_ms / 1000, tm.t_enter_ms / 1000, tm.k_confirm, tm.t_persist_ms,
                     tm.t_grace_ms / 1000))
        r.assume("Kernel calls", "every kernel ticked every %d ms; holder records stored before any coordinator output "
                 "is popped" % DT_MS)
        r.assume("Radio", "robot to aisle coordinator in one hop; 2-6 ms per hop, 2 % loss per hop")
        r.assume("UWB position", "one estimate per robot every 100 ms, always VALID, sigma %.2f m per axis, error never "
                 "beyond 2.45 sigma (A1), sent to all four coordinators" % self.sigma_valid)
        r.assume("Robots", "0.6 m x 0.5 m, cruise %.1f m/s, kernel speed bound %.1f m/s, pick %.0f s at a random point in "
                 "the aisle; they keep 0.75 m from the robot ahead; motion permission from the heartbeat of the aisle "
                 "they head for" % (CRUISE, V_MAX, PICK_S))
        r.assume("Aisle choice", "random aisle per trip; at 2 m before the aisle mouth a robot skips the aisle (to the "
                 "next one east, else the bypass) if its heartbeat says UNCERTAIN or another robot is already waiting "
                 "there; it backs out after waiting %.0f s" % (SPUR_TIMEOUT_MS / 1000))
        r.assume("Failure", "at %s s a robot inside an aisle (the first in aisle 2 or 3 after 30 s) stops: drive and controller halt, so its zone client sends "
                 "no RENEW or RELEASE, while its position estimates keep arriving" % ("%.1f" % ft if ft else "-"))
        r.assume("Operator", "at %.0f s an operator pushes the robot out at 0.5 m/s and presses CLEAR once it is in the "
                 "bottom corridor (logged OPERATOR_CLEAR)" % OPERATOR_AT_S)
        r.assume("Display", "zone HELD covers GRANTED, CLEARING and UNCERTAIN; the kernel states are in the event log")
        r.claim = ("Shows the real zone kernels keeping a failed robot's aisle reserved until an operator clears it, "
                   "while other aisles keep working; not a capacity or timing prediction.")
        st = self.stats
        r.stat("Picks completed", sum(rb.picks for rb in self.robots))
        r.stat("Aisle grants", st["grant_new"])
        r.stat("Lease renewals", st["grant_renew"])
        r.stat("Coordinator lease expiries (aisle kept reserved)", st["expired"])
        r.stat("Alerts", st["alerts"])
        r.stat("Aisles skipped by robots", sum(rb.reroutes for rb in self.robots))
        r.stat("Stop-line crossings without a valid lease", sum(1 for e in self.entries if not (e[3] and e[4])))
        r.stat("Most robots in one aisle at once", max(self.max_in_zone.values()))
        r.stat("Operator clears", 1 if self.op_cleared else 0)
        return r.trace()


def run(seed=1, duration_s=DURATION_S, power_loss=False):
    return Warehouse(seed, duration_s, power_loss).run()
