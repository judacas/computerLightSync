# Hardware Setup

This file covers the hardware used for the ESP32-S3 ambient lighting build and
the basic wiring needed before flashing firmware.

## Test Environment

The host-side capture path was developed and tested on this desktop
environment:

- Device: Victus by HP Gaming Laptop 15-fb0xxx
- OS: Omarchy 3.3.3
- Kernel: Linux 7.0.3-arch1-1
- Desktop: Hyprland 0.54.3 on Wayland
- CPU: AMD Ryzen 7 5800H with Radeon Graphics, 8 cores / 16 threads
- GPU: NVIDIA GeForce RTX 3050 Ti Mobile; AMD Radeon Vega integrated graphics
- Memory: 30 GiB total RAM, 15 GiB swap
- Displays:
  - 2560x1440, 27", 75 Hz
  - 1080x1920, 22", 60 Hz
  - 1920x1080, 15", 144 Hz, 1.25x scale

## Parts

- WESIRI 10 Pairs 3-pin JST SM Female/Male Connectors, 15cm 22AWG Wire for WS2812B/WS2812/WS2811/SK6812 LED strip light
  - https://www.amazon.com/dp/B0BW777LBK

- ESP32-S3-DevKitC-1 Board, 2-Pack WROOM-1-N16R8 ESP32-S3 development board with WiFi and Bluetooth 5.0
  - https://www.amazon.com/dp/B0FPLSQZWF

- 12V 10A Power Adapter, 120W universal travel charger with 5.5x2.5mm DC output jack
  - https://www.amazon.com/dp/B0D76DSBYK

- BTF-LIGHTING SK6812 RGBW LED strip, DC12V, 16.4ft, 60LED/m, white PCB
  - https://www.amazon.com/dp/B0DMS5RDQW

- Todiys 74AHCT125 quad bus buffer gates IC, 10 pcs DIP-14
  - https://www.amazon.com/dp/B08GJF43N3

## Wiring Overview

The main electrical rules are:

- Power the LED strip from the external 12 V adapter.
- Power the ESP32-S3 board from USB.
- Connect all grounds together: ESP32 GND, strip GND, and power-supply GND.
- Route the LED data line through the 74AHCT125 level shifter before it reaches
  the strip.

The documented default data pin is GPIO `18`, and the firmware expects the
SK6812 RGBW strip on that pin unless you change it in `idf.py menuconfig`.

## Connection Steps

1. Leave power disconnected while wiring.
2. Connect the 12 V adapter to the strip power input.
3. Connect the adapter ground to the strip ground.
4. Connect ESP32 GND to the same ground point as the strip and power supply.
5. Feed the ESP32 data GPIO into a 74AHCT125 input.
6. Connect the 74AHCT125 output to the strip data input.
7. Power the 74AHCT125 from the same 5 V logic rail used for the strip data
   side, if your breakout or wiring scheme provides one.
8. Power the ESP32-S3 board from USB, not from the LED strip supply.

If the strip has a directional arrow or labeled input end, use the data-input
end, not the output end.

## First Bring-Up

For the first power-on, start with a short section of strip or a small LED count
so you can verify the wiring before driving the full strip.

Recommended order:

- Flash the standalone full-on LED test.
- Set `LIGHT_SYNC_LED_COUNT=10` or another small number first.
- Confirm that the first connected LED package lights up.
- Increase the LED count only after the power, ground, and data path are
  confirmed.

The full strip is 300 physical LED packages at 60 LED/m across 16.4 ft. If the
strip groups multiple packages behind one controller IC, use the addressable
count in firmware instead of the physical package count.

## Firmware-Relevant Defaults

- ESP-IDF target: `esp32s3`
- Board serial device to try first: `/dev/ttyACM0`
- LED model: `SK6812`
- LED pixel format: `GRBW`
- LED data GPIO: `18`, through the 74AHCT125 level shifter
- Default LED count: `300` physical LED packages for the full 16.4 ft strip at
  60 LED/m

If the 12 V strip groups multiple LED packages behind one controller IC, set
`LIGHT_SYNC_LED_COUNT` to the addressable controller count in
`idf.py menuconfig`.
