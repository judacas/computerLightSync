# Computer Light Sync

Streams screen color, audio level, and notification state as JSON lines, then optionally sends that stream to an ESP32-S3 FreeRTOS controller for SK6812 RGBW ambient lighting.

This repository implements a real-time ambient lighting controller for a class project. It combines host-side telemetry, USB serial transport, and ESP32 FreeRTOS firmware to demonstrate scheduling, stale-data handling, and notification-priority behavior.

The host runtime lives in `host/` and uses standard Python plus common Wayland/PipeWire command-line tools. The ESP32 firmware lives in `esp32/` and is built with ESP-IDF.

## Documentation

- [Host Stream](docs/host-stream.md): desktop capture, payload format, serial output, and local visualization.
- [ESP32 Flashing Setup](docs/esp32-flash-setup.md): install ESP-IDF, load the shell environment, and prepare the serial device so `idf.py flash` works.
- [ESP32 Firmware](docs/esp32-firmware.md): ESP-IDF setup, build/flash commands, task design, firmware configuration, and serial test flow.
- [Hardware Setup](docs/hardware-setup.md): parts, wiring, and first bring-up steps for the ESP32 and LED strip.
- [Real-Time Experiment Guide](docs/realtime-experiment.md): metrics to collect, normal versus bad-priority runs, and report notes.
- [Troubleshooting](docs/troubleshooting.md): common host, serial, ESP-IDF, and LED-strip issues.

## Repository Layout

```text
host/                       Host telemetry streamer and local visualizer
esp32/                      ESP-IDF firmware project for the LED controller
esp32/sample-packet.jsonl   One-line packet for firmware parser tests
docs/                       Repo documentation
```

## Requirements

- `python3`
- `grim`
- `hyprctl`, when using focused-monitor capture on Hyprland
- `parecord` from PulseAudio/PipeWire compatibility tools
- `makoctl` and `dbus-monitor` for notification state

## Run

```bash
chmod +x host/computer_light_sync.py
./host/computer_light_sync.py
```

By default it prints 10 JSON lines per second. Video is sampled from the focused Hyprland monitor using a scaled screenshot, then emits:

- `video.avg`: average RGB color for the monitor
- `video.border.top/right/bottom/left`: 10 averaged RGB zones per edge
- `audio.level`: current RMS audio level from the default sink monitor
- `audio.peak`: peak audio level for the sample window
- `notifications.active`: active Mako notifications
- `notifications.recent`: notifications observed since the process started

Useful options:

```bash
./host/computer_light_sync.py --monitor DP-1
./host/computer_light_sync.py --sample-rate 30
./host/computer_light_sync.py --fps 30 --audio-fps 60 --video-fps 10
./host/computer_light_sync.py --audio-pcm-rate 48000 --audio-latency-ms 15
./host/computer_light_sync.py --grim-scale 0.08
./host/computer_light_sync.py --border-px 120
./host/computer_light_sync.py --once
./host/computer_light_sync.py --serial /dev/ttyACM0 --baud 115200
```

Rate options:

- `--sample-rate`: combined default for console/web output, audio sampling, and video sampling.
- `--fps`: JSON output rate. This is what the web visualizer receives.
- `--audio-fps`: RMS/peak audio update rate.
- `--video-fps`: screenshot/color update rate.
- `--audio-pcm-rate`: raw PCM capture resolution in Hz. The default is `48000`.
- `--audio-latency-ms`: requested `parecord` latency. Lower values feel more responsive but may be more sensitive to underruns.
- `--serial`: write a compact ESP32 packet to a serial device instead of stdout.
- `--baud`: serial baud rate for `--serial`. The default is `115200`.

`--border-px` is the source-display depth averaged inward from each edge. The default is `96`, roughly one inch at typical desktop density. Because `--grim-scale` defaults to `0.1`, the script only processes a small screenshot, which keeps CPU use down for a background service.

## Test

```bash
./host/computer_light_sync.py --self-test
```

In restricted shells without access to the user Wayland/PipeWire/DBus sockets, live capture may report errors. Run it from the real Hyprland session for the active stream.

## Visualize

Start the local web visualizer:

```bash
./host/visualize_stream.py
```

Open `http://127.0.0.1:8765`. The page shows the average monitor color, each border zone, audio RMS/peak bars, notification counts, and the latest raw JSON sample.

Pass streamer options after `--`:

```bash
./host/visualize_stream.py -- --sample-rate 30 --monitor DP-1 --grim-scale 0.08
```

## ESP32-S3 SK6812 RGBW Controller

The `esp32/` directory is an ESP-IDF project for the documented ESP32-S3-DevKitC-1 driving the BTF-LIGHTING SK6812 RGBW 12 V strip from the JSON stream over USB serial. Defaults are GPIO `18`, `300` physical LED packages, and `115200` baud.

Before you build or flash, see [ESP32 Flashing Setup](docs/esp32-flash-setup.md) for the host-side ESP-IDF and serial-device setup, and [Hardware Setup](docs/hardware-setup.md) for the hardware wiring.

Build and flash from an ESP-IDF shell:

```bash
cd esp32
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

Send live telemetry to the board:

```bash
./host/computer_light_sync.py --sample-rate 30 --serial /dev/ttyACM0 --baud 115200
```

Useful firmware config:

```bash
cd esp32
idf.py menuconfig
```

Open `Computer Light Sync` to change LED GPIO, addressable pixel count, serial baud, or enable `bad_priority_demo`. If the 12 V strip groups multiple LEDs per controller IC, set the pixel count to the addressable count instead of the physical LED package count. The normal priority order is notification, render, receive, fusion, stale monitor, then metrics. The demo mode raises metrics priority to make render jitter and notification latency easier to compare in a report.

To test parsing without live capture, send one compact JSON line from the host:

```bash
cat esp32/sample-packet.jsonl > /dev/ttyACM0
```

See [ESP32 Flashing Setup](docs/esp32-flash-setup.md), [Hardware Setup](docs/hardware-setup.md), [ESP32 Firmware](docs/esp32-firmware.md), and [Real-Time Experiment Guide](docs/realtime-experiment.md) for the full workflow.
