# M1 HMI 초기화와 Motion Server TCP 단절·복구 검증

2026-11-30 · DT 가상 통합 시험 및 Sync 단위 시험

## 시험 구성

- Motion Server `192.168.0.128:15000`, Soft ESC의 가상 X1·Y·Z 및 Loader1·Loader2. `config/virtual-device-manager.json`을 사용했다.
- Chrome에서 별도 로컬 HMI를 열었다. 이 시험 인스턴스와 Motion Server 사이의 TCP 연결만 중간 전달기로 끊고 재연결을 허용했다. Motion Server와 Soft ESC 프로세스는 실행 상태를 유지했다.
- HMI HTTP 응답, Orchestrator 상태, Motion Server로 전달된 명령, 축 Statusword B8·Servo·위치와 Loader I/O를 확인했다.

## DT 통합 실행 결과

| 시험 | 관찰 결과 |
|---|---|
| 이동 중 HMI 초기화 | X1 PP 이동 중 B8=1에서 초기화를 요청했다. PP가 취소되고 가상 3축의 Stop과 두 Loader의 밸브 출력 해제가 전송됐다. Loader 두 대의 정지 확인과 `Init → Ready`를 관찰했다. 기존 PP 목표에는 도달하지 않았다. |
| 이동 중 Motion Server TCP 단절 | 두 번째 PP 이동 중에 시험 연결을 끊었다. 계측에서 약 16 ms 후 통신 Fault와 실행 취소를 확인했다. HMI에서 PP가 비활성화됐고 정지 미확인 대상에 Loader1·Loader2가 표시됐다. |
| 재연결과 모드 보존 | 새 TCP 세션에서 가상 3축 모두 B8=0과 Servo Off, Motion Server 제어권 해제를 확인했다. Orchestrator는 DT와 Fault 상태를 유지했다. 제어권 요청 전 PP는 HTTP 409로 거절됐다. 이전 PP의 재전송이나 X1의 이동은 관찰되지 않았다. |
| 명시 복구와 새 지령 | HMI에서 제어권을 재획득해도 Fault는 유지됐다. Fault 해제 후 X1 Servo On을 요청했다. 새 PP가 들어오기 전에는 위치가 유지됐다. 새 PP로 초기 위치 147.350 mm에 도달했다. |

시험 후 X1은 147.350 mm, Y·Z는 기존 위치를 유지했고, 세 축 Servo Off와 두 Loader 밸브 출력 OFF를 확인했다. Motion Server 제어권을 반납했다.

## Sync 및 초기화 회귀

실제·가상 축 매핑을 둔 단위 시험에서 운전 중 단절 시 실행 취소·Fault, 재연결 후 Sync 모드 유지와 제어권 없음, 명시적인 제어권 재획득과 Fault 해제, Servo On 이후 새 PP가 양쪽 X1에만 전달되는 순서를 확인했다. 중복 초기화는 같은 작업을 유지하고 신규 피드백을 기다렸다. 연결 없이 초기화에 진입한 경우에도 재연결 후 준비 확인이 필요했으며, 확인 시간이 초과되면 Fault로 전환됐다.

단위 시험 24개와 JavaScript 구문 검사를 통과했다. 실제·가상 혼합 버스의 Sync 재연결은 2026-12-08 사용자 수동 인수에서 완료했다. [M1 수동 인수](2026-12-08-m1-acceptance.md)
