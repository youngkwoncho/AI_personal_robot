"""Patrol against a pretended navigation, robot and camera."""

import os
import threading
import time

from action_msgs.srv import CancelGoal
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
from personal_robot_patrol import patrol as patrol_module
from personal_robot_patrol.patrol import Patrol
from personal_robot_patrol.route import HOME, Place
import pytest
import rclpy
from rclpy.action import (
    ActionClient, ActionServer, CancelResponse, GoalResponse)
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from sensor_msgs.msg import CompressedImage

KITCHEN = Place('부엌/창가', 1.0, 2.0, 90)
HALL = Place('현관', 3.0, 0.0)
PICTURE = b'\xff\xd8 picture'


class World:
    """Does to each goal what the test planned for it."""

    def __init__(self, plan, camera=True, thinking_time=0.0):
        self.plan = list(plan)
        self.thinking_time = thinking_time
        self.asked = threading.Event()
        self.goals = []
        self.cancelled = threading.Event()
        self.silent_until = 0.0
        self.node = rclpy.create_node('world')
        self.server = ActionServer(
            self.node, NavigateToPose, 'navigate_to_pose', self.drive,
            goal_callback=self.on_goal, cancel_callback=self.on_cancel,
            callback_group=ReentrantCallbackGroup())
        self.odom = self.node.create_publisher(Odometry, 'odom', 10)
        self.node.create_timer(0.05, self.send_odom)
        if camera:
            self.camera = self.node.create_publisher(
                CompressedImage, 'camera/image_raw/compressed', 10)
            self.node.create_timer(0.05, lambda: self.camera.publish(
                CompressedImage(format='rgb8; jpeg compressed', data=PICTURE)))
        self.executor = MultiThreadedExecutor(4)
        self.executor.add_node(self.node)
        threading.Thread(target=self.executor.spin, daemon=True).start()

    def send_odom(self):
        if time.monotonic() >= self.silent_until:
            self.odom.publish(Odometry())

    def on_goal(self, goal):
        self.asked.set()
        time.sleep(self.thinking_time)
        return GoalResponse.ACCEPT

    def on_cancel(self, goal):
        self.cancelled.set()
        return CancelResponse.ACCEPT

    def drive(self, goal):
        position = goal.request.pose.pose.position
        self.goals.append((position.x, position.y))
        event = self.plan.pop(0) if self.plan else 'arrive'
        if event == 'arrive':
            goal.succeed()
        elif event == 'blocked':
            goal.abort()
        elif event == 'wifi':
            self.silent_until = time.monotonic() + 0.8
            time.sleep(0.5)
            goal.abort()
        elif event == 'replaced':  # Nav2 ends a goal when it gets a new one
            while len(self.goals) < 2:
                time.sleep(0.01)
            goal.abort()
        elif event == 'endless':
            self.cancelled.wait(10)
            goal.canceled()
        return NavigateToPose.Result()


@pytest.fixture
def start(monkeypatch, tmp_path):
    """Return a function that makes a world and a patrol with short waits."""
    monkeypatch.setenv('ROS_DOMAIN_ID', str(1 + os.getpid() % 100))
    for name, seconds in {
            'CONTACT_TIMEOUT': 0.3, 'CONTACT_STEADY': 0.3, 'RETRY_PAUSE': 0.1,
            'PHOTO_DELAY': 0.1, 'PHOTO_TIMEOUT': 1.0,
            'DRIVE_TIMEOUT': 3.0}.items():
        monkeypatch.setattr(patrol_module, name, seconds)
    rclpy.init()
    worlds = []

    def make(*plan, **options):
        worlds.append(World(plan, **options))
        return worlds[0], Round(tmp_path)

    yield make
    worlds[0].executor.shutdown()
    rclpy.shutdown()


class Round(Patrol):
    """A patrol that remembers its folder."""

    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def run(self, places):
        return super().run(places, self.folder)


def spots(*places):
    return [(place.x, place.y) for place in places]


def report(patrol):
    return (patrol.folder / 'report.md').read_text(encoding='utf-8')


def test_visits_every_place_and_comes_home(start):
    world, patrol = start()
    assert patrol.run([KITCHEN, HALL])
    assert world.goals == spots(KITCHEN, HALL, HOME)
    for photo in ('1_부엌_창가.jpg', '2_현관.jpg'):
        assert (patrol.folder / photo).read_bytes() == PICTURE
        assert photo in report(patrol)
    assert '돌아옴' in report(patrol)


def test_skips_a_blocked_place(start):
    world, patrol = start('blocked', 'blocked')
    assert patrol.run([KITCHEN, HALL])
    assert world.goals == spots(KITCHEN, KITCHEN, HALL, HOME)
    assert '부엌/창가 | 가지 못해 건너뜀' in report(patrol)
    assert [file.name for file in patrol.folder.glob('*.jpg')] == ['2_현관.jpg']


def test_tries_again_after_every_lost_contact(start):
    world, patrol = start('wifi', 'wifi', 'wifi')
    assert patrol.run([KITCHEN])
    assert world.goals == spots(KITCHEN, KITCHEN, KITCHEN, KITCHEN, HOME)
    assert '건너뜀' not in report(patrol)


def test_gives_up_on_a_drive_that_never_ends(start):
    world, patrol = start('blocked', 'endless')
    assert patrol.run([KITCHEN])
    assert world.cancelled.is_set()
    assert '건너뜀' in report(patrol)


def test_says_when_it_could_not_come_home(start):
    _, patrol = start('arrive', 'blocked', 'blocked')
    assert not patrol.run([KITCHEN])
    assert '돌아오지 못함' in report(patrol)


def test_goes_on_without_a_camera(start):
    world, patrol = start(camera=False)
    assert patrol.run([KITCHEN])
    assert world.goals == spots(KITCHEN, HOME)
    assert not list(patrol.folder.glob('*.jpg'))


def test_stops_the_robot_when_stopped(start):
    world, patrol = start('endless')
    world.node.create_timer(
        1.5, lambda: setattr(patrol, 'stop_requested', True))
    assert not patrol.run([KITCHEN, HALL])
    assert world.cancelled.is_set()
    assert world.goals == spots(KITCHEN)
    assert '중간에 멈췄습니다' in report(patrol)


def test_stops_before_navigation_has_answered(start):
    world, patrol = start('endless', thinking_time=1.0)
    world.node.create_timer(0.02, lambda: world.asked.is_set() and setattr(
        patrol, 'stop_requested', True))
    assert not patrol.run([KITCHEN, HALL])
    assert world.cancelled.wait(1)
    assert world.goals == spots(KITCHEN)


def test_can_stop_what_somebody_else_started(start):
    world, patrol = start('endless')
    client = ActionClient(world.node, NavigateToPose, 'navigate_to_pose')
    assert client.wait_for_server(5)
    client.send_goal_async(NavigateToPose.Goal())
    assert patrol.wait_until(lambda: patrol.active_goals, timeout=5)
    patrol.cancel()
    assert not world.cancelled.is_set()
    patrol.cancel_all()
    assert world.cancelled.is_set()


def test_leaves_the_robot_to_someone_with_another_goal(start):
    world, patrol = start('replaced', 'endless')
    client = ActionClient(world.node, NavigateToPose, 'navigate_to_pose')
    world.node.create_timer(
        1.5, lambda: len(world.goals) == 1 and client.send_goal_async(
            NavigateToPose.Goal()))
    assert not patrol.run([KITCHEN, HALL])
    assert world.goals == [*spots(KITCHEN), (0.0, 0.0)]
    assert not world.cancelled.is_set()


def test_leaves_the_robot_to_someone_who_cancels(start):
    world, patrol = start('endless')
    # Like the cancel button of RViz: a request without a goal means all goals.
    client = world.node.create_client(
        CancelGoal, 'navigate_to_pose/_action/cancel_goal')
    world.node.create_timer(
        1.5, lambda: client.call_async(CancelGoal.Request()))
    assert not patrol.run([KITCHEN, HALL])
    assert world.goals == spots(KITCHEN)
