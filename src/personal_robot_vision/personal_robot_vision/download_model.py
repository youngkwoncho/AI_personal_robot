"""Download the vision model once. After that no internet is needed."""

import hashlib
import sys
import urllib.request

from personal_robot_vision.eyes import MODEL, MODELS, PROJECTOR

# This exact version was tested. The fingerprint (SHA-256) of every file is
# checked, so that nothing else gets installed.
SOURCE = ('https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF/'
          'resolve/main/')
FILES = {
    MODEL: 'a5563711a524defc06d67438a497ce4ba9a0fb126f28456a9f207e2ad104eb75',
    PROJECTOR:
        '1b9f4e92f0fbda14d7d7b58baed86039b8a980fe503d9d6a9393f25c0028f1fc',
}


def download(name, fingerprint, source=SOURCE, folder=MODELS):
    """Fetch one file. It only gets its name if it is the expected one."""
    part = folder / (name + '.part')
    digest = hashlib.sha256()
    with urllib.request.urlopen(source + name, timeout=60) as answer, \
            part.open('wb') as file:
        size = int(answer.headers.get('Content-Length', 0))
        done = 0
        while piece := answer.read(1 << 22):
            file.write(piece)
            digest.update(piece)
            done += len(piece)
            if size:
                print(f'\r{name}: {100 * done // size} %', end='', flush=True)
    print()
    if digest.hexdigest() != fingerprint:
        part.unlink()
        sys.exit(f'{name} is not the expected file. It was not installed.')
    part.rename(folder / name)


def main():
    """Download what is missing."""
    MODELS.mkdir(parents=True, exist_ok=True)
    for name, fingerprint in FILES.items():
        if not (MODELS / name).exists():
            download(name, fingerprint)
    print(f'The vision model is in {MODELS}')
