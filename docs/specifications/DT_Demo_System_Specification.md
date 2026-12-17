# Fieldbus 기반 Digital Twin 데모 시스템 기능 및 인터페이스 사양서

문서번호 DT-DEMO-SPEC-001 · 버전 3.0 · 기준일 2026-11-30 · M2 Recipe·Auto 개정 2026-12-16 (Markdown)

## 1. 문서 목적과 적용 범위

### 1.1 목적

본 사양서는 Fieldbus 기반 Digital Twin 데모의 시스템 구성, 운전 기능, 장치 제어, 상태 관리 및 인터페이스에 대한 구현 요구사항을 정의한다. Orchestrator, Soft ESC 및 Digital Twin 구현과 통합 시 본 사양서를 기준으로 사용한다.

“한다”로 기술한 항목은 적용 요구사항이다. TBD는 기능 원칙을 유지하되 구현 시 값·형번·절차를 확정해야 하는 항목이다. 설계 요구사항과 구현·시험 완료 여부를 구분한다.

### 1.2 1차 구현 범위

| 구분 | 적용 범위 |
|---|---|
| 대상 공정 | Underfill dispensing 적용 맥락의 PCB Loading → Gantry Path Execution → PCB Unloading |
| 실제 시연 | 액체 토출 없이 갠트리 이동 경로와 Loader 동작 시연 |
| 구동 장치 | X·Y·Z 구동축, X2 수동 Guide Axis, Loader1·Loader2 및 실린더별 양단 센서·밸브 I/O |
| 제어 | Manual / Auto, DT / Sync, HMI / Pendant 입력, Teaching·Recipe·Parameter Pairing·State Alignment |
| 가상 장치 | Soft ESC의 EtherCAT Slave 인터페이스 및 장치 동작 모델 |
| Digital Twin | M1 Omniverse 가상 장치 Follow, M2 충돌 검출·해소 피드백 |
| 외부 연계 | 기존 Motion Server TCP API, M1 가상 상태 송신 및 M2 충돌 피드백 수신용 UDP/JSON |

### 1.3 제외 범위

- 실제 재료 토출 및 Underfill 품질 검증은 포함하지 않는다.
- CSP, 축간 경로 보간, 축간 도착 시간 동기화 및 블렌딩은 사용하지 않는다. 독립 PP 이동의 중간 툴 경로를 직선으로 보장하지 않는다.
- Festo AX는 후속 범위에서 검토한다.
- M1·M2의 장치 동작 모델은 Soft ESC에서 실행한다. Omniverse 내부 FMU 실행은 M3에서 검증한다.
- 중단한 자동 운전의 단계 중간 재개는 제공하지 않는다.
- Motion Server의 신규 기능 개발을 요구하지 않는다. 실제 사용하는 기존 API의 지원 범위와 제약을 확인하여 연계한다.

### 1.4 단계별 통합 범위

| 단계 | 목표 | 통합 범위 |
|---|---|---|
| M1 | 2026-12-11 | HMI·Pendant DT/Sync 수동 운전, Device Setup 조회, Parameter Sync·Parameter Save, Stop·Fault·초기화·복구, Omniverse 가상 축·Loader 동작 추종 |
| M2 | 2026-12-30 | 티칭·Recipe, Auto·Repeat, PDO 조회·비교, State Alignment, Omniverse 충돌 검출·해소 JSON 정의와 통합 시험 |
| M3 | 2027년 1월 말 | 기존 CMMT-AS FMU의 ovFMI 실행, Soft ESC 양방향 중계, Time Gear 및 DT의 실제 장비 Fault 표시. §16 참조 |

단계별 일정은 목표다. 실장비와 Omniverse 담당자의 시험 가능 일정은 통합 시 확인한다. [개발 계획](../planning/orchestrator-implementation-plan.md)

## 2. 시스템 구성과 책임

### 2.1 시스템 구성도

```mermaid
flowchart TD
    U["Tablet HMI / DualSense Pendant"] --> O
    subgraph C["Demo Control System"]
        O["Orchestrator"]
        M["Motion Server"]
        O <-->|"TCP · Commands / Feedback"| M
    end
    M <-->|EtherCAT| B["Shared EtherCAT Bus"]
    B <--> P["Physical Devices"]
    B <--> S["Soft ESC · Virtual Slave and Device Models"]
    O -->|"Virtual states · UDP/JSON · M1"| D["Digital Twin — Omniverse"]
    D -.->|"Collision feedback — M2"| O
```

### 2.2 구성 요소별 책임

| 구성 요소 | 구현 책임 | 경계 |
|---|---|---|
| Orchestrator | 운전 모드, 실제·가상 Pairing, 지령 대상 선택, Manual 지령 생성, Sequence·Repeat·Recipe, 상태 관리, HMI·Pendant 및 Omniverse 연계 | 장치별 PDO/SDO 처리는 Motion Server에 요청한다. |
| Motion Server | EtherCAT Master, 개별 장치 ID 기반 제어, PDO/SDO, 상태·진단 및 기존 통신·제어권 관리 | DT/Sync·Recipe·Pairing 정책은 Orchestrator가 담당한다. |
| Soft ESC | 가상 EtherCAT Slave 및 축·Loader 등 장치 동작 모델, 가상 상태·DI 생성 | Omniverse가 제어용 센서 상태를 생성하도록 하지 않는다. |
| Digital Twin | 가상 축 위치·I/O의 3D 표시(M1), 충돌 검출·해소 결과 제공(M2) | 모든 모드에서 가상 장치 상태를 추종하며 별도 장치 동작을 중복 계산하지 않는다. |
| HMI | 운전 요청·설정·티칭·상태 표시 | 요청의 허용·적용 여부는 Orchestrator가 결정한다. |
| Pendant | 설정파일로 매핑된 논리 기능 요청, LED·햅틱 | 별도 Motion Server 제어권 소유 연결을 추가하지 않는다. |

### 2.3 하드웨어 배치

| 장비 | 기능과 실행 소프트웨어 | 인터페이스 배치 | 데모 LAN 주소 |
|---|---|---|---|
| Edge #1 | Demo Control System · Orchestrator + Motion Server | Port 1 EtherCAT Master OUT, Port 2 Ethernet, Pendant Bluetooth | Port 2 `192.168.5.91/24` |
| Edge #2 | Soft ESC · EtherCAT Slave와 장치 동작 모델 | Port 1 EtherCAT Slave IN, Port 2 Ethernet | Port 2 `192.168.5.92/24` |
| Workstation | Digital Twin · Omniverse | Port 1 Ethernet | `192.168.5.251/24` |
| Tablet | 웹 HMI | Wi-Fi | `192.168.5.100/24` |
| DualSense | Pendant | Bluetooth → Edge #1 | 해당 없음 |

데모의 Ethernet·Wi-Fi LAN은 `192.168.5.0/24`(서브넷 마스크 `255.255.255.0`)를 사용한다. EtherCAT 전용 NIC 포트에는 일반 IP를 할당하지 않는다. 드라이브별 IP 값은 §3.1에 기록한다. Switch/AP는 연결 구성에 포함하며 구체 모델과 수량은 TBD-01에서 확정한다. Omniverse 수신 포트는 §11.1의 설정으로 관리한다.

기존 가상 검증의 시험망 주소는 Motion Server `192.168.0.128:15000`, Soft ESC Edge #2 `192.168.0.12`였다. 위 데모 LAN과 주소가 다르며, 실제 실행에는 시험 대상의 설정을 사용한다. [UDP 검증 기록](../validation/2026-11-30-m1-omniverse-udp.md) · [가상 Loader 검증 기록](../validation/2026-11-27-virtual-loader-manual.md)

```mermaid
flowchart TD
    subgraph EC["EtherCAT Network"]
        E1["Edge #1 — Demo Control System"]
        P["Physical Devices — Drives / I/O"]
        E2["Edge #2 — Soft ESC"]
        E1 <-->|EtherCAT| P
        P <-->|EtherCAT| E2
    end
    N["Ethernet Switch / Wi-Fi AP"]
    E1 <-->|Ethernet| N
    E2 <-->|Ethernet| N
    N <-->|Ethernet| W["Workstation — Digital Twin"]
    T["Tablet — HMI"] <-->|Wi-Fi| N
    D["DualSense — Pendant"] -->|Bluetooth| E1
```

### 2.4 공통 Fieldbus 요구사항

| ID | 요구사항 |
|---|---|
| ARC-01 | Motion Server 한 인스턴스가 공통 EtherCAT 버스의 실제·가상 장치와 통신한다. |
| ARC-02 | DT/Sync와 관계없이 실제·가상 Slave 연결 및 주기 통신을 유지하고, 운전 모드에 따라 명령 대상만 선택한다. |
| ARC-03 | 실제·가상 장치는 독립 Slave ID를 유지하며 Device Manager의 논리 장치 매핑으로 페어링한다. |
| ARC-04 | 동일 논리 지령 전송을 동일 EtherCAT 주기 실행 또는 실제·가상 상태의 완전 일치 보장으로 해석하지 않는다. |
| ARC-05 | 모든 모드의 표시 데이터 경로는 가상 장치 → Motion Server → Orchestrator → Digital Twin으로 한다. |

### 2.5 Orchestrator 상위 모듈과 저장소

| 상위 모듈 | 책임 |
|---|---|
| [System Controller](../design/orchestrator/modules/system-controller.md) | 공통 명령 접수·거절, 시스템 상태·모드, Stop·Fault·초기화·복구 관리 |
| [Device Manager](../design/orchestrator/modules/device-manager.md) | 실제·가상 장치 매핑, DT/Sync 라우팅, 피드백 보관, Parameter Sync, PDO 조회·비교, State Alignment 실행·완료 확인 |
| [Manual Controller](../design/orchestrator/modules/manual-controller.md) | 수동 Servo·Jog·PV·PP·Homing·Loader 실행 및 동작 완료 판단 |
| [Auto Controller](../design/orchestrator/modules/auto-controller.md) | 저장 Recipe로 자동 운전 준비·실행, 반복과 사이클 완료 집계 |
| [Recipe Manager](../design/orchestrator/modules/recipe-manager.md) | 현재 위치 티칭, Recipe 편집·저장·검증, 자동 실행용 저장 Snapshot 제공 |
| [HMI Interface](../design/orchestrator/modules/hmi-interface.md) | 웹 HTTP 명령의 접수·거절 응답과 WebSocket 전체 상태 전송 |
| [Pendant Interface](../design/orchestrator/modules/pendant-interface.md) | DualSense 입력의 공통 명령 변환 및 LED·햅틱 처리 |
| [Motion Server Interface](../design/orchestrator/modules/motion-server-interface.md) | TCP API, Heartbeat, 요청·응답 매칭, 피드백·재연결 처리 |
| [Omniverse Interface](../design/orchestrator/modules/omniverse-interface.md) | 가상 상태 UDP 송신(M1) 및 충돌 검출·해소 수신(M2) |

Sequencer는 Auto Controller의 하위 모듈이며 한 사이클을 실행한다. Device Setup은 Device Manager가 제공하는 정보를 다루는 HMI 화면이다. System Controller는 State Alignment를 승인하고 Device Manager는 장치 피드백으로 완료를 판단해 결과를 보고한다.

Orchestrator는 모듈 경계를 유지하는 단일 프로세스로 구성한다. 공통 명령의 접수 판단은 직렬화하고 장치 응답 대기와 외부 I/O는 비동기 처리한다. 장치 피드백은 읽기 전용 Snapshot으로 제공한다. 실제 기계의 안전 기능은 장비의 안전 시스템이 담당한다.

Orchestrator와 HMI는 `DT-demo`에서 함께 관리한다. Motion Server(`motion-server`)와 Soft ESC(`ethercat-device-simulator`)는 각각 기존 독립 저장소를 사용한다. 통합 시험에 사용한 저장소 버전과 설정은 검증 기록에 남긴다. [Overall 사양](../design/orchestrator/architecture.md) · [저장소 구성](../design/orchestrator/repository-strategy.md)

## 3. 장치 및 I/O 사양

### 3.1 Motion Devices

| 축 | 기구 작업 기준 | 모터 및 품번 | 컨트롤러 및 품번 | 수량 |
|---|---|---|---|---|
| X | EGC-70-370-TB-KF-0H-GK (556813) | EMMT-AS-60-M-LS-RMB (5242207) | CMMT-AS-C4-3A-EC-S1 (5340820) | 기구·모터·드라이브 각 1 |
| X2 | 부하 지지용 Guide Axis, 상세 TBD | 없음 | 없음 | 가이드 1 |
| Y | EGC-80-300-TB-KF-0H-GK (556814) | EMMT-AS-60-M-LS-RMB (5242207) | CMMT-AS-C2-3A-EC-S1 (5340819) | 기구·모터·드라이브 각 1 |
| Z | ELGD-BS-KF-80-300-0H-… (상세 TBD) | EMMT-AS-60-M-LS-RMB (5242207) | CMMT-AS-C2-3A-EC-S1 (5340819) | 기구·모터·드라이브 각 1 |

| 실제 드라이브 | v2.3 IP 설정 | 서브넷 마스크 |
|---|---|---|
| X | `192.168.5.221/24` | `255.255.255.0` |
| Y | `192.168.5.222/24` | `255.255.255.0` |
| Z | `192.168.5.223/24` | `255.255.255.0` |

X·Y·Z에 각각 가상 드라이브와 동작 모델을 대응시킨다. X2는 기구 관계에 따라 DT에서 표현하는 수동축이다. 발주용 Z축 전체 형번, X2 상세, 모터 결합 부품은 TBD-01에서 확정한다. DT Demo에서 축 지령의 대상은 Motion Server Axis Index로 식별한다.

### 3.2 Loader 및 I/O

| 품목 | v2.3 사양 | 수량 | 구성 |
|---|---|---|---|
| Loader 실린더 | DLGF-KF-25-300-PPSA (5072374) | 2 | Loader1·Loader2가 A/B형 PCB를 각각 취급 |
| Loader 밸브 | VUVG-L14-M52-A-G18-P1 (8033529) | 2 | 실린더별 개별 밸브 1개 |
| 양단 위치 센서 | SMT-8M-A-PS-24V-E-0,3-M8D | 4 | 실린더별 Unload(초기 끝단)와 Load |
| EtherCAT Remote I/O | CPX-AP-I-EC-M12 | 1 | CPX-AP-I 구성 |
| 통합 DI/DO 모듈 | CPX-AP-I-4DI4DO-M8-3P | 1 | Remote I/O의 하위 구성품 |

v2.3의 실제 I/O 사용 계획은 DI 4점과 DO 2점이다. 실제 밸브의 구동 채널 수와 배선, 출력 유지·해제 시 공압 회로 동작, 실린더별 Load/Unload 방향은 통합 시험에서 확인한다. 가상 시험의 DO 4점 매핑은 아래 §3.3을 따른다.

Switch/AP, NIC, 케이블, 전원, 배선, 공압 배관과 장착 부품의 모델 및 수량은 구현 시 산출한다.

### 3.3 가상 I/O 처리

| ID | 요구사항 |
|---|---|
| IO-01 | I/O의 Input / Output 방향은 EtherCAT Master를 기준으로 한다. |
| IO-02 | Soft ESC는 가상 DO → 밸브·Loader 동작 모델 → 가상 DI의 관계를 구현한다. DO 값을 DI에 단순 복사하지 않는다. |
| IO-03 | Loader 모델의 동작 결과로 양단 센서 상태를 생성한다. 밸브 출력 해제 시 동작은 선정된 실제 밸브 구성에 맞춰 정한다. |
| IO-04 | Omniverse의 밸브는 가상 DO에, Loader는 가상 DI에 연결한다. DT/Sync에 따라 실제 I/O로 전환하지 않는다. |
| IO-05 | 유효하게 수신된 양단 센서 OFF는 끝단 미감지 상태다. 이 값만으로 중간 위치·방향을 확정하지 않는다. Loader 중간 이동은 시각화용이며 끝단 센서 ON 시 해당 위치에 맞춘다. |
| IO-06 | Omniverse의 애니메이션을 가상 DI 생성이나 공정 완료 판정의 입력으로 사용하지 않는다. Loader 내부 연속 위치용 별도 전달 인터페이스는 추가하지 않는다. |

| 가상 시험 대상 | Soft ESC 모델 | I/O ID | DI 슬롯 1 채널 Unload / Load | DO 슬롯 2 채널 Unload / Load |
|---|---|---|---|---|
| Loader1 | `loader0` | `io0` | 0 / 1 | 1 / 0 |
| Loader2 | `loader1` | `io0` | 2 / 3 | 3 / 2 |

가상 Loader의 방향 전환에서는 기존 출력을 해제한 뒤 새 출력을 켠다. 정상 완료 후에는 선택한 밸브 명령을 다음 Loader 이동 또는 공통 Stop까지 유지한다. 공통 Stop은 가상 Loader의 두 출력을 해제하고 후속 피드백으로 실린더별 정지를 확인한다. [가상 시험 구성](../../config/virtual-device-manager.json)

## 4. 운전 모드와 제어권

### 4.1 모드 정의

| 구분 | 값 | 결정 대상 |
|---|---|---|
| Target Mode | DT / Sync | 명령을 받을 장치 |
| Operation Mode | Manual / Auto | 수동 지령 / Sequence 실행 |
| Control Source | `없음` 또는 연결된 `HMI n` / `Pendant 1` / `Pendant 2` 중 한 대 | Manual 일반 조작 및 Auto 실행 목록·Repeat·Start 요청 권한을 가진 장치 |
| Pendant 조작 방식 | 단축 Jog / 다축 PV / State Alignment / Parameter Sync / Auto | 터치패드로 순환하며 Auto 진입·이탈은 시스템의 Operation Mode를 변경한다. |
| HMI 조작 방식 | Jog / Positioning | Jog / PP 이동. Single/Multi 구분 없음 |

### 4.2 모드별 동작 대상

| 모드 | 명령 생성 | 명령 대상 | Digital Twin 추종 |
|---|---|---|---|
| DT · Manual | 선택된 HMI / Pendant | 가상 장치 | 가상 장치 상태 |
| DT · Auto | Orchestrator Sequence | 가상 장치 | 가상 장치 상태 |
| Sync · Manual | 선택된 HMI / Pendant | Pairing된 실제·가상 장치 | 가상 장치 상태 |
| Sync · Auto | Orchestrator Sequence | Pairing된 실제·가상 장치 | 가상 장치 상태 |

### 4.3 선택·요청 및 권한

| ID | 요구사항 |
|---|---|
| MOD-01 | Target Mode와 Control Source 선택은 HMI에서 요청한다. Operation Mode 변경은 조작권을 가진 HMI 또는 Pendant가 요청하며 Orchestrator가 Ready 및 전환 조건을 확인하여 적용한다. |
| MOD-02 | Manual Control Mode 변경도 Ready에서 허용한다. HMI는 Orchestrator가 반환한 실제 선택 상태와 거부 이유를 표시한다. |
| MOD-03 | 모든 연결 장치는 조작권을 받을 수 있다. Manual의 일반 동작은 한 번에 조작권을 가진 한 대에서만 요청한다. HMI·Pendant의 같은 기능은 출처 장치와 인자를 포함한 공통 명령으로 전달한다. System Controller가 접수 여부를 판단하고 Auto Controller가 자동 운전을 관리한다. |
| MOD-04 | 공통 Stop은 조작권과 관계없이 연결된 HMI와 Pendant에서 요청할 수 있다. HMI의 초기화·Fault 해제는 Pendant 선택 중에도 각 기능의 접수 조건에 따라 요청할 수 있다. |
| MOD-05 | DT에서 Sync로 전환하려면 Ready 상태에서 운전 대상 전체의 실제·가상 매핑, 유효한 피드백, 정지 상태를 확인한다. 조건을 충족하지 못하면 전환 요청을 거절하고 HMI에 대상과 사유를 표시한다. Device Setup에서 이동 중인 실제 축 또는 출력이 남아 있는 정지 미확인 실제 Loader를 개별 정지한 뒤 Sync 전환을 다시 요청할 수 있다. |
| MOD-06 | 각 HMI에서 자신의 HMI 또는 연결된 Pendant로 조작권 전환을 요청할 수 있다. 기존 조작자의 별도 반납은 필요 없다. System Controller가 Ready에서 운전 대상의 정지를 확인한 뒤 필요한 Servo Off를 요청하고, 유효한 피드백으로 Servo Off를 확인한 후 연결된 새 조작자에게 넘긴다. Running에서는 전환 요청을 거절한다. 전환 중 Motion Server 제어권을 유지한다. |
| MOD-07 | 조작권이 없는 HMI·Pendant가 끊기면 연결 상태만 갱신한다. 조작권을 가진 장치의 Jog/PV 입력이 끊기면 해당 동작을 정지시킨다. 조작권을 자동 이관·복원하지 않으며, HMI에서 다시 지정한 뒤 새 입력으로 운전한다. 새 Pendant는 L2 해제와 스틱 중립을 확인한다. |
| MOD-08 | HMI와 Pendant는 조작 설정을 공유한다. Pendant 조작 모드, 단축 대상 축, Loader, 다축 PV 속도 단계, 축별 Jog Low/High 및 Parameter Sync 대상 축·복사 방향은 조작권을 넘겨도 현재 값을 사용한다. |
| MOD-09 | DT Demo는 조작권 보유자 없이 시작한다. HMI에서 연결된 조작 장치를 명시적으로 선택하며 최초 부여에도 MOD-06의 조건을 적용한다. 조작권을 부여하기 전까지 일반 수동 지령은 거절한다. |
| MOD-10 | HMI의 운전 모드 변경, Device Setup 설정 적용·저장 및 Motion Server 계획 재시작은 요청한 HMI가 조작권을 보유하고 각 작업의 접수 조건을 만족할 때 허용한다. 상태 조회와 조작권 선택은 연결된 HMI에서 가능하며 공통 Stop은 MOD-04를 따른다. |
| MOD-11 | HMI의 Fault Reset, 초기화와 Motion Server 복구 재시작은 조작권을 요구하지 않는다. 각 작업의 기존 접수 조건을 적용한다. |
| MOD-12 | Manual/Auto 전환 시 조작권을 유지한다. Auto·Ready에서 조작권을 가진 HMI 또는 Pendant만 저장 Recipe의 실행 순서, Repeat 및 Auto Start를 요청할 수 있다. 실행 목록과 Repeat는 장치 간에 공유하며 조작권을 넘겨도 유지한다. Running 중에는 조작권 전환, 목록·Repeat 변경과 중복 Start를 거절한다. 모든 연결 장치에서 공통 Stop을 요청할 수 있다. |
| MOD-13 | Auto 운전 중 조작권 보유 HMI 또는 Pendant의 연결이 끊기면 System Controller가 조작권을 해제하고 공통 Stop을 접수한다. 후속 지령과 Repeat를 취소하고 복귀 이동 없이 전체 정지를 확인한 뒤 Servo Off를 요청한다. 정지·Servo Off 확인에 실패하면 Fault로 처리한다. 조작권이 없는 장치의 단절은 운전에 영향을 주지 않는다. 재연결만으로 조작권이나 운전을 복원하지 않으며, HMI에서 조작권을 다시 지정하고 새 Start를 요청해야 한다. |
| AUT-01 | Motion Server 제어권은 사용자가 HMI에서 명시적으로 획득·반납 요청한다. TCP 연결·재연결 후 자동 획득하지 않는다. |
| AUT-02 | Orchestrator가 자신의 기존 서버 연결에서 제어권 요청을 수행한다. Control Source와 Motion Server 제어권 소유자를 구분한다. |
| AUT-03 | 제어권 요청 전송만으로 획득 완료로 표시하지 않고 서버 결과를 확인한다. 재연결 후 이전 제어권·명령·Sequence를 자동 복원하지 않는다. |

## 5. 시스템 상태 및 복구

### 5.1 상태 정의

| 상태 | 정의 |
|---|---|
| Init | 설정·통신·장치 초기화와 정지·준비 상태를 확인한다. |
| Ready | 초기화를 완료하고 동작 또는 자동 운전 시작을 기다린다. |
| Running | 수동 이동·Homing·State Alignment 또는 자동 운전을 실행한다. Sequence의 센서 대기·Dwell·단계 전환도 포함한다. |
| Fault | 운전을 차단하는 이상에 대해 정지 처리하고 원인 해소 및 명시적 복구를 기다린다. 충돌 해소용 단축 Jog 예외는 5.4를 따른다. |

시스템 상태는 EtherCAT 상태 및 드라이브 CiA402 상태와 구분한다. Servo On 자체는 Running을 뜻하지 않으며 Fault 또는 Init이라는 표시만으로 물리적 정지 완료를 의미하지 않는다. 모든 개별 Error 응답을 시스템 Fault로 승격하지 않는다.

### 5.2 상태 전이

| 전이 | 조건·결과 |
|---|---|
| 시작 → Init | 설정 로드, 연결 및 장치 구성·Pairing 확인 |
| Init → Ready | 필수 초기화·통신·장치 정지·현재 모드 준비 확인, 운전 차단 Fault 없음 |
| Ready → Running | 유효한 동작 요청과 실행 조건 충족 |
| Running → Ready | 전체 동작·운전 종료 또는 통상 정지 완료 |
| Ready → Init | Diagnostics에서 승인된 Motion Server 계획 재시작 |
| Init / Ready / Running → Fault | 운전 차단 이상 또는 초기화 후 필수 확인 실패 |
| Fault → Ready | 원인 해소, 필요한 장치 Reset, 사용자 확인, 정지·준비 상태 확인 |
| 모든 상태 → Init | 사용자 초기화 요청. 제한 시간 정지 시도 후 Init 진행 |
| Init 중 초기화 요청 | 기존 초기화를 계속 수행하고 중복 시작하지 않음 |

```mermaid
stateDiagram-v2
    direction TB
    [*] --> Init: 시작
    Init --> Ready: 정지·준비 확인
    Ready --> Running: 실행 승인
    Running --> Ready: 정상 완료 또는 정지
    Init --> Fault: 준비 확인 실패 또는 이상
    Ready --> Fault: 운전 차단 이상
    Running --> Fault: 운전 차단 이상
    Fault --> Ready: Fault 해제 및 준비 확인
    Ready --> Init: 초기화 또는 계획 재시작
    Running --> Init: 초기화 요청
    Fault --> Init: 초기화 요청
```

### 5.3 Stop·Fault 해제·초기화

System Controller는 실행과 충돌하는 일반 명령을 즉시 거절하고 Stop을 우선 처리한다. 실행 모듈은 수동 동작 한 건, 또는 Auto Start부터 전체 자동 운전 한 건당 최종 결과를 한 번 보고한다. 보고에는 내부에서 식별한 대상 실행, 완료·실패·취소 여부와 실패·취소 사유를 담는다. System Controller는 현재 유효한 실행의 결과만 반영하며 실행 실패 사유와 현재 장치 상태로 Fault 여부를 판단한다. Stop 접수 후 도착한 기존 실행의 결과는 새 실행 상태, 완료 횟수 또는 다음 사이클에 반영하지 않는다.

| 기능 | 처리 절차 | 완료·실패 판정 |
|---|---|---|
| 통상 Stop | System Controller가 접수하고 진행 중인 실행을 취소한다. Manual/Auto Controller는 후속 지령을 중단하고 Auto Controller는 반복 예약을 취소한다. System Controller는 Device Manager를 통해 현재 모드의 운전 대상 전체에 정지를 요청한다. DT에서는 가상 장치 전체, Sync에서는 실제·가상 장치 전체가 대상이다. DT의 State Alignment로 실제 Loader가 초기 복귀하는 중에는 실제 Loader도 정지 대상에 포함하고 정렬을 실패로 종료한다. | System Controller는 정지 확인 중 Running을 유지하고, Stop 요청을 보낸 뒤 받은 유효한 피드백으로 모든 대상 장치의 정지를 확인한다. Auto에서는 이후 Servo Off까지 확인한다. 종료 조건을 충족하고 운전 차단 Fault가 없으면 Ready로 전이한다. 정지 확인 제한 시간은 System Controller가 Stop을 접수한 시점부터 계산한다. 기본값은 2초이며 Orchestrator 설정으로 변경할 수 있다. 만료 시 Fault 및 정지 미확인 표시 |
| Fault 해제 | 원인 해소 → 필요한 장치 Reset → 사용자 확인 → 정지·준비 확인 | 충족 시 Ready. 미충족 시 Fault 유지. 자동 재실행 없음 |
| 초기화 | 신규 동작 차단·실행 취소 → 제한 시간 정지 요청·대기 → Init → 필수 확인 | 정지 대기 만료도 기록 후 Init 진행. Init 후 정지·준비 확인 성공 시 Ready, 실패 시 Fault |

1차 데모의 축 정지는 Stop 요청 이후 받은 유효한 피드백의 Statusword bit 8(B8)=0으로 즉시 판정한다. 실제·가상 축 모두에서 이동 중 B8=1과 정지 시 B8=0을 검증하고, 실제 속도는 진단·검증에 사용한다. 별도 정지 유지 시간은 두지 않으며 Ready 전환에는 Fault 해소가 필요하다.

일반 Loader 상태 표시와 Sync 전환에서는 유효한 피드백에서 두 밸브 DO가 모두 OFF이거나, DO 하나만 ON이고 같은 방향의 DI만 ON이면 정지로 판정한다. 양단 DI가 OFF이면 끝단 미감지로 표시하며, 양단 DI 동시 ON 또는 두 DO 동시 ON은 신호 충돌로 처리한다. 공통 Stop 완료는 요청 이후 새 피드백에서 두 DO가 모두 OFF이면 확인한다. 제한 시간 내 Load/Unload를 완료하지 못하면 System Controller가 Fault로 전환한다. Fault 해제 시 정지 미확인 Loader의 두 DO가 모두 OFF이고 다른 Fault 원인이 해소됐으면 Ready로 복귀한다.

초기화 요청은 Running에서 정지 요청이 수행되지 않는 상황에도 가능하다. Init에서 현재 모드의 새 피드백으로 통신·매핑·필수 상태·정지 및 Fault 여부를 확인한다. 준비 확인 기본 제한은 5초이며 `DT_INIT_SECONDS`로 설정한다. 장치 Enable과 운전 재개는 새 요청으로 시작한다. Homing은 필요한 개별 동작의 실행 조건으로 확인한다.

### 5.4 충돌 처리

Omniverse 충돌 검출·해소와 아래 처리 경로는 M2에서 통합한다.

| 항목 | 사양 |
|---|---|
| 검출 경로 | Digital Twin → UDP/JSON → Orchestrator |
| 정지 대상 | DT: 가상 장치. Sync: 실제·가상 장치 모두 |
| 시스템 처리 | Stop 요청, 실행·반복·대기 동작 취소, Fault |
| 간섭 해소 | Fault 상태에서 기존 단축 Jog를 예외적으로 활용한다. 별도 복구 모드·버튼·자동 탈출 방향 판단 기능은 추가하지 않는다. |
| 복구 완료 | 충돌 원인 해소 후 사용자 Fault 해제 및 정지·준비 확인 → Ready |

드라이브의 기존 S/W Limit·허용 방향 제한을 Orchestrator에 중복 구현하지 않는다. 드라이브 S/W Limit과 기하학적 충돌은 구분하며 드라이브가 모든 충돌의 탈출 방향을 판단한다고 가정하지 않는다. 충돌 해소 메시지만으로 Fault를 자동 해제하거나 운전을 재개하지 않는다.

## 6. Manual Control

### 6.1 기능 사양

| ID | 기능 | 입력·처리 | 완료·정지 |
|---|---|---|---|
| MAN-01 | Pendant Single Axis | 선택한 X·Y·Z 중 한 축에 Jog 지령 | 중립 시 Jog 정지 |
| MAN-02 | Pendant Multi Axis | 스틱 입력으로 축별 PV 속도 벡터 생성 | 중립 시 정지 요청. Enable 해제는 직접 Servo Off |
| MAN-03 | HMI Jog | 축별 - / + 버튼과 Jog 속도 | 누르는 동안 이동, 놓으면 정지 요청 |
| MAN-04 | HMI Positioning | 축별 목표 위치 및 PP 조건. 축별 실행 또는 선택 축 함께 실행 | 대상 축의 도달·정지 확인. 보간·동시 도착 없음 |
| MAN-05 | Servo | HMI 축별·전체 On/Off. Pendant Trigger–Enable 직접 연결 | 실제 구동 상태 Feedback 확인 |
| MAN-06 | Homing | HMI 축별, Pendant 단축 선택 축 요청 | Running 관리, 완료 후 Ready. 실패·timeout 시 정지 요청 및 Fault |
| MAN-07 | Loader | 선택한 Loader1 또는 Loader2에 Unload(초기 끝단) / Load 이동 요청 | 대상의 끝단 센서를 확인한다. 가상 Loader는 선택한 밸브 출력도 확인하고 정상 완료 후 다음 이동 지령 또는 공통 Stop까지 유지한다. |

일반 수동 동작은 Manual 및 선택된 Control Source에서 요청한다. 제어권·장치 준비 및 개별 동작 조건은 Orchestrator가 확인한다. Sync에서는 Pairing된 실제·가상 장치에 같은 논리 지령을 보낸다.

### 6.2 Trigger 및 속도 제한

HMI 또는 Pendant의 Jog/PV 조작 입력이 끊기면 Orchestrator가 해당 동작을 정지시킨다. 재연결 후에는 새 조작 입력으로만 동작을 시작한다.

- Manual의 Pendant L2 누름·해제는 Servo On/Off에 직접 연결한다. 단축 Jog는 선택 축, 다축 PV는 X·Y·Z가 대상이다. DT에서는 가상축, Sync에서는 실제·가상 축 쌍에 지령하고 피드백을 확인한다.
- DT의 Pendant Multi Axis PV는 Orchestrator가 현재 위치와 S/W Limit까지의 거리 및 필요한 감속을 반영해 속도를 제한한다. 처리 순서는 스틱 입력 → 속도 벡터 → 거리 기반 제한 → Motion Server 지령이다.
- Sync의 Pendant Multi Axis PV는 실제축의 현재 위치·속도, S/W Limit, 프로파일 감속값으로 거리 기반 제한을 계산한다. 실제·가상 축 쌍에 같은 목표 속도를 보내며 각 장치의 기존 한계 보호를 적용한다. 실제축의 한계 또는 감속값을 확인할 수 없거나 장치가 지령을 거절하면 실행 실패로 처리한다.
- 거리 기반 제한의 계산식·감속·지연·여유 거리·갱신 주기는 구현 및 시험에서 확정한다.

현재 가상 시험의 PV 기본 최대 요청 속도는 축당 10 mm/s다. 거리 제한 검증에는 반응 시간 여유 0.25초와 위치 여유 0.25 mm를 사용했다. 현재 구현의 Jog/PV 입력 유지 한도는 500 ms다. [수동 제어 모듈 사양](../design/orchestrator/modules/manual-controller.md) · [수동 3축 검증](../validation/2026-11-27-virtual-xyz-manual.md)

## 7. Teaching 및 Recipe

### 7.1 Recipe 데이터

Recipe는 한 건당 JSON 파일 하나로 저장하며 저장 개수에 별도 상한을 두지 않는다. Auto Control에서 한 번에 선택할 수 있는 Recipe는 1~4개다. 각 포인트는 X·Y·Z축별 PP 속도 기본값을 사용하며, 해당 포인트에서 별도로 지정한 축의 속도만 변경한다. 가속도와 감속도는 각 드라이브의 기존 설정을 사용한다. Recipe에는 가감속 필드를 두지 않는다.

| 데이터 | 형식·의미 |
|---|---|
| 기본 정보 | Recipe 이름과 설명 |
| 대상 Loader | Loader1·Loader2 중 하나를 논리 이름으로 지정 |
| 장치 참조 | X·Y·Z 등 논리 장치 이름 |
| 경유점 | P1~P10에 최대 10개 저장 |
| 사용 포인트 수 N | 사용자가 Recipe별로 1~10 지정. Auto는 P1부터 PN까지 실행 |
| 좌표 | 각 점의 X·Y·Z 목표 위치 |
| PP 속도 | 축별 기본값 및 경유점별 변경값 |
| Dwell | 해당 점의 모든 대상 축 도달·정지 후 대기 시간 |

### 7.2 편집·티칭·저장 요구사항

티칭 위치까지 이동은 Manual Controller가 실행한다. System Controller가 티칭 요청의 상태와 정지를 확인하면 Recipe Manager가 Device Manager의 읽기 전용 Snapshot에서 위치를 등록하고 저장본을 Auto Controller에 제공한다.

| ID | 요구사항 |
|---|---|
| RCP-01 | Recipe는 Orchestrator가 관리하며 편집·불러오기·저장은 Ready에서 허용한다. |
| RCP-02 | 현재 위치 등록은 Manual·Ready·정지 확인 후 수행한다. 한 점에 X·Y·Z를 함께 기록한다. |
| RCP-03 | 티칭 기준은 DT의 가상 현재 위치, Sync의 실제 현재 위치로 한다. 요청은 HMI·Pendant 모두 허용한다. |
| RCP-04 | P1~P10에 대기·작업·상승·복귀 등 고정 공정 역할을 부여하지 않는다. 첫 점과 마지막 사용 점의 좌표에는 각각 독립적인 값을 지정할 수 있다. |
| RCP-05 | Auto는 선택한 각 Recipe의 마지막 저장본을 사용한다. 미저장 편집값을 실행 데이터에 자동 반영하지 않고 변경·저장 필요 상태를 표시한다. |
| RCP-06 | 입력 오류와 S/W Limit 초과를 표시한다. Recipe의 직접 좌표 편집과 수동 이동 조작을 구분한다. |
| RCP-07 | 사용 포인트 수는 Ready에서 HMI로 편집하고 Recipe에 저장한다. 수를 줄여도 뒤쪽에 등록한 포인트는 보존한다. Auto Start 전에 사용 구간의 모든 포인트가 등록되어 있고 유효한지 확인한다. |
| RCP-08 | HMI 또는 조작권을 가진 다축 PV Pendant에서 Recipe 티칭을 시작한다. HMI의 Jog 또는 **목표로 이동**(PP 절대위치 이동), Pendant의 다축 PV로 티칭 위치까지 이동한다. 이동 완료만으로 포인트를 변경하지 않는다. Recipe와 Manual Control 간 화면 전환 시 편집 내용과 대상 포인트를 유지한다. |
| RCP-09 | 조작권을 가진 HMI의 **현재 위치 등록** 또는 다축 PV Pendant의 짧은 △ 입력으로 선택한 점에 X·Y·Z 피드백 좌표를 등록한다. PP 목표값을 복사하지 않는다. 위치 등록 또는 HMI의 티칭 종료만으로 자동 저장하지 않는다. |
| RCP-10 | HMI 또는 Pendant로 티칭을 시작하면 Manual Control의 Teaching 그룹을 표시한다. HMI의 티칭 종료는 편집 내용을 유지한 채 Recipe 화면으로 돌아간다. Pendant의 저장 성공 시 티칭을 종료하고 다축 PV를 유지한다. |
| RCP-11 | 티칭 중 조작권을 가진 Pendant 또는 티칭 종료 후 HMI에서 편집 중인 Recipe 전체를 저장할 수 있다. 동일한 저장 검증을 적용하고 실패 시 기존 저장본과 편집 내용을 유지한다. |

### 7.3 경유점 실행

1. 저장된 사용 포인트 수 N에 따라 P1부터 PN까지 순서대로 실행한다.
2. 지정 Loader의 Load 완료 후 P1부터 PN까지 각 점의 X·Y·Z축별 목표 위치와 PP 속도를 적용해 독립 PP 위치결정 지령을 함께 전달한다. Recipe 실행 중 드라이브의 가감속 설정은 변경하지 않는다.
3. DT는 대상 가상 축 전부, Sync는 대상 실제·가상 축 전부의 목표 도달·정지를 확인한다.
4. 완료 확인 후 해당 점의 Dwell을 시작하고 종료 후 다음 점으로 진행한다.
5. 마지막 사용 포인트의 이동·대기가 끝나면 상위 Sequence에 완료 결과를 반환한다. Loader 단계나 다음 Recipe 또는 반복이 남아 있으면 Running을 유지한다.

먼저 도착한 축은 나머지 대상 축의 완료를 기다린다. Auto PP 지령을 받은 축은 새 피드백에서 위치 오차 ±0.020 mm 이내, B8=0, B10=1과 Motion Server의 `motion_idle=true`를 모두 확인한다. Sync에서는 실제·가상 양쪽에 적용한다. 이동·대기 중 이상이나 제한 시간 초과는 기존 Fault 처리로 연결한다.

## 8. Auto Control 및 공정 Sequence

### 8.1 Auto 실행 제어

| 항목 | 사양 |
|---|---|
| Start 요청 | 조작권을 가진 HMI 또는 Pendant. Auto 전환이나 설정 변경만으로 시작하지 않는다. |
| 실행 목록 | 조작권을 가진 HMI 또는 Pendant에서 저장 Recipe 1~4개를 순서대로 선택한다. 미선택 행은 건너뛰며 전부 비어 있으면 시작하지 않는다. 각 Recipe에 지정한 Loader를 사용하며 같은 Loader도 연속 선택할 수 있다. |
| Start 조건 | Auto·Ready, 선택한 모든 Recipe의 유효한 저장본, Motion Server 제어권·통신·대상 장치 준비 및 필요한 Homing 조건. 사전 Servo On은 요구하지 않음 |
| 초기 위치 불일치 | 거부 사유로 사용하지 않고 Cycle Preparation에서 복귀 이동 |
| 실행 중 Start | 중복 요청 거부, 기존 실행 유지 |
| Stop | 현재 실행·다음 사이클 예약 취소, 정지 확인 후 Servo Off 및 피드백 확인 |
| Fault·초기화 후 | 이전 단계·Repeat 자동 재개 없음. 새 Start 필요 |
| Repeat 설정 | 조작권을 가진 HMI 또는 Pendant에서 Auto·Ready일 때만 변경하는 ON/OFF 토글. OFF는 목록 한 번, ON은 목록 무한 반복 |
| Cycle 집계 | Recipe 한 건이 정상 완료되면 전체와 해당 실행 순서의 완료 횟수를 각각 1씩 올린다. Stop 접수 이후 도착한 기존 사이클의 완료 보고는 집계하거나 다음 사이클 시작에 사용하지 않음. 새 Start 시 0으로 초기화 |

HMI와 Pendant 모두 Auto Start를 접수하면 L2와 무관하게 현재 운전 대상 축 중 꺼진 축에 Servo On을 요청한다. DT는 가상 X·Y·Z, Sync는 실제·가상 X·Y·Z 전체의 Servo On을 유효한 피드백으로 확인한 뒤에만 준비 이동을 시작한다. 모드 전환만으로 Servo On을 요청하지 않는다. 확인 실패 시 이동하지 않고 준비 실패로 처리한다.

| 구간 | Servo 처리 |
|---|---|
| 다음 Recipe로 전환 또는 Repeat ON 반복 | Servo On 유지. 목록의 처음으로 돌아가도 Off/On을 반복하지 않는다. |
| 공통 Stop | 진행 중인 실행과 반복을 취소하고 복귀 이동 없이 전체 운전 대상을 정지시킨다. 정지 확인 후 대상 축 전체에 Servo Off를 요청한다. |
| Repeat OFF 목록 정상 완료 | 마지막 Dwell 후 전체 초기 복귀를 수행한다. 세 축의 초기 위치 도달·정지와 두 Loader의 Unload 완료를 확인한 뒤 대상 축 전체에 Servo Off를 요청한다. |

두 종료 경로 모두 대상 축 전체의 Servo Off를 피드백으로 확인하고 운전 차단 Fault가 없을 때 Ready로 전환한다. 정지 또는 Servo Off 확인에 실패하면 Fault로 처리한다.

### 8.2 Cycle Preparation

| 순서 | 처리 | 진행 조건 |
|---|---|---|
| 1 | 시작 조건과 대상 축 전체의 Servo On 피드백 확인 | 기본 실행 조건 충족 및 Servo On 확인 |
| 2 | 새 Auto Start 시 전체 초기 복귀, Recipe 전환 시 직전 사이클의 Z축 복귀와 Unload 결과 확인 | 아래 복귀 시점별 조건 적용 |
| 3 | 해당 축의 도달·정지와 Loader 끝단 확인 | 모든 대상 준비 완료 |
| 4 | 한 사이클 Sequence 호출 | Start Check 통과 |

HMI의 **Device Setup → Auto Setup**에서 X·Y·Z축별 초기 위치(mm)와 복귀 PP 속도(mm/s)를 조회·변경·저장한다. 초기 위치는 HMI에서만 좌표 직접 입력 또는 현재 위치 등록(Teaching)으로 설정한다. 이 값들은 모든 Recipe에 공통으로 적용한다. 복귀 가속도와 감속도는 각 드라이브의 기존 설정을 사용한다.

X·Y·Z축의 장비 공통 초기 위치는 Recipe 티칭 포인트와 별도로 지정한다. 최초 시작과 최종 종료의 전체 초기 복귀에서 **Z축 클리어**는 Z축의 초기 위치 도달·정지를 유효한 피드백으로 확인한 상태다. Recipe 전환과 Repeat 반복 중에는 Z축 초기 위치를 요구하지 않는다. DT에서는 가상 Z축, Sync에서는 실제·가상 Z축 모두를 확인한다.

| 복귀 시점 | 갠트리 | Loader |
|---|---|---|
| 새 Auto Start | X·Y·Z축이 각 초기 위치로 동시에 복귀 | Z축 클리어 즉시 Loader1·Loader2 동시 Unload |
| 다음 Recipe로 전환 또는 Repeat로 목록 처음에 복귀 | 마지막 포인트에 정지한 채 다음 Load 완료 후 P1 X·Y·Z 동시 이동 | 마지막 Dwell 종료 후 즉시 Unload하고 Recipe 간 대기가 끝나면 다음 Loader를 Load |
| Repeat OFF로 마지막 Recipe 정상 종료 | 마지막 포인트의 Dwell이 끝나면 X·Y·Z축이 각 초기 위치로 동시에 복귀 | Z축 클리어 즉시 Loader1·Loader2 동시 Unload |

전체 초기 복귀 중 X·Y가 이동 중이어도 Z축이 클리어되면 즉시 Unload를 시작한다. 두 Loader는 서로의 복귀 완료를 기다리지 않는다. 이미 초기 위치에 있는 축과 Unload 끝단이 확인된 Loader에는 불필요한 복귀 지령을 보내지 않는다.

첫 Recipe는 전체 초기 복귀 후 대기 없이 지정 Loader를 Load한다. 다음 Recipe가 있거나 Repeat로 목록을 반복하면 마지막 Dwell 직후 축 이동 지령 없이 그 위치에서 현재 Loader를 Unload한다. 현재 Recipe의 지정 Loader가 Unload 끝단에 정지하면 완료를 집계하고 Auto Setup의 **Recipe 간 대기시간**만큼 Running과 Servo On을 유지한다. 대기 후 축 정지와 다음 Recipe의 지정 Loader 끝단·정지를 확인하고 해당 Loader를 Load한다.

대기시간은 장비 공통 설정으로 기본 1.0초, 범위 0.0~10.0초, 단위 0.1초다. 0.0초는 Unload 확인 직후 다음 Recipe를 시작한다. 목록 내 전환은 Repeat 설정과 무관하며 같은 Recipe 반복과 목록 순환에도 적용한다. 마지막 정상 종료에는 적용하지 않는다. 대기 중 Stop 또는 Fault가 발생하면 다음 이동과 Load를 취소한다.

두 Loader의 동시 Load를 허용하며, 선택한 Loader의 Load 끝단과 정지가 확인될 때까지 축을 정지 상태로 유지한다. Sync에서는 실제·가상 양쪽을 확인한다. 그 뒤 P1부터 PN까지 각 점의 X·Y·Z 중 이동이 필요한 축을 한 번의 `move_abs`로 지령하고 전 축 도달·정지 확인 후 Dwell을 시작한다. 축별 속도와 이동 거리에 따라 도착 시각은 다를 수 있다. Load 중 Stop 또는 실패 시 P1 지령을 보내지 않는다. Repeat OFF의 마지막 복귀에는 다음 P1 이동이 없다.

전체 초기 복귀는 세 축의 초기 위치 도달·정지와 두 Loader의 Unload 끝단이 모두 확인되면 완료된다. 최초 PCB Loading과 최종 정상 종료는 각각 이 확인을 거친다.

준비 이동 중에도 Running을 유지하며 실패·timeout 시 Fault로 전환한다. Cycle Preparation을 시스템 Init으로 취급하지 않는다.

### 8.3 한 사이클 Sequence

Auto Controller는 전체 운전을 관리하고, 하위 Sequencer가 개별 사이클을 실행한다. 각 사이클은 Recipe Manager가 제공한 저장본 한 건과 그 안에 지정된 Loader를 사용한다.

Loader1과 Loader2가 동시에 Load 상태일 수 있다. Recipe는 지정한 Loader 한 대만 제어하며 다른 Loader의 Unload를 요구하지 않는다. 지정 Loader가 이미 Load 끝단에 정지해 있으면 Load 지령을 생략한다. 각 Loader의 피드백 유효성, 양단 센서 또는 양방향 밸브 동시 ON 오류는 개별적으로 확인한다.

| 단계 | 실행 | 다음 단계 조건 |
|---|---|---|
| Start Check | Cycle Preparation 완료, 장치 준비·Loader 피드백 확인 | 시작 조건 충족 |
| PCB Loading | 축 정지 상태에서 지정 Loader를 Load | 지정 Loader의 Load 끝단 및 정지 확인 |
| Gantry Path Execution | P1~PN 각 점에서 X·Y·Z 동시 PP 후 Dwell | 각 점의 모든 대상 완료 및 Dwell 종료 |
| PCB Unloading | 마지막 Dwell 후 위 복귀 시점에 맞춰 축 복귀 및 Unload 수행 | Unload 끝단 확인 및 해당 복귀 완료 |
| Cycle Complete | Done 결과 반환 | 상위 Auto Control로 반환 |

Loader 완료는 DT의 가상 센서, Sync의 실제·가상 센서 모두로 판정한다. Sequence는 Done / Aborted / Fault 결과를 반환하며 자체 무한 반복을 포함하지 않는다.

### 8.4 반복 및 재실행

| 결과·설정 | Auto Control 처리 |
|---|---|
| Done · 다음 Recipe 있음 | Repeat 설정과 관계없이 Running 유지, Recipe 간 대기 후 다음 Recipe의 Cycle Preparation 시작 |
| 마지막 Recipe Done + Repeat OFF | 전체 초기 복귀 완료 및 Servo Off 확인 후 Ready |
| 마지막 Recipe Done + Repeat ON | Running과 누적 횟수 유지, Recipe 간 대기 후 첫 번째 Recipe의 Cycle Preparation 시작 |
| Aborted / Stop | 반복 예약 취소. 정상 정지 후 Servo Off 확인, Fault가 없으면 Ready |
| Fault | 반복 예약 취소. 복구 후 자동 재개 없음 |

다음 사이클은 Done 결과로만 시작한다. Ready 진입만으로 재시작하지 않는다. 새 Start를 접수하면 실행 조건을 다시 확인하고 목록 첫 번째 Recipe의 Cycle Preparation부터 시작한다. 중단 지점에서 재개하지 않는다.

## 9. Parameter Pairing 및 State Alignment

System Controller가 실행 요청을 심사하고, Device Manager가 접수된 Parameter Sync, PDO 조회·비교, State Alignment를 실행한다.

### 9.1 공통 요청 조건

| 항목 | 사양 |
|---|---|
| 요청 경로 | Parameter Sync와 State Alignment는 HMI·Pendant, PDO 확인과 Parameter Save는 HMI에서 요청 |
| 상태 | Ready에서 명시적으로 요청 |
| 제어권 | Orchestrator가 Motion Server 제어권 보유 |
| Target Mode | DT·Sync 모두 허용 |
| 자동 실행 | 모드 전환만으로 실행하지 않음 |

### 9.2 Parameter Pairing

| 구분 | 사양 |
|---|---|
| 대상 | Pairing된 실제·가상 장치 |
| 방향 | 실제 → 가상 / 가상 → 실제 |
| 조건 | 대상 장치 정지 |
| Parameter Sync | 정방향·역방향 최고속도, PP 가속도·감속도, S/W Limit 하한·상한, Jog Low·High 속도. 축의 현재 PP/PV 모드와 관계없이 같은 8개 항목을 비교·적용한다. |
| 적용 전 | 원본 값과 대상 현재 값을 나란히 조회·표시 |
| 적용 후 | 대상 장치 읽기 결과를 비교하고 성공·실패 및 원인 표시 |
| 일반 파라미터 영구 저장 | Pairing은 적용과 읽기 검증까지 완료한다. 재시작 후에도 유지할 값은 HMI의 Parameter Save로 대상 축에 별도 저장하고 결과를 표시한다. 기존 API는 `system/axis/param_save`다. |

PP 지령 속도는 개별 이동 지령에서 지정한다. M1 운전 구성의 실제·가상 X·Y·Z에서 Parameter Sync 8개 항목 모두의 읽기·쓰기와 적용 후 읽기 검증을 지원해야 한다. 쓰기 전에 선택 축의 원본·대상 값 및 대상의 적용·검증 가능 여부를 확인한다. 한 항목이라도 확인되지 않으면 해당 축의 적용 요청 전체를 차단하고, HMI에 조회 가능한 값과 차단된 축·항목·사유를 표시한다.

#### PDO 확인

HMI Device Setup에서 X·Y·Z 중 하나를 선택한다. Device Manager는 정지 상태인 실제·가상 축에서 RxPDO·TxPDO Assignment와 Mapping을 읽는다. HMI는 두 장치의 Mapping 항목·순서·비트 길이와 전체 크기, RxPDO·TxPDO별 일치 여부 또는 읽기 실패 사유를 표시한다.

### 9.3 State Alignment 처리 절차

| 순서 | 처리 | 완료 조건 |
|---|---|---|
| 1 | 실제 기준 장치 정지 확인, 축 현재 위치·Loader 센서 조회 | 정렬 기준 상태 확인 |
| 2 | 실제 Loader 양단 센서 OFF이면 실제 Loader 초기 복귀 | 초기 끝단 센서 확인 |
| 3 | 이동할 가상 축 Servo On 수행 | Enable 결과 확인 |
| 4 | 가상 축의 PP 전환 후 새 피드백으로 PP·Servo On·정지·`motion_idle=true`를 확인한 뒤 실제 위치를 목표로 `move_abs` 요청. 실제 Loader 상태에 맞춰 가상 I/O 지령 | 대상 도달·정지·motion_idle·센서 일치 확인 |
| 5 | HMI와 Pendant 모두 Servo On인 가상축에 Servo Off 요청 | 가상축 전체의 Servo Off·정지 확인 후 정렬 결과 표시 |

정렬 시작 시 실제 Loader는 일반 정지 기준을 적용한다. 두 DO가 모두 OFF이거나 DO 하나만 ON이고 같은 방향의 DI만 ON이면 정렬을 시작할 수 있다.

가상 축 Servo On은 사전 사용자 조건이 아니라 정렬 기능의 수행 단계이다. 이동 중에는 Running으로 관리한다. 실제 Loader 초기 복귀는 명시적 State Alignment의 예외 동작으로 DT에서도 허용하며 Sync 전환을 요구하지 않는다. 일반 DT 운전에서는 실제 장치 동작 차단을 유지한다. 이 초기 복귀 도중 공통 Stop을 접수하면 실제 Loader도 정지 요청·피드백 확인 대상에 포함하고 State Alignment를 실패로 종료한다.

일반 지령 경로인 Orchestrator → Motion Server → EtherCAT → 가상 장치를 사용한다. 실제 Loader 초기 복귀 예외 외에는 정렬 이동을 가상 장치에만 보낸다. 모델 상태·가상 원점 덮어쓰기나 별도 Soft ESC 관리 API는 사용하지 않는다. 위치 허용오차·세부 시간 값은 구현 시 확정한다.

## 10. Motion Server 인터페이스 및 시간 관리

Orchestrator 내부 명령과 Recipe는 논리 장치 이름을 사용한다. Device Manager가 실제·가상 장치 매핑을 관리하고, DT에서는 가상 장치로, Sync에서는 매핑된 실제·가상 장치 양쪽으로 운전 지령을 라우팅한다. 일반 운전 지령 전송 전에 Device Manager가 현재 모드와 해당 요청에 필요한 매핑을 모두 확인한다. 하나라도 누락되거나 유효하지 않으면 System Controller가 요청 전체를 거절하며 어느 대상에도 운전 지령을 보내지 않는다.

M1은 시험 구성별 Device Manager 설정 파일 하나에 각 논리 장치의 실제·가상 대상 주소와 페어링을 함께 정의한다. 축은 Motion Server Axis Index, Loader1·Loader2는 각각 I/O ID·슬롯·채널을 사용한다. 가상 전용 구성에서는 실제 대상을 생략할 수 있다. 수동 이동은 선택한 실린더를 대상으로 하고, 공통 Stop은 현재 모드에 속한 두 실린더 모두에 적용한다.

전송한 Sync 운전 지령이 Motion Server에서 전체 거절되거나 일부 대상에만 접수되면 System Controller는 현재 실행을 중단하고 Sync 운전 대상 전체에 공통 Stop을 요청한 뒤 Fault로 전환한다. 확인된 거절 대상과 원인을 기록한다. 기존 Stop 판정 기준을 적용하고, 제한 시간까지 정지를 확인하지 못한 대상은 정지 미확인으로 표시한다.

Sync 지령의 응답 제한 시간이 지나 실행 여부를 확인할 수 없으면 원래 지령을 재전송하지 않는다. System Controller는 현재 실행을 중단하고 Sync 운전 대상 전체에 공통 Stop을 요청한 뒤 지령 접수 여부 미확인을 원인으로 Fault 전이한다. 각 대상의 정지는 유효한 피드백으로 따로 확인한다.

운전 중 Motion Server가 `process_data_valid = false`를 보고하거나 운전 대상의 필수 피드백을 읽을 수 없으면 System Controller는 현재 실행을 중단하고 Fault로 전환한다. TCP가 연결되어 있으면 현재 모드의 운전 대상 전체에 공통 Stop을 요청한다. 이후 유효한 피드백으로 정지를 확인하며 제한 시간 내 확인되지 않은 대상은 정지 미확인으로 표시한다.

### 10.1 기존 API 사용 범위

| 기능 | Orchestrator 요청 | 확인 데이터 |
|---|---|---|
| Servo | 장치 ID별 Enable / Disable | 실제 구동 상태 |
| Jog / PV | 단축 Jog, 다축 속도 지령 | 위치·속도·운전 상태 |
| PP | 목표 위치 및 PP 이동 조건 | 목표 도달·정지 상태 |
| Homing | 대상 축 Homing | 진행·완료·실패 |
| Stop | 대상 장치 정지 | 실제 정지 여부 |
| I/O | 출력 쓰기·입력 조회 | 출력·센서 상태 |
| 파라미터 | SDO 읽기·쓰기 | 읽기 결과·오류 |
| 초기화·진단 | 기존 초기화·상태 API | 통신·장치 준비·진단 |

Motion Server Interface의 `request_id`는 같은 TCP 연결에서 요청을 success/fail 응답과 연결한다. 비동기 동작의 success는 서버의 요청 수락을 뜻한다. Manual/Auto Controller는 후속 축·I/O 피드백으로 실제 동작 완료를 판단한다. HMI HTTP 응답과 내부 실행 보고는 각각 §12.1 및 §5.3을 따른다.

공통 Stop의 축 정지는 `system/axes/stop`, 전체 Servo Off는 `system/axes/disable`을 사용한다. 계획 재시작은 `system/server/restart`로 요청하고 새 연결에서 `system/server/status`와 `system/bus/status`로 상태를 확인한다. PDO 확인은 `system/axis/param_read`를 사용한다. [Motion Server Interface 사양](../design/orchestrator/modules/motion-server-interface.md)

### 10.2 통신·Feedback

| 항목 | 사양 |
|---|---|
| 프로토콜 | 기존 Motion Server TCP API |
| 일반 명령 | 새 명령·변경이 필요할 때 전송 |
| Feedback | Motion Server 설정 주기 사용. HMI WebSocket 및 Omniverse UDP 송신 주기와 별개 |
| 생존 감시 | 기존 서버 Heartbeat / ACK만 사용 |
| 서버 Heartbeat | 현재 서버 설정 유지. 기존 기본값은 challenge 주기 50 ms, 서버의 ACK 대기 200 ms |
| Orchestrator 수신 대기 | challenge 수신 제한 기본 500 ms, 설정 가능. challenge 수신 즉시 ACK. 소켓 종료 감지 시 즉시 연결 종료 처리 |
| 추가 감시 | Feedback 주기 × 5 또는 500ms의 별도 watchdog을 추가하지 않음 |

### 10.3 연결 종료·재연결

| 상황 | 처리 |
|---|---|
| 비계획 소켓·Heartbeat 연결 종료 | Orchestrator 통신 Fault, 신규 동작 차단, 실행·반복·대기 명령 취소 |
| Diagnostics의 계획된 재시작 | Init에서 새 연결을 기다리고 서버 초기화·버스·장치 준비를 검증한다. 검증 성공 시 Ready, 재연결 시간 초과 또는 확인 실패 시 Fault. §12.4 참조 |
| 제어권 소유 연결 종료 | 기존 서버가 전체 구성 축 지령 정리·Disable/Quick Stop 후 제어권 해제 |
| 비소유 연결 종료 | 해당 종료만으로 축 동작 변경 없음 |
| 재연결 | 상태·진단 및 Heartbeat 통신 재개. 마지막으로 적용이 확인된 Target Mode(DT/Sync)를 유지하고 해당 모드의 운전 대상 상태를 확인. HMI에서 새 제어권 요청 필요 |
| 운전 재개 | 복구·준비 확인 후 새 명령. 자동 Enable·지령 재실행 없음 |

서버의 기존 연결 종료 처리에 I/O 출력 자동 초기화는 포함되지 않는다. 본 사양서에서 이를 새 서버 기능으로 추가하지 않는다.

### 10.4 작업별 timeout

| 감시 대상 | Timeout 결과 |
|---|---|
| 명령 성공·실패 응답 | 일반 지령의 응답 대기 기본값은 2초이며 `DT_MOTION_COMMAND_TIMEOUT`으로 설정한다. 만료 시 결과 불명으로 처리한다. 동작을 재전송하지 않고 Sync에선 공통 Stop·Fault 절차를 적용한다. |
| PP 목표 도달·정지 | Stop 요청 후 Fault |
| Homing 완료 | Stop 요청 후 Fault |
| Loader 끝단 도달 | Sequence 중단 후 Fault |
| 초기화·Parameter Pairing 완료 | 작업 실패 표시, Ready 진입 차단 |
| Stop 후 정지 확인 | Fault 및 정지 미확인 표시. 사용자 초기화는 제한 대기 후 Init 진행 예외 적용 |

Jog·PV에는 이동 완료 timeout을 두지 않는다. 명령 응답과 동작 완료 감시는 연결 생존 감시와 구분한다. 작업별 값은 Orchestrator 설정으로 관리하며 초기화와 같이 오래 걸리는 작업은 별도 응답 대기시간을 사용한다.

## 11. Digital Twin UDP/JSON 인터페이스

M1에서는 수동 운전 중 가상 축·Loader Follow를 통합 검증한다. M2에서는 Auto에서 Follow를 회귀 검증하고 충돌 검출·해소를 새로 통합한다.

### 11.1 연결 계약

DT Demo와 Omniverse는 UDP로 JSON 평문을 교환한다. M1에서는 DT Demo에 상태 송신 목적지인 Omniverse의 IP·포트를 설정하고, Omniverse에 상태 수신용 로컬 포트를 설정한다. M2에서는 DT Demo에 충돌 수신용 로컬 포트를 설정하고, Omniverse에 충돌 송신 목적지인 DT Demo의 IP·포트를 설정한다. Omniverse 내부에서 ROS 2를 사용하는 구성에서는 UDP/JSON과 내부 ROS 2 메시지의 변환을 Omniverse 측에서 담당한다.

| 단계 | 방향 | 데이터 |
|---|---|---|
| M1 | DT Demo → Omniverse | Soft ESC의 가상 축 위치와 Loader I/O 상태 |
| M2 | Omniverse → DT Demo | 충돌 검출·해소 결과. JSON 형식은 M2에서 정의 |
| M3 | DT Demo → Omniverse | 실제 장비의 Fault 발생·해제 상태. JSON 형식은 M3에서 정의 |

가상 축과 Loader 상태는 같은 Omniverse 수신 포트로 각각 별도의 UDP 패킷을 보낸다. 두 JSON은 `op`에 `publish`를 지정하고 `topic`과 `type`으로 상태를 구분한다. `msg`에 상태를 담는다. 두 패킷의 `msg.header`는 ROS 2 Header 구조를 따르며, `stamp`는 `sec`와 `nanosec`로 구성한다. M1에서는 `frame_id`를 빈 문자열로 둔다. DT Demo의 `DT_OMNIVERSE_HOST`와 `DT_OMNIVERSE_PORT`에 목적지를 설정한다. [Omniverse Interface 사양](../design/orchestrator/modules/omniverse-interface.md)

### 11.2 축 상태

축 패킷의 `topic`은 `/dt/virtual/joint_states`, `type`은 `sensor_msgs/msg/JointState`다. `name`의 `x`, `y`, `z`는 Device Manager의 논리 축 `X`, `Y`, `Z`에 각각 대응하고 `position`에는 같은 순서로 m 단위 위치를 담는다. M1에서 `velocity`와 `effort`는 빈 배열로 둔다. Omniverse는 모델에 이미 정의된 홈을 기준으로 USD 관절·Prim 경로와 축 방향을 맞춘다. 현재 Motion Server 피드백에는 취득 시각 필드가 없어 Orchestrator 수신 시각을 쓴다.

```json
{
  "op": "publish",
  "topic": "/dt/virtual/joint_states",
  "type": "sensor_msgs/msg/JointState",
  "msg": {
    "header": {
      "stamp": { "sec": 1796000400, "nanosec": 123000000 },
      "frame_id": ""
    },
    "name": ["x", "y", "z"],
    "position": [0.15, 0.08, 0.02],
    "velocity": [],
    "effort": []
  }
}
```

### 11.3 Loader I/O 상태

Loader 패킷의 `topic`은 `/dt/virtual/io_states`, `type`은 `loader_state`다. `msg`는 `header`, `name`과 네 개의 불리언 신호 배열을 담는다. `name`에는 `Loader1`, `Loader2`를 사용하고 `unload_sensor`, `load_sensor`, `unload_valve`, `load_valve`에는 같은 순서로 각 장치의 상태를 담는다. 모든 신호 배열의 길이는 `name`과 같아야 한다. Device Manager는 논리 신호와 Motion Server I/O 슬롯·채널의 대응을 관리한다. Omniverse는 논리 신호를 USD 표시 대상에 연결한다. 가상 밸브는 DO로, Loader 끝단은 DI로 표시한다. 같은 피드백에서 얻은 축 및 I/O 상태에는 같은 취득 시각을 사용한다. Loader 양단 센서 OFF에서 추정한 중간 위치는 시각화에 사용한다.

```json
{
  "op": "publish",
  "topic": "/dt/virtual/io_states",
  "type": "loader_state",
  "msg": {
    "header": {
      "stamp": { "sec": 1796000400, "nanosec": 123000000 },
      "frame_id": ""
    },
    "name": ["Loader1", "Loader2"],
    "unload_sensor": [true, false],
    "load_sensor": [false, true],
    "unload_valve": [true, false],
    "load_valve": [false, true]
  }
}
```

### 11.4 충돌 상태

M2에서 Omniverse의 충돌 검출·해소를 구현하고, DT Demo로 보내는 JSON의 형식과 전달 방식을 정의한다. 유효한 검출 결과를 받으면 System Controller가 §5.4에 따라 현재 모드의 공통 Stop·Fault를 처리한다. 유효한 해소 상태를 받은 뒤 작업자의 Fault 해제와 준비 상태 확인으로 복구한다. 미수신 또는 무효 결과는 감시 상태로 표시한다.

첫 M2 충돌 검증은 위치를 확인할 수 있는 가상 축과 Loader 끝단을 대상으로 한다.

### 11.5 갱신 및 미수신 처리

DT와 Sync 모두 유효한 가상 상태만 보낸다. 기본 송신 주기는 50 ms이며 `DT_OMNIVERSE_PERIOD_MS`로 설정한다. UDP/JSON 송신은 Motion Server 명령·Heartbeat 처리와 독립적으로 진행한다. Omniverse가 패킷 순서와 유실 시 표시를 처리하며 수신 복구 후 최신 상태부터 추종한다. Omniverse 미연결만으로 DT Demo 운전을 중단하지 않는다. 충돌 감시 미수신 표시와 짧은 충돌 검출의 전달은 M2에서 다룬다.

## 12. HMI 기능 사양

### 12.1 공통 영역

| 영역 | 요구사항 |
|---|---|
| 상태 | Init / Ready / Running / Fault, 현재 Fault 요약, HMI 상태 갱신 여부 |
| 모드 | DT / Sync, Manual / Auto, Control Source 선택·실제 적용 상태 |
| 조작 주체 | Manual·Auto 모두 현재 조작권을 가진 `HMI n` 또는 `Pendant n`을 표시한다. 조작권 미지정 시 `없음`을 표시한다. |
| 연결·제어권 | Motion Server 연결·제어권 상태, 명시적 획득·반납 |
| 공통 버튼 | Stop, 전체 Servo Off, 초기화, Fault 해제. 화면 전환 후에도 하단에 유지 |

공통 상태·모드 선택·화면 탐색과 하단 공통 조작을 고정 프레임에 둔다. 가운데는 운전(Manual/Auto), Recipe, Device Setup, Diagnostics 작업 화면을 표시한다. 화면을 전환해도 승인된 운전 모드가 유지된다. HMI는 Galaxy Tab S8 Ultra(2960×1848) 가로 화면을 기준으로 하고 작은 폭에는 반응형 레이아웃을 적용한다.

웹 서버는 브라우저의 최초 접속 순서에 따라 `HMI 1`, `HMI 2` 등 번호를 부여한다. 서버가 실행 중인 동안 같은 주소와 브라우저 프로필에서 새로고침하거나 재연결하면 기존 번호를 사용한다. 같은 브라우저의 새 연결은 이전 연결을 교체한다. `.env`에서 특정 브라우저에 `HMI 1`을 예약하면 나머지는 `HMI 2`부터 번호를 받는다. 최대 동시 연결 수는 `.env`에서 설정하며 실제 연결만 계산한다. 모든 HMI는 같은 시스템 상태를 조회한다. 공통 프레임 오른쪽 위에는 자신의 HMI 번호를 표시한다. 조작권 버튼에는 연결된 조작 장치와 현재 조작권 보유자를 표시하고 [4.3의 조건](#43-선택요청-및-권한)에 따라 전환한다.

HMI는 명령을 HTTP로 보내고 같은 요청의 응답으로 접수·거절을 확인한다. 거절 시 현재 상태와 이유를 표시한다. 명령별 완료·실패·취소는 Orchestrator 내부에서 처리하고, HMI는 WebSocket으로 받은 현재 상태를 표시한다. HMI 명령 API에는 `request_id`를 사용하지 않는다. 일반 수동 조작과 공통 정지·복구 요청을 구분한다.

HMI는 WebSocket 연결과 재연결 시 첫 상태 메시지로 최신 Snapshot 전체를 즉시 받아 화면을 초기화한다. 1차 데모에서는 이후에도 같은 연결에서 설정된 주기마다 최신 Snapshot 전체를 받아 화면 상태를 갱신한다. 전송 주기는 Orchestrator 설정으로 변경할 수 있으며 기본값은 100 ms(10 Hz)다. 상태 변경에 따른 추가 전송은 하지 않는다. HTTP 응답 전에 연결이 끊기면 접수 여부 미확인으로 표시하며 이전 명령을 자동 재전송하지 않는다.

WebSocket 연결 단절 또는 상태 갱신 중단 시 HMI는 표시 중인 상태가 최신이 아님을 알리고 일반 운전 명령 전송을 막는다. HTTP 요청이 가능하면 공통 Stop과 전체 Servo Off(Disable)는 계속 요청할 수 있으며, Orchestrator는 기존 명령 계약에 따라 접수·거절을 응답한다. 최신 전체 Snapshot을 받은 뒤 HMI는 현재 상태에 따라 일반 운전 조작을 활성화한다.

상태 갱신 중단 기준은 마지막 유효한 Snapshot 수신 후 전송 주기 × 중단 판단 배수다. 배수는 Orchestrator에서 설정할 수 있으며 기본값은 5다. 기본 전송 주기 100 ms에서는 500 ms가 기준이다. WebSocket 단절 감지 시에는 즉시 중단으로 처리한다.

Snapshot에는 시스템 상태와 운전 모드, 연결된 HMI·Pendant와 조작권 보유자, Motion Server 제어권, 실제·가상 축 및 I/O 상태, 현재 Fault와 자동 운전 진행 상태를 포함한다.

### 12.2 화면별 사양

| 화면 | 표시·조작 | 적용 조건·결과 |
|---|---|---|
| Auto Control | 실행 순서별 Recipe 선택(1~4개), 대상 Loader 자동 표시, Start·Repeat 토글, 현재 Recipe·단계·경유점, 전체 및 순서별 완료 횟수, 실행 불가 사유 | Auto·Ready에서 조작권을 가진 HMI 또는 Pendant만 선택·변경 가능. Start는 실행 조건도 확인 |
| Manual Control · M1 | 축 위치·Servo·Homing·Fault, Servo 축별·전체, Jog, PP 축별·선택 축, Homing, Loader별 Unload/Load·센서·출력·정지 확인 | 조작권을 가진 HMI에서 일반 수동 조작을 활성화하고, 모든 HMI에서 상태 표시를 유지한다. Pendant Loader 선택은 L1/R1의 대상에 적용한다. |
| Manual Control · M2 티칭 | Recipe 이름·Loader, 대상 포인트(P1~P10), X·Y·Z 등록값과 현재값, 현재 위치 등록·다음 포인트·티칭 종료 | 티칭 중에만 표시한다. Pendant의 포인트 선택·등록과 저장 결과도 실시간으로 반영한다. |
| Recipe | 새로 만들기·불러오기·저장·다른 이름 저장, 이름·설명·대상 Loader, P1~P10 표, 사용 개수(1~10), 티칭, 축별 PP 속도 기본값과 포인트별 속도 변경값, 미저장 변경·입력 오류 | 좌표·Dwell은 표, 축별 PP 속도는 선택 행 상세. 편집은 Ready, 위치 등록은 Manual·Ready·정지 |
| Device Setup · M1 | X·Y·Z·Loader1·Loader2의 실제·가상 매핑, 피드백 유효 여부, 정지·Fault, Sync 전환 차단 대상과 사유, 양방향 Parameter Sync와 Parameter Save | 현재 적용된 Axis Index와 실린더별 I/O ID·슬롯·채널을 읽기 전용으로 표시한다. 매핑 변경은 시험별 설정 파일에서 관리한다. 파라미터 비교, 적용 후 읽기 확인, 적용 차단 사유와 별도 저장 결과를 표시한다. |
| Device Setup · M2 · Auto Setup | X·Y·Z축별 초기 위치와 복귀 PP 속도 조회·변경·저장. 초기 위치 직접 입력 및 현재 위치 등록(Teaching) | 장비 공통 설정. 복귀 가감속은 각 드라이브의 기존 설정 사용 |
| Device Setup · M2 | PDO 조회·비교, State Alignment, 작업 상태 | 실행 조건과 결과 확인은 9장을 따른다. |
| Diagnostics | 연결·EtherCAT·제어권, 실제·가상 축·I/O 비교, Fault 상세·복구 안내, 이벤트 이력과 Motion Server 재시작 | 조회는 모든 상태에서 가능하다. 재시작은 연결·제어권, 전체 버스 축 정지·Servo Off와 운전 Loader 정지를 확인한 뒤 실행한다. |

M1은 고정 프레임, Manual, Device Setup의 조회·Parameter Sync·Parameter Save, Diagnostics를 제공한다. Auto 운전과 Recipe 작업 화면은 M2에 연결한다. 초기화와 Motion Server 재시작은 별도 작업이다. HMI가 최신 상태를 받는 동안 Motion Server 단절 상태에서 초기화를 요청할 수 있다. 통신 단절·Fault·초기화 시 HMI는 진행 중인 Jog 유지 입력을 해제한다.

### 12.3 상태 표시 기준

- Sync 수동 화면은 실제 위치를 주 표시하고 가상 위치를 함께 표시한다.
- Diagnostics의 위치 차이는 실제 - 가상으로 표시하고 차이만으로 새 Fault를 발생시키지 않는다.
- 통신 단절로 갱신되지 않는 값은 마지막 수신값과 수신 시각으로 표시한다.
- M2에서는 Digital Twin 연결 단절과 충돌 Fault를 분리하여 표시한다.
- 이벤트 이력은 Orchestrator 수집 정보로 관리한다. Fault 발생·해제, 연결·제어권 변경, 초기화·Pairing·Alignment 결과를 포함한다.
- 복구 안내는 다음 조치를 알 수 있도록 표시하고 Fault 해제는 공통 버튼을 사용한다.

#### M2 Pendant 설정바

Manual Control과 Omniverse 탭은 같은 Pendant 설정바를 사용한다. **Pendant 모드**는 항상 표시하고, 선택한 모드에 해당하는 항목만 추가로 표시한다. 사용하지 않는 항목은 이름과 입력란을 함께 숨긴다. 같은 화면 크기에서 모드 전환이나 티칭 활성화로 설정바 높이와 아래 작업 영역의 위치가 바뀌지 않도록 한다.

| Pendant 모드 | 설정바에 추가로 표시할 항목 |
|---|---|
| 단축 Jog | 단축 대상(X·Y·Z), Pendant Loader, 선택 축의 설정 속도(Jog Low/High) |
| 다축 PV | Pendant Loader, 설정 속도(배율과 축당 최대 요청 속도). 티칭 대상 선택 시 Recipe 번호·이름을 표시하고, 티칭 중에는 포인트를 추가 표시한다. |
| State Alignment | 정렬 진행 상태 |
| Parameter Sync | Parameter 대상 축, 복사 방향 |
| Auto | 수동 설정 항목을 숨기고 실행 목록과 Repeat는 Auto Control 화면에 표시한다. |

단축 대상과 Parameter Sync 대상 축은 별도 설정이다. 항목을 숨겨도 선택값은 유지한다.

### 12.4 Diagnostics의 Motion Server 재시작

System Controller는 연결·제어권, 다른 작업의 종료, DT/Sync와 무관한 전체 버스 축의 정지·Servo Off 및 등록된 운전 Loader의 정지를 확인한다. HMI는 재시작 대상과 연결·제어권 해제를 안내하고 사용자 확인을 받는다.

재시작 동안 Init에서 일반 운전을 차단한다. HMI는 재연결 대기, 서버 초기화·버스·유효한 피드백 확인과 결과를 표시한다. 기본 대기 한도는 15초이며 `DT_RESTART_SECONDS`로 설정한다. 검증 성공 시 Ready로 전환하고 Target Mode를 유지한다. 재연결 시간 초과 또는 검증 실패 시 Fault로 전환한다. 운전은 제어권을 다시 획득한 뒤 새 지령으로 시작한다.

## 13. Pendant 기능 및 설정

### 13.1 입력 처리 구조

DualSense는 최대 두 대를 연결하며 장치 ID에 `Pendant 1`, `Pendant 2`를 고정 배정한다. 재연결 후에도 같은 ID에는 같은 번호를 사용한다. HMI에서 한 대를 지정하면 그 Pendant가 조작권을 가진다. 연결된 두 Pendant 모두 ○ 공통 Stop을 요청할 수 있다.

| 구분 | 사양 |
|---|---|
| 물리 입력 정의 | device_profiles.json: SDL 물리 번호를 논리 버튼·축·트리거 이름과 연결 |
| 기능 매핑 | config.json: 논리 입력과 기능 연결, 축 방향·Deadzone·속도 단계 및 LED·햅틱 설정 |
| 검증 | 알 수 없는 입력과 중복 할당을 검증. Trigger 임계값 설정 지원 |
| 실행 경로 | Pendant → Orchestrator → 기존 Motion Server API |
| 금지 경로 | Pendant 자체 제어권 획득·반납, DT/Sync·Control Source 변경 |

특정 DualSense 버튼 배치를 사양에 고정하지 않는다. 기존 Gamepad Control Panel의 분리 구조를 참고하되, 신규 기능은 Orchestrator의 처리와 설정 schema에서 지원해야 한다. 기존 config.json에 항목을 추가하는 것만으로 신규 기능이 구현되었다고 간주하지 않는다.

### 13.2 조작 기능

| 구분 | 기능 |
|---|---|
| 수동 | Trigger Servo On/Off, 선택 축 변경, 단축 Jog, 다축 PV, 속도 단계 변경, 선택 축 Homing, Loader 이동 |
| 공통 | Stop, Fault 해제, 초기화 |
| Recipe 티칭 · M2 | 다축 PV 전용. ×로 Recipe 또는 포인트 선택, △ 1초 이상으로 티칭 시작 또는 저장 후 종료, 티칭 중 △ 짧게 눌러 현재 위치 등록 |
| 모드 전환·설정 실행 | 5개 Pendant 모드 순환, State Alignment 실행, Parameter Sync의 축·방향 선택·비교·적용 |
| 자동 운전 | 조작권을 가진 Pendant에서 저장 Recipe 실행 순서 선택, Repeat 전환, Auto Start 요청 |

일반 수동 동작은 Manual에서 조작권을 가진 Pendant로 수행한다. Pendant의 Auto Start는 해당 Pendant가 조작권을 가진 경우에만 허용한다. 초기화는 모든 상태에서 요청 가능하며 Init 중 중복 실행을 시작하지 않는다. Pairing·Alignment는 9장의 조건을 따른다. Recipe 이름·좌표 직접 편집, PDO 확인 및 장치 ID 설정은 HMI 기능으로 제공한다.

현재 DT Manual 기본 매핑은 L2 Servo Enable, L1 Unload, R1 Load, ○(Circle) 공통 Stop이다. 스틱이 중립이면 L2 입력과 관계없이 L1·R1의 새 버튼 입력 한 번으로 Loader를 조작한다. 두 버튼을 동시에 누르면 Loader 지령을 발행하지 않는다. Pendant 연결이나 소스 전환 후 중립을 지나야 일반 입력을 받는다. Jog/PV 조작 중 연결이 끊기면 정지시키고 복구 후에는 새 입력으로 움직인다.

다축 PV 기본 매핑은 왼쪽 스틱 상하 X, 왼쪽 스틱 좌우 Y, 오른쪽 스틱 상하 Z다. 단축 Jog는 왼쪽 스틱 좌우로 선택한 축을 조작한다. 각 스틱 입력과 방향은 Pendant 설정으로 변경할 수 있다. 단축 Jog에서 D-pad 위·아래를 새로 누를 때마다 X·Y·Z 중 다음·이전 축으로 순환한다. Ready에서 L2를 놓고 모든 조작 스틱이 중립일 때 선택할 수 있다. HMI의 **Pendant 설정 → 단축 대상**과 선택을 공유한다. 새 축을 움직이려면 L2를 새로 누르고 스틱을 움직인다.

다축 PV의 속도 단계는 D-pad 위·아래를 기본으로 사용한다. 스틱 중립에서 새로 누를 때마다 한 단계씩 변경하며 L2를 누른 상태에서도 허용한다. 기본 단계는 5%, 10%, 25%, 50%, 100%이고 시작 배율은 10%다. 버튼 매핑·단계 목록·시작 배율은 Pendant 설정으로 변경할 수 있다. 100% 기준 속도는 `DT_PV_SPEED_MM_S`로 설정하며 기본값은 10 mm/s다. HMI는 선택 배율과 축당 최대 요청 속도를 표시한다.

단축 Jog와 다축 PV의 Loader 선택은 D-pad 왼쪽이 이전 Loader, 오른쪽이 다음 Loader로 구성 순서에 따라 순환한다. Loader1·Loader2 두 대 구성에서는 어느 방향을 눌러도 다른 Loader가 선택된다. Ready 및 조작 스틱 중립일 때 L2 상태와 관계없이 선택할 수 있고, HMI의 **Pendant 설정 → Pendant Loader**와 선택을 공유한다. 선택 후 L1 또는 R1을 새로 눌러 이동을 요청한다.

Pendant가 조작 소스인 Ready 상태에서 L2를 놓고 모든 조작 스틱을 중립에 두면 터치패드 클릭으로 단축 Jog → 다축 PV → State Alignment → Parameter Sync → Auto → 단축 Jog 순으로 전환한다. 단축 Jog에서 △는 선택 축 Homing이며, State Alignment에서 △는 기존 접수 조건에 따라 정렬을 요청한다.

Parameter Sync에서는 D-pad 왼쪽·오른쪽으로 X·Y·Z 중 축을 순환하고 ×로 가상 → 실제와 실제 → 가상 방향을 전환한다. △를 짧게 눌러 비교하고 결과 확인 후 △를 1초 이상 눌러 같은 축·방향의 비교 결과를 적용한다. 축이나 방향을 변경한 뒤에는 새 비교가 필요하다. HMI는 현재 Pendant 모드와 Parameter Sync의 선택 축·방향, 비교 결과 및 적용 상태를 표시한다. Parameter Save와 PDO 비교는 HMI Device Setup에서 별도로 수행한다.

State Alignment와 Parameter Sync 모드에서는 스틱 이동과 L2 Servo On을 차단한다. ○ 공통 Stop과 □ Fault Reset은 다섯 모드에서 공통으로 사용한다. Fault 상태에서 L2를 놓고 스틱을 중립에 둔 뒤 □를 새로 눌러 Fault Reset을 요청한다. [Pendant 모드 사양](../design/orchestrator/modules/pendant-interface.md#pendant-5모드-순환)

Pendant 티칭은 조작권을 가진 장치의 **Manual · 다축 PV**에서만 허용한다. HMI에서 미리 시작할 필요 없이 저장된 Recipe를 선택해 직접 시작할 수 있다. 단축 Jog의 △는 기존 Homing을 유지한다. HMI의 Jog·PP 절대위치 티칭은 그대로 지원한다.

HMI의 다축 PV 설정바는 선택한 Recipe 번호와 이름을 표시하고, 티칭 중에는 대상 포인트도 표시한다. 티칭 대상 선택은 Auto 실행 목록에 영향을 주지 않는다.

| 입력 | 동작 | 성공 시 해당 Pendant의 햅틱 |
|---|---|---|
| 티칭 전 × | 저장된 Recipe 번호를 순환 선택 | 없음 |
| 티칭 전 △ 1초 이상 | 선택한 Recipe 티칭 시작. 현재 위치는 등록하지 않는다. | 중간 세기 300 ms 1회 |
| 티칭 중 × | P1~P10 순환 선택 | 없음 |
| 티칭 중 △ 1초 미만으로 눌렀다 놓기 | 선택한 포인트에 현재 위치 등록 | 약진동 150 ms 1회 |
| 티칭 중 △ 1초 이상 | Recipe 전체 저장 성공 후 티칭 종료, 다축 PV 유지 | 약진동 150 ms씩 2회 |

티칭 시작·등록·저장은 Manual·Ready에서 축 정지를 확인한 뒤 허용한다. 선택한 Recipe가 없으면 시작하지 않는다. △를 누르기 시작한 시점의 티칭 상태에 따라 한 번에 한 동작만 요청한다. 시작 후 계속 누르고 있어도 저장되지 않으며, 길게 누른 뒤 놓아도 위치가 등록되지 않는다. 저장을 거절하거나 저장에 실패하면 티칭과 편집 내용을 유지하고 HMI에 사유를 표시한다. 등록·저장 성공 햅틱은 실제 성공 시에만 출력한다.

#### M2 Auto 조작

조작권을 가진 Pendant는 Ready·L2 해제·스틱 중립에서 터치패드로 시스템 전체의 Manual/Auto 전환을 요청할 수 있다. System Controller가 승인한 모드를 모든 HMI에 반영하고, 거절 시 기존 모드를 유지한다. Running 중에는 전환할 수 없다. Auto 진입만으로 Servo On이나 운전을 시작하지 않는다. 터치패드로 Auto를 벗어나면 Manual의 단축 Jog로, HMI로 Manual에 복귀하면 이전 수동 모드로 돌아간다.

| Auto 기본 입력 | 동작 |
|---|---|
| D-pad 위 / 아래 | 실행 순서 1~4 중 이전 / 다음 행 선택 |
| D-pad 왼쪽 / 오른쪽 | 선택한 행에서 이전 / 다음 저장 Recipe 선택. 미선택도 포함한다. |
| × | Repeat OFF / ON 전환 |
| △ 1초 이상 | Auto Start 한 번 요청. 짧게 누르면 시작하지 않는다. |
| ○ | 조작권과 관계없이 공통 Stop |
| □ | 조작권을 가진 Pendant에서 기존 조건에 따라 Fault Reset 요청 |

선택한 행과 Recipe, 대상 Loader, Repeat를 HMI의 Auto Control에 표시한다. 미선택 행은 건너뛰고 번호 순으로 실행한다. 네 행이 모두 비어 있으면 Start를 거절한다. 실행 목록을 바꿔도 Recipe 파일은 변경하지 않는다.

Auto에서는 Manual의 네 가지 Pendant 모드 입력을 중지한다. L2, 스틱, L1·R1으로 Servo·축·Loader를 조작할 수 없다. Auto Start를 접수하면 L2와 무관하게 Servo On을 요청한다. L2를 놓아도 운전 중에는 Servo On을 유지한다. Stop 후 정지가 확인되거나 Repeat OFF 목록 정상 완료 시 전체 초기 복귀가 확인되면 Servo Off를 요청한다. 모드를 바꾸거나 조작권을 넘겨받기 전부터 누르고 있던 △는 Start로 처리하지 않는다. 설정 및 시작 권한은 MOD-12를 따른다.

### 13.3 LED·햅틱

연결된 두 Pendant의 LED는 Fault를 포함한 같은 시스템 상태를 표시한다. 이동·티칭·Auto·축 Fault 햅틱은 조작권을 가진 Pendant에만 출력한다. 조작권을 가진 Pendant가 없으면 햅틱은 출력하지 않는다. 조작권 보유자는 HMI에 표시한다.

| 표시 상태 | 공통 LED | 조작권 보유 Pendant의 햅틱 |
|---|---|---|
| 축 또는 시스템 Fault | 빨강 `#FF0000` · 500 ms 점멸 | 새 축 Fault 발생 시 강한 진동 2초 1회 |
| Warning | 주황 `#FFB400` · 1초 점멸 | 없음 |
| Homing | 보라 `#A03CFF` · 1초 점멸 | 축 이동 중 약진동 |
| Teaching | 분홍 `#FF0080` · 점등 | 진입 시 중간 세기 300 ms 1회. 이동 중 Manual 햅틱 유지 |
| Auto Ready | 초록 `#00FF00` · 점등 | 전체 운전 정상 완료 시 중간 세기 300 ms씩 2회 |
| Auto Running | 초록 `#00FF00` · 1초 점멸 | Auto Start 접수 시 중간 세기 300 ms 1회 |
| Manual 축 이동 | Festo Blue `#0091DC` · 점등 | 약진동 연속 |
| Motion Server 제어권 보유 · 대기 | 청록 `#00B4B4` · 점등 | 없음 |
| Motion Server 연결 · 제어권 없음 | 파랑 `#0050FF` · 점등 | 없음 |

LED는 표 위쪽 상태를 우선한다. 두 Pendant의 라이트바 색과 점멸 시점을 동기화하고 하단 흰색 표시등은 각 장치 번호를 유지한다. Teaching 중에는 이동해도 분홍색을 유지한다. Auto Running에서는 초기 복귀·축 이동·Loader 동작·Dwell·반복 중에도 초록색 점멸을 유지한다. 상위 경보가 해소되면 현재 상태에 해당하는 색으로 돌아간다. 일반 Manual 대기는 Motion Server 제어권 보유 시 Servo On/Off 모두 청록색이다. 점멸 주기는 점등과 소등을 합한 시간이다.

**Auto에서는 축과 Loader의 연속 이동 햅틱을 끈다.** 새 축 Fault 강진동이 다른 햅틱보다 우선한다. Auto Start 접수와 전체 정상 완료는 실행 한 건당 각각 한 번만 알린다. 정상 완료는 Repeat OFF에서 마지막 Recipe와 전체 초기 복귀를 마치고 Servo Off까지 확인한 시점이다. 단순 Ready 진입, 개별 Recipe 완료, Repeat ON의 목록 전환, Stop·취소·실패에는 완료 진동을 내지 않는다.

Manual과 Teaching의 연속 이동 햅틱은 DT에서 가상 장치, Sync에서 실제·가상 장치의 유효한 이동 피드백을 사용한다. State Alignment 중 축 이동과 실제 기준 Loader 초기 복귀에도 같은 기준을 적용한다. 신호 충돌 없이 Loader의 방향 DO 하나만 ON이고 해당 끝단 DI가 OFF이면 이동 중간 진동을 출력한다. 목표 끝단 도달 또는 두 DO OFF 시 중간 진동을 끝낸다. Manual 이동 중 햅틱 우선순위는 새 축 Fault 강진동 → Loader 이동 중간 진동 → 축 이동 약진동이며, 강진동이 끝나면 최신 피드백에 해당하는 세기로 전환한다. 라이트바는 기존 상태 우선순위를 따른다.

LED 밝기 기본값은 35%다. 저주파·고주파 모터의 기본 세기는 약진동 5%/10%, 중간 진동 30%/40%, 강진동 80%/100%다. 출력 사용 여부, 색상·밝기·점멸과 진동 세기·지속 시간은 Pendant 설정에서 관리한다. LED·햅틱 출력 실패 시 운전과 정지 처리는 계속한다.

## 14. 기능 확인 기준

아래 항목은 구현 결과를 확인하기 위한 기준이며 시험 완료 기록이 아니다. 수치 허용 기준은 15장의 TBD 확정 후 적용한다.

| ID | 확인 대상 | 기대 결과 |
|---|---|---|
| CHK-01 | DT·Sync의 명령 대상 | DT는 가상, Sync는 실제·가상에 전달. 실제 Loader 정렬 예외는 명시 정렬 요청에서만 수행 |
| CHK-02 | Digital Twin 추종 | 모든 모드에서 가상 축·가상 I/O 표시. 연결 중단 중 운전 유지, 재접속 최신 상태 표시 |
| CHK-03 | 제어권 | 연결·재연결 자동 획득 없음. HMI 명시 요청 결과 반영 |
| CHK-04 | 수동 조작 | Source 선택에 따른 일반 지령 허용, Trigger 직접 Enable, 단축 Jog·다축 PV 구분 |
| CHK-05 | 경유점 실행 | 모든 대상 도달·정지 후 Dwell·다음 점. 마지막 사용 포인트 완료 후 상위 운전 결과 확인 |
| CHK-06 | Recipe 저장 | HMI·Pendant 각각 저장 후 다시 읽기, 위치 등록과 저장 분리, 미저장 값 미적용, DT·Sync 티칭 위치 구분, 사용 포인트 수 적용 및 미사용 포인트 보존 |
| CHK-07 | Auto Repeat | 목록 1회·무한 반복, Recipe별 Done 집계, Unload 완료 전 다음 Loading 차단, Stop/Fault/초기화 후 자동 반복 없음 |
| CHK-08 | 초기화 | 모든 상태에서 요청 가능, 제한 시간 후 Init, 정지·준비 미확인 시 Ready 금지 |
| CHK-09 | State Alignment | 가상 Servo On 후 일반 PP·I/O로 정렬. 원점·모델 상태 덮어쓰기 없음 |
| CHK-10 | M1 Parameter Sync | 실제·가상 축의 8개 항목 양방향 비교·적용·읽기 검증과 HMI Parameter Save 확인. 필수 항목 미확인 시 쓰기 전 적용 차단과 사유 표시 |
| CHK-11 | M2 충돌 | 모드별 Stop/Fault 및 사용자 복구. 단순 Digital Twin 단절과 구분 |
| CHK-12 | 표시·햅틱 | 라이트바 동기화·경보 우선순위, 티칭 진입·등록·저장 햅틱, Auto 중 이동 진동 차단 및 Start·전체 정상 완료·새 축 Fault 햅틱 확인 |
| CHK-13 | M1 Device Setup과 Sync 전환 | 실제·가상 매핑, 피드백 유효성, 정지·Fault와 Sync 전환 차단 대상·사유 확인 |
| CHK-14 | M1 HMI·Motion Server 복구 | Galaxy Tab S8 Ultra(2960×1848) 가로 화면 및 소형 세로 화면, 초기화·계획 재시작, 통신 복구 후 Target Mode 유지와 새 제어권·지령 확인 |
| CHK-15 | M1 Omniverse UDP | 기본 50 ms와 설정 가능한 주기, 가상 3축과 두 Loader의 별도 JSON, 중단 후 수신 재개 및 실제 Omniverse의 모델 추종 |

Soft ESC 기반 패키지는 완료했고, 준비된 Motion Server + Soft ESC 환경에서 3축·두 Loader 수동 조작, HMI 및 Motion Server 재연결, Omniverse용 UDP 송신을 검증했다. 에뮬레이터에서 기본 50 ms 설정의 평균 수신 간격 50.11 ms와 두 상태 패킷의 값 변화를 확인했다. 2026-12-08 사용자 수동 인수에서 실제 Omniverse의 USD 모델 추종, 실장비 혼합 DT/Sync 운전·복구, Parameter Save 및 갤탭·Pendant 최종 회귀가 완료됐다. [M1 수동 인수 기록](../validation/2026-12-08-m1-acceptance.md) [통신 단절·복구 검증](../validation/2026-11-30-m1-initialize-motion-reconnect.md) · [Omniverse UDP 검증](../validation/2026-11-30-m1-omniverse-udp.md)

## 15. 구현 시 확정 항목

### 15.1 장비·기구 및 설정 값

| ID | 항목 | 확정할 내용 |
|---|---|---|
| TBD-01 | 장치 BOM | X2 Guide Axis·Z축 전체 형번, 모터 결합 부품, PC/NIC·Switch/AP·전원·케이블·배선·배관·장착 부품, 실제 Loader DO 배선과 사용 점수 |
| TBD-02 | 공정 위치 | X·Y·Z 초기 위치 도달 허용오차, 실제 Loader의 Load/Unload 방향 및 I/O 채널 매핑 |
| TBD-03 | PV 제한 | DT 가상축과 Sync 실제축 기준 거리 제한의 감속·지연·여유 거리·갱신 주기 및 각 장치의 한계 보호 검증 |
| TBD-04 | 완료·timeout | 위치 허용오차, PP 등 동작 완료 시 정지 판정, Loader 끝단 유지 회로·모델 검증 및 PP·Homing·Loader·초기화·명령 응답 시간 및 공통 Stop 기본값의 통합 시험 검증 |
| TBD-06 | Digital Twin | USD·I/O 매핑, Loader 중간 표시, 데모 LAN의 UDP 운용 포트 및 Omniverse 수신 측의 순서 역전·유실 처리 |
| TBD-07 | M2 충돌 전달 | 충돌 JSON 형식, 충돌 대상 이름의 모델 매핑, 짧은 검출의 발행·유지·수신 처리 |
| TBD-08 | 기능 지원 확인 | 실제 Soft ESC 모델·가상 I/O/PDO 지원과 기존 Motion Server API 연계 확인 |

### 15.2 기준 자료

- [합의 기록](../agreements/DT_Demo_Working_Agreements.md), [Overall 및 Orchestrator 모듈 사양](../design/orchestrator/architecture.md), [저장소 구성](../design/orchestrator/repository-strategy.md), [개발 계획](../planning/orchestrator-implementation-plan.md)
- 장치·네트워크 구성은 Word 사양 v2.3의 하드웨어 배치·토폴로지·BOM과 사용자가 공유한 DTDemo_SWArchitecture_rev1.3을 따른다.
- Pendant는 Motion Server의 `control_panel/gamepad_control_panel`에 있는 README, 구성 예제, 장치 프로필 및 입력 처리 구조를 참고한다.
- Digital Twin 전송 계약은 이 문서의 §11을 따른다.

## 16. M3 FMU 및 Time Gear 통합 계획

목표는 2027년 1월 말이다. 기존 CMMT-AS Drive FMU의 파일·FMI 방식·변수·단위 및 대상 OS와 Kit/Isaac Sim·ovFMI 호환성을 확인한 뒤 Omniverse에서 초기화·Step·Reset과 단일 축 연동을 검증한다.

Soft ESC는 기존 Motion Server·EtherCAT의 지령을 Omniverse FMU로 전달하고 모델 위치·속도·도달 피드백을 제어 환경에 반환한다. 단일 축 PP의 완료, Stop·Fault와 재초기화를 첫 통합 범위로 삼는다.

실제 장비에서 Fault가 발생하면 Motion Server 진단·피드백과 Device Manager의 실제 장치 매핑을 사용하여 Omniverse의 대응 DT 장치에 표시한다. 해당 장비의 해제가 확인되면 표시를 갱신한다. DT에서 실제 장비 Fault의 출처를 식별할 수 있어야 한다. 표시 대상과 상세 데이터는 M3 연동 설계에서 확정한다. [Omniverse Interface의 실제 장비 Fault 표시](../design/orchestrator/modules/omniverse-interface.md#실제-장비-fault-표시--m3)

Time Gear는 실시간 통신·Heartbeat·Watchdog을 Wall-clock 기준으로 유지하면서 모델 진행 시간의 기준·감속·가속을 검증한다. 시험 배율·Step 범위와 FMU·PhysX 간 실행 책임은 호환성 및 계측 결과로 확정한다. [M3 개발 및 검증 계획](../planning/orchestrator-implementation-plan.md#9-m3--phase-2--ovfmiomniverse-통합-soft-esc-중계-및-time-gear)
