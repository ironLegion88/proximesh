# apps/car: demonstration car controller

ESP-IDF firmware for the Glyph S3 that drives the small car along a fixed taped route. The car stops at the stop line of the shared zone unless it holds a lease for it. Motors are off by default and on every fault. Contracts: `docs/engineering/plan/interfaces/IF-COORDINATION.md` section 4.11 and 4.13, `IF-HARDWARE.md` section 4.2.

The car is a 4WD chassis on the car controller board (`hardware/pcb/car-controller`): four 12 V 120 rpm N20 encoder motors on two DRV8833 drivers, one per side, a 10 V motor rail from one MP1584 behind the kill switch, a 5 V MP1584 for the logic, a 3S pack, a motor kill switch, an ARM button (the Glyph's BOOT button; SW1 on the board is optional) and a status LED. Earlier versions of this firmware drove two motors through a TB6612FNG.

Status: bench firmware for G15 (wheels off the ground). The DRV8833 drive, the four encoders, the power sense, the ARM button and the status LED are built and host-tested only; none of it has run on hardware yet (see BENCH-CHECKLIST.md). Nothing here authorises motion on the floor (G16).

## Build

    idf.py -C apps/car set-target esp32s3 build
    idf.py -C apps/car -p <PORT> flash

Image: `apps/car/build/proximesh_car.bin`, with the mesh link to the coordinator. The stub link for bench tests without a coordinator (G15 run_enable expiry timing) is a separate build:

    idf.py -C apps/car -B <stub build dir> -DCAR_LINK_STUB=1 build

The no-wheels bench image runs the zone rehearsal on a bare Glyph S3 with no motor driver, motors or encoders. Its stall check and its motor rail and battery checks are off, and it says so at boot and in `status`. Never fit it to the car:

    idf.py -C apps/car -B <no-wheels build dir> -DCAR_NO_WHEELS=1 build

Host tests for the logic (state machine, PI, run_enable timing, zone client glue, BU03 frames, DRV8833 input mapping, four-wheel encoder and stall logic, power sense and arming gate, ARM button and status LED):

    cmake -S apps/car/tests -B apps/car/tests/build
    cmake --build apps/car/tests/build
    ctest --test-dir apps/car/tests/build --output-on-failure

## Layout

| Path | Content |
|---|---|
| `logic/` | Pure C99: `car_sm` (state machine), `speed_pi`, `run_wd` (run_enable expiry arithmetic), `car_coord` (car side of the zone protocol over `core/coord` pm_client), `bu03_uart2` (stock BU03-Kit UART2 frame parser, twin of `host/uwb/bu03.py`), `drv8833` (duty to the two bridge inputs), `wheel_enc` (side speed, disagreement flag, per-wheel stall, under-speed), `car_power` (divider, rail and battery thresholds), `car_oper` (arming gate, ARM button, LED pattern). Host-tested. |
| `main/car_pins.h` | Every GPIO assignment. Change pins here only. |
| `main/car_config.h` | Tunables: encoder counts, wheel size, decay mode, PI gains, stall, power sense thresholds, button, LED, timing, route and zone. Mechanical and electrical values marked MEASURE are placeholders (see Values to measure). |
| `main/motor.c` | Two DRV8833: LEDC PWM on both inputs of each side, nSLEEP. nSLEEP is the first thing driven at boot. |
| `main/safety.c` | run_enable watchdog and nFAULT. An `esp_timer` ISR-dispatched callback drives nSLEEP low at expiry, and on a board that brings nFAULT out a GPIO ISR does the same on a driver fault, with no task involved. |
| `main/power.c` | Battery and motor rail sense on ADC1 with the eFuse calibration. |
| `main/encoder.c` | Four PCNT units, quadrature (x4), glitch filter, overflow accumulation. |
| `main/nav.c` | Wheel and side speeds and route progress s from the encoders, corrected by route positions (POSITION_EST) or fused with BU03 ranges by `core/loc` ROUTE_1D. |
| `main/uwb.c` | BU03 reader: UART1 RX on GPIO8, frames to `nav_on_range_mm`, counters and hex dump (see BU03 on the car). |
| `main/cal.c` | Lane reference calibration in place: log, fit (`core/loc`), NVS store (see Calibrating the lane reference). |
| `main/cli.c` | USB CLI (native USB, GPIO19/20) for bench mode and rehearsal. |
| `main/car_link.h` | Narrow interface to the coordinator client and mesh, see Coordinator link. |
| `main/car_link_mesh.c` | Default link: pm_net on ESP-NOW, mesh task, NVS node settings. |
| `main/car_link_stub.c` | Bench link driven from the CLI (`-DCAR_LINK_STUB=1`). |
| `../common/demo_registration.h` | Node IDs, zone and route lines shared with the coordinator. |

## Safety design

nSLEEP (GPIO6, wired to the STBY pin of both DRV8833 modules) is the hardware cut-off: low puts both drivers to sleep with every motor output off, whatever the PWM inputs do.

- nSLEEP is configured as a driven-low output before any other pin. The board's 10 k pull-down on nSLEEP holds it low through reset and the bootloader; the DRV8833 inputs have internal pull-downs.
- The left driver's inputs are on UART0's pads (GPIO44 for IN1, GPIO43 for IN2). The console and CLI are on the native USB (`CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG`, no secondary console), and the second-stage bootloader and the application log there too. The first-stage ROM bootloader still prints its boot banner on UART0 TX (GPIO43) at every reset (`CONFIG_BOOT_ROM_LOG_ALWAYS_ON`, the default; turning it off burns an eFuse), so the left IN2 toggles for a moment at reset while the pull-down holds both drivers asleep. A build with the console on UART0 stops with an error.
- `drive_allowed` needs: armed, no fault, no STOP, `run_enable` valid on the local clock, route progress known. Otherwise nSLEEP low and every PWM input low.
- The arm state is not stored: after every reset the car stays stopped until the operator arms it (CLI `arm` or a short press of the ARM button, BOOT or SW1).
- Arming needs every precondition of the arming gate: the rail and battery sense running, the motor rail on (kill switch), the battery not low, nFAULT high (where the board brings it out). A refused arm names the reason. The gate keeps holding while armed: the kill switch, a low battery or a failed sense disarms the car, so turning the rail back on needs a new arm.
- run_enable expiry on the local clock is `receipt + T_ctl - (wire age + u)`, never later than `receipt + T_ctl`. A timer fires at that instant from the timer ISR and drives nSLEEP low; `safety_try_enable_drivers` re-checks validity and faults under the same lock, so the control task cannot re-enable a car whose permission just expired or that just faulted.
- Stop timing (G15): the first run_enable expiry after a grant is timed, T_stop to nSLEEP low and T_halt to the wheels standing still, printed once as a `[G15]` line and kept for `report`. A withdrawal while already stopped, such as `run_enable = 0` in every coordinator heartbeat during an emergency stop, neither restarts the measurement nor prints again.
- The ISR path is IRAM-only (register writes for nSLEEP, `run_wd` linked into IRAM by `main/linker.lf`), so it also runs while the flash cache is off during NVS writes.
- Driver fault: on a board that brings nFAULT out (`CAR_PIN_NFAULT`), a falling edge on it while the drivers are awake drops nSLEEP from a GPIO ISR and latches FAULT_DRIVER, and the control task also latches on nFAULT held low while awake. The 16-pin DRV8833 modules on the car controller board have no nFAULT pin, so `CAR_PIN_NFAULT` is -1 and the input is off: a driver that shuts a bridge down for over-current or over-temperature is not reported as such, and the stalled wheels latch FAULT_STALL instead.
- Stall: a wheel of a side driven at 30 % duty or more that does not turn in the commanded direction for 1 s, or a side below 20 % of its closed-loop target for 1 s, latches FAULT_STALL. Every wheel is checked on its own, so a blocked wheel, a motor wired backwards or a dead encoder cannot hide behind the side mean.
- A latched fault (stall, driver or e-stop) drops nSLEEP and disarms; the next arm clears it.
- Emergency stop: a COMMAND STOP for every node (target 255) or for the car's node ID, from any node, is taken once per command (copies of one press are ignored). The mesh task expires run_enable and drops nSLEEP at once, latches FAULT_ESTOP, sets STOP (the state machine goes to STOPPED, or STOPPED_IN_ZONE inside the zone) and disarms. The car moves again only after an operator `arm` (CLI, or a short press of BOOT or SW1), which clears the fault and STOP, and a fresh run_enable: the coordinator holds run_enable at 0 until its own e-stop latch is cleared on the coordinator. `report` times the halt from the STOP, or from the run_enable withdrawal if that arrived first; `status` shows `faults=0x10 estop` and the last STOP in the link block.
- The task watchdog resets the chip if the control task hangs; a reset leaves nSLEEP low.
- Brown-out detection is on; a brown-out reset leaves nSLEEP low.

## State machine (IF-COORDINATION 4.11)

STOPPED, CRUISE, APPROACH, WAIT_AT_LINE, CROSSING, EXITED, STOPPED_IN_ZONE as in the diagram. Stop-line rule: enter only with a valid lease, `remaining >= T_cross_max + 1 s` and a fresh coordinator. Losing `run_enable` inside the zone gives STOPPED_IN_ZONE, and an evacuation lease for the same holder resumes the crossing. The car never continues on lease time alone. The zone is not requested a second time on the same pass; route progress before the request point starts a new pass.

## Pin table (car controller board; defined in `main/car_pins.h`)

Glyph S3 pad labels as printed on the module. This map follows the car controller board and replaces the PROPOSED TB6612 table of IF-HARDWARE 4.2, which has not been amended yet.

| GPIO | Pad | Function | Notes |
|---|---|---|---|
| 44, 43 | RX, TX | Left DRV8833 IN1, IN2 (front-left and rear-left motors) | LEDC PWM; AIN1 = BIN1 and AIN2 = BIN2 joined on the board; UART0's pads, free with the console on native USB |
| 2, 9 | A2, A9 | Right DRV8833 IN1, IN2 (front-right and rear-right motors) | LEDC PWM |
| 6 | A6 | nSLEEP (STBY) of both DRV8833 | driven directly, 10 k pull-down; low = motors off |
| 5 | SCL | Motor supply after the kill switch | 33 k / 10 k, ADC1 channel 4 |
| 4 | SDA | 3S battery after the main switch | 47 k / 10 k, ADC1 channel 3 |
| 13, 14 | D13, D14 | Encoder front right A, B | PCNT, 3.3 V encoder supply |
| 15, 16 | D15, D16 | Encoder front left A, B | PCNT |
| 17, 18 | D17, D18 | Encoder rear right A, B | PCNT |
| 35, 36 | SCK, MO | Encoder rear left A, B | PCNT |
| 7 | A7 | ARM button SW1 to GND (optional) | internal pull-up, debounced |
| 0 | BOOT button | ARM button (the Glyph's own BOOT button) | active low, internal pull-up, debounced; strapping pin: held at power-up or reset it starts the ROM download mode |
| 37 | MI | Status LED | 330 ohm to GND |
| 8 | A8 | BU03 UART2 TX in (UART1 RX, 115200 8N1) | internal pull-up; read only with `uwb on` |
| 19, 20 | USB-C | USB console and CLI | |

GPIO0 is only read, as the Glyph's BOOT button (ARM); no other strapping pin (3, 45, 46) and no USB pins are used for the car I/O. GPIO1 (pad A1) is the Glyph's own battery sense and is not used. GPIO10 (pad A10) is free. The modules have no nFAULT pin (see Safety design).

## Drive (two DRV8833, four motors)

- Each DRV8833 drives one side: its A bridge the front motor, its B bridge the rear motor, with AIN1 = BIN1 and AIN2 = BIN2 joined on the board. The firmware has two channels (left, right), each with two PWM inputs on LEDC (20 kHz, 10 bit, four channels on one timer).
- Decay mode: slow decay by default (`CAR_DRV8833_DECAY 0`). Forward holds IN1 high and pulses IN2 low for the drive share of the period; between pulses both inputs are high and the bridge brakes, so the motor current recirculates slowly and wheel speed follows duty nearly linearly down to low duty, which suits the speed loop. Reverse mirrors it. Fast decay (`1`) pulses one input with the other low and coasts between pulses. Zero duty leaves both inputs low (coast) in either mode.
- The two motors of a side share the inputs, so they must be wired with the same polarity. One motor of a side turning backwards cannot be fixed in firmware: swap its M1 and M2 at its connector. `CAR_MOTOR_L_INVERT` and `CAR_MOTOR_R_INVERT` flip a whole side.
- Speed: each encoder gives a wheel speed; the side speed is the mean of its front and rear wheel. A side whose two wheels differ by more than 0.05 m/s for 300 ms raises the disagreement flag (`status`, with a count); it does not stop the car. A dead encoder halves the side mean, which the per-wheel stall check catches within 1 s.
- Odometry is the mean of the four wheels. Counts per wheel revolution are `4 x CAR_ENC_LINES_PER_MOTOR_REV x CAR_GEAR_RATIO`.
- Feed-forward is `1 / CAR_V_FULL_DUTY_MPS`, the wheel speed at full duty from `CAR_WHEEL_RPM_FULL_DUTY` (about 100 rpm: 120 rpm motors at 12 V on a 10 V rail) and the wheel diameter. With the placeholder 43 mm wheel that is 0.23 m/s, so the 0.20 m/s cruise target is close to `CAR_DUTY_MAX` (0.85): larger wheels or a lower cruise speed leave the speed loop more room.

## Power sense, kill switch and ARM button

- Battery: GPIO4 through 47 k / 10 k (after the main switch), ADC1 at 12 dB with the eFuse curve-fitting calibration (falls back to a nominal scale, shown as uncalibrated in `status`), 8 samples averaged every 50 ms. Low below 9.9 V (3.3 V per cell) for 500 ms, so a dip at motor start does not count; cleared above 10.2 V. `CAR_VBAT_TRIM` corrects the chain from one multimeter reading.
- Motor kill switch: GPIO5 senses the motor supply after the switch (battery voltage, before the two motor bucks) through 33 k / 10 k: 2.93 V at the pin from a full pack, 2.30 V at 9.9 V. That can sit below the S3's guaranteed logic-high level (0.75 x 3.3 V = 2.48 V), so the firmware reads it on ADC1 as a voltage: on above 6 V, off below 4 V. The switch cuts the motor supply in hardware; the firmware reports it, refuses to arm while it is off and disarms when it goes off.
- ARM button: the Glyph's BOOT button (GPIO0) and, where the board fits it, SW1 (GPIO7), both to GND with the internal pull-up. They are read as two contacts in parallel, sampled every 10 ms and debounced 50 ms, so either is the ARM button and pressing both at once counts as one press. A short press arms on its release, through the same gate as CLI `arm`; holding it 1.5 s disarms at once and the release then does nothing. A button held or stuck at boot never arms.
- GPIO0 is a strapping pin: BOOT held down at power-up or at a reset starts the ROM download mode instead of the firmware. The car then does nothing, with nSLEEP held low by the board's pull-down, until it is reset with BOOT released.
- `status` prints the battery and rail voltages, the rail state, the nFAULT level (`none` when the board has no nFAULT pin) and the number of driver faults the ISR latched.

## Status LED

GPIO37 drives the LED through 330 ohm to GND:

| Pattern | Meaning |
|---|---|
| short flash every 2 s | disarmed, arming possible |
| 1 Hz blink | disarmed, arming refused (rail off, battery low, sense not running, nFAULT low) |
| on | armed |
| 5 Hz blink | latched stall, driver or e-stop fault (disarmed; arm to clear) |

`CAR_STATUS_LED 0` leaves the pin unused.

## Values to measure

Placeholders in `main/car_config.h` (marked MEASURE) until they are measured on the car (VEH-01):

| Value | Default | How |
|---|---|---|
| `CAR_ENC_LINES_PER_MOTOR_REV` | 7 | N20 magnetic encoder lines per motor-shaft turn, from the motor's data; only the product with the gear ratio matters |
| `CAR_GEAR_RATIO` | 100 | not known for the 120 rpm gearbox: turn a wheel 10 times by hand, ratio = counts / (10 x 4 x lines). A higher real ratio makes speed read high and the car run slower than its target; a lower one the opposite |
| `CAR_WHEEL_DIAMETER_M` | 0.043 | the 4WD chassis wheels; `cal mark` also rescales distance per count from floor marks |
| `CAR_WHEEL_RPM_FULL_DUTY` | 100 | `duty 85` on the stand, wheel speed from `status`, scaled to full duty |
| `CAR_ENC_*_INVERT`, `CAR_MOTOR_*_INVERT` | right encoders inverted | turn each wheel by hand; `duty` per side (BENCH-CHECKLIST) |
| `CAR_PI_KP`, `CAR_PI_KI` | 0.8, 2.5 | step response on the stand, then on the floor |
| `CAR_STALL_DUTY_MIN` | 0.30 | above the duty at which a wheel on the floor starts to turn |
| `CAR_VBAT_TRIM`, `CAR_KILL_TRIM` | 1.0 | multimeter at the battery input and at the motor rail against `status` |
| `CAR_VBAT_R_*`, `CAR_KILL_R_*` | 47 k / 10 k, 33 k / 10 k | the fitted resistors |
| `CAR_VBAT_LOW_MV`, `CAR_VBAT_HYST_MV`, `CAR_VBAT_HOLD_MS` | 9.9 V, 0.3 V, 500 ms | check the dip at motor start on the pack; keep the 3.3 V per cell floor |
| `CAR_RAIL_ON_MV`, `CAR_RAIL_OFF_MV` | 6 V, 4 V | rail voltage with the switch on and off |

## Coordinator link

The car joins the ESP-NOW mesh as a leaf (`pm_net`, role CAR, no relaying) and runs the zone client `core/coord/pm_client.h` through `logic/car_coord`. A mesh task drains the radio queue, ticks pm_net and the client every few milliseconds and sends REQUEST, RENEW and RELEASE to the coordinator; it subscribes to the task watchdog.

- **run_enable**: only a ZONE_STATUS from the coordinator node (`DEMO_COORD_NODE_ID`) that the client accepts as newer than the last one feeds the watchdog, with wire age = header `age_ms` + local queue delay and u = 10 ms x (hop_count + 1). A newer ZONE_STATUS without run_enable expires it at once. Nothing else extends it.
- **Position (received, `uwb off`)**: POSITION_EST records with target = this car, frame_id = the registration version, mode ROUTE_1D and an age below t_occ (500 ms) give the route position s. The first one makes progress known; later ones pull the encoder progress towards them (`CAR_POS_GAIN`). The latest estimate is also the pose the client reports in its zone messages.
- **Position (own, `uwb on`)**: the car is its own estimator (see BU03 on the car). Received records about the car are dropped, so the coordinator never sees two sources for one vehicle; it keeps the newest of any.
- **Entry (X-01)**: before entry the lease counts only while the client's `may_enter` holds (the latest ZONE_STATUS names this car as holder of its own lease_id, enough lease time, fresh coordinator) and the latest own position is VALID and younger than t_occ. A stale, DEGRADED or missing position keeps the car at the line.
- **Lease**: the client retransmits, renews at half the lease while inside, asks for an evacuation lease when it stops in the zone, and retransmits RELEASE until the broadcast ACK. The state machine reports entering (CROSSING) and giving up before entry (stopped from APPROACH or WAIT_AT_LINE).
- **Emergency stop**: a COMMAND STOP (target 255 or the car) from any node stops and disarms the car (see Safety design). It does not depend on the coordinator: the car acts on it directly, and the coordinator's run_enable = 0 hold comes in addition.
- **Settings** (NVS namespace `proximesh`, applied after a reset): `set node_id <1-239>` (default 6, the car ID the coordinator registers) and `set channel <1-13>` (default 1, the same on every node). `status` prints the link block: coordinator heartbeat, client phase, lease, position age and counters.

## BU03 on the car

The demo has no laptop or fixed spatial node in the loop, so the car computes its own route position. One BU03-Kit rides on the car (the reporting board, BU03 anchor 0, `host/bu03_config_windows.py --role anchor`); the other is the fixed lane reference (`--role tag`). The car board's stock UART2 output goes into the car Glyph.

- **Wiring**: the car board's BU03 port (1 5V, 2 GND, 3 RX): BU03 5V and GND to pins 1 and 2, BU03 A2 (UART2 TX, 3.3 V) to pin 3 (GPIO8). Nothing goes back to the BU03.
- **Enable**: `uwb on` then reset (NVS `uwb`, default off). With it off the car behaves as before: positions come from the mesh, e.g. the bench injector.
- **Data path**: each well-framed UART2 frame's slot 0 is a range to the lane reference; it goes to `nav_on_range_mm` and the ROUTE_1D fusion with the encoders (`core/loc`). Frames failing the documented checksum, zero ranges and ranges past 30 m are counted and not used.
- **Publishing**: every 100 ms the car hands its estimate (s, sigma, validity) to the zone client, which uses it for the entry rule and in REQUEST, RENEW and RELEASE, and broadcasts it as a ROUTE_1D POSITION_EST (target and estimator = car ID, frame = registration version, STATE class, 4 hops, 500 ms lifetime). Before the start mark it publishes LOST.
- **CLI**: `uwb` prints bytes, frames per second, used and dropped counts, parser counters and the last slots; `uwb raw [n]` dumps the next n frames as hex; `status` includes the reader block and names the position source.
- **Confirmed on the bench** (`host/uwb/README.md`): the range unit is millimetres (`CAR_UWB_MM_PER_UNIT` 1), the documented checksum holds (`CAR_UWB_STRICT_CHECKSUM` on) and frames arrive at 10 per second with the stock `Rate:1` setting, well inside the 300 ms the fusion needs to stay VALID.
- **Placeholder lane reference**: with `CAR_ROUTE_ANCHOR_*` at (3.0, 1.5, 0.3) m, beside the middle of the 6 m route, |dh/ds| stays below the 0.9 the estimator needs for VALID everywhere on the route, so the car's own estimate tops out at DEGRADED and the car never enters the zone on it. Calibrate before a run (below); a reference on the lane extension, 1 to 2 m past the route end, keeps |dh/ds| near 1 along the whole route.

Bench check without a BU03 (firmware 0.2.0, before the DRV8833 port; no-wheels image on a bare Glyph S3, coordinator running): with `uwb on`, `start 0` and `range 3360` injected every 100 ms, the car published 164 records in about 16 s (10 Hz) with no send failure; the coordinator's health for node 6 went LOST, DEGRADED while ranges arrived, then LOST about a second after they stopped. The reader saw no bytes on the idle line.

Bench check with the BU03 pair (firmware 0.2.0; no-wheels image, coordinator running, anchor wired A2 to GPIO44 with grounds joined, tag about 0.9 m away, both kits on USB power): after `uwb on` and a reset the reader counted 174 frames in about 17 s (10 per second), all used, none dropped for checksum, zero range or framing; slot 0 read 870 to 960 mm, slots 1 to 7 zero. With progress unknown (no `start`) the car published 173 LOST records with no send failure.

### Calibrating the lane reference in place

With the lane BU03 where it stands for the demo, `uwb on`, and the car on the start mark:

1. `start 0`, then `cal start`: from now on every range is logged with the encoder progress, one sample per 2 cm of travel (at most 400).
2. Push or drive the car slowly (at most 0.2 m/s) along the whole route.
3. Optional: at a second floor mark, `cal mark <s>` with the mark's route position in metres. The ratio to the encoder progress rescales odometry (0.7 to 1.3), which absorbs wheel-size and count errors (VEH-01).
4. `cal solve` fits the reference x, y (its height is `CAR_ROUTE_ANCHOR_Z`) and a constant range bias with `core/loc` `loc_route_cal_fit`, and prints the fit, its spread, the rejected samples and how much of the route can be VALID with it. It warns when less than 80 % can. A reference exactly on the lane line has no observable offset; the fit says so.
5. `cal save` stores it in NVS (`cal_v`, `cal_x`, `cal_y`, `cal_z`, `cal_b` in mm, `cal_k` in ppm) and applies it at once, keeping the current progress. It is applied again at every boot. `cal clear` returns to the `car_config.h` values; `cal` shows the reference in use, the log and the last fit.

nav subtracts the bias from every range before the fusion and multiplies the encoder distance by the odometry scale.

Bench check of the calibrator (firmware 0.2.0; no-wheels image, no BU03): a synthetic pass with the reference at (7.5, 0.2, 0.3) m and a 0.10 m bias was injected through the CLI (`start s`, `range r(s)` every 5 cm, 2 cm noise). `cal solve` took 677 ms on the car and gave x + bias = 7.604 m (truth 7.600 m), RMS 0.020 m, VALID possible on 100 % of the route. After `cal save` and a reset the stored reference was in use, and with ranges for s = 0 the car's own estimate was VALID: the coordinator's health for node 6 went to 2. With the placeholder it had stayed DEGRADED.

## Interfaces that are stubbed

- **Steering**: the firmware drives both sides at the same speed (skid steer without turning); there is no line following or heading control. The route is assumed straight or guided mechanically.

## Not done

- Any run on hardware of the DRV8833 drive, the four encoders, the power sense, the ARM button and the status LED (BENCH-CHECKLIST).
- Calibration of PI gains and stop-line repeatability (VEH-01, VEH-07). Counts per revolution, wheel size and wheel speed at full duty are placeholders (Values to measure); `cal mark` rescales the distance per count from the floor marks, but they are not measured.
- Persistent arm/disarm and persisted counters.
