"""P0.5a 标准受控 Router 示例的契约测试。

只验证**替身资源**下这条链路的行为；不声称任何真实 SQL Server / 真实账号结果。
"""
import pytest
from fastapi.testclient import TestClient

from backend.examples.controlled_router_demo import (
    DEMO_PRINCIPALS,
    ORDER_FIELDS,
    create_demo_app,
    demo_scope_only,
)

ADMIN = {"Authorization": "Bearer demo-admin-token"}
CAREGIVER = {"Authorization": "Bearer demo-caregiver-token"}
ELDER = {"Authorization": "Bearer demo-elder-token"}


@pytest.fixture
def demo():
    app = create_demo_app()
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, app.state.demo


# ---------------------------------------------------------------- 200 正常路径
def test_admin_sees_all_orders_with_contract_envelope(demo):
    client, state = demo
    response = client.get("/api/demo/orders", headers=ADMIN)
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "SUCCESS"
    assert set(body["data"]) == {"items", "total", "page", "page_size"}
    assert body["data"]["total"] == 5
    assert len(body["data"]["items"]) == 5
    # DTO 白名单：不返回仓储内部字段（org_id / caregiver_id 等）。
    assert set(body["data"]["items"][0]) == set(ORDER_FIELDS)
    assert "org_id" not in body["data"]["items"][0]


def test_dto_carries_joined_display_fields(demo):
    client, _ = demo
    items = client.get("/api/demo/orders", headers=ADMIN).json()["data"]["items"]
    row = next(item for item in items if item["order_id"] == 501)
    assert row["elder_name"] == "张秀兰"
    assert row["service_name"] == "助餐服务"


def test_pagination_slices_items_but_total_counts_whole_scope(demo):
    client, _ = demo
    body = client.get("/api/demo/orders?page=2&page_size=2", headers=ADMIN).json()["data"]
    assert (body["page"], body["page_size"]) == (2, 2)
    assert len(body["items"]) == 2
    # total 必须等于范围内的全量条数，不能等于当前页条数（越权统计的典型错法）。
    assert body["total"] == 5


def test_status_filter_and_total_share_the_same_scope(demo):
    client, _ = demo
    body = client.get("/api/demo/orders?order_status=待服务", headers=ADMIN).json()["data"]
    assert body["total"] == 1 and body["items"][0]["order_id"] == 502
    empty = client.get("/api/demo/orders?order_status=已取消", headers=ADMIN).json()["data"]
    assert empty["total"] == 0 and empty["items"] == []


def test_detail_returns_whitelisted_dto(demo):
    client, _ = demo
    body = client.get("/api/demo/orders/501", headers=ADMIN).json()["data"]
    assert body["order_id"] == 501 and set(body) == set(ORDER_FIELDS)


# ---------------------------------------------------------------- DataScope
@pytest.mark.parametrize("headers,expected_total", [
    (ADMIN, 5), (CAREGIVER, 2), (ELDER, 2)])
def test_data_scope_changes_visible_rows(demo, headers, expected_total):
    client, _ = demo
    body = client.get("/api/demo/orders", headers=headers).json()["data"]
    assert body["total"] == expected_total


def test_scope_filter_is_applied_before_pagination(demo):
    client, _ = demo
    # 护工只有 2 条；第 2 页必须是空页，而不是"翻到别人的数据"。
    body = client.get("/api/demo/orders?page=2&page_size=2", headers=CAREGIVER).json()["data"]
    assert body["total"] == 2 and body["items"] == []


def test_caregiver_only_sees_own_orders(demo):
    client, state = demo
    items = client.get("/api/demo/orders", headers=CAREGIVER).json()["data"]["items"]
    assert {item["order_id"] for item in items} == {502, 503}


def test_out_of_scope_detail_is_403_not_404(demo):
    # 不区分"不存在"与"不在范围",避免越权探测。
    client, _ = demo
    response = client.get("/api/demo/orders/501", headers=CAREGIVER)
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


def test_forged_identity_in_query_string_is_rejected(demo):
    # PageParams 系模型 extra="forbid"：身份参数不属于查询契约，直接 422。
    client, _ = demo
    response = client.get("/api/demo/orders?user_id=999&role_code=SYS_ADMIN", headers=CAREGIVER)
    assert response.status_code == 422
    assert response.json()["details"] == {"error_count": 2}


def test_forged_identity_in_headers_is_ignored(demo):
    # 请求头伪装角色不得扩大范围：身份只来自服务端 SessionStore.resolve。
    client, state = demo
    response = client.get("/api/demo/orders", headers={
        **CAREGIVER, "X-Role-Code": "SYS_ADMIN", "X-User-Id": "999", "Cookie": "role=SYS_ADMIN"})
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 2
    assert {item["order_id"] for item in response.json()["data"]["items"]} == {502, 503}


# ---------------------------------------------------------------- 401
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic abc"},
                                    {"Authorization": "Bearer "},
                                    {"Authorization": "Bearer not-a-real-token"}])
def test_missing_or_invalid_token_is_401(demo, headers):
    client, _ = demo
    response = client.get("/api/demo/orders", headers=headers)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_401_happens_before_any_session_is_opened(demo):
    client, state = demo
    client.get("/api/demo/orders")
    assert state.database.events == []


# ---------------------------------------------------------------- 403
def test_caregiver_cannot_dispatch(demo):
    client, _ = demo
    response = client.post("/api/demo/orders/501/dispatch", json={"caregiver_id": 401},
                           headers=CAREGIVER)
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


def test_elder_cannot_dispatch(demo):
    client, _ = demo
    response = client.post("/api/demo/orders/501/dispatch", json={"caregiver_id": 401}, headers=ELDER)
    assert response.status_code == 403


def test_denied_write_does_not_change_state_and_rolls_back(demo):
    client, state = demo
    client.post("/api/demo/orders/501/dispatch", json={"caregiver_id": 401}, headers=CAREGIVER)
    assert state.repository.required(DEMO_PRINCIPALS["demo-admin-token"], 501)["order_status"] == "待派单"
    assert state.database.events == ["open", "rollback", "close"]


# ---------------------------------------------------------------- 422
@pytest.mark.parametrize("query", ["page=0", "page_size=0", "page_size=201", "page=abc",
                                   "page=true", "keyword=张", "org_id=21",
                                   "order_status=待审核"])
def test_invalid_query_is_422_without_opening_business_logic(demo, query):
    client, _ = demo
    response = client.get("/api/demo/orders?" + query, headers=ADMIN)
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    # 只回数量，不回显参数值（keyword=张 不得出现在响应里）。
    assert set(response.json()["details"]) == {"error_count"}


def test_unknown_body_field_is_422(demo):
    client, _ = demo
    response = client.post("/api/demo/orders/501/dispatch",
                           json={"caregiver_id": 401, "role_code": "SYS_ADMIN"}, headers=ADMIN)
    assert response.status_code == 422


def test_non_positive_caregiver_id_is_422(demo):
    client, _ = demo
    response = client.post("/api/demo/orders/501/dispatch", json={"caregiver_id": 0}, headers=ADMIN)
    assert response.status_code == 422


# ---------------------------------------------------------------- 事务与业务错误
def test_successful_read_commits_then_closes(demo):
    client, state = demo
    client.get("/api/demo/orders", headers=ADMIN)
    assert state.database.events == ["open", "commit", "close"]


def test_successful_write_commits_and_persists(demo):
    client, state = demo
    response = client.post("/api/demo/orders/501/dispatch", json={"caregiver_id": 401}, headers=ADMIN)
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 501, "dispatch_id": 900501}
    assert state.database.events == ["open", "commit", "close"]
    after = client.get("/api/demo/orders/501", headers=ADMIN).json()["data"]
    assert after["order_status"] == "待接单"


def test_business_conflict_rolls_back(demo):
    client, state = demo
    response = client.post("/api/demo/orders/503/dispatch", json={"caregiver_id": 401}, headers=ADMIN)
    assert response.status_code == 409
    assert state.database.events == ["open", "rollback", "close"]


# ---------------------------------------------------------------- 示例边界自证
def test_demo_never_claims_real_readiness(demo):
    client, _ = demo
    ready = client.get("/health/ready")
    assert ready.status_code == 503
    assert ready.json()["details"]["ready"] is False


def test_demo_does_not_expose_m2_module(demo):
    # 示例不占用任何模块契约路径。
    client, _ = demo
    assert client.get("/api/m2/orders", headers=ADMIN).status_code == 404
    assert client.get("/api/common/login", headers=ADMIN).status_code == 404


def test_login_is_not_faked_by_the_demo(demo):
    client, state = demo
    with pytest.raises(Exception):
        state.sessions.login("demo_comm_admin", "whatever")


def test_scope_helper_is_documented_as_non_authoritative():
    # 示例范围函数必须保留"非权威"声明，防止被误当成真实 DataScope。
    assert "不等价" in (demo_scope_only.__doc__ or "")
    assert "data_scope.py" in (demo_scope_only.__doc__ or "")
