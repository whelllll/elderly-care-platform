"""M2 订单列表/详情的 HTTP 契约（替身仓储，不连数据库）。

真实的部分：路由、注册层认证、``require()``、统一响应、错误码、参数校验。
替身：仓储（``get_order_repository``）—— 因此这里**不能**证明真实 SQL 结果，
SQL 结构由 ``test_m2_sql_builder`` 覆盖，真实执行需要测试库。
"""
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import get_runtime
from backend.module_index import available_providers
from backend.modules.m2.repository import get_order_repository
from backend.runtime import Runtime
from persistence_python.errors import AccessDenied, AuthenticationError
from persistence_python.permissions.types import Principal
from persistence_python.security import SessionStore

ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
ELDER_UNBOUND = Principal(103, "elder_nobind", "ELDER")   # 身份绑定不完整 → require 403

ACCOUNTS = {
    "comm_admin": {"principal": ADMIN},
    "elder_nobind": {"principal": ELDER_UNBOUND},
}


class StubSession:
    closed = False


class StubDatabase:
    def __init__(self):
        self.closed = False
        self.sessions = 0

    @contextmanager
    def session(self):
        self.sessions += 1
        yield StubSession()

    def close(self):
        self.closed = True


class StubLoginService:
    def __init__(self, accounts):
        self.accounts = accounts

    def login(self, username, password):
        record = self.accounts.get(username)
        if record is None or password != "Passw0rd!":
            raise AuthenticationError("账号或密码错误，或账号当前不可用。")
        return record["principal"]

    def actor_for_user(self, session, user_id):
        for record in self.accounts.values():
            if record["principal"].user_id == user_id:
                return record["principal"]
        raise AuthenticationError("登录会话已失效。")


class FakeRepository:
    def __init__(self, items=None, total=0, detail_dto=None, detail_error=None):
        self.items = items or []
        self.total = total
        self.detail_dto = detail_dto or {}
        self.detail_error = detail_error
        self.list_calls = []
        self.detail_calls = []

    def list_page(self, session, actor, params):
        self.list_calls.append({"actor": actor, "page": params.page,
                                "page_size": params.page_size,
                                "order_status": params.order_status})
        return self.items, self.total

    def detail(self, session, actor, order_id):
        self.detail_calls.append({"actor": actor, "order_id": order_id})
        if self.detail_error is not None:
            raise self.detail_error
        return self.detail_dto


def _row(order_id=201, status="待派单"):
    return {
        "order_id": order_id, "elder_id": 301, "elder_name": "张秀兰",
        "service_id": 101, "service_name": "助餐服务",
        "order_time": datetime(2030, 1, 1, 9, 0),
        "appointment_time": datetime(2030, 1, 5, 9, 0),
        "order_status": status, "total_amount": "68.00", "remark": None,
        "duration_minutes": 60, "service_address": "示例社区-1号楼",
        "service_latitude": None, "service_longitude": None, "allowed_radius_m": None,
        "order_channel": "社区代下单", "confirm_status": "未确认",
    }


def _app(repository):
    store = SessionStore(StubLoginService(ACCOUNTS), ttl_seconds=1800, max_lifetime_seconds=28800)
    runtime = Runtime(StubDatabase(), store)
    app = create_app(Settings(profile="test", enabled_modules=("m2",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(available_providers()["m2"],))
    app.dependency_overrides[get_runtime] = lambda: runtime
    app.dependency_overrides[get_order_repository] = lambda: repository
    return app, store


def _client(app):
    return TestClient(app, raise_server_exceptions=False)


def _token(store, username="comm_admin"):
    return store.login(username, "Passw0rd!")


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------- 列表 200
def test_list_returns_paged_envelope():
    repository = FakeRepository(items=[_row()], total=1)
    app, store = _app(repository)
    with _client(app) as client:
        response = client.get("/api/m2/orders", headers=_bearer(_token(store)))
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "SUCCESS"
    assert set(body["data"]) == {"items", "total", "page", "page_size"}
    assert body["data"]["total"] == 1
    assert body["data"]["items"][0]["order_id"] == 201


def test_total_is_not_derived_from_current_page():
    # 25 条命中，但本页只给 10 条：total 必须是 25。
    repository = FakeRepository(items=[_row(200 + i) for i in range(10)], total=25)
    app, store = _app(repository)
    with _client(app) as client:
        body = client.get("/api/m2/orders?page=2&page_size=10",
                          headers=_bearer(_token(store))).json()["data"]
    assert body["total"] == 25
    assert len(body["items"]) == 10
    assert (body["page"], body["page_size"]) == (2, 10)


def test_filters_are_passed_through_to_repository():
    repository = FakeRepository(items=[], total=0)
    app, store = _app(repository)
    with _client(app) as client:
        client.get("/api/m2/orders?page=3&page_size=50&order_status=已完成",
                   headers=_bearer(_token(store)))
    call = repository.list_calls[-1]
    assert (call["page"], call["page_size"], call["order_status"]) == (3, 50, "已完成")


def test_empty_result_is_200():
    repository = FakeRepository(items=[], total=0)
    app, store = _app(repository)
    with _client(app) as client:
        response = client.get("/api/m2/orders", headers=_bearer(_token(store)))
    assert response.status_code == 200
    assert response.json()["data"] == {"items": [], "total": 0, "page": 1, "page_size": 20}


# ---------------------------------------------------------------- 列表 401/403/422
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic x"},
                                    {"Authorization": "Bearer "},
                                    {"Authorization": "Bearer forged"}])
def test_list_rejects_unauthenticated_before_touching_repository(headers):
    repository = FakeRepository(items=[_row()], total=1)
    app, _ = _app(repository)
    with _client(app) as client:
        response = client.get("/api/m2/orders", headers=headers)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"
    assert repository.list_calls == []


def test_list_denies_incomplete_identity_binding():
    # ELDER 缺 elder_id：require() 第一步就拒 → 403，且不查仓储。
    repository = FakeRepository(items=[], total=0)
    app, store = _app(repository)
    with _client(app) as client:
        response = client.get("/api/m2/orders", headers=_bearer(_token(store, "elder_nobind")))
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"
    assert repository.list_calls == []


@pytest.mark.parametrize("query", [
    "page=0", "page_size=0", "page_size=201", "page=abc", "page=true",
    "order_status=待审核", "order_status=不存在", "keyword=张", "org_id=21",
])
def test_list_rejects_unsupported_or_invalid_params(query):
    repository = FakeRepository(items=[], total=0)
    app, store = _app(repository)
    with _client(app) as client:
        response = client.get("/api/m2/orders?" + query, headers=_bearer(_token(store)))
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert set(response.json()["details"]) == {"error_count"}
    assert repository.list_calls == []


# ---------------------------------------------------------------- 详情
def test_detail_returns_21_fields():
    dto = {
        "order_id": 201, "elder_id": 301, "service_id": 101,
        "service_name": "助餐服务", "service_type": "助餐",
        "order_time": "2030-01-01T09:00:00", "appointment_time": "2030-01-05T09:00:00",
        "duration_minutes": 60, "service_end": "2030-01-05T10:00:00",
        "order_status": "待派单", "total_amount": "68.00",
        "service_address": "示例社区-1号楼", "order_channel": "社区代下单",
        "confirm_status": "未确认", "charge_unit": "次", "is_subsidizable": True,
        "service_latitude": None, "service_longitude": None, "allowed_radius_m": None,
        "elder_name": "张秀兰", "remark": "示例订单备注",
    }
    repository = FakeRepository(detail_dto=dto)
    app, store = _app(repository)
    with _client(app) as client:
        response = client.get("/api/m2/orders/201", headers=_bearer(_token(store)))
    assert response.status_code == 200
    body = response.json()["data"]
    assert len(body) == 21
    assert body["elder_name"] == "张秀兰" and body["remark"] == "示例订单备注"
    assert repository.detail_calls[-1]["order_id"] == 201


def test_detail_out_of_scope_is_403_not_404():
    # 复用 orders.required() 的既有语义：不区分"不存在"与"越权"，防探测。
    repository = FakeRepository(detail_error=AccessDenied("记录不存在或不在当前数据范围。"))
    app, store = _app(repository)
    with _client(app) as client:
        response = client.get("/api/m2/orders/999", headers=_bearer(_token(store)))
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


def test_detail_requires_authentication():
    repository = FakeRepository(detail_dto={})
    app, _ = _app(repository)
    with _client(app) as client:
        assert client.get("/api/m2/orders/201").status_code == 401
    assert repository.detail_calls == []


@pytest.mark.parametrize("order_id", ["0", "-1", "abc", "2147483648"])
def test_detail_rejects_invalid_path_id(order_id):
    repository = FakeRepository(detail_dto={})
    app, store = _app(repository)
    with _client(app) as client:
        response = client.get(f"/api/m2/orders/{order_id}", headers=_bearer(_token(store)))
    assert response.status_code == 422
    assert repository.detail_calls == []


# ---------------------------------------------------------------- 其它
def test_m2_is_mounted_under_its_own_prefix():
    repository = FakeRepository(items=[], total=0)
    app, store = _app(repository)
    with _client(app) as client:
        assert client.get("/api/m2/orders", headers=_bearer(_token(store))).status_code == 200
        # 不应污染其它模块前缀
        assert client.get("/api/common/me", headers=_bearer(_token(store))).status_code == 404


def test_error_envelope_is_uniform():
    repository = FakeRepository(items=[], total=0)
    app, _ = _app(repository)
    with _client(app) as client:
        for path in ("/api/m2/orders", "/api/m2/orders/abc"):
            response = client.get(path)
            assert set(response.json()) == {"code", "message", "details"}
            assert response.headers["x-request-id"]


def test_repository_sees_the_authenticated_principal():
    repository = FakeRepository(items=[], total=0)
    app, store = _app(repository)
    with _client(app) as client:
        client.get("/api/m2/orders", headers=_bearer(_token(store)))
    assert repository.list_calls[-1]["actor"].user_id == 101
