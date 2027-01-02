"""Finds the newest patrol photo of every place."""

from dataclasses import dataclass
from pathlib import Path
import re
from unicodedata import normalize


@dataclass(frozen=True)
class Photo:
    """What one place looked like at one moment."""

    place: str
    file: Path
    time: float  # s since 1970

    def __str__(self):
        return self.place


def latest_photos(folder, places=None):
    """
    Return the newest photo of each place, in the order of the places.

    The patrol saves them as <folder>/<date>/<number>_<place>.jpg. Without
    places, all places that were ever photographed are returned.
    """
    newest = {}
    for file in sorted(Path(folder).glob('*/[0-9]*_*.*')):
        if file.suffix.lower() not in ('.jpg', '.jpeg', '.png'):
            continue
        # A Mac may take Korean letters apart in the names of files.
        place = normalize('NFC', file.stem).split('_', 1)[1]
        photo = Photo(place, file, file.stat().st_mtime)
        if place not in newest or photo.time >= newest[place].time:
            newest[place] = photo
    if places is None:
        return list(newest.values())
    return [Photo(place, newest[name].file, newest[name].time)
            for place in places
            if (name := re.sub(r'[^\w-]+', '_', place)) in newest]


def age(seconds):
    """Say how long ago something was."""
    minutes = seconds / 60
    if minutes < 2:
        return '방금 전'
    if minutes < 60:
        return f'{minutes:.0f}분 전'
    if minutes < 24 * 60:
        return f'{minutes / 60:.0f}시간 전'
    return f'{minutes / 60 / 24:.0f}일 전'
