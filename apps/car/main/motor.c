#include "motor.h"
#include "car_config.h"
#include "car_pins.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "drv8833.h"
#include "hal/gpio_ll.h"

#define PWM_RES LEDC_TIMER_10_BIT
#define PWM_FULL (1u << 10) /* LEDC duty 2^res holds the output high for the whole period */
#define PWM_MODE LEDC_LOW_SPEED_MODE

/* LEDC channel 2 x side + 0 drives IN1, 2 x side + 1 drives IN2 */
static const int k_in1[2] = {CAR_PIN_L_IN1, CAR_PIN_R_IN1};
static const int k_in2[2] = {CAR_PIN_L_IN2, CAR_PIN_R_IN2};
static const bool k_inv[2] = {CAR_MOTOR_L_INVERT, CAR_MOTOR_R_INVERT};

static void set_inputs(int side, uint32_t in1, uint32_t in2) {
    ledc_channel_t c1 = (ledc_channel_t)(2 * side), c2 = (ledc_channel_t)(2 * side + 1);
    ledc_set_duty(PWM_MODE, c1, in1);
    ledc_set_duty(PWM_MODE, c2, in2);
    ledc_update_duty(PWM_MODE, c1);
    ledc_update_duty(PWM_MODE, c2);
}

void motor_init(void) {
    /* nSLEEP first: low, before any other pin is configured. Input stays enabled so that
     * motor_nsleep_is_high() reads the pad; an output-only pad always reads 0. */
    gpio_config_t sl = {.pin_bit_mask = 1ULL << CAR_PIN_NSLEEP, .mode = GPIO_MODE_INPUT_OUTPUT,
                        .pull_down_en = GPIO_PULLDOWN_ENABLE};
    gpio_set_level(CAR_PIN_NSLEEP, 0);
    gpio_config(&sl);
    gpio_set_level(CAR_PIN_NSLEEP, 0);

    /* The inputs: low as plain outputs until LEDC takes them, so nothing floats in between. */
    uint64_t mask = 0;
    for (int i = 0; i < 2; i++) mask |= (1ULL << k_in1[i]) | (1ULL << k_in2[i]);
    gpio_config_t io = {.pin_bit_mask = mask, .mode = GPIO_MODE_OUTPUT, .pull_down_en = GPIO_PULLDOWN_ENABLE};
    for (int i = 0; i < 2; i++) { gpio_set_level(k_in1[i], 0); gpio_set_level(k_in2[i], 0); }
    gpio_config(&io);

    ledc_timer_config_t t = {.speed_mode = PWM_MODE, .duty_resolution = PWM_RES, .timer_num = LEDC_TIMER_0,
                             .freq_hz = CAR_PWM_FREQ_HZ, .clk_cfg = LEDC_AUTO_CLK};
    ESP_ERROR_CHECK(ledc_timer_config(&t));
    for (int s = 0; s < 2; s++) {
        for (int k = 0; k < 2; k++) {
            ledc_channel_config_t c = {.gpio_num = k ? k_in2[s] : k_in1[s], .speed_mode = PWM_MODE,
                                       .channel = (ledc_channel_t)(2 * s + k), .timer_sel = LEDC_TIMER_0,
                                       .duty = 0, .hpoint = 0, .intr_type = LEDC_INTR_DISABLE};
            ESP_ERROR_CHECK(ledc_channel_config(&c));
        }
    }
    motor_outputs_zero();
}

void motor_set_duty(motor_side_t side, float duty) {
    int i = (int)side;
    if (!motor_nsleep_is_high()) duty = 0.0f;
    if (k_inv[i]) duty = -duty;
    uint32_t in1, in2;
    drv8833_inputs(duty, (drv8833_decay_t)CAR_DRV8833_DECAY, PWM_FULL, &in1, &in2);
    set_inputs(i, in1, in2);
}

void motor_outputs_zero(void) {
    for (int i = 0; i < 2; i++) set_inputs(i, 0, 0);
}

void IRAM_ATTR motor_nsleep_low(void) { gpio_ll_set_level(GPIO_LL_GET_HW(GPIO_PORT_0), CAR_PIN_NSLEEP, 0); }
void motor_nsleep_high(void) { gpio_ll_set_level(GPIO_LL_GET_HW(GPIO_PORT_0), CAR_PIN_NSLEEP, 1); }
bool IRAM_ATTR motor_nsleep_is_high(void) {
    return gpio_ll_get_level(GPIO_LL_GET_HW(GPIO_PORT_0), CAR_PIN_NSLEEP) != 0;
}
