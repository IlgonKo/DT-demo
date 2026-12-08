# DT-TD-004 — Windows Docker 시작 오류 출력 정리

**상태** 미착수 · 2026-12-08 등록

## 문제

Windows Docker 실행 중 포트 공개에 실패하면 Docker의 원인 메시지 뒤에 PowerShell 예외가 출력된다. [Windows Docker 시작 스크립트](../../../scripts/docker/windows/start.ps1)가 Compose 종료 코드 오류에서 `throw`를 호출할 때 PowerShell이 스크립트의 절대 경로, 줄 번호와 코드 위치를 표시한다.

## 확인 사례

Rancher Desktop/WSL에서 `DT_HMI_BIND_HOST=192.168.5.151`, `DT_HMI_PORT=8000`으로 시작했을 때 Docker가 `cannot assign requested address`를 반환했다. 이 주소는 Windows의 LAN 인터페이스에 할당돼 있었고, WSL Docker 엔진에서 바인딩할 수 없었다. 터미널에는 Docker 원인과 PowerShell 코드 위치가 함께 출력됐다.

## 해결 완료 기준

- 기본 실행 출력에는 실패 원인과 확인할 설정을 짧게 표시하고, 스크립트 내부 경로·줄 번호·코드 출력을 숨긴다.
- 시작 실패 시 0이 아닌 종료 코드를 반환하고, 상세 진단은 필요할 때 조회할 수 있다.
- 바인딩 불가와 포트 점유를 각각 재현해 안내와 종료 코드를 확인하고 정상 시작도 검증한다.

[TD 항목 목록](../README.md) · [Python 애플리케이션 시작 오류 DT-TD-001](TD-001-startup-error-output.md)
