"""Add the place where the robot stands now to a route file."""

import argparse
import math
import sys

from personal_robot_patrol.route import Place, save_place
import rclpy
from rclpy.duration import Duration
from rclpy.time import Time
from rclpy.utilities import remove_ros_args
from tf2_ros import Buffer, TransformException, TransformListener


def find_robot():
    """Return x, y and the heading in degrees of the robot on the map."""
    node = rclpy.create_node('save_place')
    buffer = Buffer()
    TransformListener(buffer, node, spin_thread=True)
    pose = buffer.lookup_transform(
        'map', 'base_footprint', Time(), Duration(seconds=10)).transform
    q = pose.rotation
    heading = math.degrees(2 * math.atan2(q.z, q.w))
    return (round(pose.translation.x, 2), round(pose.translation.y, 2),
            round(math.remainder(heading, 360)))


def main():
    """Read the arguments, find the robot and write the file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='what to call this place')
    parser.add_argument('route', help='route file; created if it is missing')
    arguments = parser.parse_args(remove_ros_args(sys.argv)[1:])

    rclpy.init()
    try:
        place = Place(arguments.name, *find_robot())
        places = save_place(arguments.route, place)
    except TransformException as error:
        sys.exit(f'The robot is not on the map. Is navigation on? {error}')
    except (OSError, ValueError) as error:
        sys.exit(str(error))
    finally:
        rclpy.try_shutdown()
    print(f'Saved {place}')
    print('Route:', ' > '.join(known.name for known in places))
