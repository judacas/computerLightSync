#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cJSON.h"
#include "driver/uart.h"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "led_strip.h"

#define UART_PORT UART_NUM_0
#define UART_RX_BUF_SIZE 2048
#define UART_LINE_SIZE 1024
#define PACKET_QUEUE_LEN 1
#define STALE_TIMEOUT_US 500000LL
#define NOTIFICATION_PULSE_US 1000000LL
#define FUSION_PERIOD_MS 40
#define RENDER_PERIOD_MS 25
#define STALE_PERIOD_MS 150
#define METRICS_PERIOD_MS 1000

#if CONFIG_LIGHT_SYNC_BAD_PRIORITY_DEMO
#define PRIO_NOTIFICATION 7
#define PRIO_RENDER 6
#define PRIO_UART_RX 5
#define PRIO_FUSION 4
#define PRIO_STALE 3
#define PRIO_METRICS 8
#define PRIORITY_MODE_NAME "bad_priority_demo"
#else
#define PRIO_NOTIFICATION 8
#define PRIO_RENDER 7
#define PRIO_UART_RX 6
#define PRIO_FUSION 5
#define PRIO_STALE 3
#define PRIO_METRICS 2
#define PRIORITY_MODE_NAME "normal"
#endif

typedef struct {
    int r;
    int g;
    int b;
} rgb_t;

typedef struct {
    int64_t host_ts_ms;
    int64_t rx_time_us;
    rgb_t video_avg;
    float audio_level;
    float audio_peak;
    int notifications_active;
    int notifications_recent;
} light_packet_t;

typedef enum {
    MODE_AMBIENT,
    MODE_NOTIFICATION,
    MODE_FALLBACK,
} render_mode_t;

typedef struct {
    rgb_t ambient;
    render_mode_t mode;
    int64_t notification_until_us;
    int64_t last_notification_rx_us;
    int64_t last_packet_us;
    uint32_t packet_count;
    uint32_t stale_count;
    uint32_t missed_render_deadlines;
    int64_t max_render_jitter_us;
    int64_t latest_render_jitter_us;
    int64_t notification_latency_us;
} shared_state_t;

static const char *TAG = "light_sync";
static QueueHandle_t s_packet_queue;
static SemaphoreHandle_t s_state_lock;
static led_strip_handle_t s_led_strip;
static shared_state_t s_state = {
    .ambient = {8, 8, 8},
    .mode = MODE_FALLBACK,
};

static int clamp_u8_int(int value)
{
    if (value < 0) {
        return 0;
    }
    if (value > 255) {
        return 255;
    }
    return value;
}

static float clamp_float(float value, float lo, float hi)
{
    if (value < lo) {
        return lo;
    }
    if (value > hi) {
        return hi;
    }
    return value;
}

static int json_int(cJSON *object, const char *name, int fallback)
{
    cJSON *item = cJSON_GetObjectItemCaseSensitive(object, name);
    return cJSON_IsNumber(item) ? item->valueint : fallback;
}

static double json_double(cJSON *object, const char *name, double fallback)
{
    cJSON *item = cJSON_GetObjectItemCaseSensitive(object, name);
    return cJSON_IsNumber(item) ? item->valuedouble : fallback;
}

static bool parse_rgb_array(cJSON *array, rgb_t *out)
{
    if (!cJSON_IsArray(array) || cJSON_GetArraySize(array) < 3) {
        return false;
    }
    cJSON *r = cJSON_GetArrayItem(array, 0);
    cJSON *g = cJSON_GetArrayItem(array, 1);
    cJSON *b = cJSON_GetArrayItem(array, 2);
    if (!cJSON_IsNumber(r) || !cJSON_IsNumber(g) || !cJSON_IsNumber(b)) {
        return false;
    }
    out->r = clamp_u8_int(r->valueint);
    out->g = clamp_u8_int(g->valueint);
    out->b = clamp_u8_int(b->valueint);
    return true;
}

static bool parse_packet(const char *line, light_packet_t *out)
{
    bool ok = false;
    cJSON *root = cJSON_Parse(line);
    if (!root) {
        return false;
    }

    memset(out, 0, sizeof(*out));
    out->rx_time_us = esp_timer_get_time();
    out->host_ts_ms = (int64_t)(json_double(root, "ts", 0.0) * 1000.0);
    out->video_avg = (rgb_t){8, 8, 8};

    cJSON *video = cJSON_GetObjectItemCaseSensitive(root, "video");
    if (cJSON_IsObject(video)) {
        parse_rgb_array(cJSON_GetObjectItemCaseSensitive(video, "avg"), &out->video_avg);
    }

    cJSON *audio = cJSON_GetObjectItemCaseSensitive(root, "audio");
    if (cJSON_IsObject(audio)) {
        out->audio_level = (float)json_double(audio, "level", 0.0);
        out->audio_peak = (float)json_double(audio, "peak", 0.0);
    }

    cJSON *notifications = cJSON_GetObjectItemCaseSensitive(root, "notifications");
    if (cJSON_IsObject(notifications)) {
        out->notifications_active = json_int(notifications, "active", 0);
        out->notifications_recent = json_int(notifications, "recent", 0);
    }

    ok = true;
    cJSON_Delete(root);
    return ok;
}

static void state_lock(void)
{
    xSemaphoreTake(s_state_lock, portMAX_DELAY);
}

static void state_unlock(void)
{
    xSemaphoreGive(s_state_lock);
}

static void uart_rx_task(void *arg)
{
    (void)arg;
    uint8_t byte = 0;
    char line[UART_LINE_SIZE];
    size_t len = 0;

    while (true) {
        int read = uart_read_bytes(UART_PORT, &byte, 1, pdMS_TO_TICKS(100));
        if (read <= 0) {
            continue;
        }
        if (byte == '\r') {
            continue;
        }
        if (byte != '\n') {
            if (len < sizeof(line) - 1) {
                line[len++] = (char)byte;
            } else {
                len = 0;
            }
            continue;
        }

        line[len] = '\0';
        len = 0;
        light_packet_t packet;
        if (!parse_packet(line, &packet)) {
            ESP_LOGW(TAG, "invalid json line");
            continue;
        }
        xQueueOverwrite(s_packet_queue, &packet);
    }
}

static void notification_task(void *arg)
{
    (void)arg;
    int previous_recent = 0;
    int64_t previous_rx_time_us = 0;

    while (true) {
        light_packet_t packet;
        if (xQueuePeek(s_packet_queue, &packet, pdMS_TO_TICKS(20)) != pdTRUE) {
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (packet.rx_time_us == previous_rx_time_us) {
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        previous_rx_time_us = packet.rx_time_us;

        bool rising_recent = packet.notifications_recent > previous_recent;
        bool active = packet.notifications_active > 0;
        if (rising_recent || active) {
            int64_t now = esp_timer_get_time();
            state_lock();
            if (s_state.notification_until_us < now + NOTIFICATION_PULSE_US) {
                s_state.notification_until_us = now + NOTIFICATION_PULSE_US;
                s_state.notification_latency_us = now - packet.rx_time_us;
                s_state.last_notification_rx_us = packet.rx_time_us;
            }
            state_unlock();
        }
        previous_recent = packet.notifications_recent;
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

static void fusion_task(void *arg)
{
    (void)arg;
    int64_t previous_rx_time_us = 0;

    while (true) {
        light_packet_t packet;
        if (xQueuePeek(s_packet_queue, &packet, pdMS_TO_TICKS(FUSION_PERIOD_MS)) == pdTRUE
            && packet.rx_time_us != previous_rx_time_us) {
            previous_rx_time_us = packet.rx_time_us;
            float audio_drive = fmaxf(packet.audio_level * 6.0f, packet.audio_peak * 2.0f);
            float brightness = clamp_float(0.12f + audio_drive, 0.08f, 1.0f);
            rgb_t ambient = {
                .r = clamp_u8_int((int)roundf(packet.video_avg.r * brightness)),
                .g = clamp_u8_int((int)roundf(packet.video_avg.g * brightness)),
                .b = clamp_u8_int((int)roundf(packet.video_avg.b * brightness)),
            };

            state_lock();
            s_state.ambient = ambient;
            s_state.last_packet_us = packet.rx_time_us;
            s_state.packet_count++;
            state_unlock();
        }
        vTaskDelay(pdMS_TO_TICKS(FUSION_PERIOD_MS));
    }
}

static void render_notification(int64_t now_us)
{
    int phase = (int)((now_us / 90000) % 2);
    rgb_t color = phase ? (rgb_t){255, 220, 80} : (rgb_t){40, 20, 0};
    int white = phase ? 90 : 0;
    for (int i = 0; i < CONFIG_LIGHT_SYNC_LED_COUNT; i++) {
        led_strip_set_pixel_rgbw(s_led_strip, i, color.r, color.g, color.b, white);
    }
}

static void render_ambient(rgb_t color)
{
    int white = fminf(fminf(color.r, color.g), color.b) * 0.35f;
    for (int i = 0; i < CONFIG_LIGHT_SYNC_LED_COUNT; i++) {
        led_strip_set_pixel_rgbw(s_led_strip, i, color.r, color.g, color.b, white);
    }
}

static void render_fallback(int64_t now_us)
{
    float wave = (sinf(now_us / 400000.0f) + 1.0f) * 0.5f;
    int level = 4 + (int)(wave * 18.0f);
    for (int i = 0; i < CONFIG_LIGHT_SYNC_LED_COUNT; i++) {
        led_strip_set_pixel_rgbw(s_led_strip, i, 0, 0, level + 8, level);
    }
}

static void led_render_task(void *arg)
{
    (void)arg;
    TickType_t last_wake = xTaskGetTickCount();
    int64_t expected_us = esp_timer_get_time();

    while (true) {
        vTaskDelayUntil(&last_wake, pdMS_TO_TICKS(RENDER_PERIOD_MS));
        int64_t now = esp_timer_get_time();
        int64_t jitter = llabs(now - expected_us);
        expected_us += RENDER_PERIOD_MS * 1000LL;

        rgb_t ambient;
        int64_t notification_until_us;
        int64_t last_packet_us;
        state_lock();
        ambient = s_state.ambient;
        notification_until_us = s_state.notification_until_us;
        last_packet_us = s_state.last_packet_us;
        s_state.latest_render_jitter_us = jitter;
        if (jitter > s_state.max_render_jitter_us) {
            s_state.max_render_jitter_us = jitter;
        }
        if (jitter > RENDER_PERIOD_MS * 1000LL) {
            s_state.missed_render_deadlines++;
        }
        state_unlock();

        if (notification_until_us > now) {
            render_notification(now);
        } else if (last_packet_us > 0 && now - last_packet_us <= STALE_TIMEOUT_US) {
            render_ambient(ambient);
        } else {
            render_fallback(now);
        }
        led_strip_refresh(s_led_strip);
    }
}

static void stale_monitor_task(void *arg)
{
    (void)arg;
    bool was_stale = false;

    while (true) {
        int64_t now = esp_timer_get_time();
        state_lock();
        bool stale = s_state.last_packet_us == 0 || now - s_state.last_packet_us > STALE_TIMEOUT_US;
        if (stale && !was_stale) {
            s_state.stale_count++;
        }
        s_state.mode = stale ? MODE_FALLBACK : MODE_AMBIENT;
        was_stale = stale;
        state_unlock();
        vTaskDelay(pdMS_TO_TICKS(STALE_PERIOD_MS));
    }
}

static void metrics_task(void *arg)
{
    (void)arg;
    uint32_t previous_packets = 0;

    while (true) {
        vTaskDelay(pdMS_TO_TICKS(METRICS_PERIOD_MS));
        int64_t now = esp_timer_get_time();

        state_lock();
        uint32_t packets = s_state.packet_count;
        uint32_t packet_delta = packets - previous_packets;
        int64_t age_ms = s_state.last_packet_us > 0 ? (now - s_state.last_packet_us) / 1000 : -1;
        int64_t jitter_us = s_state.latest_render_jitter_us;
        int64_t max_jitter_us = s_state.max_render_jitter_us;
        uint32_t stale_count = s_state.stale_count;
        uint32_t missed = s_state.missed_render_deadlines;
        int64_t notify_latency_us = s_state.notification_latency_us;
        previous_packets = packets;
        state_unlock();

        ESP_LOGI(TAG,
                 "metrics packets_per_s=%lu packet_age_ms=%lld render_jitter_us=%lld "
                 "max_render_jitter_us=%lld stale_count=%lu notification_latency_us=%lld "
                 "missed_render_deadlines=%lu priority_mode=%s",
                 (unsigned long)packet_delta,
                 age_ms,
                 jitter_us,
                 max_jitter_us,
                 (unsigned long)stale_count,
                 notify_latency_us,
                 (unsigned long)missed,
                 PRIORITY_MODE_NAME);
    }
}

static esp_err_t configure_uart(void)
{
    const uart_config_t uart_config = {
        .baud_rate = CONFIG_LIGHT_SYNC_UART_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_RETURN_ON_ERROR(uart_driver_install(UART_PORT, UART_RX_BUF_SIZE, 0, 0, NULL, 0), TAG, "uart driver");
    ESP_RETURN_ON_ERROR(uart_param_config(UART_PORT, &uart_config), TAG, "uart config");
    ESP_RETURN_ON_ERROR(uart_set_pin(UART_PORT, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE,
                                     UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE),
                        TAG, "uart pins");
    return ESP_OK;
}

static esp_err_t configure_led_strip(void)
{
    led_strip_config_t strip_config = {
        .strip_gpio_num = CONFIG_LIGHT_SYNC_LED_GPIO,
        .max_leds = CONFIG_LIGHT_SYNC_LED_COUNT,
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
    ESP_RETURN_ON_ERROR(led_strip_new_rmt_device(&strip_config, &rmt_config, &s_led_strip), TAG, "led strip");
    led_strip_clear(s_led_strip);
    return ESP_OK;
}

void app_main(void)
{
    ESP_ERROR_CHECK(configure_uart());
    ESP_ERROR_CHECK(configure_led_strip());

    s_packet_queue = xQueueCreate(PACKET_QUEUE_LEN, sizeof(light_packet_t));
    s_state_lock = xSemaphoreCreateMutex();
    ESP_ERROR_CHECK(s_packet_queue ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(s_state_lock ? ESP_OK : ESP_ERR_NO_MEM);

    ESP_LOGI(TAG,
             "starting gpio=%d leds=%d baud=%d priority_mode=%s",
             CONFIG_LIGHT_SYNC_LED_GPIO,
             CONFIG_LIGHT_SYNC_LED_COUNT,
             CONFIG_LIGHT_SYNC_UART_BAUD,
             PRIORITY_MODE_NAME);

    xTaskCreate(uart_rx_task, "uart_rx", 4096, NULL, PRIO_UART_RX, NULL);
    xTaskCreate(notification_task, "notification", 3072, NULL, PRIO_NOTIFICATION, NULL);
    xTaskCreate(fusion_task, "fusion", 3072, NULL, PRIO_FUSION, NULL);
    xTaskCreate(led_render_task, "led_render", 4096, NULL, PRIO_RENDER, NULL);
    xTaskCreate(stale_monitor_task, "stale_monitor", 2048, NULL, PRIO_STALE, NULL);
    xTaskCreate(metrics_task, "metrics", 3072, NULL, PRIO_METRICS, NULL);
}
