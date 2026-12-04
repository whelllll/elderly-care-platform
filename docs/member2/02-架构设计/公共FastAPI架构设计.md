# 公共 FastAPI 架构设计 v0.1（设计评审稿）

日期：2026-12-04，Asia/Shanghai。当前仓库：elderly-care-platform；分支docs/member2-er-v2-20261129；HEAD dbce83251ff1a1cd4e0ceac83bf005d3a10df4c3。当前工作区存在未提交Reason修复及成员2证据，设计以实际工作区为依据，不将其视为裸HEAD已有成果。

本轮仅生成设计文档，未实施、安装依赖、运行项目测试或连接数据库。所有新文件名/类名/函数名除明确标“已有”外均为设计建议。最终前缀、响应/错误规范、Token传递及失效策略、DataScope业务范围、时间语义、正式测试库配置全部待确认；当前不冻结接口。

## 1. 目标、约束与结论

建议在现有持久层外增加一个同步SQLAlchemy/pyodbc的FastAPI适配层，采用单进程模块化应用。保留M1-M5各自DAO及SQL规则，先提供应用工厂、模块注册、依赖注入、公共错误/DTO与无数据库测试入口，再实现一个受控的M2订单列表示例。

非功能要求：保护身份及数据范围；数据库事务结束前不发成功；不在导入阶段连接数据库；资源失败可释放；日志不包含凭据/敏感业务内容；普通请求不共享Session或并发操作同一Session；兼容现有工作区而非重构其业务。当前是课程设计单进程规模，不引入微服务、分布式Session、异步数据库迁移或新表。

“可运行”分两层：A层是无数据库启动、依赖替身测试可运行，仅证明框架组装，不暴露假业务数据作为真实接口；B层是配置已确认独立测试库后的真实认证与查询。A通过不能宣称B通过。所有实施均等待本轮设计批准。

## 2. 实际组件核对摘要

- 已有Database(url=None)、initialize(validate_b3=True)、session()、close()。session()是contextmanager，内部session_factory()及session.begin()；正常退出提交，异常回滚并关闭。get_session()返回这个上下文管理器，并非FastAPI yield依赖。
- 现有登录会话类是SessionStore，仓库没有SessionManager。SessionStore(LoginService(...))保存在单进程内存；login(username,password)返回随机token，resolve(session,token)返回刷新后的Principal，logout(token)失效。不是JWT，不能自行按JWT解析。
- 默认空闲1800秒、最长28800秒；resolve查询真实账号、角色/绑定、状态和auth_version，密码变更使原token失效。这是现有机制，是否作为正式HTTP传输/失效规范仍待确认。
- LoginService.login自己开启独立数据库工作单元并提交登录失败计数/锁定或成功登录时间；失败在该事务退出后才抛AuthenticationError。不得将其改为随外层业务失败回滚计数。
- Principal是冻结dataclass：user_id、username、role_code、org_id、elder_id、caregiver_id、scope、auth_version、audit_org。客户端不能构造可信Principal；auth_version与audit_org不直接暴露给前端。
- RBAC是require(actor,action)，DataScope是SQL构造函数predicate(table_name,columns,actor)，不是现成FastAPI依赖或独立“范围校验通过”令牌。权限须同时落在列表和COUNT上。
- BaseDAO.page有分页和等值filters，无total；Member2DAO.orders是BaseDAO("service_order")，没有list_orders或page_with_total。
- WSGI AuthenticationMiddleware通过environ传actor/session并在事务结束后start_response；协议是WSGI，不能直接作为FastAPI ASGI中间件挂载。复用其语义与测试意图，不复用其调用协议。

逐组件精确签名和源文件见《现有组件复用映射表.md》。

## 3. 架构与实际执行顺序

```mermaid
flowchart TD
    A[HTTP Request] --> B[ASGI请求ID与脱敏日志]
    B --> C[Token提取器]
    C --> D[请求工作单元与SQLAlchemy Session]
    D --> E[SessionStore.resolve重新核验身份]
    E --> F[Principal]
    F --> G[require RBAC]
    G --> H[M2只读分页适配器]
    H --> I[Member2DAO.orders.page与受控COUNT]
    I --> J[同一predicate与等值filters]
    J --> K[物化DTO与统一响应]
    K --> L[事务提交与Session关闭]
    L --> M[发送响应]
```

需求中的“Authentication→Principal→RBAC→DataScope→Session→DAO”是职责链，实际依赖不能按该字面顺序硬排：resolve必须先拿数据库Session才能刷新身份，DataScope谓词也在查询构造时才应用。因此实际为Session打开→resolve→Principal→require→DAO查询内predicate。早期检查缺token可在开连接前失败，但有效token身份仍需查库。

日志层不做认证、授权或事务提交。依赖显式传入request-scoped对象，禁止全局当前用户/当前Session。

## 4. 应用工厂、生命周期与模块注册

建议app.py提供create_app(settings, runtime_factory=None, router_providers=None)。这些是新接口，不是现有实现。工厂组装异常处理/路由；模块导入不调用Database.initialize或get_database。正式运行通过显式配置的lifespan：

1. 解析配置并校验数据库白名单/运行模式，再实例化Database；当前已有Database只禁止系统库，不足以证明不会连接Data。
2. 在接请求前初始化Database、反射模型、校验依赖；在同步线程执行阻塞初始化而非在事件循环直接执行pyodbc。正式库名/测试库白名单待确认，不自动建库或迁移。
3. 创建LoginService与SessionStore，存入app.state.runtime。Runtime是拟议资源容器，含database、sessions和可注入只读服务，不将每次请求Session存入其中。
4. 启动任一步失败时关闭已创建Database，重新抛出使启动失败；关闭时dispose。每进程一套资源；在共享Session策略确认前只建议单worker。
5. 无DB测试显式注入runtime_factory替身，绝不自动把缺数据库配置转换成匿名或Mock业务成功。公开liveness只能说明进程存活；如采用无DB bootstrap模式，不注册受保护业务或使其明确不可用，不能显示真实系统ready。

模型有进程级DeferredReflection及一次性prepare：initialize要求22张正式映射表齐备；多个不同DB app在同一测试进程可能共享首次映射。独立数据库集成测试使用固定schema/单进程资源或隔离子进程，不能假设更换engine自动重新反射。不得为最小示例建替代表或放宽22表检查。

注册采用显式清单：每模块导出build_router(services)或router对象，由registry.py用include_router集中注册；模块路径局部化（如orders），最终prefix由settings集中提供。M1-M5注册点与tags可先独立确定，但不为尚未交付模块创建假业务端点；未启用模块不注册，配置启用却缺模块则启动失败，不静默吞ImportError。启用开关必须显式，不按磁盘扫描动态发现代码。

公共业务路由须采用受保护依赖类型，registry级增加认证兜底；鉴权依赖应共享同一个function-scope工作单元。健康/未来登录等公开路由另列清单，M1-M5不能自行标记公开绕过身份。模块内仍做资源/操作权限及SQL范围。

## 5. 依赖注入与事务生命周期

建议名称（均未实现）：

| 依赖/组件 | 职责 |
|---|---|
| get_runtime(request) | 从app.state取进程资源，缺失明确失败，不临时创建全局DB |
| extract_token(request) | 只提取凭据，返回不透明字符串；Bearer仅开发候选，传递方式待确认 |
| get_uow(runtime) | `with runtime.database.session() as session: yield session`；不再叠加另一个session.begin |
| get_principal(token,session,runtime) | 调sessions.resolve(session,token)，不用LoginService.principal重新拼请求身份 |
| require_action(action) | 在Principal上调用现有require；返回同Principal供业务使用 |
| 模块ReadAdapter | 参数白名单、调用DAO/范围查询、生成物化结果；不commit、不自建Session |

get_principal和路由必须使用同一缓存的get_uow依赖引用（同一个scope声明），不要依赖工厂每次创建不同callable；禁止use_cache=False导致身份/业务各开事务。认证与读取顺序执行，不把同一Session给并发任务或后台任务，数据库调用采用同步def路由/依赖适配pyodbc；不在async def中直接阻塞调用同步DAO。不能假设请求固定在同一个线程，更不能用thread-local代替显式传Session；同一Session始终不并发使用。

关键设计：采用支持Depends(scope="function")的FastAPI版本（该能力从0.121.0引入），保证yield后退出/提交发生于响应发送前。默认request scope的清理在响应发送后，不适合承诺提交先于成功。普通响应需在工作单元内部物化DTO并完成显式模型验证，关闭后不懒加载ORM。禁止当前示例StreamingResponse或BackgroundTasks继续使用会话；如未来有流式导出，另设计专用只读生命周期。[FastAPI依赖清理说明](https://fastapi.tiangolo.com/advanced/advanced-dependencies/)、[yield依赖与scope](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/)

认证401/授权403/请求校验/DAO/SQL异常必须重新抛出，确保退出工作单元。call_procedure已有失败rollback，允许其向外传播，不吞异常后继续提交。提交异常需由公共处理器转换为脱敏错误，不先发200；测试必须覆盖依赖退出阶段commit失败。

登录是例外：未来login路由直接调用SessionStore.login，其内部LoginService.login拥有独立事务；不先注入业务get_uow，也不另包外层事务吞掉失败计数。登录失败仍可能写计数，不能说登录是只读。logout修改内存SessionStore；resolve会刷新内存活动时间，但GET订单链不对业务表执行写操作。

## 6. RBAC与DataScope适配

HTTP层require_action只做入口授权，不代替DAO。BaseDAO._query会再次require并生成predicate，保留纵深检查。DataScope不是可由前端传入的communities/org_ids/district_codes；API filters不能扩大Principal范围。不要先全量查出再Python过滤。

现有业务读取范围原样复用，全部待组长签认：护工可读本人历史/有效派单对应订单；机构管理员按护工当前机构读其历史/有效派单对应订单；社区/街道/民政没有行政区过滤但仍需合法身份及资源read授权。老人档案对护工/机构的读取又受有效派单关联约束，不能混成一个全局“已授权”判定。最终规则变化走独立业务评审，不在底座中顺手调整。

## 7. M2订单列表完整示例与total最小适配

HTTP示例暂用GET /api/m2/orders，前缀及分页/响应规范均待确认。只保留已讨论等值参数page、page_size、order_status、elder_id、service_id、confirm_status、order_channel；不增加关键词/日期范围/机构筛选。page_size→DAO size，默认order_id升序。详情19列不等于列表主表DTO，列表先用订单15列最小白名单。

已有DAO能直接返回分页rows，不能返回total。推荐新文件modules/m2/read_adapter.py隔离一次私有查询接口耦合，不修改BaseDAO/Member2DAO：

```text
route: 参数模型 → filters白名单
actor = require_action("service_order:read")(已由resolve生成的Principal)
rows = dao.orders.page(session, actor, page=page, size=page_size, filters=filters)
base = dao.orders._query(actor, filters)             # 当前私有方法，显式临时复用点
total = session.scalar(select(count()).select_from(base.order_by(None).subquery()))
dto = 已加载rows的订单15列逐项序列化，不把ORM/Principal直接返回
return 成功封装(Page(items=dto,total=total,page=page,page_size=page_size))
```

这是设计伪代码，未执行，也不是新增已有方法的宣称。page内部和COUNT都调用同一个_query：相同actor、资源read、predicate及filters；COUNT基于未分页base，不对当前页求和。当前为单表主键唯一，无派单JOIN重复；若后续增加JOIN，必须重新验证COUNT按订单去重，不能直接照搬。

替代方案比较：直接复制predicate+筛选到新COUNT会产生规则漂移；现在改BaseDAO加公共count会触碰已有公共源码，超出本轮；只返回len(rows)不是真total；全量get_all后计数不接受。因此在待批准实现阶段优先隔离使用_query，并以测试锁定行为，未来经单独批准再考虑公开read接口。

权限条件相同不保证两条SQL同快照；默认不声明并发写入下total/items严格一致。若组长要求快照一致，需核实SQL Server隔离配置另立方案，不改库以实现。列表字段Decimal/时间封装沿评审候选，所有正式规范待确认。

完整序列：提取token→打开请求Session→resolve查sys_user→Principal→require→orders.page内predicate/filters→同条件COUNT→DTO验证→统一响应构造→事务退出/关闭→发送。GET不调用状态过程，不修改Reason链。

## 8. 公共响应、错误、配置与日志

内部建议定义PageResult与分页输入模型，不依赖最终外层封装；外层success/error renderer集中负责候选code/message/data或details。code均字符串（SUCCESS、VALIDATION_ERROR、ACCESS_DENIED等），仍待组长确认；修改规范只动边界renderer/DTO测试，不分散到各DAO。

错误注册：AuthenticationError→401；AccessDenied及其子类→403；RequestValidationError→422；只将已识别业务输入校验错误映射422，不把所有ValueError/程序bug都作为用户错误；SQL错误通过类型/原生号/约束白名单识别映射409/422/依赖503，未知异常500脱敏。ResponseValidationError是服务器响应缺陷，不是422用户输入。HTTPException、框架404/405也统一renderer，不能有FastAPI默认detail套娃。驱动整数错误号可放details，与字符串code区分；提取器暂不承诺覆盖全部SQL驱动格式。

配置建议：路由前缀映射、启用模块、DB URL秘密字段、允许测试库、CORS origins、日志级别、运行profile、Token提取策略。配置不在导入时自动读并连接；不记录SecretStr/URL完整值，不把生产凭据写.example。CORS不默认为任意来源+凭据；前端部署来源待成员4确认。

日志仅请求ID、方法、路由模板、状态、耗时、脱敏错误分类；默认不记Authorization/cookie、请求体、原始query_string、密码/DB连接串、老人姓名/地址/服务记录。关联请求ID由服务器生成或验证长度/字符后接受；SQLAlchemy继续echo=False/hide_parameters=True。客户端未知异常仅返回通用消息/请求ID，内部日志栈也要防异常字符串泄露SQL参数。认证失败不泄露账号存在性。

## 9. 目录建议（本轮不创建源码）

```text
elderly-care-platform/
├─ backend/
│  ├─ __init__.py
│  ├─ app.py                    # create_app + lifespan
│  ├─ config.py                 # 配置与目标库守卫
│  ├─ runtime.py                # 可注入资源容器/工厂
│  ├─ registry.py               # 显式M1-M5注册清单
│  ├─ dependencies.py           # UoW、Token、Principal、RBAC
│  ├─ errors.py                 # 分类、映射、注册，不改持久层异常
│  ├─ responses.py              # 集中候选renderer
│  ├─ pagination.py             # 公共输入/PageResult
│  ├─ logging.py                # 请求ID/脱敏访问日志
│  ├─ modules/
│  │  ├─ health.py              # 仅liveness/readiness职责
│  │  ├─ auth.py                # 后续登录/注销适配，不重写Store
│  │  ├─ m2/{router,schemas,read_adapter}.py
│  │  └─ m1,m3,m4,m5/           # 未来按已签认模块交付加入，不先假实现
│  └─ requirements.txt          # API运行依赖，拟议
├─ tests/api/
│  ├─ conftest.py               # 注入替身；禁止默认真实DB
│  ├─ unit/                    # 分类、配置、分页、注册
│  ├─ contract/                # TestClient认证/事务/DTO协议
│  └─ integration/             # 显式独立SQL Server配置
└─ persistence_python/          # 原组件保持，尤其Reason修复
```

路径是本轮可独立设计的内部结构；正式URL前缀不因此冻结。模块负责人提供APIRouter；不另开五个进程/各自连接池。

## 10. 测试与运行方案

无DB测试：工厂可导入且不连接DB、lifespan替身创建/释放、配置缺失失败、注册清单、Token缺失/非法/过期、Principal不信任前端、RBAC拒绝、同一Session身份、UoW成功提交/异常回滚/提交失败不先成功、统一错误/分页/DTO、日志脱敏。使用dependency_overrides并在用例后恢复；替身只为测试，不能落入真实部署路径。[官方测试依赖覆盖](https://fastapi.tiangolo.com/advanced/testing-dependencies/)

真实库测试单独标记并显式启用：复用SQL Server正式schema与真实SessionStore，验证两类历史派单范围、个人/机构total、区域角色方案A、空结果、越权不计数、运行库约束和事务。不要用SQLite或假Principal测试宣称SQL Server/真实认证通过。现有persistence_python/conftest.py要求ELDERCARE_TEST_DATABASE_URL且库名Codex_Persistence_前缀；新API测试不import其写入夹具触发全套业务数据准备，正式库配置待确认。涉及登录/夹具/回滚测试的写入须另获独立库执行授权，本轮不执行。

本轮命令行python仅metadata检查：Python3.14.6，未安装fastapi；已装SQLAlchemy2.0.51、pyodbc5.3.0、Starlette1.3.1、Pydantic2.13.4、Uvicorn0.40.0、HTTPX0.28.1、pytest9.0.3。仅代表当前解释器，不能推断其他成员环境。批准后在项目隔离虚拟环境解析兼容的FastAPI/Starlette/Pydantic/HTTPX组合并锁版本，要求支持function scope；不直接升级全局环境、不凭这些独立版本宣称组合兼容，现有持久层SQLAlchemy<2.1约束保持。

## 11. 关键决策ADR（均Proposed，待用户批准实施）

| ADR | 决策 | 替代方案及取舍 |
|---|---|---|
| 001 模块化同步单进程 | 单个FastAPI工厂+M1-M5显式Router，同步复用pyodbc | 五模块独立服务增加运维/会话共享成本；异步驱动迁移改动过大。代价是同步线程/连接池容量需后续观察 |
| 002 事务先于响应 | function-scope yield包已有Database.session，DTO会话内物化 | 默认request-scope提交太晚；ASGI缓冲事务中间件复杂；路由内显式with更直观但重复。选择依赖方案需锁兼容版本及commit失败测试 |
| 003 认证适配而非重写 | SessionStore作为SessionManager职责的现有实现，不新增另一套会话 | JWT/分布式Store需额外政策和撤销机制；保留内存方案仅单worker，正式传输/失效待确认 |
| 004 total边界适配 | 新M2只读适配器复用_query构造COUNT，不改DAO业务 | 私有方法耦合集中在一处但需回归测试；复制规则漂移风险大；改BaseDAO公共接口留待单独批准 |
| 005 导入无副作用 | DB初始化置于lifespan，测试资源显式注入 | 导入即反射便捷却使无库测试/启动安全失控；启动时反射仍需22表且有全局映射限制 |
| 006 政策可替换 | Prefix、renderer、token extractor集中，范围规则继续复用源码 | 等全部口径确认再动工会拖延；散布临时约定会造成返工。只先做接口边界与测试，不把临时值冻结 |

## 12. 风险与待确认

| 风险/待确认 | 处理与责任 |
|---|---|
| 最终URL、成功/错误code及details结构 | 组长牵头、成员2/4对齐，集中边界，当前仅候选 |
| Token载体、401处理、过期刷新、单worker限制 | 组长/成员2/4确认；保留现有Store期限事实，不增加自动续期或JWT |
| 历史派单/区域角色DataScope | 组长签认，成员2不改代码；成员3核当前机构归属影响 |
| DB/API/浏览器时间 | 组长/成员1/3确认部署时区；不默认UTC或聊天时区 |
| 正式独立测试库/白名单/执行授权 | 组长/成员2确认；不连接Data、不运行生产写入 |
| COUNT及_query耦合、快照一致性 | 成员2隔离适配，组长确认total并发语义；不改SQL隔离设置 |
| 22表反射/进程级映射 | 启动失败明确报错，测试进程隔离；不创造简化生产表 |
| 登录失败计数事务 | 复用独立登录工作单元，不能被外层401回滚计数 |
| COMPLETE真实凭据、M5单列唯一冲突 | 仍待成员1/3/5及组长；不阻塞框架/GET设计，不在底座中改业务 |

具体文件修改范围和分阶段实施验收见《最小底座实施计划.md》。本轮结束等待批准后再实施。
