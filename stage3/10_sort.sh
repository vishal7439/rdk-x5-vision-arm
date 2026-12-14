#!/usr/bin/env bash
# Stage 3 - the arm sorts on its own: camera + YOLO11 on the BPU + table mapping + arm + gripper
# ToF + sorter, plus the IrisArm app bridge (the app shows everything and its STOP button works).
# Needs config/table_calib.json (stage2/05_calibrate_camera.py) and the ROS 2 build (stage2/09).
#   bash stage3/10_sort.sh                   keep sorting (Ctrl+C stops; hold the arm)
#   bash stage3/10_sort.sh max_picks:=20     the 20-try test: summary at the end
#   bash stage3/10_sort.sh tof:=false        without the gripper ToF (no grab check)
# If the rdk-arm service (stage3/autostart.sh) is running, it already runs the arm, the app bridge
# and the camera: then only the sorter starts here (tap Home in the app first).
# Classes -> bins: config/sorter.json.  Log: evidence/stage3/<time>_sort_log.jsonl
cd "$(dirname "$0")/.." || exit 1
[ -f config/table_calib.json ] || { echo "Run stage2/05_calibrate_camera.py first (no config/table_calib.json)."; exit 1; }
source setup_env.sh
IP=$(hostname -I | awk '{print $1}')
if systemctl is-active --quiet rdk-arm 2>/dev/null; then
  echo "rdk-arm service is running: starting only the sorter (tap Home in the app first)."
  echo "If it says 'waiting for the camera / table_mapper': the service started before the camera"
  echo "calibration existed. Run  bash stage3/autostart.sh restart  and try again."
  ARGS=()
  for a in "$@"; do
    case "$a" in max_picks:=*) ARGS+=(-p "$a") ;; *) echo "(ignored here: $a)" ;; esac
  done
  if [ ${#ARGS[@]} -gt 0 ]; then
    exec ros2 run rdk_arm sorter --ros-args "${ARGS[@]}"
  fi
  exec ros2 run rdk_arm sorter
fi
mkdir -p run && cd run
[ -d config ] || cp -r /opt/tros/${TROS_DISTRO}/lib/dnn_node_example/config/ .
export CAM_TYPE=mipi
echo "Web view (camera + YOLO11): http://$IP:8000    IrisArm app: $IP:5001"
ros2 launch rdk_arm sort.launch.py "$@"
