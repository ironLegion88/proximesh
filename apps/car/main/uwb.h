/* BU03 range reader. The BU03-Kit on the car (the reporting board, BU03 anchor 0) streams its
 * stock UART2 frames into UART1 RX on CAR_PIN_UWB_RX; slot 0 is the range to the BU03 board at
 * the fixed lane reference, handed to nav (core/loc ROUTE_1D fusion).
 *
 * NVS "proximesh"/"uwb" (u8, default 0): 1 makes the car its own position estimator: the reader
 * runs, the car publishes its own ROUTE_1D POSITION_EST and ignores received ones about itself.
 * 0 keeps the earlier behaviour (positions from another node, e.g. the bench injector).
 * Read once at boot; `uwb on|off` on the CLI stores it, a reset applies it.
 */
#ifndef CAR_UWB_H
#define CAR_UWB_H
#include <stdbool.h>
#include <stdint.h>

/* Initialises NVS, reads the setting and, when on, starts the reader. Call before car_link_init(). */
void uwb_init(void);
/* The car estimates its own position (setting read at boot). */
bool uwb_self_estimating(void);
/* Stores the setting in NVS for the next boot. Returns 0 or -1. */
int uwb_cfg_set(long on);
/* Prints the next n well-framed UART2 frames as hex (bring-up). */
void uwb_dump(unsigned n);
void uwb_print(void);
#endif
