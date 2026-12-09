/*
 * ProxiMesh display check: bench bring-up for the 2.8 in ILI9341 + XPT2046 touch module on a Glyph S3.
 *
 * Two wirings are recognised (Glyph pad labels):
 *   node carrier rev B: SCK D17, SDI D16, SDO "SCK" (GPIO35), LED D18; keys lead on J4 (KEYS_REF SCL, LED SDA,
 *                       KEYS A10)
 *   jumper bench test:  SCK "SCK" (GPIO35), SDI "MO" (GPIO36), SDO "MI" (GPIO37), LED D16
 * Both: TFT CS D13, RESET D14, DC D15; touch T_CLK A2, T_CS A6, T_DIN A7, T_DO A8, T_IRQ A9 (software SPI).
 *
 * The check tries the carrier wiring first (it never drives a pin the jumper wiring uses as an output), then the
 * jumper wiring and its SCK/MOSI swap, and reports which one reads back. Logs go to the native USB port.
 */
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "display_check";

#define PIN_CS 13
#define PIN_RST 14
#define PIN_DC 15
#define PIN_KEYS_REF 5   /* carrier rev B: keys ladder supply */
#define PIN_STATUS_LED 4 /* carrier rev B: keys board LED */
#define KEYS_ADC_CH ADC_CHANNEL_9 /* GPIO10 */
#define PIN_T_CLK 2
#define PIN_T_CS 6
#define PIN_T_DIN 7
#define PIN_T_DO 8
#define PIN_T_IRQ 9

#define LCD_W 320
#define LCD_H 240

/* Raw touch readings at the screen edges, from presses near the corners on the bench (2.8 in module, landscape).
 * The controller's X runs along the short side, highest at the top; Y runs along the long side. */
#define TOUCH_X_TOP 3580
#define TOUCH_X_BOTTOM 600
#define TOUCH_Y_LEFT 3740
#define TOUCH_Y_RIGHT 330

extern const uint8_t font8x14[95][14];

static spi_device_handle_t s_lcd;
static uint16_t s_line[LCD_W];

/* ------------------------------------------------------------------------------------------- display */

static void lcd_cmd(uint8_t cmd, const uint8_t *data, size_t len)
{
    spi_transaction_t t = {0};
    gpio_set_level(PIN_DC, 0);
    t.length = 8;
    t.tx_buffer = &cmd;
    ESP_ERROR_CHECK(spi_device_polling_transmit(s_lcd, &t));
    if (len) {
        gpio_set_level(PIN_DC, 1);
        memset(&t, 0, sizeof t);
        t.length = 8 * len;
        t.tx_buffer = data;
        ESP_ERROR_CHECK(spi_device_polling_transmit(s_lcd, &t));
    }
}

/* Register read with CS held low across the command and the data phase. */
static void lcd_read(uint8_t cmd, uint8_t *out, size_t len)
{
    ESP_ERROR_CHECK(spi_device_acquire_bus(s_lcd, portMAX_DELAY));
    spi_transaction_t t = {0};
    gpio_set_level(PIN_DC, 0);
    t.length = 8;
    t.tx_buffer = &cmd;
    t.flags = SPI_TRANS_CS_KEEP_ACTIVE;
    ESP_ERROR_CHECK(spi_device_polling_transmit(s_lcd, &t));
    gpio_set_level(PIN_DC, 1);
    memset(&t, 0, sizeof t);
    t.length = 8 * len;
    t.rxlength = 8 * len;
    t.rx_buffer = out;
    ESP_ERROR_CHECK(spi_device_polling_transmit(s_lcd, &t));
    spi_device_release_bus(s_lcd);
}

typedef struct {
    const char *name;
    int sck, mosi, miso, bl;
} wiring_t;

static const wiring_t WIRINGS[] = {
    {"carrier rev B", 17, 16, 35, 18},
    {"jumper test", 35, 36, 37, 16},
    {"jumper test, SCK/MOSI swapped", 36, 35, 37, 16},
};

static void lcd_bus(const wiring_t *w, int hz)
{
    if (s_lcd) {
        spi_bus_remove_device(s_lcd);
        spi_bus_free(SPI2_HOST);
        s_lcd = NULL;
    }
    spi_bus_config_t bus = {
        .sclk_io_num = w->sck, .mosi_io_num = w->mosi, .miso_io_num = w->miso,
        .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = LCD_W * 2 + 8,
    };
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
    spi_device_interface_config_t dev = {
        .clock_speed_hz = hz, .mode = 0, .spics_io_num = PIN_CS, .queue_size = 1,
    };
    ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &dev, &s_lcd));
}

static void lcd_reset(void)
{
    gpio_set_level(PIN_RST, 0);
    vTaskDelay(pdMS_TO_TICKS(20));
    gpio_set_level(PIN_RST, 1);
    vTaskDelay(pdMS_TO_TICKS(150));
}

static uint32_t lcd_id(void)
{
    uint8_t b[4] = {0};
    lcd_read(0xD3, b, 4); /* RDID4: dummy, 0x00, 0x93, 0x41 */
    return ((uint32_t)b[1] << 16) | ((uint32_t)b[2] << 8) | b[3];
}

static void lcd_init(void)
{
    static const struct { uint8_t cmd; uint8_t len; uint8_t d[15]; } seq[] = {
        {0xCF, 3, {0x00, 0xC1, 0x30}},
        {0xED, 4, {0x64, 0x03, 0x12, 0x81}},
        {0xE8, 3, {0x85, 0x00, 0x78}},
        {0xCB, 5, {0x39, 0x2C, 0x00, 0x34, 0x02}},
        {0xF7, 1, {0x20}},
        {0xEA, 2, {0x00, 0x00}},
        {0xC0, 1, {0x23}},             /* power control 1 */
        {0xC1, 1, {0x10}},             /* power control 2 */
        {0xC5, 2, {0x3E, 0x28}},       /* VCOM */
        {0xC7, 1, {0x86}},
        {0x36, 1, {0x28}},             /* MADCTL: landscape, BGR */
        {0x3A, 1, {0x55}},             /* 16 bits per pixel */
        {0xB1, 2, {0x00, 0x18}},
        {0xB6, 3, {0x08, 0x82, 0x27}},
        {0xF2, 1, {0x00}},
        {0x26, 1, {0x01}},
        {0xE0, 15, {0x0F, 0x31, 0x2B, 0x0C, 0x0E, 0x08, 0x4E, 0xF1, 0x37, 0x07, 0x10, 0x03, 0x0E, 0x09, 0x00}},
        {0xE1, 15, {0x00, 0x0E, 0x14, 0x03, 0x11, 0x07, 0x31, 0xC1, 0x48, 0x08, 0x0F, 0x0C, 0x31, 0x36, 0x0F}},
    };
    lcd_cmd(0x01, NULL, 0); /* software reset */
    vTaskDelay(pdMS_TO_TICKS(120));
    for (size_t i = 0; i < sizeof seq / sizeof seq[0]; i++) {
        lcd_cmd(seq[i].cmd, seq[i].d, seq[i].len);
    }
    lcd_cmd(0x11, NULL, 0); /* sleep out */
    vTaskDelay(pdMS_TO_TICKS(120));
    lcd_cmd(0x29, NULL, 0); /* display on */
}

static void lcd_window(int x0, int y0, int x1, int y1)
{
    uint8_t c[4] = {x0 >> 8, x0 & 0xFF, x1 >> 8, x1 & 0xFF};
    uint8_t p[4] = {y0 >> 8, y0 & 0xFF, y1 >> 8, y1 & 0xFF};
    lcd_cmd(0x2A, c, 4);
    lcd_cmd(0x2B, p, 4);
    lcd_cmd(0x2C, NULL, 0);
}

static inline uint16_t rgb(uint8_t r, uint8_t g, uint8_t b)
{
    uint16_t v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3);
    return (uint16_t)((v >> 8) | (v << 8)); /* bytes in wire order */
}

static void lcd_fill(int x, int y, int w, int h, uint16_t colour)
{
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > LCD_W) { w = LCD_W - x; }
    if (y + h > LCD_H) { h = LCD_H - y; }
    if (w <= 0 || h <= 0) {
        return;
    }
    lcd_window(x, y, x + w - 1, y + h - 1);
    for (int i = 0; i < w; i++) {
        s_line[i] = colour;
    }
    gpio_set_level(PIN_DC, 1);
    for (int r = 0; r < h; r++) {
        spi_transaction_t t = {.length = 16 * w, .tx_buffer = s_line};
        ESP_ERROR_CHECK(spi_device_polling_transmit(s_lcd, &t));
    }
}

static void lcd_text(int x, int y, const char *s, uint16_t fg, uint16_t bg, int scale)
{
    for (; *s; s++, x += 8 * scale) {
        int c = (*s < 32 || *s > 126) ? '?' : *s;
        const uint8_t *g = font8x14[c - 32];
        lcd_window(x, y, x + 8 * scale - 1, y + 14 * scale - 1);
        gpio_set_level(PIN_DC, 1);
        for (int row = 0; row < 14; row++) {
            for (int col = 0; col < 8 * scale; col++) {
                s_line[col] = (g[row] & (0x80 >> (col / scale))) ? fg : bg;
            }
            for (int k = 0; k < scale; k++) {
                spi_transaction_t t = {.length = 16 * 8 * scale, .tx_buffer = s_line};
                ESP_ERROR_CHECK(spi_device_polling_transmit(s_lcd, &t));
            }
        }
    }
}

/* ------------------------------------------------------------------------------------------- touch */

static uint16_t xpt_cmd(uint8_t ctrl)
{
    gpio_set_level(PIN_T_CS, 0);
    esp_rom_delay_us(2);
    for (int i = 7; i >= 0; i--) {
        gpio_set_level(PIN_T_DIN, (ctrl >> i) & 1);
        esp_rom_delay_us(2);
        gpio_set_level(PIN_T_CLK, 1);
        esp_rom_delay_us(2);
        gpio_set_level(PIN_T_CLK, 0);
    }
    gpio_set_level(PIN_T_DIN, 0);
    esp_rom_delay_us(4); /* busy */
    uint16_t v = 0;
    for (int i = 0; i < 16; i++) {
        gpio_set_level(PIN_T_CLK, 1);
        esp_rom_delay_us(2);
        v = (uint16_t)((v << 1) | gpio_get_level(PIN_T_DO));
        gpio_set_level(PIN_T_CLK, 0);
        esp_rom_delay_us(2);
    }
    gpio_set_level(PIN_T_CS, 1);
    return (uint16_t)(v >> 3) & 0x0FFF; /* one busy bit, 12 data bits, 3 zero bits */
}

typedef struct {
    uint16_t x, y, z1, z2, temp, vbat;
    int irq;
} touch_t;

static touch_t touch_read(void)
{
    touch_t t;
    t.temp = xpt_cmd(0x87); /* TEMP0, single-ended, reference on */
    t.vbat = xpt_cmd(0xA7); /* VBAT, single-ended, reference on */
    t.z1 = xpt_cmd(0xB1);
    t.z2 = xpt_cmd(0xC1);
    t.x = xpt_cmd(0xD1);
    t.y = xpt_cmd(0x91);
    (void)xpt_cmd(0xD0); /* power down, PENIRQ enabled */
    t.irq = gpio_get_level(PIN_T_IRQ);
    return t;
}

/* ------------------------------------------------------------------------------------------- main */

static void gpio_out(int pin, int level)
{
    gpio_config_t c = {.pin_bit_mask = 1ULL << pin, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&c);
    gpio_set_level(pin, level);
}

/* Keys ladder volts (KEYS_REF 3.3 V, 10 k pull-up): OK 0, UP 0.60, DOWN 1.06, BACK 1.65, none 3.3. */
static const char *key_name(int mv)
{
    if (mv < 300) {
        return "OK";
    }
    if (mv < 830) {
        return "UP";
    }
    if (mv < 1350) {
        return "DOWN";
    }
    if (mv < 2400) {
        return "BACK";
    }
    return "-";
}

void app_main(void)
{
    gpio_out(PIN_DC, 1);
    gpio_out(PIN_RST, 1);
    gpio_out(PIN_KEYS_REF, 1);
    gpio_out(PIN_STATUS_LED, 0);
    gpio_out(PIN_T_CLK, 0);
    gpio_out(PIN_T_CS, 1);
    gpio_out(PIN_T_DIN, 0);
    gpio_config_t in = {.pin_bit_mask = (1ULL << PIN_T_DO) | (1ULL << PIN_T_IRQ), .mode = GPIO_MODE_INPUT,
                        .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config(&in);

    uint8_t mac[6];
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    vTaskDelay(pdMS_TO_TICKS(1500)); /* let a host open the port */
    ESP_LOGI(TAG, "board %02X:%02X:%02X:%02X:%02X:%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);

    /* The bus is proven by reading the power-mode register after display-on (0x9C); RDID4 reads 0 on some
     * modules. */
    const wiring_t *w = &WIRINGS[0];
    uint32_t id = 0;
    uint8_t pm[2] = {0};
    bool bus_ok = false;
    for (size_t i = 0; i < sizeof WIRINGS / sizeof WIRINGS[0] && !bus_ok; i++) {
        lcd_bus(&WIRINGS[i], 4 * 1000 * 1000); /* freeing the previous bus may reset its pins */
        gpio_out(WIRINGS[i].bl, 1);
        lcd_reset();
        lcd_init();
        id = lcd_id();
        lcd_read(0x0A, pm, 2);
        bus_ok = pm[0] == 0x9C;
        ESP_LOGI(TAG, "%s (SCK=GPIO%d MOSI=GPIO%d MISO=GPIO%d): power mode 0x%02X (0x9C expected), RDID4 0x%06" PRIX32,
                 WIRINGS[i].name, WIRINGS[i].sck, WIRINGS[i].mosi, WIRINGS[i].miso, pm[0], id);
        if (bus_ok) {
            w = &WIRINGS[i];
        }
    }
    bool id_ok = bus_ok;
    ESP_LOGI(TAG, "display bus %s: %s (SCK=GPIO%d MOSI=GPIO%d MISO=GPIO%d BL=GPIO%d)",
             bus_ok ? "OK" : "FAILED, no readback, check wiring", w->name, w->sck, w->mosi, w->miso, w->bl);
    lcd_bus(w, 40 * 1000 * 1000);
    gpio_out(w->bl, 1);
    lcd_reset();
    lcd_init();

    const uint16_t bars[] = {rgb(255, 0, 0), rgb(0, 255, 0), rgb(0, 0, 255), rgb(255, 255, 255),
                             rgb(255, 255, 0), rgb(0, 255, 255), rgb(255, 0, 255), rgb(0, 0, 0)};
    int64_t t0 = esp_timer_get_time();
    lcd_fill(0, 0, LCD_W, LCD_H, rgb(0, 0, 0));
    ESP_LOGI(TAG, "full-screen fill took %" PRId64 " ms", (esp_timer_get_time() - t0) / 1000);
    for (int i = 0; i < 8; i++) {
        lcd_fill(i * 40, 200, 40, 40, bars[i]);
    }
    char buf[64];
    lcd_text(8, 8, "ProxiMesh display check", rgb(255, 255, 255), rgb(0, 0, 0), 2);
    snprintf(buf, sizeof buf, "board %02X:%02X  bus %s  %s", mac[4], mac[5], id_ok ? "OK" : "??", w->name);
    lcd_text(8, 44, buf, id_ok ? rgb(0, 255, 0) : rgb(255, 80, 80), rgb(0, 0, 0), 1);
    lcd_text(8, 64, "Touch the screen: dots mark each press.", rgb(200, 200, 200), rgb(0, 0, 0), 1);

    /* Keys ladder on ADC1 (only meaningful on the carrier with the keys board fitted). */
    adc_oneshot_unit_handle_t adc;
    adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &adc));
    adc_oneshot_chan_cfg_t ch = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, KEYS_ADC_CH, &ch));
    adc_cali_handle_t cali = NULL;
    adc_cali_curve_fitting_config_t cc = {.unit_id = ADC_UNIT_1, .chan = KEYS_ADC_CH, .atten = ADC_ATTEN_DB_12,
                                          .bitwidth = ADC_BITWIDTH_DEFAULT};
    bool have_cali = adc_cali_create_scheme_curve_fitting(&cc, &cali) == ESP_OK;
    const char *last_key = "-";

    for (int n = 0;; n++) {
        int raw = 0, mv = 0;
        adc_oneshot_read(adc, KEYS_ADC_CH, &raw);
        if (have_cali) {
            adc_cali_raw_to_voltage(cali, raw, &mv);
        } else {
            mv = raw * 3300 / 4095;
        }
        const char *key = key_name(mv);
        if (strcmp(key, last_key) != 0) {
            ESP_LOGI(TAG, "keys %d mV: %s", mv, key);
            last_key = key;
        }
        gpio_set_level(PIN_STATUS_LED, (n / 10) % 2);
        snprintf(buf, sizeof buf, "keys %4d mV  %-5s  (LED on J4 blinks)", mv, key);
        lcd_text(8, 106, buf, rgb(120, 200, 255), rgb(0, 0, 0), 1);
        touch_t t = touch_read();
        bool pressed = t.irq == 0 && t.z1 > 80;
        if (n % 20 == 0 || pressed) {
            ESP_LOGI(TAG, "touch irq=%d x=%u y=%u z1=%u z2=%u temp=%u vbat=%u%s", t.irq, t.x, t.y, t.z1, t.z2,
                     t.temp, t.vbat, pressed ? " PRESSED" : "");
        }
        snprintf(buf, sizeof buf, "x %4u y %4u z %4u irq %d temp %4u  ", t.x, t.y, t.z1, t.irq, t.temp);
        lcd_text(8, 90, buf, rgb(255, 255, 0), rgb(0, 0, 0), 1);
        if (pressed) {
            /* Raw to screen with the bench calibration above. Dots stay, so all corners can be compared. */
            int sx = (int)(((int)t.y - TOUCH_Y_LEFT) * (LCD_W - 1) / (TOUCH_Y_RIGHT - TOUCH_Y_LEFT));
            int sy = (int)(((int)t.x - TOUCH_X_TOP) * (LCD_H - 1) / (TOUCH_X_BOTTOM - TOUCH_X_TOP));
            sx = sx < 3 ? 3 : (sx > LCD_W - 4 ? LCD_W - 4 : sx);
            sy = sy < 3 ? 3 : (sy > LCD_H - 4 ? LCD_H - 4 : sy);
            lcd_fill(sx - 3, sy - 3, 7, 7, rgb(0, 255, 0));
            ESP_LOGI(TAG, "dot at screen x=%d y=%d", sx, sy);
        }
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}
