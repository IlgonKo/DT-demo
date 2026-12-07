const find = (id) => document.getElementById(id);
const names = ['X', 'Y', 'Z'];
const receivedTime = new Intl.DateTimeFormat('ko-KR', {timeStyle: 'medium', hour12: false});
const rows = new Map();
const loaderCards = new Map();
const endpoints = {initial: 'Unload', opposite: 'Load'};
const stopLabels = {pending: '확인 중', confirmed: '확인됨', unconfirmed: '미확인'};
const pendantModes = {Single: '단축 Jog', Multi: '다축 PV', Alignment: 'State Alignment', ParameterSync: 'Parameter Sync'};
const copyDirections = {physical: '실제 → 가상', virtual: '가상 → 실제'};
const speedFormat = new Intl.NumberFormat('ko-KR', {maximumFractionDigits: 4});
let snapshot;
let lastFrame = 0;
let lastReceivedAt;
let lastServerNotice;
let fresh = false;
let hold;
let renderedSetup;
let renderedSetupOperation;
let parameterEditor;
let parameterRequestPending = false;
let disconnectedComparisonId;
let renderedDiagnostics;
let omniversePending = false;
let pendantPair;
let events = [];
let renderedEvents;
const pages = ['manual-control', 'device-setup', 'diagnostics'];

for (const name of names) {
  const row = document.createElement('tr');
  row.setAttribute('role', 'row');
  row.innerHTML = `<th class="axis-name" scope="row" role="rowheader"><label><input class="selected" type="checkbox" aria-label="${name} 선택"> ${name}</label></th>
    <td class="pos" data-label="위치 (mm)" role="cell">—</td>
    <td class="vel" data-label="현재 속도 (mm/s)" role="cell">—</td>
    <td class="status" role="cell">—</td>
    <td class="goal" data-label="PP 목표 (mm)" role="cell"><input class="target" aria-label="${name} 목표 위치" type="number" step="any"></td>
    <td class="pp-speed" data-label="PP 속도 (mm/s)" role="cell"><input class="target" aria-label="${name} PP 속도 (mm/s)" type="number" step="any" readonly></td>
    <td class="axis-actions" role="cell"><div class="actions"><button type="button" data-motion="enable" disabled>On</button>
    <button type="button" data-motion="disable" disabled>Off</button>
    <button type="button" data-motion="home" disabled>Home</button>
    <button type="button" data-jog="negative" disabled>Jog −</button>
    <button type="button" data-jog="positive" disabled>Jog +</button></div></td>`;
  find('axes').append(row);
  rows.set(name, row);
  row.querySelector('.selected').onchange = render;
  row.querySelector('.target').oninput = render;
  row.querySelector('.pp-speed input').oninput = render;
  for (const button of row.querySelectorAll('[data-motion]')) {
    button.onclick = () => send(button.dataset.motion, {axes: [name]});
  }
  for (const button of row.querySelectorAll('[data-jog]')) {
    button.addEventListener('pointerdown', (event) => {
      if (event.button !== 0) return;
      button.setPointerCapture(event.pointerId);
      startJog(name, button.dataset.jog);
    });
    for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      button.addEventListener(event, release);
    }
    button.addEventListener('keydown', (event) => {
      if ([' ', 'Enter'].includes(event.key)) {
        event.preventDefault();
        if (!event.repeat) startJog(name, button.dataset.jog);
      }
    });
    button.addEventListener('keyup', release);
  }
}

async function post(path, body) {
  const response = await fetch(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
  });
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.reason || '잘못된 요청');
}

async function send(action, fields = {}) {
  try {
    await post('/api/command', {action, ...fields});
    find('notice').textContent = '요청 접수';
    return true;
  } catch (error) {
    find('notice').textContent = error instanceof TypeError ? '접수 여부 미확인' : error.message;
    return false;
  }
}

function showPage() {
  const requested = location.hash.slice(1);
  const page = pages.includes(requested) ? requested : 'manual-control';
  if (page !== 'manual-control') release();
  for (const id of pages) find(id).hidden = id !== page;
  document.querySelectorAll('.views a').forEach((link) => {
    if (link.hash === `#${page}`) {
      link.setAttribute('aria-current', 'page');
    } else {
      link.removeAttribute('aria-current');
    }
  });
  render();
  window.scrollTo(0, 0);
}

function endpointText(feedback) {
  if (!feedback) return '피드백 없음';
  if (feedback.initial_sensor && feedback.opposite_sensor) return '양단 센서 동시 ON';
  return endpoints[feedback.endpoint] || '끝단 미감지';
}

function loaderReady(loader) {
  return loader?.endpoint_hold_verified && loader.feedback && !loader.feedback.conflicting;
}

function renderLoaders(loaders, sync, allowed, ready) {
  const loaderNames = Object.keys(loaders);
  const selection = find('pendant-loader');
  if (Array.from(selection.options, (option) => option.value).join('\0') !== loaderNames.join('\0')) {
    selection.replaceChildren(...loaderNames.map((name) => new Option(name, name)));
  }
  selection.value = snapshot.pendant_loader ?? loaderNames[0] ?? '';
  selection.disabled = !ready;
  find('pendant-loader-field').hidden = loaderNames.length < 2;
  for (const [name, card] of loaderCards) {
    if (!Object.hasOwn(loaders, name)) {
      card.remove();
      loaderCards.delete(name);
    }
  }
  find('loader-panel').hidden = !loaderNames.length;
  for (const [name, loader] of Object.entries(loaders)) {
    let card = loaderCards.get(name);
    if (!card) {
      card = find('loader-card').content.firstElementChild.cloneNode(true);
      card.querySelector('h3').textContent = name;
      for (const button of card.querySelectorAll('[data-loader]')) {
        button.onclick = () => send('loader', {loader_name: name, loader_direction: button.dataset.loader});
      }
      loaderCards.set(name, card);
      find('loader-cards').append(card);
    }
    const feedback = loader.virtual?.feedback;
    for (const signal of card.querySelectorAll('[data-signal]')) {
      signal.textContent = feedback ? (feedback[signal.dataset.signal] ? 'ON' : 'OFF') : '—';
    }
    card.querySelector('.loader-endpoint').textContent = endpointText(feedback);
    card.querySelector('.loader-stop').textContent = stopLabels[loader.virtual?.stop_confirmation] || '요청 없음';
    const physical = card.querySelector('.physical-loader');
    physical.hidden = !sync;
    if (sync) {
      physical.textContent = `실제 ${name} ${endpointText(loader.physical?.feedback)} · 공통 Stop ${stopLabels[loader.physical?.stop_confirmation] || '요청 없음'}`;
    }
    for (const button of card.querySelectorAll('[data-loader]')) {
      button.disabled = !allowed || !loaderReady(loader.virtual) || (sync && !loaderReady(loader.physical));
    }
  }
}

function description(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

function showTone(node, value, tone) {
  if (node.textContent !== value) node.textContent = value;
  node.dataset.tone = tone;
}

function pill(value, tone) {
  const node = description('span', value, 'state-pill');
  node.dataset.tone = tone;
  return node;
}

function renderReasons(id, reasons) {
  const list = find(id);
  const key = JSON.stringify(reasons);
  if (list.dataset.reasons !== key) {
    list.dataset.reasons = key;
    list.replaceChildren(...reasons.map((reason) => description('li', reason)));
  }
  list.hidden = !reasons.length;
}

function feedbackCell(label) {
  const cell = document.createElement('td');
  cell.dataset.label = label;
  cell.setAttribute('role', 'cell');
  return cell;
}

function deviceRow(label, ...cells) {
  const row = document.createElement('tr');
  row.setAttribute('role', 'row');
  const name = description('th', label);
  name.scope = 'row';
  name.setAttribute('role', 'rowheader');
  row.append(name, ...cells);
  return row;
}

function setupDeviceCell(device, side, position) {
  const target = device[side];
  const mapping = target?.mapping;
  const cell = feedbackCell(side === 'virtual' ? '가상 매핑' : '실제 매핑');
  if (!mapping) {
    cell.append(pill('미등록', 'muted'));
    return cell;
  }
  if (device.kind === 'axis') {
    cell.append(description('p', 'Axis Index ' + mapping.axis_index, 'mapping-name'));
  } else {
    cell.append(
      description('p', mapping.io, 'mapping-name'),
      description('p', 'DI 슬롯 ' + mapping.input_slot + ' · Unload ' + mapping.initial_sensor + ' / Load ' + mapping.opposite_sensor, 'setup-address'),
      description('p', 'DO 슬롯 ' + mapping.output_slot + ' · Unload ' + mapping.initial_output + ' / Load ' + mapping.opposite_output, 'setup-address'),
    );
  }
  const state = document.createElement('div');
  state.className = 'feedback-meta';
  if (target.feedback_valid) {
    const motion = target.stopped ? '정지' : (device.kind === 'axis' ? '이동 중' : '정지 미확인');
    state.append(pill('피드백 유효', 'good'));
    if (device.kind !== 'loader' || !target.fault) {
      state.append(pill(motion, target.stopped ? 'muted' : 'warning'));
      if (device.kind === 'loader' && target.stopped && target.endpoint !== undefined) {
        state.append(pill(endpoints[target.endpoint] || '끝단 미감지', 'muted'));
      }
    }
    if (target.fault) state.append(pill(target.fault, 'error'));
    if (position) state.append(pill(position, 'muted'));
  } else {
    state.append(pill('피드백 미확인', 'warning'));
  }
  cell.append(state);
  return cell;
}

function renderDeviceSetup(setup, sync) {
  const positions = Object.fromEntries(names.map((name) => [name, ['physical', 'virtual'].map((side) => {
    const position = snapshot[side]?.[name]?.position;
    return Number.isFinite(position) ? position.toFixed(3) + ' mm' : null;
  })]));
  const key = JSON.stringify([setup, sync, fresh, positions]);
  if (key === renderedSetup) return;
  renderedSetup = key;
  const reasons = !fresh ? ['최신 상태 수신 필요']
    : !setup ? ['Device Setup 상태를 받지 못했습니다.']
    : sync ? [] : setup.sync_blockers;
  find('setup-stale').hidden = fresh;
  showTone(find('setup-sync-status'), reasons.length ? 'Sync 전환 차단'
    : sync ? 'Sync 적용 중' : 'Sync 전환 가능', reasons.length ? 'warning' : 'good');
  renderReasons('setup-sync-reasons', reasons);
  const devices = setup?.devices ?? [];
  find('setup-empty').hidden = devices.length > 0;
  find('setup-devices').replaceChildren(...devices.map((device) => {
    const [physical, virtual] = device.kind === 'axis' ? positions[device.name] ?? [] : [];
    return deviceRow(device.name, setupDeviceCell(device, 'physical', physical),
      setupDeviceCell(device, 'virtual', virtual));
  }));
}

const setupActions = {
  alignment: {button: 'state-alignment', group: 'alignment'},
  parameter_compare: {button: 'parameter-compare', group: 'parameter'},
  parameter_apply: {button: 'parameter-apply', group: 'parameter'},
  parameter_edit: {group: 'parameter'},
  parameter_save: {button: 'parameter-save', group: 'parameter'},
  pdo_compare: {button: 'pdo-compare', group: 'pdo'},
};
const setupGroups = ['alignment', 'parameter', 'pdo'];
const setupFields = ['setup-axis', 'setup-direction', 'setup-save-side', 'setup-pdo-axis', 'setup-pdo-direction'];
const parameterLabels = {
  positive_velocity_limit: '정방향 최고속도', negative_velocity_limit: '역방향 최고속도',
  profile_acceleration: 'PP 가속도', profile_deceleration: 'PP 감속도',
  negative_limit: 'S/W 하한', positive_limit: 'S/W 상한',
  jog_low_velocity: 'Jog Low 속도', jog_high_velocity: 'Jog High 속도',
};
const sideLabels = {virtual: '가상', physical: '실제'};
const parameterSides = ['physical', 'virtual'];
const parameterFormat = new Intl.NumberFormat('ko-KR', {
  useGrouping: false, minimumFractionDigits: 2, maximumFractionDigits: 2,
});

function setupTable(headings, rows) {
  const table = document.createElement('table');
  const head = table.createTHead().insertRow();
  for (const label of headings) {
    const cell = description('th', label);
    cell.scope = 'col';
    head.append(cell);
  }
  const body = table.createTBody();
  for (const values of rows) {
    const [label, ...columns] = values;
    const row = body.insertRow();
    const title = description('th', label);
    title.scope = 'row';
    row.append(title);
    for (const value of columns) row.insertCell().append(value);
  }
  return table;
}

function pdoEntries(entries) {
  const list = document.createElement('ul');
  for (const entry of entries) {
    list.append(description('li', entry.assignment + ' · ' + entry.bits + ' bit · ' + entry.mapping.join(', ')));
  }
  return entries.length ? list : document.createTextNode('Assignment 없음');
}

function parameterReadback(preview, side) {
  const column = side === preview.source_side ? 'source' : 'target';
  return {values: preview[column], units: preview[column + '_units']};
}

function parameterInputValue(input) {
  const value = input.valueAsNumber;
  return Number.isFinite(value) ? Number(parameterFormat.format(value)) : value;
}

function parameterChanged(input) {
  return !input.hidden && parameterInputValue(input) !== Number(input.defaultValue);
}

function parameterDirty(side) {
  return Boolean(parameterEditor && Object.values(parameterEditor.fields[side])
    .some(({input}) => parameterChanged(input)));
}

function createParameterEditor(preview) {
  const fields = {physical: {}, virtual: {}};
  const rows = Object.entries(parameterLabels).map(([key, label]) => [
    label, ...parameterSides.map((side) => {
      const cell = document.createElement('div');
      cell.className = 'parameter-value';
      const current = document.createElement('output');
      const input = document.createElement('input');
      input.className = 'target';
      input.type = 'number';
      input.step = '0.01';
      input.setAttribute('aria-label', `${preview.axis} ${sideLabels[side]} ${label} 수정값`);
      input.oninput = render;
      input.onblur = () => {
        if (Number.isFinite(input.valueAsNumber)) input.value = parameterFormat.format(input.valueAsNumber);
        render();
      };
      fields[side][key] = {current, input};
      cell.append(current, input);
      return cell;
    }),
  ]);
  const table = setupTable([preview.axis, '실제 값 및 수정', '가상 값 및 수정'], rows);
  table.className = 'parameter-values';
  find('setup-parameter-result').replaceChildren(table);
  return {fields, preview, revisions: {}};
}

function renderParameterEditor(setup, axis, direction, available) {
  const preview = setup?.parameter_preview;
  const output = find('setup-parameter-result');
  const visible = preview?.comparison_id && preview.axis === axis;
  const usable = visible && preview.comparison_id !== disconnectedComparisonId;
  if (visible && parameterEditor?.preview.comparison_id !== preview.comparison_id) {
    parameterEditor = createParameterEditor(preview);
  }
  output.hidden = !visible;
  find('parameter-edit-actions').hidden = !visible;
  for (const side of parameterSides) {
    const button = find(`parameter-edit-${side}`);
    button.disabled = true;
    if (!visible) continue;
    parameterEditor.preview = preview;
    const {values, units} = parameterReadback(preview, side);
    const blockers = setup.axis_blockers?.[axis]?.[side];
    const editable = usable && blockers?.length === 0 && Object.keys(parameterLabels).every((key) =>
      Number.isFinite(values[key]) && units[key]);
    const revision = preview.revisions[side];
    const refresh = parameterEditor.revisions[side] !== revision;
    for (const [key, {current, input}] of Object.entries(parameterEditor.fields[side])) {
      const valid = Number.isFinite(values[key]) && Boolean(units[key]);
      if (refresh) {
        const displayValue = valid ? parameterFormat.format(values[key]) : '';
        current.textContent = valid ? `${displayValue} ${units[key]}` : '—';
        input.defaultValue = displayValue;
        input.value = displayValue;
        input.hidden = !valid;
      }
      input.readOnly = !editable || !available;
    }
    parameterEditor.revisions[side] = revision;
    button.disabled = !available || !editable || !parameterDirty(side) ||
      Object.values(parameterEditor.fields[side]).some(({input}) => !Number.isFinite(input.valueAsNumber));
  }
  const dirty = visible && parameterSides.some(parameterDirty);
  renderReasons('setup-parameter-issues', visible ? [
    ...(preview.issues ?? []),
    ...(!usable ? ['연결 복구 후 파라미터를 다시 비교하세요.'] : []),
    ...(dirty && usable ? ['미적용 수정값이 있어 비교값 복사가 차단됩니다.'] : []),
  ] : []);
  find('parameter-apply').disabled = find('parameter-compare').disabled || !usable ||
    preview.source_side !== direction || Boolean(preview.issues?.length) || dirty;
}

function renderSetupOperation(setup, ready) {
  const axis = find('setup-axis').value;
  const direction = find('setup-direction').value;
  const saveSide = find('setup-save-side').value;
  const operation = setup?.operation;
  const result = operation?.result;
  const pair = setup?.axis_blockers?.[axis]?.pair;
  const save = setup?.axis_blockers?.[axis]?.[saveSide];
  const pdo = setup?.axis_blockers?.[find('setup-pdo-axis').value]?.pair;
  const alignment = setup?.alignment_blockers;
  const available = ready && snapshot.authority && !parameterRequestPending;
  find('parameter-compare').disabled = !available || !pair || Boolean(pair.length);
  renderParameterEditor(setup, axis, direction, available);
  find('parameter-save').disabled = !available || !save || Boolean(save.length);
  find('pdo-compare').disabled = !available || !pdo || Boolean(pdo.length);
  find('state-alignment').disabled = !available || !alignment || Boolean(alignment.length);
  for (const id of setupFields) find(id).disabled = operation?.phase === 'running';
  const commonReasons = !fresh ? ['최신 상태 수신 필요']
    : !available ? [snapshot.authority ? 'Ready 상태에서 요청할 수 있습니다.' : 'Motion Server 연결과 제어권이 필요합니다.']
    : null;
  const groupReasons = {alignment, parameter: pair && save ? [...new Set([...pair, ...save])] : null, pdo};
  const activeGroup = setupActions[operation?.action]?.group;
  for (const group of setupGroups) {
    const reasons = group === activeGroup && operation.phase === 'running' ? []
      : commonReasons ?? groupReasons[group] ?? ['설정 작업 상태를 받지 못했습니다.'];
    renderReasons(`setup-${group}-blockers`, reasons);
  }

  const key = JSON.stringify(operation);
  if (key === renderedSetupOperation) return;
  renderedSetupOperation = key;
  for (const group of setupGroups) {
    const active = group === activeGroup;
    const state = find(`setup-${group}-state`);
    state.hidden = !active;
    if (active) {
      find(`setup-${group}-feedback`).textContent = '';
      showTone(state, operation.detail, {running: 'warning', failed: 'error', complete: 'good'}[operation.phase]);
    }
    if (group !== 'parameter') {
      const output = find(`setup-${group}-result`);
      output.hidden = !active || !result;
      output.replaceChildren();
    }
  }
  if (!activeGroup || !result || activeGroup === 'parameter') return;
  const output = find(`setup-${activeGroup}-result`);
  if (operation.action === 'alignment') {
    output.append(setupTable(['대상', '정렬 결과'], [
      ...Object.entries(result.axis_positions).map(([name, value]) => [name, value.toFixed(3) + ' mm']),
      ...Object.entries(result.loader_endpoints).map(([name, endpoint]) => [name, endpoints[endpoint]]),
    ]));
    return;
  }
  const from = sideLabels[result.source_side];
  const to = sideLabels[result.source_side === 'physical' ? 'virtual' : 'physical'];
  const headings = [result.axis, '원본 · ' + from, '대상 · ' + to];
  output.append(setupTable(headings, ['RxPDO', 'TxPDO'].map((name) =>
    [name, pdoEntries(result.source[name]), pdoEntries(result.target[name])])));
}

function renderPendantStatus(ready) {
  const mode = snapshot.pendant_mode;
  const status = find('pendant-status');
  find('pendant-mode').value = mode;
  find('pendant-axis').value = snapshot.pendant_axis;
  find('pendant-mode').disabled = !ready || (snapshot.source === 'Pendant' &&
    snapshot.pendant_connected && snapshot.pendant_input_neutral === false);
  find('pendant-axis').disabled = !ready || mode !== 'Single';
  status.hidden = !snapshot.pendant_connected && snapshot.source !== 'Pendant';
  const text = [pendantModes[mode]];
  if (mode === 'Multi' && Number.isFinite(snapshot.pendant_pv_max_speed)) {
    text.push(speedFormat.format(snapshot.pendant_pv_scale * 100) + '%',
      '축당 최대 요청 ' + speedFormat.format(snapshot.pendant_pv_max_speed) + ' mm/s');
  }
  if (mode === 'ParameterSync') {
    const axis = snapshot.pendant_parameter_axis;
    const side = snapshot.pendant_parameter_side;
    text.push(axis, copyDirections[side]);
    const key = snapshot.source === 'Pendant' && axis && side ? axis + ':' + side : null;
    if (key && key !== pendantPair) {
      find('setup-axis').value = axis;
      find('setup-direction').value = side;
    }
    pendantPair = key;
  } else {
    pendantPair = null;
  }
  const operation = snapshot.device_setup?.operation;
  if ((mode === 'Alignment' && operation?.action === 'alignment') ||
      (mode === 'ParameterSync' && ['parameter_compare', 'parameter_apply'].includes(operation?.action))) {
    text.push(operation.detail);
  }
  status.textContent = text.filter(Boolean).join(' · ');
}

function axisDiagnostic(label, axis) {
  const cell = feedbackCell(label);
  if (!axis) {
    cell.append(description('span', '피드백 없음', 'empty-state'));
    return cell;
  }
  const reading = document.createElement('div');
  reading.className = 'feedback-reading';
  reading.append(
    description('p', axis.position.toFixed(3) + ' mm', 'position-value'),
    description('p', axis.velocity.toFixed(3) + ' mm/s', 'velocity-value'),
  );
  const meta = document.createElement('div');
  meta.className = 'feedback-meta';
  meta.append(pill(axis.enabled ? 'Servo On' : 'Servo Off', axis.enabled ? 'good' : 'muted'),
    pill(axis.moving ? '이동 중' : '정지', axis.moving ? 'warning' : 'muted'));
  if (axis.statusword & 0x08) meta.append(pill('축 Fault', 'error'));
  cell.append(reading, meta);
  return cell;
}

function loaderDiagnostic(label, loader) {
  const cell = feedbackCell(label);
  const feedback = loader?.feedback;
  if (!feedback) {
    cell.append(description('span', '피드백 없음', 'empty-state'));
    return cell;
  }
  const signal = (value) => value ? 'ON' : 'OFF';
  const reading = document.createElement('div');
  reading.className = 'feedback-reading';
  reading.append(description('p', endpointText(feedback), feedback.conflicting ? 'attention' : 'mapping-name'));
  const confirmation = stopLabels[loader.stop_confirmation];
  if (confirmation) {
    reading.append(pill('공통 Stop ' + confirmation,
      loader.stop_confirmation === 'confirmed' ? 'good' : 'warning'));
  }
  cell.append(
    reading,
    description('p', 'DI · Unload ' + signal(feedback.initial_sensor) + ' / Load ' + signal(feedback.opposite_sensor), 'setup-address'),
    description('p', 'DO · Unload ' + signal(feedback.initial_output) + ' / Load ' + signal(feedback.opposite_output), 'setup-address'),
  );
  return cell;
}

function renderDiagnostics(loaders) {
  if (find('diagnostics').hidden) return;
  const diagnostics = snapshot.diagnostics;
  find('diagnostics-stale').hidden = fresh;
  showTone(find('diagnostic-fault'), snapshot.fault || (!fresh ? '최신 상태 수신 필요' : 'Fault 없음'),
    snapshot.fault ? 'error' : fresh ? 'good' : 'warning');
  renderReasons('diagnostic-stop', (snapshot.stop_unconfirmed ?? []).map((name) => '정지 미확인 · ' + name));
  const serverHealthy = diagnostics?.server_initialized && diagnostics.runtime_state === 'normal';
  const serverStatus = !snapshot.connected ? '연결 끊김' : !diagnostics ? '미확인'
    : !diagnostics.server_initialized ? '초기화 확인 중'
    : serverHealthy ? '정상' : diagnostics.runtime_state || '운전 상태 미확인';
  showTone(find('service-server'), serverStatus, fresh && serverHealthy && snapshot.connected ? 'good' : 'warning');
  const busValid = fresh && snapshot.process_data_valid;
  showTone(find('service-bus'), busValid ? '유효' : '미확인', busValid ? 'good' : 'warning');
  const servoOn = diagnostics?.servo_on_indices;
  showTone(find('service-servo'), !busValid || !servoOn ? '미확인'
    : servoOn.length ? 'On · Axis ' + servoOn.join(', ') : '전체 Off',
  !busValid || !servoOn || servoOn.length ? 'warning' : 'good');
  const restart = diagnostics?.restart;
  find('service-restart-state').hidden = !restart;
  if (restart) showTone(find('service-restart-state'), restart.detail,
    restart.phase === 'failed' ? 'error' : restart.phase === 'complete' ? 'good' : 'warning');
  const issues = !fresh ? ['최신 HMI 상태 수신 필요']
    : diagnostics?.restart_blockers ?? ['서비스 상태를 받지 못했습니다.'];
  const restartButton = find('server-restart');
  restartButton.textContent = diagnostics?.restart_recovery ? 'Motion Server 복구 재시작' : 'Motion Server 재시작';
  restartButton.disabled = issues.length !== 0;
  renderReasons('service-restart-blocker', issues);
  renderEvents();

  const key = JSON.stringify([snapshot.physical, snapshot.virtual, loaders]);
  if (key === renderedDiagnostics) return;
  renderedDiagnostics = key;
  find('diagnostics-axes-empty').hidden = names.some((name) => snapshot.virtual[name] || snapshot.physical[name]);
  find('diagnostics-axes').replaceChildren(...names.map((name) => {
    const physical = snapshot.physical[name];
    const virtual = snapshot.virtual[name];
    const difference = feedbackCell('위치 차이 (실제 − 가상)');
    const delta = physical && virtual ? (physical.position - virtual.position).toFixed(3) + ' mm' : '—';
    difference.append(description('span', delta, 'position-delta'));
    return deviceRow(name, axisDiagnostic('실제', physical), axisDiagnostic('가상', virtual), difference);
  }));
  const loaderEntries = Object.entries(loaders);
  find('diagnostics-loaders-empty').hidden = loaderEntries.some(([, loader]) =>
    loader.physical?.feedback || loader.virtual?.feedback);
  find('diagnostics-loaders').replaceChildren(...loaderEntries.map(([name, loader]) =>
    deviceRow(name, loaderDiagnostic('실제', loader.physical), loaderDiagnostic('가상', loader.virtual))));
}

function renderOmniverse() {
  const service = snapshot?.omniverse;
  const statuses = {
    sending: ['송신 중', 'good'], waiting: ['피드백 대기', 'warning'],
    error: ['송신 오류', 'error'], off: ['송신 꺼짐', 'muted'], unconfigured: ['미설정', 'muted'],
  };
  const [status, tone] = (fresh && statuses[service?.state]) || ['미확인', 'warning'];
  showTone(find('omniverse-status'), status, tone);
  showTone(find('service-omniverse-status'), status, tone);
  const host = service?.host;
  find('service-omniverse-destination').textContent = host
    ? (host.includes(':') ? `[${host}]:${service.port}` : `${host}:${service.port}`) : '—';
  const button = find('omniverse-toggle');
  button.textContent = service?.enabled ? 'Omniverse 송신 끄기' : 'Omniverse 송신 켜기';
  button.disabled = !fresh || !host || omniversePending;
}

function recordEvent(title, detail) {
  events = [{time: Date.now(), title, detail}, ...events].slice(0, 6);
}

function observeSnapshot(previous, next) {
  if (!previous || !fresh) recordEvent(previous ? 'HMI 상태 갱신 재개' : 'HMI 상태 수신 시작');
  if (previous?.connected !== next.connected) {
    recordEvent(next.connected ? 'Motion Server 연결' : 'Motion Server 단절');
  }
  if (previous && previous.authority !== next.authority) {
    recordEvent(next.authority ? '제어권 획득' : '제어권 해제');
  }
  if (next.fault !== previous?.fault) {
    if (next.fault) recordEvent('Fault 발생', next.fault);
    else if (previous?.fault) recordEvent('Fault 해제');
  }
  if (next.activity === 'initialize' && previous?.activity !== 'initialize') {
    recordEvent('초기화 시작');
  } else if (previous?.activity === 'initialize' && next.activity !== 'initialize') {
    recordEvent('초기화 종료', next.fault || next.notice);
  }
  const restart = next.diagnostics?.restart;
  if (restart && restart.phase !== previous?.diagnostics?.restart?.phase) {
    recordEvent('Motion Server 재시작', restart.detail);
  }
}

function renderEvents() {
  if (renderedEvents === events) return;
  renderedEvents = events;
  const list = find('diagnostic-events');
  list.hidden = !events.length;
  find('diagnostic-events-empty').hidden = Boolean(events.length);
  list.replaceChildren(...events.map(({time, title, detail}) => {
    const item = document.createElement('li');
    const timestamp = description('time', receivedTime.format(time));
    timestamp.dateTime = new Date(time).toISOString();
    const event = document.createElement('div');
    event.append(description('strong', title));
    if (detail) event.append(description('p', detail));
    item.append(timestamp, event);
    return item;
  }));
}

function render() {
  if (!snapshot) return;
  const hmi = snapshot.source === 'HMI';
  const sync = snapshot.target_mode === 'Sync';
  const ready = fresh && snapshot.connected && snapshot.state === 'Ready' && !snapshot.activity;
  const hasPpSpeeds = Number.isFinite(snapshot.pp_default_speed_mm_s);
  const allowed = ready && hmi && snapshot.authority;
  showTone(find('connection'), snapshot.connected ? '연결' : '단절', fresh && snapshot.connected ? 'good' : 'warning');
  showTone(find('hmi-stream'), fresh ? '정상' : '중단 · ' + receivedTime.format(lastReceivedAt), fresh ? 'good' : 'warning');
  find('state').textContent = snapshot.state;
  find('state').dataset.state = snapshot.state;
  find('operation-mode').textContent = snapshot.operation_mode;
  for (const button of document.querySelectorAll('[data-target-mode]')) {
    button.disabled = !ready;
    button.setAttribute('aria-pressed', String(button.dataset.targetMode === snapshot.target_mode));
  }
  find('axis-heading').textContent = sync ? '실제·가상 축' : '가상 축';
  find('authority').textContent = snapshot.authority ? '보유' : '없음';
  showTone(find('pendant'), snapshot.pendant_connected ? '연결' : '연결 안 됨',
    fresh && snapshot.pendant_connected ? 'good' : 'warning');
  renderOmniverse();
  showTone(find('fault'), snapshot.fault || '', 'error');
  find('system-summary').hidden = fresh && Boolean(snapshot.fault);
  showTone(find('system-summary'), fresh ? 'Fault 없음' : '상태 갱신 중단', fresh ? 'good' : 'warning');
  if (snapshot.notice && snapshot.notice !== lastServerNotice) {
    find('notice').textContent = snapshot.notice;
  }
  lastServerNotice = snapshot.notice;
  renderPendantStatus(ready);
  const entries = Object.entries(snapshot.pv);
  find('pv').hidden = !entries.length;
  find('pv').textContent = entries.map(([name, s]) =>
    name + ' PV ' + s.requested.toFixed(1) + ' → ' + s.commanded.toFixed(1) + ' mm/s').join(' · ');

  for (const [name, row] of rows) {
    const ppSpeed = row.querySelector('.pp-speed input');
    ppSpeed.readOnly = !hasPpSpeeds;
    if (hasPpSpeeds && !ppSpeed.dataset.initialized) {
      ppSpeed.value = String(snapshot.pp_default_speed_mm_s);
      ppSpeed.dataset.initialized = 'true';
    }
    const virtual = snapshot.virtual[name];
    const physical = snapshot.physical[name];
    const format = (axis, value) => axis ? value(axis) : '—';
    const compare = (value) => sync
      ? `실제 ${format(physical, value)} / 가상 ${format(virtual, value)}` : format(virtual, value);
    row.querySelector('.pos').textContent = compare((axis) => axis.position.toFixed(3));
    row.querySelector('.vel').textContent = compare((axis) => axis.velocity.toFixed(3));
    row.querySelector('.status').textContent = compare((axis) =>
      (axis.enabled ? 'On' : 'Off') + (axis.moving ? ' · 이동' : ' · 정지'));
    const hasFeedback = virtual && (!sync || physical);
    const enabled = virtual?.enabled && (!sync || physical?.enabled);
    for (const button of row.querySelectorAll('[data-motion]')) {
      button.disabled = !allowed || !hasFeedback || (button.dataset.motion === 'home' && !enabled);
    }
    for (const button of row.querySelectorAll('[data-jog]')) {
      button.disabled = !hold && (!allowed || !enabled);
    }
  }
  const loaders = snapshot.loaders ?? (snapshot.loader ? {
    Loader: {virtual: snapshot.loader, physical: snapshot.physical_loader},
  } : {});
  renderLoaders(loaders, sync, allowed, ready && ['Single', 'Multi'].includes(snapshot.pendant_mode));
  renderDiagnostics(loaders);
  if (!find('device-setup').hidden) {
    renderDeviceSetup(snapshot.device_setup, sync);
    renderSetupOperation(snapshot.device_setup, ready);
  }
  const selection = selectedTargets();
  find('pp-speed-hint').hidden = !fresh || !snapshot.connected || hasPpSpeeds;
  find('pp').disabled = !allowed || !hasPpSpeeds || !selection.length ||
    selection.some(({name, position, speed}) => !snapshot.virtual[name]?.enabled
      || (sync && !snapshot.physical[name]?.enabled) || !Number.isFinite(position)
      || !Number.isFinite(speed) || speed <= 0);
  find('enable-all').disabled = !allowed ||
    names.some((name) => !snapshot.virtual[name] || (sync && !snapshot.physical[name]));
  for (const button of document.querySelectorAll('[data-source]')) {
    button.disabled = !ready;
    button.setAttribute('aria-pressed', String(button.dataset.source === snapshot.source));
  }
  const changeAuthority = fresh && snapshot.connected && !snapshot.activity &&
    ['Ready', 'Fault'].includes(snapshot.state);
  find('claim').disabled = !changeAuthority || snapshot.authority;
  find('release').disabled = !changeAuthority || !snapshot.authority;
  find('claim').hidden = snapshot.authority;
  find('release').hidden = !snapshot.authority;
  find('initialize').disabled = !fresh ||
    ['initialize', 'restart_server', 'restart_server_recovery'].includes(snapshot.activity);
  find('recover').disabled = !fresh || snapshot.state !== 'Fault' || Boolean(snapshot.activity);
}

function selectedTargets() {
  return [...rows].filter(([, row]) => row.querySelector('.selected').checked)
    .map(([name, row]) => ({
      name, position: row.querySelector('.goal input').valueAsNumber,
      speed: row.querySelector('.pp-speed input').valueAsNumber,
    }));
}

function connect() {
  const socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/api/state');
  socket.onmessage = ({data}) => {
    const next = JSON.parse(data);
    observeSnapshot(snapshot, next);
    snapshot = next;
    lastFrame = performance.now();
    lastReceivedAt = Date.now();
    fresh = true;
    if (hold && (!snapshot.connected || snapshot.state === 'Fault' || snapshot.activity === 'initialize')) {
      release();
    }
    render();
  };
  socket.onclose = () => {
    interruptStateUpdates();
    setTimeout(connect, 500);
  };
}

function interruptStateUpdates() {
  if (!fresh) return;
  fresh = false;
  disconnectedComparisonId = snapshot?.device_setup?.parameter_preview?.comparison_id;
  recordEvent('HMI 상태 갱신 중단');
  release();
  render();
}

async function startJog(name, direction) {
  if (hold || !fresh) return;
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)),
    (byte) => byte.toString(16).padStart(2, '0')).join('');
  const current = {id, started: false, timer: null};
  hold = current;
  if (!await send('jog', {axes: [name], direction, hold: current.id})) {
    if (hold === current) hold = null;
    render();
    return;
  }
  current.started = true;
  if (hold !== current) {
    post('/api/hold', {hold: current.id, pressed: false}).catch(() => {});
    return;
  }
  current.timer = setInterval(() => {
    if (hold !== current || !fresh) return;
    post('/api/hold', {hold: current.id, pressed: true}).catch(release);
  }, 100);
}

function release() {
  if (!hold) return;
  const current = hold;
  hold = null;
  clearInterval(current.timer);
  if (current.started) post('/api/hold', {hold: current.id, pressed: false}).catch(() => {});
  render();
}

window.addEventListener('blur', release);
window.addEventListener('hashchange', showPage);
document.addEventListener('visibilitychange', () => { if (document.hidden) release(); });
for (const button of document.querySelectorAll('[data-source]')) {
  button.onclick = () => send('source', {source: button.dataset.source});
}
find('claim').onclick = () => send('authority', {enabled: true});
find('release').onclick = () => send('authority', {enabled: false});
find('enable-all').onclick = () => send('enable', {axes: names});
find('disable').onclick = () => send('disable', {axes: names});
find('stop').onclick = () => { release(); send('stop'); };
find('initialize').onclick = () => send('initialize');
find('recover').onclick = () => send('recover');
for (const id of setupFields) find(id).onchange = render;
function comparisonFields(preview) {
  return {
    comparison_id: preview.comparison_id,
    revision: Object.values(preview.revisions).reduce((total, revision) => total + revision, 0),
  };
}

async function requestSetupAction(action, group, fields) {
  const feedback = find(`setup-${group}-feedback`);
  feedback.textContent = '';
  parameterRequestPending = group === 'parameter';
  render();
  try {
    await post('/api/device-setup', {action, ...fields});
  } catch (error) {
    let message = error.message;
    if (error instanceof TypeError) {
      message = '접수 여부 미확인';
      if (fields.comparison_id) {
        disconnectedComparisonId = fields.comparison_id;
        message += '. 다시 비교하세요.';
      }
    }
    showTone(feedback, message, 'error');
  } finally {
    parameterRequestPending = false;
    render();
  }
}

for (const [action, {button, group}] of Object.entries(setupActions)) {
  if (!button) continue;
  find(button).onclick = async () => {
    if (find(button).disabled) return;
    const fields = {};
    if (group === 'parameter') {
      fields.axis = find('setup-axis').value;
      fields.side = find(action === 'parameter_save' ? 'setup-save-side' : 'setup-direction').value;
    } else if (group === 'pdo') {
      fields.axis = find('setup-pdo-axis').value;
      fields.side = find('setup-pdo-direction').value;
    }
    const confirmations = {
      parameter_compare: parameterSides.some(parameterDirty) ? '다시 비교하면 미적용 수정값이 초기화됩니다. 비교할까요?' : null,
      parameter_apply: fields.axis + ' ' + (fields.side === 'physical' ? '가상' : '실제') +
        ' 축에 비교값 8개를 복사할까요?',
      parameter_save: sideLabels[fields.side] + ' ' + fields.axis + '의 현재 파라미터를 영구 저장할까요?',
      alignment: '실제 위치를 기준으로 가상 축과 Loader를 정렬할까요? 끝단이 감지되지 않은 실제 Loader는 Unload로 복귀합니다.',
    };
    if (confirmations[action] && !window.confirm(confirmations[action])) return;
    if (action === 'parameter_apply') Object.assign(fields, comparisonFields(parameterEditor.preview));
    await requestSetupAction(action, group, fields);
  };
}
for (const side of parameterSides) {
  const button = find(`parameter-edit-${side}`);
  button.onclick = async () => {
    if (button.disabled) return;
    const {preview, fields} = parameterEditor;
    const {values, units} = parameterReadback(preview, side);
    if (!window.confirm(`${sideLabels[side]} ${preview.axis} 축에 수정값을 적용할까요?`)) return;
    const parameters = Object.fromEntries(Object.entries(fields[side]).map(([key, {input}]) =>
      [key, {value: parameterChanged(input) ? parameterInputValue(input) : values[key], unit: units[key]}]));
    await requestSetupAction('parameter_edit', 'parameter', {
      axis: preview.axis, side, parameters, ...comparisonFields(preview),
    });
  };
}
const restartDialog = find('restart-dialog');
find('server-restart').onclick = () => {
  const recovery = snapshot.diagnostics?.restart_recovery === true;
  find('restart-title').textContent = find('server-restart').textContent;
  find('restart-recovery-note').hidden = !recovery;
  restartDialog.dataset.recovery = String(recovery);
  restartDialog.returnValue = '';
  restartDialog.showModal();
};
restartDialog.addEventListener('close', () => {
  if (restartDialog.returnValue === 'restart' && fresh && !find('server-restart').disabled) {
    const recovery = restartDialog.dataset.recovery === 'true';
    if (recovery !== (snapshot.diagnostics?.restart_recovery === true)) {
      showTone(find('notice'), '서버 상태가 바뀌었습니다. 재시작을 다시 선택하세요.', 'warning');
      return;
    }
    send(recovery ? 'restart_server_recovery' : 'restart_server');
  }
});
find('omniverse-toggle').onclick = async () => {
  if (find('omniverse-toggle').disabled) return;
  const enabled = !snapshot.omniverse.enabled;
  const feedback = find('service-omniverse-feedback');
  feedback.hidden = true;
  omniversePending = true;
  renderOmniverse();
  try {
    await post('/api/omniverse', {enabled});
  } catch (error) {
    showTone(feedback, error instanceof TypeError ? '접수 여부 미확인' : error.message, 'error');
    feedback.hidden = false;
  } finally {
    omniversePending = false;
    renderOmniverse();
  }
};
for (const button of document.querySelectorAll('[data-target-mode]')) {
  button.onclick = () => send('target_mode', {target_mode: button.dataset.targetMode});
}
find('pendant-mode').onchange = (event) => send('pendant_setup', {pendant_mode: event.target.value});
find('pendant-axis').onchange = (event) => send('pendant_setup', {pendant_axis: event.target.value});
find('pendant-loader').onchange = (event) => send('pendant_setup', {pendant_loader: event.target.value});
find('move').onsubmit = (event) => {
  event.preventDefault();
  if (!fresh || find('pp').disabled) return;
  const targets = selectedTargets();
  send('pp', {
    positions: Object.fromEntries(targets.map(({name, position}) => [name, position])),
    profile_velocities: Object.fromEntries(targets.map(({name, speed}) => [name, speed])),
  });
};
setInterval(() => {
  if (fresh && performance.now() - lastFrame >= snapshot.period_ms * snapshot.missed_frames) {
    interruptStateUpdates();
  }
}, 50);
showPage();
connect();
