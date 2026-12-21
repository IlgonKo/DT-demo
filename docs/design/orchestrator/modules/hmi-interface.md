# HMI Interface 사양

[Overall 사양](../architecture.md) · 기준일 2026-12-17

## 위치·속도·가감속도 공통 자릿수

| 항목 | 피드백·조회 표시 | 직접 입력 | 입력 단위 |
|---|---|---|---|
| 위치·위치 편차·S/W 상하한 | 소수 3자리 | 소수 2자리 | 0.01 mm |
| 속도·속도 제한 | 소수 2자리 | 소수 1자리 | 0.1 mm/s |
| 가속도·감속도 | 소수 2자리 | 소수 1자리 | 0.1 mm/s² |

Manual Control, Pendant 설정 표시, Device Setup, Diagnostics, Auto Setup, Recipe, Teaching과 Auto Control에 공통으로 적용한다. 직접 입력란은 허용 단위에 맞지 않으면 오류를 표시하고 해당 지령·저장을 차단한다. 유효한 입력은 편집 종료 시 끝자리의 0까지 표시한다. 시간과 속도 배율(%)은 기존 기준을 유지한다.

표시는 반올림하고 음의 0은 0으로 표시한다. 직접 수정하지 않은 티칭·기존 저장값과 장치에서 읽은 값은 원래 정밀도로 유지한다. 입력란에 표시된 값과 원본이 다르면 입력란을 선택할 때 기존 값도 표시한다. Motion Server와 Omniverse 전송, 자동 운전의 도달 판정에는 표시용 반올림을 적용하지 않는다.

## 웹 명령

웹 HMI 입력을 요청한 HMI의 출처와 필요한 인자를 담은 공통 명령으로 변환해 System Controller에 전달한다. 같은 HTTP 요청의 응답은 접수 또는 거절이며, 거절 시 이유를 돌려준다. HMI API에서 `request_id`를 사용하지 않는다. 명령별 실행 결과는 Orchestrator 내부에서 처리하고 화면은 WebSocket 상태를 표시한다.

응답을 받기 전에 연결이 끊기면 접수 여부 미확인으로 표시한다. 재연결 시 첫 WebSocket 상태로 화면을 복구한다. 이전 명령은 자동 재전송하지 않는다.

조작권을 가진 HMI의 Jog/PV 입력이 끊기면 Orchestrator가 해당 동작을 정지시킨다. 다시 조작하려면 HMI에서 조작 장치를 지정하고 새 입력을 보내야 한다. 조회 중인 HMI가 끊기면 연결 상태만 갱신한다.

Auto 운전 중 조작권 보유 HMI 또는 Pendant의 연결이 끊기면 System Controller가 조작권을 해제하고 공통 Stop을 접수한다. 후속 지령과 Repeat를 취소하고 복귀 이동 없이 전체 정지를 확인한 뒤 Servo Off를 요청한다. 정지·Servo Off 확인에 실패하면 Fault로 처리한다. 조작권이 없는 장치의 단절은 운전에 영향을 주지 않는다. 재연결만으로 조작권이나 운전을 복원하지 않으며, HMI에서 조작권을 다시 지정하고 새 Start를 요청해야 한다.

## 다중 HMI 연결

웹 서버가 처음 접속한 브라우저에 접수 순서대로 `HMI 1`, `HMI 2` 번호를 부여한다. 서버가 실행 중인 동안 같은 주소와 브라우저 프로필의 새로고침·재연결에는 기존 번호를 사용한다. 최대 동시 연결 수는 `.env`의 `DT_HMI_MAX_CONNECTIONS`로 설정하며 기본값은 2다. Diagnostics의 **HMI 1 등록용 ID**를 `.env`의 `DT_HMI_PRIMARY_BROWSER_ID`에 넣으면 서버를 재시작해도 해당 주소와 브라우저 프로필에 `HMI 1`을 예약한다. 이 경우 다른 브라우저는 `HMI 2`부터 최초 접속 순서대로 번호를 받는다. 예약한 브라우저는 실제로 연결된 동안에만 동시 연결 수에 포함된다. 모든 HMI는 같은 시스템 상태를 조회한다. 공통 프레임 오른쪽 위에는 내 HMI 번호를 표시하고, 조작권 영역에는 연결된 HMI·Pendant를 버튼으로 표시해 현재 선택을 강조한다. 현재 조작권을 가진 HMI에서만 일반 수동 조작을 활성화한다.

같은 브라우저의 새 연결은 기존 연결을 교체하며 동시 연결 자리는 하나만 사용한다. 교체된 탭에는 안내를 표시하고 자동 재접속을 멈춘다. 새 연결에는 새 명령 세션을 부여하고 조작권은 HMI에서 다시 선택한다.

각 HMI는 자신의 버튼과 연결된 Pendant 버튼으로 조작권 전환을 요청할 수 있다. 다른 HMI의 버튼은 조작권 표시용이다. 서버는 요청한 HMI 세션과 선택한 장치를 확인한다. 화면에는 실제로 적용된 조작권과 전환이 되지 않은 사유를 표시한다. 공통 Stop은 조작권과 관계없이 요청할 수 있다. [조작권 전환 조건](system-controller.md#조작권-전환)

DT Demo 시작 시 공통 프레임에 `조작권 없음`을 표시한다. HMI에서 연결된 조작 장치를 선택하고 System Controller가 승인하면 해당 장치에 일반 수동 조작을 허용한다.

모든 HMI는 Orchestrator의 공통 조작 설정을 표시한다. Pendant 조작 모드·대상·속도와 축별 Jog Low/High는 HMI 또는 Pendant 사이에서 조작권을 넘겨도 현재 값을 이어서 사용한다.

HMI 화면에서 운전 모드 변경, Device Setup 설정 적용·저장, Motion Server 계획 재시작은 해당 HMI가 조작권을 가진 경우에만 활성화한다. 조회와 조작권 선택은 연결된 HMI에서 유지한다. 공통 Stop은 기존 접수 조건을 따른다.

Fault Reset, 초기화와 Motion Server 복구 재시작은 조작권이 없어도 각 기능의 기존 조건을 만족하면 요청할 수 있다.
Ready에서도 정지한 매핑 축에 Warning이 있고 Motion Server 제어권을 보유하면 공통 프레임의 Fault 해제 버튼을 사용할 수 있다.

## 상태 전송과 재연결

- 최초 WebSocket 연결과 재연결에서 최신 전체 Snapshot을 첫 상태 메시지로 즉시 보낸다.
- 이후 설정된 주기마다 최신 전체 Snapshot을 같은 연결에서 순서대로 보낸다. 기본값은 100 ms(10 Hz)다. 상태 변경에 따른 추가 전송은 없다.
- Snapshot에는 Init·Ready·Running·Fault, DT/Sync와 Manual/Auto, 연결된 HMI·Pendant와 조작권 보유자, Motion Server 제어권, 실제·가상 축·I/O, 현재 Fault 및 자동 운전 진행 상태를 포함한다. HMI는 메시지를 받을 때 표시 상태를 교체한다.
- WebSocket 단절을 감지하면 즉시, 연결은 유지되더라도 마지막 유효 Snapshot 이후 전송 주기 × 중단 판단 배수가 경과하면 갱신 중단으로 처리한다. 기본 배수는 5로 기본 주기에선 500 ms다. 전송 주기와 배수는 Orchestrator 설정으로 변경 가능하다.
- 갱신 중단 시 마지막 값과 수신 시각을 표시하고 일반 운전 명령을 차단한다. HTTP 요청이 가능하면 공통 Stop과 전체 Servo Off(Disable)를 보낼 수 있고 System Controller가 접수 여부를 판단한다. 최신 Snapshot을 다시 받아 현재 상태를 기준으로 조작 가능 여부를 갱신한다.

## 화면과 조작

Manual Control에서 정지한 축의 `motion_idle`이 false이면 **정지 · 준비 중**, 누락되거나 잘못된 값이면 **지령 상태 미확인**으로 표시한다. Device Setup은 정지 표시와 Motion Idle / Motion Busy를 구분한다. 해당 축의 Jog·Home·PP 및 필요한 모드 전환과 전체 축이 필요한 Auto Start를 준비 상태에 따라 제한한다. 누르고 있는 Jog 해제와 공통 Stop은 계속 사용할 수 있다.

Galaxy Tab S8 Ultra(2960×1848) 가로 화면을 기준으로 하나의 반응형 HMI를 사용한다. 고정 프레임은 상단 상태·모드·화면 탐색과 하단 공통 조작으로 구성한다. 중앙 작업 화면에 따라 고정 프레임의 조작 위치는 달라지지 않는다.

| 고정 영역 | 표시·조작 |
|---|---|
| 상단 상태 및 모드 | 시스템 상태·Fault 요약, HMI 상태 갱신과 Motion Server 연결, Motion Server 제어권 및 획득·반납. 시스템 상태 표시 너비를 고정해 상태 전환 중에도 오른쪽 조작 항목의 위치를 유지한다. Target Mode(DT/Sync)와 Operation Mode(Manual/Auto)를 분리해 표시하고 명시적으로 변경을 요청한다. Manual과 Auto에서 모두 조작권 보유 장치(HMI 번호 또는 Pendant 번호, 미지정 시 없음)를 표시한다. 모드가 바뀌어도 조작권은 유지한다. |
| 화면 탐색 | 운전, Recipe, Device Setup, Diagnostics, Omniverse. 운전 화면은 승인된 Manual/Auto 모드에 맞춰 중앙 작업 프레임을 선택한다. 화면 탐색과 운전 모드 변경은 별개의 조작이다. |
| 하단 공통 조작 | 왼쪽에는 공통 Stop과 전체 Servo Off, 가운데에는 요청 상태와 Fault 사유, 오른쪽에는 Fault 해제와 초기화를 배치한다. 메시지 유무에 관계없이 같은 높이를 유지하며 긴 메시지는 가운데 영역 안에서 스크롤한다. |

하단 공통 조작의 초기화 버튼은 최신 HMI 상태를 받는 동안 Motion Server 단절 상태에서도 요청할 수 있다. 초기화 작업 중에는 중복 조작을 차단하고 현재 작업과 결과를 표시한다. Motion Server 단절·Fault 또는 초기화가 감지되면 진행 중인 HMI Jog 유지 입력을 해제한다.

상태 피드백에서 Fault 해제를 확인하면 하단의 이전 오류 메시지를 지운다. 같은 피드백에 새 복구 결과가 있으면 해당 결과를 표시한다.

Sync 전환 요청이 거절되면 조건을 충족하지 못한 대상과 사유를 표시한다. 대상은 논리 장치 이름과 실제·가상 구분으로 식별한다.

| 화면 | 표시·조작 | 적용 조건·결과 |
|---|---|---|
| Auto Control | 실행 순서별 Recipe 선택(1~20개), 행별 사용 점 수 및 운전 중 두 Loader 목표 표시, Start·Repeat 토글, 현재 Recipe·단계·경유점, 전체 및 순서별 완료 횟수, 실행 불가 사유 | Auto·Ready에서 조작권을 가진 HMI 또는 Pendant만 선택·변경 가능. Start는 실행 조건도 확인 |
| Manual Control | 축 위치·Servo·Homing·Fault, 축별 PP/PV 모드, Servo 축별·전체, Jog, 목표로 이동, 축별 Homing, Loader 조작·센서·출력, Pendant 설정 | 조작권을 가진 HMI에서 일반 수동 조작을 사용한다. 나머지 HMI에서는 상태를 표시하고 공통 조작의 개별 접수 조건을 적용한다. |
| Manual Control · M2 티칭 | Recipe 이름, 대상 포인트(P1~P10), X·Y·Z 및 두 Loader 등록값과 현재값, 현재 위치 등록·다음 포인트·티칭 종료 | 티칭 중에만 표시한다. Pendant의 포인트 선택·등록과 저장 결과도 실시간으로 반영한다. |
| Recipe | 새로 만들기·불러오기·저장·다른 이름 저장, 이름·설명, P1~P10 표, 사용 개수(1~10), 티칭, 축별 PP 속도 기본값과 포인트별 속도 변경값, 미저장 변경·입력 오류 | 포인트별 좌표·Loader1·2 목표·속도·Dwell은 표에서 편집. 편집은 Ready, 위치 등록은 Manual·Ready·정지 |
| Device Setup · M1 | X·Y·Z·Loader1·Loader2의 실제·가상 매핑, 피드백 유효 여부·정지·Fault, Sync 전환 차단 대상과 사유, 양방향 Parameter Sync와 **Parameter Save** | 현재 적용된 Axis Index와 실린더별 I/O ID·슬롯·채널을 조회한다. 매핑 변경은 시험 구성 파일에서 관리한다. 파라미터 비교, 적용 후 읽기 확인, 적용 차단 사유와 별도 저장 결과를 표시한다. |
| Device Setup · M2 · Auto Setup | X·Y·Z축별 초기 위치, Loader1·2 목표, 복귀 PP 속도, Recipe 간 대기시간 조회·변경·저장. 초기 위치 직접 입력 및 현재 위치 등록(Teaching) | 장비 공통 설정. 복귀 가감속은 각 드라이브의 기존 설정 사용 |
| Device Setup · M2 | PDO 확인, State Alignment, 작업 상태 | 실행은 [Device Manager](device-manager.md)가 맡는다. |
| Diagnostics | 연결·EtherCAT·제어권, 실제·가상 축·I/O 비교, Fault 상세·복구 안내, 이벤트 이력, 서비스 관리의 Motion Server 재시작 | 모든 상태에서 조회 가능. 재시작은 허용 조건 충족 시 사용자 확인 후 실행한다. |
| Omniverse · M1 | 기존 운영 뷰어의 실시간 영상, 카메라 조작, 저장 뷰 | 중앙 작업 프레임에서 표시한다. 카메라 조작은 운전 조작권과 관계없이 모든 HMI에서 가능하다. |

M1은 고정 프레임, Manual 운전, Device Setup의 조회·Parameter Sync·Parameter Save, Diagnostics의 기본 상태·Motion Server 재시작과 Omniverse 탭을 제공한다. Auto 운전과 Recipe 작업 화면은 M2에 연결한다.

Manual Control의 축별 **PP / PV** 버튼은 **On / Off / Home** 앞에 배치한다. 축 정지를 확인한 Ready 상태에서 모드를 요청하고, 실제 Mode Display가 확인되면 해당 버튼을 선택 상태로 표시한다. Sync에서는 실제·가상 축의 모드를 각각 표시하며, 양쪽 모두 확인돼야 선택 상태를 표시한다.

**목표로 이동**은 선택한 축의 PP 목표 위치와 지령 속도를 `move_abs`로 전달한다. 선택 축이 모두 PP 모드이고 Servo On·정지 상태일 때 버튼을 활성화한다. 소형 화면에서는 현재 표시한 축에 적용한다.

Manual Control에서 각 축의 `Jog −`·`Jog +` 옆에 있는 속도 버튼으로 해당 축의 **Low**와 **High**를 전환한다. 버튼에는 현재 선택을 표시한다. HMI가 조작 소스이고 시스템이 Ready일 때 변경할 수 있다. 각 축의 시작값은 Low다. 선택한 속도는 해당 축의 다음 Jog 지령에 적용되며, 실행 중에는 해당 지령의 속도를 유지한다. 조작 소스가 Pendant이고 단축 Jog 모드이면 **Pendant 설정**에 선택한 축의 Jog 속도를 표시한다.

Device Setup의 Parameter 비교 후에는 실제·가상 각각의 현재 값과 편집 입력을 표시한다.
현재 값과 편집 입력은 위 공통 자릿수를 적용한다. S/W 하한·상한은 위치 기준을 적용한다. 적용 요청에는 수정한 항목의 입력값과 수정하지 않은 항목의 원본 읽기 값을 넣는다.
**실제 수정값 적용** / **가상 수정값 적용**으로 한쪽만 적용하며, 적용 전 확인에 축과 대상을 표시한다.
입력 중에는 장치 요청을 보내지 않는다. 상태 갱신으로 입력값이나 포커스를 덮어쓰지 않는다.
새 비교는 미적용 편집을 초기화하므로 먼저 안내한다. 기존 비교값 복사는 편집 중에는 차단하여
화면의 수정값과 비교 당시 원본 중 어느 값이 전달되는지 혼동하지 않도록 한다.
적용 후 읽기 결과를 표시하며, Parameter Save는 선택한 장치의 현재 값을 별도로 저장한다.

DT의 **Sync 전환 준비**에는 이동 중인 실제 축과 출력이 남아 있는 정지 미확인 실제 Loader의 정지 버튼을 장치별로 표시한다. 해당 HMI의 조작권, Ready 상태, 최신 HMI 상태 및 Motion Server 제어권이 유효할 때 사용한다. 선택한 장치의 정지 확인 진행과 결과를 같은 영역에 표시하고 작업자가 Sync 전환을 별도로 요청한다.

### M2 Pendant 설정바

Manual Control과 Omniverse 탭은 같은 Pendant 설정바를 사용한다. **Pendant 모드**는 항상 표시하고, 선택한 모드에 해당하는 항목만 추가로 표시한다. 사용하지 않는 항목은 이름과 입력란을 함께 숨긴다. 같은 화면 크기에서 모드 전환이나 티칭 활성화로 설정바 높이와 아래 작업 영역의 위치가 바뀌지 않도록 한다.

| Pendant 모드 | 설정바에 추가로 표시할 항목 |
|---|---|
| 단축 Jog | 단축 대상(X·Y·Z), Pendant Loader, 선택 축의 설정 속도(Jog Low/High) |
| 다축 PV | Pendant Loader, 설정 속도(배율과 축당 최대 요청 속도). 티칭 대상 선택 시 Recipe 번호·이름을 표시하고, 티칭 중에는 포인트를 추가 표시한다. |
| State Alignment | 정렬 진행 상태 |
| Parameter Sync | Parameter 대상 축, 복사 방향 |
| Auto | 수동 설정 항목을 숨기고 실행 목록과 Repeat는 Auto Control 화면에 표시한다. |

단축 대상과 Parameter Sync 대상 축은 별도 설정이다. 항목을 숨겨도 선택값은 유지한다. 각 항목의 조작 권한과 실행 조건은 기존 사양을 따른다.

상단 공통 프레임의 **운전 방식**에 운전 대상(DT/Sync)과 같은 형식의 **Manual / Auto** 버튼을 둔다. Ready에서 조작권을 가진 장치가 전환을 요청한다. HMI는 이 버튼을 사용하고 Pendant는 터치패드를 사용한다. 다른 HMI는 현재 운전 방식을 표시한다. 티칭 중에는 티칭을 끝내야 Auto로 전환할 수 있다. Auto Control 화면에는 별도 전환 버튼을 두지 않는다.

운전 방식이 바뀐 것을 상태 피드백으로 확인하면 모든 연결 HMI에서 해당 Manual Control 또는 Auto Control 탭으로 한 번 이동한다. 탭 선택은 운전 방식을 바꾸지 않는다. Auto에서도 Manual Control을 열어 피드백을 확인할 수 있으며 수동 이동은 차단한다. 전환이 거절되거나 화면에 재접속한 경우 선택한 탭을 유지한다.

조작권을 가진 Pendant는 Ready·L2 해제·스틱 중립에서 터치패드로 시스템 전체의 Manual/Auto 전환을 요청할 수 있다. System Controller가 승인한 모드를 모든 HMI에 반영하고, 거절 시 기존 모드를 유지한다. Running 중에는 전환할 수 없다. Auto 진입만으로 Servo On이나 운전을 시작하지 않는다. 터치패드로 Auto를 벗어나면 Manual의 단축 Jog로, HMI로 Manual에 복귀하면 이전 수동 모드로 돌아간다.

### M2 Recipe 티칭

Teaching의 현재·등록 좌표와 Auto Control의 위치 피드백은 소수 3자리로 표시한다. Auto Setup 초기 위치와 P1~P10의 직접 입력은 소수 2자리, PP 속도 입력은 소수 1자리까지 허용한다. 현재 위치 등록은 축 피드백의 원래 정밀도를 유지한다.

Recipe 화면에서 편집할 Recipe와 포인트를 선택하고 **티칭 시작**을 누르면 Manual Control로 전환한다. 편집 내용과 선택 대상을 유지하고 티칭 중에만 기존 수동 조작 영역과 함께 **Teaching** 그룹을 표시한다.

| 항목 | 표시와 조작 |
|---|---|
| 티칭 대상 | Recipe 이름, P1~P10 선택란과 **다음 포인트** 버튼 |
| 위치 비교 | X·Y·Z 좌표(mm)와 두 Loader 끝단의 등록값과 현재값을 비교 |
| 등록·저장 상태 | **현재 위치 등록** 결과, 미저장 변경, 저장 성공 또는 실패 사유를 표시한다. Pendant에서 선택·등록·저장해도 같은 그룹을 실시간으로 갱신한다. |
| 티칭 종료 | Teaching 그룹을 닫고 Recipe 화면으로 복귀한다. 미저장 편집 내용은 유지한다. |

- **HMI 조작** — 조작권을 가진 HMI에서 Jog 또는 **목표로 이동**(PP 절대위치 이동)으로 위치를 잡는다. Manual·Ready 상태에서 X·Y·Z 정지를 확인한 후 **현재 위치 등록**을 누르면 선택한 점에 세 축의 현재 피드백 좌표와 두 Loader 끝단를 함께 기록한다. Pendant 연결 없이 이 절차를 완료할 수 있다.
- **Pendant 조작** — 조작권을 가진 Pendant의 다축 PV에서 ×로 저장된 Recipe를 고르고 △를 1초 이상 눌러 티칭을 시작할 수 있다. Manual Control에 Teaching 그룹을 표시한다. ×로 포인트를 순환 선택하고 △를 짧게 눌러 등록한다. △를 다시 1초 이상 누르면 현재 위치를 재등록하지 않고 저장을 요청한다. 성공하면 Teaching 그룹을 닫고 다축 PV를 유지한다. 실패하면 사유를 표시하고 편집과 티칭을 유지한다.

이동 지령과 위치 등록은 별도 조작이다. DT에서는 가상 장치, Sync에서는 실제 장치의 X·Y·Z 좌표와 두 Loader의 끝단을 한 번에 등록한다. 정지와 단일 끝단이 확인되지 않는 Loader가 있으면 좌표까지 포함해 등록을 거절하고 이전 값을 유지한다. 티칭 중에는 조작권을 가진 Pendant에서 편집 중인 Recipe를 저장할 수 있다. HMI에서는 티칭 종료 후 Recipe 화면에서 검토하고 저장할 수 있다. 포인트 등록이나 HMI의 **티칭 종료**만으로 자동 저장하지 않는다.

### M2 Auto Setup

Manual·Ready에서 조작권을 가진 HMI는 복귀 PP 속도 아래 **Recipe 간 대기시간 (s)**에 0.0~10.0초를 0.1초 단위로 입력하고 **Auto Setup 저장**을 누른다. 기본값은 1.0초다. Auto Control은 다음 Recipe가 있을 때 현재 Recipe의 마지막 Dwell 종료 후 설정한 시간 동안 `Recipe 간 대기`를 표시한다. 0.0초, 최초 시작, 최종 종료에는 대기 단계를 생략한다.

장비 초기 위치 등록은 HMI에서만 수행한다. Device Setup의 **Auto Setup** 그룹에 X·Y·Z축별로 초기 위치(mm)와 Loader1·2의 Load/Unload, 복귀 PP 속도(mm/s)를 표시한다. 초기 위치는 좌표를 직접 입력하거나 현재 위치를 등록해 설정한다. 저장한 값은 모든 Recipe의 초기 복귀에 공통으로 적용한다. 초기 위치는 Auto 시작과 최종 복귀에 사용한다고 표시한다. Recipe 사이에는 축을 복귀시키지 않는다. 복귀 PP 가감속은 각 드라이브의 기존 값을 사용한다. [초기 위치 복귀 절차](auto-controller.md#cycle-preparation과-loader-비간섭-조건)

### M2 Recipe와 Auto Control

Recipe 화면에서 포인트별로 좌표, 두 Loader 목표, 축별 PP 속도와 Dwell을 설정한다. Auto Control은 최대 20행을 지원한다. 같은 Recipe도 여러 행에 지정할 수 있다. 빈 행은 건너뛰고 1~20행 순으로 실행하며 모두 비어 있으면 Start를 거절한다. 목록은 스크롤하며 선택한 행 수, 행별 사용 점 수와 완료 횟수를 표시한다.

Auto·Ready에서 조작권을 가진 HMI 또는 Pendant만 저장 Recipe의 실행 순서, Repeat 및 Auto Start를 요청할 수 있다. 실행 목록과 Repeat는 장치 간에 공유하며 조작권을 넘겨도 유지한다. Running 중에는 조작권 전환, 목록·Repeat 변경과 중복 Start를 거절한다. 모든 연결 장치에서 공통 Stop을 요청할 수 있다.

Auto Start는 Servo Off 상태에서도 다른 시작 조건을 충족하면 요청할 수 있다. 준비 중 Servo On 확인과 종료 시 Servo Off 확인 상태를 표시한다. Stop은 정지 확인 후, Repeat OFF 정상 종료는 전체 초기 복귀 확인 후 Servo Off를 요청한다.

[Pendant Auto 조작](pendant-interface.md#m2-auto-조작) 중에는 선택한 행을 강조하고 해당 행의 Recipe와 현재 포인트의 두 Loader 목표, Repeat 상태를 모든 HMI에 반영한다. 미선택 행은 건너뛴다. 선택한 Recipe가 없으면 시작할 수 없는 이유를 표시한다.

| 선택 순서 | Repeat OFF · 한 번 | Repeat ON · 무한 반복 |
|---|---|---|
| A | A 후 종료 | A → A → … |
| A, B | A → B 후 종료 | A → B → A → B → … |
| A, B, C | A → B → C 후 종료 | A → B → C → A → … |
| A, B, C, D | A → B → C → D 후 종료 | A → B → C → D → A → … |

A, B, C를 한 번씩 정상 완료하면 전체 완료 횟수는 3이고 각 실행 순서의 완료 횟수는 1이다. [Auto Controller 사양](auto-controller.md)

## Omniverse 탭

`.env`의 `DT_OMNIVERSE_VIEW_URL`을 HMI에 전달한다. 현재 뷰어 주소는 `http://192.168.5.251:8212/`이고, 뷰어의 내부 WebRTC 페이지는 같은 호스트의 `8211`을 사용한다. PC와 태블릿의 브라우저에서 뷰어와 영상 스트림에 접근할 수 있어야 한다.

뷰어는 탭을 열 때 로드하고, **다시 불러오기**는 뷰어 프레임을 재연결한다. 탭에서 벗어나면 영상 연결을 닫는다. 프레임은 상단 HMI 상태와 하단 공통 Stop 사이에 맞춘다. 탭 안에서는 뷰어의 브라우저 전체화면을 제한한다. 뷰어 단절 시에도 HMI 상태 수신과 공통 조작은 각자의 연결을 사용한다.

모든 HMI에서 뷰어의 회전·이동·확대 및 저장 뷰 기능을 사용할 수 있다. 같은 뷰어 포트에 연결된 PC와 태블릿은 카메라 시점과 저장 뷰를 공유한다. 카메라 조작은 장비 운전 조작권과 별개다. Diagnostics의 Omniverse UDP 송신 상태와 제어는 기존 경로를 사용한다.

Omniverse 제목 옆에 Manual Control과 동일한 [모드별 Pendant 설정바](#m2-pendant-설정바)를 표시한다. 좁은 화면에서는 설정을 제목 아래에 배치한다. 설정 변경은 Manual Control과 동일한 조작권·Ready 조건을 적용한다.

## Diagnostics의 Motion Server 재시작

Diagnostics의 서비스 관리에는 Motion Server 재시작과 진행 상태를 표시한다. 재시작은 고정 조작의 Orchestrator 초기화와 독립된 명시적 요청이다. System Controller는 Motion Server 연결·제어권, 다른 작업의 종료, 현재 DT/Sync에 관계없이 전체 버스 축 정지·Servo Off와 연결된 Loader의 밸브 출력 두 개가 모두 OFF인지 확인한다. HMI에는 Loader별로 **밸브 출력 OFF 필요** 또는 **I/O 피드백 미확인**을 표시한다. 재시작 확인창에는 적용 대상과 연결·제어권 해제를 표시한다.

Motion Server가 버스 단절 또는 초기화 실패를 보고하고 유효한 버스 피드백을 제공하지 못하면 **Motion Server 복구 재시작**을 표시한다. 작업자는 현장에서 장비의 정지와 재기동 가능 상태를 확인한 뒤 요청한다. System Controller는 연결·제어권과 다른 작업의 종료를 확인하고, Motion Server에서 버스 장애 상태를 다시 조회한 뒤 재시작을 요청한다. 복구 후에는 새 연결의 정상 서버·버스 상태, 전체 축 정지·Servo Off, Loader 정지를 확인한 뒤 Ready로 전환한다.

정상 재시작과 복구 재시작 모두 Motion Server가 요청을 접수하면 `DT_RESTART_SECONDS`만큼 기다린다. 기본값은 15초다. 대기 후 새 연결에서 서버 상태와 버스 상태를 한 번씩 조회한다. 서버 초기화와 정상 EtherCAT 버스가 확인되면 재시작 완료로 표시한다. 이때 축 Fault가 남아 있거나 운전 준비 조건이 충족되지 않으면 시스템은 해당 사유와 함께 Fault 상태가 된다.

공통 프레임은 Omniverse UDP 송신 상태를 표시한다. 그 뒤에 Pendant 1과 Pendant 2의 연결·단절 상태를 Motion Server와 같은 형식으로 각각 표시한다. Diagnostics의 서비스 관리에서 UDP 목적지를 확인하고 송신을 켜거나 끈다. 목적지가 설정되어 있고 HMI 상태 갱신이 유효할 때 조작할 수 있다.

계획된 재시작 동안 Init 상태로 일반 운전을 차단한다. HMI는 재시작 중, 재연결 대기, 서버·버스·장치 피드백 확인과 결과를 표시한다. 재시작 후 Target Mode를 유지한다. 운전 준비가 완료되면 제어권을 다시 획득하고 새 지령으로 운전한다. 새 연결이나 정상 서버·버스가 확인되지 않으면 재시작 확인 실패를 표시하고 시스템을 Fault로 전환한다.

PDO 확인에서는 X·Y·Z 중 축을 선택해 실제·가상 RxPDO·TxPDO Assignment와 Mapping을 나란히 보고 일치 여부를 확인한다.

수동 화면에서 Loader1·Loader2의 Unload(초기 끝단)와 Load 버튼, 센서·밸브 출력, 현재 감지한 끝단과 공통 Stop 정지 확인을 각각 표시한다. Loader 이동 버튼은 HMI가 조작 소스이고 제어권과 유효한 Loader 피드백을 확보한 Ready 상태에서 활성화된다. **Pendant 설정**의 단축 대상과 Pendant Loader는 각각 DualSense와 같은 선택 상태를 사용한다. DualSense에서 대상을 순환 선택하면 HMI에 반영한다. [Pendant 기본 키맵](pendant-interface.md#dualsense-기본-키맵)

HMI에 현재 Pendant 모드를 표시한다. Parameter Sync 모드에서는 선택 축과 복사 방향을 항상 표시하며 비교 결과와 적용 상태는 Device Setup에서 확인할 수 있게 한다. 조작 절차는 [Pendant 5모드 사양](pendant-interface.md#pendant-5모드-순환)을 따른다.

수동 화면과 축 명령에서 논리 이름 X·Y·Z를 사용한다.

Sync 수동 화면에는 실제 위치를 주로 표시하고 가상 위치를 함께 표시한다. HMI의 수동 조작 방식은 Jog/Positioning이다. 상태 스트림의 연결 여부와 Motion Server의 연결·장치 피드백 상태를 구분해 표시한다. Diagnostics의 위치 차이는 실제−가상이다. M3에서는 Digital Twin 연결 단절과 충돌 Fault를 구분해 표시하며 Fault 상세에서 복구 조치를 안내한다. 이벤트 이력에는 Fault 발생·해제, 연결·제어권 변경과 초기화·Pairing·Alignment 작업을 표시한다. [시스템 사양 §12](../../../specifications/DT_Demo_System_Specification.md#12-hmi-기능-사양)
