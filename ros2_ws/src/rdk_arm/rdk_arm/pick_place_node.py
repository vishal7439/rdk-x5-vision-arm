"""pick_place - plays the taught pick-and-place sequence through ROS 2.

Same JSON as stage2/04_replay.py (config/poses/pick_place.json by default).
Sends each step on /arm/joint_command and waits until /arm/joint_states gets there.
  ros2 run rdk_arm pick_place --ros-args -p loops:=3
"""
import math
import os
import time

import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState

from .common import JOINTS, deg_to_js, js_to_deg, use_armlib

ROOT = use_armlib()
from armlib import kinematics as kin, safety  # noqa: E402
from armlib.config import load_arm_config, load_json  # noqa: E402


class PickPlace(Node):
    def __init__(self):
        super().__init__('pick_place')
        self.declare_parameter('file', os.path.join(ROOT, 'config', 'poses', 'pick_place.json'))
        self.declare_parameter('loops', 1)
        self.cfg = load_arm_config()
        self.state = None
        self.pub = self.create_publisher(JointState, '/arm/joint_command', 10)
        self.create_subscription(JointState, '/arm/joint_states', lambda m: setattr(self, 'state', js_to_deg(m)), 10)
        taught = os.path.join(ROOT, 'config', 'poses', 'taught.json')
        self.taught = load_json(taught) if os.path.isfile(taught) else {}

    def wait_state(self, timeout=10.0):
        t0 = time.monotonic()
        while self.state is None and time.monotonic() - t0 < timeout:
            rclpy.spin_once(self, timeout_sec=0.1)
        return self.state is not None

    def go(self, target, tol=1.0, timeout=20.0):
        j = dict(self.state)
        j.update(target)
        self.pub.publish(deg_to_js(JointState, j, self.get_clock().now().to_msg()))
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            rclpy.spin_once(self, timeout_sec=0.05)
            if all(abs(self.state[n] - j[n]) <= tol for n in JOINTS):
                return True
        raise RuntimeError('did not reach %s (refused or stalled - see /arm/status)' % target)

    def line(self, xyz, m2=None, step_mm=10.0):
        start = kin.tcp(self.state)
        goal = np.asarray(xyz, dtype=float)
        n = max(1, int(math.ceil(np.linalg.norm(goal - start) / step_mm)))
        for i in range(1, n + 1):
            p = start + (goal - start) * i / n
            j = kin.ik(p, m2=self.state['m2'] if m2 is None else m2, m1=self.state['m1'], current=self.state,
                       limits={k: self.cfg['joints'][k]['limits'] for k in ('m3', 'm4', 'm5')},
                       accept=safety.accept_fn(self.cfg))
            self.go({k: j[k] for k in ('m5', 'm4', 'm3', 'm2')}, tol=1.5)

    def step(self, s):
        if 'wait' in s:
            time.sleep(float(s['wait']))
        elif 'xyz' in s:
            self.line(s['xyz'], s.get('m2'))
        elif 'pose' in s:
            pose = self.taught.get(s['pose']) or self.cfg['poses'].get(s['pose'])
            if pose is None:
                raise KeyError('pose "%s" not taught yet' % s['pose'])
            self.go(pose)
        elif 'gripper' in s:
            self.go({'m1': self.cfg['gripper']['open_deg' if s['gripper'] == 'open' else 'closed_deg']})
        elif 'gripper_deg' in s:
            self.go({'m1': float(s['gripper_deg'])})
        elif 'grip_width_mm' in s:
            self.go({'m1': kin.grip_angle_for_width(float(s['grip_width_mm']))})

    def run(self):
        seq = load_json(self.get_parameter('file').value)
        if not self.wait_state():
            self.get_logger().error('no /arm/joint_states - start arm_driver first')
            return
        for loop in range(1, int(self.get_parameter('loops').value) + 1):
            t0 = time.monotonic()
            for i, s in enumerate(seq['steps'], 1):
                self.step(s)
                self.get_logger().info('loop %d step %d %s' % (loop, i, s))
            self.get_logger().info('loop %d done in %.1f s' % (loop, time.monotonic() - t0))


def main():
    rclpy.init()
    node = PickPlace()
    try:
        node.run()
    except (KeyboardInterrupt, RuntimeError, KeyError, kin.IKError) as e:
        node.get_logger().warn('stopped: %s' % e)
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
