"""M2 SQL 构造（纯函数，不在内部执行查询）。

为什么把 Table 作为参数传入
--------------------------
``persistence_python/models/base.py`` 用 ``DeferredReflection``:未反射前
``ServiceOrder.__table__`` **列数为 0**,任何引用 ``c.order_id`` 的语句都构造不出来。
把表对象作为参数，测试就能传入 stub 表来验证**语句结构**（投影白名单、JOIN 类型、
COUNT 与列表的 WHERE 是否一致），而生产路径仍传真实反射表。

为什么 COUNT 不带 JOIN
----------------------
``predicate`` 对 ``service_order`` 一律返回 ``order_id IN (子查询)``,不产生 JOIN;
两个 LEFT JOIN 又都是主键 1:1（``FK_M2_order_item``、``FK_M2_order_elder``）。
因此"单表计数"与"带 JOIN 计数"行数必然相同，而单表计数更省。

**不变量**：列表与 COUNT 必须使用同一份 ``_where()``。任何一处漏加筛选条件，
``test_m2_sql_builder`` 的 WHERE 一致性断言会立刻失败。
"""
from sqlalchemy import func, select

from persistence_python.permissions.data_scope import predicate

#: 列表投影（17 列）= service_order 15 列 + elder_name + service_name。
#: 顺序即接口字段顺序，测试按此逐字比对。
ORDER_LIST_LABELS: tuple[str, ...] = (
    "order_id", "elder_id", "elder_name", "service_id", "service_name",
    "order_time", "appointment_time", "order_status", "total_amount", "remark",
    "duration_minutes", "service_address", "service_latitude", "service_longitude",
    "allowed_radius_m", "order_channel", "confirm_status",
)

#: 详情补充查询只补视图里没有的两列。
DETAIL_SUPPLEMENT_LABELS: tuple[str, ...] = ("elder_name", "remark")


def _order_column(label: str, order_t, elder_t, item_t):
    """把 DTO 字段名映射到真实列，并显式加标签。"""
    if label == "elder_name":
        return elder_t.c.elder_name.label(label)
    if label == "service_name":
        return item_t.c.service_name.label(label)
    return order_t.c[label].label(label)


def build_where(order_t, actor, *, status: str | None) -> list:
    """列表与 COUNT 的唯一 WHERE 来源。

    * 数据范围：``predicate("service_order", …)`` —— 复用既有规则，不新增判断
    * 状态筛选：等值，值为 None 时不加条件
    """
    conditions = [predicate("service_order", order_t.c, actor)]
    if status is not None:
        conditions.append(order_t.c.order_status == status)
    return conditions


def build_list_stmt(order_t, elder_t, item_t, actor, *, page: int, page_size: int,
                    status: str | None):
    """订单列表分页查询。

    LEFT JOIN 而不是 INNER JOIN：展示字段（老人姓名/项目名称）不得把订单筛掉。
    即使外键保证 1:1，LEFT JOIN 也能防止"老人档案不可见 → 订单消失"这类行数变化。
    """
    return (select(*(_order_column(label, order_t, elder_t, item_t) for label in ORDER_LIST_LABELS))
            .select_from(order_t)
            .outerjoin(elder_t, elder_t.c.elder_id == order_t.c.elder_id)
            .outerjoin(item_t, item_t.c.service_id == order_t.c.service_id)
            .where(*build_where(order_t, actor, status=status))
            .order_by(order_t.c.order_id)
            .offset((page - 1) * page_size)
            .limit(page_size))


def build_count_stmt(order_t, actor, *, status: str | None):
    """总数查询：单表 + 与列表完全相同的 WHERE，不带 ORDER/LIMIT/OFFSET。"""
    return (select(func.count())
            .select_from(order_t)
            .where(*build_where(order_t, actor, status=status)))


def build_detail_supplement_stmt(order_t, elder_t, order_id: int):
    """详情补充：``vw_M2_OrderDetails`` 不含 elder_name / remark。"""
    return (select(elder_t.c.elder_name.label("elder_name"),
                   order_t.c.remark.label("remark"))
            .select_from(order_t)
            .outerjoin(elder_t, elder_t.c.elder_id == order_t.c.elder_id)
            .where(order_t.c.order_id == order_id))
