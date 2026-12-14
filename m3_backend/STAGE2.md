# M3 第二阶段交付

基线提交5546b613保持，新增提交不覆盖第一阶段。

## 公共源码阻塞

2026-12-04首次fetch连接被重置；重试成功访问远程后返回 couldn't find remote ref feature/member2-fastapi-backend-20261204。本地不存在9cd503f。不能据此断言成员2未开发，只能确认本轮无法取得报告所述源码。
未生成假公共依赖、未新建正式FastAPI应用或修改公共注册文件。GET /api/m3/caregivers及后续Router等待成员2提供可获取的源码提交；未宣称HTTP已接入。

## 入口

- M3Service.execute：既有档案和证书业务，分页默认20、1..200；业务筛选与分页模型组合。
- OperationsService.execute(session,actor,kind,operation,payload=None,pk=None)：新增排班和工时入口。
- kind=schedule：list/get/create/patch/calendar。calendar要求start_time/end_time，同时支持分页，客户端须按total翻页，不能将一页当完整日历。
- kind=work：list/get/review/check_in/check_out/summary。check_in/check_out主体dispatch_id/location；review以work_id作为pk，主体approved/effective_minutes/note；summary主体year/month。
- 所有actor均只能来自服务端已认证Session；不从请求构造Principal。

模型见schemas.py。结果为已物化JSON数据，供未来公共renderer封装SUCCESS/code/message/data；BusinessError含status_code和code/message/details。现有错误码仍需在获得公共源码后映射，不宣称已与公共renderer完成协议验收。

## 规则

排班时间为当地无时区秒级时间，允许跨日，end>start；重叠使用start<other.end且end>other.start，允许首尾相接。新入口保守阻止与任何状态班次重叠；有关联派单（含历史）的班次全部拒绝PATCH。修改前复用M2共同应用锁，不修改触发器/过程。既有SQL约束仍是最终保障。

accepted_orders统计已接单派单，remaining_capacity=max(0,max_orders-accepted_orders)，has_dispatches包含所有历史派单。该容量是当前数量展示，不承诺预测某个预约时段可接单；M2派单过程仍是最终校验。

签到/签退复用Member3DAO，服务器SYSDATETIME、本人的已接单派单、订单状态和重复操作判断继续有效。M3不实现START/COMPLETE。工时详情通过dispatch_id关联order_id。

审核前复用共同锁并按现有范围读取工时；已完成/已取消订单或已被subsidy_application_item.work_id引用则拒绝。通过需签退、认可分钟不超实际间隔；围栏异常或位置缺失要求说明。DAO及DDL继续校验；不修改其他成员规则。M5并发引用是否遵循共同锁仍需联合独立库验证，不宣称解决所有并发竞态。

月度汇总复用dbo.v_M3_MonthlyEffectiveWork并叠加caregiver_ids权限；按签到月份整条归属，跨月不拆分。返回每护工条数、分钟和小时字符串。视图缺失时失败，不回退假统计。汇总遵循现有视图口径，不以当前资质/在岗状态过滤历史。

请求校验422；响应模型缺陷500；一般ValueError不再统一误报422。仅已识别的M3命名约束映射422/409，其余完整性异常500。驱动字符串仅内部分类，不输出SQL。提交阶段异常仍必须由公共边界处理，不能提前发成功。

NVARCHAR字段补UTF-16码元容量校验，测试覆盖50码元边界与emoji。phone仍遵循原VARCHAR20字符串契约，ASCII20边界已测；非ASCII实际编码容量取决于目标库排序规则/代码页，尚无配置，不宣称与数据库完全等价，待公共库策略确认。

## 测试

python -m pytest tests/m3_backend -q
最终55 passed；原25项回归中2条预期按新要求调整（page_size30合法、未知完整性异常500），新增30项。未累计多轮测试数。
测试含模型、权限、模拟业务、半开时间区间SQL、分页COUNT同条件、部分PATCH、保护与异常脱敏。未连接任何数据库，不等于SQL Server部署/事务/锁/真实权限范围或HTTP验收。

## 文件

修改：schemas.py、service.py、tests/m3_backend/test_service.py。
新增：operations.py、tests/m3_backend/test_operations.py、STAGE2.md。

公共接入仍要求：取得实际依赖和renderer签名；认证/业务共享function-scope请求Session；DTO验证后退出Database.session提交；异常逃出工作单元回滚；成功提交后发送响应。公共注册由成员2协调。
