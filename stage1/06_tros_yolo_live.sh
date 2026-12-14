#!/usr/bin/env bash
# Stage 1 (ROS 2 way) - live YOLO11 on the BPU with the MIPI camera, shown in a browser.
# Uses the official TROS dnn_node_example. Open  http://<board IP>:8000  on your PC.
# Stop with Ctrl+C.   Run:  bash stage1/06_tros_yolo_live.sh
cd "$(dirname "$0")/.." || exit 1
if systemctl is-active --quiet rdk-arm 2>/dev/null; then
  echo "The rdk-arm service (started at power-on) already runs the arm, the app bridge and the camera."
  echo "Use the IrisArm app, or stop the service first:  bash stage3/autostart.sh stop"
  exit 1
fi
source /opt/tros/humble/setup.bash || { echo "TROS not found"; exit 1; }
mkdir -p run && cd run
[ -d config ] || cp -r /opt/tros/${TROS_DISTRO}/lib/dnn_node_example/config/ .
export CAM_TYPE=mipi
echo "Web view: http://$(hostname -I | awk '{print $1}'):8000"
ros2 launch dnn_node_example dnn_node_example.launch.py \
  dnn_example_config_file:=config/yolov11workconfig.json \
  dnn_example_image_width:=1920 dnn_example_image_height:=1080
