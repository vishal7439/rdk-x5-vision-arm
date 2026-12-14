"""MIPI camera + YOLO11 on the BPU (TROS dnn_node_example, web view on port 8000)
+ table_mapper (pixels -> table mm).

Run it from the folder that holds TROS's config/ copy (stage2/10_ros2_vision.sh does it):
  ros2 launch rdk_arm vision.launch.py
  ros2 launch rdk_arm vision.launch.py follow_class:=cup     (arm hovers over a cup)
  ros2 launch rdk_arm vision.launch.py point:=center         (old overhead camera, rev 5)
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    yolo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(
            get_package_share_directory('dnn_node_example'), 'launch', 'dnn_node_example.launch.py')),
        launch_arguments={
            'dnn_example_config_file': LaunchConfiguration('yolo_config'),
            'dnn_example_image_width': '1920',
            'dnn_example_image_height': '1080',
        }.items())
    return LaunchDescription([
        DeclareLaunchArgument('yolo_config', default_value='config/yolov11workconfig.json'),
        DeclareLaunchArgument('follow_class', default_value='none'),
        DeclareLaunchArgument('classes', default_value='all'),
        DeclareLaunchArgument('min_score', default_value='0.4'),
        DeclareLaunchArgument('point', default_value='solid'),  # solid (front camera) | base | bottom | center
        SetEnvironmentVariable('CAM_TYPE', 'mipi'),
        yolo,
        Node(package='rdk_arm', executable='table_mapper', name='table_mapper', output='screen',
             parameters=[{'image_width': 1920, 'image_height': 1080,
                          'follow_class': LaunchConfiguration('follow_class'),
                          'classes': LaunchConfiguration('classes'),
                          'min_score': LaunchConfiguration('min_score'),
                          'point': LaunchConfiguration('point')}]),
    ])
