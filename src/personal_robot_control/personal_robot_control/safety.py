"""
Speed limiting rules that keep the robot from driving into things.

This module does not import ROS, so the rules can be tested on any computer.
Distances are in metres, speeds in m/s and rad/s, times in seconds.
"""

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class SafetyConfig:
    """Limits used by :func:`limit_velocity`."""

    robot_radius: float = 0.15
    side_margin: float = 0.01
    stop_distance: float = 0.15
    slow_distance: float = 0.50
    max_linear_speed: float = 0.30
    max_angular_speed: float = 1.5
    command_timeout: float = 0.5
    scan_timeout: float = 0.5

    def __post_init__(self):
        """Reject limits that would make the robot unsafe or unable to move."""
        for name in ('robot_radius', 'stop_distance', 'max_linear_speed',
                     'max_angular_speed', 'command_timeout', 'scan_timeout'):
            if not getattr(self, name) > 0:
                raise ValueError(f'{name} must be greater than 0')
        if not self.side_margin >= 0:
            raise ValueError('side_margin must not be negative')
        if not self.slow_distance > self.stop_distance:
            raise ValueError('slow_distance must be greater than stop_distance')


@dataclass(frozen=True)
class Decision:
    """Velocity the robot may use now, and why it differs from the request."""

    linear: float
    angular: float
    reason: str


def scan_to_points(ranges, angle_min, angle_increment, range_min, range_max,
                   rotation, translation):
    """
    Convert one lidar scan to obstacle points in the robot frame.

    Returns an (N, 2) array of x (forward) and y (left), or None when the scan
    holds no usable reading at all, which means that the lidar is not working.
    A beam that reads infinity saw nothing in range: usable, but not a point.
    """
    ranges = np.asarray(ranges, dtype=float)
    hit = (ranges >= range_min) & (ranges <= range_max)
    clear = np.isposinf(ranges) | (np.isfinite(ranges) & (ranges > range_max))
    if not np.any(hit | clear):
        return None
    angles = angle_min + angle_increment * np.flatnonzero(hit)
    distance = ranges[hit]
    points = np.column_stack((distance * np.cos(angles),
                              distance * np.sin(angles),
                              np.zeros_like(distance)))
    return (points @ np.asarray(rotation).T + np.asarray(translation))[:, :2]


def free_distance(points, direction, config):
    """
    Return how far the round robot can drive straight before touching a point.

    `direction` is positive for forward and negative for backward.
    """
    if len(points) == 0:
        return math.inf
    radius = config.robot_radius + config.side_margin
    ahead = points[:, 0] * math.copysign(1.0, direction)
    side = points[:, 1]
    in_path = (ahead > 0) & (np.abs(side) < radius)
    if not np.any(in_path):
        return math.inf
    edge = np.sqrt(radius ** 2 - side[in_path] ** 2)
    return float(np.min(ahead[in_path] - edge))


def limit_velocity(linear, angular, command_age, points, scan_age, config):
    """
    Decide the velocity to send to the motors.

    Turning on the spot is always allowed while the sensors work, because the
    robot is round. That is also how it gets away from an obstacle.
    """
    # A negative age means that the clock jumped back, as on a simulator reset.
    if not 0 <= command_age <= config.command_timeout:
        return Decision(0.0, 0.0, 'no recent command')
    if not (math.isfinite(linear) and math.isfinite(angular)):
        return Decision(0.0, 0.0, 'invalid command')
    if points is None or not 0 <= scan_age <= config.scan_timeout:
        return Decision(0.0, 0.0, 'no recent lidar data')

    linear = max(-config.max_linear_speed, min(config.max_linear_speed, linear))
    angular = max(-config.max_angular_speed,
                  min(config.max_angular_speed, angular))
    if linear == 0:
        return Decision(0.0, angular, 'ok')

    distance = free_distance(points, linear, config)
    if distance <= config.stop_distance:
        return Decision(0.0, angular, 'obstacle: stopped')
    if distance < config.slow_distance:
        scale = ((distance - config.stop_distance)
                 / (config.slow_distance - config.stop_distance))
        limit = config.max_linear_speed * scale
        if abs(linear) > limit:
            return Decision(math.copysign(limit, linear), angular,
                            'obstacle: slowed')
    return Decision(linear, angular, 'ok')
