# M3 第一阶段后端交付

基线：origin/main 83353c3ec0fb6a76ad38d6cc826ca3daa2c2e468（已 fetch 核对）。
工作树：D:\北林\学习\数据库\课设\m3-backend
分支：feat/member3-backend

本轮交付可接入的模块适配代码，不创建公共应用、Session、认证或连接机制。

## 文件

- schemas.py：档案/资质新增、PATCH、查询、资源及分页请求响应模型；字段白名单、长度、ID、状态、日期校验。
- repository.py：复用 BaseDAO CRUD 与权限范围，补充分页 COUNT、关键词、证书号码筛选及关联名称读取；不提交事务。
- service.py：M3Service.execute(session, actor, kind, operation, payload=None, pk=None)。kind 为 caregiver/certificate；operation 为 list/get/create/patch。返回可 JSON 序列化字典。actor 只能由服务端已认证 Session 注入。
- requirements.txt：模块依赖（Pydantic 2，复用持久层依赖）。
- ../tests/m3_backend/test_service.py：独立模拟测试，不初始化 ORM、不连接数据库。

安装：python -m pip install -r m3_backend/requirements.txt
测试：python -m pytest tests/m3_backend -q
结果：25 passed。仅执行本目录测试，未运行既有数据库测试或连接脚本。

## 公共后端接入要求

1. 成员2确认 FastAPI 应用、Router 前缀、公共依赖、错误外层及提交策略后挂接本模块。当前 main 只有 WSGI 认证适配，未提供本轮要求的 FastAPI 公共接入规范；真实 HTTP 尚未交付。
2. 每个请求在现有 Database.session() 工作单元内调用 execute，actor 来自服务端会话解析，不从请求体构建。模块方法不 commit；必须在工作单元成功退出后发送成功响应。
3. BusinessError 必须抛出工作单元触发 rollback，再在 HTTP 边界以 status_code/body 转换错误。禁止在事务内吞掉异常并返回响应。提交阶段抛出的 IntegrityError/SQLAlchemyError 同样在公共边界转换为安全的409/500，不返回SQL及驱动详情。
4. HTTP query 字符串通过公共 FastAPI 参数声明转换为整数后交给严格模型，路径ID亦然；空查询参数在入口移除。响应资源为直接对象，列表为 items/total/page/page_size。
5. 证书唯一性预检查复用权限范围，数据库既有 UNIQUE(caregiver_id,certificate_no) 是并发最终保障。flush 冲突返回通用409，不能断言所有完整性错误都是重复证书。提交失败同样不得返回成功。
6. 隐藏或不存在对象统一404；角色拒绝403；该安全策略需与公共规范确认。DAO 本身仍保留既有403语义。

## 与前端窗口协调的问题（未修改前端契约）

- 契约路径 /api/caregivers、/api/caregiver-certificates 与候选 /api/m3/ 不一致，待成员2确认。
- 资质状态筛选本模块支持 certificate_status，前端接口表尚未列出此参数。
- 公共错误外层：现有WSGI认证返回 error，契约期望 code/message/details，需公共入口统一。
- 电话脱敏、编辑原值权限、标准社区选项来源及并发编辑策略仍待确认。当前仅做社区长度校验，不编造社区字典；电话按权限返回原值。

## 阻塞及限制

未取得独立SQL Server测试库连接信息，未连接或写入正式Data库。真实反射ORM、外键/唯一约束、提交回滚、写后回读及真实权限范围仍需独立库集成测试。模拟测试不等于数据库验收。
关联展示名称目前每行读取，分页上限50；有性能证据后可改为批量关联。没有版本列，本轮未声称实现并发编辑防覆盖。没有删除、排班、签到签退或其他成员模块变更。
