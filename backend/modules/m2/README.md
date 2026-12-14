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

创建使用 `usp_M2_CreateOrder`，订单流转通过 `Member2DAO.action` 调用
`usp_M2_OrderAction`。预检通过后，数据库仍在事务内重新校验状态、资质、排班和工时。

公共异常传播修复已合入。M2 不再把 `BusinessConflict` 降级为普通
`HTTPException(409)`，已知且通过权限/范围校验的冲突由公共处理器输出
受控 `reason_code`；未知数据库异常继续脱敏为 500。

## 改派、拒单、撤回和取消

以下均为 `POST /api/m2/orders/{order_id}/操作名`，携带登录令牌和 JSON 请求体。
社区管理员和护工可从订单详情的 `dispatch_id` 读取当前可见的有效派单编号。
没有可见有效派单时该值为 null，其他角色的详情不附加此字段。

| 操作名 | 角色 | 请求示例 | 成功后的处理 |
| --- | --- | --- | --- |
| `reassign` | 社区管理员 | `{"dispatch_id":8,"caregiver_id":32,"reason":"原护工请假"}` | 待接单，使用返回的新派单号 |
| `reject` | 当前待接单护工 | `{"dispatch_id":8,"reason":"时间冲突"}` | 回到待派单，旧派单已拒绝 |
| `withdraw` | 社区管理员 | `{"dispatch_id":8}` | 回到待派单，旧派单已撤回 |
| `cancel` | 老人本人、绑定家属或社区管理员 | `{}` | 已取消，仅返回 order_id |

改派与撤回适用于待接单或待服务。改派原因必填，最多 200 个 UTF-16 代码单元。
其余三项的 reason 可省略，提供时不可全为空白，最多 255 个 UTF-16 代码单元。
拒单或撤回后重新指派应调用 dispatch 并提供不超过 200 个代码单元的原因。
四项都禁止操作已有工时的有效派单。未登录返回 401，权限或订单范围不足返回 403，
参数不合法返回 422。已识别的状态冲突返回 409，原因码为 M2_ORDER_STATE，
此时应刷新详情。未映射的数据库错误仍返回脱敏 500。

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
