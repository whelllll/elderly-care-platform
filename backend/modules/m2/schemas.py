"""M2 查询参数模型。

``PageParams`` 带 ``extra="forbid"``,而 FastAPI 会把**整条查询串**交给它校验。
因此筛选字段必须放进**同一个模型的子类**,否则 ``order_status`` 会被当成未知字段
直接 422（P0.5a 实测过的坑）。

同理，``keyword`` / ``org_id`` 不在本模型中 —— 第一阶段不支持（`261204-11` F-06），
传入即 422，而不是被静默忽略。
"""
from typing import Literal

from ...pagination import PageParams

#: 与 ``member2/01_member2_tables.sql`` 的 CK_M2_order_status 完全一致。
#: 注意"待审核"是工时状态，不属于订单状态。
OrderStatus = Literal["待派单", "待接单", "待服务", "服务中", "已完成", "已取消"]

ORDER_STATUSES: tuple[str, ...] = ("待派单", "待接单", "待服务", "服务中", "已完成", "已取消")


class OrderListParams(PageParams):
    """订单列表查询参数：分页 + 状态筛选。"""

    order_status: OrderStatus | None = None
