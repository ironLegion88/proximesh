# core/loc: positioning library

C99, no dynamic allocation, no I/O, no dependency on the wire codec. Float arithmetic (double inside the calibration fit), metres for geometry, millimetres for raw ranges, milliseconds for time. Contracts follow `docs/engineering/plan/interfaces/IF-SPATIAL.md` (PROPOSED). All data used in the tests is simulated.

Build and test standalone (CMake 3.16+, any C99 compiler; Python 3 optional for the synthetic-trace cases):

    cmake -S core/loc -B core/loc/build
    cmake --build core/loc/build
    ctest --test-dir core/loc/build --output-on-failure

## API (`loc.h`)

### Ingest
- `loc_ingest(state, cfg, obs, now_ms)` returns `LOC_ING_ACCEPTED` or one reject class: `REJ_MALFORMED` (reference id), `REJ_STATUS` (device status not OK), `REJ_IMPLAUSIBLE` (bounds, default 50 to 50000 mm), `REJ_RATE` (default 3000 mm/s with a 50 ms floor on the time step; three rejects in a row resync), `REJ_DUP` (acquisition time not newer), `REJ_STALE` (older than 300 ms at ingest). Counters are in `state.count[]`.
- `loc_ingest_snapshot(state, now_ms, max_age_ms, &snap)` collects the newest accepted range of each reference no older than `max_age_ms`.

### 2-D fix
- `loc_solve_2d(anchors, &snap, cfg, &fix)`: least squares at a fixed tag height from at least three registered anchors (closed-form start, Gauss-Newton). Output: position, covariance, HDOP, residuals, RMS, r95, used and rejected masks, validity (`LOST` / `DEGRADED` / `VALID`) and reason bits using the IF-SPATIAL thresholds. Returns -1 when no position can be computed.
- Fault exclusion: one range with a large positive normalised residual is dropped (NLOS only lengthens a range). When two ranges are indistinguishable (tag nearly collinear with two anchors) nothing is excluded and the fix is DEGRADED.
- Not done here: promotion hysteresis and the tracking filter; every fix is judged on its own. The covariance assumes the tag height is close to the anchor height (horizontal range noise equals slant range noise).

### ROUTE_1D
- `loc_route_init`, `loc_route_candidates`, `loc_route_check_monotonic`: polyline, solutions of one range along the route, and the |dr/ds| geometry check (VALID needs 0.9 everywhere).
- `loc_route1d_init`, `_set_start`, `_odometry`, `_range`, `_estimate`: a one-state filter on the along-route coordinate `s`. Odometry predicts, a range corrects, NIS above 9 is gated. With several solutions and no start hint the estimator stays LOST with `AMBIGUOUS`; a hint resolves it, and a later update with two in-gate solutions marks it DEGRADED. Validity follows IF-SPATIAL section 4.5 (range freshness 300 ms / 1.0 s, 2 sigma 0.30 / 0.60 m, three qualifying updates to promote, immediate demotion, six gated updates to LOST and re-initialisation).
- The result carries `s` and `sigma_s`; map `s` to POSE `x` and `P_xx = sigma_s^2` with `mode = ROUTE_1D`.

### ROUTE_1D reference calibration
- `loc_rcal_cfg_default(cfg, anchor_z, tag_z)` and `loc_route_cal_fit(route, obs, n, cfg, &res)`: fit the reference position (x, y at the given height) and a constant range bias b to ranges logged at known route progress, `range = h(s) + b`. A coarse grid gives the start, Levenberg-Marquardt refines it, ranges more than 3 RMS of the inliers (at least 0.15 m) off the fit are dropped and the fit repeated until the inliers settle.
- A prior on b (default sigma 0.30 m) separates b from x when the reference sits on the lane line; there the offset is not observable and `sd_y_m` is negative. On a straight route the side of the reference cannot be told apart: the fit reports one of the two mirror positions, which give the same ranges.
- Status `OK`, `TOO_FEW` (fewer than 20 usable samples), `SPAN` (less than 1 m of route covered), `NO_CONVERGE` or `RESIDUAL` (RMS above 0.15 m). The result also reports the smallest |dh/ds| along the route and the share of the route where the estimator can be VALID with the fitted reference.
- Used by `apps/car` (`cal`, see its README). The UGV's 2-D anchors are calibrated by `platform/ros2/proximesh_ros` (Python), not by this library.

## How the node adapters (FW-03, FW-04) call it

Both adapters own one set of structs and do the unit and clock mapping; this library never reads a UART.

1. Parse the stream (Qorvo line, BU03 UART2 frame; see `host/uwb/`) into `loc_range_obs_t`: `ref_id`, `status_ok`, `range_mm` (Qorvo distance in cm times 10), `t_acq_ms` (host receipt time minus an estimated transfer latency).
2. Qorvo tag (2-D): call `loc_ingest` per range; once per ranging round call `loc_ingest_snapshot` then `loc_solve_2d`; publish POSE from `fix` only when the validity is not `LOST`. Anchors come from the registration record (`registered` set only for REGISTERED references).
3. BU03 tag (route): once at boot call `loc_route_init` with the registered polyline and `loc_route1d_init`; call `loc_route1d_set_start` if the car starts at a known place; call `loc_route1d_odometry` with each encoder increment; for each accepted range call `loc_route1d_range(range_mm / 1000.0f, now)`; call `loc_route1d_estimate` at the publish rate and send the result as ROUTE_1D POSE.
4. Check `lane_monotonic` after init and report the placement as unsuitable when it is false.

Known limits: range and odometry are applied in arrival order, with no latency alignment between them. The stock BU03 output carries no acquisition time; its range is in millimetres at 10 frames per second (bench capture, `host/uwb/README.md`).
