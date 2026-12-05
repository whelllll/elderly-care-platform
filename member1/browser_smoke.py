"""独立Mock浏览器测试。只监听127.0.0.1临时端口，不连接SQL Server。"""
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
import json
import os
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent.parent
OUT=Path(os.environ.get('M1_EVIDENCE_DIR', ROOT/'member1/evidence/v2-ui-20261204'))
OUT.mkdir(parents=True,exist_ok=True)

class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass

server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(ROOT)))
Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_port}/frontend/'
errors=[];checks=[]
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
  context=browser.new_context(viewport={'width':1440,'height':1000})
  context.add_init_script("localStorage.setItem('yhy_demo_user',JSON.stringify({name:'合成演示管理员',role:'COMMUNITY_ADMIN',roleName:'社区管理员',org:'演示机构'}));")
  page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
  page.goto(base+'elders.html')
  page.locator('#elderCount').filter(has_text='共 36 条').wait_for()
  assert page.locator('#elderRows tr').count()==10
  page.screenshot(path=str(OUT/'01-M1档案列表-Mock.png'),full_page=True)
  page.locator('#archiveTabs [data-status=注销]').click();page.locator('#elderCount').filter(has_text='共 1 条').wait_for()
  assert page.locator('#archiveTabs [data-status=注销]').get_attribute('aria-pressed')=='true'
  page.locator('#archiveTabs [data-status=""]').click();page.locator('#elderCount').filter(has_text='共 36 条').wait_for();checks.append('M1状态快捷筛选与激活状态')
  page.locator('#nextElder').click();page.locator('#elderCount').filter(has_text='第 2 页').wait_for()
  page.locator('[name=keyword]').fill('不存在');page.locator('#elderFilter button[type=submit],#elderFilter button').first.click()
  page.get_by_text('暂无符合条件的档案',exact=True).wait_for();checks.append('M1筛选、分页、空结果')
  page.locator('#elderFilter button[type=reset]').click();page.locator('#elderCount').filter(has_text='共 36 条').wait_for()
  page.locator('#elderRows [data-detail]').first.click();page.locator('#detailBody').get_by_text('身份证',exact=True).wait_for()
  page.locator('[data-tab=assessments]').click();page.get_by_text('能力完好',exact=True).wait_for()
  page.locator('[data-tab=care-plans]').click();page.get_by_text('合成照护方案',exact=True).wait_for();checks.append('M1详情及评估/计划Tab')
  page.locator('[data-tab=basic]').click();page.locator('#detailBody').get_by_text('身份证',exact=True).wait_for()
  page.screenshot(path=str(OUT/'02-M1详情抽屉-Mock.png'))
  page.locator('#closeDetail').click()
  page.locator('#addElder').click()
  page.screenshot(path=str(OUT/'03-M1新增表单-Mock.png'))
  for key,value in {'elder_name':'浏览器合成老人','id_card_no':'11010119400101999X','birth_date':'1940-01-01','community_name':'阳光社区','address':'阳光社区-合成住宅99号'}.items():page.locator(f'#elderForm [name={key}]').fill(value)
  page.locator('#saveElder').click();page.locator('#elderCount').filter(has_text='共 37 条').wait_for()
  page.locator('#detailBody').get_by_text('浏览器合成老人',exact=True).wait_for();checks.append('M1新增与回读（内存）')
  page.locator('#closeDetail').click()
  page.locator('#elderFilter [name=keyword]').fill('浏览器合成老人');page.locator('#elderFilter button').first.click();page.locator('#elderRows [data-edit]').first.click()
  assert page.locator('#elderForm [name=id_card_no]').is_disabled()
  page.locator('#elderForm [name=elder_name]').fill('浏览器编辑老人');page.locator('#saveElder').click();page.locator('#detailBody').get_by_text('浏览器编辑老人',exact=True).wait_for();checks.append('M1编辑与身份证只读')
  page.locator('#closeDetail').click()
  page.locator('#elderFilter button[type=reset]').click();page.locator('#elderCount').filter(has_text='共 37 条').wait_for()
  page.locator('.toast').evaluate_all('(nodes)=>nodes.forEach(n=>n.remove())')
  page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(OUT/'04-M1窄屏-Mock.png'),full_page=True);page.set_viewport_size({'width':1440,'height':1000})
  page.goto(base+'orders.html');page.locator('#orderCount').filter(has_text='共 12 条').wait_for()
  assert page.locator('#ordersBody tr').count()==10
  page.screenshot(path=str(OUT/'05-M2订单列表-Mock.png'),full_page=True)
  page.locator('#orderTabs [data-status=待派单]').click();page.locator('#orderCount').filter(has_text='共 2 条').wait_for()
  page.locator('#orderTabs [data-status=""]').click();page.locator('#orderCount').filter(has_text='共 12 条').wait_for();checks.append('M2状态快捷筛选')
  page.locator('#orderNext').click();page.locator('#orderCount').filter(has_text='第 2 页').wait_for()
  page.locator('#ordersBody [data-order]').first.click();assert page.locator('#orderDetailBody').inner_text()
  page.locator('#orderDetail button').last.click();checks.append('M2分页与详情')
  page.get_by_role('button',name='新建订单').click()
  page.keyboard.press('Escape');assert not page.locator('#createModal').is_visible()
  page.get_by_role('button',name='新建订单').click();checks.append('M2创建弹窗键盘关闭与重新打开')
  page.locator('#newOrderAddress').fill('阳光社区-浏览器合成地址')
  page.locator('#saveOrder').click();page.locator('#orderCount').filter(has_text='共 13 条').wait_for();checks.append('M2创建及回读（内存）')
  page.locator('.toast').evaluate_all('(nodes)=>nodes.forEach(n=>n.remove())')
  page.screenshot(path=str(OUT/'06-M2订单创建后-Mock.png'),full_page=True)
  assert not errors,errors
  browser.close()
finally:
 server.shutdown();server.server_close()
(OUT/'browser-results.json').write_text(json.dumps({'kind':'真实浏览器Mock页面测试，不是数据库联调','checks':checks,'page_errors':errors,'database_connections':0},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'passed':len(checks),'page_errors':errors},ensure_ascii=False))
