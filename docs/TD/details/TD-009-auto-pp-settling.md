# DT-TD-009 — Auto PP 완료 판정과 다음 단계 진입

**상태** 구현 · 자동 검증 · Edge 재시험 대기

## 확인 사례

2026-12-16 22:31:02 KST에 Sync, Test_01 단독, Repeat OFF에서 초기 복귀 지령(`dt-demo-125`) 후 P1 X·Y 지령(`dt-demo-126`)이 `OperationConflictException`으로 거절됐다. 병렬로 요청한 Loader1 Load 이후 공통 Stop과 Servo Off가 수행됐다. Loader1은 실제 Unload, 가상 Load였고 완료 횟수는 0이었다.

기존 Auto Controller는 B8과 위치 오차만 확인했다. 당시 Motion Server는 PP 완료 처리에 B10과 100 ms 정지 확인도 요구했다. 거절 약 90 ms 전 마지막 HMI 표본에서 가상 X 속도는 −80 mm/s였다. 어느 축의 이전 동작이 남아 있었는지는 서버 로그에 기록되지 않았다.

## 변경

- 초기·최종 복귀, Recipe 전환과 각 포인트에서 [Auto Controller의 PP 판정](../../design/orchestrator/modules/auto-controller.md#pp-완료-판정)을 적용한다. DT Demo 유지시간은 100 ms다. Motion Server의 정지 판정은 독립 설정이다.
- PP 완료 전에는 해당 이동에 의존하는 다음 단계로 넘어가지 않는다. 초기 복귀 중 Z축 클리어와 X·Y 복귀는 독립적으로 확인한다. P1의 X·Y 이동과 Load는 병렬로 유지한다.
- PP 제한 시간 초과 시 기존 Stop·Fault 절차를 유지한다. 거절된 이동을 자동 재시도하지 않는다.

## 검증

- [x] Sync에서 한쪽 B10 해제, B8 활성 또는 위치 오차 초과 시 유지시간을 다시 계산하고 100 ms 전에는 P1 이동과 Load를 시작하지 않는다.
- [x] Z축 B10이 들어오지 않으면 Unload와 P1을 시작하지 않고 제한 시간 초과로 정지한다.
- [ ] Edge에서 초기 복귀 이동을 포함한 Test_01 단일 사이클을 실행한다. P1~P3, 최종 복귀, 양쪽 Loader Unload, Servo Off, 완료 1회와 Ready를 확인한다.

[TD 항목 목록](../README.md)
