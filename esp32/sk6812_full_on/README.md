# SK6812 Full-On Test

Minimal ESP32-S3 LED strip test. It initializes the documented SK6812 RGBW
strip and turns every configured LED package on at full-brightness RGBW white.

Before flashing this test, see [ESP32 Flashing Setup](../../docs/esp32-flash-setup.md)
and [Physical Materials](../../docs/physical-materials.md) for the host setup
and wiring steps.

This project is intentionally separate from the main streaming firmware so it
can be used only to verify power, ground, level shifting, data direction, and
the first physical LED connection.

Defaults match [Physical Materials](../../docs/physical-materials.md):

- ESP-IDF target: `esp32s3`
- Board port: `/dev/ttyACM0`
- LED model: `SK6812`
- LED pixel format: `GRBW`
- LED data GPIO: `18`
- LED count: `300`

Wire the documented strip with external 12 V power, and connect ESP32 GND to the
strip power-supply GND. Use the 74AHCT125 level shifter for the data line. See
[Physical Materials](../../docs/physical-materials.md) for the full wiring
layout.

Full-brightness RGBW can draw a lot of current. Do not power the strip from the
ESP32. For first bring-up, it is reasonable to flash a smaller count first:

```sh
cd esp32/sk6812_full_on
LIGHT_SYNC_LED_COUNT=10 ./flash-led-test.sh
```

Flash the documented full-strip default:

```sh
cd esp32/sk6812_full_on
./flash-led-test.sh
```

Useful overrides:

```sh
LIGHT_SYNC_PORT=/dev/ttyUSB0 ./flash-led-test.sh
LIGHT_SYNC_LED_GPIO=17 LIGHT_SYNC_LED_COUNT=60 ./flash-led-test.sh
LIGHT_SYNC_MONITOR=0 ./flash-led-test.sh
```

Equivalent manual commands:

```sh
cd esp32/sk6812_full_on
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

If `idf.py` is not found, open an ESP-IDF shell or source the ESP-IDF export
script first. For a complete host-side checklist, see
[ESP32 Flashing Setup](../../docs/esp32-flash-setup.md).
