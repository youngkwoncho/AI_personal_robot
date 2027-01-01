from pathlib import Path
import sys
from types import SimpleNamespace
import wave

import numpy as np
from personal_robot_voice import listening
from personal_robot_voice.listening import (
    Ears, microphone, MODELS, PIECE, RECOGNIZER, SAMPLE_RATE)
from personal_robot_voice.understanding import Conversation, Go, Stop
import pytest


def test_understands_real_sound():
    """Three synthetic voices: talk about dinner, an order, and "stop"."""
    pytest.importorskip('sherpa_onnx')
    if not (MODELS / RECOGNIZER).exists():
        pytest.skip('run download_models first')
    with wave.open(str(Path(__file__).parent / 'spoken.wav')) as file:
        assert file.getframerate() == SAMPLE_RATE
        sound = np.frombuffer(file.readframes(file.getnframes()), '<i2')
    sound = (sound / 32768).astype(np.float32)
    pieces = (sound[start:start + PIECE]
              for start in range(0, len(sound) - PIECE, PIECE))
    conversation = Conversation('로봇', ['부엌', '거실'])
    assert [conversation.hear(text, now=0.0)
            for text in Ears().sentences(pieces)] \
        == [None, Go(('부엌',)), Stop(called=False)]


def test_missing_models_are_explained(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'sherpa_onnx', SimpleNamespace())
    with pytest.raises(FileNotFoundError, match='download_models'):
        Ears(tmp_path)


@pytest.mark.parametrize('loudness, warned', [(0.0, True), (0.001, False)])
def test_blocked_microphone_is_reported(
        monkeypatch, capsys, loudness, warned):
    class InputStream:
        """Delivers five seconds of sound at once."""

        def __init__(self, blocksize, callback, **_):
            self.blocksize = blocksize
            self.callback = callback

        def __enter__(self):
            sound = np.full((self.blocksize, 1), loudness, np.float32)
            for _ in range(5 * SAMPLE_RATE // self.blocksize):
                self.callback(sound, self.blocksize, None, None)

        def __exit__(self, *_):
            pass

    monkeypatch.setitem(sys.modules, 'sounddevice',
                        SimpleNamespace(InputStream=InputStream))
    monkeypatch.setattr(listening, 'LOST', 0.1)
    sound = microphone()
    for _ in range(5 * SAMPLE_RATE // PIECE):
        assert len(next(sound)) == PIECE
    assert ('마이크' in capsys.readouterr().out) == warned
    with pytest.raises(OSError, match='gone'):
        next(sound)
