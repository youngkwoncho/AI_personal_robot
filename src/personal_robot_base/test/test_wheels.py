import math

from personal_robot_base.wheels import (
    checksum, encode_command, Odometry, parse_report, Report, Wheels)
import pytest

WHEELS = Wheels(radius=0.0325, separation=0.24, counts_per_turn=1496.0)


def report_line(body):
    return f'{body}*{checksum(body):02X}\r\n'.encode()


def test_reads_a_report():
    assert parse_report(report_line('S,1234,-56,789,0')) \
        == Report(1234, -56, 789, 0)


@pytest.mark.parametrize('line', [
    b'', b'\r\n', b'S,1,2,3,0\r\n', b'S,1,2,3,0*00\r\n', b'\xff\xfe*00\r\n',
    report_line('S,1,2,3'), report_line('S,1,2,x,0'), report_line('M,1,2,3,0'),
    report_line('S,1234,-56,789,0')[3:],
])
def test_ignores_damaged_reports(line):
    assert parse_report(line) is None


def test_command_has_a_checksum():
    body, check = encode_command(120.5, -80).decode().strip().split('*')
    assert body == 'M,120.5,-80.0'
    assert int(check, 16) == checksum(body)


def test_wheel_speeds():
    one_turn_per_second = 2 * math.pi * 0.0325
    assert WHEELS.to_counts(one_turn_per_second, 0) \
        == pytest.approx((1496, 1496))
    left, right = WHEELS.to_counts(0, 1.0)  # Turning left
    assert right > 0 and left == pytest.approx(-right)


@pytest.mark.parametrize('linear, angular', [
    (0.3, 0.0), (-0.2, 0.0), (0.0, 1.0), (0.2, -0.5)])
def test_odometry_follows_the_commanded_motion(linear, angular):
    odometry = Odometry(WHEELS)
    left, right = WHEELS.to_counts(linear, angular)
    for step in range(101):  # 5 seconds
        t = step * 0.05
        odometry.update(Report(
            1000 + step * 50, round(left * t), round(right * t), 0))
    if angular:
        x = linear / angular * math.sin(angular * 5)
        y = linear / angular * (1 - math.cos(angular * 5))
    else:
        x, y = linear * 5, 0.0
    assert (odometry.x, odometry.y) == pytest.approx((x, y), abs=0.002)
    assert math.remainder(odometry.heading - angular * 5, math.tau) \
        == pytest.approx(0, abs=0.005)
    assert odometry.linear == pytest.approx(linear, abs=0.01)
    assert odometry.angular == pytest.approx(angular, abs=0.05)


def test_board_restart_does_not_move_the_robot():
    odometry = Odometry(WHEELS)
    odometry.update(Report(60000, 50000, 50000, 0))
    odometry.update(Report(60050, 50100, 50100, 0))
    x = odometry.x
    odometry.update(Report(50, 0, 0, 0))
    assert odometry.x == x
    odometry.update(Report(100, 100, 100, 0))
    assert odometry.x == pytest.approx(2 * x)


def test_rejects_impossible_sizes():
    with pytest.raises(ValueError):
        Wheels(radius=0.0, separation=0.24, counts_per_turn=1496.0)
