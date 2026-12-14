"""Forward and inverse kinematics for the RDK X5 vision arm (CAD rev 7).

World frame: origin on the table, under the base axis.  x forward, y left,
z up, all in millimetres.

Joint angles are CAD angles in degrees, the same numbers as the 3D viewer:
  m5  base yaw            0 = arm points forward (+x)
  m4  shoulder lift       0 = upper arm level, + lifts it
  m3  elbow               0 = forearm in line with the upper arm
  m2  wrist roll          0 = gripper plate level
  m1  gripper opening     0 = fingers parallel (closed), + opens
"""
import math
import numpy as np

# ---- geometry, taken from the CAD's FRAMES echo (rev 7) --------------------
TZ = 56.6                        # turntable frame height above the table
SZ = 138.0                       # shoulder axis above the turntable frame
L1 = 120.0                       # shoulder axis -> elbow axis
EZ = -6.0                        # elbow offset along the joint axis
RX, RY, RZ = 135.9, 36.0, -4.3   # elbow -> wrist roll origin
FX, FY, FZ = 22.0, -37.4, 12.05  # wrist roll -> finger gears (finger bottom face)
FINGER_T = 6.0                   # finger thickness
PAD_X = (56.0, 72.0)             # tip pads, measured from the gear centre
TCP_R = np.array([FX + sum(PAD_X) / 2, FY + FINGER_T / 2, 0.0, 1.0])  # grip centre

JOINTS = ('m1', 'm2', 'm3', 'm4', 'm5')


def _T(x=0.0, y=0.0, z=0.0):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def _R(axis, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    if axis == 'x':
        m[1:3, 1:3] = [[c, -s], [s, c]]
    elif axis == 'y':
        m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    else:
        m[0:2, 0:2] = [[c, -s], [s, c]]
    return m


def frames(j):
    """4x4 frames of every link for joint dict j (degrees)."""
    turn = _T(0, 0, TZ) @ _R('z', j['m5'])
    shoulder = turn @ _T(0, 0, SZ) @ _R('x', 90) @ _R('z', j['m4'])
    elbow = shoulder @ _T(L1, 0, EZ) @ _R('z', j['m3'])
    wrist = elbow @ _T(RX, RY, RZ) @ _R('x', j.get('m2', 0.0))
    m1 = j.get('m1', 0.0)
    return {
        'turntable': turn, 'shoulder': shoulder, 'elbow': elbow, 'wrist': wrist,
        'finger_a': wrist @ _T(FX, FY, -FZ) @ _R('y', m1),
        'finger_b': wrist @ _T(FX, FY, FZ) @ _R('y', -m1),
    }


def tcp(j):
    """Grip centre (between the finger tip pads) in world mm."""
    return (frames(j)['wrist'] @ TCP_R)[:3]


def finger_tip_points(j):
    """Lowest corners of both finger tips in world mm (for table clearance)."""
    f = frames(j)
    pts = []
    for name in ('finger_a', 'finger_b'):
        for y in (0.0, FINGER_T):
            for z in (-12.0, 12.0):
                pts.append((f[name] @ np.array([PAD_X[1], y, z, 1.0]))[:3])
    return np.array(pts)


def forearm_pitch(j):
    """Forearm angle from level, degrees (negative = pointing down)."""
    return j['m4'] + j['m3']


def grip_angle_for_width(width_mm, squeeze_deg=2.0):
    """Approximate M1 angle that holds an object of this width.

    At M1 = 0 the tip pads are 1.1 mm apart. Each finger turns about its gear,
    the pads sit about 64 mm from it, so the gap grows by ~2 * 64 * sin(M1).
    """
    gap = max(0.0, width_mm - 1.1)
    a = math.degrees(math.asin(min(1.0, gap / 128.0)))
    return max(0.0, a - squeeze_deg)


class IKError(Exception):
    pass


def _q2j(q, m2, m1):
    return {'m5': q[0], 'm4': q[1], 'm3': q[2], 'm2': m2, 'm1': m1}


def ik(target, m2=0.0, m1=0.0, current=None, limits=None, accept=None,
       tol_mm=0.3, iters=80):
    """Solve m5, m4, m3 so the grip centre reaches target (x, y, z) in mm.

    m2 (wrist roll) and m1 (gripper) are kept as given.
    limits: {'m5': (lo, hi), 'm4': (lo, hi), 'm3': (lo, hi)} in degrees.
    accept: optional function(joint_dict) -> list of problems; a solution is
            only returned when it reports none.
    Returns the joint dict closest to `current` (or to home if not given).
    """
    target = np.asarray(target, dtype=float)
    lim = {'m5': (-90.0, 90.0), 'm4': (-50.0, 50.0), 'm3': (-90.0, 90.0)}
    if limits:
        lim.update({k: tuple(v) for k, v in limits.items() if k in lim})
    lo = np.array([lim['m5'][0], lim['m4'][0], lim['m3'][0]])
    hi = np.array([lim['m5'][1], lim['m4'][1], lim['m3'][1]])

    yaw = math.degrees(math.atan2(target[1], target[0]))
    seeds = []
    if current:
        seeds.append([current['m5'], current['m4'], current['m3']])
    for m4 in (-30.0, -10.0, 10.0, 30.0):
        for m3 in (-40.0, -70.0, -100.0):
            seeds.append([yaw, m4, m3])

    found = []
    for s in seeds:
        q = np.clip(np.array(s, dtype=float), lo, hi)
        err = None
        for _ in range(iters):
            p = tcp(_q2j(q, m2, m1))
            e = target - p
            err = float(np.linalg.norm(e))
            if err < tol_mm:
                break
            jac = np.zeros((3, 3))
            for i in range(3):
                dq = q.copy()
                dq[i] += 0.01
                jac[:, i] = (tcp(_q2j(dq, m2, m1)) - p) / 0.01
            lam = 0.5
            step = np.linalg.solve(jac.T @ jac + lam * lam * np.eye(3), jac.T @ e)
            q = np.clip(q + np.clip(step, -15.0, 15.0), lo, hi)
        err = float(np.linalg.norm(target - tcp(_q2j(q, m2, m1))))   # error of the q we keep
        if err < tol_mm:
            j = _q2j(q, m2, m1)
            if accept is None or not accept(j):
                found.append((j, err))
                if current is not None and s is seeds[0]:
                    break              # the current pose already leads to a safe answer
                if len(found) >= 4:
                    break
    if not found:
        raise IKError('no safe solution for target %s mm' % np.round(target, 1).tolist())
    ref = current or {'m5': yaw, 'm4': 20.0, 'm3': -50.0}
    found.sort(key=lambda je: max(abs(je[0][k] - ref[k]) for k in ('m5', 'm4', 'm3')))
    best = dict(found[0][0])
    for k in ('m5', 'm4', 'm3'):
        best[k] = round(float(best[k]), 2)
    return best
