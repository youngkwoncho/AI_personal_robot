"""Visit the places of a route, take a photo at each one and come back."""

import argparse
from datetime import datetime
import math
from pathlib import Path
import re
import signal
import sys
import time

from action_msgs.msg import GoalStatus, GoalStatusArray
from action_msgs.srv import CancelGoal
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
from personal_robot_patrol.route import HOME, load_route
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import (
    qos_profile_action_status_default, qos_profile_sensor_data)
from rclpy.signals import SignalHandlerOptions
from rclpy.utilities import remove_ros_args
from sensor_msgs.msg import CompressedImage

# All times in seconds.
CONTACT_TIMEOUT = 1.0   # No word from the robot for this long: contact lost
CONTACT_STEADY = 3.0    # Contact must be back for this long before driving
START_TIMEOUT = 60.0    # For navigation to start
DRIVE_TIMEOUT = 180.0   # For one place
TRIES = 2               # Per place, lost contact not counted
RETRY_PAUSE = 5.0       # Someone in the way may have left by then
PHOTO_DELAY = 0.5       # Let the robot and the picture settle
PHOTO_TIMEOUT = 5.0
ANSWER_TIMEOUT = 5.0    # For navigation to answer a request

PHOTOS = Path.home() / 'patrols'


class PatrolStopped(Exception):
    """The patrol has to end now."""


class Patrol(Node):
    """Sends the robot from place to place through Nav2."""

    def __init__(self):
        super().__init__('patrol')
        self.stop_requested = False
        self.request = None
        self.goal = None
        self.active_goals = set()
        self.last_contact = -math.inf
        self.contact_since = math.inf
        self.navigation = ActionClient(
            self, NavigateToPose, 'navigate_to_pose')
        self.canceller = self.create_client(
            CancelGoal, 'navigate_to_pose/_action/cancel_goal')
        self.create_subscription(
            Odometry, 'odom', self.on_odom, qos_profile_sensor_data)
        self.create_subscription(
            GoalStatusArray, 'navigate_to_pose/_action/status',
            self.on_goals, qos_profile_action_status_default)

    def on_goals(self, msg):
        """Remember which goals the robot has, also those of others."""
        self.active_goals = {
            bytes(goal.goal_info.goal_id.uuid) for goal in msg.status_list
            if goal.status in (GoalStatus.STATUS_ACCEPTED,
                               GoalStatus.STATUS_EXECUTING)}

    def on_odom(self, msg):
        """Notice that the robot is there."""
        now = time.monotonic()
        if now - self.last_contact > CONTACT_TIMEOUT:
            self.contact_since = now
        self.last_contact = now

    def has_contact(self):
        """Return whether the robot was heard a moment ago."""
        return time.monotonic() - self.last_contact <= CONTACT_TIMEOUT

    def wait_until(self, condition, timeout=math.inf):
        """Keep receiving messages until something is true, or give up."""
        end = time.monotonic() + timeout
        while not condition():
            if self.stop_requested:
                raise PatrolStopped('stopped by the user')
            if time.monotonic() >= end:
                return False
            rclpy.spin_once(self, timeout_sec=0.1)
        return True

    def wait_for_contact(self):
        """Wait, for as long as it takes, until the robot is well connected."""
        def steady():
            return (self.has_contact() and
                    time.monotonic() - self.contact_since >= CONTACT_STEADY)

        while not self.wait_until(steady, timeout=CONTACT_STEADY + 1):
            self.get_logger().warning(
                'No contact with the robot. Waiting.',
                throttle_duration_sec=30.0)

    def start_driving(self, place):
        """Send the robot on its way, once navigation is ready."""
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = 'map'
        goal.pose.pose.position.x = float(place.x)
        goal.pose.pose.position.y = float(place.y)
        half = math.radians(place.heading) / 2
        goal.pose.pose.orientation.z = math.sin(half)
        goal.pose.pose.orientation.w = math.cos(half)

        end = time.monotonic() + START_TIMEOUT
        while time.monotonic() < end:
            if self.wait_until(self.navigation.server_is_ready, timeout=1.0):
                self.request = self.navigation.send_goal_async(goal)
                if self.wait_until(self.request.done, ANSWER_TIMEOUT) \
                        and self.request.result().accepted:
                    self.goal, self.request = self.request.result(), None
                    return
            self.wait_until(lambda: False, timeout=1.0)
        raise PatrolStopped('navigation is not running')

    def drive(self, place):
        """Try once to reach a place. Returns the status and the contact."""
        self.start_driving(place)
        result = self.goal.get_result_async()
        contact = True

        def finished():
            nonlocal contact
            contact = contact and self.has_contact()
            return result.done()

        if not self.wait_until(finished, timeout=DRIVE_TIMEOUT):
            self.cancel()
            return GoalStatus.STATUS_ABORTED, contact
        mine, self.goal = bytes(self.goal.goal_id.uuid), None
        if self.active_goals - {mine}:
            raise PatrolStopped('somebody else sent the robot away')
        return result.result().status, contact

    def visit(self, place):
        """Drive to a place. Returns whether the robot arrived."""
        self.get_logger().info(f'Driving to {place.name}')
        tries = 0
        while True:
            self.wait_for_contact()
            status, contact = self.drive(place)
            if status == GoalStatus.STATUS_SUCCEEDED:
                self.get_logger().info(f'Arrived at {place.name}')
                return True
            if status == GoalStatus.STATUS_CANCELED:
                raise PatrolStopped('somebody else cancelled the drive')
            if not contact:
                self.get_logger().warning(
                    f'Lost contact on the way to {place.name}')
                continue
            tries += 1
            if tries == TRIES:
                self.get_logger().warning(f'Cannot reach {place.name}')
                return False
            self.wait_until(lambda: False, timeout=RETRY_PAUSE)

    def cancel(self):
        """Stop driving."""
        request, self.request = self.request, None
        if request is not None:
            # Stopped before navigation answered. It may still say yes.
            rclpy.spin_until_future_complete(
                self, request, timeout_sec=ANSWER_TIMEOUT)
            if request.done() and request.result().accepted:
                self.goal = request.result()
        goal, self.goal = self.goal, None
        if goal is not None:
            rclpy.spin_until_future_complete(
                self, goal.cancel_goal_async(), timeout_sec=ANSWER_TIMEOUT)

    def cancel_all(self):
        """Stop driving, no matter who sent the robot."""
        self.cancel()
        if self.canceller.service_is_ready():
            # A request without a goal means all goals.
            rclpy.spin_until_future_complete(
                self, self.canceller.call_async(CancelGoal.Request()),
                timeout_sec=ANSWER_TIMEOUT)

    def go(self, place):
        """Like visit, but leaves the robot standing when it is stopped."""
        try:
            return self.visit(place)
        except PatrolStopped:
            self.cancel()
            raise

    def take_photo(self, folder, number, place):
        """Save what the camera sees. Returns the file, or None."""
        photos = []
        start = time.monotonic()

        def on_photo(msg):
            if time.monotonic() - start >= PHOTO_DELAY:
                photos.append(msg)

        # Listening only now keeps the video off the Wi-Fi during the drive.
        camera = self.create_subscription(
            CompressedImage, 'camera/image_raw/compressed', on_photo,
            qos_profile_sensor_data)
        arrived = self.wait_until(lambda: photos, timeout=PHOTO_TIMEOUT)
        self.destroy_subscription(camera)
        if not arrived:
            self.get_logger().warning('The camera sent no picture')
            return None
        ending = 'png' if 'png' in photos[0].format else 'jpg'
        name = re.sub(r'[^\w-]+', '_', place.name)
        file = folder / f'{number}_{name}.{ending}'
        file.write_bytes(photos[0].data)
        return file

    def run(self, places, folder):
        """
        Do the whole round.

        Returns whether the robot came home, or None if it ended early.
        """
        report = Report(folder)
        try:
            for number, place in enumerate(places, start=1):
                if self.go(place):
                    photo = self.take_photo(folder, number, place)
                    report.add(place, '도착', photo)
                else:
                    report.add(place, '가지 못해 건너뜀')
            home = self.go(HOME)
            report.add(HOME, '돌아옴' if home else '돌아오지 못함')
            return home
        except PatrolStopped as reason:
            self.get_logger().warning(f'Patrol ended early: {reason}')
            report.end_early()
            return None


class Report:
    """A list of what happened, readable at any moment of the patrol."""

    def __init__(self, folder):
        self.file = folder / 'report.md'
        self.file.write_text(
            f'# 순찰 {datetime.now():%Y-%m-%d %H:%M}\n\n'
            '| 시각 | 장소 | 결과 | 사진 |\n|---|---|---|---|\n',
            encoding='utf-8')

    def write(self, text):
        """Add text at the end."""
        with self.file.open('a', encoding='utf-8') as file:
            file.write(text)

    def add(self, place, result, photo=None):
        """Add one line to the table."""
        link = f'[{photo.name}]({photo.name})' if photo else '없음'
        self.write(f'| {datetime.now():%H:%M:%S} | {place.name} '
                   f'| {result} | {link} |\n')

    def end_early(self):
        """Say that the rest of the route was not visited."""
        self.write('\n순찰을 중간에 멈췄습니다.\n')


def new_folder(output):
    """Return a new folder for the photos and the report of one patrol."""
    folder = output / f'{datetime.now():%Y-%m-%d_%H%M%S}'
    folder.mkdir(parents=True)
    return folder


def main():
    """Read the arguments and do one patrol."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('route', help='route file, see save_place')
    parser.add_argument(
        '--output', type=Path, default=PHOTOS,
        help='where to keep the photos and reports (default: ~/patrols)')
    arguments = parser.parse_args(remove_ros_args(sys.argv)[1:])
    try:
        places = load_route(arguments.route)
        folder = new_folder(arguments.output)
    except (OSError, ValueError) as error:
        sys.exit(str(error))

    # By default rclpy closes the connection as soon as a signal arrives, and
    # then the robot could not be told to stop any more.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    patrol = Patrol()

    def stop(signum, frame):
        patrol.stop_requested = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    home = patrol.run(places, folder)
    print(f'Report: {folder / "report.md"}')
    patrol.destroy_node()
    rclpy.shutdown()
    sys.exit(0 if home else 1)
