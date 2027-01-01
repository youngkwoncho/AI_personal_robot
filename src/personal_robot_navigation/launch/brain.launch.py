"""
Start autonomous driving on the computer that is the brain of the real robot.

Needs the address of the robot, for example robot:=robot.local. The options of
navigation.launch.py (slam, map, rviz) work here too.
"""

import socket

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction,
    SetEnvironmentVariable)
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def connect_to_robot(context):
    """Return the Zenoh router that talks to the router on the robot."""
    name = LaunchConfiguration('robot').perform(context)
    try:
        address = socket.gethostbyname(name)
    except OSError as error:
        raise RuntimeError(f'Cannot find the robot "{name}": {error}')
    return [Node(
        package='rmw_zenoh_cpp', executable='rmw_zenohd',
        respawn=True, respawn_delay=2.0,
        additional_env={'ZENOH_CONFIG_OVERRIDE':
                        f'connect/endpoints=["tcp/{address}:7447"]'})]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'robot', description='Name or address of the robot'),
        SetEnvironmentVariable('RMW_IMPLEMENTATION', 'rmw_zenoh_cpp'),
        OpaqueFunction(function=connect_to_robot),
        IncludeLaunchDescription(
            PathJoinSubstitution([
                FindPackageShare('personal_robot_navigation'),
                'launch', 'navigation.launch.py']),
            launch_arguments={'use_sim_time': 'false'}.items()),
    ])
