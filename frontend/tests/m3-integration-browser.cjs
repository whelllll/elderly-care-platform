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
(async()=>{await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;const browser=await chromium.launch({channel:'msedge',headless:true});const errors=[],calls=[];try{const ctx=await browser.newContext();await ctx.addInitScript(()=>{sessionStorage.setItem('yhy_app_mode','real');sessionStorage.setItem('yhy_access_token','test-fixture-only');});await ctx.route('**/m3-mock.js',async r=>{await r.fulfill({contentType:'application/javascript',body:fs.readFileSync(path.join(root,'assets/js/m3-mock.js'),'utf8')+"\nM3Mock.create=()=>{throw Error('真实模式禁止Mock');};"});});
const caregiver={caregiver_id:1,caregiver_name:'替身护工',org_id:1,org_name:'替身机构',phone:'000',service_area:'替身社区',employment_status:'在岗'};
const cert={certificate_id:1,caregiver_id:1,certificate_no:'C',certificate_type:'T',service_id:1,qualification_level:'L',valid_from:'2026-01-01',valid_to:'2027-01-01',certificate_status:'有效'};
const schedule={schedule_id:1,caregiver_id:1,start_time:'2026-12-17T08:00:00+08:00',end_time:'2026-12-17T12:00:00+08:00',max_orders:2,schedule_status:'开放',assigned_order_count:1,accepted_orders:1,remaining_capacity:1,has_dispatches:true};
await ctx.route('**/api/**',async r=>{const u=new URL(r.request().url());calls.push(u.pathname);let data;const p=u.pathname;if(p.endsWith('/me'))data={user_id:1,username:'替身身份',role_code:'ORG_MANAGER',org_id:1,permissions:['caregiver:read','caregiver:write','caregiver_certificate:read','caregiver_certificate:write','caregiver_schedule:read','caregiver_schedule:write','work_record:read','work:review']};else if(p.includes('monthly'))data={year:2026,month:12,items:[]};else{const items=p.includes('service-items')?[{service_id:1,service_name:'替身项目'}]:p.includes('certificates')?[cert]:p.includes('schedules')?[schedule]:p.includes('work-records')?[]:[caregiver];data={items,total:items.length,page:Number(u.searchParams.get('page')||1),page_size:Number(u.searchParams.get('page_size')||20)};}await r.fulfill({contentType:'application/json',body:JSON.stringify({code:'SUCCESS',message:'替身',data})});});
const page=await ctx.newPage();page.on('pageerror',e=>errors.push(e.message));await page.goto(base+'/caregivers.html?mode=real');await page.getByText('共 1 条',{exact:false}).waitFor();assert.match(await page.locator('#m3-mode').innerText(),/真实 API/);await page.getByRole('tab',{name:'资质管理'}).click();await page.getByText('C',{exact:true}).waitFor();await page.getByRole('tab',{name:'排班管理'}).click();await page.locator('#m3-head').filter({hasText:'班次编号'}).waitFor();await page.getByText('共 1 条',{exact:false}).waitFor();assert.equal(await page.locator('#m3-body').getByRole('button',{name:'编辑',exact:true}).isDisabled(),true);await page.screenshot({path:path.join(shots,'M3-final-real-api-fixture.png'),fullPage:true});await ctx.close();
const visited=[];for(const name of ['dashboard','elders','orders','health','subsidy']){const context=await browser.newContext();await context.addInitScript(()=>{sessionStorage.setItem('yhy_current_user',JSON.stringify({username:'兼容性替身',role_code:'COMMUNITY_ADMIN',permissions:[]}));sessionStorage.setItem('yhy_app_mode','mock');});const p=await context.newPage();p.on('pageerror',e=>errors.push(name+': '+e.message));await p.goto(base+'/'+name+'.html');await p.locator('#topbar .user-chip').waitFor();assert.equal(await p.locator('main').count(),1);visited.push(name);await context.close();}assert.deepEqual(errors,[]);console.log(JSON.stringify({realMode:'公共认证/API替身通过，Mock factory禁止调用',calls,compatibility:visited,errors}));}finally{await browser.close();server.close();}})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
