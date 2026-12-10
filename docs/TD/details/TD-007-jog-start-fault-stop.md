# DT-TD-007 — Sync Jog 기동 실패 후 공통 정지

**상태** 구현 · 자동 검증 · Edge 운전 재시험 대기

## 확인 사례

2026-12-10 18:14:57 KST, Edge의 Sync Z축 Jog에서 가상 Z(Axis Index 5) 기동은 완료됐고 실제 Z(Axis Index 2) 기동(`dt-demo-80`)은 `InvalidStateException`으로 거절됐다.

DT Demo가 공통 Stop을 시작하면서 Loader 밸브 출력을 끄고, X·Y에는 `system/axes/stop`(`dt-demo-85`), Z 쌍에는 `system/axis/jog_stop`(`dt-demo-86`, `dt-demo-87`)을 보냈다. 가상 Z는 PP 복귀까지 마쳤으나 실제 Z의 `jog_stop`이 거절됐다. DT Demo는 두 Z축 모두에 대체 Stop(`dt-demo-88`)을 보내고 정지 요청 실패를 Fault에 추가했다.

## 구현

- Jog 기동 지령 거절이나 응답 시간 초과가 기존 정책에 따라 공통 Stop을 일으키면 현재 모드의 운전 대상 축 전체를 하나의 `system/axes/stop`으로 정지한다. Loader 밸브 출력 차단과 새 피드백 확인은 기존 공통 Stop 절차를 따른다.
- 기동 실패 경로에서는 이전 모드 자동 복귀를 시도하지 않는다. Motion Server의 일반 Stop은 Jog 중인 축의 Jog 시작 비트를 해제한다. 일반 Stop과 정지 피드백 확인에 성공하면 최초 기동 실패 사유를 Fault에 유지한다.
- 정상 Jog 입력 해제는 `system/axis/jog_stop`으로 정지와 이전 모드 복귀를 처리한다. DT/Sync의 기존 실패 판정과 Jog Stop 응답 제한은 유지한다.

## 검증

- [x] 기존 구현의 회귀 재현 및 수정판 검증. Sync에서 가상 Z 기동 후 실제 Z가 거절되면 축 6개가 한 번의 일반 Stop 요청에 포함된다. 최초 기동 실패 사유를 Fault에 유지한다.
- [x] 기존 Jog 입력 해제 시험에서 `jog_stop` 호출과 Ready 복귀를 확인한다.
- [ ] Edge 운영 이미지에서 Sync Jog 기동 실패 사례의 정지 명령과 피드백을 확인한다.

[TD 항목 목록](../README.md)
