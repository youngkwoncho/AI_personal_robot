"""
The places of a patrol, and the file they are stored in.

This module does not import ROS, so it can be tested on any computer.
"""

from dataclasses import asdict, dataclass
import math
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Place:
    """A spot on the map in metres, and where to look from there in degrees."""

    name: str
    x: float
    y: float
    heading: float = 0.0

    def __post_init__(self):
        """Reject places that the robot could never drive to."""
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError('a place needs a name')
        for field in ('x', 'y', 'heading'):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value):
                raise ValueError(
                    f'{field} of "{self.name}" must be a number, not {value}')


# The map starts here, and the robot expects to be here when it is switched on.
HOME = Place('출발 자리', 0.0, 0.0, 0.0)


def load_route(path):
    """Return the places in a route file. Raises ValueError if it is wrong."""
    try:
        content = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
        places = [Place(**place) for place in content['places']]
    except (yaml.YAMLError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f'{path} is not a route file: {error}') from error
    if not places:
        raise ValueError(f'{path} has no places')
    return places


def save_place(path, place):
    """Add a place to a route file, or move the place with the same name."""
    path = Path(path)
    places = load_route(path) if path.exists() else []
    names = [known.name for known in places]
    if place.name in names:
        places[names.index(place.name)] = place
    else:
        places.append(place)
    path.write_text(yaml.safe_dump(
        {'places': [asdict(known) for known in places]},
        allow_unicode=True, sort_keys=False), encoding='utf-8')
    return places
