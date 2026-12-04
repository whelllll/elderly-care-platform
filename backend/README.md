# 公共 FastAPI A1 最小底座

本阶段只有公共组装及无数据库测试。没有M2订单列表、登录/注销或任何业务写端点；A2须另行批准。原DAO、SQL、DataScope规则及未提交Reason修复未改。

## 环境与运行

使用仓库外隔离环境，不修改全局包。已验证Python3.14.6；依赖直接版本见requirements-dev.txt，完整实际锁定见requirements.lock.txt。安装依赖仅在你自己的虚拟环境执行：

```powershell
python -m pip install -r backend/requirements.lock.txt
python -m pip check
python -m uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8600 --workers 1 --no-access-log
```

从仓库根目录运行。默认bootstrap不读数据库URL、不初始化Database、不建库迁移、不调用真实SessionStore认证；`GET /health/live`只说明进程存活；`GET /health/ready`固定503并标ready=false，测试资源也不能伪装真实数据库ready。

## 组件及扩展契约

- Runtime接收兼容现有Database.session()/close()、SessionStore.resolve(session,token)的结构接口，不实现第二套事务/登录逻辑。工厂只组装容器，资源获取放start/initializer，close清理部分初始化资源。
- 只有显式test profile允许runtime_factory注入。A1没有真实资源工厂；注入只供无DB测试，不是上线认证旁路。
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
