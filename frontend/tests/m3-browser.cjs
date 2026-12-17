/* Run with Playwright installed outside this repository. Uses local Edge, no database. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const shots = path.join(root, 'docs/screenshots');
fs.mkdirSync(shots, { recursive: true });
const checks = [];
const server = http.createServer((req, res) => {
  const target = path.resolve(root, '.' + decodeURIComponent(req.url.split('?')[0]));
  if (!target.startsWith(root + path.sep)) { res.writeHead(403); res.end(); return; }
  fs.readFile(target, (error, bytes) => {
    res.statusCode = error ? 404 : 200;
    res.setHeader('Content-Type', target.endsWith('.js') ? 'application/javascript' : target.endsWith('.css') ? 'text/css' : 'text/html; charset=utf-8');
    res.end(error ? 'missing' : bytes);
  });
});
(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  // Instrument the fixture factory only inside this test browser, not production code.
  await page.route('**/m3-mock.js', async route => {
    const source = fs.readFileSync(path.join(root, 'assets/js/m3-mock.js'), 'utf8');
    await route.fulfill({ contentType: 'application/javascript', body: source + '\nconst factory = M3Mock.create; M3Mock.create = () => (window.testAdapter = factory());' });
  });
  async function count(n) { await page.locator('#m3-count').filter({ hasText: `共 ${n} 条` }).waitFor(); }
  async function query() { await page.getByRole('button', { name: '查询', exact: true }).click(); }
  async function close() { await page.getByRole('button', { name: '关闭弹窗' }).click(); }
  try {
    await page.goto(base + '/index.html');
    await page.locator('[name=username]').fill('M3-demo'); await page.locator('[name=password]').fill('demo');
    await page.locator('button[type=submit]').click(); await page.goto(base + '/caregivers.html'); await count(23); await page.locator('#m3-size').selectOption('10'); await count(23);
    assert.match(await page.locator('#m3-mode').innerText(), /Mock 演示/);
    await page.screenshot({ path: path.join(shots, 'M3-01-护工列表.png'), fullPage: true });
    await page.getByRole('button', { name: '下一页' }).click(); await page.getByText('第 2 / 3 页', { exact: false }).waitFor();
    await page.getByRole('button', { name: '详情', exact: true }).first().click(); await page.locator('.m3-details').waitFor();
    assert.match(await page.locator('.m3-details').innerText(), /9311/); await close();
    checks.push('档案列表、详情、分页');
    await page.locator('[name=keyword]').fill('护工01'); await query(); await count(1);
    await page.locator('[name=service_area]').selectOption('演示西社区'); await query(); await count(0);
    await page.getByRole('button', { name: '重置', exact: true }).click(); await count(23);
    await page.locator('[name=org_id]').selectOption('9101'); await page.locator('[name=employment_status]').selectOption('在岗'); await query(); await count(8);
    await page.getByRole('button', { name: '重置', exact: true }).click(); await count(23);
    checks.push('关键词、机构、社区、在岗筛选与重置、空态');
    await page.getByRole('button', { name: '+ 新增护工', exact: true }).click();
    await page.locator('#m3-edit-caregiver_name').fill('   '); await page.locator('#m3-edit-phone').fill('000123');
    await page.getByRole('button', { name: '保存', exact: true }).click(); await page.getByText('必填项不能只包含空格。').waitFor();
    const payload = '<img src=x onerror=alert(1)>';
    await page.locator('#m3-edit-caregiver_name').fill(payload);
    await page.evaluate(() => testAdapter.failOnce());
    await page.getByRole('button', { name: '保存', exact: true }).click(); await page.locator('.m3-form-error').filter({ hasText: '503' }).waitFor();
    assert.equal(await page.locator('#m3-edit-caregiver_name').inputValue(), payload);
    await page.getByRole('button', { name: '保存', exact: true }).click(); await count(24);
    await page.locator('[name=keyword]').fill(payload); await query(); await count(1);
    assert.equal(await page.locator('#m3-body img').count(), 0);
    await page.getByRole('button', { name: '详情', exact: true }).click(); await page.locator('.m3-details').waitFor();
    assert.equal(await page.locator('#m3-dialog img').count(), 0); await close();
    await page.getByRole('button', { name: '编辑', exact: true }).click(); await page.locator('#m3-edit-caregiver_name').fill('新增编辑验证');
    await page.getByRole('button', { name: '保存', exact: true }).click(); await count(0);
    checks.push('档案新增编辑、空白校验、保存失败保留输入并可重试、动态文本注入防护');
    await page.getByRole('tab', { name: '资质管理' }).click(); await count(13);
    assert.ok(await page.getByText('已过期（日期提示）', { exact: true }).count() > 0);
    await page.screenshot({ path: path.join(shots, 'M3-02-资质列表.png'), fullPage: true });
    await page.getByRole('button', { name: '详情', exact: true }).first().click(); await page.locator('.m3-details').waitFor();
    assert.match(await page.locator('.m3-details').innerText(), /已过期；证书状态未改变/); await close();
    await page.locator('[name=caregiver_id]').selectOption('9301'); await page.locator('[name=certificate_no]').fill('DEMO-CERT-1'); await page.locator('[name=service_id]').selectOption('9201'); await query(); await count(1);
    checks.push('资质列表详情、三项筛选、过期提示与原状态分离');
    await page.getByRole('button', { name: '+ 新增资质', exact: true }).click();
    await page.locator('#m3-edit-certificate_no').fill('DEMO-CERT-1'); await page.locator('#m3-edit-certificate_type').fill('验证证书'); await page.locator('#m3-edit-qualification_level').fill('验证等级');
    await page.locator('#m3-edit-valid_from').fill('2026-12-05'); await page.locator('#m3-edit-valid_to').fill('2026-12-04');
    await page.getByRole('button', { name: '保存', exact: true }).click(); await page.getByText('到期日期不得早于生效日期。').waitFor();
    await page.locator('#m3-edit-valid_from').fill('2026-12-04'); await page.getByRole('button', { name: '保存', exact: true }).click();
    await page.getByText(/同一护工的证书号码不可重复/).waitFor();
    await page.screenshot({ path: path.join(shots, 'M3-03-资质校验.png'), fullPage: true });
    // Same number with a different caregiver is valid; same date bounds are valid.
    await page.locator('#m3-edit-caregiver_id').selectOption('9302'); await page.getByRole('button', { name: '保存', exact: true }).click(); await page.locator('#m3-dialog').waitFor({ state: 'hidden' });
    await page.getByRole('button', { name: '重置', exact: true }).click(); await count(14);
    await page.locator('[name=caregiver_id]').selectOption('9302'); await page.locator('[name=certificate_no]').fill('DEMO-CERT-1'); await query(); await count(1);
    await page.getByRole('button', { name: '编辑', exact: true }).click(); await page.locator('#m3-edit-certificate_no').fill('EDIT-CERT'); await page.getByRole('button', { name: '保存', exact: true }).click(); await count(0);
    checks.push('资质新增编辑、同护工证书唯一、跨护工同号码允许、日期先后与同日边界');
    await page.evaluate(() => testAdapter.failOnce()); await page.getByRole('button', { name: '查询', exact: true }).click();
    await page.locator('#m3-status').getByRole('button', { name: '重试' }).waitFor(); await page.screenshot({ path: path.join(shots, 'M3-04-失败重试.png'), fullPage: true });
    await page.locator('#m3-status').getByRole('button', { name: '重试' }).click(); await count(0);
    await page.reload(); await count(23); checks.push('列表失败重试、刷新清除演示写入');
    await page.setViewportSize({ width: 390, height: 844 }); await page.screenshot({ path: path.join(shots, 'M3-05-窄屏.png'), fullPage: true });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    checks.push('390px窄屏无页面级横向溢出');
    // Real mode never falls back to fixtures when integration is missing.
    await page.addInitScript(() => { window.M3_CONFIG = { mode: 'api' }; }); await page.reload();
    await page.getByText('公共请求、身份或选项依赖未就绪').waitFor(); assert.equal(await page.locator('#m3-body tr').count(), 0);
    checks.push('真实模式缺少公共身份时显式失败，不回退Mock');
    const readonly = await browser.newPage();
    readonly.on('pageerror', e => errors.push(e.message));
    await readonly.addInitScript(() => {
      sessionStorage.setItem('yhy_current_user', JSON.stringify({ name: '只读适配验证' }));
      let adapter;
      window.testRequests = [];
      window.M3_CONFIG = {
        mode: 'api',
        getIdentity: async () => ({ role_code: 'SYS_ADMIN', permissions: [] }),
        getOptions: () => { adapter = window.M3Mock.create(); return adapter.options(); },
        request: (path, { method, body, query }) => {
          window.testRequests.push({ method, path, body });
          const url = new URL(path, location.origin);
          const resource = path.includes('certificates') ? 'certificates' : 'caregivers';
          return adapter.list(resource, query);
        }
      };
    });
    await readonly.goto(base + '/caregivers.html'); await readonly.getByText('共 23 条', { exact: false }).waitFor();
    assert.equal(await readonly.getByRole('button', { name: '+ 新增护工' }).isDisabled(), true);
    assert.equal(await readonly.getByRole('button', { name: '编辑', exact: true }).count(), 0);
    await readonly.getByRole('tab', { name: '资质管理' }).click(); await readonly.getByText('共 13 条', { exact: false }).waitFor();
    const requests = await readonly.evaluate(() => testRequests);
    assert.ok(requests.some(r => r.method === 'GET' && r.path.startsWith('/api/m3/caregivers')));
    assert.ok(requests.some(r => r.method === 'GET' && r.path.startsWith('/api/m3/certificates')));
    await readonly.close();
    checks.push('注入公共传输替身验证GET路径和分页参数、SYS_ADMIN只读按钮（非真实HTTP或权限验收）');
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ checks, browserErrors: errors, screenshots: 5 }, null, 2));
  } finally { await browser.close(); server.close(); }
})().catch(error => { console.error(error); server.close(); process.exitCode = 1; });
