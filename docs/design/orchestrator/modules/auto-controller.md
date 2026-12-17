# Auto Controller 사양

[Overall 사양](../architecture.md) · 기준일 2026-12-17

## 실행 목록과 시작 조건

Auto·Ready에서 조작권을 가진 HMI 또는 Pendant만 저장 Recipe의 실행 순서, Repeat 및 Auto Start를 요청할 수 있다. 실행 목록과 Repeat는 장치 간에 공유하며 조작권을 넘겨도 유지한다. Running 중에는 조작권 전환, 목록·Repeat 변경과 중복 Start를 거절한다. 모든 연결 장치에서 공통 Stop을 요청할 수 있다.

실행 목록은 최대 네 행이다. 미선택 행은 건너뛰고 선택한 1~4개를 행 번호 순으로 실행한다. 모든 행이 비어 있으면 Start를 거절한다. 각 Recipe에 지정된 Loader를 사용한다. 하나만 선택하거나 서로 다른 Loader를 교대로 사용할 수 있으며, 같은 Loader를 사용하는 Recipe도 연속으로 선택할 수 있다. 별도의 단독·교대 모드 선택은 필요 없다.

Loader1과 Loader2가 동시에 Load 상태일 수 있다. Recipe는 지정한 Loader 한 대만 제어하며 다른 Loader의 Unload를 요구하지 않는다. 지정 Loader가 이미 Load 끝단에 정지해 있으면 Load 지령을 생략한다. 각 Loader의 피드백 유효성, 양단 센서 또는 양방향 밸브 동시 ON 오류는 개별적으로 확인한다.

조작권을 가진 HMI 또는 Pendant에서 접수된 Auto Start 한 건을 전체 자동 운전 한 건으로 관리한다. 시작 조건은 Auto·Ready, 선택한 모든 Recipe의 유효한 저장본, Motion Server 제어권·통신·장치 준비와 필요한 Homing이다. 실행 중 추가 Start는 거절한다. Recipe Manager가 제공한 각 저장본의 Snapshot을 선택 순서대로 사용한다.

## Auto Start와 종료 시 Servo 제어

HMI와 Pendant 모두 Auto Start를 접수하면 L2와 무관하게 현재 운전 대상 축 중 꺼진 축에 Servo On을 요청한다. DT는 가상 X·Y·Z, Sync는 실제·가상 X·Y·Z 전체의 Servo On을 유효한 피드백으로 확인한 뒤에만 준비 이동을 시작한다. 모드 전환만으로 Servo On을 요청하지 않는다. 확인 실패 시 이동하지 않고 준비 실패로 처리한다.

| 구간 | Servo 처리 |
|---|---|
| 다음 Recipe로 전환 또는 Repeat ON 반복 | Servo On 유지. 목록의 처음으로 돌아가도 Off/On을 반복하지 않는다. |
| 공통 Stop | 진행 중인 실행과 반복을 취소하고 복귀 이동 없이 전체 운전 대상을 정지시킨다. 정지 확인 후 대상 축 전체에 Servo Off를 요청한다. |
| Repeat OFF 목록 정상 완료 | 마지막 Dwell 후 전체 초기 복귀를 수행한다. 세 축의 초기 위치 도달·정지와 두 Loader의 Unload 완료를 확인한 뒤 대상 축 전체에 Servo Off를 요청한다. |

두 종료 경로 모두 대상 축 전체의 Servo Off를 피드백으로 확인하고 운전 차단 Fault가 없을 때 Ready로 전환한다. 정지 또는 Servo Off 확인에 실패하면 Fault로 처리한다.

## PP 완료 판정

자동 초기·최종 복귀, Recipe 전환과 각 포인트 이동에서 PP 지령 후 새 피드백을 사용한다. 지령을 받은 모든 축이 **motion_idle=true, Statusword B8=0, B10=1, 목표 위치 오차 ±0.020 mm 이내**를 동시에 충족한 뒤 다음 단계로 넘어간다. DT는 가상축, Sync는 실제·가상축을 함께 확인한다. 정지 관측과 직전 지령의 종료 확인은 Motion Server(TD-059)가 담당한다. DT Demo는 추가 유지시간을 두지 않는다. 준비 및 완료 확인에는 기존 PP 제한 시간을 적용한다.

이미 목표에 정지해 PP를 생략한 축에는 새 B10을 요구하지 않는다. 초기 복귀 중 Z축을 이동했다면 Z축만 위 조건을 충족해도 두 Loader를 Unload할 수 있다. 공통 Stop 판정은 그대로 유지한다.

## Cycle Preparation과 Loader 비간섭 조건

HMI의 **Device Setup → Auto Setup**에서 X·Y·Z축별 초기 위치(mm)와 복귀 PP 속도(mm/s)를 조회·변경·저장한다. 초기 위치는 좌표를 직접 입력하거나 현재 위치를 등록(Teaching)해 설정한다. 이 값들은 모든 Recipe에 공통으로 적용한다. 복귀 가속도와 감속도는 각 드라이브의 기존 설정을 사용한다.

X·Y·Z축의 장비 공통 초기 위치는 Recipe 티칭 포인트와 별도로 지정한다. 최초 시작과 최종 종료의 전체 초기 복귀에서 **Z축 클리어**는 Z축의 초기 위치 도달·정지를 유효한 피드백으로 확인한 상태다. Recipe 전환과 Repeat 반복 중에는 Z축 초기 위치를 요구하지 않는다. DT에서는 가상 Z축, Sync에서는 실제·가상 Z축 모두를 확인한다.

| 복귀 시점 | 갠트리 | Loader |
|---|---|---|
| 새 Auto Start | X·Y·Z축이 각 초기 위치로 동시에 복귀 | Z축 클리어 즉시 Loader1·Loader2 동시 Unload |
| 다음 Recipe로 전환 또는 Repeat로 목록 처음에 복귀 | 마지막 포인트에 정지한 채 다음 Load 완료 후 P1 X·Y·Z 동시 이동 | 마지막 Dwell 종료 후 즉시 Unload하고 Recipe 간 대기가 끝나면 다음 Loader를 Load |
| Repeat OFF로 마지막 Recipe 정상 종료 | 마지막 포인트의 Dwell이 끝나면 X·Y·Z축이 각 초기 위치로 동시에 복귀 | Z축 클리어 즉시 Loader1·Loader2 동시 Unload |

전체 초기 복귀 중 X·Y가 이동 중이어도 Z축이 클리어되면 즉시 Unload를 시작한다. 두 Loader는 서로의 복귀 완료를 기다리지 않는다. 이미 초기 위치에 있는 축과 Unload 끝단이 확인된 Loader에는 불필요한 복귀 지령을 보내지 않는다.

첫 Recipe는 전체 초기 복귀 후 대기 없이 지정 Loader를 Load한다. 다음 Recipe가 있거나 Repeat로 목록을 반복하면 마지막 Dwell 직후 축 이동 지령 없이 그 위치에서 현재 Loader를 Unload한다. 현재 Recipe의 지정 Loader가 Unload 끝단에 정지하면 완료를 집계하고 Auto Setup의 **Recipe 간 대기시간**만큼 Running과 Servo On을 유지한다. 대기 후 축 정지와 다음 Recipe의 지정 Loader 끝단·정지를 확인하고 해당 Loader를 Load한다.

대기시간은 장비 공통 설정으로 기본 1.0초, 범위 0.0~10.0초, 단위 0.1초다. 0.0초는 Unload 확인 직후 다음 Recipe를 시작한다. 목록 내 전환은 Repeat 설정과 무관하며 같은 Recipe 반복과 목록 순환에도 적용한다. 마지막 정상 종료에는 적용하지 않는다. 대기 중 Stop 또는 Fault가 발생하면 다음 이동과 Load를 취소한다.

두 Loader의 동시 Load를 허용하며, 선택한 Loader의 Load 끝단과 정지가 확인될 때까지 축을 정지 상태로 유지한다. Sync에서는 실제·가상 양쪽을 확인한다. 그 뒤 P1부터 PN까지 각 점의 X·Y·Z 중 이동이 필요한 축을 한 번의 `move_abs`로 지령하고 전 축 도달·정지 확인 후 Dwell을 시작한다. 축별 속도와 이동 거리에 따라 도착 시각은 다를 수 있다. Load 중 Stop 또는 실패 시 P1 지령을 보내지 않는다. Repeat OFF의 마지막 복귀에는 다음 P1 이동이 없다.

전체 초기 복귀는 세 축의 초기 위치 도달·정지와 두 Loader의 Unload 끝단이 모두 확인되면 완료된다. 최초 PCB Loading과 최종 정상 종료는 각각 이 확인을 거친다.

Auto Setup을 저장하고 전체 운전 대상의 정지와 motion_idle을 확인해야 Auto Start를 허용한다. 준비 중에는 Running을 유지한다. Servo On 후 모드 전환 전에 준비 상태를 확인하고, 전환 후 새 피드백에서 PP·Servo On·정지·motion_idle을 확인한다. Load 전과 P1 이동 직전에 각각 전체 축의 준비 상태를 확인한다. 준비 실패·시간 초과는 System Controller에 보고하고 실행을 중단한다. 실제 장비에서 Z축 클리어 허용오차를 별도 검증한다.

이동과 Loader에는 각각 기존 `DT_PP_SECONDS`와 `DT_LOADER_SECONDS`를 적용한다. 각 동작의 제한 시간은 독립적이다. Load·Unload 또는 Recipe 간 대기 중 Z축 이동이 감지되거나 작업 중 Load 끝단이 사라지면 후속 지령을 취소하고 공통 Stop과 Fault 처리를 요청한다.

현재 장비는 사용자가 확인한 Z축 S/W Limit 범위에서 X·Y 위치와 관계없이 두 Loader를 함께 사용할 수 있다는 조건을 전제로 한다. Auto Start 시 S/W Limit을 검증한다. Z축 위치에 따른 X·Y와 Loader의 동작 허용 여부는 추후 공통 인터락에서 처리한다.

## 한 사이클 실행

Sequencer는 Auto Controller의 하위 모듈로, Recipe 한 건의 Loading부터 Unloading 완료까지를 한 사이클로 실행한다.

| 단계 | 실행 | 다음 단계 조건 |
|---|---|---|
| Start Check | Cycle Preparation 완료, 장치 준비·Loader 피드백 확인 | 시작 조건 충족 |
| PCB Loading | 축 정지 상태에서 지정 Loader를 Load | 지정 Loader의 Load 끝단 및 정지 확인 |
| Gantry Path Execution | P1~PN 각 점에서 X·Y·Z 동시 PP 후 Dwell | 각 점의 모든 대상 완료 및 Dwell 종료 |
| PCB Unloading | 마지막 Dwell 후 위 복귀 시점에 맞춰 축 복귀 및 Unload 수행 | Unload 끝단 확인 및 해당 복귀 완료 |
| Cycle Complete | Done 결과 반환 | 상위 Auto Control로 반환 |

각 경유점은 X·Y·Z 독립 PP로 실행한다. 축별 목표 위치와 PP 속도는 Recipe에서 가져오며, 각 축의 속도는 해당 포인트 지정값을 우선하고 생략된 경우 Recipe 기본값을 쓴다. 가감속은 드라이브의 기존 설정을 유지한다. DT는 가상축 전체, Sync는 실제·가상축 전체의 도달·정지를 확인한 후 Dwell을 시작한다. Loader 완료도 DT는 가상 센서, Sync는 실제·가상 센서 모두를 확인한다. 마지막 사용 점의 이동과 Dwell이 끝나면 PCB Unloading을 이어간다.

## 반복과 최종 보고

Auto 운전 중 조작권 보유 HMI 또는 Pendant의 연결이 끊기면 System Controller가 조작권을 해제하고 공통 Stop을 접수한다. 후속 지령과 Repeat를 취소하고 복귀 이동 없이 전체 정지를 확인한 뒤 Servo Off를 요청한다. 정지·Servo Off 확인에 실패하면 Fault로 처리한다. 조작권이 없는 장치의 단절은 운전에 영향을 주지 않는다. 재연결만으로 조작권이나 운전을 복원하지 않으며, HMI에서 조작권을 다시 지정하고 새 Start를 요청해야 한다.

[Pendant 피드백](pendant-interface.md#led와-햅틱)은 Auto Start 접수와 전체 정상 완료를 구분한다. 개별 사이클이나 반복 목록 완료는 전체 운전의 완료 신호를 발생시키지 않는다. Auto에서는 축과 Loader의 연속 이동 햅틱을 사용하지 않는다.

- 새 Start를 접수하면 목록의 첫 번째 Recipe부터 시작하며 전체 및 실행 순서별 완료 횟수를 0으로 초기화한다. 현재 실행의 Recipe가 정상 완료(Done)될 때마다 전체와 해당 순서의 완료 횟수를 각각 1씩 올린다.
- 목록에 다음 Recipe가 있으면 Repeat 설정과 관계없이 Running을 유지하며 Recipe 간 대기 후 다음 Recipe의 Cycle Preparation을 시작한다.
- Repeat는 Auto·Ready에서 조작권을 가진 장치로 변경하는 ON/OFF 토글이다. 마지막 Recipe까지 완료하면 OFF에서는 전체 초기 복귀와 Servo Off를 확인한 뒤 운전을 종료하고, ON에서는 Running을 유지하며 첫 번째 Recipe부터 무한 반복한다. 목록이 처음으로 돌아가도 누적 횟수는 유지한다.
- Stop 또는 Fault에서 후속 지령과 반복 예약을 취소한다. Stop 접수 후 늦게 도착한 사이클 완료를 집계하거나 다음 사이클을 시작하는 데 사용하지 않는다. 복구 후 새 Start는 실행 조건 확인과 Cycle Preparation부터 시작한다.
- 전체 Auto Start 한 건에 대해 대상 실행, 완료·실패·취소 여부와 실패·취소 사유를 System Controller에 한 번 보고한다. 개별 사이클 결과와 완료 횟수는 Auto Controller가 관리한다.

[Auto 및 공정 Sequence 사양](../../../specifications/DT_Demo_System_Specification.md#8-auto-control-및-공정-sequence) · [Recipe Manager](recipe-manager.md)
