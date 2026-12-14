# 公共 FastAPI 后端

> 2026-12-14 整合分支更新：已合入公共异常传播修复、M1、M2、M3 只读接口、
> M5 最新业务接口及前端适配，并登记 common/m1/m2/m3/m5。
> 下文“公共 PR 不含业务路由”等描述是原公共交付范围，不能作为当前整合分支的模块清单。
> 统一启动、来源版本、测试结果和未完成项见 [整合说明](INTEGRATION-20261214.md)。

本分支提供公共组装、Runtime 三档、公共认证 login/me/logout、统一响应与错误码、CORS、E2-A 受控冲突载体，以及无数据库测试。已包含 `02e1044` 的 E1/E3 修复：可空 real_name 与幂等注销。

公共 PR **不交付 M1–M5 业务 Router**，不包含 M2 列表/详情、订单创建/生命周期或 Reason 便捷入口与批次透传修复。基线中的既有 DAO、SQL、DataScope 保留原样；本 PR 不修改持久层。

**E2-A 已实现**：按组长 2026-12-05 确认，新增独立 `BusinessConflict` / `ConflictPolicy`，固定 `reason_code` / `resource_type` / `resource_id` 三字段；原因码按 M1–M5 前缀、资源类型用业务别名、ID 为正 SQL INT；无安全原因时 `details={}`。`resource_id` 必须先由业务模块完成 RBAC/DataScope 并放入 `visible_resources`，公共 handler 不查库、不代替授权。**E2-B 仍未实现**：不把 2627/2601/THROW/ValueError 自动映射为 409，候选仅见 `E2-DATABASE-MAPPING-REVIEW.md`。普通 `HTTPException(409)` 仍丢弃 detail、`details={}`。

## 环境与运行

使用仓库外隔离环境，不修改全局包。依赖直接版本见requirements-dev.txt，锁定版本见requirements.lock.txt；本轮实测环境与结果见交接报告。安装依赖仅在你自己的虚拟环境执行：

```powershell
python -m pip install -r backend/requirements.lock.txt
python -m pip check
python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

从仓库根目录运行。默认bootstrap不读数据库URL、不初始化Database、不建库迁移、不调用真实SessionStore认证；`GET /health/live`只说明进程存活；`GET /health/ready`固定503并标ready=false，测试资源也不能伪装真实数据库ready。

> 开发联调端口统一为8000（前端8090）。上面的命令为bootstrap；真实server使用下方入口，本轮没有执行真实连接。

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
$env:ELDERCARE_ENABLED_MODULES = 'common'      # 留空 = 不挂模块；本公共分支仅实现 common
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
| `ELDERCARE_ENABLED_MODULES` | 空 | 配置名称允许 `common`/`m1`..`m5`，本分支实际仅登记common；空 = 不挂模块 |
| `ELDERCARE_ORGANIZATION_NAMES_FILE` | 无 | 见上 |
| `ELDERCARE_CORS_ORIGINS` | 空 | 中间件已接线；非空时启用精确来源白名单，见下 |
| `ELDERCARE_SESSION_IDLE_SECONDS` | 1800 | 空闲期限，上限 1800 |
| `ELDERCARE_SESSION_MAX_SECONDS` | 28800 | 绝对期限，上限 28800，且不得短于空闲期限 |

`ELDERCARE_DATABASE_URL` 刻意**不进入** `Settings` 对象：它是凭据，而 `Settings` 会被打印、被断言、进测试快照。

`ELDERCARE_API_PREFIX` 默认为 `/api`。CORS方法/请求头变量见下方。`ELDERCARE_API_PROFILE` 与持久层B3审计使用的 `ELDERCARE_PROFILE` 不同；真实账号清单和数据库启动条件需另行验收。`.env.example` 不自动加载。

### 必须 `--workers 1`

`SessionStore` 是**进程内字典**（`persistence_python/security/session.py`）。多 worker 时令牌只在其中一个进程有效，表现为**随机 401 且不可复现**。
单进程下这是安全的；多进程需要共享会话存储，属未决架构变更，本阶段不做，也不假装支持。

server 部署使用 `python -m backend.server`：入口固定 `workers=1`、关闭 reload、强制 lifespan，
传入 `--workers 2` 或设置 `WEB_CONCURRENCY` 为非 `1` 值会在启动前非零退出。
Runtime 也会在读取数据库 URL 前拒绝 multiprocessing 派生进程（包括 Uvicorn 多 Worker）。
不要直接用多 Worker 的 Uvicorn 命令：虽然子进程会拒绝初始化，其 supervisor 仍可能重启子进程。
此护栏针对支持的单进程启动方式，不提供跨主机/多个独立实例的会话一致性。

### 已实现能力与未交付边界

| 项 | 状态 |
| --- | --- |
| `/api/common/login`、`/me`、`/logout` | 已实现HTTP契约与Session集成；真实账号及数据库尚未验收 |
| M1–M5业务路由 | 本公共分支不交付，登记表只有common；业务PR分别接入 |
| `CORSMiddleware` | 已接线，非空origins时启用 |

启用未实现的模块会得到明确错误而不是 404：

```text
backend.runtime.RuntimeConfigurationError: 模块 'm2' 尚无路由实现，不能启用；已实现模块：['common']
```

### server profile 的失败语义（进程/替身测试，不等于真实库验收）

```powershell
$env:ELDERCARE_API_PROFILE = 'server'   # 不设 ELDERCARE_DATABASE_URL
python -m backend.server --port 8011
# 退出码 3；stderr: RuntimeConfigurationError: server profile 必须提供 ELDERCARE_DATABASE_URL；拒绝以缺省配置启动。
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

演示令牌（仅此独立示例，非真实账号；示例应用不实现login）：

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
| 真实账号认证 | ❌ 未使用，令牌为示例常量；此示例没有login，正式common另行启用 |
| 真实 DataScope 规则 | ❌ 未验证，示例只演示"过滤器必须在取数前生效"的位置，规则未复制 |
| 真实 RBAC 规则 | ✅ 复用 `persistence_python.permissions.require()`,与业务同一函数 |

因此 `/health/ready` 恒 503 —— 这不是缺陷，是"示例而非真实服务"的自证。

**给 M2 实现留的坑**：`PageParams` 带 `extra="forbid"`,同路由上另起的查询参数会被它当未知字段拒掉（合法筛选也 422）。
筛选字段必须并入同一查询模型（示例里的 `OrderListParams` 继承 `PageParams`），否则 `order_status` 直接不可用。

示例不占用 `/api/m1`..`/api/m5` 与 `/api/common` 的任何路径；仅在此独立示例应用中这些路径404。正式应用启用common后提供认证接口，本公共分支不提供M2业务接口。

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
| 401 | `AUTHENTICATION_REQUIRED` | 需要有效登录会话。 | 需要认证的接口无/坏/过期token；登录失败；logout令牌状态除外 |
| 403 | `ACCESS_DENIED` | 不允许访问该资源。 | RBAC 拒绝、越权、对象不存在 |
| 404 | `NOT_FOUND` | 请求的资源不存在。 | 路由不存在 |
| 405 | `VALIDATION_ERROR` | 该资源不支持此请求方法。 | 方法不匹配（见下） |
| 409 | `CONFLICT` | 当前状态不允许该操作。 | 业务状态冲突 |
| 422 | `VALIDATION_ERROR` | 请求参数不合法。 | 参数/查询模型校验失败 |
| 500 | `INTERNAL_ERROR` | 服务器暂时无法完成请求。 | 未识别异常 / SQLAlchemy 异常 |
| 503 | `DEPENDENCY_UNAVAILABLE` | 依赖服务不可用，请稍后重试。 | Runtime 未就绪等 |

未列出的状态按 4xx→`VALIDATION_ERROR`、5xx→`INTERNAL_ERROR` 归类兜底。

### 三处取舍（固定码/固定文案仍 **待组长确认**）

> 状态标记：`待组长确认`。在确认前不得对外宣布为最终规范。
> E2-A 已按组长确认实现受控冲突载体；普通错误的固定文案仍保持现状。

1. **`INTERNAL_ERROR` 是兜底码，不在 6 个业务码里。** `待组长确认`。
   任务书给的 6 个码没有"服务端自身出错"这一档；
   若把 500 也映射成 `DEPENDENCY_UNAVAILABLE`,会把程序缺陷伪装成"依赖抖动"，排障时误导最深。
   若组长要求严格只保留 6 个码，需要明确 500 的归属，本模块不私自决定。
2. **405 没有独立业务码。** `待组长确认`。方法不被支持属于"请求形式不被接受",归 `VALIDATION_ERROR`。
   要区分 404/405 的客户端，请看 HTTP 状态码；业务码层面不为此新增第 7、8 个码。
3. **409 默认不携带业务说明。** 普通 `HTTPException(409)` 的 `detail` 一律丢弃（可能含 SQL/连接串/内部路径），
   只返回固定文案与 `details={}`。E2-A 允许模块显式抛出 `BusinessConflict` 携带白名单字段；
   公共 handler 不查数据库、不执行 DataScope。

E2-A 已实现独立 `BusinessConflict` / `ConflictPolicy`：原因码按 M1–M5 前缀、资源类型用业务别名、ID 为正 SQL INT；无安全原因时 `details={}`。`resource_id` 的可见性由业务模块在抛出前完成 RBAC/DataScope，公共 handler 不代替授权。E2-B 仍未实现：不将 2627/2601/THROW/ValueError 自动转换 409；M2 511xx、M5 521xx 与底层错误仍需逐项按操作语义确认。未知错误继续 500 脱敏。405 Allow 头保留列为后续事项。命名规范见 `CONFLICT-NAMING.md`。

已确定的部分（不属于待确认）：`HTTP_ERROR` 已彻底移除；`RESOURCE_UNAVAILABLE` 更名为
`DEPENDENCY_UNAVAILABLE`;422 只回 `error_count`。

### details 规则

| 场景 | details |
| --- | --- |
| 422 | `{"error_count": n}` —— **只给条数**。Pydantic 的 `input`/`msg` 可能包含请求体原值（密码、Token），一律不回显 |
| 409（`BusinessConflict`） | 仅含白名单 `reason_code` / `resource_type` / `resource_id`；无安全原因时 `{}` |
| 503（Runtime 未就绪） | `{"ready": false}` |
| `/health/ready` 未就绪 | 另含 profile 与 injected_resources_initialized；不泄露连接信息 |
| 其余 4xx/5xx | `{}` |

`HTTPException.detail` **一律丢弃**：它可能被人塞进 SQL、连接串或内部路径。
`BusinessConflict` 是唯一受控例外：只序列化构造时已校验、且模块已确认可见的字段。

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
| 允许来源的简单请求 | 保留端点实际状态，附加 `Access-Control-Allow-Origin: <该来源>` 与 `Vary: Origin` |
| 未授权来源的简单请求 | 请求照常处理，保留端点实际状态；不含ACAO，浏览器拒绝页面读取；CORS不替代认证 |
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
| `POST /api/common/logout` | 可缺失或格式错误 | 有效Token撤销；无效/过期/已撤销/缺失统一成功，重复调用不异常 |
| `GET /api/common/me` | 需有效令牌 | 当前身份、可空real_name、动态平铺权限列表 |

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

登录成功和认证失败均设置Cache-Control:no-store与Pragma:no-cache。权限计算只将AccessDenied/AuthenticationError视为不可用，意外内部故障继续500脱敏，不能变为空权限成功。

E1只用当前请求Session，按认证actor.user_id参数化查询sys_user.real_name一列；允许null，不改变Principal，不返回phone/email/auth_version/scope/凭据。E3不调用resolve，不暴露令牌状态且不影响其他会话；Runtime未就绪仍503，SessionStore真实故障仍500。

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
#     "real_name":null,"role_code":"COMMUNITY_ADMIN","org_id":21,"elder_id":null,"caregiver_id":null,
#     "audit_org":"...","permissions":["order:create","order:dispatch",...]}}

# 退出（幂等）
curl.exe -s -X POST http://127.0.0.1:8000/api/common/logout -H "Authorization: Bearer <token>"
# → {"code":"SUCCESS","message":"已退出登录","data":{"logged_out":true}}
```

### 契约确认状态

| 编号 | 待定 | 当前取值 | 定了之后改哪里 |
| --- | --- | --- | --- |
| D1 | `/me` 返回 `real_name` | 组长已确认，已实现；当前请求Session受控查询，只查本人一列，可空 | 真实库验证待执行 |
| D2 | `permissions` 形态 | **平铺字符串数组** | `me()` 里那一行 |
| D8 | `logout` 幂等注销 | 组长已确认，已实现；无效/过期/已撤销/缺失均成功 | 不加resolve；真实环境验证待执行 |

`logout` 按组长确认采用幂等语义。SessionStore对Token取摘要后移除会话，对未知令牌无副作用、不泄露存在性。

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

## 组件及扩展契约

- Runtime接收兼容现有Database.session()/close()、SessionStore.resolve(session,token)的结构接口，不实现第二套事务/登录逻辑。工厂只组装容器，资源获取放start/initializer，close清理部分初始化资源。
- 只有显式test profile允许 `runtime_factory` 注入；`server` profile 反向禁止注入（真实档位不接受任何外部资源，避免上线认证旁路）。`server` 的资源由 `backend/runtime_factory.py` 自行装配，见上文「三档运行模式」。
- get_session包现有session上下文，不调用begin/commit；RequestSession采用function scope，所有依赖复用同一引用，响应发送前提交/关闭。DTO在会话内物化/验证，不返回懒加载ORM，不跨后台/并发任务共享Session。
- get_principal调用resolve；require_action调用原require，DAO内部RBAC/DataScope不替代、不修改。候选Bearer只作不透明凭据，不解析JWT。WSGI认证适配器不挂到ASGI。
- RouterProvider显式注册，仅启用清单中的已提供模块，缺模块报错。本公共分支只提供common，不注册M1-M5占位路由。require_auth默认True；common由路由契约分别保护。缺失/格式错误令牌可在开Session前拒绝，令牌有效性校验需要请求Session。
- PageParams默认1/20，上限200，dao_kwargs映射size；PageResult是内部值，不是已经实现total查询。
- 响应code/message/data与code/message/details、字符串业务码集中于responses/config。默认前缀/api、Bearer传输、D1/D8按已确认契约实现；D7、expires_in语义（当前空闲期限）、E2字段及其他未决项不自行冻结。
- 不输出异常原文/SQL/连接串；验证错误只返回数量，404/405/HTTPException统一封装。未知ValueError是500，不作为用户422；未知SQL错误也只脱敏500，未虚构已完成SQL业务码解析。
- 日志只记录服务器生成请求ID、方法、路由模板、状态/耗时及固定异常分类。不记录请求体、原始URL/查询串、Authorization/Cookie、用户地址/服务记录、异常repr/栈。运行命令禁用Uvicorn默认访问日志，避免它另行记录原始URL；代理/宿主额外日志也必须按同样规则配置，A1测试验证本组件日志。

## 无数据库测试

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:TEMP='C:\Users\65770\Documents\Codex\work\<任务标识>'
$env:TMP=$env:TEMP
python -m pytest tests/api -q -p no:cacheprovider --basetemp="$env:TEMP\pytest"
```

测试自己的conftest会禁止SQLAlchemy/pyodbc真实连接，注入可观察事务/Session替身，用dependency_overrides并在结束后恢复。替身成功不等于真实SQL Server、账号认证或DataScope已验收。没有SQL Server集成测试，也不加载persistence_python/conftest.py的真实库夹具。

本轮公共分支 `tests/api` 为 **345 passed**（含 E2-A 53 项），仍为无数据库测试；原混合分支 355 项和旧公共切点 279 项不是本公共分支成绩。实际命令、环境、结果及审查结论见公共后端收尾交接报告。

本轮没有连接真实数据库。真实SQL Server Runtime、LoginService/sys_user/PBKDF2登录、锁定与失败计数、真实HTTP查询及DataScope均尚未验收。统一环境已有准备报告，不等于公共后端验收；不引用M3/M5独立测试库成果作为统一验收。M1/M2/M3/M5业务模块在各自PR和后续联调中完成。
