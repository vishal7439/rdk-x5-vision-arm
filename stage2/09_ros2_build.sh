#!/usr/bin/env bash
# Stage 2 (ROS 2 way) - build the rdk_arm package once (and after changing its code).
# Run:  bash stage2/09_ros2_build.sh
cd "$(dirname "$0")/.." || exit 1
source /opt/tros/humble/setup.bash || { echo "TROS not found"; exit 1; }
cd ros2_ws || exit 1
colcon build --symlink-install || { echo "Build failed. Missing colcon? sudo apt install python3-colcon-common-extensions"; exit 1; }
echo
echo "Built. In every new terminal:  cd $(dirname "$PWD") && source setup_env.sh"
