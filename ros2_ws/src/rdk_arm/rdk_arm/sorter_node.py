"""sorter - Stage 3: the arm sorts on its own.

Loop: watch the table with the arm at home -> choose a steady object (tracker IDs) ->
plan the whole pick into the bin for its class (checked before anything moves) ->
go down, close, lift -> ToF check: is something between the fingers? -> carry it to
the bin -> home -> watch again: is it gone from its spot (and seen in the bin)?
Every try is logged to evidence/stage3/<time>_sort_log.jsonl, with a summary at the end
(tries, success rate, seconds per object): run it with max_picks:=20 for the 20-try test.

Needs: arm_driver (/arm/joint_states, /arm/joint_command, /arm/status),
       table_mapper (/arm/table_targets_json) and, for the grab check, tof (/arm/tof).
Publishes /arm/sorter_status (std_msgs/String, JSON): current step, target, tracks with IDs, counts.
Settings: config/sorter.json (classes -> bins), config/pick_object.json (grip, heights, reach).
  ros2 run rdk_arm sorter --ros-args -p max_picks:=20
STOP in the IrisArm app (or /arm/release) stops the sorter too; start it again after Home.
"""
import json
import math
import threading
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState, Range
from std_msgs.msg import String

from .common import JOINTS, deg_to_js, js_to_deg, use_armlib
from .sequence_runner import SequenceRunner

use_armlib()
from armlib import pickplan, sorter as srt, tof_fusion  # noqa: E402
from armlib.config import load_arm_config  # noqa: E402
from armlib.logutil import evidence_path  # noqa: E402


class Stopped(Exception):
    pass


class Sorter(Node):
    def __init__(self):
        super().__init__('sorter')
        self.declare_parameter('max_picks', -1)          # -1: use config/sorter.json
        self.cfg = load_arm_config()
        self.scfg = srt.load_sort_config()
        mp = int(self.get_parameter('max_picks').value)
        if mp >= 0:
            self.scfg['max_picks'] = mp
        self.pcfg = pickplan.load_pick_config()
        self.tcfg = tof_fusion.load_tof_config()
        self.lock = threading.Lock()
        self.joints, self.joints_t = None, 0.0
        self.dets, self.dets_t = [], 0.0
        self.tof_mm, self.tof_t = None, 0.0
        self.driver_status = ''
        self.watching = False
        self.frames = []
        self.tracker = srt.Tracker(self.scfg)
        self.skip = srt.SkipList(self.scfg)
        self.results = []
        self.state = {'step': 'starting', 'target': None, 'last': None}
        self.stop_evt = threading.Event()
        self.log_path = evidence_path('stage3', 'sort_log.jsonl')

        self.pub_cmd = self.create_publisher(JointState, '/arm/joint_command', 10)
        self.pub_status = self.create_publisher(String, '/arm/sorter_status', 10)
        self.create_subscription(JointState, '/arm/joint_states', self.on_joints, 10)
        self.create_subscription(String, '/arm/table_targets_json', self.on_targets, 10)
        self.create_subscription(Range, '/arm/tof', self.on_tof, 10)
        self.create_subscription(String, '/arm/status', self.on_status, 10)
        self.create_timer(0.5, self.publish_status)
        self.runner = SequenceRunner(self.send, self.get_joints, self.cfg, log=self.get_logger().info)
        self.get_logger().info('sorter: classes %s, bins %s, default bin %s, max picks %s, log %s'
                               % (self.scfg['classes'] or 'all', self.scfg['bins'], self.scfg['default_bin'],
                                  self.scfg['max_picks'] or 'no limit', self.log_path))
        self.worker = threading.Thread(target=self.main_loop, daemon=True)
        self.worker.start()

    # -- inputs --------------------------------------------------------------------------
    def on_joints(self, msg):
        with self.lock:
            self.joints, self.joints_t = js_to_deg(msg), time.monotonic()

    def on_targets(self, msg):
        try:
            dets = json.loads(msg.data)
        except ValueError:
            return
        now = time.monotonic()
        with self.lock:
            self.dets, self.dets_t = dets, now
            if self.watching:
                self.tracker.update(dets, now)
                self.frames.append(dets)

    def on_tof(self, msg):
        r = float(msg.range)
        with self.lock:
            self.tof_mm = None if (math.isinf(r) or math.isnan(r) or r <= 0) else r * 1000.0
            self.tof_t = time.monotonic()

    def on_status(self, msg):
        with self.lock:
            self.driver_status = msg.data

    def get_joints(self):
        with self.lock:
            return None if self.joints is None else dict(self.joints)

    def send(self, j):
        self.pub_cmd.publish(deg_to_js(JointState, j, self.get_clock().now().to_msg()))

    # -- status --------------------------------------------------------------------------
    def say(self, step, warn=False, **extra):
        self.state.update(step=step, **extra)
        # one call site per level: rclpy refuses a call site that switches severity
        if warn:
            self.get_logger().warning(step)
        else:
            self.get_logger().info(step)

    def publish_status(self):
        with self.lock:
            tracks = [t.as_dict() for t in self.tracker.tracks.values()]
        s = dict(self.state, tracks=tracks, **srt.summary(self.results))
        self.pub_status.publish(String(data=json.dumps(s)))

    # -- helpers -------------------------------------------------------------------------
    def check(self):
        if self.stop_evt.is_set():
            raise Stopped('stopped')
        with self.lock:
            st = self.driver_status
        if st.startswith('released'):
            raise Stopped('the servos are released (STOP, or limp since power-on). '
                          'Tap Home in the app, then start the sorter again.')

    def sleep(self, s):
        end = time.monotonic() + s
        while time.monotonic() < end:
            self.check()
            time.sleep(0.05)

    def run_steps(self, name, steps):
        """Run steps with the same runner as the app's Pick. Returns '' or the error."""
        self.check()
        ok, msg = self.runner.start_steps(name, steps)
        if not ok:
            return msg
        while self.runner.running():
            with self.lock:
                released = self.driver_status.startswith('released')
            if self.stop_evt.is_set() or released:
                self.runner.cancel()            # don't wait for the move timeout after STOP
            time.sleep(0.05)
        self.check()
        return self.runner.progress().get('error', '')

    def recover(self):
        """After a failed grab or move: open the fingers and go home."""
        err = self.run_steps('recover', [{'gripper': 'open'}, {'pose': 'home'}])
        if err:
            raise Stopped("can't get back home: %s" % err)

    def tof_holding(self):
        """True / False from the gripper ToF after the lift, or None if it can't tell."""
        with self.lock:
            fresh = time.monotonic() - self.tof_t < 0.6
            mm, j = self.tof_mm, None if self.joints is None else dict(self.joints)
        if not fresh or j is None:
            return None
        return tof_fusion.fuse(mm, j, self.cfg, self.tcfg)['holding']

    def watch(self, seconds):
        with self.lock:
            self.tracker.clear()
            self.frames = []
            self.watching = True
        self.sleep(seconds)

    def stop_watching(self):
        with self.lock:
            self.watching = False
            frames, self.frames = self.frames, []
            tracks = list(self.tracker.tracks.values())
        return frames, tracks

    def record(self, r):
        r['time'] = time.strftime('%H:%M:%S')
        self.results.append(r)
        self.state['last'] = r
        with open(self.log_path, 'a') as f:
            f.write(json.dumps(r) + '\n')
        s = srt.summary(self.results)
        self.get_logger().info('try %d: %s  (%d of %d OK so far)' % (
            s['tries'], 'OK' if r.get('success') else 'FAILED - ' + r.get('error', ''), s['success'], s['tries']))

    # -- the loop ------------------------------------------------------------------------
    def wait_inputs(self):
        while True:
            self.check()
            with self.lock:
                j_ok = time.monotonic() - self.joints_t < 1.0
                v_ok = time.monotonic() - self.dets_t < 2.0
            if j_ok and v_ok:
                return
            self.say('waiting for %s' % ' and '.join(
                w for w, ok in (('arm_driver', j_ok), ('the camera / table_mapper', v_ok)) if not ok))
            self.sleep(2.0)

    def one_try(self):
        sc = self.scfg
        self.say('watching the table')
        self.watch(float(sc['settle_s']))
        cands = []
        end = time.monotonic() + 3.0
        while not cands and time.monotonic() < end:
            with self.lock:
                cands = srt.candidates(self.tracker.stable(), sc, self.pcfg, self.skip, time.monotonic())
            if not cands:
                self.sleep(0.2)
        self.stop_watching()
        if not cands:
            self.say('nothing to sort', target=None)
            self.sleep(2.0)
            return
        tr = cands[0]
        target = tr.as_dict()
        t0 = time.monotonic()
        r = {'id': target['id'], 'class': tr.cls, 'x_mm': target['x_mm'], 'y_mm': target['y_mm'],
             'success': False}
        self.say('target #%d %s at (%.0f, %.0f) mm' % (tr.id, tr.cls, tr.x, tr.y), target=target)
        try:
            plan = srt.plan_for(tr, self.cfg, sc, self.pcfg, start=self.get_joints(),
                                poses={'home': self.runner.pose('home')})
        except pickplan.PlanError as e:
            self.skip.failed(tr.cls, tr.x, tr.y, time.monotonic(), now_skip=True)
            r.update(stage='plan', error=str(e))
            self.say('refused: %s' % e, warn=True)
            self.record(r)
            return
        r.update(bin=plan['bin'], est_s=plan['est_s'])
        steps, cut = plan['steps'], plan['split']

        self.say('picking #%d %s' % (tr.id, tr.cls))
        err = self.run_steps('sort: pick %s' % tr.cls, steps[:cut])
        if err:
            r.update(stage='pick', error=err)
            self.skip.failed(tr.cls, tr.x, tr.y, time.monotonic())
            self.record(r)
            self.recover()
            return
        self.sleep(0.3)
        holding = self.tof_holding()
        r['tof_holding'] = holding
        if holding is False:
            r.update(stage='grab', error='ToF: nothing between the fingers after the lift')
            self.say('grab missed (ToF)', warn=True)
            self.skip.failed(tr.cls, tr.x, tr.y, time.monotonic())
            self.record(r)
            self.recover()
            return

        self.say('carrying #%d %s to bin %s' % (tr.id, tr.cls, plan['bin']))
        err = self.run_steps('sort: to bin %s' % plan['bin'], steps[cut:])
        if err:
            r.update(stage='carry', error=err)
            self.record(r)
            self.recover()
            return

        self.say('checking #%d' % tr.id)
        self.watch(float(sc['confirm_s']))
        frames, _ = self.stop_watching()
        j = srt.judge_frames(target, frames, sc, self.pcfg, plan['bin'])
        r.update(gone=j['gone'], seen_in_bin=j['seen_in_bin'], seconds=round(time.monotonic() - t0, 1))
        r['success'] = bool(j['gone']) and holding is not False
        if r['success']:
            self.skip.done(tr.cls, tr.x, tr.y)
        else:
            r.update(stage='check', error='still seen at its old spot')
            self.skip.failed(tr.cls, tr.x, tr.y, time.monotonic())
        self.record(r)

    def main_loop(self):
        try:
            self.wait_inputs()
            self.say('going home')
            err = self.run_steps('sort: home', [{'pose': 'home'}, {'gripper': 'open'}])
            if err:
                raise Stopped("can't go home: %s" % err)
            limit = int(self.scfg['max_picks'])
            while not limit or len(self.results) < limit:
                self.wait_inputs()
                self.one_try()
            self.say('done: %d tries' % len(self.results))
        except Stopped as e:
            self.say('sorter stopped: %s' % e, warn=True)
        except Exception as e:           # report instead of dying silently
            self.say('sorter error: %s' % e, warn=True)
        finally:
            self.finish()

    def finish(self):
        s = srt.summary(self.results)
        with open(self.log_path, 'a') as f:
            f.write(json.dumps({'summary': s}) + '\n')
        self.get_logger().info('SUMMARY  tries %d  success %d (%.1f %%)  mean %s s  max %s s  '
                               'ToF missed %d  refused %d   log %s'
                               % (s['tries'], s['success'], s['rate_pct'], s['mean_s'], s['max_s'],
                                  s['tof_missed'], s['refused'], self.log_path))


def main():
    rclpy.init()
    node = Sorter()
    try:
        while rclpy.ok() and node.worker.is_alive():
            rclpy.spin_once(node, timeout_sec=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        node.stop_evt.set()
        node.runner.cancel()
        node.worker.join(timeout=3.0)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
