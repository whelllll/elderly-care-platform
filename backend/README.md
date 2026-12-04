# 公共 FastAPI A1 最小底座

本阶段提供公共组装、无数据库测试，以及 `server` 档位的真实资源装配（P0.5b）。**仍没有M2订单列表、登录/注销或任何业务写端点**；M2 须另行批准。原DAO、SQL、DataScope规则及未提交Reason修复未改。

## 环境与运行

使用仓库外隔离环境，不修改全局包。已验证Python3.14.6；依赖直接版本见requirements-dev.txt，完整实际锁定见requirements.lock.txt。安装依赖仅在你自己的虚拟环境执行：

```powershell
python -m pip install -r backend/requirements.lock.txt
python -m pip check
python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8600 --workers 1 --no-access-log
```

从仓库根目录运行。默认bootstrap不读数据库URL、不初始化Database、不建库迁移、不调用真实SessionStore认证；`GET /health/live`只说明进程存活；`GET /health/ready`固定503并标ready=false，测试资源也不能伪装真实数据库ready。

> 端口说明：上面的 `8600` 是 A0 阶段一次性冒烟端口，仅作历史记录。**开发联调端口统一为 8000**（前端 8090），与成员4 已对齐。

## 三档运行模式（P0.5b）

| profile | 触发方式 | 资源来源 | `/health/ready` | 是否读数据库 |
| --- | --- | --- | --- | --- |
| `bootstrap` | 默认（不设环境变量） | 无 | 恒定 **503** | ❌ |
| `test` | `ELDERCARE_API_PROFILE=test` | 由测试注入替身 | 恒定 **503**（替身就绪 ≠ 真实就绪） | ❌ |
| `server` | `ELDERCARE_API_PROFILE=server` | `backend/runtime_factory.build_runtime` | 初始化成功 **200**，否则 503 | ✅ |

`server` 档位的装配失败**必须让进程起不来**，不会降级为 `bootstrap`——静默降级会造成"以为在跑真库、实际所有接口 503"的事故且无从发现。

### 启动 server profile

```powershell
$env:ELDERCARE_API_PROFILE = 'server'
$env:ELDERCARE_DATABASE_URL = 'mssql+pyodbc://<user>:<password>@<host>:1433/<BusinessDb>?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes'
$env:ELDERCARE_ENABLED_MODULES = ''            # 留空 = 不启用任何业务模块
# 可选：审核单位名称（服务端配置，决定 Principal.audit_org，绝不接受客户端提交）
# $env:ELDERCARE_ORGANIZATION_NAMES_FILE = 'C:\cfg\organization_names.json'

python -m backend.server --host 127.0.0.1 --port 8000
```

`organization_names_file` 是 `{"username": "审核单位名称"}` 的 JSON。文件缺失或格式非法 → 启动期失败（错误的值会静默污染 M3/M5 审核单位留痕）。

### 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `ELDERCARE_API_PROFILE` | `bootstrap` | 只接受 `bootstrap` / `test` / `server` |
| `ELDERCARE_DATABASE_URL` | 无 | **server 必填**；只支持 `mssql+pyodbc`，拒绝系统库（master/tempdb/model/msdb） |
| `ELDERCARE_ENABLED_MODULES` | 空 | 逗号分隔，只接受 `common`/`m1`..`m5`；默认空 = 不挂任何业务模块 |
| `ELDERCARE_ORGANIZATION_NAMES_FILE` | 无 | 见上 |
| `ELDERCARE_CORS_ORIGINS` | 空 | 逗号分隔；空 = 不启用 CORS（**中间件尚未接线**，见下） |
| `ELDERCARE_SESSION_IDLE_SECONDS` | 1800 | 空闲期限，上限 1800 |
| `ELDERCARE_SESSION_MAX_SECONDS` | 28800 | 绝对期限，上限 28800，且不得短于空闲期限 |

`ELDERCARE_DATABASE_URL` 刻意**不进入** `Settings` 对象：它是凭据，而 `Settings` 会被打印、被断言、进测试快照。

### 必须 `--workers 1`

`SessionStore` 是**进程内字典**（`persistence_python/security/session.py`）。多 worker 时令牌只在其中一个进程有效，表现为**随机 401 且不可复现**。
单进程下这是安全的；多进程需要共享会话存储，属未决架构变更，本阶段不做，也不假装支持。

server 部署使用 `python -m backend.server`：入口固定 `workers=1`、关闭 reload、强制 lifespan，
传入 `--workers 2` 或设置 `WEB_CONCURRENCY` 为非 `1` 值会在启动前非零退出。
Runtime 也会在读取数据库 URL 前拒绝 multiprocessing 派生进程（包括 Uvicorn 多 Worker）。
不要直接用多 Worker 的 Uvicorn 命令：虽然子进程会拒绝初始化，其 supervisor 仍可能重启子进程。
此护栏针对支持的单进程启动方式，不提供跨主机/多个独立实例的会话一致性。

### 仍未接线（不得宣称已具备）

| 项 | 状态 |
| --- | --- |
| `/api/common/login`、`/me`、`/logout` | ❌ 未实现（因此**当前无法取得真实令牌**） |
| M2 业务路由 `/api/m2/*` | ❌ 未实现（`module_index.available_providers()` 为空，启用 `m2` 会启动期报错） |
| `CORSMiddleware` | ❌ 未接线（`ELDERCARE_CORS_ORIGINS` 目前无效果） |

启用未实现的模块会得到明确错误而不是 404：

```text
backend.runtime.RuntimeConfigurationError: 模块 'm2' 尚无路由实现，不能启用；已实现模块：无
```

### server profile 的失败语义（真实进程已验证）

```powershell
$env:ELDERCARE_API_PROFILE = 'server'   # 不设 ELDERCARE_DATABASE_URL
python -m backend.server --port 8011
# 退出码 3；stderr: RuntimeConfigurationError: server Runtime 启动失败，请检查 ELDERCARE_DATABASE_URL 和服务端配置。
# ERROR: Application startup failed. Exiting.
# 端口不监听
```

连接串解析、资源装配、初始化和关闭失败均只向启动日志输出固定脱敏错误，抑制底层异常链；
不输出驱动原文、连接串或密码。构造失败会关闭已创建的 Database，且不会降级为 bootstrap。
`tests/api/contract/test_runtime_safety.py` 覆盖真实 URL 解析、真实 Uvicorn stderr/非零退出、
单 Worker 入口及真实 spawn 拒绝；资源初始化/关闭失败采用替身，未验证真实数据库。

`/health/ready` 的 200 是**启动期一次性证据**（`Database.initialize()` 曾成功），不是持续连通性探针：运行中数据库掉线不会让它立刻变 503。

## 标准受控 Router 示例（P0.5a）

`backend/examples/controlled_router_demo.py` 是一个**可真实启动、可真实 curl** 的完整应用，用来演示
`HTTP → Bearer → Principal → RBAC → DataScope → Session → 事务 → 统一响应` 整条链路，供 M1-M5 照抄结构。

```powershell
python -m uvicorn backend.examples.controlled_router_demo:create_demo_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

演示令牌（仅示例，非真实账号，`login` 未实现）：

| 令牌 | 服务端身份 |
| --- | --- |
| `demo-admin-token` | COMMUNITY_ADMIN / org_id=21，可见全部 5 单 |
| `demo-caregiver-token` | CAREGIVER / caregiver_id=401，仅见本人 2 单 |
| `demo-elder-token` | ELDER / elder_id=301，仅见本人 2 单 |

```powershell
curl.exe -s "http://127.0.0.1:8000/api/demo/orders?page=1&page_size=2" -H "Authorization: Bearer demo-admin-token"
curl.exe -s "http://127.0.0.1:8000/api/demo/orders"                                  # 401 无令牌
curl.exe -s "http://127.0.0.1:8000/api/demo/orders/501" -H "Authorization: Bearer demo-caregiver-token"   # 403 越范围
curl.exe -s "http://127.0.0.1:8000/api/demo/orders?page=0" -H "Authorization: Bearer demo-admin-token"    # 422 非法分页
```

**证据强度必须分清**：

| 维度 | 状态 |
| --- | --- |
| 真实 HTTP 请求/响应 | ✅ 已抓取（17 例，见 `outputs/.../p0.5a-evidence/http-evidence.txt`） |
| 真实 SQL Server | ❌ 未使用，数据来自内存替身 |
| 真实账号认证 | ❌ 未使用，令牌为示例常量；`login` 未实现 |
| 真实 DataScope 规则 | ❌ 未验证，示例只演示"过滤器必须在取数前生效"的位置，规则未复制 |
| 真实 RBAC 规则 | ✅ 复用 `persistence_python.permissions.require()`,与业务同一函数 |

因此 `/health/ready` 恒 503 —— 这不是缺陷，是"示例而非真实服务"的自证。

**给 M2 实现留的坑**：`PageParams` 带 `extra="forbid"`,同路由上另起的查询参数会被它当未知字段拒掉（合法筛选也 422）。
筛选字段必须并入同一查询模型（示例里的 `OrderListParams` 继承 `PageParams`），否则 `order_status` 直接不可用。

示例不占用 `/api/m1`..`/api/m5` 与 `/api/common` 的任何路径；`/api/m2/orders` 与 `/api/common/login` 仍为 404。

## 统一错误码（B0）

业务码只有一处定义：`backend/config.py` 的 `ResponseCodes`。状态码→业务码的翻译只有一处：
`backend/errors.py` 的 `HTTP_STATUS_POLICY`。**路由与其它模块不得硬编码业务码字符串。**

信封：

```
成功 200/201  {"code":"SUCCESS","message":"成功","data":{...}}
失败 4xx/5xx  {"code":"<业务码>","message":"<固定文案>","details":{...}}
```

| HTTP | 业务码 | 固定文案 | 触发 |
| --- | --- | --- | --- |
| 200/201 | `SUCCESS` | 成功 | 正常 |
| 401 | `AUTHENTICATION_REQUIRED` | 需要有效登录会话。 | 无 / 坏 / 过期 token；登录失败 |
| 403 | `ACCESS_DENIED` | 不允许访问该资源。 | RBAC 拒绝、越权、对象不存在 |
| 404 | `NOT_FOUND` | 请求的资源不存在。 | 路由不存在 |
| 405 | `VALIDATION_ERROR` | 该资源不支持此请求方法。 | 方法不匹配（见下） |
| 409 | `CONFLICT` | 当前状态不允许该操作。 | 业务状态冲突 |
| 422 | `VALIDATION_ERROR` | 请求参数不合法。 | 参数/查询模型校验失败 |
| 500 | `INTERNAL_ERROR` | 服务器暂时无法完成请求。 | 未识别异常 / SQLAlchemy 异常 |
| 503 | `DEPENDENCY_UNAVAILABLE` | 依赖服务不可用，请稍后重试。 | Runtime 未就绪等 |

未列出的状态按 4xx→`VALIDATION_ERROR`、5xx→`INTERNAL_ERROR` 归类兜底。

### 三处取舍（均 **待组长确认**，当前按现有实现保留）

> 状态标记：`待组长确认`。在确认前不得对外宣布为最终规范；调整时只改
> `ResponseCodes` 与 `HTTP_STATUS_POLICY` 两处，路由无需改动。

1. **`INTERNAL_ERROR` 是兜底码，不在 6 个业务码里。** `待组长确认`。
   任务书给的 6 个码没有"服务端自身出错"这一档；
   若把 500 也映射成 `DEPENDENCY_UNAVAILABLE`,会把程序缺陷伪装成"依赖抖动"，排障时误导最深。
   若组长要求严格只保留 6 个码，需要明确 500 的归属，本模块不私自决定。
2. **405 没有独立业务码。** `待组长确认`。方法不被支持属于"请求形式不被接受",归 `VALIDATION_ERROR`。
   要区分 404/405 的客户端，请看 HTTP 状态码；业务码层面不为此新增第 7、8 个码。
3. **409 不携带业务说明。** `待组长确认`。`HTTPException.detail` 一律丢弃（可能含 SQL/连接串/内部路径），
   因此冲突时前端只能显示固定文案。建议后续由路由通过受控 `details` 字段表达当前状态。

已确定的部分（不属于待确认）：`HTTP_ERROR` 已彻底移除；`RESOURCE_UNAVAILABLE` 更名为
`DEPENDENCY_UNAVAILABLE`;422 只回 `error_count`。

### details 规则

| 场景 | details |
| --- | --- |
| 422 | `{"error_count": n}` —— **只给条数**。Pydantic 的 `input`/`msg` 可能包含请求体原值（密码、Token），一律不回显 |
| 503（Runtime 未就绪） | `{"ready": false}` |
| 其余 4xx/5xx | `{}` |

`HTTPException.detail` **一律丢弃**：它可能被人塞进 SQL、连接串或内部路径。
业务冲突的具体说明应由路由通过受控字段表达，而不是异常文本。

## CORS（跨源）

仅当 `ELDERCARE_CORS_ORIGINS` 非空时才**挂载** `CORSMiddleware`;默认空 = 完全不启用（生产同源时正是想要的，也不多一层开销）。

```ini
ELDERCARE_CORS_ORIGINS=http://localhost:8090,http://127.0.0.1:8090
ELDERCARE_CORS_ALLOW_METHODS=GET,POST,OPTIONS            # 默认值
ELDERCARE_CORS_ALLOW_HEADERS=Authorization,Content-Type  # 默认值
```

| 项 | 取值 | 说明 |
| --- | --- | --- |
| 允许来源 | 配置的精确 origin 列表 | **不支持 `*`**,配置层直接拒绝 |
| 允许方法 | 默认 `GET/POST/OPTIONS` | 只接受 HTTP 方法名，拒绝 `*` 与未知方法 |
| 允许请求头 | 默认 `Authorization`、`Content-Type` | 拒绝 `*`、空格、逗号、分号等非法字符 |
| 凭据 | `allow_credentials=False` | 身份走 `Authorization` 头而非 Cookie，不需要 credentials 模式 |
| 暴露响应头 | `X-Request-ID` | 前端报错时可带上请求号 |
| 预检缓存 | `max_age=600` | — |

### 行为

| 场景 | 结果 |
| --- | --- |
| 允许来源的简单请求 | 200 + `Access-Control-Allow-Origin: <该来源>` + `Vary: Origin` |
| 未授权来源的简单请求 | 请求照常处理（200），但**不含** `Access-Control-Allow-Origin`,浏览器据此拒绝把响应交给页面 |
| 允许来源的 `OPTIONS` 预检 | 200，带 `Allow-Methods`/`Allow-Headers`/`Max-Age`;**在鉴权之前完成**，不会 401 |
| 未授权来源的预检 | 400，**不含** `Access-Control-Allow-Origin` |
| 来源合法但方法/请求头不在白名单 | 400 |
| Bearer 请求 | 正常鉴权；跨源可见性只由来源是否在白名单决定 |

**两点容易误判的地方**：

1. **安全边界是"来源"**,不是方法/请求头。Starlette 对"来源合法、但方法或请求头不合规"的预检返回 400 时仍会带 `Access-Control-Allow-Origin`——因为来源本身已通过校验，浏览器仍会因 400 而拒绝。测试按此语义断言。
2. **`Content-Type` 属 CORS 安全列表头**,即使没写进 `ELDERCARE_CORS_ALLOW_HEADERS` 也会被放行。要验证请求头白名单是否生效，必须用非安全列表头（如 `X-Custom-Header`）。

中间件顺序：`RequestLogMiddleware` 先加（内层）、CORS 后加（外层），因此预检在进入路由与访问日志之前就被处理。

## 公共认证接口（login / logout / me）

挂载在 `/api/common/`,由 `backend/modules/common.py` 实现，注册在 `module_index`:

```ini
ELDERCARE_ENABLED_MODULES=common     # 启用后 /api/common/* 才存在
```

| 端点 | 认证 | 说明 |
| --- | --- | --- |
| `POST /api/common/login` | **匿名** | 校验凭据 → 签发不透明令牌 |
| `POST /api/common/logout` | 需 `Bearer`(仅格式) | 注销当前令牌，幂等 |
| `GET /api/common/me` | 需有效令牌 | 当前身份 + 动态权限列表 |

> ⚠️ `common` 的挂载方式（是否受 `enabled_modules` 控制）属**待组长确认（D7）**。
> 若改为常驻，只需改 `module_index.available_providers` 与 `_collect_providers`,路由不动。

### 复用边界

| 环节 | 复用的既有实现 |
| --- | --- |
| 密码校验 | `LoginService.login` → `verify_password`（PBKDF2-HMAC-SHA256 / 100000 轮） |
| 账号枚举防护 | `LoginService` 内置 dummy hash；四类失败共用同一文案 |
| 5 次失败锁定 30 分钟 | `LoginService.login` 在行锁内维护，本模块不新增计数 |
| 令牌 | `SessionStore.login/resolve/logout`,不解析 JWT、不派生凭据 |
| 权限 | 遍历 `roles.py` 派生出的动作全集逐个 `require()`,**不维护静态表** |

**登录路由不注入 `RequestSession`**:`LoginService.login` 自己开事务并在 `sys_user` 上加
`WITH (UPDLOCK, HOLDLOCK)`;嵌进请求级 Session 会造成嵌套事务并长时间锁账号表。

### 示例

```powershell
# 登录（匿名）
curl.exe -s -X POST http://127.0.0.1:8000/api/common/login `
  -H "Content-Type: application/json" `
  -d '{"username":"comm_admin","password":"<已配置的密码>"}'
# → {"code":"SUCCESS","message":"登录成功","data":{"token":"<opaque>","token_type":"Bearer","expires_in":1800}}

# 当前身份
curl.exe -s http://127.0.0.1:8000/api/common/me -H "Authorization: Bearer <token>"
# → {"code":"SUCCESS","message":"成功","data":{"user_id":7,"username":"comm_admin",
#     "role_code":"COMMUNITY_ADMIN","org_id":21,"elder_id":null,"caregiver_id":null,
#     "audit_org":"...","permissions":["order:create","order:dispatch",...]}}

# 退出（幂等）
curl.exe -s -X POST http://127.0.0.1:8000/api/common/logout -H "Authorization: Bearer <token>"
# → {"code":"SUCCESS","message":"已退出登录","data":{"logged_out":true}}
```

### 三处**临时取值**（待确认，未定稿）

| 编号 | 待定 | 当前取值 | 定了之后改哪里 |
| --- | --- | --- | --- |
| D1 | `/me` 是否返回 `real_name` | **不返回**（`Principal` 里没有；要加需额外查 `sys_user` 或改公共组件） | `me()` 的 DTO |
| D2 | `permissions` 形态 | **平铺字符串数组** | `me()` 里那一行 |
| D8 | `logout` 是否要求令牌仍然有效 | **幂等**：只按字面值注销，已过期/不存在也返回 200 | `logout()` 加一次 `resolve` |

`logout` 幂等的理由：前端登出拿不到 200 会卡在跳转逻辑里；且 `SessionStore.logout` 只是
`dict.pop`,对未知令牌无副作用、不泄露存在性。

### 证据强度（必须照读）

| 维度 | 状态 |
| --- | --- |
| 真实 `SessionStore`（签发/解析/注销/过期） | ✅ |
| 真实 `require()` 与动作词表 | ✅ |
| 真实 HTTP（TestClient，完整中间件与异常链路） | ✅ |
| 真实 `LoginService` + `sys_user` + PBKDF2 校验 | ❌ **替身替代**(`StubLoginService`) |
| 真实账号锁定与失败计数 | ❌ 未验证（逻辑在 `LoginService`,需真实库） |
| 真实数据库 | ❌ 未连接 |

**因此不得宣称"登录已打通"**,只能说"认证接口的 HTTP 契约与 Session 集成已实现并通过替身测试"。

## M2 订单只读接口（列表 / 详情）

`backend/modules/m2/`,启用后挂载在 `/api/m2/`:

```ini
ELDERCARE_ENABLED_MODULES=common,m2
```

| 端点 | 说明 |
| --- | --- |
| `GET /api/m2/orders` | 分页列表；`page`、`page_size`、`order_status` |
| `GET /api/m2/orders/{order_id}` | 详情 21 字段 |

**第一阶段明确不支持**（`261204-11` F-06 / F-10,传入即 422 或不下发）：
`keyword`、`org_id` 筛选；`caregiver_name`、`org_name`、`work_review_status` 字段。

### 三层权限分工（都不新造）

| 层 | 位置 | 失败 |
| --- | --- | --- |
| 注册层兜底认证 | `RouterProvider("m2", …, "/m2")`（`require_auth` 默认 True） | 401，**在开会话之前** |
| 路由层 RBAC | `require(actor, "service_order:read")` | 403 |
| SQL 层 DataScope | `read_adapter.build_where` 里的 `predicate("service_order", …)` | 行级过滤 |

### 列表实现要点

| 要点 | 做法 | 原因 |
| --- | --- | --- |
| 参数模型 | `OrderListParams(PageParams)` **子类** | `PageParams` 的 `extra="forbid"` 会把独立声明的筛选参数当未知字段 422 |
| 投影 | 显式 17 列 + `label()`,不 `select(ORM 实体)` | 白名单可控，不泄漏多余列 |
| 关联 | `LEFT OUTER JOIN` elder_profile / service_item | 展示字段不能让订单行消失（否则 items 与 total 不一致） |
| 排序 | `ORDER BY order_id`（PK 唯一，无需 tie-breaker） | 分页稳定 |
| COUNT | 单表 `count(*)` + **同一份** `build_where` | 范围条件对 `service_order` 是 `IN(子查询)`,不产生 JOIN;单表计数与带 JOIN 行数相同 |
| 金额 | `f"{Decimal(v):.2f}"` | `jsonable_encoder` 会把 `Decimal("68.00")` 变成 `68.0` |
| 经纬度 | `format(Decimal(v), "f")` | 保留库内标度，不出现科学计数法 |

**核心不变量**：列表与 COUNT 必须共用 `build_where()`。
`test_m2_sql_builder` 断言两条语句的 WHERE 编译文本逐字相同——任何人给列表加筛选却忘了给 COUNT 加，测试立刻失败。

### 详情实现要点

复用 `Member2DAO.order_details()`（内含 `orders.required()` → 越权与不存在**都是 403**,不区分，防探测），再补一次查询取 `elder_name` + `remark`（视图里没有这两列）。共 21 字段。

`service_end` 是 `appointment_time + duration_minutes` 推导的**预约预计结束时间**,不是 M3 的真实签退时间，不得当工时依据。

路径参数用 `Path(gt=0, le=2147483647)`。**不要**改用 `order_validation.positive_id()`:它抛普通 `ValueError`,会被映射成 500 而不是 422。

### 证据强度

| 维度 | 状态 |
| --- | --- |
| SQL 结构（投影白名单 / JOIN 类型 / COUNT 与列表 WHERE 一致） | ✅ `test_m2_sql_builder`（stub 表） |
| HTTP 契约（信封 / 401 / 403 / 422 / total≠当前页） | ✅ `test_m2_orders`（替身仓储） |
| **真实 SQL Server 执行结果** | ❌ 未验证（无测试库） |
| **真实 DataScope 行过滤效果** | ❌ 未验证 |

SQL 结构测试用的是 stub 表，因为 `DeferredReflection` 未反射前真实表列数为 0；
**结构正确不等于执行正确**，行数、去重与范围收窄仍需真实库。

## 组件及扩展契约

- Runtime接收兼容现有Database.session()/close()、SessionStore.resolve(session,token)的结构接口，不实现第二套事务/登录逻辑。工厂只组装容器，资源获取放start/initializer，close清理部分初始化资源。
- 只有显式test profile允许 `runtime_factory` 注入；`server` profile 反向禁止注入（真实档位不接受任何外部资源，避免上线认证旁路）。`server` 的资源由 `backend/runtime_factory.py` 自行装配，见上文「三档运行模式」。
- get_session包现有session上下文，不调用begin/commit；RequestSession采用function scope，所有依赖复用同一引用，响应发送前提交/关闭。DTO在会话内物化/验证，不返回懒加载ORM，不跨后台/并发任务共享Session。
- get_principal调用resolve；require_action调用原require，DAO内部RBAC/DataScope不替代、不修改。候选Bearer只作不透明凭据，不解析JWT。WSGI认证适配器不挂到ASGI。
- RouterProvider显式注册，仅启用清单中的已提供模块，缺模块报错。注册层有认证兜底，模块还需require_action及DAO权限。A1未交付M1-M5，不注册占位业务路由。
- PageParams默认1/20，上限200，dao_kwargs映射size；PageResult是内部值，不是已经实现total查询。
- 响应候选code/message/data、code/message/details和字符串code集中于responses/config；最终前缀、错误码、Token传输/失效、范围、时间及真实库配置仍待确认。
- 不输出异常原文/SQL/连接串；验证错误只返回数量，404/405/HTTPException统一封装。未知ValueError是500，不作为用户422；未知SQL错误也只脱敏500，未虚构已完成SQL业务码解析。
- 日志只记录服务器生成请求ID、方法、路由模板、状态/耗时及固定异常分类。不记录请求体、原始URL/查询串、Authorization/Cookie、用户地址/服务记录、异常repr/栈。运行命令禁用Uvicorn默认访问日志，避免它另行记录原始URL；代理/宿主额外日志也必须按同样规则配置，A1测试验证本组件日志。

## 无数据库测试

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m pytest tests/api -q -p no:cacheprovider
```

测试自己的conftest会禁止SQLAlchemy/pyodbc真实连接，注入可观察事务/Session替身，用dependency_overrides并在结束后恢复。替身成功不等于真实SQL Server、账号认证或DataScope已验收。没有SQL Server集成测试，也不加载persistence_python/conftest.py的真实库夹具。

相关设计位于聊天outputs/m2-fastapi-design-20261204-01；实施/测试证据在outputs/m2-fastapi-a0-a2-20261204-01。该证据目录沿用中断前命名，本次实际范围仅A0+A1。
