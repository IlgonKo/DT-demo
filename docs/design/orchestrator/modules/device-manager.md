# Device Manager 사양

[Overall 사양](../architecture.md) · 기준일 2026-12-17

## 장치 Registry와 매핑

내부 명령과 Recipe가 사용하는 논리 이름 X·Y·Z·Loader에 실제·가상 장치 식별자를 매핑한다. 동일한 논리 이름의 실제·가상 장치는 각자의 식별자와 상태를 유지한다. Loader는 밸브 출력과 양단 센서 I/O를 매핑한다. 실제 장치 식별자, 가상 식별자와 I/O 채널 값은 통합 대상 구성으로 확인한다.

M1은 시험 구성별로 Device Manager 설정 파일 하나를 사용한다. 논리 장치마다 실제·가상 대상을 한 항목에 등록하고, 같은 항목의 두 대상이 페어링을 이룬다. 축 주소는 Motion Server의 Axis Index를 사용하며, Loader 주소는 I/O ID·슬롯·채널로 구성한다. 가상 전용 구성에서는 실제 대상을 비워 둘 수 있다. Sync는 요청에 필요한 실제·가상 대상이 모두 등록되고 유효해야 한다.

M1의 HMI Device Setup에는 현재 적용된 매핑과 대상별 피드백·정지·Fault 상태를 읽기 전용으로 제공한다. 매핑 변경은 시험 구성 파일에서 관리한다. Sync 전환을 막는 대상과 사유는 System Controller 판단을 표시한다.

Loader1과 Loader2는 독립 논리 장치다. 각 Loader의 실제·가상 매핑은 별도의 센서·밸브 채널을 사용한다. 준비된 Soft ESC에서 Loader1은 모델 `loader0`과 `io0`의 채널 0·1, Loader2는 모델 `loader1`과 채널 2·3을 사용한다. DI는 슬롯 1, DO는 슬롯 2다. 공통 Stop의 정지 확인은 실린더별로 기록한다.

## 지령 라우팅

| 요청 | 대상 |
|---|---|
| DT 일반 운전 | 해당 논리 장치의 가상 대상 |
| Sync 일반 운전 | 해당 논리 장치의 실제·가상 대상 모두 |
| 공통 Stop | DT의 가상 운전 대상 전체 또는 Sync의 실제·가상 운전 대상 전체. DT에서 State Alignment로 초기 복귀 중인 실제 Loader도 포함 |
| 명시적 Pairing·Alignment | 승인된 요청에 지정된 개별 대상 |
| DT의 Sync 전환 준비 정지 | 지정된 실제 축에 축 Stop을 보내거나, 지정된 실제 Loader의 Load·Unload 출력을 모두 OFF로 요청 |

일반 지령 전송 전 현재 모드에서 요청에 필요한 매핑 전체를 확인한다. 매핑 누락·무효 시 System Controller가 전체를 거절할 수 있도록 문제를 반환한다. 예를 들어 Sync에서 가상 X이 빠졌다면 실제 X에도 운전 지령을 보내지 않는다.

Sync 전환 심사에는 Sync 운전 대상 전체의 실제·가상 매핑과 피드백을 System Controller에 제공한다. System Controller는 대상별 매핑, 피드백 유효성 및 정지를 확인해 전환을 승인한다.

Sync에서 전송한 지령이 전체 거절되거나 일부만 접수되거나 접수 여부가 불명이면 확인 가능한 결과와 사유를 대상별로 전달한다. 공통 Stop과 Fault 처리는 [System Controller](system-controller.md)가 담당한다.

## 피드백

축별 `motion_idle`은 Motion Server의 Axis Index로 실제·가상 논리 축에 매핑한다. 필드가 없거나 길이가 틀리면 모든 축을 미확인으로, 개별 값이 boolean이 아니면 해당 축을 미확인으로 처리한다. 무효 피드백이나 단절 후 이전 값을 재사용하지 않는다. 새 모션 준비에는 `motion_idle=true`와 B8=0이 필요하다. 공통 Stop의 물리적 정지 확인은 기존 조건을 유지한다.

Motion Server Interface에서 전달받은 실제·가상 축과 I/O 피드백을 각각 보관해 읽기 전용 Snapshot으로 제공한다. 운전 모듈은 이를 사용해 동작 완료를 판단한다. System Controller는 공통 Stop의 정지를, Recipe Manager는 티칭 좌표를, HMI Interface와 Omniverse Interface는 각 소비자에 필요한 표시 상태를 확인한다.

Motion Server 피드백의 `process_data_valid`가 `false`이면 해당 메시지의 장치 데이터를 무효로 처리한다. 운전 대상의 필수 피드백을 읽을 수 없으면 확인 가능한 대상과 사유를 System Controller에 전달한다. 정상적으로 수신된 Loader 양단 센서 OFF는 유효한 상태이며 끝단 미감지를 뜻한다.

Loader의 가상 신호 흐름은 가상 DO → Soft ESC의 밸브·실린더 모델 → 가상 DI다. 양단 센서 OFF는 중간 위치·방향을 확정할 근거로 사용하지 않는다. 가상 Loader 시험에서는 초기·반대 방향 출력을 매핑하고 방향 명령 시 비활성 출력을 먼저 해제한다. 정상 완료 후 선택된 방향 출력은 다음 Loader 이동 지령 또는 공통 Stop까지 유지한다. 공통 Stop은 두 출력을 해제하며 이후 수신한 유효한 피드백에서 두 DO가 모두 OFF이면 정지 확인으로 처리한다. [장치 및 I/O 사양](../../../specifications/DT_Demo_System_Specification.md#3-장치-및-io-사양)

## Parameter Sync, PDO 확인과 State Alignment

System Controller가 명시적인 요청의 Ready 상태와 Motion Server 제어권을 확인한 뒤 Device Manager에 실행을 맡긴다. DT·Sync 모두 가능하다. Parameter Sync와 State Alignment는 HMI와 Pendant에서, Parameter Save와 PDO 확인은 HMI에서 요청한다. [Device Setup](hmi-interface.md#화면과-조작)의 Parameter Sync·Parameter Save는 M1, PDO 조회·비교와 State Alignment 통합은 M2 범위다.

### Parameter Sync

실제→가상 및 가상→실제 방향으로 복사한다. 페어링된 대상의 정지를 확인하고 원본 값과 대상 현재 값을 비교해 적용한 뒤, 대상 값을 다시 읽어 검증한다. 결과와 실패 원인은 System Controller에 전달한다.

일반 파라미터 Pairing은 대상 장치의 적용과 읽기 검증까지 수행한다. 재시작 후에도 유지할 값은 작업자가 HMI Device Setup의 **Parameter Save**로 대상 축에 명시적으로 저장한다. Device Manager는 Motion Server의 `system/axis/param_save`를 사용하고 저장 결과를 System Controller에 전달한다.

### 비교값 직접 편집 — 2026-12-07

Device Setup에서 비교로 읽은 실제·가상 축의 8개 파라미터를 각각 편집할 수 있다.
편집값은 HMI의 임시 값이며, 실제 또는 가상 중 명시적으로 선택한 쪽만 적용한다.
기존 비교값 복사와 직접 편집 적용은 구분하고 Parameter Save는 계속 별도 요청이다.

- 비교 당시 읽은 값과 단위를 표시하고, 각 쪽의 수정값을 독립적으로 보관한다.
- 선택한 쪽의 전체 입력값·단위·표현 가능한 범위를 쓰기 전에 확인한다.
  적용 직전에 그 장치 값을 다시 읽고 비교 기준과 다르면 쓰지 않고 재비교를 요구한다.
- 비교 결과 식별자로 다른 화면의 재비교나 오래된 요청을 구분한다. 연결 단절 후에는 재비교한다.
- 적용은 기존 Motion Server API와 읽기 검증을 재사용한다. 반대쪽 장치와 범위 밖의
  PP 지령 속도·가감속 한계는 변경하지 않으며 자동 저장하지 않는다.
- 적용 성공 시 선택한 쪽은 읽기 확인값으로 갱신하고 반대쪽 미적용 편집값은 유지한다.
  재비교 시에는 두 편집값을 새로 읽은 값으로 초기화한다.
- API 또는 읽기 검증 실패 시 성공으로 표시하지 않는다. 여러 쓰기의 일부만 성공할 수 있으므로
  실패 후 재비교로 실제 상태를 확인하며 자동 재시도·롤백하지 않는다.

| 구분 | 적용 항목 |
|---|---|
| Parameter Sync | 정방향·역방향 최고속도, PP 가속도·감속도, S/W Limit 하한·상한, Jog Low·High 속도 |

Parameter Sync는 축의 현재 PP/PV 모드와 관계없이 같은 8개 항목을 비교·적용한다. Motion Server의 정방향 최고속도는 `0x607F:00`, 역방향 최고속도는 `0x2183:0C`에 대응한다. PP 지령 속도는 개별 이동 지령에서 지정한다.

M1에 사용하는 실제·가상 X·Y·Z는 8개 항목 전체의 읽기·쓰기와 적용 후 읽기 검증을 지원해야 한다. 선택 축의 원본·대상 값 및 대상의 적용·검증 가능 여부를 쓰기 전에 확인한다. 하나라도 확인되지 않으면 해당 축의 적용 요청 전체를 차단한다. 조회된 값과 차단된 축·항목·사유는 System Controller를 통해 HMI에 전달한다.

### PDO 확인

Device Manager는 선택한 실제·가상 축의 RxPDO·TxPDO Assignment(`0x1C12`, `0x1C13`)와 각 Mapping을 `system/axis/param_read`로 조회한다. RxPDO와 TxPDO 각각에서 Assignment, Mapping 항목·순서·비트 길이와 전체 크기가 같은지 판단한다. DT Demo는 결과와 읽기 실패 사유를 HMI에 표시한다.

### State Alignment

System Controller의 승인에 따라 Device Manager가 절차를 실행하고, 장치 피드백으로 완료 조건을 확인한다.

1. 실제 기준 장치의 정지를 확인한 뒤 축 위치와 Loader 양단 센서를 읽는다. 실제 Loader는 HMI·Sync 전환과 같은 기준으로 정지를 판단한다. 두 DO가 모두 OFF이거나 DO 하나만 ON이고 같은 방향의 DI만 ON이면 정지로 판정한다.
2. 실제 Loader의 양단 센서가 모두 OFF이면 초기 끝단 복귀를 요청하고 센서를 확인한다. 명시적 Alignment의 이 단계는 DT에서도 허용한다.
3. 실제·가상 축의 motion_idle을 확인하고 정렬을 시작한다. 이동할 가상축의 Servo On·정지·motion_idle 확인 후 PP 모드를 요청한다. 새 피드백에서 PP·Servo On·정지·motion_idle을 확인하면 실제축 위치를 목표로 `move_abs`를 요청한다. 이동 후 위치 오차와 정지·motion_idle을 함께 확인한다. 실제 Loader 상태에 맞춰 가상 Loader에 I/O 지령을 보낸다.
4. 가상축의 위치 도달·정지와 Loader 센서 일치를 확인한다. HMI와 Pendant 모두 Servo On인 가상축에 Off를 요청하고 가상축 전체의 Servo Off·정지를 새 피드백으로 확인한 뒤 완료한다. 완료 또는 실패와 실패 사유를 System Controller에 보고한다.

DT에서 실제 Loader 초기 복귀 중 공통 Stop을 받으면 복귀를 중단하고 실제 Loader의 Stop을 실행한다. 이 경우 정렬 작업을 실패로 종료해 사유를 보고하고, 실제 Loader의 정지 여부도 System Controller에 전달할 피드백에 포함한다.

Alignment는 기존 Motion Server의 PP·I/O 경로를 사용한다. 이동은 Running 상태로 처리한다. HMI는 작업 진행 상태와 읽기 확인 정보를 표시한다. State Alignment 전체의 완료 제한은 `.env`의 `DT_STATE_ALIGNMENT_SECONDS`로 설정하며 기본값은 120초다. 위치 허용 오차는 시험에서 확인한다. 자동 Pairing·Alignment는 M2 통합 범위다. [상세 시스템 사양](../../../specifications/DT_Demo_System_Specification.md#9-parameter-pairing-및-state-alignment)
