# 后端整合交付（2026-12-14）

最新回归已包含 M2 服务项目查询和四个新增订单操作。执行 `tests/api`、`tests/m3_backend`、`member1/api` 共 763 项通过，0 失败、0 跳过，耗时 58.98 秒。仅有一条既有 TestClient 弃用提示。50 项新增用例覆盖权限、状态、派单编号、工时查询和替身事务回滚。本次未连接 SQL Server。下方 711 项与 107 项为历史批次，不重复累计。

工作分支：`integration/backend-20261214`。
独立目录：`C:/Users/65770/Desktop/GitHub/elderly-care-platform-backend-integration-20261214`。
本次交付为代码整合和离线验证；没有连接 SQL Server、初始化账号或部署服务。

## 来源版本

| 来源 | 固定版本 | 整合内容 |
| --- | --- | --- |
| 公共后端 | `66a9dd6` | 认证、Runtime、异常传播、全 ASGI 生命周期日志脱敏 |
| M2 生命周期 | `dfb3e93` | 列表、详情、创建、派单、接单、开始、完成 |
| M1 | `bb1b3ec` | 老人档案 6 个接口及 M1/M2 页面适配 |
| M3 | `4f3101d` | 护工、资质、排班、工时和月统计的 9 个只读接口 |
| M5 | `80b5171` | 补贴/整改接口、请求参数对齐、真实 API 前端适配 |
| M4 公共前端 | `0f9eeb0` | 真实认证公共壳、API 客户端和健康页面 |
| 本地 M5 守卫修复 | `c6e0f63`、`85ae668` | 范围检查先于冲突查询、留痕父对象权限、限制看板范围及守卫测试 |

来源分支使用 merge 保留历史。本地 M5 修复使用 cherry-pick；其旧参数映射方案没有覆盖 M5 最新请求契约。

## 冲突处理与接线

- M3 带入的是旧公共后端和旧 M2 查询代码；已核对其相对公共基准 `9797052` 没有新增公共业务修改，保留当前公共修复和完整 M2 实现。
- M4 分支的旧订单/补贴页没有覆盖 M1/M2/M5 最新业务页面；补齐这些页面的 config/api/app 脚本加载顺序。
- `module_index` 统一注册 `common,m1,m2,m3,m5`。所有业务 provider 保持认证兜底，只有 common 登录/注销面沿用既有例外。
- M2 的 `BusinessConflict` 直接交给修复后的公共处理器，保留受控原因码；未知数据库错误仍脱敏为 500。
- M5 保留最新 `requirement` / `deadline` 输入，不接受客户端 `rectify_scope` / `restrict_flag`。不开放任何新角色权限。
- M5 新建申报/明细先运行 DAO 范围守卫，再执行远端新增的带 DataScope 冲突查询；整改留痕先校验父对象，限制看板按机构/护工收敛。
- M1/M2 在公共 real 模式启用 API 桥接；M5 以同一公共模式判定数据源，避免 Mock 登录的演示 token 被误判为真实凭据。

## 验证

Python 使用现有隔离环境：`C:/Users/65770/Documents/Codex/work/m2-fastapi-a0-a2-20261204-01/venv/Scripts/python.exe`。

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B -m pytest tests/api tests/m3_backend member1/api -q -p no:cacheprovider --tb=short --basetemp=C:/Users/65770/Documents/Codex/work/<新的唯一任务目录>/pytest --junitxml=C:/Users/65770/Documents/Codex/work/<新的唯一任务目录>/results.xml
node --test member1/test_frontend.cjs member1/test_m2_contract.cjs member1/test_public_api_bridge.cjs
```

- 最终 Python：**711 passed，0 failed，0 error，0 skipped**，63.04 秒；1 条既有 Starlette TestClient 弃用提示。
- Node：**19 passed，0 failed**。公共 API 桥接测试读取本次实际整合的 api.js。
- `node --check`：subsidy.js、m1-m2-api-bridge.js 通过；`git diff --check` 通过。
- 新增统一 server profile 的模块挂载、OpenAPI、未认证 401 和跨域 PUT 配置测试；使用替身资源。
- 真实本机 Uvicorn 子进程的异常脱敏测试已执行通过，仍不连接数据库。
- 初轮 702 passed、1 failed、1 error：漏合 M5 留痕父对象守卫，及默认临时目录访问受限。已补齐守卫并显式指定任务临时目录后全量重跑。
- 前端新增模式桥接测试首次失败是测试上下文复用方式问题；改为全新上下文后 19 项全部通过。

最终 XML：`C:/Users/65770/Documents/Codex/work/backend-integration-20261214-01/pytest-final-01.xml`。
临时目录：同任务目录的 `pytest-final-01`。重跑时使用新目录，避免 pytest 清理已有测试材料。

## 真实测试库启动

从整合目录运行，使用已安装 backend 锁定依赖的虚拟环境。先在当前进程中安全配置 `ELDERCARE_DATABASE_URL`，指向指定测试库，不把凭据写入仓库。

```powershell
$env:ELDERCARE_API_PROFILE = 'server'
$env:ELDERCARE_ENABLED_MODULES = 'common,m1,m2,m3,m5'
$env:ELDERCARE_CORS_ORIGINS = 'http://127.0.0.1:8090'
$env:ELDERCARE_CORS_ALLOW_METHODS = 'GET,POST,PUT,OPTIONS'
# 有审核单位要求时，另配 ELDERCARE_ORGANIZATION_NAMES_FILE。
python -m backend.server --host 127.0.0.1 --port 8000
```

另一个终端启动前端：

```powershell
python -m http.server 8090 --bind 127.0.0.1 --directory frontend
```

访问 `http://127.0.0.1:8090/index.html?mode=real&api=http%3A%2F%2F127.0.0.1%3A8000`。
真实登录会更新数据库中的登录时间/失败计数，应在明确的测试库范围执行。
Session 当前只支持单 worker；正式启动入口保持原有约束。

## 未完成项

1. 真实数据库认证、账号锁定/Session、角色和 DataScope，以及各模块读写回读验收。
2. M2 改派、拒单、撤回和取消已提供 [HTTP 接口与请求示例](modules/m2/README.md)。需在独立测试库核对工时限制、改派新编号、状态回读和真实回滚。
3. M3 签到、签退、审核等写接口尚未交付，完整 M2 服务链仍依赖这些接口。
4. M4 业务 HTTP Router 尚未实现；启用 m4 会明确报配置错误。健康页真实请求不能据此视为已跑通。
5. M5 整改创建授权仍为空集；整改业务完整闭环需要组长确认权限。前端真实模式仍需核验分页、字段及各角色操作。
6. B3 正式 28 账号初始化/验收、公共待确认契约和数据库错误映射不在本次整合中擅自定案。
7. 整合分支供组内联调，合入 main 的进度以 GitHub 为准。

## 推送前增量

在 `142b7d0` 之后补齐新建订单页面调用的 `GET /api/m2/service-items`，按状态筛选并分页。M2 订单查询、参数、生命周期和统一模块挂载专项共 107 项通过，含新接口的离线测试。此前 711 项为上一版全量记录，两个数字不累加。真实 SQL Server 查询和浏览器下单仍待联调。
