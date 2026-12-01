# M1 Soft ESC 재기동 후 Servo On·X1 Jog 및 조작 소스 전환 검증

2026-12-01 · 가상 DT 통합 시험(한국 시간)

## 시험 구성

- Motion Server `192.168.0.128:15000`, Soft ESC Edge #2 `192.168.0.12`의 가상 X1·Y·Z와 Loader1·Loader2를 사용했다. DT Demo에는 `config/virtual-device-manager.json`을 적용했다.
- Chrome HMI의 HTTP 명령과 WebSocket 상태, Motion Server 로그의 축 명령과 Statusword를 대조했다. Pendant는 Windows에서 재페어링한 실제 DualSense를 사용했다.
- 축 상태 비교에 CiA 402 마스크 `0x006F`를 사용했다. `0x0023`은 Switched On(Servo Off), `0x0027`은 Operation Enabled다.

## Soft ESC 재기동과 X1 수동 조작

| 시험 | 관찰 결과 |
|---|---|
| Soft ESC 재기동·EtherCAT 재연결 | 13:46에 세 축 정지·Servo Off와 두 Loader의 밸브 출력 OFF를 확인하고 HMI 제어권을 반납한 뒤 Soft ESC를 재기동했다. Motion Server가 `bus_disconnected`를 보고했다. 13:47에 정비 세션에서 `system/bus/reconnect`를 실행해 버스 WKC `12/12`, 서버 `normal`을 확인했다. |
| 재연결 직후 대기 상태 | 세 축 모두 `0x0023`을 반환했고, 새 Enable 지령 없이 약 1초 뒤 다시 읽었을 때도 같은 상태였다. HMI에서도 세 축의 Servo Off를 확인했다. |
| 명시적 X1 Servo On | 13:48에 HMI Fault를 해제하고 제어권을 획득했다. HMI의 X1 On을 누르자 Axis Index 0에만 Enable이 전달됐다. X1은 `0x0027`, Y·Z는 `0x0023`이었다. |
| X1 Jog 및 입력 해제 | HMI에서 Jog+를 누르는 동안 X1의 B8=1과 위치 증가를 확인했다. 버튼을 놓자 Motion Server에 `jog_stop`이 전달됐고, X1은 0.00 mm에서 17.06 mm로 이동한 뒤 속도 0 mm/s·B8=0에 도달했다. Orchestrator는 Ready로 복귀했다. |

Jog 시험을 마친 뒤 HMI에서 X1을 Servo Off했다. 세 축이 `0x0023`으로 돌아왔다.

## HMI ↔ Pendant 전환

DT Demo를 재시작한 뒤 두 방향 모두 X1 Servo On 상태에서 전환을 요청했다. X1·Y·Z의 Servo Off를 확인하고 조작 소스를 적용하는 것이 합격 조건이다.

| 시각 | 전환 | 관찰 결과 |
|---|---|---|
| 13:56:40 | HMI → Pendant | HMI에서 X1을 Servo On해 `0x0027`을 확인했다. Pendant 선택 시 Motion Server에 축 0·1·2 Servo Off가 전달됐고 세 축이 `0x0023`을 반환했다. 첫 Pendant 스냅샷의 세 축은 모두 Servo Off였다. |
| 13:57:06 | Pendant → HMI | 실제 DualSense의 L2를 계속 누른 상태에서 X1이 `0x0027`임을 확인하고 HMI를 선택했다. WebSocket 스냅샷에서 Servo Off 처리 중에는 Pendant가 유지됐다. 축 0·1·2가 `0x0023`에 도달한 뒤 HMI가 선택됐다. |

두 전환에서 Motion Server 제어권과 축 위치(X1 17.06 mm, Y·Z 0.00 mm)가 유지됐다. 최종 상태는 DT · Ready · HMI, 세 축 Servo Off, DualSense 연결이다.

Sync는 단위 시험에서 실제·가상 양쪽 Servo Off 확인 전까지 기존 소스를 유지하는지 검증했다. Servo Off 거절 시 기존 소스 유지와 Fault 전환도 확인했다. 물리 축을 포함한 Sync 통합 시험은 이 기록의 범위 밖이다.
