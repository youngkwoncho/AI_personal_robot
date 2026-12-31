"""Let the simulated robot find its own way to the other room."""

import math
import os
import re
import subprocess
import time
import unittest

from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
import launch_testing
from launch_testing.actions import ReadyToTest
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid
import pytest
import rclpy
from rclpy.action import ActionClient
from rclpy.qos import (
    DurabilityPolicy, qos_profile_sensor_data, QoSProfile)
from sensor_msgs.msg import LaserScan

# Keep this simulation apart from any other one on the same computer.
os.environ['ROS_DOMAIN_ID'] = str(1 + os.getpid() % 100)
os.environ['GZ_PARTITION'] = f'personal_robot_test_{os.getpid()}'

ROBOT_RADIUS = 0.15
IN_FRONT_OF_DOOR = (0.6, 1.3)
GOAL = (2.3, 1.0)
STATUS_SUCCEEDED = 4

# Stands on the direct line to the door and is not on the saved map.
SURPRISE_BOX = """
<sdf version="1.9"><model name="surprise"><static>true</static><link name="link">
<collision name="c"><geometry><box><size>0.3 0.3 0.4</size></box></geometry></collision>
<visual name="v"><geometry><box><size>0.3 0.3 0.4</size></box></geometry></visual>
</link></model></sdf>
"""


def include(package, launch_file, **arguments):
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution(
            [FindPackageShare(package), 'launch', launch_file])),
        launch_arguments=arguments.items())


@pytest.mark.launch_test
@launch_testing.parametrize('slam', ['true', 'false'])
def generate_test_description(slam):
    return LaunchDescription([
        include('personal_robot_sim', 'sim.launch.py', headless='true'),
        include('personal_robot_navigation', 'navigation.launch.py',
                slam=slam),
        Node(package='ros_gz_sim', executable='create',
             arguments=['-string', SURPRISE_BOX, '-name', 'surprise',
                        '-x', '0.75', '-y', '0.6', '-z', '0.2']),
        TimerAction(period=1.0, actions=[ReadyToTest()]),
    ])


class TestNavigation(unittest.TestCase):

    def setUp(self):
        rclpy.init()
        self.node = rclpy.create_node('navigation_test')
        self.closest = math.inf
        self.map = None
        self.node.create_subscription(
            LaserScan, 'scan', self.on_scan, qos_profile_sensor_data)
        self.node.create_subscription(
            OccupancyGrid, 'map', lambda msg: setattr(self, 'map', msg),
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))

    def tearDown(self):
        self.node.destroy_node()
        rclpy.shutdown()

    def on_scan(self, scan):
        self.closest = min(self.closest, *scan.ranges)

    def wait_for(self, future, timeout, what):
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=timeout)
        self.assertTrue(future.done(), f'Timed out: {what}')
        return future.result()

    def drive_to(self, place):
        """Drive to a place, once navigation has started."""
        client = ActionClient(self.node, NavigateToPose, 'navigate_to_pose')
        self.assertTrue(client.wait_for_server(30), 'Navigation is missing')
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = 'map'
        goal.pose.pose.position.x, goal.pose.pose.position.y = place
        goal.pose.pose.orientation.w = 1.0
        end = time.monotonic() + 60
        while time.monotonic() < end:
            handle = self.wait_for(client.send_goal_async(goal), 10, 'answer')
            if handle.accepted:
                result = self.wait_for(
                    handle.get_result_async(), 90, f'drive to {place}')
                self.assertEqual(result.status, STATUS_SUCCEEDED,
                                 f'Could not drive to {place}')
                return
            time.sleep(0.5)
        self.fail('Navigation never accepted the goal')

    def real_position(self):
        """Ask Gazebo where the robot is, not the robot itself."""
        output = subprocess.run(
            ['gz', 'model', '-m', 'personal_robot', '-p'],
            capture_output=True, text=True, timeout=20, check=True).stdout
        x, y = re.search(r'\[(\S+) (\S+) \S+\]\s*\[', output).groups()
        return float(x), float(y)

    def map_at(self, x, y):
        """Return 0 for free, 100 for occupied and -1 for unknown places."""
        info = self.map.info
        column = int((x - info.origin.position.x) / info.resolution)
        row = int((y - info.origin.position.y) / info.resolution)
        if not (0 <= column < info.width and 0 <= row < info.height):
            return -1
        return self.map.data[row * info.width + column]

    def test_drives_to_the_other_room(self, slam):
        if slam == 'true':
            # The box hides the door, so the other room is not on the new map
            # yet. Look through the door first.
            self.drive_to(IN_FRONT_OF_DOOR)
            end = time.monotonic() + 10
            while self.map_at(*GOAL) != 0:
                self.assertLess(time.monotonic(), end, 'Room is not mapped')
                rclpy.spin_once(self.node, timeout_sec=0.1)
            # Give the planner time to receive the same map.
            time.sleep(1.0)
        self.drive_to(GOAL)

        x, y = self.real_position()
        self.assertLess(math.hypot(x - GOAL[0], y - GOAL[1]), 0.25)
        self.assertGreater(self.closest, ROBOT_RADIUS, 'It hit something')

        # Nothing but the safety node may talk to the motors.
        self.assertEqual(
            [p.node_name for p in
             self.node.get_publishers_info_by_topic('cmd_vel')], ['safety'])

        # The map shows the free rooms and door, and the wall between them.
        for place in ((0.0, 0.0), (1.5, 1.25), GOAL):
            self.assertEqual(self.map_at(*place), 0, f'{place} is not free')
        wall = [self.map_at(1.45 + step * 0.05, -1.0) for step in range(3)]
        self.assertIn(100, wall, 'The inner wall is not on the map')
