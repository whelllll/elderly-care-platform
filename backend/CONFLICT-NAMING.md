# E2-A 公共冲突命名规范（组长 2026-12-05 已确认）

本规范只约束公共异常载体的三个字段，不建立中央业务枚举；各模块按自己的
`ConflictPolicy` 常量维护本模块原因码。

## 字段

| 字段 | 规则 | 示例 |
| --- | --- | --- |
| `reason_code` | `M<1-5>_<大写原因>`，总长 ≤ 64；模块前缀必须与该模块 `ConflictPolicy.module_prefix` 一致 | `M2_ORDER_STATE_CONFLICT`、`M5_DUPLICATE_APPLICATION` |
| `resource_type` | 小写业务别名，`[a-z][a-z0-9_]*`，≤ 32；不得使用物理表名、约束名、SQL 对象名 | `order`、`dispatch`、`subsidy_application`、`rectification` |
| `resource_id` | 正整数，范围 `1..2147483647`（SQL INT）；必须先由业务模块完成 RBAC/DataScope，确认该 ID 对调用者可见 | `7` |

## 组合规则

1. 无 `reason_code` 时，`resource_type`、`resource_id` 必须同时为空；响应 `details: {}`。
2. 有 `reason_code` 时必须提供该模块的 `ConflictPolicy`，且原因码在该 policy 的
   `reasons` 白名单内。
3. 有 `resource_type` 时，`(reason_code, resource_type)` 必须在
   `policy.reason_resources` 白名单内。
4. 有 `resource_id` 时必须同时有 `resource_type`，且 `(resource_type, resource_id)` 必须在
   `policy.visible_resources` 白名单内。
5. 非法类型（bool/float/string ID）、0/负数、超过 SQL INT、未知原因/资源组合一律拒绝；
   构造失败按 500 脱敏处理，不能伪装成 422/409。

## 权限边界

- `resource_id` 的可见性由业务模块在抛异常前完成 DataScope/RBAC 校验并放入
  `visible_resources`；公共 handler 不查库、不做权限判断、不代替模块授权。
- `ConflictPolicy` 必须是模块级不可变常量，不得从请求 JSON 构造。
- 普通 `HTTPException(409)` 继续丢弃 detail，`details` 保持 `{}`。
- 不读取/输出 SQL 原文、表名、约束名、连接串、异常 repr。

## 当前范围

- 已实现：独立 `BusinessConflict`、`ConflictPolicy`、三字段校验、公共 handler。
- 未实现：E2-B 数据库异常自动映射；M2/M5 业务原因码枚举与具体资源白名单由各模块
  在获批后自行维护，公共层不提供业务枚举。
