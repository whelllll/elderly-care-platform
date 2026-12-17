"""使用整合分支真实页面及公共 Api，拦截 HTTP 请求并提供合成响应。"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "evidence"
USER = {"real_name":"界面验收替身", "role_code":"COMMUNITY_ADMIN", "permissions":[
    "elder_profile:read", "elder_profile:write", "ability_assessment:read",
    "ability_assessment:write", "service_order:read", "order:create"]}
ELDER = dict(elder_id=1, elder_name="界面合成老人", id_card_no="110***********001X",
             birth_date="1940-01-01", community_name="阳光社区", archive_status="正常")
ORDER = dict(order_id=91, elder_id=1, service_id=21, elder_name=ELDER["elder_name"], service_name="上门助餐",
             appointment_time="2030-12-18T09:00:00", order_status="待派单", total_amount="40.00")


def main():
    OUT.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=ROOT/"frontend"))
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    calls, errors, assessments, orders = [], [], [], []

    def handle(route):
        req = route.request
        path, method = urlsplit(req.url).path, req.method
        calls.append((method, path))
        if path != "/api/common/login":
            assert req.headers.get("authorization") == "Bearer browser-fixture-token"
        if path == "/api/common/login":
            data = {"token":"browser-fixture-token", "user":USER}
        elif path == "/api/common/me":
            data = USER
        elif path == "/api/m1/elders/1" and method == "DELETE":
            route.fulfill(status=409, json={"code":"CONFLICT","message":"关联冲突","details":{}})
            return
        elif path == "/api/m1/elders/1":
            data = ELDER
        elif path == "/api/m1/elders":
            data = {"items":[ELDER], "total":1, "page":1, "page_size":10}
        elif re.fullmatch("/api/m1/elders/1/assessments(/42)?", path):
            if method in {"POST", "PUT"}:
                data = {"assessment_id":42, **req.post_data_json}
                assessments[:] = [data]
            elif method == "DELETE":
                assessments.clear()
                data = {"assessment_id":42}
            else:
                data = {"items":assessments, "total":len(assessments), "page":1, "page_size":20}
        elif path == "/api/m2/service-items":
            data = {"items":[{"service_id":21,"service_name":"上门助餐"}],"total":1,"page":1,"page_size":200}
        elif path == "/api/m2/orders":
            if method == "POST":
                payload = req.post_data_json
                assert payload["elder_id"] == 1 and payload["service_id"] == 21
                assert payload["service_address"] == "阳光社区-合成住宅"
                orders.append(ORDER)
                data = ORDER
            else:
                data = {"items":orders, "total":len(orders), "page":1, "page_size":10}
        else:
            route.fulfill(status=404, json={"code":"NOT_FOUND","message":"替身未提供该接口","details":{}})
            return
        route.fulfill(status=201 if method == "POST" and path != "/api/common/login" else 200,
                      json={"code":"SUCCESS","message":"成功","data":data})

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width":1440,"height":1000})
            page.set_default_timeout(8000)
            page.route("**/api/**", handle)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(base+"/index.html?mode=real&api="+base)
            page.locator("#username").fill("browser-fixture")
            page.locator("#password").fill("fixture-only")
            page.locator("button[type=submit]").click()
            page.wait_for_url("**/dashboard.html")
            page.goto(base+"/elders.html")
            expect(page.locator("#elderCount")).to_have_text("共 1 条 · 第 1 页")
            page.locator("[data-detail='1']").click()
            page.locator("[data-delete-elder]").click()
            expect(page.get_by_text("档案已有业务关联，无法删除", exact=True)).to_be_visible()
            page.locator("[data-tab=assessments]").click()
            page.locator("[data-add-assessment]").click()
            form = page.locator("#assessmentForm")
            for name, value in {"score":"88.25","assessor_name":"合成评估员","assessment_date":"2026-12-17","valid_until":"2027-12-17"}.items():
                form.locator(f"[name={name}]").fill(value)
            page.locator("#saveAssessment").click()
            expect(page.get_by_text("88.25", exact=True)).to_be_visible()
            page.locator("[data-edit-assessment='42']").click()
            form.locator("[name=score]").fill("89")
            page.locator("#saveAssessment").click()
            expect(page.get_by_text("89", exact=True)).to_be_visible()
            page.screenshot(path=str(OUT/"M1评估界面_响应替身.png"))
            page.locator("[data-delete-assessment='42']").click()
            expect(page.get_by_text("暂无记录", exact=True)).to_be_visible()
            page.goto(base+"/orders.html")
            page.locator("#addOrder").click()
            expect(page.locator("#newOrderService")).to_have_value("21")
            page.locator("#newOrderDate").fill("2030-12-18")
            page.locator("#newOrderAddress").fill("阳光社区-合成住宅")
            page.locator("#saveOrder").click()
            expect(page.locator("#orderCount")).to_contain_text("共 1 条")
            page.screenshot(path=str(OUT/"M2下单回读_响应替身.png"))
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    result = {"status":"PASS","scope":"整合页面、公共 Api、合成 HTTP 响应","calls":calls,"page_errors":errors}
    (OUT/"浏览器结果.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))


if __name__ == "__main__":
    main()
