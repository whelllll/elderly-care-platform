"""M5 scope guards and unchanged role restrictions; offline tests."""
from datetime import date
from types import SimpleNamespace

import pytest

from persistence_python import member5_dao as m5
from persistence_python.base_dao import BaseDAO
from persistence_python.errors import AccessDenied
from persistence_python.member5_dao import Member5DAO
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



@pytest.mark.parametrize("action", ["subsidy:pay", "rectification:create"])
@pytest.mark.parametrize("role", sorted(ROLES))
def test_civil_writes(role, action):
    if role == "CIVIL_SUPERVISOR":
        require(_actor(role), action)
        return
    with pytest.raises(AccessDenied):
        require(_actor(role), action)
    with pytest.raises(AccessDenied):
        if action == "subsidy:pay":
            Member5DAO().pay(None, _actor(role), 1, "V1")
        else:
            Member5DAO().create_rectification(None, _actor(role), inspection_id=1, org_id=2)


def test_civil_writes_respect_denied_scope(monkeypatch):
    dao = Member5DAO()
    actor = _actor("CIVIL_SUPERVISOR")

    def outside(*args, **kwargs):
        raise AccessDenied("outside")

    monkeypatch.setattr(dao, "_lock_application", outside)
    monkeypatch.setattr(BaseDAO, "required", outside)
    with pytest.raises(AccessDenied, match="outside"):
        dao.pay(None, actor, 1, "V1")
    with pytest.raises(AccessDenied, match="outside"):
        dao.create_rectification(None, actor, inspection_id=1, org_id=2)
