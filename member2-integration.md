# 成员2联调说明 · 2026-12-17

基准 integration/backend-20261214 @ b759385。以下示例 ID 和预约时间须替换为组长提供的可用数据。请按角色切换 Authorization: Bearer <token>，JSON 请求使用 Content-Type: application/json。

## M2 主流程

先 GET /api/m2/service-items 选择上架项目。以下路径以 /api/m2/orders 为根，均为 POST。O 为创建返回的 data.order_id，D 为派单返回的 data.dispatch_id。排班 ID 不作为派单参数。

|操作者|路径|请求体示例|预期订单状态|
|---|---|---|---|
|社区管理员|根路径|{"elder_id":11,"service_id":2,"appointment_time":"2026-12-18T10:00:00","service_address":"测试社区一号楼","order_channel":"社区代下单"}|201 待派单|
|社区管理员|/O/dispatch|{"caregiver_id":31,"reason":"匹配有效排班"}|待接单|
|被派护工|/O/accept|{"dispatch_id":41}|待服务|
|同一护工|/O/start|{"dispatch_id":41}|服务中|
|护工或社区管理员|/O/complete|{"dispatch_id":41,"confirmed":true,"service_record":"已完成助餐服务"}|已完成|

预约时间按本地时间精确到秒，不带时区。需要围栏时在创建时补齐 latitude、longitude、radius_m。可用 GET /api/m2/orders/O 回读状态。完成时 confirmed 必须为 true，service_record 为 1–500 字符且不能全为空白。

按成员3、5反馈，补贴样本在服务中先完成 M3 签到、签退和机构审核，再调用 complete。1 分钟样本签到间隔至少 60 秒。保留订单、派单、工时及老人 ID 供核对。

## 变更路径

- 社区管理员 POST /O/reassign，传 {"dispatch_id":41,"caregiver_id":32,"reason":"原护工临时请假"}。后续使用新派单 ID 和新护工账号。
- 待接单护工 POST /O/reject，社区管理员 POST /O/withdraw，传 {"dispatch_id":41,"reason":"时间冲突"}。
- 老人、家属或社区管理员 POST /O/cancel，传 {"reason":"取消预约"}。变更前核对当前状态及是否已有工时。

## 公共后端

- ELDERCARE_CORS_ORIGINS 填实际前端源（协议、主机、端口）。若显式配置 ELDERCARE_CORS_ALLOW_METHODS，在原值中加入 PATCH 并保留 OPTIONS。允许 Authorization 和 Content-Type。重启后检查 OPTIONS 和真实带令牌请求。
- 公共会话使用 Bearer 令牌，业务写入复用 RequestSession，由 Database.session 负责提交、异常回滚和关闭。M3 独立分支合入后仍须验证真实写入与失败回滚。
- subsidy:pay、rectification:create 仅给 CIVIL_SUPERVISOR。保留 DAO 范围、状态和事务检查。离线测试模拟范围拒绝，统一库仍须用辖区内外数据复核。
