# M1 Omniverse HMI 탭 검증

2026-12-08 · 한국 시간

DT Demo 커밋 `1392742`에서 Omniverse 전용 탭을 구현했다. Ubuntu Edge #1의 `/home/festo/Documents/dt-demo`에서 사용자가 이미지를 재빌드하고 `dt-demo` 컨테이너를 재시작한 뒤 탭이 동작한다고 확인했다. Linux 컨테이너에서 `DT_OMNIVERSE_VIEW_URL=http://192.168.5.251:8212/`가 적용된 것을 확인했다. 뷰어의 내부 WebRTC 페이지는 같은 호스트의 `8211`을 사용한다.

| 시험 | 확인 결과 |
| --- | --- |
| 화면·카메라 | PC Edge, 갤탭 가로 및 소형 모바일 세로 에뮬레이션에서 1280×720 영상 재생과 카메라 입력을 확인했다. 사용자가 같은 포트에 접속한 화면 사이에 카메라 시점이 공유되는 것을 확인했다. |
| 고정 프레임 | 상단 상태와 하단 공통 Stop이 표시되고 뷰어의 전체화면 전환이 제한되는 것을 확인했다. |
| 뷰어 복구와 공통 Stop | 뷰어 요청을 차단한 상태에서도 HMI WebSocket 갱신이 유지됐고 공통 Stop HTTP 요청을 확인했다. 차단을 해제하고 **다시 불러오기**로 뷰어가 복구됐다. 브라우저 시험의 카메라·Stop 요청은 가로채 기록했다. |
| 자동 검증 | 단위 테스트 104개가 통과했다. |

실제 Galaxy Tab S8 Ultra에서 터치 조작과 영상 재연결을 추가 확인한다. UDP 상태에 따른 축·Loader의 USD 동작 추종은 [Omniverse Follow 시험](2026-11-30-m1-omniverse-udp.md)에서 확인한다.

[HMI 모듈 사양](../design/orchestrator/modules/hmi-interface.md) · [Orchestrator 개발 계획](../planning/orchestrator-implementation-plan.md)
