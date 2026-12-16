# DT-TD-008 — Edge 재부팅 후 Pendant 인식 복구

**상태** 완료 · 2026-12-11 Edge 재부팅 후 사용자 확인

## 확인 사례

2026-12-11 11:25 KST Edge #1 재부팅 후, Linux가 `hidraw`의 주요 장치 번호를 `236`에서 `240`으로 변경했다. Docker가 기존 DT Demo 컨테이너를 자동 시작하면서 이전 장치 접근 규칙 `c 236:* rw`를 재사용했다. Pendant 1은 BlueZ에 연결되어 `/dev/hidraw6`으로 표시됐지만 컨테이너에서 장치를 열면 `Operation not permitted`가 발생했다.

[Linux 시작 스크립트](../../../scripts/docker/linux/start.sh)를 실행하면 호스트의 현재 번호를 읽어 장치 접근 규칙을 설정하고 컨테이너를 재생성한다.

## 구현

[부팅 서비스 설치 스크립트](../../../scripts/docker/linux/install-boot-service.sh)가 `dt-demo-boot.service`를 등록한다. Edge가 부팅되면 이 서비스가 DT Demo의 Linux 시작 스크립트를 호출한다. 시작 스크립트는 호스트의 현재 `hidraw` 주요 번호를 Compose에 전달한다. 저장된 컨테이너의 장치 접근 규칙과 번호가 다르면 Compose가 새 규칙을 적용한 컨테이너를 시작한다. `stop.sh`로 수동 정지한 상태는 다음 명시적 시작까지 유지한다.

## 해결 완료 기준

- `DT_PENDANT=1`이면 Edge 부팅 후 DT Demo가 호스트의 현재 `hidraw` 주요 번호를 확인해 컨테이너의 장치 접근 권한에 반영한다.
- 이전 부팅과 번호가 달라진 조건에서 운영자가 시작 스크립트를 실행하거나 컨테이너를 수동 재생성하는 절차 없이, Bluetooth에 연결된 두 Pendant를 HMI에 표시한다. 두 장치는 `DT_PENDANT_1_ID`와 `DT_PENDANT_2_ID`에 따라 기존 번호로 표시돼야 한다.
- DT Demo가 먼저 시작하고 Pendant가 나중에 Bluetooth로 연결되는 경우에도 실행 중인 컨테이너에서 인식되는지 확인한다.

## 검증

- [x] Edge의 격리된 Docker 시험에서 번호가 `236`으로 같으면 기존 컨테이너를 사용하고, `240`으로 바뀌면 새 규칙으로 재생성되는 것을 확인했다.
- [x] 시작 스크립트의 현재 번호 전달, Pendant 비활성화, 수동 정지 후 자동 시작 생략과 명시적 재시작을 확인했다. 생성된 서비스 정의는 `systemd-analyze verify`를 통과했다.
- [x] 실제 재부팅 후 `dt-demo-boot.service`가 13:47:18 KST에 현재 주요 번호 `240`으로 DT Demo를 자동 시작했다. 13:48:54에 Pendant 2, 13:48:59에 Pendant 1이 연결됐으며, 실행 중인 컨테이너가 두 HID 장치를 열었다. 기존 Pendant ID 설정과 사용자 확인을 기록했다.

[TD 항목 목록](../README.md)
