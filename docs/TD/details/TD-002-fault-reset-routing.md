# DT-TD-002 — 운전 모드와 독립적인 축 Fault Reset

**상태** 완료 · 2026-12-08 사용자 수동 시험 확인

## 문제

DT 모드에서 HMI Fault 해제를 누르면 가상축만 대상으로 확인했다. 실제축에 드라이브 Fault가 남으면 Motion Server가 Fault를 보고하고, DT Demo의 Ready 복귀와 Sync 전환이 차단됐다. 드라이브 Statusword의 B3이 해제된 뒤에도 Motion Server가 해당 축의 드라이브 Fault 진단을 유지할 수 있다.

## 구현

- System Controller가 HMI와 Pendant의 공통 복구 요청을 처리한다. Device Manager가 실제·가상 매핑에서 B3 또는 Motion Server의 축별 `AXIS_DRIVE_FAULT` 진단으로 확인된 축을 찾는다.
- 유효한 장치 피드백과 제어권이 확인되면 해당 축만 `system/axes/fault_reset`으로 전달한다. 일반 운전 지령은 현재 DT/Sync의 운전 대상에 전달한다.
- Reset 후 새 피드백과 Motion Server 진단을 확인해 해제된 축과 미확인 축을 표시한다. 운전 대상의 정지·준비 조건이 충족되고 Motion Server Fault가 해소되면 Ready로 복귀한다.

## 검증

- [x] DT에서 실제축 Fault만 있는 경우 해당 실제축으로 Reset을 보내고 일반 지령은 가상축으로 전달하는지 확인한다.
- [x] Sync에서 실제·가상 축의 실제 Fault와 유지된 진단을 확인하고 해당 축만 Reset하는지 확인한다.
- [x] 제어권 또는 피드백이 없을 때 Reset을 차단하고, 일부 축만 해제되면 결과를 구분하고 Fault를 유지하는지 확인한다.
- [x] 혼합 장비에서 실제축 Fault 해제, Ready 복귀와 Sync 전환을 사용자 수동 시험으로 확인했다. [M1 수동 인수](../../validation/2026-12-08-m1-acceptance.md)

[TD 항목 목록](../README.md) · [System Controller 사양](../../design/orchestrator/modules/system-controller.md)
