# DT Demo — Orchestrator Implementation Plan

**2026-11-27 | v0.6 | 가상 DT 수동 운전 검증 완료 · M3 목표 추가**
관련 문서: [DT Demo Overall 및 모듈 사양](../design/orchestrator/architecture.md), [Soft ESC Gap Analysis](https://chatgpt.com/space/page_03103215e4088191bbc5aaf06940a026).

## 1. Milestones

- M1: 2026-12-11 Manual Control + Omniverse Integration. DT/Sync, HMI/Pendant, 가상축 및 Loader Follow, Collision/Stop/Fault.

- M2: 2026-12-25경 Full Operation Integration. Auto, 최대 10개 포인트와 사용 개수를 지원하는 Recipe, Repeat, Parameter/PDO Pairing, State Alignment, 회귀 검증. 공휴일을 고려해 12/24 사전 검증 목표.

- M3: **2027년 1월 말 목표**. 기존 CMMT-AS FMU를 ovFMI로 Omniverse에 통합하고, Soft ESC를 통해 Omniverse와 실시간 제어 환경 사이에서 지령과 피드백을 양방향 중계한다. 단일 축 PP와 Time Gear를 통합 검증한다. [M3 완료 기준](#96-m3-acceptance-criteria)

M1과 M2는 12월 1차 데모(Phase 1), M3는 1월 FMU 연동 단계(Phase 2)다. M3의 세부 일정은 Phase 1 진행 상황과 ovFMI·FMU 호환성 확인 결과에 맞춰 정한다.

## 2. 역할 및 가용성

Omniverse만 별도 담당자. 사용자와 ChatGPT/Codex가 Orchestrator, HMI, Soft ESC 및 Motion Server 연동을 공동 진행한다. 사용자는 설계 결정 및 실제 장비 시험, AI는 접근 가능한 개발 환경에서 코드 분석/구현/자동화 시험/문서 지원, 디버깅은 공동 수행. AI의 독립 백그라운드 개발이나 별도 인력 투입을 가정하지 않는다. 가용 공수 미확정으로 일정은 목표이며 일부 주말 포함.

## 3. 진행 현황 및 통합 개발 일정

### 3.1 진행 현황 (2026-11-27 기준)

Soft ESC 기반 패키지는 사용자 확인에 따라 완료로 기록한다. Orchestrator의 상위 구조와 모듈별 운전 사양은 문서화했다. 장치 구성과 외부 인터페이스 계약은 통합 준비에서 확인한다. 기반 패키지 완료와 DT Demo 통합 검증은 각각 기록한다.

| 항목 | 현재 상태 | 근거 및 다음 작업 |
|---|---|---|
| Soft ESC 기반 패키지 | 완료 · 2026-11-27 | 사용자 확인. 준비된 Motion Server + Soft ESC 구성에서 가상 축·Loader I/O와 Edge #2 연동을 확인하는 작업은 DT Demo 통합 검증에 포함 |
| Motion Server 기반 패키지 | 내부 1.0 기준선 반영 · 가상 수동 API 검증 | 시험 서버 `ea7ed1e`에서 TCP·Heartbeat·피드백, 제어권, 축 지령, Loader I/O, Stop 및 Disable 경로를 확인했다. TD-043~046은 Motion Server 후속 작업으로 관리한다. |
| Architecture/API | Orchestrator 사양 문서화 | Overall·모듈별 책임과 명령/상태/Stop 정책을 정리했다. 가상 축·Loader는 Motion Server + Soft ESC로 시험했다. |
| 가상 축 수동 운전 | 구현·L2 검증 완료 | HMI의 Servo·Homing·Jog·다축 PP, DualSense 단축 Jog·다축 PV와 속도 제한, Jog 중 DualSense 단절·재연결을 시험했다. [X1 검증](../validation/2026-11-27-virtual-x1-manual.md) · [가상 3축 검증](../validation/2026-11-27-virtual-xyz-manual.md) |
| 가상 Loader 수동 운전 | 구현·L2 검증 완료 | HMI와 DualSense로 Load·Unload, 양 끝단 센서와 밸브 출력을 확인했다. 정상 완료 후 선택 출력을 유지하고 공통 Stop에서 두 출력을 해제한다. [Loader 검증](../validation/2026-11-27-virtual-loader-manual.md) |
| HMI 표시·상태 복구 | 구현·L2 검증 완료 | HMI 축 이름과 체크박스 배치를 정리하고 Loader의 현재 끝단과 공통 Stop 확인을 구분했다. WebSocket 갱신 중단·재연결, 마지막 값·수신 시각, 공통 Stop·전체 Servo Off, 이전 Jog 재개 방지를 검증했다. [HMI 검증](../validation/2026-11-27-hmi-state-reconnect.md) |
| Omniverse 연동 | 보류 · 11/30(월) 협의 재개 | 인터페이스 최종 협의 후 가상 상태 발행과 Collision 수신 구현·시험 일정을 재검토한다. |
| M1/M2 통합 검증 | 가상 DT 수동 운전 시험 준비 완료 | M1에는 실축 Sync, 운전 중 Motion Server TCP 단절 후 Fault 복구, Omniverse Follow·Collision 통합 시험이 남아 있다. M2는 계획 단계다. |
| M3 FMU 통합 | 계획 · 2027년 1월 말 목표 | ovFMI 실행 환경 확인 후 단일 축 FMU 통합, Soft ESC 양방향 중계, Time Gear 검증 순으로 진행한다. |

이전 진행 기록의 참조 커밋은 Soft ESC `e8ad0b9`, Motion Server `eff4d12`다. 시험에 실제 사용한 버전 조합과 RF별 검증 결과는 DT Demo 통합 검증 기록에 남긴다.

### 3.2 조정 일정

| 기간 | 작업 | 완료 목표 | 상태 |
|---|---|---|---|
| 11/27 | Soft ESC 기반 패키지 | 기반 패키지 개발 완료 | 완료 |
| 11/27~30 | 기반 패키지 통합 준비 | Motion Server와 Soft ESC의 시험 버전 기록, 가상 축·I/O와 Edge #2 배포 조합 확인(RF-015/RF-013/RF-012) | Edge #2의 가상 축·Loader I/O 통합 확인 |
| 11/27~30 | 1. Architecture/API 검토 | 공통 Command/Event/State, 장치 매핑, Motion Server API 확인 | 내부 사양 문서화 |
| 12/1~4 | Orchestrator Core | Motion Server IF, Device Manager, System Controller | 가상 DT 수동 운전 경로 구현 완료 |
| 12/3~7 | Manual/Pendant | Servo, Jog, PV, PP, Homing, Loader, Stop | 가상 수동 운전 L2 검증 완료 |
| 12/5~9 | HMI 기본 화면 | 가상 수동 운전과 장치 상태 표시 | HMI 조작·표시·WebSocket 복구 검증 완료 |
| 11/30(월) | Omniverse Interface 협의 재개 | ROS 2 토픽·메시지, USD 관절·I/O 매핑, 단위 및 Collision 조건 | 개발은 보류 상태. 최종 협의 후 구현 일정 결정 |
| 12/9~10 | M1 사전 통합 | DT/Sync, 실제/가상 장치, 장애 복구 | 예정 |
| 12/11 | M1 시험 | Manual + Omniverse | 기존 목표일. 외부 인터페이스 확정 후 전체 시험 일정 재검토 |
| 12/14~17 | Recipe/Auto | Teaching, 저장, Start/Stop/Repeat | 예정 |
| 12/16~20 | Sequencer | Cycle Preparation, Loading, P1~PN/Dwell, Unloading | 예정 |
| 12/18~22 | Device Manager/HMI | Parameter/PDO Pairing, State Alignment, Auto/Setup 화면 | 예정 |
| 12/22~24 | M2 사전 통합 | 전체 운전 및 회귀 검증 | 예정 |
| 12/25경 | M2 시험 | Full Demo | 목표 유지 |
| 2027년 1월 말 | M3 통합 시험 | ovFMI·Omniverse 단일 축, Soft ESC 양방향 중계, Time Gear | 목표 |

11/30(월)에는 Omniverse 인터페이스 최종 협의를 이어간다. 가상 축·Loader 상태 발행과 Collision 수신의 구현·검증 일정은 계약 확정 후 정한다.

겹치는 날짜는 별도 개발 인력을 의미하지 않으며 사용자와 ChatGPT/Codex의 작업 전환·검증을 포함한 목표 구간이다. 11/30까지 필요한 API나 외부 시험 조건이 확인되지 않으면 영향받는 작업과 M1 검증 일정을 재산정하고 미완료 항목을 명시한다.

### 3.3 1번 아이템의 완료 조건

- 공통 Command/Event/State 모델과 상태 소유자, 비동기 실행·취소·Stop/Fault 처리 계약을 문서화한다.
- 실제·가상 장치 식별자, 축/IO 매핑, DT/Sync Routing 및 Pairing 관계를 정리한다.
- 현재 Motion Server API의 연결, Heartbeat, Feedback, 제어권, 명령·응답·오류와 재연결 동작을 확인한다.
- 기반 패키지에서 지원하는 기능과 잔여 Gap을 구분하고, Core 구현에 사용할 인터페이스 기준을 기록한다.

## 4. M1 Acceptance Criteria

- [ ] 기존 TCP API 연결/Heartbeat/Feedback 및 제어권 획득·반납

- [ ] Init/Ready/Running/Fault, Stop, 명시적 복구

- [ ] Servo, 단축 Jog, 다축 PV 및 거리 기반 속도 제한, HMI PP, Homing

- [ ] HMI/Pendant 선택 및 입력 처리. HMI HTTP 접수·거절과 WebSocket 전체 상태(기본 100 ms), 재연결과 갱신 중단 시 조작 정책

- [ ] DT/Sync Routing, 실제/가상 상태 독립 관리. 매핑 누락 시 전송 전 전체 거절. 전송한 Sync 지령의 전체 거절·일부 접수·접수 미확인 시 공통 Stop 및 Fault

- [ ] 운전 중 무효 피드백 또는 필수 피드백 누락 시 현재 모드 대상 전체 공통 Stop 및 Fault. Loader 양단 센서 OFF는 유효한 끝단 미감지로 처리

- [ ] 가상 3축 Follow, Valve/Loader IO Follow 및 Manual Loader

- [ ] Collision Feedback, Stop 및 통신 장애 시 자동 재개 금지. Stop 대상별 B8 또는 Loader 센서 확인, Loader 끝단 유지 회로·모델과 기본 2초의 통합 검증

M1에는 Parameter Pairing/State Alignment 자동화가 없으므로 초기 위치 및 파라미터를 수동으로 맞춘다. 준비된 구성에서 Loader I/O까지 확인한다. Loader 시험이 막히면 축 Manual을 먼저 검증하고 Loader 결과는 미검증으로 기록한다.

## 5. M2 Acceptance Criteria

- [ ] P1~P10 Teaching, 편집, 저장/불러오기, 사용 포인트 수 1~10 설정, PP 조건 및 Dwell

- [ ] Cycle Preparation, PCB Loading, 저장된 사용 개수에 따른 경유점 이동, PCB Unloading

- [ ] DT/Sync Auto, Repeat, Cycle Count, 모든 대상 도달/정지 및 센서 확인

- [ ] PP 속도/가감속/SW Limit 양방향 Parameter Pairing 및 readback. HMI Parameter Save 별도 요청 및 저장 결과 확인

- [ ] 버스 전체 축 정지·Servo Off 확인, PDO Mapping/Assignment 양방향 설정 및 Motion Server 재시작, 재연결 후 설정 일치·버스·피드백 검증. 계획된 재시작 중 Init과 HMI 진행 표시, 성공 시 Ready, 재연결 시간 초과·검증 실패 시 Fault

- [ ] 실제 위치 기준 가상축 PP 및 Loader State Alignment. 가상축 Enable 확인과 DT 정렬 중 실제 Loader 초기 복귀에 대한 Stop 및 정렬 실패

- [ ] Stop/Collision/Fault 복구, 자동 재개 금지, Manual 전체 회귀

## 6. 시험 전략

- **L1 단위 검증** — Orchestrator 내부의 상태·라우팅·오류 처리 등을 확인한다. 필요한 경우 Mock Interface를 사용한다.
- **L2 첫 통합 시험** — 사용자가 준비한 Motion Server + Soft ESC 구성에서 실제 TCP API와 가상 장치 동작을 검증한다. 사용자 설명 기준 실제 축은 미연결 상태다. Motion Server Mock Backend는 필요 시 별도 검증에 사용한다.
- **L3 전체 통합 시험** — Motion Server + Soft ESC + 실제 장치 + Omniverse 구성에서 실제·가상 동작과 Sync, 충돌·정지·복구를 검증한다. 물리 시험은 장비 안전 절차에 따라 진행한다.

### L2 가상 환경 수동 운전 검증 범위

1. **가상 X1 단축 연결** — 기존 Motion Server TCP API의 연결·Heartbeat·피드백과 HMI의 제어권 획득·반납을 확인한다. HMI에서 Servo·Homing·Jog·PP, Pendant에서 Trigger Servo·단축 Jog·선택 축 Homing을 시험한다. 두 조작 소스의 선택·전환과 비선택 소스의 일반 지령 거절을 확인한다.
2. **정지·복구** — HMI와 Pendant의 공통 Stop, Stop 후 유효한 가상축 B8 피드백, Ready/Fault 전이와 자동 재실행 금지를 확인한다. HMI WebSocket 갱신 중단과 복구 시 조작 정책도 시험한다. HMI Jog 및 Pendant Jog/PV의 입력 단절 시 해당 동작이 정지하고, 복구 후 새 입력으로만 움직이는지 검증한다.
3. **가상 3축·Loader 확장** — 시험 구성에서 해당 장치가 확인되면 X1·Y·Z 매핑, HMI 선택 축 PP, Pendant 다축 PV·속도 제한, HMI·Pendant Loader 양방향 이동과 끝단 피드백을 검증한다. Loader 공통 Stop의 시험에는 실제 장착된 가상 밸브·모델의 정지 출력 동작과 끝단 유지 조건 확인을 포함한다. 장치나 신호가 준비되지 않은 항목은 미검증으로 기록한다.

첫 연결에서는 준비된 환경의 실제 가상축 매핑과 응답·피드백부터 확인한다. 실축 Sync와 Omniverse 연동은 M1 통합 항목으로 따로 검증한다.

가상 X1 단축, 가상 3축 PP/PV, 가상 Loader 수동 운전의 L2 시험 결과를 기록했다. 가상 Loader는 HMI와 DualSense 양방향 이동, 끝단 센서·밸브 출력, X1·Y·Z를 포함한 공통 Stop을 검증했다. [가상 Loader 검증 기록](../validation/2026-11-27-virtual-loader-manual.md)

### 남은 통합 시험과 M2 진행 순서

1. M1에서는 Omniverse 계약 확정 후 가상 축·밸브·Loader Follow와 Collision 연계를 검증한다. 운전 중 Motion Server TCP 단절에 따른 Fault 복구를 검증하고, 실제 장비 시험 일정에 맞춰 실축 Sync를 확인한다.
2. M2는 Recipe Manager와 HMI 티칭부터 진행한다. 가상 X1·Y·Z 좌표를 P1~P10에 티칭하고, 사용 개수 1~10과 Recipe를 저장·불러온다. 사용 개수를 줄여도 뒤쪽 저장 포인트를 보존한다. [Recipe Manager 사양](../design/orchestrator/modules/recipe-manager.md)
3. 저장한 Recipe로 DT Auto 단일 사이클을 검증한 뒤 Repeat·완료 횟수·Stop 취소를 검증한다. [Auto Controller 사양](../design/orchestrator/modules/auto-controller.md)

## 7. 외부 의존성 및 Risk

Omniverse 담당자와 ROS 2 Topic, 메시지 타입, Joint/IO 이름, 단위, Collision 발생·해제 의미를 최종 확인한다. 확정 후 구현과 통합 검증 일정을 재검토한다. 통합 시험에서 실제 사용하는 Soft ESC 구성으로 Loader Virtual I/O(RF-013), 직선축(RF-015), Edge #2 배포(RF-012)를 확인한다. 기존 Motion Server API 및 PDO 재구성 제약을 조기 확인한다. 일반 SDO Pairing과 PDO Pairing은 분리한다. HMI 디자인, 상세 Diagnostic, LED/Haptic 세부 완성도는 일정에 따라 후순위. 핵심 제어/Stop/Fault 기능은 축소하지 않는다.

## 8. Repository 및 관리

2026-11-27 합의에 따라 Orchestrator와 HMI는 DT-demo에 두고, Motion Server와 Soft ESC는 각각 기존 독립 Repository를 유지한다. 사양/설계/계획/검증 기록과 코드 변경을 함께 관리하며 외부 의존 버전을 기록한다. 이 계획은 기존 DT Demo 계획에 추후 반영할 검토 문서이다.

## 9. M3 / Phase 2 — ovFMI·Omniverse 통합, Soft ESC 중계 및 Time Gear

### 9.1 반영 근거와 결정 상태

2026-11-27 「ICEops 개발 주체 설명」 대화와 본 Planning 대화에 공유된 내용을 반영한다. M3는 12월 1차 데모 이후 기존 Festo CMMT-AS Drive FMU를 재사용하는 단계다. 단일 축 PP부터 통합 검증하고 2027년 1월 말을 목표로 한다.

| 항목 | 상태 | 계획 반영 |
|---|---|---|
| 12월 1차 데모 우선 완료 | 사용자 결정 | M1/M2 목표와 Acceptance Criteria 유지 |
| 기존 CMMT-AS FMU 재사용 | 기존 개발 자산에 대한 사용자 확인 | 실행 산출물·버전·변수·대상 OS 확인 후 사용 |
| ovFMI를 통한 FMU의 Omniverse 실행 및 물리 피드백 | M3 목표 | 대상 Kit/Isaac Sim 및 기존 FMU의 호환성을 먼저 확인하고 단일 축을 통합 |
| Soft ESC 양방향 중계 | M3 목표 | 실시간 제어 환경에서 받은 EtherCAT 지령을 Omniverse의 FMU로 전달하고 모델 피드백을 기존 제어 경로로 반환 |
| Time Gear | M3 목표 · 상세 설계 미확정 | 실시간 통신을 유지하면서 가상 모델 시간의 감속·기준·가속을 검증 |
| 단일 축 PoC 약 1주 | 이전 assistant 잠정 추정 | 확약 일정이나 완료 기준으로 사용하지 않음 |

ICEops 등 타사 제품의 개발 주체·기능·공개 여부를 우리 구현의 검증 근거로 사용하지 않는다. 우리 데모의 차별점 검증은 실제 제어환경에서 Fieldbus/Device Profile을 거쳐 가상 장치를 구동하고, 같은 운전·Recipe의 가상 검증과 실제 적용을 연결하는 시나리오로 구체화한다. 경쟁 우위의 확정 판단은 비교 근거 확보 후 수행한다.

### 9.2 Phase 1과 M3의 목표

| 구분 | Phase 1 — 12월 1차 데모 | Phase 2 — M3 |
|---|---|---|
| 동작 계산 | Soft ESC 측 모델 실행, Omniverse는 가상 상태 추종 | Omniverse에서 ovFMI로 기존 Drive FMU를 실행하고 PhysX와 계산·피드백 책임을 정의 |
| 제어 경로 | Motion Server + Soft ESC + Orchestrator | 실시간 제어 환경(Motion Server/EtherCAT) ↔ Soft ESC ↔ Omniverse(ovFMI/FMU) |
| 운전 기능 | M1 Manual, M2 Auto·Recipe·Pairing·Alignment | 같은 제어 경로의 단일 축 PP와 물리 상호작용 검증부터 시작 |
| 시간 | 기존 실시간 운전 기준 유지 | 실시간 통신은 Wall-clock으로 유지하고 Time Gear로 모델 Simulation Time을 조절 |
| 완료 판단 | 기존 M1/M2 Acceptance Criteria | 단일 축 지령·피드백, Stop/Fault, Time Gear의 재현 가능한 통합 시험 결과 |

M3 착수 시 ovFMI 실행 구성과 FMU·PhysX 간 모델 계산 및 피드백의 책임을 먼저 정한다.

### 9.3 선행 확인 및 개발 순서

Phase 1 완료 후 아래 순서로 진행한다. Omniverse 담당자와의 역할 분담·가용성은 착수 시 확인하며 별도 추가 개발 인력이나 AI의 독립 백그라운드 작업을 가정하지 않는다.

| 순서 | 작업 | 산출물 및 완료 기준 | 기존 잠정 공수 |
|---|---|---|---|
| P2-0 | 기존 FMU·실행 환경 확인 | FMU 파일/Commit, FMI 버전·방식, 변수 타입·단위·초기화·Reset, OS 바이너리, Kit/Isaac Sim 환경 및 실행 후보 호환성 표 | 미산정 |
| P2-1 | ovFMI에서 기존 CMMT-AS FMU 실행 | Omniverse에서 초기화·Step·종료와 기준 동작 재현, 실행 로그 | 0.5~1일 |
| P2-2 | USD/PhysX 연결 | 변수 매핑·단위·좌표계, 입출력 교환 순서 및 물리 피드백의 계산 책임 확정, 단일 축 검증 | 1~2일 |
| P2-3 | Soft ESC 양방향 중계 | 기존 Motion Server/EtherCAT 지령을 FMU에 전달하고 모델 상태를 피드백으로 회수한다. 단일 축 PP, Stop/Fault 및 재초기화 동작을 확인한다. | 2~3일 |
| P2-4 | Time Gear 구현·검증 | 시간 계약 및 배율별 재현성·오류·정지·통신 신뢰성 검증 | 별도 산정 |

P2-1~3의 공수는 앞선 대화의 조건부 추정이다. P2-0 결과를 바탕으로 호환성 검증과 Time Gear 작업을 포함한 M3 전체 범위·담당·일정을 산정한다. ovFMI 버전·라이선스·지원 기능은 공식 자료와 실제 실행으로 확인한다.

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

11/27~30 계약 검토에서는 장치/운전 상태와 모델 실행 방식을 분리하고, Command/Event/State에 사용하는 Timestamp의 시계와 단위를 명시한다. Fieldbus/Device Profile Adapter, Behavior Model, FMU 실행기 및 Omniverse 연동부의 책임 경계를 기록한다. Phase 2에 필요한 변수 매핑과 모델 실행 위치 변경 가능성을 검토하되 Time Gear 구현이나 FMU 실행 위치 변경을 M1/M2 완료 조건에 추가하지 않는다.

M3 착수 전 P2-0 호환성 표, 단일 축 시험 시나리오, 역할 분담 및 시간 계약을 검토한다. 이후 검증된 조합을 외부 의존 버전으로 기록하고 기존 시스템 사양서의 범위 변경은 별도 합의로 관리한다.

### 9.6 M3 Acceptance Criteria

- [ ] 대상 Omniverse 환경에서 ovFMI로 기존 CMMT-AS Drive FMU를 실행하고 초기화·Step·Reset 및 단일 축의 USD/PhysX 연동을 검증한다.
- [ ] 기존 Motion Server/EtherCAT 경로에서 Soft ESC를 거쳐 FMU에 단일 축 PP를 지령한다. 모델 위치·속도·도달 피드백이 같은 경로로 반환되고 제어 환경에서 완료가 확인된다.
- [ ] 같은 경로에서 Stop, Fault, 통신 단절 및 Reset 후 재초기화가 재현되고 실행 중 명령의 자동 재개가 방지된다.
- [ ] Time Gear의 기준·감속·가속에서 가상 모델 시간과 Wall-clock을 비교한다. EtherCAT 주기, Heartbeat 및 Watchdog은 Wall-clock 기준으로 동작하고 배율별 위치·도달·정지 결과와 Overrun을 기록한다.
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
