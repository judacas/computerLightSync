# Host Stream

`host/computer_light_sync.py` emits one compact JSON object per line. It can write the full stream to stdout for inspection or the web visualizer, and it can write a smaller ESP32-specific packet to a serial device.

## Requirements

- `python3`
- `grim` for Wayland screenshots
- `hyprctl` for focused monitor detection
- `parecord` for PipeWire/PulseAudio monitor audio
- `makoctl` and `dbus-monitor` for notification state

The script has no Python package dependencies.

## Basic Commands

Print JSON lines to stdout:

```bash
./host/computer_light_sync.py
```

Print one packet and exit:

```bash
./host/computer_light_sync.py --once
```

Send packets to an ESP32 over USB serial:

```bash
./host/computer_light_sync.py --sample-rate 30 --serial /dev/ttyACM0 --baud 115200
```

If this is the first hardware run, see [ESP32 Flashing Setup](esp32-flash-setup.md)
and [Hardware Setup](hardware-setup.md).

Run the local browser visualizer:

```bash
./host/visualize_stream.py
```

Pass stream options to the visualizer after `--`:

```bash
./host/visualize_stream.py -- --sample-rate 30 --monitor DP-1 --grim-scale 0.08
```

## Payload Shape

Each line is compact JSON with this shape:

```json
{
  "ts": 1777670862.046604,
  "video": {
    "source": "grim",
    "captured_at": 1777670861.99,
    "width": 192,
    "height": 108,
    "avg": [32, 64, 128],
    "border": {
      "top": [[0, 0, 0]],
      "right": [[0, 0, 0]],
      "bottom": [[0, 0, 0]],
      "left": [[0, 0, 0]]
    }
  },
  "audio": {
    "level": 0.05,
    "peak": 0.2,
    "source": "parecord-monitor-rms"
  },
  "notifications": {
    "active": 0,
    "recent": 0,
    "source": "makoctl+dbus-monitor"
  },
  "errors": {}
}
```

The ESP32 firmware only depends on:

- `ts`
- `video.avg`
- `audio.level`
- `audio.peak`
- `notifications.active`
- `notifications.recent`

Other fields are useful for local inspection and the browser visualizer.

## Rate Controls

- `--sample-rate`: sets output, audio, and video rates unless individually overridden.
- `--fps`: JSON output rate.
- `--audio-fps`: RMS/peak audio update rate.
- `--video-fps`: screenshot/color update rate.
- `--audio-pcm-rate`: PCM capture rate in Hz.
- `--audio-latency-ms`: requested `parecord` latency.

For the ESP32 report runs, start at:

```bash
./host/computer_light_sync.py --sample-rate 30 --serial /dev/ttyACM0 --baud 115200
```

For host stress testing, try `--sample-rate 60` after the 30 Hz path works reliably.

## Serial Mode

`--serial` writes a reduced newline-delimited JSON packet so the default `115200` baud link can sustain the documented 30 Hz workflow. Stdout mode keeps the full payload with border swatches and errors for visualization and debugging.

Serial packets have this shape:

```json
{
  "ts": 1777670862.046604,
  "video": {
    "avg": [32, 64, 128]
  },
  "audio": {
    "level": 0.05,
    "peak": 0.2
  },
  "notifications": {
    "active": 0,
    "recent": 0
  }
}
```

The default baud is `115200`. Higher rates such as `921600` are supported by the host script, but should only be used after the ESP32 firmware is configured to the same baud and the 115200 path is stable.

## Monitor Selection

The default `--monitor focused` asks Hyprland for the currently focused monitor and passes that specific output to `grim`. If Hyprland monitor discovery fails, the script reports a video error instead of silently capturing the full desktop. Use `--monitor all` when full-desktop capture is intentional.

## Validation

Run the parser self-test:

```bash
./host/computer_light_sync.py --self-test
```

Verify stdout mode:

```bash
./host/computer_light_sync.py --no-video --no-audio --no-notifications --once
```

In restricted shells without Wayland, PipeWire, or DBus access, live capture may report errors. Run live capture from the real Hyprland session.
