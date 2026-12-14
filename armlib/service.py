"""The rdk-arm service (stage3/autostart.sh) starts the servo driver and the camera at power-on.

Only one program may drive the PCA9685 or open the camera at a time. Scripts that do it
directly (joint calibration, sweep, camera calibration, ...) call check_free() first and
get a clear message instead of fighting the service. The service itself sets
RDK_ARM_SERVICE=1 (stage3/boot_start.sh), so its own nodes skip the check.
"""
import os
import shutil
import subprocess

SERVICE = 'rdk-arm'


def running():
    """True if the rdk-arm systemd service is active on this board."""
    tool = shutil.which('systemctl')
    if not tool:
        return False
    try:
        return subprocess.run([tool, 'is-active', '--quiet', SERVICE], timeout=5,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def check_free(what):
    """Raise RuntimeError if the service is running and owns `what` (servos / camera)."""
    if os.environ.get('RDK_ARM_SERVICE') == '1':
        return
    if running():
        raise RuntimeError('The rdk-arm service (started at power-on) is using the %s. '
                           'Stop it first:  bash stage3/autostart.sh stop   '
                           '(start it again after:  bash stage3/autostart.sh start)' % what)
