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
  const setup = location.hash === '#device-setup';
  if (setup) release();
  find('manual-control').hidden = setup;
  find('device-setup').hidden = !setup;
  document.querySelectorAll('.views a').forEach((link) => {
    if (link.hash === (setup ? '#device-setup' : '#manual-control')) {
      link.setAttribute('aria-current', 'page');
    } else {
      link.removeAttribute('aria-current');
    }
  });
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

function setupDeviceCell(device, side) {
  const target = device[side];
  const mapping = target.mapping;
  const cell = document.createElement('td');
  cell.dataset.label = side === 'virtual' ? '가상 매핑' : '실제 매핑';
  cell.setAttribute('role', 'cell');
  const address = document.createElement('p');
  address.className = 'setup-address';
  if (!mapping) {
    address.textContent = '미등록';
  } else if (device.kind === 'axis') {
    address.textContent = `Axis Index ${mapping.axis_index}`;
  } else {
    address.textContent = mapping.io;
    for (const detail of [
      `DI 슬롯 ${mapping.input_slot} · Unload ${mapping.initial_sensor} / Load ${mapping.opposite_sensor}`,
      `DO 슬롯 ${mapping.output_slot} · Unload ${mapping.initial_output} / Load ${mapping.opposite_output}`,
    ]) {
      const line = document.createElement('p');
      line.className = 'setup-address';
      line.textContent = detail;
      cell.append(line);
    }
  }
  cell.prepend(address);
  if (mapping) {
    const state = document.createElement('p');
    state.className = 'setup-state';
    if (target.feedback_valid) {
      const motion = target.stopped ? '정지' : (device.kind === 'axis' ? '이동 중' : '정지 미확인');
      state.textContent = `피드백 유효 · ${motion} · ${target.fault || 'Fault 없음'}`;
      state.classList.add(target.fault ? 'attention' : 'valid');
    } else {
      state.textContent = '피드백 미확인';
      state.classList.add('attention');
    }
    cell.append(state);
  }
  return cell;
}

function renderDeviceSetup(setup, sync) {
  const key = JSON.stringify([setup, sync, fresh]);
  if (key === renderedSetup) return;
  renderedSetup = key;
  const reasons = fresh ? (sync ? [] : setup.sync_blockers) : ['최신 상태 수신 필요'];
  find('setup-stale').hidden = fresh;
  find('setup-sync-status').textContent = reasons.length ? 'Sync 전환 차단'
    : sync ? 'Sync 적용 중' : 'Sync 전환 가능';
  const list = find('setup-sync-reasons');
  list.hidden = !reasons.length;
  list.replaceChildren(...reasons.map((reason) => {
    const item = document.createElement('li');
    item.textContent = reason;
    return item;
  }));
  find('setup-devices').replaceChildren(...setup.devices.map((device) => {
    const row = document.createElement('tr');
    row.setAttribute('role', 'row');
    const name = document.createElement('th');
    name.scope = 'row';
    name.setAttribute('role', 'rowheader');
    name.textContent = device.name;
    row.append(name, setupDeviceCell(device, 'virtual'), setupDeviceCell(device, 'physical'));
    return row;
  }));
}

function render() {
  if (!snapshot) return;
  const hmi = snapshot.source === 'HMI';
  const sync = snapshot.target_mode === 'Sync';
  const ready = fresh && snapshot.connected && snapshot.state === 'Ready' && !snapshot.activity;
  const allowed = ready && hmi && snapshot.authority;
  find('connection').textContent = !fresh
    ? `상태 갱신 중단 · 마지막 값 · ${receivedTime.format(lastReceivedAt)} 수신`
    : snapshot.connected ? 'Motion Server 연결' : 'Motion Server 연결 끊김';
  find('state').textContent = snapshot.state;
  find('target-summary').textContent = sync ? 'Sync · 실제·가상 장치' : 'DT · 가상 장치';
  find('target-mode').value = snapshot.target_mode;
  find('target-mode').disabled = !ready;
  find('axis-heading').textContent = sync ? '실제·가상 축' : '가상 축';
  find('source').textContent = snapshot.source;
  find('authority').textContent = snapshot.authority ? '보유' : '없음';
  find('pendant').textContent = snapshot.pendant_connected ? '연결' : '연결 안 됨';
  find('fault').textContent = snapshot.fault || '';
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
  if (snapshot.device_setup) {
    renderDeviceSetup(snapshot.device_setup, sync);
  } else {
    find('setup-sync-status').textContent = 'Device Setup 상태를 받지 못했습니다.';
  }
  const selection = selectedTargets();
  find('pp').disabled = !allowed || !selection.length ||
    selection.some(([name, position]) => !snapshot.virtual[name]?.enabled
      || (sync && !snapshot.physical[name]?.enabled) || !Number.isFinite(position));
  find('enable-all').disabled = !allowed ||
    names.some((name) => !snapshot.virtual[name] || (sync && !snapshot.physical[name]));
  for (const button of document.querySelectorAll('[data-source]')) button.disabled = !ready;
  const changeAuthority = fresh && snapshot.connected && !snapshot.activity &&
    ['Ready', 'Fault'].includes(snapshot.state);
  find('claim').disabled = !changeAuthority || snapshot.authority;
  find('release').disabled = !changeAuthority || !snapshot.authority;
  find('initialize').disabled = !fresh || snapshot.activity === 'initialize';
  find('recover').disabled = !fresh || snapshot.state !== 'Fault' || Boolean(snapshot.activity);
}

function selectedTargets() {
  return [...rows].filter(([, row]) => row.querySelector('.selected').checked)
    .map(([name, row]) => [name, row.querySelector('.target').valueAsNumber]);
}

function connect() {
  const socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/api/state');
  socket.onmessage = ({data}) => {
    snapshot = JSON.parse(data);
    lastFrame = performance.now();
    lastReceivedAt = Date.now();
    fresh = true;
    if (hold && (!snapshot.connected || snapshot.state === 'Fault' || snapshot.activity === 'initialize')) {
      release();
    }
    render();
  };
  socket.onclose = () => {
    fresh = false;
    release();
    render();
    setTimeout(connect, 500);
  };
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
find('target-mode').onchange = (event) => {
  send('target_mode', {target_mode: event.target.value});
  render();
};
find('pendant-mode').onchange = (event) => send('pendant_setup', {pendant_mode: event.target.value});
find('pendant-axis').onchange = (event) => send('pendant_setup', {pendant_axis: event.target.value});
find('pendant-loader').onchange = (event) => send('pendant_setup', {pendant_loader: event.target.value});
find('move').onsubmit = (event) => {
  event.preventDefault();
  if (fresh && !find('pp').disabled) send('pp', {positions: Object.fromEntries(selectedTargets())});
};
setInterval(() => {
  if (fresh && performance.now() - lastFrame >= snapshot.period_ms * snapshot.missed_frames) {
    fresh = false;
    release();
    render();
  }
}, 50);
showPage();
connect();
