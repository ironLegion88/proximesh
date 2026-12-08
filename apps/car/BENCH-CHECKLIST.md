# Car bench checklist (G15, wheels off the ground)

Goal: show that the drivers are off by default and on every fault, measure T_stop (STBY low, at most 100 ms after run_enable expiry) and T_halt (wheels stationary, at most 300 ms), 20 of 20 trials. No floor motion until the G16 authorisation record exists.

## Wiring

1. Mount the car on a stand with the wheels clear of the table. Keep fingers and cables away from the wheels.
2. Glyph S3 to TB6612FNG per `main/car_pins.h`: PWMA 13, AIN1 14, AIN2 15, PWMB 16, BIN1 17, BIN2 18, STBY 8. 10 k pull-downs from each of these lines to GND at the driver module.
3. Encoders: L on 4/5, R on 6/7, encoder supply 3.3 V from the controller (verify the encoder works at 3.3 V first).
4. ARM button between GPIO2 and GND.
5. Motor bus: bench supply or USB 5 V into VM through the fuse and the latching e-stop. VCC of the TB6612 on 3V3. One star ground at the TB6612 module.
6. Connect the Glyph to the PC by USB-C for the CLI. Do not toggle DTR/RTS from host tools on this port (reset risk).

## Power

1. Start from a current-limited bench supply (set 5 V, limit 0.5 A) or USB power for the motors. No battery.
2. A battery goes in only after the G02 battery-safety checks have passed and approval is recorded.
3. Check the motor bus polarity and the e-stop cutting VM before powering the controller.

## Sequence

Steps 1 to 13 use the stub link, which feeds run_enable from the CLI: build it with `idf.py -C apps/car -B <stub build dir> -DCAR_LINK_STUB=1 build` and flash that image. Step 14 uses the default image (mesh link) with a coordinator.

1. **Default off.** Power up with the motor bus on. Measure STBY (GPIO8): 0 V. Run `status` (stby=0). Press reset several times; STBY stays low, the wheels do not move. Measure STBY during the first 500 ms after reset with the scope.
2. **No motion without arm.** `bench on`, then `spin 100`: refused. `arm`, then `spin 100`: the wheels spin at about 0.1 m/s (`status` shows v_l, v_r).
3. **Encoders.** Both wheels counting positive in the forward direction; if not, flip `CAR_ENC_*_INVERT` or `CAR_MOTOR_*_INVERT` in `car_config.h`. Spin one wheel by hand with motors off and watch `status`.
4. **T_stop and T_halt by expiry.** `spin 150 1500`: the run_enable lapses by itself after 1.5 s. Read the `[G15]` line or `report`: T_stop must be at most 100 ms, T_halt at most 300 ms. Repeat 20 times; log each.
5. **T_stop by command.** `spin 150`, then `loserun`; `report`.
6. **Independent measurement.** Scope STBY (GPIO8) against a GPIO or an LED that marks the expiry instant, and a tachometer or encoder trace, to confirm the firmware timestamps. Record the scope capture with the log.
7. **STOP and disarm.** `spin 150`, `stop`: drivers off immediately. `disarm` likewise.
8. **Controller reset while spinning.** `spin 150`, press the Glyph reset: wheels coast to stop, STBY low, no motion afterwards until `arm`.
9. **Task hang (optional).** Not exposed in the CLI; use a debug build if the task watchdog test is required.
10. **E-stop.** With the wheels spinning, press the latching e-stop: the bus is cut. Note the stop time and that releasing it does not restart motion (run_enable and arm are still needed).
11. **Stall.** Hold a wheel (with a gloved hand or a block, low speed, current limit on): `spin 100`. After 1 s the stall fault latches and the drivers go off; `arm` clears it. Record the stall current from the bench supply.
12. **Undervoltage** (not in this firmware). Lower the supply below the TB6612 and motor minimum; confirm the car does not move erratically and recovers only after `arm`.
13. **State machine rehearsal (wheels off).** `bench off`, `arm`, `start 0`, `run 3000`: drive state CRUISE while progress advances (turn the wheels by hand to move s). Past the request point `REQUEST` is printed. Without `lease` the car stops at the line (WAIT_AT_LINE). `coord 1`, `lease 6000`: CROSSING needs remaining at least 5000 ms. Let run_enable lapse inside the zone: STOPPED_IN_ZONE.
14. **Zone rehearsal over the mesh (wheels off).** See the next section.

## Zone rehearsal over the mesh, positions injected (wheels off the ground)

Goal: with the real coordinator link, show that run_enable comes only from the coordinator's heartbeat, that the car stops at the line without a lease and crosses with one, that it releases after the exit line, and that a stale position keeps it at the line. No UWB is needed: a node on the PC injects POSITION_EST records into the mesh.

Boards, all on the same channel (default 1) and net_id (default 1):

- coordinator: `apps/coordinator` image, node 7;
- car controller: default `apps/car` image, on the stand as for G15, with `uwb off` (the default; with `uwb on` the car is its own position source and drops records about itself, so injected positions have no effect);
- injector: `apps/node` image (with the `tx` command), on USB to the PC; provision it once from a terminal with `set node_id 1`, `set role relay`, `set channel 1`, `reboot` (any ID except 6, 7 and 30).

The injected records are indistinguishable from the spatial pipeline's. Unplug the injector before any run that uses real positions.

Without the car: the no-wheels image (`-DCAR_NO_WHEELS=1`, see README) runs this rehearsal on a bare Glyph S3. The default image would latch a stall fault 1 s after `arm`, because no encoder moves. With no encoders, progress comes only from the injected positions, so in step 7 hold the car at the line first (UGV inside, `2.95`) and then `pause`, `lost` or `degraded`. Wheel speeds and T_halt cannot be measured; STBY and run_enable can.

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
8. **Coordinator loss.** During CRUISE, power off the coordinator: STBY low within T_ctl (500 ms) of the last heartbeat; `report` shows T_stop; `status` shows `fresh=0`. Power it on again: heartbeats resume and the still-armed car drives on; the zone returns through the boot grace (step 3 of the setup).
9. **Heartbeat only from the coordinator.** `status` counters: `fed` rises about 6.7 times per second (one per heartbeat), `foreign` counts zone frames from other nodes, which never feed run_enable.

Record the coordinator `D` and `S` lines, the car log and `status` output of each step.

## Measure and record

| Item | Target | Source |
|---|---|---|
| STBY at boot and reset | low | scope |
| T_stop | at most 100 ms, 20 of 20 | `report`, scope |
| T_halt | at most 300 ms, 20 of 20 | `report`, encoder trace |
| Counts per wheel revolution | for `CAR_ENC_COUNTS_PER_WHEEL_REV` | turn one wheel a known number of turns |
| Duty for 0.1, 0.15, 0.2 m/s | feed-forward and PI gains | `duty`, `status` |
| No-load and stall current, motor temperature | VEH-01 | bench supply, thermometer |

Write the results to the safety test record (`hardware/records/safety/`).
