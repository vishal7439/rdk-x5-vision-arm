#!/usr/bin/env python3
"""Stage 1 / Challenge 2 - first motion: open and close the M1 gripper servo.

Only the M1 channel is driven; the other four servos are left alone.
  python3 stage1/04_gripper_test.py               (3 cycles)
  python3 stage1/04_gripper_test.py --cycles 5
  python3 stage1/04_gripper_test.py --dry-run     (no hardware, just prints pulses)
Power the servos from their own 5-6 V supply into the PCA9685 V+ terminal,
with its ground joined to the RDK X5 ground. Never from the board's 5 V pin.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib.config import load_arm_config  # noqa: E402
from armlib.logutil import Tee, evidence_path  # noqa: E402
from armlib.servos import Arm  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cycles', type=int, default=3)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    cfg = load_arm_config()
    m1 = cfg['joints']['m1']
    closed, opened = cfg['gripper']['closed_deg'], cfg['gripper']['open_deg']
    with Tee(evidence_path('stage1', 'gripper_test.txt')):
        arm = Arm(cfg, dry_run=a.dry_run)
        if a.dry_run:
            print('Dry run: no I2C, pulses are only printed')
        else:
            print('PCA9685 on /dev/i2c-%s at 0x%02X, %.1f Hz' % (arm.pca.bus_no, arm.pca.address, arm.pca.freq))
        print('Gripper M1 on channel %d: closed %s deg, open %s deg' % (m1['channel'], closed, opened))
        ch = m1['channel']
        try:
            for c in range(1, a.cycles + 1):
                for name, deg in (('open', opened), ('close', closed)):
                    steps = 25
                    start = closed if name == 'open' else opened
                    for i in range(1, steps + 1):          # 0.5 s glide
                        d = start + (deg - start) * i / steps
                        arm.pca.set_pulse_us(ch, arm.pulse_us('m1', d))
                        time.sleep(0.02)
                    print('cycle %d: %-5s -> %4.1f deg = %4.0f us' % (c, name, deg, arm.pulse_us('m1', deg)))
                    time.sleep(0.6)
        except KeyboardInterrupt:
            print('stopped by Ctrl+C')
        finally:
            arm.pca.off(ch)
            arm.close()
            print('M1 released (no pulses). Done.')


if __name__ == '__main__':
    main()
