# Real-Time Experiment Guide

Use this guide to collect repeatable data for the FreeRTOS lighting controller report.

If you still need to prepare your computer or wire the hardware, start with
[ESP32 Flashing Setup](esp32-flash-setup.md) and [Hardware Setup](hardware-setup.md).

## Goal

Compare the normal fixed-priority configuration against a deliberately bad priority configuration, then show how priority assignment affects render jitter, stale data handling, and notification latency.

## Baseline Run

Build and flash the default firmware:

```bash
cd esp32
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

In another terminal from the repo root, start the host stream:

```bash
./host/computer_light_sync.py --sample-rate 30 --serial /dev/ttyACM0 --baud 115200
```

Collect at least 30 seconds of `metrics` lines from the ESP-IDF monitor.

## Stress Run

Keep the normal firmware priority mode, but increase host rate:

```bash
./host/computer_light_sync.py --sample-rate 60 --serial /dev/ttyACM0 --baud 115200
```

Collect another 30 seconds of `metrics` lines. If packet rate drops or stale count rises, keep that result; it is useful evidence for transport or CPU limits.

## Bad Priority Run

Enable the demo mode:

```bash
cd esp32
idf.py menuconfig
```

Open `Computer Light Sync`, enable `LIGHT_SYNC_BAD_PRIORITY_DEMO`, then rebuild and flash:

```bash
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

Run the host stream again:

```bash
./host/computer_light_sync.py --sample-rate 30 --serial /dev/ttyACM0 --baud 115200
```

Collect at least 30 seconds of metrics.

## Notification Latency Test

While the host stream and ESP32 monitor are running, trigger a desktop notification:

```bash
notify-send "Light sync test" "notification latency sample"
```

Record the next metrics line that includes `notification_latency_us`. Repeat several times for both normal and bad-priority modes.

## Stale Data Test

Start the host stream and verify `packets_per_s` is nonzero. Stop the host process with `Ctrl+C`.

Expected behavior:

- LEDs switch to fallback fade after about 500 ms.
- `stale_count` increments.
- `packet_age_ms` keeps increasing until packets resume.

Restart the host stream and confirm ambient rendering resumes.

## Suggested Table

| Run | Host Rate | Priority Mode | Avg Packet Rate | Max Render Jitter | Stale Count | Notification Latency | Missed Deadlines |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 30 Hz | normal | | | | | |
| Stress | 60 Hz | normal | | | | | |
| Demo | 30 Hz | bad_priority_demo | | | | | |

## Report Notes

Use `normal` as the expected real-time design:

- Notification work has the highest priority because it is externally visible and latency-sensitive.
- LED rendering runs above receive/fusion so the strip refresh cadence remains stable.
- UART receive runs above fusion so fresh packets are captured quickly.
- Fusion can run at a lower priority because it only computes the next ambient value.
- Metrics run at the lowest priority because logging is observational and should not disturb control timing.

Use `bad_priority_demo` to explain what happens when logging or non-critical work is assigned too much priority.
