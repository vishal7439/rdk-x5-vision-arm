#!/usr/bin/env python3
"""Convert an NV12 .yuv frame (from the official camera dump sample) to JPEG.
  python3 stage1/yuv_to_jpg.py frame.yuv -w 1920 -h 1080 [-o frame.jpg]"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('yuv')
    ap.add_argument('-w', type=int, default=1920)
    ap.add_argument('-h', type=int, default=1080)
    ap.add_argument('-o')
    ap.add_argument('--help', action='help')
    a = ap.parse_args()
    import cv2
    from armlib.camera import nv12_to_bgr
    with open(a.yuv, 'rb') as f:
        bgr = nv12_to_bgr(f.read(), a.w, a.h)
    out = a.o or os.path.splitext(a.yuv)[0] + '.jpg'
    cv2.imwrite(out, bgr)
    print('Saved %s (%dx%d)' % (out, a.w, a.h))


if __name__ == '__main__':
    main()
