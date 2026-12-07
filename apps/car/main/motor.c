#include "motor.h"
#include <math.h>
#include "car_config.h"
#include "car_pins.h"
#include "driver/gpio.h"
#include "driver/ledc.h"

#define PWM_RES LEDC_TIMER_10_BIT
#define PWM_MAX ((1u << 10) - 1u)
#define PWM_MODE LEDC_LOW_SPEED_MODE

static const int k_pwm_pin[2] = {CAR_PIN_PWMA, CAR_PIN_PWMB};
static const int k_in1[2] = {CAR_PIN_AIN1, CAR_PIN_BIN1};
static const int k_in2[2] = {CAR_PIN_AIN2, CAR_PIN_BIN2};
static const bool k_inv[2] = {CAR_MOTOR_L_INVERT, CAR_MOTOR_R_INVERT};

void motor_init(void) {
    /* STBY first: low, before any other pin is configured. Input stays enabled so that
     * motor_stby_is_high() reads the pad; gpio_get_level() returns 0 for an output-only pad. */
    gpio_config_t sb = {.pin_bit_mask = 1ULL << CAR_PIN_STBY, .mode = GPIO_MODE_INPUT_OUTPUT,
                        .pull_down_en = GPIO_PULLDOWN_ENABLE};
    gpio_set_level(CAR_PIN_STBY, 0);
    gpio_config(&sb);
    gpio_set_level(CAR_PIN_STBY, 0);

    uint64_t mask = 0;
    for (int i = 0; i < 2; i++) mask |= (1ULL << k_in1[i]) | (1ULL << k_in2[i]);
    gpio_config_t io = {.pin_bit_mask = mask, .mode = GPIO_MODE_OUTPUT, .pull_down_en = GPIO_PULLDOWN_ENABLE};
    for (int i = 0; i < 2; i++) { gpio_set_level(k_in1[i], 0); gpio_set_level(k_in2[i], 0); }
    gpio_config(&io);

    ledc_timer_config_t t = {.speed_mode = PWM_MODE, .duty_resolution = PWM_RES, .timer_num = LEDC_TIMER_0,
                             .freq_hz = CAR_PWM_FREQ_HZ, .clk_cfg = LEDC_AUTO_CLK};
    ESP_ERROR_CHECK(ledc_timer_config(&t));
    for (int i = 0; i < 2; i++) {
        ledc_channel_config_t c = {.gpio_num = k_pwm_pin[i], .speed_mode = PWM_MODE, .channel = (ledc_channel_t)i,
                                   .timer_sel = LEDC_TIMER_0, .duty = 0, .hpoint = 0, .intr_type = LEDC_INTR_DISABLE};
        ESP_ERROR_CHECK(ledc_channel_config(&c));
    }
    motor_outputs_zero();
}

void motor_set_duty(motor_side_t side, float duty) {
    int i = (int)side;
    if (!motor_stby_is_high()) duty = 0.0f;
    if (duty > 1.0f) duty = 1.0f;
    if (duty < -1.0f) duty = -1.0f;
    bool fwd = (duty >= 0.0f) != k_inv[i];
    float a = fabsf(duty);
    if (a < 0.001f) {
        gpio_set_level(k_in1[i], 0); gpio_set_level(k_in2[i], 0);
        ledc_set_duty(PWM_MODE, (ledc_channel_t)i, 0);
    } else {
        gpio_set_level(k_in1[i], fwd ? 1 : 0);
        gpio_set_level(k_in2[i], fwd ? 0 : 1);
        ledc_set_duty(PWM_MODE, (ledc_channel_t)i, (uint32_t)(a * PWM_MAX));
    }
    ledc_update_duty(PWM_MODE, (ledc_channel_t)i);
}

void motor_outputs_zero(void) {
    for (int i = 0; i < 2; i++) {
        gpio_set_level(k_in1[i], 0); gpio_set_level(k_in2[i], 0);
        ledc_set_duty(PWM_MODE, (ledc_channel_t)i, 0);
        ledc_update_duty(PWM_MODE, (ledc_channel_t)i);
    }
}

void IRAM_ATTR motor_stby_low(void) { gpio_set_level(CAR_PIN_STBY, 0); }
void motor_stby_high(void) { gpio_set_level(CAR_PIN_STBY, 1); }
bool motor_stby_is_high(void) { return gpio_get_level(CAR_PIN_STBY) != 0; }
