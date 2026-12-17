# Manual Controller 사양

[Overall 사양](../architecture.md) · 기준일 2026-12-17

## 실행 책임

PP·Jog 시작·Home은 요청 대상 전부, PP/PV 전환은 실제로 전환할 축의 B8=0과 `motion_idle=true`를 확인한다. 한 대상이라도 미확인 또는 준비 중이면 일부 축에 먼저 보내지 않고 전체를 거절한다. Sync Home은 각 대상의 차례에 다시 확인한다. 수동 PP는 새 피드백에서 목표 오차 ±0.020 mm 이내와 B8=0, motion_idle을 함께 확인한다. 이미 PV인 축의 속도 갱신과 중립 0속도, Stop, Servo Off, Fault Reset은 motion_idle로 차단하지 않는다.

System Controller가 승인한 수동 동작을 실행하고, 논리 장치 대상으로 Device Manager에 지령을 전달한다. 일반 수동 지령은 Manual 운전 모드와 선택된 수동 조작 소스의 조건을 적용한다. HMI와 Pendant는 서로 다른 입력 방식을 공통 명령으로 전달한다.

| ID | 기능 | 입력·처리 | 완료·정지 |
|---|---|---|---|
| MAN-01 | Pendant Single Axis | 선택한 X·Y·Z 중 한 축에 Jog 지령 | 중립 시 Jog 정지 |
| MAN-02 | Pendant Multi Axis | 스틱 입력으로 축별 PV 속도 벡터 생성 | L2 유지 중 스틱 중립은 PV 0속도로 감속. L2 해제는 Servo Off |
| MAN-03 | HMI Jog | 축별 - / + 버튼과 Jog 속도 | 누르는 동안 이동, 놓으면 정지 요청 |
| MAN-04 | HMI Positioning | 축별 PP/PV 전환을 따로 실행한다. **목표로 이동**은 PP 확인된 선택 축의 목표 위치와 지령 속도를 보낸다. 초기 속도 입력값은 5 mm/s다. | 대상 축의 도달·정지 확인. 보간·동시 도착 없음 |
| MAN-05 | Servo | HMI 축별·전체 On/Off. Pendant Trigger–Enable 직접 연결 | 실제 구동 상태 Feedback 확인 |
| MAN-06 | Homing | HMI 축별, Pendant 단축 선택 축 요청 | Homing 완료 또는 실패·타임아웃을 확인해 System Controller에 보고 |
| MAN-07 | Loader | Unload(초기 끝단) / Load 이동 요청 | 해당 대상의 끝단 센서 확인 |

PP 지령 속도는 선택한 축마다 양수로 입력한다. DT는 가상축에, Sync는 실제·가상 축 쌍에 해당 논리 축의 목표 위치와 속도를 동일하게 전달한다.

## Jog 속도 선택

System Controller는 HMI와 Pendant가 공유하는 Jog Low·High 선택을 논리 축마다 관리한다. Jog 시작을 승인할 때 지령 대상 축의 선택값을 해당 실행에 담는다. Manual Controller는 `system/axis/jog_start`의 `speed`에 Jog Low는 `slow`, Jog High는 `fast`를 넣어 전달한다. DT에서는 가상축에, Sync에서는 같은 논리 축에 매핑된 실제·가상 축에 동일한 선택값을 보낸다. 각 축의 실제 Jog 속도는 장치의 Jog Low·High 파라미터로 결정된다.

## Pendant 속도 제어

Trigger 누름·해제는 Servo On/Off에 직접 연결한다. Manual Controller가 스틱을 축별 목표 속도로 변환하고 두 단계의 감속·정지 및 반대 방향 재출발을 판단한다. Pendant Interface는 정규화된 스틱 값과 중립 입력을 전달한다. Device Manager는 S/W Limit, 프로파일 감속값 및 축 피드백을 제공하고 계산된 지령을 전달한다.

다축 PV의 축별 요청 속도는 정규화된 스틱 입력에 `DT_PV_SPEED_MM_S`와 선택 배율을 곱해 계산한다. `DT_PV_SPEED_MM_S`는 100% 기준 속도이며 기본값은 10 mm/s다. 기본 설정에서 스틱을 끝까지 밀었을 때의 축당 최대 요청 속도는 단계별로 0.5, 1, 2.5, 5, 10 mm/s다. DT에서는 이 요청에 기존 거리·장치 한계를 적용한다.

다축 PV의 L2 Servo On 처리 중 Device Manager가 대상 축의 PV 지원과 속도 단위, 위치 한계와 감속값을 한 번 확인한다. Servo On이 유지되는 동안 Manual Controller는 이 설정과 최신 위치·속도 피드백으로 `move_vel`을 계산한다.

스틱 입력으로 다축 PV를 시작할 때 Manual Controller는 대상 축의 Mode Display를 확인한다. DT는 가상축, Sync는 실제·가상 축 전체가 대상이다. Device Manager를 통해 PV가 확인되지 않은 축에만 `system/axis/mode`를 보내고, 주기 피드백에서 대상 축 전체의 Mode Display가 PV(3)로 확인된 뒤 `move_vel`을 보낸다. 이미 전체 축이 PV이면 현재 피드백으로 바로 첫 속도 지령을 계산해 보낸다. 전환 거절 또는 확인 시간 초과 시 속도 지령 없이 기존 공통 Stop·Fault 처리로 전환한다. [DT-TD-006](../../../TD/details/TD-006-redundant-pv-mode-request.md)

L2를 유지하면서 모든 스틱을 중립으로 돌리면 PV 0속도를 한 번 보낸다. 정지 확인 전에 신호가 중립을 벗어나면 같은 실행에서 한계 조건을 반영해 속도를 갱신한다. 중립을 유지하면 새 피드백에서 모든 대상 축의 정지를 확인하고 Ready로 복귀한다. 정지 확인에는 기존 Stop 제한 시간을 사용한다.

DT는 가상축을 기준으로 계산하고 작업 범위를 지정하면 서버 S/W Limit과의 교집합을 사용한다. Sync는 실제축의 위치·속도, S/W Limit 상·하한, 프로파일 감속값을 기준으로 계산하고 제한된 속도를 실제·가상 축 쌍에 동일하게 지령한다. 실제축의 S/W Limit이나 감속값을 확인할 수 없으면 PV를 시작하지 않는다. 개별 장치 속도 한계에 따른 Motion Server의 거절은 확인된 대상과 사유를 System Controller에 보고한다.

이동 방향의 S/W Limit까지 남은 거리를 `D`, 그 방향의 속도 성분을 `v`, 프로파일 감속값을 `a`, 반응 시간을 `t`로 둔다. 정지 필요 거리는 `B(v) = v × t + v² / (2a)`로 계산한다. 두 조건이 동시에 성립하면 2단계를 우선한다.

| 단계 | 진입 조건 | 지령과 유지 조건 |
| --- | --- | --- |
| 1단계 감속 | `D ≤ B(v) + B(감속 목표 속도) + 1단계 여유 거리` | 스틱 요청을 감속 목표 속도 이하로 제한한다. 같은 방향 이동을 이어가는 동안 제한을 유지한다. |
| 2단계 정지 | `D ≤ B(v) + 2단계 여유 거리` | 0 mm/s 지령을 유지한다. DT는 가상축, Sync는 실제·가상 축의 새 정지 피드백(B8=0)을 확인한다. 정지 확인 후 해당 축 입력의 중립을 거친 새 반대 방향 입력으로 재출발한다. |

새 지령으로 출발하거나 가속할 때에는 요청 속도로도 감속 진입 조건을 확인한다. 출발 시 감속 목표 속도에서도 정지 여유가 부족하면 2단계로 진입한다.

DT와 Sync에 공통으로 적용하는 환경 변수는 프로젝트 루트의 `.env`에 설정한다. DT Demo 시작 시 읽으며, 같은 이름의 프로세스 환경 변수가 있으면 해당 값이 우선한다.

| 환경 변수 | 용도 | 기본값 |
| --- | --- | ---: |
| `DT_PV_APPROACH_SPEED_MM_S` | 1단계 감속 목표 속도 | 5 mm/s |
| `DT_PV_APPROACH_MARGIN_MM` | 1단계 여유 거리 | 5 mm |
| `DT_PV_STOP_MARGIN_MM` | 2단계 여유 거리 | 3 mm |
| `DT_PV_REACTION_SECONDS` | 두 단계의 제동 거리 계산에 쓰는 반응 시간 | 0.25초 |

감속 목표 속도는 0보다 큰 유한한 값이어야 한다. 여유 거리와 반응 시간은 0 이상의 유한한 값이어야 한다. 변경한 값을 적용하려면 DT Demo를 재시작한다.

## 완료·취소

PP는 모든 대상 축의 목표 도달과 정지를 확인한다. Homing은 주기 피드백의 Mode Display와 Statusword, Loader 이동은 해당 끝단 센서, Servo는 Enable/Disable 피드백을 사용한다. 1차 가상 Loader는 목표 끝단과 선택된 밸브 출력을 확인하면 이동을 완료한다. 정상 완료 후 밸브 출력은 다음 Loader 이동 지령 또는 공통 Stop까지 유지한다. DT는 가상 대상, Sync는 실제·가상 대상 모두에서 동작별 결과를 확인한다. PP·Homing 타임아웃의 공통 Stop과 Fault 전이는 System Controller가 처리한다. Jog·PV는 조작 입력이 유지되는 동안만 실행한다. HMI 또는 Pendant의 조작 입력이 끊기면 해당 Jog/PV 동작의 후속 지령을 중단하고 대상 장치에 정지를 요청한다. 입력이 복구되면 새 조작부터 시작한다. Jog·PV에는 목표 도달 완료 타임아웃을 두지 않는다. PP 허용 오차와 동작별 타임아웃은 구성 및 시험을 통해 정한다.

Home 시작 성공 응답 후 2초가 지나 수신한 유효 피드백부터 현재 축 상태를 판정한다. Motion Server의 주기 피드백을 사용한다. 축 Fault(B3) 또는 Homing 모드(6)의 Homing Error(B13)는 실패다. Homing 모드에서는 일반 운전 모드(PP·PV·Jog·CSP)로 돌아올 때까지 대기한다. 일반 운전 모드에서 B8=0이고 B15=1이면 완료한다. 같은 조건에서 B15=0이면 대상 축과 원점 미확인 사유를 함께 보고한다. Sync는 각 대상이 완료된 뒤 다음 축의 Home을 요청한다. [DT-TD-003](../../../TD/details/TD-003-homing-feedback.md)

완료 제한 시간은 `.env`에서 초 단위로 조정한다. 생략하면 기본값을 사용한다. Motion Server의 개별 지령 응답에는 `DT_MOTION_COMMAND_TIMEOUT`을 적용한다.

| 동작 | 환경 변수 | 기본값 |
| --- | --- | ---: |
| PP | `DT_PP_SECONDS` | 30초 |
| Homing | `DT_HOMING_SECONDS` | 30초 |
| Loader Load / Unload | `DT_LOADER_SECONDS` | 5초 |
| Servo On | `DT_SERVO_ON_SECONDS` | 5초 |

수동 동작 한 건당 최종 결과를 한 번 System Controller에 보고한다. 대상 실행, 완료·실패·취소 여부와 실패·취소 사유를 포함한다. 취소를 받으면 해당 실행의 후속 지령을 중단한다. 공통 Stop 요청과 정지 확인 후 시스템 상태 전이는 [System Controller](system-controller.md)가 맡는다.

## M2 Recipe 티칭을 위한 이동

HMI의 Jog 또는 **목표로 이동**(PP 절대위치 이동), Pendant의 다축 PV로 티칭 위치까지 이동한다. 이동 완료만으로 포인트를 변경하지 않는다. 기존 수동 운전의 조작권과 축별 실행 조건을 적용한다. 정지 후 별도 등록 요청을 받으면 [Recipe Manager](recipe-manager.md)가 피드백 좌표를 기록한다.

[수동 운전 사양](../../../specifications/DT_Demo_System_Specification.md#6-manual-control)
