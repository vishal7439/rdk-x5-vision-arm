#!/usr/bin/env bash
# One-time setup on the RDK X5:   bash install.sh
# Makes the scripts executable, installs the I2C library and checks the tools.
set -e
cd "$(dirname "$0")"
echo "== Making scripts executable"
find . -name "*.sh" -exec chmod +x {} \;
find stage1 stage2 tests -name "*.py" -exec chmod +x {} \;

echo "== Python I2C library (smbus2)"
if python3 -c "import smbus2" 2>/dev/null; then
  echo "smbus2 already installed"
else
  pip3 install smbus2 || pip3 install --break-system-packages smbus2
fi

echo "== I2C tools"
command -v i2cdetect >/dev/null || sudo apt-get install -y i2c-tools

echo "== ROS 2 build tool (colcon), only needed for ros2_ws"
if [ -f /opt/tros/humble/setup.bash ]; then
  command -v colcon >/dev/null || sudo apt-get install -y python3-colcon-common-extensions
else
  echo "TROS not found in /opt/tros/humble: the ROS 2 part will not run (Python scripts still work)."
fi

echo "== Hardware-free self test"
python3 tests/test_armlib.py
echo
echo "Done. In every new terminal run:   source setup_env.sh"
