"""What starts at power-on (stage3/autostart.sh installs it as the rdk-arm service):
  app.launch.py   servo driver (servos stay LIMP until Home in the app), reach, gripper ToF,
                  and the IrisArm app bridge on port 5001
  camera          with config/table_calib.json: vision.launch.py (camera + YOLO11 on the BPU +
                  table_mapper, so the app lists objects for Pick);
                  without it: camera + YOLO11 only (web view on port 8000)
Run from the folder that holds TROS's config/ copy (stage3/boot_start.sh does it).
  ros2 launch rdk_arm boot.launch.py                       (what the service runs)
  ros2 launch rdk_arm boot.launch.py home_on_start:=true   (jump to home at start, as before)
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, LogInfo
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    share = os.path.join(get_package_share_directory('rdk_arm'), 'launch')
    root = os.environ.get('RDK_ARM_ROOT', '')
    calibrated = bool(root) and os.path.isfile(os.path.join(root, 'config', 'table_calib.json'))
    app = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(share, 'app.launch.py')),
        launch_arguments={'home_on_start': LaunchConfiguration('home_on_start'),
                          'tof': LaunchConfiguration('tof')}.items())
    if calibrated:
        camera = IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(share, 'vision.launch.py')))
        note = 'camera + YOLO11 + table_mapper (camera calibration found)'
    else:
        camera = IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(
                get_package_share_directory('dnn_node_example'), 'launch', 'dnn_node_example.launch.py')),
            launch_arguments={'dnn_example_config_file': 'config/yolov11workconfig.json',
                              'dnn_example_image_width': '1920',
                              'dnn_example_image_height': '1080'}.items())
        note = 'camera + YOLO11 only (no config/table_calib.json yet: no objects for Pick)'
    return LaunchDescription([
        DeclareLaunchArgument('home_on_start', default_value='false'),
        DeclareLaunchArgument('tof', default_value='true'),
        LogInfo(msg='rdk-arm boot: arm + app bridge (port 5001), ' + note),
        app,
        camera,
    ])
