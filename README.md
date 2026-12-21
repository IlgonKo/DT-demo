# DT-demo

Fieldbus 기반 Digital Twin 데모의 합의 내용, 시스템 사양 및 발표 자료를 관리한다.

## 문서

| 문서 | 용도 |
|---|---|
| [시스템 사양서 — Markdown](docs/specifications/DT_Demo_System_Specification.md) | 기능 요구사항, 실행 조건, 절차, 완료·실패 판정 및 인터페이스 |
| [시스템 사양서 — Word](docs/specifications/Festo_DT_Demo_System_Specification_v3.docx) | 편집 가능한 사양서, v3.0 |
| [시스템 사양서 — PDF](docs/specifications/Festo_DT_Demo_System_Specification_v3.pdf) | 공유·열람용 사양서, v3.0 |
| [합의 작업 문서](docs/agreements/DT_Demo_Working_Agreements.md) | 상세 합의·결정 기록 및 구현 시 확정 항목 |
| [Overview & Architecture — PowerPoint](docs/presentations/Festo_DT_Demo_Overview_Architecture_v5.pptx) | 10장. Detail Specification 제외 |
| [관계도](docs/diagrams) | 시스템·네트워크·상태 관계도의 Mermaid 원본과 PNG |
| [DT Demo Overall 사양 및 모듈별 사양](docs/design/orchestrator/architecture.md) | 데모 범위, 상위 구조, 공통 운전 흐름과 모듈별 문서 |
| [Orchestrator Implementation Plan](docs/planning/orchestrator-implementation-plan.md) | 12월 Milestone, 역할 분담 및 Acceptance Criteria 초안 |
| [TD 항목 목록](docs/TD/README.md) | 기술 부채의 요약, 상태 및 상세 기록 |
| [Repository 구성](docs/design/orchestrator/repository-strategy.md) | Repository 비교, 목표 구조 및 외부 버전 관리 방안 |

## 데모 범위

- 공정: PCB Loading → Gantry Path Execution → PCB Unloading. 실제 재료 토출은 제외한다.
- Demo Control System: Orchestrator + 기존 Motion Server.
- Soft ESC가 가상 장치 동작 모델과 I/O 응답을 계산한다.
- DT는 가상 장치, Sync는 실제·가상 장치에 같은 논리 지령을 전달한다.
- Omniverse는 모든 모드에서 가상 장치 상태를 추종한다. M1은 UDP/JSON 상태 송신과 수동 동작 추종을 검증하고, M2는 자동 운전 중 Follow를 검증한다. M3에서 충돌 감지·실축 전달과 실축 이상 상태의 DT 반영을 통합한다.
- Festo AX, Omniverse 내 장치 모델 통합, CSP·축간 보간·블렌딩은 1차 범위에서 제외한다.

## Windows PC의 Docker 시험

Windows에서 Linux 컨테이너를 사용하는 Docker와 Compose를 실행한다. `.env`의 `DT_MOTION_HOST`에 Motion Server의 LAN IP를 지정한다. 테스트 패킷을 받을 때는 `DT_OMNIVERSE_HOST`와 `DT_OMNIVERSE_PORT`에 UDP 수신기 주소를 지정한다. 별도 환경 파일은 `-EnvFile`로 지정할 수 있다.

```powershell
.\scripts\docker\windows\start.ps1 -Build
.\scripts\docker\windows\start.ps1 -EnvFile 'C:\path\to\windows-test.env'
.\scripts\docker\windows\stop.ps1 -EnvFile 'C:\path\to\windows-test.env'
.\scripts\docker\windows\rebuild.ps1 -EnvFile 'C:\path\to\windows-test.env'
```

Windows Docker에서는 `.env`의 `DT_HMI_BIND_HOST`가 HMI 포트를 공개할 주소를 지정한다. 현재 Rancher Desktop/WSL 구성에서 로컬 PC 접속에는 `127.0.0.1`, LAN 접속에는 `0.0.0.0`을 사용한다. 기본 포트는 `8001`이며 `DT_HMI_PORT`로 바꿀 수 있다. `start.ps1`에 `-Build`가 없으면 기존 `dt-demo:local` 이미지로 시작한다. `rebuild.ps1`은 이미지를 다시 빌드한 뒤 컨테이너를 재생성한다. `stop.ps1`은 해당 DT Demo 서비스만 정지한다.

Windows에 Bluetooth로 연결된 DualSense는 현재 Rancher Desktop/WSL의 Docker 컨테이너에서 HID 장치로 감지되지 않는다. Windows Docker 시험용 환경 파일에는 `DT_PENDANT=0`을 설정한다. 이 환경에서 HMI LAN 접속·조작, Motion Server TCP 및 Omniverse UDP를 검증한다. 실제 Pendant의 연결·재연결, 입력, LED·햅틱은 Ubuntu Edge #1에 Docker로 배포할 때 검증한다.

Dockerfile과 Compose 파일은 `docker/dt-demo/`에 둔다. 기본 Compose 프로젝트, 서비스, 컨테이너 이름은 모두 `dt-demo`다.

## Edge #1의 Docker 실행

Motion Server가 실행 중인 Linux 호스트에서 Docker와 Compose로 DT Demo를 실행한다. 시작 스크립트는 호스트의 `python3`로 Compose의 환경 설정을 읽는다. DT Demo는 호스트 네트워크를 사용한다. `.env`의 `DT_MOTION_HOST=127.0.0.1`은 같은 호스트에서 수신 중인 Motion Server를 가리킨다. HMI를 LAN 주소에 바인딩하려면 `DT_HMI_BIND_HOST`에 Edge #1의 LAN IP를 지정한다. 기본 HMI 포트는 `8000`이고 `DT_HMI_PORT`로 바꿀 수 있다.

프로젝트 루트에서 `.env`를 준비하고, `DT_DEVICE_CONFIG`에 적용할 매핑을 지정한다. Compose는 `.env`를 컨테이너 환경에 전달하고 `config/`를 읽기 전용으로 연결한다. 환경이나 매핑을 바꾼 후 시작 스크립트를 다시 실행하면 적용된다.

```bash
test -f .env || cp .env.example .env
bash scripts/docker/linux/start.sh --build
bash scripts/docker/linux/stop.sh
bash scripts/docker/linux/rebuild.sh
```

Edge #1의 LAN IP가 `192.168.5.91`이면 PC와 태블릿에서 `http://192.168.5.91:8000`으로 접속한다. `DT_OMNIVERSE_HOST`와 `DT_OMNIVERSE_PORT`에는 Omniverse 수신 주소를 지정한다. Edge #1에서 인터넷 연결이 제한되면 다른 Linux AMD64 실행 환경에서 `docker build -f docker/dt-demo/Dockerfile -t dt-demo:local .`과 `docker save -o dt-demo.tar dt-demo:local`을 실행한다. Edge #1에 이미지를 옮긴 뒤 `docker load -i dt-demo.tar`와 `bash scripts/docker/linux/start.sh`를 실행한다.

Docker 실행 명령은 UDP 송신에 쓰는 `sock_sendto`를 지원하는 표준 asyncio 이벤트 루프를 지정한다.

### DualSense 연결

DualSense를 Edge #1에 USB로 연결하거나 Edge #1의 Bluetooth에 페어링한다. 호스트에서 아래 명령으로 DualSense의 `hidraw` 장치를 확인한다.

```bash
for device in /dev/hidraw*; do
    [ -c "$device" ] || continue
    printf '%s\n' "$device"
    grep -E '^(HID_NAME|HID_UNIQ)=' "/sys/class/hidraw/${device##*/}/device/uevent"
done
```

`.env`에 `DT_PENDANT=1`을 설정한다. 두 대를 사용하면 `DT_PENDANT_1_ID`, `DT_PENDANT_2_ID`에 각 장치의 `HID_UNIQ`를 넣는다. 한 대만 사용하는 경우 ID를 생략할 수 있다. 호스트의 HID 드라이버가 로드된 상태에서 시작하며, 필요한 경우 `sudo modprobe hid`로 먼저 로드한다.

```bash
bash scripts/docker/linux/start.sh
bash scripts/docker/linux/rebuild.sh
docker compose --env-file .env -f docker/dt-demo/compose.yaml logs --tail 100 dt-demo
```

시작 스크립트는 `DT_PENDANT=1`일 때 호스트의 장치 목록을 읽기 전용으로 연결하고, `hidraw` 장치에 대한 읽기·쓰기 권한을 추가한다. 연결 순서나 `hidraw` 번호가 바뀌어도 실행 중에 재연결을 감지하고 기존 장치 ID의 Pendant 번호를 유지한다. HMI 상단에서 두 연결 상태를 확인한다.

Edge 재부팅 때도 현재 `hidraw` 주요 번호를 적용하려면 Docker를 실행하는 계정으로 부팅 서비스를 한 번 등록한다. 설치에는 `sudo` 권한이 필요하며 다음 부팅부터 실행한다.

```bash
bash scripts/docker/linux/install-boot-service.sh
systemctl is-enabled dt-demo-boot.service
journalctl -u dt-demo-boot.service -b
```

부팅 서비스는 Docker와 네트워크가 준비된 뒤 Linux 시작 스크립트를 실행한다. 스크립트가 호스트의 현재 `hidraw` 주요 번호를 읽고 Compose에 전달한다. Compose는 저장된 컨테이너 설정과 번호가 다르면 새 번호로 컨테이너를 재생성한다. 부팅 서비스가 활성화된 Edge에서 Docker의 재시작 정책은 `on-failure`이며, 수동 정지 기록은 다음 명시적 시작까지 유지한다.

## 가상 X·Y·Z 및 Loader 수동 운전

M1 수동 운전은 Device Manager의 논리 이름 X·Y·Z·Loader1·Loader2를 사용한다. DT는 가상 장치, Sync는 등록된 실제·가상 장치 쌍에 지령을 보낸다. 프로젝트 루트에서 Python 3.11 이상으로 실행한다. 처음 시작할 때 아래 명령으로 `.env`를 만든 뒤 `DT_MOTION_HOST`와 장치 설정을 실제 환경에 맞게 수정한다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

이후 아래 스크립트로 Windows에서 직접 시작한다. 시작과 종료 스크립트는 `.env`의 `DT_HMI_BIND_HOST`와 `DT_HMI_PORT`를 읽는다. 값이 없으면 `127.0.0.1:8000`을 사용한다. LAN 접속에는 Windows PC의 LAN IP나 `0.0.0.0`을 넣는다. 명령에서 지정한 `-BindHost`·`-Port`, PowerShell 환경 변수, `.env` 순으로 적용한다. 실행 중인 서버의 주소나 포트를 바꿀 때는 기존 설정으로 먼저 종료한다. Git에는 `.env.example`을 공유한다.

```powershell
.\scripts\windows\start.ps1
.\scripts\windows\start.ps1 -Restart
.\scripts\windows\stop.ps1
```

브라우저에서 설정한 주소와 포트를 연다. **Device Setup**에서 현재 적용된 매핑, 실장치와 가상 장치의 피드백·정지·Fault 및 Sync 전환 차단 사유를 조회한다. HMI의 최대 동시 연결 수는 `DT_HMI_MAX_CONNECTIONS`로 설정하며 기본값은 2다. 운전하려면 HMI에서 Motion Server 제어권을 요청하고, 상단 **조작권**에서 연결된 HMI 또는 Pendant 한 대를 선택한다. 선택 전에는 `조작권 없음`으로 표시한다.

특정 브라우저를 `HMI 1`로 고정하려면 해당 브라우저에서 **Diagnostics → HMI 1 등록용 ID**를 열고, 표시된 값을 `.env`의 `DT_HMI_PRIMARY_BROWSER_ID`에 설정한 후 DT Demo를 재시작한다. 다른 브라우저는 `HMI 2`부터 접속 순서대로 번호를 받는다. 예약한 브라우저는 실제로 연결된 동안에만 동시 연결 수에 포함된다.

구성 파일의 `axes`에는 X·Y·Z별 `virtual` 및 필요 시 `physical` Axis Index를 지정한다. `loaders`에는 실린더별 논리 ID와 각 측의 I/O ID·슬롯·채널을 등록한다. 테스트 구성에서는 `io0`의 DI 슬롯 1, DO 슬롯 2를 사용한다. Loader1은 채널 0·1, Loader2는 채널 2·3을 사용한다. Sync 전환은 Ready에서 전체 대상의 매핑, 유효한 피드백, 정지 상태를 확인한 뒤 허용한다.

HMI에서 여러 축에 목표 위치를 입력하고 선택 축 PP를 실행할 수 있다. Pendant를 사용할 프로세스는 DualSense가 연결된 호스트에서 `DT_PENDANT=1`을 설정해 실행한다. 다축 PV의 기본 매핑은 왼쪽 스틱 상하 X, 왼쪽 스틱 좌우 Y, 오른쪽 스틱 상하 Z다. 단축 Jog에서는 Ready에서 L2를 놓고 스틱을 중립에 두면 D-pad 위·아래로 X·Y·Z 축을 순환 선택할 수 있다. 선택한 축을 왼쪽 스틱 좌우로 조작한다. 스틱 매핑과 방향은 Pendant `config.json`의 `axes`, `invert`, `jog`에서 설정한다. SDL 인덱스는 `DT_PENDANT_STICK`(다축 X), `DT_PENDANT_Y`, `DT_PENDANT_Z`, `DT_PENDANT_TRIGGER`, `DT_PENDANT_HOME`, `DT_PENDANT_STOP`, `DT_PENDANT_FAULT_RESET`, `DT_PENDANT_MODE_TOGGLE`로 바꿀 수 있다. 스틱 중립과 L2 해제 상태에서 □는 Fault Reset이다. Ready에서 터치패드를 클릭하면 단축 Jog → 다축 PV → State Alignment → Parameter Sync 순으로 전환한다. [DualSense 기본 키맵](docs/design/orchestrator/modules/pendant-interface.md#dualsense-기본-키맵)

DualSense LED·진동은 Pendant `config.json`의 `lightbar`와 `haptics`에서 설정한다. 두 Pendant의 LED는 같은 시스템 상태를 표시한다. 축 이동 약진동, Loader 이동 중간 진동, 새 축 Fault 강진동은 조작권을 가진 Pendant에만 보낸다. Windows에서 출력 기능을 사용하면 SDL의 DualSense 출력 옵션을 기본으로 켠다. [LED·햅틱 사양](docs/design/orchestrator/modules/pendant-interface.md#led와-햅틱)

Jog/PV 유지 입력이 500 ms 동안 도착하지 않으면 해당 동작에 Stop을 요청한다. Motion Server Heartbeat challenge 수신 대기 기본값은 500 ms다. 이 값은 서버의 ACK 제한과 별개이며 `DT_MOTION_HEARTBEAT_TIMEOUT`(초)으로 설정한다. 일반 장치 명령의 응답 제한은 `DT_MOTION_COMMAND_TIMEOUT`(기본 2초)이다. 상태 발행 기본값은 100 ms, 갱신 중단 판단 배수는 5다. `DT_HMI_PERIOD_MS`, `DT_HMI_MISSED_FRAMES`, `DT_STOP_SECONDS`를 환경 변수로 조정할 수 있다. 공통 Stop은 현재 모드에 속하는 세 축과 구성된 Loader 전체에 적용한다.

PV 100% 기준 속도는 축당 10 mm/s이며 `DT_PV_SPEED_MM_S`로 설정한다. 속도 단계와 시작 배율은 Pendant `config.json`의 `speed_scales`, `speed_scale_default`에서 설정한다. 기본 시작 배율은 10%다. DT는 가상축으로 거리 기반 제한을 계산하고 구성 파일의 `pv_bounds_mm`으로 작업 범위를 좁힐 수 있다. Sync는 실제축의 위치·속도, S/W Limit과 프로파일 감속값으로 거리 기반 제한을 계산해 실제·가상 축에 동일한 속도를 보낸다. [가상 3축 검증 기록](docs/validation/2026-11-27-virtual-xyz-manual.md) · [가상 X 검증 기록](docs/validation/2026-11-27-virtual-x1-manual.md)

PV의 감속 목표 속도, 감속·정지 여유 거리와 반응 시간은 시작 시 환경 변수로 설정한다. PP, Homing, Loader, Servo On 및 State Alignment의 완료 제한도 `.env`에서 각각 설정할 수 있다. [PV 제한 설정](docs/design/orchestrator/modules/manual-controller.md#pendant-속도-제어) · [수동 동작 완료 제한](docs/design/orchestrator/modules/manual-controller.md#완료취소) · [State Alignment 사양](docs/design/orchestrator/modules/device-manager.md#state-alignment)

Soft ESC에서 Loader 모델과 구성 파일의 I/O 채널 연결을 확인한다. 기존 단일 Loader 구성은 `DT_DEVICE_CONFIG`를 비워 두고 `DT_X_AXIS`, `DT_Y_AXIS`, `DT_Z_AXIS`, `DT_LOADER_CONFIG`, `DT_PV_BOUNDS_MM` 환경 변수로 사용할 수 있다. 수동 화면에서 Loader1·Loader2 각각의 Unload/Load, 센서·밸브 출력과 정지 확인을 조작·조회한다. 단축 Jog와 다축 PV에서 DualSense의 D-pad 좌우로 Loader를 순환 선택하며 HMI의 **Pendant Loader**에 같은 선택이 표시된다. 스틱이 중립이면 L2를 누른 상태에서도 L1로 Unload, R1로 Load를 요청할 수 있다. ○(Circle)는 공통 Stop이다. 물리 SDL 입력은 `orchestrator/interfaces/pendant/device_profiles.json`, 동작 할당은 같은 폴더의 `config.json`을 사용한다. 필요하면 `DT_PENDANT_CONFIG`로 별도 동작 설정을 지정한다.

정상 이동 완료 후 선택된 밸브 출력은 다음 Loader 이동 지령 또는 공통 Stop까지 유지한다. 방향을 바꾸면 기존 출력을 먼저 해제한다. 5/2 메모리 밸브 모델은 Stop으로 출력을 해제해도 기존 방향을 유지한다. Orchestrator는 Stop 이후 새 피드백에서 두 밸브 출력이 모두 OFF일 때 Loader 정지를 확인한다. 양단 센서는 끝단 감지와 이동 완료 판정에 사용한다. [가상 Loader 검증 기록](docs/validation/2026-11-27-virtual-loader-manual.md)

HMI 하단의 **초기화**는 운전 지령을 취소하고 현재 모드에서 정지와 준비 상태를 확인한다. 초기화 준비 확인의 기본 제한은 5초이며 `DT_INIT_SECONDS`로 조정한다. Motion Server 통신 단절 후에는 DT/Sync 모드를 유지하므로 제어권 재획득, Fault 해제 또는 초기화, 필요한 Servo On을 거쳐 새 지령을 보낸다. [초기화·TCP 복구 검증](docs/validation/2026-11-30-m1-initialize-motion-reconnect.md)

HMI와 Pendant 사이에서 조작 소스를 변경할 때 현재 운전 모드의 모든 대상 축에서 Servo Off를 확인한 뒤 새 소스를 적용한다. [Soft ESC 재기동·Servo On·X Jog·조작 소스 전환 검증](docs/validation/2026-12-01-m1-soft-esc-servo-source-switch.md)

## M1 Omniverse 상태 송신과 수신 에뮬레이터

프로젝트 루트의 별도 PowerShell에서 UDP 수신 에뮬레이터를 먼저 연다. 수신기는 패킷 종류별 최신 값, 개수, 평균 수신 간격과 형식 오류 수를 표시한다. `Ctrl+C`로 종료하거나 `--duration 10`처럼 계측 시간을 초 단위로 지정할 수 있다.

```powershell
.\.venv\Scripts\python.exe -m tools.omniverse_udp_emulator --port 15050
```

DT Demo의 `.env`에서 아래 값을 지정하고 재시작한다. `DT_OMNIVERSE_HOST`와 `DT_OMNIVERSE_PORT`를 함께 설정하면 UDP 송신이 켜진다. `DT_OMNIVERSE_PERIOD_MS`의 기본값은 `50`이다. Omniverse가 준비되면 같은 설정에 실제 수신 IP와 포트를 사용한다.

실행 중에는 **Diagnostics → 서비스 관리**에서 Omniverse UDP 송신을 켜거나 끈다. 공통 프레임에는 DT Demo의 송신 상태가 표시된다. 패킷 도착 여부는 Omniverse 수신 화면이나 UDP 에뮬레이터에서 확인한다.

```dotenv
DT_OMNIVERSE_HOST=127.0.0.1
DT_OMNIVERSE_PORT=15050
```

이미 로컬 포트 8000을 사용 중이면 `--port 8001`을 붙여 별도 시험 인스턴스를 실행할 수 있다. 해당 HMI에서 Motion Server 제어권을 확보한 뒤 가상 축이나 Loader를 조작하고 에뮬레이터의 `sensor_msgs/msg/JointState`와 `loader_state` 값 변화를 확인한다. [Omniverse UDP 인터페이스](docs/design/orchestrator/modules/omniverse-interface.md)

## 기준 및 문서 관리

현재 시스템 사양은 v3.0이며 기준일은 2026-11-30이다. 시스템 사양서는 합의 내용을 구현 요구사항으로 재구성한다. [Markdown 사양](docs/specifications/DT_Demo_System_Specification.md) · [Word 사양 v3](docs/specifications/Festo_DT_Demo_System_Specification_v3.docx)

설계 논의 중에는 합의 기록과 Markdown 시스템 사양서를 갱신한다. 전체 변경이 확정되면 Word·PDF 배포본을 같은 내용으로 일괄 갱신한다. 구현 시 확정할 형번·수치·기구 조건은 사양서 15장의 TBD로 관리한다. PPT에는 Overview와 Architecture만 반영한다.

이 저장소의 최초 커밋에는 문서와 관계도만 포함한다. Motion Server 및 Soft ESC 구현 코드는 포함하지 않는다.
