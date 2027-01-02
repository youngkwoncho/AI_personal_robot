"""
Turns a heard sentence into something the robot can do.

This module does not import ROS, so it can be tested on any computer.
"""

from dataclasses import dataclass
import math

from personal_robot_voice.sounds import calling, find, sounds, towards

NAME_DIFFERENCE = 0.2    # Largest difference to accept as the name
PLACE_DIFFERENCE = 0.25  # ... as a place
WORD_DIFFERENCE = 0.2    # ... as one of the words below
FOLLOW_UP_TIME = 8.0     # s, after the robot answered to its name alone
SHORT = 14               # sounds; longer sentences are not a shout to stop
BEGINNING = 4            # sounds that may come before the name, as in "저기"
NO_ORDER = 2             # sounds; the microphone also hears the robot's "네?"

STOP = ['멈춰', '멈추', '정지', '스톱', '그만']
DO_NOT = ['지 마', '지 말', '안 가도', '안 해도', '취소']
INSTEAD = '말고'
HELP = ['갈 수 있', '할 수 있', '도움말']
WHERE = ['어디야', '어디 있', '어디에', '위치']
PATROL = ['순찰', '한 바퀴', '둘러봐']
HOME = ['제자리', '돌아와', '돌아가', '집으로', '출발 자리']


@dataclass(frozen=True)
class Stop:
    """Stand still. Anybody may say so, even without calling the robot."""

    called: bool = True


@dataclass(frozen=True)
class Go:
    """Drive to these places, one after the other."""

    names: tuple


@dataclass(frozen=True)
class GoHome:
    """Drive back to where the map starts."""


@dataclass(frozen=True)
class StartPatrol:
    """Visit all places and take photos."""


@dataclass(frozen=True)
class Where:
    """Say where the robot is."""


@dataclass(frozen=True)
class Help:
    """Say what the robot can do."""


@dataclass(frozen=True)
class Listening:
    """Only the name was said. The command comes next."""


@dataclass(frozen=True)
class Unclear:
    """The robot was addressed, but the rest made no sense."""


def says(words, heard):
    """Return whether one of the words is in the heard sounds."""
    return any(find(sounds(word), heard)[0] <= WORD_DIFFERENCE
               for word in words)


def find_targets(names, heard):
    """
    Return what the robot should do in the order it was said.

    That is a list of place names, StartPatrol and GoHome. They are searched
    together, because 한 바퀴 sounds a little like 안방: where two of them fit
    the same part of the sentence, the better one counts.
    """
    found = []
    for name in names:
        # What follows changes the sound: 부엌 ends in ㄱ, 부엌으로 has a ㅋ.
        for form in (name, towards(name), name + '에'):
            found.append((*find(sounds(form), heard), PLACE_DIFFERENCE, name))
    for words, command in ((PATROL, StartPatrol()), (HOME, GoHome())):
        for word in words:
            found.append(
                (*find(sounds(word), heard), WORD_DIFFERENCE, command))
    chosen = []
    for difference, start, end, limit, target in sorted(
            found, key=lambda match: (match[0], match[1] - match[2])):
        overlaps = any(start < other_end and other_start < end
                       for other_start, other_end, _ in chosen)
        if difference <= limit and not overlaps:
            chosen.append((start, end, target))
    chosen.sort(key=lambda match: match[0])
    return [target for _, _, target in chosen]


def understand(heard, names):
    """Return what somebody who talks to the robot wants."""
    # Whatever is said not to do must never make the robot move.
    if says(STOP + DO_NOT, heard):
        return Stop()
    difference, _, end = find(sounds(INSTEAD), heard)
    if difference <= WORD_DIFFERENCE:
        heard = heard[end:]
    if says(HELP, heard):
        return Help()
    if says(WHERE, heard):
        return Where()
    targets = find_targets(names, heard)
    places = tuple(target for target in targets if isinstance(target, str))
    if places:
        return Go(places)
    return targets[0] if targets else Unclear()


def is_shout_to_stop(heard):
    """Return whether a sentence without the name is a shout to stop."""
    if len(heard) > SHORT:
        return False
    return any(word in heard or (len(heard) <= len(word) + 1
                                 and find(word, heard)[0] <= WORD_DIFFERENCE)
               for word in map(sounds, STOP))


class Conversation:
    """Decides which sentences are meant for the robot."""

    def __init__(self, name, places):
        self.call = sounds(calling(name))
        self.places = list(places)
        self.listening_until = -math.inf

    def hear(self, text, now):
        """Return the command in a sentence, or None if it was for others."""
        heard = sounds(text)
        difference, start, end = find(self.call, heard)
        called = difference <= NAME_DIFFERENCE
        expected = len(heard) > NO_ORDER and now <= self.listening_until
        if called:
            heard = heard[end:]
            # A leftover sound is not a command: "로보사아"
            command = (understand(heard, self.places) if len(heard) >= NO_ORDER
                       else Listening())
            # Probably talk about the robot, not to it.
            if start > BEGINNING and isinstance(command, (Listening, Unclear)):
                return None
            self.listening_until = -math.inf
            if isinstance(command, Listening):
                self.listening_until = now + FOLLOW_UP_TIME
            return command
        if expected:
            self.listening_until = -math.inf
            return understand(heard, self.places)
        return Stop(called=False) if is_shout_to_stop(heard) else None
