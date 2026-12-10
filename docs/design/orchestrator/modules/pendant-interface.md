# Pendant Interface 사양

[Overall 사양](../architecture.md) · 기준일 2026-11-27

## 입력과 권한

Edge #1에 연결된 DualSense의 연결 상태와 버튼·스틱·Trigger 입력을 읽는다. 최대 두 대를 연결하며 장치 ID를 기준으로 `Pendant 1`, `Pendant 2`를 고정 배정한다. 연결 순서가 바뀌거나 다시 연결해도 같은 장치 ID에는 같은 번호를 사용한다. 물리 입력 정의와 기능 매핑을 분리하고, 중복 할당과 알 수 없는 입력을 검증한다. 물리 프로필은 `device_profiles.json`의 SDL 입력→논리 입력 매핑, 기능 설정은 `config.json`의 논리 입력→기능 매핑을 기준으로 한다. 버튼 배치는 설정한다. 축 방향, Deadzone, 속도 단계와 Trigger 임계값은 설정한다. 기존 Gamepad Control Panel의 구조는 구현 시 참고한다.

현재 Windows의 Bluetooth에 페어링한 DualSense는 Rancher Desktop/WSL Docker 컨테이너에 HID 장치로 전달되지 않는다. Windows Docker 시험에는 `DT_PENDANT=0`을 사용한다. 실제 DualSense의 장치 연결·재연결, 버튼·스틱·Trigger 입력, LED·햅틱은 Ubuntu Edge #1의 Docker 배포에서 검증한다. 연결 단절 시험에는 Jog/PV 정지와 새 입력을 통한 재개를 포함한다.

두 대를 쓰는 구성은 `.env`의 `DT_PENDANT_1_ID`, `DT_PENDANT_2_ID`에 각 장치 ID를 지정한다. 등록된 ID만 각 번호로 연결한다. ID 설정이 없는 기존 단일 Pendant 구성에서는 DualSense 한 대를 `Pendant 1`로 사용한다. Linux Docker에서는 `DT_PENDANT=1`일 때 실행 중 갱신되는 호스트 HID 목록을 사용한다. `hidraw` 경로가 바뀌어도 새 장치 경로에서 ID를 읽어 번호를 유지한다.

같은 기능의 HMI 조작과 같은 공통 명령을 생성하며 출처가 어느 Pendant인지 전달한다. System Controller가 접수와 권한을 판단한다. 수동 조작권은 HMI에서 전환한다. 두 Pendant 모두 조작권을 받을 수 있으며, 선택된 Pendant의 일반 수동 입력만 접수한다. 연결된 두 Pendant에서 각각 ○ 공통 Stop을 요청할 수 있다. DT/Sync·Manual/Auto 변경 및 Motion Server 제어권 획득·반납은 HMI에서 요청한다.

| 구분 | 기능 |
|---|---|
| 수동 | Trigger Servo On/Off, 선택 축 변경, 단축 Jog, 다축 PV, 속도 단계 변경, 선택 축 Homing, Loader 이동 |
| 공통 | Stop, Fault 해제, 초기화 |
| 티칭 | P1~P10 선택, 현재 위치 등록 |
| 모드 전환·설정 실행 | 4개 Pendant 모드 순환, State Alignment 실행, Parameter Sync의 축·방향 선택·비교·적용 |
| 자동 운전 | HMI에서 선택한 Auto 모드·저장 Recipe의 Auto Start |

일반 수동 조작에는 Manual 및 Pendant 선택이 필요하다. Auto Start는 HMI에 설정된 Auto 모드와 저장 Recipe를 사용한다. 공통 Stop·복구, 티칭, 설정 실행은 각 기능의 허용 조건을 적용한다. L2는 단축 Jog의 선택 축과 다축 PV의 X·Y·Z에 Servo On/Off를 요청한다. DT에서는 가상축, Sync에서는 실제·가상 축 쌍에 적용한다. Servo와 Jog/PV 실행은 [Manual Controller](manual-controller.md) 사양을 따른다.

DT Manual 기본 매핑에서 L1은 Loader Unload(초기 끝단), R1은 Load, ○(Circle)는 공통 Stop이다. 현재 모드의 조작 스틱이 중립이면 L2 입력과 관계없이 L1·R1을 새로 누를 때 한 번 실행되며 두 버튼을 동시에 누르면 Loader 지령을 발행하지 않는다. Pendant 연결 또는 소스 전환 후에는 중립 입력을 지나야 일반 조작을 받는다.

조작권을 가진 Pendant의 Jog/PV 입력이 끊기면 Orchestrator가 해당 동작을 정지시킨다. HMI에서 다시 지정한 뒤 L2 해제와 스틱 중립을 확인하고 새 입력으로 운전을 시작한다. 대기 Pendant가 끊기면 연결 상태만 갱신하고 기존 조작권과 동작을 유지한다. [조작권 전환 조건](system-controller.md#수동-조작권-전환)

다축 PV에서 L2를 유지한 채 스틱을 중립에 놓으면 Manual Controller에 중립 입력을 계속 전달한다. 중립 입력으로 0속도를 보내며, 정지 확인 전에 새 스틱 입력이 들어오면 같은 실행의 속도를 갱신한다. 중립을 유지해 정지가 확인되면 Ready로 돌아간다. [Manual Controller 속도 제어](manual-controller.md#pendant-속도-제어)

두 Pendant와 HMI는 Pendant 조작 모드, 단축 대상 축, Loader, 다축 PV 속도 단계, 축별 Jog Low/High 및 Parameter Sync 대상 축·복사 방향을 공유한다. 새 조작자는 전환 시점의 선택을 이어받는다.

## DualSense 기본 키맵

기본 다축 PV는 왼쪽 스틱 상하 X, 왼쪽 스틱 좌우 Y, 오른쪽 스틱 상하 Z다. `config.json`에서 `axes`와 `invert`로 다축 조작의 축과 방향, `jog`로 단축 Jog의 스틱 입력과 방향을 설정한다. 단축 Jog는 기본적으로 왼쪽 스틱 좌우로 선택한 축을 움직인다.

단축 Jog에서 D-pad 위는 다음 축(X → Y → Z → X), 아래는 이전 축을 선택한다. Ready 상태에서 L2를 놓고 모든 조작 스틱이 중립일 때 새로 누를 때마다 한 단계씩 바뀐다. 선택한 축은 HMI의 **Pendant 설정 → 단축 대상**과 공유한다. 조작을 시작하려면 L2를 새로 누르고 스틱을 움직인다. D-pad 위·아래 버튼 설정은 다축 PV 속도 단계와 공유한다.

단축 Jog와 다축 PV에서 D-pad 왼쪽은 이전 Loader, 오른쪽은 다음 Loader를 구성 순서대로 순환 선택한다. Loader1·Loader2 두 대 구성에서는 어느 쪽을 새로 눌러도 다른 Loader로 전환된다. Ready에서 현재 모드의 조작 스틱이 중립이면 L2를 누른 상태에서도 선택할 수 있다. 선택한 Loader는 HMI의 **Pendant 설정 → Pendant Loader**와 공유한다. 이동을 요청하려면 선택 후 L1 또는 R1을 새로 누른다.

[DualSense 키 매핑 V7](../assets/dualsense-button-map.png)에서 버튼 위치와 모드별 기능, LED와 햅틱을 확인할 수 있다.

## Pendant 4모드 순환

터치패드를 클릭할 때마다 단축 Jog → 다축 PV → State Alignment → Parameter Sync → 단축 Jog 순으로 전환한다. Pendant가 조작 소스로 선택된 Ready 상태에서 L2를 놓고 모든 조작 스틱을 중립에 두면 전환할 수 있다.

| 모드 | 기본 조작 |
|---|---|
| 단축 Jog | D-pad 위·아래로 축 순환, 왼쪽 스틱 좌우로 선택 축 Jog, ×로 Jog Low·High 전환, △로 선택 축 Homing, D-pad 좌우로 Loader 순환 |
| 다축 PV | 스틱으로 X·Y·Z 조작, D-pad 위·아래로 PV 속도 단계 변경, D-pad 좌우로 Loader 순환 |
| State Alignment | △를 새로 누르면 정렬을 요청한다. 기존 State Alignment 접수 조건을 적용한다. |
| Parameter Sync | D-pad 왼쪽·오른쪽으로 X·Y·Z 대상 축을 순환한다. ×를 누를 때마다 가상 → 실제와 실제 → 가상 방향을 전환한다. △를 짧게 눌러 비교하고 결과 확인 후 △를 1초 이상 눌러 같은 축·방향의 비교 결과를 적용한다. |

State Alignment와 Parameter Sync 모드에서는 스틱 이동과 L2 Servo On을 차단한다. ○ 공통 Stop과 □ Fault Reset은 모든 Pendant 모드에서 공통으로 사용한다. 조작권을 가진 Pendant에서 L2를 놓고 스틱을 중립에 둔 뒤 □를 새로 누르면 HMI와 같은 Fault Reset을 요청한다. 시스템이 Fault인 경우와 Ready에서 정지한 축에 Warning이 남은 경우에 사용할 수 있다.

HMI에는 현재 Pendant 모드를 표시한다. Parameter Sync 모드에서는 선택한 축과 복사 방향을 항상 표시하고 비교 결과와 적용 상태를 확인할 수 있게 한다. Parameter Save와 PDO 비교는 HMI Device Setup의 별도 조작이다.

State Alignment와 Parameter Sync는 HMI Device Setup에서도 요청할 수 있다. Pendant의 축이나 방향을 변경하면 이전 비교 결과의 적용 자격을 초기화한다.

## 단축 Jog 속도 선택

Pendant가 조작 소스로 선택된 Ready 상태에서 L2를 놓고 조작 스틱을 중립에 둔다. 단축 Jog 모드에서 `×`를 새로 누를 때마다 선택한 축의 Jog Low와 Jog High가 전환된다. 버튼을 계속 눌러도 한 번만 전환한다. `config.json`의 `actions.parameter_direction`이 이 버튼과 Parameter Sync 복사 방향 버튼을 함께 지정한다.

각 축의 Jog 속도 선택은 HMI와 공유하며 DT Demo 시작 시 모두 Jog Low다. Pendant에서 축을 바꾸면 그 축의 설정을 사용한다. 선택한 축의 속도는 HMI의 **Pendant 설정 → 설정 속도**에 표시한다. [HMI 조작 사양](hmi-interface.md#화면과-조작)

## 다축 PV 속도 단계

기존 Motion Server Gamepad Panel과 같은 D-pad 위·아래를 기본으로 사용한다. 다축 PV에서 조작 스틱이 중립일 때 위·아래를 새로 누르면 속도 배율을 한 단계 올리거나 내린다. L2를 누른 상태에서도 변경할 수 있다. 버튼을 놓았다 다시 누를 때 다음 단계로 변경한다.

기본 단계는 5%, 10%, 25%, 50%, 100%이며 시작 배율은 10%다. 버튼 매핑, 단계 목록과 시작 배율은 Pendant 설정에 둔다. HMI에는 스틱이 중립이어도 선택 배율과 축당 최대 요청 속도를 표시한다. 기준 속도가 10 mm/s이면 PV 25%에서 최대 요청 속도는 2.5 mm/s다. 속도 계산 기준은 [Manual Controller](manual-controller.md#pendant-속도-제어)를 따른다.

## LED와 햅틱

연결된 두 Pendant의 컬러 라이트바는 Fault를 포함한 같은 시스템 상태와 점멸 시점을 사용한다. 재연결한 Pendant도 현재 점멸 시점에 맞춰 표시한다. 이동 진동과 새 축 Fault의 강진동은 수동 조작권을 가진 Pendant에만 출력한다. 수동 조작권을 가진 Pendant가 없으면 햅틱은 출력하지 않는다. 조작권 보유자는 HMI에서 확인한다.

| 표시 상태 | 공통 LED | 조작권 보유 Pendant의 햅틱 |
|---|---|---|
| 축 또는 시스템 Fault | 빨강 `#FF0000` · 500 ms 점멸 | 새 축 Fault 발생 시 강한 진동 2초 1회 |
| Warning | 주황 `#FFB400` · 1초 점멸 | 없음 |
| Homing | 보라 `#A03CFF` · 1초 점멸 | 축 이동 중 약진동 |
| 축 이동 | Festo Blue `#0091DC` · 점등 | 약진동 연속 |
| Motion Server 제어권 보유 · 대기 | 청록 `#00B4B4` · 점등 | 없음 |
| Motion Server 연결 · 제어권 없음 | 파랑 `#0050FF` · 점등 | 없음 |

LED 우선순위는 표의 위에서 아래 순서다. Orchestrator가 Motion Server 제어권을 보유한 대기 상태는 Servo On/Off를 통합해 청록색으로 표시한다. 현재 Pendant 모드와 Servo 상태는 HMI에서 확인한다. 점멸 주기는 점등과 소등을 합한 시간이다.

DT는 가상 장치, Sync는 실제·가상 장치의 유효한 이동 피드백을 사용한다. State Alignment 중 축 이동과 실제 기준 Loader의 초기 복귀에도 같은 기준을 적용한다. Loader는 신호 충돌이 없고 방향 DO 하나가 ON인 상태에서 해당 끝단 DI가 아직 OFF이면 이동으로 판정해 중간 세기로 진동한다. 목표 끝단을 감지하거나 두 DO가 OFF이면 중간 진동을 끝낸다.

햅틱 우선순위는 새 축 Fault 강진동 → Loader 이동 중간 진동 → 축 이동 약진동이다. 강진동이 끝나면 최신 피드백에 해당하는 세기로 돌아간다. 축과 Loader의 이동 진동은 유효한 이동 피드백이 유지되는 동안 250 ms 간격으로 1초 효과를 갱신한다. 정지가 확인되거나 피드백이 끊기면 이동 진동을 해제한다. Loader 이동 중 라이트바는 기존 상태 우선순위를 따른다.

LED 밝기 기본값은 35%다. 라이트바 색 전송에 실패하면 재시도하며, 색이 유지되는 동안에도 SDL의 동일 색상 전송 간격에 맞춰 현재 색을 갱신한다. 저주파·고주파 모터의 기본 세기는 약진동 5%/10%, 중간 진동 30%/40%, 강진동 80%/100%다. 출력 사용 여부, 색상·밝기·점멸과 진동 세기·지속 시간은 Pendant 설정에서 관리한다. LED·햅틱 출력 실패 시 운전과 정지 처리는 계속한다. [시스템 사양 §13](../../../specifications/DT_Demo_System_Specification.md#13-pendant-기능-및-설정)
