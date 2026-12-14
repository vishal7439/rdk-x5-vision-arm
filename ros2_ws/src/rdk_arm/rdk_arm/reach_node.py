"""reach - inverse kinematics in ROS 2.

Subscribes /arm/goal_point  geometry_msgs/PointStamped  (grip point target, metres,
frame "table": x forward, y left, z up from the table under the base centre).
Solves m5, m4, m3 with armlib.kinematics.ik (safe solutions only) and publishes
/arm/joint_command. Example:
  ros2 topic pub --once /arm/goal_point geometry_msgs/msg/PointStamped "{point: {x: 0.22, y: -0.06, z: 0.06}}"
"""
import rclpy
from geometry_msgs.msg import PointStamped
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import String

from .common import deg_to_js, js_to_deg, use_armlib

use_armlib()
from armlib import kinematics as kin, safety  # noqa: E402
from armlib.config import load_arm_config  # noqa: E402


class Reach(Node):
    def __init__(self):
        super().__init__('reach')
        self.declare_parameter('config_file', '')
        self.cfg = load_arm_config(self.get_parameter('config_file').value or None)
        self.state = None
        self.pub = self.create_publisher(JointState, '/arm/joint_command', 10)
        self.pub_status = self.create_publisher(String, '/arm/reach_status', 10)
        self.create_subscription(JointState, '/arm/joint_states', lambda m: setattr(self, 'state', js_to_deg(m)), 10)
        self.create_subscription(PointStamped, '/arm/goal_point', self.on_goal, 10)

    def on_goal(self, msg):
        xyz = (msg.point.x * 1000.0, msg.point.y * 1000.0, msg.point.z * 1000.0)
        cur = self.state or self.cfg['poses']['home']
        try:
            j = kin.ik(xyz, m2=cur.get('m2', 0.0), m1=cur.get('m1', 0.0), current=cur,
                       limits={k: self.cfg['joints'][k]['limits'] for k in ('m3', 'm4', 'm5')},
                       accept=safety.accept_fn(self.cfg))
        except kin.IKError as e:
            self.get_logger().warn(str(e))
            self.pub_status.publish(String(data='unreachable: %s' % e))
            return
        target = dict(cur)
        target.update({k: j[k] for k in ('m5', 'm4', 'm3')})
        self.pub.publish(deg_to_js(JointState, target, self.get_clock().now().to_msg()))
        text = 'goal (%.0f, %.0f, %.0f) mm -> M5 %.1f M4 %.1f M3 %.1f' % (*xyz, j['m5'], j['m4'], j['m3'])
        self.get_logger().info(text)
        self.pub_status.publish(String(data=text))


def main():
    rclpy.init()
    node = Reach()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
