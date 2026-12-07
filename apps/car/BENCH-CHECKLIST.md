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
