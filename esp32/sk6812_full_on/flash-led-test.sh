#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

: "${LIGHT_SYNC_PORT:=/dev/ttyACM0}"
: "${LIGHT_SYNC_TARGET:=esp32s3}"
: "${LIGHT_SYNC_LED_GPIO:=18}"
: "${LIGHT_SYNC_LED_COUNT:=300}"
: "${LIGHT_SYNC_MONITOR:=1}"
: "${LIGHT_SYNC_IDF_EXPORT:=$HOME/esp/esp-idf/export.sh}"

if ! command -v idf.py >/dev/null 2>&1; then
    if [ -f "$LIGHT_SYNC_IDF_EXPORT" ]; then
        # shellcheck source=/dev/null
        . "$LIGHT_SYNC_IDF_EXPORT" >/tmp/light-sync-idf-export.log
    fi
fi

if ! command -v idf.py >/dev/null 2>&1; then
    cat >&2 <<EOF
idf.py was not found on PATH, and no ESP-IDF export was loaded.

Open an ESP-IDF shell or source your ESP-IDF export script first:
  . "$LIGHT_SYNC_IDF_EXPORT"

If ESP-IDF is installed elsewhere, point LIGHT_SYNC_IDF_EXPORT at that export.sh.
EOF
    exit 127
fi

cd "$SCRIPT_DIR"

echo "Flashing SK6812 full-on LED test"
echo "  target:    $LIGHT_SYNC_TARGET"
echo "  port:      $LIGHT_SYNC_PORT"
echo "  data gpio: $LIGHT_SYNC_LED_GPIO"
echo "  led count: $LIGHT_SYNC_LED_COUNT"

if [ ! -f sdkconfig ] || ! grep -q "^CONFIG_IDF_TARGET=\"$LIGHT_SYNC_TARGET\"$" sdkconfig; then
    idf.py set-target "$LIGHT_SYNC_TARGET"
fi

if [ ! -r "$LIGHT_SYNC_PORT" ]; then
    cat >&2 <<EOF
$LIGHT_SYNC_PORT exists but is not readable by this shell.

On this machine the ESP32 serial device is owned by root:uucp. If your user was
recently added to uucp, log out and back in so new terminals inherit the group.
For this terminal only, retry through sg:
  sg uucp -c 'LIGHT_SYNC_LED_COUNT=$LIGHT_SYNC_LED_COUNT LIGHT_SYNC_MONITOR=$LIGHT_SYNC_MONITOR ./flash-led-test.sh'
EOF
    exit 1
fi

if [ "$LIGHT_SYNC_MONITOR" = "0" ]; then
    idf.py -p "$LIGHT_SYNC_PORT" flash
else
    idf.py -p "$LIGHT_SYNC_PORT" flash monitor
fi
