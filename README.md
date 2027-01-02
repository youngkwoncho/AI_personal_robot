# AI_personal_robot

집 안을 돌아다니는 바퀴형 개인 로봇입니다. ROS 2 Jazzy와 Python으로 만들고, 부품을 사기 전에 시뮬레이션에서 먼저 개발합니다.

지금은 시뮬레이션 속 집에서 로봇이 스스로 지도를 만들고, 지도에서 고른 곳까지 찾아가고, 정해 둔 곳을 돌며 사진을 찍습니다. "로봇아, 소파로 가"처럼 말로 시키고, "부엌에 불 켜져 있어?"처럼 찍어 온 사진에 대해 물을 수도 있습니다. 키보드로 직접 조종할 수도 있습니다. 어느 쪽이든 장애물이 가까워지면 로봇이 속도를 줄이고 멈춥니다. 전체 계획은 [설계 문서](docs/design.md)에 있습니다.

실제 로봇을 만들려면 [하드웨어 계획](docs/hardware.md)에서 부품과 비용을, [조립 안내](docs/build.md)에서 조립과 실행 방법을 보세요.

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

[말로 시키기](#말로-시키기)에는 두 가지가 더 필요합니다.

```bash
sudo apt install libportaudio2
pip install --break-system-packages sounddevice sherpa-onnx==2.0.4
```

[사진에 대해 묻기](#사진에-대해-묻기)에는 `llama-server`가 필요합니다. [llama.cpp b9923](https://github.com/ggml-org/llama.cpp/releases/tag/b9923)에서 `ubuntu-x64` 파일을 받아 풀고, 그 폴더를 `PATH`에 넣으세요.

### 다른 운영체제

[micromamba](https://mamba.readthedocs.io/en/latest/installation/micromamba-installation.html)를 설치한 뒤 저장소 폴더에서 실행합니다.

```bash
micromamba create -f environment.yml
micromamba activate personal_robot
```

환경을 예전에 만들었다면 `create` 대신 `micromamba install -n personal_robot -f environment.yml`로 새로 필요한 것만 추가합니다.

macOS에서는 Gazebo의 서버와 창을 따로 띄워야 합니다. 아래 실행 명령에 `headless:=true`를 붙이고, 다른 터미널에서 `gz sim -g`를 실행하세요.

## 실행

### 시뮬레이션과 키보드 조종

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

### 자율 주행

시뮬레이션을 켜 둔 채 다른 터미널에서 실행합니다.

```bash
source install/setup.bash
ros2 launch personal_robot_navigation navigation.launch.py rviz:=true
```

RViz 위쪽의 **2D Goal Pose**를 누르고 지도에서 갈 곳을 클릭한 채 끌면, 로봇이 그 방향을 보고 서도록 찾아갑니다. 지도에 없는 물건은 라이다로 보고 피해 갑니다.

이때 쓰는 지도는 미리 만들어 둔 시뮬레이션 집의 지도입니다. 로봇은 지도를 만들기 시작한 자리에서 출발한다고 가정합니다. 다른 곳에서 켰다면 **2D Pose Estimate**로 현재 위치를 알려 주세요.

### 새 지도 만들기

`slam:=true`를 붙이면 저장된 지도 없이 출발해 돌아다니며 지도를 만듭니다.

```bash
ros2 launch personal_robot_navigation navigation.launch.py slam:=true rviz:=true
```

**2D Goal Pose**나 키보드 조종으로 집 전체를 돌게 하세요. 아직 지도에 없는 곳은 목적지로 고를 수 없으니, 문 앞까지 먼저 보내 다음 방을 보게 한 뒤 들어갑니다. 다 돌았으면 끄기 전에 저장합니다.

```bash
ros2 run nav2_map_server map_saver_cli -f my_home --ros-args -p save_map_timeout:=10.0
```

저장한 지도는 `map:=$PWD/my_home.yaml`을 붙여 사용합니다.

### 순찰

자율 주행을 켜 둔 채 다른 터미널에서 실행합니다. 로봇이 정해 둔 곳을 차례로 돌며 사진을 찍고 출발한 자리로 돌아옵니다.

```bash
source install/setup.bash
ros2 run personal_robot_patrol patrol src/personal_robot_patrol/routes/home.yaml
```

사진과 결과표(`report.md`)는 이 컴퓨터의 `~/patrols` 폴더에 저장됩니다. 다른 곳에 두려면 `--output 폴더`를 붙입니다.

- 갈 수 없는 곳은 건너뜁니다. 길이 막혔는지 확인하느라 1분쯤 걸립니다.
- 로봇과 연결이 끊기면 기다렸다가, 다시 연결되면 이어서 돕니다.
- `Ctrl+C`를 누르거나 RViz에서 다른 목적지를 보내면 순찰을 끝냅니다.

순찰할 곳은 로봇을 그 자리로 보낸 뒤 이름을 붙여 저장합니다. 로봇이 보고 있는 방향도 함께 저장되고, 사진은 그 방향으로 찍힙니다. 파일이 없으면 새로 만듭니다.

```bash
ros2 run personal_robot_patrol save_place 부엌 my_route.yaml
```

### 말로 시키기

말은 이 컴퓨터 안에서만 글로 바꿉니다. 소리는 저장하지도, 인터넷으로 보내지도 않습니다. 처음 한 번만 음성 인식 모델(약 160 MB)을 내려받습니다.

```bash
ros2 run personal_robot_voice download_models
```

자율 주행을 켜 둔 채 다른 터미널에서 실행합니다. 갈 수 있는 곳은 순찰 파일에 저장된 장소입니다.

```bash
source install/setup.bash
ros2 run personal_robot_voice talk src/personal_robot_patrol/routes/home.yaml
```

Mac이 터미널의 마이크 사용을 물으면 허용하세요. 대답은 Mac의 목소리로 하고, 다른 컴퓨터에서는 글로만 나옵니다.

| 말 | 로봇이 하는 일 |
|---|---|
| "로봇아, 소파로 가" | 소파로 이동 |
| "로봇아, 소파 들렀다가 식탁 보고 와" | 말한 순서대로 이동 |
| "로봇아, 순찰해 줘" | 모든 장소를 돌며 사진을 찍고 돌아옴 |
| "로봇아, 제자리로 돌아와" | 출발한 자리로 이동 |
| "로봇아, 지금 어디야?" | 가장 가까운 장소를 대답 |
| "로봇아, 뭐 할 수 있어?" | 아는 장소를 대답 |
| "멈춰!" | 바로 정지. 이름을 부르지 않아도 됨 |
| "로봇아" | 멈춰서 8초 동안 다음 말을 기다림 |

- **"멈춰"는 비상 정지가 아닙니다.** 말이 끝나고 1초쯤 뒤에 멈추고, 시끄러우면 못 들을 수 있습니다. 급하면 로봇의 전원 스위치를 끄세요.
- 이름은 `--name 초코`처럼 바꿉니다. 두 글자 이상의 한글이어야 합니다.
- 마이크 없이 시험하려면 `--type`을 붙이고 글로 입력합니다.
- 잘 못 알아들으면 `--show-all`을 붙여 로봇이 어떻게 들었는지 확인합니다.
- `Ctrl+C`를 누르면 로봇을 세우고 끝냅니다.

### 사진에 대해 묻기

순찰하며 찍은 사진을 보고 질문에 답합니다. 사진도 질문도 이 컴퓨터 밖으로 나가지 않습니다. 처음 한 번만 모델(약 3.4 GB)을 내려받습니다.

```bash
ros2 run personal_robot_vision download_model
```

그다음부터는 [말로 시키기](#말로-시키기)에서 바로 물어볼 수 있습니다.

| 말 | 로봇이 하는 일 |
|---|---|
| "로봇아, 옆방에 불 켜져 있어?" | 옆방에서 찍은 최신 사진을 보고 대답 |
| "로봇아, 빨간 컵 어디 있어?" | 모든 장소의 최신 사진에서 찾아 장소를 대답 |
| "로봇아, 식탁에 뭐가 있어?" | 식탁에서 찍은 최신 사진에서 가장 뚜렷한 것 세 가지를 대답 |

글로 물어볼 수도 있습니다. 이때는 로봇이 켜져 있지 않아도 됩니다. 로봇을 만들기 전이라면 휴대폰 사진으로 해 볼 수 있습니다. 집 폴더에 `patrols/test` 폴더를 만들고 사진을 `1_부엌.jpg`, `2_옆방.jpg`처럼 번호와 장소로 이름 붙여 넣으세요. JPG나 PNG여야 합니다(아이폰의 HEIC 사진은 미리보기에서 JPG로 내보내세요).

```bash
ros2 run personal_robot_vision ask "옆방에 불 켜져 있어?"
```

- **지금 모습이 아니라 마지막 순찰 때의 모습입니다.** 그래서 "10분 전 옆방 사진이에요"처럼 언제 찍었는지 함께 말합니다.
- **틀릴 수 있습니다.** 작거나 멀리 있는 물건은 놓칠 수 있고, "뭐가 있어?"에는 틀린 물건을 섞어 말할 때가 있습니다([시험 결과](docs/design.md#사진-이해)). 가스, 문단속, 다리미처럼 중요한 것은 직접 확인하세요.
- 모델은 첫 질문을 받을 때 켜지고 메모리를 약 4 GB 씁니다. 메모리가 8 GB인 Mac에서는 다른 프로그램을 닫는 것이 좋습니다.

## 테스트

```bash
colcon test
colcon test-result --verbose
```

`personal_robot_sim`, `personal_robot_navigation`, `personal_robot_patrol` 테스트는 화면 없이 시뮬레이션을 켜고 로봇을 실제로 움직입니다. 벽 앞에서 멈추는지, 지도에 없는 상자를 피해 다른 방까지 가는지 확인합니다. `personal_robot_base` 테스트는 모터 보드의 제어 코드를 가상 모터에 연결해 확인합니다. `personal_robot_voice` 테스트는 음성 인식 모델을 내려받은 컴퓨터에서만 녹음된 말(합성 음성)을 듣습니다. `personal_robot_vision` 테스트는 모델 대신 가짜 프로그램을 씁니다. 전체 테스트는 3분쯤 걸립니다.

## 구조

| 폴더 | 역할 | 실제 로봇에서 |
|---|---|---|
| `src/personal_robot_description` | 로봇의 크기와 센서 위치 | 치수를 실측값으로 수정 |
| `src/personal_robot_control` | 충돌을 막는 안전 노드 | 그대로 사용 |
| `src/personal_robot_navigation` | 지도 작성과 자율 주행 설정 | Mac에서 `brain.launch.py`로 실행 |
| `src/personal_robot_patrol` | 순찰과 사진 | Mac에서 그대로 사용 |
| `src/personal_robot_voice` | 말 알아듣기와 대답 | Mac에서 그대로 사용 |
| `src/personal_robot_vision` | 순찰 사진을 보고 질문에 답하기 | Mac에서 그대로 사용 |
| `src/personal_robot_sim` | Gazebo 월드와 가상 센서 | 쓰지 않음 |
| `src/personal_robot_base` | 모터 드라이버와 로봇용 실행 파일 | 로봇에서 `robot.launch.py`로 실행 |
| `firmware/motor_controller` | 모터 보드(ESP32) 프로그램 | 보드에 업로드 |
