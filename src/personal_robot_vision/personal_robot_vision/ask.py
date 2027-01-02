"""Ask about the newest patrol photos, by typing."""

import argparse
from pathlib import Path
import sys
import time
from unicodedata import normalize

from personal_robot_vision.answers import answer
from personal_robot_vision.eyes import CannotSee, Eyes
from personal_robot_vision.photos import latest_photos


def main():
    """Read the question, print the answer."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('question', help='for example: 부엌에 불 켜져 있어')
    parser.add_argument('--photos', type=Path, default=Path.home() / 'patrols',
                        help='folder with the patrols (default: ~/patrols)')
    arguments = parser.parse_args()
    question = normalize('NFC', arguments.question).strip().rstrip('?')
    photos = latest_photos(arguments.photos)
    asked = [photo.place for photo in photos if photo.place in question]
    eyes = Eyes()
    try:
        print(answer(eyes, question, photos, time.time(), asked))
    except CannotSee as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit(1)
    finally:
        eyes.close()
