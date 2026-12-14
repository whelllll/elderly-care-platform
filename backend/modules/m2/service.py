"""M2 订单生命周期服务：RBAC → DataScope → 受控预检 → 既有 DAO/存储过程。

设计边界
--------
* RBAC 与 DataScope 在所有业务对象查询之前完成：
  - ``require()`` 先做动作授权；
  - ``Member2DAO.order_state`` / ``active_dispatch`` 走既有 ``BaseDAO`` 范围谓词；
* 409 只用于**已完成权限/范围校验后**的已知状态冲突（``BusinessConflict``）；
  未知数据库异常仍按公共策略脱敏 500，不按 SQL 错误号全局映射；
* 真正的状态机、并发锁、M5 限制、M3 工时条件仍由 ``usp_M2_OrderAction`` 裁决，
  本层预检不能替代数据库约束；
* 不新增 SQL、不改存储过程、不伪造 DAO 方法。
"""
from datetime import datetime

from ...conflicts import BusinessConflict, ConflictPolicy
from persistence_python.base_dao import BaseDAO
from persistence_python.member2_dao import Member2DAO
from persistence_python.order_validation import validate_action, validate_order
from persistence_python.permissions.guards import require

#: E2-A 受控冲突策略：只披露原因码，不披露订单/派单 ID。
M2_CONFLICT_POLICY = ConflictPolicy(
    module_prefix="M2",
    reasons=frozenset({"M2_ORDER_STATE", "M2_ITEM_UNAVAILABLE"}),
)

ACTIVE_DISPATCH_STATES = ("待接单", "已接单")


def _conflict(reason_code: str):
    raise BusinessConflict(reason_code=reason_code, policy=M2_CONFLICT_POLICY)


class M2OrderService:
    """订单创建与主生命周期动作。"""

    def __init__(self, dao: Member2DAO | None = None):
        self.dao = dao or Member2DAO()

    # ------------------------------------------------------------ 创建
    def create_order(self, session, actor, *, elder_id, service_id, appointment_time,
                     service_address, latitude=None, longitude=None, radius_m=None,
                     remark=None, order_channel="电话"):
        require(actor, "order:create")
        # 参数预检放在授权之后、对象查询之前；不产生业务对象存在性差异。
        validate_order(elder_id=elder_id, service_id=service_id,
                       appointment_time=appointment_time, service_address=service_address,
                       latitude=latitude, longitude=longitude, radius_m=radius_m,
                       remark=remark, order_channel=order_channel)
        elder = BaseDAO("elder_profile").required(session, elder_id, actor)
        item = self.dao.items.required(session, service_id, actor)
        if item.status != "上架":
            _conflict("M2_ITEM_UNAVAILABLE")
        community = service_address.partition("-")[0]
        if elder.community_name != community:
            raise ValueError("服务地址与老人档案所属社区不一致。")
        if appointment_time < datetime.now():
            raise ValueError("预约时间不能早于下单时间。")
        return self.dao.create_order(
            session, actor, elder_id=elder_id, service_id=service_id,
            appointment_time=appointment_time, service_address=service_address,
            latitude=latitude, longitude=longitude, radius_m=radius_m,
            remark=remark, order_channel=order_channel)

    # ------------------------------------------------------------ 派单
    def dispatch(self, session, actor, order_id, caregiver_id, reason=None):
        require(actor, "order:dispatch")
        order = self.dao.order_state(session, actor, order_id)
        active = self.dao.active_dispatch(session, actor, order_id)
        if order.order_status != "待派单" or active is not None:
            _conflict("M2_ORDER_STATE")
        return self.dao.dispatch_order(session, actor, order_id, caregiver_id, reason=reason)

    def change_assignment(self, session, actor, order_id, action, *, dispatch_id=None,
                          caregiver_id=None, reason=None):
        """操作名由路由固定。数据库过程会在锁内再次检查派单和工时。"""
        if action not in {"REASSIGN", "REJECT", "WITHDRAW", "CANCEL"}:
            raise ValueError("未知派单变更")
        require(actor, "order:" + action.lower())
        validate_action(order_id, action, caregiver_id, dispatch_id, reason, False, None)
        order = self.dao.order_state(session, actor, order_id)
        if action == "REASSIGN":
            BaseDAO("caregiver").required(session, caregiver_id, actor)
        active = self.dao.active_dispatch(session, actor, order_id)
        if action == "CANCEL" and order.order_status == "待派单":
            if active is not None:
                _conflict("M2_ORDER_STATE")
        else:
            expected = {"待接单": "待接单", "待服务": "已接单"}.get(order.order_status)
            if (not expected or active is None or active.dispatch_status != expected
                    or (action == "REJECT" and expected != "待接单")
                    or (action != "CANCEL" and active.dispatch_id != dispatch_id)):
                _conflict("M2_ORDER_STATE")
            if self.dao.dispatch_has_work(session, actor, order_id, active.dispatch_id):
                _conflict("M2_ORDER_STATE")
        return self.dao.action(session, actor, order_id, action, dispatch_id=dispatch_id,
                               caregiver_id=caregiver_id, reason=reason)

    # ------------------------------------------------------------ 接单
    def accept(self, session, actor, order_id, dispatch_id):
        require(actor, "order:accept")
        order = self.dao.order_state(session, actor, order_id)
        active = self.dao.active_dispatch(session, actor, order_id)
        if (order.order_status != "待接单" or active is None
                or active.dispatch_id != dispatch_id or active.dispatch_status != "待接单"):
            _conflict("M2_ORDER_STATE")
        return self.dao.accept_order(session, actor, order_id, dispatch_id)

    # ------------------------------------------------------------ 开始服务
    def start(self, session, actor, order_id, dispatch_id):
        require(actor, "order:start")
        order = self.dao.order_state(session, actor, order_id)
        active = self.dao.active_dispatch(session, actor, order_id)
        if (order.order_status != "待服务" or active is None
                or active.dispatch_id != dispatch_id or active.dispatch_status != "已接单"):
            _conflict("M2_ORDER_STATE")
        return self.dao.action(session, actor, order_id, "START", dispatch_id=dispatch_id)

    # ------------------------------------------------------------ 完成订单
    def complete(self, session, actor, order_id, dispatch_id, *, confirmed, service_record):
        require(actor, "order:complete")
        order = self.dao.order_state(session, actor, order_id)
        active = self.dao.active_dispatch(session, actor, order_id)
        if (order.order_status != "服务中" or active is None
                or active.dispatch_id != dispatch_id or active.dispatch_status != "已接单"):
            _conflict("M2_ORDER_STATE")
        if not confirmed:
            _conflict("M2_ORDER_STATE")
        if not service_record.strip():
            raise ValueError("完成订单前必须填写实际服务记录。")
        return self.dao.action(session, actor, order_id, "COMPLETE",
                               dispatch_id=dispatch_id, confirmed=True,
                               service_record=service_record)
