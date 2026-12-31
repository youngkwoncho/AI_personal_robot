import math
import os
import signal
import subprocess
import sys
import time

from geometry_msgs.msg import TransformStamped, TwistStamped
from personal_robot_control.safety_node import SafetyNode
import pytest
import rclpy
from sensor_msgs.msg import LaserScan


@pytest.fixture
def node():
    rclpy.init()
    node = SafetyNode()
    node.sent = []
    node.publisher.publish = node.sent.append
    yield node
    node.destroy_node()
    rclpy.shutdown()


def mount_lidar(node, x, y, z, w):
    transform = TransformStamped()
    transform.header.frame_id = 'base_footprint'
    transform.child_frame_id = 'laser'
    rotation = transform.transform.rotation
    rotation.x, rotation.y, rotation.z, rotation.w = x, y, z, w
    node.tf_buffer.set_transform_static(transform, 'test')


def drive(node, linear, obstacle_beam):
    """Return the speed sent when only one of 8 beams sees something close."""
    scan = LaserScan(angle_min=0.0, angle_increment=math.pi / 4,
                     range_min=0.05, range_max=12.0)
    scan.header.frame_id = 'laser'
    scan.ranges = [math.inf] * 8
    scan.ranges[obstacle_beam] = 0.2
    node.on_scan(scan)
    command = TwistStamped()
    command.twist.linear.x = linear
    node.on_command(command)
    node.publish_command()
    return node.sent[-1].twist.linear.x


def test_does_not_move_until_lidar_position_is_known(node):
    assert drive(node, 0.2, obstacle_beam=4) == 0.0


@pytest.mark.parametrize('rotation, beam_ahead', [
    ((0.0, 0.0, 0.0, 1.0), 0),                            # Facing forward
    ((0.0, 0.0, 1.0, 0.0), 4),                            # Facing backward
    ((0.0, 0.0, math.sqrt(0.5), math.sqrt(0.5)), 6),      # Turned left
    ((1.0, 0.0, 0.0, 0.0), 0),                            # Upside down
    ((math.sqrt(0.5), math.sqrt(0.5), 0.0, 0.0), 2),      # Down and turned
])
def test_finds_obstacles_however_the_lidar_is_mounted(
        node, rotation, beam_ahead):
    mount_lidar(node, *rotation)
    assert drive(node, 0.2, beam_ahead) == 0.0
    assert drive(node, 0.2, (beam_ahead + 4) % 8) == pytest.approx(0.2)
    assert drive(node, -0.2, beam_ahead) == pytest.approx(-0.2)


@pytest.mark.parametrize('stop_signal', [signal.SIGINT, signal.SIGTERM])
def test_stops_the_robot_when_the_node_is_stopped(monkeypatch, stop_signal):
    # Drive with a fake robot, then stop the node in the middle of it.
    monkeypatch.setenv('ROS_DOMAIN_ID', str(1 + os.getpid() % 100))
    process = subprocess.Popen([
        sys.executable, '-c',
        'from personal_robot_control.safety_node import main; main()'])
    rclpy.init()
    try:
        robot = rclpy.create_node('fake_robot')
        received = []
        robot.create_subscription(
            TwistStamped, 'cmd_vel',
            lambda msg: received.append(msg.twist.linear.x), 10)
        commands = robot.create_publisher(
            TwistStamped, 'cmd_vel_request', 10)
        scans = robot.create_publisher(LaserScan, 'scan', 10)
        command = TwistStamped()
        command.twist.linear.x = 0.2
        scan = LaserScan(range_min=0.05, range_max=12.0, ranges=[math.inf])
        scan.header.frame_id = 'base_footprint'

        end = time.monotonic() + 20
        while 0.2 not in received:
            assert time.monotonic() < end, 'The robot never started to move'
            commands.publish(command)
            scans.publish(scan)
            rclpy.spin_once(robot, timeout_sec=0.05)
        process.send_signal(stop_signal)
        assert process.wait(timeout=5) == 0
        end = time.monotonic() + 1
        while time.monotonic() < end:
            rclpy.spin_once(robot, timeout_sec=0.05)
        assert received[-1] == 0.0
    finally:
        process.kill()
        rclpy.shutdown()
