# AI_personal_robot

집 안을 돌아다니는 바퀴형 개인 로봇입니다. ROS 2 Jazzy와 Python으로 만들고, 부품을 사기 전에 시뮬레이션에서 먼저 개발합니다.

지금은 시뮬레이션 속 집에서 로봇을 키보드로 조종할 수 있습니다. 장애물이 가까워지면 로봇이 스스로 속도를 줄이고 멈춥니다. 전체 계획과 추천 부품은 [설계 문서](docs/design.md)에 있습니다.

## 설치

### Ubuntu 24.04

[ROS 2 Jazzy를 설치](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html)한 뒤 저장소 폴더에서 실행합니다.

```bash
sudo apt install python3-colcon-common-extensions python3-rosdep
sudo rosdep init   # 처음 한 번만
rosdep update
source /opt/ros/jazzy/setup.bash
rosdep install --from-paths src --ignore-src -y
```

### 다른 운영체제

[micromamba](https://mamba.readthedocs.io/en/latest/installation/micromamba-installation.html)를 설치한 뒤 저장소 폴더에서 실행합니다.

```bash
micromamba create -f environment.yml
micromamba activate personal_robot
```

macOS에서는 Gazebo의 서버와 창을 따로 띄워야 합니다. 아래 실행 명령에 `headless:=true`를 붙이고, 다른 터미널에서 `gz sim -g`를 실행하세요.

## 실행

```bash
colcon build
source install/setup.bash
ros2 launch personal_robot_sim sim.launch.py
```

`rviz:=true`를 붙이면 라이다와 카메라가 보는 화면도 열립니다. `headless:=true`를 붙이면 창 없이 실행합니다.

다른 터미널에서 같은 환경을 켜고 조종합니다. `i`는 전진, `,`는 후진, `j`와 `l`은 회전입니다. 키를 누르고 있는 동안만 움직입니다.

```bash
source install/setup.bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args -p stamped:=true -r cmd_vel:=cmd_vel_request
```

## 테스트

```bash
colcon test
colcon test-result --verbose
```

`personal_robot_sim` 테스트는 화면 없이 시뮬레이션을 켜고, 로봇이 벽 앞에서 멈추는지 직접 확인합니다.

## 구조

| 폴더 | 역할 | 실제 로봇에서 |
|---|---|---|
| `src/personal_robot_description` | 로봇의 크기와 센서 위치 | 치수를 실측값으로 수정 |
| `src/personal_robot_control` | 충돌을 막는 안전 노드 | 그대로 사용 |
| `src/personal_robot_sim` | Gazebo 월드와 가상 센서 | 하드웨어 드라이버로 교체 |
