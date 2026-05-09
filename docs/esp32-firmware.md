# ESP32 Firmware

The `esp32/` directory is an ESP-IDF project for the documented ESP32-S3-DevKitC-1 controlling an SK6812 RGBW LED strip from the host JSON stream.

Before flashing or wiring the board, see [ESP32 Flashing Setup](esp32-flash-setup.md) and [Hardware Setup](hardware-setup.md).

## Hardware Defaults

- Board: ESP32-S3-DevKitC-1 with ESP32-S3-WROOM-1-N16R8
- LED strip: BTF-LIGHTING SK6812 RGBW, DC12V, 16.4 ft, 60 LED/m
- Data GPIO: `18`
- LED count: `300`
- Serial baud: `115200`
- Transport: USB serial, newline-delimited JSON
- Data level shifting: 74AHCT125 from ESP32-S3 3.3 V GPIO to 5 V strip data

Change these defaults with `idf.py menuconfig` under `Computer Light Sync`.

## Build And Flash

Open an ESP-IDF shell, then run:

```bash
cd esp32
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

If the board uses a different port, replace `/dev/ttyACM0` with the actual device. Native-USB ESP32-S3 boards commonly appear as `/dev/ttyACM0`; USB-UART bridge boards may appear as `/dev/ttyUSB0`. For a fuller host-side setup walkthrough, use [ESP32 Flashing Setup](esp32-flash-setup.md).

## Firmware Configuration

```bash
cd esp32
idf.py menuconfig
```

Open `Computer Light Sync` to configure:

- `LIGHT_SYNC_LED_GPIO`: SK6812 RGBW data pin.
- `LIGHT_SYNC_LED_COUNT`: number of addressable RGBW pixels. The documented full strip has 300 physical LED packages; if the 12 V strip groups several LEDs per controller IC, set this to the lower addressable count.
- `LIGHT_SYNC_UART_BAUD`: serial baud rate.
- `LIGHT_SYNC_BAD_PRIORITY_DEMO`: enables the comparison mode for real-time experiments.

The checked-in defaults are in `esp32/sdkconfig.defaults`.

## Host Connection

After flashing, start the host streamer from the repo root:

```bash
./host/computer_light_sync.py --sample-rate 30 --serial /dev/ttyACM0 --baud 115200
```

The ESP32 reads one JSON packet per line from UART0. The host and firmware baud rates must match.

## Parser Smoke Test

Before using live desktop capture, send a known-good packet:

```bash
cat esp32/sample-packet.jsonl > /dev/ttyACM0
```

The firmware should parse the packet, update packet metrics, and render an ambient color based on `video.avg` plus audio brightness.

## FreeRTOS Task Model

The firmware uses fixed-priority tasks:

| Task | Normal Priority | Purpose |
| --- | ---: | --- |
| `notification_task` | 8 | Detect notification activity and start the override pulse. |
| `led_render_task` | 7 | Refresh the SK6812 RGBW strip every 25 ms. |
| `uart_rx_task` | 6 | Read newline-delimited JSON from USB serial and publish the newest packet. |
| `fusion_task` | 5 | Convert `video.avg` and audio level into ambient RGB. |
| `stale_monitor_task` | 3 | Detect missing host packets and switch to fallback. |
| `metrics_task` | 2 | Print timing counters once per second. |

In `bad_priority_demo`, `metrics_task` runs above the timing-sensitive tasks so the report can compare degraded latency and jitter against the normal run.

## Render Behavior

Render selection order:

1. Notification override pulse when `notifications.recent` rises or `notifications.active > 0`.
2. Ambient color from `video.avg`, with brightness driven by `audio.level` and `audio.peak`.
3. Fallback fade when no host packet arrives for more than 500 ms.

The firmware keeps only the newest packet. If the host sends faster than the firmware can process, older packets are intentionally dropped.

## Metrics Log

The ESP32 prints a metrics line once per second:

```text
metrics packets_per_s=30 packet_age_ms=12 render_jitter_us=880 max_render_jitter_us=1400 stale_count=0 notification_latency_us=3200 missed_render_deadlines=0 priority_mode=normal
```

Fields:

- `packets_per_s`: packets processed by `fusion_task` in the last second.
- `packet_age_ms`: age of the newest processed packet.
- `render_jitter_us`: latest render wake-up jitter.
- `max_render_jitter_us`: worst render jitter since boot.
- `stale_count`: number of transitions into stale/fallback state.
- `notification_latency_us`: time from packet receive to override activation.
- `missed_render_deadlines`: render loops with jitter greater than the render period.
- `priority_mode`: `normal` or `bad_priority_demo`.
