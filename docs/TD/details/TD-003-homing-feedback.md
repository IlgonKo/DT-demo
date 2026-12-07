# DT-TD-003 — 주기 피드백으로 Homing 결과 확인

**상태** 완료 · 2026-12-07

## 문제

DT Demo는 Homing을 요청한 뒤 약 100 ms마다 Motion Server의 축 상태를 조회했다. 2026-12-07 실장비 Sync 시험에서 완료를 기다리는 동안 실제 Y축 상태를 269회 조회했다. Motion Server의 주기 피드백에는 이미 축별 실제 운전 모드와 Statusword가 포함돼 있다.

## 변경

- Home 시작 응답 제한 시간은 최소 3초다. 기존 명령 응답 제한이 더 길면 그 값을 사용한다. 시작 거절과 응답 미확인에는 기존 처리 정책을 적용한다.
- 성공 응답 후 2초가 지나 수신한 새 유효 피드백부터 대상 축의 Mode Display와 Statusword를 확인한다. 이후에는 기존 Homing 동작 제한 시간 안에서 주기 피드백의 현재 값을 평가한다.
- 축 Fault(B3), Homing 모드의 Homing Error(B13)는 실패다. Homing 모드(6)에서는 일반 운전 모드로 복귀할 때까지 실행을 유지한다.
- 일반 운전 모드(PP·PV·Jog·CSP)에서 B8=0이고 B15=1이면 원점 확인으로 완료한다. B8=0이고 B15=0이면 대상 축과 원점 미확인을 Homing 실패 사유로 보고한다.
- Sync에서는 가상축과 실제축을 차례로 처리한다. 각 축의 결과가 확인된 뒤 다음 축을 시작한다. 공통 Stop·Fault·연결 단절과 실행 타임아웃은 기존 System Controller 정책을 따른다.
- Motion Server의 TD-051은 시작 절차를 다룬다. DT-TD-003은 기존 Motion Server 주기 피드백을 사용하는 DT Demo의 결과 판정에 적용한다.

## 검증

- [x] 2초가 지난 뒤 새 피드백에서만 판정하며 Home 이후 별도 축 상태 조회를 보내지 않는다.
- [x] Homing 모드에서 대기하고, 일반 운전 모드·정지·원점 확인이 충족되면 완료한다.
- [x] 정지한 일반 운전 모드에서 원점 미확인, Homing Error 또는 시간 초과 시 실패와 기존 Stop 처리를 확인한다.
- [x] 실행 중인 Motion Server의 실제·가상 6축 주기 피드백에서 Mode Display와 Statusword를 읽을 수 있음을 확인했다.
- [x] DT Demo 재시작 후 Homing 수동 시험을 완료했다. 2026-12-07 사용자 확인.

[TD 항목 목록](../README.md) · [Manual Controller 사양](../../design/orchestrator/modules/manual-controller.md)
