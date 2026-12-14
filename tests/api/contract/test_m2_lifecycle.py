"""M2 订单创建与主生命周期 HTTP 契约（替身服务，不连接数据库）。

真实覆盖：路由、注册层认证、`require()`、统一响应/错误、参数模型、状态码。
替身覆盖：Service（记录调用/抛出受控异常）。SQL 状态机与事务由
`member2/06_member2_procedures.sql` 和独立测试库验收，不在本文件声明。
"""
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.conflicts import BusinessConflict
from backend.config import Settings
from backend.dependencies import get_runtime
from backend.module_index import available_providers
from backend.modules.m2.router import get_order_service
from backend.modules.m2.service import M2_CONFLICT_POLICY
from backend.runtime import Runtime
from persistence_python.errors import AccessDenied
from persistence_python.permissions.types import Principal

COMMUNITY_ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
CAREGIVER = Principal(102, "caregiver", "CAREGIVER", caregiver_id=31)
ORG_MANAGER = Principal(103, "org_manager", "ORG_MANAGER", org_id=21)
STREET_SUPERVISOR = Principal(104, "street", "STREET_SUPERVISOR")

CREATE_BODY = {
    "elder_id": 11,
    "service_id": 12,
    "appointment_time": "2030-01-05T09:00:00",
    "service_address": "示例社区-1号楼",
    "latitude": None,
    "longitude": None,
    "radius_m": None,
    "remark": "示例订单备注",
    "order_channel": "社区代下单",
}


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
        return self.actor

    def login(self, username, password):
        raise AssertionError("not used")

    def logout(self, token):
        raise AssertionError("not used")


class StubService:
    """按方法记录调用；error 在记录后抛出，模拟 Service 的受控结果。"""

    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def _result(self, method, result, **kwargs):
        self.calls.append((method, kwargs))
        if self.error is not None:
            raise self.error
        return result

    def create_order(self, session, actor, **kwargs):
        return self._result("create_order", 201, **kwargs)

    def dispatch(self, session, actor, order_id, caregiver_id, reason=None):
        return self._result("dispatch", 501, order_id=order_id,
                            caregiver_id=caregiver_id, reason=reason)

    def accept(self, session, actor, order_id, dispatch_id):
        return self._result("accept", dispatch_id, order_id=order_id,
                            dispatch_id=dispatch_id)

    def start(self, session, actor, order_id, dispatch_id):
        return self._result("start", dispatch_id, order_id=order_id,
                            dispatch_id=dispatch_id)

    def complete(self, session, actor, order_id, dispatch_id, *, confirmed, service_record):
        return self._result("complete", dispatch_id, order_id=order_id,
                            dispatch_id=dispatch_id, confirmed=confirmed,
                            service_record=service_record)


def _app(service, actor):
    runtime = Runtime(StubDatabase(), StubSessions(actor))
    app = create_app(Settings(profile="test", enabled_modules=("m2",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(available_providers()["m2"],))
    app.dependency_overrides[get_runtime] = lambda: runtime
    app.dependency_overrides[get_order_service] = lambda: service
    return app


def _request(service, actor, method, path, body=None, headers=None):
    app = _app(service, actor)
    with TestClient(app, raise_server_exceptions=False) as client:
        return client.request(method, path, json=body, headers=headers)


def _auth():
    return {"Authorization": "Bearer opaque-test-token"}


def _conflict():
    return BusinessConflict(reason_code="M2_ORDER_STATE", policy=M2_CONFLICT_POLICY)


# ---------------------------------------------------------------- 401 / 403
def test_create_requires_authentication():
    service = StubService()
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders", CREATE_BODY)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"
    assert service.calls == []


def test_create_denies_role_without_order_create():
    service = StubService()
    response = _request(service, ORG_MANAGER, "POST", "/api/m2/orders", CREATE_BODY,
                        _auth())
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"
    assert service.calls == []


@pytest.mark.parametrize("role_actor,path,body", [
    (COMMUNITY_ADMIN, "/api/m2/orders/7/accept", {"dispatch_id": 8}),
    (COMMUNITY_ADMIN, "/api/m2/orders/7/start", {"dispatch_id": 8}),
    (STREET_SUPERVISOR, "/api/m2/orders/7/complete",
     {"dispatch_id": 8, "confirmed": True, "service_record": "记录"}),
])
def test_lifecycle_denies_wrong_role(role_actor, path, body):
    service = StubService()
    response = _request(service, role_actor, "POST", path, body, _auth())
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"
    assert service.calls == []


# ---------------------------------------------------------------- 创建
def test_create_order_returns_201_and_maps_fields():
    service = StubService()
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders", CREATE_BODY,
                        _auth())
    assert response.status_code == 201
    body = response.json()
    assert body["code"] == "SUCCESS"
    assert body["data"] == {"order_id": 201}
    method, kwargs = service.calls[-1]
    assert method == "create_order"
    assert kwargs["elder_id"] == 11
    assert kwargs["service_id"] == 12
    assert kwargs["appointment_time"] == datetime(2030, 1, 5, 9, 0)
    assert kwargs["service_address"] == "示例社区-1号楼"
    assert kwargs["order_channel"] == "社区代下单"


@pytest.mark.parametrize("body", [
    {**CREATE_BODY, "service_address": "无分隔符"},
    {**CREATE_BODY, "latitude": 39.9},
    {**CREATE_BODY, "appointment_time": "2030-01-05T09:00:00.500"},
    {**CREATE_BODY, "order_channel": "未知渠道"},
    {**CREATE_BODY, "extra": 1},
])
def test_create_rejects_invalid_body(body):
    service = StubService()
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders", body,
                        _auth())
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert service.calls == []


def test_create_service_value_error_maps_to_422():
    service = StubService(error=ValueError("内部细节不出去"))
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders", CREATE_BODY,
                        _auth())
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_create_known_conflict_maps_to_409():
    service = StubService(error=_conflict())
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders", CREATE_BODY,
                        _auth())
    assert response.status_code == 409
    assert response.json()["code"] == "CONFLICT"
    # E2-A 的 reason_code 细节当前受公共 BusinessConflict 上下文管理器缺陷影响，
    # M2 边界先降级为受控 409 + details={}；不把内部原因码透给客户端。
    assert response.json()["details"] == {}


def test_create_scope_denied_is_403_not_404():
    service = StubService(error=AccessDenied("不存在或范围外"))
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders", CREATE_BODY,
                        _auth())
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


def test_unknown_database_error_is_redacted_500():
    service = StubService(error=RuntimeError("SECRET_SQL SELECT password"))
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders", CREATE_BODY,
                        _auth())
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "SECRET" not in response.text


# ---------------------------------------------------------------- 派单 / 接单 / 开始 / 完成
def test_dispatch_returns_dispatch_id_and_reason():
    service = StubService()
    response = _request(service, COMMUNITY_ADMIN, "POST", "/api/m2/orders/7/dispatch",
                        {"caregiver_id": 31, "reason": "首次派单"}, _auth())
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 7, "dispatch_id": 501}
    assert service.calls[-1] == ("dispatch", {"order_id": 7, "caregiver_id": 31,
                                              "reason": "首次派单"})


def test_accept_returns_same_dispatch_id():
    service = StubService()
    response = _request(service, CAREGIVER, "POST", "/api/m2/orders/7/accept",
                        {"dispatch_id": 8}, _auth())
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 7, "dispatch_id": 8}
    assert service.calls[-1] == ("accept", {"order_id": 7, "dispatch_id": 8})


def test_start_returns_same_dispatch_id():
    service = StubService()
    response = _request(service, CAREGIVER, "POST", "/api/m2/orders/7/start",
                        {"dispatch_id": 8}, _auth())
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 7, "dispatch_id": 8}


def test_complete_returns_same_dispatch_id():
    service = StubService()
    response = _request(service, CAREGIVER, "POST", "/api/m2/orders/7/complete",
                        {"dispatch_id": 8, "confirmed": True,
                         "service_record": "已完成助餐服务"}, _auth())
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 7, "dispatch_id": 8}
    assert service.calls[-1] == ("complete", {
        "order_id": 7, "dispatch_id": 8, "confirmed": True,
        "service_record": "已完成助餐服务"})


def test_complete_rejects_blank_record_before_service():
    service = StubService()
    response = _request(service, CAREGIVER, "POST", "/api/m2/orders/7/complete",
                        {"dispatch_id": 8, "confirmed": True, "service_record": "   "},
                        _auth())
    assert response.status_code == 422
    assert service.calls == []


@pytest.mark.parametrize("path,body", [
    ("/api/m2/orders/7/dispatch", {"caregiver_id": 31}),
    ("/api/m2/orders/7/accept", {"dispatch_id": 8}),
    ("/api/m2/orders/7/start", {"dispatch_id": 8}),
    ("/api/m2/orders/7/complete", {"dispatch_id": 8, "confirmed": True,
                                   "service_record": "记录"}),
])
def test_known_state_conflict_is_409(path, body):
    service = StubService(error=_conflict())
    response = _request(service, COMMUNITY_ADMIN if "dispatch" in path else CAREGIVER,
                        "POST", path, body, _auth())
    assert response.status_code == 409
    assert response.json()["code"] == "CONFLICT"


@pytest.mark.parametrize("path", [
    "/api/m2/orders/0/accept",
    "/api/m2/orders/99999999999/start",
])
def test_invalid_order_path_is_422(path):
    service = StubService()
    response = _request(service, CAREGIVER, "POST", path,
                        {"dispatch_id": 8}, _auth())
    assert response.status_code == 422
    assert service.calls == []
