#!/usr/bin/env bash
# Stage 1 / Challenge 2 - find the PCA9685 servo board on I2C.
# Wiring (RDK X5 40-pin): SDA -> pin 3, SCL -> pin 5, VCC -> pin 1 (3.3 V), GND -> pin 6.
# Pins 3 and 5 are I2C bus 5 on the RDK X5. The PCA9685 answers at 0x40.
# Run:  bash stage1/03_i2c_scan.sh
cd "$(dirname "$0")/.." || exit 1
mkdir -p evidence/stage1
LOG="evidence/stage1/$(date +%Y%m%d_%H%M%S)_i2c_scan.txt"
SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"
{
echo "=== I2C scan   $(date '+%Y-%m-%d %H:%M:%S') ==="
echo "Buses: $(ls /dev/i2c-* 2>/dev/null | tr '\n' ' ')"
for b in 5 0; do
  [ -e /dev/i2c-$b ] || continue
  echo "--- bus $b"
  $SUDO i2cdetect -y -r $b
done
if $SUDO i2cdetect -y -r 5 2>/dev/null | grep -q -E "^40: 40"; then
  echo "FOUND: PCA9685 at 0x40 on bus 5 (40-pin header pins 3 and 5)"
else
  echo "No 0x40 on bus 5. Check the 4 wires, then that the PCA9685 VCC is 3.3 V."
fi
} 2>&1 | tee "$LOG"
echo "Saved: $LOG"
