from ament_index_python.packages import get_package_share_path
import pytest
import xacro
import yaml


def joint_origins():
    model = xacro.process_file(str(
        get_package_share_path('personal_robot_description')
        / 'urdf' / 'personal_robot.urdf.xacro'))
    return {
        joint.getAttribute('name'): [
            float(value) for value in joint.getElementsByTagName('origin')[0]
            .getAttribute('xyz').split()]
        for joint in model.getElementsByTagName('joint')
        if joint.getElementsByTagName('origin')}


def test_wheel_sizes_match_the_robot_model():
    settings = yaml.safe_load(
        (get_package_share_path('personal_robot_base')
         / 'config' / 'base.yaml').read_text())['base']['ros__parameters']
    origins = joint_origins()
    separation = (origins['left_wheel_joint'][1]
                  - origins['right_wheel_joint'][1])
    assert settings['wheel_separation'] == pytest.approx(separation)
    assert settings['wheel_radius'] == pytest.approx(origins['base_joint'][2])
