from ament_index_python.packages import get_package_share_path
import pytest
import xacro
import yaml


def test_safety_node_knows_the_real_size_of_the_robot():
    settings = yaml.safe_load(
        (get_package_share_path('personal_robot_control')
         / 'config' / 'safety.yaml').read_text())
    model = xacro.process_file(str(
        get_package_share_path('personal_robot_description')
        / 'urdf' / 'personal_robot.urdf.xacro'))
    chassis = next(link for link in model.getElementsByTagName('link')
                   if link.getAttribute('name') == 'base_link')
    shape = chassis.getElementsByTagName('collision')[0]
    radius = shape.getElementsByTagName('cylinder')[0].getAttribute('radius')
    assert settings['safety']['ros__parameters']['robot_radius'] \
        == pytest.approx(float(radius))
