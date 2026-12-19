/* M4 健康监测页面：Mock 可用；Real 模式调用 /api/m4/*，失败不回退 Mock。 */
(function () {
  const PAGE_SIZE = 8;
  const state = {
    elderId: null,
    tab: "events",
    events: { page: 1, size: PAGE_SIZE, total: 0, items: [] },
    vitals: { page: 1, size: PAGE_SIZE, total: 0, items: [] },
    devices: { page: 1, size: PAGE_SIZE, total: 0, items: [] },
    selectedEvent: null,
    elders: [],
    eventSort: "desc"
  };

  const real = () => (window.__APP_CONFIG__ || {}).mode === "real";
  const can = action => !real() || (window.Api && Api.can(action));
  const mockElderId = name => ((MOCK.elders || []).find(e => e.elder_name === name) || {}).elder_id;
  const mockElderName = id => ((MOCK.elders || []).find(e => String(e.elder_id) === String(id)) || {}).elder_name || id;
  const findMockEvent = id => (MOCK.events || []).find(e =>
    String(e.event_id != null ? e.event_id : e.id) === String(id) ||
    String(e.id) === String(id)
  );
  const nowLocal = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 19);

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c])); }
  function badge(status) {
    const map = {"待响应":"danger","处置中":"warning","已闭环":"success","已误报":"muted","正常":"success","故障":"danger","报废":"muted"};
    return `<span class="badge ${map[status] || "muted"}">${esc(status)}</span>`;
  }
  function emptyRow(cols, text) { return `<tr><td colspan="${cols}" class="table-empty">${text || "暂无数据"}</td></tr>`; }
  function pager(el, page, total, size) {
    if (!el) return;
    const pages = Math.max(1, Math.ceil(total / size));
    el.innerHTML = `<span class="small muted">共 ${total} 条 · 第 ${page}/${pages} 页</span>
      <span class="pagination">
        <button ${page <= 1 ? "disabled" : ""} data-page="${page - 1}">‹</button>
        <button class="active">${page}</button>
        <button ${page >= pages ? "disabled" : ""} data-page="${page + 1}">›</button>
      </span>`;
    el.querySelectorAll("button[data-page]").forEach(btn => btn.addEventListener("click", () => {
      const p = Number(btn.dataset.page);
      if (p >= 1 && p <= pages) { state[state.tab].page = p; loadTab(); }
    }));
  }
  function setBusy(text) {
    const el = $("loadingMask");
    if (!el) return;
    el.textContent = text || "加载中...";
    el.classList.toggle("hidden", !text);
  }
  function handleError(err) {
    if (window.App && App.handleError) App.handleError(err);
    else if (window.App) App.toast((err && err.message) || "请求失败", "error");
  }

  async function elderOptions() {
    if (!real()) return MOCK.elders || [];
    const user = (window.Api && Api.getCurrentUser()) || {};
    const q = new URLSearchParams(location.search).get("elder_id");
    let list = [];
    try {
      const data = await Api.get("/api/m1/elders", { page: 1, page_size: 100 });
      list = (data.items || []).map(e => ({
        elder_id: e.elder_id, elder_name: e.elder_name,
        community_name: e.community_name || "", archive_status: e.archive_status || "正常"
      }));
    } catch (err) { handleError(err); }
    const preferred = q ? Number(q) : (user.elder_id ? Number(user.elder_id) : null);
    if (preferred && !list.some(e => Number(e.elder_id) === preferred)) {
      list.unshift({ elder_id: preferred, elder_name: `老人 ${preferred}`, community_name: "", archive_status: "正常" });
    } else if (preferred) {
      list = [list.find(e => Number(e.elder_id) === preferred), ...list.filter(e => Number(e.elder_id) !== preferred)];
    }
    return list;
  }

  async function initElderSelector() {
    const options = await elderOptions();
    state.elders = options;
    const sel = $("elderSelect");
    if (!sel) return;
    if (!options.length) {
      state.elderId = null;
      sel.innerHTML = `<option value="">请从老人服务选择老人</option>`;
      return;
    }
    sel.innerHTML = `<option value="all">全部老人</option>` + options.map(e =>
      `<option value="${e.elder_id}">${esc(e.elder_name)} · ${esc(e.community_name || "—")}</option>`).join("");
    const query = new URLSearchParams(location.search).get("elder_id");
    const preferred = query && options.some(e => String(e.elder_id) === String(query)) ? String(query) : "all";
    state.elderId = preferred;
    sel.value = preferred;
    sel.addEventListener("change", () => {
      state.elderId = sel.value === "all" ? "all" : Number(sel.value);
      state.events.page = state.vitals.page = state.devices.page = 1;
      syncElderActions();
      loadSummary();
      loadTab();
    });
  }

  async function mockPage(kind, params) {
    const all = kind === "events" ? MOCK.events
      : kind === "vitals" ? MOCK.vitals : MOCK.devices;
    let rows = all.filter(x => {
      if (state.elderId === "all") return true;
      const id = x.elder_id || mockElderId(x.elder);
      return String(id) === String(state.elderId);
    });
    if (kind === "events") {
      if (params.event_status) rows = rows.filter(x => x.status === params.event_status);
      if (params.event_level) rows = rows.filter(x => x.level === params.event_level);
    }
    if (kind === "vitals") {
      if (params.indicator_type) rows = rows.filter(x => x.type === params.indicator_type);
      if (params.is_abnormal === "true") rows = rows.filter(x => x.abnormal === true);
    }
    if (kind === "devices") {
      if (params.status) rows = rows.filter(x => x.status === params.status);
      if (params.active_only === "true") rows = rows.filter(x => !x.unbind_time);
    }
    const page = Number(params.page || 1), size = Number(params.page_size || PAGE_SIZE);
    return { items: rows.slice((page - 1) * size, page * size), total: rows.length, page, page_size: size };
  }

  async function apiPage(path, params) {
    if (!real()) return mockPage(path.includes("events") ? "events" : path.includes("vitals") ? "vitals" : "devices", params);
    return Api.page(path, params);
  }

  async function apiAll(kind, params) {
    if (!real()) return mockPage(kind, params);
    const base = kind === "events" ? "/events" : kind === "vitals" ? "/vitals" : "/devices";
    const elders = state.elders || [];
    let rows = [];
    if (kind === "events") {
      try {
        // 后端提供跨老人事件接口：一次请求，DataScope 由服务端过滤。
        const all = await Api.get("/api/m4/events", {
          page: 1, page_size: 200,
          event_status: params.event_status || undefined,
          event_level: params.event_level || undefined
        });
        rows = all.items || [];
      } catch (err) {
        if (!err || err.status !== 404) throw err;
        // 兼容尚未部署全局接口的环境，退回按老人聚合。
        const results = await Promise.all(elders.map(e => Api.get(`/api/m4/elders/${e.elder_id}/events`, { page: 1, page_size: 200 })));
        results.forEach((r, i) => (r.items || []).forEach(x => rows.push(Object.assign({ elder_name: elders[i].elder_name }, x))));
      }
    } else {
      const results = await Promise.all(elders.map(e => Api.get(`/api/m4/elders/${e.elder_id}${base}`, { page: 1, page_size: 200 })));
      results.forEach((r, i) => (r.items || []).forEach(x => rows.push(Object.assign({ elder_name: elders[i].elder_name }, x))));
    }
    if (kind === "events") {
      if (params.event_status) rows = rows.filter(x => (x.event_status || x.status) === params.event_status);
      if (params.event_level) rows = rows.filter(x => (x.event_level || x.level) === params.event_level);
    } else if (kind === "vitals") {
      if (params.indicator_type) rows = rows.filter(x => (x.indicator_type || x.type) === params.indicator_type);
      if (params.is_abnormal === "true") rows = rows.filter(x => x.is_abnormal === true || x.abnormal === true);
    } else {
      if (params.status) rows = rows.filter(x => (x.device_status || x.status) === params.status);
      if (params.active_only === "true") rows = rows.filter(x => !x.unbind_time);
    }
    const page = Number(params.page || 1), size = Number(params.page_size || 8);
    return { items: rows.slice((page - 1) * size, page * size), total: rows.length, page, page_size: size };
  }

  async function listEvents(params) {
    const allParams = { ...params, page: 1, page_size: 200 };
    const data = state.elderId === "all"
      ? await apiAll("events", allParams)
      : await apiPage(`/api/m4/elders/${state.elderId}/events`, allParams);
    const rows = (data.items || []).slice().sort((a, b) => {
      const av = String(a.happen_time || a.deadline || "");
      const bv = String(b.happen_time || b.deadline || "");
      return state.eventSort === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
    });
    const page = Number(params.page || 1), size = Number(params.page_size || PAGE_SIZE);
    return { items: rows.slice((page - 1) * size, page * size), total: rows.length, page, page_size: size };
  }
  async function listVitals(params) {
    return state.elderId === "all" ? apiAll("vitals", params) : apiPage(`/api/m4/elders/${state.elderId}/vitals`, params);
  }
  async function listDevices(params) {
    return state.elderId === "all" ? apiAll("devices", params) : apiPage(`/api/m4/elders/${state.elderId}/devices`, params);
  }

  async function loadSummary() {
    if (!state.elderId) return;
    try {
      const [ev, vt, dv] = await Promise.all([
        listEvents({ page: 1, page_size: 100 }),
        listVitals({ page: 1, page_size: 1 }),
        listDevices({ page: 1, page_size: 1, active_only: "true" })
      ]);
      $("kpiEvents").textContent = ev.total || 0;
      $("kpiVitals").textContent = vt.total || 0;
      $("kpiDevices").textContent = dv.total || 0;
      const pending = (ev.items || []).filter(e => (e.status || e.event_status) === "待响应").length;
      const handling = (ev.items || []).filter(e => (e.status || e.event_status) === "处置中").length;
      if ($("kpiEventsSub")) $("kpiEventsSub").textContent = `待响应 ${pending} · 处置中 ${handling}`;
    } catch (err) { handleError(err); }
  }

  async function loadTab() {
    if (!state.elderId) return;
    setBusy("加载中...");
    try {
      if (state.tab === "events") {
        const params = { page: state.events.page, page_size: state.events.size, event_status: $("eventStatus").value, event_level: $("eventLevel").value };
        const data = await listEvents(params);
        state.events = { ...state.events, ...data };
        renderEvents(data);
      } else if (state.tab === "vitals") {
        const params = { page: state.vitals.page, page_size: state.vitals.size, indicator_type: $("vitalType").value, is_abnormal: $("vitalAbnormal").value };
        const data = await listVitals(params);
        state.vitals = { ...state.vitals, ...data };
        renderVitals(data);
      } else {
        const params = { page: state.devices.page, page_size: state.devices.size, status: $("deviceStatus").value, active_only: $("deviceActive").value };
        const data = await listDevices(params);
        state.devices = { ...state.devices, ...data };
        renderDevices(data);
      }
    } catch (err) { handleError(err); }
    finally { setBusy(""); }
  }

  function renderEvents(data) {
    $("eventsBody").innerHTML = (data.items || []).map(e => {
      const id = e.event_id || e.id;
      const status = e.event_status || e.status;
      const elder = e.elder_name || e.elder || mockElderName(e.elder_id);
      const actions = [`<button class="btn btn-sm" onclick="HealthPage.openEvent('${String(id).replace(/'/g, "")}')">详情</button>`];
      if (status === "待响应" && can("emergency:accept")) actions.push(`<button class="btn btn-sm btn-soft" onclick="HealthPage.acceptEvent('${String(id).replace(/'/g, "")}')">接单</button>`);
      if (status === "处置中" && can("emergency:close")) actions.push(`<button class="btn btn-sm btn-soft" onclick="HealthPage.openClose('${String(id).replace(/'/g, "")}')">闭环</button>`);
      return `<tr>
        <td><span class="mono">${esc(id)}</span></td><td>${esc(elder)}</td>
        <td>${esc(e.event_level || e.level)}</td><td>${esc(e.trigger_source || e.source)}</td>
        <td>${esc(e.response_deadline || e.deadline)}</td><td>${esc(e.responder_name || e.responder || "—")}</td>
        <td>${badge(status)}</td><td>${actions.join(" ")}</td></tr>`;
    }).join("") || emptyRow(8, "当前范围暂无应急事件");
    pager($("eventsPager"), data.page || 1, data.total || 0, data.page_size || state.events.size);
  }

  function renderVitals(data) {
    $("vitalsBody").innerHTML = (data.items || []).map(v => `<tr>
      <td>${esc(v.collect_time || v.time)}</td><td>${esc(v.elder_name || v.elder || mockElderName(v.elder_id))}</td>
      <td>${esc(v.indicator_type || v.type)}</td><td>${esc(v.indicator_value || v.value)}</td>
      <td>${v.is_abnormal || v.abnormal ? '<span class="badge danger">异常</span>' : '<span class="badge success">正常</span>'}</td>
      <td class="mono">${esc(v.device_sn || v.device || "")}</td></tr>`).join("") || emptyRow(6, "当前范围暂无体征记录");
    pager($("vitalsPager"), data.page || 1, data.total || 0, data.page_size || state.vitals.size);
  }

  function renderDevices(data) {
    $("devicesBody").innerHTML = (data.items || []).map(d => `<tr>
      <td class="mono">${esc(d.device_id || d.id)}</td><td>${esc(d.device_sn || d.sn)}</td>
      <td>${esc(d.elder_name || d.elder || mockElderName(d.elder_id))}</td><td>${esc(d.device_type || d.type)}</td>
      <td>${esc(d.install_position || d.position)}</td><td>${esc(d.bind_time || d.bind)}</td><td>${badge(d.device_status || d.status)}</td></tr>`).join("") || emptyRow(7, "当前范围暂无设备");
    pager($("devicesPager"), data.page || 1, data.total || 0, data.page_size || state.devices.size);
  }

  async function getEvent(id) {
    if (!real()) return findMockEvent(id);
    return Api.get(`/api/m4/events/${id}`);
  }

  async function openEvent(id) {
    try {
      const e = await getEvent(id);
      if (!e) return;
      state.selectedEvent = e;
      const status = e.event_status || e.status;
      $("eventDetailBody").innerHTML = `
        <div class="grid grid-2">
          <div><span class="small muted">事件编号</span><div class="mono">${esc(e.event_id || e.id)}</div></div>
          <div><span class="small muted">老人</span><div>${esc(e.elder_name || e.elder || mockElderName(e.elder_id))}</div></div>
          <div><span class="small muted">等级 / 来源</span><div>${esc(e.event_level || e.level)} / ${esc(e.trigger_source || e.source)}</div></div>
          <div><span class="small muted">状态</span><div>${badge(status)}</div></div>
          <div><span class="small muted">发生时间</span><div>${esc(e.happen_time || "—")}</div></div>
          <div><span class="small muted">响应截止</span><div>${esc(e.response_deadline || e.deadline || "—")}</div></div>
          <div><span class="small muted">响应人</span><div>${esc(e.responder_name || e.responder || "—")}</div></div>
          <div><span class="small muted">到场时间</span><div>${esc(e.arrive_time || "—")}</div></div>
          <div class="full"><span class="small muted">处置结果</span><div>${esc(e.dispose_result || "—")}</div></div>
        </div>`;
      const actions = [];
      if (status === "待响应" && can("emergency:accept")) actions.push(`<button class="btn btn-primary" onclick="HealthPage.acceptEvent('${String(e.event_id || e.id).replace(/'/g, "")}')">接单处置</button>`);
      if (status === "处置中" && can("emergency:close")) actions.push(`<button class="btn btn-primary" onclick="HealthPage.openClose('${String(e.event_id || e.id).replace(/'/g, "")}')">闭环事件</button>`);
      $("eventDetailActions").innerHTML = actions.join(" ");
      $("eventDetailModal").classList.add("open");
    } catch (err) { handleError(err); }
  }

  async function acceptEvent(id) {
    try {
      if (real()) await Api.post(`/api/m4/events/${id}/accept`, {});
      else {
        const e = findMockEvent(id);
        if (e) {
          e.status = "处置中"; e.event_status = "处置中";
          e.responder = "当前用户"; e.responder_name = "当前用户";
        }
      }
      closeModal("eventDetailModal");
      await loadSummary(); await loadTab();
      App.toast("已接单", "success");
    } catch (err) { handleError(err); }
  }

  async function openClose(id) {
    let e = state.selectedEvent && String(state.selectedEvent.event_id || state.selectedEvent.id) === String(id)
      ? state.selectedEvent : null;
    if (!e) {
      try { e = await getEvent(id); } catch (err) { handleError(err); return; }
    }
    state.selectedEvent = e;
    if (e) $("closeEventLabel").value = e.event_id || e.id;
    $("closeModal").classList.add("open");
  }

  async function confirmClose() {
    const e = state.selectedEvent;
    const id = (e && (e.event_id || e.id)) || $("closeEventLabel").value;
    const body = { arrive_time: $("closeArrive").value, dispose_result: $("closeResult").value.trim() };
    if (!body.arrive_time || !body.dispose_result) { App.toast("请填写到场时间和处置结果", "error"); return; }
    try {
      if (real()) await Api.post(`/api/m4/events/${id}/close`, body);
      else if (e) { e.status = "已闭环"; e.event_status = "已闭环"; e.arrive_time = body.arrive_time; e.dispose_result = body.dispose_result; e.close_time = nowLocal(); }
      closeModal("closeModal");
      await loadSummary(); await loadTab();
      App.toast("事件已闭环", "success");
    } catch (err) { handleError(err); }
  }

  async function submitRaise() {
    const body = {
      elder_id: state.elderId,
      trigger_source: $("raiseSource").value,
      event_level: $("raiseLevel").value,
      happen_time: $("raiseTime").value
    };
    if (!body.happen_time) { App.toast("请选择发生时间", "error"); return; }
    try {
      if (real()) await Api.post("/api/m4/events", body);
      else {
        const minutes = body.event_level === "紧急" ? 15 : body.event_level === "重要" ? 60 : 120;
        const deadline = new Date(new Date(body.happen_time).getTime() + minutes * 60000).toISOString().slice(0, 19);
        MOCK.events.unshift({ id: "EVT-" + Date.now(), elder: mockElderName(state.elderId), level: body.event_level, source: body.trigger_source, status: "待响应", happen_time: body.happen_time, deadline, responder: "—" });
      }
      closeModal("raiseModal");
      await loadSummary(); await loadTab();
      App.toast("事件已登记", "success");
    } catch (err) { handleError(err); }
  }

  function openRaise() {
    if (state.elderId === "all") { App.toast("请先选择具体老人", "error"); return; }
    $("raiseElder").value = mockElderName(state.elderId);
    $("raiseTime").value = nowLocal();
    $("raiseLevel").value = "紧急";
    $("raiseSource").value = "设备告警";
    $("raiseModal").classList.add("open");
  }

  async function submitVital() {
    const body = { device_id: Number($("vitalDevice").value), collect_time: $("vitalTime").value, indicator_type: $("vitalTypeInput").value, indicator_value: $("vitalValue").value, data_source: "人工录入" };
    if (!body.device_id || !body.collect_time || !body.indicator_type || !body.indicator_value) { App.toast("请完整填写体征信息", "error"); return; }
    try {
      if (real()) await Api.post(`/api/m4/elders/${state.elderId}/vitals`, body);
      else MOCK.vitals.unshift({ time: body.collect_time, elder: mockElderName(state.elderId), type: body.indicator_type, value: body.indicator_value, abnormal: false, device: "DEV-" + body.device_id });
      closeModal("vitalModal");
      await loadSummary(); await loadTab();
      App.toast("体征已录入", "success");
    } catch (err) { handleError(err); }
  }

  async function openVital() {
    if (state.elderId === "all") { App.toast("请先选择具体老人", "error"); return; }
    $("vitalTime").value = nowLocal();
    let devices = state.devices.items || [];
    if (real() && !devices.length) {
      try {
        const data = await listDevices({ page: 1, page_size: 100, active_only: "true" });
        devices = data.items || [];
        state.devices.items = devices;
      } catch (err) { handleError(err); return; }
    }
    if (!devices.length) devices = MOCK.devices || [];
    $("vitalDevice").innerHTML = devices.map(d => {
      const id = d.device_id || d.id || "";
      return `<option value="${String(id).replace(/\D/g, "")}">${esc(d.device_sn || d.sn || id)} · ${esc(d.device_type || d.type || "")}</option>`;
    }).join("");
    $("vitalModal").classList.add("open");
  }

  function openBind() {
    if (state.elderId === "all") { App.toast("请先选择具体老人", "error"); return; }
    if (real()) return;
    $("bindModal").classList.add("open");
  }

  function submitBind() {
    const body = { sn: $("bindSn").value.trim(), type: $("bindType").value, position: $("bindPosition").value.trim() };
    if (!body.sn || !body.position) { App.toast("请填写设备序列号和安装位置", "error"); return; }
    if (MOCK.devices.some(d => d.sn === body.sn && !d.unbind_time)) { App.toast("该设备已处于绑定状态", "error"); return; }
    MOCK.devices.push({ id: "DEV-" + (MOCK.devices.length + 1), sn: body.sn, elder: mockElderName(state.elderId), type: body.type, position: body.position, status: "正常", bind: nowLocal().slice(0, 10) });
    closeModal("bindModal"); loadSummary(); loadTab(); App.toast("设备已绑定", "success");
  }

  function closeModal(id) { document.getElementById(id).classList.remove("open"); }

  function initTabs() {
    document.querySelectorAll("#healthTabs .tab").forEach(tab => tab.addEventListener("click", () => {
      document.querySelectorAll("#healthTabs .tab").forEach(x => x.classList.remove("active"));
      tab.classList.add("active");
      state.tab = tab.dataset.tab;
      ["events", "vitals", "devices"].forEach(name => $("tab-" + name).classList.toggle("hidden", name !== state.tab));
      document.querySelectorAll(".health-filter-group").forEach(group => {
        group.classList.toggle("hidden", group.dataset.filterTab !== state.tab);
      });
      loadTab();
    }));
  }

  function syncElderActions() {
    const all = state.elderId === "all";
    ["raiseBtn", "vitalAddBtn", "deviceBindBtn"].forEach(id => {
      const btn = $(id);
      if (!btn || btn.style.display === "none") return;
      btn.disabled = all;
      btn.title = all ? "请先选择具体老人" : "";
    });
  }

  function initActions() {
    if ($("eventSort")) state.eventSort = $("eventSort").value || "desc";
    $("raiseBtn").addEventListener("click", openRaise);
    $("vitalAddBtn").addEventListener("click", openVital);
    $("deviceBindBtn").addEventListener("click", openBind);
    $("eventRefresh").addEventListener("click", loadTab);
    $("vitalRefresh").addEventListener("click", loadTab);
    $("deviceRefresh").addEventListener("click", loadTab);
    $("eventStatus").addEventListener("change", () => { state.events.page = 1; });
    $("eventLevel").addEventListener("change", () => { state.events.page = 1; });
    if ($("eventSort")) $("eventSort").addEventListener("change", () => {
      state.eventSort = $("eventSort").value;
      state.events.page = 1;
    });
    $("vitalType").addEventListener("change", () => { state.vitals.page = 1; });
    $("vitalAbnormal").addEventListener("change", () => { state.vitals.page = 1; });
    $("deviceStatus").addEventListener("change", () => { state.devices.page = 1; });
    $("deviceActive").addEventListener("change", () => { state.devices.page = 1; });
    if (!can("emergency:raise")) $("raiseBtn").style.display = "none";
    if (!can("vital_sign:write")) $("vitalAddBtn").style.display = "none";
    if (real()) $("deviceBindBtn").style.display = "none";
    syncElderActions();
  }

  window.initHealthPage = async function () {
    await initElderSelector();
    initTabs();
    initActions();
    if (!state.elderId) { setBusy(""); return; }
    loadSummary();
    loadTab();
  };
  window.HealthPage = { openEvent, acceptEvent, openClose, confirmClose, openRaise, submitRaise, openVital, submitVital, openBind, submitBind, closeModal };
})();
