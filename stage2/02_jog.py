#!/usr/bin/env python3
"""Stage 2 - move each joint from the keyboard, and teach poses.

  1..5        pick a joint (1 = M1 gripper ... 5 = M5 base)
  UP / +      move the joint up by one step       DOWN / -   down by one step
  LEFT/RIGHT  smaller / bigger step (1, 2, 5, 10 deg)
  o / c       open / close the gripper
  h / p       home pose / photo pose
  t           teach: save this pose under a name (config/poses/taught.json)
  i           print the pose and the grip point
  r           release (all servos limp)      q   quit (goes to park, then releases)
Every move is checked against the joint limits and the CAD safety rules first.
  python3 stage2/02_jog.py            (--dry-run to try it without hardware)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib import kinematics as kin  # noqa: E402
from armlib.config import CONFIG_DIR, JOINT_ORDER, load_arm_config, load_json, save_json  # noqa: E402
from armlib.keys import RawKeys  # noqa: E402
from armlib.servos import Arm, UnsafeMove  # noqa: E402

TAUGHT = os.path.join(CONFIG_DIR, 'poses', 'taught.json')
STEPS = [1, 2, 5, 10]


def show(arm, sel, step):
    s = arm.state
    p = kin.tcp(s)
    print('  ' + '  '.join('%s%s %6.1f' % ('>' if n == sel else ' ', n.upper(), s[n]) for n in JOINT_ORDER)
          + '   grip x %4.0f y %4.0f z %4.0f mm   step %d' % (p[0], p[1], p[2], step))


def save_pose(arm, keys):
    keys.__exit__()                       # normal typing for the name
    try:
        name = input('\nName for this pose (e.g. above_pick, pick, lift, above_bin): ').strip()
    finally:
        keys.__enter__()
    if not name:
        print('  not saved')
        return
    poses = load_json(TAUGHT) if os.path.isfile(TAUGHT) else {}
    poses[name] = {n: round(arm.state[n], 1) for n in JOINT_ORDER}
    save_json(TAUGHT, poses)
    print('  saved "%s" in %s' % (name, TAUGHT))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    cfg = load_arm_config()
    print(__doc__)
    print('Hold the arm near the home pose (upper arm a little up, forearm pointing down).')
    input('Servo power ON, then press Enter. The arm will go to home... ')
    arm = Arm(cfg, dry_run=a.dry_run)
    arm.command(cfg['poses']['home'])
    sel, si = 'm4', 2
    show(arm, sel, STEPS[si])
    try:
        with RawKeys() as keys:
            while True:
                k = keys.get(0.2)
                if k is None:
                    continue
                if k == 'q':
                    break
                if arm.released and k != 'h':
                    print('  servos are released - press h to take control (the arm jumps to home)')
                    continue
                target = None
                if len(k) == 1 and k in '12345':
                    sel = 'm' + k
                elif k in ('UP', '+', '='):
                    target = {sel: arm.state[sel] + STEPS[si]}
                elif k in ('DOWN', '-', '_'):
                    target = {sel: arm.state[sel] - STEPS[si]}
                elif k == 'LEFT':
                    si = max(0, si - 1)
                elif k == 'RIGHT':
                    si = min(len(STEPS) - 1, si + 1)
                elif k == 'o':
                    target = {'m1': cfg['gripper']['open_deg']}
                elif k == 'c':
                    target = {'m1': cfg['gripper']['closed_deg']}
                elif k == 'h':
                    target = cfg['poses']['home']
                elif k == 'p':
                    target = cfg['poses']['photo']
                elif k == 'i':
                    print('  pose:', {n: round(arm.state[n], 1) for n in JOINT_ORDER})
                elif k == 't':
                    save_pose(arm, keys)
                elif k == 'r':
                    arm.release()
                    print('  released')
                    continue
                if target is not None:
                    try:
                        arm.move_to(target)
                    except UnsafeMove as e:
                        print('  refused: %s' % e)
                show(arm, sel, STEPS[si])
    finally:
        try:
            if not arm.released:
                arm.move_to(cfg['poses']['park'])
        except UnsafeMove as e:
            print('park refused: %s' % e)
        arm.release()
        arm.close()
        print('Servos released. Bye.')


if __name__ == '__main__':
    main()
