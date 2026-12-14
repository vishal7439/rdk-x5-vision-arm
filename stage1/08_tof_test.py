#!/usr/bin/env python3
"""Stage 1 - sensor bring-up: read the VL53L0X ToF sensor on the gripper.

Wiring (RDK X5 40-pin): VIN -> 3.3 V (pin 1 or 17), GND -> any GND, SDA -> pin 27,
SCL -> pin 28. That is I2C bus 0; the sensor answers at 0x29 (stage1/03_i2c_scan.sh).
Prints the distance about 10 times a second; hold your hand or a box under it and move it.
At the end: how many readings, min / average / max, and how steady it was. Log in evidence/stage1/.
  python3 stage1/08_tof_test.py               (10 s)
  python3 stage1/08_tof_test.py --seconds 30
  python3 stage1/08_tof_test.py --bus 5       (if you wired it to pins 3 and 5 instead)
Nothing moves: only the sensor is used.
"""
import argparse
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib.logutil import Tee, evidence_path  # noqa: E402
from armlib.tof_fusion import load_tof_config  # noqa: E402
from armlib.vl53l0x import VL53L0X, VL53L0XError  # noqa: E402


def bar(mm, max_mm):
    if mm is None:
        return '(nothing in range)'
    n = int(40 * min(mm, max_mm) / max_mm)
    return '#' * n


def main():
    cfg = load_tof_config()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--bus', type=int, default=int(cfg['i2c_bus']))
    ap.add_argument('--seconds', type=float, default=10.0)
    ap.add_argument('--budget-ms', type=int, default=int(cfg['timing_budget_ms']))
    a = ap.parse_args()
    max_mm = float(cfg['max_mm'])
    with Tee(evidence_path('stage1', 'tof_test.txt')):
        print('VL53L0X on /dev/i2c-%d at 0x%02X, timing budget %d ms' % (a.bus, int(cfg['address']), a.budget_ms))
        try:
            s = VL53L0X(bus=a.bus, address=int(cfg['address']), timing_budget_ms=a.budget_ms)
        except (VL53L0XError, OSError) as e:
            print('Could not start the sensor: %s' % e)
            print('Check: SDA -> pin 27, SCL -> pin 28, VIN -> 3.3 V, GND; then bash stage1/03_i2c_scan.sh (0x29 on bus %d)' % a.bus)
            return 1
        print('Sensor ready (ST init and calibration done). Reading for %.0f s ...' % a.seconds)
        got, missing = [], 0
        t0 = time.monotonic()
        last_print = 0.0
        try:
            s.start_continuous()
            while time.monotonic() - t0 < a.seconds:
                mm = s.read_mm(max_mm)
                if mm is None:
                    missing += 1
                else:
                    got.append(mm)
                now = time.monotonic()
                if now - last_print >= 0.1:
                    last_print = now
                    print('%5.1f s  %6s mm  %s' % (now - t0, '-' if mm is None else mm, bar(mm, max_mm)))
        except KeyboardInterrupt:
            print('stopped by Ctrl+C')
        finally:
            s.close()
        total = len(got) + missing
        dt = time.monotonic() - t0
        print('\n%d readings in %.1f s (%.1f per second), %d out of range' % (total, dt, total / max(dt, 1e-3), missing))
        if got:
            print('distance: min %d  average %.0f  max %d mm' % (min(got), statistics.mean(got), max(got)))
            if len(got) > 2:
                print('spread (standard deviation): %.1f mm  (steady target: a few mm is normal)' % statistics.pstdev(got))
        print('RESULT: %s' % ('VL53L0X OK' if got else 'no distance seen - point it at something 3-100 cm away'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
