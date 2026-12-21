# DT Demo Overall 사양

기준일 2026-12-16 · 1차 데모 설계 기준

이 문서는 시연 범위, 상위 구성, 공통 운전 흐름과 통합 검증을 정의한다. 세부 동작은 아래 모듈 사양에서 확인한다.

## 시연 범위와 시스템 구성

PCB Loading → Gantry Path Execution → PCB Unloading 순서로 시연한다. 실제 재료 토출과 Underfill 품질 검증은 시연 범위 밖이다. X·Y·Z는 구동축이며 X2는 수동 가이드다. Loader는 실린더, 밸브 출력과 양단 센서로 구성한다.

| 구성 | 역할과 배치 |
|---|---|
| Demo Control System | Edge #1의 Orchestrator가 운전 정책을 관리하고 Motion Server가 기존 TCP API와 EtherCAT Master를 제공한다. |
| 실제 장치 | 공통 EtherCAT 버스에 연결된 실제 드라이브와 I/O. |
| Soft ESC | Edge #2에서 가상 EtherCAT Slave와 축·Loader 동작 모델을 실행한다. |
| Omniverse | Workstation에서 UDP/JSON으로 가상 장치 상태를 받아 추종한다(M1). 충돌 검출·해소를 DT Demo로 보고한다(M3). |
| 조작 장치 | 태블릿·PC의 웹 HMI와 Edge #1에 Bluetooth로 연결되는 DualSense Pendant. |

Motion Server 한 인스턴스가 실제·가상 Slave의 주기 통신을 유지한다. 각 Slave는 독립 ID를 가지며 모드에 따라 운전 지령 대상만 바뀐다. Sync에서 같은 논리 지령을 보내더라도 EtherCAT 주기와 실제·가상 상태는 각 장치에서 독립적으로 확인한다. 1차 데모의 갠트리 이동은 독립 PP로 구성한다. 실제 안전 기능은 장비의 안전 시스템이 담당한다. [시스템 구성·장치 사양](../../specifications/DT_Demo_System_Specification.md#2-시스템-구성과-책임)

## 모듈별 사양

| 모듈 | 책임 |
|---|---|
| [System Controller](modules/system-controller.md) | 명령 접수, 시스템 상태·모드, 조작권, Stop·Fault·복구 |
| [Device Manager](modules/device-manager.md) | 논리 장치 매핑, DT/Sync 라우팅, 실제·가상 피드백, Parameter Sync, PDO 조회·비교, State Alignment |
| [Manual Controller](modules/manual-controller.md) | Servo, Jog, PV, PP, Homing, Loader 수동 동작 |
| [Auto Controller](modules/auto-controller.md) | 선택한 Recipe 최대 20행 순차 실행·포인트별 두 Loader 제어·목록 반복·완료 횟수 |
| [Recipe Manager](modules/recipe-manager.md) | 티칭, 각 점의 Loader1·2 목표를 포함한 Recipe 편집·JSON 저장·검증·실행 Snapshot |
| [HMI Interface](modules/hmi-interface.md) | HTTP 명령 응답, 웹 HMI의 WebSocket 상태 |
| [Pendant Interface](modules/pendant-interface.md) | DualSense 입력 변환, LED·햅틱 |
| [Motion Server Interface](modules/motion-server-interface.md) | 기존 TCP API, Heartbeat, 응답·피드백·재연결 |
| [Omniverse Interface](modules/omniverse-interface.md) | Omniverse 가상 상태 발행(M1), 충돌 수신(M3) |

Sequencer는 Auto Controller의 하위 모듈이며 한 사이클을 수행한다. Parameter Sync와 PDO 조회·비교는 Device Manager가 실행한다. State Alignment는 System Controller가 승인하고, Device Manager가 실행과 완료 확인을 맡아 결과를 System Controller에 보고한다. 기능 요구사항은 [시스템 사양 §9](../../specifications/DT_Demo_System_Specification.md#9-parameter-pairing-및-state-alignment)을 따른다.

## 운전 모드와 데이터 흐름

| 구분 | 정책 |
|---|---|
| DT | 가상 장치가 운전 지령을 받는다. |
| Sync | 페어링된 실제·가상 장치가 같은 논리 지령을 받는다. |
| Manual | 연결된 HMI·Pendant 중 조작권을 가진 한 대의 일반 운전 지령을 접수한다. |
| Auto | 조작권을 가진 HMI 또는 Pendant가 실행 목록과 Repeat를 설정하고 Start를 요청한다. Auto Controller가 선택한 순서로 각 Recipe를 실행한다. Repeat OFF는 목록 한 번, ON은 목록 무한 반복이다. Start 접수 후 L2와 무관하게 Servo On을 요청한다. Stop 후 전체 정지 또는 Repeat OFF 정상 완료 시 전체 초기 복귀를 확인한 뒤 Servo Off를 요청한다. |

일반 경로는 HMI/Pendant → System Controller → 실행 모듈 → Device Manager → Motion Server Interface → Motion Server다. 실제·가상 피드백은 Device Manager가 각각 보관하고, HMI와 실행 모듈은 읽기 전용 상태 Snapshot을 사용한다. Omniverse에는 항상 가상 상태만 발행한다. 명시적으로 요청한 Pairing·Alignment는 개별 대상에 접근할 수 있다. DT의 State Alignment에서 실제 Loader 초기 복귀 중 공통 Stop을 접수하면 그 Loader도 정지 대상에 포함하고, 정렬 결과는 실패로 처리한다. [정지와 복구 기준](modules/system-controller.md#공통-stop)

같은 조작은 출처와 인자를 포함한 공통 명령으로 전달한다. 명령과 Recipe는 논리 장치 이름을 사용한다. System Controller가 명령을 접수하고 실행 모듈이 실행 결과를 판단한다. 웹 HMI는 같은 HTTP 요청의 접수·거절 응답과 WebSocket 상태를 사용한다.

### 다중 HMI·Pendant 조작권

모든 연결 장치는 조작권을 받을 수 있다. HMI는 브라우저의 최초 접속 순서대로 `HMI 1`, `HMI 2` 등으로 표시하고, 서버가 실행 중인 동안 같은 브라우저의 재연결에는 해당 번호를 재사용한다. `.env`에서 브라우저 하나에 `HMI 1`을 예약하면 나머지 번호는 `HMI 2`부터 부여한다. 예약된 브라우저도 연결된 동안에만 `.env`의 HMI 동시 연결 한도에 포함된다. Pendant는 최대 두 대를 연결하며 장치 ID에 `Pendant 1`, `Pendant 2`를 고정 배정한다. 모든 HMI는 같은 시스템 상태와 현재 조작권 보유자를 표시한다.

DT Demo가 시작되면 조작권 보유자는 없다. 각 HMI에서는 자신의 HMI 또는 연결된 Pendant를 선택해 조작권을 부여하거나 전환할 수 있다. System Controller는 Ready에서 정지를 확인하고, 필요한 경우 Servo Off를 요청한 뒤 피드백으로 Servo Off가 확인되면 선택한 장치에 조작권을 부여한다. 기존 조작자의 별도 반납은 필요 없다. Motion Server 제어권은 Orchestrator의 서버 연결에 유지된다.

Manual과 Auto를 전환해도 조작권 보유 장치는 유지된다. Running 중에는 조작권 변경을 허용하지 않는다. 운전 모드, 조작 대상·속도, Auto 실행 목록과 Repeat는 Orchestrator에서 하나로 관리한다. 조작권을 넘겨도 현재 설정을 이어서 사용한다.

DT/Sync 전환, Device Setup의 설정 적용·저장, Motion Server 계획 재시작은 현재 조작권을 가진 HMI에서만 접수한다. Manual/Auto 전환은 조작권을 가진 HMI 또는 [Pendant의 터치패드](modules/pendant-interface.md#pendant-5모드-순환)에서 요청한다. 시스템 상태 조회와 조작권 선택은 연결된 HMI에서 할 수 있다. Fault Reset, 초기화와 Motion Server 복구 재시작은 조작권과 관계없이 각각의 기존 접수 조건을 적용한다.

Auto 운전 중 조작권 보유 HMI 또는 Pendant의 연결이 끊기면 System Controller가 조작권을 해제하고 공통 Stop을 접수한다. 후속 지령과 Repeat를 취소하고 복귀 이동 없이 전체 정지를 확인한 뒤 Servo Off를 요청한다. 정지·Servo Off 확인에 실패하면 Fault로 처리한다. 조작권이 없는 장치의 단절은 운전에 영향을 주지 않는다. 재연결만으로 조작권이나 운전을 복원하지 않으며, HMI에서 조작권을 다시 지정하고 새 Start를 요청해야 한다.

연결된 HMI와 Pendant는 조작권과 관계없이 공통 Stop을 요청할 수 있다. 조작권이 없는 장치의 단절은 연결 상태에만 반영한다. 조작권을 가진 장치의 Jog/PV 입력이 끊기면 해당 동작을 정지시키고, 조작권을 자동으로 넘기지 않는다. HMI에서 다시 선택한 뒤 새 조작 입력으로 운전을 재개한다. [System Controller](modules/system-controller.md#조작권-전환) · [HMI Interface](modules/hmi-interface.md#다중-hmi-연결) · [Pendant Interface](modules/pendant-interface.md#입력과-권한)

## 실행 구조와 구현 경계

Function Block 기반 Python 모듈의 Modular Monolith로 구성하며 단일 Orchestrator 프로세스·Container를 사용한다. 모듈 간 직접 호출, 비동기 이벤트 큐, 읽기 전용 상태 Snapshot을 사용한다. 상태마다 변경 책임을 가진 모듈을 하나 둔다. 장치 응답 대기나 블로킹 I/O와 별개로 제어 판단을 계속한다.

Python asyncio, FastAPI/WebSocket, UDP/JSON, YAML 설정, Docker는 기술 후보로 기록한다. Recipe는 건별 JSON 파일로 저장한다. 내부 ID, 데이터 구조, 모듈 내부 API와 코드 재사용은 합의된 운전 동작을 만족하도록 구현 과정에서 결정한다. 외부 연동 호환성, 운전 동작 또는 검증 범위에 영향이 있는 결정은 별도로 합의한다.

시스템 상태와 모드 변경은 System Controller가, 장치 피드백과 매핑은 Device Manager가, 자동 운전 진행과 반복 집계는 Auto Controller가, Recipe 편집과 저장본은 Recipe Manager가 각각 관리한다.

Orchestrator와 HMI는 DT-demo에서 함께 관리한다. Motion Server와 Soft ESC는 독립 저장소를 유지하고 통합 시험에 사용한 버전을 기록한다. [저장소 구성](repository-strategy.md)

## 단계별 범위와 검증 환경

- **M1**은 HMI·Pendant의 DT/Sync 수동 운전, Device Setup 조회, 실제·가상 축의 Parameter Sync·Parameter Save, 공통 Stop·Fault·복구와 Omniverse 동작 추종을 검증한다. Motion Server + Soft ESC의 가상 DT 제어부터 확인하고, Omniverse 수동 Follow와 실제·가상 혼합 시험을 이어서 검증한다.
- **HMI 프레임**은 Galaxy Tab S8 Ultra(2960×1848) 가로 화면을 기준으로 공통 상태·모드·탐색·하단 조작과 중앙 작업 화면을 배치한다. M1 작업 화면은 Manual·Device Setup·Diagnostics이며 M2에서 Auto·Recipe를 추가한다. [HMI 화면 사양](modules/hmi-interface.md#화면과-조작)
- **M2**는 티칭·Recipe, Auto·Repeat, State Alignment를 통합하고 PDO 조회·비교와 Auto에서 M1의 Omniverse Follow를 검증한다.
- **M3**에서는 ovFMI를 통한 기존 CMMT-AS FMU의 Omniverse 실행, Soft ESC 양방향 중계와 Time Gear를 단일 축 PP부터 검증한다. Motion Server가 보고한 실제 장비 Fault는 Omniverse의 대응 DT 장치에 표시한다. Festo AX는 후속 범위다. DT의 충돌 감지 결과를 실축 제어 경로에 전달하고 실축의 상태 이상을 DT에 반영한다.

## 통합에서 확인할 사항

- 준비된 시험 환경의 접속 정보, DT/Sync 장치 매핑과 운전 대상, Motion Server·Soft ESC 버전을 확인한다.
- 실제·가상 축 Statusword B8과 Loader 끝단 유지 동작, 공통 Stop 2초 기본값을 시험에서 검증한다. Loader의 Stop 출력 동작은 밸브·공압 회로와 가상 모델 구성에 맞춰 확정한다.
- Omniverse 담당자와 M1 상태 UDP/JSON 전송 설정과 USD·채널 매핑을 확인한다. M3에서 충돌 JSON 형식과 검출·해소 발행 조건을 정한다. [Omniverse Interface](modules/omniverse-interface.md)

가상 DT에서는 X·Y·Z와 Loader의 수동 조작을 검증했다. Sync 전환·라우팅은 단위 시험과 가상 전용 구성의 전환 거절까지 확인했다. 시험 단계와 각 Milestone의 판정 기준은 [개발 계획](../../planning/orchestrator-implementation-plan.md)에 있다. 시스템 기능 기준과 결정 이력은 [시스템 사양서](../../specifications/DT_Demo_System_Specification.md)와 [합의 기록](../../agreements/DT_Demo_Working_Agreements.md)을 따른다.
