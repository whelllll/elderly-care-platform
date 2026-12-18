"""M5 拨付登记与整改创建的成功路径/越权拒绝契约测试（离线替身）。

授权口径（组长 2026-12-17 统一确认）：
- subsidy:pay        → CIVIL_SUPERVISOR（民政监管员）
- rectification:create → CIVIL_SUPERVISOR（民政监管员）
公共 roles.py 由成员2 调整；本文件在授权落地前 skip，落地后自动生效，
覆盖：CIVIL_SUPERVISOR 成功写入、非授权角色 403 且不触碰 DAO、
受控状态冲突 409（拨付仅审核通过且未拨付）、请求体校验 422。
"""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import get_runtime
from backend.module_index import available_providers
from backend.modules.m5.router import get_m5_dao
from backend.runtime import Runtime
from persistence_python.errors import AccessDenied
from persistence_python.permissions.roles import BUSINESS
from persistence_python.permissions.types import Principal

COMMUNITY_ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
STREET_SUPERVISOR = Principal(102, "street", "STREET_SUPERVISOR", org_id=21)
CIVIL_SUPERVISOR = Principal(103, "civil", "CIVIL_SUPERVISOR")
ORG_MANAGER = Principal(104, "orgmgr", "ORG_MANAGER", org_id=11)
CAREGIVER = Principal(105, "caregiver", "CAREGIVER", caregiver_id=31)

PAY_GRANTED = "CIVIL_SUPERVISOR" in BUSINESS.get("subsidy:pay", set())
RECT_CREATE_GRANTED = "CIVIL_SUPERVISOR" in BUSINESS.get("rectification:create", set())

RECT_BODY = {
    "inspection_id": 44,
    "org_id": 11,
    "problem_desc": "服务记录不完整",
    "requirement": "补全服务记录并提交复查",
    "deadline": "2026-12-24",
}


class StubRows:
    def __init__(self, rows, scalar=0):
        self.rows = rows
        self.scalar = scalar

    def mappings(self):
        return self.rows

    def scalar_one(self):
        return self.scalar


class StubSession:
    def __init__(self, events, *, open_rect_count=0):
        self.events = events
        self.open_rect_count = open_rect_count

    def execute(self, statement, params=None):
        self.events.append("query")
        return StubRows([], scalar=self.open_rect_count)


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


class StubApplications:
    def __init__(self, events, obj=None, error=None):
        self.events = events
        self.obj = obj
        self.error = error

    def required(self, session, pk, actor):
        self.events.append(("guard_application", pk))
        if self.error is not None:
            raise self.error
        return self.obj


class StubDAO:
    def __init__(self, events, *, app_obj=None, app_error=None,
                 inspection=None, caregiver=None, rect_scope_error=None):
        self.events = events
        self.applications = StubApplications(events, app_obj, app_error)
        self._inspection = inspection or SimpleNamespace(caregiver_id=None)
        self._caregiver = caregiver
        self._rect_scope_error = rect_scope_error

    def pay(self, session, actor, application_id, voucher_no):
        self.events.append(("pay", application_id, voucher_no))

    def require_rectification_create_scope(self, session, actor, *, inspection_id, org_id, caregiver_id=None):
        self.events.append(("precheck_rect", inspection_id, org_id, caregiver_id))
        if self._rect_scope_error is not None:
            raise self._rect_scope_error
        return self._inspection, self._caregiver

    def create_rectification(self, session, actor, **kwargs):
        self.events.append(("create_rectification", kwargs["inspection_id"], kwargs["org_id"]))
        return 9301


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


def _pay_obj(**overrides):
    base = {"audit_status": "审核通过", "pay_status": "未拨付"}
    base.update(overrides)
    return SimpleNamespace(**base)


# ---------------------------------------------------------------- 拨付登记
@pytest.mark.skipif(not PAY_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR subsidy:pay（组长 2026-12-17 已确认）")
def test_payment_success_for_civil_supervisor():
    events = []
    response = _post(StubDAO(events, app_obj=_pay_obj()), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/subsidy/applications/5/payment", {"voucher_no": "PAY-202612-0005"})
    assert response.status_code == 200
    assert response.json()["data"]["application_id"] == 5
    assert events == [("guard_application", 5), ("pay", 5, "PAY-202612-0005")]


@pytest.mark.parametrize("actor", [COMMUNITY_ADMIN, STREET_SUPERVISOR, ORG_MANAGER, CAREGIVER])
def test_payment_denied_for_non_civil_roles(actor):
    events = []
    response = _post(StubDAO(events, app_obj=_pay_obj()), actor, StubSession(events),
                     "/api/m5/subsidy/applications/5/payment", {"voucher_no": "PAY-202612-0005"})
    assert response.status_code == 403
    assert events == []


@pytest.mark.skipif(not PAY_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR subsidy:pay（组长 2026-12-17 已确认）")
def test_payment_scope_or_missing_is_403_without_pay():
    events = []
    dao = StubDAO(events, app_error=AccessDenied("范围外或不存在"))
    response = _post(dao, CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/subsidy/applications/99999/payment", {"voucher_no": "PAY-202612-9999"})
    assert response.status_code == 403
    assert events == [("guard_application", 99999)]


@pytest.mark.skipif(not PAY_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR subsidy:pay（组长 2026-12-17 已确认）")
@pytest.mark.parametrize("obj", [
    _pay_obj(audit_status="待社区初审"),
    _pay_obj(audit_status="街道复审中"),
    _pay_obj(audit_status="审核驳回"),
    _pay_obj(pay_status="已拨付"),
])
def test_payment_rejects_invalid_state_with_409(obj):
    events = []
    response = _post(StubDAO(events, app_obj=obj), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/subsidy/applications/5/payment", {"voucher_no": "PAY-202612-0005"})
    assert response.status_code == 409
    assert events == [("guard_application", 5)]


@pytest.mark.parametrize("body", [
    {},
    {"voucher_no": ""},
    {"voucher_no": "X" * 31},
    {"voucher_no": "PAY-1", "extra": 1},
])
def test_payment_rejects_invalid_body_with_422(body):
    events = []
    response = _post(StubDAO(events, app_obj=_pay_obj()), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/subsidy/applications/5/payment", body)
    assert response.status_code == 422
    assert events == []


# ---------------------------------------------------------------- 整改创建
@pytest.mark.skipif(not RECT_CREATE_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR rectification:create（组长 2026-12-17 已确认）")
def test_rectification_create_success_for_civil_supervisor():
    events = []
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/rectifications", RECT_BODY)
    assert response.status_code == 200
    assert response.json()["data"]["rectify_id"] == 9301
    assert events == [("precheck_rect", 44, 11, None), "query",
                      ("create_rectification", 44, 11)]


@pytest.mark.skipif(not RECT_CREATE_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR rectification:create（组长 2026-12-17 已确认）")
def test_rectification_create_rejects_caregiver_org_mismatch_with_409():
    events = []
    dao = StubDAO(events, inspection=SimpleNamespace(caregiver_id=31),
                  caregiver=SimpleNamespace(org_id=99))
    body = {**RECT_BODY, "caregiver_id": 31}
    response = _post(dao, CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/rectifications", body)
    assert response.status_code == 409
    assert events == [("precheck_rect", 44, 11, 31)]


@pytest.mark.skipif(not RECT_CREATE_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR rectification:create（组长 2026-12-17 已确认）")
def test_rectification_create_rejects_duplicate_open_rectification_with_409():
    events = []
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events, open_rect_count=1),
                     "/api/m5/quality/rectifications", RECT_BODY)
    assert response.status_code == 409
    assert events == [("precheck_rect", 44, 11, None), "query"]


@pytest.mark.skipif(not RECT_CREATE_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR rectification:create（组长 2026-12-17 已确认）")
def test_rectification_create_out_of_scope_inspection_is_403():
    events = []
    dao = StubDAO(events, rect_scope_error=AccessDenied("抽查单不存在或范围外"))
    response = _post(dao, CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/rectifications", RECT_BODY)
    assert response.status_code == 403
    assert events == [("precheck_rect", 44, 11, None)]


@pytest.mark.parametrize("actor", [COMMUNITY_ADMIN, STREET_SUPERVISOR, ORG_MANAGER, CAREGIVER])
def test_rectification_create_denied_for_non_civil_roles(actor):
    events = []
    response = _post(StubDAO(events), actor, StubSession(events),
                     "/api/m5/quality/rectifications", RECT_BODY)
    assert response.status_code == 403
    assert events == []


@pytest.mark.skipif(not RECT_CREATE_GRANTED,
                    reason="待成员2 在 roles.py 授予 CIVIL_SUPERVISOR rectification:create（组长 2026-12-17 已确认）")
def test_rectification_create_accepts_caregiver_scope():
    events = []
    body = {**RECT_BODY, "caregiver_id": 31}
    dao = StubDAO(events, inspection=SimpleNamespace(caregiver_id=31),
                  caregiver=SimpleNamespace(org_id=11))
    response = _post(dao, CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/rectifications", body)
    assert response.status_code == 200
    assert events == [("precheck_rect", 44, 11, 31), "query",
                      ("create_rectification", 44, 11)]


@pytest.mark.parametrize("patch", [
    {"inspection_id": 0},
    {"org_id": None},
    {"problem_desc": ""},
    {"requirement": ""},
    {"deadline": "2026/12/24"},
    {"deadline": None},
    {"caregiver_id": 0},
    {"extra_field": 1},
])
def test_rectification_create_rejects_invalid_body_with_422(patch):
    events = []
    body = {**RECT_BODY, **patch}
    response = _post(StubDAO(events), CIVIL_SUPERVISOR, StubSession(events),
                     "/api/m5/quality/rectifications", body)
    assert response.status_code == 422
    assert events == []


@pytest.mark.parametrize("role,status,assigned", [
    ("CIVIL_SUPERVISOR", "待社区初审", None),
    ("CIVIL_SUPERVISOR", "街道复审中", None),
    ("CIVIL_SUPERVISOR", "审核通过", None),
    ("CIVIL_SUPERVISOR", "民政终审中", 999),
    ("COMMUNITY_ADMIN", "民政终审中", None),
    ("STREET_SUPERVISOR", "民政终审中", None),
    ("SYS_ADMIN", "民政终审中", None),
])
def test_final_review_denies_wrong_stage_or_owner(monkeypatch, role, status, assigned):
    from persistence_python.member5_dao import Member5DAO
    dao = Member5DAO()
    actor = Principal(103, "reviewer", role, audit_org="测试单位")
    row = SimpleNamespace(audit_status=status, current_auditor_id=assigned)
    monkeypatch.setattr(dao, "_lock_application", lambda *args: row)
    response = _post(dao, actor, StubSession([]), "/api/m5/subsidy/applications/1/audit",
                     {"action": "通过"})
    assert response.status_code == 403


def test_three_stage_approval_then_payment(monkeypatch):
    from persistence_python import member5_dao
    dao = member5_dao.Member5DAO()
    row = _pay_obj(audit_status="待社区初审", current_auditor_id=None)
    session = StubSession([])
    session.flush = lambda: None
    session.scalar = lambda stmt: "2026-12-18"
    monkeypatch.setattr(dao, "_lock_application", lambda *args: row)
    monkeypatch.setattr(dao.applications, "required", lambda *args: row)
    calls = []

    def advance(session, procedure, **params):
        assert procedure == "usp_M5_AuditAdvance"
        assert params["before_status"] == row.audit_status
        calls.append((params["audit_node"], params["auditor_id"], params["after_status"]))
        row.audit_status = params["after_status"]

    monkeypatch.setattr(member5_dao, "call_procedure", advance)
    path = "/api/m5/subsidy/applications/1/"
    for uid, role in enumerate(("COMMUNITY_ADMIN", "STREET_SUPERVISOR", "CIVIL_SUPERVISOR"), 101):
        actor = Principal(uid, "reviewer", role, audit_org="测试单位")
        if uid == 103:
            row.current_auditor_id = uid
        response = _post(dao, actor, session, path + "audit", {"action": "通过"})
        assert response.status_code == 200, response.text
    assert calls == [("社区初审", 101, "街道复审中"), ("街道复审", 102, "民政终审中"),
                     ("民政终审", 103, "审核通过")]
    response = _post(dao, actor, session, path + "payment", {"voucher_no": "V001"})
    assert response.status_code == 200, response.text
    assert (row.pay_status, row.pay_voucher_no) == ("已拨付", "V001")
