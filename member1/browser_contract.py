"""API模式浏览器适配测试，使用请求函数替身；不是已部署HTTP/SQL Server联调。"""
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
import json
import os
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent.parent
OUT=Path(os.environ.get('M1_EVIDENCE_DIR', ROOT/'member1/evidence/phase1-20261204'))
OUT.mkdir(parents=True,exist_ok=True)
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(ROOT)))
Thread(target=server.serve_forever,daemon=True).start()
errors=[]
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
  context=browser.new_context(viewport={'width':1440,'height':1000})
  context.add_init_script(r"""
  localStorage.setItem('yhy_demo_user',JSON.stringify({name:'接口适配测试',role:'COMMUNITY_ADMIN'}));
  window.M2_MODE='api'; window.calls=[]; window.failRequest=false;
  const baseOrder={order_id:1024,elder_id:2001,service_id:9001,elder_name:'合成接口老人',service_name:'上门做饭',appointment_time:'2030-01-05T09:00:00',order_status:'待派单',total_amount:'68.00',service_address:'阳光社区-合成地址',remark:'只属于订单的备注'};
  const rows=[baseOrder];
  window.M2_REQUEST=async(path, options={})=>{
    calls.push({path,method:options.method||'GET',body:options.body});
    if(failRequest) throw Error('测试替身：请求失败');
    const url=new URL(path,location.origin);
    if(url.pathname==='/api/m1/elders')return {items:[{elder_id:2001,elder_name:'合成接口老人'}],total:1,page:1,page_size:200};
    if(url.pathname==='/api/m2/service-items')return {items:[{service_id:9001,service_name:'上门做饭'}],total:1,page:1,page_size:200};
    if(url.pathname==='/api/m2/orders'&&options.method==='POST'){
      const payload=options.body;rows.push({...baseOrder,...payload,order_id:1025});return {order_id:1025};
    }
    if(url.pathname==='/api/m2/orders'){
      const status=url.searchParams.get('order_status');const items=rows.filter(x=>!status||x.order_status===status);
      return {items,total:items.length,page:1,page_size:10};
    }
    if(/^\/api\/m2\/orders\/\d+$/.test(url.pathname))return rows.find(x=>x.order_id===Number(url.pathname.split('/').pop()));
    throw Error('出现未约定的测试路径：'+path);
  };
  """)
  page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
  page.goto(f'http://127.0.0.1:{server.server_port}/frontend/orders.html')
  page.locator('#orderCount').filter(has_text='共 1 条').wait_for()
  assert page.locator('#orderFilter [name=keyword]').is_disabled()
  assert page.locator('#orderFilter [name=org]').is_disabled()
  assert page.locator('#ordersBody').get_by_text('暂未提供',exact=True).count()==2
  assert '待分配' not in page.locator('#ordersBody').inner_text()
  page.locator('#orderTabs [data-status=服务中]').click();page.locator('#orderCount').filter(has_text='共 0 条').wait_for()
  page.locator('#orderTabs [data-status=""]').click();page.locator('#orderCount').filter(has_text='共 1 条').wait_for()
  page.locator('[data-order="1024"]').click()
  page.get_by_text('只属于订单的备注',exact=True).wait_for()
  assert '工时审核状态' in page.locator('#orderDetailBody').inner_text()
  page.locator('#orderDetail button').last.click()
  page.get_by_role('button',name='新建订单').click()
  page.locator('#saveOrder').click();page.locator('#orderCount').filter(has_text='共 2 条').wait_for()
  calls=page.evaluate('window.calls')
  from urllib.parse import urlparse,parse_qs
  for call in calls:
   if call['path'].startswith('/api/m2/orders?'):
    assert set(parse_qs(urlparse(call['path']).query)) <= {'page','page_size','order_status'}
  posts=[c for c in calls if c['method']=='POST']
  assert len(posts)==1
  assert set(posts[0]['body'])=={'elder_id','service_id','appointment_time','service_address','order_channel'}
  page.locator('.toast').evaluate_all('(nodes)=>nodes.forEach(n=>n.remove())')
  page.screenshot(path=str(OUT/'M2-API模式-请求替身.png'),full_page=True)
  page.evaluate('window.failRequest=true')
  page.locator('#orderFilter button[type=submit]').click()
  page.get_by_text('加载失败，请重试',exact=True).wait_for()
  assert page.locator('#ordersBody tr').count()==1
  assert not errors,errors
  browser.close()
finally:
 server.shutdown();server.server_close()
report={'性质':'浏览器API模式/请求封装替身测试，不是真实HTTP后端或SQL Server验收','结果':'PASS','检查':['前缀与筛选参数白名单','不支持控件禁用','P1缺失不推断未派单','订单备注独立展示','创建返回ID后列表回读','失败不退回Mock'],'实际调用':calls,'页面异常':errors,'数据库连接':0}
(OUT/'api-mode-browser.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'result':'PASS','checks':len(report['检查']),'page_errors':errors},ensure_ascii=False))
