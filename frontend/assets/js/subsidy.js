/* M5 补贴与质量 · 页面逻辑（成员5维护）
 * 数据源抽象（组长 12-05：Mock/离线/真实必须明确区分）：
 *  - 真实模式：window.Api（公共 api.js，Bearer Token + SUCCESS 解包）→ /api/m5/*（契约 v0.3）
 *    判定条件 = Api 存在且 sessionStorage 有 token（公共登录门禁写入）
 *  - 演示模式：window.MOCK_M5（mock-subsidy.js，字段=真实列名），页面显式标注，不冒充真实链
 * 只使用公共壳 App.* / window.Api 与 app.css 既有组件类，不修改公共文件。 */
(function () {
  "use strict";

  var AUDIT_FLOW = ["待社区初审", "社区初审中", "街道复审中", "审核通过", "审核驳回", "退回补正"];
  var RECT_STATUS = ["待整改", "整改中", "待复查", "复查通过", "复查不通过", "逾期未改"];

  /* 状态徽章（M5 专用扩展；公共 App.statusBadge 无这些词条，避免改动成员4文件） */
  var BADGE = {
    "待社区初审": "warning", "社区初审中": "info", "街道复审中": "info", "民政终审中": "info",
    "审核通过": "success", "审核驳回": "danger", "退回补正": "warning",
    "未拨付": "muted", "已拨付": "success", "待拨付": "warning", "需补正": "danger", "已办结": "success", "审核中": "info",
    "待整改": "warning", "整改中": "info", "待复查": "warning",
    "复查通过": "success", "复查不通过": "danger", "逾期未改": "danger",
    "通过": "success", "不通过": "danger", "部分通过": "warning",
    "合格": "success", "基本合格": "warning", "不合格": "danger",
    "订单": "info", "护工": "muted",
    "护工级": "info", "机构级": "danger", "护工+机构": "danger"
  };
  function badge(status) {
    var cls = BADGE[status] || "muted";
    return '<span class="badge ' + cls + '">' + esc(status || "-") + "</span>";
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function money(v) {
    return v == null || v === "" ? "-" : "¥" + Number(v).toFixed(2);
  }
  function hours(v) {
    return (v == null ? 0 : Number(v)).toFixed(2) + " h";
  }
  function ratio(v) {
    if (v == null || v === "") return "";
    var n = Number(v);
    return " · 比例 " + Math.round(n > 1 ? n : n * 100) + "%";
  }
  function dt(v) {
    return v ? String(v).replace("T", " ").slice(0, 19) : "-";
  }
  function creator(v) {
    /* 真实数据 create_by 为操作员 user_id（NVARCHAR），演示数据为姓名 */
    return v == null || v === "" ? "-" : (/^\d+$/.test(String(v)) ? "操作员 #" + v : esc(v));
  }

  /* ---------- 数据源（真实 / 演示，显式区分） ---------- */
  var REAL = (window.__APP_CONFIG__ || {}).mode === "real";
  var DS = {
    applications: [], items: {}, rectifications: [], rect_logs: {},
    inspections: [], org_blocked: [], caregiver_blocked: [], auditors: [], real: REAL
  };
  function apiErr(e) {
    App.toast("[" + (e.code || "HTTP_ERROR") + "] " + (e.message || "请求失败"), "danger");
  }
  function loadReal() {
    return Promise.all([
      Api.get("/api/m5/subsidy/applications", { page: 1, page_size: 50 }),
      Api.get("/api/m5/quality/rectifications", { page: 1, page_size: 50 }),
      Api.get("/api/m5/quality/blocks"),
      Api.get("/api/m5/quality/inspections", { page: 1, page_size: 50 })
    ]).then(function (rs) {
      DS.applications = rs[0].items || [];
      DS.rectifications = rs[1].items || [];
      DS.org_blocked = rs[2].org_blocked || [];
      DS.caregiver_blocked = rs[2].caregiver_blocked || [];
      DS.inspections = rs[3].items || [];
    }, apiErr);
  }
  function loadMock() {
    var M = window.MOCK_M5;
    DS.applications = M.applications;
    DS.items = M.items;
    DS.rectifications = M.rectifications;
    DS.rect_logs = M.rect_logs;
    DS.inspections = M.inspections || [];
    DS.org_blocked = M.org_blocked;
    DS.caregiver_blocked = M.caregiver_blocked;
    DS.auditors = M.auditors;
    return Promise.resolve();
  }
  var load = REAL ? loadReal : loadMock;

  /* ---------- Tab 切换 ---------- */
  function initTabs() {
    document.querySelectorAll("#subsidyTabs .tab").forEach(function (tab) {
      tab.addEventListener("click", function () {
        document.querySelectorAll("#subsidyTabs .tab").forEach(function (t) { t.classList.remove("active"); });
        tab.classList.add("active");
        document.querySelectorAll("[data-tabpanel]").forEach(function (p) {
          p.classList.toggle("hidden", p.dataset.tabpanel !== tab.dataset.tab);
        });
      });
    });
  }

  /* ---------- Tab1 补贴申报列表 ---------- */
  function filterApps() {
    var f = document.getElementById("appFilter");
    var cycle = f.settle_cycle.value.trim();
    var audit = f.audit_status.value;
    var pay = f.pay_status.value;
    var kw = f.keyword.value.trim();
    return DS.applications.filter(function (a) {
      if (cycle && a.settle_cycle !== cycle) return false;
      if (audit && a.audit_status !== audit) return false;
      if (pay && a.pay_status !== pay) return false;
      if (kw && (a.elder_name + a.application_id + a.policy_name).indexOf(kw) < 0) return false;
      return true;
    });
  }
  function renderApps() {
    var list = filterApps();
    document.getElementById("appCount").textContent = "共 " + list.length + " 条";
    var appPageInfo = document.getElementById("appPageInfo");
    if (appPageInfo) appPageInfo.textContent = "共 " + list.length + " 条 · 第 1/" + Math.max(1, Math.ceil(list.length / 10)) + " 页";
    document.getElementById("appsBody").innerHTML = list.map(function (a) {
      var abnormal = a.abnormal_count > 0
        ? '<span class="badge danger">异常 ' + a.abnormal_count + "</span>"
        : '<span class="badge success">正常</span>';
      return "<tr>" +
        '<td><span class="mono">#A' + a.application_id + "</span>" +
        '<span class="sub">' + esc(a.settle_cycle) + " · " + creator(a.create_by) + "</span></td>" +
        "<td>" + esc(a.elder_name) + '<span class="sub">' + esc(a.community_name) + "</span></td>" +
        "<td>" + esc(a.policy_name) + '<span class="sub">' + esc(a.subsidy_mode) + ratio(a.subsidy_ratio) + "</span></td>" +
        "<td>" + a.order_count + " 单 / " + a.item_count + " 明细</td>" +
        "<td>" + hours(a.total_hours) + "</td>" +
        "<td><b>" + money(a.application_amount) + "</b><span class='sub'>自付 " + money(a.self_pay_amount) + "</span></td>" +
        "<td>" + badge(a.audit_status) + "</td>" +
        "<td>" + badge(a.pay_status) + "</td>" +
        "<td>" + badge(a.progress_stage) + "</td>" +
        "<td>" + abnormal + "</td>" +
        "<td>" + (a.audit_status === "审核通过" && a.pay_status !== "已拨付"
          ? '<button class="btn btn-sm btn-soft" onclick="M5.payApplication(' + a.application_id + ')">拨付</button> '
          : "") +
        '<button class="btn btn-sm" onclick="M5.openApp(' + a.application_id + ')">详情</button></td>' +
        "</tr>";
    }).join("") || '<tr><td colspan="10" class="table-empty">没有符合条件的申报单</td></tr>';
  }

  /* ---------- 申报详情弹窗（主表 + 明细追溯；真实模式懒加载明细） ---------- */
  function openApp(id) {
    var a = DS.applications.filter(function (x) { return x.application_id === id; })[0];
    if (!a) return;
    var render = function (items) {
      var head = document.getElementById("appDetailHead");
      head.innerHTML =
        "<h3>申报单 #A" + a.application_id + " · " + esc(a.settle_cycle) + " · " + esc(a.elder_name) + "</h3>" +
        badge(a.audit_status) + " " + badge(a.pay_status);
      document.getElementById("appDetailMeta").innerHTML = [
        ["政策", a.policy_name + "（" + a.subsidy_mode + ratio(a.subsidy_ratio) + "）"],
        ["订单/明细", a.order_count + " 单 / " + a.item_count + " 条"],
        ["有效工时", hours(a.total_hours)],
        ["申报金额", money(a.application_amount)],
        ["自付金额", money(a.self_pay_amount)],
        ["创建时间", dt(a.create_time) + " · " + creator(a.create_by)],
        ["审核完成", dt(a.audit_finish_time)],
        ["拨付凭证", a.pay_voucher_no || "-"]
      ].map(function (p) {
        return '<div class="field"><label>' + p[0] + "</label><input readonly value=\"" + esc(p[1]) + '"></div>';
      }).join("");
      document.getElementById("appItemsBody").innerHTML = (items || []).map(function (i) {
        var traceCls = i.trace_result === "可追溯" ? "success" : "danger";
        return "<tr>" +
          '<td><span class="mono">#O' + i.order_id + "</span></td>" +
          "<td>" + esc(i.service_name) + '<span class="sub">' + esc(i.charge_unit) + (i.is_subsidizable ? " · 可补贴" : " · 不可补贴") + "</span></td>" +
          "<td>" + esc(i.order_status) + "</td>" +
          "<td>" + money(i.service_amount) + '<span class="sub">订单 ' + money(i.order_amount) + "</span></td>" +
          "<td><b>" + money(i.subsidy_amount) + "</b></td>" +
          "<td>" + money(i.self_pay_amount) + "</td>" +
          "<td>" + (i.work_id ? '<span class="mono">#W' + i.work_id + "</span> " + hours(i.valid_hours) : '<span class="badge danger">无</span>') + "</td>" +
          "<td>" + badge(i.verify_result) + "</td>" +
          '<td><span class="badge ' + traceCls + '">' + esc(i.trace_result) + "</span>" +
          (i.reconcile_gap ? '<span class="sub">差额 ' + money(i.reconcile_gap) + "</span>" : "") + "</td>" +
          "</tr>";
      }).join("") || '<tr><td colspan="9" class="table-empty">无明细</td></tr>';
      openModal("appModal");
    };
    if (REAL) {
      Api.get("/api/m5/subsidy/applications/" + id + "/items").then(function (d) {
        render(d.items);
      }, apiErr);
    } else {
      render(DS.items[id] || []);
    }
  }

  /* ---------- Tab2 审核任务 ---------- */
  function renderAudits() {
    var list = DS.applications.filter(function (a) {
      return a.audit_status === "待社区初审" || a.audit_status === "社区初审中" || a.audit_status === "街道复审中" || a.audit_status === "民政终审中";
    });
    document.getElementById("auditsBody").innerHTML = list.map(function (a) {
      var action;
      if (a.audit_status === "待社区初审") {
        action = REAL
          ? '<input id="assignSel' + a.application_id + '" type="number" min="1" placeholder="审核员ID" class="input-sm">' +
            '<button class="btn btn-sm btn-soft" onclick="M5.assignAuditor(' + a.application_id + ')">指派</button>'
          : '<select id="assignSel' + a.application_id + '">' +
            DS.auditors.map(function (u) { return '<option value="' + u.auditor_id + '">' + esc(u.name) + "</option>"; }).join("") +
            '</select><button class="btn btn-sm btn-soft" onclick="M5.assignAuditor(' + a.application_id + ')">指派</button>';
      } else {
        action = '<div class="audit-btns">' +
          '<button class="btn btn-sm btn-soft" onclick="M5.audit(' + a.application_id + ', \'通过\')">通过</button>' +
          '<button class="btn btn-sm btn-soft" onclick="M5.audit(' + a.application_id + ', \'退回补正\')">退回</button>' +
          '<button class="btn btn-sm" onclick="M5.audit(' + a.application_id + ', \'驳回\')">驳回</button>' +
          '</div>';
      }
      return "<tr>" +
        '<td><span class="mono">#A' + a.application_id + "</span><span class='sub'>" + esc(a.settle_cycle) + "</span></td>" +
        "<td>" + esc(a.elder_name) + "</td>" +
        "<td>" + esc(a.policy_name) + "</td>" +
        "<td><b>" + money(a.application_amount) + "</b><span class='sub'>异常 " + a.abnormal_count + " 条</span></td>" +
        "<td>" + badge(a.audit_status) + "</td>" +
        "<td>" + action + "</td>" +
        "</tr>";
    }).join("") || '<tr><td colspan="6" class="table-empty">当前无待办审核任务</td></tr>';
  }
  function assignAuditor(id) {
    var uid = Number(document.getElementById("assignSel" + id).value);
    if (!uid) { App.toast("请填写审核员 ID", "danger"); return; }
    if (REAL) {
      Api.post("/api/m5/subsidy/applications/" + id + "/assign-auditor", { assignee_id: uid })
        .then(function () { return load().then(refresh); },
              function (e) { apiErr(e); });
    } else {
      var u = DS.auditors.filter(function (x) { return x.auditor_id === uid; })[0];
      var a = DS.applications.filter(function (x) { return x.application_id === id; })[0];
      a.current_auditor_id = uid;
      a.audit_status = a.audit_status === "待社区初审" ? "社区初审中" : "街道复审中";
      refresh();
      App.toast("已指派审核人", "success");
    }
  }
  function audit(id, action) {
    if (REAL) {
      Api.post("/api/m5/subsidy/applications/" + id + "/audit", { action: action })
        .then(function () { return load().then(refresh); },
              function (e) { apiErr(e); });
      return;
    }
    var a = DS.applications.filter(function (x) { return x.application_id === id; })[0];
    if (action === "通过") {
      a.audit_status = a.audit_status === "社区初审中" ? "街道复审中" : "审核通过";
      a.current_auditor_id = null;
      if (a.audit_status === "审核通过") a.audit_finish_time = now();
    } else {
      a.audit_status = action === "驳回" ? "审核驳回" : "退回补正";
      a.current_auditor_id = null;
      a.audit_finish_time = now();
    }
    refresh();
    App.toast("审核已提交：" + action, "success");
  }
  function now() { return new Date().toISOString().replace("T", " ").slice(0, 19); }

  /* ---------- 拨付登记（POST /api/m5/subsidy/applications/{id}/payment） ---------- */
  function payApplication(id) {
    var a = DS.applications.filter(function (x) { return x.application_id === id; })[0];
    if (!a) return;
    var voucher = window.prompt("请输入拨付凭证号（已审核通过、未拨付的申报单）", "PAY-" + now().slice(0, 10).replace(/-/g, "") + "-" + id);
    if (voucher === null) return;
    voucher = String(voucher).trim();
    if (!voucher) { App.toast("拨付凭证号不能为空", "danger"); return; }
    if (REAL) {
      Api.post("/api/m5/subsidy/applications/" + id + "/payment", { voucher_no: voucher })
        .then(function () { return load().then(refresh); },
              function (e) { apiErr(e); });
      return;
    }
    if (a.audit_status !== "审核通过") { App.toast("仅审核通过的申报单可拨付", "danger"); return; }
    a.pay_status = "已拨付";
    a.pay_voucher_no = voucher;
    a.pay_time = now();
    refresh();
    App.toast("拨付已登记", "success");
  }

  function refresh() { renderApps(); renderAudits(); renderInsps(); renderRects(); renderBlocks(); }

  /* ---------- Tab3 整改记录 ---------- */
  function filterRects() {
    var f = document.getElementById("rectFilter");
    var st = f.rect_status.value;
    var scope = f.rect_scope.value;
    var kw = f.rect_keyword.value.trim();
    return DS.rectifications.filter(function (r) {
      if (st && r.rectify_status !== st) return false;
      if (scope && r.rectify_scope !== scope) return false;
      if (kw && (r.problem_desc + r.caregiver_name + r.org_name + r.rectify_id).indexOf(kw) < 0) return false;
      return true;
    });
  }
  function renderRects() {
    var list = filterRects();
    document.getElementById("rectCount").textContent = "共 " + list.length + " 条";
    var rectPageInfo = document.getElementById("rectPageInfo");
    if (rectPageInfo) rectPageInfo.textContent = "共 " + list.length + " 条 · 第 1/" + Math.max(1, Math.ceil(list.length / 10)) + " 页";
    document.getElementById("rectsBody").innerHTML = list.map(function (r) {
      var obj = r.rectify_scope === "护工" ? (r.caregiver_name || "护工 #" + r.caregiver_id) : (r.org_name || "机构 #" + r.org_id) + "（机构）";
      var restrict = r.restrict_flag === "Y"
        ? '<span class="badge danger">限制中</span>'
        : '<span class="badge success">已解除</span>';
      return "<tr>" +
        '<td><span class="mono">#R' + r.rectify_id + "</span><span class='sub'>稽核 #" + r.inspection_id + "</span></td>" +
        "<td>" + badge(r.rectify_scope) + " " + esc(obj) + "</td>" +
        "<td>" + esc(r.problem_desc) + '<span class="sub">' + esc(r.rectify_requirement) + "</span></td>" +
        "<td>" + esc(r.rectify_deadline) + "</td>" +
        "<td>" + badge(r.rectify_status) + "</td>" +
        "<td>" + restrict + "</td>" +
        "<td>" + badge(r.review_result) + '<span class="sub">' + dt(r.review_time) + " · " + esc(r.reviewer_name || "-") + "</span></td>" +
        "<td><span class='mono'>" + (r.review_count || 0) + " 轮</span>" +
        '<button class="btn btn-sm" onclick="M5.openLogs(' + r.rectify_id + ')">留痕</button></td>' +
        "</tr>";
    }).join("") || '<tr><td colspan="8" class="table-empty">没有符合条件的整改单</td></tr>';
  }

  /* ---------- 留痕历史弹窗（1:0..N，未复查为空是正常态） ---------- */
  function openLogs(id) {
    var r = DS.rectifications.filter(function (x) { return x.rectify_id === id; })[0];
    var render = function (logs) {
      document.getElementById("logHead").innerHTML =
        "<h3>复查留痕 · #R" + id + " · " + esc((r.problem_desc || "").slice(0, 14)) + "…</h3>" + badge(r.rectify_status);
      document.getElementById("logBody").innerHTML = (logs || []).length
        ? logs.map(function (l) {
            return '<div class="log-item">' +
              '<div class="log-seq">第 ' + l.review_seq + " 轮 · " + dt(l.review_time) + "</div>" +
              badge(l.review_result) + " <b>" + esc(l.reviewer_name || ("#" + l.reviewer_id)) + "</b>" +
              '<div class="sub">' + esc(l.review_remark || l.remark || "-") + "</div></div>";
          }).join("")
        : '<p class="table-empty">暂无复查留痕</p>';
      document.getElementById("logNote").textContent =
        r.rectify_status === "复查不通过"
          ? "复查不通过后需重新提交"
          : "按轮次记录复查结果";
      openModal("logModal");
    };
    if (REAL) {
      Api.get("/api/m5/quality/rectifications/" + id + "/logs").then(function (d) {
        render(d.items);
      }, apiErr);
    } else {
      render(DS.rect_logs[id] || []);
    }
  }

  /* ---------- Tab4 限制看板 ---------- */
  function renderBlocks() {
    document.getElementById("orgBlockedBody").innerHTML = DS.org_blocked.map(function (b) {
      return "<tr>" +
        "<td>" + esc(b.org_name || ("机构 #" + b.org_id)) + '<span class="mono">#' + b.org_id + "</span></td>" +
        "<td>" + b.blocked_count + "</td>" +
        "<td>" + esc(b.earliest_deadline) + " ~ " + esc(b.latest_deadline) + "</td>" +
        "<td>" + esc(b.latest_problem) + "</td>" +
        '<td><span class="badge danger">禁止新派单</span></td>' +
        "</tr>";
    }).join("") || '<tr><td colspan="5" class="table-empty">当前无机构级限制</td></tr>';
    document.getElementById("cgBlockedBody").innerHTML = DS.caregiver_blocked.map(function (b) {
      return "<tr>" +
        "<td>" + esc(b.caregiver_name || ("护工 #" + b.caregiver_id)) + '<span class="mono">#' + b.caregiver_id + "</span></td>" +
        "<td>" + esc(b.org_name || ("机构 #" + b.org_id)) + "</td>" +
        "<td>" + badge(b.block_level) + "</td>" +
        "<td>" + b.blocked_count + "</td>" +
        "<td>" + esc(b.earliest_deadline) + "</td>" +
        "<td>" + esc(b.latest_problem) + "</td>" +
        "</tr>";
    }).join("") || '<tr><td colspan="6" class="table-empty">当前无受限护工</td></tr>';
  }

  /* ---------- Tab5 质量抽查（GET/POST /api/m5/quality/inspections） ---------- */
  function filterInsps() {
    var f = document.getElementById("inspFilter");
    if (!f) return DS.inspections;
    var ot = f.object_type.value;
    var ir = f.inspect_result.value;
    var im = f.inspect_method.value;
    var kw = f.insp_keyword.value.trim();
    return DS.inspections.filter(function (x) {
      if (ot && x.object_type !== ot) return false;
      if (ir && x.inspect_result !== ir) return false;
      if (im && x.inspect_method !== im) return false;
      if (kw && ((x.problem_tags || "") + (x.remark || "") + x.inspection_id).indexOf(kw) < 0) return false;
      return true;
    });
  }
  function renderInsps() {
    var body = document.getElementById("inspsBody");
    if (!body) return;
    var list = filterInsps();
    document.getElementById("inspCount").textContent = "共 " + list.length + " 条";
    var inspPageInfo = document.getElementById("inspPageInfo");
    if (inspPageInfo) inspPageInfo.textContent = "共 " + list.length + " 条 · 第 1/" + Math.max(1, Math.ceil(list.length / 10)) + " 页";
    body.innerHTML = list.map(function (x) {
      var obj = x.object_type === "订单" ? "订单 #O" + x.order_id : "护工 #" + x.caregiver_id;
      var score = x.score == null ? "-" : Number(x.score).toFixed(1) + (x.score_level ? "（" + x.score_level + "）" : "");
      var rectify = x.rectify_flag === "Y"
        ? '<span class="badge danger">需整改</span>'
        : '<span class="badge success">无需整改</span>';
      return "<tr>" +
        '<td><span class="mono">#I' + x.inspection_id + "</span><span class='sub'>" + esc(x.inspect_status || "-") + "</span></td>" +
        "<td>" + badge(x.object_type) + " " + esc(obj) + "</td>" +
        "<td>" + esc(x.inspect_method) + '<span class="sub">' + esc(x.inspect_source || "-") + "</span></td>" +
        "<td>" + score + "</td>" +
        "<td>" + badge(x.inspect_result) + "</td>" +
        "<td>" + rectify + "</td>" +
        "<td>" + esc(x.inspector_name || ("#" + x.inspector_id)) + '<span class="sub">' + dt(x.inspect_time) + "</span></td>" +
        "</tr>";
    }).join("") || '<tr><td colspan="7" class="table-empty">没有符合条件的抽查记录</td></tr>';
  }
  function openInspCreate() {
    if (!REAL) App.toast("请先登录有权限的账号", "warning");
    openModal("inspCreateModal");
  }
  function submitInsp() {
    var ot = document.getElementById("inspObjectType").value;
    var oid = Number(document.getElementById("inspObjectId").value);
    if (!oid) { App.toast("请填写对象编号（订单ID / 护工ID）", "danger"); return; }
    var body = {
      object_type: ot,
      inspect_method: document.getElementById("inspMethod").value,
      inspect_result: document.getElementById("inspResult").value,
      score: Number(document.getElementById("inspScore").value),
      rectify_flag: document.getElementById("inspRectifyFlag").value,
      remark: document.getElementById("inspRemark").value.trim() || null
    };
    if (ot === "订单") body.order_id = oid; else body.caregiver_id = oid;
    var source = document.getElementById("inspSource").value;
    if (source) body.inspect_source = source;
    var auth = document.getElementById("inspAuth").value;
    if (auth) body.authenticity = auth;
    var tags = document.getElementById("inspTags").value.trim();
    if (tags) body.problem_tags = tags;
    var deadline = document.getElementById("inspDeadline").value;
    if (deadline) body.rectify_deadline = deadline;
    if (REAL) {
      Api.post("/api/m5/quality/inspections", body)
        .then(function () { closeModal("inspCreateModal"); return load().then(refresh); },
              function (e) { apiErr(e); });
    } else {
      DS.inspections.unshift({
        inspection_id: 900 + DS.inspections.length, object_type: ot,
        order_id: ot === "订单" ? oid : null, caregiver_id: ot === "护工" ? oid : null,
        inspect_method: body.inspect_method, inspect_source: body.inspect_source || null,
        inspect_time: now(), inspector_id: 0, inspector_name: "演示用户", inspector_org: "演示",
        score: body.score, score_level: body.score >= 90 ? "优秀" : (body.score >= 75 ? "良好" : (body.score >= 60 ? "合格" : "不合格")),
        authenticity: body.authenticity || null, problem_tags: body.problem_tags || null,
        inspect_result: body.inspect_result, rectify_flag: body.rectify_flag,
        rectify_deadline: body.rectify_deadline || null, inspect_status: "已完成", remark: body.remark
      });
      closeModal("inspCreateModal");
      refresh();
      App.toast("抽查记录已保存", "success");
    }
  }

  /* ---------- 新建申报 / 导出 ---------- */
  function openAppCreate() {
    if (!REAL) { App.toast("请先登录", "warning"); return; }
    Promise.all([
      Api.get("/api/m1/elders", { page: 1, page_size: 100 }),
      Api.get("/api/m5/subsidy/applications", { page: 1, page_size: 100 })
    ]).then(function (rs) {
      var elders = rs[0].items || [], apps = rs[1].items || [];
      var seen = {}, policies = [];
      apps.forEach(function (a) {
        if (a.policy_id && !seen[a.policy_id]) { seen[a.policy_id] = 1; policies.push(a); }
      });
      document.getElementById("newAppElder").innerHTML = elders.map(function (e) {
        return '<option value="' + e.elder_id + '">' + esc(e.elder_name) + " · " + esc(e.community_name || "") + "</option>";
      }).join("");
      document.getElementById("newAppPolicy").innerHTML = policies.map(function (a) {
        return '<option value="' + a.policy_id + '">' + esc(a.policy_name || ("政策 " + a.policy_id)) + "</option>";
      }).join("");
      openModal("appCreateModal");
    }).catch(apiErr);
  }
  function submitAppCreate() {
    var body = {
      elder_id: Number(document.getElementById("newAppElder").value),
      policy_id: Number(document.getElementById("newAppPolicy").value),
      settle_cycle: document.getElementById("newAppCycle").value
    };
    if (!body.elder_id || !body.policy_id || !/^\d{4}-\d{2}$/.test(body.settle_cycle)) {
      App.toast("请完整填写申报信息", "error"); return;
    }
    Api.post("/api/m5/subsidy/applications", body).then(function () {
      closeModal("appCreateModal");
      load().then(refresh);
      App.toast("申报已创建", "success");
    }).catch(apiErr);
  }
  function exportSubsidy() {
    var head = ["申报单", "结算周期", "老人", "政策", "申报金额", "自付金额", "审核状态", "拨付状态"];
    var rows = [head].concat(DS.applications.map(function (a) {
      return [a.application_id, a.settle_cycle, a.elder_name, a.policy_name,
        a.application_amount, a.self_pay_amount, a.audit_status, a.pay_status];
    }));
    var text = "\uFEFF" + rows.map(function (r) {
      return r.map(function (v) { return '"' + String(v == null ? "" : v).replace(/"/g, '""') + '"'; }).join(",");
    }).join("\r\n");
    var url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
    var a = document.createElement("a");
    a.href = url; a.download = "补贴申报.csv"; a.click();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  /* ---------- 弹窗 ---------- */
  function openModal(id) { document.getElementById(id).classList.add("open"); }
  function closeModal(id) { document.getElementById(id).classList.remove("open"); }

  /* ---------- 初始化 ---------- */
  function init() {
    if (document.body.dataset.page !== "subsidy") return;
    initTabs();
    ["appFilter", "rectFilter", "inspFilter"].forEach(function (fid) {
      var f = document.getElementById(fid);
      if (!f) return;
      f.addEventListener("submit", function (e) { e.preventDefault(); refresh(); });
      f.addEventListener("reset", function () { setTimeout(refresh, 0); });
    });
    load().then(refresh);
  }

  window.M5 = {
    openApp: openApp, assignAuditor: assignAuditor, audit: audit, payApplication: payApplication,
    openLogs: openLogs, openInspCreate: openInspCreate, submitInsp: submitInsp,
    openAppCreate: openAppCreate, submitAppCreate: submitAppCreate, exportSubsidy: exportSubsidy,
    closeModal: closeModal, init: init
  };
  document.addEventListener("DOMContentLoaded", init);
})();
