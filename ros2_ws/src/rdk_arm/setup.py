import os
from glob import glob

from setuptools import setup

package_name = 'rdk_arm'

setup(
    name=package_name,
    version='0.2.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Vishal Kumar Bharti',
    maintainer_email='maintainer@example.com',
    description='RDK X5 vision arm ROS 2 nodes',
    license='MIT',
    entry_points={
        'console_scripts': [
            'arm_driver = rdk_arm.arm_driver_node:main',
            'arm_teleop = rdk_arm.arm_teleop_node:main',
            'pick_place = rdk_arm.pick_place_node:main',
            'reach = rdk_arm.reach_node:main',
            'table_mapper = rdk_arm.table_mapper_node:main',
            'app_bridge = rdk_arm.app_bridge_node:main',
            'tof = rdk_arm.tof_node:main',
            'sorter = rdk_arm.sorter_node:main',
        ],
    },
)
