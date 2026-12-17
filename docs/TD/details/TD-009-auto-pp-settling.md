# DT-TD-009 — Auto PP 완료 판정과 다음 단계 진입

**상태** Motion Server TD-059 연동 구현 · 자동 시험 통과 · Edge 재시험 대기

## 2026-12-17 변경

Motion Server TD-059의 `system/feedback.motion_idle`을 사용한다. 이전 100 ms 유지 판정을 제거하고 B8, B10, 목표 오차와 서버의 축별 준비 상태를 새 피드백에서 함께 확인한다. [Auto Controller PP 완료 판정](../../design/orchestrator/modules/auto-controller.md#pp-완료-판정)을 따른다.

- [x] Sync 초기 복귀 후 한쪽이라도 준비되지 않으면 100 ms가 지나도 P1과 Load를 시작하지 않는다. B10 미확인, B8 활성, 허용 오차 초과도 각각 차단한다.
- [x] 실제 X의 B10이 켜져도 motion_idle이 false이면 P2를 보류하고 true가 확인되면 진행한다.
- [x] Servo On 후 준비 확인 제한 시간 초과 시 후속 지령을 차단하고 Stop·Servo Off를 확인한다.
- [x] Motion Server `5fce3d1`의 피드백 생성 코드로 이전 PP 점유 중 false, 점유 해제 후 true, 버스 단절 후 데이터 무효를 확인했다. Edge에서 정지 중 수신한 20개 피드백의 6축 boolean 배열과 DT Demo의 실제·가상 X·Y·Z 매핑을 대조했다.
- [ ] Edge에 TD-059 적용 후 Sync Test_01에서 초기 복귀 → P1 → P2 → P3와 정상 종료를 재검증한다.

## 확인 사례

2026-12-16 22:31:02 KST에 Sync, Test_01 단독, Repeat OFF에서 초기 복귀 지령(`dt-demo-125`) 후 P1 X·Y 지령(`dt-demo-126`)이 `OperationConflictException`으로 거절됐다. 병렬로 요청한 Loader1 Load 이후 공통 Stop과 Servo Off가 수행됐다. Loader1은 실제 Unload, 가상 Load였고 완료 횟수는 0이었다.

기존 Auto Controller는 B8과 위치 오차만 확인했다. 당시 Motion Server는 PP 완료 처리에 B10과 100 ms 정지 확인도 요구했다. 거절 약 90 ms 전 마지막 HMI 표본에서 가상 X 속도는 −80 mm/s였다. 어느 축의 이전 동작이 남아 있었는지는 서버 로그에 기록되지 않았다.

## 2026-12-16 최초 변경

- 초기·최종 복귀, Recipe 전환과 각 포인트에서 [Auto Controller의 PP 판정](../../design/orchestrator/modules/auto-controller.md#pp-완료-판정)을 적용한다. DT Demo 유지시간은 100 ms다. Motion Server의 정지 판정은 독립 설정이다.
- PP 완료 전에는 해당 이동에 의존하는 다음 단계로 넘어가지 않는다. 초기 복귀 중 Z축 클리어와 X·Y 복귀는 독립적으로 확인한다. P1의 X·Y 이동과 Load는 병렬로 유지한다.
- PP 제한 시간 초과 시 기존 Stop·Fault 절차를 유지한다. 거절된 이동을 자동 재시도하지 않는다.

## 최초 변경 검증

- [x] Sync에서 한쪽 B10 해제, B8 활성 또는 위치 오차 초과 시 유지시간을 다시 계산하고 100 ms 전에는 P1 이동과 Load를 시작하지 않는다.
- [x] Z축 B10이 들어오지 않으면 Unload와 P1을 시작하지 않고 제한 시간 초과로 정지한다.
- [ ] Edge에서 초기 복귀 이동을 포함한 Test_01 단일 사이클을 실행한다. P1~P3, 최종 복귀, 양쪽 Loader Unload, Servo Off, 완료 1회와 Ready를 확인한다.

## Edge 재시험 · 2026-12-16 22:41 KST

DT Demo `662a5fd`(100 ms), Motion Server(50 ms), Sync, Test_01 단독, Repeat OFF로 시험했다. 축이 이미 초기 위치에 있어 복귀 PP는 생략했다. 가상 Loader1 Unload 후 P1 X·Y와 양쪽 Loader1 Load가 진행됐다. 22:41:29.875에 P2 X·Y 지령(`dt-demo-8`)이 `OperationConflictException`으로 거절됐다. 공통 Stop과 6축 Servo Off 후 모든 밸브 출력은 OFF, 실제·가상 Loader1은 Load, Loader2는 Unload, 완료 횟수는 0이었다.

실제 X 목표는 150.011 mm였다. 연속된 HMI 표본에서 속도가 0이고 B8=0, B10=1인 동안에도 위치는 150.024 → 150.014 mm로 변했다. 두 값 모두 허용 범위 안이다. Motion Server는 PP 점유 해제에 50 ms 동안 실제 속도 0과 위치 변동 폭 1 count 이하도 요구한다. 이전 PP 점유가 남았을 가능성이 있으나 100 ms HMI 표본과 서버 예외명만으로는 거절 축과 50 ms 구간의 변동 폭을 확정할 수 없다.

[TD 항목 목록](../README.md)
