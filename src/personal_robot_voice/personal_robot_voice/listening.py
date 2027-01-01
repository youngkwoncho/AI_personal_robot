"""
Turns sound into sentences, without sending anything to the internet.

Sound is only kept in memory until it is written down, and never saved.
"""

from pathlib import Path
import queue

import numpy as np

MODELS = Path.home() / '.cache' / 'personal_robot' / 'speech'
VOICE_DETECTOR = 'silero_vad.onnx'
RECOGNIZER = 'sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17'

SAMPLE_RATE = 16000
PIECE = 512          # samples the voice detector looks at together
SPEECH = 0.3         # how sure it has to be that somebody speaks, 0 to 1
PAUSE = 0.4          # s of silence that end a sentence
LONGEST = 10.0       # s; longer speech is cut into pieces
PADDING = 0.2        # s of silence around a sentence, for the recognizer
DEAD = 3.0           # s without any sound at all: the microphone is blocked
LOST = 5.0           # s without data: the microphone is gone


class Ears:
    """Finds speech in a stream of sound and writes it down."""

    def __init__(self, folder=MODELS):
        # Imported here, so that typing commands works without it.
        import sherpa_onnx

        folder = Path(folder)
        for name in (VOICE_DETECTOR, RECOGNIZER):
            if not (folder / name).exists():
                raise FileNotFoundError(
                    'The speech models are missing. Get them with: '
                    'ros2 run personal_robot_voice download_models')
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(folder / VOICE_DETECTOR)
        config.silero_vad.threshold = SPEECH
        config.silero_vad.min_silence_duration = PAUSE
        config.silero_vad.max_speech_duration = LONGEST
        config.silero_vad.window_size = PIECE
        config.sample_rate = SAMPLE_RATE
        self.detector = sherpa_onnx.VoiceActivityDetector(
            config, buffer_size_in_seconds=30)
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(folder / RECOGNIZER / 'model.int8.onnx'),
            tokens=str(folder / RECOGNIZER / 'tokens.txt'),
            language='ko', num_threads=2)

    def sentences(self, sound):
        """Yield each sentence in a stream of sound pieces."""
        for piece in sound:
            self.detector.accept_waveform(piece)
            while not self.detector.empty():
                speech = np.array(self.detector.front.samples, np.float32)
                self.detector.pop()
                text = self.write_down(speech)
                if text:
                    yield text

    def write_down(self, speech):
        """Return the words in one piece of speech."""
        silence = np.zeros(int(PADDING * SAMPLE_RATE), np.float32)
        stream = self.recognizer.create_stream()
        stream.accept_waveform(
            SAMPLE_RATE, np.concatenate((silence, speech, silence)))
        self.recognizer.decode_stream(stream)
        return stream.result.text.strip()


def microphone():
    """Yield the sound of the microphone, piece by piece, forever."""
    import sounddevice

    pieces = queue.Queue()
    with sounddevice.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype='float32',
            blocksize=PIECE,
            callback=lambda data, *_: pieces.put(data[:, 0].copy())):
        silent = 0
        while True:
            try:
                piece = pieces.get(timeout=LOST)
            except queue.Empty:
                raise OSError('The microphone is gone') from None
            # A Mac does not report a missing permission. It sends zeros.
            if silent is not None:
                silent = None if piece.any() else silent + len(piece)
                if silent and silent > DEAD * SAMPLE_RATE:
                    print('마이크에서 아무 소리도 안 들어옵니다. 시스템 설정 > '
                          '개인정보 보호 및 보안 > 마이크에서 터미널을 켜세요.',
                          flush=True)
                    silent = None
            yield piece
