/* 公共请求封装：不透明 Bearer Token + 统一响应/错误/分页。
 * 默认同源；开发期可在页面加载前设置：
 * <script>window.__API_BASE__ = "http://127.0.0.1:8000";</script>
 */
(function () {
  const TOKEN_KEY = "yhy_access_token";
  const USER_KEY = "yhy_current_user";
  const CFG = (typeof window !== "undefined" && window.__APP_CONFIG__) || {};
  const API_BASE = CFG.apiBase || (typeof window !== "undefined" && window.__API_BASE__) || "";

  class ApiError extends Error {
    constructor(status, code, message, details, requestId) {
      super(message || "请求失败");
      this.name = "ApiError";
      this.status = status;
      this.code = code || "HTTP_ERROR";
      this.details = details || null;
      this.requestId = requestId || null;
    }
  }

  function getToken() {
    return sessionStorage.getItem(TOKEN_KEY) || "";
  }
  function setToken(token) {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    else sessionStorage.removeItem(TOKEN_KEY);
  }
  function getCurrentUser() {
    try { return JSON.parse(sessionStorage.getItem(USER_KEY) || "null"); }
    catch (e) { return null; }
  }
  function setCurrentUser(user) {
    if (user) sessionStorage.setItem(USER_KEY, JSON.stringify(user));
    else sessionStorage.removeItem(USER_KEY);
  }
  function clearAuth() {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(USER_KEY);
  }

  function isLoginPage() {
    return /(^|\/)index\.html$/.test(location.pathname) || location.pathname.endsWith("/");
  }

  function redirectToLogin() {
    if (isLoginPage()) return;
    const next = encodeURIComponent(location.pathname + location.search);
    location.replace(`index.html?next=${next}`);
  }

  function buildUrl(path, query) {
    const base = API_BASE || location.origin;
    const url = new URL(path, base.replace(/\/+$/, "") + "/");
    if (query) {
      Object.entries(query).forEach(([key, value]) => {
        if (value === undefined || value === null || value === "") return;
        url.searchParams.set(key, String(value));
      });
    }
    return url.toString();
  }

  async function parseBody(response) {
    const type = response.headers.get("content-type") || "";
    if (!type.includes("application/json")) return null;
    return response.json().catch(() => null);
  }

  async function request(path, options) {
    const opts = options || {};
    const headers = Object.assign({ "Accept": "application/json" }, opts.headers || {});
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    let body;
    if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(opts.body);
    }

    let response;
    try {
      response = await fetch(buildUrl(path, opts.query), {
        method: opts.method || "GET",
        headers,
        body,
        credentials: opts.credentials || "same-origin",
        signal: opts.signal
      });
    } catch (error) {
      if (error && error.name === "AbortError") throw error;
      throw new ApiError(0, "NETWORK_ERROR", "网络连接失败，请检查后端服务是否启动。");
    }

    const payload = await parseBody(response);
    const requestId = response.headers.get("x-request-id") || (payload && payload.request_id) || null;
    const code = payload && typeof payload.code === "string" ? payload.code : "HTTP_ERROR";
    const message = (payload && (payload.message || payload.detail)) || `请求失败（HTTP ${response.status}）`;

    if (response.status === 401) {
      if (opts.skipAuthRedirect) {
        throw new ApiError(401, code, message || "登录失败，请检查账号或密码。", payload && payload.details, requestId);
      }
      clearAuth();
      redirectToLogin();
      throw new ApiError(401, code, message || "登录已失效，请重新登录。", payload && payload.details, requestId);
    }

    if (!response.ok || code !== "SUCCESS") {
      throw new ApiError(response.status, code, message, payload && payload.details, requestId);
    }

    return payload ? payload.data : null;
  }

  const Api = {
    ApiError,
    getToken,
    setToken,
    getCurrentUser,
    setCurrentUser,
    clearAuth,
    request,

    get(path, query, options) {
      return request(path, Object.assign({}, options, { method: "GET", query }));
    },
    post(path, body, options) {
      return request(path, Object.assign({}, options, { method: "POST", body }));
    },
    patch(path, body, options) {
      return request(path, Object.assign({}, options, { method: "PATCH", body }));
    },
    delete(path, options) {
      return request(path, Object.assign({}, options, { method: "DELETE" }));
    },

    async login(username, password) {
      const data = await Api.post("/api/common/login", { username, password }, { skipAuthRedirect: true });
      const token = data && (data.token || data.access_token);
      if (!token) throw new ApiError(500, "INVALID_LOGIN_RESPONSE", "登录响应缺少 token。");
      setToken(token);
      const user = (data && (data.user || data.principal)) || data;
      if (user) setCurrentUser(user);
      return data;
    },

    async me() {
      const data = await Api.get("/api/common/me");
      const user = (data && (data.user || data.principal)) || data;
      setCurrentUser(user);
      return user;
    },

    async logout() {
      try {
        await Api.post("/api/common/logout", {});
      } finally {
        clearAuth();
        location.replace("index.html");
      }
    },

    can(action) {
      const user = getCurrentUser();
      return !!user && Array.isArray(user.permissions) && user.permissions.includes(action);
    },

    /** 分页请求：自动把 page/page_size 作为 query，返回 {items,total,page,page_size} */
    page(path, params) {
      return Api.get(path, params || {});
    }
  };

  window.Api = Api;
})();
