# System Controller 사양

[Overall 사양](../architecture.md) · 기준일 2026-12-16

## 책임과 명령 접수

Init·Ready·Running·Fault, Target Mode, Operation Mode와 조작권 보유 장치(Control Source)를 관리한다. Motion Server 제어권은 Orchestrator의 서버 연결에 속한다. HMI에서 명시적으로 제어권 획득·반납을 요청하고 서버의 현재 상태를 반영한다. 연결·재연결에 따른 자동 획득은 없다.

HMI와 Pendant의 공통 명령에 포함된 출처 장치, 현재 상태·모드, 조작권, Motion Server 제어권, 동작별 장치 준비 조건을 확인한다. DT/Sync 변경은 조작권을 가진 HMI에서, Manual/Auto 변경은 조작권을 가진 HMI 또는 Pendant에서 요청한다. HMI 조작 방식은 Jog/Positioning이며, Pendant 조작은 [단축 Jog·다축 PV·State Alignment·Parameter Sync·Auto](pendant-interface.md#pendant-5모드-순환)를 사용한다. 조작 방식 전환은 Ready와 각 전환 조건을 충족하면 적용한다. 일반 수동 동작은 조작권을 가진 한 대에서만 접수한다. HMI의 초기화·Fault 해제는 Pendant가 선택된 동안에도 각 기능의 접수 조건에 따라 요청할 수 있다.

접수 판단은 직렬화하고 장치 응답 대기는 실행 흐름에서 처리한다. 실행 중인 동작과 충돌하는 일반 명령은 즉시 거절한다. 매핑이 하나라도 빠졌거나 유효하지 않은 일반 운전 요청도 전체 거절한다. Stop과 Fault 처리는 우선한다.

HMI에서 운전 모드를 바꾸거나 Device Setup 설정을 적용·저장하거나 Motion Server 계획 재시작을 요청하면, 요청한 HMI가 현재 조작권을 가졌는지와 작업별 접수 조건을 모두 확인한다. Pendant가 조작권을 가진 동안 HMI에서 이 작업을 하려면 먼저 해당 HMI로 조작권을 전환한다.

System Controller는 Ready 상태에서 DT에서 Sync로의 전환 요청을 심사한다. Device Manager가 제공하는 정보로 Sync 운전 대상 전체의 실제·가상 매핑, 유효한 피드백, 정지 상태를 확인한다. 조건을 충족하지 못하면 전환을 거절하고 해당 대상과 사유를 HMI에 전달한다.

DT에서 Sync 전환을 막는 이동 중 실제 축이나 출력이 남아 있는 정지 미확인 실제 Loader는 Device Setup에서 대상을 지정해 정지할 수 있다. 조작권을 가진 HMI가 Ready 상태에서 요청하며, Motion Server 제어권과 대상의 유효한 피드백을 확인한 뒤 Device Manager를 통해 해당 장치에 정지를 요청한다. 기존 공통 Stop 제한 시간 안에 새 피드백으로 실제 축의 B8=0 또는 실제 Loader의 두 DO OFF를 확인한다. 요청이나 확인에 실패하면 대상과 사유를 표시한다. Sync 전환은 별도로 요청한다. 실제 축 Fault는 기존 공통 Fault 해제로 처리한다. [DT-TD-005](../../../TD/details/TD-005-sync-entry-physical-stop.md)

### Auto 조작권

조작권을 가진 Pendant는 Ready·L2 해제·스틱 중립에서 터치패드로 시스템 전체의 Manual/Auto 전환을 요청할 수 있다. System Controller가 승인한 모드를 모든 HMI에 반영하고, 거절 시 기존 모드를 유지한다. Running 중에는 전환할 수 없다. Auto 진입만으로 Servo On이나 운전을 시작하지 않는다. 터치패드로 Auto를 벗어나면 Manual의 단축 Jog로, HMI로 Manual에 복귀하면 이전 수동 모드로 돌아간다.

Manual과 Auto를 전환해도 기존 조작권을 유지한다. Auto Controller는 자동 운전을 실행하며 조작권을 넘겨받지 않는다. Auto·Ready에서 조작권을 가진 HMI 또는 Pendant만 저장 Recipe의 실행 순서, Repeat 및 Auto Start를 요청할 수 있다. 실행 목록과 Repeat는 장치 간에 공유하며 조작권을 넘겨도 유지한다. Running 중에는 조작권 전환, 목록·Repeat 변경과 중복 Start를 거절한다. 모든 연결 장치에서 공통 Stop을 요청할 수 있다. 모드 전환이나 목록·Repeat 변경만으로 자동 운전을 시작하지 않는다.

Auto Start 접수 시 L2나 사전 Servo On을 요구하지 않는다. [Auto Controller의 Servo 제어](auto-controller.md#auto-start와-종료-시-servo-제어)에 따라 준비 이동 전에 Servo On을 확인한다. Repeat OFF 정상 완료 시 전체 초기 복귀와 Servo Off가 확인된 뒤 Ready로 전환한다.

Auto 운전 중 조작권 보유 HMI 또는 Pendant의 연결이 끊기면 System Controller가 조작권을 해제하고 공통 Stop을 접수한다. 후속 지령과 Repeat를 취소하고 복귀 이동 없이 전체 정지를 확인한 뒤 Servo Off를 요청한다. 정지·Servo Off 확인에 실패하면 Fault로 처리한다. 조작권이 없는 장치의 단절은 운전에 영향을 주지 않는다. 재연결만으로 조작권이나 운전을 복원하지 않으며, HMI에서 조작권을 다시 지정하고 새 Start를 요청해야 한다.

### 조작권 전환

DT Demo 시작 시 조작권은 `없음`이다. HMI 연결이나 Ready 전이만으로 조작권을 부여하지 않는다. HMI에서 연결된 장치를 처음 지정할 때에도 아래 전환 조건을 적용한다. 조작권을 부여하기 전에는 일반 수동 지령, Auto 실행 목록·Repeat 변경과 Start를 접수하지 않는다.

각 HMI에서는 요청을 보낸 HMI 자신 또는 연결된 Pendant를 다음 조작자로 지정할 수 있다. 기존 조작자의 반납은 필요 없다. System Controller는 Ready 상태에서 현재 운전 대상의 정지를 확인한다. Servo On인 축이 있으면 Servo Off를 요청하고, 유효한 피드백으로 대상 축의 Servo Off를 모두 확인한 뒤 새 조작자를 적용한다. Running 중 전환 요청은 거절한다. 동작 종료 또는 공통 Stop 완료 후 Ready에서 다시 요청할 수 있다. 정지나 Servo Off가 확인되지 않으면 전환을 완료하지 않고 사유를 HMI에 표시한다.

Pendant 조작 모드, 단축 대상 축, Loader, 다축 PV 속도 단계, 축별 Jog Low/High 및 Parameter Sync 대상 축·복사 방향은 시스템의 공통 선택 상태다. 조작권 전환 후에도 같은 값을 사용한다.

조작권 전환으로 Motion Server 제어권은 유지된다. 새 Pendant의 일반 입력은 L2 해제와 스틱 중립을 확인한 뒤 새 입력부터 받는다. 조작권 보유 장치의 Jog/PV 입력이 끊기면 해당 실행을 정지시키고, HMI에서 연결된 장치를 다시 지정해야 한다. 조작권을 자동 이관하거나 재연결로 복원하지 않는다. 조작권이 없는 장치의 단절은 연결 상태만 갱신한다.

### State Alignment 승인

명시적인 HMI·Pendant 요청에 대해 Ready 상태와 Motion Server 제어권을 확인한다. 승인 시 Device Manager에 실행을 맡기고 정렬 중 이동은 Running으로 관리한다. DT에서 실제 Loader의 초기 복귀는 승인된 State Alignment 절차에 한해 허용한다. Device Manager의 완료·실패 보고를 받아 시스템 상태와 Fault 전이 여부를 결정한다.

## 상태와 실행 결과

Init은 설정·통신·장치 준비 확인, Ready는 운전 요청 대기, Running은 동작 실행과 정지 확인, Fault는 운전 차단 이상과 복구 대기 상태다. 개별 장치 상태는 Device Manager에서 확인한다.

| 전이 | 조건·결과 |
|---|---|
| 시작 → Init | 설정 로드, 연결 및 장치 구성·Pairing 확인 |
| Init → Ready | 필수 초기화·통신·장치 정지·현재 모드 준비 확인, 운전 차단 Fault 없음 |
| Ready → Running | 유효한 동작 요청과 실행 조건 충족 |
| Running → Ready | 전체 동작·운전 종료 또는 통상 정지 완료 |
| Ready → Init | Diagnostics에서 승인된 Motion Server 계획 재시작 시작 |
| Init / Ready / Running → Fault | 운전 차단 이상 또는 초기화 후 필수 확인 실패 |
| Fault → Ready | 원인 해소, 필요한 장치 Reset, 사용자 확인, 정지·준비 상태 확인 |
| 모든 상태 → Init | 사용자 초기화 요청. 제한 시간 정지 시도 후 Init 진행 |
| Init 중 초기화 요청 | 기존 초기화를 계속 수행하고 중복 시작하지 않음 |

Manual Controller는 수동 동작 한 건, Auto Controller는 Auto Start부터 전체 자동 운전 한 건의 최종 결과를 한 번 보고한다. 대상 실행, 완료·실패·취소, 실패·취소 사유가 포함된다. 현재 유효한 실행의 완료 보고만 상태 전이에 반영한다. 실행 실패의 Fault 전이는 실패 사유와 현재 장치 상태를 함께 확인해 결정한다. 내부 실행 ID 채택과 실행·보고 연결 방식은 구현 단계에서 정한다.

## 공통 Stop

연결된 HMI와 Pendant는 조작권과 관계없이 공통 Stop을 요청할 수 있다. HMI 상태 구독이 끊겨도 HTTP 요청을 보낼 수 있으면 기존 공통 Stop 접수 조건을 적용한다.

1. Stop을 접수하면 다른 운전보다 우선 처리하고 현재 실행을 취소한다. 실행 모듈에 취소를 전달하여 후속 지령과 Auto 반복 예약을 중단한다.
2. Device Manager를 통해 현재 운전 대상 전체에 정지를 요청한다. DT는 가상 전체, Sync는 실제·가상 전체다. DT의 State Alignment에서 실제 Loader가 초기 끝단으로 복귀 중이면 그 Loader를 정지 요청과 정지 확인 대상에 추가한다. 정렬 작업은 실패로 종료하고 초기 복귀 중 Stop을 원인으로 기록한다.
3. Stop 요청 이후 받은 유효한 피드백으로 대상별 정지를 확인한다. 타이머는 Stop 접수 시점부터 시작하고, 기본값은 2초이며 Orchestrator 설정으로 변경 가능하다.
4. 통상 Stop의 정지 확인 중 Running을 유지한다. 모든 대상의 정지를 확인한다. Auto에서는 초기 위치로 이동하지 않고 정지 확인 후 대상 축 전체에 Servo Off를 요청하며, Off 확인까지 완료해야 한다. 해당 모드의 종료 조건이 충족되고 운전 차단 Fault가 없으면 Ready로 전환한다. Servo Off 확인에 실패하면 Fault로 전환한다. 제한 시간에 정지가 확인되지 않은 대상은 정지 미확인으로 표시하고 Fault로 전이한다.

정렬 작업의 실패 기록과 시스템 상태 전이를 구분한다. 실제 Loader의 정지를 포함해 공통 Stop의 정지 확인 기준을 적용한다.

Stop 접수 이후 들어온 기존 완료 보고는 완료 횟수 집계, 다음 사이클 시작, 새 실행의 상태 전이에 사용하지 않는다. 예를 들어 취소된 A의 보고가 B 실행 중 도착해도 B에는 반영하지 않는다.

### 대상별 정지 확인

- **축**은 유효한 피드백의 Statusword B8=0으로 즉시 정지 판정한다. 별도 유지 시간은 두지 않는다. 실제·가상 축의 B8 동작을 통합 시험에서 검증하고 실제 속도는 진단·검증에 사용한다. Fault 여부는 별도로 확인한다.
- **Loader**는 Stop 후 유효한 피드백에서 Load와 Unload 밸브 출력이 모두 OFF이면 정지 확인으로 처리한다. 제한 시간에 이 조건을 충족하지 못하면 Loader 정지 미확인으로 표시한다. 양단 센서는 끝단 감지와 이동 완료 판정에 사용한다.

일반 Loader 상태와 Sync 전환에서는 유효한 피드백의 두 DO가 모두 OFF이거나, DO 하나만 ON이고 같은 방향의 DI만 ON이면 정지로 판정한다. 두 DO가 모두 OFF인 상태에서 양단 DI가 OFF이면 끝단 미감지를 함께 표시한다. 양단 DI 동시 ON 또는 두 DO 동시 ON은 신호 충돌로 처리한다.

## Fault와 복구

HMI의 Fault Reset, 초기화, Motion Server 복구 재시작은 조작권 보유 여부와 관계없이 각 작업의 기존 접수 조건을 적용한다.

전송한 Sync 운전 지령이 전체 거절되거나 일부만 접수되거나, 응답 제한 시간이 지나 실행 여부가 불명이면 현재 실행을 중단하고 Sync 운전 대상 전체에 공통 Stop을 요청한 뒤 Fault로 전환한다. 확인된 거절 대상과 사유를 기록한다. 실행 여부가 불명인 경우 지령 접수 여부 미확인을 원인으로 기록하고 원래 지령을 재전송하지 않는다. 대상별 정지 확인과 미확인 표시는 공통 Stop 기준을 적용한다.

운전 중 `process_data_valid`가 `false`이거나 운전 대상의 필수 피드백을 읽을 수 없으면 현재 실행을 중단하고 시스템을 Fault로 전환한다. TCP가 연결되어 있으면 현재 모드의 운전 대상 전체에 공통 Stop을 요청한다. Stop 후 유효한 피드백으로 대상별 정지를 확인하고, 제한 시간 내 확인하지 못한 대상은 정지 미확인으로 표시한다. 유효하게 수신한 Loader 양단 센서 OFF는 끝단 미감지로 처리한다.

Motion Server 소켓 종료 또는 Heartbeat 단절이 비계획적으로 발생하면 통신 Fault로 처리한다. 신규 동작을 막고 실행·반복·대기 지령을 취소한다. 재연결 후 마지막으로 적용이 확인된 Target Mode(DT/Sync)를 유지하고, 해당 모드의 운전 대상 범위에서 정지와 복구 준비를 확인한다. 제어권은 HMI에서 새로 요청하며 운전을 시작하려면 복구·준비 확인과 새 명령이 필요하다.

Diagnostics에서 Motion Server를 재시작하면 계획된 연결 종료 후 Init을 유지하며 일반 운전 명령을 차단한다. 재시작과 운전 복구 상태는 [Diagnostics 사양](hmi-interface.md#diagnostics의-motion-server-재시작)을 따른다.

Diagnostics의 명시적 Motion Server 재시작에도 계획된 단절 정책을 적용한다. 연결·제어권, 다른 작업 중 여부와 전체 버스 축 정지·Servo Off, 등록된 운전 Loader의 정지를 접수 조건으로 확인한다. 새 연결에서 서버 초기화, 버스, 유효한 피드백과 장치 정지·Servo 상태를 확인해 Ready 또는 Fault로 전환한다.

M3에서는 Omniverse 충돌을 Omniverse Interface에서 받아 모드별 Stop·취소·Fault로 처리한다. 충돌 해소용 단축 Jog 예외는 기존 사양을 따른다. Fault 해제는 원인 해소, 필요한 장치 Reset, 사용자 확인, 정지·준비 확인 후 Ready로 전환한다. 충돌 해소 메시지로 자동 전환하거나 운전을 재개하지 않는다.

HMI와 Pendant의 축 Fault Reset은 System Controller가 공통으로 처리한다. DT/Sync에 관계없이 유효한 피드백의 Statusword B3 또는 Motion Server의 축별 드라이브 Fault 진단에서 확인된 매핑 축을 Device Manager를 통해 Reset한다. 유효한 피드백에서 Statusword B7이 켜져 있고 정지한 매핑 축도 Reset 대상이다. Ready에서는 다른 동작이 없고 Motion Server 제어권을 보유할 때 Warning 해제를 요청할 수 있다. Fault 복구는 새 피드백과 진단으로 해제된 축과 미확인 축을 구분한다. Ready에서 요청한 Warning 해제는 새 피드백의 B7로 확인하며, Warning이 남으면 해제 미확인 메시지를 표시한다. 일반 운전 지령은 현재 DT/Sync 운전 대상에 전달한다.

Loader의 Load/Unload 지령을 제한 시간 내 완료하지 못하면 Fault로 전환한다. 양단 센서 OFF는 끝단 미감지로 표시한다. Fault 해제 시 유효한 피드백에서 정지 미확인 Loader의 두 밸브 출력이 모두 OFF이고 다른 Fault 원인이 해소됐으면, 끝단 미감지 상태에서도 Ready로 복귀한다. Ready에서는 현재 DT/Sync 모드의 일반 운전이 가능하며 작업자가 새 Load 또는 Unload 지령으로 끝단에 복귀시킬 수 있다.

사용자 초기화는 모든 상태에서 요청할 수 있다. 신규 지령 차단과 실행 취소 후 제한 시간까지 정지를 시도하고 Init에 진입한다. Init 중 중복 초기화는 시작하지 않는다. 초기화 후 정지·준비가 확인되면 Ready로 전환하고, 확인 실패 시 Fault로 전환한다. Homing은 필요한 개별 동작의 실행 조건으로 확인한다.

연결과 제어권이 있으면 현재 모드의 축과 Loader에 공통 Stop을 요청한다. Stop을 보낼 수 없거나 정지 대기가 끝났을 때는 사유를 기록하고 Init의 준비 확인을 진행한다. Init에서는 같은 Target Mode의 새 피드백으로 정상 통신, 매핑 및 필수 피드백, 축·Loader 정지와 Fault 여부를 확인한다. Init 확인 제한 시간의 기본값은 5초이며 `DT_INIT_SECONDS`로 설정한다.

[운전 모드와 권한](../../../specifications/DT_Demo_System_Specification.md#4-운전-모드와-제어권) · [시스템 상태 및 복구](../../../specifications/DT_Demo_System_Specification.md#5-시스템-상태-및-복구)
