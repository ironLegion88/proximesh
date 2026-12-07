# apps/car: demonstration car controller

ESP-IDF firmware for the Glyph S3 that drives the small car along a fixed taped route. The car stops at the stop line of the shared zone unless it holds a lease for it. Motors are off by default and on every fault. Contracts: `docs/engineering/plan/interfaces/IF-COORDINATION.md` section 4.11 and 4.13, `IF-HARDWARE.md` section 4.2.

Status: bench firmware for G15 (wheels off the ground). Nothing here authorises motion on the floor (G16).

## Build

    idf.py -C apps/car set-target esp32s3 build
    idf.py -C apps/car -p <PORT> flash

Image: `apps/car/build/proximesh_car.bin`. Host tests for the logic (state machine, PI, run_enable timing):

    cmake -S apps/car/tests -B apps/car/tests/build
    cmake --build apps/car/tests/build
    ctest --test-dir apps/car/tests/build --output-on-failure

## Layout

| Path | Content |
|---|---|
| `logic/` | Pure C99: `car_sm` (state machine), `speed_pi`, `run_wd` (run_enable expiry arithmetic). Host-tested. |
| `main/car_pins.h` | Every GPIO assignment. Change pins here only. |
| `main/car_config.h` | Tunables: encoder counts, wheel size, PI gains, timing, route and zone. Mechanical values are placeholders until VEH-01. |
| `main/motor.c` | TB6612FNG: LEDC PWM, direction pins, STBY. STBY is the first thing driven at boot. |
| `main/safety.c` | run_enable watchdog. An `esp_timer` ISR-dispatched callback drives STBY low at expiry, with no task involved. |
| `main/encoder.c` | PCNT quadrature (x4), glitch filter, overflow accumulation. |
| `main/nav.c` | Wheel speeds and route progress s from encoders, fused with BU03 ranges by `core/loc` ROUTE_1D. |
| `main/cli.c` | USB CLI (native USB, GPIO19/20) for bench mode and rehearsal. |
| `main/car_link.h`, `car_link_stub.c` | Narrow interface to the coordinator client and mesh. Stub only, see below. |

## Safety design

- STBY is configured as a driven-low output before any other pin. External 10 k pull-downs on STBY, PWM and IN pins cover reset and the bootloader.
- `drive_allowed` needs: armed, no fault, no STOP, `run_enable` valid on the local clock, route progress known. Otherwise STBY low and PWM zero.
- The arm state is not stored: after every reset the car stays stopped until the operator arms it (CLI `arm` or the ARM button held 100 ms).
- run_enable expiry on the local clock is `receipt + T_ctl - (wire age + u)`, never later than `receipt + T_ctl`. A timer fires at that instant from the timer ISR and drives STBY low; `safety_try_enable_drivers` re-checks validity under the same lock, so the control task cannot re-enable a car whose permission just expired.
- Stall (commanded speed, no encoder movement for 1 s) latches a fault that disables the drivers until `arm`.
- The task watchdog resets the chip if the control task hangs; a reset leaves STBY low.
- Brown-out detection is on; a brown-out reset leaves STBY low.

## State machine (IF-COORDINATION 4.11)

STOPPED, CRUISE, APPROACH, WAIT_AT_LINE, CROSSING, EXITED, STOPPED_IN_ZONE as in the diagram. Stop-line rule: enter only with a valid lease, `remaining >= T_cross_max + 1 s` and a fresh coordinator. Losing `run_enable` inside the zone gives STOPPED_IN_ZONE, and an evacuation lease for the same holder resumes the crossing. The car never continues on lease time alone. The zone is not requested a second time on the same pass.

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
| 19, 20 | USB console and CLI | |

No strapping pins (0, 3, 45, 46) and no USB pins are used for the car I/O.

## Interfaces that are stubbed

- **Coordinator link** (`car_link.h`): the stub is driven from the CLI (`run`, `coord`, `lease`, `ack`). Integration with issues #16 (mesh) and #18 (`core/coord/pm_client.h`) replaces `car_link_stub.c`; the header lists what the real implementation must do (feed `run_enable`, report holder and `lease_id` match, heartbeat freshness).
- **BU03 range** (`nav_on_range_mm`): the spatial node on the car is not wired to the controller; the range arrives over the mesh once available. Until then s comes from the encoders alone.
- **Steering**: the firmware drives both wheels at the same speed; there is no line following or heading control. The route is assumed straight or guided mechanically.

## Not done

- Battery and motor-bus voltage sense (undervoltage cut), the status LED.
- Calibration of counts per revolution, wheel diameter, PI gains and stop-line repeatability (VEH-01, VEH-07).
- Persistent arm/disarm and persisted counters.
