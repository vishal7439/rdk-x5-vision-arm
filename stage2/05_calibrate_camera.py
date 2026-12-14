#!/usr/bin/env python3
"""Stage 2 - camera-to-table calibration: turn a camera pixel into a table position.

1. Print assets/aruco_markers_A4.pdf at 100 % scale. Check the 50 mm bar with a ruler.
2. Cut out markers 0, 1, 2, 3 and tape them flat with their CENTRES here
   (mm from the centre of the base disc, x = forward, y = to the arm's left):
        ID 3 ( 260,  100 )      ID 0 ( 180,  100 )        <- left side
        ID 2 ( 260, -100 )      ID 1 ( 180, -100 )        <- right side
              far                     near the base
3. Stop any ROS 2 launch that uses the camera, then run:
        python3 stage2/05_calibrate_camera.py
If a marker is not found (or OpenCV has no ArUco), it asks you to type the pixel
position of each mark, read from the grid picture it saves.
Result: config/table_calib.json (used by 06, 07 and the ROS 2 table_mapper node).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402

from armlib import calib  # noqa: E402
from armlib.config import TABLE_CALIB  # noqa: E402
from armlib.logutil import Tee, evidence_path  # noqa: E402

DEFAULT_MM = {0: (180.0, 100.0), 1: (180.0, -100.0), 2: (260.0, -100.0), 3: (260.0, 100.0)}


def ask_xy(prompt):
    while True:
        s = input(prompt).replace(',', ' ').split()
        try:
            return float(s[0]), float(s[1])
        except (ValueError, IndexError):
            print('  type two numbers, like: 812 455')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--image', help='use this 1920x1080 photo instead of taking one')
    ap.add_argument('--manual', action='store_true', help='type all pixel positions yourself')
    a = ap.parse_args()
    import cv2
    print(__doc__)
    if a.image:
        img = cv2.imread(a.image)
        if img is None:
            print('Cannot read %s' % a.image)
            return 1
    else:
        from armlib.camera import capture
        input('Markers in place, camera free, arm out of the picture (photo pose). Press Enter... ')
        img = capture(evidence_path('stage2', 'calib_photo.jpg'))
    h, w = img.shape[:2]
    grid_path = evidence_path('stage2', 'calib_grid.jpg')
    cv2.imwrite(grid_path, calib.draw_grid(img))

    with Tee(evidence_path('stage2', 'calibration.txt')):
        found = {} if a.manual else calib.detect_aruco(img)
        print('Image %dx%d. ArUco markers found: %s' % (w, h, sorted(found) or 'none'))
        px = {}
        for i in range(4):
            if i in found:
                px[i] = found[i]
                print('  ID %d centre at pixel (%.1f, %.1f)' % (i, *found[i]))
            else:
                print('  ID %d not found. Open %s in RDK Studio Files and read its centre.' % (i, grid_path))
                px[i] = ask_xy('  pixel of mark %d (u v): ' % i)
        if input('Use the standard table positions %s? (y/n): ' % DEFAULT_MM).strip().lower() in ('y', 'yes', ''):
            mm = dict(DEFAULT_MM)
        else:
            mm = {i: ask_xy('  table position of mark %d in mm (x y): ' % i) for i in range(4)}

        P = [px[i] for i in range(4)]
        M = [mm[i] for i in range(4)]
        H = calib.fit_homography(P, M)
        rms = calib.save(H, P, M, (w, h), TABLE_CALIB, note='4 ArUco/mark points')
        print('Saved %s   fit error %.2f mm (rms over the 4 marks)' % (TABLE_CALIB, rms))
        if rms > 3:
            print('Error above 3 mm: re-measure the marker positions or check they are flat.')

        # check picture: a 20 mm table grid drawn back onto the photo
        Hinv = np.linalg.inv(H)
        chk = img.copy()
        xs, ys = np.arange(140, 321, 20), np.arange(-160, 161, 20)
        to_px = lambda x, y: tuple(int(round(v)) for v in calib.apply(Hinv, x, y))  # noqa: E731
        for x in xs:
            cv2.line(chk, to_px(x, ys[0]), to_px(x, ys[-1]), (0, 200, 0) if x % 100 else (0, 255, 255), 1)
        for y in ys:
            cv2.line(chk, to_px(xs[0], y), to_px(xs[-1], y), (0, 200, 0) if y % 100 else (0, 255, 255), 1)
        for i in range(4):
            cv2.circle(chk, tuple(int(v) for v in px[i]), 8, (0, 0, 255), 2)
            cv2.putText(chk, 'ID%d %s' % (i, mm[i]), tuple(int(v) + 10 for v in px[i]),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        chk_path = evidence_path('stage2', 'calib_check.jpg')
        cv2.imwrite(chk_path, chk)
        print('Check picture: %s  (the grid lines must sit square on the table, every 20 mm)' % chk_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
