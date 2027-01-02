"""
Answers questions about photos with a vision-language model on this computer.

The model runs in llama-server, a separate program that only this computer can
reach. No photo and no question leaves the computer.
"""

import base64
import json
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

MODELS = Path.home() / '.cache' / 'personal_robot' / 'vision'
MODEL = 'Qwen3-VL-4B-Instruct-UD-Q4_K_XL.gguf'
PROJECTOR = 'mmproj-F16.gguf'

START_TIMEOUT = 120.0   # s, to load the model
ANSWER_TIMEOUT = 300.0  # s, for one photo on a slow computer
LONGEST = 80            # tokens in one answer

INSTRUCTIONS = (
    '너는 집 안을 돌아다니며 사진을 찍는 로봇이다. 사진에 실제로 보이는 것만 '
    '말한다. 확실하지 않거나 보이지 않으면 안 보인다고 말한다. '
    '한국어 존댓말로 한 문장만 답한다.')


class CannotSee(Exception):
    """The model is missing or does not work."""


class Eyes:
    """Starts the model when it is needed first, and keeps it running."""

    def __init__(self, folder=MODELS):
        self.folder = Path(folder)
        self.lock = threading.Lock()
        self.server = None
        self.closed = False
        self.address = None
        self.key = secrets.token_hex(16)

    def start(self):
        """Load the model, if that has not happened yet."""
        if self.closed:
            raise CannotSee('The program is ending.')
        if self.server and self.server.poll() is None:
            return
        program = shutil.which('llama-server')
        if program is None:
            raise CannotSee('The program llama-server is missing. See the '
                            'README for how to install it.')
        files = [self.folder / MODEL, self.folder / PROJECTOR]
        if not all(file.exists() for file in files):
            raise CannotSee('The vision model is missing. Get it with: '
                            'ros2 run personal_robot_vision download_model')
        with socket.socket() as free:
            free.bind(('127.0.0.1', 0))
            port = free.getsockname()[1]
        self.address = f'http://127.0.0.1:{port}'
        with (self.folder / 'server.log').open('w') as log:
            server = self.server = subprocess.Popen(
                # Driving and listening for "stop" go first.
                ['nice', '-n', '15', program,
                 '--model', files[0], '--mmproj', files[1],
                 '--host', '127.0.0.1', '--port', str(port),
                 '--api-key', self.key, '--offline', '--no-webui',
                 '--no-slots', '--parallel', '1', '--ctx-size', '2048',
                 # A photo of 640x480 needs 300. Larger ones from a phone are
                 # made smaller, because they must fit into the context.
                 '--image-max-tokens', '1024',
                 # MiB. Remembers photos, so more questions are answered faster.
                 '--cache-ram', '512'],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                # Ctrl+C is for this program, which then stops the server.
                start_new_session=True)
        end = time.monotonic() + START_TIMEOUT
        while time.monotonic() < end and server.poll() is None:
            try:
                with urllib.request.urlopen(f'{self.address}/health',
                                            timeout=1):
                    return
            except OSError:
                time.sleep(0.2)
        self.stop()
        raise CannotSee('The vision model did not start. See '
                        f'{self.folder / "server.log"}')

    def close(self):
        """End for good. Also ends an answer that is still being made."""
        self.closed = True
        self.stop()

    def stop(self):
        """Free the memory of the model."""
        server, self.server = self.server, None
        if server:
            server.terminate()
            try:
                server.wait(5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()

    def ask(self, file, request, longest=LONGEST):
        """Ask one thing about one photo."""
        kind = 'png' if Path(file).suffix.lower() == '.png' else 'jpeg'
        try:
            photo = base64.b64encode(Path(file).read_bytes()).decode()
        except OSError as error:
            raise CannotSee(f'Cannot read the photo: {error}') from error
        body = json.dumps({
            'messages': [
                {'role': 'system', 'content': INSTRUCTIONS},
                {'role': 'user', 'content': [
                    {'type': 'image_url', 'image_url': {
                        'url': f'data:image/{kind};base64,{photo}'}},
                    {'type': 'text', 'text': request}]}],
            'max_tokens': longest,
            'temperature': 0}).encode()
        with self.lock:
            self.start()
            try:
                with urllib.request.urlopen(urllib.request.Request(
                        f'{self.address}/v1/chat/completions', body,
                        {'Content-Type': 'application/json',
                         'Authorization': f'Bearer {self.key}'}),
                        timeout=ANSWER_TIMEOUT) as answer:
                    message = json.load(answer)['choices'][0]['message']
            except (OSError, ValueError, LookupError) as error:
                raise CannotSee(f'The vision model failed: {error}') from error
        return ' '.join(message['content'].split())
