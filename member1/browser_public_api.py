"""真实公共 api.js + 浏览器 fetch 路由替身，非真实后端/认证/数据库联调。

旧公共壳登录态仍是演示登录，因此仅用合成壳身份保持页面可见；不冒充真实登录。
"""
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
import json
import re
import subprocess
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "member1/evidence/public-integration-20261205"
OUT.mkdir(parents=True, exist_ok=True)
PUBLIC_COMMIT = "d55010dcd6c29dbb5a85f465675f89f93410244d"
source = subprocess.check_output(["git", "show", PUBLIC_COMMIT+":frontend/assets/js/api.js"], cwd=ROOT).decode("utf-8")

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ROOT)))
Thread(target=server.serve_forever, daemon=True).start()
errors, calls, checks = [], [], []
elder = dict(elder_id=987, elder_name="公共请求合成老人", id_card_no="110***********001X",
             birth_date="1940-01-01", community_name="阳光社区", archive_status="正常",
             guardian_name=None, guardian_phone=None, is_living_alone=True, is_disabled=False,
             is_low_income=False)
order = dict(order_id=1024, elder_id=987, service_id=9001, elder_name=elder["elder_name"],
             service_name="上门做饭", appointment_time="2030-01-05T09:00:00",
             order_status="待派单", total_amount="68.00", service_address="阳光社区-合成地址",
             remark="订单合成备注")
failure = False

def handle(route):
    req = route.request
    calls.append(dict(url=req.url, method=req.method, authorization=req.headers.get("authorization"),
                      body=req.post_data_json if req.post_data else None))
    if failure:
        route.fulfill(status=422, json=dict(code="VALIDATION_ERROR", message="公共接口参数错误（替身）", details={"error_count":1}))
    elif req.method in {"POST", "PUT"}:
        assert isinstance(req.post_data_json, dict), "请求被重复编码"
        route.fulfill(status=201 if req.method=="POST" else 200,
                      json=dict(code="SUCCESS", message="成功", data={**elder,**req.post_data_json}))
    elif "/api/m2/orders/" in req.url:
        route.fulfill(json=dict(code="SUCCESS", message="成功", data=order))
    elif re.search(r"/api/m1/elders/\d+$", req.url):
        route.fulfill(json=dict(code="SUCCESS", message="成功", data={**elder,"address":"阳光社区-合成住宅"}))
    else:
        row = order if "/api/m2/orders" in req.url else elder
        route.fulfill(json=dict(code="SUCCESS", message="成功", data=dict(items=[row], total=1, page=1, page_size=10)))

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", headless=True)
        context = browser.new_context(viewport={"width":1440,"height":1000})
        context.add_init_script("""
            localStorage.setItem('yhy_demo_user',JSON.stringify({name:'合成壳身份',role:'COMMUNITY_ADMIN'}));
            window.M1_MODE='api';window.M2_MODE='api';
        """+source+"""
            Api.setToken('offline-browser-token');
            Api.setCurrentUser({real_name:'合成真实接口身份替身',role_code:'COMMUNITY_ADMIN',permissions:['elder_profile:read','elder_profile:write']});
        """)
        context.route("**/api/**", handle)
        page = context.new_page()
        page.on("pageerror", lambda e:errors.append(str(e)))
        base = f"http://127.0.0.1:{server.server_port}/frontend/"
        page.goto(base+"elders.html")
        page.locator("#elderCount").filter(has_text="共 1 条").wait_for()
        assert page.locator("#elderRows").get_by_text(elder["elder_name"],exact=True).is_visible()
        assert page.locator("#addElder").is_visible()
        checks.append("M1 列表复用公共 Api，权限字符串控制按钮")
        page.locator("#addElder").click()
        for key,value in dict(elder_name="合成新增老人",id_card_no="11010119400101999X",birth_date="1940-01-01",community_name="阳光社区",address="阳光社区-合成住宅").items():
            page.locator(f"#elderForm [name={key}]").fill(value)
        page.locator("#saveElder").click()
        page.locator("#detailBody").get_by_text(elder["elder_name"],exact=True).wait_for()
        post = next(x for x in calls if x["method"]=="POST")
        assert post["body"]["elder_name"]=="合成新增老人"
        checks.append("M1 新增 JSON 对象只编码一次，成功后回读")
        page.locator("#closeDetail").click()
        page.screenshot(path=str(OUT/"M1-公共Api-fetch替身.png"),full_page=True)
        page.goto(base+"orders.html")
        page.locator("#orderCount").filter(has_text="共 1 条").wait_for()
        assert page.locator("#orderFilter [name=keyword]").is_disabled()
        assert page.locator("#orderFilter [name=org]").is_disabled()
        page.locator('[data-order="1024"]').click()
        page.get_by_text("订单合成备注",exact=True).wait_for()
        checks.append("M2 列表与详情经公共 Api 解包，保留第一阶段筛选限制")
        page.locator("#orderDetail button").last.click()
        page.screenshot(path=str(OUT/"M2-公共Api-fetch替身.png"),full_page=True)
        failure = True
        page.locator("#orderFilter button[type=submit]").click()
        page.get_by_text("加载失败，请重试",exact=True).wait_for()
        page.get_by_text("公共接口参数错误（替身）",exact=True).wait_for()
        checks.append("公共 422 展示错误且不退回 Mock")
        assert calls and all(x["authorization"]=="Bearer offline-browser-token" for x in calls)
        checks.append("所有模块请求均复用公共 Bearer 注入")
        assert not errors, errors
        browser.close()
finally:
    server.shutdown()
    server.server_close()

report = dict(result="PASS", checks=checks, page_errors=errors, calls=calls,
              public_api_commit=PUBLIC_COMMIT, database_connections=0,
              evidence_type="实际公共 Api + 浏览器 fetch 替身；非真实认证、HTTP 后端或 SQL Server 验收")
(OUT/"public-api-browser.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps(dict(result="PASS",checks=len(checks),page_errors=errors),ensure_ascii=False))
