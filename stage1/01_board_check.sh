#!/usr/bin/env bash
# Stage 1 / Challenge 1 - board bring-up evidence.
# Prints the OS image, network, SSH session, TROS, I2C buses, Python modules and
# BPU status, and saves it all to evidence/stage1/.  Run:  bash stage1/01_board_check.sh
cd "$(dirname "$0")/.." || exit 1
mkdir -p evidence/stage1
LOG="evidence/stage1/$(date +%Y%m%d_%H%M%S)_board_check.txt"
{
echo "=== RDK X5 board check   $(date '+%Y-%m-%d %H:%M:%S') ==="
echo "--- OS image";       cat /etc/version 2>/dev/null || echo "(no /etc/version)"
echo "--- Kernel";         uname -r
echo "--- Board";          tr -d '\0' < /proc/device-tree/model 2>/dev/null; echo
echo "--- Up for";         uptime -p
echo "--- IP addresses";   hostname -I
echo "--- Internet"
if ping -c 2 -W 3 8.8.8.8 >/dev/null 2>&1; then echo "OK (ping 8.8.8.8)"; else echo "NO internet - check Wi-Fi/Ethernet"; fi
echo "--- SSH session"
if [ -n "$SSH_CONNECTION" ]; then echo "yes - this terminal is an SSH session"; else echo "not an SSH session"; fi
echo "--- TROS (ROS 2)";   ls -d /opt/tros/*/ 2>/dev/null || echo "TROS not found"
echo "--- I2C buses";      ls /dev/i2c-* 2>/dev/null || echo "none"
echo "--- Python modules"
for m in numpy cv2 hobot_vio hbm_runtime hobot_dnn smbus2; do
  if python3 -c "import $m" 2>/dev/null; then echo "  $m: OK"; else echo "  $m: missing"; fi
done
echo "--- Official samples"
ls -d /app/pydev_demo/02_detection_sample/02_ultralytics_yolo11 2>/dev/null || echo "  YOLO11 sample folder not found"
ls -d /app/pydev_demo/08_mipi_camera_sample 2>/dev/null || echo "  MIPI camera sample folder not found"
echo "--- BPU status (hrut_somstatus)"
if [ "$(id -u)" = 0 ]; then hrut_somstatus | head -40
elif sudo -n true 2>/dev/null; then sudo hrut_somstatus | head -40
else echo "  run 'sudo hrut_somstatus' yourself (sudo needs your password)"; fi
} 2>&1 | tee "$LOG"
echo
echo "Saved: $LOG"
echo "Screenshot this terminal next to RDK Studio's flashing result for the Stage 1 evidence."
