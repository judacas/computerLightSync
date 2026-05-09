# ESP32 Flashing Setup

Use this guide to prepare a development machine for flashing the ESP32-S3
firmware.

## What This Covers

- Installing and loading ESP-IDF
- Confirming the flash tool is on `PATH`
- Getting access to the serial device
- Flashing the main firmware or the minimal LED test

For the board, strip, power supply, and wiring details, see
[Hardware Setup](hardware-setup.md).
For the firmware-specific build, config, and monitor flow, see
[ESP32 Firmware](esp32-firmware.md).

## Install ESP-IDF

Install ESP-IDF using Espressif's setup instructions for the target operating
system. Before building or flashing, load the ESP-IDF environment in the current
shell. A typical Linux install uses:

```bash
. $HOME/esp/esp-idf/export.sh
```

Verify the tool is available in the same shell:

```bash
idf.py --version
```

## Serial Permissions

The board is expected to appear as `/dev/ttyACM0` first on native-USB
ESP32-S3 boards, or `/dev/ttyUSB0` on USB-UART bridge boards.

Check the device path after plugging in the board:

```bash
ls -l /dev/ttyACM0 /dev/ttyUSB0 2>/dev/null
```

If `idf.py` says the path is not readable, add the user account to the serial
device group for the distribution, then log out and back in. Common Linux
groups are:

- `dialout`
- `uucp`
- `lock`

If the account is already listed in the correct group but the current terminal
still cannot read the serial device, the login session has not picked up the
new group yet. Either log out and back in, or run the flash command through the
active group for the current terminal:

```bash
cd esp32/sk6812_full_on
sg uucp -c 'LIGHT_SYNC_LED_COUNT=10 LIGHT_SYNC_MONITOR=0 ./flash-led-test.sh'
```

## Main Firmware Flash

From the `esp32` project directory:

```bash
cd esp32
idf.py -p /dev/ttyACM0 flash monitor
```

Replace `/dev/ttyACM0` if your board enumerates as a different device.
`idf.py flash` builds automatically, so a separate `idf.py build` is optional.
`monitor` opens the serial console after the flash succeeds.

If flashing hangs at `Connecting.....` or ends with `No serial data received`,
the chip did not enter download mode. Hold `BOOT`, tap `RESET`, then release
`BOOT` while `idf.py flash` is trying to connect.

## Minimal LED Test Flash

If you only want to verify the LED strip and wiring first, use the standalone
bring-up project:

```bash
cd esp32/sk6812_full_on
./flash-led-test.sh
```

That script uses the same ESP-IDF environment and defaults as the main project,
but it flashes a simpler full-on LED test instead of the streaming firmware.
The script can also load `$HOME/esp/esp-idf/export.sh` automatically if
`idf.py` is not already on `PATH`.

## Common Failure Modes

- `idf.py: command not found`: the ESP-IDF export script has not been sourced
  in the current shell.
- `Path '/dev/ttyACM0' is not readable`: your user is not in the correct
  serial group yet or has not logged out and back in after the change.
- `Failed to connect to ESP32-S3: No serial data received`: the board is not
  in bootloader/download mode yet. Retry while holding `BOOT` and tapping
  `RESET`.
- `port busy`: another process, often `idf.py monitor`, is already holding the
  serial device open.
