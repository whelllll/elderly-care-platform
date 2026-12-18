"""M5 质量抽查（quality_inspection）接口契约测试（离线替身）。

覆盖：列表 DataScope/筛选、详情归属校验、创建权限（仅 CIVIL_SUPERVISOR）与
请求体互斥校验（与 CK_M5_insp_object_exclusive / CK_M5_insp_deadline 同口径）。
本文件证明路由层的权限与参数形状，不证明真实 SQL 结果（真实库见联调日志）。
"""
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import get_runtime
from backend.module_index import available_providers
from backend.modules.m5.router import get_m5_dao
from backend.runtime import Runtime
from persistence_python.errors import AccessDenied
from persistence_python.permissions.types import Principal

COMMUNITY_ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
CAREGIVER = Principal(102, "caregiver", "CAREGIVER", caregiver_id=31)
CIVIL_SUPERVISOR = Principal(103, "civil", "CIVIL_SUPERVISOR")

INSPECTION_BODY = {
    "object_type": "订单",
    "order_id": 41,
    "inspect_method": "上门核查",
    "inspect_result": "不合格",
    "score": 60,
    "rectify_flag": "Y",
    "rectify_deadline": "2026-12-20",
}


class StubRows:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self.rows


class StubScalar:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class StubSession:
    def __init__(self, events, *, total=2, rows=None):
        self.events = events
        self.total = total
        self.rows = rows or []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.events.append("query")
        if "count(" in sql.lower():
            return StubScalar(self.total)
        return StubRows(self.rows)


class StubDatabase:
    def __init__(self, session):
        self._session = session

    @contextmanager
    def session(self):
        yield self._session

    def close(self):
        pass


class StubSessions:
    def __init__(self, actor):
        self.actor = actor

    def resolve(self, session, token):
        return self.actor

    def login(self, username, password):
        raise AssertionError("not used")

    def logout(self, token):
        raise AssertionError("not used")


class StubInspections:
    def __init__(self, events, error=None):
        self.events = events
        self.error = error

    def required(self, session, pk, actor):
        self.events.append(("guard_inspection", pk))
        if self.error is not None:
            raise self.error
        return object()


class StubDAO:
    def __init__(self, events, *, detail_error=None):
        self.events = events
        self.inspections = StubInspections(events, error=detail_error)

    def create_inspection(self, session, actor, **kwargs):
        self.events.append(("create_inspection", kwargs["object_type"]))
        return 9201


def _app(dao, actor, session):
    runtime = Runtime(StubDatabase(session), StubSessions(actor))
    app = create_app(Settings(profile="test", enabled_modules=("m5",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(available_providers()["m5"],))
    app.dependency_overrides[get_runtime] = lambda: runtime
    app.dependency_overrides[get_m5_dao] = lambda: dao
    return app


def _get(dao, actor, session, path):
    app = _app(dao, actor, session)
    with TestClient(app, raise_server_exceptions=False) as client:
        return client.get(path, headers={"Authorization": "Bearer opaque"})


def _post(dao, actor, session, path, body):
    app = _app(dao, actor, session)
    with TestClient(app, raise_server_exceptions=False) as client:
        return client.post(path, json=body, headers={"Authorization": "Bearer opaque"})


# ---------------------------------------------------------------- 列表
def test_inspection_list_requires_read_permission_before_query():
    events = []
    response = _get(StubDAO(events), CAREGIVER, StubSession(events),
                    "/api/m5/quality/inspections")
    assert response.status_code == 403
    assert events == []


def test_inspection_list_returns_paged_rows_for_supervisor():
    events = []
    rows = [{"inspection_id": 1, "object_type": "订单", "inspect_result": "不合格",
             "inspector_name": "民政监管员"}]
    response = _get(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events, total=1, rows=rows),
                    "/api/m5/quality/inspections?object_type=%E8%AE%A2%E5%8D%95")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 1 and data["page"] == 1 and data["page_size"] == 20
    assert data["items"][0]["inspection_id"] == 1
    assert events.count("query") == 2


def test_inspection_list_rejects_unknown_query_param():
    events = []
    response = _get(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                    "/api/m5/quality/inspections?bogus=1")
    assert response.status_code == 422
    assert events == []


# ---------------------------------------------------------------- 详情
def test_inspection_detail_out_of_scope_is_403_without_query():
    events = []
    dao = StubDAO(events, detail_error=AccessDenied("范围外"))
    response = _get(dao, CIVIL_SUPERVISOR, StubSession(events),
                    "/api/m5/quality/inspections/51")
    assert response.status_code == 403
    assert events == [("guard_inspection", 51)]


def test_inspection_detail_reads_after_scope_guard():
    events = []
    rows = [{"inspection_id": 51, "object_type": "护工", "inspect_result": "合格"}]
    response = _get(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events, rows=rows),
                    "/api/m5/quality/inspections/51")
    assert response.status_code == 200
    assert response.json()["data"]["inspection_id"] == 51
    assert events == [("guard_inspection", 51), "query"]


# ---------------------------------------------------------------- 创建
def test_inspection_create_allowed_for_civil_supervisor():
    events = []
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/inspections", INSPECTION_BODY)
    assert response.status_code == 200
    assert response.json()["data"]["inspection_id"] == 9201
    assert events == [("create_inspection", "订单")]


def test_inspection_create_denied_for_non_civil_roles():
    for actor in (COMMUNITY_ADMIN, CAREGIVER):
        events = []
        response = _post(StubDAO(events), actor, StubSession(events),
                         "/api/m5/quality/inspections", INSPECTION_BODY)
        assert response.status_code == 403
        assert events == []


@pytest.mark.parametrize("patch", [
    {"object_type": "订单", "order_id": None, "caregiver_id": 31},   # 订单必须只给 order_id
    {"object_type": "护工", "order_id": 41, "caregiver_id": 31},     # 护工必须只给 caregiver_id
    {"object_type": "护工", "order_id": None, "caregiver_id": None},  # 缺对象
    {"rectify_flag": "Y", "rectify_deadline": None},                 # 需整改必须有期限
    {"object_type": "机构"},                                          # 枚举外
    {"inspect_result": "优秀"},                                        # 枚举外
    {"score": 120},                                                    # 越界
])
def test_inspection_create_rejects_inconsistent_body(patch):
    events = []
    body = {**INSPECTION_BODY, **patch}
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/inspections", body)
    assert response.status_code == 422
    assert events == []


def test_inspection_create_accepts_caregiver_target():
    events = []
    body = {"object_type": "护工", "caregiver_id": 31, "inspect_method": "电话回访",
            "inspect_result": "合格", "score": 90}
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/inspections", body)
    assert response.status_code == 200
    assert events == [("create_inspection", "护工")]
