/* 公共壳：Mock / 真实认证两种模式。真实模式不回退 Mock。 */
(function () {
  const MENU = [
    { id: "dashboard", href: "dashboard.html", label: "首页概览" },
    { id: "elders", href: "elders.html", label: "老人服务" },
    { id: "orders", href: "orders.html", label: "服务订单" },
    { id: "caregivers", href: "caregivers.html", label: "护工排班" },
    { id: "health", href: "health.html", label: "健康监测" },
    { id: "subsidy", href: "subsidy.html", label: "补贴与质量" },
    { id: "system", href: "system.html", label: "个人中心" }
  ];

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

  function renderSiteHeader() {
    const shell = document.querySelector(".app-shell");
    const topbar = document.getElementById("topbar");
    const sidebar = document.getElementById("sidebar");
    if (!shell || !topbar || !sidebar) return;

    const brand = document.createElement("a");
    brand.className = "site-brand";
    brand.href = "dashboard.html";
    const brandTemplate = topbar.querySelector("template[data-site-brand]");
    if (brandTemplate) {
      brand.append(brandTemplate.content.cloneNode(true));
    } else {
      brand.innerHTML = `<img class="site-logo" src="assets/images/sangyuli-mark.png" alt="桑榆里"><span class="site-brand-name">桑榆里</span><span class="site-brand-sub">社区居家养老服务平台</span>`;
    }

    const active = document.body.dataset.page;
    const links = MENU.map(({id, href, label}) => id === active
      ? `<a class="nav-item active" href="${href}" aria-current="page">${label}</a>`
      : `<a class="nav-item" href="${href}">${label}</a>`).join("");
    sidebar.className = "site-navigation";
    sidebar.innerHTML = `<nav class="sidebar-nav" aria-label="主导航">${links}</nav>`;

    const user = getUser() || {};
    const account = document.createElement("div");
    account.className = "site-account";
    const name = document.createElement("span");
    name.textContent = user.real_name || user.name || user.username || "当前用户";
    const exit = document.createElement("button");
    exit.type = "button";
    exit.title = "退出";
    exit.textContent = "退出";
    exit.addEventListener("click", logout);
    account.append(name, exit);

    topbar.className = "site-header";
    shell.prepend(topbar);
    topbar.replaceChildren(brand, sidebar, account);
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
  async function initLogin() {
    const form = document.getElementById("loginForm");
    if (!form) return;
    const submit = form.querySelector('button[type="submit"]');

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
            user_id: 1, username, real_name: username === "admin" ? "演示管理员" : username,
            role_code: "COMMUNITY_ADMIN", role_name: "社区管理员",
            org_name: "阳光社区养老服务中心",
            permissions: ["service_order:read", "monitor_device:read", "vital_sign:read", "vital_sign:write", "emergency_event:read", "emergency:raise", "emergency:accept", "emergency:close"]
          });
        }
        location.replace(getNextTarget());
      } catch (err) {
        // 真实模式失败不回退 Mock；登录 401 由 api.js 只抛错、不跳转
        showLoginError((err && err.message) || "登录失败，请检查账号或密码。");
      } finally {
        if (submit) { submit.disabled = false; submit.textContent = "登录"; }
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
    renderSiteHeader();
    if (page === "orders" && window.initOrdersPage) window.initOrdersPage();
    if (page === "health" && window.initHealthPage) window.initHealthPage();
    if (page === "dashboard" && window.initDashboardPage) window.initDashboardPage();
    if (page === "system" && window.initSystemPage) window.initSystemPage();
  }

  window.App = { getUser, toast, statusBadge, logout, isRealMode, handleError, showPermissionBanner };
  document.addEventListener("DOMContentLoaded", initPage);
})();
