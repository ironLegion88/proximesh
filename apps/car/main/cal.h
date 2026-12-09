/* Calibration in place of the car's lane reference: log (odometry s, raw range) pairs while the
 * car is pushed or driven along the route from the start mark, optionally rescale odometry at a
 * second floor mark, fit the reference position and range bias (core/loc loc_route_cal_fit),
 * then store the result in NVS ("proximesh": cal_v, cal_x, cal_y, cal_z, cal_b in mm, cal_k in
 * ppm). Stored values are applied at boot and on save; `cal clear` returns to car_config.h.
 *
 * CLI (cal_cli): cal | cal start | cal mark <s_m> | cal solve | cal save | cal clear
 */
#ifndef CAR_CAL_H
#define CAR_CAL_H

/* Applies a stored calibration, if any. Call after nav_init() and once NVS is initialised. */
void cal_init(void);
/* A range arrived while route progress is known (from nav). Logged only while recording. */
void cal_on_range(float s_odo_m, float range_m);
int cal_cli(int argc, char **argv);
#endif
