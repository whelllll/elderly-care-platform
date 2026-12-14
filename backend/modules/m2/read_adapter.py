"""M2 订单读取 SQL 构造（纯函数，不在内部执行查询）。

与 M2 已验收只读分支同构：列表与 COUNT 共用同一份 WHERE；DataScope 一律走
``predicate("service_order", ...)``。本模块只增加“字段可见性”的序列化入口，
不改变 SQL 行级范围，也不把老人档案的其它列带进订单响应。
"""
from sqlalchemy import func, select

from persistence_python.permissions.data_scope import predicate

#: 列表投影（17 列）= service_order 15 列 + elder_name + service_name。
ORDER_LIST_LABELS: tuple[str, ...] = (
    "order_id", "elder_id", "elder_name", "service_id", "service_name",
    "order_time", "appointment_time", "order_status", "total_amount", "remark",
    "duration_minutes", "service_address", "service_latitude", "service_longitude",
    "allowed_radius_m", "order_channel", "confirm_status",
)

#: 详情补充查询只补视图里没有的两列。
DETAIL_SUPPLEMENT_LABELS: tuple[str, ...] = ("elder_name", "remark")


def _order_column(label: str, order_t, elder_t, item_t):
    if label == "elder_name":
        return elder_t.c.elder_name.label(label)
    if label == "service_name":
        return item_t.c.service_name.label(label)
    return order_t.c[label].label(label)


def build_where(order_t, actor, *, status: str | None) -> list:
    """列表与 COUNT 的唯一 WHERE 来源（DataScope + 可选状态筛选）。"""
    conditions = [predicate("service_order", order_t.c, actor)]
    if status is not None:
        conditions.append(order_t.c.order_status == status)
    return conditions


def build_list_stmt(order_t, elder_t, item_t, actor, *, page: int, page_size: int,
                    status: str | None):
    """列表分页；LEFT JOIN 只用于展示姓名，不能改变订单行数。"""
    return (select(*(_order_column(label, order_t, elder_t, item_t)
                     for label in ORDER_LIST_LABELS))
            .select_from(order_t)
            .outerjoin(elder_t, elder_t.c.elder_id == order_t.c.elder_id)
            .outerjoin(item_t, item_t.c.service_id == order_t.c.service_id)
            .where(*build_where(order_t, actor, status=status))
            .order_by(order_t.c.order_id)
            .offset((page - 1) * page_size)
            .limit(page_size))


def build_count_stmt(order_t, actor, *, status: str | None):
    """总数：单表 + 与列表完全相同的 WHERE。"""
    return (select(func.count())
            .select_from(order_t)
            .where(*build_where(order_t, actor, status=status)))


def build_detail_supplement_stmt(order_t, elder_t, order_id: int):
    """详情补充只取 elder_name + remark，不扩大老人档案字段面。"""
    return (select(elder_t.c.elder_name.label("elder_name"),
                   order_t.c.remark.label("remark"))
            .select_from(order_t)
            .outerjoin(elder_t, elder_t.c.elder_id == order_t.c.elder_id)
            .where(order_t.c.order_id == order_id))
