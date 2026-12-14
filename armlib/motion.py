"""Grip-point moves: straight lines in table space, solved with IK piece by piece."""
import math

import numpy as np

from . import kinematics as kin, safety


def solve(arm, xyz, m2=None):
    """Joint angles (m5, m4, m3, m2) that put the grip point at xyz (mm)."""
    cfg = arm.cfg
    cur = arm.state or cfg['poses']['home']
    j = kin.ik(xyz, m2=cur.get('m2', 0.0) if m2 is None else m2, m1=cur.get('m1', 0.0), current=cur,
               limits={k: cfg['joints'][k]['limits'] for k in ('m3', 'm4', 'm5')},
               accept=safety.accept_fn(cfg))
    return {k: j[k] for k in ('m5', 'm4', 'm3', 'm2')}


def move_line(arm, xyz, m2=None, step_mm=10.0, speed_dps=None):
    """Move the grip point along a straight line to xyz (mm)."""
    if arm.state is None or arm.released:
        return arm.move_to(solve(arm, xyz, m2), speed_dps)
    start = kin.tcp(arm.state)
    goal = np.asarray(xyz, dtype=float)
    n = max(1, int(math.ceil(np.linalg.norm(goal - start) / step_mm)))
    for i in range(1, n + 1):
        p = start + (goal - start) * i / n
        arm.move_to(solve(arm, p, m2), speed_dps, ease=(n == 1))
    return arm.state


def pick(arm, xyz, width_mm=25.0, approach_mm=45.0, m2=None):
    """Open, come down on xyz, close on an object of width_mm, lift."""
    x, y, z = xyz
    arm.open_gripper()
    move_line(arm, (x, y, z + approach_mm), m2)
    move_line(arm, (x, y, z), m2)
    arm.close_gripper(kin.grip_angle_for_width(width_mm))
    move_line(arm, (x, y, z + approach_mm), m2)


def place(arm, xyz, approach_mm=35.0, m2=None):
    """Go above xyz, lower, open, lift."""
    x, y, z = xyz
    move_line(arm, (x, y, z + approach_mm), m2)
    move_line(arm, (x, y, z), m2)
    arm.open_gripper()
    move_line(arm, (x, y, z + approach_mm), m2)
