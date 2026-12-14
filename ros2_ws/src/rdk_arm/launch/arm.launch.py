"""Servo driver + IK reach node.
  ros2 launch rdk_arm arm.launch.py              (real servos)
  ros2 launch rdk_arm arm.launch.py dry_run:=true
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    dry = LaunchConfiguration('dry_run')
    return LaunchDescription([
        DeclareLaunchArgument('dry_run', default_value='false'),
        Node(package='rdk_arm', executable='arm_driver', name='arm_driver', output='screen',
             parameters=[{'dry_run': dry}]),
        Node(package='rdk_arm', executable='reach', name='reach', output='screen'),
    ])
