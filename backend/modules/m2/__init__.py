"""M2 订单只读接口（列表 / 详情）。

本包只做 **读**，不碰订单生命周期（派单/接单/START/COMPLETE/取消仍走
``Member2DAO.action`` 的既有存储过程，属下一阶段）。

分层：

* ``schemas``    —— 查询参数与枚举；筛选字段必须并入 ``PageParams`` 子类
* ``read_adapter`` —— 纯函数构造 SQL（接受 Table 参数，可用 stub 表做结构测试）
* ``serializers``  —— 行 → DTO 白名单；金额/经纬度显式转字符串
* ``repository``   —— 组合语句、执行、分页；详情复用 ``Member2DAO.order_details``
* ``router``       —— 两个路由 + 可替换的仓储依赖

安全边界（不可越过）：

* RBAC：``require(actor, "service_order:read")`` —— 用现有动作词表，不新增动作
* DataScope：``predicate("service_order", …)`` 下推 SQL；COUNT 用**同一** WHERE
* 不返回 ORM 实体，只返回显式白名单 DTO
"""
