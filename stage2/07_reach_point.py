#!/usr/bin/env python3
"""Stage 2 - camera -> table -> inverse kinematics -> arm, end to end.

  python3 stage2/07_reach_point.py --xy 220 -60            hover over a table point
  python3 stage2/07_reach_point.py --xy 220 -60 --touch    come down to it, then back up
  python3 stage2/07_reach_point.py --aruco 4 --touch       find test marker ID 4 with
        the camera, turn its pixel into mm, and point the gripper at it
Add --dry-run to see the joint angles without moving.
"""
import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib import calib, kinematics as kin  # noqa: E402
from armlib.config import load_arm_config  # noqa: E402
from armlib.logutil import Tee, evidence_path  # noqa: E402
from armlib.motion import move_line, solve  # noqa: E402
from armlib.servos import Arm, UnsafeMove  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--xy', nargs=2, type=float, metavar=('X', 'Y'))
    ap.add_argument('--aruco', type=int, metavar='ID')
    ap.add_argument('--z', type=float, default=15.0, help='grip height when touching (mm)')
    ap.add_argument('--hover', type=float, default=60.0, help='hover height (mm)')
    ap.add_argument('--touch', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    cfg = load_arm_config()
    if a.aruco is not None:
        import cv2  # noqa: F401
        from armlib.camera import capture
        to_mm = calib.PixelToTable()
        input('Arm in the photo pose or out of the picture, camera free. Press Enter... ')
        img = capture(evidence_path('stage2', 'reach_photo.jpg'))
        found = calib.detect_aruco(img, ids_wanted=(a.aruco,))
        if a.aruco not in found:
            print('Marker ID %d not found in the photo.' % a.aruco)
            return 1
        u, v = found[a.aruco]
        x, y = to_mm(u, v, img.shape[1], img.shape[0])
        print('Camera: ID %d at pixel (%.0f, %.0f) -> table (%.1f, %.1f) mm' % (a.aruco, u, v, x, y))
    elif a.xy:
        x, y = a.xy
    else:
        ap.print_help()
        return 1

    with Tee(evidence_path('stage2', 'reach_point.txt')):
        arm = Arm(cfg, dry_run=a.dry_run)
        try:
            arm.state = dict(cfg['poses']['home'])     # plan from home
            for z in ([a.hover, a.z] if a.touch else [a.hover]):
                j = solve(arm, (x, y, z))
                print('target (%.0f, %.0f, %.0f) mm, %.0f mm from the base -> M5 %.1f  M4 %.1f  M3 %.1f'
                      % (x, y, z, math.hypot(x, y), j['m5'], j['m4'], j['m3']))
            arm.state = None
            if a.dry_run or input('Move the arm? (y/n): ').strip().lower() in ('y', 'yes'):
                arm.command(cfg['poses']['home'])
                time.sleep(1.0)
                move_line(arm, (x, y, a.hover))
                if a.touch:
                    move_line(arm, (x, y, a.z))
                    time.sleep(1.0)
                    move_line(arm, (x, y, a.hover))
                p = kin.tcp(arm.state)
                print('grip point reached (%.1f, %.1f, %.1f) mm' % tuple(p))
                time.sleep(1.0)
                arm.move_to(cfg['poses']['home'])
        except (kin.IKError, UnsafeMove) as e:
            print('Cannot go there: %s' % e)
            print('The arm reaches table points about 180-285 mm from the base centre.')
        except KeyboardInterrupt:
            print('stopped by Ctrl+C')
        finally:
            arm.release()
            arm.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
