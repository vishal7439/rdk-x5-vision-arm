"""Camera-to-table calibration: a homography from image pixels to table mm.

Four (or more) marks on the table with known positions (mm, measured from the
base centre: x forward, y left) and their pixel positions give a 3x3 matrix H.
Then any pixel (u, v) on the table plane maps to (x, y) in mm.
"""
import time

import numpy as np

from .config import CONFIG_DIR, TABLE_CALIB, load_json, save_json

CAMERA_POSE = CONFIG_DIR + '/camera.json'     # lens position (rev 8 front stand)


def _normalise(pts):
    pts = np.asarray(pts, dtype=float)
    c = pts.mean(axis=0)
    d = np.sqrt(((pts - c) ** 2).sum(axis=1)).mean()
    s = np.sqrt(2) / d if d > 0 else 1.0
    T = np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1]])
    ph = np.c_[pts, np.ones(len(pts))] @ T.T
    return ph, T


def fit_homography(px, mm):
    """Direct linear transform with point normalisation. Needs >= 4 points."""
    px, mm = np.asarray(px, float), np.asarray(mm, float)
    if len(px) < 4 or len(px) != len(mm):
        raise ValueError('need at least 4 matching points')
    a, Ta = _normalise(px)
    b, Tb = _normalise(mm)
    rows = []
    for (x, y, _), (u, v, _) in zip(a, b):
        rows.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, _, vt = np.linalg.svd(np.array(rows))
    Hn = vt[-1].reshape(3, 3)
    H = np.linalg.inv(Tb) @ Hn @ Ta
    return H / H[2, 2]


def apply(H, u, v):
    p = H @ np.array([u, v, 1.0])
    return float(p[0] / p[2]), float(p[1] / p[2])


def rms_error(H, px, mm):
    err = [np.hypot(*(np.array(apply(H, *p)) - np.array(m))) for p, m in zip(px, mm)]
    return float(np.sqrt(np.mean(np.square(err)))), [float(e) for e in err]


def save(H, px, mm, image_size, path=TABLE_CALIB, note=''):
    rms, each = rms_error(H, px, mm)
    save_json(path, {
        'H': np.asarray(H).tolist(), 'image_size': list(image_size),
        'pixels': np.asarray(px).tolist(), 'table_mm': np.asarray(mm).tolist(),
        'rms_error_mm': round(rms, 2), 'point_errors_mm': [round(e, 2) for e in each],
        'created': time.strftime('%Y-%m-%d %H:%M:%S'), 'note': note,
    })
    return rms


def load(path=TABLE_CALIB):
    d = load_json(path)
    return np.array(d['H']), d


def load_lens(path=CAMERA_POSE):
    """Lens position in table mm from config/camera.json, or None."""
    import os
    if not os.path.isfile(path):
        return None
    v = load_json(path).get('lens_xyz_mm')
    return [float(a) for a in v] if v and len(v) == 3 else None


class PixelToTable:
    """Maps pixels from any image size to table mm (scales to the calibration size)."""

    def __init__(self, path=TABLE_CALIB, lens=None):
        self.H, self.meta = load(path)
        self.cal_w, self.cal_h = self.meta['image_size']
        self.lens = lens if lens is not None else load_lens()

    def __call__(self, u, v, img_w=None, img_h=None):
        if img_w and img_h and (img_w, img_h) != (self.cal_w, self.cal_h):
            u, v = u * self.cal_w / img_w, v * self.cal_h / img_h
        return apply(self.H, u, v)

    def ground(self, x0, y0, w, h, img_w=None, img_h=None, mode='base'):
        """Table point (mm) under a detection box (x0, y0 = top-left corner, pixels)."""
        if img_w and img_h and (img_w, img_h) != (self.cal_w, self.cal_h):
            sx, sy = self.cal_w / img_w, self.cal_h / img_h
            x0, w, y0, h = x0 * sx, w * sx, y0 * sy, h * sy
        return box_ground_point(self.H, x0, y0, w, h, mode, lens=self.lens)


GROUND_MODES = ('solid', 'base', 'bottom', 'center')


def projection_from_homography(H, lens):
    """3x4 camera matrix (table mm -> pixels) from the table homography and the lens position.

    The homography fixes how the camera sees the table plane; the lens position fixes the
    rest, so heights can be projected too.
    """
    Hi = np.linalg.inv(np.asarray(H, float))          # table (x, y, 1) -> pixels
    c = np.asarray(lens, float)
    p3 = -(Hi[:, 0] * c[0] + Hi[:, 1] * c[1] + Hi[:, 2]) / c[2]
    return np.column_stack([Hi[:, 0], Hi[:, 1], p3, Hi[:, 2]])


_RING = np.linspace(0, 2 * np.pi, 32, endpoint=False)


def _cyl_box(P, cx, cy, r, ht):
    """Image box (umin, vmin, umax, vmax) of an upright cylinder on the table."""
    n = len(_RING)
    pts = np.ones((2 * n, 4))
    pts[:n, 0] = pts[n:, 0] = cx + r * np.cos(_RING)
    pts[:n, 1] = pts[n:, 1] = cy + r * np.sin(_RING)
    pts[:n, 2], pts[n:, 2] = 0.0, ht
    q = pts @ P.T
    u, v = q[:, 0] / q[:, 2], q[:, 1] / q[:, 2]
    return np.array([u.min(), v.min(), u.max(), v.max()])


def fit_upright(P, x0, y0, w, h, start):
    """Upright cylinder (cx, cy, radius, height) whose image box matches the detection box."""
    target = np.array([x0, y0, x0 + w, y0 + h], float)
    q = np.array([start[0], start[1], 15.0, 30.0])
    lo, hi = np.array([-1e4, -1e4, 2.0, 1.0]), np.array([1e4, 1e4, 120.0, 300.0])
    lam = 1e-2
    res = _cyl_box(P, *q) - target
    for _ in range(40):
        J = np.zeros((4, 4))
        for i, d in enumerate((0.5, 0.5, 0.5, 0.5)):
            dq = np.zeros(4); dq[i] = d
            J[:, i] = (_cyl_box(P, *(q + dq)) - _cyl_box(P, *(q - dq))) / (2 * d)
        step = np.linalg.solve(J.T @ J + lam * np.diag(np.diag(J.T @ J) + 1e-9), -J.T @ res)
        qn = np.clip(q + step, lo, hi)
        rn = _cyl_box(P, *qn) - target
        if rn @ rn < res @ res:
            q, res, lam = qn, rn, lam * 0.3
            if np.abs(step).max() < 0.02:
                break
        else:
            lam *= 10
    return q, float(np.abs(res).max())


def box_ground_point(H, x0, y0, w, h, mode='base', lens=None):
    """Where an object stands on the table, from its box in the image.

    solid:  fit an upright object (a cylinder) to all four box edges. Needs the lens
            position (config/camera.json); falls back to base without it. Best.
    center: the box centre. Right for a camera straight above the table.
    bottom: the middle of the box edge nearest the camera: where the object's front
            touches the table.
    base:   that point, pushed half the object's width away from the camera, so it lands
            under the object's middle. Right for a low camera in front of the arm (rev 8):
            a tall object's box centre is its upper half, which maps too far away.
    The side nearest the camera comes from H itself (works for any camera turn).
    """
    H = np.asarray(H, float)
    uc, vc = x0 + w / 2.0, y0 + h / 2.0
    if mode == 'center':
        return apply(H, uc, vc)
    if mode not in GROUND_MODES:
        raise ValueError('mode must be one of %s' % (GROUND_MODES,))
    if mode == 'solid':
        guess = box_ground_point(H, x0, y0, w, h, 'base')
        if lens is None:
            return guess
        q, err_px = fit_upright(projection_from_homography(H, lens), x0, y0, w, h, guess)
        # a box that no upright object explains (cut off at the image edge, odd shape)
        return guess if err_px > 0.04 * max(w, h) + 3 else (float(q[0]), float(q[1]))
    # the projective w of H grows towards the camera (0 on the horizon), so its
    # gradient in the image points from far to near
    sign = 1.0 if (H[2] @ np.array([uc, vc, 1.0])) > 0 else -1.0
    gu, gv = sign * H[2, 0], sign * H[2, 1]
    if abs(gv) >= abs(gu):                       # near side is the bottom (or top) edge
        vn = y0 + h if gv > 0 else y0
        near, ends = (uc, vn), ((x0, vn), (x0 + w, vn))
    else:                                        # camera turned 90 deg
        un = x0 + w if gu > 0 else x0
        near, ends = (un, vc), ((un, y0), (un, y0 + h))
    bx, by = apply(H, *near)
    if mode == 'bottom':
        return bx, by
    (ax, ay), (cx, cy) = apply(H, *ends[0]), apply(H, *ends[1])
    half = np.hypot(cx - ax, cy - ay) / 2.0      # object depth ~ its width
    n = np.hypot(gu, gv) or 1.0
    step = max(2.0, 0.05 * (h if abs(gv) >= abs(gu) else w))
    fx, fy = apply(H, near[0] - gu / n * step, near[1] - gv / n * step)   # a little farther away
    d = np.hypot(fx - bx, fy - by)
    if d < 1e-9:
        return bx, by
    return float(bx + (fx - bx) * half / d), float(by + (fy - by) * half / d)


def detect_aruco(bgr, ids_wanted=(0, 1, 2, 3)):
    """Centres of ArUco markers (DICT_4X4_50) found in the image: {id: (u, v)}.

    Works with both the old (cv2.aruco.detectMarkers) and new (ArucoDetector)
    OpenCV APIs. Returns {} if this OpenCV has no aruco module.
    """
    import cv2
    if not hasattr(cv2, 'aruco'):
        return {}
    ar = cv2.aruco
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    dic = ar.getPredefinedDictionary(ar.DICT_4X4_50)
    if hasattr(ar, 'ArucoDetector'):
        corners, ids, _ = ar.ArucoDetector(dic, ar.DetectorParameters()).detectMarkers(gray)
    else:
        corners, ids, _ = ar.detectMarkers(gray, dic, parameters=ar.DetectorParameters_create())
    out = {}
    if ids is None:
        return out
    for c, i in zip(corners, ids.flatten()):
        if int(i) in ids_wanted:
            out[int(i)] = tuple(float(x) for x in c.reshape(4, 2).mean(axis=0))
    return out


def draw_grid(bgr, step=100):
    """Copy of the image with a labelled pixel grid, to read mark positions by eye."""
    import cv2
    img = bgr.copy()
    h, w = img.shape[:2]
    for x in range(0, w, step):
        cv2.line(img, (x, 0), (x, h), (0, 255, 255) if x % 500 == 0 else (0, 160, 160), 1)
        cv2.putText(img, str(x), (x + 3, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    for y in range(0, h, step):
        cv2.line(img, (0, y), (w, y), (255, 0, 255) if y % 500 == 0 else (160, 0, 160), 1)
        cv2.putText(img, str(y), (3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)
    return img
