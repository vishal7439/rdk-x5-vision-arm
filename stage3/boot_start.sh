#!/usr/bin/env bash
# Started by the rdk-arm service at power-on (stage3/autostart.sh install).
# Servo driver (limp until Home in the app) + app bridge on port 5001 + camera with YOLO11.
# You can also run it by hand to test:  bash stage3/boot_start.sh
cd "$(dirname "$0")/.." || exit 1
export HOME="${HOME:-/root}"
source setup_env.sh
mkdir -p run && cd run
[ -d config ] || cp -r /opt/tros/${TROS_DISTRO:-humble}/lib/dnn_node_example/config/ .
export CAM_TYPE=mipi
export RDK_ARM_SERVICE=1        # its own nodes may use the servos and camera (armlib/service.py)
echo "rdk-arm: app on $(hostname -I | awk '{print $1}'):5001, camera on port 8000"
exec ros2 launch rdk_arm boot.launch.py "$@"
