/* 前端运行模式：默认 Mock 演示；真实认证联调用 ?mode=real。
 * 模式/API 地址保存在 sessionStorage，跨页面保持；关闭标签页即失效。
 */
(function () {
  const params = new URLSearchParams(location.search);
  const explicitMode = params.get("mode");
  const explicitApi = params.get("api");
  if (explicitMode === "real" || explicitMode === "mock") {
    sessionStorage.setItem("yhy_app_mode", explicitMode);
  }
  if (explicitApi) sessionStorage.setItem("yhy_api_base", explicitApi);
  window.__APP_CONFIG__ = {
    mode: explicitMode === "real" || explicitMode === "mock"
      ? explicitMode
      : (sessionStorage.getItem("yhy_app_mode") || "mock"),
    apiBase: sessionStorage.getItem("yhy_api_base") || "http://127.0.0.1:8000"
  };
})();
