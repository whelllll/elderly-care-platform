/* M1/M2 模块适配：复用成员4的 window.Api，不实现公共认证或 fetch。
 * 默认仍为 Mock。真实模式需在脚本加载前显式设置 M1_MODE/M2_MODE='api'，
 * 并由公共壳先加载 api.js、完成真实身份接入。缺依赖时页面报错，禁止回退 Mock。
 */
(function(root) {
  ['M1', 'M2'].forEach(module => {
    if (!root[module + '_MODE'] && root.__APP_CONFIG__) {
      root[module + '_MODE'] = root.__APP_CONFIG__.mode === 'real' ? 'api' : 'mock';
    }
    if (root[module + '_MODE'] !== 'api' || typeof root[module + '_REQUEST'] === 'function') return;
    root[module + '_REQUEST'] = (path, options = {}) => {
      if (!root.Api || typeof root.Api.request !== 'function') {
        throw Error('公共 api.js 尚未加载，请先完成公共壳接入');
      }
      // Api.request 已返回 data，并负责 Bearer、JSON、错误和 401 处理。
      return root.Api.request(path, options);
    };
  });
})(window);
