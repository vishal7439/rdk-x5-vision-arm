"""MIPI camera (IMX219) capture on the RDK X5 through hobot_vio's libsrcampy.

get_img() returns NV12 bytes; we turn them into a BGR numpy image for OpenCV.
If this module cannot open the camera on your image, stage1/02_camera_photo.py
tells you how to use the official dump sample instead.
"""
import time

import numpy as np


def _srcampy():
    try:
        from hobot_vio import libsrcampy
        return libsrcampy
    except ImportError:
        from hobot_vio_rdkx5 import libsrcampy   # some RDK X5 images use this name
        return libsrcampy


def nv12_to_bgr(buf, width, height):
    import cv2
    arr = np.frombuffer(buf, dtype=np.uint8)
    need = width * height * 3 // 2
    if arr.size < need:
        raise ValueError('frame has %d bytes, expected %d for %dx%d NV12' % (arr.size, need, width, height))
    return cv2.cvtColor(arr[:need].reshape(height * 3 // 2, width), cv2.COLOR_YUV2BGR_NV12)


class MipiCamera:
    def __init__(self, width=1920, height=1080, fps=30, log=print):
        self.w, self.h, self.fps = width, height, fps
        self.log = log
        self.cam = None

    def open(self):
        from .service import check_free
        check_free('camera')                # the rdk-arm service may already use it
        src = _srcampy()
        tries = [
            (0, -1, self.fps, self.w, self.h),
            (0, -1, -1, self.w, self.h),
            (0, -1, self.fps, [self.w], [self.h]),
        ]
        for args in tries:
            cam = src.Camera()
            try:
                ret = cam.open_cam(*args)
            except Exception as e:     # wrong argument types on this image
                self.log('open_cam%s failed: %s' % (args, e))
                continue
            if ret == 0:
                self.cam = cam
                time.sleep(1.0)        # let exposure settle
                return self
            self.log('open_cam%s returned %s' % (args, ret))
        raise RuntimeError('Could not open the MIPI camera. Is the ribbon seated, contacts the right '
                           'way round, and no other program (or ROS 2 node) using the camera?')

    def read_nv12(self):
        img = self.cam.get_img(2, self.w, self.h)
        if img is None:
            raise RuntimeError('camera returned no frame')
        return img

    def read_bgr(self):
        return nv12_to_bgr(self.read_nv12(), self.w, self.h)

    def close(self):
        if self.cam is not None:
            try:
                self.cam.close_cam()
            finally:
                self.cam = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.close()


def capture(path, width=1920, height=1080, warmup=5, log=print):
    """Grab one frame (after a few warm-up frames) and save it as JPEG/PNG."""
    import cv2
    with MipiCamera(width, height, log=log) as cam:
        for _ in range(warmup):
            cam.read_nv12()
        bgr = cam.read_bgr()
    cv2.imwrite(path, bgr)
    return bgr
