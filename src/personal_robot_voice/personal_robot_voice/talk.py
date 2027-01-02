"""Talk to the robot: it drives to places, patrols, stops and answers."""

import argparse
import math
from pathlib import Path
import signal
import sys
import threading
import time

from personal_robot_patrol.patrol import (
    new_folder, Patrol, PatrolStopped, PHOTOS)
from personal_robot_patrol.route import HOME, load_route
from personal_robot_vision.answers import answer
from personal_robot_vision.eyes import CannotSee, Eyes
from personal_robot_vision.photos import latest_photos
from personal_robot_voice import speaking
from personal_robot_voice.listening import Ears, microphone
from personal_robot_voice.sounds import calling, sounds
from personal_robot_voice.understanding import (
    Conversation, Go, GoHome, Help, Listening, Look, StartPatrol, Stop,
    Unclear, Where)
import rclpy
from rclpy.signals import SignalHandlerOptions
from rclpy.time import Time
from rclpy.utilities import remove_ros_args
from tf2_ros import Buffer, TransformException, TransformListener


class Assistant:
    """
    Does what it is told, one thing at a time. A new order replaces the old.

    Orders come from the thread that listens. Driving happens in the thread
    that calls work(), so that the robot can be stopped at any time.
    """

    def __init__(self, patrol, places, say, find_robot, look, photos=PHOTOS):
        self.patrol = patrol
        self.places = {place.name: place for place in places}
        self.say = say
        self.find_robot = find_robot
        self.look = look
        self.looking = None
        self.photos = photos
        self.lock = threading.Lock()
        self.next_task = None
        self.busy = False

    def obey(self, command):
        """React to a command. Called from the thread that listens."""
        if isinstance(command, Stop):
            moving = (self.busy or self.next_task is not None
                      or self.patrol.active_goals)
            self.start(self.patrol.cancel_all)
            if moving:
                self.say(speaking.STOPPING)
            elif command.called:
                self.say(speaking.ALREADY_STANDING)
        elif isinstance(command, (Listening, Unclear)):
            # The word that was not understood could have been "stop".
            self.start(self.patrol.cancel_all)
            self.say(speaking.LISTENING if isinstance(command, Listening)
                     else speaking.UNCLEAR)
        elif isinstance(command, Where):
            self.say(self.describe_position())
        elif isinstance(command, Help):
            self.say(speaking.abilities(list(self.places)))
        elif isinstance(command, Look):
            self.start_looking(command)
        elif isinstance(command, Go):
            self.start(lambda: self.go(command.names))
        elif isinstance(command, GoHome):
            self.start(self.go_home)
        elif isinstance(command, StartPatrol):
            self.start(self.go_on_patrol)

    def start(self, task):
        """Replace whatever the robot is doing."""
        with self.lock:
            self.next_task = task
            self.patrol.stop_requested = True

    def is_looking(self):
        """Return whether an answer about the photos is still to come."""
        return self.looking is not None and self.looking.is_alive()

    def start_looking(self, command):
        """Answer later, because "stop" must be heard in the meantime."""
        if self.is_looking():
            self.say(speaking.STILL_LOOKING)
            return
        self.say(speaking.LOOKING)
        self.looking = threading.Thread(
            target=self.look_and_say, args=(command,), daemon=True)
        self.looking.start()

    def look_and_say(self, command):
        """Answer a question, unless the program ends before."""
        text = self.look(command)
        if text:
            self.say(text)

    def work(self):
        """Do the next task. Returns at once if there is none."""
        with self.lock:
            task, self.next_task = self.next_task, None
            self.patrol.stop_requested = False
            self.busy = task is not None
        if task is None:
            return
        try:
            task()
        except PatrolStopped:
            if not self.patrol.stop_requested:
                self.say(speaking.INTERRUPTED)
        finally:
            self.busy = False

    def can_drive(self):
        """Return whether the robot is ready. Says so if it is not."""
        if not self.patrol.has_contact():
            self.say(speaking.NO_CONTACT)
        elif not self.patrol.navigation.server_is_ready():
            self.say(speaking.NO_NAVIGATION)
        else:
            return True
        return False

    def go(self, names):
        """Drive to one or more places."""
        if not self.can_drive():
            return
        self.say(speaking.going(names))
        for name in names:
            there = self.patrol.go(self.places[name])
            self.say(speaking.arrived(name) if there
                     else speaking.unreachable(name))

    def go_home(self):
        """Drive to where the map starts."""
        if not self.can_drive():
            return
        self.say(speaking.GOING_HOME)
        there = self.patrol.go(HOME)
        self.say(speaking.arrived(HOME.name) if there
                 else speaking.unreachable(HOME.name))

    def go_on_patrol(self):
        """Visit all places."""
        if not self.can_drive():
            return
        self.say(speaking.PATROLLING)
        home = self.patrol.run(
            list(self.places.values()), new_folder(self.photos))
        if home is None:
            raise PatrolStopped
        self.say(speaking.patrolled(home))

    def describe_position(self):
        """Say which place is closest."""
        position = self.find_robot()
        if position is None:
            return speaking.NO_POSITION
        distance, name = min(
            (math.hypot(place.x - position[0], place.y - position[1]),
             place.name) for place in (*self.places.values(), HOME))
        return speaking.near(name, distance)


class Listener(threading.Thread):
    """Hears sentences and hands over the commands in them."""

    def __init__(self, sentences, conversation, obey, show_all):
        super().__init__(daemon=True)
        self.sentences = sentences
        self.conversation = conversation
        self.obey = obey
        self.show_all = show_all
        self.error = None

    def run(self):
        """Listen until there is nothing left to hear."""
        try:
            for text in self.sentences:
                command = self.conversation.hear(text, time.monotonic())
                if command is not None:
                    print(f'나: {text}', flush=True)
                    self.obey(command)
                elif self.show_all:
                    print(f'(다른 말: {text})', flush=True)
        except Exception as error:
            self.error = error
            # Nobody could stop the robot by voice any more.
            self.obey(Stop(called=False))


def photo_reader(eyes, folder, places, would_obey):
    """Return a function that answers questions with the newest photos."""
    def look(question):
        try:
            text = answer(eyes, question.question,
                          latest_photos(folder, places), time.time(),
                          question.names)
        except CannotSee as error:
            if eyes.closed:
                return None
            print(error, flush=True)
            return speaking.CANNOT_SEE
        if would_obey(text):
            # The robot would hear itself and obey.
            print(f'답: {text}', flush=True)
            return speaking.ON_SCREEN
        return text

    return look


def robot_finder(node):
    """Return a function that gives the x and y of the robot on the map."""
    buffer = Buffer()
    listener = TransformListener(buffer, node)

    def find_robot(listener=listener):
        try:
            position = buffer.lookup_transform(
                'map', 'base_footprint', Time()).transform.translation
        except TransformException:
            return None
        return position.x, position.y

    return find_robot


def main():
    """Read the arguments and listen until the program is stopped."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('route', help='route file with the places')
    parser.add_argument('--name', default='로봇',
                        help='what the robot is called (default: 로봇)')
    parser.add_argument('--type', action='store_true',
                        help='type the sentences instead of speaking')
    parser.add_argument('--show-all', action='store_true',
                        help='also print what was not said to the robot')
    parser.add_argument('--output', type=Path, default=PHOTOS,
                        help='where to keep patrol photos')
    arguments = parser.parse_args(remove_ros_args(sys.argv)[1:])
    if len(sounds(arguments.name)) < 3:
        sys.exit('The name must be Korean and have at least two syllables')
    try:
        places = load_route(arguments.route)
        sentences = (map(str.strip, sys.stdin) if arguments.type
                     else Ears().sentences(microphone()))
    except (ImportError, OSError, ValueError) as error:
        sys.exit(str(error))

    # By default rclpy closes the connection as soon as a signal arrives, and
    # then the robot could not be told to stop any more.
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    patrol = Patrol()
    names = [place.name for place in places]
    conversation = Conversation(arguments.name, names)
    mouth = speaking.Mouth()
    eyes = Eyes()

    def say(text):
        conversation.robot_speaks(text, time.monotonic())
        mouth.say(text)

    assistant = Assistant(
        patrol, places, say, robot_finder(patrol),
        photo_reader(eyes, arguments.output, names, conversation.would_obey),
        arguments.output)
    listener = Listener(
        sentences, conversation, assistant.obey, arguments.show_all)
    running = True

    def stop(signum, frame):
        nonlocal running
        running = False
        assistant.start(None)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    print(f'"{calling(arguments.name)}"라고 부르고 말하세요. '
          '끝내려면 Ctrl+C를 누르세요.', flush=True)
    listener.start()
    while running and (listener.is_alive() or assistant.next_task
                       or assistant.is_looking()):
        rclpy.spin_once(patrol, timeout_sec=0.1)
        assistant.work()
    eyes.close()
    patrol.destroy_node()
    rclpy.shutdown()
    if listener.error:
        sys.exit(f'Cannot listen any more: {listener.error}\n'
                 'Is a microphone connected? With --type you can type.')
