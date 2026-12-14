"""Plan for the app's Pick button: pick one detected object and drop it in the bin.

plan_pick() turns a table position into sequence steps for SequenceRunner
(ros2_ws/src/rdk_arm/rdk_arm/sequence_runner.py). Before anything moves, it walks
the whole plan the way the runner and arm_driver will - IK for every 10 mm of each
straight line, joint-space glides sampled along the way - and checks every pose
against the safety rules. So a pick either runs to the end or is refused at once,
with the reason. Near the base the elbow limit leaves little room to lift, so the
approach height is lowered there automatically.

The arm goes through home between the object and the bin, so it never sweeps
low across the table or through the bin wall while it carries the object.

Settings: config/pick_object.json (every key is optional; defaults below).
"""
import math
import os

import numpy as np

from . import CONFIG_DIR
from . import kinematics as kin
from . import safety
from .config import load_json

PICK_CONFIG = os.path.join(CONFIG_DIR, 'pick_object.json')
DEFAULTS = {
    'bin_xyz_mm': [240.0, 120.0, 50.0],   # the fingers open here (same as pick_place.json)
    'carry_z_mm': 80.0,                   # height above the bin before lowering into it
    'bin_radius_mm': 60.0,                # objects this close to the bin centre are in the bin
    'grip_width_mm': 25.0,
    'grip_z_mm': 15.0,
    'hover_z_mm': 70.0,
    'width_range_mm': [5.0, 60.0],
    'grip_z_range_mm': [10.0, 40.0],     # below ~9 mm the open fingers would touch the table
    'hover_z_range_mm': [40.0, 100.0],
    'reach_mm': [180.0, 285.0],
    'min_clearance_mm': 15.0,             # approach at least this far above the grip height
    'grip_wait_s': 0.4,
}
JOINTS = ('m1', 'm2', 'm3', 'm4', 'm5')


class PlanError(Exception):
    pass


def load_pick_config(path=None):
    """Defaults, overridden by config/pick_object.json when it exists."""
    cfg = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    path = path or PICK_CONFIG
    if os.path.isfile(path):
        cfg.update({k: v for k, v in load_json(path).items() if not k.startswith('_')})
    return cfg


def in_bin(x, y, pick_cfg):
    bx, by = float(pick_cfg['bin_xyz_mm'][0]), float(pick_cfg['bin_xyz_mm'][1])
    return math.hypot(float(x) - bx, float(y) - by) <= float(pick_cfg['bin_radius_mm'])


def _r(v):
    return [int(round(float(a))) for a in v]


class _Sim:
    """Walks sequence steps like SequenceRunner + arm_driver, checking every pose."""

    def __init__(self, arm_cfg, start, poses):
        self.cfg = arm_cfg
        self.poses = poses
        self.j = {n: float(start[n]) for n in JOINTS}
        self.speed = float(arm_cfg.get('motion', {}).get('default_speed_dps', 40))
        self.limits = {k: arm_cfg['joints'][k]['limits'] for k in ('m3', 'm4', 'm5')}
        self.accept = safety.accept_fn(arm_cfg)
        self.t = 0.0

    def move(self, target, what):
        goal = dict(self.j)
        goal.update({k: float(v) for k, v in target.items() if k in JOINTS})
        bad = safety.problems(goal, self.cfg)
        if bad:
            raise PlanError('%s: %s' % (what, '; '.join(bad)))
        # arm_driver glides in a straight line in joint space and checks every step
        for a in np.linspace(0.0, 1.0, 13)[1:-1]:
            mid = {n: self.j[n] + (goal[n] - self.j[n]) * a for n in JOINTS}
            bad = safety.problems(mid, self.cfg)
            if bad:
                raise PlanError('%s, on the way: %s' % (what, '; '.join(bad)))
        need = 0.0
        for n in JOINTS:
            vmax = min(self.speed, float(self.cfg['joints'][n].get('max_speed_dps', self.speed)))
            need = max(need, abs(goal[n] - self.j[n]) / max(vmax, 1e-3))
        self.t += max(need, 0.02) + 0.05          # + the runner's polling
        self.j = goal

    def ik(self, xyz, what):
        try:
            return kin.ik(xyz, m2=self.j['m2'], m1=self.j['m1'], current=self.j,
                          limits=self.limits, accept=self.accept)
        except kin.IKError:
            raise PlanError('%s: no safe arm pose reaches %s mm' % (what, _r(xyz)))

    def line(self, xyz, what, step_mm=10.0):
        start = kin.tcp(self.j)
        goal = np.asarray(xyz, dtype=float)
        n = max(1, int(math.ceil(np.linalg.norm(goal - start) / step_mm)))
        for i in range(1, n + 1):
            j = self.ik(start + (goal - start) * i / n, what)
            self.move({k: j[k] for k in ('m5', 'm4', 'm3', 'm2')}, what)

    def step(self, s, what):
        g = self.cfg['gripper']
        if 'wait' in s:
            self.t += float(s['wait'])
        elif 'xyz' in s:
            self.line(s['xyz'], what)
        elif 'xyz_joint' in s:
            j = self.ik(s['xyz_joint'], what)
            self.move({k: j[k] for k in ('m5', 'm4', 'm3', 'm2')}, what)
        elif 'pose' in s:
            pose = dict(self.poses[s['pose']])
            if s.get('keep_gripper'):
                pose.pop('m1', None)
            self.move(pose, what)
        elif 'gripper' in s:
            self.move({'m1': g['open_deg'] if s['gripper'] == 'open' else g['closed_deg']}, what)
        elif 'gripper_deg' in s:
            self.move({'m1': float(s['gripper_deg'])}, what)
        elif 'grip_width_mm' in s:
            self.move({'m1': kin.grip_angle_for_width(float(s['grip_width_mm']))}, what)
        else:
            raise PlanError('unknown step %s' % s)

    def run(self, steps, labels):
        for i, (s, what) in enumerate(zip(steps, labels)):
            try:
                self.step(s, what)
            except PlanError as e:
                e.step = i                  # which step failed
                raise
        return self


def simulate(steps, arm_cfg, start=None, poses=None, labels=None):
    """Check a list of sequence steps without moving anything.

    Returns the estimated run time in seconds; raises PlanError with the first problem.
    """
    poses = poses or arm_cfg['poses']
    labels = labels or ['step %d' % (i + 1) for i in range(len(steps))]
    sim = _Sim(arm_cfg, start or poses['home'], poses)
    return sim.run(steps, labels).t


def _reachable(arm_cfg, xyz, seed):
    try:
        kin.ik(xyz, m2=seed['m2'], m1=seed['m1'], current=seed,
               limits={k: arm_cfg['joints'][k]['limits'] for k in ('m3', 'm4', 'm5')},
               accept=safety.accept_fn(arm_cfg))
        return True
    except kin.IKError:
        return False


def _within(what, v, rng):
    lo, hi = float(rng[0]), float(rng[1])
    if not lo <= v <= hi:
        raise PlanError('%s %.0f mm is outside %.0f-%.0f mm' % (what, v, lo, hi))


def plan_pick(arm_cfg, x, y, grip_width_mm=None, grip_z_mm=None, hover_z_mm=None,
              pick_cfg=None, start=None, poses=None, label='object'):
    """Steps that pick the object at table (x, y) mm and drop it in the bin.

    Returns {'steps', 'approach_z_mm', 'est_s', 'message'}; raises PlanError.
    start: the arm's joint angles now (default: home). poses: name -> joints
    (default: the poses in arm.json; pass taught poses to match the runner).
    """
    pc = pick_cfg or load_pick_config()
    poses = poses or arm_cfg['poses']
    if 'home' not in poses:
        raise PlanError('no home pose')
    name = label or 'object'
    x, y = float(x), float(y)
    w = float(pc['grip_width_mm'] if grip_width_mm is None else grip_width_mm)
    gz = float(pc['grip_z_mm'] if grip_z_mm is None else grip_z_mm)
    hz = float(pc['hover_z_mm'] if hover_z_mm is None else hover_z_mm)
    _within('Grip width', w, pc['width_range_mm'])
    _within('Grip height', gz, pc['grip_z_range_mm'])
    _within('Hover height', hz, pc['hover_z_range_mm'])

    r = math.hypot(x, y)
    if in_bin(x, y, pc):
        raise PlanError('The %s is already in the bin.' % name)
    lo, hi = float(pc['reach_mm'][0]), float(pc['reach_mm'][1])
    if not lo <= r <= hi:
        raise PlanError('The %s is %.0f mm from the base; the arm picks between %.0f and %.0f mm.'
                        % (name, r, lo, hi))

    bx, by, bz = (float(v) for v in pc['bin_xyz_mm'])
    cz = float(pc['carry_z_mm'])
    wait = float(pc.get('grip_wait_s', 0.4))
    zmin = gz + float(pc['min_clearance_mm'])
    hz = max(hz, zmin)
    heights = list(np.arange(hz, zmin - 0.01, -5.0))
    if heights[-1] > zmin + 0.01:
        heights.append(zmin)

    # quick IK checks first (fast refusals): the grip point, then the lowest approach,
    # then the highest approach that IK reaches (bisection; reach in z is one interval)
    g = arm_cfg['gripper']
    seed = dict(poses['home'], m1=float(g['open_deg']))
    if not _reachable(arm_cfg, (x, y, gz), seed):
        raise PlanError("Can't reach down to the %s at x %.0f, y %.0f mm (grip height %.0f mm)."
                        % (name, x, y, gz))
    if not _reachable(arm_cfg, (x, y, heights[-1]), seed):
        raise PlanError('The %s is too close to the base to lift it (%.0f mm out). '
                        'Move it farther out: about 210-285 mm works best.' % (name, r))
    first = 0
    if not _reachable(arm_cfg, (x, y, heights[0]), seed):
        bad, ok = 0, len(heights) - 1
        while ok - bad > 1:
            mid = (bad + ok) // 2
            if _reachable(arm_cfg, (x, y, heights[mid]), seed):
                ok = mid
            else:
                bad = mid
        first = ok

    start = start or poses['home']
    last = None
    for za in heights[first:]:
        za = round(float(za), 1)
        steps = [
            {'pose': 'home'},
            {'gripper': 'open'},
            {'xyz_joint': [x, y, za]},
            {'xyz': [x, y, gz]},
            {'grip_width_mm': w},
            {'wait': wait},
            {'xyz': [x, y, za]},
            {'pose': 'home', 'keep_gripper': True},
            {'xyz_joint': [bx, by, cz]},
            {'xyz': [bx, by, bz]},
            {'gripper': 'open'},
            {'wait': wait},
            {'xyz': [bx, by, cz]},
            {'pose': 'home'},
        ]
        labels = ['go home', 'open the gripper', 'move above the %s' % name,
                  'go down to the %s' % name, 'close on the %s' % name, 'wait',
                  'lift the %s' % name, 'carry it back to home', 'move above the bin',
                  'lower into the bin', 'open over the bin', 'wait', 'come out of the bin',
                  'go home']
        try:
            est = simulate(steps, arm_cfg, start, poses, labels)
        except PlanError as e:
            last = e
            if getattr(e, 'step', None) not in (2, 3, 6, 7):
                break                      # only these steps change with the approach height
            continue
        msg = 'Picking the %s: down from %.0f mm, grip %.0f mm wide, about %.0f s' % (name, za, w, est)
        return {'steps': steps, 'approach_z_mm': za, 'est_s': round(est, 1), 'message': msg}
    raise PlanError("Can't pick the %s at x %.0f, y %.0f mm - %s" % (name, x, y, last))
