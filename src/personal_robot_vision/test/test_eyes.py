"""The connection to the model, with a pretended model."""

import hashlib
import os
from pathlib import Path
import urllib.error
import urllib.request

from personal_robot_vision import download_model
from personal_robot_vision.eyes import CannotSee, Eyes, MODEL, PROJECTOR
import pytest


@pytest.fixture
def eyes(monkeypatch, tmp_path):
    here = Path(__file__).parent
    monkeypatch.setenv('PATH', f'{here}{os.pathsep}{os.environ["PATH"]}')
    (tmp_path / MODEL).write_text('model')
    (tmp_path / PROJECTOR).write_text('projector')
    eyes = Eyes(tmp_path)
    yield eyes
    eyes.close()


@pytest.fixture
def photo(tmp_path):
    file = tmp_path / '1_부엌.jpg'
    file.write_text('a kitchen')
    return file


def test_shows_the_photo_and_the_question_to_the_model(eyes, photo):
    assert eyes.server is None  # Takes no memory before the first question
    assert eyes.ask(photo, '불 켜져 있어?') \
        == 'data:image/jpeg;base64 a kitchen: 불 켜져 있어?'
    server = eyes.server
    assert eyes.ask(photo, '컵 있어?').endswith('컵 있어?')
    assert eyes.server is server


def test_nobody_else_can_use_the_model(eyes, photo):
    eyes.ask(photo, '?')
    assert eyes.address.startswith('http://127.0.0.1:')
    with pytest.raises(urllib.error.HTTPError, match='401'):
        urllib.request.urlopen(
            f'{eyes.address}/v1/chat/completions', b'{}', timeout=5)


def test_starts_again_after_a_crash(eyes, photo):
    eyes.ask(photo, '?')
    eyes.server.kill()
    eyes.server.wait()
    assert eyes.ask(photo, '컵 있어?').endswith('컵 있어?')


def test_leaves_nothing_running(eyes, photo):
    eyes.ask(photo, '?')
    server = eyes.server
    eyes.close()
    assert server.poll() is not None
    with pytest.raises(CannotSee):
        eyes.ask(photo, '?')
    assert eyes.server is None


def test_explains_what_is_missing(eyes, photo, monkeypatch, tmp_path):
    (tmp_path / MODEL).write_text('broken')
    with pytest.raises(CannotSee, match='server.log'):
        eyes.ask(photo, '?')
    assert 'cannot load' in (tmp_path / 'server.log').read_text()
    (tmp_path / MODEL).unlink()
    with pytest.raises(CannotSee, match='download_model'):
        eyes.ask(photo, '?')
    monkeypatch.setenv('PATH', str(tmp_path))
    with pytest.raises(CannotSee, match='README'):
        eyes.ask(photo, '?')


def test_explains_that_a_photo_is_gone(eyes, photo):
    photo.unlink()
    with pytest.raises(CannotSee, match='photo'):
        eyes.ask(photo, '?')


def test_installs_only_the_expected_file(tmp_path):
    source, target = tmp_path / 'source', tmp_path / 'target'
    source.mkdir()
    target.mkdir()
    (source / 'model').write_text('good')
    where = {'source': source.as_uri() + '/', 'folder': target}
    with pytest.raises(SystemExit, match='not the expected file'):
        download_model.download('model', '0' * 64, **where)
    assert not list(target.iterdir())
    download_model.download(
        'model', hashlib.sha256(b'good').hexdigest(), **where)
    assert (target / 'model').read_text() == 'good'
