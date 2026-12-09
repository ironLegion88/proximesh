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
python -m proximesh_sim run all               # or one scenario id; --seed N (default 1)
python -m unittest discover -s tests
```

`run` writes `../sim-view/data/<scenario>.js` and `../sim-view/data/index.js` for the viewer, and
`out/<scenario>.json` (git-ignored). The same seed gives byte-identical output. The generated `.js` traces are
committed, so the deck works without running the simulator.

`build` copies the kernel sources into `build/src`, compiles them with `csrc/pmsim_abi.c` (structure sizes and
read-only views of kernel state for the monitors) into `build/pmsim_core.dll` (`.so`, `.dylib` elsewhere), and
records the git short SHA of the last commit touching the kernel sources; each SIMULATED trace carries it as
`core_rev`. `proximesh_sim/core.py` mirrors the C structures and refuses to load a library whose structure sizes
differ. The library is rebuilt when a kernel source is newer than it. Set `CC` or `--cc` for another compiler.

### The one build change

`pm_zone.h` sizes the registration table for 4 mobiles per zone (the car and the UGV of the demonstration). The
crossroads registers 8 vehicles and each warehouse aisle 10 robots, so the simulator's copy raises
`PM_ZONE_MAX_MOBILES` from 4 to 12. Nothing else changes. The kernel's own tests (`core/coord/tests/test_coord.c`
and the seeded explorer `explore.c`) also passed when built against the patched copy while this was written. The
hardware build still registers at most 4 mobiles per zone; the traces say so in their assumptions.

## Scenarios

| Id | Label | What it shows (seed 1) |
|---|---|---|
| `crossroads` | SIMULATED | 8 vehicles on two crossing roads, one zone at the crossing, one coordinator. The coordinator is unplugged at the first moment after 40 s with a vehicle well inside the zone (41.3 s, V4 holding lease 35:8). Every vehicle stops within about 0.5 s as its `run_enable` lapses; V4 stops inside the zone and its lease expires there (STOPPED_IN_ZONE, 47.6 s). No grant is made while the coordinator is down. It is powered again 15 s later: epoch 36, the persisted holder record (V4, 35:8), BOOT_GRACE for 9 s with heartbeats (vehicles roll up to their stop lines) but WAIT BOOT_GRACE to every request. At the end of the grace the zone goes UNCERTAIN (V4 not confirmed outside), V4's RENEW matches the record and gets an evacuation lease (36:1, 65.4 s), it leaves, releases, the zone is confirmed clear and normal grants resume. No vehicle ever crosses a stop line without a valid lease; never two vehicles in the zone. |
| `warehouse` | SIMULATED | 10 robots, 4 single-lane aisles, each aisle a zone with its own coordinator. At 30 s R8 fails inside Aisle 2 holding lease 16:2: drive and controller stop, so it sends no RENEW or RELEASE, but its position estimates keep arriving. At 34.4 s the coordinator's lease runs out: Aisle 2 goes GRANTED to UNCERTAIN with an ALERT STUCK_IN_ZONE, and stays reserved (lease expiry never frees a zone, rule S8). Robots whose heartbeat shows Aisle 2 UNCERTAIN skip to another aisle; Aisles 1, 3 and 4 keep granting. At 92 s an operator pushes R8 out; once it is in the corridor the logged operator CLEAR frees Aisle 2 (105.0 s). |
| `mesh-failure` | ILLUSTRATIVE | 20 fixed nodes send telemetry over several hops to a bridge. Relay R2 fails at 30 s and the busiest remaining relay (R1) at 55 s. Packets routed through a dead relay are lost until its neighbours miss 3 HELLOs, then routes are recomputed: the 5 s delivery ratio dips (to about 0.7) and recovers, and the mean hop count of delivered packets grows from about 3.1 to about 4. |
| `emergency` | ILLUSTRATIVE | A gas sensor detects a leak at 20 s; the alert floods hop by hop (every node rebroadcasts once after a 150-350 ms backoff, chosen so the flood is visible). The forklift brakes short of the keep-out margin, robot R1 detours, the worker walks to the assembly point, a robot 15 m away carries on. |
| `proximity-share` | ILLUSTRATIVE | The v0.4 prototype's rule (`firmware/ProxiMesh`): a file moves only on a UWB range younger than 1.6 s and at most 2.00 m, checked before every 220-byte chunk. Refused at 4 m, delivered at 1.2 m, refused at 1.3 m on a stale range (blocked radio), aborted when the receiver walks past 2 m (partial file deleted), delivered again once ranges resume. |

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
- Zone colours in the viewer: HELD covers the kernel states GRANTED, CLEARING and UNCERTAIN; NO_COORDINATOR covers
  coordinator down and BOOT_GRACE. The exact kernel states are in the event log.
- Only one heartbeat in seven (about one a second) is listed in `messages`; all of them reach the kernels. Position
  estimates are not listed.
- In the crossroads, vehicles leave at the far edge, wait off the map for 1-4 s (state DONE) and reappear at the
  start of their lane; the position jumps between the two off-map points in one frame.
- Headings are axis-aligned and footprints are boxes; corridors are not a collision model beyond keeping a gap
  to the vehicle ahead.
