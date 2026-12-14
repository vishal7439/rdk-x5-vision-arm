#!/usr/bin/env bash
# Start the arm, the IrisArm app bridge and the camera at every power-on (systemd service "rdk-arm").
# After "install": power on the board, open the IrisArm app (it remembers the address) and it connects.
# The servos stay limp until you tap Home in the app. Camera + YOLO11 web view on port 8000.
#   bash stage3/autostart.sh install    install, start now and at every boot
#   bash stage3/autostart.sh remove     stop and never start at boot again
#   bash stage3/autostart.sh stop | start | restart | status
#   bash stage3/autostart.sh logs       follow the log (Ctrl+C leaves the log, the service keeps running)
# Scripts that use the servos or the camera directly (joint calibration, sweep, camera calibration,
# 06/11/13 launches) need it stopped first: "stop", run the script, then "start".
# After a new camera calibration: "restart" (then the app also lists the objects for Pick).
cd "$(dirname "$0")/.." || exit 1
ROOT="$(pwd)"
NAME=rdk-arm
UNIT=/etc/systemd/system/$NAME.service
SUDO=""; [ "$(id -u)" = 0 ] || SUDO="sudo"
case "${1:-status}" in
  install)
    [ -f "$ROOT/ros2_ws/install/setup.bash" ] || { echo "Build ROS 2 first: bash stage2/09_ros2_build.sh"; exit 1; }
    $SUDO tee "$UNIT" >/dev/null <<EOF
[Unit]
Description=RDK X5 vision arm: servo driver (limp until Home), IrisArm app bridge :5001, camera + YOLO11 :8000
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
Environment=HOME=/root
WorkingDirectory=$ROOT
ExecStart=/bin/bash $ROOT/stage3/boot_start.sh
Restart=on-failure
RestartSec=5
KillSignal=SIGINT
TimeoutStopSec=20

[Install]
WantedBy=multi-user.target
EOF
    $SUDO systemctl daemon-reload
    $SUDO systemctl enable $NAME.service
    $SUDO systemctl restart $NAME.service
    sleep 8
    systemctl --no-pager --lines=0 status $NAME.service | head -5
    echo
    echo "Installed. Every power-on now starts the arm (limp until Home), the app bridge and the camera."
    echo "IrisArm app address: $(hostname -I | awk '{print $1}')   (port 5001 is used automatically)"
    echo "Log: bash stage3/autostart.sh logs"
    ;;
  remove)
    $SUDO systemctl disable --now $NAME.service 2>/dev/null
    $SUDO rm -f "$UNIT"
    $SUDO systemctl daemon-reload
    echo "Removed: nothing starts at boot any more."
    ;;
  stop)
    echo "Hold the arm: the servos are released when the service stops."
    $SUDO systemctl stop $NAME.service && echo "Stopped (it still starts at the next power-on)."
    ;;
  start|restart)
    $SUDO systemctl $1 $NAME.service && echo "${1^}ed. App address: $(hostname -I | awk '{print $1}')"
    ;;
  status)
    systemctl --no-pager status $NAME.service | head -15
    ;;
  logs)
    journalctl -u $NAME.service -f -n 40
    ;;
  *)
    echo "Use: bash stage3/autostart.sh install | remove | stop | start | restart | status | logs"
    exit 1
    ;;
esac
