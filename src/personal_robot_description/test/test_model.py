from pathlib import Path
from xml.etree import ElementTree

import pytest
import xacro

MODEL = Path(__file__).parents[1] / 'urdf' / 'personal_robot.urdf.xacro'


def load(sim):
    document = xacro.process_file(str(MODEL), mappings={'sim': sim})
    return ElementTree.fromstring(document.toxml())


@pytest.mark.parametrize('sim', ['true', 'false'])
def test_every_part_is_attached_once(sim):
    robot = load(sim)
    links = {link.get('name') for link in robot.findall('link')}
    children = [joint.find('child').get('link')
                for joint in robot.findall('joint')]
    assert sorted(children) == sorted(links - {'base_footprint'})
    assert {'lidar_link', 'camera_optical_frame'} <= links


def test_simulated_parts_stay_out_of_the_real_robot():
    assert load('true').findall('gazebo')
    assert not load('false').findall('gazebo')
