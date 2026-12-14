#!/usr/bin/env python3
"""Stage 2 - centre every servo BEFORE you fit the horns.

Each servo goes to its centre pulse (servo_center_deg in config/arm.json, 90 deg).
While they hold there, fit each horn so the joint sits in this position:
  M5 base       arm pointing straight forward
  M4 shoulder   upper arm 40 deg above level
  M3 elbow      forearm straight in line with the upper arm
  M2 wrist      gripper plate level
  M1 gripper    fingers parallel (closed)
  python3 stage2/01_center_servos.py            (--dry-run to only print)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib.config import JOINT_ORDER, load_arm_config  # noqa: E402
from armlib.pca9685 import PCA9685  # noqa: E402

FIT = {'m5': 'arm pointing straight forward', 'm4': 'upper arm 40 deg above level',
       'm3': 'forearm straight in line', 'm2': 'gripper plate level', 'm1': 'fingers parallel (closed)'}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    print(__doc__)
    print('With the horns ON, this pose lifts the arm above level and can hit the camera stand.')
    if input('Type HORNS OFF to continue: ').strip().upper() != 'HORNS OFF':
        print('Stopped. Nothing moved.')
        return 1
    cfg = load_arm_config()
    p = cfg['pca9685']
    pca = PCA9685(p.get('i2c_bus', 'auto'), p.get('address', 0x40), p.get('pwm_freq_hz', 50),
                  p.get('osc_hz', 25e6), dry_run=a.dry_run)
    try:
        for n in JOINT_ORDER:
            jc = cfg['joints'][n]
            us = jc['min_us'] + (jc['max_us'] - jc['min_us']) * jc['servo_center_deg'] / jc['travel_deg']
            pca.set_pulse_us(jc['channel'], us)
            print('%-20s channel %d -> %4.0f us   fit the horn with the %s' % (jc['label'], jc['channel'], us, FIT[n]))
        input('\nServos are holding the centre. Fit the horns, then press Enter to release them...')
    finally:
        pca.all_off()
        pca.close()
        print('All servos released.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
