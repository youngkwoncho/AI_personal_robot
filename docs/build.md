# 조립 안내

[주문 목록](hardware.md#주문-목록)의 부품이 도착했을 때 따라 할 순서입니다.

> 아직 실제 부품으로 확인하지 않았습니다. 프로그램은 가상 모터와 시뮬레이션으로 시험했습니다. 부품이 오면 한 단계씩 확인하면서 고칩니다.

## 연결

```mermaid
flowchart LR
    ups[UPS 모듈<br>18650 3개] -->|배터리 출력 9~12.6 V| switch[스위치] --> board[모터 보드]
    ups -->|USB-C 5 V| pi[라즈베리 파이]
    board -->|6핀| left[왼쪽 모터]
    board -->|6핀| right[오른쪽 모터]
    pi -->|USB| board
    pi -->|USB| lidar[라이다]
    pi -->|USB| cam[웹캠]
```

- 바퀴 중심 사이는 24 cm로 하고, 두 바퀴의 축이 판의 가운데를 지나게 합니다.
- 라이다는 판 위 한가운데에 놓고 주변을 가리지 않게 합니다.
- **스위치는 끈 채로 연결하고, 케이블의 +, −를 확인한 뒤 켭니다.**

## 1단계: Mac에서 바퀴 시험

라이다와 라즈베리 파이 없이 할 수 있습니다. 로봇을 상자 위에 올려 **바퀴를 띄워 두세요.**

1. [Arduino IDE](https://www.arduino.cc/en/software)를 설치합니다. 보드 매니저에서 Espressif의 **esp32** 버전 3을 설치합니다.
2. `firmware/motor_controller/config.h`의 `FULL_SPEED_COUNTS`를 모터에 맞게 고칩니다. 계산법은 파일 안에 있습니다.
3. `firmware/motor_controller` 폴더를 열고, 보드는 **ESP32 Dev Module**을 골라 업로드합니다.
4. 시리얼 모니터를 115200으로 엽니다. `S,시간,왼쪽,오른쪽,고장*..` 줄이 계속 나오면 정상입니다.
5. 손으로 바퀴를 앞으로 돌립니다. 그쪽 숫자가 **커져야** 합니다. 작아지면 `config.h`에서 그쪽의 `ENCODER_REVERSED`를 `true`로 바꿉니다.

시리얼 모니터를 닫고, README의 [설치](../README.md#다른-운영체제)를 마친 뒤 키보드로 돌려 봅니다. `src/personal_robot_base/config/base.yaml`의 `counts_per_turn`도 모터에 맞게 고치세요.

연결된 포트를 찾습니다.

```bash
ls /dev/cu.usb*
```

찾은 이름을 넣어 드라이버를 켭니다.

```bash
ros2 run personal_robot_base base_node --ros-args --params-file src/personal_robot_base/config/base.yaml -p port:=/dev/cu.usbserial-0001
```

다른 터미널에서 조종합니다. 안전 노드를 거치지 않으므로 바퀴를 띄운 상태에서만 쓰세요.

```bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args -p stamped:=true
```

- `i`를 누르면 두 바퀴가 앞으로 돌아야 합니다. 거꾸로 돌면 그쪽의 `MOTOR_REVERSED`를 바꿉니다.
- 키에서 손을 떼면 0.5초 안에 멈춰야 합니다.
- 달리는 중에 USB 케이블을 뽑아도 0.5초 안에 멈춰야 합니다. **멈추지 않으면 바닥에 내려놓지 마세요.**

## 2단계: 라즈베리 파이 준비

Raspberry Pi Imager로 **Ubuntu Server 24.04 LTS (64비트)**를 microSD에 씁니다. 설정에서 이름은 `robot`으로 하고 Wi-Fi와 SSH를 켭니다.

Mac에서 접속합니다. 처음에는 공유기 화면에서 찾은 주소가 필요할 수 있습니다.

```bash
ssh robot.local
```

파이에서 [ROS 2 Jazzy](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html)의 `ros-jazzy-ros-base`를 설치한 뒤 아래를 차례로 실행합니다.

메모리가 적어서 빌드하려면 스왑이 필요합니다.

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

```bash
sudo apt install avahi-daemon git python3-colcon-common-extensions python3-rosdep && sudo usermod -aG dialout $USER
```

```bash
git clone https://github.com/youngkwoncho/AI_personal_robot.git && cd AI_personal_robot
```

배포판에 들어 있는 라이다 드라이버는 C1이 나오기 전 버전이라, 시험해 본 버전을 직접 받습니다.

```bash
git clone https://github.com/Slamtec/rplidar_ros.git src/rplidar_ros && git -C src/rplidar_ros checkout 6eb354430a118ef8842b794676e085bf6e721dd3
```

```bash
sudo rosdep init; rosdep update; source /opt/ros/jazzy/setup.bash; rosdep install -y --ignore-src --from-paths src/personal_robot_base src/personal_robot_control src/personal_robot_description src/rplidar_ros
```

```bash
MAKEFLAGS=-j1 colcon build --executor sequential --packages-up-to personal_robot_base
```

마지막으로 다시 로그인해야 USB 장치를 쓸 수 있습니다.

## 3단계: 로봇 켜기

파이에서 어느 장치가 어느 포트인지 찾습니다. 하나씩 뽑아 보면 구별할 수 있습니다.

```bash
ls -l /dev/serial/by-path/
```

찾은 이름을 넣어 실행합니다.

```bash
source install/setup.bash && ros2 launch personal_robot_base robot.launch.py base_port:=/dev/ttyUSB0 lidar_port:=/dev/ttyUSB1
```

Mac에서는 자율 주행을 켭니다. `caffeinate`는 실행하는 동안 Mac이 잠들지 않게 합니다.

```bash
source install/setup.bash && caffeinate -i ros2 launch personal_robot_navigation brain.launch.py robot:=robot.local slam:=true rviz:=true
```

Mac의 다른 터미널에서 키보드 조종, 지도 저장, 순찰을 하려면 먼저 이것을 실행합니다.

```bash
export RMW_IMPLEMENTATION=rmw_zenoh_cpp
```

## 4단계: 실제 크기에 맞추기

바닥에 내려놓기 전에, 로봇 앞에 상자를 놓고 RViz에서 점이 **앞쪽**에 보이는지 확인합니다. 다른 쪽에 보이면 라이다를 돌려 답니다. 방향이 틀리면 안전 노드가 엉뚱한 쪽을 봅니다.

1. 키보드로 똑바로 2 m쯤 보내고 줄자로 잽니다. `/odom`의 거리와 다르면 `wheel_radius`에 `실제 거리 ÷ odom 거리`를 곱합니다.
2. `/odom`이 두 바퀴(720도)를 돌았다고 할 때까지 제자리에서 돌립니다. 실제로 덜 돌았으면 `wheel_separation`을 늘리고, 더 돌았으면 줄입니다. `odom 각도 ÷ 실제 각도`를 곱하면 됩니다.

두 값은 `src/personal_robot_base/config/base.yaml`과 `src/personal_robot_description/urdf/personal_robot.urdf.xacro`에 똑같이 적습니다. 다르면 테스트가 알려 줍니다.

## 5단계: 순찰

1. 웹캠을 연결하고, 파이에서 실행하는 `robot.launch.py`에 `camera:=true`를 붙입니다.
2. Mac에서 [새 지도](../README.md#새-지도-만들기)를 만들어 저장합니다. 그다음부터는 `slam:=true` 대신 `map:=$PWD/my_home.yaml`로 켭니다.
3. 로봇은 **지도를 만들기 시작한 자리**에서 켜야 합니다. 바닥에 테이프로 자리와 방향을 표시해 두세요. 순찰이 끝나면 이 자리로 돌아옵니다.
4. [순찰](../README.md#순찰)할 곳을 저장하고 실행합니다.
5. 같은 파일로 [말로 시키기](../README.md#말로-시키기)를 실행합니다. 마이크는 Mac에 있으므로 Mac 가까이에서 말하세요.

## 문제가 생기면

| 증상 | 확인할 것 |
|---|---|
| `Nothing readable from ...` | 모터 보드와 라이다의 포트가 서로 바뀌지 않았는지 |
| `Motors stopped: left wheel did not turn` | 바퀴가 걸렸는지, 엔코더 선과 방향, 모터 전원 스위치 |
| `Safety: no recent lidar data` | 라이다 포트, 전원 |
| Mac에서 로봇이 안 보임 | 같은 Wi-Fi인지, 두 기기의 시계가 맞는지 |
| Wi-Fi가 끊긴 뒤 가만히 있음 | 정상입니다. 목적지를 다시 보내세요. 순찰 중이라면 스스로 다시 출발합니다. |
| 말을 해도 반응이 없음 | 시스템 설정 > 개인정보 보호 및 보안 > 마이크에서 터미널이 켜져 있는지. `--show-all`로 들린 말 확인 |
| `The camera sent no picture` | `camera:=true`를 붙였는지, 파이에 `/dev/video0`이 있는지 |
