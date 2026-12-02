# DT Demo — Orchestrator Implementation Plan

**2026-12-02 · v0.11 · M1 Parameter Sync 범위와 완료 기준**
관련 문서: [DT Demo Overall 및 모듈 사양](../design/orchestrator/architecture.md), [Soft ESC Gap Analysis](https://chatgpt.com/space/page_03103215e4088191bbc5aaf06940a026).

## 1. Milestones

- **M1 · 2026-12-11 목표 · DT/Sync 수동 운전 및 Omniverse Follow.** HMI·Pendant, Device Setup, 실제·가상 라우팅, 축·Loader, Stop/Fault·복구를 검증한다. Omniverse에서는 수동 조작에 따른 가상 축과 Loader 동작 추종을 검증한다. 실장비 DT/Sync, 실제·가상 축의 양방향 Parameter Sync와 별도 Parameter Save, Omniverse Follow까지 검증하면 M1을 완료한다.

- **M2 · 2026-12-30 목표 · Full Operation Integration.** Recipe·티칭·Auto/Repeat, PDO Pairing·State Alignment를 통합한다. Omniverse 충돌 검출·해소의 UDP/JSON 형식을 정의하고 구현·검증한다. 12/24에 가상 DT Auto와 설정 기능을 중간 점검하고, 12/28~30에 실장비 Sync Auto, Omniverse Follow 회귀와 충돌 통합 시험을 목표로 한다.

- **M3 · 2027년 1월 말 목표 · FMU/Time Gear 통합.** ovFMI로 기존 CMMT-AS FMU를 Omniverse에서 실행한다. Soft ESC가 실시간 제어 환경과 FMU 사이의 지령·피드백을 양방향 중계하는 경로에서 단일 축 PP, Stop/Fault 및 Time Gear를 검증한다. [M3 완료 기준](#96-m3-acceptance-criteria)

M1과 M2는 12월 1차 데모(Phase 1), M3는 1월 FMU 연동 단계(Phase 2)다. 실장비 시험일은 사용자 확인 후 확정한다. M1 Omniverse Follow 일정은 담당자와 USD 매핑 및 상태 전송 설정을 확인한 뒤 확정한다. M2 충돌 연동 일정은 Omniverse 충돌 구현 일정에 맞춘다. M3 일정은 ovFMI·FMU 호환성 검증 결과를 반영한다.

## 2. 역할 및 가용성

Omniverse만 별도 담당자. 사용자와 ChatGPT/Codex가 Orchestrator, HMI, Soft ESC 및 Motion Server 연동을 공동 진행한다. 사용자는 설계 결정 및 실제 장비 시험, AI는 접근 가능한 개발 환경에서 코드 분석/구현/자동화 시험/문서 지원, 디버깅은 공동 수행. AI의 독립 백그라운드 개발이나 별도 인력 투입을 가정하지 않는다. 가용 공수 미확정으로 일정은 목표이며 일부 주말 포함.

## 3. 진행 현황 및 통합 개발 일정

### 3.1 진행 현황 (2026-11-30 기준)

Soft ESC 기반 패키지는 사용자 확인에 따라 완료로 기록한다. Orchestrator의 상위 구조와 모듈별 운전 사양은 문서화했다. 장치 구성과 외부 인터페이스 계약은 통합 준비에서 확인한다. 기반 패키지 완료와 DT Demo 통합 검증은 각각 기록한다.

| 항목 | 현재 상태 | 근거 및 다음 작업 |
|---|---|---|
| Soft ESC 기반 패키지 | 완료 · 2026-11-27 | 사용자 확인. 준비된 Motion Server + Soft ESC 구성에서 가상 축·Loader I/O와 Edge #2 연동을 확인하는 작업은 DT Demo 통합 검증에 포함 |
| Motion Server 기반 패키지 | 내부 1.0 기준선 반영 · 가상 수동 API 검증 | 시험 서버 `ea7ed1e`에서 TCP·Heartbeat·피드백, 제어권, 축 지령, Loader I/O, Stop 및 Disable 경로를 확인했다. TD-043~046은 Motion Server 후속 작업으로 관리한다. |
| Architecture/API | Orchestrator 사양 문서화 | Overall·모듈별 책임과 명령/상태/Stop 정책을 정리했다. 가상 축·Loader는 Motion Server + Soft ESC로 시험했다. |
| 가상 축 수동 운전 | 구현·L2 검증 완료 | HMI의 Servo·Homing·Jog·다축 PP, DualSense 단축 Jog·다축 PV와 속도 제한, Jog 중 DualSense 단절·재연결을 시험했다. [X 검증](../validation/2026-11-27-virtual-x1-manual.md) · [가상 3축 검증](../validation/2026-11-27-virtual-xyz-manual.md) |
| 가상 Loader 수동 운전 | 구현·L2 검증 완료 | HMI와 DualSense로 Load·Unload, 양 끝단 센서와 밸브 출력을 확인했다. 정상 완료 후 선택 출력을 유지하고 공통 Stop에서 두 출력을 해제한다. [Loader 검증](../validation/2026-11-27-virtual-loader-manual.md) |
| HMI 표시·상태 복구 | 구현·L2 검증 완료 | HMI 축 이름과 체크박스 배치를 정리하고 Loader의 현재 끝단과 공통 Stop 확인을 구분했다. WebSocket 갱신 중단·재연결, 마지막 값·수신 시각, 공통 Stop·전체 Servo Off, 이전 Jog 재개 방지를 검증했다. [HMI 검증](../validation/2026-11-27-hmi-state-reconnect.md) |
| Device Manager M1 | 구현 및 가상 DT 검증 · 작업 트리 | X·Y·Z·Loader1·Loader2 매핑, DT/Sync 라우팅 및 피드백 처리 구현. 앞선 가상 장치 시험에서 PP·PV·단일 Loader·공통 Stop과 무효 피드백에 따른 Stop·Fault를 확인했다. 두 실린더의 개별 I/O 라우팅과 전체 Stop은 단위 시험에서 확인했다. 최신 단위 시험 20개 통과. |
| Device Setup · 가상 조회 | 구현 및 Chrome 검증 · 2026-11-30 | Motion Server + Soft ESC의 가상 3축·실린더 2개에서 적용 주소와 유효 피드백을 확인했다. 실제 매핑 5개 누락을 표시하고 Sync 요청을 HTTP 409로 거절했다. 오케스트레이터 수신 단계의 피드백 주입으로 Loader2의 양단 센서 OFF와 필수 피드백 누락을 구분했다. 이 조회 시험 중 가상 장치에 운전 명령은 전송하지 않았다. |
| Parameter Sync · M1 | 기본 비교·적용·저장 경로 구현, 8개 항목 범위 확정 · 2026-12-02 | 정방향·역방향 최고속도와 Jog Low·High 속도를 포함한 8개 항목을 PP/PV에 공통으로 적용한다. 실제·가상 X·Y·Z 전체의 양방향 적용과 읽기 검증, HMI의 별도 Parameter Save를 혼합 환경에서 확인한다. |
| 초기화 · 연결 복구 | 구현 · 가상 DT 통합 및 Sync 단위 시험 완료 | HMI 초기화, 운전 중 TCP 단절·Fault, 연결 복구 시 모드 유지, 명시 제어권 재획득과 새 지령으로만 운전하는 흐름을 확인했다. 실장비 Sync 재연결 검증은 혼합 시험에 남아 있다. [검증 기록](../validation/2026-11-30-m1-initialize-motion-reconnect.md) |
| 실장비 DT/Sync | 장비 일정 및 통합 시험 대기 | 같은 Motion Server에서 실제·가상 축과 Loader를 확인하고 DT의 실제 장치 비구동과 Sync 양쪽 이동·정지를 입증한다. |
| Omniverse Follow | M1 · DT Demo 송신 구현 및 에뮬레이터 검증 완료 | Motion Server + Soft ESC에서 X·Y·Z와 Loader1·Loader2의 `joint_state`·`loader_state` 및 50 ms 기본 주기를 검증했다. 실제 Omniverse 수신과 USD 모델의 홈·방향·동작 추종은 통합 시험에서 확인한다. [검증 기록](../validation/2026-11-30-m1-omniverse-udp.md) |
| Omniverse Collision | M2 · 형식 정의와 구현 예정 | Omniverse에서 검출·해소를 구현하고 담당자와 충돌 UDP/JSON의 필드와 전달 방식을 정의한다. DT Demo에서 수신해 Stop·Fault와 해소 후 수동 복구를 검증한다. |
| M2 자동 운전·설정 | 계획 | Recipe, Auto, PDO Pairing, State Alignment를 통합하고 DT·Sync에서 검증한다. |
| M3 FMU 통합 | 계획 · 2027년 1월 말 목표 | ovFMI 실행 환경 확인 후 단일 축 FMU 통합, Soft ESC 양방향 중계, Time Gear 검증 순으로 진행한다. |

이전 진행 기록의 참조 커밋은 Soft ESC `e8ad0b9`, Motion Server `eff4d12`다. 시험에 실제 사용한 버전 조합과 RF별 검증 결과는 DT Demo 통합 검증 기록에 남긴다.

### 3.2 조정 일정

| 기간 | 작업 | 완료 목표 | 상태 |
|---|---|---|---|
| 11/27~30 | 기반 통합·Device Manager | 준비된 Motion Server + Soft ESC에서 가상 축·Loader와 운전 경로 확인 | 가상 시험 완료, 실장비 미검증 |
| 12/1~4 | M1 Device Setup·복구 | 매핑과 피드백 조회, Sync 준비 상태·거절 사유, HMI 초기화·복구 경로 | Device Setup 가상 조회 완료, 초기화·복구 개발 목표 |
| 12/7~9 | M1 가상 회귀 | HMI·Pendant, 전체 Stop, Motion Server 단절·재연결·수동 복구, 시험 기록 | 개발 환경에서 진행 |
| M1 연동 기간 | Omniverse Follow | X 수신·추종 → Y·Z와 Loader1·Loader2 상태 표시·동작 추종 | Omniverse 담당자와 모델 매핑·실행 환경을 확인해 시험일 확정 |
| M1 연동 기간 | Parameter Sync | 실제·가상 X·Y·Z의 8개 항목 양방향 비교·적용·읽기 검증과 HMI의 별도 Parameter Save 확인 | 혼합 환경에서 검증 |
| 12/10~11 | M1 수동 시험 | 혼합 버스에서 실제·가상 X부터 시작해 X·Y·Z와 Loader까지 DT/Sync 비교 | 실장비 일정 확인 필요. 미확정 시 12/11 가상 시험 결과를 기록하고 혼합 시험 날짜를 별도로 확정 |
| 12/14~18 | M2 Recipe·Auto | HMI 티칭·Recipe P1~P10, DT Auto 단일 사이클·Repeat | 목표 |
| 12/16~24 | M2 설정 작업 | PDO Pairing·State Alignment | 개발 목표 |
| M2 연동 기간 | Omniverse Collision | 충돌 JSON 정의, 검출·해소 연동, Stop/Fault 및 수동 복구 | Omniverse 담당자와 구현·시험일 협의 |
| 12/24 | M2 중간 점검 | 가상 DT Auto와 개별 설정 기능 확인, 실장비 자동 운전 준비 점검 | 중간 검증 목표 |
| 12/28~30 | M2 전체 검증 | DT/Sync Auto, Manual·Omniverse Follow 회귀, Collision 통합 검증 | M1 수동 통합 결과와 M2 Omniverse 충돌 구현에 의존 |
| 2027-01-04~08 | M3 호환성 확인 | FMU·ovFMI·Omniverse 버전과 단일 축 기준 동작 확인 | 검증 결과로 1월 잔여 일정 산정 |
| 2027-01-11~22 | M3 단일 축 연동 | FMU 실행, USD/PhysX 연계, Soft ESC 양방향 중계, PP·Stop/Fault | 목표 구간 |
| 2027-01-25~29 | M3 Time Gear 및 통합 검증 | 기준·감속·가속, 통신 주기·정지·복구 계측 | 1월 말 목표 |

실장비 일정이나 Omniverse 계약이 늦어지면 준비된 환경의 개발·검증은 이어가고, 해당 통합 시험은 미완료로 남긴다. 겹치는 날짜는 협의·구현·검증 목표 구간이며 공수와 담당자 가용성에 맞춰 조정한다.

### 3.3 1번 아이템의 완료 조건

- 공통 Command/Event/State 모델과 상태 소유자, 비동기 실행·취소·Stop/Fault 처리 계약을 문서화한다.
- 실제·가상 장치 식별자, 축/IO 매핑, DT/Sync Routing 및 Pairing 관계를 정리한다.
- 현재 Motion Server API의 연결, Heartbeat, Feedback, 제어권, 명령·응답·오류와 재연결 동작을 확인한다.
- 기반 패키지에서 지원하는 기능과 잔여 Gap을 구분하고, Core 구현에 사용할 인터페이스 기준을 기록한다.

## 4. M1 Acceptance Criteria

### 4.1 수동 시험 준비도 평가

| 평가 항목 | 확인된 범위 | M1에서 남은 작업과 완료 판정 |
|---|---|---|
| Device Setup | 현재 적용된 X·Y·Z·Loader1·Loader2 매핑, 피드백 유효성, 정지·Fault 및 Sync 차단 사유가 표시된다. 준비된 가상 환경에서 조회와 Sync 전환 거절을 검증했다. | 혼합 환경에서 두 실린더를 포함한 실제 매핑과 피드백 표시, 준비 조건 충족 후 Sync 전환을 확인한다. |
| 가상 DT 수동 조작 | HMI·DualSense의 가상 PP·Jog/PV·Servo·Homing·Loader 및 입력 단절, WebSocket 복구를 시험했다. Device Manager 적용 후 PP·PV·단일 Loader·Stop을 재검증했다. | Device Setup 추가 후 HMI와 실제 DualSense 조작을 회귀 검증한다. 두 Loader 각각의 양방향 이동과 끝단 유지, 두 장치가 포함된 공통 Stop, PP 정지 후 새 PV 입력을 확인한다. |
| Omniverse 수동 연동 | `joint_state`·`loader_state` UDP/JSON 형식과 가상 피드백 추종 책임을 정했다. | 수동 조작에 따른 X·Y·Z 및 두 Loader·밸브의 USD 표시와 동작 추종을 확인한다. |
| 실제·가상 혼합 버스 | 가상 전용 구성에서 Sync 전환이 거절되는 것을 확인했다. 양쪽 지령은 단위 시험에서 확인했다. | 실제·가상 X·Y·Z·Loader가 함께 보이는 버스와 검증 가능한 축/채널 목록이 필요하다. DT의 명령 로그에는 가상 주소만 있고 실제 장치는 정지 상태여야 한다. Sync에서는 양쪽에 같은 지령이 전달되는지, 위치·속도·Loader 피드백이 독립적으로 표시되는지, 공통 Stop이 양쪽에 적용되는지 확인한다. |
| 실장비 시험 준비 | 시험의 실제 축 상태, Loader 매핑·끝단 유지 회로 및 시험 가능 일정은 확인 전이다. | 시험 전에 실제 장치 주소·단위·방향, 축의 원점·위치·속도 제한, Loader의 Load/Unload 센서·밸브 및 끝단 유지 동작을 확인한다. 작은 이동 범위의 단축부터 시작해 다축·Loader로 확장한다. 초기 위치와 시험 기준값은 기존 장치 도구로 준비한다. |
| Stop·Fault·재연결 | 피드백 유효값을 변형한 시험에서 전체 Stop·Fault를 확인했다. HMI WebSocket 단절과 Pendant 입력 단절도 각각 시험했다. | Motion Server TCP/Heartbeat 단절을 별도 시험한다. 가상 환경에서 서버의 축 정지·제어권 해제와 Loader 상태, Orchestrator의 Fault·모드 유지·명시 초기화/복구를 확인한다. 재연결 후 새 제어권과 새 입력으로만 운전한다. 혼합 환경에서는 실제·가상 양쪽 정지 피드백과 Loader 조건을 확인한다. |
| 시험 환경 재현성 | Loader 모델 시간 불일치로 출력 변경과 센서 응답이 분리된 상태를 관찰했다. Soft ESC와 Motion Server 초기화 후 재시험을 통과했다. | 시험 전 정상 버스·유효 피드백·제어권·Servo 상태와 Loader 끝단을 확인한다. 배포 버전·매핑·시험 결과와 재초기화 시 상태를 기록하고 예정된 수동 시험 구간 동안 반복 조작을 확인한다. |

M1 Device Setup에서 현재 매핑을 조회하고 Parameter Sync·Parameter Save를 조작한다. 매핑 변경은 시험별 JSON에서 한다. 운영 중 매핑 편집·저장 화면의 필요성은 시험 구성 변경 빈도를 확인해 M2에서 검토한다.

### 4.2 완료 기준

- [ ] 기존 TCP API 연결/Heartbeat/Feedback 및 제어권 획득·반납

- [ ] Init/Ready/Running/Fault, 공통 Stop, HMI의 명시적 초기화·Fault 복구. 운전 중 Motion Server 단절, 재연결 후 모드 유지, 새 제어권 요청과 자동 재개 방지.

- [ ] Servo, 단축 Jog, 다축 PV 및 거리 기반 속도 제한, HMI PP, Homing

- [ ] HMI/Pendant 선택 및 입력 처리. HMI HTTP 접수·거절과 WebSocket 전체 상태(기본 100 ms), 재연결과 갱신 중단 시 조작 정책

- [ ] Device Setup에서 적용 매핑, 장치별 피드백 유효성·정지·Fault, Sync 전환 차단 대상과 사유를 확인한다. 가상 전용과 혼합 구성을 모두 검증한다.

- [ ] 실제·가상 X·Y·Z에서 PP/PV 공통 8개 항목을 읽고 양방향으로 적용·읽기 검증한다. 대상은 정방향·역방향 최고속도, PP 가속도·감속도, S/W Limit 하한·상한, Jog Low·High 속도다. 필수 항목을 확인할 수 없는 시험에서는 쓰기 전 선택 축의 전체 적용이 차단되고 HMI에 사유가 표시되는지 확인한다. HMI의 별도 Parameter Save와 저장 결과를 확인한다.

- [ ] 1920×1020 가로 HMI에서 고정 프레임과 Manual·Device Setup·Diagnostics 작업 화면을 확인한다. Diagnostics의 Motion Server 계획 재시작, 진행·결과 표시와 재연결 후 모드·제어권 정책을 검증한다.

- [ ] DT/Sync Routing, 실제/가상 상태 독립 관리. 매핑 누락 시 전송 전 전체 거절. 전송한 Sync 지령의 전체 거절·일부 접수·접수 미확인 시 공통 Stop 및 Fault

- [ ] Sync PV에서 사용자 설정으로 생성한 같은 목표 속도가 실제·가상 측에 전달되는지 확인한다. 장치 한계에 따른 거절·일부 접수·응답 미확인은 단위 시험으로 재현하고, 혼합 버스에서는 정상 지령과 양쪽 피드백을 계측한다.

- [ ] 운전 중 무효 피드백 또는 필수 피드백 누락 시 현재 모드 대상 전체 공통 Stop 및 Fault. Loader 양단 센서 OFF는 유효한 끝단 미감지로 처리

- [ ] 가상 환경과 실제·가상 혼합 환경에서 수동 Loader의 Load/Unload, 끝단 센서와 밸브 출력 유지 및 공통 Stop을 확인한다.

- [ ] 혼합 환경에서 HMI·Pendant로 DT의 가상 전용 동작, Sync의 실제·가상 동작과 독립 피드백을 확인한다. 공통 Stop은 DT에서 가상 전체, Sync에서 실제·가상 전체에 적용한다. 축 B8과 Loader 끝단 조건, 기본 2초의 정지 확인 제한을 확인한다.

- [ ] 수동 운전에서 Omniverse의 가상 X·Y·Z와 Loader1·Loader2 및 밸브 Follow를 확인한다. 상태 수신을 재개하면 최신 상태를 반영하는지 검증한다.

가상 단독 시험, Omniverse 수동 연동, Parameter Sync와 혼합 운전 시험 결과를 기록하고 M1 완료 판정에 포함한다.

## 5. M2 Acceptance Criteria

- [ ] P1~P10 Teaching, 편집, 저장/불러오기, 사용 포인트 수 1~10 설정, PP 조건 및 Dwell

- [ ] Cycle Preparation, PCB Loading, 저장된 사용 개수에 따른 경유점 이동, PCB Unloading

- [ ] DT/Sync Auto, Repeat, Cycle Count, 모든 대상 도달/정지 및 센서 확인

- [ ] 버스 전체 축 정지·Servo Off 확인, PDO Mapping/Assignment 양방향 설정 및 Motion Server 재시작, 재연결 후 설정 일치·버스·피드백 검증. 계획된 재시작 중 Init과 HMI 진행 표시, 성공 시 Ready, 재연결 시간 초과·검증 실패 시 Fault

- [ ] 실제 위치 기준 가상축 PP 및 Loader State Alignment. 가상축 Enable 확인과 DT 정렬 중 실제 Loader 초기 복귀에 대한 Stop 및 정렬 실패

- [ ] 자동 운전에서도 M1의 Omniverse Follow가 동작하는지 회귀 검증한다.
- [ ] Omniverse 충돌 검출·해소와 UDP/JSON 계약을 구현하고, 수동·자동 DT/Sync에서 모드별 공통 Stop·Fault와 해소 후 명시 복구를 검증한다. 첫 충돌 시험에는 위치가 확인된 가상 축과 Loader 끝단을 사용한다.

- [ ] Manual·Device Setup 전체 회귀. DT에서 Auto 단일 사이클과 Repeat를 먼저 검증한 뒤 실장비 Sync Auto를 검증한다.

## 6. 시험 전략

- **L1 단위 검증** — Orchestrator 내부의 상태·라우팅·오류 처리 등을 확인한다. 필요한 경우 Mock Interface를 사용한다.
- **L2 첫 통합 시험** — 사용자가 준비한 Motion Server + Soft ESC 구성에서 실제 TCP API와 가상 장치 동작을 검증한다. 사용자 설명 기준 실제 축은 미연결 상태다. Motion Server Mock Backend는 필요 시 별도 검증에 사용한다.
- **L3 실제·가상 혼합 시험(M1)** — Motion Server + Soft ESC + 실제 장치에서 DT/Sync 수동 동작, Loader, 모드별 정지와 피드백을 검증한다. 물리 시험은 장비 안전 절차에 따라 진행한다.
- **Omniverse 수동 연동 시험(M1)** — 가상 DT 조작으로 축·Loader Follow를 검증하고 혼합 환경에서는 Sync 중 가상 상태를 추종하는지 확인한다.
- **전체 데모 시험(M2)** — M1 통합 구성을 사용해 Auto와 Follow 회귀를 검증하고, Omniverse 충돌 검출·해소와 Stop/Fault·복구를 통합 검증한다.

### L2 가상 환경 수동 운전 검증 범위

1. **가상 X 단축 연결** — 기존 Motion Server TCP API의 연결·Heartbeat·피드백과 HMI의 제어권 획득·반납을 확인한다. HMI에서 Servo·Homing·Jog·PP, Pendant에서 Trigger Servo·단축 Jog·선택 축 Homing을 시험한다. 두 조작 소스의 선택·전환과 비선택 소스의 일반 지령 거절을 확인한다.
2. **정지·복구** — HMI와 Pendant의 공통 Stop, Stop 후 유효한 가상축 B8 피드백, Ready/Fault 전이와 자동 재실행 금지를 확인한다. HMI WebSocket 갱신 중단과 복구 시 조작 정책도 시험한다. HMI Jog 및 Pendant Jog/PV의 입력 단절 시 해당 동작이 정지하고, 복구 후 새 입력으로만 움직이는지 검증한다.
3. **가상 3축·Loader 확장** — 시험 구성에서 해당 장치가 확인되면 X·Y·Z 매핑, HMI 선택 축 PP, Pendant 다축 PV·속도 제한, HMI·Pendant Loader 양방향 이동과 끝단 피드백을 검증한다. Loader 공통 Stop의 시험에는 실제 장착된 가상 밸브·모델의 정지 출력 동작과 끝단 유지 조건 확인을 포함한다. 장치나 신호가 준비되지 않은 항목은 미검증으로 기록한다.

첫 연결에서는 준비된 환경의 가상축 매핑과 응답·피드백부터 확인한다. Omniverse 동작 추종은 M1 수동 연동에서, 실제 장치의 Sync는 M1 혼합 시험에서, Omniverse 충돌은 M2 통합 시험에서 검증한다.

가상 X 단축, 가상 3축 PP/PV, 가상 Loader 수동 운전의 L2 시험 결과를 기록했다. 가상 Loader는 HMI와 DualSense 양방향 이동, 끝단 센서·밸브 출력, X·Y·Z를 포함한 공통 Stop을 검증했다. [가상 Loader 검증 기록](../validation/2026-11-27-virtual-loader-manual.md)

### 남은 통합 시험과 M2 진행 순서

1. M1은 가상 DT 제어 경로와 Device Setup·복구를 검증하고, X부터 Omniverse 수동 Follow를 통합한다. 실제 장비 일정에 맞춰 혼합 DT/Sync 시험을 수행한다.
2. M2는 Recipe Manager와 HMI 티칭부터 진행한다. 가상 X·Y·Z 좌표를 P1~P10에 티칭하고, 사용 개수 1~10과 Recipe를 저장·불러온다. 사용 개수를 줄여도 뒤쪽 저장 포인트를 보존한다. [Recipe Manager 사양](../design/orchestrator/modules/recipe-manager.md)
3. 저장한 Recipe로 DT Auto 단일 사이클을 검증한 뒤 Repeat·완료 횟수·Stop 취소를 검증한다. [Auto Controller 사양](../design/orchestrator/modules/auto-controller.md)
4. M2 설정 작업과 Auto를 통합하고 M1 Omniverse Follow를 자동 운전에서 회귀 검증한다. 실장비 Sync Auto는 M1 혼합 수동 시험 결과를 확인한 뒤 실행한다.
5. M2에서 Omniverse 담당자와 충돌 JSON 형식과 전달 기준을 정의하고 충돌 검출·해소를 통합 검증한다.

## 7. 외부 의존성 및 Risk

- **M1 실장비**는 혼합 버스, 실제 Loader I/O 및 시험 시간 확보가 필요하다. 가상 검증과 혼합 검증 결과를 따로 관리한다.
- **M1 Omniverse Follow**는 담당자와 합의한 상태 패킷 형식, 운영 주소 및 USD 매핑을 확인한 뒤 통합한다.
- **M2 Omniverse Collision**은 담당자의 충돌 검출·해소 구현 일정에 맞춰 JSON 형식과 짧은 검출의 전달 기준을 정한 뒤 통합한다.
- **M2 설정 작업**은 기존 Motion Server API와 PDO 설정 반영 경로를 먼저 확인한다.
- **M3 호환성**은 FMU·ovFMI·Kit/Isaac Sim과 대상 OS에서 실행 여부를 확인한 뒤 단일 축 중계·Time Gear의 공수를 산정한다.

## 8. Repository 및 관리

2026-11-27 합의에 따라 Orchestrator와 HMI는 DT-demo에 두고, Motion Server와 Soft ESC는 각각 기존 독립 Repository를 유지한다. 사양/설계/계획/검증 기록과 코드 변경을 함께 관리하며 외부 의존 버전을 기록한다. 이 계획은 기존 DT Demo 계획에 추후 반영할 검토 문서이다.

## 9. M3 / Phase 2 — ovFMI·Omniverse 통합, Soft ESC 중계 및 Time Gear

### 9.1 반영 근거와 결정 상태

2026-11-27 「ICEops 개발 주체 설명」 대화와 본 Planning 대화에 공유된 내용을 반영한다. M3는 12월 1차 데모 이후 기존 Festo CMMT-AS Drive FMU를 재사용하는 단계다. 단일 축 PP부터 통합 검증하고 2027년 1월 말을 목표로 한다.

| 항목 | 상태 | 계획 반영 |
|---|---|---|
| 12월 1차 데모 우선 완료 | 사용자 결정 | 조정한 M1/M2 범위와 완료 기준을 1~6장에 적용 |
| 기존 CMMT-AS FMU 재사용 | 기존 개발 자산에 대한 사용자 확인 | 실행 산출물·버전·변수·대상 OS 확인 후 사용 |
| ovFMI를 통한 FMU의 Omniverse 실행 및 물리 피드백 | M3 목표 | 대상 Kit/Isaac Sim 및 기존 FMU의 호환성을 먼저 확인하고 단일 축을 통합 |
| Soft ESC 양방향 중계 | M3 목표 | 실시간 제어 환경에서 받은 EtherCAT 지령을 Omniverse의 FMU로 전달하고 모델 피드백을 기존 제어 경로로 반환 |
| Time Gear | M3 목표 · 상세 설계 미확정 | 실시간 통신을 유지하면서 가상 모델 시간의 감속·기준·가속을 검증 |
| 단일 축 PoC 약 1주 | 이전 assistant 잠정 추정 | 확약 일정이나 완료 기준으로 사용하지 않음 |

ICEops 등 타사 제품의 개발 주체·기능·공개 여부를 우리 구현의 검증 근거로 사용하지 않는다. 우리 데모의 차별점 검증은 실제 제어환경에서 Fieldbus/Device Profile을 거쳐 가상 장치를 구동하고, 같은 운전·Recipe의 가상 검증과 실제 적용을 연결하는 시나리오로 구체화한다. 경쟁 우위의 확정 판단은 비교 근거 확보 후 수행한다.

### 9.2 Phase 1과 M3의 목표

| 구분 | Phase 1 — 12월 1차 데모 | Phase 2 — M3 |
|---|---|---|
| 동작 계산 | Soft ESC 측 모델 실행. M1부터 Omniverse가 가상 상태 추종 | Omniverse에서 ovFMI로 기존 Drive FMU를 실행하고 PhysX와 계산·피드백 책임을 정의 |
| 제어 경로 | Motion Server + Soft ESC + Orchestrator | 실시간 제어 환경(Motion Server/EtherCAT) ↔ Soft ESC ↔ Omniverse(ovFMI/FMU) |
| 운전 기능 | M1 Manual·Parameter Sync·Parameter Save, M2 Auto·Recipe·PDO Pairing·State Alignment | 같은 제어 경로의 단일 축 PP와 물리 상호작용 검증부터 시작 |
| 시간 | 기존 실시간 운전 기준 유지 | 실시간 통신은 Wall-clock으로 유지하고 Time Gear로 모델 Simulation Time을 조절 |
| 완료 판단 | M1 수동 DT/Sync와 M2 전체 데모 완료 기준 | 단일 축 지령·피드백, Stop/Fault, Time Gear의 재현 가능한 통합 시험 결과 |

M3 착수 시 ovFMI 실행 구성과 FMU·PhysX 간 모델 계산 및 피드백의 책임을 먼저 정한다.

### 9.3 선행 확인 및 개발 순서

M1의 연동 준비에서 실행 환경 정보를 확보하고, 1월에 아래 순서로 진행한다. M1 Omniverse Follow, M2 Collision 연동과 Soft ESC 구성을 기준으로 중계·시간 연동을 검증한다. Omniverse 담당자와의 역할 분담·가용성은 착수 시 확인한다.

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

M1 Omniverse 계약 검토에서는 장치/운전 상태와 모델 실행 방식을 구분하고, Command/Event/State에 사용하는 Timestamp의 시계와 단위를 명시한다. Fieldbus/Device Profile Adapter, Behavior Model, FMU 실행기 및 Omniverse 연동부의 책임 경계를 기록한다. FMU 실행 위치 변경과 Time Gear 구현·검증은 M3에서 진행한다.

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
| v0.7 | 2026-11-30 | M1 Device Setup 조회 화면과 수동 DT/Sync 시험 준비도·완료 기준 추가. Omniverse Follow·Collision을 M2로 이동하고 단계별 일정과 장비·계약 의존성 조정 |
| v0.8 | 2026-11-30 | Omniverse Follow·Collision을 M1 수동 통합 완료 기준에 포함. M2에서는 자동 운전 중 회귀 검증 |
| v0.9 | 2026-11-30 | 가상 상태와 충돌 검출·해소의 양방향 UDP/JSON 전송 확정. 송신은 목적지 IP·포트, 수신은 로컬 포트 설정. 가상 축·Loader·충돌 상태의 `type`·`data` 패킷 형식 정의 |
| v0.10 | 2026-11-30 | M1 Omniverse 완료 기준을 축·Loader 동작 추종으로 조정. 충돌 검출·해소, JSON 형식 정의와 구현·검증을 M2로 이동 |
| v0.11 | 2026-12-02 | Parameter Sync·Parameter Save를 M1으로 분류하고 실제·가상 8개 항목의 전체 지원과 적용 전 차단 기준을 추가 |

## 11. 기술 부채

| ID | 상태 | 문제 | 완료 기준 |
|---|---|---|---|
| DT-TD-001 | 미착수 | 장치 설정 오류로 DT Demo 기동이 실패할 때 터미널에 전체 Traceback과 내부 코드 위치·절대 경로가 노출된다. | 잘못된 장치 설정으로 실행했을 때 운영 출력에는 오류 원인과 수정할 설정만 표시한다. 개발용 상세 진단은 별도 로그에서 조회할 수 있게 한다. |
