# Car bench checklist (G15, wheels off the ground)

Goal: show that the drivers are off by default and on every fault, measure T_stop (nSLEEP low, at most 100 ms after run_enable expiry) and T_halt (wheels stationary, at most 300 ms), 20 of 20 trials. No floor motion until the G16 authorisation record exists.

This is the checklist for the 4WD car on the car controller board: two 16-pin DRV8833 modules (one per side, each on its own 10 V buck, STBY on GPIO6, no nFAULT pin), four N20 encoder motors, the motor kill switch, battery sense and the ARM button (the Glyph's BOOT button; SW1 on the board is optional). None of these steps has been run yet with this firmware.

## Before connecting a DRV8833

With no DRV8833 module in its socket and no motor connected:

1. **Motor rails at 10.0 V.** Set each MP1584 on the bench before it is fitted (car controller board README): bench supply at 12.0 V, current limit 0.3 A, the two motor bucks (U5 right, U6 left) to 10.0 V and the logic buck (U4) to 5.0 V at the output with a multimeter, unloaded. The DRV8833 VM maximum is 10.8 V and a full 3S pack is 12.6 V, so an unset motor buck can destroy its driver. Fitted, with the JP1 wire link in, the supply into the battery input and both switches on, recheck all three with 12.6 V at the input (each motor rail still 10.0 V at its module's VM pad, never above 10.8 V). Below about 11 V in, a buck cannot hold 10 V and its rail follows the input down; note it at 9.9 V.
2. **STBY (nSLEEP) on the module.** On each DRV8833 module, out of circuit, find what STBY connects to: measure STBY to VM, STBY to GND and follow the module's resistors. If the module pulls STBY up to VM (some do, so that the bare module is always enabled), remove that resistor. With it fitted, the driver can wake with no command from the firmware (the board's 10 k pull-down does not hold STBY low against it) and VM reaches GPIO6 directly; there is no series resistor. After the change STBY must be open to VM.
3. **No nFAULT.** The 16-pin modules do not bring nFAULT out, and the firmware has `CAR_PIN_NFAULT` at -1. Nothing to check here; step 16 of the sequence does not apply.
4. **Fit the modules, still no motors.** Firmware running (stub link image), kill switch on: GPIO6 and STBY at both modules read 0 V; `status` shows `nsleep=0` and `nfault=none`. Then `bench on`, `arm`, `duty 0 3000`: nSLEEP goes high for 3 s with both inputs low (no drive). Measure STBY at both modules during that time: at least 2.7 V (the DRV8833 needs 2.5 V on nSLEEP; GPIO6 drives it directly, about 3.3 V).

## Wiring

1. Mount the car on a stand with the wheels clear of the table. Keep fingers and cables away from the wheels.
2. Car controller board per `main/car_pins.h` (README pin table): left DRV8833 IN1/IN2 on GPIO 44/43, right on 2/9, nSLEEP (STBY) 6, kill switch sense 5, battery sense 4, encoders FR 13/14, FL 15/16, RR 17/18, RL 35/36, ARM button SW1 7 (optional; BOOT on GPIO0 arms as well), status LED 37, BU03 A2 into 8.
3. Motors: each side's front motor on its module's A outputs and its rear motor on the B outputs. Encoders on 3V3 from the controller (verify the encoder works at 3.3 V first).
4. Connect the Glyph to the PC by USB-C for the CLI. Do not toggle DTR/RTS from host tools on this port (reset risk).

## Power

1. Bench supply at 12.0 V into the battery input, current limit 1 A for the wheels-off tests. No battery.
2. A battery goes in only after the G02 battery-safety checks have passed and approval is recorded.
3. Check the polarity at the battery input, and that the motor kill switch cuts the motor rail, before powering the controller.
4. **Sense check.** `status` power line: compare `vbat` with a multimeter at the battery input and `rail` with one at the node the kill-switch divider reads. If either is off by more than 2 %, set `CAR_VBAT_TRIM` or `CAR_KILL_TRIM` to multimeter / reported and rebuild. `status` says when the ADC has no eFuse calibration.

## Sequence

Steps 1 to 19 use the stub link, which feeds run_enable from the CLI: build it with `idf.py -C apps/car -B <stub build dir> -DCAR_LINK_STUB=1 build` and flash that image. Step 20 uses the default image (mesh link) with a coordinator.

1. **Default off.** Power up with the motor rail on. Measure nSLEEP (GPIO6): 0 V. `status`: `nsleep=0`. Press reset several times; nSLEEP stays low, the wheels do not move. Measure nSLEEP during the first 500 ms after reset with the scope.
2. **Arming gate.** Kill switch off: `status` shows the rail OFF, the LED blinks at 1 Hz and `arm` is refused ("motor rail off"). Kill switch on: the LED flashes briefly every 2 s, `arm` succeeds and the LED stays on.
3. **ARM button.** With the Glyph's BOOT button, and again with SW1 where it is fitted. Disarmed, a short press arms on its release (log "ARM button: armed"). Holding it 1.5 s disarms while it is still held; the release then does not arm. With the kill switch off a short press is refused and the log names the reason. BOOT is a strapping pin: held while the Glyph powers up or resets, it starts the ROM download mode instead of the firmware (no firmware log, nSLEEP stays low); release it and reset.
4. **No motion without arm.** `bench on`, `disarm`, then `spin 100`: refused. `arm`, then `spin 100`: the wheels spin at about 0.1 m/s (`status` shows v_l, v_r and the four wheel speeds).
5. **Motor direction, per wheel.** `duty 25 2000` (below the 30 % stall threshold): all four wheels turn forward. If one wheel of a side turns backwards, swap that motor's M1 and M2 at its connector; the firmware cannot reverse one motor of a side, since both share the inputs. If both wheels of a side turn backwards, flip `CAR_MOTOR_L_INVERT` or `CAR_MOTOR_R_INVERT`. If the wheels do not turn at 25 %, use `duty 35 2000`: a wheel turning the wrong way, or not at all, then latches a stall fault that names it.
6. **Encoders, per wheel.** Motors off, turn each wheel forward by hand: in `status` only that wheel's count rises. If it falls, flip its `CAR_ENC_xx_INVERT`; if another wheel's count moves, the encoder leads of two wheels are swapped.
7. **Counts per wheel revolution.** Mark a wheel, turn it 10 turns by hand and read its count: counts per revolution = count / 10. Set `CAR_GEAR_RATIO` = counts per revolution / (4 x `CAR_ENC_LINES_PER_MOTOR_REV`). Repeat on a second wheel.
8. **Speed at full duty.** `duty 85 3000`: read the wheel speeds; `CAR_WHEEL_RPM_FULL_DUTY` = v / (pi x wheel diameter) x 60 / 0.85. Note the motor rail voltage under load.
9. **T_stop and T_halt by expiry.** `spin 150 1500`: the run_enable lapses by itself after 1.5 s. Read the `[G15]` line or `report`: T_stop must be at most 100 ms, T_halt at most 300 ms. Repeat 20 times; log each.
10. **T_stop by command.** `spin 150`, then `loserun`; `report`.
11. **Independent measurement.** Scope nSLEEP (GPIO6, and STBY at one module) against a GPIO or an LED that marks the expiry instant, and an encoder trace, to confirm the firmware timestamps. Record the scope capture with the log.
12. **STOP and disarm.** `spin 150`, `stop`: drivers off immediately. `disarm` likewise, and holding BOOT (or SW1) for 1.5 s likewise.
13. **Controller reset while spinning.** `spin 150`, press the Glyph reset: wheels coast to stop, nSLEEP low, no motion afterwards until `arm`.
14. **Kill switch while spinning.** `spin 150`, switch the motor rail off: the wheels stop, `status` shows the rail OFF and `armed=0`, the log says "disarmed: motor rail off". Switch it on again: no motion; `arm` (and run_enable) is needed.
15. **Stall, one wheel at a time.** Current limit on, low speed: hold one wheel with a gloved hand or a block, `spin 100`. Within about 1 s the stall fault latches, the log names the wheel, nSLEEP goes low, the car disarms and the LED blinks at 5 Hz; that side's disagreement count in `status` has gone up. `arm` clears the fault. Repeat for each wheel. Record the stall current from the bench supply.
16. **Driver fault input.** Not on this board: the 16-pin modules have no nFAULT pin, so there is no input to test. On a board with nFAULT, touch it to GND through a 1 k resistor for a moment with the wheels spinning (`spin 100`): nSLEEP goes low at once, `status` shows `faults=0x8 driver` and one ISR latch, and the car is disarmed; `arm` clears it once nFAULT is high again.
17. **Repeated wake.** `spin 100 1000` twenty times: all four wheels start and stop every time and no fault is latched.
18. **Battery low.** While spinning, lower the bench supply to 9.7 V: after about 0.5 s the car disarms ("battery low") and `arm` is refused. Raise it to 10.1 V: still refused; above 10.2 V `arm` works again. Note the motor rail voltage at the low input and confirm the wheels do not move erratically.
19. **State machine rehearsal (wheels off).** `bench off`, `arm`, `start 0`, `run 3000`: drive state CRUISE while progress advances (turn the wheels by hand to move s). Past the request point `REQUEST` is printed. Without `lease` the car stops at the line (WAIT_AT_LINE). `coord 1`, `lease 6000`: CROSSING needs remaining at least 5000 ms. Let run_enable lapse inside the zone: STOPPED_IN_ZONE.
20. **Zone rehearsal over the mesh (wheels off).** See the next section.

## Zone rehearsal over the mesh, positions injected (wheels off the ground)

Goal: with the real coordinator link, show that run_enable comes only from the coordinator's heartbeat, that the car stops at the line without a lease and crosses with one, that it releases after the exit line, and that a stale position keeps it at the line. No UWB is needed: a node on the PC injects POSITION_EST records into the mesh.

Boards, all on the same channel (default 1) and net_id (default 1):

- coordinator: `apps/coordinator` image, node 7;
- car controller: default `apps/car` image, on the stand as for G15 (bench supply at the battery input, kill switch on), with `uwb off` (the default; with `uwb on` the car is its own position source and drops records about itself, so injected positions have no effect);
- injector: `apps/node` image (with the `tx` command), on USB to the PC; provision it once from a terminal with `set node_id 1`, `set role relay`, `set channel 1`, `reboot` (any ID except 6, 7 and 30).

The injected records are indistinguishable from the spatial pipeline's. Unplug the injector before any run that uses real positions.

Without the car: the no-wheels image (`-DCAR_NO_WHEELS=1`, see README) runs this rehearsal on a bare Glyph S3. The default image would refuse to arm, since a bare Glyph has no motor rail or battery to sense, and would latch a stall fault 1 s after driving starts, because no encoder moves. With no encoders, progress comes only from the injected positions, so in step 7 hold the car at the line first (UGV inside, `2.95`) and then `pause`, `lost` or `degraded`. Wheel speeds and T_halt cannot be measured; nSLEEP and run_enable can.

Setup:

1. Car console: `status` shows `link: node=6 ... ch=1 ... up=1`. Otherwise `set node_id 6`, `set channel 1` and reset the car.
2. PC, from the repository root (venv with pyserial; keep it running and type commands into it):

       python apps/node/tools/pm_inject_pose.py <injector port> --s 1.0 --ugv 1.0,0.5

   It sends a VALID ROUTE_1D estimate for the car at s = 1.0 m and a VALID 2-D estimate for the UGV outside the zone, 10 per second each. The coordinator registers the UGV, so its estimate is needed; omit `--ugv` only with a coordinator built with `ZC_REGISTER_UGV=0`.
3. Reset the coordinator while the injector runs. After the 9 s boot grace its `S` line shows `state=FREE` and `h6=2 h30=2`. `UNCERTAIN` means estimates were missing during the grace: hold its BOOT button for 2 s (OPERATOR_CLEAR).
4. Car `status`: `run_enable=1`, `zone: ... run=1 ... fresh=1`, `position: s=1.000 ... fresh=1`, `known=1`.

Sequence (car console shows the state changes as `state A -> B`; coordinator lines start with `D`):

1. **Arm.** Car `arm`: STOPPED to CRUISE, the wheels turn at about 0.2 m/s.
2. **Block the zone.** Injector `ugv 3.0,1.5` (UGV inside): coordinator `ALERT INTRUSION mobile=30`.
3. **Stop at the line without a lease.** Injector `2.95`: car APPROACH, coordinator `RX REQUEST from=6` and `WAIT to=6 ... reason=INTRUSION`; car WAIT_AT_LINE, wheels stopped, `status` shows `lease_valid=0`. Wait at least 5 s: no motion.
4. **Cross with a lease.** Injector `ugv 1.0,0.5`: within about 1 s coordinator `GRANT to=6`, then `S ... state=GRANTED holder=6`; car CROSSING, wheels at about 0.15 m/s. Injector `3.5`: still CROSSING; `status` shows `phase=INSIDE` and the remaining lease time, renewed at half the lease.
5. **Exit and release.** Injector `5.0`: car EXITED; coordinator `RX RELEASE from=6`, `ACK_RELEASE vehicle=6 ... status=OK`, `CLEARANCE ... basis=RELEASE+POSITION`, `state=FREE`; car CRUISE, `release_acked=1`.
6. **Next pass.** Injector `5.6`: car STOPPED at the route end. Injector `0.5`: CRUISE again, on a new pass.
7. **Stale position.** Injector `pause`: after 0.5 s `status` shows `position: ... fresh=0`. The car goes on by its encoders, requests at the request point and stops at the line: the coordinator answers `WAIT ... reason=REQUESTER_POSE_INVALID`, and the car itself needs a fresh VALID position to enter. Injector `2.95`, then `resume`: GRANT and CROSSING; `5.0` to exit. Repeat with `lost` and with `degraded` instead of `pause` (`valid` restores).
8. **Coordinator loss.** During CRUISE, power off the coordinator: nSLEEP low within T_ctl (500 ms) of the last heartbeat; `report` shows T_stop; `status` shows `fresh=0`. Power it on again: heartbeats resume and the still-armed car drives on; the zone returns through the boot grace (step 3 of the setup).
9. **Heartbeat only from the coordinator.** `status` counters: `fed` rises about 6.7 times per second (one per heartbeat), `foreign` counts zone frames from other nodes, which never feed run_enable.

Record the coordinator `D` and `S` lines, the car log and `status` output of each step.

## Measure and record

| Item | Target | Source |
|---|---|---|
| nSLEEP at boot and reset | low | scope |
| STBY at both modules while enabled | at least 2.7 V | multimeter (Before connecting, step 4) |
| Motor rails (left and right) | 10.0 V at 12.0 and 12.6 V input; value at 9.9 V input | multimeter |
| T_stop | at most 100 ms, 20 of 20 | `report`, scope |
| T_halt | at most 300 ms, 20 of 20 | `report`, encoder trace |
| Counts per wheel revolution | for `CAR_GEAR_RATIO` | turn one wheel a known number of turns |
| Wheel speed at 85 % duty | for `CAR_WHEEL_RPM_FULL_DUTY` | `duty 85`, `status` |
| Duty for 0.1, 0.15, 0.2 m/s | feed-forward and PI gains | `duty`, `status` |
| Battery and rail sense | within 2 % of a multimeter | `status` |
| Battery low trip and release | 9.9 V after 0.5 s, 10.2 V | bench supply, `status` |
| No-load and stall current, motor temperature | VEH-01 | bench supply, thermometer |

Write the results to the safety test record (`hardware/records/safety/`).
