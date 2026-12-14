#!/usr/bin/env python3
"""Stage 1 / Challenge 2 - Sensor Explorer: the IMX219 over MIPI CSI.

Takes one photo of the table and saves it in evidence/stage1/.
  python3 stage1/02_camera_photo.py            (1920x1080)
  python3 stage1/02_camera_photo.py --out table.jpg
Stop any ROS 2 camera launch first: only one program can use the camera.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from armlib.logutil import evidence_path  # noqa: E402

FALLBACK = """
Could not open the camera from Python. Try the official sample, then convert:
  cd /app/pydev_demo/08_mipi_camera_sample
  python3 02_mipi_camera_dump.py -f 30 -c 1 -w 1920 -h 1080
  python3 {here}/yuv_to_jpg.py <the .yuv file it saved> -w 1920 -h 1080
If that also fails: power off, reseat the camera ribbon (contacts the right way),
power on, and run  sudo dmesg | grep -i -E "imx219|mipi|csi"  to see the error.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--width', type=int, default=1920)
    ap.add_argument('--height', type=int, default=1080)
    ap.add_argument('--out', help='output image (default: evidence/stage1/<time>_camera.jpg)')
    a = ap.parse_args()
    out = a.out or evidence_path('stage1', 'camera.jpg')
    try:
        import cv2
        from armlib.camera import capture
        t0 = time.time()
        img = capture(out, a.width, a.height)
        dt = time.time() - t0
    except Exception as e:
        print('ERROR: %s' % e)
        print(FALLBACK.format(here=os.path.dirname(os.path.abspath(__file__))))
        return 1
    h, w = img.shape[:2]
    print('Camera : IMX219 over MIPI CSI (hobot_vio libsrcampy)')
    print('Frame  : %d x %d, mean brightness %.0f / 255' % (w, h, float(img.mean())))
    print('Saved  : %s  (%.1f s including camera start)' % (out, dt))
    if img.mean() < 15:
        print('The picture is almost black: check the lens cap and the room light.')
    print('Open it in RDK Studio Files (right-click > Download) for your Stage 1 sensor proof.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
