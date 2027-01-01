"""Start the simulated home, the robot and the safety node."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, Shutdown
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import (
    Command, LaunchConfiguration, PathJoinSubstitution)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def share(package, *path):
    return PathJoinSubstitution([FindPackageShare(package), *path])


def generate_launch_description():
    headless = LaunchConfiguration('headless')
    world = share('personal_robot_sim', 'worlds', 'home.sdf')
    sim_time = {'use_sim_time': True}
    robot_model = ParameterValue(
        Command([
            'xacro ',
            share('personal_robot_description', 'urdf',
                  'personal_robot.urdf.xacro'),
            ' sim:=true']),
        value_type=str)

    return LaunchDescription([
        DeclareLaunchArgument(
            'headless', default_value='false',
            description='Run Gazebo without a window'),
        DeclareLaunchArgument(
            'rviz', default_value='false', description='Open RViz as well'),

        # Not started through ros_gz_sim's launch file: that one runs Gazebo
        # inside a shell, which leaves Gazebo running after a shutdown.
        ExecuteProcess(
            cmd=['gz', 'sim', '-r', world],
            name='gazebo', on_exit=Shutdown(),
            condition=UnlessCondition(headless)),
        ExecuteProcess(
            cmd=['gz', 'sim', '-r', '-s', '--headless-rendering', world],
            name='gazebo', on_exit=Shutdown(),
            condition=IfCondition(headless)),
        Node(
            package='ros_gz_bridge', executable='parameter_bridge',
            name='bridge',
            parameters=[sim_time, {
                'config_file': share(
                    'personal_robot_sim', 'config', 'bridge.yaml')}]),
        # Also offers the picture as JPEG, like the camera of the real robot.
        Node(
            package='ros_gz_image', executable='image_bridge',
            name='camera_bridge', arguments=['/camera/image_raw'],
            parameters=[sim_time]),
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            parameters=[sim_time, {'robot_description': robot_model}]),
        Node(
            package='ros_gz_sim', executable='create',
            arguments=['-topic', 'robot_description',
                       '-name', 'personal_robot', '-z', '0.01']),
        Node(
            package='personal_robot_control', executable='safety_node',
            name='safety', output='screen',
            parameters=[
                share('personal_robot_control', 'config', 'safety.yaml'),
                sim_time]),
        Node(
            package='rviz2', executable='rviz2',
            arguments=['-d', share(
                'personal_robot_sim', 'config', 'robot.rviz')],
            parameters=[sim_time],
            condition=IfCondition(LaunchConfiguration('rviz'))),
    ])
