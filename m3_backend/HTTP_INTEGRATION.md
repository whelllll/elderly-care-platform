# M3 FastAPI 第四阶段接入

固定公共基准9797052251916ee8222803eb118c593a12f15b96，通过Git非快进合并引入，没有目录覆盖或另建应用。共同祖先83353c3，无冲突。
原分支feat/member3-backend保留在273a75b；备份backup/m3-before-fastapi-20261205-103619；集成integration/m3-fastapi-20261205-103619。
独立环境D:\北林\学习\数据库\课设\.venv-m3-fastapi，Python3.13.7，安装backend/requirements.lock.txt全部精确版本，pip check通过；全局环境未改。

第一批：GET /api/m3/caregivers。HTTP模型解析完整查询串并转换数值，原Service/Repository/Schema未修改。BusinessError在Router转为HTTPException，抛出工作单元，公共handler统一错误；不直接返回错误响应。

显式挂载方式：由公共create_app的router_providers传入RouterProvider('m3',m3_backend.router.router,'/m3')，Settings启用m3。正式module_index未修改，由成员2登记；没有公开匿名provider，没有写接口。

同步后回归402通过（原业务55+公共347）；第一批回归424通过（增加M3 HTTP22）。TestClient有公共依赖组合的1条弃用提示。沙箱内测试子进程曾阻塞，停止后在允许子进程运行的环境重跑通过，未改公共测试。所有HTTP测试禁用真实数据库连接，既有55项模拟测试不能计为真实SQL验收。

运行：独立环境python -B -m pytest tests/m3_backend tests/api -q，建议设置PYTHONDONTWRITEBYTECODE=1。本轮不运行真实数据库测试或登录。
