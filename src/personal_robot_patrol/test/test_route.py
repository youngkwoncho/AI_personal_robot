from personal_robot_patrol.route import load_route, Place, save_place
import pytest


def write(tmp_path, text):
    path = tmp_path / 'route.yaml'
    path.write_text(text, encoding='utf-8')
    return path


def test_saved_places_can_be_loaded_again(tmp_path):
    path = tmp_path / 'route.yaml'
    kitchen = Place('부엌', 1.25, -0.5, 90)
    save_place(path, kitchen)
    save_place(path, Place('현관', 3.0, 0.0, 180))
    assert load_route(path) == [kitchen, Place('현관', 3.0, 0.0, 180)]
    assert '부엌' in path.read_text(encoding='utf-8')


def test_saving_a_known_name_moves_the_place(tmp_path):
    path = tmp_path / 'route.yaml'
    save_place(path, Place('부엌', 1.0, 1.0))
    save_place(path, Place('현관', 3.0, 0.0))
    save_place(path, Place('부엌', 2.0, 2.0))
    assert load_route(path) == [Place('부엌', 2.0, 2.0), Place('현관', 3.0, 0.0)]


def test_heading_may_be_left_out(tmp_path):
    path = write(tmp_path, 'places: [{name: 부엌, x: 1, y: 2}]')
    assert load_route(path) == [Place('부엌', 1, 2, 0)]


@pytest.mark.parametrize('text', [
    '', 'places:', 'places: []', 'places: 3', 'hello', '- 1', 'places: [[',
    'places: [{name: 부엌, x: 1}]',
    'places: [{name: 부엌, x: 1, y: two}]',
    'places: [{name: 부엌, x: 1, y: .nan}]',
    'places: [{name: 부엌, x: 1, y: true}]',
    'places: [{name: "", x: 1, y: 2}]',
    'places: [{name: 부엌, x: 1, y: 2, heading: left}]',
    'places: [{name: 부엌, x: 1, y: 2, color: red}]',
])
def test_explains_which_file_is_wrong(tmp_path, text):
    path = write(tmp_path, text)
    with pytest.raises(ValueError, match='route.yaml'):
        load_route(path)


def test_a_broken_file_is_not_overwritten(tmp_path):
    path = write(tmp_path, 'places: [{name: 부엌, x: 1}]')
    with pytest.raises(ValueError):
        save_place(path, Place('현관', 3.0, 0.0))
    assert path.read_text(encoding='utf-8') == 'places: [{name: 부엌, x: 1}]'
