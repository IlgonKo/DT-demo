# DT Demo — Orchestrator Implementation Plan

**2026-12-17 · v0.23 · M2 포인트별 Loader·20행 실행 목록, M3 DT와 실축 간 상태 연동**
관련 문서: [DT Demo Overall 및 모듈 사양](../design/orchestrator/architecture.md), [Soft ESC Gap Analysis](https://chatgpt.com/space/page_03103215e4088191bbc5aaf06940a026).

## 1. Milestones

- **M1 · 2026-12-08 완료 · DT/Sync 수동 운전, Omniverse HMI 통합 및 Docker 배포.** Edge #1 운영 환경에서 실장비 DT/Sync 운전·복구, 실제 Omniverse Follow, Parameter Sync·Save, 갤탭·Pendant 최종 회귀를 완료했다. [M1 수동 인수 기록](../validation/2026-12-08-m1-acceptance.md)

- **M2 · 2026-12-30 목표 · Full Operation Integration.** Recipe·티칭·Auto/Repeat와 State Alignment를 통합하고 PDO 조회·비교를 검증한다. 12/24에 가상 DT Auto와 설정 기능을 중간 점검하고 12/28~30에 실장비 Sync Auto와 Omniverse Follow 회귀를 검증한다.

- **M3 · 2027년 1월 말 목표 · FMU/Time Gear 통합.** ovFMI로 기존 CMMT-AS FMU를 Omniverse에서 실행한다. Soft ESC가 실시간 제어 환경과 FMU 사이의 지령·피드백을 양방향 중계하는 경로에서 단일 축 PP, Stop/Fault 및 Time Gear를 검증한다. DT의 충돌 감지 결과를 실축 제어 경로에 전달하고 실축의 이상 발생·해제를 DT에 반영한다. [M3 완료 기준](#96-m3-acceptance-criteria)

M1과 M2는 12월 1차 데모(Phase 1), M3는 1월 FMU 연동 단계(Phase 2)다. M1 실장비 및 Omniverse Follow 수동 인수는 2026-12-08에 사용자 확인을 받았다. M3 충돌 연동 일정은 Omniverse 충돌 구현 일정에 맞춘다. M3 일정은 ovFMI·FMU 호환성 검증 결과를 반영한다.

## 2. 역할 및 가용성

Omniverse만 별도 담당자. 사용자와 ChatGPT/Codex가 Orchestrator, HMI, Soft ESC 및 Motion Server 연동을 공동 진행한다. 사용자는 설계 결정 및 실제 장비 시험, AI는 접근 가능한 개발 환경에서 코드 분석/구현/자동화 시험/문서 지원, 디버깅은 공동 수행. AI의 독립 백그라운드 개발이나 별도 인력 투입을 가정하지 않는다. 가용 공수 미확정으로 일정은 목표이며 일부 주말 포함.

## 3. 진행 현황 및 통합 개발 일정

### 3.1 진행 현황 (2026-12-17 기준)

**M2 진행 중 · 12/30 목표 유지.** 기존 Recipe·티칭·Auto/Repeat는 Edge #1에 배포했다. 포인트별 Loader와 20행 실행 목록도 Edge #1에 배포했으며 장비 운전 시험을 앞두고 있다. M2의 Omniverse 인수 범위는 Auto 중 Follow 회귀까지다. [M2 시험 현황과 인수 기준](#5-m2-acceptance-criteria)

Soft ESC 기반 패키지는 사용자 확인에 따라 완료로 기록한다. Orchestrator의 상위 구조와 모듈별 운전 사양은 문서화했다. 장치 구성과 외부 인터페이스 계약은 통합 준비에서 확인한다. 기반 패키지 완료와 DT Demo 통합 검증은 각각 기록한다.

| 항목 | 현재 상태 | 근거 및 다음 작업 |
|---|---|---|
| Soft ESC 기반 패키지 | 완료 · 2026-11-27 | 사용자 확인. 준비된 Motion Server + Soft ESC 구성에서 가상 축·Loader I/O와 Edge #2 연동을 확인하는 작업은 DT Demo 통합 검증에 포함 |
| Motion Server 기반 패키지 | 내부 1.0 기준선 반영 · 가상 수동 API 검증 | 시험 서버 `ea7ed1e`에서 TCP·Heartbeat·피드백, 제어권, 축 지령, Loader I/O, Stop 및 Disable 경로를 확인했다. TD-043~046은 Motion Server 후속 작업으로 관리한다. |
| Architecture/API | Orchestrator 사양 문서화 | Overall·모듈별 책임과 명령/상태/Stop 정책을 정리했다. 가상 축·Loader는 Motion Server + Soft ESC로 시험했다. |
| 가상 축 수동 운전 | 구현·L2 검증 완료 | HMI의 Servo·Homing·Jog·다축 PP, DualSense 단축 Jog·다축 PV와 속도 제한, Jog 중 DualSense 단절·재연결을 시험했다. [X 검증](../validation/2026-11-27-virtual-x1-manual.md) · [가상 3축 검증](../validation/2026-11-27-virtual-xyz-manual.md) |
| 가상 Loader 수동 운전 | 구현·L2 검증 완료 | HMI와 DualSense로 Load·Unload, 양 끝단 센서와 밸브 출력을 확인했다. 정상 완료 후 선택 출력을 유지하고 공통 Stop에서 두 출력을 해제한다. [Loader 검증](../validation/2026-11-27-virtual-loader-manual.md) |
| HMI 표시·상태 복구 | 구현·L2 검증 완료 | HMI 축 이름과 체크박스 배치를 정리하고 Loader의 현재 끝단과 공통 Stop 확인을 구분했다. WebSocket 갱신 중단·재연결, 마지막 값·수신 시각, 공통 Stop·전체 Servo Off, 이전 Jog 재개 방지를 검증했다. [HMI 검증](../validation/2026-11-27-hmi-state-reconnect.md) |
| Device Manager M1 | 구현·혼합 운전 검증 완료 | X·Y·Z·Loader1·Loader2의 실제·가상 매핑, DT/Sync 라우팅 및 피드백 처리를 검증했다. 무효 피드백의 공통 Stop·Fault는 단위 시험으로 검증했다. |
| Device Setup · 장치 조회 | 구현·혼합 장비 사용자 시험 완료 | 적용 매핑, 축 위치, 정지·Fault, 유효 피드백과 Sync 차단 사유를 확인했다. 차단된 실제 장치의 정지와 Sync 전환 복구는 [DT-TD-005](../TD/details/TD-005-sync-entry-physical-stop.md)에 기록했다. |
| Parameter Sync · M1 | 사용자 동기·Save 시험 완료 | 실제·가상 X·Y·Z의 8개 항목 비교, 양방향 적용·읽기 확인, 각 장치의 별도 Parameter Save와 재시작 후 유지 확인을 완료했다. |
| 초기화 · 연결 복구 | 구현·통합 시험 완료 | 가상 DT에서 초기화와 TCP 단절·복구를 계측했다. 혼합 환경의 Sync 재연결과 DT에서의 실축 Fault 해제는 사용자 수동 시험 완료로 기록했다. [TCP 검증](../validation/2026-11-30-m1-initialize-motion-reconnect.md) · [DT-TD-002](../TD/details/TD-002-fault-reset-routing.md) |
| 실장비 DT/Sync | 혼합 환경 사용자 시험 완료 | DT의 가상 전용 동작, Sync의 실제·가상 동작, 독립 피드백과 축·Loader 공통 Stop을 확인했다. |
| Omniverse Follow | 운영 환경 사용자 시험 완료 | 가상 X·Y·Z와 Loader1·Loader2의 UDP 상태가 실제 Omniverse 모델에 반영되고, 수신 복구 후 최신 상태를 따라가는 것을 확인했다. [초기 검증](../validation/2026-11-30-m1-omniverse-udp.md) · [현행 형식](../design/orchestrator/modules/omniverse-interface.md) |
| HMI Omniverse 탭 | M1 · 구현·Edge #1 배포 완료 · 사용자 동작 확인 | 중앙 프레임에 운영 뷰어와 카메라 조작을 통합했다. 상단 상태와 하단 공통 Stop을 유지하고 뷰어를 별도로 다시 불러올 수 있다. Edge #1 배포 후 사용자가 동작을 확인했다. [Omniverse 탭 검증](../validation/2026-12-08-m1-omniverse-hmi-tab.md) |
| DT Demo Docker 전환 | M1 · Edge #1 배포 및 통신 검증 완료 | Windows 선행 시험 후 Ubuntu Edge #1에 `dt-demo`를 배포했다. Windows·갤탭의 HMI LAN 접속, 같은 호스트의 Motion Server TCP·피드백, 운영 주소로의 Omniverse UDP 송신을 확인했다. [Edge 배포 검증](../validation/2026-12-08-m1-linux-multi-pendant.md) |
| 멀티 Pendant | M1 · Linux 시험 완료 · 사용자 확인 | DualSense 두 대를 장치 ID로 고정했다. 전원을 끈 뒤 연결 순서를 바꿨을 때 `hidraw` 경로가 바뀌어도 같은 컨테이너에서 기존 번호로 복귀했다. 실제 조작 시험의 완료는 사용자가 확인했다. Servo 재인가 시 이전 PV 지령 재적용 문제는 Motion Server TD-052에서 수정·검증했다. [멀티 Pendant 검증](../validation/2026-12-08-m1-linux-multi-pendant.md) |
| HMI · Pendant 개선 | 구현 · 설정 속도 표시와 이동 햅틱 사용자 시험 완료 | Manual Control의 Pendant 설정에 다축 PV의 선택 비율과 축당 최대 요청 속도를 표시한다. 축·Loader의 유효한 이동 피드백이 유지되는 동안 햅틱을 갱신한다. 사용자가 [구현 커밋 `befe05d`](https://github.com/IlgonKo/DT-demo/commit/befe05d0f105b54cffe781b8f3b55aee2e9ee5da)의 속도 표시와 햅틱 시험 완료를 확인했다. 가상 환경의 HMI↔Pendant 전환 전 Servo Off 검증도 완료했다. [Servo·소스 전환 검증](../validation/2026-12-01-m1-soft-esc-servo-source-switch.md) |
| HMI 공통 프레임 · Omniverse 탭 | M1 후속 개선 · 사용자 수동 확인 | Omniverse 제목 옆에 Manual Control과 같은 Pendant 설정을 표시한다. 시스템 상태가 바뀌어도 상단 오른쪽 조작 위치를 유지한다. 하단은 높이를 고정하고 버튼을 수직 중앙, 메시지를 바 가운데에 배치한다. Fault 해제를 확인하면 이전 오류를 지우고 새 복구 결과를 표시한다. [HMI 사양](../design/orchestrator/modules/hmi-interface.md) · [커밋 `fc2f86f`](https://github.com/IlgonKo/DT-demo/commit/fc2f86ffc66c00dcd5a9428f3eaf3d8ac1866f09) |
| 축 Warning 해제 | M1 후속 개선 · 사용자 수동 확인 | HMI의 Fault 해제 또는 조작권을 가진 Pendant의 □로 요청한다. Ready에서도 Motion Server 제어권이 있고 유효한 피드백에서 Warning(B7)이 남은 축이 정지했으면 Reset을 보낸다. DT/Sync에 관계없이 해당 실제·가상 축을 대상으로 한다. [System Controller 사양](../design/orchestrator/modules/system-controller.md) · [커밋 `fc2f86f`](https://github.com/IlgonKo/DT-demo/commit/fc2f86ffc66c00dcd5a9428f3eaf3d8ac1866f09) |
| Pendant 다축 PV 진입 | M1 후속 개선 · Edge 사용자 운전 시험 완료 | PV가 아닌 대상 축만 전환하고, 대상 전체의 Mode Display가 PV(3)로 확인된 뒤 `move_vel`을 보낸다. 전체가 이미 PV이면 바로 속도를 지령한다. 전환 거절·확인 시간 초과 시 공통 Stop·Fault로 처리한다. Windows와 Edge Docker에서 단위 시험 118개가 통과했다. [DT-TD-006](../TD/details/TD-006-redundant-pv-mode-request.md) · [커밋 `5ec352b`](https://github.com/IlgonKo/DT-demo/commit/5ec352b8ff4ff5a9a466448eb360020f0f192db6) |
| 수동 운전 설정 | 구현 · 단위 시험 통과 | HMI에서 축별 PP 목표와 지령 속도를 입력한다. Pendant 다축 PV는 S/W Limit 접근에서 감속·정지를 두 단계로 적용하며 Sync는 실제축을 기준으로 같은 속도를 양쪽에 전달한다. `.env`로 PV 기준 속도·감속/정지 조건, PP·Homing·Loader·Servo On·State Alignment 타임아웃을 설정한다. [수동 운전 사양](../design/orchestrator/modules/manual-controller.md) |
| Diagnostics · Motion Server 재시작 | 구현·수동 시험 완료 | 계획·복구 재시작과 운전 복구는 사용자 수동 시험에 포함했다. 기본 15초 대기, 서버·버스 상태 조회 및 재시작 결과 처리는 단위 시험으로 검증했다. [HMI 사양](../design/orchestrator/modules/hmi-interface.md#diagnostics의-motion-server-재시작) |
| DT ↔ 실축 상태 연동 | M3 · 설계 및 통합 검증 예정 | DT의 충돌 검출·해소를 DT Demo에 전달하고 Sync에서 실축 정지와 복구를 확인한다. 실축 이상 발생·해제는 대응하는 DT 축에 표시한다. |
| PDO 확인 · M2 | 혼합 버스와 HMI 검증 완료 | 혼합 버스에 연결된 Device Setup에서 실제·가상 X·Y·Z의 RxPDO·TxPDO Assignment와 Mapping이 모두 일치함을 확인했다. 태블릿·모바일 브라우저에서 축 선택과 일치·불일치 표시를 검증했다. |
| State Alignment · M2 | 정상 정렬 사용자 수동 시험 완료 · 2026-12-10 | Edge에서 가상 X·Y의 PP 요청 후 약 190 ms 뒤 `move_abs`가 전달됐다. 가상 Loader 출력 지령과 가상 X·Y Servo Off 응답(`0x8023`)도 확인했다. DT에서 실제 Loader 초기 복귀 중 공통 Stop 동작은 단위 시험으로 검증했고 장비 시험은 남아 있다. [State Alignment 사양](../design/orchestrator/modules/device-manager.md#state-alignment) |
| Jog 정지 | 구현·자동 검증 · Edge 적용 | Jog Stop 응답 상한을 700 ms로 늘렸다. Sync Jog 기동이 부분 실패하면 일반 Stop 한 건으로 전체 축을 정지한다. [DT-TD-007](../TD/details/TD-007-jog-start-fault-stop.md) |
| HMI 공통 자릿수 | 구현·브라우저 검증 · 컨테이너 반영 전 | 위치 표시 3자리·직접 입력 2자리, 속도와 가감속도 표시 2자리·직접 입력 1자리. 원본 티칭값과 미편집 파라미터의 정밀도를 유지한다. [HMI 사양](../design/orchestrator/modules/hmi-interface.md#위치속도가감속도-공통-자릿수) |
| M2 Recipe·Auto Setup | 변경본 Edge 배포 · 운전 시험 전 | 초기 위치와 P1~P10에서 X·Y·Z와 Loader1·2 목표를 함께 저장한다. 기존 저장본은 다시 저장하기 전까지 보존한다. [Recipe Manager](../design/orchestrator/modules/recipe-manager.md) |
| M2 HMI·Pendant | 구현·Edge 배포 · 일부 장비 확인 | HMI Manual↔Auto 전환, P1~P3 티칭, Pendant 2에서 저장·약진동 2회·티칭 종료를 확인했다. 다섯 모드 및 Auto 키, LED·햅틱의 전체 장비 시험이 남았다. [키 매핑 V8](../design/orchestrator/assets/dualsense-button-map.png) |
| M2 Auto·Repeat | 변경본 Edge 배포 · 운전 시험 전 | 최대 20행 순차 실행, 포인트별 축·Loader 병렬 이동, 전체 도달 후 Dwell, 전환 시 마지막 상태 유지와 Recipe 간 대기. [Auto Controller](../design/orchestrator/modules/auto-controller.md) |
| M2 PP 완료 판정 | TD-059 연동 · 단위 시험 통과 | Motion Server의 축별 `motion_idle`, B8·B10과 위치 오차를 확인한다. [DT-TD-009](../TD/details/TD-009-auto-pp-settling.md)는 Sync에서 실제 초기 복귀 이동부터 최종 정상 종료까지 재검증 후 판정한다. |
| M3 FMU 통합 | 계획 · 2027년 1월 말 목표 | ovFMI 실행 환경 확인, 단일 축 FMU 통합, Soft ESC 양방향 중계, Time Gear 및 DT의 실제 장비 Fault 표시를 검증한다. |

Pendant 속도 표시·햅틱의 검증 기준은 `befe05d`다. 이 커밋 기준으로 단위 시험 93개와 HMI JavaScript 구문 검사가 통과했다. 현장 적용 버전과 통합 결과는 시험별로 기록한다.

이전 진행 기록의 참조 커밋은 Soft ESC `e8ad0b9`, Motion Server `eff4d12`다. 시험에 실제 사용한 버전 조합과 RF별 검증 결과는 DT Demo 통합 검증 기록에 남긴다.

### 3.2 조정 일정

| 기간 | 작업 | 완료 목표 | 상태 |
|---|---|---|---|
| 11/27~30 | 기반 통합·Device Manager | 준비된 Motion Server + Soft ESC에서 가상 축·Loader와 운전 경로 확인 | 가상 시험 완료. 혼합 환경 결과는 M1 수동 인수에 반영 |
| 12/1~4 | M1 Device Setup·복구 | 매핑과 피드백 조회, Sync 준비 상태·거절 사유, HMI 초기화·복구 경로 | 구현 완료. 혼합 장비 사용자 시험 완료 |
| 12/7~9 | M1 가상 회귀 | 최신 HMI·Pendant, 두 Loader·공통 Stop, Motion Server 재시작·재연결, 시험 기록 | 단위 시험과 운영 수동 회귀 완료 |
| 12/8~11 | M1 Docker 전환 | Windows Docker 선행 검증, Edge #1 Docker 배포와 실제 DualSense 시험 | 12/8 Edge #1 배포, LAN·TCP·UDP 및 멀티 Pendant 시험 완료 |
| 12/8 | M1 Omniverse Follow | X·Y·Z와 Loader1·Loader2의 상태 수신과 USD 모델 추종 | 사용자 수동 시험 완료 |
| 12/8 | M1 HMI Omniverse 탭 | 운영 뷰어, 카메라 조작과 다시 불러오기 통합 | Edge #1 배포와 실제 Galaxy Tab S8 Ultra 터치·재연결 사용자 확인 완료 |
| 12/8 | M1 Parameter Sync | 실제·가상 X·Y·Z의 8개 항목 양방향 적용·읽기 검증과 별도 Parameter Save 확인 | 사용자 동기·Save 시험 완료 |
| 12/8 | M1 수동 인수 | 혼합 버스 DT/Sync 운전·정지·복구, Omniverse Follow, Parameter Save, 갤탭·Pendant 최종 회귀 | 사용자 수동 시험 완료 |
| 12/10 | M1 인수 후 개선 | HMI 공통 프레임·Omniverse 탭, 축 Warning 해제, Pendant 다축 PV 진입 | 구현·사용자 확인 완료 |
| 12/14~18 | M2 Recipe·Auto | 티칭, Recipe, Auto Setup, 단일 사이클·Repeat | 12/17 Edge 배포 완료. 최신 전환 순서의 DT·Sync 시험 진행 예정 |
| 12/16~24 | M2 설정 작업 | PDO 조회·비교 검증, State Alignment 통합 | PDO 비교·정상 정렬 확인 완료. 실제 Loader 복귀 중 Stop 시험 남음 |
| 12/24 | M2 중간 점검 | DT Auto 단일·반복, Sync Test_01 정상 종료, 설정 기능 확인 | 중간 검증 목표. DT-TD-009 결과 기록 |
| 12/28~30 | M2 전체 검증 | DT/Sync 다중 Recipe, 정지·복구, Manual·Device Setup·Omniverse Follow 회귀 | M2 인수 목표 |
| 2027-01-04~08 | M3 호환성 확인 | FMU·ovFMI·Omniverse 버전과 단일 축 기준 동작 확인 | 검증 결과로 1월 잔여 일정 산정 |
| 2027-01-11~22 | M3 단일 축 연동 | FMU 실행, USD/PhysX 연계, Soft ESC 양방향 중계, PP·Stop/Fault | 목표 구간 |
| 2027-01-25~29 | M3 Time Gear 및 통합 검증 | 기준·감속·가속, 통신 주기·정지·복구 계측, DT 모델의 실제 장비 Fault 발생·해제 표시 확인 | 1월 말 목표 |
| 2027년 1월 | M3 DT ↔ 실축 상태 연동 | 충돌 감지·전달, 모드별 Stop·Fault·복구, 실축 이상 발생·해제의 DT 표시 | Omniverse 담당자와 상세 일정 조율 |

실장비 일정이나 Omniverse 계약이 늦어지면 준비된 환경의 개발·검증은 이어가고, 해당 통합 시험은 미완료로 남긴다. 겹치는 날짜는 협의·구현·검증 목표 구간이며 공수와 담당자 가용성에 맞춰 조정한다.

### 3.3 1번 아이템의 완료 조건

- 공통 Command/Event/State 모델과 상태 소유자, 비동기 실행·취소·Stop/Fault 처리 계약을 문서화한다.
- 실제·가상 장치 식별자, 축/IO 매핑, DT/Sync Routing 및 Pairing 관계를 정리한다.
- 현재 Motion Server API의 연결, Heartbeat, Feedback, 제어권, 명령·응답·오류와 재연결 동작을 확인한다.
- 기반 패키지에서 지원하는 기능과 잔여 Gap을 구분하고, Core 구현에 사용할 인터페이스 기준을 기록한다.

## 4. M1 Acceptance Criteria

### 4.1 수동 시험 결과

| 항목 | 확인 범위 |
|---|---|
| 가상 DT 및 Device Setup | 가상 PP·Jog/PV·Servo·Homing, 두 Loader, WebSocket·Pendant 입력 복구, 실제·가상 매핑과 Sync 차단 사유를 확인했다. |
| 혼합 DT/Sync·복구 | 실제·가상 운전 경로와 모드별 Stop, Motion Server 재연결·재시작, 축 Fault 해제 및 차단 장치 정지를 사용자 수동 시험에 포함했다. |
| 파라미터·Omniverse | 8개 항목의 Parameter Sync·Save와 실제 Omniverse UDP 상태 추종을 사용자 수동 시험에 포함했다. |
| 운영 HMI·Pendant | Edge #1 Docker에서 두 Pendant의 ID 고정과 재연결을 확인했다. 갤탭 터치·영상 재연결과 Pendant의 LED·햅틱 및 입력 단절 복구는 사용자 수동 인수에 포함했다. |

M1 Device Setup에서 현재 매핑을 조회하고 Parameter Sync·Parameter Save를 조작한다. 매핑 변경은 시험별 JSON에서 한다. 운영 중 매핑 편집·저장 화면의 필요성은 시험 구성 변경 빈도를 확인해 M2에서 검토한다.

### 4.2 완료 기준

- [x] 기존 TCP API 연결/Heartbeat/Feedback 및 제어권 획득·반납을 가상 통합 시험에서 확인했다. [가상 X 검증](../validation/2026-11-27-virtual-x1-manual.md)

- [x] Init/Ready/Running/Fault, 공통 Stop, HMI의 명시적 초기화·Fault 복구. 운전 중 Motion Server 단절, 재연결 후 모드 유지, 새 제어권 요청과 자동 재개 방지.

- [x] Servo, 단축 Jog, 다축 PV 및 거리 기반 속도 제한, HMI PP, Homing

- [x] HMI/Pendant 선택 및 입력 처리. HMI HTTP 접수·거절과 WebSocket 전체 상태(기본 100 ms), 재연결과 갱신 중단 시 조작 정책

- [x] Device Setup에서 적용 매핑, 장치별 피드백 유효성·정지·Fault, Sync 전환 차단 대상과 사유를 확인한다. 가상 전용과 혼합 구성을 모두 검증한다.

- [x] 실제·가상 X·Y·Z에서 PP/PV 공통 8개 항목을 읽고 양방향으로 적용·읽기 검증한다. 대상은 정방향·역방향 최고속도, PP 가속도·감속도, S/W Limit 하한·상한, Jog Low·High 속도다. 필수 항목을 확인할 수 없는 시험에서는 쓰기 전 선택 축의 전체 적용이 차단되고 HMI에 사유가 표시되는지 확인한다. HMI의 별도 Parameter Save와 저장 결과를 확인한다.

- [x] Galaxy Tab S8 Ultra(2960×1848) 가로 화면과 소형 세로 화면에서 고정 프레임과 Manual·Device Setup·Diagnostics 작업 화면을 확인한다. Diagnostics의 Motion Server 계획·복구 재시작, 접수 후 기본 15초 대기와 서버·버스 각각 1회 조회, 재시작 결과와 축 Fault의 별도 표시, 재연결 후 모드·제어권 정책을 검증한다.

- [x] DT/Sync Routing, 실제/가상 상태 독립 관리. 매핑 누락 시 전송 전 전체 거절. 전송한 Sync 지령의 전체 거절·일부 접수·접수 미확인 시 공통 Stop 및 Fault

- [x] Sync PV에서 사용자 설정으로 생성한 같은 목표 속도가 실제·가상 측에 전달되는지 확인한다. 장치 한계에 따른 거절·일부 접수·응답 미확인은 단위 시험으로 재현하고, 혼합 버스에서는 정상 지령과 양쪽 피드백을 계측한다.

- [x] 운전 중 무효 피드백 또는 필수 피드백 누락 시 현재 모드 대상 전체 공통 Stop 및 Fault. Loader 양단 센서 OFF는 유효한 끝단 미감지로 처리

- [x] 가상 환경과 실제·가상 혼합 환경에서 수동 Loader의 Load/Unload, 끝단 센서와 밸브 출력 유지 및 공통 Stop을 확인한다.

- [x] 혼합 환경에서 HMI·Pendant로 DT의 가상 전용 동작, Sync의 실제·가상 동작과 독립 피드백을 확인한다. 공통 Stop은 DT에서 가상 전체, Sync에서 실제·가상 전체에 적용한다. 축은 유효한 B8=0, Loader는 공통 Stop 후 두 DO OFF로 정지를 확인한다. 일반 상태·Sync 진입의 Loader 정지는 두 DO OFF 또는 단일 방향 DO와 해당 끝단 DI만 ON일 때 인정한다. 기본 2초의 Stop 정지 확인 제한을 검증한다.

- [x] 수동 운전에서 Omniverse의 가상 X·Y·Z와 Loader1·Loader2 및 밸브 Follow를 확인한다. 상태 수신을 재개하면 최신 상태를 반영하는지 검증한다.

- [x] HMI Omniverse 탭의 실시간 영상, 카메라 입력과 뷰어 재연결 경로를 검증하고, Edge #1에 배포해 사용자 동작 확인을 받았다. [Omniverse 탭 검증](../validation/2026-12-08-m1-omniverse-hmi-tab.md)

- [x] 실제 Galaxy Tab S8 Ultra에서 Omniverse 탭의 터치 조작과 영상 재연결을 확인한다.

- [x] Windows Docker에서 `DT_PENDANT=0`으로 HMI LAN·Motion Server TCP·Omniverse UDP의 선행 검증을 완료했다. 운영 수동 회귀는 Edge #1 Linux Docker에서 확인했다.

- [x] Ubuntu Edge #1 Docker 배포, HMI LAN·Motion Server TCP·Omniverse UDP 송신 및 멀티 Pendant 시험을 완료했다. 연결 순서 변경과 장치 ID 유지, 실행 중 자동 재연결을 확인했다. [검증 기록](../validation/2026-12-08-m1-linux-multi-pendant.md)

- [x] Ubuntu Edge #1 Docker에서 LED·햅틱과 Jog/PV 동작 중 입력 단절 시 정지, 재연결 후 새 입력에 따른 이동은 사용자 수동 시험 완료로 기록했다.

가상 단독·자동 시험 결과와 사용자 수동 인수 결과를 함께 반영했다. [M1 수동 인수 기록](../validation/2026-12-08-m1-acceptance.md)

### 4.3 M1 완료 판정

**2026-12-08 완료.** 사용자가 네 가지 잔여 항목의 수동 시험 완료를 확인했다. 기존 가상 통합·자동 검증과 운영 환경 확인을 함께 반영했다. [M1 수동 인수 기록](../validation/2026-12-08-m1-acceptance.md)

시작 오류 출력은 [DT-TD-001](../TD/details/TD-001-startup-error-output.md)과 [DT-TD-004](../TD/details/TD-004-docker-startup-error-output.md)에서 관리한다. State Alignment 중단 조건과 Recipe·Auto는 M2에서 검증한다. Omniverse 충돌 감지·실축 전달과 실축 이상 상태의 DT 반영은 M3에서 검증한다.

## 5. M2 Acceptance Criteria

### 5.1 확인한 결과

| 근거 | 확인 범위 | 판정 |
|---|---|---|
| 변경본 단위 시험 | Auto 관련 28개를 포함해 전체 148개 통과. 20행 순차 실행, HMI·Pendant 등록, 기존 파일 호환, 축과 양쪽 Loader 도달 대기, 전환과 반복을 확인했다. | 장비 검증 전 |
| 기존 배포본 단위 시험 | [Auto 관련 25개](../../tests/unit/test_auto.py)를 포함해 전체 145개 통과. Sync 양쪽의 준비·끝단 확인, P1 묶음 지령, 복귀 없는 전환, 동시 Load 허용, 개별 센서 충돌, Stop·단절 처리를 시험했다. | 코드 검증 완료 |
| Edge #1 변경본 배포 | 컨테이너 교체 후 20행과 `Test_01` 5점, 두 Loader 초기값, Motion Server 연결·유효 피드백, Omniverse 송신을 확인했다. 기존 Recipe와 Auto Setup 파일의 SHA-256은 교체 전후 동일하다. 가로 1480·1280px와 세로 390px의 브라우저 시험에서 포인트별 목표 편집과 20행 선택·스크롤을 확인했다. | 배포 확인 완료 · 실장비 운전 시험 전 |
| Edge #1 기존 배포 | [`c4ed170`](https://github.com/IlgonKo/DT-demo/commit/c4ed170f15d69075e0caf07047ac9eca638f931e)과 실행 컨테이너의 Auto Controller 및 HMI 파일이 일치한다. HMI 접속, Motion Server 연결·유효 피드백과 Omniverse 상태 송신을 확인했다. | 배포 확인 완료 |
| 현장 조작 | HMI에서 Manual↔Auto 양방향 탭 전환과 Sync 선택, Auto Setup 현재 위치 저장을 확인했다. P1~P3 등록 후 Pendant 2의 △ 길게 누르기로 저장하고 약진동 2회와 티칭 종료를 확인했다. | 해당 조작만 확인 |
| 변경 전 Sync 운전 | `Test_01` 단독, Repeat ON에서 HMI에 완료 6회와 중단 완료가 표시됐다. 당시에는 전환 때 Z축이 초기 위치로 복귀했다. | 이전 순서의 운전 기록. 최신 순서와 Repeat OFF 정상 종료는 별도 확인 필요 |

**현재 시험 기준**은 기존 Loader1 지정 방식으로 저장된 `Test_01`의 저장본이다. 12/17 Edge 확인 시 사용 점은 P1~P5였다. 재시작 시 저장 파일은 유지되며 조작권·제어권, 실행 목록과 Repeat는 다시 설정한다. 새 형식에서 P1~P5의 Loader1 Load·Loader2 Unload 및 두 초기 목표 Unload를 먼저 확인한다.

### 5.2 Recipe·티칭 및 조작 장치

아래 체크란은 항목에 적힌 장비 시험을 모두 마쳤을 때 완료로 표시한다. 부분 확인 결과는 5.1에 기록했다.

- [x] Edge 컨테이너 재생성 전후 Auto Setup과 `Test_01`의 저장 파일이 동일하고 HMI가 두 파일을 오류 없이 불러오는지 확인했다.
- [x] 공통 프레임의 Manual↔Auto 전환과 해당 탭 이동, Auto Setup 현재 위치 등록·저장, Pendant 2의 티칭 저장·종료를 현장에서 확인했다.

- [ ] Recipe별 JSON 저장·불러오기, 이름·설명·포인트별 Loader1·2 목표, P1~P10 티칭·편집, 사용 개수 1~10, 축별 PP 속도 기본값·포인트별 속도 변경값 및 Dwell. Recipe 편집·저장·실행에서 가감속을 제외하고 드라이브 설정이 유지되는지 확인한다. 저장 개수에는 별도 상한을 두지 않는다.

- [ ] Pendant 없이 HMI Jog 및 PP 절대위치 이동 후 각각 현재 위치를 등록한다. 화면 전환 시 Recipe와 대상 포인트가 유지되고, 이동만으로 등록되지 않으며, DT는 가상, Sync는 실제 장치의 X·Y·Z 좌표와 Loader1·2 끝단이 함께 기록되는지 확인한다. 끝단 미확인 시 이전 등록값이 모두 유지되어야 한다.
- [ ] Manual Control과 Omniverse 탭에서 [Pendant 설정바](../design/orchestrator/modules/hmi-interface.md#m2-pendant-설정바)의 다섯 모드를 순환한다. 단축 대상은 단축 Jog에서만, 선택한 Recipe 번호·이름은 다축 PV에서, 대상 포인트는 다축 PV 티칭 중에만 보이는지 확인한다. 모드별 표시 항목, 설정바 높이와 작업 영역 위치 유지, 이전 선택값 보존을 확인한다.
- [ ] [M2 라이트바와 햅틱](../design/orchestrator/modules/pendant-interface.md#led와-햅틱)을 검증한다. 두 라이트바의 Teaching 분홍 점등·Auto Ready 초록 점등·Running 초록 1초 점멸과 경보 우선순위를 확인한다. 조작권 보유 Pendant에서만 티칭 진입·등록·저장과 Auto Start·전체 정상 완료의 진동 세기·시간·횟수를 확인한다.
- [ ] Manual·Teaching에서 축과 Loader의 이동 진동을 유지하고 Auto에서는 연속 진동을 차단한다. Dwell·Loader 이동 중 초록 점멸 유지, 개별 Recipe·반복·Stop·실패 시 정상 완료 진동 없음, 새 축 Fault 강진동 우선 처리를 확인한다.
- [ ] Pendant 다축 PV에서 ×로 저장 Recipe를 선택하고 △ 1초 이상으로 티칭을 시작한다. 티칭 중 ×로 P1~P10 순환, △ 1초 미만 입력으로 위치 등록(성공 햅틱 1회), 1초 이상 입력으로 Recipe 저장(성공 햅틱 2회)을 검증한다. 시작 버튼을 유지해도 저장되지 않으며 다시 길게 누르면 위치 재등록 없이 저장 성공 후 티칭을 종료하는지 확인한다. 저장 실패 시 성공 햅틱 없이 티칭과 편집 내용을 유지한다. Manual Control의 Teaching 그룹에 대상·등록값·현재값·결과가 실시간으로 반영되고, HMI의 티칭 종료 시 편집 내용을 유지한 채 Recipe 화면으로 복귀하는지 확인한다.
- [ ] 티칭 중 조작권을 가진 Pendant에서 저장한 경우와 종료 후 HMI에서 저장한 경우 모두 Recipe를 다시 불러와 비교한다. 위치 등록·HMI의 티칭 종료만으로는 저장되지 않고, 저장 시 현재 좌표가 재등록되지 않으며, 저장 실패 시 기존 저장본과 편집 내용이 유지되는지 확인한다. 단축 Jog에서는 Pendant 티칭을 차단하고 기존 △ Homing을 유지한다. HMI Jog·PP 티칭은 별도로 검증한다.
- [ ] Device Setup → Auto Setup에서 X·Y·Z축별 초기 위치(직접 입력·현재 위치 등록)와 Loader1·2 목표, 복귀 PP 속도를 저장하고 다시 조회한다. Recipe를 바꿔도 공통 설정이 유지되고 복귀 시 드라이브별 기존 가감속이 적용되는지 확인한다.

### 5.3 Auto·Repeat 및 복구

- [ ] **우선 시험 · [DT-TD-009](../TD/details/TD-009-auto-pp-settling.md)** — DT에서 순서를 확인한 뒤 Sync에서 `Test_01` 단독·Repeat OFF로 실제 초기 복귀 PP가 포함된 한 사이클을 기록한다. P1~P5 축·Loader 목표 확인 → 전체 초기 복귀·두 Loader 초기 목표 확인 → 전체 Servo Off → Ready까지 지령 거절 없이 완료되고 전체·해당 행이 각각 1회인지 확인한다.
- [ ] 조작권이 있는 Pendant에서 Ready·L2 해제·스틱 중립 조건으로 터치패드를 눌러 단축 Jog → 다축 PV → State Alignment → Parameter Sync → Auto → 단축 Jog 순환과 HMI 동기화를 검증한다. Auto 진입만으로 Servo On·Start가 실행되지 않고 Running 중에는 전환되지 않아야 한다.
- [ ] Auto 운전 중 조작권이 있는 HMI·Pendant의 연결 단절을 각각 시험한다. 후속 지령·반복 취소, 공통 Stop, 정지 확인 후 Servo Off 및 재연결 후 조작권 재선택·새 Start를 검증한다. 비보유 장치의 단절은 기존 운전에 영향을 주지 않아야 한다.
- [ ] Manual/Auto 전환 시 조작권과 표시가 유지되는지 확인한다. Auto·Ready에서 현재 조작자만 실행 목록·Repeat·Start를 요청하고, Running 중에는 설정 변경·조작권 전환·재시작이 거절되며 모든 장치에서 공통 Stop이 가능한지 검증한다.
- [ ] [Pendant Auto 기본 키](../design/orchestrator/modules/pendant-interface.md#m2-auto-조작)로 1~20행 순환과 각 행의 Recipe 선택·해제, Repeat 토글, △ 1초 이상 Start, ○ Stop, □ Fault Reset과 HMI 표시를 검증한다. 빈 목록·짧은 △ 입력·수동 조작 입력으로 운전이 시작되지 않는지 확인한다.
- [ ] DT·Sync에서 HMI와 Pendant 각각 L2 없이 Auto Start를 요청한다. 대상 축 전체의 Servo On 확인 전에는 준비 이동을 시작하지 않고 Recipe 전환 및 Repeat ON 구간에는 Servo On을 유지한다. Stop 시 복귀 이동 없이 전체 정지 확인 후, Repeat OFF 정상 완료 시 전체 초기 복귀 확인 후 Servo Off를 요청하고 전체 Off 확인 후 Ready로 전환하는지 검증한다.
- [ ] 새 Auto Start와 최종 정상 종료 시 X·Y·Z 동시 복귀와 Z축 초기 위치 도달 직후 두 Loader의 설정 끝단 복귀를 확인한다. 이미 목표에 있는 장치는 지령을 생략한다.
- [ ] 마지막 Dwell 직후 축·Loader 상태를 유지하고 Recipe 간 대기시간(기본 1.0초, 0.0~10.0초, 0.1초 단위) 후 다음 P1 목표를 적용한다. 목록 내 전환과 Repeat 순환에서 불필요한 Unload·재Load가 없는지 확인한다.
- [ ] P1~PN에서 변경된 축과 Loader가 함께 출발하고 DT는 가상, Sync는 실제와 가상 전체가 목표에 도달해 정지한 뒤 Dwell이 시작되는지 확인한다. Loader만 이동하는 점, 동시 Load, 지연·이탈·시간 초과와 Stop을 포함한다.

- [ ] DT/Sync에서 1~20행 순서와 행별 완료 횟수, 빈 행 건너뛰기, 중복 Recipe, 20행에서 첫 선택 행으로의 Repeat 및 최종 복귀를 확인한다.

- [ ] Repeat OFF에서 목록 한 번, ON에서 목록 무한 반복을 확인한다. 정상 완료한 Recipe마다 전체·실행 순서별 횟수를 집계하고 Stop 이후의 완료 보고는 제외한다.

### 5.4 Device Setup·Omniverse 및 전체 회귀

- [x] 혼합 환경에서 Device Setup의 실제·가상 X·Y·Z RxPDO·TxPDO Assignment와 Mapping을 조회하고 구성별 일치 여부를 확인했다.

- [x] 실제 위치 기준 가상축 PP 및 Loader State Alignment. 가상축 Servo On, PP 전환 대기 후 이동, 정렬 후 가상축 Servo Off를 사용자 수동 시험과 Motion Server 로그로 확인했다.
- [ ] DT 정렬 중 실제 Loader 초기 복귀에 대한 공통 Stop과 정렬 실패를 장비에서 확인한다. 이 경로의 단위 시험은 통과했다.

- [ ] 자동 운전에서도 M1의 Omniverse Follow가 동작하는지 회귀 검증한다.
- [ ] Manual·Device Setup 전체 회귀. DT에서 Auto 단일 사이클과 Repeat를 먼저 검증한 뒤 실장비 Sync Auto를 검증한다.

## 6. 시험 전략

- **L1 단위 검증** — Orchestrator 내부의 상태·라우팅·오류 처리 등을 확인한다. 필요한 경우 Mock Interface를 사용한다.
- **L2 첫 통합 시험** — 사용자가 준비한 Motion Server + Soft ESC 구성에서 실제 TCP API와 가상 장치 동작을 검증한다. 사용자 설명 기준 실제 축은 미연결 상태다. Motion Server Mock Backend는 필요 시 별도 검증에 사용한다.
- **L3 실제·가상 혼합 시험(M1)** — Motion Server + Soft ESC + 실제 장치에서 DT/Sync 수동 동작, Loader, 모드별 정지와 피드백을 검증한다. 물리 시험은 장비 안전 절차에 따라 진행한다.
- **Omniverse 수동 연동 시험(M1)** — 가상 DT 조작으로 축·Loader Follow를 검증하고 혼합 환경에서는 Sync 중 가상 상태를 추종하는지 확인한다.
- **전체 데모 시험(M2)** — M1 구성에서 자동 운전과 Omniverse Follow 회귀를 검증한다.

### L2 가상 환경 수동 운전 검증 범위

1. **가상 X 단축 연결** — 기존 Motion Server TCP API의 연결·Heartbeat·피드백과 HMI의 제어권 획득·반납을 확인한다. HMI에서 Servo·Homing·Jog·PP, Pendant에서 Trigger Servo·단축 Jog·선택 축 Homing을 시험한다. 두 조작 소스의 선택·전환과 비선택 소스의 일반 지령 거절을 확인한다.
2. **정지·복구** — HMI와 Pendant의 공통 Stop, Stop 후 유효한 가상축 B8 피드백, Ready/Fault 전이와 자동 재실행 금지를 확인한다. HMI WebSocket 갱신 중단과 복구 시 조작 정책도 시험한다. HMI Jog 및 Pendant Jog/PV의 입력 단절 시 해당 동작이 정지하고, 복구 후 새 입력으로만 움직이는지 검증한다.
3. **가상 3축·Loader 확장** — 시험 구성에서 해당 장치가 확인되면 X·Y·Z 매핑, HMI 선택 축 PP, Pendant 다축 PV·속도 제한, HMI·Pendant Loader 양방향 이동과 끝단 피드백을 검증한다. Loader 공통 Stop의 시험에는 실제 장착된 가상 밸브·모델의 정지 출력 동작과 끝단 유지 조건 확인을 포함한다. 장치나 신호가 준비되지 않은 항목은 미검증으로 기록한다.

첫 연결에서는 준비된 환경의 가상축 매핑과 응답·피드백부터 확인한다. Omniverse 동작 추종은 M1 수동 연동에서, 실제 장치의 Sync는 M1 혼합 시험에서, Omniverse 충돌은 M3 통합 시험에서 검증한다.

가상 X 단축, 가상 3축 PP/PV, 가상 Loader 수동 운전의 L2 시험 결과를 기록했다. 가상 Loader는 HMI와 DualSense 양방향 이동, 끝단 센서·밸브 출력, X·Y·Z를 포함한 공통 Stop을 검증했다. [가상 Loader 검증 기록](../validation/2026-11-27-virtual-loader-manual.md)

### M1 인수와 M2 진행 순서

1. M1의 가상 DT·혼합 DT/Sync 수동 운전, Device Setup·복구 및 Omniverse Follow 통합 시험을 완료했다.
2. Edge #1의 포인트별 Loader·20행 변경본에서 DT 단일 사이클과 Repeat를 먼저 확인하고, Sync `Test_01`의 정상 종료를 기록해 DT-TD-009를 판정한다.
3. [Recipe 티칭](../design/orchestrator/modules/recipe-manager.md)과 [Auto](../design/orchestrator/modules/auto-controller.md) 장비 시험을 1~20행, 포인트별 Loader 조합, HMI·Pendant 조작 및 단절·복구로 확대한다.
4. State Alignment 중단과 Manual·Device Setup 회귀, Auto 중 Omniverse Follow를 확인한다.

## 7. 외부 의존성 및 Risk

- **M1 실장비**의 혼합 버스 운전·복구와 두 Loader 시험은 사용자 수동 인수로 완료했다.
- **M1 Omniverse Follow**의 운영 수신·USD 모델 추종 및 복구를 사용자 수동 인수로 완료했다.
- **M1 HMI Omniverse 탭**은 기존 운영 뷰어를 사용하며 브라우저에서 조작 화면과 영상 스트림에 접근한다. Edge #1 배포와 실제 갤탭 확인을 완료했다.
- **M1 Docker 전환**은 Edge #1 HMI LAN·Motion Server TCP·Omniverse UDP 송신과 Bluetooth DualSense 연결·재연결, 사용자 조작 시험을 완료했다.
- **M3 Omniverse Collision**은 담당자의 충돌 검출·해소 구현 일정에 맞춰 JSON 형식과 짧은 검출의 전달 기준을 정한 뒤 통합한다.
- **M2 설정 작업**은 PDO 비교와 명시적 State Alignment의 정상 경로를 확인했다. [Device Manager 사양](../design/orchestrator/modules/device-manager.md#state-alignment)의 자동 Pairing·Alignment 문구는 [시스템 사양 §9.1](../specifications/DT_Demo_System_Specification.md#91-공통-요청-조건)의 명시 요청 방식과 적용 시점을 구분해 확인한다. 현재 모드 전환만으로 실행하지 않는다.
- **후속 공통 인터락** — Z축 위치에 따른 X·Y 및 Loader 동작 제한은 추후 공통 인터락으로 다룬다. 이번 Auto 변경과 분리하며 적용 마일스톤은 미정이다.
- **M3 호환성**은 FMU·ovFMI·Kit/Isaac Sim과 대상 OS에서 실행 여부를 확인한 뒤 단일 축 중계·Time Gear의 공수를 산정한다.

## 8. Repository 및 관리

2026-11-27 합의에 따라 Orchestrator와 HMI는 DT-demo에 두고, Motion Server와 Soft ESC는 각각 기존 독립 Repository를 유지한다. 사양/설계/계획/검증 기록과 코드 변경을 함께 관리하며 외부 의존 버전을 기록한다. 이 계획은 기존 DT Demo 계획에 추후 반영할 검토 문서이다.

## 9. M3 / Phase 2 — ovFMI·Omniverse 통합, Soft ESC 중계, Time Gear 및 DT ↔ 실축 상태 연동

### 9.1 반영 근거와 결정 상태

2026-11-27 「ICEops 개발 주체 설명」 대화와 본 Planning 대화에 공유된 내용을 반영한다. M3는 12월 1차 데모 이후 기존 Festo CMMT-AS Drive FMU를 재사용하는 단계다. 단일 축 PP부터 통합 검증하고 2027년 1월 말을 목표로 한다.

| 항목 | 상태 | 계획 반영 |
|---|---|---|
| 12월 1차 데모 우선 완료 | 사용자 결정 | 조정한 M1/M2 범위와 완료 기준을 1~6장에 적용 |
| 기존 CMMT-AS FMU 재사용 | 기존 개발 자산에 대한 사용자 확인 | 실행 산출물·버전·변수·대상 OS 확인 후 사용 |
| ovFMI를 통한 FMU의 Omniverse 실행 및 물리 피드백 | M3 목표 | 대상 Kit/Isaac Sim 및 기존 FMU의 호환성을 먼저 확인하고 단일 축을 통합 |
| Soft ESC 양방향 중계 | M3 목표 | 실시간 제어 환경에서 받은 EtherCAT 지령을 Omniverse의 FMU로 전달하고 모델 피드백을 기존 제어 경로로 반환 |
| Time Gear | M3 목표 · 상세 설계 미확정 | 실시간 통신을 유지하면서 가상 모델 시간의 감속·기준·가속을 검증 |
| DT → 실축 | M3 범위 | Omniverse 충돌 검출·해소를 DT Demo에 전달하고 Sync에서 Motion Server를 통한 실축 정지와 수동 복구 검증 |
| 실축 → DT | M3 범위 | 실축 상태 이상과 실제 장비 Fault의 발생·해제를 논리 장치에 연결해 Omniverse에 표시 |
| 단일 축 PoC 약 1주 | 이전 assistant 잠정 추정 | 확약 일정이나 완료 기준으로 사용하지 않음 |

ICEops 등 타사 제품의 개발 주체·기능·공개 여부를 우리 구현의 검증 근거로 사용하지 않는다. 우리 데모의 차별점 검증은 실제 제어환경에서 Fieldbus/Device Profile을 거쳐 가상 장치를 구동하고, 같은 운전·Recipe의 가상 검증과 실제 적용을 연결하는 시나리오로 구체화한다. 경쟁 우위의 확정 판단은 비교 근거 확보 후 수행한다.

### 9.2 Phase 1과 M3의 목표

| 구분 | Phase 1 — 12월 1차 데모 | Phase 2 — M3 |
|---|---|---|
| 동작 계산 | Soft ESC 측 모델 실행. M1부터 Omniverse가 가상 상태 추종 | Omniverse에서 ovFMI로 기존 Drive FMU를 실행하고 PhysX와 계산·피드백 책임을 정의 |
| 제어 경로 | Motion Server + Soft ESC + Orchestrator | 실시간 제어 환경(Motion Server/EtherCAT) ↔ Soft ESC ↔ Omniverse(ovFMI/FMU) |
| 운전 기능 | M1 Manual·Parameter Sync·Parameter Save, M2 Auto·Recipe·State Alignment 및 PDO 조회·비교 | 같은 제어 경로의 단일 축 PP와 물리 상호작용 검증부터 시작 |
| 시간 | 기존 실시간 운전 기준 유지 | 실시간 통신은 Wall-clock으로 유지하고 Time Gear로 모델 Simulation Time을 조절 |
| 장치 상태 연동 | 가상 장치 Follow 및 Auto 회귀 | DT 충돌 감지·실축 전달과 실축 이상 상태의 DT 표시 |
| 완료 판단 | M1 수동 DT/Sync와 M2 전체 데모 완료 기준 | 단일 축 지령·피드백, Stop/Fault, Time Gear, 충돌 감지·실축 전달과 실축 이상 상태의 DT 반영을 통합 검증 |

M3 착수 시 ovFMI 실행 구성과 FMU·PhysX 간 모델 계산 및 피드백의 책임을 먼저 정한다.

### 9.3 선행 확인 및 개발 순서

M1의 연동 준비에서 실행 환경 정보를 확보하고, 1월에 아래 순서로 진행한다. M1 Omniverse Follow, M2 Auto와 Soft ESC 구성을 기준으로 중계·시간 연동을 검증한다. Omniverse 담당자와의 역할 분담·가용성은 착수 시 확인한다.

| 순서 | 작업 | 산출물 및 완료 기준 | 기존 잠정 공수 |
|---|---|---|---|
| P2-0 | 기존 FMU·실행 환경 확인 | FMU 파일/Commit, FMI 버전·방식, 변수 타입·단위·초기화·Reset, OS 바이너리, Kit/Isaac Sim 환경 및 실행 후보 호환성 표 | 미산정 |
| P2-1 | ovFMI에서 기존 CMMT-AS FMU 실행 | Omniverse에서 초기화·Step·종료와 기준 동작 재현, 실행 로그 | 0.5~1일 |
| P2-2 | USD/PhysX 연결 | 변수 매핑·단위·좌표계, 입출력 교환 순서 및 물리 피드백의 계산 책임 확정, 단일 축 검증 | 1~2일 |
| P2-3 | Soft ESC 양방향 중계 | 기존 Motion Server/EtherCAT 지령을 FMU에 전달하고 모델 상태를 피드백으로 회수한다. 단일 축 PP, Stop/Fault 및 재초기화 동작을 확인한다. | 2~3일 |
| P2-4 | Time Gear 구현·검증 | 시간 계약 및 배율별 재현성·오류·정지·통신 신뢰성 검증 | 별도 산정 |
| P2-5 | 실축 → DT | 실제 장치 매핑과 Motion Server 피드백으로 실축 이상 발생·해제 및 대응 DT 장치 표시를 확인 | 별도 산정 |
| P2-6 | DT → 실축 | 충돌 감지·전달과 Sync 실축 정지, 충돌 해소 및 작업자 복구 검증 | 별도 산정 |

P2-1~3의 공수는 앞선 대화의 조건부 추정이다. P2-0 결과를 바탕으로 호환성 검증, Time Gear와 DT와 실축 간 상태 연동를 포함해 M3의 담당·일정을 산정한다. ovFMI 버전·라이선스·지원 기능은 공식 자료와 실제 실행으로 확인한다.

### 9.4 Time Gear 검토 항목

사용자 제안은 제어환경·Fieldbus 통신을 실시간으로 유지하면서 Adapter가 FMU 쪽 진행 시간을 가속·감속하는 구조다. 배율은 `g = Δt_sim / Δt_wall`로 정의한다. 예를 들어 wall-clock 1 ms마다 모델 시간이 2 ms 진행하면 g=2다. 이는 통신 주기를 두 배 빠르게 만드는 기능과 구분한다.

| 시간 영역 | 설계 검토 원칙 |
|---|---|
| 제어환경 / EtherCAT / Heartbeat / Watchdog | Wall-clock 기준 유지. 통신 장애 판정을 배율로 늘이거나 줄이지 않음 |
| FMU / PhysX | 연결된 모델들이 같은 Simulation Time을 사용하도록 Step 주기·Substep·실행 순서 조율 |
| PP 명령 및 도달 피드백 | 모델의 위치·속도 피드백과 실제 완료 시점을 함께 검증. 배율에 따른 wall-clock 관측 속도 및 추종 오차 의미를 정의 |
| Recipe의 Dwell / 공정 Timeout | 어느 시계를 사용하는지 항목별 명시. 제어환경이 실시간인 상태에서는 전체 Recipe가 동일 배속으로 끝난다고 가정하지 않음 |
| 배율 변경 / Pause / Reset | 허용 시점과 상태 전이, 적분 상태·시간 연속성 및 재초기화 정책을 설계에서 확정 |
| 계산 성능 | 목표 배율을 감당하지 못할 때 Overrun 탐지·기록·처리 정책 정의 |

PP부터 검증하고, CSP/PV 등 연속 지령과의 시간 의미는 별도 검토한다. Phase 1의 실제·가상 동시 지령 운전(Sync)에는 비단위 배율을 적용하지 않는다. Phase 2도 실제 장치를 포함한 동시 운전은 g=1을 기본 검증 조건으로 두고, 가감속은 가상 장치 PoC에서 먼저 평가한다.

Time Gear 시험안은 g=1 기준선, g=0.5 감속, g=2 가속이다. 목표값은 제안이며 FMU·물리엔진의 안정적인 Step 범위와 성능 확인 후 확정한다. 각 조건에서 시뮬레이션 시간/실시간, 위치·속도·도달, Stop/Fault, 통신 Timeout, Reset 및 반복 결과를 기록한다.

### 9.5 현재 Architecture/API 작업에 반영할 경계

M1 Omniverse 계약 검토에서는 장치/운전 상태와 모델 실행 방식을 구분하고, Command/Event/State에 사용하는 Timestamp의 시계와 단위를 명시한다. Fieldbus/Device Profile Adapter, Behavior Model, FMU 실행기 및 Omniverse 연동부의 책임 경계를 기록한다. FMU 실행 위치 변경과 Time Gear 구현·검증은 M3에서 진행한다.

M3 착수 전 P2-0 호환성 표, 단일 축 시험 시나리오, 역할 분담 및 시간 계약을 검토한다. 이후 검증된 조합을 외부 의존 버전으로 기록하고 기존 시스템 사양서의 범위 변경은 별도 합의로 관리한다.

### 9.6 M3 Acceptance Criteria

- [ ] 대상 Omniverse 환경에서 ovFMI로 기존 CMMT-AS Drive FMU를 실행하고 초기화·Step·Reset 및 단일 축의 USD/PhysX 연동을 검증한다.
- [ ] 기존 Motion Server/EtherCAT 경로에서 Soft ESC를 거쳐 FMU에 단일 축 PP를 지령한다. 모델 위치·속도·도달 피드백이 같은 경로로 반환되고 제어 환경에서 완료가 확인된다.
- [ ] 같은 경로에서 Stop, Fault, 통신 단절 및 Reset 후 재초기화가 재현되고 실행 중 명령의 자동 재개가 방지된다.
- [ ] Time Gear의 기준·감속·가속에서 가상 모델 시간과 Wall-clock을 비교한다. EtherCAT 주기, Heartbeat 및 Watchdog은 Wall-clock 기준으로 동작하고 배율별 위치·도달·정지 결과와 Overrun을 기록한다.
- [ ] **충돌 형식 합의** — [Omniverse 담당자와 충돌 검출·해소](../design/orchestrator/modules/omniverse-interface.md#충돌-검출해소--m3)의 UDP 수신 포트, JSON 필드, 장치 이름 매핑과 짧은 검출의 전달·유지 기준을 확정한다.
- [ ] **구현** — Omniverse의 검출·해소 송신과 DT Demo의 수신·유효성 확인, 미수신·무효 상태의 HMI 표시, 모드별 공통 Stop·실행 취소·Fault 및 해소 후 명시 복구를 연결한다.
- [ ] **DT → 실축** — DT에서는 가상 대상만, Sync에서는 Motion Server를 거쳐 실제·가상 운전 대상 모두에 정지 지령이 전달되는지 확인한다. 실축 정지 피드백과 Fault 전환을 기록한다.
- [ ] **통합 시험** — 위치가 확인된 가상 축과 Loader 끝단부터 시작한다. DT·Sync의 Manual·Auto에서 충돌 시 정지, 해소용 단축 Jog 예외, 해소 후 작업자 확인과 Fault Reset, 자동 재개 금지를 검증한다.
- [ ] **실축 → DT** — 실제 축의 상태 이상 발생·해제가 대응 DT 축에 반영되는지 Motion Server 진단과 대조한다. 대상 이상 종류와 전달 형식은 M3에서 확정한다.
- [ ] 검증에 사용한 FMU·ovFMI·Kit/Isaac Sim·Soft ESC 버전, 설정, 실행 절차와 계측 기록을 남긴다.

## 10. 변경 이력

| 버전 | 일자 | 변경 내용 |
|---|---|---|
| v0.1 | 2026-11-25 | Architecture 및 통합 개발 목표 일정 초안 |
| v0.2 | 2026-11-26 | 기반 패키지 선행 진행 현황 반영, 1번 아이템 11/27 착수 및 11/30 확정 목표, 통합 준비 검토 추가. M1/M2 목표 유지 |
| v0.3 | 2026-11-27 | ICEops 대화 반영. 12월 M1/M2를 Phase 1로 정리하고 이후 기존 CMMT-AS FMU 재사용·Omniverse 물리 연동·Adapter 및 Time Gear 검토 계획 추가. 추정 공수와 미확정 설계 구분 |
| v0.4 | 2026-11-27 | Soft ESC 기반 패키지 완료와 Orchestrator 설계 문서화 현황 반영. 통합 검증과 구현 착수 상태 정리 |
| v0.5 | 2026-11-27 | 가상 축·Loader 수동 운전과 HMI 재연결 검증 반영. 독립 HMI Quick Stop을 범위에서 제외. 남은 M1 시험과 11/30(월) Omniverse 협의 재개 기록 |
| v0.6 | 2026-11-27 | M3에 ovFMI 기반 Omniverse FMU 통합, Soft ESC 양방향 중계, Time Gear 구현·검증을 추가. 목표는 2027년 1월 말 |
| v0.7 | 2026-11-30 | M1 Device Setup 조회 화면과 수동 DT/Sync 시험 준비도·완료 기준 추가. Omniverse Follow·Collision을 M2로 이동하고 단계별 일정과 장비·계약 의존성 조정 |
| v0.8 | 2026-11-30 | Omniverse Follow·Collision을 M1 수동 통합 완료 기준에 포함. M2에서는 자동 운전 중 회귀 검증 |
| v0.9 | 2026-11-30 | 가상 상태와 충돌 검출·해소의 양방향 UDP/JSON 전송 확정. 송신은 목적지 IP·포트, 수신은 로컬 포트 설정. 가상 축·Loader·충돌 상태의 `type`·`data` 패킷 형식 정의 |
| v0.10 | 2026-11-30 | M1 Omniverse 완료 기준을 축·Loader 동작 추종으로 조정. 충돌 검출·해소, JSON 형식 정의와 구현·검증을 M2로 이동 |
| v0.11 | 2026-12-02 | Parameter Sync·Parameter Save를 M1으로 분류하고 실제·가상 8개 항목의 전체 지원과 적용 전 차단 기준을 추가 |
| v0.12 | 2026-12-07 | `5bcd065` 기준 HMI·Pendant, Device Setup 편집, PV 제한·타임아웃 설정, Motion Server 재시작 정책을 반영하고 M1의 남은 통합 검증을 정리 |
| v0.13 | 2026-12-07 | 실제 장비의 Fault 발생·해제를 Omniverse에서 대응 DT 장치에 표시하는 기능과 통합 검증을 M3에 추가 |
| v0.14 | 2026-12-07 | Pendant 설정 속도 표시·이동 햅틱 사용자 시험과 PDO 조회·비교 검증을 기록하고 Galaxy Tab S8 Ultra를 기준으로 M1 잔여 시험 정리 |
| v0.15 | 2026-12-07 | Omniverse 화면 확인·조작용 HMI 탭과 DT Demo Docker 전환을 M1 일정·완료 기준에 추가 |
| v0.16 | 2026-12-08 | Windows Docker 선행 시험과 Edge #1 배포 순서, 플랫폼별 실행 스크립트 및 LAN HMI·TCP·UDP 검증을 기록하고 실제 Pendant 시험을 Edge #1 배포 기준에 반영 |
| v0.17 | 2026-12-08 | Edge #1 Docker 배포와 HMI·TCP·UDP 송신, 멀티 Pendant 및 갤탭 HMI 1 등록을 기록하고 Motion Server TD-052 실장비 검증을 연결 |
| v0.18 | 2026-12-08 | Omniverse 전용 탭 구현, 브라우저 시험, Edge #1 배포 및 사용자 동작 확인을 기록 |
| v0.19 | 2026-12-08 | 실장비 DT/Sync 운전·복구, Omniverse Follow, Parameter Save, 갤탭·Pendant 최종 회귀의 사용자 인수를 기록하고 M1을 완료 처리 |
| v0.20 | 2026-12-11 | M1 인수 후 HMI 공통 프레임과 Omniverse 탭 개선, 축 Warning 해제, Pendant 다축 PV 진입의 구현·검증 결과를 반영 |
| v0.21 | 2026-12-16 | M2 Pendant 5모드 순환과 Auto 조작 장치 단절 처리, Teaching·Auto LED와 햅틱, Auto 조작권 유지 및 Pendant 실행 목록·Repeat·Start 키 배정, 모드별 Pendant 설정바, Manual Control 티칭 그룹, HMI Jog·절대위치 및 Pendant 다축 PV 티칭, 양쪽에서 Recipe 저장, Recipe별 JSON 저장과 Loader 지정 및 가감속 제외, 최대 4개 순차 실행, Auto Setup의 축별 초기 위치·복귀 PP 속도, 세 축 동시 복귀와 Z축 클리어 후 두 Loader 동시 Unload, 자동 운전의 동시 Loading 금지, Repeat 토글 및 완료 집계 기준을 반영 |
| v0.22 | 2026-12-17 | M2 Recipe·티칭·Auto의 Edge 배포, TD-059 연동과 장비 확인 범위 기록. Load 후 P1 동시 이동, 전환 시 Z축 복귀 생략, 두 Loader의 동시 Load 허용을 반영하고 장비 재시험과 Omniverse 충돌 연동 작업을 구분했다. |
| v0.23 | 2026-12-17 | 초기 위치·경유점별 Loader 목표, 최대 20행 실행 목록과 전환 시 상태 유지 반영. 충돌 감지·실축 전달과 실축 이상 상태의 DT 반영을 M3로 확정 |

## 11. 기술 부채

각 항목의 요약과 상태는 [TD 항목 목록](../TD/README.md)에서 관리한다. 목록에서 항목별 상세 기록과 완료 기준을 확인할 수 있다.
