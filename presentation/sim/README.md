# ProxiMesh scenario simulator

**Every trace here is SIMULATED or ILLUSTRATIVE. Nothing in this folder is a measurement.**

- **SIMULATED**: the real zone coordination kernels from `core/coord` (`pm_zone`, `pm_coord`, `pm_client`) run
  unchanged in their logic, called through ctypes, inside a model world (motion, radio, UWB estimates, clocks).
  Every grant, wait, renewal, expiry and clearance in these traces is a kernel decision.
- **ILLUSTRATIVE**: a simple Python model of an idea. No ProxiMesh code runs.

The simulator is seeded, discrete-time and stdlib-only Python 3.10+ (plus ctypes and a C compiler for the
kernels). It writes traces in the format of [SCHEMA.md](SCHEMA.md) for the viewer in `../sim-view`.

## Run

From `presentation/sim`:

```
python -m proximesh_sim build                 # compile core/coord into build/ (gcc; also done on first run)
python -m proximesh_sim list
python -m proximesh_sim run all               # or one scenario id; --seed N (default 1); about 2.5 min, the two large SIMULATED ones about 1 min each
python -m unittest discover -s tests
```

`run` writes `../sim-view/data/<scenario>.js` and `../sim-view/data/index.js` (the tab order and labels) for the viewer, and
`out/<scenario>.json` (git-ignored). The same seed gives byte-identical output. The generated `.js` traces are
committed, so the deck works without running the simulator.

`build` copies the kernel sources into `build/src`, compiles them with `csrc/pmsim_abi.c` (structure sizes and
read-only views of kernel state for the monitors) into `build/pmsim_core.dll` (`.so`, `.dylib` elsewhere), and
records the git short SHA of the last commit touching the kernel sources; each SIMULATED trace carries it as
`core_rev`. `proximesh_sim/core.py` mirrors the C structures and refuses to load a library whose structure sizes
differ. The library is rebuilt when a kernel source is newer than it. Set `CC` or `--cc` for another compiler.

### The one build change

`pm_zone.h` sizes the registration table for 4 mobiles per zone (the car and the UGV of the demonstration). The
crossroads registers 8 vehicles and each warehouse aisle 10 robots; the large scenarios register up to 14 per zone
(`crossroads-city` caps a zone at 14 vehicles and registers only the vehicles whose route crosses it; `warehouse-large`
registers each robot with the 4 aisles of its pick list, 12 to 14 robots per aisle). The simulator's copy therefore raises
`PM_ZONE_MAX_MOBILES` from 4 to 14, the smallest table that fits every seed of the large scenarios (registering every
vehicle with every zone would have needed 40). Nothing else changes. The kernel's own tests (`core/coord/tests/test_coord.c`
and the seeded explorer `explore.c`) also passed when built against the patched copy (table of 14): 6355 checks, 0 failures,
and no invariant violated in the explorer. The hardware build still registers at most 4 mobiles per zone; the traces say so in their assumptions.

## Scenarios

| Id | Label | What it shows (seed 1) |
|---|---|---|
| `crossroads` | SIMULATED | 8 vehicles on two crossing roads, one zone at the crossing, one coordinator. The coordinator is unplugged at the first moment after 40 s with a vehicle well inside the zone (41.3 s, V4 holding lease 35:8). Every vehicle stops within about 0.5 s as its `run_enable` lapses; V4 stops inside the zone and its lease expires there (STOPPED_IN_ZONE, 47.6 s). No grant is made while the coordinator is down. It is powered again 15 s later: epoch 36, the persisted holder record (V4, 35:8), BOOT_GRACE for 9 s with heartbeats (vehicles roll up to their stop lines) but WAIT BOOT_GRACE to every request. At the end of the grace the zone goes UNCERTAIN (V4 not confirmed outside), V4's RENEW matches the record and gets an evacuation lease (36:1, 65.4 s), it leaves, releases, the zone is confirmed clear and normal grants resume. No vehicle ever crosses a stop line without a valid lease; never two vehicles in the zone. |
| `warehouse` | SIMULATED | 10 robots, 4 single-lane aisles, each aisle a zone with its own coordinator. At 30 s R8 fails inside Aisle 2 holding lease 16:2: drive and controller stop, so it sends no RENEW or RELEASE, but its position estimates keep arriving. At 34.4 s the coordinator's lease runs out: Aisle 2 goes GRANTED to UNCERTAIN with an ALERT STUCK_IN_ZONE, and stays reserved (lease expiry never frees a zone, rule S8). Robots whose heartbeat shows Aisle 2 UNCERTAIN skip to another aisle; Aisles 1, 3 and 4 keep granting. At 92 s an operator pushes R8 out; once it is in the corridor the logged operator CLEAR frees Aisle 2 (105.0 s). |
| `crossroads-city` | SIMULATED | 40 vehicles on a 3 x 3 grid of intersections, each a 2 m x 2 m zone with its own coordinator (Z1 to Z9), on seeded routes of 2 to 4 zones with turns inside the zones; a zone registers only the vehicles whose route crosses it (11 to 13 of the 40). A vehicle moves while the heartbeat of the zone it is in, or of the next zone on its route, is fresh. At 41.3 s the centre coordinator (Z5) is unplugged with V18 holding lease 10:5 inside it: V18 stops in the zone and its lease expires there (STOPPED_IN_ZONE, 47.6 s), every vehicle heading for Z5 stops as its `run_enable` lapses, and the other eight zones keep granting (19 grants while Z5 is down). Two vehicles that had just left Z2 and Z6 for Z5 stop at the edge of those zones, which go UNCERTAIN with an ALERT STUCK_IN_ZONE (49.9 s and 55.5 s) until they can move again. Z5 is powered again at 56.3 s (epoch 11, persisted holder V18, BOOT_GRACE for 9 s) and gives V18 an evacuation lease (11:1, 65.4 s) once the zone is UNCERTAIN; normal grants resume. 186 grants, 183 crossings; no vehicle crosses a stop line without a valid lease and never two vehicles are in a zone. |
| `warehouse-large` | SIMULATED | 40 robots, 12 single-lane aisles in two bands of six (A1 to A6 above, A7 to A12 below) joined by a cross-aisle that also holds the operators' service lane and two repair bays, one coordinator per aisle; each robot registers with the 4 aisles of its pick list. R1 fails in A4 at 30.0 s holding lease 40:2 and R27 in A9 at 55.0 s holding lease 19:2: drive and controller stop, so no RENEW or RELEASE, while their positions keep arriving. Each lease runs out (36.7 s and 60.2 s), the aisle goes GRANTED to UNCERTAIN with an ALERT STUCK_IN_ZONE and stays reserved (rule S8). Robots whose heartbeat shows the aisle UNCERTAIN, or that find another robot already waiting there, skip to the next aisle of their list or the bypass (24 skips); the other ten aisles keep granting (77 grants, 70 picks). Operators push the robots out and the logged operator CLEAR frees A4 at 97.1 s and A9 at 117.2 s. No stop-line crossing without a valid lease; at most one robot in an aisle. |
| `mesh-failure` | ILLUSTRATIVE | 20 fixed nodes send telemetry over several hops to a bridge. Relay R2 fails at 30 s and the busiest remaining relay (R1) at 55 s. Packets routed through a dead relay are lost until its neighbours miss 3 HELLOs, then routes are recomputed: the 5 s delivery ratio dips (to about 0.7) and recovers, and the mean hop count of delivered packets grows from about 3.1 to about 4. |
| `mesh-failure-large` | ILLUSTRATIVE | 122 fixed nodes (1 bridge, 29 relays, 92 sensors) on a 96 m x 54 m floor of two halls joined by one waist relay, each sending telemetry every 4 s to the bridge in the south-west corner over up to 15 hops (mean 8.3). Relays R11, R19 and R3 fail at 25, 45 and 62 s; packets through a dead relay are lost until its neighbours miss 3 HELLOs and routes are recomputed, so the 5 s delivery ratio dips (to 0.85, 0.85 and 0.92) and recovers. The waist relay fails at 80 s: the 59 nodes of the far hall have no route (partition noticed at 83.8 s), the delivery ratio falls to about 0.47 and the mean hop count of what is delivered from 8.3 to about 4.8. The waist relay powers up at 108 s; its neighbours hear it within 1 s (108.8 s), the partition heals, and the ratio and hop count return to about 1.0 and 8.3. 87.6 % of all packets delivered. |
| `emergency` | ILLUSTRATIVE | A gas sensor detects a leak at 20 s; the alert floods hop by hop (every node rebroadcasts once after a 150-350 ms backoff, chosen so the flood is visible). The forklift brakes short of the keep-out margin, robot R1 detours, the worker walks to the assembly point, a robot 15 m away carries on. |
| `emergency-large` | ILLUSTRATIVE | An 80-node factory floor (64 m x 40 m, jittered 10 x 8 grid with a bridge and two hazard sensors) with 8 forklifts on the main aisles, 10 robots on cross lanes and loops and 12 workers. A gas sensor detects a leak at 20 s and a smoke sensor a fire at 23 s; each alert floods the mesh hop by hop (150-350 ms backoff per node, chosen so the flood is visible): all 80 nodes have both within 2.0 s and 1.6 s, 9 hops at most. Agents act on the first alert of each hazard they hear, 0.6-1.4 s later: forklifts whose path meets a keep-out margin brake short of it (3), robots detour around it (7), the 2 vehicles already inside drive out and stop, and all 12 workers walk to the nearer assembly point (all there by the end). Two workers stand inside the gas leak's margin when it is detected; 15 s later nothing is inside a keep-out margin. |
| `proximity-share` | ILLUSTRATIVE | The v0.4 prototype's rule (`firmware/ProxiMesh`): a file moves only on a UWB range younger than 1.6 s and at most 2.00 m, checked before every 220-byte chunk. Refused at 4 m, delivered at 1.2 m, refused at 1.3 m on a stale range (blocked radio), aborted when the receiver walks past 2 m (partial file deleted), delivered again once ranges resume. |
| `proximity-share-large` | ILLUSTRATIVE | 30 handhelds in a 30 m x 18 m hall with five pillars, 32 scripted share attempts between pairs that walk to a spot and face each other, under the same rule (UWB range younger than 1.6 s and at most 2.00 m, checked before every 220-byte chunk), with up to 7 transfers at once. Seed 1: 17 delivered (720 KiB), 3 refused out of range (2.14, 2.61 and 3.51 m), 6 refused on a stale range (the receiver's UWB is blocked for 7 s, so its last range is older than 1.6 s), 6 aborted (a reading above 2.00 m, 2.01 to 2.59 m, arrives mid-transfer from a receiver walking away or standing near the limit, and the receiver deletes the partial file). The simulator records the range and age behind every chunk that was sent and the tests check them. |

## Measured vs assumed

Nothing is measured. What is real in the SIMULATED scenarios is the kernel logic and its default timing
(`pm_zone_timing_default`: heartbeat 150 ms, `run_enable` 500 ms, coordinator lost 600 ms, lease 8 s renewed at
half, enter-by 3 s, entry needs 5 s left, clearance K = 3 estimates over 300 ms, restart grace 9 s, retry
500 ms). Everything around the kernels is assumed and listed in each trace's `assumptions`, among them:

- radio: one hop to the coordinator, 2-6 ms per hop, 2 % independent loss per hop, no duplication;
- UWB: one estimate per vehicle every 100 ms, always VALID, Gaussian error with sigma 0.10 m per axis, never
  beyond 2.45 sigma (integrity assumption A1), 20 ms old when sent;
- clocks: random offsets and a rate error within +-100 ppm per node;
- vehicles 1.0 m x 0.6 m at 1.2 m/s, robots 0.6 m x 0.5 m at 1.0 m/s, scaled up from the demonstration car so
  the picture reads; braking 4 m/s2 when permission lapses (stationary within 0.3 s);
- traffic, aisle choice, the failure, the outage and the operator's timing are scripted (and stated).

The ILLUSTRATIVE scenarios state their own model quantities; their timings are chosen to be watchable.

## Caveats

- `run_enable` is the vehicles' only motion permission (IF-COORDINATION 4.9), so when the crossroads coordinator
  goes quiet every vehicle stops, not only the ones near the zone.
- Warehouse failure mode: the failed robot's estimates keep arriving. If the robot lost power entirely its
  estimate would go stale, and every aisle registering it would then treat it as possibly inside. With seed 1 the
  kernels then made no grant and no renewal in any of the four aisles after the failure; two more robots were
  stranded inside Aisles 3 and 4 when their leases ran out, and the operator CLEAR of the failed aisle did not
  restore grants because the stale robot still blocked them. Run it with
  `python -c "from proximesh_sim.scenarios import warehouse as w; print(w.run(1, power_loss=True).trace()['metrics']['summary'])"`.
- The kernels in the hardware build register at most 4 mobiles per zone (see above).
- Kernel limits met by the large scenarios: the registration table (4, raised to 14 for the simulator); the status message's
  input-health list holds 8 entries (`PM_STATUS_MAX_HEALTH`) while `health_n` is set to the number of registered mobiles, so
  with more than 8 mobiles it counts entries that are not there (nothing in the simulator reads it, and no wire frame is
  built; a wire encoder for such a zone would have to clamp it); the queue in a heartbeat holds 4 (`PM_STATUS_MAX_QUEUE`), so a
  fifth waiting vehicle is answered with WAIT but is not listed; and there are 8 T_req slots, which a zone granting at most
  one lease every few seconds does not exhaust. No outbox overflow occurred.
- In the large SIMULATED scenarios the event log omits routine renewals, accepted releases, the FREE/GRANTED/CLEARING cycle
  of a normal crossing and repeated REQUEST/WAIT retries (they are counted in the summary), and a heartbeat is drawn only to a
  vehicle waiting for that zone, to keep the traces under 1.5 MB and the picture legible.
- Corridor traffic in `warehouse-large` has right of way over a robot merging from an aisle; without it two robots at an
  aisle exit blocked each other. Headings and footprints are as in the other scenarios.
- `crossroads-city`: radio coverage is one hop everywhere, and the vehicles' permission comes from the heartbeat of the zone they
  are in or head for, so an outage strands the vehicles that were about to enter that zone wherever they are, including just
  outside the previous one (see the two STUCK_IN_ZONE alerts above).
- Zone colours in the viewer: HELD covers the kernel states GRANTED, CLEARING and UNCERTAIN; NO_COORDINATOR covers
  coordinator down and BOOT_GRACE. The exact kernel states are in the event log.
- Only one heartbeat in seven (about one a second) is listed in `messages`; all of them reach the kernels. Position
  estimates are not listed.
- In the crossroads, vehicles leave at the far edge, wait off the map for 1-4 s (state DONE) and reappear at the
  start of their lane; the position jumps between the two off-map points in one frame.
- Headings are axis-aligned and footprints are boxes; corridors are not a collision model beyond keeping a gap
  to the vehicle ahead.
