"""Crossroads city (SIMULATED): a 3 x 3 grid of intersections, each a zone with its own coordinator, and
about 40 vehicles on routes that cross two to four of them. One coordinator is unplugged and restarted.

The real pm_coord and pm_client kernels decide every grant, wait, renewal and evacuation. Each zone
registers only the vehicles whose routes cross it, which bounds PM_ZONE_MAX_MOBILES. A vehicle moves only
while the heartbeat of the zone it is in, or the next zone on its route, is fresh (run_enable).
"""
from __future__ import annotations

import math

from .. import core
from ..coordsim import (ScaledCoordWorld, Mobile, Path, DT_MS, FRAME_MS, mm, lease_str)
from ..core import CL_STOPPED_IN_ZONE, CL_IDLE, MOB_PLANAR
from ..trace import (SparseRecorder, rect, pts, A_MOVING, A_WAITING, A_IN_ZONE, A_STOPPED, A_DONE)

NAME = "crossroads-city"
TITLE = "Crossroads city"
DURATION_S = 120.0
PREROLL_S = 10.0       # coordinators boot this long before the trace starts, so their grace is over
UNPLUG_ZONE = 5       # the centre intersection
UNPLUG_AFTER_S = 40.0
OUTAGE_S = 15.0
N_VEHICLES = 40
ZONE_CAP = 14          # most vehicles registered with one zone: the simulator's PM_ZONE_MAX_MOBILES
ROUTE_LENGTHS = [2] * 16 + [3] * 18 + [4] * 6   # zones per route, shuffled by the seed
REG = 1
CX = [9.0, 25.0, 41.0]
CY = [7.0, 17.0, 27.0]
W, H = 50.0, 34.0
HALF = 1.0             # zone half side
L_FRONT = L_REAR = 0.5
HALF_W = 0.3
CRUISE, V_MAX, ACCEL, BRAKE, BRAKE_STOP = 1.2, 1.5, 1.0, 1.5, 4.0
GAP = 1.6              # antenna to antenna when queued
STOP_DIST = 1.8        # antenna stop point before the zone edge
REQ_DIST = 2.5         # request this far before the stop point
SPAWN_CLEAR = 3.0
DIRS = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}
LEFT = {"E": "N", "N": "W", "W": "S", "S": "E"}
RIGHT = {v: k for k, v in LEFT.items()}


def zid(r, c):
    return 3 * r + c + 1


def zbox(r, c):
    return CX[c] - HALF, CY[r] - HALF, CX[c] + HALF, CY[r] + HALF


def lane_line(d, r, c):
    """The lane's fixed coordinate for direction d at zone (r, c): ('y', value) or ('x', value)."""
    if d == "E":
        return "y", CY[r] + 0.5
    if d == "W":
        return "y", CY[r] - 0.5
    if d == "S":
        return "x", CX[c] - 0.5
    return "x", CX[c] + 0.5


def edge_point(d, r, c):
    """Where a vehicle that leaves zone (r, c) in direction d meets the map edge, in its lane."""
    ax, v = lane_line(d, r, c)
    if ax == "y":
        return (W + 1.5 if d == "E" else -1.5), v
    return v, (H + 1.5 if d == "S" else -1.5)


def build_route(rng):
    """A random route: start at a map edge, cross zones in order, possibly turning inside zones.
    Returns (waypoints, [(r, c), ...] in crossing order) or None."""
    d = rng.choice("EWSN")
    r, c = {"E": (rng.randrange(3), 0), "W": (rng.randrange(3), 2), "S": (0, rng.randrange(3)),
            "N": (2, rng.randrange(3))}[d]
    ax, v = lane_line(d, r, c)
    start = {"E": (-1.5, v), "W": (W + 1.5, v), "S": (v, -1.5), "N": (v, H + 1.5)}[d]
    way, seq = [start], []
    while True:
        seq.append((r, c))
        nd = d
        if rng.random() < 0.35:
            nd = rng.choice([LEFT[d], RIGHT[d]])
        if nd != d:
            a0, v0 = lane_line(d, r, c)
            a1, v1 = lane_line(nd, r, c)
            way.append((v1, v0) if a1 == "x" else (v0, v1))     # corner inside the zone
            d = nd
        dx, dy = DIRS[d]
        r, c = r + dy, c + dx
        if not (0 <= r < 3 and 0 <= c < 3):
            way.append(edge_point(d, r - dy, c - dx))
            break
        if (r, c) in seq:
            return None
    return way, seq


class Crossing:
    """One zone on a vehicle's route: arc lengths of the stop point, the zone entry, exit and release."""

    def __init__(self, zone, s_in, s_out):
        self.zone = zone
        self.s_in, self.s_out = s_in, s_out
        self.s_stop = s_in - STOP_DIST
        self.s_req = self.s_stop - REQ_DIST
        self.s_release = s_out + L_REAR
        self.committed = self.exited = self.requested = False


def find_crossings(path, seq):
    out = []
    for r, c in seq:
        x0, y0, x1, y1 = zbox(r, c)
        s_in = s_out = None
        s = 0.0
        while s <= path.length:
            x, y, _ = path.at(s)
            if x0 <= x <= x1 and y0 <= y <= y1:
                if s_in is None:
                    s_in = s
                s_out = s
            elif s_in is not None:
                break
            s += 0.02
        out.append(Crossing(zid(r, c), round(s_in, 3), round(s_out, 3)))
    return out


class Route:
    def __init__(self, idx, way, seq):
        self.idx = idx
        self.way, self.seq = way, seq
        self.path = Path(way)
        self.cross = find_crossings(self.path, seq)


class Car(Mobile):
    def __init__(self, world, idx, route):
        super().__init__(world, "v%d" % idx, idx, "V%d" % idx, L_FRONT, L_REAR, HALF_W)
        self.route = route
        self.s = 0.0
        self.v = CRUISE
        self.k = 0                       # index of the crossing in progress or next
        self.cross = []
        self.done = False
        self.done_until = 0
        self.commit_t = None
        self.last_phase = {}
        self.crossings = 0
        self.restart(0.0)

    def restart(self, s):
        self.cross = [Crossing(c.zone, c.s_in, c.s_out) for c in self.route.cross]
        self.s, self.k = s, 0
        for i, c in enumerate(self.cross):          # crossings already behind a vehicle placed mid-route
            if s > c.s_release:
                c.committed = c.exited = c.requested = True
                self.k = i + 1
        self.place()

    def place(self):
        self.x, self.y, self.h = self.route.path.at(self.s)

    @property
    def cur(self):
        return self.cross[self.k] if self.k < len(self.cross) else None

    def perm_zone(self):
        return self.cross[min(self.k, len(self.cross) - 1)].zone


def timing():
    return core.default_timing()


def geometry(zone, ids):
    r, c = divmod(zone - 1, 3)
    g = core.Geom()
    g.zone_id, g.reg_version = zone, REG
    g.x_min_mm, g.y_min_mm, g.x_max_mm, g.y_max_mm = (mm(v) for v in zbox(r, c))
    g.k_x100, g.margin_mm = 245, 100
    g.n_mobiles = len(ids)
    for i, nid in enumerate(ids):
        g.mobile[i] = core.MobileCfg(nid, MOB_PLANAR, mm(L_FRONT), mm(L_REAR), mm(HALF_W), mm(V_MAX), 100, 200)
    return g


class CrossroadsCity(ScaledCoordWorld):
    def __init__(self, seed, duration_s=DURATION_S):
        rec = SparseRecorder(NAME, TITLE, "%d vehicles on a 3 x 3 grid of intersections, one coordinator per intersection, "
                       "the centre one unplugged after %d s" % (N_VEHICLES, UNPLUG_AFTER_S),
                       "SIMULATED", core.CORE_UNITS, seed, duration_s, None)
        super().__init__(seed, rec)
        rec.offset_s = PREROLL_S
        self.t0 = int(PREROLL_S * 1000)
        self.duration_ms = int(duration_s * 1000) + self.t0
        self.timing = timing()
        self.zone_ids = [zid(r, c) for r in range(3) for c in range(3)]
        count = {z: 0 for z in self.zone_ids}
        self.routes, self.cars = [], []
        lens = ROUTE_LENGTHS[:N_VEHICLES]
        self.rng.shuffle(lens)
        for want in lens:
            # of 400 random routes with the wanted number of zones that fit under the cap, take the one through
            # the least loaded zones
            best = None
            for _ in range(400):
                built = build_route(self.rng)
                if built is None or len(built[1]) != want:
                    continue
                load = [count[zid(r, c)] for r, c in built[1]]
                if max(load) >= ZONE_CAP:
                    continue
                key = (max(load), sum(load))
                if best is None or key < best[0]:
                    best = (key, built)
            if best is None:
                raise RuntimeError("no route of %d zones fits under %d vehicles per zone" % (want, ZONE_CAP))
            way, seq = best[1]
            for r, c in seq:
                count[zid(r, c)] += 1
            route = Route(len(self.routes) + 1, way, seq)
            self.routes.append(route)
            self.cars.append(self.add_mobile(Car(self, len(self.cars) + 1, route)))
        self.registered = count
        self._spread()
        for z in self.zone_ids:
            ids = [c.node for c in self.cars if any(x.zone == z for x in c.route.cross)]
            geom = geometry(z, ids)
            rc = core.config_check(self.timing, geom)
            if rc != 0:
                raise RuntimeError("zone %d configuration rejected by pm_zone_config_check: %d" % (z, rc))
            self.add_coord("C%d" % z, z, "Z%d" % z, self.timing, geom, epoch0=self.rng.randrange(1, 40))
        for c in self.cars:
            for x in c.route.cross:
                cfg = core.ClientCfg(c.node, x.zone, 0, 0, 2000, 4000)
                c.clients[x.zone] = core.ClientKernel(self.timing, cfg, self.rng.getrandbits(32) | 1, c.local(0))
        self.unplug_t = None
        self.restart_t = None
        self.completed = 0
        self.fault_zone = UNPLUG_ZONE
        self.fault_hit = []
        self._world()

    def _spread(self):
        """Place every vehicle on its route, clear of zones (stop point to exit) and of the others."""
        placed = []
        for car in self.cars:
            rt = car.route
            for _ in range(500):
                s = self.rng.uniform(0.0, rt.path.length - 1.0)
                if any(c.s_stop - 0.6 <= s <= c.s_release + 1.0 for c in rt.cross):
                    continue
                x, y, _ = rt.path.at(s)
                if any(math.hypot(x - px, y - py) < GAP + 0.6 for px, py in placed):
                    continue
                break
            car.restart(s)
            placed.append((car.x, car.y))

    # ------------------------------------------------------------------ scene
    def _world(self):
        r = self.rec
        r.world.update({"w": W, "h": H})
        areas = [{"id": "floor", "kind": "floor", "poly": rect(0, 0, W, H), "label": None}]
        for i in range(3):
            areas.append({"id": "road-ew-%d" % (i + 1), "kind": "road", "poly": rect(0, CY[i] - HALF, W, CY[i] + HALF),
                          "label": None})
            areas.append({"id": "road-ns-%d" % (i + 1), "kind": "road", "poly": rect(CX[i] - HALF, 0, CX[i] + HALF, H),
                          "label": None})
        r.world["areas"] = areas
        r.world["paths"] = []
        r.world["zones"] = [{"id": zid(i, j), "poly": rect(*zbox(i, j)), "label": "Z%d" % zid(i, j)}
                            for i in range(3) for j in range(3)]
        sl = []
        seen = set()
        for rt in self.routes:
            for cr in rt.cross:
                fx, fy, h = rt.path.at(cr.s_stop + L_FRONT)
                key = (cr.zone, round(fx, 1), round(fy, 1))
                if key in seen:
                    continue
                seen.add(key)
                dx, dy = -math.sin(h), math.cos(h)
                sl.append({"zone": cr.zone, "a": [round(fx - dx * 0.5, 2), round(fy - dy * 0.5, 2)],
                           "b": [round(fx + dx * 0.5, 2), round(fy + dy * 0.5, 2)]})
        r.world["stop_lines"] = sl
        r.world["nodes"] = [{"id": "C%d" % zid(i, j), "kind": "coordinator", "x": CX[j] + 2.6, "y": CY[i] - 2.6,
                             "label": "C%d" % zid(i, j)} for i in range(3) for j in range(3)]
        for c in self.cars:
            r.add_agent(c.aid, "car", c.label)
        for z in self.zone_ids:
            r.add_zone_track(z)
            r.add_node_track("C%d" % z)
        r.add_series("waiting", "Vehicles waiting at a stop line")
        r.add_series("stopped", "Vehicles stopped (no permission)")
        r.add_series("in_zone", "Vehicles in a zone")
        r.add_series("taken", "Zones not FREE")

    def status_audience(self, zone, mob):
        """Heartbeats are drawn to the vehicle that is waiting at or crossing this zone, not to every registrant."""
        cur = mob.cur
        return cur is not None and cur.zone == zone and cur.requested and not cur.committed

    # ------------------------------------------------------------------ control
    def leader(self, car):
        """Nearest vehicle ahead in a narrow box along the heading: (along distance, vehicle) or (None, None)."""
        c, s = math.cos(car.h), math.sin(car.h)
        best, who = None, None
        for o in self.cars:
            if o is car or o.done:
                continue
            dx, dy = o.x - car.x, o.y - car.y
            along = dx * c + dy * s
            if 0.0 < along < 8.0 and abs(-dx * s + dy * c) < 0.45 and (best is None or along < best):
                best, who = along, o
        return best, who

    def control(self, t):
        dt = DT_MS / 1000.0
        for car in self.cars:
            lt = car.local(t)
            if t < self.t0:   # pre-roll: vehicles not yet on the roads
                self.tick_clients(t, car, lt)
                continue
            if car.done:
                if t >= car.done_until and self.spawn_clear(car):
                    car.done = False
                    car.v = CRUISE
                    car.restart(0.0)
                self.tick_clients(t, car, lt)
                continue
            route = car.route
            cr = car.cur
            perm = car.clients[car.perm_zone()]
            run = perm.run_enabled(lt)
            if car.was_running and not run:
                self.rec.event(t / 1000.0, "info", car.aid, "%s: no fresh heartbeat from Z%d, run_enable lapsed: stops"
                               % (car.label, car.perm_zone()))
            car.was_running = run
            gap, lead = self.leader(car)
            cl = car.clients[cr.zone] if cr else None
            if cr and not cr.committed and not cr.requested and car.s >= cr.s_req:
                lcr = lead.cur if lead is not None else None
                if lead is None or lcr is None or lcr.zone != cr.zone or lcr.committed:
                    cl.request(lt)
                    cr.requested = True
            if cr and cr.committed and not cr.exited:
                allowed = cl.may_move_in_zone(lt)
            else:
                allowed = run
            can_enter = bool(cr) and (not cr.committed) and cl.may_enter(lt)
            limit = None
            if cr and not cr.committed and not can_enter:
                limit = cr.s_stop
            if gap is not None:
                lim = car.s + gap - GAP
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
            if cr and not cr.committed and car.s <= cr.s_stop < s_new:
                # crossing the stop line: only with pm_client_may_enter()
                valid = cl.lease_valid(lt)
                self.entries.append((t, car.aid, cr.zone, valid, can_enter))
                if not (can_enter and valid):
                    self.violation(t, "%s crossed the stop line of Z%d without permission" % (car.label, cr.zone))
                cl.entered(lt)
                cr.committed, car.commit_t = True, t
            car.s, car.v = s_new, v
            if cr and not cr.committed and car.s > cr.s_stop + 1e-9:
                self.violation(t, "%s past the stop line of Z%d without entering" % (car.label, cr.zone))
            if cr and cr.committed and not cr.exited and car.s >= cr.s_release:
                cl.exited(lt)
                cr.exited = True
                car.k += 1
                car.crossings += 1
                self.completed += 1
            if car.s >= route.path.length - 1e-6:
                car.done = True
                car.done_until = t + self.rng.randrange(1000, 4001, 10)
            car.place()
            self.tick_clients(t, car, lt)
            for z, c in car.clients.items():
                ph = c.phase
                if ph != car.last_phase.get(z, CL_IDLE) and ph == CL_STOPPED_IN_ZONE:
                    self.rec.event(t / 1000.0, "expire", car.aid, "%s: lease expired inside Z%d: STOPPED_IN_ZONE, "
                                   "asks for an evacuation lease" % (car.label, z))
                car.last_phase[z] = ph

    def tick_clients(self, t, car, lt):
        for z, c in car.clients.items():
            c.tick(lt)
            self.flush_client(t, car, z)

    def spawn_clear(self, car):
        x, y, _ = car.route.path.at(0.0)
        return all(o is car or o.done or math.hypot(o.x - x, o.y - y) > SPAWN_CLEAR for o in self.cars)

    # ------------------------------------------------------------------ faults
    def faults(self, t):
        node = self.coords[self.fault_zone]
        if t == self.t0:
            self.rec.event(t / 1000.0, "info", "C1", "All nine coordinators running since %.0f s before this trace: "
                           "restart grace over" % PREROLL_S)
        if self.unplug_t is None and t >= self.t0 + UNPLUG_AFTER_S * 1000:
            box = self.zone_box(self.fault_zone)
            inside = [c for c in self.cars if c.cur and c.cur.zone == self.fault_zone and c.cur.committed
                      and not c.cur.exited and c.overlaps(box) and t - c.commit_t >= 1500]
            if inside or t >= self.t0 + (UNPLUG_AFTER_S + 10) * 1000:
                node.unplug()
                self.unplug_t = t
                who = (" with %s in the zone" % inside[0].label) if inside else ""
                rec = node.nvs_rec
                self.rec.event(t / 1000.0, "fault", node.nid, "Z%d coordinator unplugged%s; holder record %s, lease %s "
                               "stay in its store" % (self.fault_zone, who, self.label_of(rec.holder) if rec.holder
                                                      else "none", lease_str(rec.cur)))
        if self.unplug_t is not None and self.restart_t is None and t >= self.unplug_t + OUTAGE_S * 1000:
            self.restart_t = t
            self.rec.event(t / 1000.0, "recover", node.nid, "Z%d coordinator powered again" % self.fault_zone)
            node.boot(t)

    # ------------------------------------------------------------------ frames
    def agent_state(self, car, t):
        if car.done:
            return A_DONE
        lt = car.local(t)
        cr = car.cur
        if any(c.phase == CL_STOPPED_IN_ZONE for c in car.clients.values()):
            return A_STOPPED
        if car.v < 0.05 and not car.clients[car.perm_zone()].run_enabled(lt):
            return A_STOPPED
        if cr and cr.committed and not cr.exited:
            return A_IN_ZONE
        if cr and not cr.committed and car.v < 0.05 and car.s >= cr.s_req:
            return A_WAITING
        return A_MOVING

    def record(self, t):
        agents, n_wait, n_stop = {}, 0, 0
        for car in self.cars:
            st = self.agent_state(car, t)
            n_wait += st == A_WAITING
            n_stop += st == A_STOPPED
            agents[car.aid] = (car.x, car.y, car.h, st)
        zones = {str(z): self.zone_frame(z, t) for z in self.zone_ids}
        nodes = {"C%d" % z: self.node_frame(z) for z in self.zone_ids}
        n_in = sum(1 for c in self.cars if c.cur and c.cur.committed and not c.cur.exited)
        taken = sum(1 for z in self.zone_ids if zones[str(z)][0] != 0)
        self.rec.frame(t / 1000.0, agents, zones, nodes,
                       {"waiting": n_wait, "stopped": n_stop, "in_zone": n_in, "taken": taken})

    # ------------------------------------------------------------------ run
    def run(self):
        for node in self.coords.values():
            node.boot(0)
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
        most = max(self.registered.values())
        r.assume("Kernels", "core/coord pm_zone, pm_coord and pm_client from the repository, nine pm_coord (one per "
                 "intersection) and one pm_client per vehicle and zone on its route, built for the simulator with "
                 "PM_ZONE_MAX_MOBILES raised from %d to %d, the same build as the other scenarios; the hardware build "
                 "registers at most %d mobiles per zone" % (core.MAX_MOBILES_CORE, core.MAX_MOBILES,
                                                           core.MAX_MOBILES_CORE))
        r.assume("Registration", "each zone registers only the vehicles whose route crosses it: %d to %d of the %d vehicles "
                 "per zone. Route choice caps a zone at %d, which is the table size the simulator build was raised to "
                 "(the other scenarios needed 12); registering every vehicle with every zone would need %d. A vehicle "
                 "never enters a zone it is not registered with, because it has no route through it" % (
                     min(self.registered.values()), most, N_VEHICLES, ZONE_CAP, N_VEHICLES))
        r.assume("Protocol timing", "kernel defaults: heartbeat %d ms, run_enable lifetime %d ms, coordinator lost "
                 "after %d ms, lease %.0f s (renewed at half), enter-by %.0f s, entry needs %.0f s left, clearance "
                 "K = %d estimates over %d ms, restart grace %.0f s, retry %d ms" % (
                     tm.hb_ms, tm.t_ctl_ms, tm.t_cl_ms, tm.lease_ms / 1000, tm.t_enter_ms / 1000,
                     (tm.t_cross_max_ms + tm.entry_margin_ms) / 1000, tm.k_confirm, tm.t_persist_ms,
                     tm.t_grace_ms / 1000, tm.t_retry_ms))
        r.assume("Kernel calls", "every kernel ticked every %d ms; the holder record is stored before any coordinator "
                 "output is popped (persist before pop)" % DT_MS)
        r.assume("Radio", "every vehicle reaches every coordinator in one hop (city-wide coverage); %.0f-%.0f ms per "
                 "hop, %.0f %% loss per hop, no duplication" % (2, 6, 2))
        r.assume("UWB position", "one estimate per vehicle and registered zone every 100 ms, always VALID, error "
                 "Gaussian with sigma %.2f m per axis and never beyond 2.45 sigma (assumption A1), 20 ms old when sent"
                 % self.sigma_valid)
        r.assume("Clocks", "each node has a random offset and a rate error within +-100 ppm")
        r.assume("Vehicles", "1.0 m x 0.6 m, cruise %.1f m/s, accelerate %.1f m/s2, brake %.1f m/s2 to a stop line, "
                 "%.1f m/s2 when permission lapses; kernel speed bound %.1f m/s; a vehicle keeps %.1f m behind the "
                 "one ahead; right-hand traffic, turns are corners inside the zone" % (
                     CRUISE, ACCEL, BRAKE, BRAKE_STOP, V_MAX, GAP))
        r.assume("Motion permission", "a vehicle moves only while the heartbeat of the zone it is in, or of the next "
                 "zone on its route, is fresh (run_enable); between zones it keeps the heartbeat of the last zone")
        r.assume("Zones", "2 m x 2 m at each intersection, inflated by the kernel; stop points 1.8 m before the zone "
                 "edge; 16 m between intersections east-west and 10 m north-south")
        r.assume("Traffic", "%d vehicles on seeded random routes of 2 to 4 zones (16 of 2, 18 of 3, 6 of 4); a vehicle requests 2.5 m "
                 "before its stop point once the vehicle ahead has crossed; it leaves at the map edge and returns "
                 "1-4 s later at the start of its route" % N_VEHICLES)
        r.assume("Fault", "the Z%d (centre) coordinator is unplugged at %s s, the first moment after %.0f s with a "
                 "vehicle well inside it, and powered again %.0f s later; its stored epoch and holder record survive; "
                 "the other eight coordinators keep running" % (
                     self.fault_zone, "%.1f" % unplug if unplug is not None else "-", UNPLUG_AFTER_S, OUTAGE_S))
        r.assume("Display", "zone HELD covers the kernel states GRANTED, CLEARING and UNCERTAIN; NO_COORDINATOR "
                 "covers coordinator down and BOOT_GRACE; routine renewals, releases and stop-line crossings are not "
                 "listed in the event log, and heartbeats are drawn only to a vehicle waiting at or crossing a zone")
        r.claim = ("Shows the real zone kernels keeping nine intersections exclusive under traffic while one "
                   "coordinator is unplugged and restarted; not a capacity or timing prediction.")
        st = self.stats
        r.stat("Zone grants", st["grant_new"])
        r.stat("Crossings completed", self.completed)
        r.stat("Stop-line crossings without a valid lease", sum(1 for e in self.entries if not (e[3] and e[4])))
        r.stat("Most vehicles in one zone at once", max(self.max_in_zone.values()))
        r.stat("Evacuation grants", st["grant_evac"])
        r.stat("Lease renewals", st["grant_renew"])
        r.stat("Coordinator outage (Z%d)" % self.fault_zone, "%.1f s" % OUTAGE_S)
        r.stat("Radio frames lost (model, 2 % per hop)", self.radio.lost)
        return r.trace()


def run(seed=1, duration_s=DURATION_S):
    return CrossroadsCity(seed, duration_s).run()
