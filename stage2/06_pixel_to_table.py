#!/usr/bin/env python3
"""Stage 2 - test the calibration: pixel -> table position (mm).

  python3 stage2/06_pixel_to_table.py --pixel 960 540
  python3 stage2/06_pixel_to_table.py --aruco
        takes a photo and prints the table position of every ArUco marker it sees.
        Put test marker ID 4 anywhere, measure its centre with a ruler, compare.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib import calib  # noqa: E402
from armlib.logutil import Tee, evidence_path  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--pixel', nargs=2, type=float, metavar=('U', 'V'))
    ap.add_argument('--aruco', action='store_true')
    ap.add_argument('--image', help='use this photo instead of taking one (with --aruco)')
    a = ap.parse_args()
    try:
        to_mm = calib.PixelToTable()
    except FileNotFoundError:
        print('No config/table_calib.json yet. Run stage2/05_calibrate_camera.py first.')
        return 1
    print('Calibration from %s, fit error %.2f mm' % (to_mm.meta['created'], to_mm.meta['rms_error_mm']))
    if a.pixel:
        x, y = to_mm(*a.pixel)
        print('pixel (%.0f, %.0f) -> table x %.1f mm, y %.1f mm  (%.0f mm from the base)'
              % (a.pixel[0], a.pixel[1], x, y, math.hypot(x, y)))
        return 0
    if a.aruco:
        import cv2
        if a.image:
            img = cv2.imread(a.image)
        else:
            from armlib.camera import capture
            img = capture(evidence_path('stage2', 'aruco_test.jpg'))
        h, w = img.shape[:2]
        found = calib.detect_aruco(img, ids_wanted=range(10))
        with Tee(evidence_path('stage2', 'pixel_to_table.txt')):
            if not found:
                print('No markers found.')
            for i, (u, v) in sorted(found.items()):
                x, y = to_mm(u, v, w, h)
                print('ID %d at pixel (%6.1f, %6.1f) -> table x %6.1f mm, y %6.1f mm' % (i, u, v, x, y))
        return 0
    ap.print_help()
    return 1


if __name__ == '__main__':
    sys.exit(main())
