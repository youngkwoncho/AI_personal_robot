"""Download the speech models once. After that no internet is needed."""

import hashlib
import sys
import tarfile
import tempfile
import urllib.request

from personal_robot_voice.listening import MODELS, RECOGNIZER, VOICE_DETECTOR

SOURCE = ('https://github.com/k2-fsa/sherpa-onnx/releases/download/'
          'asr-models/')
# The files that were tested, so that nothing else gets installed.
FILES = {
    VOICE_DETECTOR:
        '9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6',
    RECOGNIZER + '.tar.bz2':
        '7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e',
}


def download(name, folder):
    """Fetch one file and check that it is the expected one."""
    path = folder / name
    digest = hashlib.sha256()
    with urllib.request.urlopen(SOURCE + name, timeout=60) as answer, \
            path.open('wb') as file:
        size = int(answer.headers.get('Content-Length', 0))
        done = 0
        while piece := answer.read(1 << 20):
            file.write(piece)
            digest.update(piece)
            done += len(piece)
            if size:
                print(f'\r{name}: {100 * done // size} %', end='', flush=True)
    print()
    if digest.hexdigest() != FILES[name]:
        sys.exit(f'{name} is not the expected file. Nothing was installed.')
    return path


def main():
    """Download what is missing."""
    MODELS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=MODELS) as temporary:
        folder = type(MODELS)(temporary)
        for name in FILES:
            target = MODELS / name.removesuffix('.tar.bz2')
            if target.exists():
                continue
            path = download(name, folder)
            if path.suffix == '.bz2':
                with tarfile.open(path) as archive:
                    archive.extractall(folder, filter='data')
                path = folder / target.name
            path.rename(target)
    print(f'The speech models are in {MODELS}')
