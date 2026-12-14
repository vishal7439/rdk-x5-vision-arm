#!/usr/bin/env bash
# Android app - start the servo driver, IK reach and the app bridge (port 5001).
# Use this INSTEAD of 10_ros2_arm.sh (it starts the same driver). Add the camera and
# objects with stage2/11_ros2_vision.sh in a second terminal.
# Hold the arm near home first: it jumps to home when the driver starts.
#   bash stage2/13_ros2_app.sh                 (dry_run:=true to test without servos)
cd "$(dirname "$0")/.." || exit 1
if systemctl is-active --quiet rdk-arm 2>/dev/null; then
  echo "The rdk-arm service (started at power-on) already runs the arm, the app bridge and the camera."
  echo "Use the IrisArm app, or stop the service first:  bash stage3/autostart.sh stop"
  exit 1
fi
source setup_env.sh
echo "In the app, type the board's Wi-Fi address (wlan0) and tap Connect:"
ip -4 -o addr show scope global 2>/dev/null | awk '{split($4, a, "/"); print "   " $2 ":  " a[1]}'
[ -n "$(ip -4 -o addr show scope global 2>/dev/null)" ] || echo "   $(hostname -I)"
ros2 launch rdk_arm app.launch.py "$@"
