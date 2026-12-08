# M1 Edge #1 Docker 배포 및 멀티 Pendant 검증

2026-12-08 · 한국 시간

Ubuntu Edge #1의 `/home/festo/Documents/dt-demo`에서 DT Demo 커밋 `84d6a97`을 Docker 컨테이너 `dt-demo`로 실행했다. 같은 호스트의 Motion Server 및 실제·가상 축과 Loader를 포함한 혼합 설정을 사용했다.

| 시험 | 결과 |
| --- | --- |
| HMI LAN과 갤탭 번호 예약 | Windows PC에서 HMI의 HTTP 200을 확인했다. Galaxy Tab S8 Ultra를 `HMI 1`로 등록하고 컨테이너 재생성 후 갤탭의 재연결을 확인했다. |
| Motion Server TCP | 같은 호스트의 `127.0.0.1:15000`에 연결해 정상 프로세스 피드백과 DT Ready를 확인했다. |
| Omniverse UDP | Edge #1의 네트워크 인터페이스에서 `192.168.5.251:5005`로 송신된 `/dt/virtual/joint_states`와 `/dt/virtual/io_states` 패킷을 확인했다. 운영 Omniverse의 화면 반영은 사용자 수동 인수에서 확인했다. [M1 수동 인수](2026-12-08-m1-acceptance.md) |
| DualSense 역순 재연결 | Bluetooth 패드 두 대가 연결된 상태에서 두 대를 껐다가 순서를 바꿔 켰다. `/dev/hidraw0`과 `/dev/hidraw1`이 교환됐지만 같은 시험 컨테이너에서 각 장치 ID에 해당하는 Pendant 번호로 복귀했다. 배포 후 HMI에서 두 대가 연결된 것도 확인했다. |
| 멀티 Pendant 조작 | 사용자가 Linux 환경에서 멀티 Pendant 시험 완료를 확인했다. LED·햅틱과 Jog/PV 운전 중 단절 후 정지 및 새 입력에 따른 재개도 사용자 수동 인수 완료로 기록했다. |

## Sync 조작권 전환 중 실제 Y축 재이동

초기 시험에서 Pendant 1에서 2로 조작권을 전환한 뒤 Servo On을 했을 때 실제 Y축이 +방향 한계까지 이동해 Fault가 발생했다. 당시 Motion Server `f94580d`의 로그에서 마지막 Y축 PV 지령이 약 `+100 mm/s`였고, 이후 Servo Off와 Servo On 사이에 새 속도 지령이 없음을 확인했다.

Motion Server는 TD-052에서 Servo Off 시 잔류 운전 지령을 초기화하도록 수정했다. 수정 커밋 `82408f8`은 18:13 KST 혼합 버스 인수 시험에서 실제 Y축과 가상 Y축의 Servo Off·On 사이 목표 속도 0과 이전 동작의 재개 방지를 확인했다. [Motion Server TD-052](https://github.com/IlgonKo/motion-server/blob/82408f8/docs/tasks/td/TD-052-servo-off-motion-command-clear.md)

[Orchestrator 개발 계획](../planning/orchestrator-implementation-plan.md)
