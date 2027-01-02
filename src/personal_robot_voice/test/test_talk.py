import threading
import time

from personal_robot_patrol.patrol import PatrolStopped
from personal_robot_patrol.route import HOME, Place
from personal_robot_vision.eyes import CannotSee
from personal_robot_voice import speaking
from personal_robot_voice.talk import Assistant, Listener, photo_reader
from personal_robot_voice.understanding import (
    Conversation, Go, GoHome, Help, Listening, Look, StartPatrol, Stop,
    Unclear, Where)
import pytest

KITCHEN = Place('부엌', 1.0, 2.0)
HALL = Place('현관', 3.0, 0.0)


class PretendedPatrol:
    """Drives in no time, or until it is stopped."""

    def __init__(self):
        self.stop_requested = False
        self.contact = True
        self.ready = True
        self.endless = False
        self.blocked = False
        self.taken_away = False
        self.driving = threading.Event()
        self.visited = []
        self.navigation = self
        self.active_goals = set()
        self.all_cancelled = False

    def has_contact(self):
        return self.contact

    def server_is_ready(self):
        return self.ready

    def cancel_all(self):
        self.active_goals.clear()
        self.all_cancelled = True

    def go(self, place):
        self.driving.set()
        while self.endless and not self.stop_requested:
            time.sleep(0.01)
        if self.stop_requested or self.taken_away:
            raise PatrolStopped
        self.visited.append(place)
        return not self.blocked

    def run(self, places, folder):
        assert folder.is_dir()
        try:
            return all([self.go(place) for place in (*places, HOME)])
        except PatrolStopped:
            return None


@pytest.fixture
def patrol():
    return PretendedPatrol()


@pytest.fixture
def answers():
    return []


@pytest.fixture
def assistant(patrol, answers, tmp_path):
    return Assistant(patrol, [KITCHEN, HALL], answers.append,
                     lambda: (1.1, 2.1), lambda command: 'nothing',
                     tmp_path)


def test_drives_to_places_in_order(assistant, patrol, answers):
    assistant.obey(Go(('현관', '부엌')))
    assistant.work()
    assert patrol.visited == [HALL, KITCHEN]
    assert answers == ['현관으로, 부엌으로 갈게요.', '현관에 도착했어요.',
                       '부엌에 도착했어요.']


def test_says_when_a_place_is_blocked(assistant, patrol, answers):
    patrol.blocked = True
    assistant.obey(Go(('부엌',)))
    assistant.work()
    assert answers[-1] == '부엌에 갈 수 없어요.'


def test_patrols_and_comes_home(assistant, patrol, answers):
    assistant.obey(StartPatrol())
    assistant.work()
    assistant.obey(GoHome())
    assistant.work()
    assert patrol.visited == [KITCHEN, HALL, HOME, HOME]
    assert speaking.patrolled(True) in answers


@pytest.mark.parametrize('command', [Go(('부엌', '현관')), StartPatrol()])
@pytest.mark.parametrize('order, answer', [
    (Stop(), speaking.STOPPING), (Stop(called=False), speaking.STOPPING),
    # The end of "로봇아, 멈춰" is easily lost when somebody speaks fast.
    (Listening(), speaking.LISTENING), (Unclear(), speaking.UNCLEAR)])
def test_stops_in_the_middle(
        assistant, patrol, answers, command, order, answer):
    patrol.endless = True
    assistant.obey(command)
    working = threading.Thread(target=assistant.work)
    working.start()
    assert patrol.driving.wait(5)
    assistant.obey(order)
    working.join(5)
    assert not working.is_alive()
    assert patrol.visited == []
    assert answers[-1] == answer
    assistant.work()  # Nothing is left to do
    assert patrol.visited == []


@pytest.mark.parametrize('order', [
    Stop(), Stop(called=False), Listening(), Unclear()])
def test_stops_a_drive_that_somebody_else_started(
        assistant, patrol, answers, order):
    patrol.active_goals.add(b'from RViz')
    assistant.obey(order)
    assistant.work()
    assert patrol.all_cancelled
    assert speaking.ALREADY_STANDING not in answers


def test_new_order_replaces_the_old_one(assistant, patrol):
    patrol.endless = True
    assistant.obey(Go(('부엌',)))
    working = threading.Thread(target=assistant.work)
    working.start()
    assert patrol.driving.wait(5)
    assistant.obey(Go(('현관',)))
    working.join(5)
    patrol.endless = False
    assistant.work()
    assert patrol.visited == [HALL]


@pytest.mark.parametrize('command', [Go(('부엌',)), StartPatrol()])
def test_tells_when_somebody_else_takes_over(
        assistant, patrol, answers, command):
    patrol.taken_away = True
    assistant.obey(command)
    assistant.work()
    assert speaking.arrived('부엌') not in answers
    assert answers[-1] == speaking.INTERRUPTED


def test_says_why_it_cannot_drive(assistant, patrol, answers):
    patrol.ready = False
    assistant.obey(GoHome())
    assistant.work()
    patrol.contact = False
    assistant.obey(GoHome())
    assistant.work()
    assert answers == [speaking.NO_NAVIGATION, speaking.NO_CONTACT]
    assert patrol.visited == []


def test_answers_questions_without_stopping(assistant, patrol, answers):
    assistant.obey(Where())
    assistant.obey(Help())
    assert answers[0] == '부엌에 있어요.'
    assert '현관' in answers[1]
    assert not patrol.stop_requested


def test_answers_while_standing(assistant, answers):
    assistant.obey(Stop())
    assistant.work()
    assistant.obey(Stop(called=False))  # Was not meant for the robot
    assert answers == [speaking.ALREADY_STANDING]
    assistant.find_robot = lambda: None
    assistant.obey(Where())
    assert answers[-1] == speaking.NO_POSITION


def test_can_be_stopped_while_it_looks_at_photos(assistant, patrol, answers):
    done = threading.Event()
    question = Look('불 켜져 있어', ('부엌',))

    def look(command):
        assert command == question
        assert done.wait(5)
        return '네, 켜져 있어요.'

    assistant.look = look
    patrol.active_goals.add(b'from RViz')
    assistant.obey(question)
    assistant.obey(question)
    assistant.obey(Stop())
    assert answers == [
        speaking.LOOKING, speaking.STILL_LOOKING, speaking.STOPPING]
    assert assistant.is_looking()
    done.set()
    assistant.looking.join(5)
    assert answers[-1] == '네, 켜져 있어요.'
    assert not assistant.is_looking()


@pytest.mark.parametrize('seen, said', [
    ('네, 켜져 있어요.', '방금 전 부엌 사진이에요. 네, 켜져 있어요.'),
    ('자동차가 멈춰 있어요.', speaking.ON_SCREEN),
    (CannotSee('no model'), speaking.CANNOT_SEE)])
def test_says_only_what_it_will_not_obey_itself(
        tmp_path, capsys, seen, said):
    class Eyes:
        closed = False

        def ask(self, file, request):
            if isinstance(seen, Exception):
                raise seen
            return seen

    (tmp_path / 'patrol').mkdir()
    (tmp_path / 'patrol' / '1_부엌.jpg').write_text('photo')
    look = photo_reader(Eyes(), tmp_path, ['부엌', '현관'],
                        Conversation('로봇', ['부엌', '현관']).would_obey)
    assert look(Look('불 켜져 있어', ('부엌',))) == said
    if said != '방금 전 부엌 사진이에요. 네, 켜져 있어요.':
        assert str(seen) in capsys.readouterr().out


def test_listener_reports_a_broken_microphone():
    def broken():
        yield '로보사 부어크로가'
        raise OSError('microphone unplugged')

    commands = []
    listener = Listener(broken(), Conversation('로봇', ['부엌']),
                        commands.append, show_all=False)
    listener.run()
    assert commands == [Go(('부엌',)), Stop(called=False)]
    assert 'unplugged' in str(listener.error)
