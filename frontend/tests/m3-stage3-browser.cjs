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
(async()=>{
await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;const browser=await chromium.launch({channel:'msedge',headless:true});const page=await browser.newPage({viewport:{width:1440,height:1100}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
try{await page.addInitScript(()=>sessionStorage.setItem('yhy_current_user',JSON.stringify({name:'演示'})));await page.goto(base+'/caregivers.html');await page.getByText('共 23 条',{exact:false}).waitFor();await page.getByText('未认可',{exact:true}).first().waitFor();
await page.getByLabel('派单编号',{exact:true}).fill('203');await page.getByRole('button',{name:'签到',exact:true}).click();await page.getByText(/当前后端不接受null/).waitFor();await page.getByLabel('位置',{exact:true}).fill('39,116');await page.getByLabel('派单编号',{exact:true}).fill('203');await page.getByRole('button',{name:'签到',exact:true}).click();await page.getByText('演示服务端签到',{exact:true}).waitFor();await page.getByLabel('派单编号',{exact:true}).fill('202');await page.getByRole('button',{name:'签退',exact:true}).click();await page.getByText('演示服务端签退',{exact:true}).waitFor();await page.getByRole('button',{name:'审核',exact:true}).first().click();await page.getByLabel('认可分钟').fill('2147483648');await page.getByRole('button',{name:'提交审核'}).click();await page.getByText(/通过须填写非负整数认可分钟/).waitFor();await page.getByLabel('认可分钟').fill('40');await page.getByLabel('审核说明').fill('演示人工核实');await page.getByRole('button',{name:'提交审核'}).click();await page.getByRole('button',{name:'月度统计',exact:true}).click();await page.getByText(/有效分钟 40/).waitFor();await page.locator('#m3-work').screenshot({path:path.join(shots,'M3-S3-工时.png')});
const states=await page.evaluate(async()=>{const fetchSaved=window.fetch;const statuses=[];for(const status of [403,404,422,500,503]){window.fetch=async()=>new Response(JSON.stringify({code:'TEST_ERROR',message:'测试错误',details:{field:'x'}}),{status,headers:{'content-type':'application/json'}});try{await Api.get('/api/m3/work-records');}catch(e){statuses.push(e.status);}}window.fetch=fetchSaved;let isolated=false;try{M3API.create({request:()=>{}});}catch{isolated=true;}return {statuses,isolated};});assert.deepEqual(states,{statuses:[403,404,422,500,503],isolated:true});
const result=await page.evaluate(async()=>{const mock=M3Mock.create();const sample=await mock.detail('caregivers',9301);let calls=0;const original=window.fetch;window.fetch=async(url,opts)=>{calls++;return new Response(JSON.stringify({code:'SUCCESS',message:'成功',data:{items:[sample],total:1,page:1,page_size:20}}),{status:200,headers:{'content-type':'application/json'}});};const adapter=M3API.create({mode:'api',getOptions:async()=>({})});const data=await adapter.list('caregivers',{org_id:'',page:1,page_size:20});let bad=false;try{await adapter.save('caregivers',null,{hack:1});}catch{bad=true;}let failed=false;window.fetch=async()=>new Response(JSON.stringify({code:'CONFLICT',message:'失败',details:{field:'x'}}),{status:409,headers:{'content-type':'application/json'}});try{await adapter.save('caregivers',null,{caregiver_name:'测试'});}catch(e){failed=e.status===409;}let expired=0;window.addEventListener('m3-session-expired',()=>expired++);const deny=M3API.create({mode:'api',getOptions:async()=>({}),request:async()=>{throw {status:401,message:'失效'};}});try{await deny.list('caregivers',{});}catch{};window.fetch=original;return {length:data.items.length,calls,bad,failed,expired};});assert.deepEqual(result,{length:1,calls:1,bad:true,failed:true,expired:1});await page.getByText('登录已失效，写入已禁用。',{exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'+ 新增护工'}).isDisabled(),true);assert.deepEqual(errors,[]);console.log(JSON.stringify({groups:['公共api SUCCESS单次解包','字段白名单','409写入拒绝','401清理禁用','签到','签退','审核','月统计'],errors}));
}finally{await browser.close();server.close();}})().catch(e=>{console.error(e);server.close();process.exitCode=1;});
