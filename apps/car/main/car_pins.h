/* Every GPIO assignment of the car controller lives here: the car controller board
 * (hardware/pcb/car-controller), Glyph S3 pads as printed on the module.
 * Not used: strapping pins 3/45/46 (GPIO0 is only read, as the BOOT button), USB 19/20, GPIO1 (the Glyph's own
 * battery sense). */
#ifndef CAR_PINS_H
#define CAR_PINS_H

/* Drive: one 16-pin DRV8833 module per side. On each module AIN1 = BIN1 and AIN2 = BIN2 are joined on the board,
 * so its A and B bridges drive the front and rear motor of that side from one input pair. Both inputs are PWM
 * (LEDC). The left inputs are on UART0's pads (TX, RX): the console is on the native USB, and the ROM boot
 * banner that still toggles GPIO43 at reset reaches a driver held asleep by the nSLEEP pull-down. */
#define CAR_PIN_L_IN1 44  /* pad RX */
#define CAR_PIN_L_IN2 43  /* pad TX */
#define CAR_PIN_R_IN1 2   /* pad A2 */
#define CAR_PIN_R_IN2 9   /* pad A9 */
/* STBY (the DRV8833's nSLEEP) of both modules, driven directly, 10 k pull-down on the board. Low = both drivers
 * asleep, every motor output off. The hardware cut-off: driven low first thing at boot, by the run_enable expiry
 * ISR and by every stop path. */
#define CAR_PIN_NSLEEP 6  /* pad A6 */
/* nFAULT of both drivers, open drain, internal pull-up; -1 when the modules do not bring it out (the 16-pin
 * modules on the car controller board do not). Without it the drivers still shut their outputs on over-current
 * and over-temperature, and the encoder stall check still latches a fault. */
#define CAR_PIN_NFAULT -1

/* Motor supply after the motor kill switch (battery voltage, before the two motor bucks), through 33 k / 10 k
 * (ADC1 channel 4). */
#define CAR_PIN_KILL_SENSE 5   /* pad SCL */
/* 3S pack after the main switch, through 47 k / 10 k (ADC1 channel 3). */
#define CAR_PIN_VBAT_SENSE 4   /* pad SDA */

/* Quadrature encoders, one PCNT unit each (the S3 has four), 3.3 V encoder supply. */
#define CAR_PIN_ENC_FR_A 13  /* pad D13 */
#define CAR_PIN_ENC_FR_B 14  /* pad D14 */
#define CAR_PIN_ENC_FL_A 15  /* pad D15 */
#define CAR_PIN_ENC_FL_B 16  /* pad D16 */
#define CAR_PIN_ENC_RR_A 17  /* pad D17 */
#define CAR_PIN_ENC_RR_B 18  /* pad D18 */
#define CAR_PIN_ENC_RL_A 35  /* pad SCK */
#define CAR_PIN_ENC_RL_B 36  /* pad MO */

/* Momentary ARM button (SW1, optional) to GND, internal pull-up. The motor kill switch cuts the motor supply in
 * hardware. */
#define CAR_PIN_ARM_BTN 7  /* pad A7 */
/* The Glyph's BOOT button (to GND, active low) is a second ARM button, read in parallel with SW1, so a board
 * without SW1 arms from BOOT. GPIO0 is a strapping pin: held down at power-up or reset, it starts the ROM download
 * mode instead of the firmware, and the board's pull-down keeps nSLEEP low meanwhile. */
#define CAR_PIN_BOOT_BTN 0

/* Status LED to GND through 330 ohm. */
#define CAR_PIN_STATUS_LED 37  /* pad MI */

/* BU03-Kit UART2 TX (the kit's A2 pin, 3.3 V) into UART1 RX; grounds shared. Only read when NVS uwb = 1
 * (uwb.h). */
#ifndef CAR_PIN_UWB_RX
#define CAR_PIN_UWB_RX 8  /* pad A8 */
#endif

#endif
