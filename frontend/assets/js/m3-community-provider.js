/* M3 标准社区目录提供器：必须在 m3-bootstrap.js 之前加载。
 * 公共 Api 负责 Token、解包和 401 会话处理；本脚本不缓存目录、不新增认证逻辑。
 */
(function () {
  'use strict';
  if (typeof window === 'undefined' || window.M3_STANDARD_COMMUNITY_PROVIDER) return;
  if (!window.Api || typeof window.Api.get !== 'function') return;
  window.M3_STANDARD_COMMUNITY_PROVIDER = function () {
    return window.Api.get('/api/m3/community-options');
  };
})();
