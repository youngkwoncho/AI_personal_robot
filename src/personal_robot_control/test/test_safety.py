import math

import numpy as np
from personal_robot_control.safety import (
    free_distance, limit_velocity, SafetyConfig, scan_to_points)
import pytest

CONFIG = SafetyConfig()
NOTHING = np.empty((0, 2))
IDENTITY = (np.eye(3), np.zeros(3))


def limit(linear=0.3, angular=0.0, command_age=0.0, points=NOTHING,
          scan_age=0.0):
    return limit_velocity(linear, angular, command_age, np.asarray(points)
                          if points is not None else None, scan_age, CONFIG)


def ahead(gap):
    """Return a point straight ahead, `gap` metres from the safety outline."""
    return [[CONFIG.robot_radius + CONFIG.side_margin + gap, 0.0]]


def test_open_space_passes_command_through():
    decision = limit(0.2, 0.5)
    assert (decision.linear, decision.angular) == (0.2, 0.5)
    assert decision.reason == 'ok'


def test_speed_is_capped_in_both_directions():
    assert limit(9.0, 9.0).linear == CONFIG.max_linear_speed
    assert limit(-9.0, -9.0).linear == -CONFIG.max_linear_speed
    assert limit(9.0, 9.0).angular == CONFIG.max_angular_speed
    assert limit(-9.0, -9.0).angular == -CONFIG.max_angular_speed


def test_stops_for_close_obstacle_but_can_still_turn():
    decision = limit(0.3, 1.0, points=ahead(0.10))
    assert (decision.linear, decision.angular) == (0.0, 1.0)


def test_slows_down_gradually():
    speeds = [limit(points=ahead(gap)).linear for gap in (0.2, 0.3, 0.4, 0.6)]
    assert speeds == sorted(speeds)
    assert 0 < speeds[0] < speeds[2] < CONFIG.max_linear_speed
    assert speeds[3] == CONFIG.max_linear_speed


def test_slow_command_is_not_reduced_further_than_needed():
    assert limit(0.05, points=ahead(0.4)).linear == 0.05


def test_obstacle_behind_only_blocks_reversing():
    behind = [[-0.2, 0.0]]
    assert limit(0.3, points=behind).linear == 0.3
    assert limit(-0.3, points=behind).linear == 0.0


def test_drives_along_a_wall_beside_it():
    wall = [[x, 0.17] for x in np.linspace(-1, 1, 200)]
    assert limit(0.3, points=wall).linear == 0.3


def test_sees_obstacle_at_the_edge_of_the_path():
    assert limit(0.3, points=[[0.2, 0.14]]).linear == 0.0


@pytest.mark.parametrize('age', [CONFIG.command_timeout + 0.01, math.inf, -1])
def test_stops_without_fresh_command(age):
    decision = limit(0.3, 1.0, command_age=age)
    assert (decision.linear, decision.angular) == (0.0, 0.0)


@pytest.mark.parametrize('age', [CONFIG.scan_timeout + 0.01, math.inf, -1])
def test_stops_without_fresh_scan(age):
    decision = limit(0.3, 1.0, scan_age=age)
    assert (decision.linear, decision.angular) == (0.0, 0.0)


def test_stops_when_lidar_gives_no_usable_reading():
    decision = limit(0.3, 1.0, points=None)
    assert (decision.linear, decision.angular) == (0.0, 0.0)


@pytest.mark.parametrize('bad', [math.nan, math.inf, -math.inf])
def test_rejects_commands_that_are_not_numbers(bad):
    assert limit(bad, 0.0).linear == 0.0
    decision = limit(0.3, bad)
    assert (decision.linear, decision.angular) == (0.0, 0.0)


def test_free_distance_accounts_for_round_outline():
    radius = CONFIG.robot_radius + CONFIG.side_margin
    points = np.array([[1.0, 0.0]])
    assert free_distance(points, 1, CONFIG) == pytest.approx(1.0 - radius)
    assert free_distance(points, -1, CONFIG) == math.inf


def convert(ranges, pose=IDENTITY, angle_min=0.0):
    return scan_to_points(ranges, angle_min, math.pi / 2, 0.05, 12.0, *pose)


def test_scan_points_use_ros_axes():
    np.testing.assert_allclose(
        convert([1.0, 2.0]), [[1.0, 0.0], [0.0, 2.0]], atol=1e-9)


def test_scan_ignores_misses_and_invalid_beams():
    points = convert([math.inf, math.nan, 0.0, 3.0])
    np.testing.assert_allclose(points, [[0.0, -3.0]], atol=1e-9)


def test_scan_of_empty_room_is_not_a_fault():
    assert convert([math.inf, math.inf]).shape == (0, 2)


@pytest.mark.parametrize('ranges', [[], [math.nan, math.nan], [0.0, 0.0]])
def test_dead_scan_is_reported(ranges):
    assert convert(ranges) is None


def test_scan_from_lidar_mounted_backwards():
    turned = np.diag([-1.0, -1.0, 1.0])
    points = convert([1.0], pose=(turned, np.array([0.05, 0.0, 0.1])))
    np.testing.assert_allclose(points, [[-0.95, 0.0]], atol=1e-9)


@pytest.mark.parametrize('bad', [
    {'stop_distance': 0.5, 'slow_distance': 0.5},
    {'max_linear_speed': 0.0},
    {'scan_timeout': -1.0},
    {'side_margin': -0.1},
    {'robot_radius': math.nan},
])
def test_bad_limits_are_rejected(bad):
    with pytest.raises(ValueError):
        SafetyConfig(**bad)
