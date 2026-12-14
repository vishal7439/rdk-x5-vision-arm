#!/usr/bin/env bash
# Stage 2 (ROS 2 way) - camera + YOLO11 on the BPU + pixel-to-table mapping.
# Needs config/table_calib.json (run stage2/05_calibrate_camera.py first, with no ROS camera running).
# Web view: http://<board IP>:8000      Stop with Ctrl+C.
#   bash stage2/11_ros2_vision.sh                      map every detection to table mm
#   bash stage2/11_ros2_vision.sh follow_class:=cup    arm hovers over the cup (needs 10_ros2_arm.sh)
cd "$(dirname "$0")/.." || exit 1
if systemctl is-active --quiet rdk-arm 2>/dev/null; then
  echo "The rdk-arm service (started at power-on) already runs the arm, the app bridge and the camera."
  echo "Use the IrisArm app, or stop the service first:  bash stage3/autostart.sh stop"
  exit 1
fi
[ -f config/table_calib.json ] || { echo "Run stage2/05_calibrate_camera.py first."; exit 1; }
source setup_env.sh
mkdir -p run && cd run
[ -d config ] || cp -r /opt/tros/${TROS_DISTRO}/lib/dnn_node_example/config/ .
export CAM_TYPE=mipi
echo "Web view: http://$(hostname -I | awk '{print $1}'):8000"
ros2 launch rdk_arm vision.launch.py "$@"
