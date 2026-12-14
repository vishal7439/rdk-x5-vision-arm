#!/usr/bin/env bash
# Stage 2 (ROS 2 way) - start the servo driver and the IK reach node.
# Hold the arm near home first: it jumps to home when the driver starts.
# Add  dry_run:=true  to try it without hardware.   Stop with Ctrl+C.
# Run:  bash stage2/10_ros2_arm.sh
cd "$(dirname "$0")/.." || exit 1
if systemctl is-active --quiet rdk-arm 2>/dev/null; then
  echo "The rdk-arm service (started at power-on) already runs the arm, the app bridge and the camera."
  echo "Use the IrisArm app, or stop the service first:  bash stage3/autostart.sh stop"
  exit 1
fi
source setup_env.sh
ros2 launch rdk_arm arm.launch.py "$@"
