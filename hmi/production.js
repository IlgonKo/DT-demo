// Auto Control and Recipe use the same connection, operator and Stop bar as Manual.
const productionUI = (() => {
  let catalog, setup, revision, enabledState, editing = '', dirty = false, teaching = false, pending = false;
  const axes = ['X', 'Y', 'Z'];
  const loaderNames = ['Loader1', 'Loader2'];
  const loaderFields = (prefix, title) => loaderNames.map(name =>
    `<label>${name}<select id="${prefix}-${name}" aria-label="${title} ${name}">
      <option value="">선택</option><option>Unload</option><option>Load</option></select></label>`).join('');
  function fillLoaders(prefix, values) {
    for (const name of loaderNames) el(prefix + '-' + name).value = values?.[name] ?? '';
  }
  function readLoaders(prefix) {
    return Object.fromEntries(loaderNames.map(name => [name, el(prefix + '-' + name).value]));
  }
  const loaderText = values => loaderNames.map(name => name + ' ' + (values?.[name] || '—')).join(' · ');
  const pointRows = [];
  const slots = [];
  const el = id => document.getElementById(id);
  const coords = values => axes.map(axis => axis + ' ' +
    (Number.isFinite(values?.[axis]) ? motionNumbers.position(values[axis]) : '—')).join('  ·  ') + ' mm';
  const triple = (prefix, title, hint = '') => axes.map(a =>
    `<label>${a}<input type="number" class="target" inputmode="decimal" id="${prefix}-${a}"
      aria-label="${title} ${a}" placeholder="${hint}"></label>`).join('');
  function fill(prefix, values) {
    for (const a of axes) {
      const input = el(prefix + '-' + a);
      motionNumbers.set(input, values?.[a]);
    }
  }
  function read(prefix) {
    return Object.fromEntries(axes.map(a => {
      const input = el(prefix + '-' + a);
      const value = motionNumbers.read(input);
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
    el('recipe-count').value = r.count ?? 1;
    fill('defaults', r.speeds);
    pointRows.forEach((row, i) => {
      const p = r.points?.[i];
      fill('position' + i, p?.position);
      fillLoaders('point' + i, p?.loaders);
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
      count: Number(el('recipe-count').value),
      speeds: read('defaults'),
      points: pointRows.map((_, i) => {
        const position = read('position' + i), speeds = read('speeds' + i);
        const dwell = el('dwell' + i).valueAsNumber;
        const loaders = readLoaders('point' + i);
        if (!Object.values(loaders).some(Boolean) && dwell === 0 &&
            [...Object.values(position), ...Object.values(speeds)].every(v => v === null)) return null;
        return {position, loaders, speeds, dwell};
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
  function buildSlots(count) {
    slots.length = 0;
    el('sequence').replaceChildren();
    for (let i = 0; i < count; i++) {
      const row = document.createElement('div');
      row.className = 'sequence-row';
      row.innerHTML = `<strong>${i+1}</strong><select aria-label="실행 순서 ${i+1}"></select><span></span><b></b>`;
      row.querySelector('select').onchange = e => request('select', {row:i, name:e.target.value});
      el('sequence').append(row);
      slots.push(row);
    }
    catalog = enabledState = undefined;
  }
  function init() {
    el('home-position').innerHTML = triple('initial', '초기 위치');
    el('home-loaders').innerHTML = loaderFields('initial', '초기 위치');
    el('home-speeds').innerHTML = triple('return', '복귀 속도');
    el('recipe-speeds').innerHTML = triple('defaults', '기본 속도');
    for (let i = 0; i < 10; i++) {
      const p = 'P' + (i + 1);
      el('recipe-count').add(new Option(i+1, i+1));
      el('teach-point').add(new Option(p, i));
      const row = document.createElement('div');
      row.className = 'point-row';
      row.innerHTML = `<label><input type="radio" name="point" value="${i}" ${i ? '' : 'checked'}> ${p}</label>
        <div><small>목표 위치 (mm)</small><div class="triple">${triple('position'+i, p+' 위치')}</div></div>
        <div class="loader-targets">${loaderFields('point'+i,p)}</div>
        <div><small>PP 속도 (mm/s)</small><div class="triple">${triple('speeds'+i, p+' 속도','기본')}</div></div>
        <label>Dwell (s)<input class="target" id="dwell${i}" type="number" step="any" min="0" inputmode="decimal"></label>`;
      el('recipe-points').append(row);
      pointRows.push(row);
    }
    for (const field of document.querySelectorAll('#auto-setup .triple input, #recipe .triple input')) {
      motionNumbers.bind(field, field.id.startsWith('initial-') || field.id.startsWith('position'));
    }
    writeRecipe();
    el('recipe').oninput = e => {
      if (e.target.type !== 'radio' && e.target.id !== 'recipe-list') modified(true);
      markUnused();
    };
    el('capture-setup').onclick = () => request('capture_setup', {}, p => {
      fill('initial', p.position);
      fillLoaders('initial', p.loaders);
    });
    el('save-setup').onclick = () => {
      const delay = el('recipe-delay');
      if (!motionNumbers.check(el('auto-setup')) || !delay.reportValidity()) return;
      request('save_setup', {record:{
        position:read('initial'), loaders:readLoaders('initial'), speeds:read('return'), recipe_delay_s:delay.valueAsNumber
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
      if (!motionNumbers.check(el('recipe'))) return;
      const record = readRecipe();
      request('save', {record, new:record.name !== editing});
    };
    el('recipe-copy').onclick = () => {
      if (!motionNumbers.check(el('recipe'))) return;
      const name = prompt('새 Recipe 이름', el('recipe-name').value);
      if (name?.trim()) request('save', {record:{...readRecipe(), name:name.trim()}, new:true});
    };
    el('teach-start').onclick = () => {
      if (!motionNumbers.check(el('recipe'))) return;
      request('teach', {
        record:readRecipe(), point:Number(document.querySelector('input[name="point"]:checked').value)
      }, () => {location.hash = 'manual-control';});
    };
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
    if (a.rows.length !== slots.length) buildSlots(a.rows.length);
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
      fillLoaders('initial', a.setup.loaders);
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
    el('auto-active').textContent = a.active === null ? '' : [(a.active+1)+'행', a.rows[a.active], a.point && 'P'+a.point].filter(Boolean).join(' · ');
    el('auto-loaders').textContent = a.loader_goals ? '목표  ' + loaderText(a.loader_goals) : '';
    el('sequence-count').textContent = a.rows.filter(Boolean).length + ' / ' + a.rows.length;
    el('auto-feedback').textContent = ['virtual', ...(s.target_mode === 'Sync' ? ['physical'] : [])].map(side =>
      (side === 'virtual' ? '가상  ' : '실제  ') + coords(Object.fromEntries(axes.map(axis => [axis,s[side]?.[axis]?.position]))) +
      '  /  ' + Object.entries(s.loaders).map(([name, l]) => name + ' ' + endpointText(l[side]?.feedback)).join(' · ')
    ).join('\n');
    el('repeat').textContent = 'Repeat ' + (a.repeat ? 'ON' : 'OFF');
    el('repeat').setAttribute('aria-pressed', String(a.repeat));
    el('auto-guide').textContent = a.repeat ? '빈 행을 건너뛰고 목록을 반복합니다.' : '목록을 한 번 실행하고 초기 복귀 후 Servo Off합니다.';
    const visible = !el('auto-control').hidden;
    slots.forEach((row,i) => {
      const current = visible && (a.active ?? a.row) === i;
      if (current && !row.classList.contains('current')) {
        const list = el('sequence');
        const top = row.offsetTop, bottom = top + row.offsetHeight;
        if (top < list.scrollTop) list.scrollTop = top;
        else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight;
      }
      row.classList.toggle('current', current);
      row.querySelector('select').value = a.rows[i];
      row.querySelector('span').textContent = a.rows[i] ? a.recipes[a.rows[i]] + '점' : '—';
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
      el('teach-name').textContent = a.draft.name;
      const side = s.target_mode === 'Sync' ? 'physical' : 'virtual';
      const current = Object.fromEntries(axes.map(axis => [axis, s[side]?.[axis]?.position]));
      const loaders = Object.fromEntries(loaderNames.map(name => [name, endpointText(s.loaders[name]?.[side]?.feedback)]));
      const saved = a.draft.points[a.teach_point];
      el('teach-current').textContent = '현재  ' + coords(current) + ' · ' + loaderText(loaders);
      el('teach-saved').textContent = '등록  ' + coords(saved?.position) + ' · ' + loaderText(saved?.loaders);
      el('teach-status').textContent = a.message;
    }
    const detail = {
      Auto: ((a.active ?? a.row)+1) + '행 · ' + (a.rows[a.active ?? a.row] || '미선택') + ' · ' + a.phase,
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
