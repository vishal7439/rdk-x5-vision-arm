"""table_mapper - YOLO boxes (pixels) -> positions on the table (mm).

Subscribes /hobot_dnn_detection  ai_msgs/PerceptionTargets  (TROS dnn_node_example)
Publishes  /arm/table_targets      geometry_msgs/PoseArray  (metres, frame "table")
           /arm/table_targets_json std_msgs/String  [{"class", "score", "x_mm", "y_mm", "u", "v"}]
Optional: follow_class:="cup" publishes /arm/goal_point to hover over the best match
          of that class every few seconds (needs arm_driver + reach running).
Uses config/table_calib.json from stage2/05_calibrate_camera.py.
point:=solid (default, rev 8 front camera): fits an upright object to the whole box, using
the lens position in config/camera.json, so a tall object maps to its middle, not too far.
point:=base: the box edge nearest the camera plus half the object's width (no lens needed).
point:=center for the old overhead camera (rev 5); point:=bottom for the edge only.
"""
import json
import math
import time

import rclpy
from geometry_msgs.msg import Pose, PoseArray, PointStamped
from rclpy.node import Node
from std_msgs.msg import String

from .common import use_armlib

use_armlib()
from armlib import calib  # noqa: E402

try:
    from ai_msgs.msg import PerceptionTargets
except ImportError:            # not on a TROS system
    PerceptionTargets = None


class TableMapper(Node):
    def __init__(self):
        super().__init__('table_mapper')
        self.declare_parameter('image_width', 1920)
        self.declare_parameter('image_height', 1080)
        self.declare_parameter('min_score', 0.4)
        self.declare_parameter('classes', 'all')         # "cup,bottle" or "all"
        self.declare_parameter('point', 'solid')          # solid | base | bottom | center (see above)
        self.declare_parameter('follow_class', 'none')
        self.declare_parameter('hover_mm', 60.0)
        self.declare_parameter('follow_period_s', 3.0)
        if PerceptionTargets is None:
            raise RuntimeError('ai_msgs not found: source /opt/tros/humble/setup.bash')
        self.to_mm = calib.PixelToTable()
        self.get_logger().info('calibration %s, fit error %.2f mm, lens %s, point mode %s'
                               % (self.to_mm.meta['created'], self.to_mm.meta['rms_error_mm'],
                                  self.to_mm.lens, self.get_parameter('point').value))
        self.pub = self.create_publisher(PoseArray, '/arm/table_targets', 10)
        self.pub_json = self.create_publisher(String, '/arm/table_targets_json', 10)
        self.pub_goal = self.create_publisher(PointStamped, '/arm/goal_point', 10)
        self.create_subscription(PerceptionTargets, '/hobot_dnn_detection', self.on_targets, 10)
        self.last_follow = 0.0
        self.last_log = 0.0

    def on_targets(self, msg):
        w = self.get_parameter('image_width').value
        h = self.get_parameter('image_height').value
        min_score = self.get_parameter('min_score').value
        keep = [c.strip() for c in self.get_parameter('classes').value.split(',')
                if c.strip() and c.strip() != 'all']
        mode = self.get_parameter('point').value
        if mode not in calib.GROUND_MODES:
            mode = 'solid'
        found = []
        for t in msg.targets:
            for roi in t.rois:
                label = t.type or roi.type
                score = float(getattr(roi, 'confidence', 1.0))
                if score < min_score or (keep and label not in keep):
                    continue
                r = roi.rect
                u = r.x_offset + r.width / 2.0
                v = r.y_offset + r.height / 2.0
                x, y = self.to_mm.ground(r.x_offset, r.y_offset, r.width, r.height, w, h, mode)
                found.append({'class': label, 'score': round(score, 3), 'x_mm': round(x, 1),
                              'y_mm': round(y, 1), 'u': round(u, 1), 'v': round(v, 1)})
        pa = PoseArray()
        pa.header.stamp = msg.header.stamp
        pa.header.frame_id = 'table'
        for f in found:
            p = Pose()
            p.position.x, p.position.y = f['x_mm'] / 1000.0, f['y_mm'] / 1000.0
            p.orientation.w = 1.0
            pa.poses.append(p)
        self.pub.publish(pa)
        self.pub_json.publish(String(data=json.dumps(found)))
        now = time.monotonic()
        if found and now - self.last_log > 1.0:
            self.last_log = now
            self.get_logger().info(' | '.join('%s %.2f at (%.0f, %.0f) mm' % (f['class'], f['score'], f['x_mm'], f['y_mm'])
                                              for f in found[:5]))
        self.follow(found, now)

    def follow(self, found, now):
        cls = self.get_parameter('follow_class').value
        if cls in ('', 'none') or now - self.last_follow < self.get_parameter('follow_period_s').value:
            return
        match = [f for f in found if f['class'] == cls and 175 <= math.hypot(f['x_mm'], f['y_mm']) <= 285]
        if not match:
            return
        best = max(match, key=lambda f: f['score'])
        g = PointStamped()
        g.header.frame_id = 'table'
        g.point.x, g.point.y = best['x_mm'] / 1000.0, best['y_mm'] / 1000.0
        g.point.z = self.get_parameter('hover_mm').value / 1000.0
        self.pub_goal.publish(g)
        self.last_follow = now
        self.get_logger().info('following %s at (%.0f, %.0f) mm' % (cls, best['x_mm'], best['y_mm']))


def main():
    rclpy.init()
    node = TableMapper()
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
