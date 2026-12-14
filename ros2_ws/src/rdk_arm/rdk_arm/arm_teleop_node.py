"""arm_teleop - keyboard control through ROS 2 (needs arm_driver running).

  1..5 pick a joint     UP/+ and DOWN/- move it     LEFT/RIGHT step 1/2/5/10 deg
  o / c gripper         h home (service)            r release (service)     q quit
Publishes /arm/joint_command, reads /arm/joint_states and /arm/status.
Run it in its own terminal:  ros2 run rdk_arm arm_teleop
"""
import threading

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from std_srvs.srv import Trigger

from .common import JOINTS, deg_to_js, js_to_deg, use_armlib

use_armlib()
from armlib.config import load_arm_config  # noqa: E402
from armlib.keys import RawKeys  # noqa: E402

STEPS = [1, 2, 5, 10]


class Teleop(Node):
    def __init__(self):
        super().__init__('arm_teleop')
        self.cfg = load_arm_config()
        self.state = None
        self.pub = self.create_publisher(JointState, '/arm/joint_command', 10)
        self.create_subscription(JointState, '/arm/joint_states', self.on_state, 10)
        self.create_subscription(String, '/arm/status', lambda m: print('  [driver] ' + m.data), 10)
        self.home = self.create_client(Trigger, '/arm/home')
        self.release = self.create_client(Trigger, '/arm/release')

    def on_state(self, msg):
        self.state = js_to_deg(msg)

    def send(self, target):
        if self.state is None:
            print('  no /arm/joint_states yet - is arm_driver running?')
            return
        j = dict(self.state)
        j.update(target)
        self.pub.publish(deg_to_js(JointState, j, self.get_clock().now().to_msg()))


def main():
    rclpy.init()
    node = Teleop()
    threading.Thread(target=rclpy.spin, args=(node,), daemon=True).start()
    print(__doc__)
    sel, si = 'm4', 2
    try:
        with RawKeys() as keys:
            while rclpy.ok():
                k = keys.get(0.2)
                if k is None:
                    continue
                if k == 'q':
                    break
                if len(k) == 1 and k in '12345':
                    sel = 'm' + k
                elif k in ('UP', '+', '=') and node.state:
                    node.send({sel: node.state[sel] + STEPS[si]})
                elif k in ('DOWN', '-', '_') and node.state:
                    node.send({sel: node.state[sel] - STEPS[si]})
                elif k == 'LEFT':
                    si = max(0, si - 1)
                elif k == 'RIGHT':
                    si = min(len(STEPS) - 1, si + 1)
                elif k == 'o':
                    node.send({'m1': node.cfg['gripper']['open_deg']})
                elif k == 'c':
                    node.send({'m1': node.cfg['gripper']['closed_deg']})
                elif k == 'h':
                    node.home.call_async(Trigger.Request())
                elif k == 'r':
                    node.release.call_async(Trigger.Request())
                if node.state:
                    print('  ' + '  '.join('%s%s %6.1f' % ('>' if n == sel else ' ', n.upper(), node.state[n])
                                           for n in JOINTS) + '   step %d' % STEPS[si])
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
