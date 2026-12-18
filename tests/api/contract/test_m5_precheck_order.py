"""M5 写入/子资源查询：冲突预检必须晚于 RBAC 与 DataScope（离线契约测试）。

替身边界：真实路由、真实 ``require()``、真实响应/错误处理；DAO 用记录事件的
Stub 表示“范围校验已完成/被拒绝”，会话用 Stub 表示冲突 SQL。因此本文件证明
**调用顺序与状态码**，不证明真实 SQL 结果（后者需独立测试库）。
"""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import get_runtime
from backend.module_index import available_providers
from backend.modules.m5 import read_adapter as m5_read
from backend.modules.m5.router import (get_m5_dao, select_caregiver_blocked,
                                       select_org_blocked)
from backend.runtime import Runtime
from persistence_python.errors import AccessDenied
from persistence_python.permissions.types import Principal

COMMUNITY_ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
CAREGIVER = Principal(102, "caregiver", "CAREGIVER", caregiver_id=31)
ORG_MANAGER = Principal(104, "org_manager", "ORG_MANAGER", org_id=21)
CIVIL_SUPERVISOR = Principal(103, "civil", "CIVIL_SUPERVISOR")

APPLICATION_BODY = {"elder_id": 11, "policy_id": 12, "settle_cycle": "2026-12"}
ITEM_BODY = {"order_id": 41, "subsidy_amount": 30}
RECTIFICATION_BODY = {
    "inspection_id": 51,
    "org_id": 21,
    "caregiver_id": None,
    "problem_desc": "抽查不合格",
    "requirement": "限期整改",
    "deadline": "2026-12-20",
}


class StubResult:
    def __init__(self, row=None):
        self.row = row

    def first(self):
        return self.row

    def scalar_one(self):
        return int(self.row is not None)


class StubRows:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self.rows


class StubSession:
    """按 SQL 文本区分冲突预检与留痕查询，并把调用顺序写入 events。"""

    def __init__(self, events, application_row=None, linked_order_row=None,
                 duplicate_service_row=None, logs=None):
        self.events = events
        self.application_row = application_row
        self.linked_order_row = linked_order_row
        self.duplicate_service_row = duplicate_service_row
        self.logs = logs or []
        self.closed = False

    def execute(self, statement, params=None):
        sql = str(statement)
        if "vw_M5_OrgBlocked" in sql:
            self.events.append("org_blocks_query")
            return StubRows([])
        if "vw_M5_CaregiverBlocked" in sql:
            self.events.append("caregiver_blocks_query")
            return StubRows([])
        if "rectification_review_log" in sql:
            self.events.append("logs_query")
            return StubRows(self.logs)
        if "rectification" in sql and "rectify_status" in sql:
            # 整改创建预检：同抽查单未完结整改计数（0 条，不记录事件以保持调用顺序断言）
            return StubResult(None)
        self.events.append("conflict_query")
        # 同项目预检带 JOIN dbo.subsidy_application；订单已关联预检是单表查询。
        if "subsidy_application_item" in sql and "JOIN dbo.subsidy_application" in sql:
            return StubResult(self.duplicate_service_row)
        if "subsidy_application_item" in sql:
            return StubResult(self.linked_order_row)
        if "subsidy_application" in sql:
            return StubResult(self.application_row)
        raise AssertionError(f"unexpected SQL: {sql}")


class StubDatabase:
    def __init__(self, session):
        self._session = session
        self.closed = False

    @contextmanager
    def session(self):
        yield self._session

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


class StubDAO:
    """只记录“范围检查/业务动作”的先后；范围拒绝用真实 AccessDenied 表达。"""

    def __init__(self, events, *, application_error=None, item_error=None,
                 rectification_error=None):
        self.events = events
        self.application_error = application_error
        self.item_error = item_error
        self.rectification_error = rectification_error
        # 拨付预检：申报单归属读取（返回“审核通过且未拨付”的替身对象，不记录事件）
        self.applications = SimpleNamespace(
            required=lambda session, pk, actor: SimpleNamespace(audit_status="审核通过", pay_status="未拨付"))

    def require_rectification_create_scope(self, session, actor, *, inspection_id, org_id, caregiver_id=None):
        # 整改创建预检：归属读取成功（不记录事件，范围拒绝由业务方法/替身表达）
        return SimpleNamespace(caregiver_id=None), None

    def require_application_create_scope(self, session, actor, *, elder_id, policy_id):
        self.events.append(("guard_application", elder_id, policy_id))
        if self.application_error is not None:
            raise self.application_error

    def create_application(self, session, actor, *, elder_id, policy_id, settle_cycle):
        self.events.append(("create_application", elder_id, policy_id, settle_cycle))
        return 9001

    def require_item_create_scope(self, session, actor, application_id, *, order_id):
        self.events.append(("guard_item", application_id, order_id))
        if self.item_error is not None:
            raise self.item_error

    def add_item(self, session, actor, application_id, **kwargs):
        self.events.append(("add_item", application_id, kwargs["order_id"]))

    def require_rectification_scope(self, session, actor, rectify_id):
        self.events.append(("guard_rectification", rectify_id))
        if self.rectification_error is not None:
            raise self.rectification_error

    def create_rectification(self, session, actor, **kwargs):
        self.events.append(("create_rectification", kwargs))
        return 9101


def _app(dao, actor, session):
    runtime = Runtime(StubDatabase(session), StubSessions(actor))
    app = create_app(Settings(profile="test", enabled_modules=("m5",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(available_providers()["m5"],))
    app.dependency_overrides[get_runtime] = lambda: runtime
    app.dependency_overrides[get_m5_dao] = lambda: dao
    return app


def _post(dao, actor, session, path, body):
    app = _app(dao, actor, session)
    with TestClient(app, raise_server_exceptions=False) as client:
        return client.post(path, json=body, headers={"Authorization": "Bearer opaque"})


def _get(dao, actor, session, path):
    app = _app(dao, actor, session)
    with TestClient(app, raise_server_exceptions=False) as client:
        return client.get(path, headers={"Authorization": "Bearer opaque"})


# ---------------------------------------------------------------- 新建申报
def test_application_conflict_is_checked_after_scope_guard():
    events = []
    session = StubSession(events, application_row=(1,))
    response = _post(StubDAO(events), COMMUNITY_ADMIN, session,
                     "/api/m5/subsidy/applications", APPLICATION_BODY)
    assert response.status_code == 409
    assert response.json()["code"] == "CONFLICT"
    assert events == [("guard_application", 11, 12), "conflict_query"]


def test_application_out_of_scope_is_403_without_conflict_query():
    events = []
    session = StubSession(events, application_row=(1,))
    dao = StubDAO(events, application_error=AccessDenied("范围外"))
    response = _post(dao, COMMUNITY_ADMIN, session,
                     "/api/m5/subsidy/applications", APPLICATION_BODY)
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"
    # 即便对象真实存在（application_row 非空），范围外也不得走到 409 预检。
    assert events == [("guard_application", 11, 12)]


def test_application_denied_role_is_403_before_guard_and_query():
    events = []
    session = StubSession(events, application_row=(1,))
    response = _post(StubDAO(events), CAREGIVER, session,
                     "/api/m5/subsidy/applications", APPLICATION_BODY)
    assert response.status_code == 403
    assert events == []


def test_application_allowed_flow_creates_after_both_checks():
    events = []
    session = StubSession(events, application_row=None)
    response = _post(StubDAO(events), COMMUNITY_ADMIN, session,
                     "/api/m5/subsidy/applications", APPLICATION_BODY)
    assert response.status_code == 200
    assert response.json()["data"]["application_id"] == 9001
    assert events[:2] == [("guard_application", 11, 12), "conflict_query"]
    assert events[-1] == ("create_application", 11, 12, "2026-12")


# ---------------------------------------------------------------- 登记明细
def test_item_out_of_scope_is_403_without_conflict_query():
    events = []
    session = StubSession(events)
    dao = StubDAO(events, item_error=AccessDenied("范围外"))
    response = _post(dao, COMMUNITY_ADMIN, session,
                     "/api/m5/subsidy/applications/5/items", ITEM_BODY)
    assert response.status_code == 403
    assert events == [("guard_item", 5, 41)]


def test_item_order_conflict_is_checked_after_scope_guard():
    events = []
    session = StubSession(events, linked_order_row=(1,))
    response = _post(StubDAO(events), COMMUNITY_ADMIN, session,
                     "/api/m5/subsidy/applications/5/items", ITEM_BODY)
    assert response.status_code == 409
    assert events == [("guard_item", 5, 41), "conflict_query"]


def test_item_allowed_flow_creates_after_both_checks():
    events = []
    session = StubSession(events)
    response = _post(StubDAO(events), COMMUNITY_ADMIN, session,
                     "/api/m5/subsidy/applications/5/items", ITEM_BODY)
    assert response.status_code == 200
    assert events[:3] == [("guard_item", 5, 41), "conflict_query", "conflict_query"]
    assert events[-1] == ("add_item", 5, 41)


# ---------------------------------------------------------------- 整改留痕
def test_rectification_logs_out_of_scope_is_403_without_log_query():
    events = []
    session = StubSession(events, logs=[{"review_log_id": 1}])
    dao = StubDAO(events, rectification_error=AccessDenied("范围外"))
    response = _get(dao, COMMUNITY_ADMIN, session,
                    "/api/m5/quality/rectifications/7/logs")
    assert response.status_code == 403
    assert events == [("guard_rectification", 7)]


def test_rectification_logs_reads_only_after_scope_guard():
    events = []
    session = StubSession(events, logs=[{"review_log_id": 1, "rectify_id": 7}])
    response = _get(StubDAO(events), COMMUNITY_ADMIN, session,
                    "/api/m5/quality/rectifications/7/logs")
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1
    assert events == [("guard_rectification", 7), "logs_query"]


# ---------------------------------------------------------------- 限制看板
def test_block_board_returns_both_scoped_queries():
    events = []
    session = StubSession(events)
    response = _get(StubDAO(events), ORG_MANAGER, session, "/api/m5/quality/blocks")
    assert response.status_code == 200
    assert events == ["org_blocks_query", "caregiver_blocks_query"]


def test_block_board_statements_apply_data_scope():
    view, orgs = m5_read.org_blocked_tables()
    # 区域角色（方案A）全量；机构负责人只看本机构。
    assert select_org_blocked(view, orgs, COMMUNITY_ADMIN).whereclause is None
    org_scoped = select_org_blocked(view, orgs, ORG_MANAGER)
    assert "org_id" in str(org_scoped.whereclause)

    cview, cgs, orgs2 = m5_read.caregiver_blocked_tables()
    caregiver_scoped = select_caregiver_blocked(cview, cgs, orgs2, CAREGIVER)
    assert "caregiver_id" in str(caregiver_scoped.whereclause)
    manager_scoped = select_caregiver_blocked(cview, cgs, orgs2, ORG_MANAGER)
    assert "org_id" in str(manager_scoped.whereclause)


# ---------------------------------------------------------------- 创建整改权限
@pytest.mark.parametrize("body", [
    {**RECTIFICATION_BODY, "rectify_scope": "legacy"},
    {**RECTIFICATION_BODY, "restrict_flag": "Y"},
])
def test_rectification_create_rejects_inconsistent_request(body):
    events = []
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/rectifications", body)
    assert response.status_code == 422
    assert events == []


def test_latest_contract_rejects_client_restrict_flag():
    # Latest M5 contract keeps this flag under database control.
    events = []
    body = {**RECTIFICATION_BODY, "restrict_flag": "N"}
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/rectifications", body)
    assert response.status_code == 422
    assert events == []


def test_rectification_create_denied_for_non_civil_roles():
    for role, binding in (("COMMUNITY_ADMIN", {"org_id": 21}),
                          ("ELDER", {"elder_id": 11}),
                          ("FAMILY", {"elder_id": 11}),
                          ("CAREGIVER", {"caregiver_id": 31}),
                          ("ORG_MANAGER", {"org_id": 21}),
                          ("STREET_SUPERVISOR", {}),

                          ("SYS_ADMIN", {})):
        actor = Principal(500, f"{role.lower()}_user", role, **binding)
        events = []
        response = _post(StubDAO(events), actor, StubSession(events),
                         "/api/m5/quality/rectifications", RECTIFICATION_BODY)
        assert response.status_code == 403, role
        assert events == [], role


@pytest.mark.parametrize("payment", [True, False])
@pytest.mark.parametrize("outside", [True, False])
def test_civil_write_scope(payment, outside):
    events = []

    class ScopedDAO(StubDAO):
        def pay(self, session, actor, application_id, voucher_no):
            if outside:
                raise AccessDenied("范围外")
            events.append(voucher_no)

        def create_rectification(self, session, actor, **kwargs):
            if outside:
                raise AccessDenied("范围外")
            return super().create_rectification(session, actor, **kwargs)

    path, body = (("/api/m5/subsidy/applications/1/payment", {"voucher_no": "V001"})
                  if payment else ("/api/m5/quality/rectifications", RECTIFICATION_BODY))
    response = _post(ScopedDAO(events), CIVIL_SUPERVISOR, StubSession(events), path, body)
    assert response.status_code == (403 if outside else 200)
    assert len(events) == (0 if outside else 1)
