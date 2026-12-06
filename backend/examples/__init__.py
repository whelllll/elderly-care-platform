"""P0.5a 标准受控 Router 示例（仅示例，不是任何模块的契约实现）。

定位
----
本包只做一件事：把 ``HTTP → Bearer → Principal → RBAC → DataScope → Session → 事务 → 统一响应``
这条链路用一个**可真实启动、可真实 curl** 的 FastAPI 应用演示出来，
供 M1-M5 各自实现时照抄结构。

它不是：
* M2 的接口实现——前缀是 ``/api/demo/``,不属于 ``/api/m1``..``/api/m5`` 与 ``/api/common`` 的约定；
* 真实数据服务——所有数据来自内存替身，**不连接任何数据库**；
* 认证的旁路——token 校验、身份构造、权限判定全部走现有组件，不新增第二套。

真实实现时只替换三处（其余结构不变）
----------------------------------
1. 仓储：``DemoOrderRepository`` → ``Member2DAO.orders.page(session, actor, page=..., size=...)``
2. 数据范围：``demo_scope_only`` → ``permissions.data_scope.predicate("service_order", columns, actor)``
   产出的 SQLAlchemy 条件，直接进 SQL 的 WHERE；
3. 资源装配：``build_demo_runtime`` → 真实 Runtime 工厂（P0.5b，尚未引入）。

运行方式见 ``backend/examples/controlled_router_demo.py`` 头部或 ``backend/README.md``。
"""
