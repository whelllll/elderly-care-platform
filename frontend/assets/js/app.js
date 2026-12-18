/* 公共壳：Mock / 真实认证两种模式。真实模式不回退 Mock。 */
(function () {
  const MENU = [
    { section: "工作台", items: [
      { id: "dashboard", href: "dashboard.html", icon: "⌂", label: "首页概览" }
    ]},
    { section: "业务管理", items: [
      { id: "elders", href: "elders.html", icon: "♡", label: "老人服务" },
      { id: "orders", href: "orders.html", icon: "▤", label: "服务订单" },
      { id: "caregivers", href: "caregivers.html", icon: "◷", label: "护工排班" },
      { id: "health", href: "health.html", icon: "⌁", label: "健康监测" },
      { id: "subsidy", href: "subsidy.html", icon: "◈", label: "补贴与质量" }
    ]},
    { section: "系统", items: [
      { id: "system", href: "system.html", icon: "⚙", label: "用户与角色" }
    ]}
  ];
  const PAGE_TITLE = {
    dashboard: ["首页概览", "工作台 / 首页概览"],
    orders: ["服务订单", "业务管理 / 服务订单"],
    health: ["健康监测", "业务管理 / 健康监测"],
    elders: ["老人服务", "业务管理 / 老人服务"],
    caregivers: ["护工排班", "业务管理 / 护工排班"],
    subsidy: ["补贴与质量", "业务管理 / 补贴与质量"],
    system: ["用户与角色", "系统 / 用户与角色"]
  };

  function config() { return window.__APP_CONFIG__ || {}; }
  function isRealMode() {
    return config().mode === "real" || new URLSearchParams(location.search).get("mode") === "real";
  }
  function getUser() {
    return window.Api ? Api.getCurrentUser() : null;
  }
  function toast(message, type) {
    const wrap = document.getElementById("toastWrap") || (() => {
      const el = document.createElement("div");
      el.id = "toastWrap"; el.className = "toast-wrap";
      document.body.appendChild(el); return el;
    })();
    const el = document.createElement("div");
    el.className = "toast " + (type || "");
    el.textContent = message;
    wrap.appendChild(el);
    setTimeout(() => el.remove(), 2600);
  }
  function showPermissionBanner(message) {
    const page = document.querySelector(".page");
    if (!page) return;
    let banner = document.getElementById("permissionBanner");
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "permissionBanner";
      banner.className = "permission-banner";
      page.prepend(banner);
    }
    banner.innerHTML = `<b>权限不足</b><span>${message || "当前账号无权访问该数据或执行该操作。"}</span>`;
  }

  function handleError(err) {
    if (!err) return;
    if (err.status === 401) return; // 由 api.js 统一清理并跳登录
    if (err.status === 403) {
      showPermissionBanner(err.message);
      toast(err.message || "无权限或数据范围不足", "error");
      return;
    }
    if (err.status === 422) { toast(err.message || "请求参数不合法", "error"); return; }
    if (err.status === 409) { toast(err.message || "业务状态冲突，请刷新后重试", "error"); return; }
    toast(err.message || "请求失败，请稍后重试", "error");
  }

  function statusBadge(status) {
    const map = {
      "待派单": "warning", "待接单": "info", "待服务": "info", "服务中": "info",
      "已完成": "success", "已取消": "muted",
      "正常": "success", "故障": "danger",
      "待响应": "danger", "处置中": "warning", "已闭环": "success", "已误报": "muted"
    };
    return `<span class="badge ${map[status] || "muted"}">${status}</span>`;
  }
  function logout() {
    if (isRealMode() && window.Api) {
      Api.logout().catch(() => { clearLocalAndGo(); });
      return;
    }
    clearLocalAndGo();
  }
  function clearLocalAndGo() {
    if (window.Api) Api.clearAuth();
    location.replace("index.html");
  }
  function goHomeForLogin() {
    const current = (location.pathname.split("/").pop() || "index.html") + location.search;
    location.replace("index.html?next=" + encodeURIComponent(current));
  }

  function renderSidebar() {
    const el = document.getElementById("sidebar");
    if (!el) return;
    const active = document.body.dataset.page || "";
    const sections = MENU.map(section => `
      <div class="nav-section">
        <div class="nav-section-title">${section.section}</div>
        ${section.items.map(item => {
          const isActive = item.id === active;
          const isTodo = item.href === "#";
          return `<a class="nav-item ${isActive ? "active" : ""} ${isTodo ? "disabled" : ""}"
                     href="${isTodo ? "javascript:void(0)" : item.href}">
                    <span class="nav-icon">${item.icon}</span><span>${item.label}</span>
                  </a>`;
        }).join("")}
      </div>`).join("");
    el.innerHTML = `
      <div class="sidebar-top"><div class="brand-mark"><div class="logo">桑</div>
        <div><strong>桑榆里</strong><span>COMMUNITY CARE</span></div></div></div>
      <nav class="sidebar-nav">${sections}</nav>
      <div class="sidebar-foot"><b>社区居家养老智慧服务平台</b></div>`;
  }

  function renderTopbar() {
    const el = document.getElementById("topbar");
    if (!el) return;
    const page = document.body.dataset.page || "dashboard";
    const [title, crumb] = PAGE_TITLE[page] || ["工作台", "工作台"];
    const user = getUser() || {};
    const name = user.real_name || user.name || user.username || "当前用户";
    const role = user.role_name || user.roleName || user.role_code || user.role || "—";
    const org = user.org_name || user.org || "";
    el.innerHTML = `
      <div><div class="topbar-title">${title}</div><div class="topbar-crumb">${crumb}</div></div>
      <div class="topbar-spacer"></div>
      <div class="topbar-search">⌕ <input placeholder="搜索老人、订单、设备..." aria-label="搜索"></div>
      <button class="icon-btn" title="消息" onclick="App.toast('暂无新消息')">◌</button>
      <div class="user-chip">
        <div class="avatar">${(name || "管").slice(-2)}</div>
        <div><b>${name}</b><span>${role}${org ? " · " + org : ""}</span></div>
        <button class="icon-btn" title="退出" onclick="App.logout()">⎋</button>
      </div>`;
  }

  function showLoginError(message) {
    const error = document.getElementById("loginError");
    if (!error) return;
    error.textContent = message || "登录失败，请稍后重试。";
    error.classList.add("show");
  }
  function clearLoginError() {
    const error = document.getElementById("loginError");
    if (error) { error.textContent = ""; error.classList.remove("show"); }
  }
  function getNextTarget() {
    const next = new URLSearchParams(location.search).get("next") || "";
    if (/^[A-Za-z0-9_-]+\.html(\?[A-Za-z0-9_=&%.-]+)?$/.test(next)) return next;
    return "dashboard.html";
  }
  function openLoginModal(target) {
    const modal = document.getElementById("loginModal");
    if (!modal) return;
    modal.dataset.next = target || getNextTarget();
    clearLoginError();
    if (typeof modal.showModal === "function") modal.showModal();
    else modal.setAttribute("open", "");
    const first = document.getElementById("username");
    if (first) first.focus();
  }
  function closeLoginModal() {
    const modal = document.getElementById("loginModal");
    if (!modal) return;
    if (typeof modal.close === "function") modal.close();
    else modal.removeAttribute("open");
    clearLoginError();
  }

  async function initLogin() {
    const form = document.getElementById("loginForm");
    if (!form) return;
    const submit = form.querySelector('button[type="submit"]');
    const modal = document.getElementById("loginModal");
    const entry = document.getElementById("loginEntry");
    let returnFocus = null;

    if (entry) {
      if (getUser()) entry.textContent = "进入工作台";
      entry.addEventListener("click", () => {
        if (getUser()) { location.replace("dashboard.html"); return; }
        returnFocus = entry;
        openLoginModal();
      });
    }

    document.querySelectorAll(".login-feature[data-target]").forEach(card => {
      card.addEventListener("click", () => {
        const target = card.dataset.target;
        if (getUser()) { location.replace(target); return; }
        returnFocus = card;
        openLoginModal(target);
      });
    });

    if (modal) {
      const closeBtn = document.getElementById("loginModalClose");
      if (closeBtn) closeBtn.addEventListener("click", () => {
        closeLoginModal();
        if (returnFocus) returnFocus.focus();
      });
      modal.addEventListener("click", e => {
        if (e.target === modal) {
          closeLoginModal();
          if (returnFocus) returnFocus.focus();
        }
      });
      modal.addEventListener("close", clearLoginError);
      if (new URLSearchParams(location.search).has("next") && !getUser()) openLoginModal();
    }

    form.addEventListener("submit", async e => {
      e.preventDefault();
      clearLoginError();
      const username = form.username.value.trim();
      const password = form.password.value;
      if (!username || !password) { showLoginError("请输入账号和密码。"); return; }
      if (submit) { submit.disabled = true; submit.textContent = "登录中..."; }
      try {
        if (isRealMode()) {
          await Api.login(username, password);
          await Api.me();
        } else {
          Api.setToken("mock-token");
          Api.setCurrentUser({
            user_id: 1, username, real_name: username === "admin" ? "曹庆庆" : username,
            role_code: "COMMUNITY_ADMIN", role_name: "社区管理员",
            org_name: "阳光社区养老服务中心",
            permissions: ["service_order:read", "monitor_device:read", "vital_sign:read", "vital_sign:write", "emergency_event:read", "emergency:raise", "emergency:accept", "emergency:close"]
          });
        }
        location.replace(modal && modal.dataset.next ? modal.dataset.next : getNextTarget());
      } catch (err) {
        // 真实模式失败不回退 Mock；登录 401 由 api.js 只抛错、不跳转
        showLoginError((err && err.message) || "登录失败，请检查账号或密码。");
      } finally {
        if (submit) { submit.disabled = false; submit.textContent = "登 录"; }
      }
    });
  }

  async function ensureAuth() {
    if (document.body.dataset.protected !== "true") return true;
    if (!isRealMode()) {
      if (!getUser()) { goHomeForLogin(); return false; }
      return true;
    }
    if (!Api.getToken()) { goHomeForLogin(); return false; }
    try {
      await Api.me();
      return true;
    } catch (err) {
      if (err && err.status === 401) return false;
      document.body.innerHTML = `<div style="padding:40px;font-family:inherit;">
        <h2>无法连接后端认证服务</h2>
        <p style="color:#667085;">请检查后端服务状态后重试。</p>
        <p class="mono" style="color:#98a2b3;">${(err && err.message) || ""}</p>
        <a href="index.html?mode=real">返回登录</a></div>`;
      return false;
    }
  }

  async function initPage() {
    const page = document.body.dataset.page;
    if (page === "home" || page === "login") { initLogin(); return; }
    if (!(await ensureAuth())) return;
    renderSidebar();
    renderTopbar();
    if (page === "orders" && window.initOrdersPage) window.initOrdersPage();
    if (page === "health" && window.initHealthPage) window.initHealthPage();
    if (page === "dashboard" && window.initDashboardPage) window.initDashboardPage();
    if (page === "system" && window.initSystemPage) window.initSystemPage();
  }

  window.App = { getUser, toast, statusBadge, logout, isRealMode, handleError, showPermissionBanner };
  document.addEventListener("DOMContentLoaded", initPage);
})();
