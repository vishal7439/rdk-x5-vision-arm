"""Camera + arm + gripper ToF fusion: what the VL53L0X reading means on the table.

The sensor sits on the gripper and looks along the fingers (the tool axis). From the
joint angles we know where it is and which way it points, so one distance gives:
  object_height_mm  how tall the thing under the fingers is (0 = bare table)
  holding           after a lift with the fingers closed: is something still between them?
Both are None when they can't be judged (pointing too flat, nothing in range, ...).
"""
import json
import os

from . import CONFIG_DIR
from . import kinematics as kin

TOF_CONFIG = os.path.join(CONFIG_DIR, 'tof.json')
DEFAULTS = {'i2c_bus': 0, 'address': 0x29, 'timing_budget_ms': 33, 'rate_hz': 20, 'max_mm': 1200,
            'sensor_behind_tcp_mm': 64.0, 'holding_margin_mm': 12.0, 'lift_z_mm': 40.0}
MIN_DOWN = 0.45          # the tool axis must point at least ~27 deg below level


def load_tof_config(path=None):
    cfg = dict(DEFAULTS)
    p = path or TOF_CONFIG
    if os.path.isfile(p):
        with open(p) as f:
            cfg.update({k: v for k, v in json.load(f).items() if not k.startswith('_')})
    return cfg


def tool_axis(joints):
    """Unit vector the fingers point along (world frame)."""
    return kin.frames(joints)['wrist'][:3, 0]


def fuse(dist_mm, joints, arm_cfg, tof_cfg):
    """dist_mm: sensor reading (None = nothing in range). Returns a dict for the app."""
    out = {'mm': None if dist_mm is None else round(float(dist_mm), 1), 'ok': dist_mm is not None,
           'object_height_mm': None, 'holding': None, 'pointing_down': False}
    if joints is None:
        return out
    dz = float(tool_axis(joints)[2])
    tcp_z = float(kin.tcp(joints)[2])
    off = float(tof_cfg['sensor_behind_tcp_mm'])
    down = dz <= -MIN_DOWN
    out['pointing_down'] = down
    if not down:
        return out
    table_mm = off + tcp_z / -dz                        # along the ray, sensor -> table
    if dist_mm is not None:
        hit_z = tcp_z + (float(dist_mm) - off) * dz     # height of what the ray hits
        out['object_height_mm'] = round(max(0.0, hit_z), 1)
    g = arm_cfg.get('gripper', {})
    closed_enough = joints.get('m1', 0.0) < float(g.get('open_deg', 30)) - 3.0
    if closed_enough and tcp_z >= float(tof_cfg['lift_z_mm']):
        margin = float(tof_cfg['holding_margin_mm']) / -dz
        out['holding'] = dist_mm is not None and float(dist_mm) < table_mm - margin
    return out
