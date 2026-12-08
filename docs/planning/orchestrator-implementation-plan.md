# DT Demo — Orchestrator Implementation Plan

**2026-12-08 · v0.18 · Edge #1 배포·멀티 Pendant 및 Omniverse HMI 탭**
관련 문서: [DT Demo Overall 및 모듈 사양](../design/orchestrator/architecture.md), [Soft ESC Gap Analysis](https://chatgpt.com/space/page_03103215e4088191bbc5aaf06940a026).

## 1. Milestones

- **M1 · 2026-12-11 목표 · DT/Sync 수동 운전, Omniverse HMI 통합 및 Docker 배포.** HMI·Pendant, Device Setup, 실제·가상 라우팅, 축·Loader, Stop/Fault·복구를 검증한다. 실제·가상 축의 양방향 Parameter Sync와 별도 Parameter Save를 확인한다. Omniverse의 축·Loader 동작 추종을 검증하고, Omniverse 화면을 확인하고 조작할 수 있는 전용 탭을 HMI에 추가한다. DT Demo의 Orchestrator와 HMI를 Docker에서 실행해 기존 장치 연결과 수동 운전을 검증한다.

- **M2 · 2026-12-30 목표 · Full Operation Integration.** Recipe·티칭·Auto/Repeat와 State Alignment를 통합하고 PDO 조회·비교를 검증한다. Omniverse 충돌 검출·해소의 UDP/JSON 형식을 정의하고 구현·검증한다. 12/24에 가상 DT Auto와 설정 기능을 중간 점검하고, 12/28~30에 실장비 Sync Auto, Omniverse Follow 회귀와 충돌 통합 시험을 목표로 한다.

- **M3 · 2027년 1월 말 목표 · FMU/Time Gear 통합.** ovFMI로 기존 CMMT-AS FMU를 Omniverse에서 실행한다. Soft ESC가 실시간 제어 환경과 FMU 사이의 지령·피드백을 양방향 중계하는 경로에서 단일 축 PP, Stop/Fault 및 Time Gear를 검증한다. 실제 장비에서 발생한 Fault를 Omniverse의 대응 DT 장치에 표시한다. [M3 완료 기준](#96-m3-acceptance-criteria)

M1과 M2는 12월 1차 데모(Phase 1), M3는 1월 FMU 연동 단계(Phase 2)다. 실장비 시험일은 사용자 확인 후 확정한다. M1 Omniverse Follow 일정은 담당자와 USD 매핑 및 상태 전송 설정을 확인한 뒤 확정한다. M2 충돌 연동 일정은 Omniverse 충돌 구현 일정에 맞춘다. M3 일정은 ovFMI·FMU 호환성 검증 결과를 반영한다.

## 2. 역할 및 가용성

Omniverse만 별도 담당자. 사용자와 ChatGPT/Codex가 Orchestrator, HMI, Soft ESC 및 Motion Server 연동을 공동 진행한다. 사용자는 설계 결정 및 실제 장비 시험, AI는 접근 가능한 개발 환경에서 코드 분석/구현/자동화 시험/문서 지원, 디버깅은 공동 수행. AI의 독립 백그라운드 개발이나 별도 인력 투입을 가정하지 않는다. 가용 공수 미확정으로 일정은 목표이며 일부 주말 포함.

## 3. 진행 현황 및 통합 개발 일정

### 3.1 진행 현황 (2026-12-08 기준)

Soft ESC 기반 패키지는 사용자 확인에 따라 완료로 기록한다. Orchestrator의 상위 구조와 모듈별 운전 사양은 문서화했다. 장치 구성과 외부 인터페이스 계약은 통합 준비에서 확인한다. 기반 패키지 완료와 DT Demo 통합 검증은 각각 기록한다.

| 항목 | 현재 상태 | 근거 및 다음 작업 |
|---|---|---|
| Soft ESC 기반 패키지 | 완료 · 2026-11-27 | 사용자 확인. 준비된 Motion Server + Soft ESC 구성에서 가상 축·Loader I/O와 Edge #2 연동을 확인하는 작업은 DT Demo 통합 검증에 포함 |
| Motion Server 기반 패키지 | 내부 1.0 기준선 반영 · 가상 수동 API 검증 | 시험 서버 `ea7ed1e`에서 TCP·Heartbeat·피드백, 제어권, 축 지령, Loader I/O, Stop 및 Disable 경로를 확인했다. TD-043~046은 Motion Server 후속 작업으로 관리한다. |
| Architecture/API | Orchestrator 사양 문서화 | Overall·모듈별 책임과 명령/상태/Stop 정책을 정리했다. 가상 축·Loader는 Motion Server + Soft ESC로 시험했다. |
| 가상 축 수동 운전 | 구현·L2 검증 완료 | HMI의 Servo·Homing·Jog·다축 PP, DualSense 단축 Jog·다축 PV와 속도 제한, Jog 중 DualSense 단절·재연결을 시험했다. [X 검증](../validation/2026-11-27-virtual-x1-manual.md) · [가상 3축 검증](../validation/2026-11-27-virtual-xyz-manual.md) |
| 가상 Loader 수동 운전 | 구현·L2 검증 완료 | HMI와 DualSense로 Load·Unload, 양 끝단 센서와 밸브 출력을 확인했다. 정상 완료 후 선택 출력을 유지하고 공통 Stop에서 두 출력을 해제한다. [Loader 검증](../validation/2026-11-27-virtual-loader-manual.md) |
| HMI 표시·상태 복구 | 구현·L2 검증 완료 | HMI 축 이름과 체크박스 배치를 정리하고 Loader의 현재 끝단과 공통 Stop 확인을 구분했다. WebSocket 갱신 중단·재연결, 마지막 값·수신 시각, 공통 Stop·전체 Servo Off, 이전 Jog 재개 방지를 검증했다. [HMI 검증](../validation/2026-11-27-hmi-state-reconnect.md) |
| Device Manager M1 | 구현 · 가상 DT 통합 및 Sync 단위 검증 | X·Y·Z·Loader1·Loader2의 실제·가상 매핑, DT/Sync 라우팅, 피드백 처리, 무효 피드백의 Stop·Fault를 구현했다. 혼합 설정에 실제·가상 축과 두 Loader 쌍을 등록했다. 최신 혼합 구성의 잔여 시험은 §4.3에 정리했다. |
| Device Setup · 장치 조회 | 구현 · 가상 구성 Chrome 검증 | X·Y·Z와 두 Loader의 실제·가상 매핑, 축 위치, 정지·Fault, 유효 피드백, Sync 차단 사유를 표시한다. 이전 가상 구성에서 실제 매핑 누락에 따른 Sync 거절을 확인했다. |
| Parameter Sync · M1 | 구현 · 단위 시험 통과 · 사용자 동기 시험 완료 보고 | 실제·가상 X·Y·Z의 8개 항목 비교, 양방향 복사, 적용 후 읽기 확인, 별도 Parameter Save를 구현했다. HMI에서 양쪽 현재 값과 편집값을 소수 둘째 자리까지 표시하고 선택한 쪽에 수정값을 적용한다. M1 완료 기록에 축별·방향별 적용값과 저장 결과를 남긴다. |
| 초기화 · 연결 복구 | 구현 · 가상 DT 통합 및 Sync 단위 검증 | HMI 초기화, 운전 중 TCP 단절의 Fault, 재연결 후 모드 유지, 명시적 제어권 재획득과 새 지령을 확인했다. 운전 모드와 관계없이 Fault가 확인된 매핑 축에 Reset을 전달한다. 혼합 환경의 Sync 재연결과 DT에서의 실축 Fault Reset은 장비 검증이 남았다. [TCP 검증](../validation/2026-11-30-m1-initialize-motion-reconnect.md) · [DT-TD-002](../TD/details/TD-002-fault-reset-routing.md) |
| 실장비 DT/Sync | 혼합 구성 준비 · 통합 완료 기록 대기 | 혼합 설정을 기준으로 DT의 가상 전용 구동, Sync의 실제·가상 동시 구동, 독립 피드백과 모드별 공통 Stop을 확인한다. |
| Omniverse Follow | DT Demo 송신 구현 · 가상 동작의 UDP 에뮬레이터 검증 | 초기 송신 형식으로 가상 축과 두 Loader의 상태 변화와 50 ms 기본 주기를 확인했다. 최신 형식은 축 이름 소문자 `x`·`y`·`z`, 두 패킷의 `op`·`topic`·`type`·`msg`를 사용한다. 최신 형식과 송신 중단·재개는 UDP 소켓 단위 시험으로 확인했다. 실제 Omniverse 수신과 USD 모델의 홈·방향·동작 추종은 통합 시험에 남았다. [초기 검증](../validation/2026-11-30-m1-omniverse-udp.md) · [현행 형식](../design/orchestrator/modules/omniverse-interface.md) |
| HMI Omniverse 탭 | M1 · 구현·Edge #1 배포 완료 · 사용자 동작 확인 | 중앙 프레임에 운영 뷰어와 카메라 조작을 통합했다. 상단 상태와 하단 공통 Stop을 유지하고 뷰어를 별도로 다시 불러올 수 있다. Edge #1 배포 후 사용자가 동작을 확인했다. [Omniverse 탭 검증](../validation/2026-12-08-m1-omniverse-hmi-tab.md) |
| DT Demo Docker 전환 | M1 · Edge #1 배포 및 통신 검증 완료 | Windows 선행 시험 후 Ubuntu Edge #1에 `dt-demo`를 배포했다. Windows·갤탭의 HMI LAN 접속, 같은 호스트의 Motion Server TCP·피드백, 운영 주소로의 Omniverse UDP 송신을 확인했다. [Edge 배포 검증](../validation/2026-12-08-m1-linux-multi-pendant.md) |
| 멀티 Pendant | M1 · Linux 시험 완료 · 사용자 확인 | DualSense 두 대를 장치 ID로 고정했다. 전원을 끈 뒤 연결 순서를 바꿨을 때 `hidraw` 경로가 바뀌어도 같은 컨테이너에서 기존 번호로 복귀했다. 실제 조작 시험의 완료는 사용자가 확인했다. Servo 재인가 시 이전 PV 지령 재적용 문제는 Motion Server TD-052에서 수정·검증했다. [멀티 Pendant 검증](../validation/2026-12-08-m1-linux-multi-pendant.md) |
| HMI · Pendant 개선 | 구현 · 설정 속도 표시와 이동 햅틱 사용자 시험 완료 | Manual Control의 Pendant 설정에 다축 PV의 선택 비율과 축당 최대 요청 속도를 표시한다. 축·Loader의 유효한 이동 피드백이 유지되는 동안 햅틱을 갱신한다. 사용자가 [구현 커밋 `befe05d`](https://github.com/IlgonKo/DT-demo/commit/befe05d0f105b54cffe781b8f3b55aee2e9ee5da)의 속도 표시와 햅틱 시험 완료를 확인했다. 가상 환경의 HMI↔Pendant 전환 전 Servo Off 검증도 완료했다. [Servo·소스 전환 검증](../validation/2026-12-01-m1-soft-esc-servo-source-switch.md) |
| 수동 운전 설정 | 구현 · 단위 시험 통과 | HMI에서 축별 PP 목표와 지령 속도를 입력한다. Pendant 다축 PV는 S/W Limit 접근에서 감속·정지를 두 단계로 적용하며 Sync는 실제축을 기준으로 같은 속도를 양쪽에 전달한다. `.env`로 PV 기준 속도·감속/정지 조건, PP·Homing·Loader·Servo On·State Alignment 타임아웃을 설정한다. [수동 운전 사양](../design/orchestrator/modules/manual-controller.md) |
| Diagnostics · Motion Server 재시작 | 구현 · 단위 시험 통과 | 계획·복구 재시작 요청 접수 후 `DT_RESTART_SECONDS`(기본 15초) 대기, 새 연결에서 서버·버스 상태를 각각 한 번 조회한다. 서버·버스 정상 시 `재시작 완료`를 표시하고 남은 축 Fault는 시스템 상태에 표시한다. 실제 서버에서 수정 버전을 검증한다. [HMI 사양](../design/orchestrator/modules/hmi-interface.md#diagnostics의-motion-server-재시작) |
| Omniverse Collision | M2 · 형식 정의와 구현 예정 | Omniverse에서 검출·해소를 구현하고 담당자와 충돌 UDP/JSON의 필드와 전달 방식을 정의한다. DT Demo에서 수신해 Stop·Fault와 해소 후 수동 복구를 검증한다. |
| PDO 확인 · M2 | 혼합 버스와 HMI 검증 완료 | 혼합 버스에 연결된 Device Setup에서 실제·가상 X·Y·Z의 RxPDO·TxPDO Assignment와 Mapping이 모두 일치함을 확인했다. 태블릿·모바일 브라우저에서 축 선택과 일치·불일치 표시를 검증했다. |
| M2 자동 운전·설정 | 계획 | Recipe, Auto, State Alignment를 통합하고 DT·Sync에서 검증한다. |
| M3 FMU 통합 | 계획 · 2027년 1월 말 목표 | ovFMI 실행 환경 확인, 단일 축 FMU 통합, Soft ESC 양방향 중계, Time Gear 및 DT의 실제 장비 Fault 표시를 검증한다. |

Pendant 속도 표시·햅틱의 검증 기준은 `befe05d`다. 이 커밋 기준으로 단위 시험 93개와 HMI JavaScript 구문 검사가 통과했다. 현장 적용 버전과 통합 결과는 시험별로 기록한다.

이전 진행 기록의 참조 커밋은 Soft ESC `e8ad0b9`, Motion Server `eff4d12`다. 시험에 실제 사용한 버전 조합과 RF별 검증 결과는 DT Demo 통합 검증 기록에 남긴다.

### 3.2 조정 일정

| 기간 | 작업 | 완료 목표 | 상태 |
|---|---|---|---|
| 11/27~30 | 기반 통합·Device Manager | 준비된 Motion Server + Soft ESC에서 가상 축·Loader와 운전 경로 확인 | 가상 시험 완료, 실장비 미검증 |
| 12/1~4 | M1 Device Setup·복구 | 매핑과 피드백 조회, Sync 준비 상태·거절 사유, HMI 초기화·복구 경로 | 구현 완료, 혼합 장비 검증 대기 |
| 12/7~9 | M1 가상 회귀 | 최신 HMI·Pendant, 두 Loader·공통 Stop, Motion Server 재시작·재연결, 시험 기록 | 최신 단위 시험 완료, 가상 통합 회귀 대기 |
| 12/8~11 | M1 Docker 전환 | Windows Docker 선행 검증, Edge #1 Docker 배포와 실제 DualSense 시험 | 12/8 Edge #1 배포, LAN·TCP·UDP 및 멀티 Pendant 시험 완료 |
| M1 연동 기간 | Omniverse Follow | X 수신·추종 → Y·Z와 Loader1·Loader2 상태 표시·동작 추종 | Omniverse 담당자와 모델 매핑·실행 환경을 확인해 시험일 확정 |
| 12/8 | M1 HMI Omniverse 탭 | 운영 뷰어, 카메라 조작과 다시 불러오기 통합 | Edge #1 배포와 사용자 동작 확인 완료. 실제 Galaxy Tab S8 Ultra 터치·재연결 확인 대기 |
| M1 연동 기간 | Parameter Sync | 실제·가상 X·Y·Z의 8개 항목 양방향 적용·읽기 검증과 별도 Parameter Save 확인 | 사용자 동기 시험 완료 보고, 축별·방향별 적용과 저장 결과 기록 대기 |
| 12/10~11 | M1 수동 시험 | 혼합 버스에서 실제·가상 X부터 시작해 X·Y·Z와 두 Loader의 DT/Sync 운전·정지·복구 검증 | 실장비 일정 확인 필요. 12/11까지 확인한 결과를 기록하고 미검증 항목의 시험일을 별도로 확정 |
| 12/14~18 | M2 Recipe·Auto | HMI 티칭·Recipe P1~P10, DT Auto 단일 사이클·Repeat | 목표 |
| 12/16~24 | M2 설정 작업 | PDO 조회·비교 검증, State Alignment 통합 | 개발 목표 |
| M2 연동 기간 | Omniverse Collision | 충돌 JSON 정의, 검출·해소 연동, Stop/Fault 및 수동 복구 | Omniverse 담당자와 구현·시험일 협의 |
| 12/24 | M2 중간 점검 | 가상 DT Auto와 개별 설정 기능 확인, 실장비 자동 운전 준비 점검 | 중간 검증 목표 |
| 12/28~30 | M2 전체 검증 | DT/Sync Auto, Manual·Omniverse Follow 회귀, Collision 통합 검증 | M1 수동 통합 결과와 M2 Omniverse 충돌 구현에 의존 |
| 2027-01-04~08 | M3 호환성 확인 | FMU·ovFMI·Omniverse 버전과 단일 축 기준 동작 확인 | 검증 결과로 1월 잔여 일정 산정 |
| 2027-01-11~22 | M3 단일 축 연동 | FMU 실행, USD/PhysX 연계, Soft ESC 양방향 중계, PP·Stop/Fault | 목표 구간 |
| 2027-01-25~29 | M3 Time Gear 및 통합 검증 | 기준·감속·가속, 통신 주기·정지·복구 계측, DT 모델의 실제 장비 Fault 발생·해제 표시 확인 | 1월 말 목표 |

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
| Omniverse 수동 연동 | 초기 형식으로 UDP 에뮬레이터의 수신을 검증했고, 최신 `msg` 형식과 송신 중단·재개는 UDP 소켓 단위 시험에서 확인했다. | 실제 Omniverse에서 X·Y·Z와 두 Loader 및 밸브의 수신·USD 동작 추종과 수신 복구를 확인한다. |
| 실제·가상 혼합 버스 | 혼합 장치 매핑을 등록했다. 가상 전용 구성의 Sync 전환 거절과 단위 시험에서의 양쪽 라우팅을 확인했다. | DT의 명령 로그에는 가상 주소만 있고 실제 장치는 정지 상태여야 한다. Sync의 실제·가상 동일 지령, 독립 피드백과 양쪽 공통 Stop을 확인한다. |
| 실장비 시험 준비 | 혼합 설정의 축 인덱스와 Loader I/O 채널을 등록했고, 두 실제 Loader의 Load·Unload 끝단 유지 동작은 사용자 확인을 받았다. | 대상 장비에서 적용된 축 주소·단위·방향, 원점·제한과 Loader I/O를 대조하고 단축부터 다축·Loader로 확대한다. |
| Stop·Fault·재연결 | 가상 DT의 운전 중 TCP 단절과 HMI 초기화, HMI WebSocket·Pendant 입력 단절을 검증했다. Sync 재연결과 재시작은 단위 시험에서 확인했다. | 혼합 환경에서 실제·가상 정지, Sync 모드 유지, 명시 복구 및 제어권 재획득 전후를 확인한다. Diagnostics의 계획·복구 재시작은 최신 버전으로 확인한다. |
| 시험 환경 재현성 | Loader 모델 시간 불일치로 출력 변경과 센서 응답이 분리된 상태를 관찰했다. Soft ESC와 Motion Server 초기화 후 재시험을 통과했다. | 시험 전 정상 버스·유효 피드백·제어권·Servo 상태와 Loader 끝단을 확인한다. 배포 버전·매핑·시험 결과와 재초기화 시 상태를 기록하고 예정된 수동 시험 구간 동안 반복 조작을 확인한다. |

M1 Device Setup에서 현재 매핑을 조회하고 Parameter Sync·Parameter Save를 조작한다. 매핑 변경은 시험별 JSON에서 한다. 운영 중 매핑 편집·저장 화면의 필요성은 시험 구성 변경 빈도를 확인해 M2에서 검토한다.

### 4.2 완료 기준

- [x] 기존 TCP API 연결/Heartbeat/Feedback 및 제어권 획득·반납을 가상 통합 시험에서 확인했다. [가상 X 검증](../validation/2026-11-27-virtual-x1-manual.md)

- [ ] Init/Ready/Running/Fault, 공통 Stop, HMI의 명시적 초기화·Fault 복구. 운전 중 Motion Server 단절, 재연결 후 모드 유지, 새 제어권 요청과 자동 재개 방지.

- [ ] Servo, 단축 Jog, 다축 PV 및 거리 기반 속도 제한, HMI PP, Homing

- [ ] HMI/Pendant 선택 및 입력 처리. HMI HTTP 접수·거절과 WebSocket 전체 상태(기본 100 ms), 재연결과 갱신 중단 시 조작 정책

- [ ] Device Setup에서 적용 매핑, 장치별 피드백 유효성·정지·Fault, Sync 전환 차단 대상과 사유를 확인한다. 가상 전용과 혼합 구성을 모두 검증한다.

- [ ] 실제·가상 X·Y·Z에서 PP/PV 공통 8개 항목을 읽고 양방향으로 적용·읽기 검증한다. 대상은 정방향·역방향 최고속도, PP 가속도·감속도, S/W Limit 하한·상한, Jog Low·High 속도다. 필수 항목을 확인할 수 없는 시험에서는 쓰기 전 선택 축의 전체 적용이 차단되고 HMI에 사유가 표시되는지 확인한다. HMI의 별도 Parameter Save와 저장 결과를 확인한다.

- [ ] Galaxy Tab S8 Ultra(2960×1848) 가로 화면과 소형 세로 화면에서 고정 프레임과 Manual·Device Setup·Diagnostics 작업 화면을 확인한다. Diagnostics의 Motion Server 계획·복구 재시작, 접수 후 기본 15초 대기와 서버·버스 각각 1회 조회, 재시작 결과와 축 Fault의 별도 표시, 재연결 후 모드·제어권 정책을 검증한다.

- [ ] DT/Sync Routing, 실제/가상 상태 독립 관리. 매핑 누락 시 전송 전 전체 거절. 전송한 Sync 지령의 전체 거절·일부 접수·접수 미확인 시 공통 Stop 및 Fault

- [ ] Sync PV에서 사용자 설정으로 생성한 같은 목표 속도가 실제·가상 측에 전달되는지 확인한다. 장치 한계에 따른 거절·일부 접수·응답 미확인은 단위 시험으로 재현하고, 혼합 버스에서는 정상 지령과 양쪽 피드백을 계측한다.

- [ ] 운전 중 무효 피드백 또는 필수 피드백 누락 시 현재 모드 대상 전체 공통 Stop 및 Fault. Loader 양단 센서 OFF는 유효한 끝단 미감지로 처리

- [ ] 가상 환경과 실제·가상 혼합 환경에서 수동 Loader의 Load/Unload, 끝단 센서와 밸브 출력 유지 및 공통 Stop을 확인한다.

- [ ] 혼합 환경에서 HMI·Pendant로 DT의 가상 전용 동작, Sync의 실제·가상 동작과 독립 피드백을 확인한다. 공통 Stop은 DT에서 가상 전체, Sync에서 실제·가상 전체에 적용한다. 축은 유효한 B8=0, Loader는 공통 Stop 후 두 DO OFF로 정지를 확인한다. 일반 상태·Sync 진입의 Loader 정지는 두 DO OFF 또는 단일 방향 DO와 해당 끝단 DI만 ON일 때 인정한다. 기본 2초의 Stop 정지 확인 제한을 검증한다.

- [ ] 수동 운전에서 Omniverse의 가상 X·Y·Z와 Loader1·Loader2 및 밸브 Follow를 확인한다. 상태 수신을 재개하면 최신 상태를 반영하는지 검증한다.

- [x] HMI Omniverse 탭의 실시간 영상, 카메라 입력과 뷰어 재연결 경로를 검증하고, Edge #1에 배포해 사용자 동작 확인을 받았다. [Omniverse 탭 검증](../validation/2026-12-08-m1-omniverse-hmi-tab.md)

- [ ] 실제 Galaxy Tab S8 Ultra에서 Omniverse 탭의 터치 조작과 영상 재연결을 확인한다.

- [ ] Windows Docker에서 `DT_PENDANT=0`으로 DT Demo를 실행한다. HMI HTTP·WebSocket과 수동 HMI 조작, Motion Server TCP, Omniverse UDP 및 컨테이너 재생성 후 외부 설정 적용을 검증한다.

- [x] Ubuntu Edge #1 Docker 배포, HMI LAN·Motion Server TCP·Omniverse UDP 송신 및 멀티 Pendant 시험을 완료했다. 연결 순서 변경과 장치 ID 유지, 실행 중 자동 재연결을 확인했다. [검증 기록](../validation/2026-12-08-m1-linux-multi-pendant.md)

- [ ] Ubuntu Edge #1 Docker에서 LED·햅틱과 Jog/PV 동작 중 입력 단절 시 정지, 재연결 후 새 입력에 따른 이동을 개별 계측한다.

가상 단독 시험, Parameter Sync, 혼합 운전, Omniverse Follow·HMI 화면 통합과 Docker 배포의 검증 결과를 기록하고 M1 완료 판정에 포함한다.

### 4.3 M1 완료까지 남은 작업과 검증

M1 수동 운전 기능을 구현했고 Ubuntu Edge #1 배포, 멀티 Pendant 시험과 HMI Omniverse 탭의 운영 동작 확인을 완료했다. 실제 갤탭의 Omniverse 터치·재연결, 수동 HMI 회귀, UDP 상태에 따른 Omniverse 동작 추종과 일부 혼합 운전 검증이 남아 있다. 시험에 사용한 DT Demo·Motion Server·Soft ESC 버전, 컨테이너 이미지와 장치 구성을 기록하고, 항목별 확인 결과로 M1 완료를 판단한다. 목표일은 **2026-12-11**이다.

Pendant 설정 속도·이동 햅틱과 Homing 수동 시험은 사용자 확인을 받았다. Parameter Sync는 사용자가 동기 시험 완료를 보고했으며, 아래 표의 적용·저장 확인 범위를 기준으로 결과를 정리한다. [Homing 검증](../TD/details/TD-003-homing-feedback.md)

| 남은 작업 | 완료에 필요한 확인 |
|---|---|
| 가상 운전 최종 회귀 및 태블릿 HMI | Windows Docker의 HMI에서 축별 PP·Jog와 두 Loader의 Load/Unload·출력 유지·공통 Stop을 확인한다. Galaxy Tab S8 Ultra 가로 화면의 Manual Control, Device Setup, Diagnostics와 PP 입력 키보드가 열린 상태의 공통 Stop 접근을 확인한다. 멀티 Pendant 전환은 사용자 시험을 완료했다. 다축 PV 감속·정지와 운전 중 입력 단절·복구는 Edge #1 Docker에서 개별 계측한다. |
| 실제·가상 혼합 DT/Sync 수동 운전 | Device Setup의 실·가상 매핑과 Sync 차단 사유를 확인한다. HMI·Pendant로 DT의 실제 장치 비구동, Sync의 실제·가상 동일 지령과 독립 피드백을 확인한다. 실제축 기준 PV 감속·정지 및 양쪽 공통 Stop을 확인한다. 양단 DI가 OFF인 Loader도 두 DO OFF이면 정지로 판정하고, 타임아웃 후 Fault Reset과 새 끝단 이동으로 복구 가능한지 확인한다. |
| Parameter Sync · Save | 사용자가 완료한 동기 시험 결과를 축·방향별로 대조한다. 기록이 없는 적용·읽기 일치 항목과 실제/가상 별도 Save 및 재시작 후 유지 여부를 확인한다. HMI에서 소수 둘째 자리 표시와 선택한 쪽만 수정·적용되는 것을 확인한다. 필수 항목 누락 시 쓰기 전 차단은 단위 시험을 근거로 기록한다. |
| Motion Server 재시작 · 실장비 통신/축 Fault 복구 | Diagnostics에서 계획·복구 재시작을 각각 확인한다. 기본 15초 뒤 두 조회가 한 번씩 수행되고, 정상 복구 후 남은 축 Fault와 별개로 `재시작 완료`가 표시되는지 확인한다. 혼합 Sync 운전 중 연결 단절의 Fault, 재연결 후 모드 유지, 제어권 재획득·새 지령 전 자동 재개 방지, DT에서 실축 Fault Reset 후 Sync 전환을 확인한다. |
| 실제 Omniverse Follow | 운영 주소에서 최신 UDP/JSON을 수신하고 `x`·`y`·`z`의 위치·홈·방향 및 두 Loader의 센서·밸브·동작이 USD에 반영되는지 확인한다. DT와 Sync에서 가상 상태를 추종하고 송신을 껐다 켠 뒤 최신 상태를 반영하는지 확인한다. |
| HMI Omniverse 탭 · 실제 갤탭 | Galaxy Tab S8 Ultra에서 실제 터치 조작과 영상 재연결을 확인한다. PC와 태블릿 에뮬레이션 및 사용자 운영 동작 확인은 검증 기록에 반영했다. |
| Edge #1 Docker의 Pendant 후속 계측 | LED·햅틱 상태별 출력과 운전 중 입력 단절 후 정지·새 입력 재개를 개별 계측한다. 장치 ID 고정, 역순 재연결 및 멀티 Pendant 시험 완료는 검증 기록에 반영했다. |

시작 오류 출력은 Python의 [DT-TD-001](../TD/details/TD-001-startup-error-output.md)과 Windows Docker 실행 스크립트의 [DT-TD-004](../TD/details/TD-004-docker-startup-error-output.md)에서 관리한다. State Alignment 통합 검증, PDO 조회·비교, Recipe·Auto, Omniverse 충돌은 M2에서 검증한다.

## 5. M2 Acceptance Criteria

- [ ] P1~P10 Teaching, 편집, 저장/불러오기, 사용 포인트 수 1~10 설정, PP 조건 및 Dwell

- [ ] Cycle Preparation, PCB Loading, 저장된 사용 개수에 따른 경유점 이동, PCB Unloading

- [ ] DT/Sync Auto, Repeat, Cycle Count, 모든 대상 도달/정지 및 센서 확인

- [x] 혼합 환경에서 Device Setup의 실제·가상 X·Y·Z RxPDO·TxPDO Assignment와 Mapping을 조회하고 구성별 일치 여부를 확인했다.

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
- **M1 HMI Omniverse 탭**은 기존 운영 뷰어를 사용한다. 브라우저에서 조작 화면과 영상 스트림에 접근해야 한다. Edge #1 배포 후 사용자 동작을 확인했고 실제 갤탭의 터치·재연결을 별도 확인한다.
- **M1 Docker 전환**은 Edge #1에서 Motion Server TCP와 Omniverse UDP 송신을 검증했다. DualSense는 Bluetooth로 연결하고 Linux HID 장치를 컨테이너에서 감지한다. 운영 Omniverse의 수신과 동작 추종은 Follow 시험에서 확인한다.
- **M2 Omniverse Collision**은 담당자의 충돌 검출·해소 구현 일정에 맞춰 JSON 형식과 짧은 검출의 전달 기준을 정한 뒤 통합한다.
- **M2 설정 작업**은 기존 Motion Server API로 PDO 조회·비교와 State Alignment를 검증한다.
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
| DT의 실제 장비 Fault 표시 | 사용자 결정 · M3 범위 | 실제 장비 Fault의 발생과 확인된 해제를 논리 장치에 연결해 Omniverse 모델에 표시 |
| 단일 축 PoC 약 1주 | 이전 assistant 잠정 추정 | 확약 일정이나 완료 기준으로 사용하지 않음 |

ICEops 등 타사 제품의 개발 주체·기능·공개 여부를 우리 구현의 검증 근거로 사용하지 않는다. 우리 데모의 차별점 검증은 실제 제어환경에서 Fieldbus/Device Profile을 거쳐 가상 장치를 구동하고, 같은 운전·Recipe의 가상 검증과 실제 적용을 연결하는 시나리오로 구체화한다. 경쟁 우위의 확정 판단은 비교 근거 확보 후 수행한다.

### 9.2 Phase 1과 M3의 목표

| 구분 | Phase 1 — 12월 1차 데모 | Phase 2 — M3 |
|---|---|---|
| 동작 계산 | Soft ESC 측 모델 실행. M1부터 Omniverse가 가상 상태 추종 | Omniverse에서 ovFMI로 기존 Drive FMU를 실행하고 PhysX와 계산·피드백 책임을 정의 |
| 제어 경로 | Motion Server + Soft ESC + Orchestrator | 실시간 제어 환경(Motion Server/EtherCAT) ↔ Soft ESC ↔ Omniverse(ovFMI/FMU) |
| 운전 기능 | M1 Manual·Parameter Sync·Parameter Save, M2 Auto·Recipe·State Alignment 및 PDO 조회·비교 | 같은 제어 경로의 단일 축 PP와 물리 상호작용 검증부터 시작 |
| 시간 | 기존 실시간 운전 기준 유지 | 실시간 통신은 Wall-clock으로 유지하고 Time Gear로 모델 Simulation Time을 조절 |
| 장치 상태 표시 | 가상 장치 Follow와 Omniverse 충돌 피드백 | 실제 장비 Fault를 Omniverse의 대응 DT 장치에 표시 |
| 완료 판단 | M1 수동 DT/Sync와 M2 전체 데모 완료 기준 | 단일 축 지령·피드백, Stop/Fault, Time Gear, DT의 실제 장비 Fault 표시를 통합 검증 |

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
| P2-5 | DT의 실제 장비 Fault 표시 | Motion Server 진단·피드백과 실제 장치 매핑을 사용해 Omniverse에서 대응 장치의 Fault 발생·해제 표시를 확인 | 별도 산정 |

P2-1~3의 공수는 앞선 대화의 조건부 추정이다. P2-0 결과를 바탕으로 호환성 검증, Time Gear와 실제 장비 Fault 표시를 포함해 M3의 담당·일정을 산정한다. ovFMI 버전·라이선스·지원 기능은 공식 자료와 실제 실행으로 확인한다.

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
- [ ] 실제 장비에서 확인한 Fault가 올바른 DT 장치에 실제 장비의 Fault로 표시되며, 실제 장비의 해제 피드백 이후 해당 표시가 갱신되는지 검증한다. Motion Server 진단과 Omniverse 표시 결과를 함께 기록한다.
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

## 11. 기술 부채

각 항목의 요약과 상태는 [TD 항목 목록](../TD/README.md)에서 관리한다. 목록에서 항목별 상세 기록과 완료 기준을 확인할 수 있다.
