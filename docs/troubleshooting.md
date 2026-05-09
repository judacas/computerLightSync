# Troubleshooting

## Host Stream Prints Errors

Run the stream from the real Hyprland session. Restricted shells may not have access to Wayland, PipeWire, or DBus sockets.

Check individual capture paths:

```bash
grim -t ppm - | head -c 2
hyprctl monitors -j
parecord --device=@DEFAULT_MONITOR@ --raw --format=s16le --rate 48000 --channels 1 | head -c 16
makoctl list -j
```

If the error says `focused monitor unavailable from hyprctl`, either run from the real Hyprland session, pass a concrete output name such as `--monitor DP-1`, or use `--monitor all` when full-desktop capture is intended.

## Serial Permission Denied

Check the device path and permissions:

```bash
ls -l /dev/ttyUSB0 /dev/ttyACM0 2>/dev/null
```

On many Linux systems the user must be in the `dialout`, `uucp`, or `lock` group. Log out and back in after changing groups.

## No ESP32 Build Command

If `idf.py` is not found, the ESP-IDF environment has not been loaded in the shell. Source the ESP-IDF export script, then retry:

```bash
. $IDF_PATH/export.sh
cd esp32
idf.py build
```

For a complete host-side setup checklist, see [ESP32 Flashing Setup](esp32-flash-setup.md).

## Host And Firmware Do Not Communicate

Confirm both sides use the same baud:

```bash
./host/computer_light_sync.py --sample-rate 30 --serial /dev/ttyACM0 --baud 115200
```

In firmware config, check `Computer Light Sync` > `LIGHT_SYNC_UART_BAUD`.

Also confirm only one program owns the serial port. Stop `idf.py monitor` before using the same serial device for host streaming if the monitor keeps the port open.

## LEDs Stay In Fallback

Fallback means the firmware has not processed a packet in more than 500 ms.

Steps:

1. Send the sample packet:

   ```bash
   cat esp32/sample-packet.jsonl > /dev/ttyACM0
   ```

2. Watch the ESP32 monitor for `packets_per_s`.
3. Verify the LED data wire is on the configured GPIO.
4. Verify the strip has enough external 12 V power and a shared ground with the ESP32-S3.
5. Verify the data line goes through the 74AHCT125 level shifter so the strip receives a 5 V data signal.

## Colors Look Wrong

The documented strip is SK6812 RGBW. The firmware configures `LED_PIXEL_FORMAT_GRBW` and writes pixels with `led_strip_set_pixel_rgbw`. If only RGB channels respond, or the white channel behaves like a color channel, confirm the strip is wired to the SK6812 RGBW data input and that `esp32/main/main.c` still uses `LED_MODEL_SK6812`.

## Notifications Do Not Trigger

The host uses Mako plus DBus notification observation. Verify both paths:

```bash
makoctl list -j
notify-send "Light sync test" "hello"
```

The firmware triggers notification override when `notifications.recent` rises or `notifications.active > 0`.

## Metrics Are Noisy

Some jitter is expected because SK6812 RGBW refresh and serial parsing share the MCU. Compare runs using the same pixel count, host sample rate, and baud rate.

For report collection, capture at least 30 seconds per mode and compare `max_render_jitter_us`, `notification_latency_us`, and `missed_render_deadlines`.
