#!/usr/bin/env python3
"""Stage 2 - sweep every joint as far as the safety rules allow, and log it.

From home, each joint moves in 5 deg steps one way until the next step would
break a limit or a rule (forearm above level, fingers near the table, grip point
too close to the base, camera stand), then the other way, then back to home.
The table of safe ranges is saved in evidence/stage2/ (good for the docs).
  python3 stage2/03_sweep_test.py         (--dry-run: no hardware)
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib import safety  # noqa: E402
from armlib.config import load_arm_config  # noqa: E402
from armlib.logutil import Tee, evidence_path  # noqa: E402
from armlib.servos import Arm, UnsafeMove  # noqa: E402

ORDER = ('m1', 'm2', 'm5', 'm3', 'm4')


def edge(cfg, start, joint, sign, step=5.0):
    """Last safe angle going one way from `start` (checked without moving)."""
    j = dict(start)
    while True:
        nxt = dict(j)
        nxt[joint] = j[joint] + sign * step
        bad = safety.problems(nxt, cfg)
        if bad:
            return j[joint], bad[0]
        j = nxt


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--speed', type=float, default=30.0, help='deg/s')
    a = ap.parse_args()
    cfg = load_arm_config()
    home = dict(cfg['poses']['home'])
    input('Arm near home, servo power ON, keep hands clear. Press Enter to start... ')
    with Tee(evidence_path('stage2', 'sweep_test.txt')):
        arm = Arm(cfg, dry_run=a.dry_run)
        rows = []
        try:
            arm.command(home)
            time.sleep(1.0)
            for n in ORDER:
                lo, why_lo = edge(cfg, home, n, -1)
                hi, why_hi = edge(cfg, home, n, +1)
                print('%-20s safe %6.1f .. %6.1f deg' % (cfg['joints'][n]['label'], lo, hi))
                for target in (hi, lo, home[n]):
                    arm.move_to({n: target}, a.speed)
                    time.sleep(0.4)
                rows.append((cfg['joints'][n]['label'], lo, why_lo, hi, why_hi))
        except (UnsafeMove, KeyboardInterrupt) as e:
            print('stopped: %s' % e)
        finally:
            arm.release()
            arm.close()
        print('\nJoint ranges from home (5 deg steps), and what stopped each end:')
        print('| Joint | Low (deg) | Stopped by | High (deg) | Stopped by |')
        print('| --- | --- | --- | --- | --- |')
        for r in rows:
            print('| %s | %.0f | %s | %.0f | %s |' % r)


if __name__ == '__main__':
    main()
