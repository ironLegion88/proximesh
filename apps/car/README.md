# apps/car: demonstration car controller

ESP-IDF firmware for the Glyph S3 that drives the small car along a fixed taped route. The car stops at the stop line of the shared zone unless it holds a lease for it. Motors are off by default and on every fault. Contracts: `docs/engineering/plan/interfaces/IF-COORDINATION.md` section 4.11 and 4.13, `IF-HARDWARE.md` section 4.2.

Status: bench firmware for G15 (wheels off the ground). Nothing here authorises motion on the floor (G16).

## Build

    idf.py -C apps/car set-target esp32s3 build
    idf.py -C apps/car -p <PORT> flash

Image: `apps/car/build/proximesh_car.bin`, with the mesh link to the coordinator. The stub link for bench tests without a coordinator (G15 run_enable expiry timing) is a separate build:

    idf.py -C apps/car -B <stub build dir> -DCAR_LINK_STUB=1 build

The no-wheels bench image runs the zone rehearsal on a bare Glyph S3 with no motor driver, motors or encoders. Its stall check is off, and it says so at boot and in `status`. Never fit it to the car:

    idf.py -C apps/car -B <no-wheels build dir> -DCAR_NO_WHEELS=1 build

Host tests for the logic (state machine, PI, run_enable timing, zone client glue):

    cmake -S apps/car/tests -B apps/car/tests/build
    cmake --build apps/car/tests/build
    ctest --test-dir apps/car/tests/build --output-on-failure

## Layout

| Path | Content |
|---|---|
| `logic/` | Pure C99: `car_sm` (state machine), `speed_pi`, `run_wd` (run_enable expiry arithmetic), `car_coord` (car side of the zone protocol over `core/coord` pm_client), `bu03_uart2` (stock BU03-Kit UART2 frame parser, twin of `host/uwb/bu03.py`). Host-tested. |
| `main/car_pins.h` | Every GPIO assignment. Change pins here only. |
| `main/car_config.h` | Tunables: encoder counts, wheel size, PI gains, timing, route and zone. Mechanical values are placeholders until VEH-01. |
| `main/motor.c` | TB6612FNG: LEDC PWM, direction pins, STBY. STBY is the first thing driven at boot. |
| `main/safety.c` | run_enable watchdog. An `esp_timer` ISR-dispatched callback drives STBY low at expiry, with no task involved. |
| `main/encoder.c` | PCNT quadrature (x4), glitch filter, overflow accumulation. |
| `main/nav.c` | Wheel speeds and route progress s from encoders, corrected by route positions (POSITION_EST) or fused with BU03 ranges by `core/loc` ROUTE_1D. |
| `main/uwb.c` | BU03 reader: UART1 RX on GPIO44, frames to `nav_on_range_mm`, counters and hex dump (see BU03 on the car). |
| `main/cal.c` | Lane reference calibration in place: log, fit (`core/loc`), NVS store (see Calibrating the lane reference). |
| `main/cli.c` | USB CLI (native USB, GPIO19/20) for bench mode and rehearsal. |
| `main/car_link.h` | Narrow interface to the coordinator client and mesh, see Coordinator link. |
| `main/car_link_mesh.c` | Default link: pm_net on ESP-NOW, mesh task, NVS node settings. |
| `main/car_link_stub.c` | Bench link driven from the CLI (`-DCAR_LINK_STUB=1`). |
| `../common/demo_registration.h` | Node IDs, zone and route lines shared with the coordinator. |

## Safety design

- STBY is configured as a driven-low output before any other pin. External 10 k pull-downs on STBY, PWM and IN pins cover reset and the bootloader.
- `drive_allowed` needs: armed, no fault, no STOP, `run_enable` valid on the local clock, route progress known. Otherwise STBY low and PWM zero.
- The arm state is not stored: after every reset the car stays stopped until the operator arms it (CLI `arm` or the ARM button held 100 ms).
- run_enable expiry on the local clock is `receipt + T_ctl - (wire age + u)`, never later than `receipt + T_ctl`. A timer fires at that instant from the timer ISR and drives STBY low; `safety_try_enable_drivers` re-checks validity under the same lock, so the control task cannot re-enable a car whose permission just expired.
- Stall (commanded speed, no encoder movement for 1 s) latches a fault that disables the drivers until `arm`.
- The task watchdog resets the chip if the control task hangs; a reset leaves STBY low.
- Brown-out detection is on; a brown-out reset leaves STBY low.

## State machine (IF-COORDINATION 4.11)

STOPPED, CRUISE, APPROACH, WAIT_AT_LINE, CROSSING, EXITED, STOPPED_IN_ZONE as in the diagram. Stop-line rule: enter only with a valid lease, `remaining >= T_cross_max + 1 s` and a fresh coordinator. Losing `run_enable` inside the zone gives STOPPED_IN_ZONE, and an evacuation lease for the same holder resumes the crossing. The car never continues on lease time alone. The zone is not requested a second time on the same pass; route progress before the request point starts a new pass.

## Pin table (IF-HARDWARE 4.2, PROPOSED; defined in `main/car_pins.h`)

| GPIO | Function | Notes |
|---|---|---|
| 13 | TB6612 PWMA (left) | 10 k pull-down |
| 14 | AIN1 | pull-down |
| 15 | AIN2 | pull-down |
| 16 | PWMB (right) | pull-down |
| 17 | BIN1 | pull-down |
| 18 | BIN2 | pull-down |
| 8 | STBY | 10 k pull-down, default off |
| 4, 5 | Encoder L A, B (PCNT) | 3.3 V encoder supply |
| 6, 7 | Encoder R A, B (PCNT) | |
| 2 | ARM button (active low, internal pull-up) | IF-HARDWARE lists "E-STOP_SENSE / ARM"; this firmware uses it as ARM only |
| 9 | Status LED (reserved, not driven) | |
| 1, 10 | VBAT and VMOTOR sense (reserved, not read) | ADC1 |
| 44 | BU03 UART2 TX in (UART1 RX, 115200 8N1) | U0RXD, free with the console on native USB; internal pull-up; read only with `uwb on` |
| 19, 20 | USB console and CLI | |

No strapping pins (0, 3, 45, 46) and no USB pins are used for the car I/O.

## Coordinator link

The car joins the ESP-NOW mesh as a leaf (`pm_net`, role CAR, no relaying) and runs the zone client `core/coord/pm_client.h` through `logic/car_coord`. A mesh task drains the radio queue, ticks pm_net and the client every few milliseconds and sends REQUEST, RENEW and RELEASE to the coordinator; it subscribes to the task watchdog.

- **run_enable**: only a ZONE_STATUS from the coordinator node (`DEMO_COORD_NODE_ID`) that the client accepts as newer than the last one feeds the watchdog, with wire age = header `age_ms` + local queue delay and u = 10 ms x (hop_count + 1). A newer ZONE_STATUS without run_enable expires it at once. Nothing else extends it.
- **Position (received, `uwb off`)**: POSITION_EST records with target = this car, frame_id = the registration version, mode ROUTE_1D and an age below t_occ (500 ms) give the route position s. The first one makes progress known; later ones pull the encoder progress towards them (`CAR_POS_GAIN`). The latest estimate is also the pose the client reports in its zone messages.
- **Position (own, `uwb on`)**: the car is its own estimator (see BU03 on the car). Received records about the car are dropped, so the coordinator never sees two sources for one vehicle; it keeps the newest of any.
- **Entry (X-01)**: before entry the lease counts only while the client's `may_enter` holds (the latest ZONE_STATUS names this car as holder of its own lease_id, enough lease time, fresh coordinator) and the latest own position is VALID and younger than t_occ. A stale, DEGRADED or missing position keeps the car at the line.
- **Lease**: the client retransmits, renews at half the lease while inside, asks for an evacuation lease when it stops in the zone, and retransmits RELEASE until the broadcast ACK. The state machine reports entering (CROSSING) and giving up before entry (stopped from APPROACH or WAIT_AT_LINE).
- **Settings** (NVS namespace `proximesh`, applied after a reset): `set node_id <1-239>` (default 6, the car ID the coordinator registers) and `set channel <1-13>` (default 1, the same on every node). `status` prints the link block: coordinator heartbeat, client phase, lease, position age and counters.

## BU03 on the car

The demo has no laptop or fixed spatial node in the loop, so the car computes its own route position. One BU03-Kit rides on the car (the reporting board, BU03 anchor 0, `host/bu03_config_windows.py --role anchor`); the other is the fixed lane reference (`--role tag`). The car board's stock UART2 output goes into the car Glyph.

- **Wiring**: BU03 A2 (UART2 TX, 3.3 V) to car GPIO44, grounds joined. Nothing goes back to the BU03.
- **Enable**: `uwb on` then reset (NVS `uwb`, default off). With it off the car behaves as before: positions come from the mesh, e.g. the bench injector.
- **Data path**: each well-framed UART2 frame's slot 0 is a range to the lane reference; it goes to `nav_on_range_mm` and the ROUTE_1D fusion with the encoders (`core/loc`). Frames failing the documented checksum, zero ranges and ranges past 30 m are counted and not used.
- **Publishing**: every 100 ms the car hands its estimate (s, sigma, validity) to the zone client, which uses it for the entry rule and in REQUEST, RENEW and RELEASE, and broadcasts it as a ROUTE_1D POSITION_EST (target and estimator = car ID, frame = registration version, STATE class, 4 hops, 500 ms lifetime). Before the start mark it publishes LOST.
- **CLI**: `uwb` prints bytes, frames per second, used and dropped counts, parser counters and the last slots; `uwb raw [n]` dumps the next n frames as hex; `status` includes the reader block and names the position source.
- **Confirmed on the bench** (`host/uwb/README.md`): the range unit is millimetres (`CAR_UWB_MM_PER_UNIT` 1), the documented checksum holds (`CAR_UWB_STRICT_CHECKSUM` on) and frames arrive at 10 per second with the stock `Rate:1` setting, well inside the 300 ms the fusion needs to stay VALID.
- **Placeholder lane reference**: with `CAR_ROUTE_ANCHOR_*` at (3.0, 1.5, 0.3) m, beside the middle of the 6 m route, |dh/ds| stays below the 0.9 the estimator needs for VALID everywhere on the route, so the car's own estimate tops out at DEGRADED and the car never enters the zone on it. Calibrate before a run (below); a reference on the lane extension, 1 to 2 m past the route end, keeps |dh/ds| near 1 along the whole route.

Bench check without a BU03 (no-wheels image on a bare Glyph S3, coordinator running): with `uwb on`, `start 0` and `range 3360` injected every 100 ms, the car published 164 records in about 16 s (10 Hz) with no send failure; the coordinator's health for node 6 went LOST, DEGRADED while ranges arrived, then LOST about a second after they stopped. The reader saw no bytes on the idle line.

Bench check with the BU03 pair (no-wheels image, coordinator running, anchor wired A2 to GPIO44 with grounds joined, tag about 0.9 m away, both kits on USB power): after `uwb on` and a reset the reader counted 174 frames in about 17 s (10 per second), all used, none dropped for checksum, zero range or framing; slot 0 read 870 to 960 mm, slots 1 to 7 zero. With progress unknown (no `start`) the car published 173 LOST records with no send failure.

### Calibrating the lane reference in place

With the lane BU03 where it stands for the demo, `uwb on`, and the car on the start mark:

1. `start 0`, then `cal start`: from now on every range is logged with the encoder progress, one sample per 2 cm of travel (at most 400).
2. Push or drive the car slowly (at most 0.2 m/s) along the whole route.
3. Optional: at a second floor mark, `cal mark <s>` with the mark's route position in metres. The ratio to the encoder progress rescales odometry (0.7 to 1.3), which absorbs wheel-size and count errors (VEH-01).
4. `cal solve` fits the reference x, y (its height is `CAR_ROUTE_ANCHOR_Z`) and a constant range bias with `core/loc` `loc_route_cal_fit`, and prints the fit, its spread, the rejected samples and how much of the route can be VALID with it. It warns when less than 80 % can. A reference exactly on the lane line has no observable offset; the fit says so.
5. `cal save` stores it in NVS (`cal_v`, `cal_x`, `cal_y`, `cal_z`, `cal_b` in mm, `cal_k` in ppm) and applies it at once, keeping the current progress. It is applied again at every boot. `cal clear` returns to the `car_config.h` values; `cal` shows the reference in use, the log and the last fit.

nav subtracts the bias from every range before the fusion and multiplies the encoder distance by the odometry scale.

Bench check of the calibrator (no-wheels image, no BU03): a synthetic pass with the reference at (7.5, 0.2, 0.3) m and a 0.10 m bias was injected through the CLI (`start s`, `range r(s)` every 5 cm, 2 cm noise). `cal solve` took 677 ms on the car and gave x + bias = 7.604 m (truth 7.600 m), RMS 0.020 m, VALID possible on 100 % of the route. After `cal save` and a reset the stored reference was in use, and with ranges for s = 0 the car's own estimate was VALID: the coordinator's health for node 6 went to 2. With the placeholder it had stayed DEGRADED.

## Interfaces that are stubbed

- **Steering**: the firmware drives both wheels at the same speed; there is no line following or heading control. The route is assumed straight or guided mechanically.

## Not done

- Battery and motor-bus voltage sense (undervoltage cut), the status LED.
- Calibration of PI gains and stop-line repeatability (VEH-01, VEH-07). Counts per revolution and wheel size are placeholders; `cal mark` rescales the distance per count from the floor marks, but they are not measured.
- Persistent arm/disarm and persisted counters.
