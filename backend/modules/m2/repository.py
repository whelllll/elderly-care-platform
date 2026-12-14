"""M2 订单只读仓储：语句、执行、DTO 组装集中一处。

生产路径使用反射后的真实表；HTTP 测试通过
``app.dependency_overrides[get_order_repository]`` 注入替身，不触碰数据库。
所有查询都带 ``predicate`` DataScope；序列化阶段再按角色收敛敏感字段。
"""
from sqlalchemy import func, select
from persistence_python.permissions.data_scope import predicate
from . import read_adapter, serializers
from .schemas import OrderListParams, ServiceItemParams
from persistence_python.member2_dao import Member2DAO


def _tables():
    """真实表对象；必须在 ``Database.initialize()`` 反射之后使用。"""
    from persistence_python.models import TABLE_MODELS
    return (TABLE_MODELS["service_order"].__table__,
            TABLE_MODELS["elder_profile"].__table__,
            TABLE_MODELS["service_item"].__table__)


class M2OrderRepository:
    """订单只读访问；调用方已通过 RBAC，内部仍强制 DataScope。"""

    def service_items(self, session, actor, params: ServiceItemParams):
        _, _, items = _tables()
        c = items.c
        filters = (predicate("service_item", c, actor), c.status == params.status)
        total = session.scalar(select(func.count()).select_from(items).where(*filters))
        query = (select(c.service_id, c.service_name, c.service_type, c.price, c.duration,
                        c.description, c.status, c.charge_unit, c.is_subsidizable)
                 .where(*filters).order_by(c.service_id)
                 .offset((params.page - 1) * params.page_size).limit(params.page_size))
        rows = session.execute(query).mappings()
        return [{**row, "price": format(row["price"], ".2f")} for row in rows], total

    def list_page(self, session, actor, params: OrderListParams) -> tuple[list[dict], int]:
        order_t, elder_t, item_t = _tables()
        count_stmt = read_adapter.build_count_stmt(order_t, actor, status=params.order_status)
        list_stmt = read_adapter.build_list_stmt(
            order_t, elder_t, item_t, actor,
            page=params.page, page_size=params.page_size, status=params.order_status)
        total = int(session.scalar(count_stmt) or 0)
        rows = session.execute(list_stmt).mappings().all()
        reveal = serializers.can_view_sensitive(actor)
        return [serializers.list_item(row, reveal_sensitive=reveal) for row in rows], total

    def detail(self, session, actor, order_id: int) -> dict:
        dao = Member2DAO()
        # ① 复用既有实现：orders.required() 统一处理不存在/越权（403）。
        view_row = dao.order_details(session, actor, order_id)
        # ② 只补视图没有的 elder_name / remark；范围已在 ① 校验。
        order_t, elder_t, _ = _tables()
        supplement = session.execute(
            read_adapter.build_detail_supplement_stmt(order_t, elder_t, order_id)
        ).mappings().one_or_none()
        dto = serializers.detail(view_row, supplement,
                                 reveal_sensitive=serializers.can_view_sensitive(actor))
        if actor.role_code in {"COMMUNITY_ADMIN", "CAREGIVER"}:
            active = dao.active_dispatch(session, actor, order_id)
            dto["dispatch_id"] = active.dispatch_id if active else None
        return dto

    def order_count(self, session, actor) -> int:
        order_t, _, _ = _tables()
        return int(session.scalar(read_adapter.build_count_stmt(order_t, actor,
                                                                status=None)) or 0)


_DEFAULT_REPOSITORY = M2OrderRepository()


def get_order_repository() -> M2OrderRepository:
    return _DEFAULT_REPOSITORY


__all__ = ["M2OrderRepository", "get_order_repository"]
