"""Let the simulated robot do a real patrol with one place."""

import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare
from launch_testing.actions import ReadyToTest
from personal_robot_patrol.route import load_route, Place, save_place
import pytest

# Keep this simulation apart from any other one on the same computer.
os.environ['ROS_DOMAIN_ID'] = str(1 + os.getpid() % 100)
os.environ['GZ_PARTITION'] = f'personal_robot_test_{os.getpid()}'

SOFA = Place('소파', -1.6, 0.9, 90)


def include(package, launch_file, **arguments):
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution(
            [FindPackageShare(package), 'launch', launch_file])),
        launch_arguments=arguments.items())


@pytest.mark.launch_test
def generate_test_description():
    return LaunchDescription([
        include('personal_robot_sim', 'sim.launch.py', headless='true'),
        include('personal_robot_navigation', 'navigation.launch.py'),
        TimerAction(period=1.0, actions=[ReadyToTest()]),
    ])


class TestPatrol(unittest.TestCase):

    def run_program(self, name, *arguments):
        result = subprocess.run(
            ['ros2', 'run', 'personal_robot_patrol', name, *arguments],
            capture_output=True, text=True, timeout=150)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def real_position(self):
        """Ask Gazebo where the robot is, not the robot itself."""
        output = subprocess.run(
            ['gz', 'model', '-m', 'personal_robot', '-p'],
            capture_output=True, text=True, timeout=20, check=True).stdout
        x, y = re.search(r'\[(\S+) (\S+) \S+\]\s*\[', output).groups()
        return float(x), float(y)

    def test_takes_a_photo_and_comes_home(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            route = folder / 'route.yaml'
            save_place(route, SOFA)
            self.run_program('patrol', str(route), '--output', str(folder))

            photo, = folder.glob('*/1_소파.jpg')
            self.assertEqual(photo.read_bytes()[:2], b'\xff\xd8')
            x, y = self.real_position()
            self.assertLess(math.hypot(x, y), 0.2, 'It did not come home')

            self.run_program('save_place', '여기', str(route))
            sofa, here = load_route(route)
            self.assertEqual(sofa, SOFA)
            self.assertLess(math.hypot(here.x - x, here.y - y), 0.15)
            self.assertLess(abs(here.heading), 15)
