"""Exercise the HTTP, service and DAO chain with offline data and procedure doubles."""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.module_index import available_providers
from backend.runtime import Runtime
from persistence_python import member2_dao
from persistence_python.base_dao import BaseDAO
from persistence_python.errors import AccessDenied
from persistence_python.permissions.types import Principal


ADMIN = Principal(1, "community", "COMMUNITY_ADMIN")
WORKER = Principal(2, "worker", "CAREGIVER", caregiver_id=31)
ELDER = Principal(3, "elder", "ELDER", elder_id=11)
FAMILY = Principal(4, "family", "FAMILY", elder_id=11)
MOVE = {"dispatch_id": 8, "caregiver_id": 32, "reason": "原护工请假"}
CASES = [("reassign", ADMIN, MOVE), ("reject", WORKER, {"dispatch_id": 8}),
         ("withdraw", ADMIN, {"dispatch_id": 8}), ("cancel", FAMILY, {})]


@pytest.fixture
def flow(monkeypatch):
    state = SimpleNamespace(actor=ADMIN, order="待接单", active="待接单", work=False,
                            events=[], denied=None, assigned_to=31, procedure=Mock())

    @contextmanager
    def transaction():
        try:
            yield object()
        except Exception:
            state.events.append("rollback")
            raise
        else:
            state.events.append("commit")

    def required(self, session, pk, actor):
        state.events.append(self.table)
        if self.table == state.denied:
            raise AccessDenied("private")
        return SimpleNamespace(order_status=state.order, order_id=7, caregiver_id=state.assigned_to)

    def active(self, session, actor, order_id):
        state.events.append("active")
        if state.active:
            return SimpleNamespace(dispatch_status=state.active, dispatch_id=8)

    monkeypatch.setattr(BaseDAO, "required", required)
    monkeypatch.setattr(member2_dao.Member2DAO, "active_dispatch", active)
    monkeypatch.setattr(member2_dao.Member2DAO, "dispatch_has_work", lambda *args: state.work)
    monkeypatch.setattr(member2_dao, "call_procedure", state.procedure)
    runtime = Runtime(SimpleNamespace(session=transaction, close=lambda: None),
                      SimpleNamespace(resolve=lambda session, token: state.actor))
    app = create_app(Settings(profile="test", enabled_modules=("m2",)),
                     runtime_factory=lambda: runtime, router_providers=(available_providers()["m2"],))
    with TestClient(app, raise_server_exceptions=False) as client:
        def post(action, body, auth=True):
            return client.post("/api/m2/orders/7/" + action, json=body,
                               headers={"Authorization": "Bearer test"} if auth else {})
        state.post = post
        yield state


@pytest.mark.parametrize("action,actor,body", CASES)
def test_changes_reach_procedure_and_commit(flow, action, actor, body):
    flow.actor = actor
    result = 91 if action == "reassign" else 8
    flow.procedure.return_value = SimpleNamespace(outputs={"DispatchID": result})
    response = flow.post(action, body)
    assert response.status_code == 200
    assert response.json()["data"] == ({"order_id": 7} if action == "cancel" else
                                      {"order_id": 7, "dispatch_id": result})
    flow.procedure.assert_called_once()
    call = flow.procedure.call_args
    assert call.args[1] == "usp_M2_OrderAction"
    assert call.kwargs == dict(OrderID=7, Action=action.upper(), DispatchID=body.get("dispatch_id"),
                               CaregiverID=body.get("caregiver_id"), Reason=body.get("reason"),
                               Confirmed=False, ServiceRecord=None)
    assert flow.events[-1] == "commit"


@pytest.mark.parametrize("action,actor,body", CASES)
def test_denied_before_data_access(flow, action, actor, body):
    assert flow.post(action, body, auth=False).status_code == 401
    flow.actor = WORKER if action != "reject" else ADMIN
    assert flow.post(action, body).status_code == 403
    assert "service_order" not in flow.events
    flow.procedure.assert_not_called()


@pytest.mark.parametrize("action,actor,body", CASES)
@pytest.mark.parametrize("condition", ["scope", "work", "started", "write_failure"])
def test_failed_changes_roll_back(flow, action, actor, body, condition):
    flow.actor = actor
    if condition == "scope":
        flow.denied = "service_order"
    elif condition == "work":
        flow.work = True
    elif condition == "started":
        flow.order = "服务中"
    else:
        flow.procedure.side_effect = RuntimeError("private")
    response = flow.post(action, body)
    assert response.status_code == {"scope": 403, "write_failure": 500}.get(condition, 409)
    if response.status_code == 409:
        assert response.json()["details"] == {"reason_code": "M2_ORDER_STATE"}
    assert "private" not in response.text
    assert flow.procedure.call_count == int(condition == "write_failure")
    assert flow.events[-1] == "rollback" and "commit" not in flow.events


@pytest.mark.parametrize("action,actor,body", CASES[:3])
def test_stale_dispatch(flow, action, actor, body):
    flow.actor = actor
    assert flow.post(action, {**body, "dispatch_id": 99}).status_code == 409
    flow.procedure.assert_not_called()


@pytest.mark.parametrize("action,actor,body", CASES)
def test_already_accepted(flow, action, actor, body):
    flow.actor, flow.order, flow.active = actor, "待服务", "已接单"
    flow.procedure.return_value = SimpleNamespace(outputs={"DispatchID": 8})
    assert flow.post(action, body).status_code == (409 if action == "reject" else 200)


@pytest.mark.parametrize("actor", [ELDER, FAMILY, ADMIN])
def test_cancel_before_dispatch(flow, actor):
    flow.actor, flow.order, flow.active = actor, "待派单", None
    flow.procedure.return_value = SimpleNamespace(outputs={"DispatchID": None})
    response = flow.post("cancel", {"reason": "预约变更"})
    assert response.json()["data"] == {"order_id": 7}
    assert flow.procedure.call_args.kwargs["Reason"] == "预约变更"


def test_reject_other_workers_dispatch(flow):
    flow.actor, flow.assigned_to = WORKER, 32
    assert flow.post("reject", {"dispatch_id": 8}).status_code == 403
    flow.procedure.assert_not_called()


@pytest.mark.parametrize("action,body", [
    ("reassign", {"dispatch_id": 8, "caregiver_id": 32}),
    ("reassign", {**MOVE, "reason": "  "}), ("reassign", {**MOVE, "reason": "改" * 201}),
    ("reassign", {**MOVE, "reason": "😀" * 101}), ("reassign", {**MOVE, "caregiver_id": True}),
    ("withdraw", {}), ("withdraw", {"dispatch_id": 0}), ("cancel", {"dispatch_id": 8}),
    ("cancel", {"reason": "x" * 256}), ("reject", {"dispatch_id": 8, "caregiver_id": 33}),
])
def test_invalid_changes(flow, action, body):
    flow.actor = WORKER if action == "reject" else ADMIN
    assert flow.post(action, body).status_code == 422
    flow.procedure.assert_not_called()


@pytest.mark.parametrize("actor,visible", [(ADMIN, True), (WORKER, True), (ELDER, False),
                                           (FAMILY, False)])
def test_order_details_only_return_scoped_dispatch_to_operators(monkeypatch, actor, visible):
    from backend.modules.m2 import repository

    dao = Mock()
    dao.order_details.return_value = {"order_id": 7, "total_amount": 20}
    dao.active_dispatch.return_value = SimpleNamespace(dispatch_id=8)
    monkeypatch.setattr(repository, "Member2DAO", lambda: dao)
    monkeypatch.setattr(repository, "_tables", lambda: (None, None, None))
    monkeypatch.setattr(repository.read_adapter, "build_detail_supplement_stmt", lambda *args: None)
    session = Mock()
    session.execute.return_value.mappings.return_value.one_or_none.return_value = None
    detail = repository.M2OrderRepository().detail(session, actor, 7)
    if visible:
        dao.active_dispatch.assert_called_once_with(session, actor, 7)
        assert detail["dispatch_id"] == 8
    else:
        dao.active_dispatch.assert_not_called()
        assert "dispatch_id" not in detail


def test_work_check_keeps_dispatch_scope_and_matches_both_ids(monkeypatch):
    from sqlalchemy import column, select, table
    from sqlalchemy.dialects import mssql

    dispatch = table("dispatch_record", column("dispatch_id"), column("order_id"),
                     column("caregiver_id"))
    work = table("work_record", column("dispatch_id"))
    monkeypatch.setattr(member2_dao, "DispatchRecord", dispatch.c)
    monkeypatch.setattr(member2_dao, "WorkRecord", work.c)
    dao = member2_dao.Member2DAO()
    monkeypatch.setattr(dao.dispatches, "_query", lambda actor: select(dispatch).where(
        dispatch.c.caregiver_id == actor.caregiver_id))
    session = Mock()
    session.scalars.return_value.first.return_value = None
    assert not dao.dispatch_has_work(session, WORKER, 7, 8)
    stmt = session.scalars.call_args.args[0]
    sql = str(stmt.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "dispatch_record.caregiver_id = 31" in sql
    assert "dispatch_record.order_id = 7" in sql
    assert "dispatch_record.dispatch_id = 8" in sql
    assert "dispatch_record.dispatch_id IN (SELECT work_record.dispatch_id" in sql
