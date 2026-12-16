# TD 항목 목록

DT Demo의 기술 부채와 후속 검증 상태를 관리한다. 원인, 변경 내용과 완료 기준은 항목별 상세 문서에 기록한다.

| 항목 | 문제 | 상태 |
| --- | --- | --- |
| [DT-TD-001](details/TD-001-startup-error-output.md) | 잘못된 장치 설정으로 시작에 실패하면 터미널에 전체 Traceback과 내부 경로가 노출된다. | 미착수 |
| [DT-TD-002](details/TD-002-fault-reset-routing.md) | DT 모드에서 Fault Reset이 가상축으로만 전달돼 실제축 복구와 Sync 전환이 차단된다. | 완료 · 2026-12-08 사용자 수동 시험 확인 |
| [DT-TD-003](details/TD-003-homing-feedback.md) | Homing 중 축 상태를 반복 조회하며 현재 장치 피드백으로 결과를 판단하는 경로가 없다. | 완료 · 2026-12-07 수동 시험 사용자 확인 |
| [DT-TD-004](details/TD-004-docker-startup-error-output.md) | Windows Docker 시작 실패 시 PowerShell이 스크립트의 절대 경로, 줄 번호와 `throw` 코드까지 출력한다. | 미착수 |
| [DT-TD-005](details/TD-005-sync-entry-physical-stop.md) | DT 모드에서 정지 미확인 실제 Loader 또는 실제 축을 HMI에서 정지할 수 없어 Sync 전환이 차단된다. | 완료 · 2026-12-08 사용자 수동 시험 확인 |
| [DT-TD-006](details/TD-006-redundant-pv-mode-request.md) | Pendant PV에서 중복 모드 요청과 스틱 중립 시 Stop이 다음 속도 갱신과 충돌한다. | 완료 · 2026-12-10 명시적 PV 전환 사용자 검증 확인 |
| [DT-TD-007](details/TD-007-jog-start-fault-stop.md) | Sync Jog 일부 기동 실패 뒤 공통 정지에서 Jog Stop 거절과 추가 Stop이 발생한다. | 구현 · 자동 검증 · Edge 운전 재시험 대기 |
| [DT-TD-008](details/TD-008-pendant-hidraw-after-edge-reboot.md) | Edge 재부팅 후 DT Demo가 이전 `hidraw` 주요 번호를 허용해 Bluetooth에 연결된 Pendant를 열지 못한다. | 완료 · 2026-12-11 Edge 자동 시작 및 두 Pendant 인식 확인 |
| [DT-TD-009](details/TD-009-auto-pp-settling.md) | Auto 초기 복귀 직후 P1 이동이 동작 충돌로 거절되고 Loader만 동작할 수 있다. | 구현 · 자동 검증 · Edge 재시험 대기 |

[Orchestrator 개발 계획](../planning/orchestrator-implementation-plan.md)
