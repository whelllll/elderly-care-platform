# M5 接口 · 已迁移至公共 FastAPI Runtime（2026-12-05）

> ⚠️ **本目录的 pyodbc 独立实现已退役**，仅供历史参考。
> M5 接口现由公共 Runtime 统一承载：`backend/modules/m5/`
> （注册于 `backend/module_index.py` 的 `RouterProvider("m5", ..., "/m5")`）。
> 契约见 `frontend/docs/m5-接口契约.md`（v0.3）。

## 迁移说明（保留已有成果，实现统一轨道）

| 原独立实现（本目录） | 公共实现（backend/modules/m5/） |
|---|---|
| pyodbc 直连 + 环境变量库名 | 公共 Runtime `Database`（SQLAlchemy，ELDERCARE_DATABASE_URL） |
| 自写响应包装 `{code:0,...}` | 公共 `responses.success/error`（code 字符串 SUCCESS/业务码，与 HTTP 状态码分离） |
| 自写 HTTPException detail | 公共 `errors.py` B0 策略（固定文案，detail 不透传） |
| 无认证 | RouterProvider require_auth + `CurrentPrincipal`（SessionStore 不透明 Token） |
| 无 RBAC | `require(actor, action)`，动作词与 roles.py 一致 |
| 无数据范围 | `data_scope.predicate` 下推 SQL |
| 手写事务提示 | `Database.session()` 统一 begin/commit/rollback |
| 查询直写 SQL | 查询=`Member5DAO` + `vw_M5_*` 视图 Core 通配 + predicate；写入=`Member5DAO` 薄层调 `usp_M5_*` 存储过程 |

本目录保留原因：git 历史中的实现演进记录（6586728 → 8ee875b），
以及接口口径的第一版参考。不要再基于本目录开发。
