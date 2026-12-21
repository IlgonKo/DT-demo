const find = (id) => document.getElementById(id);
const names = ['X', 'Y', 'Z'];
const HOMING_REFERENCED = 0x8000;
const axisModeDisplays = {pp: 1, pv: 3};
const axisModeLabels = {'-3': 'Jog', 1: 'PP', 3: 'PV', 6: 'Homing', 8: 'CSP'};
const sideLabels = {virtual: '가상', physical: '실제'};
const sides = ['physical', 'virtual'];
const manual = find('manual-control');
const pendantControls = find('pendant-controls');
const compact = matchMedia('(max-width: 47.999rem)');
const numericInput = '#move input.target, .parameter-value input, #recipe input, #auto-setup input';
const panelTabs = document.querySelectorAll('[data-panel-tab]');
let activeAxis = 'X';
const receivedTime = new Intl.DateTimeFormat('ko-KR', {timeStyle: 'medium', hour12: false});
const rows = new Map();
const loaderCards = new Map();
const endpoints = {initial: 'Unload', opposite: 'Load'};
const stopLabels = {pending: '확인 중', confirmed: '확인됨', unconfirmed: '미확인'};
const pendantModes = {Single: '단축 Jog', Multi: '다축 PV', Alignment: 'State Alignment', ParameterSync: 'Parameter Sync', Auto: 'Auto'};
const jogSpeeds = {slow: 'Low', fast: 'High'};
const copyDirections = {physical: '실제 → 가상', virtual: '가상 → 실제'};
const percentFormat = new Intl.NumberFormat('ko-KR', {maximumFractionDigits: 4});
let snapshot;
let lastFrame = 0;
let lastReceivedAt;
let faultRecoveryRevision = 0;
let fresh = false;
let hold;
let jogSpeedPending = false;
let renderedSetup;
let renderedSetupOperation;
let parameterEditor;
let parameterRequestPending = false;
let syncStopRequestPending = false;
let disconnectedComparisonId;
let renderedDiagnostics;
let omniversePending = false;
let pendantPair;
let events = [];
let renderedEvents;
const pages = ['manual-control', 'auto-control', 'recipe', 'device-setup', 'diagnostics', 'omniverse'];

for (const name of names) {
  const row = document.createElement('article');
  row.className = 'axis-card';
  row.id = 'axis-' + name;
  row.setAttribute('aria-labelledby', 'axis-heading-' + name);
  row.innerHTML = `<div class="axis-overview">
      <h3 id="axis-heading-${name}"><label><input class="selected" type="checkbox" aria-label="${name} 선택"> ${name}</label></h3>
      <div class="axis-feedback">
        ${sides.map((side) => `<div class="manual-readback" data-side="${side}" ${side === 'physical' ? 'hidden' : ''}>
          <div class="axis-readback-heading">
            <span class="readback-label">${sideLabels[side]}</span>
            <span class="state-pill axis-homing">원점 정보 없음</span>
          </div>
          <div class="axis-values">
            <span class="axis-position">—</span>
            <span class="axis-velocity">—</span>
            <span class="state-pill axis-servo">—</span>
            <span class="state-pill axis-motion">—</span>
            <span class="state-pill axis-mode">—</span>
          </div>
        </div>`).join('')}
      </div>
    </div>
    <div class="axis-operation">
      <label class="goal">PP 목표 (mm)
        <input class="target" aria-label="${name} 목표 위치" type="number" inputmode="decimal">
      </label>
      <label class="pp-speed">PP 속도 (mm/s)
        <input class="target" aria-label="${name} PP 속도 (mm/s)" type="number" inputmode="decimal" readonly>
      </label>
      <button type="button" class="primary axis-pp" disabled>목표로 이동</button>
      <div class="axis-actions">
        <div class="axis-mode-controls" role="group" aria-label="${name} 운전 모드">
          <button type="button" data-axis-mode="pp" aria-label="${name} PP 모드" aria-pressed="false" disabled>PP</button>
          <button type="button" data-axis-mode="pv" aria-label="${name} PV 모드" aria-pressed="false" disabled>PV</button>
        </div>
        <button type="button" data-motion="enable" disabled>On</button>
        <button type="button" data-motion="disable" disabled>Off</button>
        <button type="button" data-motion="home" disabled>Home</button>
      </div>
      <div class="axis-jog">
        <button type="button" data-jog="negative" disabled>Jog −</button>
        <button type="button" data-jog="positive" disabled>Jog +</button>
        <button type="button" class="jog-speed-toggle" aria-label="${name} Jog High" aria-pressed="false" hidden disabled>Low</button>
      </div>
    </div>`;
  find('axes').append(row);
  rows.set(name, row);
  const tile = document.createElement('button');
  tile.type = 'button';
  tile.setAttribute('aria-controls', row.id);
  tile.dataset.axis = name;
  tile.append(description('strong', name), description('span', '—'));
  find('axis-picker').append(tile);
  tile.setAttribute('aria-pressed', String(name === activeAxis));
  row.toggleAttribute('data-active', name === activeAxis);
  tile.onclick = () => {
    if (name === activeAxis) return;
    release();
    activeAxis = name;
    for (const button of find('axis-picker').querySelectorAll('button')) {
      button.setAttribute('aria-pressed', String(button.dataset.axis === activeAxis));
    }
    for (const [axis, card] of rows) card.toggleAttribute('data-active', axis === activeAxis);
    render();
  };
  row.querySelector('.selected').onchange = render;
  motionNumbers.bind(row.querySelector('.goal input'), true);
  motionNumbers.bind(row.querySelector('.pp-speed input'), false);
  for (const field of row.querySelectorAll('input.target')) field.oninput = render;
  row.querySelector('.axis-pp').onclick = () => executePp([readTarget(name, row)]);
  row.querySelector('.jog-speed-toggle').onclick = () => toggleJogSpeed(name);
  for (const button of row.querySelectorAll('[data-axis-mode]')) {
    button.onclick = () => send('axis_mode', {axes: [name], axis_mode: button.dataset.axisMode});
  }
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

function selectManualPanel(panel) {
  if (manual.dataset.panel !== panel) release();
  manual.dataset.panel = panel;
  for (const button of panelTabs) {
    button.setAttribute('aria-pressed', String(button.dataset.panelTab === panel));
  }
}

function setViewMenu(expanded) {
  document.body.toggleAttribute('data-menu-open', expanded);
  find('view-menu').setAttribute('aria-expanded', String(expanded));
}

async function post(path, body) {
  const headers = {'Content-Type': 'application/json'};
  if (snapshot?.hmi_session?.token) headers['X-DT-HMI-Session'] = snapshot.hmi_session.token;
  const response = await fetch(path, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
  });
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.reason || '잘못된 요청');
  return answer.result;
}

function ownsControls() {
  return Boolean(snapshot?.hmi_session?.source && snapshot.hmi_session.source === snapshot.source);
}

async function send(action, fields = {}) {
  const recoveryRevision = faultRecoveryRevision;
  try {
    await post('/api/command', {action, ...fields});
    if (recoveryRevision === faultRecoveryRevision) find('notice').textContent = '요청 접수';
    return true;
  } catch (error) {
    if (recoveryRevision === faultRecoveryRevision) {
      find('notice').textContent = error instanceof TypeError ? '접수 여부 미확인' : error.message;
    }
    return false;
  }
}

function showPage() {
  const requested = location.hash.slice(1);
  const page = pages.includes(requested) ? requested : 'manual-control';
  if (page !== 'manual-control') release();
  setViewMenu(false);
  document.body.dataset.page = page;
  for (const id of pages) find(id).hidden = id !== page;
  const pendantSettings = find(page === 'omniverse' ? 'omniverse-pendant-settings' : 'manual-pendant-settings');
  if (pendantControls.parentElement !== pendantSettings) pendantSettings.append(pendantControls);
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
  manual.querySelector('[data-panel-tab="loaders"]').disabled = !loaderNames.length;
  if (!loaderNames.length && manual.dataset.panel === 'loaders') selectManualPanel('axes');
  for (const [name, loader] of Object.entries(loaders)) {
    let card = loaderCards.get(name);
    if (!card) {
      card = find('loader-card').content.firstElementChild.cloneNode(true);
      card.querySelector('h3').textContent = name;
      for (const side of sides) {
        const block = find('loader-feedback').content.firstElementChild.cloneNode(true);
        block.dataset.side = side;
        block.querySelector('h4').textContent = sideLabels[side];
        card.querySelector('.loader-feedback').append(block);
      }
      for (const button of card.querySelectorAll('[data-loader]')) {
        button.onclick = () => send('loader', {loader_name: name, loader_direction: button.dataset.loader});
      }
      loaderCards.set(name, card);
      find('loader-cards').append(card);
    }
    for (const side of sides) {
      const block = card.querySelector(`[data-side="${side}"]`);
      block.hidden = side === 'physical' && !sync;
      const feedback = loader[side]?.feedback;
      const stop = loader[side]?.stop_confirmation;
      const output = feedback
        ? [feedback.initial_output && 'Unload', feedback.opposite_output && 'Load'].filter(Boolean)
        : [];
      showTone(block.querySelector('.loader-endpoint'), endpointText(feedback),
        feedback?.conflicting ? 'error' : feedback?.endpoint ? 'good' : 'muted');
      showTone(block.querySelector('.loader-output'), feedback ? output.join(' / ') || '둘 다 OFF' : '—',
        output.length === 2 ? 'error' : output.length ? 'good' : 'muted');
      const stopLine = block.querySelector('.loader-stop');
      stopLine.hidden = !stopLabels[stop];
      showTone(stopLine.querySelector('dd'), stopLabels[stop] || '—', stop === 'confirmed' ? 'good' : 'warning');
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
      if (device.kind === 'axis') {
        const idle = target.motion_idle;
        state.append(pill(idle === true ? 'Motion Idle' : idle === false ? 'Motion Busy' : '지령 상태 미확인',
          idle === true ? 'good' : 'warning'));
      }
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
    return Number.isFinite(position) ? motionNumbers.position(position) + ' mm' : null;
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

function renderSyncStopControls(setup, ready, sync) {
  const actions = find('setup-sync-stop-actions');
  const targets = setup?.sync_stop_targets ?? [];
  const key = JSON.stringify(targets);
  if (actions.dataset.targets !== key) {
    actions.dataset.targets = key;
    actions.replaceChildren(...targets.map(({kind, name}) => {
      const label = kind === 'axis' ? `실제 ${name}축 정지` : `실제 ${name} 정지`;
      const button = description('button', label);
      button.type = 'button';
      button.onclick = () => requestSetupAction('sync_stop', 'sync-stop',
        kind === 'axis' ? {axis: name} : {loader_name: name});
      return button;
    }));
  }
  actions.hidden = sync || !targets.length;
  const available = ready && ownsControls() && snapshot.authority &&
    !parameterRequestPending && !syncStopRequestPending;
  for (const button of actions.children) button.disabled = !available;
  const operation = setup?.operation;
  const status = find('setup-sync-stop-state');
  status.hidden = sync || operation?.action !== 'sync_stop';
  if (!status.hidden) {
    showTone(status, operation.detail, {running: 'warning', failed: 'error', complete: 'good'}[operation.phase]);
  }
  const feedback = find('setup-sync-stop-feedback');
  feedback.hidden = sync || !feedback.textContent;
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
const setupFields = ['setup-axis', 'setup-direction', 'setup-save-side', 'setup-pdo-axis'];
const parameterLabels = {
  positive_velocity_limit: '정방향 최고속도', negative_velocity_limit: '역방향 최고속도',
  profile_acceleration: 'PP 가속도', profile_deceleration: 'PP 감속도',
  negative_limit: 'S/W 하한', positive_limit: 'S/W 상한',
  jog_low_velocity: 'Jog Low 속도', jog_high_velocity: 'Jog High 속도',
};
const parameterSides = sides;
const positionParameters = new Set(['negative_limit', 'positive_limit']);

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

function parameterChanged(input) {
  return !input.hidden && input.valueAsNumber !== Number(input.defaultValue);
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
      input.inputMode = 'decimal';
      motionNumbers.bind(input, positionParameters.has(key));
      input.setAttribute('aria-label', `${preview.axis} ${sideLabels[side]} ${label} 수정값`);
      input.oninput = render;
      input.onblur = render;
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
  const visible = Boolean(preview?.comparison_id && preview.axis === axis);
  const usable = visible && preview.comparison_id !== disconnectedComparisonId;
  if (visible && parameterEditor?.preview.comparison_id !== preview.comparison_id) {
    parameterEditor = createParameterEditor(preview);
  }
  find('setup-parameter-workspace').hidden = !visible;
  find('show-parameter-result').hidden = !visible;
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
        const display = positionParameters.has(key) ? motionNumbers.position : motionNumbers.rate;
        const displayValue = valid ? display(values[key]) : '';
        current.textContent = valid ? `${displayValue} ${units[key]}` : '—';
        motionNumbers.set(input, valid ? values[key] : null);
        input.defaultValue = input.value;
        input.hidden = !valid;
      }
      input.readOnly = !editable || !available;
    }
    parameterEditor.revisions[side] = revision;
    button.disabled = !available || !editable || !parameterDirty(side) ||
      Object.values(parameterEditor.fields[side]).some(({input}) => !Number.isFinite(motionNumbers.read(input)));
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
  const available = ownsControls() && ready && snapshot.authority && !parameterRequestPending && !syncStopRequestPending;
  find('parameter-compare').disabled = !available || !pair || Boolean(pair.length);
  renderParameterEditor(setup, axis, direction, available);
  find('parameter-save').disabled = !available || !save || Boolean(save.length);
  find('pdo-compare').disabled = !available || !pdo || Boolean(pdo.length);
  find('state-alignment').disabled = snapshot.operation_mode === 'Auto' || !available || !alignment || Boolean(alignment.length);
  for (const id of setupFields) find(id).disabled = operation?.phase === 'running';
  const commonReasons = !fresh ? ['최신 상태 수신 필요']
    : !ownsControls() ? ['이 HMI에 조작권을 부여하세요.']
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
      ...Object.entries(result.axis_positions).map(([name, value]) => [name, motionNumbers.position(value) + ' mm']),
      ...Object.entries(result.loader_endpoints).map(([name, endpoint]) => [name, endpoints[endpoint]]),
    ]));
    return;
  }
  // Static HMI assets can update while the running backend still returns source/target.
  const physical = result.physical ?? (result.source_side === 'physical' ? result.source : result.target);
  const virtual = result.virtual ?? (result.source_side === 'physical' ? result.target : result.source);
  const headings = [result.axis, '실제', '가상', '비교 결과'];
  output.append(setupTable(headings, ['RxPDO', 'TxPDO'].map((name) => {
    const matches = result.matches?.[name] ?? (JSON.stringify(physical[name]) === JSON.stringify(virtual[name]));
    const verdict = pill(matches ? '일치' : '불일치', matches ? 'good' : 'warning');
    return [name, pdoEntries(physical[name]), pdoEntries(virtual[name]), verdict];
  })));
}

function renderPendantStatus(ready) {
  const mode = snapshot.pendant_mode;
  const status = find('pendant-status');
  const pendantSelected = snapshot.source?.startsWith('Pendant ');
  const page = document.body.dataset.page;
  find('pendant-mode').value = mode;
  find('pendant-axis').value = snapshot.pendant_axis;
  find('pendant-mode').disabled = !ready;
  find('pendant-axis').disabled = !ready || mode !== 'Single';
  status.hidden = !pendantSelected;
  const text = page === 'omniverse' ? [] : [pendantModes[mode]];
  const speedValue = find('pendant-speed-value');
  const {pendant_pv_scale: scale, pendant_pv_max_speed: maxSpeed} = snapshot;
  let speed = '—';
  if (mode === 'Single') {
    speed = 'Jog ' + (jogSpeeds[snapshot.jog_speeds?.[snapshot.pendant_axis] ?? snapshot.jog_speed] ?? jogSpeeds.slow);
  } else if (mode === 'Multi' && Number.isFinite(scale) && Number.isFinite(maxSpeed)) {
    const setting = percentFormat.format(scale * 100) + '%';
    const limit = motionNumbers.rate(maxSpeed) + ' mm/s';
    speed = setting + ' · ' + limit;
    if (page !== 'manual-control' && page !== 'omniverse') text.push(setting, '축당 최대 요청 ' + limit);
  }
  find('pendant-speed-setting').hidden = mode !== 'Single' && mode !== 'Multi';
  if (speedValue.value !== speed) speedValue.value = speed;
  if (mode === 'ParameterSync') {
    const axis = snapshot.pendant_parameter_axis;
    const side = snapshot.pendant_parameter_side;
    text.push(axis, copyDirections[side]);
    const key = pendantSelected && axis && side ? axis + ':' + side : null;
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

function showHoming(node, axis) {
  const referenced = axis && (axis.statusword & HOMING_REFERENCED);
  showTone(node, axis ? (referenced ? '원점 확인' : '원점 미확인') : '원점 정보 없음',
    axis ? (referenced ? 'good' : 'warning') : 'muted');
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
    description('p', motionNumbers.position(axis.position) + ' mm', 'position-value'),
    description('p', motionNumbers.rate(axis.velocity) + ' mm/s', 'velocity-value'),
  );
  const meta = document.createElement('div');
  meta.className = 'feedback-meta';
  meta.append(pill(axis.enabled ? 'Servo On' : 'Servo Off', axis.enabled ? 'good' : 'muted'),
    pill(axis.moving ? '이동 중' : '정지', axis.moving ? 'warning' : 'muted'));
  const homing = pill('', 'muted');
  showHoming(homing, axis);
  meta.append(homing);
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
  const registrationId = snapshot.hmi_session?.registration_id ?? '';
  find('hmi-registration').hidden = !fresh || !registrationId;
  const registrationText = find('hmi-registration-id');
  if (registrationText.textContent !== registrationId) registrationText.textContent = registrationId;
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
    : !diagnostics?.restart_recovery && !ownsControls() ? ['이 HMI에 조작권을 부여하세요.']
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
    const delta = physical && virtual ? motionNumbers.position(physical.position - virtual.position) + ' mm' : '—';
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
  button.disabled = !fresh || !ownsControls() || !host || omniversePending;
}

function renderOmniverseViewer() {
  const frame = find('omniverse-frame');
  if (find('omniverse').hidden) {
    frame.removeAttribute('src');
    return;
  }
  const configuredUrl = snapshot?.omniverse_view_url;
  let url;
  if (configuredUrl) {
    try {
      const candidate = new URL(configuredUrl);
      if (['http:', 'https:'].includes(candidate.protocol)) url = candidate.href;
    } catch {
      // Keep the tab usable if the configured URL is invalid.
    }
  }
  const status = find('omniverse-view-status');
  status.hidden = Boolean(url);
  frame.hidden = !url;
  find('omniverse-reload').hidden = !url;
  if (url) {
    if (frame.getAttribute('src') !== url) frame.src = url;
  } else {
    frame.removeAttribute('src');
    const message = !snapshot ? '뷰어 주소 확인 중' : configuredUrl
      ? 'Omniverse 뷰어의 HTTP 또는 HTTPS 주소를 확인하세요.'
      : 'DT_OMNIVERSE_VIEW_URL에 뷰어 주소를 설정하세요.';
    if (status.textContent !== message) status.textContent = message;
  }
}

function recordEvent(title, detail) {
  events = [{time: Date.now(), title, detail}, ...events].slice(0, 6);
}

function observeSnapshot(previous, next) {
  // Follow a confirmed change from either operator. Ordinary snapshots leave the chosen tab alone.
  if (fresh && previous && previous.operation_mode !== next.operation_mode) {
    setViewMenu(false);
    location.hash = next.operation_mode === 'Auto' ? 'auto-control' : 'manual-control';
  }
  const faultCleared = (previous?.fault || previous?.state === 'Fault') && !next.fault && next.state !== 'Fault';
  if (faultCleared) faultRecoveryRevision++;
  const noticeChanged = next.notice !== previous?.notice;
  if (faultCleared || noticeChanged) {
    const notice = find('notice');
    notice.textContent = noticeChanged ? next.notice ?? '' : '';
    delete notice.dataset.tone;
  }
  if (!previous || !fresh) recordEvent(previous ? 'HMI 상태 갱신 재개' : 'HMI 상태 수신 시작');
  if (previous?.connected !== next.connected) {
    recordEvent(next.connected ? 'Motion Server 연결' : 'Motion Server 단절');
  }
  if (previous && previous.authority !== next.authority) {
    recordEvent(next.authority ? '제어권 획득' : '제어권 해제');
  }
  if (previous && previous.source !== next.source) recordEvent('조작권 변경', next.source ?? '조작권 없음');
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

function renderSources(ready) {
  const buttons = find('source-buttons');
  const choices = [...(snapshot.hmi_sources ?? []), ...Object.entries(snapshot.pendant_sources ?? {})
    .filter(([, connected]) => connected).map(([source]) => source)];
  const key = JSON.stringify(choices);
  if (buttons.dataset.choices !== key) {
    buttons.replaceChildren(...choices.map((source) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = source;
      button.dataset.source = source;
      button.onclick = () => {
        if (snapshot.source !== source) send('source', {source});
      };
      return button;
    }));
    buttons.dataset.choices = key;
  }
  const ownSource = snapshot.hmi_session?.source ?? '';
  for (const button of buttons.children) {
    const source = button.dataset.source;
    button.disabled = !ready || (source !== ownSource && !source.startsWith('Pendant '));
    button.setAttribute('aria-pressed', String(button.dataset.source === snapshot.source));
  }
  find('source-unassigned').hidden = Boolean(snapshot.source);
  const name = find('hmi-name');
  name.hidden = !ownSource;
  if (name.textContent !== ownSource) name.textContent = ownSource;
}

function render() {
  renderOmniverseViewer();
  if (!snapshot) return;
  const hmi = ownsControls();
  manual.dataset.source = snapshot.source?.startsWith('Pendant ') ? 'Pendant' : hmi ? 'HMI' : '';
  const sync = snapshot.target_mode === 'Sync';
  const ready = fresh && snapshot.connected && snapshot.state === 'Ready' && !snapshot.activity;
  const hasPpSpeeds = Number.isFinite(snapshot.pp_default_speed_mm_s);
  const allowed = ready && hmi && snapshot.authority && snapshot.operation_mode !== 'Auto';
  showTone(find('connection'), snapshot.connected ? '연결' : '단절', fresh && snapshot.connected ? 'good' : 'warning');
  showTone(find('hmi-stream'), fresh ? '정상' : '중단 · ' + receivedTime.format(lastReceivedAt), fresh ? 'good' : 'warning');
  find('state').textContent = snapshot.state;
  find('state').dataset.state = snapshot.state;
  for (const button of document.querySelectorAll('[data-target-mode]')) {
    button.disabled = !ready || !hmi;
    button.setAttribute('aria-pressed', String(button.dataset.targetMode === snapshot.target_mode));
  }
  find('compact-mode').textContent = [snapshot.target_mode, snapshot.operation_mode].join(' · ');
  find('compact-source').textContent = snapshot.source ?? '조작권 없음';
  find('compact-authority').textContent = snapshot.authority ? '제어권 보유' : '제어권 없음';
  find('authority').textContent = snapshot.authority ? '보유' : '없음';
  renderOmniverse();
  for (const number of [1, 2]) {
    const connected = snapshot.pendant_sources?.[`Pendant ${number}`];
    showTone(find(`pendant-${number}-connection`), connected ? '연결' : '단절',
      fresh && connected ? 'good' : 'warning');
  }
  showTone(find('fault'), snapshot.fault || '', 'error');
  find('system-summary').hidden = fresh && Boolean(snapshot.fault);
  showTone(find('system-summary'), fresh ? 'Fault 없음' : '상태 갱신 중단', fresh ? 'good' : 'warning');
  renderPendantStatus(ready && hmi);
  const entries = Object.entries(snapshot.pv);
  find('pv').hidden = !entries.length;
  find('pv').textContent = entries.map(([name, s]) =>
    name + ' PV ' + motionNumbers.rate(s.requested) + ' → ' + motionNumbers.rate(s.commanded) + ' mm/s').join(' · ');

  for (const [name, row] of rows) {
    const ppSpeed = row.querySelector('.pp-speed input');
    ppSpeed.readOnly = !hasPpSpeeds;
    if (hasPpSpeeds && !ppSpeed.dataset.initialized) {
      motionNumbers.set(ppSpeed, snapshot.pp_default_speed_mm_s);
      ppSpeed.dataset.initialized = 'true';
    }
    const virtual = snapshot.virtual[name];
    const physical = snapshot.physical[name];
    renderAxisFeedback(row, physical, virtual, sync);
    const readback = sync ? physical : virtual;
    find('axis-picker').querySelector(`[data-axis="${name}"] span`).textContent =
      readback ? motionNumbers.position(readback.position) + ' mm' : '—';
    row.querySelector('.axis-pp').disabled = !allowed || !hasPpSpeeds || !validPpTarget(readTarget(name, row));
    const hasFeedback = virtual && (!sync || physical);
    const enabled = virtual?.enabled && (!sync || physical?.enabled);
    const modes = axisFeedback(name);
    const idle = modes.every(axisIdle);
    for (const button of row.querySelectorAll('[data-axis-mode]')) {
      const display = axisModeDisplays[button.dataset.axisMode];
      const active = modes.every(axis => axis?.mode_display === display);
      button.setAttribute('aria-pressed', String(active));
      button.disabled = !allowed || !hasFeedback || active ||
        modes.some(axis => axis?.moving || (axis?.mode_display !== display && !axisIdle(axis)));
    }
    const jogSpeed = snapshot.jog_speeds?.[name];
    const jogToggle = row.querySelector('.jog-speed-toggle');
    jogToggle.hidden = !Object.hasOwn(jogSpeeds, jogSpeed);
    jogToggle.disabled = snapshot.operation_mode === 'Auto' || !hmi || !ready || Boolean(hold) || jogSpeedPending;
    jogToggle.textContent = jogSpeeds[jogSpeed] ?? jogSpeeds.slow;
    jogToggle.setAttribute('aria-pressed', String(jogSpeed === 'fast'));
    for (const button of row.querySelectorAll('[data-motion]')) {
      button.disabled = !allowed || !hasFeedback || (button.dataset.motion === 'home' && (!enabled || !idle));
    }
    for (const button of row.querySelectorAll('[data-jog]')) {
      button.disabled = jogSpeedPending || (!hold && (!allowed || !enabled || !idle));
    }
  }
  const loaders = snapshot.loaders ?? (snapshot.loader ? {
    Loader: {virtual: snapshot.loader, physical: snapshot.physical_loader},
  } : {});
  renderLoaders(loaders, sync, allowed, ready && hmi && ['Single', 'Multi'].includes(snapshot.pendant_mode));
  find('pendant-axis').parentElement.hidden = snapshot.pendant_mode !== 'Single';
  if (!['Single', 'Multi'].includes(snapshot.pendant_mode)) find('pendant-loader-field').hidden = true;
  renderProduction(snapshot, ready && hmi);
  renderDiagnostics(loaders);
  if (!find('device-setup').hidden) {
    renderDeviceSetup(snapshot.device_setup, sync);
    renderSyncStopControls(snapshot.device_setup, ready, sync);
    renderSetupOperation(snapshot.device_setup, ready);
  }
  const selection = selectedTargets();
  find('pp-speed-hint').hidden = !fresh || !snapshot.connected || hasPpSpeeds;
  const selectedAxes = compact.matches ? [activeAxis] : selection.map(({name}) => name);
  const needsPp = selectedAxes.filter(name => axisFeedback(name).every(Boolean) && !axisInPp(name));
  find('pp-mode-hint').hidden = !allowed || !needsPp.length;
  find('pp-mode-hint').textContent = needsPp.length ? `${needsPp.join('·')}축을 PP로 전환하세요.` : '';
  find('pp').disabled = !allowed || !hasPpSpeeds || !selection.length || !selection.every(validPpTarget);
  find('enable-all').disabled = !allowed ||
    names.some((name) => !snapshot.virtual[name] || (sync && !snapshot.physical[name]));
  renderSources(ready);
  const changeAuthority = fresh && snapshot.connected && !snapshot.activity &&
    ['Ready', 'Fault'].includes(snapshot.state);
  find('claim').disabled = !changeAuthority || snapshot.authority;
  find('release').disabled = !changeAuthority || !snapshot.authority;
  find('claim').hidden = snapshot.authority;
  find('release').hidden = !snapshot.authority;
  find('initialize').disabled = !fresh ||
    ['initialize', 'restart_server', 'restart_server_recovery'].includes(snapshot.activity);
  find('recover').disabled = !fresh || !snapshot.connected || Boolean(snapshot.activity) ||
    !(snapshot.state === 'Fault' || snapshot.warning_reset_available);
}

function renderAxisFeedback(row, physical, virtual, sync) {
  for (const [side, axis] of Object.entries({physical, virtual})) {
    const block = row.querySelector(`[data-side="${side}"]`);
    block.hidden = side === 'physical' && !sync;
    block.querySelector('.axis-position').textContent = axis ? motionNumbers.position(axis.position) + ' mm' : '—';
    block.querySelector('.axis-velocity').textContent = axis ? motionNumbers.rate(axis.velocity) + ' mm/s' : '—';
    showHoming(block.querySelector('.axis-homing'), axis);
    showTone(block.querySelector('.axis-servo'), axis ? (axis.enabled ? 'Servo On' : 'Servo Off') : '—',
      axis?.enabled ? 'good' : 'muted');
    const faulted = axis && (axis.statusword & 0x08);
    const motion = !axis ? '—' : faulted ? '축 Fault' : axis.moving ? '이동 중' :
      axis.motion_idle === true ? '정지' : axis.motion_idle === false ? '정지 · 준비 중' : '지령 상태 미확인';
    showTone(block.querySelector('.axis-motion'), motion,
      faulted ? 'error' : axis && !axisIdle(axis) ? 'warning' : 'muted');
    showTone(block.querySelector('.axis-mode'), axisModeLabels[axis?.mode_display] ?? '—', 'muted');
  }
}

function readTarget(name, row) {
  return {name, position: motionNumbers.read(row.querySelector('.goal input')),
    speed: motionNumbers.read(row.querySelector('.pp-speed input'))};
}

function selectedTargets() {
  return [...rows].filter(([, row]) => row.querySelector('.selected').checked)
    .map(([name, row]) => readTarget(name, row));
}

function axisFeedback(name) {
  const virtual = snapshot.virtual[name];
  return snapshot.target_mode === 'Sync' ? [virtual, snapshot.physical[name]] : [virtual];
}

function axisIdle(axis) {
  return axis?.motion_idle === true && !axis.moving;
}

function axisInPp(name) {
  return axisFeedback(name).every(axis => axis?.mode_display === axisModeDisplays.pp);
}

function validPpTarget({name, position, speed}) {
  return axisInPp(name) && axisFeedback(name).every(axis => axis.enabled && axisIdle(axis))
    && Number.isFinite(position) && Number.isFinite(speed) && speed > 0;
}

function executePp(targets) {
  if (!fresh || !snapshot.connected || snapshot.state !== 'Ready' || snapshot.activity ||
      !ownsControls() || !snapshot.authority || !Number.isFinite(snapshot.pp_default_speed_mm_s) ||
      !targets.length || !targets.every(validPpTarget)) return;
  send('pp', {
    positions: Object.fromEntries(targets.map(({name, position}) => [name, position])),
    profile_velocities: Object.fromEntries(targets.map(({name, speed}) => [name, speed])),
  });
}

function ensureBrowserIdentity() {
  if (/(?:^|;\s*)dt_hmi_browser=[0-9a-f]{32}(?:;|$)/.test(document.cookie)) return;
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)),
    (byte) => byte.toString(16).padStart(2, '0')).join('');
  const secure = location.protocol === 'https:' ? '; Secure' : '';
  document.cookie = `dt_hmi_browser=${id}; Path=/; Max-Age=31536000; SameSite=Strict${secure}`;
}

function connect() {
  ensureBrowserIdentity();
  const socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/api/state');
  socket.onmessage = ({data}) => {
    const next = JSON.parse(data);
    observeSnapshot(snapshot, next);
    snapshot = next;
    lastFrame = performance.now();
    lastReceivedAt = Date.now();
    fresh = true;
    if (hold && (!ownsControls() || !snapshot.connected || snapshot.state === 'Fault' || snapshot.activity === 'initialize')) {
      release();
    }
    render();
  };
  socket.onclose = (event) => {
    interruptStateUpdates();
    if (event.code === 4001) {
      showTone(find('hmi-stream'), event.reason || '다른 탭에서 연결 중', 'warning');
      return;
    }
    if (event.code === 1008) showTone(find('hmi-stream'), event.reason || 'HMI 연결 거절', 'warning');
    setTimeout(connect, event.code === 1008 ? 2000 : 500);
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
  if (hold || !fresh || !ownsControls() || jogSpeedPending) return;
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

async function toggleJogSpeed(name) {
  const current = snapshot?.jog_speeds?.[name];
  if (hold || jogSpeedPending || !Object.hasOwn(jogSpeeds, current)) return;
  jogSpeedPending = true;
  render();
  try {
    await send('jog_speed', {axes: [name]});
  } finally {
    jogSpeedPending = false;
    render();
  }
}

function release() {
  if (!hold) return;
  const current = hold;
  hold = null;
  clearInterval(current.timer);
  if (current.started) post('/api/hold', {hold: current.id, pressed: false}).catch(() => {});
  render();
}

const commandBar = document.querySelector('.command-bar');
const fixedFrame = document.querySelector('.fixed-frame');
const viewport = window.visualViewport;
const root = document.documentElement;
function fitCommandBar() {
  const offset = viewport ? Math.max(0, root.clientHeight - (viewport.height + viewport.offsetTop)) : 0;
  root.style.setProperty('--dock-offset', offset + 'px');
  root.toggleAttribute('data-dock-raised', offset > 40);
  root.style.setProperty('--dock-space', commandBar.getBoundingClientRect().height + 'px');
}
function fitNumericInput() {
  fitCommandBar();
  const input = document.activeElement;
  if (!root.hasAttribute('data-dock-raised') || !input?.matches(numericInput)) return;
  const overlap = input.getBoundingClientRect().bottom - commandBar.getBoundingClientRect().top + 8;
  if (overlap > 0) window.scrollBy(0, Math.ceil(overlap));
}
const omniverseFrame = find('omniverse-frame');
new ResizeObserver(([entry]) => {
  const {width, height} = entry.contentRect;
  if (!width || !height) return;
  // The existing viewer centers a tall camera control panel in its viewport.
  const scale = Math.min(1, height / 800);
  omniverseFrame.style.width = `${width / scale}px`;
  omniverseFrame.style.height = `${height / scale}px`;
  omniverseFrame.style.transform = `scale(${scale})`;
}).observe(find('omniverse-stage'));
find('omniverse-reload').onclick = () => {
  const url = omniverseFrame.getAttribute('src');
  if (url) omniverseFrame.src = url;
};

new ResizeObserver(fitCommandBar).observe(commandBar);
new ResizeObserver(([entry]) => {
  root.style.setProperty('--frame-space', entry.contentRect.height + 'px');
}).observe(fixedFrame);
viewport?.addEventListener('resize', fitNumericInput);
viewport?.addEventListener('scroll', fitCommandBar);
window.addEventListener('resize', fitCommandBar);
fitCommandBar();

for (const button of panelTabs) {
  button.onclick = () => selectManualPanel(button.dataset.panelTab);
}
compact.addEventListener('change', () => { release(); setViewMenu(false); });
find('view-menu').onclick = () => setViewMenu(!document.body.hasAttribute('data-menu-open'));
for (const link of document.querySelectorAll('.views a')) {
  link.addEventListener('click', () => setViewMenu(false));
}
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape' || !document.body.hasAttribute('data-menu-open')) return;
  setViewMenu(false);
  find('view-menu').focus();
});

window.addEventListener('blur', release);
window.addEventListener('hashchange', showPage);
document.addEventListener('visibilitychange', () => { if (document.hidden) release(); });
find('claim').onclick = () => send('authority', {enabled: true});
find('release').onclick = () => send('authority', {enabled: false});
find('enable-all').onclick = () => send('enable', {axes: names});
find('disable').onclick = () => send('disable_all');
for (const button of [find('stop'), find('disable')]) {
  button.addEventListener('pointerdown', (event) => {
    // Keep the keyboard and control bar in place until the tap becomes a click.
    if (root.hasAttribute('data-dock-raised') && document.activeElement?.matches(numericInput)) {
      event.preventDefault();
    }
  });
}
find('stop').onclick = () => { release(); send('stop'); };
find('initialize').onclick = () => send('initialize');
find('recover').onclick = () => send('recover');
for (const id of setupFields) find(id).onchange = render;
find('show-parameter-result').onclick = () => {
  find('parameter-workspace-title').focus({preventScroll: true});
  find('setup-parameter-workspace').scrollIntoView({block: 'start'});
};
function comparisonFields(preview) {
  return {
    comparison_id: preview.comparison_id,
    revision: Object.values(preview.revisions).reduce((total, revision) => total + revision, 0),
  };
}

async function requestSetupAction(action, group, fields) {
  const feedback = find(`setup-${group}-feedback`);
  feedback.textContent = '';
  if (group === 'parameter') parameterRequestPending = true;
  if (group === 'sync-stop') syncStopRequestPending = true;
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
    if (group === 'parameter') parameterRequestPending = false;
    if (group === 'sync-stop') syncStopRequestPending = false;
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
      fields.side = 'physical'; // Required by the previous read-only API.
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
      [key, {value: parameterChanged(input) ? motionNumbers.read(input) : values[key], unit: units[key]}]));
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
  if (compact.matches || find('pp').disabled) return;
  executePp(selectedTargets());
};
setInterval(() => {
  if (fresh && performance.now() - lastFrame >= snapshot.period_ms * snapshot.missed_frames) {
    interruptStateUpdates();
  }
}, 50);
setupProduction();
showPage();
connect();
