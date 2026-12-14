#!/usr/bin/env bash
# Stage 1 (ROS 2 way) - proof that YOLO is running: topics, detection rate, one message.
# Start stage1/06_tros_yolo_live.sh in another terminal first.
# Run:  bash stage1/07_tros_proof.sh
cd "$(dirname "$0")/.." || exit 1
source /opt/tros/humble/setup.bash || { echo "TROS not found"; exit 1; }
mkdir -p evidence/stage1
LOG="evidence/stage1/$(date +%Y%m%d_%H%M%S)_tros_yolo_proof.txt"
{
echo "=== TROS YOLO proof   $(date '+%Y-%m-%d %H:%M:%S') ==="
echo "--- topics";   ros2 topic list
echo "--- detection rate (10 s)"
timeout 10 ros2 topic hz /hobot_dnn_detection
echo "--- one detection message"
timeout 10 ros2 topic echo --once /hobot_dnn_detection
echo "--- BPU load"
if [ "$(id -u)" = 0 ]; then hrut_somstatus | sed -n '/bpu/,$p'; else sudo -n hrut_somstatus 2>/dev/null | sed -n '/bpu/,$p' || echo "run: sudo hrut_somstatus"; fi
} 2>&1 | tee "$LOG"
echo "Saved: $LOG"
