# M3 FastAPI 第四阶段接入

固定公共基准9797052251916ee8222803eb118c593a12f15b96，通过Git非快进合并引入，没有目录覆盖或另建应用。共同祖先83353c3，无冲突。
原分支feat/member3-backend保留在273a75b；备份backup/m3-before-fastapi-20261205-103619；集成integration/m3-fastapi-20261205-103619。
独立环境D:\北林\学习\数据库\课设\.venv-m3-fastapi，Python3.13.7，安装backend/requirements.lock.txt全部精确版本，pip check通过；全局环境未改。

第一批：GET /api/m3/caregivers。HTTP模型解析完整查询串并转换数值，原Service/Repository/Schema未修改。BusinessError在Router转为HTTPException，抛出工作单元，公共handler统一错误；不直接返回错误响应。

显式挂载方式：由公共create_app的router_providers传入RouterProvider('m3',m3_backend.router.router,'/m3')，Settings启用m3。正式module_index未修改，由成员2登记；没有公开匿名provider，没有写接口。

同步后回归402通过（原业务55+公共347）；第一批回归424通过（增加M3 HTTP22）。TestClient有公共依赖组合的1条弃用提示。沙箱内测试子进程曾阻塞，停止后在允许子进程运行的环境重跑通过，未改公共测试。所有HTTP测试禁用真实数据库连接，既有55项模拟测试不能计为真实SQL验收。

运行：独立环境python -B -m pytest tests/m3_backend tests/api -q，建议设置PYTHONDONTWRITEBYTECODE=1。本轮不运行真实数据库测试或登录。

## 第二批：只读接口与契约核对

前端契约读取自独立前端工作树64cd7b81631737221219a3bddd5ad259e15f239d的frontend/docs/M3接口契约.md及m3-api.js，只读，未修改。路径沿现有契约；工时详情按本轮用户明确授权追加/work-records/{work_id}。

已实现GET：

| 路径（均加/api/m3） | 测试覆盖及结果 |
|---|---|
| /caregivers | SUCCESS单层data、默认/最大分页、合法组合、401/403/422/500、提交前响应保护、回滚脱敏，通过 |
| /caregivers/{caregiver_id} | 资源DTO、正INT路径、缺失404，通过 |
| /certificates | 证书/护工/项目/状态筛选、分页、认证与权限，通过 |
| /certificates/{certificate_id} | 资源及缺失404、非法路径，通过 |
| /schedules | 时间区间转换、机构/护工筛选、COUNT与列表相同权限筛选、聚合元数据，通过 |
| /schedules/{schedule_id} | 秒级+08:00时间、缺失403，通过 |
| /work-records | 护工筛选、签到时间半开区间、COUNT相同范围，通过 |
| /work-records/{work_id} | 真实键关系资源、缺失403，通过 |
| /work-statistics/monthly | month=YYYY-MM和可选caregiver_id映射、权限与筛选叠加、非法月份，通过 |

HTTP查询仍调用既有M3Service/OperationsService，不复制CRUD或权限规则。第二批仅扩展原查询模型/Repository支持契约缺失的只读筛选；原Service、事务和写入方法未重做。

日期：HTTP date_from/date_to须成对提交、带偏移、秒级，转换为上海当地无时区时间再查询。排班采用start<date_to AND end>date_from；工时按check_in_time归属区间。HTTP响应的排班/工时时间按上海当地时间显式+08:00，不补Z；真实部署仍须确认数据库墙钟含义，不能据模拟测试宣称时区验收通过。

排班：新增assigned_order_count按待接单/已接单累计占用（dispatch_id主键不会重复），remaining_capacity扣除该占用且下限0；保留原accepted_orders（只统计已接单）兼容既有调用。has_dispatches仍包含历史。未修改M2派单状态机、触发器或写入规则。

月统计：仍复用v_M3_MonthlyEffectiveWork，按签到月份整条归属，保留原summary返回的year/month数字及items，行含work_month、approved_record_count、effective_minutes_total、effective_hours_total（字符串）等真实视图字段。月份参数映射到原严格模型的year/month，不另造计算方式。

差异保留：档案/资质不存在或不可见为404，排班/工时为403；公共handler负责对应code，未擅改全局权限语义。前端can_review仍不提供，不接审核写入，页面应继续保守禁用。选项入口不在本轮范围。

## 最终测试与边界

最终命令：独立环境python -B -m pytest tests/m3_backend tests/api -q。

| 类别 | 最终结果 |
|---|---|
| 原M3模拟业务测试 | 55 passed |
| 公共底座相关测试 | 347 passed |
| 新增M3 HTTP及查询适配契约测试 | 59 passed（第一批22、第二批37） |
| 本轮总计 | 461 passed，1条既有TestClient弃用提示 |
| 本轮真实SQL Server测试 | 未执行 |
| 本轮真实Runtime/真实令牌HTTP联调 | 未执行 |

不将历史4项SQL结构测试计入本轮，不把Fake Runtime/Repository的HTTP测试描述成真实账号权限验收。测试有真实数据库连接禁止守卫；未登录、未写库，未连接正式Data。

## 正式provider登记及真实联调剩余条件

成员2在backend/module_index.py协调导入m3_backend.router.router，登记RouterProvider('m3',router,'/m3')，保留require_auth=True，并显式启用m3。公共module_index、认证、Runtime、SessionStore、DataScope原样保持；公共源码与9797052一致。当前通过公共工厂显式provider挂载已可用，但默认server目录还没有M3，不能宣称已在正式服务自动注册。

真实联调前须确认：指定测试库白名单/目标守卫、基础数据验收完成、真实账号及可核对预期、数据库时间语义。公共登录会写登录时间/失败计数，本轮禁止登录，后续须明确这部分写入授权。数据查询/范围验收按机构A/B、护工本人、空页和COUNT逐项留证，不伪造正式身份。CORS的默认方法只含GET/POST/OPTIONS，本轮GET可用，未来PATCH需成员2/4另配，不提前接写接口。

修改清单：第一批新增http_schemas.py、router.py、HTTP_INTEGRATION.md、tests/api/contract/test_m3_caregivers.py及根目录忽略缓存配置；第二批修改http_schemas.py、router.py、schemas.py、operations.py，新增tests/api/contract/test_m3_reads.py，更新本说明。公共源码仅通过固定SHA合并引入，无后续本地公共代码改动。
