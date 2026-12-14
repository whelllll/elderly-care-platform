"""成员2：状态流转一律经过正式存储过程，复用整改共同锁及原子校验。"""
from sqlalchemy import select, text

from .base_dao import BaseDAO
from .errors import AccessDenied
from .models import DispatchRecord, WorkRecord
from .permissions import require
from .procedures import call_procedure
from .order_validation import validate_order, validate_action


class Member2DAO:
    items = BaseDAO("service_item")
    orders = BaseDAO("service_order")
    dispatches = BaseDAO("dispatch_record")

    def create_order(self, session, actor, *, elder_id, service_id, appointment_time, service_address,
                     latitude=None, longitude=None, radius_m=None, remark=None, order_channel="电话"):
        require(actor, "order:create")
        validate_order(elder_id=elder_id, service_id=service_id, appointment_time=appointment_time,
                       service_address=service_address, latitude=latitude, longitude=longitude,
                       radius_m=radius_m, remark=remark, order_channel=order_channel)
        BaseDAO("elder_profile").required(session, elder_id, actor)
        self.items.required(session, service_id, actor)
        return call_procedure(session, "usp_M2_CreateOrder", ElderID=elder_id, ServiceID=service_id,
                              AppointmentTime=appointment_time, ServiceAddress=service_address,
                              Latitude=latitude, Longitude=longitude, RadiusM=radius_m, Remark=remark,
                              OrderChannel=order_channel).outputs["OrderID"]

    def action(self, session, actor, order_id, action, *, caregiver_id=None, dispatch_id=None,
               reason=None, confirmed=False, service_record=None):
        require(actor, "order:" + action.lower() if isinstance(action, str) else "order:unknown")
        validate_action(order_id, action, caregiver_id, dispatch_id, reason, confirmed, service_record)
        action = action.upper()
        self.orders.required(session, order_id, actor)
        if action in {"DISPATCH", "REASSIGN"}:
            BaseDAO("caregiver").required(session, caregiver_id, actor)
        if action in {"REASSIGN", "ACCEPT", "REJECT", "WITHDRAW", "START", "COMPLETE"}:
            dispatch = self.dispatches.required(session, dispatch_id, actor)
            if dispatch.order_id != order_id:
                raise AccessDenied("派单不属于该订单。")
            if actor.role_code == "CAREGIVER" and dispatch.caregiver_id != actor.caregiver_id:
                raise AccessDenied("只能操作分配给自己的派单。")
        return call_procedure(session, "usp_M2_OrderAction", OrderID=order_id, Action=action,
                              CaregiverID=caregiver_id, DispatchID=dispatch_id, Reason=reason,
                              Confirmed=confirmed, ServiceRecord=service_record).outputs["DispatchID"]

    def order_state(self, session, actor, order_id):
        """按主键读取订单并完成 DataScope；不存在与越权统一 AccessDenied。"""
        return self.orders.required(session, order_id, actor)

    def active_dispatch(self, session, actor, order_id):
        """当前有效派单（待接单/已接单），同样走 DataScope 谓词。"""
        stmt = (self.dispatches._query(actor)
                .where(DispatchRecord.order_id == order_id,
                       DispatchRecord.dispatch_status.in_(("待接单", "已接单"))))
        return session.scalars(stmt).first()

    def dispatch_has_work(self, session, actor, order_id, dispatch_id):
        """仅判断范围内的派单是否已产生工时，不返回工时内容。"""
        stmt = self.dispatches._query(actor).where(
            DispatchRecord.order_id == order_id, DispatchRecord.dispatch_id == dispatch_id,
            DispatchRecord.dispatch_id.in_(select(WorkRecord.dispatch_id)))
        return session.scalars(stmt.limit(1)).first() is not None

    def dispatch_order(self, session, actor, order_id, caregiver_id, *, reason=None):
        return self.action(session, actor, order_id, "DISPATCH",
                           caregiver_id=caregiver_id, reason=reason)

    def accept_order(self, session, actor, order_id, dispatch_id):
        return self.action(session, actor, order_id, "ACCEPT", dispatch_id=dispatch_id)

    def check_fence(self, session, actor, order_id, location):
        self.orders.required(session, order_id, actor)
        return call_procedure(session, "usp_M2_CheckFence", OrderID=order_id, Location=location).outputs

    def order_details(self, session, actor, order_id):
        self.orders.required(session, order_id, actor)
        return session.execute(text("SELECT * FROM dbo.vw_M2_OrderDetails WHERE order_id=:pk"),
                               {"pk": order_id}).mappings().one()

    def blocked_scope(self, session, actor, caregiver_id):
        """展示正式限制视图；真正派单仍由过程在共同锁内重新检查。"""
        caregiver = BaseDAO("caregiver").required(session, caregiver_id, actor)
        return {
            "caregiver": list(session.execute(text("SELECT * FROM dbo.vw_M5_CaregiverBlocked WHERE caregiver_id=:pk"),
                                               {"pk": caregiver_id}).mappings()),
            "org": list(session.execute(text("SELECT * FROM dbo.vw_M5_OrgBlocked WHERE org_id=:pk"),
                                         {"pk": caregiver.org_id}).mappings()),
        }
