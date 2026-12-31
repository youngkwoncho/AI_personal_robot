"""Drive the simulated robot and check what really happens to it."""

import math
import os
from pathlib import Path
import re
import subprocess
import time
import unittest

from geometry_msgs.msg import TwistStamped
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare
import launch_testing
from launch_testing.actions import ReadyToTest
from launch_testing.asserts import assertExitCodes
from nav_msgs.msg import Odometry
import pytest
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, LaserScan

# Keep this simulation apart from any other one on the same computer.
os.environ['ROS_DOMAIN_ID'] = str(1 + os.getpid() % 100)
os.environ['GZ_PARTITION'] = f'personal_robot_test_{os.getpid()}'

ROBOT_RADIUS = 0.15


@pytest.mark.launch_test
def generate_test_description():
    return LaunchDescription([
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(PathJoinSubstitution([
                FindPackageShare('personal_robot_sim'),
                'launch', 'sim.launch.py'])),
            launch_arguments={'headless': 'true'}.items()),
        TimerAction(period=1.0, actions=[ReadyToTest()]),
    ])


class TestSimulatedRobot(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        rclpy.init()

    @classmethod
    def tearDownClass(cls):
        rclpy.shutdown()

    def setUp(self):
        self.node = rclpy.create_node('sim_test')
        self.latest = {}
        for topic, kind in (('odom', Odometry), ('scan', LaserScan),
                            ('camera/image_raw', Image)):
            self.node.create_subscription(
                kind, topic,
                lambda msg, topic=topic: self.latest.update({topic: msg}),
                qos_profile_sensor_data)
        self.publisher = self.node.create_publisher(
            TwistStamped, 'cmd_vel_request', 10)
        self.spin_until(lambda: len(self.latest) == 3, 60,
                        'odometry, lidar and camera data')

    def tearDown(self):
        self.node.destroy_node()

    def spin_until(self, done, timeout, what, command=None):
        """Wait for `done`, repeating `command` (linear, angular) meanwhile."""
        end = time.monotonic() + timeout
        while not done():
            self.assertLess(time.monotonic(), end, f'Timed out: {what}')
            if command:
                msg = TwistStamped()
                msg.twist.linear.x, msg.twist.angular.z = command
                self.publisher.publish(msg)
            rclpy.spin_once(self.node, timeout_sec=0.05)

    def distance_at(self, degrees):
        """Return the median lidar distance in a narrow cone."""
        scan = self.latest['scan']
        centre = round((math.radians(degrees) - scan.angle_min)
                       / scan.angle_increment)
        return sorted(scan.ranges[centre - 2:centre + 3])[2]

    def speed(self):
        return self.latest['odom'].twist.twist.linear.x

    def yaw(self):
        q = self.latest['odom'].pose.pose.orientation
        return 2 * math.atan2(q.z, q.w)

    def real_yaw(self):
        """Ask Gazebo which way the robot faces, not the robot itself."""
        output = subprocess.run(
            ['gz', 'model', '-m', 'personal_robot', '-p'],
            capture_output=True, text=True, timeout=20, check=True).stdout
        return float(re.findall(r'(\S+)\]', output)[-1])

    def test_1_sensors_match_the_world(self):
        self.assertAlmostEqual(self.distance_at(0), 1.45, delta=0.05)
        self.assertAlmostEqual(self.distance_at(-90), 2.50, delta=0.05)
        image = self.latest['camera/image_raw']
        self.assertEqual((image.width, image.height), (640, 480))
        self.assertGreater(len(set(bytes(image.data[::997]))), 1,
                           'The camera image is blank')

    def test_2_stops_before_the_wall(self):
        forward = (0.3, 0.0)
        self.spin_until(lambda: self.speed() > 0.2, 20, 'start', forward)
        self.spin_until(lambda: self.speed() < 0.005, 40, 'stop', forward)
        gap = self.distance_at(0) - ROBOT_RADIUS
        self.assertGreater(gap, 0.10)
        self.assertLess(gap, 0.25)

    def test_3_backs_away_and_stops_when_commands_stop(self):
        before = self.distance_at(0)
        self.spin_until(lambda: self.speed() < -0.15, 20, 'reverse',
                        (-0.2, 0.0))
        self.spin_until(lambda: abs(self.speed()) < 0.005, 20,
                        'stop without commands')
        self.assertGreater(self.distance_at(0), before + 0.03)

    def test_4_positive_angular_speed_turns_left(self):
        wall = self.distance_at(0)
        self.spin_until(lambda: self.yaw() > math.radians(88), 20, 'turn',
                        (0.0, 0.8))
        self.spin_until(
            lambda: abs(self.latest['odom'].twist.twist.angular.z) < 0.01,
            20, 'stop turning')
        # The wall that was ahead must now be on the right.
        right = -math.degrees(self.yaw())
        self.assertAlmostEqual(self.distance_at(right), wall, delta=0.06)

    def test_5_odometry_is_right_after_turning(self):
        # The error adds up, so make two turns before looking.
        start = self.real_yaw()
        turned, last = 0.0, self.yaw()
        end = time.monotonic() + 40
        while turned < 4 * math.pi:
            self.assertLess(time.monotonic(), end, 'Timed out: two turns')
            self.spin_until(
                lambda: abs(math.remainder(self.yaw() - last, math.tau)) > 0.2,
                5, 'turn', (0.0, 1.2))
            turned += math.remainder(self.yaw() - last, math.tau)
            last = self.yaw()
        self.spin_until(
            lambda: abs(self.latest['odom'].twist.twist.angular.z) < 0.01,
            20, 'stop turning')
        turned += math.remainder(self.yaw() - last, math.tau)
        error = math.remainder(self.real_yaw() - start - turned, math.tau)
        self.assertAlmostEqual(math.degrees(error), 0, delta=5)


@launch_testing.post_shutdown_test()
class TestShutdown(unittest.TestCase):

    def test_safety_node_exits_cleanly(self, proc_info):
        assertExitCodes(proc_info, process='safety_node')

    def test_nothing_keeps_running(self):
        # Gazebo and the bridge sometimes hang on shutdown and are then killed
        # by launch. That is fine, as long as no process survives.
        partition = os.environ['GZ_PARTITION'].encode()
        survivors = []
        for process in Path('/proc').glob('[0-9]*'):
            try:
                if partition in (process / 'environ').read_bytes():
                    survivors.append((process / 'cmdline').read_text())
            except OSError:
                pass  # Already gone, or not ours
        self.assertEqual(survivors, [])
