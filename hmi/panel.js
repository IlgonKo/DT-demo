const find = (id) => document.getElementById(id);
const names = ['X1', 'Y', 'Z'];
const axisLabel = (name) => name === 'X1' ? 'X' : name;
const receivedTime = new Intl.DateTimeFormat('ko-KR', {timeStyle: 'medium', hour12: false});
const rows = new Map();
const loaderCards = new Map();
const endpoints = {initial: 'Unload', opposite: 'Load'};
const stopLabels = {pending: '확인 중', confirmed: '확인됨', unconfirmed: '미확인'};
let snapshot;
let lastFrame = 0;
let lastReceivedAt;
let lastServerNotice;
let fresh = false;
let hold;
let renderedSetup;
let renderedDiagnostics;
let events = [];
let renderedEvents;
const pages = ['manual-control', 'device-setup', 'diagnostics'];

for (const name of names) {
  const label = axisLabel(name);
  const row = document.createElement('tr');
  row.setAttribute('role', 'row');
  row.innerHTML = `<th class="axis-name" scope="row" role="rowheader"><label><input class="selected" type="checkbox" aria-label="${label} 선택"> ${label}</label></th>
    <td class="pos" data-label="위치 (mm)" role="cell">—</td>
    <td class="vel" data-label="속도 (mm/s)" role="cell">—</td>
    <td class="status" role="cell">—</td>
    <td class="goal" data-label="PP 목표 (mm)" role="cell"><input class="target" aria-label="${label} 목표 위치" type="number" step="any"></td>
    <td class="axis-actions" role="cell"><div class="actions"><button type="button" data-motion="enable" disabled>On</button>
    <button type="button" data-motion="disable" disabled>Off</button>
    <button type="button" data-motion="home" disabled>Home</button>
    <button type="button" data-jog="negative" disabled>Jog −</button>
    <button type="button" data-jog="positive" disabled>Jog +</button></div></td>`;
  find('axes').append(row);
  rows.set(name, row);
  row.querySelector('.selected').onchange = render;
  row.querySelector('.target').oninput = render;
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

function setupDeviceCell(device, side) {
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
    state.append(pill('피드백 유효', 'good'), pill(motion, target.stopped ? 'muted' : 'warning'));
    if (target.fault) state.append(pill(target.fault, 'error'));
  } else {
    state.append(pill('피드백 미확인', 'warning'));
  }
  cell.append(state);
  return cell;
}

function renderDeviceSetup(setup, sync) {
  const key = JSON.stringify([setup, sync, fresh]);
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
  find('setup-devices').replaceChildren(...devices.map((device) =>
    deviceRow(device.name, setupDeviceCell(device, 'physical'), setupDeviceCell(device, 'virtual'))));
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
  find('server-restart').disabled = issues.length !== 0;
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
  const allowed = ready && hmi && snapshot.authority;
  showTone(find('connection'), snapshot.connected ? '연결' : '단절', fresh && snapshot.connected ? 'good' : 'warning');
  showTone(find('hmi-stream'), fresh ? '정상' : '중단 · ' + receivedTime.format(lastReceivedAt), fresh ? 'good' : 'warning');
  find('state').textContent = snapshot.state;
  find('state').dataset.state = snapshot.state;
  find('operation-mode').textContent = snapshot.operation_mode;
  find('target-summary').textContent = sync ? 'Sync · 실제·가상 장치' : 'DT · 가상 장치';
  for (const button of document.querySelectorAll('[data-target-mode]')) {
    button.disabled = !ready;
    button.setAttribute('aria-pressed', String(button.dataset.targetMode === snapshot.target_mode));
  }
  find('axis-heading').textContent = sync ? '실제·가상 축' : '가상 축';
  find('authority').textContent = snapshot.authority ? '보유' : '없음';
  showTone(find('pendant'), snapshot.pendant_connected ? '연결' : '연결 안 됨',
    fresh && snapshot.pendant_connected ? 'good' : 'warning');
  showTone(find('fault'), snapshot.fault || '', 'error');
  find('system-summary').hidden = fresh && Boolean(snapshot.fault);
  showTone(find('system-summary'), fresh ? 'Fault 없음' : '상태 갱신 중단', fresh ? 'good' : 'warning');
  if (snapshot.notice && snapshot.notice !== lastServerNotice) {
    find('notice').textContent = snapshot.notice;
  }
  lastServerNotice = snapshot.notice;
  find('pendant-mode').value = snapshot.pendant_mode;
  find('pendant-axis').value = snapshot.pendant_axis;
  find('pendant-mode').disabled = !ready;
  find('pendant-axis').disabled = !ready || snapshot.pendant_mode === 'Multi';
  const entries = Object.entries(snapshot.pv);
  find('pv').hidden = !entries.length;
  find('pv').textContent = entries.map(([name, s]) =>
    axisLabel(name) + ' PV ' + s.requested.toFixed(1) + ' → ' + s.commanded.toFixed(1) + ' mm/s').join(' · ');

  for (const [name, row] of rows) {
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
  renderLoaders(loaders, sync, allowed, ready);
  renderDiagnostics(loaders);
  if (!find('device-setup').hidden) {
    renderDeviceSetup(snapshot.device_setup, sync);
  }
  const selection = selectedTargets();
  find('pp').disabled = !allowed || !selection.length ||
    selection.some(([name, position]) => !snapshot.virtual[name]?.enabled
      || (sync && !snapshot.physical[name]?.enabled) || !Number.isFinite(position));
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
  find('initialize').disabled = !fresh || ['initialize', 'restart_server'].includes(snapshot.activity);
  find('recover').disabled = !fresh || snapshot.state !== 'Fault' || Boolean(snapshot.activity);
}

function selectedTargets() {
  return [...rows].filter(([, row]) => row.querySelector('.selected').checked)
    .map(([name, row]) => [name, row.querySelector('.target').valueAsNumber]);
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
const restartDialog = find('restart-dialog');
find('server-restart').onclick = () => {
  restartDialog.returnValue = '';
  restartDialog.showModal();
};
restartDialog.addEventListener('close', () => {
  if (restartDialog.returnValue === 'restart' && fresh && !find('server-restart').disabled) {
    send('restart_server');
  }
});
for (const button of document.querySelectorAll('[data-target-mode]')) {
  button.onclick = () => send('target_mode', {target_mode: button.dataset.targetMode});
}
find('pendant-mode').onchange = (event) => send('pendant_setup', {pendant_mode: event.target.value});
find('pendant-axis').onchange = (event) => send('pendant_setup', {pendant_axis: event.target.value});
find('pendant-loader').onchange = (event) => send('pendant_setup', {pendant_loader: event.target.value});
find('move').onsubmit = (event) => {
  event.preventDefault();
  if (fresh && !find('pp').disabled) send('pp', {positions: Object.fromEntries(selectedTargets())});
};
setInterval(() => {
  if (fresh && performance.now() - lastFrame >= snapshot.period_ms * snapshot.missed_frames) {
    interruptStateUpdates();
  }
}, 50);
showPage();
connect();
