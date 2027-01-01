"""
What the computer needs to know about the motor board and the wheels.

This module does not import ROS, so it can be tested on any computer. The
messages are described in firmware/motor_controller/motor_control.h.
"""

from dataclasses import dataclass
from functools import reduce
import math


def checksum(text):
    """Return the XOR of all characters."""
    return reduce(lambda total, byte: total ^ byte, text.encode(), 0)


def encode_command(left, right):
    """Return the line that asks for two wheel speeds in counts per second."""
    body = f'M,{left:.1f},{right:.1f}'
    return f'{body}*{checksum(body):02X}\n'.encode()


@dataclass(frozen=True)
class Report:
    """One line from the motor board."""

    milliseconds: int
    left: int
    right: int
    fault: int


def parse_report(line):
    """Return the report in a line of bytes, or None when it is damaged."""
    try:
        body, separator, check = line.decode('ascii').strip().partition('*')
        if not separator or int(check, 16) != checksum(body):
            return None
        kind, *numbers = body.split(',')
        if kind != 'S' or len(numbers) != 4:
            return None
        return Report(*map(int, numbers))
    except ValueError:
        return None


@dataclass(frozen=True)
class Wheels:
    """Converts between robot speed and wheel speed."""

    radius: float
    separation: float
    counts_per_turn: float

    def __post_init__(self):
        """Reject sizes that cannot be right."""
        for name in ('radius', 'separation', 'counts_per_turn'):
            if not getattr(self, name) > 0:
                raise ValueError(f'{name} must be greater than 0')

    @property
    def metres_per_count(self):
        """Return how far the robot rolls during one encoder count."""
        return 2 * math.pi * self.radius / self.counts_per_turn

    def to_counts(self, linear, angular):
        """Return left and right wheel speed in counts per second."""
        turn = angular * self.separation / 2
        return ((linear - turn) / self.metres_per_count,
                (linear + turn) / self.metres_per_count)


class Odometry:
    """Keeps track of where the robot is from how far the wheels turned."""

    def __init__(self, wheels):
        self.wheels = wheels
        self.x = self.y = self.heading = 0.0
        self.linear = self.angular = 0.0
        self.last = None

    def update(self, report):
        """Add the movement since the previous report."""
        last, self.last = self.last, report
        if last is None or report.milliseconds <= last.milliseconds:
            # First report, or the board restarted and counts from zero again.
            self.linear = self.angular = 0.0
            return
        scale = self.wheels.metres_per_count
        left = (report.left - last.left) * scale
        right = (report.right - last.right) * scale
        distance = (left + right) / 2
        turn = (right - left) / self.wheels.separation
        self.x += distance * math.cos(self.heading + turn / 2)
        self.y += distance * math.sin(self.heading + turn / 2)
        self.heading = math.remainder(self.heading + turn, math.tau)
        seconds = (report.milliseconds - last.milliseconds) / 1000
        self.linear = distance / seconds
        self.angular = turn / seconds
