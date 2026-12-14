"""Servo driver + IK reach + gripper ToF + the HTTP bridge for the Android apps (port 5001).
  ros2 launch rdk_arm app.launch.py
  ros2 launch rdk_arm app.launch.py dry_run:=true port:=5001 tof:=false
  ros2 launch rdk_arm app.launch.py home_on_start:=false   (servos stay limp until Home)
Start the vision launch too (stage2/11_ros2_vision.sh) for the camera and objects.
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('dry_run', default_value='false'),
        DeclareLaunchArgument('port', default_value='5001'),
        DeclareLaunchArgument('tof', default_value='true'),
        DeclareLaunchArgument('home_on_start', default_value='true'),
        Node(package='rdk_arm', executable='arm_driver', name='arm_driver', output='screen',
             parameters=[{'dry_run': LaunchConfiguration('dry_run'),
                          'home_on_start': LaunchConfiguration('home_on_start')}]),
        Node(package='rdk_arm', executable='reach', name='reach', output='screen'),
        Node(package='rdk_arm', executable='tof', name='tof', output='screen',
             condition=IfCondition(LaunchConfiguration('tof'))),
        Node(package='rdk_arm', executable='app_bridge', name='app_bridge', output='screen',
             parameters=[{'port': LaunchConfiguration('port')}]),
    ])
