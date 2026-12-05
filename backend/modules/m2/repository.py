"""M2 只读仓储：把语句、执行、DTO 组装收在一处。

生产路径用真实反射表（``TABLE_MODELS``）；测试通过
``app.dependency_overrides[get_order_repository]`` 注入替身，
不触碰数据库。
"""
from . import read_adapter, serializers
from .schemas import OrderListParams
from persistence_python.member2_dao import Member2DAO


def _tables():
    """真实表对象。必须在 ``Database.initialize()`` 反射之后才可用。"""
    from persistence_python.models import TABLE_MODELS
    return (TABLE_MODELS["service_order"].__table__,
            TABLE_MODELS["elder_profile"].__table__,
            TABLE_MODELS["service_item"].__table__)


class M2OrderRepository:
    """订单只读访问。

    只暴露两个方法，且都要求调用方已通过 RBAC（路由层 ``require()``）。
    仓储内部不重复做角色判断，但**所有查询都带 DataScope 条件**。
    """

    def list_page(self, session, actor, params: OrderListParams) -> tuple[list[dict], int]:
        order_t, elder_t, item_t = _tables()
        count_stmt = read_adapter.build_count_stmt(order_t, actor, status=params.order_status)
        list_stmt = read_adapter.build_list_stmt(
            order_t, elder_t, item_t, actor,
            page=params.page, page_size=params.page_size, status=params.order_status)

        total = int(session.scalar(count_stmt) or 0)
        rows = session.execute(list_stmt).mappings().all()
        # 在会话内完成物化，不把 Row 带出去（Session 关闭后不可再用）。
        return [serializers.list_item(row) for row in rows], total

    def detail(self, session, actor, order_id: int) -> dict:
        dao = Member2DAO()
        # ① 复用既有实现：内含 orders.required() → 越权与不存在都抛 AccessDenied(403)
        view_row = dao.order_details(session, actor, order_id)
        # ② 只补视图没有的两列；范围已在 ① 校验过
        order_t, elder_t, _ = _tables()
        supplement = session.execute(
            read_adapter.build_detail_supplement_stmt(order_t, elder_t, order_id)
        ).mappings().one_or_none()
        return serializers.detail(view_row, supplement)

    def order_count(self, session, actor) -> int:
        """辅助：当前数据范围内可见订单总数（未分页）。"""
        order_t, _, _ = _tables()
        return int(session.scalar(read_adapter.build_count_stmt(order_t, actor, status=None)) or 0)


#: 供路由依赖注入；测试可覆盖该依赖注入替身。
_DEFAULT_REPOSITORY = M2OrderRepository()


def get_order_repository() -> M2OrderRepository:
    return _DEFAULT_REPOSITORY


__all__ = ["M2OrderRepository", "get_order_repository"]
