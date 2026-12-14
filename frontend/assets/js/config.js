/* 前端运行模式：默认 Mock 演示；真实认证联调用 ?mode=real。
 * 模式/API 地址保存在 sessionStorage，跨页面保持；切换模式或 API 地址时清空认证态。
 */
(function () {
  const params = new URLSearchParams(location.search);
  const explicitMode = params.get("mode");
  const explicitApi = params.get("api");
  const previousMode = sessionStorage.getItem("yhy_app_mode");
  const previousApi = sessionStorage.getItem("yhy_api_base");

  if (explicitMode === "real" || explicitMode === "mock") {
    if (previousMode && previousMode !== explicitMode) {
      sessionStorage.removeItem("yhy_access_token");
      sessionStorage.removeItem("yhy_current_user");
    }
    sessionStorage.setItem("yhy_app_mode", explicitMode);
  }
  if (explicitApi) {
    if (previousApi && previousApi !== explicitApi) {
      sessionStorage.removeItem("yhy_access_token");
      sessionStorage.removeItem("yhy_current_user");
    }
    sessionStorage.setItem("yhy_api_base", explicitApi);
  }

  window.__APP_CONFIG__ = {
    mode: explicitMode === "real" || explicitMode === "mock"
      ? explicitMode
      : (sessionStorage.getItem("yhy_app_mode") || "mock"),
    apiBase: sessionStorage.getItem("yhy_api_base") || "http://127.0.0.1:8000"
  };
})();
