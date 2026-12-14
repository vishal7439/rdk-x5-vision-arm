#!/usr/bin/env bash
# Run once in every new terminal:   source setup_env.sh
# Makes "import armlib" work everywhere and loads ROS 2 (TROS) + this repo's ROS package.
export RDK_ARM_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$RDK_ARM_ROOT${PYTHONPATH:+:$PYTHONPATH}"
if [ -f /opt/tros/humble/setup.bash ]; then
  source /opt/tros/humble/setup.bash
fi
if [ -f "$RDK_ARM_ROOT/ros2_ws/install/setup.bash" ]; then
  source "$RDK_ARM_ROOT/ros2_ws/install/setup.bash"
fi
echo "RDK X5 arm environment ready: $RDK_ARM_ROOT"
