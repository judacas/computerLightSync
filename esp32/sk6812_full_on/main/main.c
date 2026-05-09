#include "esp_check.h"
#include "esp_log.h"
#include "led_strip.h"

// Defaults match docs/physical-materials.md. Override at build time with
// LIGHT_SYNC_LED_GPIO and LIGHT_SYNC_LED_COUNT.
#ifndef LED_GPIO
#define LED_GPIO 18
#endif

#ifndef LED_COUNT
#define LED_COUNT 300
#endif

// Full brightness RGBW white. This can draw a lot of current:
// LED_COUNT * roughly 80 mA on many RGBW strips.
#define RED 255
#define GREEN 255
#define BLUE 255
#define WHITE 255

static const char *TAG = "sk6812_test";

void app_main(void)
{
    led_strip_handle_t strip = NULL;

    led_strip_config_t strip_config = {
        .strip_gpio_num = LED_GPIO,
        .max_leds = LED_COUNT,
        .led_model = LED_MODEL_SK6812,
        .color_component_format = LED_STRIP_COLOR_COMPONENT_FMT_GRBW,
        .flags.invert_out = false,
    };

    led_strip_rmt_config_t rmt_config = {
        .clk_src = RMT_CLK_SRC_DEFAULT,
        .resolution_hz = 10000000,
        .mem_block_symbols = 64,
        .flags.with_dma = false,
    };

    ESP_ERROR_CHECK(led_strip_new_rmt_device(&strip_config, &rmt_config, &strip));

    for (int i = 0; i < LED_COUNT; i++) {
        ESP_ERROR_CHECK(led_strip_set_pixel_rgbw(strip, i, RED, GREEN, BLUE, WHITE));
    }

    ESP_ERROR_CHECK(led_strip_refresh(strip));
    ESP_LOGI(TAG, "SK6812 strip on: gpio=%d leds=%d rgbw=(%d,%d,%d,%d)",
             LED_GPIO, LED_COUNT, RED, GREEN, BLUE, WHITE);
}
