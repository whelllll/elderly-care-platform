"""M5 补贴与质量管理 · 公共 FastAPI 接入模块。

数据与业务全部复用既有资产，不重复开发：
* 查询：``vw_M5_ApplicationProgress`` / ``vw_M5_SubsidyTrace`` / ``vw_M5_OrgBlocked`` /
  ``vw_M5_CaregiverBlocked`` 视图 + ``Member5DAO.application_progress`` / ``subsidy_trace``；
* 写入：``Member5DAO``（底层调用 ``usp_M5_*`` 存储过程，52160/52161/52162/52177 等
  校验都在库层）——Router 只做 RBAC 与参数模型，不旁路直改表；
* 数据范围：``permissions/data_scope.predicate`` 下推 SQL；
* 事务：由 ``Database.session()`` 统一管理，Router/DAO 不重复 begin/commit。
"""
