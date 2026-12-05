# M3 第三阶段：只读 SQL Server 验证

日期：2026-12-04（Asia/Shanghai）。源码基线3eece25ed82e2fc7c190bf5f89717878a55ff7ed。没有修改公共代码、DAO、SQL、表结构或账号。

## 已执行及证据

- sqlcmd -E及Python pyodbc Windows集成认证成功，目标LAPTOP-5SQMJQQD\SQLEXPRESS / M1_Integration_Test_ElderCare；实际版本17.0.1000.7，auth_scheme=NTLM。
- sqlcmd_structure_result.txt：四表字段类型、容量、nullable、identity及外键元数据。SQL sys.columns.max_length是字节（例如NVARCHAR50为100），不是字符数。
- sqlserver_structure_result.json：SQLAlchemy检查结果、字段、PK、唯一索引、外键和ORM列清单。
- sqlserver_structure_tests.xml：最终4 passed，真实数据库结构测试；不包含业务行查询、权限范围或HTTP。
- stage3_mock_tests.xml：55 passed，模拟业务测试；不能与结构测试合称59项真实业务验收。

## 配置及环境

原python来自Anaconda，SQLAlchemy2.0.30、pyodbc5.0.1低于仓库要求，ODBC HY000未提供具体原因；不能仅据此断言失败根因。使用独立环境后连接成功，未修改全局环境。

独立环境：D:\北林\学习\数据库\课设\.venv-m3-readonly
Python3.13.7，SQLAlchemy2.0.58，pyodbc5.5.0，Pydantic2.14.4，pytest9.2.0；完整依赖见tests/m3_sqlserver/requirements.lock.txt。
ODBC Driver18，Trusted_Connection=yes、Encrypt=yes、TrustServerCertificate=yes（本机测试），5秒连接超时。无SQL登录凭据。

Database原组件仅拒绝系统库，不是指定测试库白名单。本探针硬编码唯一实例/库，不读取环境连接URL、不接受目标参数；连接成功后立即核对DB_NAME、ServerName及集成认证，再读取元数据。SQL_ATTR_ACCESS_MODE=READ_ONLY只是驱动提示，不能视作权限安全边界；本脚本没有DML/DDL、登录或账号初始化调用。

## ORM及结构结果

通过Database显式构造engine、复用prepare_models进行正式DeferredReflection（与Database.initialize相同的ORM反射路径），未运行B3账号审计或隐式全局configure。不是验证所有启动profile。
全部22表的存在性检查及Base.prepare完成，四张M3表映射为6/9/6/11列，共32列；主键为caregiver_id/certificate_id/schedule_id/work_id。
六条M3外键均启用且可信：caregiver→service_org；certificate→caregiver/service_item；schedule→caregiver；work_record→schedule/dispatch_record。
证书UNIQUE(caregiver_id,certificate_no)和工时UNIQUE(dispatch_id)通过唯一索引元数据核实。MSSQL通用get_unique_constraints不支持，探针改用get_indexes(unique=True)；首轮4 setup errors后修正，最终4 passed，不累计结果。
工时没有直接order_id；仍沿dispatch_id→dispatch_record.order_id追溯。未查询业务行，不推断基础数据导入完成。

## DAO查询验收状态

NOT RUN。S1—S3基础数据验收尚未收到完成证据，也未取得可用于本轮认证的真实测试身份/会话。没有构造假Principal、没有调用登录写入失败计数/登录时间，也没有用数据库Windows连接身份冒充业务Principal。
下一步在基础数据验收完成、身份来源明确后：同请求真实SessionStore.resolve提供actor，分别验证档案/资质/班次列表、详情、空结果、关键词/状态/机构筛选；COUNT和items同范围同条件；机构A不可见机构B，护工仅本人；真实数据期望由验收数据清单提供，不写死自增ID。未认证/不允许角色拒绝与数据范围验收分别记录。

## 可复现命令

在m3-backend根目录PowerShell：

```powershell
$env:M3_RUN_READONLY_STRUCTURE='1'
& 'D:\北林\学习\数据库\课设\.venv-m3-readonly\Scripts\python.exe' -m pytest tests/m3_sqlserver -q --junitxml=m3_backend/sqlserver_structure_tests.xml
& 'D:\北林\学习\数据库\课设\.venv-m3-readonly\Scripts\python.exe' -m pytest tests/m3_backend -q --junitxml=m3_backend/stage3_mock_tests.xml
```

未显式启用时结构测试跳过。使用独立进程避免DeferredReflection跨库全局映射污染；不运行persistence_python原有写库夹具。

## 待授权写入/回滚测试方案（本轮未执行）

1. 获得独立写入时段、真实授权测试身份及可清理数据范围；预先记录已有数据键，禁止重建/清库。
2. 档案/资质/排班分别测试新增、提交后新Session回读；PATCH只改提交字段；重复证书、无效关联、重叠、有关联派单保护失败后无部分变更。
3. 对DAO flush后强制异常并退出请求工作单元，使用新Session确认回滚；另测提交阶段失败不得发送成功。成功提交与全程回滚两类测试分开。
4. 签到→M2 START→签退→审核→M2 COMPLETE使用真实键；待审核/驳回不能完成；围栏异常说明、认可分钟上限、终态/M5引用保护；真实确认凭据待跨模块统一，不用confirmed布尔值替代。
5. 并发班次/派单/审核/M5引用及共同锁另单独授权，当前基础导入期间不执行。若需账号登录须单独明确其登录计数等写入授权。

## 公共HTTP

本轮fetch feature/member2-fastapi-backend-20261204返回couldn't find remote ref，本地9cd503f仍不存在。没有实际标准Router源码，未虚构依赖、未合并或修改公共注册。真实HTTP测试NOT RUN。
取得后先只读比较提交和依赖，制定仅M3新增Router、公共注册由成员2协调的同步方案，再接GET /api/m3/caregivers；禁止用旧设计稿冒充当前签名。
