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
PAUSE = 2.0              # s from the end of a sentence until it is understood
SHORT = 14               # sounds; longer sentences are not a shout to stop
BEGINNING = 4            # sounds that may come before the name, as in "저기"
SPEAKING_TIME = 0.25     # s the robot needs for one letter, generously
NO_ORDER = 2             # sounds; the microphone also hears the robot's "네?"

STOP = ['멈춰', '멈추', '정지', '스톱', '그만']
DO_NOT = ['지 마', '지 말', '안 가도', '안 해도', '취소']
INSTEAD = '말고'
HELP = ['갈 수 있', '할 수 있', '도움말']
WHERE = ['어디야', '어디 있', '어디에', '위치']
PATROL = ['순찰', '한 바퀴', '둘러봐']
HOME = ['제자리', '돌아와', '돌아가', '집으로', '출발 자리']
ROBOT = ['너는', '네가', '너', '지금', '좀']  # Before 어디: where are *you*?
# A question about what the robot saw has one of these ...
ASK = ['있어', '있나', '있니', '있는지', '없어', '켜져', '켜졌', '꺼져', '꺼졌',
       '열려', '열렸', '닫혀', '닫혔', '보여', '보이', '봤어', '됐어', '위에',
       '안에', '밑에', '아래', '뭐가', '뭐 있', '누가', '누구', '몇', '무슨']
HOW = '어때'  # ... or this, together with a place
# ... and none of these, which send the robot somewhere.
MOVE = ['로 가', '로 와', '로 이동', '가 줘', '가 봐', '가서', '갔다', '보고 와',
        '보고 오', '들렀', '들러', '다녀']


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
class Look:
    """Answer a question about what the robot saw, here or anywhere."""

    question: str
    names: tuple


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


def asks_where_robot_is(heard):
    """Tell "where are you" from "where is the red cup"."""
    if not says(WHERE, heard):
        return False
    _, start, _ = min(find(sounds(word), heard) for word in WHERE)
    subject = heard[:start]
    for word in ROBOT:
        subject = subject.replace(sounds(word), '')
    return len(subject) <= NO_ORDER


def understand(text, names):
    """Return what somebody who talks to the robot wants."""
    heard = sounds(text)
    # Other words often sound a little like a place: 가방 and 안방. Asking about
    # all places instead of one does no harm, so a question needs the exact one.
    places = tuple(name for name in names if sounds(name) in heard
                   or sounds(name + '에') in heard)
    question = not says(MOVE, heard) and (
        says(ASK, heard) or (says([HOW], heard) and bool(places)))
    # Whatever is said not to do must never make the robot move. A question
    # does not move it, so there 정리 need not be taken for 정지.
    if (any(sounds(word) in heard for word in STOP) if question
            else says(STOP + DO_NOT, heard)):
        return Stop()
    difference, _, end = find(sounds(INSTEAD), heard)
    if difference <= WORD_DIFFERENCE:
        heard = heard[end:]
    if says(HELP, heard):
        return Help()
    if asks_where_robot_is(heard):
        return Where()
    if question:
        return Look(text.strip(), places)
    targets = find_targets(names, heard)
    places = tuple(target for target in targets if isinstance(target, str))
    if places:
        return Go(places)
    return targets[0] if targets else Unclear()


def after(text, sound):
    """Return the rest of a text after that many sounds."""
    for length in range(len(text) + 1):
        if len(sounds(text[:length])) >= sound:
            return text[length:]
    return ''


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
        self.speaking_until = -math.inf

    def would_obey(self, text):
        """Return whether the robot must not say this near its microphone."""
        heard = sounds(text)
        return (find(self.call, heard)[0] <= NAME_DIFFERENCE
                or any(sounds(word) in heard for word in STOP))

    def robot_speaks(self, text, now):
        """Remember that the microphone hears the robot for a while."""
        self.speaking_until = now + SPEAKING_TIME * len(text) + PAUSE

    def hear(self, text, now):
        """Return the command in a sentence, or None if it was for others."""
        heard = sounds(text)
        difference, start, end = find(self.call, heard)
        called = difference <= NAME_DIFFERENCE
        expected = len(heard) > NO_ORDER and now <= self.listening_until
        if called:
            text = after(text, end)
            # A leftover sound is not a command: "로보사아"
            command = (understand(text, self.places)
                       if len(sounds(text)) >= NO_ORDER else Listening())
            # Probably talk about the robot, not to it.
            if start > BEGINNING and isinstance(command, (Listening, Unclear)):
                return None
            self.listening_until = -math.inf
            if isinstance(command, Listening):
                self.listening_until = now + FOLLOW_UP_TIME
            return command
        if expected:
            self.listening_until = -math.inf
            return understand(text, self.places)
        if now <= self.speaking_until and self.would_obey(text):
            # The robot never says this, so somebody shouted in between.
            return Stop(called=False)
        return Stop(called=False) if is_shout_to_stop(heard) else None
