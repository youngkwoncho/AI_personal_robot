"""ROS 2 node that connects the motor board to the rest of the robot."""

import math
import sys
import threading
import time

from geometry_msgs.msg import TransformStamped, TwistStamped
from nav_msgs.msg import Odometry as OdometryMsg
from personal_robot_base.wheels import (
    encode_command, Odometry, parse_report, Wheels)
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState
import serial
from tf2_ros import TransformBroadcaster

FAULTS = {1: 'left wheel', 2: 'right wheel', 3: 'both wheels'}


class BaseNode(Node):
    """
    Reads cmd_vel, writes odom, the odom transform and joint_states.

    It never repeats a command. When commands stop for any reason, the motor
    board notices that by itself and stops the wheels.
    """

    def __init__(self):
        super().__init__('base')
        port = self.declare_parameter('port', '/dev/ttyUSB0').value
        self.wheels = Wheels(
            radius=self.declare_parameter('wheel_radius', 0.0325).value,
            separation=self.declare_parameter('wheel_separation', 0.24).value,
            counts_per_turn=self.declare_parameter(
                'counts_per_turn', 1496.0).value)
        self.odometry = Odometry(self.wheels)
        self.fault = 0
        self.exit_code = 0

        self.serial = serial.Serial(
            port, 115200, timeout=1.0, write_timeout=0.5)
        self.odom_publisher = self.create_publisher(OdometryMsg, 'odom', 10)
        self.joint_publisher = self.create_publisher(
            JointState, 'joint_states', 10)
        self.broadcaster = TransformBroadcaster(self)
        self.create_subscription(TwistStamped, 'cmd_vel', self.on_command, 1)

    def on_command(self, msg):
        """Pass a velocity on to the motor board."""
        speeds = self.wheels.to_counts(
            msg.twist.linear.x, msg.twist.angular.z)
        try:
            self.serial.write(encode_command(*speeds))
        except serial.SerialException as error:
            self.disconnected(error)

    def read_reports(self):
        """Publish every report of the motor board until it disconnects."""
        try:
            heard = time.monotonic()
            while rclpy.ok():
                report = parse_report(self.serial.readline())
                if report is not None:
                    heard = time.monotonic()
                    self.on_report(report)
                elif time.monotonic() - heard > 2.0:
                    self.get_logger().warning(
                        f'Nothing readable from {self.serial.port}. '
                        'Is this the motor board?', throttle_duration_sec=5.0)
        except (serial.SerialException, OSError) as error:
            self.disconnected(error)
        except Exception:
            if rclpy.ok():  # Otherwise ROS was shut down during a publish
                raise

    def disconnected(self, error):
        """End the program. The launch file starts it again."""
        self.get_logger().error(f'Lost the motor board: {error}')
        self.exit_code = 1
        rclpy.try_shutdown()

    def on_report(self, report):
        """Publish how the robot moved."""
        if report.fault != self.fault:
            self.fault = report.fault
            if self.fault:
                self.get_logger().error(
                    f'Motors stopped: {FAULTS[self.fault]} did not turn as '
                    'expected. Blocked, or an encoder problem?')
            else:
                self.get_logger().info('Motors ready again')
        self.odometry.update(report)
        now = self.get_clock().now().to_msg()
        qz = math.sin(self.odometry.heading / 2)
        qw = math.cos(self.odometry.heading / 2)

        odom = OdometryMsg()
        odom.header.stamp = now
        odom.header.frame_id = 'odom'
        odom.child_frame_id = 'base_footprint'
        odom.pose.pose.position.x = self.odometry.x
        odom.pose.pose.position.y = self.odometry.y
        odom.pose.pose.orientation.z = qz
        odom.pose.pose.orientation.w = qw
        odom.twist.twist.linear.x = self.odometry.linear
        odom.twist.twist.angular.z = self.odometry.angular
        self.odom_publisher.publish(odom)

        transform = TransformStamped()
        transform.header = odom.header
        transform.child_frame_id = odom.child_frame_id
        transform.transform.translation.x = self.odometry.x
        transform.transform.translation.y = self.odometry.y
        transform.transform.rotation = odom.pose.pose.orientation
        self.broadcaster.sendTransform(transform)

        joints = JointState()
        joints.header.stamp = now
        joints.name = ['left_wheel_joint', 'right_wheel_joint']
        joints.position = [
            math.tau * count / self.wheels.counts_per_turn
            for count in (report.left, report.right)]
        self.joint_publisher.publish(joints)


def main():
    """Run until stopped or until the motor board is disconnected."""
    rclpy.init()
    try:
        node = BaseNode()
    except serial.SerialException as error:
        sys.exit(f'Cannot open the motor board: {error}')
    threading.Thread(target=node.read_reports, daemon=True).start()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    sys.exit(node.exit_code)
