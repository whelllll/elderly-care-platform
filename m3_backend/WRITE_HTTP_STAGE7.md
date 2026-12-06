# M3第七阶段：写入HTTP离线交付

日期2026-12-06。基线4f3101dd027dc489e55caa895692c6525bc0c476；独立本地分支feat/m3-write-http-20261206-145602。原integration/m3-fastapi-20261205-103619及PR12源HEAD未变。未引入PR14历史、未推送、未创建PR。

## 接口

统一前缀/api/m3，通过原公共工厂和RouterProvider挂载m3_backend.router.router；没有修改module_index。

| 方法 | 路径 | 输入 | 成功状态 |
|---|---|---|---|
| POST | /dispatches/{dispatch_id}/check-in | location非空字符串，最长200 UTF-16码元 | 200 |
| POST | /dispatches/{dispatch_id}/check-out | 同上 | 200 |
| POST | /work-records/{work_id}/review | approved严格bool、effective_minutes严格非负INT或null、note可选 | 200 |
| POST | /caregivers | 原CaregiverCreate | 201 |
| PATCH | /caregivers/{caregiver_id} | 原CaregiverPatch | 200 |
| POST | /certificates | 原CertificateCreate | 201 |
| PATCH | /certificates/{certificate_id} | 原CertificatePatch | 200 |
| POST | /schedules | 原排班字段，HTTP时间须带偏移且秒级 | 201 |
| PATCH | /schedules/{schedule_id} | 原排班可修改字段，只转换明确提交的时间 | 200 |

写主体拒绝额外字段，不接受客户端身份/角色、签到签退时间、围栏结果或主键。主键只取路径，正SQL INT。HTTP业务整数保持原严格模型，不将字符串数字宽松转成可信业务ID。

直接复用M3Service/OperationsService/Repository/Member3DAO及公共RequestSession/CurrentPrincipal/require/success。新增write_router.py、write_schemas.py，主Router只include写Router。Service新增审核门禁：仅待审核且已签退，适用于通过及驳回；原已完成/已取消订单及M5引用保护继续保留。不重复实现M2 START/COMPLETE、不改DAO或DDL。

PATCH使用exclude_unset，不把默认值或未提交字段写回。排班时间先转上海当地无时区秒级时间后交原业务模型校验；输出显式+08:00，实际数据库墙钟含义仍待验收。

通过审核必须有合法认可分钟且不超实际间隔；驳回不接受非空认可分钟，DAO设置为NULL。围栏异常/位置缺失时认可通过要求说明。重复签到签退、非待审核、未签退、受保护工时按已知业务冲突拒绝。

BusinessError统一在既有invoke边界转HTTPException向外抛出，退出工作单元后公共handler渲染code/message/details。原生pyodbc未知冲突由公共异常handler脱敏500；不解析任意文本猜THROW编号。提交阶段错误仍由公共function-scope事务边界处理，不提前返回成功。本轮不依赖未经验收的E2-A；未来只需在invoke/错误适配边界协调公共载体。

## 未冻结契约及保守行为

- location=null未被批准为当前严格业务模型可接受值，本轮仍422；没有放宽CheckRequest或DAO定位规则。非空定位子集已实现。
- 排班重叠预检查仍覆盖取消班次，比SQL触发器更严格；有关联派单的班次一律拒绝PATCH。取消/恢复规则待确认，不修改DDL。
- 命名约束完整性错误沿用现有分类；未知SQL原生错误保持500，51201等原生冲突映射另行确认。
- 重复审核已阻止；M5并发引用与共同锁是否足以覆盖所有竞态仍待真实库验证。
- HTTP返回工时沿用WorkOut，包含由dispatch_id追溯的order_id。前端旧写响应只列十一字段，这个只读关联字段需联调确认；本轮未修改前端。
- 详情403/404差异、时间语义、真实账号和范围均不因离线测试而视为验收完成。

## 测试

独立环境D:\北林\学习\数据库\课设\.venv-m3-fastapi，沿用公共锁定依赖。
命令：python -B -m pytest tests/m3_backend tests/api -q -p no:cacheprovider；设置PYTHONDONTWRITEBYTECODE=1。

第一批500 passed。第二批最终522 passed：原业务55 + 公共347 + 原只读HTTP/查询适配59 + 新写接口61；不能把两批总数累加。
1条既有TestClient弃用提示，pip check通过。

覆盖三条核心操作成功、401/403/422、身份字段拒绝、重复操作、外机构/他人派单拒绝的异常传播、审核门禁、有效分钟、围栏说明、保护、CRUD部分PATCH、有效期及班次冲突、提交失败、回滚/关闭、脱敏和原九条GET回归。范围拒绝通过离线Repository/DAO边界替身测试，不宣称真实DataScope已验收。
原test_no_write_routes已改为验证未开放DELETE，不再保留与本阶段授权冲突的“所有POST不允许”旧断言；原GET测试保留。
真实SQL Server测试、真实HTTP数据库联调、真实登录/订单/工时写入均未执行，公共tests/api守卫禁止真实数据库连接。

## 新main最小迁移

公共PR14合并后先检查实际main SHA和依赖签名，只迁移M3模块、两份既有HTTP测试、新写接口测试及业务测试；不整目录覆盖backend，不机械合入分叉公共历史。
成员2协调M3 provider登记及显式启用m3；已有CORS默认不含PATCH，浏览器写入联调前由成员2/4配置允许PATCH及来源白名单。公共认证、Runtime、SessionStore和全局DataScope不随M3迁移修改。
先离线回归，再在明确的测试库/真实身份/真实时间数据及写入授权下验证事务、外键、触发器和并发。2030模拟班次不能通过客户端时间或直接UPDATE冒充当前真实履约。

## 修改清单

新增m3_backend/write_router.py、write_schemas.py、WRITE_HTTP_STAGE7.md、tests/api/contract/test_m3_writes.py；修改m3_backend/router.py、operations.py及tests/api/contract/test_m3_reads.py。
