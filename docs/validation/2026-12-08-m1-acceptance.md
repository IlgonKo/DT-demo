# M1 수동 인수 완료

**2026-12-08 · 사용자 수동 시험 완료 확인**

M1 구현 및 Edge #1 Docker 배포 후, 사용자가 아래 네 가지 항목의 수동 시험을 모두 완료했다고 확인했다.

| 항목 | 사용자 확인 범위 |
| --- | --- |
| 실장비 DT/Sync 운전·복구 | DT의 가상 전용 운전, Sync의 실제·가상 축과 두 Loader 동작 및 공통 Stop, 혼합 버스 재연결과 복구, DT에서의 실제 축 Fault 해제, Sync 전환 차단 장치의 개별 정지, Diagnostics 재시작 |
| Omniverse Follow | 실제 Omniverse에서 X·Y·Z와 Loader1·Loader2의 UDP 상태 추종, 수신 재개 후 최신 상태 반영 |
| Parameter Sync·Save | 이미 완료한 양방향 동기 시험, 실제·가상 각각의 Parameter Save와 재시작 후 저장값 유지 |
| 갤탭·Pendant 최종 회귀 | 실제 Galaxy Tab S8 Ultra의 Omniverse 화면 터치와 영상 재연결, Linux Docker에서의 LED·햅틱, 운전 중 Pendant 단절 시 정지 및 재연결 후 새 입력에 따른 재개 |

시험 완료는 사용자 보고를 근거로 기록했다. 앞선 시험 환경과 계측 결과는 기존 검증 기록을 참고한다. [Linux 배포 및 멀티 Pendant](2026-12-08-m1-linux-multi-pendant.md) · [Omniverse HMI 탭](2026-12-08-m1-omniverse-hmi-tab.md) · [개발 계획](../planning/orchestrator-implementation-plan.md)
