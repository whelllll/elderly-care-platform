/* M5 补贴与质量 · 页面逻辑（成员5维护）
 * 数据源：window.MOCK_M5（mock-subsidy.js）；联调阶段整块替换为
 * frontend/docs/m5-接口契约.md 中的接口调用，字段口径已与视图/表对齐。
 * 只使用公共壳 App.* 与 app.css 既有组件类，不修改公共文件。 */
(function () {
  "use strict";

  var DATA = window.MOCK_M5;
  var AUDIT_FLOW = ["待社区初审", "社区初审中", "街道复审中", "审核通过", "审核驳回", "退回补正"];
  var RECT_STATUS = ["待整改", "整改中", "待复查", "复查通过", "复查不通过", "逾期未改"];

  /* 状态徽章（M5 专用扩展；公共 App.statusBadge 无这些词条，避免改动成员4文件） */
  var BADGE = {
    "待社区初审": "warning", "社区初审中": "info", "街道复审中": "info",
    "审核通过": "success", "审核驳回": "danger", "退回补正": "warning",
    "未拨付": "muted", "已拨付": "success", "待拨付": "warning", "需补正": "danger", "已办结": "success", "审核中": "info",
    "待整改": "warning", "整改中": "info", "待复查": "warning",
    "复查通过": "success", "复查不通过": "danger", "逾期未改": "danger",
    "通过": "success", "不通过": "danger", "部分通过": "warning",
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
    return v == null ? "-" : "¥" + Number(v).toFixed(2);
  }
  function dt(v) {
    return v || "-";
  }

  /* ---------- Tab 切换（与 health.html 同模式） ---------- */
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
    return DATA.applications.filter(function (a) {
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
    document.getElementById("appsBody").innerHTML = list.map(function (a) {
      var abnormal = a.abnormal_count > 0
        ? '<span class="badge danger">异常 ' + a.abnormal_count + "</span>"
        : '<span class="badge success">正常</span>';
      return "<tr>" +
        '<td><span class="mono">#A' + a.application_id + "</span>" +
        '<span class="sub">' + esc(a.settle_cycle) + " · " + esc(a.create_by) + "</span></td>" +
        "<td>" + esc(a.elder_name) + '<span class="sub">' + esc(a.community_name) + "</span></td>" +
        "<td>" + esc(a.policy_name) + '<span class="sub">' + esc(a.subsidy_mode) +
        (a.subsidy_ratio != null ? " · 比例 " + Math.round(a.subsidy_ratio * 100) + "%" : "") + "</span></td>" +
        "<td>" + a.order_count + " 单 / " + a.item_count + " 明细</td>" +
        "<td>" + a.total_hours.toFixed(2) + " h</td>" +
        "<td><b>" + money(a.application_amount) + "</b><span class='sub'>自付 " + money(a.self_pay_amount) + "</span></td>" +
        "<td>" + badge(a.audit_status) + "</td>" +
        "<td>" + badge(a.pay_status) + "</td>" +
        "<td>" + badge(a.progress_stage) + "</td>" +
        "<td>" + abnormal + "</td>" +
        '<td><button class="btn btn-sm" onclick="M5.openApp(' + a.application_id + ')">详情</button></td>' +
        "</tr>";
    }).join("") || '<tr><td colspan="10" class="table-empty">没有符合条件的申报单</td></tr>';
  }

  /* ---------- 申报详情弹窗（主表 + 明细追溯） ---------- */
  function openApp(id) {
    var a = DATA.applications.filter(function (x) { return x.application_id === id; })[0];
    if (!a) return;
    var items = DATA.items[id] || [];
    var head = document.getElementById("appDetailHead");
    head.innerHTML =
      "<h3>申报单 #A" + a.application_id + " · " + esc(a.settle_cycle) + " · " + esc(a.elder_name) + "</h3>" +
      badge(a.audit_status) + " " + badge(a.pay_status);
    document.getElementById("appDetailMeta").innerHTML = [
      ["政策", a.policy_name + "（" + a.subsidy_mode + (a.subsidy_ratio != null ? " " + Math.round(a.subsidy_ratio * 100) + "%" : "") + "）"],
      ["订单/明细", a.order_count + " 单 / " + a.item_count + " 条"],
      ["有效工时", a.total_hours.toFixed(2) + " h"],
      ["申报金额", money(a.application_amount)],
      ["自付金额", money(a.self_pay_amount)],
      ["创建时间", dt(a.create_time) + " · " + a.create_by],
      ["审核完成", dt(a.audit_finish_time)],
      ["拨付凭证", a.pay_voucher_no || "-"]
    ].map(function (p) {
      return '<div class="field"><label>' + p[0] + "</label><input readonly value=\"" + esc(p[1]) + '"></div>';
    }).join("");
    document.getElementById("appItemsBody").innerHTML = items.map(function (i) {
      var traceCls = i.trace_result === "可追溯" ? "success" : "danger";
      return "<tr>" +
        '<td><span class="mono">#O' + i.order_id + "</span></td>" +
        "<td>" + esc(i.service_name) + '<span class="sub">' + esc(i.charge_unit) + (i.is_subsidizable ? " · 可补贴" : " · 不可补贴") + "</span></td>" +
        "<td>" + esc(i.order_status) + "</td>" +
        "<td>" + money(i.service_amount) + '<span class="sub">订单 ' + money(i.order_amount) + "</span></td>" +
        "<td><b>" + money(i.subsidy_amount) + "</b></td>" +
        "<td>" + money(i.self_pay_amount) + "</td>" +
        "<td>" + (i.work_id ? '<span class="mono">#W' + i.work_id + "</span> " + i.valid_hours.toFixed(2) + " h" : '<span class="badge danger">无</span>') + "</td>" +
        "<td>" + badge(i.verify_result) + "</td>" +
        '<td><span class="badge ' + traceCls + '">' + esc(i.trace_result) + "</span>" +
        (i.reconcile_gap ? '<span class="sub">差额 ' + money(i.reconcile_gap) + "</span>" : "") + "</td>" +
        "</tr>";
    }).join("") || '<tr><td colspan="9" class="table-empty">无明细</td></tr>';
    openModal("appModal");
  }

  /* ---------- Tab2 审核任务 ---------- */
  function renderAudits() {
    var list = DATA.applications.filter(function (a) {
      return a.audit_status === "待社区初审" || a.audit_status === "社区初审中" || a.audit_status === "街道复审中";
    });
    document.getElementById("auditsBody").innerHTML = list.map(function (a) {
      var auditor = DATA.auditors.filter(function (u) { return u.auditor_id === a.current_auditor_id; })[0];
      var assigned = auditor ? auditor.name : null;
      var action;
      if (a.audit_status === "待社区初审") {
        action = '<select id="assignSel' + a.application_id + '">' +
          DATA.auditors.map(function (u) { return '<option value="' + u.auditor_id + '">' + esc(u.name) + "</option>"; }).join("") +
          '</select><button class="btn btn-sm btn-soft" onclick="M5.assignAuditor(' + a.application_id + ')">指派</button>';
      } else {
        action = '<span class="sub">当前：' + esc(assigned || "-") + "</span>" +
          '<button class="btn btn-sm btn-soft" onclick="M5.audit(' + a.application_id + ', \'通过\')">通过</button>' +
          '<button class="btn btn-sm btn-soft" onclick="M5.audit(' + a.application_id + ', \'退回补正\')">退回</button>' +
          '<button class="btn btn-sm" onclick="M5.audit(' + a.application_id + ', \'驳回\')">驳回</button>';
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
    var sel = document.getElementById("assignSel" + id);
    var uid = Number(sel.value);
    var u = DATA.auditors.filter(function (x) { return x.auditor_id === uid; })[0];
    var a = DATA.applications.filter(function (x) { return x.application_id === id; })[0];
    /* 正式联调：POST /api/subsidy/applications/{id}/assign-auditor → usp_M5_AssignAuditor（52171-52176 校验） */
    a.current_auditor_id = uid;
    a.audit_status = a.audit_status === "待社区初审" ? "社区初审中" : "街道复审中";
    renderApps(); renderAudits();
    App.toast("已指派 " + u.name + "（演示；正式调 usp_M5_AssignAuditor）", "success");
  }
  function audit(id, action) {
    var a = DATA.applications.filter(function (x) { return x.application_id === id; })[0];
    /* 正式联调：POST /api/subsidy/applications/{id}/audit → usp_M5_AuditAdvance（流转即清空 current_auditor_id） */
    if (action === "通过") {
      a.audit_status = a.audit_status === "社区初审中" ? "街道复审中" : "审核通过";
      a.current_auditor_id = null;
      if (a.audit_status === "审核通过") a.audit_finish_time = now();
    } else {
      a.audit_status = action === "驳回" ? "审核驳回" : "退回补正";
      a.current_auditor_id = null;
      a.audit_finish_time = now();
    }
    renderApps(); renderAudits();
    App.toast("审核动作已演示：" + action + "（正式调 usp_M5_AuditAdvance）", "success");
  }
  function now() { return new Date().toISOString().replace("T", " ").slice(0, 19); }

  /* ---------- Tab3 整改记录 ---------- */
  function filterRects() {
    var f = document.getElementById("rectFilter");
    var st = f.rect_status.value;
    var scope = f.rect_scope.value;
    var kw = f.rect_keyword.value.trim();
    return DATA.rectifications.filter(function (r) {
      if (st && r.rectify_status !== st) return false;
      if (scope && r.rectify_scope !== scope) return false;
      if (kw && (r.problem_desc + r.caregiver_name + r.org_name + r.rectify_id).indexOf(kw) < 0) return false;
      return true;
    });
  }
  function renderRects() {
    var list = filterRects();
    document.getElementById("rectCount").textContent = "共 " + list.length + " 条";
    document.getElementById("rectsBody").innerHTML = list.map(function (r) {
      var obj = r.rectify_scope === "护工" ? r.caregiver_name : r.org_name + "（机构）";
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
        "<td><span class='mono'>" + r.review_count + " 轮</span>" +
        '<button class="btn btn-sm" onclick="M5.openLogs(' + r.rectify_id + ')">留痕</button></td>' +
        "</tr>";
    }).join("") || '<tr><td colspan="8" class="table-empty">没有符合条件的整改单</td></tr>';
  }

  /* ---------- 留痕历史弹窗（1:0..N，未复查为空是正常态） ---------- */
  function openLogs(id) {
    var logs = DATA.rect_logs[id] || [];
    var r = DATA.rectifications.filter(function (x) { return x.rectify_id === id; })[0];
    document.getElementById("logHead").innerHTML =
      "<h3>复查留痕 · #R" + id + " · " + esc(r.problem_desc.slice(0, 14)) + "…</h3>" + badge(r.rectify_status);
    document.getElementById("logBody").innerHTML = logs.length
      ? logs.map(function (l) {
          return '<div class="log-item">' +
            '<div class="log-seq">第 ' + l.review_seq + " 轮 · " + dt(l.review_time) + "</div>" +
            badge(l.review_result) + " <b>" + esc(l.reviewer_name) + "</b>" +
            '<div class="sub">' + esc(l.review_remark || "-") + "</div></div>";
        }).join("")
      : '<p class="table-empty">暂无复查留痕（基数 1:0..N —— 未进入复查为正常态）</p>';
    document.getElementById("logNote").textContent =
      r.rectify_status === "复查不通过"
        ? "提醒：复查不通过后需责任方重新提交（⑧）回到「待复查」才可再次复查；结论唯一写入路径 = ⑨ usp_M5_ReviewRectification，旁路直改 52177 拒绝。"
        : "留痕按 review_seq 递增，多轮复查逐轮记录（T14/T15 验收口径）。";
    openModal("logModal");
  }

  /* ---------- Tab4 限制看板 ---------- */
  function renderBlocks() {
    document.getElementById("orgBlockedBody").innerHTML = DATA.org_blocked.map(function (b) {
      return "<tr>" +
        "<td>" + esc(b.org_name) + '<span class="mono">#' + b.org_id + "</span></td>" +
        "<td>" + b.blocked_count + "</td>" +
        "<td>" + esc(b.earliest_deadline) + " ~ " + esc(b.latest_deadline) + "</td>" +
        "<td>" + esc(b.latest_problem) + "</td>" +
        '<td><span class="badge danger">禁止新派单</span></td>' +
        "</tr>";
    }).join("") || '<tr><td colspan="5" class="table-empty">当前无机构级限制</td></tr>';
    document.getElementById("cgBlockedBody").innerHTML = DATA.caregiver_blocked.map(function (b) {
      return "<tr>" +
        "<td>" + esc(b.caregiver_name) + '<span class="mono">#' + b.caregiver_id + "</span></td>" +
        "<td>" + esc(b.org_name) + "</td>" +
        "<td>" + badge(b.block_level) + "</td>" +
        "<td>" + b.blocked_count + "</td>" +
        "<td>" + esc(b.earliest_deadline) + "</td>" +
        "<td>" + esc(b.latest_problem) + "</td>" +
        "</tr>";
    }).join("") || '<tr><td colspan="6" class="table-empty">当前无受限护工</td></tr>';
  }

  /* ---------- 弹窗 ---------- */
  function openModal(id) { document.getElementById(id).classList.add("open"); }
  function closeModal(id) { document.getElementById(id).classList.remove("open"); }

  /* ---------- 初始化 ---------- */
  function init() {
    if (document.body.dataset.page !== "subsidy") return;
    initTabs();
    ["appFilter", "rectFilter"].forEach(function (fid) {
      var f = document.getElementById(fid);
      f.addEventListener("submit", function (e) { e.preventDefault(); renderApps(); renderRects(); });
      f.addEventListener("reset", function () { setTimeout(function () { renderApps(); renderRects(); }, 0); });
    });
    renderApps(); renderAudits(); renderRects(); renderBlocks();
  }

  window.M5 = {
    openApp: openApp, assignAuditor: assignAuditor, audit: audit,
    openLogs: openLogs, closeModal: closeModal, init: init
  };
  document.addEventListener("DOMContentLoaded", init);
})();
