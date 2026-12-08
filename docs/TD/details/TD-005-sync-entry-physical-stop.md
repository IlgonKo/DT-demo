# DT-TD-005 — DT의 Sync 전환 차단 장치 정지

**상태** 완료 · 2026-12-08 사용자 수동 시험 확인

## 확인 사례

DT에서 실제 Loader2의 Unload 출력이 켜져 있고 Load·Unload 센서가 모두 OFF였다. System Controller는 실제 Loader2의 정지를 확인할 수 없어 Sync 전환을 차단했다. DT 공통 Stop의 대상은 가상 장치 전체다. 같은 조건에서 실제 축의 Statusword B8이 1이면 Sync 전환이 차단된다.

## 구현

- 조작권을 가진 HMI의 Device Setup에서 정지 확인이 필요한 실제 장치를 한 대 선택한다. System Controller는 DT와 Ready 상태, Motion Server 제어권, 대상의 매핑과 유효한 피드백을 확인한다.
- Device Manager는 실제 축에 `system/axes/stop`을 보내고, 실제 Loader의 Load·Unload 출력은 모두 OFF로 요청한다. 실제 축 Fault는 기존 공통 Fault 해제로 처리한다. 매핑이나 피드백이 없는 장치는 준비 화면에 차단 사유가 표시된다.
- 기존 공통 Stop 제한 시간 안에 명령 이후의 피드백에서 축 B8=0 또는 Loader의 두 DO OFF를 확인한다. 실패하면 대상과 사유를 표시한다. Sync 전환은 작업자가 별도로 요청한다.

## 검증

- [x] 실제 Loader의 두 출력만 OFF로 요청하고 새 피드백에서 두 출력이 OFF일 때 확인한다.
- [x] 선택한 실제 축의 인덱스로 Stop을 보내고 새 피드백의 B8=0으로 확인한다.
- [x] 제어권·피드백이 없거나 대상이 유효하지 않으면 명령을 거절한다. 제한 시간 내 정지가 확인되지 않으면 사유를 표시하고 Sync 전환을 차단한다.
- [x] 별도 HMI에서 차단 장치 버튼, 처리 결과, 별도 Sync 전환을 확인한다.
- [x] 실제 장비에서 차단 장치 정지와 Sync 전환을 사용자 수동 시험으로 확인했다. [M1 수동 인수](../../validation/2026-12-08-m1-acceptance.md)

[TD 항목 목록](../README.md) · [System Controller 사양](../../design/orchestrator/modules/system-controller.md)
