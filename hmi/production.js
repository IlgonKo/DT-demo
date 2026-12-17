// Auto Control and Recipe use the same connection, operator and Stop bar as Manual.
const productionUI = (() => {
  let catalog, setup, revision, enabledState, editing = '', dirty = false, teaching = false, pending = false;
  const axes = ['X', 'Y', 'Z'];
  const pointRows = [];
  const slots = [];
  const el = id => document.getElementById(id);
  const mm = new Intl.NumberFormat('en-US', {useGrouping:false, minimumFractionDigits:3, maximumFractionDigits:3});
  const positionText = value => mm.format(value).replace(/^-0\.000$/, '0.000');
  const coords = values => axes.map(axis => axis + ' ' +
    (Number.isFinite(values?.[axis]) ? positionText(values[axis]) : '—')).join('  ·  ') + ' mm';
  // Keep full precision for the command and JSON even when the display rounds a captured position.
  const positions = new WeakMap();
  function showPosition(input, value) {
    if (Number.isFinite(value)) {
      positions.set(input, value);
      input.value = positionText(value);
    } else {
      positions.delete(input);
      input.value = '';
    }
  }
  const triple = (prefix, title, hint = '') => axes.map(a =>
    `<label>${a}<input type="number" class="target" step="any" inputmode="decimal" id="${prefix}-${a}"
      aria-label="${title} ${a}" placeholder="${hint}"></label>`).join('');
  function fill(prefix, values) {
    for (const a of axes) {
      const input = el(prefix + '-' + a);
      if (prefix === 'initial' || prefix.startsWith('position')) showPosition(input, values?.[a]);
      else input.value = values?.[a] ?? '';
    }
  }
  function read(prefix) {
    return Object.fromEntries(axes.map(a => {
      const input = el(prefix + '-' + a);
      const value = positions.get(input) ?? input.valueAsNumber;
      return [a, Number.isFinite(value) ? value : null];
    }));
  }
  function modified(value) {
    dirty = value;
    el('recipe-dirty').textContent = value ? '미저장' : '';
  }
  function writeRecipe(r = {}) {
    editing = r.name ?? '';
    el('recipe-name').value = editing;
    el('recipe-description').value = r.description ?? '';
    el('recipe-loader').value = r.loader ?? 'Loader1';
    el('recipe-count').value = r.count ?? 1;
    fill('defaults', r.speeds);
    pointRows.forEach((row, i) => {
      const p = r.points?.[i];
      fill('position' + i, p?.position);
      fill('speeds' + i, p?.speeds);
      el('dwell' + i).value = p?.dwell ?? 0;
    });
    markUnused();
    modified(false);
  }
  function markUnused() {
    const n = Number(el('recipe-count').value);
    pointRows.forEach((row, i) => row.classList.toggle('unused', i >= n));
  }
  function readRecipe() {
    return {
      name: el('recipe-name').value.trim(), description: el('recipe-description').value,
      count: Number(el('recipe-count').value), loader: el('recipe-loader').value,
      speeds: read('defaults'),
      points: pointRows.map((_, i) => {
        const position = read('position' + i), speeds = read('speeds' + i);
        const dwell = el('dwell' + i).valueAsNumber;
        if (dwell === 0 && [...Object.values(position), ...Object.values(speeds)].every(v => v === null)) return null;
        return {position, speeds, dwell};
      }),
    };
  }
  async function request(action, data = {}, callback) {
    if (pending) return;
    pending = true;
    try {
      const result = await post('/api/production', {action, ...data});
      callback?.(result);
    } catch (error) {
      el('notice').textContent = error instanceof TypeError ? '접수 여부 미확인' : error.message;
    } finally {
      pending = false;
    }
  }
  function init() {
    el('home-position').innerHTML = triple('initial', '초기 위치');
    el('home-speeds').innerHTML = triple('return', '복귀 속도');
    el('recipe-speeds').innerHTML = triple('defaults', '기본 속도');
    for (let i = 0; i < 4; i++) {
      const row = document.createElement('div');
      row.className = 'sequence-row';
      row.innerHTML = `<strong>${i+1}</strong><select aria-label="실행 순서 ${i+1}"></select><span></span><b></b>`;
      row.querySelector('select').onchange = e => request('select', {row:i, name:e.target.value});
      el('sequence').append(row);
      slots.push(row);
    }
    for (let i = 0; i < 10; i++) {
      const p = 'P' + (i + 1);
      el('recipe-count').add(new Option(i+1, i+1));
      el('teach-point').add(new Option(p, i));
      const row = document.createElement('div');
      row.className = 'point-row';
      row.innerHTML = `<label><input type="radio" name="point" value="${i}" ${i ? '' : 'checked'}> ${p}</label>
        <div><small>목표 위치 (mm)</small><div class="triple">${triple('position'+i, p+' 위치')}</div></div>
        <div><small>PP 속도 (mm/s)</small><div class="triple">${triple('speeds'+i, p+' 속도','기본')}</div></div>
        <label>Dwell (s)<input class="target" id="dwell${i}" type="number" step="any" min="0" inputmode="decimal"></label>`;
      el('recipe-points').append(row);
      pointRows.push(row);
    }
    for (const input of document.querySelectorAll('#home-position input, #recipe-points input[id^="position"]')) {
      input.addEventListener('input', () => positions.delete(input));
      input.addEventListener('blur', () => {
        if (!positions.has(input) && Number.isFinite(input.valueAsNumber)) showPosition(input, input.valueAsNumber);
      });
    }
    writeRecipe();
    el('recipe').oninput = e => {
      if (e.target.type !== 'radio' && e.target.id !== 'recipe-list') modified(true);
      markUnused();
    };
    el('capture-setup').onclick = () => request('capture_setup', {}, p => fill('initial', p));
    el('save-setup').onclick = () => {
      const delay = el('recipe-delay');
      if (!delay.reportValidity()) return;
      request('save_setup', {record:{
        position:read('initial'), speeds:read('return'), recipe_delay_s:delay.valueAsNumber
      }});
    };
    for (const button of document.querySelectorAll('[data-operation-mode]')) {
      button.onclick = () => request('mode', {enabled:button.dataset.operationMode === 'Auto'});
    }
    el('repeat').onclick = () => request('repeat');
    el('auto-start').onclick = () => request('start');
    const discard = () => !dirty || confirm('미저장 변경을 지울까요?');
    el('recipe-load').onclick = () => {
      if (discard()) request('load', {name:el('recipe-list').value}, writeRecipe);
    };
    el('recipe-new').onclick = () => { if (discard()) writeRecipe(); };
    el('recipe-save').onclick = () => {
      const record = readRecipe();
      request('save', {record, new:record.name !== editing});
    };
    el('recipe-copy').onclick = () => {
      const name = prompt('새 Recipe 이름', el('recipe-name').value);
      if (name?.trim()) request('save', {record:{...readRecipe(), name:name.trim()}, new:true});
    };
    el('teach-start').onclick = () => request('teach', {
      record:readRecipe(), point:Number(document.querySelector('input[name="point"]:checked').value)
    }, () => {location.hash = 'manual-control';});
    el('teach-point').onchange = e => request('point', {point:Number(e.target.value)});
    el('teach-next').onclick = () => request('point', {point:(snapshot.auto.teach_point+1)%10});
    el('register').onclick = () => request('register');
    el('teach-end').onclick = () => request('end', {}, () => {location.hash = 'recipe';});
    for (const node of controls()) node.disabled = true;
  }
  function controls() {
    return document.querySelectorAll(':is(#auto-control,#recipe,#auto-setup,#teaching) :is(input,button,select)');
  }
  function renderState(s, ready) {
    const a = s.auto;
    if (!a) return;
    const auto = s.operation_mode === 'Auto';
    const keys = Object.keys(a.recipes);
    const key = JSON.stringify(keys);
    if (catalog !== key) {
      catalog = key;
      for (const select of [el('recipe-list'), ...slots.map(row => row.querySelector('select'))]) {
        const previous = select.value;
        select.replaceChildren(new Option('미선택',''), ...keys.map(k => new Option(k,k)));
        select.value = previous || (select.id === 'recipe-list' ? keys[0] ?? '' : '');
      }
    }
    if (a.setup && JSON.stringify(a.setup) !== setup) {
      setup = JSON.stringify(a.setup);
      fill('initial', a.setup.position);
      fill('return', a.setup.speeds);
      el('recipe-delay').value = a.setup.recipe_delay_s.toFixed(1);
    }
    if (revision !== a.revision && a.draft && (teaching || a.teaching || ownsControls() && revision !== undefined)) {
      const original = editing;
      writeRecipe(a.draft);
      if (a.teaching) {
        if (ownsControls()) editing = original;
        modified(true);
      } else el('recipe-list').value = a.draft.name;
    }
    revision = a.revision;
    teaching = a.teaching;
    const state = [ready, auto, teaching].join('/');
    if (enabledState !== state) {
      enabledState = state;
      for (const node of controls()) {
        node.disabled = !ready || (node.closest('#auto-control') ? !auto : auto || (teaching && !!node.closest('#recipe')));
      }
    }
    for (const button of document.querySelectorAll('[data-operation-mode]')) {
      const selected = button.dataset.operationMode === s.operation_mode;
      button.setAttribute('aria-pressed', String(selected));
      button.disabled = selected || !ready || teaching;
    }
    el('auto-phase').textContent = a.phase;
    el('auto-count').textContent = '총 ' + a.completed + '회 완료';
    el('auto-active').textContent = a.active === null ? '' : [a.rows[a.active], a.point && 'P'+a.point].filter(Boolean).join(' · ');
    el('auto-feedback').textContent = ['virtual', ...(s.target_mode === 'Sync' ? ['physical'] : [])].map(side =>
      (side === 'virtual' ? '가상  ' : '실제  ') + coords(Object.fromEntries(axes.map(axis => [axis,s[side]?.[axis]?.position]))) +
      '  /  ' + Object.entries(s.loaders).map(([name, l]) => name + ' ' + endpointText(l[side]?.feedback)).join(' · ')
    ).join('\n');
    el('repeat').textContent = 'Repeat ' + (a.repeat ? 'ON' : 'OFF');
    el('repeat').setAttribute('aria-pressed', String(a.repeat));
    el('auto-guide').textContent = a.repeat ? '빈 행을 건너뛰고 목록을 반복합니다.' : '목록을 한 번 실행하고 초기 복귀 후 Servo Off합니다.';
    slots.forEach((row,i) => {
      row.classList.toggle('current', (a.active ?? a.row) === i);
      row.querySelector('select').value = a.rows[i];
      row.querySelector('span').textContent = a.recipes[a.rows[i]] ?? '—';
      row.querySelector('b').textContent = a.counts[i] + '회';
    });
    const waiting = ready && auto ? axes.filter(name => !axisFeedback(name).every(axisIdle)) : [];
    const blocker = !auto ? '상단 운전 방식에서 Auto를 선택하세요.' : !a.setup ? 'Device Setup에서 Auto Setup을 저장하세요.' :
      !a.rows.some(Boolean) ? '실행할 Recipe를 선택하세요.' : !s.authority ? 'Motion Server 제어권이 필요합니다.' :
      waiting.length ? waiting.join('·') + '축의 새 지령 준비를 확인하세요.' : '';
    el('auto-blocker').textContent = blocker;
    el('auto-blocker').classList.toggle('attention', auto && !!blocker);
    el('auto-start').disabled = !ready || !!blocker;
    el('setup-save-status').textContent = a.setup_message || (a.setup ? '등록됨' : '설정 필요');
    el('recipe-status').textContent = a.message || a.errors.join(' · ');
    el('teaching').hidden = !teaching;
    if (teaching) {
      el('teach-point').value = a.teach_point;
      el('teach-name').textContent = a.draft.name + ' · ' + a.draft.loader;
      const current = s.target_mode === 'Sync' ? s.physical : s.virtual;
      el('teach-current').textContent = '현재  ' + coords(Object.fromEntries(axes.map(axis => [axis,current[axis]?.position])));
      el('teach-saved').textContent = '등록  ' + coords(a.draft.points[a.teach_point]?.position);
      el('teach-status').textContent = a.message;
    }
    const detail = {
      Auto: (a.rows[a.row] || '미선택') + ' · ' + a.phase,
      Multi: (teaching ? a.draft.name : a.selected ? (keys.indexOf(a.selected)+1) + ' · ' + a.selected : 'Recipe 미선택') +
        (teaching ? ' · P' + (a.teach_point+1) : ''),
      Alignment: s.device_setup?.operation?.action === 'alignment' ? s.device_setup.operation.detail : '정렬 대기',
      ParameterSync: s.pendant_parameter_axis + ' · ' + copyDirections[s.pendant_parameter_side]
    }[s.pendant_mode];
    el('mode-detail').hidden = !detail;
    el('mode-detail').textContent = detail || '';
  }
  return {init, renderState};
})();
const setupProduction = productionUI.init;
const renderProduction = productionUI.renderState;
