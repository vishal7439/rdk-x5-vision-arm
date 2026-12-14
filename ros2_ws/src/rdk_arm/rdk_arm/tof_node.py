"""tof - the VL53L0X on the gripper, published as sensor_msgs/Range on /arm/tof.

Settings come from config/tof.json (bus 0 = 40-pin pins 27/28, address 0x29, 20 Hz).
range is in metres; +inf when nothing is in range (REP 117). If the sensor is
missing or an I2C read fails, the node says so and tries again every 5 s instead of
stopping, so the rest of the arm keeps working.
  ros2 run rdk_arm tof
"""
import math
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Range

from .common import use_armlib

use_armlib()
from armlib.tof_fusion import load_tof_config  # noqa: E402
from armlib.vl53l0x import VL53L0X  # noqa: E402


class TofNode(Node):
    def __init__(self):
        super().__init__('tof')
        self.cfg = load_tof_config()
        self.declare_parameter('rate_hz', float(self.cfg['rate_hz']))
        self.pub = self.create_publisher(Range, '/arm/tof', 10)
        self.sensor = None
        self.next_try = 0.0
        self.max_mm = float(self.cfg['max_mm'])
        rate = float(self.get_parameter('rate_hz').value)
        self.create_timer(1.0 / max(1.0, rate), self.tick)

    def open_sensor(self):
        try:
            s = VL53L0X(bus=int(self.cfg['i2c_bus']), address=int(self.cfg['address']),
                        timing_budget_ms=int(self.cfg['timing_budget_ms']))
            s.start_continuous()
            self.sensor = s
            self.get_logger().info('VL53L0X ready on /dev/i2c-%s at 0x%02X, publishing /arm/tof'
                                   % (self.cfg['i2c_bus'], int(self.cfg['address'])))
        except Exception as e:
            self.sensor = None
            self.next_try = time.monotonic() + 5.0
            self.get_logger().warn('VL53L0X not ready (%s). Check SDA -> pin 27, SCL -> pin 28, VIN -> 3.3 V. '
                                   'Trying again in 5 s.' % e)

    def tick(self):
        if self.sensor is None:
            if time.monotonic() >= self.next_try:
                self.open_sensor()
            return
        try:
            mm = self.sensor.read_mm(self.max_mm)
        except Exception as e:
            self.get_logger().warn('VL53L0X read failed (%s), reopening' % e)
            try:
                self.sensor.close()
            except Exception:
                pass
            self.sensor = None
            self.next_try = time.monotonic() + 1.0
            return
        m = Range()
        m.header.stamp = self.get_clock().now().to_msg()
        m.header.frame_id = 'tof_link'
        m.radiation_type = Range.INFRARED
        m.field_of_view = math.radians(25.0)
        m.min_range = 0.03
        m.max_range = self.max_mm / 1000.0
        m.range = math.inf if mm is None else mm / 1000.0
        self.pub.publish(m)

    def shutdown(self):
        if self.sensor is not None:
            self.sensor.close()


def main():
    rclpy.init()
    node = TofNode()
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
