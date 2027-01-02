import os
from unicodedata import normalize

from personal_robot_vision.answers import (
    about_here, about_one_photo, answer, CHECK_YOURSELF, ending, NO_PHOTOS,
    NOT_SEEN, SHORT, THREE_THINGS, YES_OR_NO)
from personal_robot_vision.photos import age, latest_photos
import pytest

NOW = 1_000_000.0
MINUTE = 60.0


@pytest.fixture
def patrols(tmp_path):
    """Two patrols. The second one could not reach the sofa."""
    for name, minutes in {
            '2027-01-01_080000/1_소파.jpg': 125,
            '2027-01-01_080000/2_부엌_창가.jpg': 124,
            '2027-01-01_100000/2_부엌_창가.png': 5,
            '2027-01-01_100000/10_옆방.jpg': 4,
            '2027-01-01_100000/report.md': 4}.items():
        file = tmp_path / name
        file.parent.mkdir(exist_ok=True)
        file.write_text(name)
        os.utime(file, (NOW - minutes * MINUTE,) * 2)
    return tmp_path


class PretendedEyes:
    """Gives the planned answer for each photo."""

    def __init__(self, **answers):
        self.answers = answers
        self.requests = []

    def ask(self, file, request, longest=None):
        self.requests.append((file.name, request))
        return self.answers[file.stem.split('_')[1]]


def test_finds_the_newest_photo_of_each_place(patrols):
    photos = latest_photos(patrols, ['옆방', '현관', '부엌/창가', '소파'])
    assert [(photo.place, photo.file.name) for photo in photos] == [
        ('옆방', '10_옆방.jpg'), ('부엌/창가', '2_부엌_창가.png'),
        ('소파', '1_소파.jpg')]
    assert {photo.place for photo in latest_photos(patrols)} \
        == {'소파', '부엌_창가', '옆방'}
    assert latest_photos(patrols / 'nothing') == []


@pytest.mark.parametrize('name', [
    normalize('NFD', '1_부엌.jpg'), '1_부엌.JPG', '1_부엌.jpeg', '1_부엌.PNG'])
def test_finds_photos_that_were_named_on_a_mac(tmp_path, name):
    (tmp_path / 'test').mkdir()
    (tmp_path / 'test' / name).write_text('a kitchen')
    (tmp_path / 'test' / '2_옆방.heic').write_text('cannot be read')
    assert [photo.place for photo in latest_photos(tmp_path)] == ['부엌']
    assert [photo.place for photo in latest_photos(tmp_path, ['부엌'])] \
        == ['부엌']


@pytest.mark.parametrize('minutes, words', [
    (0, '방금 전'), (1.9, '방금 전'), (2, '2분 전'), (59, '59분 전'),
    (61, '1시간 전'), (25 * 60, '1일 전'), (-3, '방금 전')])
def test_says_how_old_a_photo_is(minutes, words):
    assert age(minutes * MINUTE) == words


def test_answers_about_one_place(patrols):
    eyes = PretendedEyes(옆방='네, 켜져 있어요.')
    photos = latest_photos(patrols)
    assert answer(eyes, '옆방 불 켜져 있어', photos, NOW, ['옆방']) \
        == '4분 전 옆방 사진이에요. 네, 켜져 있어요.'
    (file, request), = eyes.requests
    assert file == '10_옆방.jpg'
    assert '이 사진 불 켜져 있어' in request
    assert '옆방' not in request  # It would look for another room.


def test_searches_all_places(patrols):
    photos = latest_photos(patrols)
    eyes = PretendedEyes(소파='네', 부엌='아니요', 옆방='네, 보여요')
    text = answer(eyes, '컵 어디 있어', photos, NOW)
    assert '2시간 전 소파' in text
    assert '4분 전 옆방' in text
    assert '부엌' not in text
    for file, request in eyes.requests:
        assert '이 사진에 컵 있어' in request
    eyes = PretendedEyes(소파='아니요', 부엌='안 보여요', 옆방='모르겠어요')
    text = answer(eyes, '컵 어디 있어', photos, NOW)
    assert NOT_SEEN in text
    assert '2시간 전' in text


@pytest.mark.parametrize('question, simpler', [
    ('빨간 컵 어디 있어', '빨간 컵 있어'), ('빨간컵 어디있어', '빨간컵 있어'),
    ('강아지 어디 있는지 봤어', '강아지 있어'), ('내 휴대폰 봤어', '내 휴대폰 있어'),
    ('강아지 어디인지 봤어', '강아지 있어'), ('고양이 없어', '고양이 있어'),
    ('고양이 있어', '고양이 있어'),
    ('고양이 봤어', '고양이 있어'), ('열쇠 봤어', '열쇠 있어'),
    ('가스불 켜져 있어', '가스불 켜져 있어'), ('불 꺼졌어', '불 꺼졌어')])
def test_asks_simpler_about_each_photo(question, simpler):
    assert about_one_photo(question) == simpler


@pytest.mark.parametrize('question, place, simpler', [
    ('옆방에 고양이 있어', '옆방', '이 사진에 고양이 있어'),
    ('아이 방에 뭐가 있어', '아이방', '이 사진에 뭐가 있어'),
    ('아이방에 뭐가 있어', '아이 방', '이 사진에 뭐가 있어'),
    ('소파 어디 있어', '소파', '소파 어디 있어'),
    ('소파는 어디 있어', '소파', '소파는 어디 있어'),
    ('컵 (큰 것) 있어', '부엌 (1층)', '컵 (큰 것) 있어')])
def test_leaves_out_the_name_of_the_place(question, place, simpler):
    assert about_here(question, place) == simpler


@pytest.mark.parametrize('question, expected, places', [
    ('컵 어디 있어', YES_OR_NO, 1), ('누가 있어', YES_OR_NO, 1),
    ('불 켜져 있어', YES_OR_NO, 1), ('뭐가 있어', THREE_THINGS, 3),
    ('어디에 뭐가 있어', THREE_THINGS, 3), ('의자 몇 개 있어', SHORT, 3)])
def test_asks_in_the_way_that_fits_the_question(
        patrols, question, expected, places):
    eyes = PretendedEyes(소파='네', 부엌='아니요', 옆방='아니요')
    text = answer(eyes, question, latest_photos(patrols), NOW)
    assert sum(name in text for name in ('소파', '부엌', '옆방')) == places
    assert all(request.endswith(expected) for _, request in eyes.requests)
    assert ending('소파에 컵 어디 있어') == SHORT


def test_describes_every_place_for_an_open_question(patrols):
    eyes = PretendedEyes(소파='둘이요.', 부엌='없어요.', 옆방='하나요.')
    assert answer(eyes, '의자 몇 개 있어', latest_photos(patrols, ['소파', '옆방']),
                  NOW) == ('2시간 전 소파 사진이에요. 둘이요. '
                           '4분 전 옆방 사진이에요. 하나요.')


def test_says_when_there_is_no_photo(patrols):
    eyes = PretendedEyes()
    assert answer(eyes, '컵 어디 있어', [], NOW) == NO_PHOTOS
    assert answer(eyes, '현관에 누가 있어', latest_photos(patrols), NOW,
                  ['현관']) == f'현관 {NO_PHOTOS}'


def test_does_not_let_people_rely_on_it_for_dangerous_things(patrols):
    eyes = PretendedEyes(소파='아니요', 부엌='아니요', 옆방='아니요')
    photos = latest_photos(patrols)
    assert CHECK_YOURSELF in answer(eyes, '가스불 켜져 있어', photos, NOW)
    assert CHECK_YOURSELF in answer(
        eyes, '옆방 창문 잠겨 있어', photos, NOW, ['옆방'])
    assert CHECK_YOURSELF not in answer(eyes, '컵 있어', photos, NOW)
