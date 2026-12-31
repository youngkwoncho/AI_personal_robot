"""ROS 2 node that passes velocity commands to the motors only when safe."""

from dataclasses import fields
import math
import signal

from geometry_msgs.msg import TwistStamped
import numpy as np
from personal_robot_control.safety import (
    limit_velocity, SafetyConfig, scan_to_points)
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from tf2_ros import Buffer, TransformException, TransformListener

PUBLISH_RATE = 20.0  # Hz


def rotation_matrix(q):
    """Return the 3x3 rotation matrix of a unit quaternion message."""
    x, y, z, w = q.x, q.y, q.z, q.w
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


class SafetyNode(Node):
    """Reads cmd_vel_request and scan, writes cmd_vel."""

    def __init__(self):
        super().__init__('safety')
        self.config = SafetyConfig(**{
            f.name: self.declare_parameter(f.name, f.default).value
            for f in fields(SafetyConfig)})
        self.base_frame = self.declare_parameter(
            'base_frame', 'base_footprint').value

        self.command = (0.0, 0.0)
        self.command_time = None
        self.points = None
        self.scan_time = None
        self.lidar_pose = {}
        self.reason = None

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.publisher = self.create_publisher(TwistStamped, 'cmd_vel', 10)
        self.create_subscription(
            TwistStamped, 'cmd_vel_request', self.on_command, 10)
        self.create_subscription(
            LaserScan, 'scan', self.on_scan, qos_profile_sensor_data)
        self.create_timer(1.0 / PUBLISH_RATE, self.publish_command)

    def on_command(self, msg):
        """Remember the newest requested velocity."""
        self.command = (msg.twist.linear.x, msg.twist.angular.z)
        self.command_time = self.get_clock().now()

    def on_scan(self, msg):
        """Turn the newest scan into obstacle points around the robot."""
        pose = self.find_lidar_pose(msg.header.frame_id)
        if pose is None:
            return
        self.points = scan_to_points(
            msg.ranges, msg.angle_min, msg.angle_increment,
            msg.range_min, msg.range_max, *pose)
        self.scan_time = self.get_clock().now()

    def find_lidar_pose(self, frame):
        """Return where the lidar is mounted. It never moves, so look once."""
        if frame not in self.lidar_pose:
            try:
                transform = self.tf_buffer.lookup_transform(
                    self.base_frame, frame, Time()).transform
            except TransformException as error:
                self.get_logger().warning(
                    f'Lidar position is unknown: {error}',
                    throttle_duration_sec=5.0)
                return None
            t = transform.translation
            self.lidar_pose[frame] = (
                rotation_matrix(transform.rotation),
                np.array([t.x, t.y, t.z]))
        return self.lidar_pose[frame]

    def age(self, stamp):
        """Return the seconds since `stamp`, or infinity if there is none."""
        if stamp is None:
            return math.inf
        return (self.get_clock().now() - stamp).nanoseconds * 1e-9

    def publish_command(self):
        """Send the velocity that is safe right now."""
        decision = limit_velocity(
            *self.command, self.age(self.command_time),
            self.points, self.age(self.scan_time), self.config)
        if decision.reason != self.reason:
            self.get_logger().info(f'Safety: {decision.reason}')
            self.reason = decision.reason
        self.send(decision.linear, decision.angular)

    def send(self, linear, angular):
        """Publish one velocity command to the motors."""
        msg = TwistStamped()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.base_frame
        msg.twist.linear.x = linear
        msg.twist.angular.z = angular
        self.publisher.publish(msg)


def main():
    """Run the node until it is stopped, then stop the robot."""
    # By default rclpy closes the connection as soon as a signal arrives, and
    # then the robot could not be told to stop any more.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    running = True

    def stop(signum, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    node = SafetyNode()
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    while running:
        executor.spin_once(timeout_sec=0.1)
    node.send(0.0, 0.0)
    executor.shutdown()
    node.destroy_node()
    rclpy.shutdown()
