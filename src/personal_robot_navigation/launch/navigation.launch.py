"""
Start autonomous driving. The robot itself (or its simulation) must be running.

With slam:=true the robot makes a new map while it drives. Otherwise it finds
its place on the saved map given by map:=<file>.yaml.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node, SetParameter
from launch_ros.substitutions import FindPackageShare

DRIVING_NODES = [
    'planner_server', 'controller_server', 'behavior_server', 'bt_navigator']


def share(*path):
    return PathJoinSubstitution(
        [FindPackageShare('personal_robot_navigation'), *path])


def managed_node(package, executable, name=None, **options):
    """Return a node that waits for the lifecycle manager to start it."""
    return Node(
        package=package, executable=executable, name=name or executable,
        output='screen', **options)


def lifecycle_manager(nodes, condition):
    return Node(
        package='nav2_lifecycle_manager', executable='lifecycle_manager',
        name='lifecycle_manager_navigation', output='screen',
        parameters=[{'autostart': True, 'node_names': nodes}],
        condition=condition)


def generate_launch_description():
    settings = share('config', 'navigation.yaml')
    with_slam = IfCondition(LaunchConfiguration('slam'))
    with_saved_map = UnlessCondition(LaunchConfiguration('slam'))
    # Every command goes through the safety node instead of to the motors.
    safely = [('cmd_vel', 'cmd_vel_request')]

    return LaunchDescription([
        DeclareLaunchArgument(
            'slam', default_value='false',
            description='Make a new map instead of using a saved one'),
        DeclareLaunchArgument(
            'map', default_value=share('maps', 'home.yaml'),
            description='Saved map, used when slam is false'),
        DeclareLaunchArgument(
            'rviz', default_value='false', description='Open RViz as well'),
        DeclareLaunchArgument(
            'use_sim_time', default_value='true',
            description='Set to false on the real robot'),

        GroupAction([
            SetParameter('use_sim_time', LaunchConfiguration('use_sim_time')),

            # Where am I?
            managed_node(
                'slam_toolbox', 'async_slam_toolbox_node', 'slam_toolbox',
                parameters=[share('config', 'slam.yaml')],
                condition=with_slam),
            managed_node(
                'nav2_map_server', 'map_server',
                parameters=[{'yaml_filename': LaunchConfiguration('map')}],
                condition=with_saved_map),
            managed_node(
                'nav2_amcl', 'amcl', parameters=[settings],
                condition=with_saved_map),

            # How do I get there?
            managed_node(
                'nav2_planner', 'planner_server', parameters=[settings]),
            managed_node(
                'nav2_controller', 'controller_server',
                parameters=[settings], remappings=safely),
            managed_node(
                'nav2_behaviors', 'behavior_server',
                parameters=[settings], remappings=safely),
            managed_node(
                'nav2_bt_navigator', 'bt_navigator', parameters=[settings]),

            lifecycle_manager(['slam_toolbox', *DRIVING_NODES], with_slam),
            lifecycle_manager(
                ['map_server', 'amcl', *DRIVING_NODES], with_saved_map),

            Node(
                package='rviz2', executable='rviz2',
                arguments=['-d', share('config', 'navigation.rviz')],
                condition=IfCondition(LaunchConfiguration('rviz'))),
        ]),
    ])
