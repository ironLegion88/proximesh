"""Crossroads (SIMULATED): eight vehicles on two crossing roads share one zone at the crossing.

The real pm_coord and pm_client kernels decide every grant, wait, renewal and evacuation. The
coordinator is unplugged mid-run and powered again later (epoch + 1, persisted holder record).
"""
from __future__ import annotations

import math

from .. import core
from ..coordsim import (CoordWorld, Mobile, Path, DT_MS, FRAME_MS, mm, lease_str)
from ..core import CL_STOPPED_IN_ZONE, CL_INSIDE, MOB_PLANAR
from ..trace import (Recorder, rect, pts, A_MOVING, A_WAITING, A_IN_ZONE, A_STOPPED, A_DONE)

NAME = "crossroads"
TITLE = "Crossroads"
DURATION_S = 90.0
PREROLL_S = 10.0       # the coordinator boots this long before the trace starts, so its grace is over
UNPLUG_AFTER_S = 40.0
OUTAGE_S = 15.0
ZONE, REG = 1, 1
W, H = 24.0, 16.0
ZBOX = (11.0, 7.0, 13.0, 9.0)
L_FRONT = L_REAR = 0.5
HALF_W = 0.3
CRUISE, V_MAX, ACCEL, BRAKE, BRAKE_STOP = 1.2, 1.5, 1.0, 1.5, 4.0
GAP = 1.6          # antenna to antenna when queued
STOP_DIST = 1.8    # antenna stop point before the zone edge
REQ_DIST = 2.5     # request this far before the stop point
LANES = {
    "EB": [(-1.5, 8.5), (25.5, 8.5)],
    "WB": [(25.5, 7.5), (-1.5, 7.5)],
    "SB": [(11.5, -1.5), (11.5, 17.5)],
    "NB": [(12.5, 17.5), (12.5, -1.5)],
}
LANE_ZONE_S = {"EB": (12.5, 14.5), "WB": (12.5, 14.5), "SB": (8.5, 10.5), "NB": (8.5, 10.5)}


class Lane:
    def __init__(self, name):
        self.name = name
        self.path = Path(LANES[name])
        self.s_in, self.s_out = LANE_ZONE_S[name]
        self.s_stop = self.s_in - STOP_DIST
        self.s_req = self.s_stop - REQ_DIST
        self.s_release = self.s_out + L_REAR


class Car(Mobile):
    def __init__(self, world, idx, lane, s):
        super().__init__(world, "v%d" % idx, idx, "V%d" % idx, L_FRONT, L_REAR, HALF_W)
        self.lane = lane
        self.s = s
        self.v = CRUISE
        self.committed = self.exited = self.requested = False
        self.done = False
        self.done_until = 0
        self.commit_t = None
        self.last_phase = 0
        self.crossings = 0
        self.place()

    def place(self):
        self.x, self.y, self.h = self.lane.path.at(self.s)


def timing():
    return core.default_timing()


def geometry(cars_ids):
    g = core.Geom()
    g.zone_id, g.reg_version = ZONE, REG
    g.x_min_mm, g.y_min_mm, g.x_max_mm, g.y_max_mm = (mm(v) for v in ZBOX)
    g.k_x100, g.margin_mm = 245, 100
    g.n_mobiles = len(cars_ids)
    for i, nid in enumerate(cars_ids):
        g.mobile[i] = core.MobileCfg(nid, MOB_PLANAR, mm(L_FRONT), mm(L_REAR), mm(HALF_W), mm(V_MAX), 100, 200)
    return g


class Crossroads(CoordWorld):
    def __init__(self, seed, duration_s=DURATION_S):
        rec = Recorder(NAME, TITLE, "8 vehicles, one shared zone, the coordinator unplugged after %d s" % UNPLUG_AFTER_S,
                       "SIMULATED", core.CORE_UNITS, seed, duration_s, None)
        super().__init__(seed, rec)
        rec.offset_s = PREROLL_S
        self.t0 = int(PREROLL_S * 1000)
        self.duration_ms = int(duration_s * 1000) + self.t0
        self.timing = timing()
        self.lanes = {n: Lane(n) for n in LANES}
        starts = []
        for name in ("EB", "SB", "WB", "NB"):
            lane = self.lanes[name]
            s1 = lane.s_req - self.rng.uniform(0.5, 2.0)
            s2 = max(0.0, s1 - GAP - self.rng.uniform(0.5, 2.0))
            s1 = max(s1, s2 + GAP)                      # both on the road, never overlapping
            starts.append((lane, s1))
            starts.append((lane, s2))
        self.cars = []
        for i, (lane, s) in enumerate(starts, start=1):
            self.cars.append(self.add_mobile(Car(self, i, lane, s)))
        geom = geometry([c.node for c in self.cars])
        rc = core.config_check(self.timing, geom)
        if rc != 0:
            raise RuntimeError("zone configuration rejected by pm_zone_config_check: %d" % rc)
        self.coord = self.add_coord("C", ZONE, "Zone 1", self.timing, geom, epoch0=self.rng.randrange(1, 40))
        for c in self.cars:
            cfg = core.ClientCfg(c.node, ZONE, 0, 0, 2000, 4000)
            c.clients[ZONE] = core.ClientKernel(self.timing, cfg, self.rng.getrandbits(32) | 1, c.local(0))
        self.unplug_t = None
        self.restart_t = None
        self.stop_violations = 0
        self._world()

    # ------------------------------------------------------------------ scene
    def _world(self):
        r = self.rec
        x0, y0, x1, y1 = ZBOX
        r.world.update({"w": W, "h": H})
        r.world["areas"] = [
            {"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None},
            {"id": "road-ew", "kind": "road", "poly": rect(0, y0, W, y1), "label": "East-west road"},
            {"id": "road-ns", "kind": "road", "poly": rect(x0, 0, x1, H), "label": "North-south road"},
        ]
        r.world["paths"] = [{"id": "lane-" + n.lower(), "pts": pts(LANES[n])} for n in LANES]
        r.world["zones"] = [{"id": ZONE, "poly": rect(*ZBOX), "label": "Zone 1"}]
        sl = []
        for n, lane in self.lanes.items():
            fx, fy, h = lane.path.at(lane.s_stop + L_FRONT)
            dx, dy = -math.sin(h), math.cos(h)          # across the lane
            sl.append({"zone": ZONE, "a": [round(fx - dx * 0.5, 2), round(fy - dy * 0.5, 2)],
                       "b": [round(fx + dx * 0.5, 2), round(fy + dy * 0.5, 2)]})
        r.world["stop_lines"] = sl
        r.world["nodes"] = [
            {"id": "C", "kind": "coordinator", "x": 14.2, "y": 5.6, "label": "COORD"},
            {"id": "A1", "kind": "anchor", "x": 9.4, "y": 5.4, "label": "A1"},
            {"id": "A2", "kind": "anchor", "x": 14.6, "y": 10.6, "label": "A2"},
            {"id": "A3", "kind": "anchor", "x": 9.4, "y": 10.6, "label": "A3"},
            {"id": "A4", "kind": "anchor", "x": 16.0, "y": 5.4, "label": "A4"},
        ]
        for c in self.cars:
            r.add_agent(c.aid, "car", c.label)
        r.add_zone_track(ZONE)
        r.add_node_track("C")
        for nid in ("A1", "A2", "A3", "A4"):
            r.add_node_track(nid)
        r.add_series("waiting", "Vehicles waiting at a stop line")
        r.add_series("stopped", "Vehicles stopped (no permission)")
        r.add_series("in_zone", "Vehicles in the zone")

    # ------------------------------------------------------------------ control
    def leader(self, car):
        best = None
        for o in self.cars:
            if o is car or o.done or o.lane is not car.lane or o.s <= car.s:
                continue
            if best is None or o.s < best.s:
                best = o
        return best

    def control(self, t):
        dt = DT_MS / 1000.0
        for car in self.cars:
            cl = car.clients[ZONE]
            lt = car.local(t)
            lane = car.lane
            if t < self.t0:   # pre-roll: vehicles not yet on the roads
                cl.tick(lt)
                self.flush_client(t, car, ZONE)
                continue
            if car.done:
                if t >= car.done_until and cl.run_enabled(lt) and all(
                        o.done or o.lane is not lane or o.s > GAP + 0.5 for o in self.cars):
                    car.done = False
                    car.s, car.v = 0.0, CRUISE
                    car.committed = car.exited = car.requested = False
                    car.place()
                cl.tick(lt)
                self.flush_client(t, car, ZONE)
                continue
            run = cl.run_enabled(lt)
            if car.was_running and not run:
                self.rec.event(t / 1000.0, "info", car.aid, "%s: no fresh heartbeat, run_enable lapsed: stops" % car.label)
            car.was_running = run
            leader = self.leader(car)
            if not car.committed and not car.requested and car.s >= lane.s_req and (leader is None or leader.committed):
                cl.request(lt)
                car.requested = True
            if car.committed and not car.exited:
                allowed = cl.may_move_in_zone(lt)
            else:
                allowed = run
            can_enter = (not car.committed) and cl.may_enter(lt)
            limit = None
            if not car.committed and not can_enter:
                limit = lane.s_stop
            if leader is not None:
                lim = leader.s - GAP
                limit = lim if limit is None else min(limit, lim)
            if not allowed:
                v = max(0.0, car.v - BRAKE_STOP * dt)
            else:
                vt = CRUISE
                if limit is not None:
                    vt = min(vt, math.sqrt(2 * BRAKE * max(0.0, limit - car.s)))
                v = min(vt, car.v + ACCEL * dt) if car.v < vt else max(vt, car.v - BRAKE_STOP * dt)
            s_new = car.s + v * dt
            if limit is not None and s_new > limit:
                s_new, v = max(car.s, limit), 0.0
            if not car.committed and car.s <= lane.s_stop < s_new:
                # crossing the stop line: only with pm_client_may_enter()
                valid = cl.lease_valid(lt)
                rem = cl.lease_remaining(lt)
                self.entries.append((t, car.aid, ZONE, valid, can_enter))
                if not (can_enter and valid):
                    self.violation(t, "%s crossed the stop line without permission" % car.label)
                cl.entered(lt)
                car.committed, car.commit_t = True, t
                self.rec.event(t / 1000.0, "info", car.aid, "%s crosses the stop line into Zone 1 (lease %s, %.1f s left)"
                               % (car.label, lease_str(cl.lease_id), rem / 1000.0))
            car.s, car.v = s_new, v
            if not car.committed and car.s > lane.s_stop + 1e-9:
                self.violation(t, "%s past the stop line without entering" % car.label)
            if car.committed and not car.exited and car.s >= lane.s_release:
                cl.exited(lt)
                car.exited = True
                car.crossings += 1
            if car.s >= lane.path.length - 1e-6:
                car.done = True
                car.done_until = t + self.rng.randrange(1000, 4001, 10)
            car.place()
            cl.tick(lt)
            ph = cl.phase
            if ph != car.last_phase and ph == CL_STOPPED_IN_ZONE:
                self.rec.event(t / 1000.0, "expire", car.aid, "%s: lease expired inside Zone 1: STOPPED_IN_ZONE, "
                               "asks for an evacuation lease" % car.label)
            car.last_phase = ph
            self.flush_client(t, car, ZONE)

    # ------------------------------------------------------------------ faults
    def faults(self, t):
        if t == self.t0:
            k = self.coord.k
            self.rec.event(t / 1000.0, "info", "C", "Zone 1 coordinator running since %.0f s before this trace: "
                           "epoch %d, restart grace over, zone %s" % (PREROLL_S, k.epoch, core.ZS_NAMES[k.state]))
        if self.unplug_t is None and t >= self.t0 + UNPLUG_AFTER_S * 1000:
            inside = [c for c in self.cars if c.committed and not c.exited and c.overlaps(ZBOX)
                      and t - c.commit_t >= 1500]
            if inside or t >= self.t0 + (UNPLUG_AFTER_S + 10) * 1000:
                self.coord.unplug()
                self.unplug_t = t
                who = (" with %s in the zone" % inside[0].label) if inside else ""
                self.rec.event(t / 1000.0, "fault", "C", "Coordinator unplugged%s; holder record %s, lease %s stay "
                               "in its store" % (who, self.label_of(self.coord.nvs_rec.holder)
                                                 if self.coord.nvs_rec.holder else "none",
                                                 lease_str(self.coord.nvs_rec.cur)))
        if self.unplug_t is not None and self.restart_t is None and t >= self.unplug_t + OUTAGE_S * 1000:
            self.restart_t = t
            self.rec.event(t / 1000.0, "recover", "C", "Coordinator powered again")
            self.coord.boot(t)

    # ------------------------------------------------------------------ frames
    def agent_state(self, car, t):
        if car.done:
            return A_DONE
        cl = car.clients[ZONE]
        lt = car.local(t)
        if cl.phase == CL_STOPPED_IN_ZONE:
            return A_STOPPED
        if car.v < 0.05 and not cl.run_enabled(lt):
            return A_STOPPED
        if car.overlaps(ZBOX):
            return A_IN_ZONE
        if not car.committed and car.v < 0.05:
            return A_WAITING
        return A_MOVING

    def record(self, t):
        agents, n_wait, n_stop, n_in = {}, 0, 0, 0
        for car in self.cars:
            st = self.agent_state(car, t)
            n_wait += st == A_WAITING
            n_stop += st == A_STOPPED
            n_in += car.overlaps(ZBOX)
            agents[car.aid] = (car.x, car.y, car.h, st)
        zones = {str(ZONE): self.zone_frame(ZONE, t)}
        nodes = {"C": self.node_frame(ZONE), "A1": 1, "A2": 1, "A3": 1, "A4": 1}
        self.rec.frame(t / 1000.0, agents, zones, nodes, {"waiting": n_wait, "stopped": n_stop, "in_zone": n_in})

    # ------------------------------------------------------------------ run
    def run(self):
        self.coord.boot(0)
        for c in self.cars:
            c.place()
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
        info = core.build_info()
        r.meta["core_rev"] = info.get("core_rev")
        unplug = (self.unplug_t - self.t0) / 1000.0 if self.unplug_t is not None else None
        r.assume("Kernels", "core/coord pm_zone, pm_coord and pm_client from the repository, built for the simulator "
                 "with PM_ZONE_MAX_MOBILES raised from %d to %d (registration table size only; the hardware build "
                 "registers at most %d mobiles per zone)" % (core.MAX_MOBILES_CORE, core.MAX_MOBILES,
                                                             core.MAX_MOBILES_CORE))
        r.assume("Protocol timing", "kernel defaults: heartbeat %d ms, run_enable lifetime %d ms, coordinator lost "
                 "after %d ms, lease %.0f s (renewed at half), enter-by %.0f s, entry needs %.0f s left, clearance "
                 "K = %d estimates over %d ms, restart grace %.0f s, retry %d ms" % (
                     tm.hb_ms, tm.t_ctl_ms, tm.t_cl_ms, tm.lease_ms / 1000, tm.t_enter_ms / 1000,
                     (tm.t_cross_max_ms + tm.entry_margin_ms) / 1000, tm.k_confirm, tm.t_persist_ms,
                     tm.t_grace_ms / 1000, tm.t_retry_ms))
        r.assume("Kernel calls", "every kernel ticked every %d ms; the holder record is stored before any coordinator "
                 "output is popped (persist before pop)" % DT_MS)
        r.assume("Radio", "vehicle to coordinator in one hop; %.0f-%.0f ms per hop, %.0f %% loss per hop, no "
                 "duplication or reordering beyond the delay spread" % (2, 6, 2))
        r.assume("UWB position", "one estimate per vehicle every 100 ms, always VALID, error Gaussian with sigma "
                 "%.2f m per axis and never beyond 2.45 sigma (assumption A1), 20 ms old when sent" % self.sigma_valid)
        r.assume("Clocks", "each node has a random offset and a rate error within +-100 ppm")
        r.assume("Vehicles", "1.0 m x 0.6 m, cruise %.1f m/s, accelerate %.1f m/s2, brake %.1f m/s2 to a stop line, "
                 "%.1f m/s2 when permission lapses (stopped within 0.3 s); kernel speed bound %.1f m/s"
                 % (CRUISE, ACCEL, BRAKE, BRAKE_STOP, V_MAX))
        r.assume("Zone", "the 2 m x 2 m crossing, inflated by 2.45 sigma + v_max x age + 0.10 m; stop lines 1.3 m "
                 "before it so a vehicle waiting there counts as outside")
        r.assume("Traffic", "the first vehicle in a lane requests 2.5 m before its stop line; vehicles leave at the far "
                 "edge and come back at the start 1-4 s later")
        r.assume("Fault", "coordinator unplugged at %s s, the first moment after %.0f s with a vehicle well inside "
                 "the zone, and powered again %.0f s later; its stored epoch and holder record survive" % (
                     "%.1f" % unplug if unplug is not None else "-", UNPLUG_AFTER_S, OUTAGE_S))
        r.assume("Display", "zone HELD covers the kernel states GRANTED, CLEARING and UNCERTAIN; NO_COORDINATOR "
                 "covers coordinator down and BOOT_GRACE; the kernel states are in the event log")
        r.claim = ("Shows what the real zone kernels do when a crossing's coordinator is unplugged and restarted; "
                   "not a capacity or timing prediction.")
        st = self.stats
        r.stat("Zone grants", st["grant_new"])
        r.stat("Lease renewals", st["grant_renew"])
        r.stat("Evacuation grants", st["grant_evac"])
        r.stat("Crossings completed", sum(c.crossings for c in self.cars))
        r.stat("Stop-line crossings without a valid lease", sum(1 for e in self.entries if not (e[3] and e[4])))
        r.stat("Most vehicles in the zone at once", self.max_in_zone[ZONE])
        r.stat("Coordinator lease expiries (zone kept reserved)", st["expired"])
        r.stat("Coordinator outage", "%.1f s" % OUTAGE_S)
        r.stat("Radio frames lost (model, 2 % per hop)", self.radio.lost)
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return Crossroads(seed, duration_s).run()
