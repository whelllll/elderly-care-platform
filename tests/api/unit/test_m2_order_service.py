"""M2 订单服务：RBAC/DataScope → 受控预检 → DAO 的离线单元测试。

不执行 SQL；DAO 与 BaseDAO.required 用替身，验证顺序、状态判断和参数映射。
"""
from datetime import datetime
from types import SimpleNamespace

import pytest

from backend.conflicts import BusinessConflict
from backend.modules.m2.service import M2_CONFLICT_POLICY, M2OrderService
from persistence_python.base_dao import BaseDAO
from persistence_python.errors import AccessDenied
from persistence_python.permissions.types import Principal

ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
CAREGIVER = Principal(102, "caregiver", "CAREGIVER", caregiver_id=31)


class FakeDAO:
    def __init__(self, *, order=None, active=None, create_result=77):
        self.order = order
        self.active = active
        self.create_result = create_result
        self.calls = []
        self.items = SimpleNamespace(
            required=lambda session, pk, actor: SimpleNamespace(status="上架"))

    def create_order(self, session, actor, **kwargs):
        self.calls.append(("create_order", kwargs))
        return self.create_result

    def order_state(self, session, actor, order_id):
        self.calls.append(("order_state", order_id))
        return self.order

    def active_dispatch(self, session, actor, order_id):
        self.calls.append(("active_dispatch", order_id))
        return self.active

    def dispatch_order(self, session, actor, order_id, caregiver_id, *, reason=None):
        self.calls.append(("dispatch_order", order_id, caregiver_id, reason))
        return 501

    def accept_order(self, session, actor, order_id, dispatch_id):
        self.calls.append(("accept_order", order_id, dispatch_id))
        return dispatch_id

    def action(self, session, actor, order_id, action, **kwargs):
        self.calls.append(("action", order_id, action, kwargs))
        return kwargs.get("dispatch_id")


def _service(dao):
    return M2OrderService(dao=dao)


def _create_kwargs():
    return dict(elder_id=11, service_id=12,
                appointment_time=datetime(2030, 1, 5, 9, 0),
                service_address="A社区-1号楼", latitude=None, longitude=None,
                radius_m=None, remark="备注", order_channel="社区代下单")


def _order(status):
    return SimpleNamespace(order_status=status)


def _dispatch(status="待接单", dispatch_id=8):
    return SimpleNamespace(dispatch_id=dispatch_id, dispatch_status=status)


def _elder(community="A社区"):
    return SimpleNamespace(community_name=community)


# ---------------------------------------------------------------- create
def test_create_maps_fields_to_dao(monkeypatch):
    monkeypatch.setattr(BaseDAO, "required",
                        lambda self, session, pk, actor: _elder())
    dao = FakeDAO()
    result = _service(dao).create_order(object(), ADMIN, **_create_kwargs())
    assert result == 77
    method, kwargs = dao.calls[-1]
    assert method == "create_order"
    assert kwargs["elder_id"] == 11
    assert kwargs["service_id"] == 12
    assert kwargs["service_address"] == "A社区-1号楼"


def test_create_unavailable_item_is_controlled_conflict(monkeypatch):
    monkeypatch.setattr(BaseDAO, "required",
                        lambda self, session, pk, actor: _elder())
    dao = FakeDAO()
    dao.items = SimpleNamespace(
        required=lambda session, pk, actor: SimpleNamespace(status="下架"))
    with pytest.raises(BusinessConflict) as exc:
        _service(dao).create_order(object(), ADMIN, **_create_kwargs())
    assert BusinessConflict.safe_details(exc.value) == {"reason_code": "M2_ITEM_UNAVAILABLE"}
    assert not any(call[0] == "create_order" for call in dao.calls)


def test_create_community_mismatch_is_value_error(monkeypatch):
    monkeypatch.setattr(BaseDAO, "required",
                        lambda self, session, pk, actor: _elder("A社区"))
    dao = FakeDAO()
    with pytest.raises(ValueError):
        _service(dao).create_order(object(), ADMIN, **{**_create_kwargs(),
                                                       "service_address": "B社区-1号楼"})
    assert not any(call[0] == "create_order" for call in dao.calls)


def test_create_scope_denied_propagates_before_dao(monkeypatch):
    def denied(self, session, pk, actor):
        raise AccessDenied("范围外")

    monkeypatch.setattr(BaseDAO, "required", denied)
    dao = FakeDAO()
    with pytest.raises(AccessDenied):
        _service(dao).create_order(object(), ADMIN, **_create_kwargs())
    assert not any(call[0] == "create_order" for call in dao.calls)


# ---------------------------------------------------------------- dispatch
def test_dispatch_denies_role_before_any_dao_read():
    dao = FakeDAO(order=_order("待派单"), active=None)
    with pytest.raises(AccessDenied):
        _service(dao).dispatch(object(), Principal(1, "org", "ORG_MANAGER", org_id=1), 7, 31)
    assert dao.calls == []


def test_dispatch_scope_denied_before_active_dispatch_query():
    class DeniedDAO(FakeDAO):
        def order_state(self, session, actor, order_id):
            self.calls.append(("order_state", order_id))
            raise AccessDenied("范围外")

    dao = DeniedDAO(order=_order("待派单"), active=None)
    with pytest.raises(AccessDenied):
        _service(dao).dispatch(object(), ADMIN, 7, 31)
    assert [call[0] for call in dao.calls] == ["order_state"]


def test_dispatch_success(monkeypatch):
    dao = FakeDAO(order=_order("待派单"), active=None)
    result = _service(dao).dispatch(object(), ADMIN, 7, 31, reason="首次")
    assert result == 501
    assert ("dispatch_order", 7, 31, "首次") in dao.calls


@pytest.mark.parametrize("order_status,active", [
    ("待接单", None),
    ("待派单", _dispatch()),
])
def test_dispatch_wrong_state_is_conflict(order_status, active):
    dao = FakeDAO(order=_order(order_status), active=active)
    with pytest.raises(BusinessConflict):
        _service(dao).dispatch(object(), ADMIN, 7, 31)
    assert not any(call[0] == "dispatch_order" for call in dao.calls)


# ---------------------------------------------------------------- accept
def test_accept_success():
    dao = FakeDAO(order=_order("待接单"), active=_dispatch("待接单", 8))
    assert _service(dao).accept(object(), CAREGIVER, 7, 8) == 8
    assert ("accept_order", 7, 8) in dao.calls


def test_accept_mismatched_dispatch_is_conflict():
    dao = FakeDAO(order=_order("待接单"), active=_dispatch("待接单", 9))
    with pytest.raises(BusinessConflict):
        _service(dao).accept(object(), CAREGIVER, 7, 8)
    assert not any(call[0] == "accept_order" for call in dao.calls)


# ---------------------------------------------------------------- start
def test_start_requires_waiting_service_and_accepted_dispatch():
    dao = FakeDAO(order=_order("待服务"), active=_dispatch("已接单", 8))
    assert _service(dao).start(object(), CAREGIVER, 7, 8) == 8
    assert ("action", 7, "START", {"dispatch_id": 8}) in dao.calls


@pytest.mark.parametrize("order_status,active_status", [
    ("待接单", "已接单"),
    ("待服务", "待接单"),
])
def test_start_wrong_state_is_conflict(order_status, active_status):
    dao = FakeDAO(order=_order(order_status), active=_dispatch(active_status, 8))
    with pytest.raises(BusinessConflict):
        _service(dao).start(object(), CAREGIVER, 7, 8)
    assert not any(call[0] == "action" for call in dao.calls)


# ---------------------------------------------------------------- complete
def test_complete_success():
    dao = FakeDAO(order=_order("服务中"), active=_dispatch("已接单", 8))
    assert _service(dao).complete(object(), CAREGIVER, 7, 8,
                                  confirmed=True, service_record="已完成") == 8
    assert ("action", 7, "COMPLETE", {"dispatch_id": 8, "confirmed": True,
                                      "service_record": "已完成"}) in dao.calls


def test_complete_without_confirmation_is_conflict():
    dao = FakeDAO(order=_order("服务中"), active=_dispatch("已接单", 8))
    with pytest.raises(BusinessConflict):
        _service(dao).complete(object(), CAREGIVER, 7, 8,
                               confirmed=False, service_record="已完成")
    assert not any(call[0] == "action" for call in dao.calls)


def test_complete_with_blank_record_is_value_error():
    dao = FakeDAO(order=_order("服务中"), active=_dispatch("已接单", 8))
    with pytest.raises(ValueError):
        _service(dao).complete(object(), CAREGIVER, 7, 8,
                               confirmed=True, service_record="   ")
    assert not any(call[0] == "action" for call in dao.calls)


def test_complete_wrong_order_state_is_conflict():
    dao = FakeDAO(order=_order("待服务"), active=_dispatch("已接单", 8))
    with pytest.raises(BusinessConflict):
        _service(dao).complete(object(), CAREGIVER, 7, 8,
                               confirmed=True, service_record="已完成")
    assert not any(call[0] == "action" for call in dao.calls)
