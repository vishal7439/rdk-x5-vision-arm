#!/usr/bin/env bash
# Stage 2 (ROS 2 way) - save the node graph, topics, rates and sample messages.
# Start 10_ros2_arm.sh and 11_ros2_vision.sh in other terminals first.
# Run:  bash stage2/12_ros2_proof.sh
cd "$(dirname "$0")/.." || exit 1
source setup_env.sh >/dev/null
mkdir -p evidence/stage2
LOG="evidence/stage2/$(date +%Y%m%d_%H%M%S)_ros2_proof.txt"
{
echo "=== ROS 2 graph   $(date '+%Y-%m-%d %H:%M:%S') ==="
echo "--- nodes";  ros2 node list
echo "--- topics"; ros2 topic list -t
for t in /hobot_dnn_detection /arm/table_targets /arm/joint_states; do
  echo "--- rate of $t (5 s)"; timeout 5 ros2 topic hz "$t"
done
echo "--- one /arm/table_targets_json"; timeout 5 ros2 topic echo --once /arm/table_targets_json
echo "--- one /arm/tcp";                 timeout 5 ros2 topic echo --once /arm/tcp
} 2>&1 | tee "$LOG"
echo "Saved: $LOG"
