"""Reason便捷入口契约；单元测试不连接SQL Server，real用例使用显式独立库。"""
import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from . import member2_dao, order_batch
from .base_dao import BaseDAO
from .errors import AccessDenied
from .member2_dao import Member2DAO
from .permissions import Principal


VALID_REASONS = [None, "", " ", "M3T2030联调专用", "中" * 255, "😀" * 127 + "中"]
INVALID_REASONS = [123, False, [], "中" * 256, "😀" * 128]


@pytest.fixture
def dispatch_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(BaseDAO, "required", lambda *_: SimpleNamespace())

    def procedure(session, name, **values):
        calls.append((name, values))
        return SimpleNamespace(outputs={"DispatchID": 902})

    monkeypatch.setattr(member2_dao, "call_procedure", procedure)
    return calls


@pytest.mark.parametrize("reason", VALID_REASONS)
def test_dispatch_reason_reaches_existing_procedure(dispatch_calls, reason):
    actor = Principal(1, "community", "COMMUNITY_ADMIN")
    assert Member2DAO().dispatch_order(None, actor, 501, 703, reason=reason) == 902
    assert dispatch_calls == [("usp_M2_OrderAction", dict(OrderID=501, Action="DISPATCH",
        CaregiverID=703, DispatchID=None, Reason=reason, Confirmed=False, ServiceRecord=None))]


def test_dispatch_legacy_call_keeps_null_reason(dispatch_calls):
    Member2DAO().dispatch_order(None, Principal(1, "community", "COMMUNITY_ADMIN"), 501, 703)
    assert dispatch_calls[0][1]["Reason"] is None


@pytest.mark.parametrize("reason", INVALID_REASONS)
def test_dispatch_invalid_reason_stops_before_procedure(dispatch_calls, reason):
    with pytest.raises(ValueError):
        Member2DAO().dispatch_order(None, Principal(1, "community", "COMMUNITY_ADMIN"), 501, 703, reason=reason)
    assert dispatch_calls == []


@pytest.mark.parametrize("role", ["ELDER", "FAMILY", "CAREGIVER", "STREET_SUPERVISOR", "CIVIL_SUPERVISOR"])
def test_reason_cannot_grant_dispatch_permission(dispatch_calls, role):
    with pytest.raises(AccessDenied):
        Member2DAO().dispatch_order(None, Principal(1, "denied", role), 501, 703, reason="M3T2030联调专用")
    assert dispatch_calls == []


def manifest(reason, *, include=True):
    entry = dict(elder_id=1, service_id=2, appointment_time="2030-01-05T08:00:00",
                 service_address="社区-地址", caregiver_id=3, schedule_id=4,
                 caregiver_username="caregiver", password_env="TEST_ONLY")
    if include:
        entry["reason"] = reason
    return dict(batch="REASON_UNIT", orders=[dict(entry) for _ in range(20)])


@pytest.mark.parametrize("reason", VALID_REASONS)
def test_load_manifest_reason_contract(tmp_path, reason):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest(reason), ensure_ascii=False), encoding="utf-8")
    batch = order_batch.load_batch(path)
    assert all(entry["reason"] == reason for entry in batch["orders"])


@pytest.mark.parametrize("reason", INVALID_REASONS)
def test_load_manifest_invalid_reason(tmp_path, reason):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest(reason), ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError):
        order_batch.load_batch(path)


@pytest.mark.parametrize("reason", INVALID_REASONS)
def test_preflight_validates_reason_for_direct_call(reason):
    batch = manifest(reason)
    for entry in batch["orders"]:
        entry["appointment_time"] = datetime.fromisoformat(entry["appointment_time"])

    def scalar(statement, params=None):
        query = str(statement)
        if "COUNT(*)" in query:
            return 0
        if "SYSDATETIME" in query:
            return datetime(2026, 12, 2)
        return 1

    with pytest.raises(ValueError):
        order_batch.preflight(SimpleNamespace(scalar=scalar), Principal(1, "community", "COMMUNITY_ADMIN"), batch)


@pytest.mark.parametrize("include", [True, False], ids=["reason", "legacy"])
@pytest.mark.parametrize("fail_at", [None, 5], ids=["success", "rollback"])
def test_batch_uses_actual_dispatch_action_and_preserves_rollback(monkeypatch, include, fail_at):
    batch = manifest("M3T2030联调专用", include=include)
    for entry in batch["orders"]:
        entry["appointment_time"] = datetime.fromisoformat(entry["appointment_time"])
    actor = Principal(1, "community", "COMMUNITY_ADMIN")
    caregiver = Principal(2, "caregiver", "CAREGIVER", caregiver_id=3)
    calls, orders, dispatches = [], {}, {}
    state = {"rollback": 0}

    def rollback():
        state["rollback"] += 1

    session = SimpleNamespace(scalar=lambda *_: 0, execute=lambda *_: None, rollback=rollback)
    monkeypatch.setattr(order_batch, "preflight", lambda *_: None)

    def required(dao, session, pk, actor):
        if dao.table == "service_order":
            return orders[pk]
        if dao.table == "dispatch_record":
            return dispatches[pk]
        return SimpleNamespace()

    def procedure(session, name, **values):
        calls.append((name, values))
        if name == "usp_M2_CreateOrder":
            oid = len(orders) + 1
            orders[oid] = SimpleNamespace(order_status="待派单")
            return SimpleNamespace(outputs={"OrderID": oid})
        oid = values["OrderID"]
        if values["Action"] == "DISPATCH":
            if fail_at == oid:
                raise RuntimeError("injected dispatch failure")
            dispatches[oid] = SimpleNamespace(order_id=oid, caregiver_id=3, schedule_id=4,
                                             dispatch_status="待接单")
        else:
            orders[oid].order_status = "待服务"
            dispatches[oid].dispatch_status = "已接单"
        return SimpleNamespace(outputs={"DispatchID": oid})

    monkeypatch.setattr(BaseDAO, "required", required)
    monkeypatch.setattr(member2_dao, "call_procedure", procedure)
    if fail_at:
        with pytest.raises(RuntimeError, match="injected"):
            order_batch.execute_batch(session, actor, batch, {"caregiver": caregiver}, b1_b2_accepted=True)
        assert state["rollback"] == 1
    else:
        result = order_batch.execute_batch(session, actor, batch, {"caregiver": caregiver}, b1_b2_accepted=True)
        assert len(result) == 20 and state["rollback"] == 0
    dispatch_calls = [values for name, values in calls if values.get("Action") == "DISPATCH"]
    assert len(dispatch_calls) == (fail_at or 20)
    assert all(values["Reason"] == ("M3T2030联调专用" if include else None) for values in dispatch_calls)
    assert all(values["Remark"] == "M2:BATCH:REASON_UNIT" for name, values in calls if name == "usp_M2_CreateOrder")


@pytest.mark.parametrize("reason", VALID_REASONS)
def test_real_dispatch_reason_is_persisted(session, fixture, reason):
    from .test_business import create_order
    oid = create_order(session, fixture)
    did = Member2DAO().dispatch_order(session, fixture["actors"]["COMMUNITY_ADMIN"], oid,
                                     fixture["caregivers"][0].caregiver_id, reason=reason)
    assert session.scalar(text("SELECT remark FROM dbo.dispatch_record WHERE dispatch_id=:id"), {"id": did}) == reason


@pytest.mark.parametrize("organization", [False, True], ids=["caregiver", "organization"])
def test_real_reason_does_not_bypass_rectification(session, fixture, organization):
    import pyodbc
    from .test_business import create_order, create_rectification
    oid = create_order(session, fixture)
    create_rectification(session, fixture, oid, organization=organization)
    with pytest.raises(pyodbc.Error, match="51121"):
        Member2DAO().dispatch_order(session, fixture["actors"]["COMMUNITY_ADMIN"], oid,
                                   fixture["caregivers"][0].caregiver_id, reason="M3T2030联调专用")


def test_real_batch_reason_and_legacy_are_persisted(session, fixture):
    from .test_member2_delivery import isolated_batch
    batch = isolated_batch(fixture, session)
    for entry in batch["orders"][:10]:
        entry["reason"] = "M3T2030联调专用"
    session.flush()
    result = order_batch.execute_batch(session, fixture["actors"]["COMMUNITY_ADMIN"], batch,
        {fixture["actors"]["CAREGIVER"].username: fixture["actors"]["CAREGIVER"]}, b1_b2_accepted=True)
    assert len(result) == 20
    for index, row in enumerate(result):
        assert session.scalar(text("SELECT remark FROM dbo.dispatch_record WHERE dispatch_id=:id"),
                              {"id": row["dispatch_id"]}) == ("M3T2030联调专用" if index < 10 else None)


def test_real_batch_reason_failure_has_no_partial_dispatches(session, fixture, monkeypatch):
    from .test_member2_delivery import isolated_batch
    batch = isolated_batch(fixture, session)
    for entry in batch["orders"]:
        entry["reason"] = "M3T2030联调专用"
    session.flush()
    original = Member2DAO.accept_order
    created = []

    def fail_fifth(self, session, actor, oid, did):
        created.append((oid, did))
        if len(created) == 5:
            raise ValueError("reason batch fault injection")
        return original(self, session, actor, oid, did)

    monkeypatch.setattr(Member2DAO, "accept_order", fail_fifth)
    with pytest.raises(ValueError, match="fault injection"):
        order_batch.execute_batch(session, fixture["actors"]["COMMUNITY_ADMIN"], batch,
            {fixture["actors"]["CAREGIVER"].username: fixture["actors"]["CAREGIVER"]}, b1_b2_accepted=True)
    assert len(created) == 5
    for oid, did in created:
        assert session.scalar(text("SELECT COUNT(*) FROM dbo.service_order WHERE order_id=:id"), {"id": oid}) == 0
        assert session.scalar(text("SELECT COUNT(*) FROM dbo.dispatch_record WHERE dispatch_id=:id"), {"id": did}) == 0
