from personal_robot_voice import speaking
from personal_robot_voice.sounds import calling, find, sounds, towards
from personal_robot_voice.understanding import (
    Conversation, FOLLOW_UP_TIME, Go, GoHome, Help, Listening, Look,
    StartPatrol, Stop, Unclear, Where)
import pytest

PLACES = ['부엌', '옆방', '수납장', '소파', '식탁', '현관', '안방', '거실']


@pytest.fixture
def conversation():
    return Conversation('로봇', PLACES)


@pytest.mark.parametrize('written, heard', [
    ('로봇아', '로보사'), ('부엌으로', '부어크로'), ('앞으로', '아프로'),
    ('없어', '업서'), ('앉아', '안자'), ('괜찮아', '괜차나'), ('읽어', '일거'),
    ('부엌', '부억'), ('옆방', '엽방'), ('세 개', '새 개'), ('강아지', '강아지'),
])
def test_written_and_heard_words_sound_the_same(written, heard):
    assert sounds(written) == sounds(heard)


def test_everything_but_korean_is_left_out():
    assert sounds('OK, 3번!') == sounds('번')
    assert sounds('') == ''


def test_finds_a_word_inside_a_sentence():
    sentence = sounds('지금 거실로 가')
    difference, start, end = find(sounds('거실'), sentence)
    assert difference == 0
    assert sentence[start:end] == sounds('거실')
    assert find(sounds('거실'), '')[0] == 1


def test_endings_follow_the_last_syllable():
    assert [towards(word) for word in ('부엌', '소파', '거실')] \
        == ['부엌으로', '소파로', '거실로']
    assert [calling(name) for name in ('로봇', '초코')] == ['로봇아', '초코야']


# What the speech recognizer wrote for ten different voices.
@pytest.mark.parametrize('command, texts', [
    (Go(('부엌',)), ['로보사 부어크로가', '로버사 부어으로 가',
                    '로보사 부엌으로로 가', '로보사 부워크로가']),
    (Go(('옆방',)), ['로보사 옆방으로 가죠', '로보사 역방 으로 가죠']),
    (Go(('수납장',)), ['로보사 수납장 보 고와']),
    (Go(('거실',)), ['로보사 부엌 말고 거실로 가', '로보사 부엌말구 거실로 가']),
    (Go(('부엌', '현관')), ['로보사 부엌 들렀다가 현관 보고 와']),
    (StartPatrol(), ['로보사 순찰해줘', '로보사 순찰례 죠',
                     '로봇을 한 바퀴 돌아봐']),
    (Stop(), ['로보사 멈춰', '로보사 그만해', '로보사 부워크로 가지마',
              '로보사 부엌크로 가지 지마', '로보사 순찰하지 마',
              '로보사 순찰 안 해도 돼', '로보사 거실 안 가도 돼']),
    (GoHome(), ['로보사 제자리로 돌아와', '로보사 집으로 돌아가']),
    (Where(), ['로보사 지금 어디야', '로보사 어디 있어']),
    (Help(), ['로보사 뭐 할 수 있어', '로보사 어디 갈 수 있어']),
    (Listening(), ['로보사', '로버사']),
    (Unclear(), ['로보사 오늘 날씨 어때', '로보사오가']),
])
def test_understands_commands(conversation, command, texts):
    for text in texts:
        assert conversation.hear(text, now=0.0) == command, text
        conversation.hear('다른 말', now=0.0)  # End a follow-up


# What the speech recognizer wrote for questions in four voices.
@pytest.mark.parametrize('names, texts', [
    (('부엌',), ['부엌에 불켜져 있어', '부엌게 불켜져 있어']),
    (('소파',), ['소파에 뭐가 있어', '소파에 가방 있어', '소파 보여 줘']),
    (('수납장',), ['수납장 문 열려있 있어', '수납장 열려있 있어']),
    (('현관',), ['현관의 신발 몇 결레 있어']),
    (('식탁',), ['식탁 위에 뭐어요', '식탁 정리됐어']),
    (('안방',), ['안방은 정리되어 있어', '안방 어때']),
    ((), ['빨간컵 어디 있어', '컵 어디 있어', '강아지 어디인지 봤어', '가방 있어',
          '로봇 청소기 어디 있어', '옆바음 있어', '내 휴대폰 봤어']),
])
def test_understands_questions(conversation, names, texts):
    for text in texts:
        assert conversation.hear(f'로보사 {text}', now=0.0) \
            == Look(text, names), text


def test_orders_are_not_questions(conversation):
    for text in ['소파로 가 있어', '소파에 누가 있는지 보고 와', '소파로 가 줄 수 있어']:
        assert conversation.hear(f'로보사 {text}', now=0.0) == Go(('소파',))
    for text in ['너 지금 어디 있어', '너 좀 어디 있어', '어디 있어']:
        assert conversation.hear(f'로보사 {text}', now=0.0) == Where()
    for text in ['거실 멈춰 있어', '정지']:
        assert conversation.hear(f'로보사 {text}', now=0.0) == Stop()


def test_hears_stop_while_the_robot_talks(conversation):
    answer = '10분 전 부엌 사진이에요. 네, 부엌에 불이 켜져 있어요.'
    mixed = '10분 전 부엌 사진이에요 네 부엌에 멈춰 불이 켜져 있어요'
    conversation.robot_speaks(answer, now=10.0)
    assert conversation.hear(answer, now=14.0) is None
    assert conversation.hear(mixed, now=14.0) == Stop(called=False)
    assert conversation.hear(mixed, now=60.0) is None


@pytest.mark.parametrize('text', [
    '부엌으로 가', '순찰해 줘', '부엌에 불켜져 있어', '빨간컵 어디 있어', '오늘 저녁에 뭐 먹을까', '요즘 로봇 청소기가 많이 좋아졌더라',
    '차가 갑자기 멈춰 서서 깜짝 놀랐어', '지금은 안 돼', '너 지금 어디야', '나는 강아지 로봇 사고 싶어', ''])
def test_ignores_talk_between_people(conversation, text):
    assert conversation.hear(text, now=0.0) is None


@pytest.mark.parametrize('text', ['멈춰', '멈처', '범춰', '야 멈춰', '멈춰 멈춰', '정지'])
def test_anybody_can_stop_the_robot_without_its_name(conversation, text):
    assert conversation.hear(text, now=0.0) == Stop(called=False)


def test_command_may_follow_the_name_after_a_pause(conversation):
    assert conversation.hear('로보사', now=10.0) == Listening()
    assert conversation.hear(speaking.LISTENING, now=11.0) is None
    assert conversation.hear('거실로 가', now=12.0) == Go(('거실',))
    assert conversation.hear('거실로 가', now=13.0) is None


def test_stops_listening_after_a_while(conversation):
    conversation.hear('로보사', now=10.0)
    assert conversation.hear(
        '거실로 가', now=10.1 + FOLLOW_UP_TIME) is None


def test_robot_does_not_obey_its_own_voice(conversation):
    answers = [value for name, value in vars(speaking).items()
               if name.isupper()]
    for name in PLACES + ['출발 자리']:
        answers += [speaking.going([name]), speaking.arrived(name),
                    speaking.unreachable(name), speaking.near(name, 0.1),
                    speaking.near(name, 2.4)]
    answers += [speaking.patrolled(True), speaking.patrolled(False),
                speaking.abilities(PLACES)]
    for answer in answers:
        assert conversation.hear(answer, now=0.0) is None, answer
