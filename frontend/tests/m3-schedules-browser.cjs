/* Phase 2 browser acceptance; local fixtures only, never connects to a database. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const http = require('node:http'), fs = require('node:fs'), path = require('node:path');
const root = path.resolve(__dirname, '..'), shots = path.join(root, 'docs/screenshots');
const checks = [], errors = [];
const server = http.createServer((req, res) => {
  const target = path.resolve(root, '.' + decodeURIComponent(req.url.split('?')[0]));
  if (!target.startsWith(root + path.sep)) { res.writeHead(403); res.end(); return; }
  fs.readFile(target, (err, data) => { res.statusCode = err ? 404 : 200; res.setHeader('Content-Type', target.endsWith('.js') ? 'application/javascript' : target.endsWith('.css') ? 'text/css' : 'text/html; charset=utf-8'); res.end(err ? 'missing' : data); });
});
(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1050 }, timezoneId: 'America/New_York' });
  page.on('pageerror', e => errors.push(e.message));
  await page.addInitScript(() => sessionStorage.setItem('yhy_current_user', JSON.stringify({ name: 'M3演示' })));
  await page.route('**/m3-mock.js', async route => {
    const source = fs.readFileSync(path.join(root, 'assets/js/m3-mock.js'), 'utf8');
    await route.fulfill({ contentType: 'application/javascript', body: source + '\nconst original=M3Mock.create; M3Mock.create=()=>{const a=original(); window.testAdapter=a;window.testWrites=[];const save=a.save;a.save=(r,id,b)=>{testWrites.push({r,id,b});return save(r,id,b);};return a;};' });
  });
  const list = page.locator('#m3-body');
  const row = id => list.locator('tr').filter({ has: page.locator('td:first-child', { hasText: String(id) }) });
  async function count(n) { await page.locator('#m3-count').filter({ hasText: `共 ${n} 条` }).waitFor(); }
  async function query() { await page.getByRole('button', { name: '查询', exact: true }).click(); }
  async function reset() { await page.getByRole('button', { name: '重置', exact: true }).click(); }
  async function save() { await page.getByRole('button', { name: '保存', exact: true }).click(); }
  try {
    await page.goto(base + '/caregivers.html'); await count(23);
    await page.getByRole('tab', { name: '排班管理' }).click(); await count(15); await page.locator('#m3-size').selectOption('10'); await count(15);
    const month = await page.locator('#m3-month').inputValue(); const day = n => month + '-' + String(n).padStart(2, '0');
    assert.equal(await list.locator('tr').count(), 10);
    assert.match(await row(9701).innerText(), /22:00:00/); assert.match(await row(9701).innerText(), /跨日班次/);
    assert.equal(await row(9701).getByRole('button', { name: '编辑' }).isDisabled(), true);
    assert.equal(await row(9702).getByRole('button', { name: '编辑' }).isDisabled(), true); // withdrawn dispatch still history.
    assert.equal(await row(9701).locator('td').nth(6).innerText(), '2');
    assert.equal(await row(9701).locator('td').nth(7).innerText(), '1');
    await row(9701).getByRole('button', { name: '详情' }).click(); await page.locator('.m3-details').waitFor();
    assert.match(await page.locator('.m3-details').innerText(), /2 \/ 3 · 剩余 1/);
    assert.match(await page.locator('.m3-details').innerText(), /修改规则待确认/);
    await page.screenshot({ path: path.join(shots, 'M3-S2-01-排班详情.png'), fullPage: true });
    await page.getByRole('button', { name: '关闭弹窗' }).click();
    await page.getByRole('button', { name: '下一页' }).click(); await page.getByText('第 2 / 2 页', { exact: false }).waitFor(); assert.equal(await list.locator('tr').count(), 5);
    await page.locator('#m3-size').selectOption('20'); await count(15); await list.locator('tr').nth(14).waitFor();
    checks.push('排班列表、分页/每页条数、详情、跨日时间、容量派生口径、历史派单编辑禁用');
    await page.locator('#m3-filter [name=caregiver_id]').selectOption('9301'); await page.locator('#m3-filter [name=org_id]').selectOption('9101'); await query(); await count(2);
    await page.locator('#m3-filter [name=schedule_status]').selectOption('关闭'); await query(); await count(1);
    await reset(); await count(15);
    await page.locator('#m3-filter [name=date_from]').fill(day(1)); await page.locator('#m3-filter [name=date_to]').fill(day(1)); await query(); await count(2);
    assert.match(await list.innerText(), /9715/); // starts before date window but overlaps it.
    await page.locator('#m3-filter [name=date_from]').fill(day(5)); await page.locator('#m3-filter [name=date_to]').fill(day(5)); await query(); await count(1); assert.doesNotMatch(await list.innerText(), /9714/);
    await reset(); await count(15); checks.push('护工/机构/状态组合筛选、日期交集、跨月覆盖、午夜右端不计入次日');
    await page.screenshot({ path: path.join(shots, 'M3-S2-02-排班列表.png'), fullPage: true });
    await page.getByRole('button', { name: '+ 新增排班', exact: true }).click();
    await page.locator('#m3-edit-start_time').fill(day(2) + 'T07:00'); await page.locator('#m3-edit-end_time').fill(day(2) + 'T06:00'); await page.locator('#m3-edit-max_orders').fill('3'); await save();
    await page.getByText('结束时间必须晚于开始时间；允许跨日及首尾相接。', { exact: true }).waitFor();
    await page.locator('#m3-edit-end_time').fill(day(2) + 'T08:00'); await save(); await page.locator('.m3-form-error').filter({ hasText: '9702' }).waitFor(); // closed schedule conflict.
    await page.screenshot({ path: path.join(shots, 'M3-S2-03-排班冲突.png'), fullPage: true });
    await page.locator('#m3-edit-start_time').fill(day(2) + 'T14:00'); await page.locator('#m3-edit-end_time').fill(day(2) + 'T16:00'); await save(); await count(16);
    await page.locator('#m3-filter [name=caregiver_id]').selectOption('9301'); await query(); await count(3);
    await row(9901).getByRole('button', { name: '编辑' }).click(); await page.locator('#m3-edit-end_time').fill(day(2) + 'T17:00'); await save(); await page.locator('#m3-dialog').waitFor({ state: 'hidden' });
    await row(9901).filter({ hasText: '17:00:00' }).waitFor();
    const writes = await page.evaluate(() => testWrites);
    for (const w of writes) { assert.deepEqual(Object.keys(w.b).sort(), ['caregiver_id', 'end_time', 'max_orders', 'schedule_status', 'start_time']); assert.match(w.b.start_time, /\+08:00$/); }
    checks.push('时间先后校验、关闭班次冲突409、首尾相接允许、新增编辑排除自身、只提交五字段与北京时间偏移');
    await reset(); await count(16);
    // Restore a cancelled overlapping schedule must check conflicts again.
    await row(9703).getByRole('button', { name: '编辑' }).click(); await page.locator('#m3-edit-caregiver_id').selectOption('9301');
    await page.locator('#m3-edit-start_time').fill(day(1) + 'T23:00'); await page.locator('#m3-edit-end_time').fill(day(2) + 'T01:00');
    await page.locator('#m3-edit-schedule_status').selectOption('开放'); await save(); await page.locator('.m3-form-error').filter({ hasText: '9701' }).waitFor();
    await page.locator('#m3-edit-schedule_status').selectOption('取消'); await save(); await page.locator('#m3-dialog').waitFor({ state: 'hidden' });
    checks.push('取消班次可重叠、恢复开放时重新检查冲突');
    await page.getByRole('button', { name: '日历', exact: true }).click(); await page.locator('#m3-status').filter({ hasText: '完整加载 16 个班次' }).waitFor();
    assert.equal(await page.locator('#m3-pagination').isVisible(), false);
    assert.equal(await page.locator('[data-schedule-id="9701"]').count(), 2);
    assert.equal(await page.locator(`[data-date="${day(5)}"] [data-schedule-id="9714"]`).count(), 0);
    assert.ok(await page.locator('[data-schedule-id="9715"]').count() >= 1);
    await page.screenshot({ path: path.join(shots, 'M3-S2-04-排班日历.png'), fullPage: true });
    await page.locator('[data-schedule-id="9701"]').first().click(); await page.locator('.m3-details').waitFor(); await page.getByRole('button', { name: '关闭弹窗' }).click();
    checks.push('完整日历（超过列表一页）、跨日分段、日历详情、午夜结束无次日空段');
    await page.evaluate(() => testAdapter.failOnce()); await query(); await page.locator('#m3-status').getByRole('button', { name: '重试' }).waitFor();
    assert.equal(await page.locator('.m3-calendar-event').count(), 0); await page.locator('#m3-status').getByRole('button', { name: '重试' }).click(); await page.locator('#m3-status').filter({ hasText: '完整加载 16' }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 }); await page.screenshot({ path: path.join(shots, 'M3-S2-05-窄屏日历.png'), fullPage: true });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    checks.push('日历失败清空并重试、窄屏局部横向滚动、浏览器纽约时区下仍按北京时间');
    // All-pages and missing-capacity checks use transport substitutes, not a real HTTP backend.
    const aggregate = await page.evaluate(async () => {
      let calls = 0;
      const span = { start_time: '2026-12-01T08:00:00+08:00', end_time: '2026-12-01T09:00:00+08:00' };
      const items = await M3Schedules.allPages({ list: async () => ++calls === 1 ? { items: [{ schedule_id: 1, ...span }], total: 2 } : { items: [{ schedule_id: 2, ...span }], total: 2 } }, {}, () => true);
      let failed = false; try { await M3Schedules.allPages({ list: async () => ({ items: [], total: 1 }) }, {}, () => true); } catch { failed = true; }
      return { count: items.length, calls, failed, capacity: M3Schedules.capacity({ max_orders: 3 }) };
    });
    assert.deepEqual(aggregate, { count: 2, calls: 2, failed: true, capacity: '容量信息待后端提供' });
    checks.push('日历多页聚合、分页缺失拒绝展示、未知容量不冒充零');
    const apiCalls = await page.evaluate(async () => {
      const calls=[], mock=M3Mock.create(), sample=await mock.detail('schedules',9703);
      const adapter=M3API.create({mode:'api',getIdentity:async()=>({}),getOptions:async()=>({}),request:async(path,opts)=>{calls.push([opts.method,path]);return opts.query?{items:[sample],total:1,page:1,page_size:10}:sample;}});
      await adapter.list('schedules',{page:1,page_size:10});await adapter.detail('schedules',123);await adapter.save('schedules',null,{caregiver_id:1});await adapter.save('schedules',123,{max_orders:3});return calls;
    });
    assert.deepEqual(apiCalls,[['GET','/api/m3/schedules'],['GET','/api/m3/schedules/123'],['POST','/api/m3/schedules'],['PATCH','/api/m3/schedules/123']]);
    const missing = await browser.newPage(); missing.on('pageerror', e => errors.push(e.message));
    await missing.addInitScript(() => {
      sessionStorage.setItem('yhy_current_user', JSON.stringify({ name: '适配验证' }));
      window.M3_CONFIG = {
        mode: 'api', getIdentity: async () => ({ role_code: 'ORG_MANAGER', org_id: 9101, permissions: ['caregiver_schedule:write'] }),
        getOptions: () => M3Mock.create().options(),
        request: async (path,opts) => path.includes('/schedules') ? ({ page:opts.query.page,page_size:opts.query.page_size,items: [{ schedule_id: 123, caregiver_id: 9301, caregiver_name: '<img src=x>', start_time: '2026-12-04T08:00:00+08:00', end_time: '2026-12-04T10:00:00+08:00', max_orders: 3, schedule_status: '开放' }], total: 1 }) : M3Mock.create().list('caregivers',opts.query)
      };
    });
    await missing.goto(base + '/caregivers.html'); await missing.locator('#m3-count').filter({ hasText: '共 23 条' }).waitFor();
    await missing.getByRole('tab', { name: '排班管理' }).click(); await missing.locator('#m3-head').filter({ hasText: '班次编号' }).waitFor();
    await missing.locator('#m3-count').filter({ hasText: '共 1 条' }).waitFor();
    assert.equal(await missing.locator('#m3-body').getByRole('button', { name: '编辑' }).isDisabled(), true);
    assert.equal(await missing.locator('#m3-body img').count(), 0);
    assert.equal(await missing.locator('#m3-body tr td').nth(6).innerText(), '待后端提供');
    await missing.close();
    checks.push('API传输替身验证四种请求路径、关联元数据缺失时禁用编辑、未知容量与安全文本（非真实联调）');
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ checks, browserErrors: errors, screenshots: 5 }, null, 2));
  } finally { await browser.close(); server.close(); }
})().catch(error => { console.error(error); server.close(); process.exitCode = 1; });
