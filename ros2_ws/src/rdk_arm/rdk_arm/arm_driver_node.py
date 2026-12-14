"""arm_driver - the only node that talks to the PCA9685.

Subscribes  /arm/joint_command  sensor_msgs/JointState  (names m1..m5, radians)
Publishes   /arm/joint_states   sensor_msgs/JointState  (commanded, radians, 20 Hz)
            /arm/tcp            geometry_msgs/PointStamped (grip point, metres, frame "table")
            /arm/status         std_msgs/String  (moving / reached / refused: ... / released)
Services    /arm/home  /arm/release  /arm/gripper_open  /arm/gripper_close   (std_srvs/Trigger)
Every target and every step on the way is checked by armlib.safety first.
Parameters: config_file (default repo config/arm.json), dry_run (bool), speed_dps (0 = config).
"""
import math
import time

import rclpy
from geometry_msgs.msg import PointStamped
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from std_srvs.srv import Trigger

from .common import JOINTS, deg_to_js, js_to_deg, use_armlib

use_armlib()
from armlib import kinematics as kin, safety  # noqa: E402
from armlib.config import load_arm_config  # noqa: E402
from armlib.servos import Arm  # noqa: E402


class ArmDriver(Node):
    def __init__(self):
        super().__init__('arm_driver')
        self.declare_parameter('config_file', '')
        self.declare_parameter('dry_run', False)
        self.declare_parameter('speed_dps', 0.0)
        self.declare_parameter('home_on_start', True)
        path = self.get_parameter('config_file').value or None
        self.cfg = load_arm_config(path)
        self.arm = Arm(self.cfg, dry_run=self.get_parameter('dry_run').value,
                       log=lambda s: self.get_logger().info(s))
        self.speed = self.get_parameter('speed_dps').value or self.cfg['motion']['default_speed_dps']
        self.rate = float(self.cfg['motion'].get('rate_hz', 50))
        self.plan = None                      # (start, goal, t0, duration)

        self.pub_js = self.create_publisher(JointState, '/arm/joint_states', 10)
        self.pub_tcp = self.create_publisher(PointStamped, '/arm/tcp', 10)
        self.pub_status = self.create_publisher(String, '/arm/status', 10)
        self.create_subscription(JointState, '/arm/joint_command', self.on_command, 10)
        self.create_service(Trigger, '/arm/home', self.srv_home)
        self.create_service(Trigger, '/arm/release', self.srv_release)
        self.create_service(Trigger, '/arm/gripper_open', lambda q, r: self.srv_gripper(r, 'open_deg'))
        self.create_service(Trigger, '/arm/gripper_close', lambda q, r: self.srv_gripper(r, 'closed_deg'))
        self.create_timer(1.0 / self.rate, self.step)
        self.create_timer(0.05, self.publish_state)

        if self.get_parameter('home_on_start').value:
            self.arm.command(self.cfg['poses']['home'])
            self.say('home (jumped there at start)')
        else:
            self.say('released - call /arm/home to take control')

    # -- helpers -------------------------------------------------------------
    def say(self, text, warn=False):
        if warn:
            self.get_logger().warning(text)
        else:
            self.get_logger().info(text)
        self.pub_status.publish(String(data=text))

    def start_plan(self, goal):
        start = dict(self.arm.state)
        need = 0.0
        for n in JOINTS:
            vmax = min(self.speed, self.cfg['joints'][n].get('max_speed_dps', self.speed))
            need = max(need, abs(goal[n] - start[n]) / max(vmax, 1e-3))
        self.plan = (start, goal, time.monotonic(), max(need, 1.0 / self.rate))
        self.say('moving')

    def set_goal(self, target):
        if self.arm.released or self.arm.state is None:
            self.say('released - call /arm/home first', warn=True)
            return False
        goal = self.arm.full(target)
        bad = safety.problems(goal, self.cfg)
        if bad:
            self.say('refused: ' + '; '.join(bad), warn=True)
            return False
        self.start_plan(goal)
        return True

    # -- callbacks -----------------------------------------------------------
    def on_command(self, msg):
        target = js_to_deg(msg)
        if target:
            self.set_goal(target)

    def step(self):
        if self.plan is None or self.arm.released:
            return
        start, goal, t0, dur = self.plan
        a = min(1.0, (time.monotonic() - t0) / dur)
        e = a * a * (3 - 2 * a)
        j = {n: start[n] + (goal[n] - start[n]) * e for n in JOINTS}
        bad = safety.problems(j, self.cfg)
        if bad:
            self.plan = None
            self.say('stopped on the way: ' + '; '.join(bad), warn=True)
            return
        self.arm.command(j, check=False)
        if a >= 1.0:
            self.plan = None
            self.say('reached')

    def publish_state(self):
        if self.arm.state is None:
            return
        now = self.get_clock().now().to_msg()
        self.pub_js.publish(deg_to_js(JointState, self.arm.state, now))
        p = kin.tcp(self.arm.state) / 1000.0
        pt = PointStamped()
        pt.header.stamp = now
        pt.header.frame_id = 'table'
        pt.point.x, pt.point.y, pt.point.z = float(p[0]), float(p[1]), float(p[2])
        self.pub_tcp.publish(pt)

    def srv_home(self, req, res):
        if self.arm.released or self.arm.state is None:
            self.arm.command(self.cfg['poses']['home'])
            self.say('home (jumped there after release)')
            res.success = True
        else:
            res.success = self.set_goal(self.cfg['poses']['home'])
        res.message = 'home'
        return res

    def srv_release(self, req, res):
        self.plan = None
        self.arm.release()
        self.say('released')
        res.success, res.message = True, 'servos limp'
        return res

    def srv_gripper(self, res, key):
        res.success = self.set_goal({'m1': self.cfg['gripper'][key]})
        res.message = key
        return res

    def shutdown(self):
        try:
            self.arm.release()
            self.arm.close()
        except Exception:
            pass


def main():
    rclpy.init()
    node = ArmDriver()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
