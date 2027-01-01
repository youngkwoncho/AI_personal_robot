"""Drives the real firmware rules with simulated motors through base_node."""

import os
from pathlib import Path
import pty
import shutil
import subprocess
import time
import tty

from ament_index_python.packages import get_package_prefix
from geometry_msgs.msg import TwistStamped
from nav_msgs.msg import Odometry
import pytest
import rclpy

FIRMWARE_TEST = Path(__file__).resolve().parents[3] / 'firmware' / 'test'
COMPILER = shutil.which('c++')
BASE_NODE = (Path(get_package_prefix('personal_robot_base'))
             / 'lib' / 'personal_robot_base' / 'base_node')

pytestmark = pytest.mark.skipif(
    COMPILER is None or not FIRMWARE_TEST.is_dir(),
    reason='needs a C++ compiler and the firmware folder')


def compile_cpp(name, folder):
    program = folder / name
    subprocess.run(
        [COMPILER, '-std=c++11', '-Wall', '-Wextra', '-Werror', '-pthread',
         '-o', program, FIRMWARE_TEST / f'{name}.cpp'], check=True)
    return program


def test_firmware_rules(tmp_path):
    subprocess.run([compile_cpp('test_motor_control', tmp_path)], check=True)


class Robot:
    """A motor board on a pseudo serial port, base_node, and a test node."""

    def __init__(self, program, *arguments):
        board_end, self.port = pty.openpty()
        tty.setraw(self.port)
        self.board = subprocess.Popen(
            [program, *arguments], stdin=board_end, stdout=board_end)
        os.close(board_end)
        self.base = subprocess.Popen(
            [BASE_NODE, '--ros-args', '-p', f'port:={os.ttyname(self.port)}'],
            stderr=subprocess.PIPE, text=True)
        self.node = rclpy.create_node('test_base_node')
        self.odom = []
        self.node.create_subscription(
            Odometry, 'odom', self.odom.append, 10)
        self.publisher = self.node.create_publisher(
            TwistStamped, 'cmd_vel', 10)

    def spin(self, seconds, linear=None):
        """Wait, sending a speed 20 times per second if one is given."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if linear is not None:
                message = TwistStamped()
                message.twist.linear.x = linear
                self.publisher.publish(message)
            pause = time.monotonic() + 0.05
            while time.monotonic() < pause:
                rclpy.spin_once(self.node, timeout_sec=0.01)

    def wait_until_ready(self):
        end = time.monotonic() + 15
        while time.monotonic() < end:
            self.spin(0.1)
            if self.odom and self.publisher.get_subscription_count():
                return
        pytest.fail('base_node did not start')

    def close(self):
        self.board.kill()
        self.base.terminate()
        self.node.destroy_node()
        log = self.base.communicate(timeout=10)[1]
        os.close(self.port)
        return log


@pytest.fixture(scope='module')
def fake_board(tmp_path_factory):
    return compile_cpp('fake_board', tmp_path_factory.mktemp('firmware'))


@pytest.fixture(autouse=True)
def ros(monkeypatch):
    monkeypatch.setenv('ROS_DOMAIN_ID', str(1 + os.getpid() % 100))
    rclpy.init()
    yield
    rclpy.shutdown()


def test_drives_and_stops_when_commands_stop(fake_board):
    robot = Robot(fake_board)
    try:
        robot.wait_until_ready()
        robot.spin(2.0, linear=0.2)
        assert robot.odom[-1].twist.twist.linear.x \
            == pytest.approx(0.2, abs=0.02)
        assert robot.odom[-1].pose.pose.position.x > 0.25
        robot.spin(1.0)
        assert robot.odom[-1].twist.twist.linear.x == 0.0
    finally:
        robot.close()


def test_reports_a_blocked_wheel(fake_board):
    robot = Robot(fake_board, 'blocked')
    try:
        robot.wait_until_ready()
        robot.spin(2.0, linear=0.2)
        assert robot.odom[-1].twist.twist.linear.x == 0.0
    finally:
        assert 'right wheel' in robot.close()


def test_ends_when_the_board_is_unplugged(fake_board):
    robot = Robot(fake_board)
    try:
        robot.wait_until_ready()
        robot.board.kill()
        assert robot.base.wait(timeout=5) == 1
    finally:
        assert 'Lost the motor board' in robot.close()
