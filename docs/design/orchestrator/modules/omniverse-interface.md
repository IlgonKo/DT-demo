# Omniverse Interface 사양

[Overall 사양](../architecture.md) · 기준일 2026-11-30

## UDP/JSON 연동 계약

DT Demo와 Omniverse는 UDP로 JSON 평문을 교환한다. M1에서는 Device Manager의 가상 장치 상태를 송신할 Omniverse의 IP·포트를 DT Demo에 설정한다. M3에서는 DT Demo에 충돌 수신용 로컬 포트를 설정하고 Omniverse에 충돌 송신용 DT Demo IP·포트를 설정한다. Omniverse 내부에서 ROS 2를 사용하는 경우 UDP/JSON 변환은 Omniverse 측에서 맡는다.

| 단계 | 방향 | 데이터 |
|---|---|---|
| M1 | DT Demo → Omniverse | 가상 X·Y·Z 위치 및 Loader1·Loader2의 센서·밸브 출력 |
| M3 | Omniverse → DT Demo | 충돌 검출·해소 결과. JSON 형식은 M3에서 정의 |
| M3 | DT Demo → Omniverse | 실제 장비의 Fault 발생·해제. JSON 형식은 M3에서 정의 |

M1에서는 수동 운전 중 X부터 Y·Z와 Loader1·Loader2까지 동작 추종을 검증한다. Loader 양단 센서가 OFF일 때 추정한 중간 위치는 시각화에 사용한다. M2에서는 Auto 운전 중 Follow를 회귀 검증한다.

## 상태 발행

- DT·Sync 모두 Soft ESC 모델을 통해 얻은 가상 피드백을 발행한다. 송신 패킷의 축 이름 `x`, `y`, `z`는 Device Manager의 `X`, `Y`, `Z`에 각각 대응하며 위치 단위는 m다.
- `Loader1`, `Loader2`의 Unload/Load 센서와 밸브 출력은 각각의 논리 신호로 전달한다. Omniverse는 수신한 이름과 신호를 모델의 기존 홈을 기준으로 USD 관절·Prim 및 I/O 표시 대상에 연결한다.
- 동일 피드백의 축·I/O는 같은 취득 시각을 사용한다. 원본 시각이 없으면 Orchestrator의 피드백 수신 시각을 사용한다.
- DT Demo는 Device Manager의 유효한 가상 피드백을 기본 50 ms 주기로 보낸다. 송신 주기는 설정할 수 있다.
- `DT_OMNIVERSE_HOST`와 `DT_OMNIVERSE_PORT`로 목적지를 설정하고 `DT_OMNIVERSE_PERIOD_MS`로 송신 주기를 변경한다. 현재 Motion Server의 `system/feedback`에는 취득 시각 필드가 없으므로 Orchestrator 수신 시각을 사용한다.

### DT Demo → Omniverse 상태 JSON

축과 Loader 상태는 같은 Omniverse 수신 포트로 각각 UDP 패킷 하나씩 보낸다. 두 패킷 모두 `op`은 `publish`이며, `topic`과 `type`으로 상태를 구분하고 `msg`에 값을 넣는다. `msg.header.stamp`는 피드백 취득 시각을 초와 나노초로 표현한다. M1은 논리 이름과 Omniverse의 기존 모델 매핑으로 장치를 찾으므로 두 패킷의 `msg.header.frame_id`는 빈 문자열로 둔다.

#### 축 상태 패킷

`topic`은 `/dt/virtual/joint_states`, `type`은 `sensor_msgs/msg/JointState`다. `name`과 `position`은 같은 인덱스로 대응한다. M1은 위치를 전송하며 `velocity`와 `effort`에는 빈 배열을 넣는다. [ROS 2 JointState 정의](https://github.com/ros2/common_interfaces/blob/jazzy/sensor_msgs/msg/JointState.msg)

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

#### Loader 상태 패킷

`topic`은 `/dt/virtual/io_states`, `type`은 `loader_state`다. 축 패킷과 같은 `header`와 `name` 형식을 쓴다. 네 신호 배열은 모두 `name`과 길이가 같고 같은 인덱스로 대응한다. `false`는 해당 센서 또는 밸브 출력이 OFF임을 뜻한다. 배열이 비어 있거나 길이가 맞지 않으면 유효하지 않은 패킷으로 처리한다.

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

## 상태 수신 복구 · M1

수신 패킷의 순서 판단, 유실 시 표시 및 수신 복구 후 최신 상태 추종은 Omniverse에서 처리한다. DT Demo의 UDP/JSON 송신은 Motion Server 명령·Heartbeat 처리를 막지 않도록 진행한다.

UDP 목적지를 설정한 경우 DT Demo가 시작되면 송신을 시작한다. HMI Diagnostics의 서비스 관리에서 실행 중 송신을 켜거나 끌 수 있다. 공통 프레임은 `송신 중`, `피드백 대기`, `송신 오류`, `송신 꺼짐`, `미설정`을 표시한다. `송신 중`은 DT Demo가 UDP 소켓에 패킷을 보낸 상태이며 수신 확인은 Omniverse에서 한다.

## 충돌 검출·해소 · M3

충돌 검출·해소는 Omniverse에서 구현하고 DT Demo로 전달한다. 충돌 JSON의 메시지 종류·필드, 충돌 대상 이름의 모델 매핑과 짧은 검출의 전달 방식은 M3에서 정의한다. Sync에서는 System Controller가 Motion Server를 통해 실축과 가상축의 정지를 요청하고 각각 확인한다. 실축 상태 이상은 M3에서 대응 DT 축으로 전달하며 대상 진단 항목을 연동 전에 확정한다.

유효한 충돌 검출은 System Controller의 모드별 공통 Stop·Fault로 연계한다. 유효한 해소는 작업자가 Fault를 해제할 수 있는 복구 조건에 포함한다. 충돌 감시 미수신과 무효 결과는 HMI에 감시 상태로 표시한다. 첫 M3 충돌 시험은 위치를 확인할 수 있는 가상 축과 Loader 끝단을 사용한다. [시스템 사양 §11](../../../specifications/DT_Demo_System_Specification.md#11-digital-twin-udpjson-인터페이스)

## 실제 장비 Fault 표시 · M3

DT Demo는 Motion Server가 보고한 실제 장비의 Fault를 Device Manager의 실제 장치 매핑과 논리 이름으로 식별해 Omniverse에 전달한다. Omniverse는 해당 DT 장치에 실제 장비의 Fault임을 표시한다. 실제 장비의 Fault 해제가 확인되면 표시를 갱신한다.

제어와 Fault Reset은 기존 Orchestrator·Motion Server 경로를 따른다. 표시 대상 Fault, JSON 필드와 구체적인 시각 표현은 M3에서 Omniverse 담당자와 정의한다. [M3 완료 기준](../../../planning/orchestrator-implementation-plan.md#96-m3-acceptance-criteria)
