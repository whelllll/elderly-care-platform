(function () {
  'use strict';
  const $ = id => document.getElementById('m3-' + id);
  function el(tag, text, className) { const node = document.createElement(tag); if (text != null) node.textContent = text; if (className) node.className = className; return node; }
  function button(text, action, cls = 'btn') { const b = el('button', text, cls); b.type = 'button'; b.addEventListener('click', action); return b; }
  const schemas = {
    caregivers: { label: '护工', key: 'caregiver_id', columns: [['caregiver_id', '编号'], ['caregiver_name', '姓名'], ['org_name', '所属机构'], ['phone', '联系电话'], ['service_area', '标准社区'], ['employment_status', '在岗状态']] },
    certificates: { label: '资质', key: 'certificate_id', columns: [['certificate_id', '编号'], ['caregiver_name', '护工'], ['certificate_no', '证书号码'], ['certificate_type', '证书类型'], ['service_name', '服务项目'], ['qualification_level', '资质等级'], ['valid_from', '生效日期'], ['valid_to', '到期日期'], ['certificate_status', '证书状态']] },
    schedules: { label: '排班', key: 'schedule_id', columns: [['schedule_id', '班次编号'], ['caregiver_name', '护工'], ['org_name', '机构'], ['start_time', '开始时间'], ['end_time', '结束时间'], ['max_orders', '接单上限'], ['assigned_order_count', '累计已接单量'], ['remaining_capacity', '剩余容量'], ['schedule_status', '排班状态']] }
  };
  let api, identity, options, resource = 'caregivers', page = 1, size = 20, total = 0, busy = false, ready = false;
  let query = {}, generation = 0, dialogGeneration = 0, submitting = false, returnFocus;
  let scheduleView = 'list';
  const schedule = window.M3Schedules;
  const canWrite = () => (api?.mode === 'mock' || identity?.permissions?.includes(({caregivers:'caregiver:write',certificates:'caregiver_certificate:write',schedules:'caregiver_schedule:write'})[resource])) && identity?.role_code === 'ORG_MANAGER' && Number.isInteger(identity.org_id) && identity.org_id > 0;
  const statusText = {401:'登录失效，请重新登录',403:'没有权限',404:'记录不存在或不可用',409:'业务冲突',422:'参数不合法',500:'服务内部错误',503:'服务暂不可用；写入结果需核实'};
  const message = error => (error?.code ? '[' + error.code + '] ' : '') + ((statusText[error?.status || error?.code] || '') + ' ' + (error?.message || '请求失败，请稍后重试') + (error?.details ? ' '+JSON.stringify(error.details) : ''));
  function today() { const parts = new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date()); return ['year', 'month', 'day'].map(k => parts.find(p => p.type === k).value).join('-'); }
  function showError(container, error, retry) { if(api?.mode==='api'&&window.App.handleError&&error?.status!==403) window.App.handleError(error); container.replaceChildren(el('p', message(error), 'm3-error')); if (retry) container.append(button('重试', retry)); }
  function select(name, label, rows, valueKey, textKey, all = true) {
    const node = el('select'); node.name = name; node.setAttribute('aria-label', label);
    if (all) node.append(new Option('全部' + label, ''));
    for (const row of rows) node.append(new Option(typeof row === 'string' ? row : row[textKey], typeof row === 'string' ? row : row[valueKey]));
    return node;
  }
  function filterInput(name, label) { const node = el('input'); node.type = 'search'; node.name = name; node.placeholder = label; node.setAttribute('aria-label', label); return node; }
  function filters() {
    const form = $('filter'); form.replaceChildren();
    if (resource === 'caregivers') form.append(filterInput('keyword', '搜索姓名 / 电话'), select('org_id', '机构', options.organizations, 'org_id', 'org_name'), select('service_area', '社区', options.communities), select('employment_status', '在岗状态', ['在岗', '停用', '离职']));
    else if (resource === 'certificates') form.append(select('caregiver_id', '护工', options.caregivers, 'caregiver_id', 'caregiver_name'), filterInput('certificate_no', '搜索证书号码'), select('service_id', '服务项目', options.services, 'service_id', 'service_name'),select('certificate_status','证书状态',['有效','暂停','吊销']));
    else {
      form.append(select('caregiver_id', '护工', options.caregivers, 'caregiver_id', 'caregiver_name'), select('org_id', '机构', options.organizations, 'org_id', 'org_name'), select('schedule_status', '排班状态', ['开放', '关闭', '取消']));
      for (const [name, label] of [['date_from', '区间起始日期（含）'], ['date_to', '区间结束日期（含）']]) { const wrap = el('label', label + ' '), input = el('input'); input.type = 'date'; input.name = name; input.min = '0001-01-01'; input.max = '9999-12-31'; input.setAttribute('aria-label', label); wrap.append(input); form.append(wrap); }
    }
    const submit = el('button', '查询', 'btn btn-soft'); submit.type = 'submit';
    form.append(submit, button('重置', () => { form.reset(); query = {}; page = 1; load(); }));
  }
  function controls() {
    $('prev').disabled = !ready || busy || page <= 1; $('next').disabled = !ready || busy || page * size >= total;
    $('add').disabled = !ready || !canWrite() || submitting; $('size').disabled = !ready;
    document.querySelectorAll('[data-resource]').forEach(b => { b.disabled = !ready || submitting; });
    $('schedule-tools').hidden = resource !== 'schedules';
    const calendar = resource === 'schedules' && scheduleView === 'calendar';
    $('calendar').hidden = !calendar; $('table-wrap').hidden = calendar; $('pagination').hidden = calendar;
    $('month-label').hidden = !calendar;
    ['list', 'calendar'].forEach(view => { $('view-' + view).classList.toggle('active', view === scheduleView); $('view-' + view).setAttribute('aria-pressed', String(view === scheduleView)); $('view-' + view).disabled = !ready || submitting; });
  }
  function render(rows) {
    const schema = schemas[resource]; const tr = el('tr');
    schema.columns.forEach(([, label]) => tr.append(el('th', label))); tr.append(el('th', '操作')); $('head').replaceChildren(tr);
    $('body').replaceChildren();
    for (const item of rows) {
      const row = el('tr');
      for (const [name] of schema.columns) {
        const cell = el('td', name.endsWith('_time') ? schedule.displayTime(item[name]) : item[name] ?? '待后端提供');
        if (name.endsWith('status')) { cell.replaceChildren(el('span', item[name], 'badge ' + ({ 在岗: 'success', 停用: 'warning', 离职: 'muted', 有效: 'success', 暂停: 'warning', 吊销: 'danger', 开放: 'success', 关闭: 'warning', 取消: 'muted' }[item[name]] || 'muted'))); }
        if (resource === 'schedules' && ['assigned_order_count', 'remaining_capacity'].includes(name) && schedule.capacity(item) === '容量信息待后端提供') cell.textContent = '待后端提供';
        if (resource === 'schedules' && name === 'end_time' && schedule.date(item.start_time) !== schedule.date(item.end_time)) cell.append(el('span', '跨日班次', 'm3-date-note'));
        if (name === 'valid_to' && item.valid_to < today()) cell.append(el('span', '已过期（日期提示）', 'm3-date-note'));
        row.append(cell);
      }
      const actions = el('td'); actions.append(button('详情', () => openDetail(item[schema.key]), 'btn btn-sm'));
      if (canWrite()) {
        const edit = button('编辑', () => openEditor(item[schema.key]), 'btn btn-sm btn-soft');
        if (resource === 'schedules' && item.has_dispatches !== false) { edit.disabled = true; edit.title = item.has_dispatches === true ? '已有派单：修改保护规则待确认，暂不开放编辑' : '派单关联信息待后端提供，暂不开放编辑'; }
        actions.append(edit);
      }
      row.append(actions); $('body').append(row);
    }
    if (!rows.length) { const row = el('tr'); const cell = el('td', '没有符合条件的记录', 'table-empty'); cell.colSpan = schema.columns.length + 1; row.append(cell); $('body').append(row); }
  }
  async function load() {
    const ticket = ++generation; busy = true; controls(); $('status').textContent = '正在加载…'; $('body').replaceChildren(); $('calendar').replaceChildren(); $('count').textContent = '';
    $('panel').setAttribute('aria-busy', 'true');
    try {
      if (resource === 'schedules' && scheduleView === 'calendar') {
        if (!$('month').value || !$('month').checkValidity()) throw new Error('请选择有效的日历月份');
        const range = schedule.windowFor($('month').value);
        const from = range.start + 'T00:00:00+08:00', to = range.end + 'T00:00:00+08:00';
        const params = { ...query, date_from: query.date_from && Date.parse(query.date_from) > Date.parse(from) ? query.date_from : from, date_to: query.date_to && Date.parse(query.date_to) < Date.parse(to) ? query.date_to : to };
        const items = Date.parse(params.date_from) >= Date.parse(params.date_to) ? [] : await schedule.allPages(api, params, () => ticket === generation);
        if (ticket !== generation || items == null) return;
        schedule.render($('calendar'), $('month').value, items, openDetail);
        $('status').textContent = items.length ? `日历完整加载 ${items.length} 个班次 · 跨日班次按天分段显示，容量不重复累计` : '当前日历区间没有符合条件的排班';
        return;
      }
      const result = await api.list(resource, { ...query, page, page_size: size });
      if (ticket !== generation) return;
      if (!Array.isArray(result.items) || !Number.isInteger(result.total) || result.total < 0) throw new Error('接口分页响应不符合 M3 契约');
      total = result.total;
      if (page > 1 && (page - 1) * size >= total) { page = Math.max(1, Math.ceil(total / size)); return load(); }
      render(result.items); $('status').textContent = ''; $('count').textContent = `共 ${total} 条 · 第 ${page} / ${Math.max(1, Math.ceil(total / size))} 页`;
    } catch (error) { if (ticket === generation) { total = 0; showError($('status'), error, load); } }
    finally { if (ticket === generation) { busy = false; controls(); $('panel').setAttribute('aria-busy', 'false'); } }
  }
  function openDialog(title) {
    returnFocus = document.activeElement; $('dialog-title').textContent = title; $('dialog-body').replaceChildren(); $('dialog-foot').replaceChildren();
    $('dialog').hidden = false; $('dialog').classList.add('open'); $('close').focus(); return ++dialogGeneration;
  }
  function closeDialog() { if (submitting) return; ++dialogGeneration; $('dialog').hidden = true; $('dialog').classList.remove('open'); $('dialog-body').replaceChildren(); $('dialog-foot').replaceChildren(); returnFocus?.focus(); }
  async function openDetail(id) {
    const r = resource, schema = schemas[r], ticket = openDialog(schema.label + '详情'); $('dialog-body').textContent = '正在加载详情…';
    async function read() {
      try {
        const item = await api.detail(r, id); if (ticket !== dialogGeneration) return;
        const list = el('dl', null, 'm3-details');
        schema.columns.forEach(([name, label]) => {
          const unknownCapacity = r === 'schedules' && ['assigned_order_count', 'remaining_capacity'].includes(name) && schedule.capacity(item) === '容量信息待后端提供';
          list.append(el('dt', label), el('dd', unknownCapacity ? '待后端提供' : name.endsWith('_time') ? schedule.displayTime(item[name]) : item[name] ?? '待后端提供'));
        });
        if (r === 'caregivers') list.append(el('dt', '机构编号'), el('dd', item.org_id));
        else if (r === 'certificates') {
          list.append(el('dt', '护工编号'), el('dd', item.caregiver_id), el('dt', '服务项目编号'), el('dd', item.service_id));
          list.append(el('dt', '有效期提示'), el('dd', item.valid_to < today() ? '已过期；证书状态未改变' : item.valid_from > today() ? '尚未生效' : '当前日期在有效期内（含首尾日期）'));
        }
        else {
          list.append(el('dt', '护工编号'), el('dd', item.caregiver_id), el('dt', '机构编号'), el('dd', item.org_id ?? '待后端提供'), el('dt', '容量快照'), el('dd', schedule.capacity(item)), el('dt', '修改保护'), el('dd', item.has_dispatches === false ? '查询时无关联派单；保存时仍需后端复核' : '存在派单或关联信息未知，修改规则待确认，暂不开放编辑'), el('dt', '区间规则'), el('dd', '[开始, 结束)，允许跨日及首尾相接。容量按派单编号去重，完成不释放累计量。'));
        }
        $('dialog-body').replaceChildren(list);
        $('dialog-foot').replaceChildren(button('关闭', closeDialog));
      } catch (error) { if (ticket === dialogGeneration) showError($('dialog-body'), error, read); }
    }
    await read();
  }
  function field(name, label, node, value, maxLength) {
    const wrap = el('div', null, 'field'); const title = el('label', label + ' *');
    node.id = 'm3-edit-' + name; title.htmlFor = node.id; node.name = name; node.required = true;
    if (maxLength) node.maxLength = maxLength;
    if (value != null) node.value = value;
    wrap.append(title, node); return wrap;
  }
  async function openEditor(id = null) {
    if (!canWrite()) return;
    const r = resource, ticket = openDialog((id == null ? '新增' : '编辑') + schemas[r].label);
    $('dialog-body').textContent = '正在加载表单…';
    async function prepare() {
      try {
        const [freshOptions, item] = await Promise.all([api.options(), id == null ? Promise.resolve({}) : api.detail(r, id)]);
        if (ticket !== dialogGeneration) return;
        options = freshOptions;
        if (r === 'schedules' && id != null && item.has_dispatches !== false) { $('dialog-body').textContent = '已有派单或关联信息未知：班次修改保护规则待确认，暂不开放编辑。'; return; }
        const form = el('form'); form.id = 'm3-edit-form'; const errorBox = el('p', null, 'm3-form-error'); errorBox.setAttribute('role', 'alert');
        const grid = el('div', null, 'form-grid');
        const text = () => { const n = el('input'); n.type = 'text'; return n; };
        if (r === 'caregivers') {
          grid.append(field('caregiver_name', '姓名', text(), item.caregiver_name, 50), field('phone', '联系电话', text(), item.phone, 20), field('org_id', '所属机构', select('org_id', '机构', options.organizations.filter(o => o.org_id === identity.org_id), 'org_id', 'org_name', false), item.org_id ?? identity.org_id), field('service_area', '标准社区', select('service_area', '社区', options.communities, null, null, false), item.service_area), field('employment_status', '在岗状态', select('employment_status', '状态', ['在岗', '停用', '离职'], null, null, false), item.employment_status ?? '在岗'));
          grid.append(el('p', '必填项标记 *。服务区域仅选择一个标准社区；主键由后端生成。', 'm3-form-hint'));
        } else if (r === 'certificates') {
          grid.append(field('caregiver_id', '护工', select('caregiver_id', '护工', options.caregivers, 'caregiver_id', 'caregiver_name', false), item.caregiver_id), field('certificate_no', '证书号码', text(), item.certificate_no, 50), field('certificate_type', '证书类型', text(), item.certificate_type, 50), field('service_id', '授权服务项目', select('service_id', '项目', options.services, 'service_id', 'service_name', false), item.service_id), field('qualification_level', '资质等级', text(), item.qualification_level, 30));
          for (const [name, label] of [['valid_from', '生效日期'], ['valid_to', '到期日期']]) { const date = el('input'); date.type = 'date'; grid.append(field(name, label, date, item[name])); }
          grid.append(field('certificate_status', '证书状态', select('certificate_status', '状态', ['有效', '暂停', '吊销'], null, null, false), item.certificate_status ?? '有效'));
          grid.append(el('p', '同一护工同一证书仅登记一条、授权一个项目。过期仅作日期提示，不改变证书状态。', 'm3-form-hint'));
        } else {
          grid.append(field('caregiver_id', '护工', select('caregiver_id', '护工', options.caregivers, 'caregiver_id', 'caregiver_name', false), item.caregiver_id));
          for (const [name, label] of [['start_time', '开始时间（北京时间）'], ['end_time', '结束时间（北京时间）']]) { const input = el('input'); input.type = 'datetime-local'; input.step = '1'; input.min = '0001-01-01T00:00'; input.max = '9999-12-31T23:59:59'; grid.append(field(name, label, input, schedule.inputTime(item[name]))); }
          const capacity = el('input'); capacity.type = 'number'; capacity.min = '1'; capacity.max = '2147483647'; capacity.step = '1';
          grid.append(field('max_orders', '累计接单上限', capacity, item.max_orders), field('schedule_status', '排班状态', select('schedule_status', '状态', ['开放', '关闭', '取消'], null, null, false), item.schedule_status ?? '开放'));
          grid.append(el('p', '只编辑护工、起止时间、接单上限和状态。开放及关闭班次均检查重叠，取消班次不参与；允许跨日及首尾相接。最终冲突由后端事务校验。', 'm3-form-hint'));
        }
        form.append(errorBox, grid); $('dialog-body').replaceChildren(form);
        const save = el('button', '保存', 'btn btn-primary'); save.type = 'submit'; save.setAttribute('form', form.id);
        const communityMissing = r === 'caregivers' && (!options.communities.length || Boolean(options.communityError));
        const communityBlocked = communityMissing && id == null;
        if (communityBlocked) { errorBox.textContent = options.communityError || '标准社区目录为空，暂不能保存护工，请联系接口负责人'; save.disabled = true; }
        if (communityMissing && id != null) {
          const area = form.elements.service_area;
          area.replaceChildren(new Option(item.service_area, item.service_area)); area.disabled = true;
          errorBox.textContent = '标准社区目录不可用：原社区只读保留，本次仅可修改其他字段。';
        }
        $('dialog-foot').replaceChildren(button('取消', closeDialog), save);
        form.addEventListener('submit', async e => {
          e.preventDefault(); if (communityBlocked || submitting || !form.reportValidity()) return;
          const body = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, v.trim()]));
          if (Object.values(body).some(v => !v)) { errorBox.textContent = '必填项不能只包含空格。'; return; }
          if (r === 'caregivers') body.org_id = Number(body.org_id);
          else if (r === 'certificates') {
            body.caregiver_id = Number(body.caregiver_id); body.service_id = Number(body.service_id);
            if (body.valid_to < body.valid_from) { errorBox.textContent = '到期日期不得早于生效日期。'; return; }
          }
          else {
            body.caregiver_id = Number(body.caregiver_id); body.max_orders = Number(body.max_orders);
            body.start_time = schedule.iso(body.start_time); body.end_time = schedule.iso(body.end_time);
            if (!(Date.parse(body.end_time) > Date.parse(body.start_time))) { errorBox.textContent = '结束时间必须晚于开始时间；允许跨日及首尾相接。'; return; }
            if (!Number.isInteger(body.max_orders) || body.max_orders < 1 || body.max_orders > 2147483647) { errorBox.textContent = '接单上限必须为1至2147483647的整数。'; return; }
          }
          submitting = true; controls(); errorBox.textContent = ''; save.textContent = '保存中…';
          const nodes = [...form.elements, ...$('dialog-foot').querySelectorAll('button'), $('close')]; const oldDisabled = nodes.map(n => n.disabled); nodes.forEach(n => { n.disabled = true; });
          try {
            await api.save(r, id, body);
            submitting = false; closeDialog();
            window.App.toast(api.mode === 'mock' ? '演示数据已保存（仅内存，刷新即重置）' : '保存成功', 'success');
            await load();
          } catch (error) { errorBox.textContent = message(error); }
          finally { submitting = false; nodes.forEach((n, i) => { n.disabled = oldDisabled[i]; }); save.textContent = '保存'; controls(); }
        });
        form.querySelector('input,select')?.focus();
      } catch (error) { if (ticket === dialogGeneration) showError($('dialog-body'), error, prepare); }
    }
    await prepare();
  }
  async function boot() {
    ready = false; controls(); $('status').textContent = '正在加载身份和筛选选项…';
    try {
      api = api || window.M3API.create(window.M3_CONFIG);
      $('mode').textContent = api.mode === 'mock' ? 'Mock 演示 · 全部数据为虚构，仅保存在内存，刷新即重置；演示操作身份：机构负责人，与公共壳演示账号无业务关联。' : '真实 API 模式 · 仅允许连接独立测试库；身份与请求由公共模块提供。';
      identity = await api.identity(); options = await api.options();
      if (!identity || !Array.isArray(options?.organizations) || !Array.isArray(options?.communities) || !Array.isArray(options?.services) || !Array.isArray(options?.caregivers)) throw new Error('身份或选项响应不符合 M3 接入约定');
      window.dispatchEvent(new CustomEvent('m3-ready',{detail:{api,identity,options}})); ready = true; $('size').value=String(size); filters(); controls(); await load();
    } catch (error) { showError($('status'), error, boot); }
  }
  window.addEventListener('m3-session-expired',()=>{ready=false;identity=null;options=null;++generation;++dialogGeneration;$('body').replaceChildren();$('calendar').replaceChildren();$('filter').replaceChildren();submitting=false;closeDialog();controls();$('status').textContent='登录已失效，写入已禁用。';});
  document.addEventListener('DOMContentLoaded', async () => {
    if (window.App.isRealMode?.()) { if(!Api.getToken()||Api.getToken()==='mock-token') return; try { await Api.me(); } catch(error) { return; } } else if (!window.App.getUser()) return;
    $('month').value = today().slice(0, 7);
    $('month').required = true;
    $('month').addEventListener('change', load);
    ['list', 'calendar'].forEach(view => $('view-' + view).addEventListener('click', () => { scheduleView = view; load(); }));
    $('filter').addEventListener('submit', e => {
      e.preventDefault(); const params = Object.fromEntries(new FormData(e.target));
      if (resource === 'schedules') {
        if (Boolean(params.date_from)!==Boolean(params.date_to)) { window.App.toast('请同时填写区间起始和结束日期','error'); return; }
        if (params.date_from && params.date_to && params.date_to < params.date_from) { window.App.toast('结束日期不得早于起始日期', 'error'); return; }
        params.date_from = params.date_from ? params.date_from + 'T00:00:00+08:00' : '';
        params.date_to = params.date_to ? schedule.addDay(params.date_to) + 'T00:00:00+08:00' : '';
        if (params.date_to && !Number.isFinite(Date.parse(params.date_to))) { window.App.toast('结束日期无法转换为查询上界，请缩小日期范围', 'error'); return; }
      }
      query = params; page = 1; load();
    });
    $('prev').addEventListener('click', () => { page--; load(); }); $('next').addEventListener('click', () => { page++; load(); });
    $('size').addEventListener('change', e => { size = Number(e.target.value); page = 1; load(); });
    $('close').addEventListener('click', closeDialog);
    $('add').addEventListener('click', () => openEditor());
    document.querySelectorAll('[data-resource]').forEach(tab => tab.addEventListener('click', () => {
      if (!ready || submitting || tab.dataset.resource === resource) return;
      resource = tab.dataset.resource; page = 1; query = {};
      document.querySelectorAll('[data-resource]').forEach(b => { const active = b === tab; b.classList.toggle('active', active); b.setAttribute('aria-selected', String(active)); });
      $('panel').setAttribute('aria-labelledby', tab.id); $('add').textContent = '+ 新增' + schemas[resource].label; filters(); load();
    }));
    $('dialog').addEventListener('keydown', e => {
      if (e.key === 'Escape') closeDialog();
      if (e.key === 'Tab') { const focusable = [...$('dialog').querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled)')]; const first = focusable[0], last = focusable.at(-1); if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); } else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); } }
    });
    boot();
  });
})();
