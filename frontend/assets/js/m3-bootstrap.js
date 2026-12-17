/* M3-only bridge. Authentication and data unwrapping remain owned by public Api. */
(function () {
  'use strict';
  if (window.M3_CONFIG !== undefined) return; // Explicit integration/test dependency injection.
  if (!window.App.isRealMode()) { window.M3_CONFIG = { mode: 'mock' }; return; }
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
      return { organizations, caregivers, services, communities: [...new Set(caregivers.map(c => c.service_area))] };
    }
  });
})();
