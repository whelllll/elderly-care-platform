"""M5 整改创建：Router/DAO 字段名与存储过程形参映射（离线单元测试）。

覆盖两个事实：
1. 数据库/契约字段名是 ``rectify_requirement`` / ``rectify_deadline``，过程形参是
   ``@requirement`` / ``@deadline``；``rectify_scope`` / ``restrict_flag`` 由过程与
   触发器推导，不能透传。
2. ``rectification:create`` 在本轮仍为空集：八角色全部在数据库访问前被拒绝。
"""
from datetime import date
from types import SimpleNamespace

import pytest

from persistence_python import member5_dao as m5
from persistence_python.base_dao import BaseDAO
from persistence_python.errors import AccessDenied
from persistence_python.member5_dao import Member5DAO, map_rectification_create_parameters
from persistence_python.permissions.guards import require
from persistence_python.permissions.roles import ROLES
from persistence_python.permissions.types import Principal

BINDINGS = {
    "ELDER": {"elder_id": 11},
    "FAMILY": {"elder_id": 11},
    "CAREGIVER": {"caregiver_id": 13},
    "ORG_MANAGER": {"org_id": 17},
}


def _actor(role, user_id=101):
    return Principal(user_id, f"user_{role.lower()}", role, **BINDINGS.get(role, {}))


# ---------------------------------------------------------------- 纯映射函数
def test_maps_contract_names_to_procedure_parameters():
    mapped = map_rectification_create_parameters(
        caregiver_id=13, rectify_scope="护工", problem_desc="服务记录缺失",
        rectify_requirement="补齐服务记录并提交佐证",
        rectify_deadline=date(2026, 12, 20), restrict_flag="Y")
    assert mapped == {
        "problem_desc": "服务记录缺失",
        "requirement": "补齐服务记录并提交佐证",
        "deadline": date(2026, 12, 20),
    }
    # 过程没有这两个形参，不能出现在调用参数里。
    assert "rectify_scope" not in mapped and "restrict_flag" not in mapped
    assert "rectify_requirement" not in mapped and "rectify_deadline" not in mapped


@pytest.mark.parametrize("kwargs", [
    # 护工级必须指定护工
    {"caregiver_id": None, "rectify_scope": "护工"},
    # 机构级不能指定护工
    {"caregiver_id": 13, "rectify_scope": "机构"},
    # 枚举外
    {"caregiver_id": 13, "rectify_scope": "机构级"},
])
def test_rejects_scope_mismatch(kwargs):
    with pytest.raises(ValueError):
        map_rectification_create_parameters(**kwargs)


def test_omitted_scope_is_derived_not_passed_through():
    mapped = map_rectification_create_parameters(caregiver_id=None)
    assert mapped == {"problem_desc": None, "requirement": None, "deadline": None}


def test_restrict_flag_is_accepted_but_never_forwarded():
    # 契约字段兼容；值不参与落库，过程固定写 Y。是否移除待组长裁定。
    for value in ("Y", "N", None):
        mapped = map_rectification_create_parameters(
            caregiver_id=None, rectify_scope="机构", restrict_flag=value)
        assert "restrict_flag" not in mapped


# ---------------------------------------------------------------- DAO -> 过程
def test_dao_calls_procedure_with_mapped_parameter_names(monkeypatch):
    captured = {}

    def fake_required(self, session, pk, actor):
        if self.table == "quality_inspection":
            return SimpleNamespace(caregiver_id=13)
        if self.table == "service_org":
            return SimpleNamespace(org_id=17)
        if self.table == "caregiver":
            return SimpleNamespace(org_id=17)
        raise AssertionError(f"unexpected scope lookup: {self.table}")

    def fake_call(session, name, **values):
        captured["name"] = name
        captured["values"] = values
        return SimpleNamespace(outputs={"rectify_id": 9001})

    # 本轮权限为空集；这里仅隔离映射逻辑，不改变生产权限矩阵。
    monkeypatch.setattr(m5, "require", lambda actor, action: None)
    monkeypatch.setattr(BaseDAO, "required", fake_required)
    monkeypatch.setattr(m5, "call_procedure", fake_call)

    result = Member5DAO().create_rectification(
        object(), _actor("CIVIL_SUPERVISOR"), inspection_id=5, org_id=17,
        caregiver_id=13, rectify_scope="护工", problem_desc="问题描述",
        rectify_requirement="整改要求", rectify_deadline=date(2026, 12, 20),
        restrict_flag="Y")

    assert result == 9001
    assert captured["name"] == "usp_M5_CreateRectification"
    assert captured["values"] == {
        "inspection_id": 5, "org_id": 17, "caregiver_id": 13,
        "problem_desc": "问题描述", "requirement": "整改要求",
        "deadline": date(2026, 12, 20),
    }


def test_dao_maps_org_level_without_caregiver(monkeypatch):
    captured = {}

    def fake_required(self, session, pk, actor):
        if self.table == "quality_inspection":
            return SimpleNamespace(caregiver_id=None)
        if self.table == "service_org":
            return SimpleNamespace(org_id=17)
        raise AssertionError(f"unexpected scope lookup: {self.table}")

    def fake_call(session, name, **values):
        captured.update(values)
        return SimpleNamespace(outputs={"rectify_id": 9002})

    monkeypatch.setattr(m5, "require", lambda actor, action: None)
    monkeypatch.setattr(BaseDAO, "required", fake_required)
    monkeypatch.setattr(m5, "call_procedure", fake_call)

    assert Member5DAO().create_rectification(
        object(), _actor("CIVIL_SUPERVISOR"), inspection_id=5, org_id=17,
        caregiver_id=None, rectify_scope="机构", problem_desc="问题",
        rectify_requirement="要求", rectify_deadline=date(2026, 12, 20)) == 9002
    assert captured["caregiver_id"] is None
    assert "rectify_scope" not in captured and "restrict_flag" not in captured


def test_dao_rejects_scope_mismatch_before_procedure(monkeypatch):
    def fake_required(self, session, pk, actor):
        if self.table == "quality_inspection":
            return SimpleNamespace(caregiver_id=13)
        if self.table == "service_org":
            return SimpleNamespace(org_id=17)
        if self.table == "caregiver":
            return SimpleNamespace(org_id=17)
        raise AssertionError(self.table)

    def forbidden_call(*args, **kwargs):
        raise AssertionError("参数不一致时不得落库")

    monkeypatch.setattr(m5, "require", lambda actor, action: None)
    monkeypatch.setattr(BaseDAO, "required", fake_required)
    monkeypatch.setattr(m5, "call_procedure", forbidden_call)

    with pytest.raises(ValueError):
        Member5DAO().create_rectification(
            object(), _actor("CIVIL_SUPERVISOR"), inspection_id=5, org_id=17,
            caregiver_id=13, rectify_scope="机构")


# ---------------------------------------------------------------- DAO 范围守卫顺序
def test_application_scope_guard_runs_rbac_then_elder_then_policy(monkeypatch):
    events = []

    monkeypatch.setattr(m5, "require", lambda actor, action: events.append(("rbac", action)))

    def fake_required(self, session, pk, actor):
        events.append(("scope", self.table, pk))
        return SimpleNamespace()

    monkeypatch.setattr(BaseDAO, "required", fake_required)
    Member5DAO().require_application_create_scope(
        object(), _actor("COMMUNITY_ADMIN"), elder_id=11, policy_id=12)
    assert events == [("rbac", "subsidy:create"),
                      ("scope", "elder_profile", 11),
                      ("scope", "subsidy_policy", 12)]


def test_application_scope_guard_denies_before_any_scope_query(monkeypatch):
    events = []
    monkeypatch.setattr(BaseDAO, "required", lambda *args, **kwargs: events.append("scope"))
    with pytest.raises(AccessDenied):
        Member5DAO().require_application_create_scope(
            object(), _actor("CAREGIVER"), elder_id=11, policy_id=12)
    assert events == []


def test_item_scope_guard_locks_application_then_checks_order(monkeypatch):
    events = []
    dao = Member5DAO()
    monkeypatch.setattr(dao, "_lock_application",
                        lambda session, actor, application_id: events.append(("lock", application_id))
                        or SimpleNamespace())

    def fake_required(self, session, pk, actor):
        events.append(("scope", self.table, pk))
        return SimpleNamespace()

    monkeypatch.setattr(BaseDAO, "required", fake_required)
    dao.require_item_create_scope(object(), _actor("COMMUNITY_ADMIN"), 5, order_id=41)
    assert events == [("lock", 5), ("scope", "service_order", 41)]


def test_item_scope_guard_denies_before_lock_for_unauthorized_role(monkeypatch):
    events = []
    dao = Member5DAO()
    monkeypatch.setattr(dao, "_lock_application",
                        lambda *args, **kwargs: events.append("lock"))
    with pytest.raises(AccessDenied):
        dao.require_item_create_scope(object(), _actor("CAREGIVER"), 5, order_id=41)
    assert events == []


def test_rectification_scope_guard_reads_parent_after_rbac(monkeypatch):
    events = []
    monkeypatch.setattr(m5, "require", lambda actor, action: events.append(("rbac", action)))

    def fake_required(self, session, pk, actor):
        events.append(("scope", self.table, pk))
        return SimpleNamespace()

    monkeypatch.setattr(BaseDAO, "required", fake_required)
    Member5DAO().require_rectification_scope(object(), _actor("ORG_MANAGER"), 7)
    assert events == [("rbac", "rectification:read"),
                      ("scope", "rectification", 7)]


# ---------------------------------------------------------------- 权限保持空集
@pytest.mark.parametrize("role", sorted(ROLES))
def test_rectification_create_is_still_denied_for_every_role(role):
    with pytest.raises(AccessDenied):
        require(_actor(role), "rectification:create")


@pytest.mark.parametrize("role", sorted(ROLES))
def test_dao_denies_before_any_database_access(role):
    class ExplodingSession:
        def __getattr__(self, name):
            raise AssertionError("RBAC 拒绝前不得访问数据库")

    with pytest.raises(AccessDenied):
        Member5DAO().create_rectification(
            ExplodingSession(), _actor(role), inspection_id=1, org_id=2)
