# M2 订单生命周期模块

## 已实现

新建订单时，`GET /api/m2/service-items` 按 `service_item:read` 权限查询项目。默认筛选上架项目，支持 `status`（上架或下架）、`page` 和 `page_size`（最多 200）。结果按 service_id 排序，价格为两位小数字符串。

| 方法 + 路径 | action | RBAC | 说明 |
|---|---|---|---|
| `GET /api/m2/orders` | — | `service_order:read` | 分页 + 状态筛选；仅 `page/page_size/order_status` |
| `GET /api/m2/orders/{id}` | — | `service_order:read` | 视图 19 列 + `elder_name` + `remark` |
| `POST /api/m2/orders` | — | `order:create` | 调 `usp_M2_CreateOrder`，返回 201 + `order_id` |
| `POST /api/m2/orders/{id}/dispatch` | `DISPATCH` | `order:dispatch` | 首次派单；`reason` 可空 |
| `POST /api/m2/orders/{id}/accept` | `ACCEPT` | `order:accept` | 必须传当前有效 `dispatch_id` |
| `POST /api/m2/orders/{id}/start` | `START` | `order:start` | 依赖 M3 签到工时，由存储过程校验 |
| `POST /api/m2/orders/{id}/complete` | `COMPLETE` | `order:complete` | 必须确认 + 非空服务记录；依赖 M3 签退/审核 |

所有写入最终仍调 `Member2DAO` → `usp_M2_OrderAction`；HTTP 层只增加
RBAC/DataScope 前置和已知状态冲突的受控 409，不复制数据库状态机。

公共异常传播修复已合入。M2 不再把 `BusinessConflict` 降级为普通
`HTTPException(409)`，已知且通过权限/范围校验的冲突由公共处理器输出
受控 `reason_code`；未知数据库异常继续脱敏为 500。

## 暂未暴露

`REASSIGN`、`REJECT`、`WITHDRAW`、`CANCEL`。它们仍在既有 DAO/存储过程中实现，
不在本轮 HTTP 范围。

## WITHDRAW 与 CANCEL 的区别（按 `06_member2_procedures.sql`）

| 动作 | 允许订单状态 | 有效派单要求 | 变更 | 结果 |
|---|---|---|---|---|
| `WITHDRAW` | 待接单 / 待服务 | 必有当前有效派单，且该派单下无 `work_record` | 派单→已撤回；订单→待派单 | 可重新派单 |
| `CANCEL` | 待派单 / 待接单 / 待服务 | 若有有效派单，其下不得有 `work_record` | 有派单则撤回；订单→已取消 | 终止订单，不再流转 |

两者不能合并：WITHDRAW 是“撤回派单回到待派单”，CANCEL 是“取消订单”。
两者都拒绝已有工时的派单；`CANCEL` 不接收 `dispatch_id`，而 `WITHDRAW` 必须传当前有效派单。

## 字段可见性（已执行）

订单列表/详情只返回业务必需字段。详细地址、坐标、围栏半径、备注仅向有实际服务关系的
角色（老人本人/家属、护工、机构负责人、社区管理员）返回；街道/民政/系统管理员等
纯监管/管理角色返回 `null`，不以占位值代替。字段本身保留，前端按 null 降级。

`elder_name` 是列表/详情展示必需字段；详情补充查询只取 `elder_name` 与 `remark`，
不读取老人档案的电话、身份证、家庭住址等其它列，历史订单访问不扩大老人档案权限。
