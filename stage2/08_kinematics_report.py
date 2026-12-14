#!/usr/bin/env python3
"""Stage 2 - kinematics report (no hardware): named poses, IK for the
calibration marks, and a map of where the gripper reaches on the table.
  python3 stage2/08_kinematics_report.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib import kinematics as kin, safety  # noqa: E402
from armlib.config import load_arm_config  # noqa: E402
from armlib.logutil import Tee, evidence_path  # noqa: E402


def main():
    cfg = load_arm_config()
    acc = safety.accept_fn(cfg)
    with Tee(evidence_path('stage2', 'kinematics_report.txt')):
        print('Named poses -> grip point (mm)')
        for name, j in cfg['poses'].items():
            p = kin.tcp(j)
            print('  %-6s %s -> (%.1f, %.1f, %.1f)  safe: %s' % (name, j, *p, not safety.problems(j, cfg)))
        print('\nIK for the calibration marks at z = 15 mm')
        for x, y in ((180, 100), (180, -100), (260, -100), (260, 100)):
            j = kin.ik((x, y, 15.0), accept=acc)
            print('  (%4d, %4d) -> M5 %6.1f  M4 %6.1f  M3 %6.1f' % (x, y, j['m5'], j['m4'], j['m3']))
        print('\nReach map at z = 15 mm  (# reachable, - not, . too close to the base)')
        ys = list(range(-200, 201, 25))
        print('  x\\y ' + ''.join('%5d' % y for y in ys))
        for x in range(100, 321, 20):
            row = ''
            for y in ys:
                if math.hypot(x, y) < cfg['rules'].get('min_reach_mm', 150):
                    row += '    .'
                    continue
                try:
                    kin.ik((x, y, 15.0), accept=acc)
                    row += '    #'
                except kin.IKError:
                    row += '    -'
            print('%5d ' % x + row)


if __name__ == '__main__':
    main()
