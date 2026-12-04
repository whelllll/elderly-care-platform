# M5 后端查询接口（只读 · 已对齐组长 2026-12-04 公共规范）

路由前缀 `/api/m5/`（组长模块前缀方案）；分页 `page`/`page_size`；成功响应
`code/message/data`（code=0），错误响应 `code/message/details`。契约见 `frontend/docs/m5-接口契约.md`（v0.2）。

## 接口清单（全部只读）

| 方法+路径 | 数据来源 | 说明 |
|---|---|---|
| `GET /api/m5/subsidy/applications` | `vw_M5_ApplicationProgress` | 申报列表，分页 + `settle_cycle/audit_status/pay_status/progress_stage/keyword` 筛选 |
| `GET /api/m5/subsidy/applications/{id}` | 同上 | 申报详情主表，404 不存在 |
| `GET /api/m5/subsidy/applications/{id}/items` | `vw_M5_SubsidyTrace` | 申报明细追溯（trace_result / reconcile_gap / actual_ratio） |
| `GET /api/m5/quality/rectifications` | `dbo.rectification`（JOIN sys_user/caregiver/service_org） | 整改列表，状态/范围/限制/机构/护工筛选 + 留痕轮数 |
| `GET /api/m5/quality/rectifications/{id}/logs` | `dbo.rectification_review_log` | 复查留痕（1:0..N，空数组=未复查，正常态） |
| `GET /api/m5/quality/blocks` | `vw_M5_OrgBlocked` + `vw_M5_CaregiverBlocked` | 机构/护工限制看板，M2 派单可复用 |

成功响应示例：`{"code": 0, "message": "ok", "data": {"items": [...], "total": 20, "page": 1, "page_size": 5}}`

## 运行（独立自测）

```bash
set ELDERCARE_DB_NAME=ElderCareIntegration   # 独立测试库；正式 Data 库禁用
python -m uvicorn main:app --port 8600 --app-dir member5/api
# Swagger: http://localhost:8600/docs
```

依赖：fastapi、uvicorn、pyodbc、ODBC Driver 18（本机已验证 fastapi 0.135.2）。

## 约定与边界

1. **只读**：本初版不含写入接口；新建申报/审核流转/整改提交复查等写入操作
   在成员2 统一鉴权与事务规范就绪后接入，**必须走 `usp_M5_*` 存储过程**
   （52160/52162/52177 等校验都在过程内），禁止旁路直改表。
2. **错误响应**：按契约模板 `code/message/details` 结构（HTTPException detail 承载）；
   成员2 统一异常封装出来后切换为公共依赖。
3. **不重复开发**：查询全部复用 member5 既有视图/表；连接层 `db.py` 仅有
   环境变量切换，无独立连接池实现，等成员2 公共数据访问层出来后并入。
4. **数据范围**：默认返回全量（演示角色）；正式接入鉴权后按社区管理员/机构/
   护工角色做行级过滤（契约 §一.1 认证/权限栏）。
