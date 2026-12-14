"""Stage 3 - the arm sorts on its own. Everything in one launch:
  app.launch.py     servo driver + reach + gripper ToF + the IrisArm app bridge (port 5001,
                    so the app shows the arm and its STOP button works)
  vision.launch.py  MIPI camera + YOLO11 on the BPU (web view on port 8000) + table_mapper
  sorter            choose -> pick -> ToF grab check -> bin -> check it is gone (config/sorter.json)
Run it with stage3/10_sort.sh (it starts from the folder that holds TROS's config/ copy):
  bash stage3/10_sort.sh                  keep sorting
  bash stage3/10_sort.sh max_picks:=20    the 20-try test (summary at the end)
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = os.path.join(get_package_share_directory('rdk_arm'), 'launch')
    return LaunchDescription([
        DeclareLaunchArgument('max_picks', default_value='-1'),   # -1: use config/sorter.json
        DeclareLaunchArgument('tof', default_value='true'),
        DeclareLaunchArgument('min_score', default_value='0.4'),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(share, 'app.launch.py')),
                                 launch_arguments={'tof': LaunchConfiguration('tof')}.items()),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(share, 'vision.launch.py')),
                                 launch_arguments={'min_score': LaunchConfiguration('min_score')}.items()),
        Node(package='rdk_arm', executable='sorter', name='sorter', output='screen',
             parameters=[{'max_picks': LaunchConfiguration('max_picks')}]),
    ])
