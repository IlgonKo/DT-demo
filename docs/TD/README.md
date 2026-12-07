# TD 항목 목록

DT Demo의 기술 부채와 후속 검증 상태를 관리한다. 원인, 변경 내용과 완료 기준은 항목별 상세 문서에 기록한다.

| 항목 | 문제 | 상태 |
| --- | --- | --- |
| [DT-TD-001](details/TD-001-startup-error-output.md) | 잘못된 장치 설정으로 시작에 실패하면 터미널에 전체 Traceback과 내부 경로가 노출된다. | 미착수 |
| [DT-TD-002](details/TD-002-fault-reset-routing.md) | DT 모드에서 Fault Reset이 가상축으로만 전달돼 실제축 복구와 Sync 전환이 차단된다. | 구현 및 단위 시험 완료, 장비 검증 대기 |
| [DT-TD-003](details/TD-003-homing-feedback.md) | Homing 중 축 상태를 반복 조회하며 현재 장치 피드백으로 결과를 판단하는 경로가 없다. | 완료 · 2026-12-07 수동 시험 사용자 확인 |

[Orchestrator 개발 계획](../planning/orchestrator-implementation-plan.md)
