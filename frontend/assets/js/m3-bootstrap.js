/* M3-only bridge. Authentication and data unwrapping remain owned by public Api. */
(function () {
  'use strict';
  if (window.M3_CONFIG !== undefined) return; // Explicit integration/test dependency injection.
  if (!window.App.isRealMode()) { window.M3_CONFIG = { mode: 'mock' }; return; }
  // Must be supplied by the confirmed public/backend integration. Never derive this dictionary from staff/elder rows.
  const communityProvider = window.M3_STANDARD_COMMUNITY_PROVIDER;
  async function standardCommunities() {
    try {
      if (typeof communityProvider !== 'function') throw Error('标准社区来源尚未接入，请联系接口负责人；当前不能新增或编辑护工');
      const data = await communityProvider();
      if (!Array.isArray(data?.communities) || !data.communities.length || data.communities.some(x => typeof x !== 'string' || !x.trim() || x !== x.trim() || x.length > 200)) throw Error('标准社区目录为空或格式错误，暂不能保存护工');
      return { communities: [...new Set(data.communities)], communityError: '' };
    } catch (error) {
      if (error.status === 401) throw error;
      return { communities: [], communityError: error.status === 403 ? '无权读取标准社区目录，暂不能保存护工' : (error.message || '标准社区目录暂不可用，请稍后重试') };
    }
  }
  async function all(path) {
    const items = [];
    for (let page = 1; ; page++) {
      const data = await Api.get(path, { page, page_size: 200 });
      if (!Array.isArray(data?.items) || !Number.isInteger(data.total) || data.total > 5000) throw Error('选项数据响应无效或过多');
      items.push(...data.items);
      if (items.length === data.total) return items;
      if (!data.items.length || items.length > data.total) throw Error('选项分页不完整，请重试');
    }
  }
  window.M3_CONFIG = Object.freeze({
    mode: 'api', request: Api.request.bind(Api), getIdentity: Api.me.bind(Api),
    async getOptions() {
      // Both routes already exist on the integration branch. No invented common/options route.
      const caregivers = await all('/api/m3/caregivers');
      let services = [];
      try { services = await all('/api/m2/service-items'); }
      catch (error) { if (error.status === 401) throw error; App.toast('服务项目选项暂不可用，资质保存需等待接口恢复', 'error'); }
      const organizations = [...new Map(caregivers.map(c => [c.org_id, { org_id: c.org_id, org_name: c.org_name || `机构 #${c.org_id}` }])).values()];
      const me = Api.getCurrentUser();
      if (me?.org_id && !organizations.some(o => o.org_id === me.org_id)) organizations.push({ org_id: me.org_id, org_name: `机构 #${me.org_id}` });
      return { organizations, caregivers, services, ...await standardCommunities() };
    }
  });
})();
