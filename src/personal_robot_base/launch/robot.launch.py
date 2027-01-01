"""
Start everything that runs on the robot itself: motors, lidar and safety.

With camera:=true the webcam as well.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, SetEnvironmentVariable
from launch.conditions import IfCondition
from launch.substitutions import (
    Command, LaunchConfiguration, PathJoinSubstitution)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def share(package, *path):
    return PathJoinSubstitution([FindPackageShare(package), *path])


def generate_launch_description():
    robot_model = ParameterValue(
        Command(['xacro ', share('personal_robot_description', 'urdf',
                                 'personal_robot.urdf.xacro')]),
        value_type=str)

    return LaunchDescription([
        DeclareLaunchArgument(
            'base_port', default_value='/dev/ttyUSB0',
            description='Where the motor board is connected'),
        DeclareLaunchArgument(
            'lidar_port', default_value='/dev/ttyUSB1',
            description='Where the lidar is connected'),
        DeclareLaunchArgument(
            'camera', default_value='false', description='Start the webcam'),

        # Zenoh carries the messages between the robot and the computer.
        SetEnvironmentVariable('RMW_IMPLEMENTATION', 'rmw_zenoh_cpp'),
        Node(
            package='rmw_zenoh_cpp', executable='rmw_zenohd',
            respawn=True, respawn_delay=2.0),

        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            parameters=[{'robot_description': robot_model}]),
        Node(
            package='personal_robot_base', executable='base_node',
            name='base', output='screen', respawn=True, respawn_delay=2.0,
            parameters=[
                share('personal_robot_base', 'config', 'base.yaml'),
                {'port': LaunchConfiguration('base_port')}]),
        Node(
            package='rplidar_ros', executable='rplidar_node',
            name='lidar', output='screen', respawn=True, respawn_delay=2.0,
            parameters=[{
                'serial_port': LaunchConfiguration('lidar_port'),
                'serial_baudrate': 460800,  # RPLIDAR C1
                'scan_mode': 'Standard',
                'frame_id': 'lidar_link',
                'angle_compensate': True}]),
        # Sends pictures only while somebody asks for them, also as JPEG.
        Node(
            package='v4l2_camera', executable='v4l2_camera_node',
            name='camera', namespace='camera', output='screen',
            respawn=True, respawn_delay=5.0,
            parameters=[{
                'video_device': '/dev/video0',
                'image_size': [640, 480],
                'camera_frame_id': 'camera_optical_frame'}],
            condition=IfCondition(LaunchConfiguration('camera'))),
        # Stays on the robot, so that it works without Wi-Fi too.
        Node(
            package='personal_robot_control', executable='safety_node',
            name='safety', output='screen',
            parameters=[share(
                'personal_robot_control', 'config', 'safety.yaml')]),
    ])
