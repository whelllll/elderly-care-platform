/* 公共壳：登录态、侧边栏、顶部栏、通用组件。Mock 阶段不接真实后端。 */
(function () {
  const AUTH_KEY = "yhy_demo_user";
  const MENU = [
    { section: "工作台", items: [
      { id: "dashboard", href: "dashboard.html", icon: "⌂", label: "首页概览" }
    ]},
    { section: "业务管理", items: [
      { id: "elders", href: "elders.html", icon: "♡", label: "老人服务", badge: "成员1" },
      { id: "orders", href: "orders.html", icon: "▤", label: "服务订单" },
      { id: "caregivers", href: "caregivers.html", icon: "◷", label: "护工排班", badge: "成员3" },
      { id: "health", href: "health.html", icon: "⌁", label: "健康监测" },
      { id: "subsidy", href: "subsidy.html", icon: "◈", label: "补贴与质量", badge: "成员5" }
    ]},
    { section: "系统", items: [
      { id: "system", href: "system.html", icon: "⚙", label: "用户与角色", badge: "成员4/2" }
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

  function getUser() {
    try { return JSON.parse(localStorage.getItem(AUTH_KEY)); } catch (e) { return null; }
  }
  function setUser(user) { localStorage.setItem(AUTH_KEY, JSON.stringify(user)); }
  function clearUser() { localStorage.removeItem(AUTH_KEY); }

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

  function statusBadge(status) {
    const map = {
      "待派单": "warning", "待接单": "info", "服务中": "info",
      "待审核": "warning", "已完成": "success", "已取消": "muted",
      "正常": "success", "故障": "danger",
      "待响应": "danger", "处置中": "warning", "已闭环": "success", "已误报": "muted"
    };
    return `<span class="badge ${map[status] || "muted"}">${status}</span>`;
  }

  function logout() {
    clearUser();
    location.href = "index.html";
  }

  function renderSidebar() {
    const el = document.getElementById("sidebar");
    if (!el) return;
    const active = document.body.dataset.page || "";
    const user = getUser() || {};
    const sections = MENU.map(section => `
      <div class="nav-section">
        <div class="nav-section-title">${section.section}</div>
        ${section.items.map(item => {
          const isActive = item.id === active;
          const isTodo = item.href === "#";
          const badge = item.badge ? `<span class="nav-badge">${item.badge}</span>` : "";
          return `<a class="nav-item ${isActive ? "active" : ""} ${isTodo ? "disabled" : ""}"
                     href="${isTodo ? "javascript:void(0)" : item.href}"
                     data-todo="${isTodo ? item.label + "页面由" + (item.owner || "对应成员") + "负责，待接入" : ""}">
                    <span class="nav-icon">${item.icon}</span>
                    <span>${item.label}</span>
                    ${badge}
                  </a>`;
        }).join("")}
      </div>`).join("");
    el.innerHTML = `
      <div class="sidebar-top">
        <div class="brand-mark">
          <div class="logo">颐</div>
          <div><strong>颐养通</strong><span>COMMUNITY CARE</span></div>
        </div>
      </div>
      <nav class="sidebar-nav">${sections}</nav>
      <div class="sidebar-foot">
        <b>社区居家养老智慧服务平台</b><br>
        数据库课程设计 · 统一演示端
      </div>`;
    el.querySelectorAll("[data-todo]").forEach(a => {
      a.addEventListener("click", () => {
        if (a.dataset.todo) toast(a.dataset.todo, "");
      });
    });
  }

  function renderTopbar() {
    const el = document.getElementById("topbar");
    if (!el) return;
    const page = document.body.dataset.page || "dashboard";
    const [title, crumb] = PAGE_TITLE[page] || ["工作台", "工作台"];
    const user = getUser() || {};
    const initials = (user.name || "管").slice(-2);
    el.innerHTML = `
      <div>
        <div class="topbar-title">${title}</div>
        <div class="topbar-crumb">${crumb}</div>
      </div>
      <div class="topbar-spacer"></div>
      <div class="topbar-search">⌕ <input placeholder="搜索老人、订单、设备..." aria-label="搜索"></div>
      <button class="icon-btn" title="消息" onclick="App.toast('暂无新消息')">◌</button>
      <div class="user-chip">
        <div class="avatar">${initials}</div>
        <div><b>${user.name || "社区管理员"}</b><span>${user.roleName || "COMMUNITY_ADMIN"} · ${user.org || "阳光社区"}</span></div>
        <button class="icon-btn" title="退出" onclick="App.logout()">⎋</button>
      </div>`;
  }

  function initLogin() {
    const form = document.getElementById("loginForm");
    if (!form) return;
    const error = document.getElementById("loginError");
    form.addEventListener("submit", e => {
      e.preventDefault();
      const username = form.username.value.trim();
      const password = form.password.value;
      if (!username || !password) {
        error.textContent = "请输入账号和密码。";
        error.classList.add("show");
        return;
      }
      setUser({ name: username === "admin" ? "曹庆庆" : username, role: "COMMUNITY_ADMIN", roleName: "社区管理员", org: "阳光社区养老服务中心" });
      location.href = "dashboard.html";
    });
  }

  function initProtected() {
    if (document.body.dataset.protected !== "true") return true;
    if (!getUser()) {
      location.replace("index.html");
      return false;
    }
    return true;
  }

  function initPage() {
    if (document.body.dataset.page === "login") { initLogin(); return; }
    if (!initProtected()) return;
    renderSidebar();
    renderTopbar();
    const page = document.body.dataset.page;
    if (page === "orders" && window.initOrdersPage) window.initOrdersPage();
    if (page === "health" && window.initHealthPage) window.initHealthPage();
    if (page === "dashboard" && window.initDashboardPage) window.initDashboardPage();
  }

  window.App = { getUser, setUser, clearUser, toast, statusBadge, logout, initPage };
  document.addEventListener("DOMContentLoaded", initPage);
})();
