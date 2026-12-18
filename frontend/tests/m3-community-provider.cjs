/* 验证 b7b319f 的 provider 契约已由真实后端路径绑定，且社区不再从护工历史派生。 */
const vm = require('node:vm'), fs = require('node:fs'), assert = require('node:assert/strict');

const DIR = ['目录社区甲', '目录社区乙'];
const USER = {user_id: 1, role_code: 'ORG_MANAGER', org_id: 1, permissions: ['caregiver:read']};
const ROW = {caregiver_id: 2, caregiver_name: '示例', org_id: 1, phone: '000',
  service_area: '历史遗留社区', employment_status: '在岗'};

function bootstrap(status) {
  const calls = [];
  const storage = new Map([['yhy_app_mode', 'real'], ['yhy_access_token', 'offline-fixture-only']]);
  const ctx = {
    URL, URLSearchParams, Event, Response,
    location: {origin: 'http://test', pathname: '/caregivers.html', search: '', replace() {}},
    sessionStorage: {getItem: k => storage.get(k) || null, setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k)},
    dispatchEvent() {},
    App: {isRealMode: () => true, toast() {}},
    fetch: async (url, opts) => {
      const path = new URL(url).pathname;
      calls.push(path);
      let data;
      if (path === '/api/common/me') data = USER;
      else if (path === '/api/m3/community-options') {
        if (status && status !== 200) {
          return new Response(JSON.stringify({code: 'ACCESS_DENIED', message: '无权读取标准社区目录'}),
            {status, headers: {'content-type': 'application/json'}});
        }
        data = {communities: DIR};
      } else if (path.includes('/service-items')) data = {items: [{service_id: 3, service_name: '项目'}], total: 1, page: 1, page_size: 200};
      else data = {items: [ROW], total: 1, page: 1, page_size: 200};
      return new Response(JSON.stringify({code: 'SUCCESS', message: '成功', data}),
        {status: 200, headers: {'content-type': 'application/json'}});
    }
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  for (const name of ['api.js', 'm3-community-provider.js', 'm3-api.js', 'm3-bootstrap.js']) {
    vm.runInContext(fs.readFileSync('frontend/assets/js/' + name, 'utf8'), ctx);
  }
  return {ctx, calls};
}

(async () => {
  const ok = bootstrap(200);
  const api = ok.ctx.M3API.create(ok.ctx.M3_CONFIG);
  assert.equal(api.mode, 'api');
  await api.identity();
  const options = await api.options();
  assert.equal(JSON.stringify(options.communities), JSON.stringify(DIR));
  assert.equal(options.communityError, '');
  assert.ok(ok.calls.includes('/api/m3/community-options'));
  assert.equal(ok.calls.filter(p => p === '/api/m3/community-options').length, 1);
  assert.ok(!options.communities.includes(ROW.service_area), '不得把护工历史服务区当作标准目录');

  const denied = bootstrap(403);
  const deniedApi = denied.ctx.M3API.create(denied.ctx.M3_CONFIG);
  await deniedApi.identity();
  const deniedOptions = await deniedApi.options();
  assert.equal(deniedOptions.communities.length, 0);
  assert.match(deniedOptions.communityError, /无权读取标准社区目录/);

  console.log(JSON.stringify({provider: 'Api.get -> /api/m3/community-options',
    directory: DIR, scenarios: ['200', '403'], passed: true}, null, 2));
})().catch(error => { console.error(error); process.exitCode = 1; });
