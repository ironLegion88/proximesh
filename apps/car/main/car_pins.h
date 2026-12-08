/* Every GPIO assignment of the car controller lives here (IF-HARDWARE 4.2, PROPOSED).
 * Avoided: strapping 0/3/45/46, USB 19/20, flash/PSRAM 26-37 region used only if a module allows (35-37 left free). */
#ifndef CAR_PINS_H
#define CAR_PINS_H

/* TB6612FNG motor driver. Left = channel A, right = channel B. External 10k pull-downs on all of these. */
#define CAR_PIN_PWMA 13
#define CAR_PIN_AIN1 14
#define CAR_PIN_AIN2 15
#define CAR_PIN_PWMB 16
#define CAR_PIN_BIN1 17
#define CAR_PIN_BIN2 18
#define CAR_PIN_STBY 8 /* low = drivers off; default off */

/* Quadrature encoders (PCNT), 3.3 V encoder supply */
#define CAR_PIN_ENC_L_A 4
#define CAR_PIN_ENC_L_B 5
#define CAR_PIN_ENC_R_A 6
#define CAR_PIN_ENC_R_B 7

/* Momentary ARM button, active low, internal pull-up. The latching e-stop cuts the motor bus in hardware. */
#define CAR_PIN_ARM_BTN 2

/* Optional, not driven by this firmware yet: VBAT sense GPIO1, VMOTOR sense GPIO10 (ADC1), status LED GPIO9 */
#define CAR_PIN_STATUS_LED 9

/* BU03-Kit UART2 TX (the board's A2 pin, 3.3 V) into UART1 RX; grounds shared. GPIO44 is U0RXD,
 * free because the console is on the native USB. Only read when NVS uwb = 1 (uwb.h). */
#ifndef CAR_PIN_UWB_RX
#define CAR_PIN_UWB_RX 44
#endif

#endif
