"""M2 订单列表/详情 HTTP 契约（替身仓储，不连数据库）。

真实覆盖：路由、注册层认证、`require()`、统一响应、错误码、分页/参数校验。
替身覆盖：仓储（SQL 结构与结果需独立测试库验证）。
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
from backend.modules.m2 import serializers
from backend.modules.m2.repository import get_order_repository
from backend.runtime import Runtime
from persistence_python.errors import AccessDenied, AuthenticationError
from persistence_python.permissions.types import Principal

ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
ELDER_UNBOUND = Principal(103, "elder_nobind", "ELDER")
STREET = Principal(104, "street", "STREET_SUPERVISOR")
CAREGIVER = Principal(105, "caregiver", "CAREGIVER", caregiver_id=31)


class StubSession:
    closed = False


class StubDatabase:
    def __init__(self):
        self.closed = False

    @contextmanager
    def session(self):
        yield StubSession()

    def close(self):
        self.closed = True


class StubSessions:
    def __init__(self, actor):
        self.actor = actor

    def resolve(self, session, token):
        if token != "opaque-test-token":
            raise AuthenticationError()
        return self.actor

    def login(self, username, password):
        raise AssertionError("not used")

    def logout(self, token):
        raise AssertionError("not used")


class FakeRepository:
    def __init__(self, items=None, total=0, detail_dto=None, detail_error=None,
                 list_error=None):
        self.items = items or []
        self.total = total
        self.detail_dto = detail_dto or {}
        self.detail_error = detail_error
        self.list_error = list_error
        self.list_calls = []
        self.detail_calls = []

    def list_page(self, session, actor, params):
        self.list_calls.append({"actor": actor, "page": params.page,
                                "page_size": params.page_size,
                                "order_status": params.order_status})
        if self.list_error is not None:
            raise self.list_error
        return self.items, self.total

    def detail(self, session, actor, order_id):
        self.detail_calls.append({"actor": actor, "order_id": order_id})
        if self.detail_error is not None:
            raise self.detail_error
        return self.detail_dto


class SerializingRepository(FakeRepository):
    """用真实 serializer 组装列表/详情，验证 HTTP 层脱敏结果。"""

    def list_page(self, session, actor, params):
        self.list_calls.append({"actor": actor, "page": params.page,
                                "page_size": params.page_size,
                                "order_status": params.order_status})
        return [serializers.list_item(_sensitive_row(),
                                      reveal_sensitive=serializers.can_view_sensitive(actor))], 1

    def detail(self, session, actor, order_id):
        self.detail_calls.append({"actor": actor, "order_id": order_id})
        return serializers.detail(
            _sensitive_view(), {"elder_name": "张秀兰", "remark": "订单备注"},
            reveal_sensitive=serializers.can_view_sensitive(actor))


def _row(order_id=201):
    return {
        "order_id": order_id, "elder_id": 301, "elder_name": "张秀兰",
        "service_id": 101, "service_name": "助餐服务",
        "order_time": datetime(2030, 1, 1, 9, 0),
        "appointment_time": datetime(2030, 1, 5, 9, 0),
        "order_status": "待派单", "total_amount": "68.00", "remark": "订单备注",
        "duration_minutes": 60, "service_address": "示例社区-1号楼",
        "service_latitude": "39.9000000", "service_longitude": "116.4000000",
        "allowed_radius_m": 100, "order_channel": "社区代下单", "confirm_status": "未确认",
    }


def _sensitive_row():
    return {**_row(), "total_amount": Decimal("68.00"),
            "service_latitude": Decimal("39.9000000"),
            "service_longitude": Decimal("116.4000000")}


def _sensitive_view():
    return {
        "order_id": 201, "elder_id": 301, "service_id": 101,
        "service_name": "助餐服务", "service_type": "助餐",
        "order_time": datetime(2030, 1, 1, 9, 0),
        "appointment_time": datetime(2030, 1, 5, 9, 0),
        "duration_minutes": 60, "service_end": datetime(2030, 1, 5, 10, 0),
        "order_status": "待派单", "total_amount": Decimal("68.00"),
        "service_address": "示例社区-1号楼", "order_channel": "社区代下单",
        "confirm_status": "未确认", "charge_unit": "次", "is_subsidizable": True,
        "service_latitude": Decimal("39.9000000"),
        "service_longitude": Decimal("116.4000000"), "allowed_radius_m": 100,
    }


def _detail_dto():
    return {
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


def _app(repository, actor=ADMIN):
    runtime = Runtime(StubDatabase(), StubSessions(actor))
    app = create_app(Settings(profile="test", enabled_modules=("m2",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(available_providers()["m2"],))
    app.dependency_overrides[get_runtime] = lambda: runtime
    app.dependency_overrides[get_order_repository] = lambda: repository
    return app


def _get(repository, actor, path, headers=None):
    app = _app(repository, actor)
    with TestClient(app, raise_server_exceptions=False) as client:
        return client.get(path, headers=headers)


def _auth():
    return {"Authorization": "Bearer opaque-test-token"}


# ---------------------------------------------------------------- 列表
def test_service_selector_requires_login_and_valid_filter():
    url = "/api/m2/service-items"
    assert _get(FakeRepository(), ADMIN, url).status_code == 401
    assert _get(FakeRepository(), ADMIN, url + "?status=未知", _auth()).status_code == 422


def test_service_selector_filters_and_pages(monkeypatch):
    from sqlalchemy import column, table
    from backend.modules.m2 import repository

    items = table("service_item", *(column(name) for name in (
        "service_id", "service_name", "service_type", "price", "duration",
        "description", "status", "charge_unit", "is_subsidizable")))
    monkeypatch.setattr(repository, "_tables", lambda: (None, None, items))
    queries = []

    def count(self, statement):
        queries.append(statement)
        return 201

    def fetch(self, statement):
        queries.append(statement)
        from types import SimpleNamespace
        return SimpleNamespace(mappings=lambda: [
            {"service_id": 301, "service_name": "助餐", "price": Decimal("18.50")}])

    monkeypatch.setattr(StubSession, "scalar", count, raising=False)
    monkeypatch.setattr(StubSession, "execute", fetch, raising=False)
    response = _get(repository.M2OrderRepository(), ADMIN,
                    "/api/m2/service-items?status=上架&page_size=200&page=2", _auth())
    assert response.status_code == 200
    assert response.json()["data"] == {
        "items": [{"service_id": 301, "service_name": "助餐", "price": "18.50"}],
        "page": 2, "page_size": 200, "total": 201}
    assert len(queries) == 2
    assert all("上架" in q.compile().params.values() for q in queries)
    sql = str(queries[1].compile(compile_kwargs={"literal_binds": True}))
    assert "ORDER BY service_item.service_id" in sql
    assert "LIMIT 200 OFFSET 200" in sql


def test_list_returns_paged_envelope():
    response = _get(FakeRepository(items=[_row()], total=1), ADMIN,
                    "/api/m2/orders", _auth())
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "SUCCESS"
    assert set(body["data"]) == {"items", "total", "page", "page_size"}
    assert body["data"]["total"] == 1


def test_total_is_not_derived_from_current_page():
    repository = FakeRepository(items=[_row(200 + i) for i in range(10)], total=25)
    response = _get(repository, ADMIN, "/api/m2/orders?page=2&page_size=10", _auth())
    body = response.json()["data"]
    assert body["total"] == 25 and len(body["items"]) == 10
    assert (body["page"], body["page_size"]) == (2, 10)


def test_filters_are_passed_through_to_repository():
    repository = FakeRepository(items=[], total=0)
    _get(repository, ADMIN, "/api/m2/orders?page=3&page_size=50&order_status=已完成",
         _auth())
    call = repository.list_calls[-1]
    assert (call["page"], call["page_size"], call["order_status"]) == (3, 50, "已完成")


def test_empty_result_is_200():
    response = _get(FakeRepository(), ADMIN, "/api/m2/orders", _auth())
    assert response.status_code == 200
    assert response.json()["data"] == {"items": [], "total": 0, "page": 1, "page_size": 20}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic x"},
                                    {"Authorization": "Bearer "},
                                    {"Authorization": "Bearer forged"}])
def test_list_rejects_unauthenticated_before_touching_repository(headers):
    repository = FakeRepository(items=[_row()], total=1)
    response = _get(repository, ADMIN, "/api/m2/orders", headers)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"
    assert repository.list_calls == []


def test_list_denies_incomplete_identity_binding():
    repository = FakeRepository()
    response = _get(repository, ELDER_UNBOUND, "/api/m2/orders", _auth())
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"
    assert repository.list_calls == []


def test_list_scope_denied_is_403():
    repository = FakeRepository(list_error=AccessDenied("记录不存在或不在当前数据范围。"))
    response = _get(repository, ADMIN, "/api/m2/orders", _auth())
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


@pytest.mark.parametrize("query", [
    "page=0", "page_size=0", "page_size=201", "page=abc", "page=true",
    "order_status=待审核", "order_status=不存在", "keyword=张", "org_id=21",
])
def test_list_rejects_unsupported_or_invalid_params(query):
    repository = FakeRepository()
    response = _get(repository, ADMIN, "/api/m2/orders?" + query, _auth())
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert set(response.json()["details"]) == {"error_count"}
    assert repository.list_calls == []


def test_list_masks_sensitive_fields_for_regulator():
    response = _get(SerializingRepository(), STREET, "/api/m2/orders", _auth())
    item = response.json()["data"]["items"][0]
    assert item["service_address"] is None
    assert item["service_latitude"] is None
    assert item["service_longitude"] is None
    assert item["allowed_radius_m"] is None
    assert item["remark"] is None
    assert item["order_id"] == 201 and item["elder_name"] == "张秀兰"


def test_list_keeps_sensitive_fields_for_service_relation():
    response = _get(SerializingRepository(), CAREGIVER, "/api/m2/orders", _auth())
    item = response.json()["data"]["items"][0]
    assert item["service_address"] == "示例社区-1号楼"
    assert item["service_latitude"] == "39.9000000"
    assert item["remark"] == "订单备注"


# ---------------------------------------------------------------- 详情
def test_detail_returns_21_fields():
    response = _get(FakeRepository(detail_dto=_detail_dto()), ADMIN,
                    "/api/m2/orders/201", _auth())
    assert response.status_code == 200
    body = response.json()["data"]
    assert len(body) == 21
    assert body["elder_name"] == "张秀兰" and body["remark"] == "示例订单备注"


def test_detail_out_of_scope_is_403_not_404():
    repository = FakeRepository(detail_error=AccessDenied("记录不存在或不在当前数据范围。"))
    response = _get(repository, ADMIN, "/api/m2/orders/999", _auth())
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


def test_detail_requires_authentication():
    repository = FakeRepository(detail_dto=_detail_dto())
    response = _get(repository, ADMIN, "/api/m2/orders/201")
    assert response.status_code == 401
    assert repository.detail_calls == []


@pytest.mark.parametrize("order_id", ["0", "-1", "abc", "2147483648"])
def test_detail_rejects_invalid_path_id(order_id):
    repository = FakeRepository(detail_dto=_detail_dto())
    response = _get(repository, ADMIN, f"/api/m2/orders/{order_id}", _auth())
    assert response.status_code == 422
    assert repository.detail_calls == []


def test_detail_masks_sensitive_fields_for_regulator():
    response = _get(SerializingRepository(), STREET, "/api/m2/orders/201", _auth())
    body = response.json()["data"]
    assert body["service_address"] is None
    assert body["service_latitude"] is None
    assert body["service_longitude"] is None
    assert body["allowed_radius_m"] is None
    assert body["remark"] is None
    assert body["elder_name"] == "张秀兰"


def test_detail_keeps_sensitive_fields_for_service_relation():
    response = _get(SerializingRepository(), CAREGIVER, "/api/m2/orders/201", _auth())
    body = response.json()["data"]
    assert body["service_address"] == "示例社区-1号楼"
    assert body["remark"] == "订单备注"


def test_m2_is_mounted_under_its_own_prefix():
    response = _get(FakeRepository(), ADMIN, "/api/m2/orders", _auth())
    assert response.status_code == 200
    assert _get(FakeRepository(), ADMIN, "/api/common/me", _auth()).status_code == 404


def test_error_envelope_is_uniform():
    for path in ("/api/m2/orders", "/api/m2/orders/abc"):
        response = _get(FakeRepository(), ADMIN, path)
        assert set(response.json()) == {"code", "message", "details"}
        assert response.headers["x-request-id"]


def test_repository_sees_the_authenticated_principal():
    repository = FakeRepository()
    _get(repository, ADMIN, "/api/m2/orders", _auth())
    assert repository.list_calls[-1]["actor"].user_id == 101
