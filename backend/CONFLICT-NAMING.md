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

- `ConflictPolicy` 必须由业务模块定义为**模块级不可变常量**；禁止根据 HTTP 请求参数
  动态构造 Policy，禁止把客户端提交的 reason/resource 字段直接传入 `BusinessConflict`。
- `reason_code`、`resource_type` 不得直接由客户端决定；模块只能在已批准的原因码/资源
  别名目录内选择。
- `resource_id` 的可见性由业务模块在抛异常前完成 RBAC 及 DataScope 校验，确认该 ID
  对调用者可见后才放入 `visible_resources`。公共 handler 不查库、不做权限判断、
  不代替模块授权。
- 公共层的 `visible_resources` 只是**模块提供的授权声明**，不是公共层独立完成的
  权限证明；不能用它反推“公共层已经确认该资源可见”。
- 不允许通过错误响应探测其他数据范围内的资源是否存在：不可见对象继续按既有
  403/防枚举口径处理，不得用 409 的 reason/resource 组合做存在性探测。
- 普通 `HTTPException(409)` 继续丢弃 detail，`details` 保持 `{}`。
- 不读取/输出 SQL 原文、表名、约束名、连接串、异常 repr。
- 每个接入模块必须补：请求不能选择 reason/resource、Policy 为模块常量、本人/他人
  范围、跨机构/越权 ID 的负向测试；这些测试属于模块责任，不是公共层可替代的证明。

## handler 序列化约束

- handler 不调用实例上的 `to_details()`（子类可覆写），只调用
  `BusinessConflict.safe_details`：仅接受精确的 `BusinessConflict` 类型，重新校验
  不可变快照和字段白名单；子类、非 dict、额外键或内部校验异常一律 fail-closed 为
  脱敏 500，不输出任意 details。
- `BusinessConflict` 的正常属性赋值被拒绝（`_snapshot` / `args` 等），避免构造后
  被普通代码改写；不宣称抵御恶意的 `object.__setattr__`。
- 公共层不负责替代业务模块完成 DataScope；上述约束是“载体安全”，不是“业务授权
  已完成”的证明。

## 当前范围

- 已实现：独立 `BusinessConflict`、`ConflictPolicy`、三字段校验、公共 handler。
- 未实现：E2-B 数据库异常自动映射；M2/M5 业务原因码枚举与具体资源白名单由各模块
  在获批后自行维护，公共层不提供业务枚举。
