/* Every GPIO assignment of the car controller lives here: the car controller board
 * (hardware/pcb/car-controller), Glyph S3 pads as printed on the module.
 * Not used: strapping pins 0/3/45/46, USB 19/20, GPIO1 (the Glyph's own battery sense). */
#ifndef CAR_PINS_H
#define CAR_PINS_H

/* Drive: one DRV8833 module per side. On each module AIN1 = BIN1 and AIN2 = BIN2 are joined, so its A and B
 * bridges drive the front and rear motor of that side from one input pair. Both inputs are PWM (LEDC). */
#define CAR_PIN_L_IN1 5   /* pad SCL */
#define CAR_PIN_L_IN2 4   /* pad SDA */
#define CAR_PIN_R_IN1 2   /* pad A2 */
#define CAR_PIN_R_IN2 6   /* pad A6 */
/* nSLEEP (EEP) of both modules: 1 k series, 10 k pull-down. Low = both drivers asleep, every motor output off.
 * The hardware cut-off: driven low first thing at boot, by the run_enable expiry ISR and by every stop path. */
#define CAR_PIN_NSLEEP 7  /* pad A7 */
/* nFAULT (ULT) of both modules, open drain, 10 k pull-up to 3V3. Low = over-current or over-temperature. */
#define CAR_PIN_NFAULT 8  /* pad A8 */

/* Motor rail after the motor kill switch, through 33 k / 10 k (ADC1 channel 8). */
#define CAR_PIN_KILL_SENSE 9   /* pad A9 */
/* 3S pack through 47 k / 10 k (ADC1 channel 9). */
#define CAR_PIN_VBAT_SENSE 10  /* pad A10 */

/* Quadrature encoders, one PCNT unit each (the S3 has four), 3.3 V encoder supply. */
#define CAR_PIN_ENC_FL_A 13  /* pad D13 */
#define CAR_PIN_ENC_FL_B 14  /* pad D14 */
#define CAR_PIN_ENC_RL_A 15  /* pad D15 */
#define CAR_PIN_ENC_RL_B 16  /* pad D16 */
#define CAR_PIN_ENC_FR_A 17  /* pad D17 */
#define CAR_PIN_ENC_FR_B 18  /* pad D18 */
#define CAR_PIN_ENC_RR_A 35  /* pad SCK */
#define CAR_PIN_ENC_RR_B 36  /* pad MO */

/* Momentary ARM button to GND, internal pull-up. The motor kill switch cuts the motor rail in hardware. */
#define CAR_PIN_ARM_BTN 37  /* pad MI */

/* Status LED on pad TX (GPIO43, U0TXD). The console is on the native USB, so UART0 TX carries only the
 * ROM boot messages before the application takes the pin. */
#define CAR_PIN_STATUS_LED 43

/* BU03-Kit UART2 TX (the board's A2 pin, 3.3 V) into UART1 RX on pad RX; grounds shared. GPIO44 is U0RXD,
 * free because the console is on the native USB. Only read when NVS uwb = 1 (uwb.h). */
#ifndef CAR_PIN_UWB_RX
#define CAR_PIN_UWB_RX 44
#endif

#endif
