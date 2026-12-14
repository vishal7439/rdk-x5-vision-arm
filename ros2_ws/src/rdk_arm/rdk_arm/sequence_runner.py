"""Runs a pick-and-place sequence file in a background thread, with cancel.

Used by app_bridge. Same JSON steps as stage2/04_replay.py and the pick_place node:
pose, xyz (straight line), gripper, gripper_deg, grip_width_mm, wait.
Two more steps, used by the app's Pick button (armlib/pickplan.py), run here only:
xyz_joint (IK for the point, then one joint-space glide) and pose with
"keep_gripper": true (the gripper stays as it is, so a held object is not dropped).
`send(target_deg)` publishes a joint command; `get()` returns the latest joint
angles in degrees (or None).
"""
import math
import os
import threading
import time

import numpy as np

from .common import JOINTS, use_armlib

ROOT = use_armlib()
from armlib import kinematics as kin, safety  # noqa: E402
from armlib.config import load_json  # noqa: E402

POSE_DIR = os.path.join(ROOT, 'config', 'poses')


class Cancelled(Exception):
    pass


class SequenceRunner:
    def __init__(self, send, get, cfg, log=print):
        self.send, self.get, self.cfg, self.log = send, get, cfg, log
        self.stop_evt = threading.Event()
        self.thread = None
        self.prog = {'running': False, 'name': '', 'loop': 0, 'loops': 0, 'step': 0, 'steps': 0, 'error': ''}

    @staticmethod
    def names():
        out = []
        if os.path.isdir(POSE_DIR):
            for f in sorted(os.listdir(POSE_DIR)):
                if f.endswith('.json') and f != 'taught.json':
                    try:
                        if 'steps' in load_json(os.path.join(POSE_DIR, f)):
                            out.append(f[:-5])
                    except Exception:
                        pass
        return out

    def progress(self):
        return dict(self.prog)

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, name, loops=1):
        if self.running():
            return False, 'a sequence is already running'
        path = os.path.join(POSE_DIR, os.path.basename(name) + '.json')
        if not os.path.isfile(path):
            return False, 'no sequence %s' % name
        seq = load_json(path)
        return self._launch(name, seq, loops)

    def start_steps(self, name, steps, loops=1):
        """Run steps made in code (e.g. the app's Pick button) instead of a file."""
        if self.running():
            return False, 'a sequence is already running'
        return self._launch(name, {'steps': list(steps)}, loops)

    def pose(self, name):
        """Joint angles of a pose: taught.json first, then arm.json."""
        return self._pose(name)

    def _launch(self, name, seq, loops):
        self.stop_evt.clear()
        self.prog = {'running': True, 'name': name, 'loop': 0, 'loops': int(loops), 'step': 0,
                     'steps': len(seq['steps']), 'error': ''}
        self.thread = threading.Thread(target=self._run, args=(seq, int(loops)), daemon=True)
        self.thread.start()
        return True, 'started'

    def cancel(self):
        self.stop_evt.set()

    # -- internals -----------------------------------------------------------
    def _check(self):
        if self.stop_evt.is_set():
            raise Cancelled()

    def _go(self, target, tol=1.0, timeout=20.0):
        cur = self.get()
        if cur is None:
            raise RuntimeError('no joint states - is arm_driver running?')
        j = dict(cur)
        j.update(target)
        self.send(j)
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            self._check()
            s = self.get()
            if s and all(abs(s[n] - j[n]) <= tol for n in JOINTS):
                return
            time.sleep(0.05)
        raise RuntimeError('did not reach the target (refused? see the driver status)')

    def _line(self, xyz, m2=None, step_mm=10.0):
        s = self.get()
        start = kin.tcp(s)
        goal = np.asarray(xyz, dtype=float)
        n = max(1, int(math.ceil(np.linalg.norm(goal - start) / step_mm)))
        for i in range(1, n + 1):
            self._check()
            cur = self.get()
            p = start + (goal - start) * i / n
            j = kin.ik(p, m2=cur['m2'] if m2 is None else m2, m1=cur['m1'], current=cur,
                       limits={k: self.cfg['joints'][k]['limits'] for k in ('m3', 'm4', 'm5')},
                       accept=safety.accept_fn(self.cfg))
            self._go({k: j[k] for k in ('m5', 'm4', 'm3', 'm2')}, tol=1.5)

    def _joint_to(self, xyz, m2=None):
        cur = self.get()
        if cur is None:
            raise RuntimeError('no joint states - is arm_driver running?')
        j = kin.ik(xyz, m2=cur['m2'] if m2 is None else m2, m1=cur['m1'], current=cur,
                   limits={k: self.cfg['joints'][k]['limits'] for k in ('m3', 'm4', 'm5')},
                   accept=safety.accept_fn(self.cfg))
        self._go({k: j[k] for k in ('m5', 'm4', 'm3', 'm2')}, tol=1.5)

    def _pose(self, name):
        taught_path = os.path.join(POSE_DIR, 'taught.json')
        taught = load_json(taught_path) if os.path.isfile(taught_path) else {}
        pose = taught.get(name) or self.cfg['poses'].get(name)
        if pose is None:
            raise KeyError('pose "%s" not taught yet' % name)
        return pose

    def _step(self, s):
        g = self.cfg['gripper']
        if 'wait' in s:
            end = time.monotonic() + float(s['wait'])
            while time.monotonic() < end:
                self._check()
                time.sleep(0.05)
        elif 'xyz' in s:
            self._line(s['xyz'], s.get('m2'))
        elif 'xyz_joint' in s:
            self._joint_to(s['xyz_joint'], s.get('m2'))
        elif 'pose' in s and s.get('keep_gripper'):
            self._go({k: v for k, v in self._pose(s['pose']).items() if k != 'm1'})
        elif 'pose' in s:
            self._go(self._pose(s['pose']))
        elif 'gripper' in s:
            self._go({'m1': g['open_deg'] if s['gripper'] == 'open' else g['closed_deg']})
        elif 'gripper_deg' in s:
            self._go({'m1': float(s['gripper_deg'])})
        elif 'grip_width_mm' in s:
            self._go({'m1': kin.grip_angle_for_width(float(s['grip_width_mm']))})
        else:
            raise ValueError('unknown step %s' % s)

    def _run(self, seq, loops):
        try:
            for loop in range(1, loops + 1):
                self.prog['loop'] = loop
                for i, s in enumerate(seq['steps'], 1):
                    self.prog['step'] = i
                    self._step(s)
            self.log('sequence %s done' % self.prog['name'])
        except Cancelled:
            self.prog['error'] = 'cancelled'
        except Exception as e:          # report to the app instead of dying silently
            self.prog['error'] = str(e)
            self.log('sequence stopped: %s' % e)
        finally:
            self.prog['running'] = False
