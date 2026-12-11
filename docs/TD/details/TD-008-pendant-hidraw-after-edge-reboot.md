# DT-TD-008 — Edge 재부팅 후 Pendant 인식 복구

**상태** 미착수 · 2026-12-11 등록

## 확인 사례

2026-12-11 11:25 KST Edge #1 재부팅 후, Linux가 `hidraw`의 주요 장치 번호를 `236`에서 `240`으로 변경했다. Docker가 기존 DT Demo 컨테이너를 자동 시작하면서 이전 장치 접근 규칙 `c 236:* rw`를 재사용했다. Pendant 1은 BlueZ에 연결되어 `/dev/hidraw6`으로 표시됐지만 컨테이너에서 장치를 열면 `Operation not permitted`가 발생했다.

[Linux 시작 스크립트](../../../scripts/docker/linux/start.sh)를 실행하면 호스트의 현재 번호를 읽어 장치 접근 규칙을 설정하고 컨테이너를 재생성한다. Edge 부팅 시 Docker가 기존 컨테이너를 자동으로 시작하는 경로에도 현재 번호가 반영되도록 개선한다.

## 해결 완료 기준

- `DT_PENDANT=1`이면 Edge 부팅 후 DT Demo가 호스트의 현재 `hidraw` 주요 번호를 확인해 컨테이너의 장치 접근 권한에 반영한다.
- 이전 부팅과 번호가 달라진 조건에서 운영자가 시작 스크립트를 실행하거나 컨테이너를 수동 재생성하는 절차 없이, Bluetooth에 연결된 두 Pendant를 HMI에 표시한다. 두 장치는 `DT_PENDANT_1_ID`와 `DT_PENDANT_2_ID`에 따라 기존 번호로 표시돼야 한다.
- DT Demo가 먼저 시작하고 Pendant가 나중에 Bluetooth로 연결되는 경우에도 실행 중인 컨테이너에서 인식되는지 확인한다.

[TD 항목 목록](../README.md)
