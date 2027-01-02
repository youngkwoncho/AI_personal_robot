"""Answers of the robot: what it says, and how it is spoken."""

import shutil
import subprocess
import threading

from personal_robot_voice.sounds import ends_open, towards

# No answer may contain a word to stop or sound like the name of the robot.
# Otherwise the robot would obey its own voice from the loudspeaker.
STOPPING = '네, 설게요.'
ALREADY_STANDING = '이미 서 있어요.'
LISTENING = '네?'
UNCLEAR = '잘 못 알아들었어요.'
GOING_HOME = '출발한 곳으로 갈게요.'
PATROLLING = '순찰할게요.'
INTERRUPTED = '가던 길이 취소됐어요.'
NO_CONTACT = '로봇과 연결이 안 돼요.'
NO_NAVIGATION = '자율 주행이 꺼져 있어요.'
NO_POSITION = '제가 어디쯤인지 모르겠어요.'
LOOKING = '사진을 볼게요.'
STILL_LOOKING = '아직 사진을 보고 있어요.'
CANNOT_SEE = '아직 사진을 볼 수 없어요. 이유는 화면에 적었어요.'
ON_SCREEN = '답은 화면에 적었어요.'


def going(names):
    """Say where the robot will drive to."""
    return ', '.join(towards(name) for name in names) + ' 갈게요.'


def arrived(name):
    """Say that the robot is there."""
    return f'{name}에 도착했어요.'


def unreachable(name):
    """Say that there is no way."""
    return f'{name}에 갈 수 없어요.'


def patrolled(home):
    """Say how the patrol ended."""
    return ('순찰을 마쳤어요.' if home else
            '순찰은 했는데 출발한 곳에 갈 수 없어요.')


def near(name, distance):
    """Say where the robot is."""
    if distance < 0.7:
        return f'{name}에 있어요.'
    return f'{name}에서 {max(round(distance), 1)}미터쯤 떨어져 있어요.'


def abilities(names):
    """Say what the robot can do."""
    topic = '는' if ends_open(names[-1]) else '은'
    return f'{", ".join(names)}{topic} 알고 있어요. 순찰도 할 수 있어요.'


class Mouth:
    """Prints answers, and speaks them on a Mac."""

    def __init__(self):
        self.command = None
        self.speaking = None
        self.lock = threading.Lock()
        program = shutil.which('say')
        if program:
            voices = subprocess.run(
                [program, '-v', '?'], capture_output=True, text=True).stdout
            korean = ['-v', 'Yuna'] if 'Yuna' in voices else []
            self.command = [program, *korean]

    def say(self, text):
        """Say something. Cuts off an answer that is still being spoken."""
        with self.lock:
            print(f'로봇: {text}', flush=True)
            if self.command:
                if self.speaking and self.speaking.poll() is None:
                    self.speaking.terminate()
                self.speaking = subprocess.Popen([*self.command, text])
