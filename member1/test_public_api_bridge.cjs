// 使用成员4真实 api.js 源码 + fetch 替身；不访问 HTTP 服务或数据库。
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {execFileSync} = require('node:child_process');
const vm = require('node:vm');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const publicSource = readFileSync(path.join(root,'frontend/assets/js/api.js'),'utf8');
const bridge = readFileSync(path.join(root,'frontend/assets/js/m1-m2-api-bridge.js'),'utf8');
function setup({m1='api',m2='api',loadPublic=true,config}={}) {
  const calls=[], redirects=[], store=new Map();
  const context=vm.createContext({URL,URLSearchParams,console});
  Object.assign(context, {window:context,M1_MODE:m1,M2_MODE:m2,__APP_CONFIG__:config,__API_BASE__:'http://127.0.0.1:8000',
    sessionStorage:{getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)},
    location:{origin:'http://127.0.0.1:8080',pathname:'/elders.html',search:'',replace:x=>redirects.push(x)},
    fetch:async(url,options)=>{
      calls.push({url,options});
      const status=context.status||200;
      return {status,ok:status<400,headers:{get:k=>k==='content-type'?'application/json':null},
        json:async()=>status<400?{code:'SUCCESS',message:'成功',data:{elder_id:987}}:
          {code:status===401?'AUTHENTICATION_REQUIRED':'VALIDATION_ERROR',message:'受控错误',details:{error_count:1}}};
    }});
  if(loadPublic)vm.runInContext(publicSource,context);
  vm.runInContext(bridge,context);
  vm.runInContext(readFileSync(path.join(root,'frontend/assets/js/m1-data.js'),'utf8'),context);
  return {context,calls,redirects};
}
test('M1 公共 Api 只编码一次 JSON，使用 Bearer 并解包 data',async()=>{
  const {context:c,calls}=setup();c.Api.setToken('offline-token');
  const result=await c.M1Data.remote(c.M1_REQUEST).save(987,{elder_name:'合成老人'});
  assert.equal(result.elder_id,987);
  assert.equal(calls[0].url,'http://127.0.0.1:8000/api/m1/elders/987');
  assert.equal(calls[0].options.method,'PUT');
  assert.equal(calls[0].options.headers.Authorization,'Bearer offline-token');
  assert.equal(JSON.parse(calls[0].options.body).elder_name,'合成老人');
  assert.equal(typeof JSON.parse(calls[0].options.body),'object');
});
test('M2 复用同一个公共 Api，不再二次解包或编码',async()=>{
  const {context:c,calls}=setup();
  await c.M2_REQUEST('/api/m2/orders',{method:'POST',body:{elder_id:987}});
  assert.deepEqual(JSON.parse(calls[0].options.body),{elder_id:987});
});
test('Mock 不因存在 Api 自动切换真实模式',()=>{
  const {context:c,calls}=setup({m1:'mock',m2:'mock'});
  assert.equal(c.M1_REQUEST,undefined);assert.equal(c.M2_REQUEST,undefined);assert.equal(calls.length,0);
});
test('公共 real 配置自动启用 M1/M2 API 适配',()=>{
  const {context:c}=setup({m1:null,m2:null,config:{mode:'real'}});
  assert.equal(c.M1_MODE,'api'); assert.equal(c.M2_MODE,'api');
  assert.equal(typeof c.M1_REQUEST,'function'); assert.equal(typeof c.M2_REQUEST,'function');
});
test('显式模块 mock 设置优先于公共 real 配置',()=>{
  const {context:c}=setup({m1:'mock',m2:'mock'});
  c.__APP_CONFIG__={mode:'real'};
  vm.runInContext(bridge,c);
  assert.equal(c.M1_MODE,'mock'); assert.equal(c.M1_REQUEST,undefined);
  assert.equal(c.M2_MODE,'mock'); assert.equal(c.M2_REQUEST,undefined);
});
test('缺失公共客户端会报错，不返回 Mock',()=>{
  const {context:c}=setup({loadPublic:false});
  assert.throws(()=>c.M1_REQUEST('/api/m1/elders'),/api.js/);
  assert.throws(()=>c.M2_REQUEST('/api/m2/orders'),/api.js/);
});
test('保留显式请求替身，避免测试误访问公共网络',()=>{
  const {context:c}=setup({m1:'mock',m2:'mock'});
  const custom=()=>42;c.M1_MODE='api';c.M1_REQUEST=custom;
  vm.runInContext(bridge,c);assert.equal(c.M1_REQUEST,custom);
});
test('422 沿用公共错误对象，拒绝伪成功',async()=>{
  const {context:c}=setup();c.status=422;
  await assert.rejects(c.M1_REQUEST('/api/m1/elders'),e=>e.status===422&&e.code==='VALIDATION_ERROR'&&e.details.error_count===1);
});
test('401 清理真实凭据并沿用公共跳转',async()=>{
  const {context:c,redirects}=setup();c.Api.setToken('offline-token');c.status=401;
  await assert.rejects(c.M2_REQUEST('/api/m2/orders'),e=>e.status===401);
  assert.equal(c.Api.getToken(),'');assert.match(redirects[0],/^index.html\?next=/);
});
test('M1 写按钮采用平铺 permissions，演示角色不能授予真实权限',()=>{
  const {context:c}=setup();c.Api.setCurrentUser({role:'COMMUNITY_ADMIN',permissions:[]});
  assert.equal(c.Api.can('elder_profile:write'),false);
  c.Api.setCurrentUser({role_code:'COMMUNITY_ADMIN',permissions:['elder_profile:write']});
  assert.equal(c.Api.can('elder_profile:write'),true);
  const source=readFileSync(path.join(root,'frontend/assets/js/m1-elders.js'),'utf8');
  assert.match(source,/window\.Api\?\.can\('elder_profile:write'\)/);
});
