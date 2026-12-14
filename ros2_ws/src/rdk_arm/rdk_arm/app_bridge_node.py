"""app_bridge - HTTP bridge between the Android app and the ROS 2 arm nodes.

Serves JSON on 0.0.0.0:5001 (parameter `port`). Needs arm_driver + reach running
(stage2/10_ros2_arm.sh); the vision launch (stage2/11_ros2_vision.sh) adds the live
camera (port 8000) and the detected objects.

  GET  /api/state            joints, grip point, status, poses, sequences, objects
  POST /api/joints           {"m4": 10, "m3": -50}          degrees, any subset
  POST /api/gripper          {"action": "open" | "close"}  or {"deg": 12}
  POST /api/home             take control again / go home
  POST /api/stop             release every servo and cancel a running sequence
  POST /api/pose             {"name": "home"}
  POST /api/sequence         {"name": "pick_place", "loops": 1}
  POST /api/sequence/cancel
  POST /api/goto             {"x_mm": 250, "y_mm": -60, "z_mm": 60}
  POST /api/pick             {"x_mm": 250, "y_mm": -60, "label": "cup", "grip_width_mm": 25,
                              "grip_z_mm": 15, "hover_z_mm": 70}   pick it, drop it in the bin
                             (bin and defaults: config/pick_object.json; plan: armlib/pickplan.py)
  POST /api/steps            {"name": "sort", "steps": [{"pose": "home"}, {"gripper": "open"}], "loops": 1}
                             run steps (same format as config/poses/NAME.json) - the IrisArm app's tasks
  POST /api/teach            {"name": "above_bin"}   save the current joint angles as a taught pose
  POST /api/teach/delete     {"name": "above_bin"}   remove a taught pose
/api/state also has "tof" when the tof node runs (gripper VL53L0X, /arm/tof):
  {"ok", "mm", "object_height_mm", "holding", "pointing_down", "age_s"}
"""
import json
import math
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import rclpy
from geometry_msgs.msg import PointStamped
from rclpy.node import Node
from sensor_msgs.msg import JointState, Range
from std_msgs.msg import String
from std_srvs.srv import Trigger

from .common import JOINTS, deg_to_js, js_to_deg, use_armlib
from .sequence_runner import POSE_DIR, SequenceRunner

use_armlib()
from armlib import kinematics as kin  # noqa: E402
from armlib import pickplan  # noqa: E402
from armlib.config import load_arm_config, load_json, save_json  # noqa: E402
from armlib.tof_fusion import fuse as tof_fuse, load_tof_config  # noqa: E402

REACH_MM = (180, 285)
STEP_KEYS = ('pose', 'xyz', 'xyz_joint', 'gripper', 'gripper_deg', 'grip_width_mm', 'wait')


class NotFound(Exception):
    pass


def host_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))          # no packet is sent; picks the outgoing interface
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return '127.0.0.1'


class AppBridge(Node):
    def __init__(self):
        super().__init__('app_bridge')
        self.declare_parameter('port', 5001)
        self.cfg = load_arm_config()
        self.lock = threading.Lock()
        self.joints, self.joints_t = None, 0.0
        self.status, self.reach_status = 'waiting for arm_driver', ''
        self.targets, self.targets_t = [], 0.0
        self.tof_cfg = load_tof_config()
        self.tof_mm, self.tof_t = None, None          # None time = no tof node seen yet
        self.pub_cmd = self.create_publisher(JointState, '/arm/joint_command', 10)
        self.pub_goal = self.create_publisher(PointStamped, '/arm/goal_point', 10)
        self.create_subscription(JointState, '/arm/joint_states', self.on_joints, 10)
        self.create_subscription(String, '/arm/status', self.on_status, 10)
        self.create_subscription(String, '/arm/reach_status', self.on_reach, 10)
        self.create_subscription(String, '/arm/table_targets_json', self.on_targets, 10)
        self.create_subscription(Range, '/arm/tof', self.on_tof, 10)
        self.clients_ = {n: self.create_client(Trigger, '/arm/' + n)
                         for n in ('home', 'release', 'gripper_open', 'gripper_close')}
        self.runner = SequenceRunner(self.send_joints, self.get_joints, self.cfg,
                                     log=lambda s: self.get_logger().info(s))
        port = int(self.get_parameter('port').value)
        self.http = ThreadingHTTPServer(('0.0.0.0', port), make_handler(self))
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.get_logger().info('Android app: connect to %s:%d' % (host_ip(), port))

    # -- ROS callbacks -------------------------------------------------------
    def on_joints(self, msg):
        with self.lock:
            self.joints, self.joints_t = js_to_deg(msg), time.monotonic()

    def on_status(self, msg):
        with self.lock:
            self.status = msg.data

    def on_reach(self, msg):
        with self.lock:
            self.reach_status = msg.data

    def on_tof(self, msg):
        r = msg.range
        mm = None if (r != r or r == float('inf') or r <= 0.0) else r * 1000.0
        with self.lock:
            self.tof_mm, self.tof_t = mm, time.monotonic()

    def on_targets(self, msg):
        try:
            found = json.loads(msg.data)
        except ValueError:
            return
        with self.lock:
            self.targets, self.targets_t = found, time.monotonic()

    # -- helpers for the runner and the handler ------------------------------
    def get_joints(self):
        with self.lock:
            return dict(self.joints) if self.joints else None

    def send_joints(self, target):
        cur = self.get_joints()
        if cur is None:
            raise RuntimeError('arm_driver is not running (no /arm/joint_states)')
        j = dict(cur)
        j.update({k: float(v) for k, v in target.items() if k in JOINTS})
        self.pub_cmd.publish(deg_to_js(JointState, j, self.get_clock().now().to_msg()))

    def call(self, name, timeout=3.0):
        cli = self.clients_[name]
        if not cli.service_is_ready():
            raise RuntimeError('service /arm/%s not available - is arm_driver running?' % name)
        done = threading.Event()
        fut = cli.call_async(Trigger.Request())
        fut.add_done_callback(lambda f: done.set())
        if not done.wait(timeout):
            raise RuntimeError('/arm/%s did not answer' % name)
        res = fut.result()
        return bool(res.success), res.message

    def pose_names(self):
        taught_path = os.path.join(POSE_DIR, 'taught.json')
        taught = load_json(taught_path) if os.path.isfile(taught_path) else {}
        return list(self.cfg['poses'].keys()) + [n for n in taught if n not in self.cfg['poses']]

    def state(self):
        now = time.monotonic()
        with self.lock:
            joints = dict(self.joints) if self.joints else None
            status, reach = self.status, self.reach_status
            targets = [dict(t) for t in self.targets] if now - self.targets_t < 2.0 else []
            vision = now - self.targets_t < 2.0
            driver = self.joints is not None and now - self.joints_t < 1.0
            tof_mm, tof_t = self.tof_mm, self.tof_t
        tcp = [round(float(v), 1) for v in kin.tcp(joints)] if joints else None
        pc = pickplan.load_pick_config()
        for t in targets:
            t['dist_mm'] = round(math.hypot(t.get('x_mm', 0.0), t.get('y_mm', 0.0)), 1)
            t['in_bin'] = pickplan.in_bin(t.get('x_mm', 0.0), t.get('y_mm', 0.0), pc)
        tof = None
        if tof_t is not None:
            age = now - tof_t
            tof = tof_fuse(tof_mm if age < 1.0 else None, joints, self.cfg, self.tof_cfg)
            tof['ok'] = tof['ok'] and age < 1.0
            tof['age_s'] = round(age, 2)
        return {
            'ok': True, 'robot': 'RDK X5 Arm', 'driver': driver, 'tof': tof,
            'joints': {k: round(v, 1) for k, v in joints.items()} if joints else None,
            'tcp_mm': tcp, 'status': status, 'reach_status': reach,
            'limits': {n: self.cfg['joints'][n]['limits'] for n in JOINTS},
            'labels': {n: self.cfg['joints'][n].get('label', n) for n in JOINTS},
            'gripper': {'open': self.cfg['gripper']['open_deg'], 'closed': self.cfg['gripper']['closed_deg']},
            'poses': self.pose_names(), 'sequences': SequenceRunner.names(),
            'sequence': self.runner.progress(),
            'targets': targets, 'vision': vision,
            'reach_mm': list(REACH_MM), 'camera_port': 8000,
            'pick': {k: pc[k] for k in ('bin_xyz_mm', 'bin_radius_mm', 'carry_z_mm', 'grip_width_mm',
                                        'grip_z_mm', 'hover_z_mm', 'width_range_mm', 'grip_z_range_mm',
                                        'hover_z_range_mm')},
        }

    def handle_api(self, path, data):
        if path == '/api/joints':
            self.send_joints(data)
            return {'ok': True}
        if path == '/api/gripper':
            if 'deg' in data:
                self.send_joints({'m1': float(data['deg'])})
                return {'ok': True}
            ok, msg = self.call('gripper_open' if data.get('action') == 'open' else 'gripper_close')
            return {'ok': ok, 'message': msg}
        if path == '/api/home':
            ok, msg = self.call('home')
            return {'ok': ok, 'message': msg}
        if path == '/api/stop':
            self.runner.cancel()
            ok, msg = self.call('release')
            return {'ok': ok, 'message': msg}
        if path == '/api/pose':
            name = data.get('name', '')
            taught_path = os.path.join(POSE_DIR, 'taught.json')
            taught = load_json(taught_path) if os.path.isfile(taught_path) else {}
            pose = taught.get(name) or self.cfg['poses'].get(name)
            if pose is None:
                raise KeyError('no pose called %s' % name)
            self.send_joints(pose)
            return {'ok': True}
        if path == '/api/sequence':
            ok, msg = self.runner.start(data.get('name', 'pick_place'), int(data.get('loops', 1)))
            return {'ok': ok, 'message': msg}
        if path == '/api/sequence/cancel':
            self.runner.cancel()
            return {'ok': True}
        if path == '/api/goto':
            if 'x_mm' not in data or 'y_mm' not in data:
                raise ValueError('x_mm and y_mm are needed')
            g = PointStamped()
            g.header.frame_id = 'table'
            g.point.x = float(data['x_mm']) / 1000.0
            g.point.y = float(data['y_mm']) / 1000.0
            g.point.z = float(data.get('z_mm', 60.0)) / 1000.0
            self.pub_goal.publish(g)
            return {'ok': True}
        if path == '/api/pick':
            return self.pick(data)
        if path == '/api/steps':
            return self.run_steps(data)
        if path == '/api/teach':
            return self.teach(data)
        if path == '/api/teach/delete':
            return self.forget(data)
        raise NotFound('unknown path %s' % path)

    def _not_released(self):
        with self.lock:
            status = self.status
        if status.startswith('released'):
            raise ValueError('The servos are released (STOP). Tap Home first.')

    def run_steps(self, data):
        """The IrisArm app's tasks: a list of sequence steps, run on the sequence runner."""
        steps = data.get('steps')
        if not isinstance(steps, list) or not steps:
            raise ValueError('steps must be a non-empty list')
        for s in steps:
            if not isinstance(s, dict) or not any(k in s for k in STEP_KEYS):
                raise ValueError('unknown step %s (use one of %s)' % (s, ', '.join(STEP_KEYS)))
        loops = max(1, min(50, int(data.get('loops', 1))))
        self._not_released()
        ok, msg = self.runner.start_steps(str(data.get('name') or 'task'), steps, loops)
        if not ok:
            raise ValueError(msg)
        return {'ok': True, 'message': 'started %d steps' % len(steps)}

    @staticmethod
    def _pose_name(data):
        name = str(data.get('name', '')).strip().lower().replace(' ', '_')
        name = ''.join(c for c in name if c.isalnum() or c == '_')
        if not name:
            raise ValueError('give the pose a name')
        return name

    def teach(self, data):
        """Save the current joint angles as a named pose (config/poses/taught.json)."""
        name = self._pose_name(data)
        if name in self.cfg['poses']:
            raise ValueError('%s is a built-in pose; pick another name' % name)
        self._not_released()
        cur = self.get_joints()
        if cur is None:
            raise RuntimeError('arm_driver is not running (no /arm/joint_states)')
        path = os.path.join(POSE_DIR, 'taught.json')
        poses = load_json(path) if os.path.isfile(path) else {}
        poses[name] = {n: round(cur[n], 1) for n in JOINTS}
        save_json(path, poses)
        self.get_logger().info('taught pose %s: %s' % (name, poses[name]))
        return {'ok': True, 'message': 'saved pose %s' % name, 'pose': poses[name]}

    def forget(self, data):
        name = self._pose_name(data)
        if name in self.cfg['poses']:
            raise ValueError('%s is a built-in pose and cannot be removed' % name)
        path = os.path.join(POSE_DIR, 'taught.json')
        poses = load_json(path) if os.path.isfile(path) else {}
        if name not in poses:
            raise ValueError('no taught pose called %s' % name)
        del poses[name]
        save_json(path, poses)
        return {'ok': True, 'message': 'removed pose %s' % name}

    def pick(self, data):
        """Plan the whole pick (checked before anything moves), then run it."""
        if 'x_mm' not in data or 'y_mm' not in data:
            raise ValueError('x_mm and y_mm are needed')
        if self.runner.running():
            raise ValueError('a sequence is already running - wait or tap Cancel')
        with self.lock:
            status = self.status
        if status.startswith('released'):
            raise ValueError('The servos are released (STOP). Tap Home first.')
        cur = self.get_joints()
        if cur is None:
            raise RuntimeError('arm_driver is not running (no /arm/joint_states)')
        label = str(data.get('label') or 'object')

        def num(key):
            return None if data.get(key) is None else float(data[key])
        try:
            plan = pickplan.plan_pick(self.cfg, float(data['x_mm']), float(data['y_mm']),
                                      grip_width_mm=num('grip_width_mm'), grip_z_mm=num('grip_z_mm'),
                                      hover_z_mm=num('hover_z_mm'), start=cur,
                                      poses={'home': self.runner.pose('home')}, label=label)
        except pickplan.PlanError as e:
            self.get_logger().warn('pick refused: %s' % e)
            raise ValueError(str(e))
        ok, msg = self.runner.start_steps('pick ' + label, plan['steps'])
        if not ok:
            raise ValueError(msg)
        self.get_logger().info(plan['message'])
        return {'ok': True, 'message': plan['message'], 'approach_z_mm': plan['approach_z_mm'],
                'est_s': plan['est_s']}

    def shutdown(self):
        self.runner.cancel()
        self.http.shutdown()


def make_handler(bridge):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):      # keep the terminal quiet
            pass

        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split('?')[0]
            if path == '/api/state':
                self._send(200, bridge.state())
            elif path in ('/', '/api'):
                self._send(200, {'ok': True, 'robot': 'RDK X5 Arm', 'help': __doc__})
            else:
                self._send(404, {'ok': False, 'error': 'unknown path %s' % path})

        def do_POST(self):
            path = self.path.split('?')[0]
            try:
                n = int(self.headers.get('Content-Length') or 0)
                data = json.loads(self.rfile.read(n) or b'{}') if n else {}
                self._send(200, bridge.handle_api(path, data))
            except NotFound as e:
                self._send(404, {'ok': False, 'error': str(e)})
            except Exception as e:
                self._send(400, {'ok': False, 'error': str(e).strip("'")})
    return Handler


def main():
    rclpy.init()
    node = AppBridge()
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
