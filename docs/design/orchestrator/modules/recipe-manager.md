# Recipe Manager 사양

[Overall 사양](../architecture.md) · 기준일 2026-12-17

## 저장 구조와 편집 정책

Recipe 간 대기시간은 Auto Setup의 `setup.json`에 `recipe_delay_s`로 저장한다. 0.0~10.0초를 0.1초 단위로 허용한다. 기존 설정에 필드가 없으면 1.0초를 적용한다. 각 포인트의 Dwell과 별개이며 개별 Recipe 파일에는 저장하지 않는다.

Recipe는 한 건당 JSON 파일 하나로 저장하며 저장 개수에 별도 상한을 두지 않는다. Auto Control에서 한 번에 선택할 수 있는 Recipe는 1~20개다. 각 포인트는 X·Y·Z축별 PP 속도 기본값을 사용하며, 해당 포인트에서 별도로 지정한 축의 속도만 변경한다. 가속도와 감속도는 각 드라이브의 기존 설정을 사용한다. Recipe에는 가감속 필드를 두지 않는다.

| 데이터 | 형식·의미 |
|---|---|
| 기본 정보 | Recipe 이름과 설명 |
| Loader 목표 | 각 점의 Loader1·Loader2에 각각 Load 또는 Unload를 지정 |
| 장치 참조 | X·Y·Z 등 논리 장치 이름 |
| 경유점 | P1~P10에 최대 10개 저장 |
| 사용 포인트 수 N | 사용자가 Recipe별로 1~10 지정. Auto는 P1부터 PN까지 실행 |
| 좌표 | 각 점의 X·Y·Z 목표 위치 |
| PP 속도 | 축별 기본값 및 경유점별 변경값 |
| Dwell | 해당 점의 모든 축과 두 Loader의 도달·정지 후 대기 시간 |

Recipe의 신규 생성, 편집·조회·검증, 저장 및 다른 이름으로 저장을 지원하고 선택된 각 Recipe의 마지막 저장본에 대한 읽기 전용 Snapshot을 Auto Controller에 제공한다. 편집·불러오기·저장은 Ready에서 허용한다. 직접 좌표 입력 오류와 S/W Limit 초과를 표시한다. 미저장 변경은 별도로 표시하고 Auto 실행에는 저장본을 사용한다.

Recipe별로 최대 10개 포인트를 저장한다. 사용자가 HMI에서 설정한 개수 N을 함께 저장한다. Auto Start 전에 P1~PN이 등록되어 있고 유효한지 확인한다. 사용 개수를 줄인 뒤에도 뒤쪽에 저장된 포인트를 보존한다. 포인트 역할과 좌표는 사용자가 정의한다.

초기 위치와 경유점은 각각 `"loaders": {"Loader1":"Load","Loader2":"Unload"}` 형식으로 두 목표를 저장한다. 두 값 모두 필수다. 이전 형식의 초기 위치는 두 대 모두 Unload로, Recipe는 기존 `loader` 한 대를 Load, 다른 한 대를 Unload로 각 점에 적용해 읽는다. 변환 결과는 명시적으로 저장할 때만 파일에 반영한다.

## 티칭

1. HMI에서 Recipe를 만들거나 불러와 티칭을 시작한다. 조작권을 가진 Pendant에서는 다축 PV에서만 ×로 저장된 Recipe를 선택하고 △를 1초 이상 눌러 티칭을 시작할 수 있다. Recipe 화면과 Manual Control을 오가도 편집 중인 Recipe와 선택 포인트를 유지한다.
2. HMI의 Jog 또는 **목표로 이동**(PP 절대위치 이동), Pendant의 다축 PV로 티칭 위치까지 이동한다. 이동 완료만으로 포인트를 변경하지 않는다.
3. 조작권을 가진 HMI에서 **현재 위치 등록**을 누르거나, 조작권을 가진 Pendant에서 ×로 포인트를 선택하고 △를 짧게 눌러 등록을 요청한다.
4. DT에서는 가상 장치, Sync에서는 실제 장치의 X·Y·Z 좌표와 두 Loader의 끝단을 한 번에 등록한다. 정지와 단일 끝단이 확인되지 않는 Loader가 있으면 좌표까지 포함해 등록을 거절하고 이전 값을 유지한다.
5. 등록값은 선택한 P1~P10 중 한 점의 좌표와 두 끝단에만 반영하고 기존 속도와 Dwell은 유지한다. 위치 등록이나 HMI의 티칭 종료만으로는 저장하지 않는다.
6. 티칭 중 조작권을 가진 다축 PV Pendant에서 △를 다시 1초 이상 누르면 현재 위치를 재등록하지 않고 저장한다. 저장 성공 시에만 티칭을 종료한다. HMI에서는 티칭 종료 후 Recipe 화면에서 저장할 수 있다. 두 경로 모두 Ready에서 같은 검증을 거쳐 편집 중인 Recipe 전체를 저장한다. 저장에 실패하면 기존 저장본과 미저장 편집 내용을 유지한다.

티칭 위치까지의 이동은 [Manual Controller](manual-controller.md)가 수행한다. 경유점 이동과 Dwell은 [Auto Controller](auto-controller.md)가 실행한다. 실행 시 프로젝트의 `auto-data/`에서 공통 초기 위치와 속도(`setup.json`), 저장 Recipe(`recipe-<이름 해시>.json`)를 불러온다. Docker에서는 `auto-data` 볼륨을 `/app/auto-data`에 연결한다. 파일은 임시 파일에 쓴 뒤 교체한다. Recipe의 `count`는 사용 점 수, `speeds`는 기본 축별 속도다. `points`의 각 점은 `position`(mm), `speeds`(mm/s, 축별 생략 가능), `dwell`(초)을 저장한다. 저장 시 현재 모드의 대상 축별 S/W Limit을 확인하고 Auto 시작 시 다시 확인한다. [시스템 사양 §7](../../../specifications/DT_Demo_System_Specification.md#7-teaching-및-recipe)
