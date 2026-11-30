# 成员2最新main兼容及跨模块联合验证（2026-11-30）

> 阶段性更新：功能验证已完成；本次仅更新Markdown交付记录，没有重新执行测试、修改业务代码/SQL或连接数据库。231/8/14分别统计，9项专项不另加。PR #8前轮公开页面复核仍Open（本次未重新查询）；53202仍待成员1确认；历史表重复部署问题已由成员5在 e708bc9 修复，待全组最终整合复验，不代表全组最终验收完成。

成员5方案甲已交付。前轮成员2已完成main 3775089兼容、轻量历史查询及Python/SQL联合验证：**最终Python全量231通过、0失败、0错误、0跳过；成员2 SQL 8通过；成员5 SQL T1—T14 14通过**。新增9项Python联合用例包含在231项中，不重复累计。具备进入全组最终整合验收的成员2阶段条件；不代表全组最终验收完成。

## 1. 版本保护、同步及PR

- 同步前：分支 `docs/member2-er-v2-20261129`，HEAD `3320d7d5635b57f2cb6f78dc11adb48ee4e31862`；16个Markdown修改，168新增/38删除，diff检查通过。
- 完整审查16份差异：为成员2交付/历史状态/凭据边界/部署说明修正，未发现新增真实密码、连接凭据、解密B3信息或无关文件。原修改完整保存在本地保护提交 `636f7451f613d9fc2b7e01ea5f24cc58439b8e5a`，并建立 `backup/member2-docs-before-main-20261130`。
- fetch后远程main：`37750893c89d603e7d5a7a674414eb4db62c1aa0`，包含 `44a2d78b9878181a2d4a0eea992b70945b391a8b`、工具提交89cf1d8及成员5后续E-R/执行计划/字典更新。
- 当前工作分支以常规merge无冲突整合main，生成本地提交 `c5e62c29fb20e9fc08ebbbdd81e41321a498d187`。本地main仍2574ad2，不将它与origin/main混淆。最终功能与文档修改留在工作区供审查。
- 2026-11-30公开页面再次核实：[PR #7](https://github.com/whelllll/elderly-care-platform/pull/7) 已Merged；[PR #8](https://github.com/whelllll/elderly-care-platform/pull/8) 仍Open。3320d7d不在origin/main历史；v2在当前工作分支，不宣称进入main。GitHub CLI未登录、API匿名403限流后改读公开页面，状态摘录见证据摘要。
- 未push、未合并远程PR、未修改远程main；未使用reset --hard、强推或丢弃修改。

## 2. 成员5改动与兼容实现

44a2d78新增8字段历史表、两条外键、唯一约束 `(rectify_id, review_seq)`、留痕触发器和SQL T14。`TR_M5_Rect_ReviewLog`在待复查状态转出时写一条历史；创建、提交不写历史；嵌套SyncFlag回写由触发层级守卫排除，避免重复。`TR_M5_Rect_SyncFlag`同事务维护restrict_flag，限制视图继续从主表读取有效整改。

`test_audit_tasks.py`实际为新增5行清理代码并调整import，使用SQLAlchemy `table()/column()`先删本fixture整改历史，再删Rectification、抽查及其他依赖，不新增模型。历史表 `FK_M5_rlog_rect` 引用整改，`FK_M5_rlog_user` 引用复查账号；本轮均启用且可信，完整回归及清理通过。

通用BaseDAO仅支持TABLE_MODELS中的22个模型，不能把未映射历史表直接传给它。按组长11月30日最新联合验收安排，本轮增加 `Member5DAO.rectification_history(session, actor, rectify_id)`：校验正整数ID，复用主表 `rectifications.required` 的读权限与数据范围，再参数化查询 `dbo.rectification_review_log`，按 `rectify_id, review_seq` 排序，返回只读行映射。没有新增ORM、索引、写接口或复查业务逻辑。

主表 `review_result` 是最新复查结论，历史表保存历次独立记录。成员5Q6已验证唯一索引Seek；本轮只核实既有索引和契约，没有重新采集Q6计划或额外建索引。01中已有同列普通索引，是否优化由成员5判断，本轮不擅自调整。

Member2DAO的accept_order仍调用action→正式usp_M2_OrderAction；真正限制读取发生在SQL过程内。ACCEPT使用当前派单真实护工，在统一事务、共同锁（机构→护工）及原保护锁内查询限制视图。机构受限影响旗下护工、个人受限影响本人；禁止接新单，START/COMPLETE允许已接订单继续完成。成员2业务代码无需为历史表修改。

## 3. 独立环境、部署及结构依据

本轮全新创建 `Codex_Persistence_Main_20261130_01`。Windows 11，Python 3.14.6（Anaconda），SQL Server 17.0.1000.7、ODBC Driver 18、Windows集成认证、本机共享内存连接。所有业务连接显式指向此独立库；master仅用于确认唯一库名未占用并CREATE DATABASE。未连接正式Data、未处理正式B3凭据、未降低全局安全设置，未覆盖或删除既有数据库。

依赖顺序：成员1/2/3及sys_user/M4/M5基础表 → 跨模块外键 → M3索引/排班触发器 → M5过程与视图 → M2过程与视图 → 其他依赖视图/过程 → M2项目 → M1基础种子及M3 BASE → 独立库M4 B3种子 → M1总览过程 → M5种子 → SQL专项 → Python基线/联合/最终全量。仅在临时副本显式启用测试写入、配置M3项目业务键，不改仓库SQL。逐文件哈希及顺序见versions.json。

初次B1/B2预检出现53202，原始部署日志未保存完整ERROR_PROCEDURE和ERROR_LINE，当时具体原因未确认。成员2未降低或绕过断言、未执行B1/B2扩展包；后续使用原M1基础种子继续接口验证。数据库旧结构、测试库部署版本、预检适用结构或数据阶段最初均需排查。随后只读诊断补充了复现信息（见第6节），但最终根因、版本适用性及处理方案仍等待成员1核实，不直接归因为成员1代码缺陷。此次专项通过不等于B1/B2统一数据链验收通过。

最新DDL部署后sys.tables/sys.columns统计如下，公共表不重复计算：

| 模块 | 表数 | 字段数 | 逐表字段数 |
|---|---:|---:|---|
| 成员1（含service_org） | 5 | 39 | 8/12/8/8/3 |
| 成员2 | 3 | 34 | service_item 9 / service_order 15 / dispatch_record 10 |
| 成员3 | 4 | 32 | caregiver 6 / certificate 9 / schedule 6 / work_record 11 |
| 成员4（含sys_user） | 4 | 50 | monitor_device 10 / vital_sign 9 / emergency_event 13 / sys_user 18 |
| 成员5 | 7 | 99 | policy 17 / application 18 / item 10 / audit_log 12 / inspection 18 / rectification 16 / review_log 8 |
| 全组 | 23 | 254 | 42个启用可信外键、4个启用触发器 |

成员5实际部署为 **7表99字段、3触发器、9存储过程、14项SQL测试**；全组4触发器包含成员3排班触发器。22是Python ORM模型数，不是当前正式表数。旧“6表90字段/全组22表”不能作为当前统计。成员5最新数据字典7表99字段与实际DDL一致。

部署后的OrderAction、两张限制视图、ReviewLog和SyncFlag触发器正文与仓库一致；核对处理了SQL Server规范化CREATE头部及护工视图动态升级分支，不将字符串差异误报为版本不一致。

## 4. 实际测试结果与来源

| 日期/执行来源 | 版本与环境 | 通过 | 失败 | 错误 | 跳过 |
|---|---|---:|---:|---:|---:|
| 11月29日成员2历史合并前SQL | 当时独立整合/模拟库；历史证据 | 53 | 0 | 0 | 0 |
| 11月29日成员2历史Python全量 | c2ad786交付对应独立库；79.45秒 | 222 | 0 | 0 | 0 |
| PR #7合并后历史SQL冒烟 | 2574ad2；独立库 | 8 | 0 | 0 | 0 |
| PR #7合并后历史Python冒烟 | 2574ad2；独立库；10.19秒 | 32 | 0 | 0 | 0 |
| 11月30日成员5此前反馈 | 成员5方案甲环境；非本轮亲自执行，具体环境以其证据为准 | 222 | 0 | 0 | 0 |
| 本轮成员2同步后Python基线 | main3775089 / 本地c5e62c2；新独立库；86.35秒 | 222 | 0 | 0 | 0 |
| 本轮成员2 SQL正式接口 | 同上独立库 | 8 | 0 | 0 | 0 |
| 本轮成员5 SQL T1—T14 | 同上独立库，原样执行已有专项 | 14 | 0 | 0 | 0 |
| 本轮新增Python联合测试首启 | URL缺少SQLAlchemy database字段；连接前门禁拒绝；0.99秒 | 0 | 0 | 9 | 0 |
| 本轮新增Python联合测试复验 | 修正运行参数；新独立库；12.32秒 | 9 | 0 | 0 | 0 |
| 本轮最终Python全量 | c5e62c2+本地DAO/测试修正，源码哈希已保存；70.25秒 | 231 | 0 | 0 | 0 |

各行独立，不相加。新增9项是最终231子集；历史ACCEPT6项及并发14项属于历史222子集。SQL和Python分别报告，不制造合计通过数。首启错误未删除日志、未放宽门禁、未扩大跳过范围；只修正测试运行URL。B1预检53202是部署前置失败，单独记录，不混入pytest通过数。

新增Python用例调用正式DAO和存储过程，在新会话查询提交结果，验证每轮自动留痕、三轮独立记录、seq1/2/3、历史未覆盖、reviewer/time、主表最新结果、两次不通过后重提、最终解除限制和恢复ACCEPT。分别覆盖机构/个人两种整改；回滚测试确认主表/SyncFlag/历史原子恢复，再复查从seq1开始；双连接测试在服务器观测真实阻塞，分别验证第一连接提交和回滚时第二复查的结果，保证一轮仅一条历史。另验证老人/家属拒绝读取、其他机构越权拒绝、无记录拒绝。

原有已接订单完成、ACCEPT个人/机构拦截、整改提交/回滚与派单并发等保留在最终全量中。本轮不是压力测试，也不是实际HTTP部署或正式账号验收。

最终数据库检查：5类PY夹具残留均0；关联PY整改历史残留0；重复(rectify_id,review_seq)为0；失效/不可信外键0；重复有效派单0。未改动成员5fixture清理逻辑，新增已提交场景复用它并通过外键清理验证。

## 5. 设计材料与文档修正范围

v2 PNG以只读方式检查视觉及内嵌mxfile/mxGraphModel，五项实际标签是“服务时长、服务地址、服务纬度、服务经度、允许服务半径”。与数据字典、逻辑关系模式、物理字段定义及最新DDL的duration_minutes/service_address/service_latitude/service_longitude/allowed_radius_m一致，三围栏字段同时空或非空约束一致。成员2三表仍34字段；Word内早期“暂定”和索引“将在后续DDL实现”按早期设计描述理解，正式映射/索引现已由DDL与元数据确认。本轮在字段核对说明中修正了此前把建议标签写成现有标签的描述；不重复绘图、不改二进制Word、保留v1及PNG编辑信息。

原16份Markdown全部复核并更新，历史测试不覆盖为新日期：

| 文件 | 修正原因 |
|---|---|
| README.md | 全组/成员5统计、当前交付、PR、方案甲和现有整合缺口 |
| member2/README.md | 最新联合结果、历史查询契约、阶段交付边界 |
| member2/2026-11-22_后端开发与联调说明.md | 加最新指引，原V2.2结果按历史保留 |
| member2/2026-11-26_member2_acceptance_record.md | 最新结果入口，保留原验收 |
| member2/2026-11-26_member2_integration.md | 最新兼容入口，保留原联调 |
| member2/2026-11-27_B3_org_binding_supplement.md | 原待成员5描述仅历史，正式B3边界保留 |
| member2/2026-11-27_member2_stage_acceptance.md | 当前阶段指引，原67项等结果不改写 |
| member2/2026-11-29_member2_er_attribute_check.md | PR复核及五项真实标签修正，保留v1依据 |
| member2/2026-11-29_member2_final_acceptance.md | 11月29日状态标为历史，新结果另建本报告 |
| member2/SQL_Server_连接恢复记录_2026-11-26.md | 原环境恢复记录保留，指向本轮独立环境结果 |
| member2/待办事项与联调材料清单.md | 按六类重排现行任务，取消旧方案甲/T14阻塞 |
| persistence_python/11.22todolist.md | 旧通知历史化，最新任务与联合结果入口 |
| persistence_python/README.md | 区分23张表与22模型，记录轻量查询及现行契约 |
| persistence_python/security/B3_CREDENTIALS.md | 区分独立库验证与正式账号授权，不披露凭据 |
| persistence_python/后端任务及需求明细.md | 最新安排/测试与旧阶段需求区分 |
| persistence_python/验收对照与修改报告.md | 本轮结果独立入口，保留11月21日历史 |

另修改persistence_python/member5_dao.py（轻量历史查询），新增persistence_python/test_rectification_history.py（9项联合测试）、本报告和evidence/2026-11-30/main-integration/最终证据。未修改其他成员SQL、设计文件或全组统一课程设计报告。历史证据目录保持原字节，已有哈希清单不受影响。

## 6. 已完成、待确认与全组待办

### 已完成

成员2订单、派单、接单及后端阶段交付；同步main 3775089；整改历史表Python兼容和轻量只读查询；新增9项联合专项、最终Python231项、成员2 SQL8项及成员5 SQL T1—T14 14项通过。上述均为独立测试库结果；成员5此前反馈的222项不是成员2本轮执行来源。未连接或写入正式Data库，未进行正式B3账号维护，不等同HTTP应用部署。

### 等待成员1核实的整合阻塞事项：53202

原始记录只有ODBC错误号/消息与Python调用栈，未取得完整ERROR字段，当时具体原因未确认。此前列举的数据库旧结构、部署版本、预检兼容性或测试数据均是需核实方向，不能仅凭编号认定成员1代码缺陷。

在前一项只读诊断中，成员2随后使用原执行副本的结构判断部分复现：ERROR_NUMBER=53202；ERROR_MESSAGE=“结构或完整性基线不符合B1/B2脚本要求。”；ERROR_PROCEDURE=NULL；ERROR_LINE=13（GO分批后第二批第13行，对应完整源文件第20行）。主动抛出位置为 `member1/成员1_B1_B2_独立测试交付包/sql/03_B1执行前只读预检.sql`，不是存储过程；B2预检也包含同一结构判断，但原轮次实际停在B1预检，未执行B2写入。

只读证据显示：预检数量口径22表/246字段/40外键/3触发器与实际23/254/42/4不同；不可信/失效外键和CHECK均为0。成员1自身5表39字段、类型/空值/IDENTITY、11个CHECK、6个默认值、5条外键、8个主键/唯一约束及3个普通索引与最新DDL核对一致（SQL Server IN→OR和Git换行规范化已区分）。这些是成员2技术观察，**成员1尚未确认最终根因、预检适用版本及处理方案，事项仍未解决**。B1/B2主要是增量数据包，本轮没有导入其新增数据，不能用“结构已部署”代替“B1/B2数据链已验收”。

成员2未擅自修改成员1DDL/SQL，未以修复53202为由改动测试数据。原功能轮次在独立库执行M1原始基础种子属于已记录部署步骤，不是针对53202的数据修补；只读诊断未写数据库。完整原命令与证据缺口见本报告第8节；进一步定位记录保留在本地独立诊断目录，待成员1核实后汇总。

### 历史表重复部署：成员5已修复，待全组最终整合复验

2026-11-30本次收尾已执行 git fetch origin，确认 origin/main 指向 `e708bc9e53640a2e12982ed143b87809a8e40782`，修复已进入远程main。同步前成员2分支HEAD为26aac72，相对最新main为本地独有5提交、远程独有1提交，工作区干净。已建立保护分支 `backup/member2-before-e708bc9-20261130`，常规merge生成本地提交 `f1b7cda`；未变基或改写原有提交，本地main分支仍为2574ad2。

本次仅静态核对成员5源文件，确认：

- e708bc9只修改 `member5/01_member5_tables.sql`，新增 `IF OBJECT_ID(N'dbo.rectification_review_log', N'U') IS NULL BEGIN ... END`。
- 守卫同时覆盖 `CREATE TABLE dbo.rectification_review_log` 与 `CREATE INDEX IX_M5_rlog_rect`，表已存在时两条语句均跳过。
- 01脚本6.x段已内置15字段旧版 `rectification` 升级：补 `rectify_scope` 列、两条CHECK及 `IX_M5_rect_blocked`；无具体护工的历史整改回填为机构级。这是既有升级逻辑，并非e708bc9新增，也不代表任意异构历史表均可迁移。
- 成员5 `member5_README.md` 第19行明确完整顺序为 **01→02→06→05→03→04→07**。另一份 `member5/README.md` 第19行仍是旧顺序01→02→06→03→04→05→07；本次按成员5明确的前述顺序记录，最终整合时需统一这处文档差异，成员2未修改成员5文件。

**连续两轮幂等测试及留痕回归通过，来源为成员5执行反馈（按本次任务提供的信息记录），不是成员2本次实际测试结果；本次未取得或新增该反馈对应的原始运行日志。** 成员2本次只完成fetch、merge、源码/文档静态核对及diff检查，未连接数据库、未执行SQL或pytest。原有231项Python结果属于前轮独立库验收，包含9项专项；不覆盖日志、不重复累计，也不据此声称e708bc9已通过成员2数据库复验。

### 等待全组完成

按组长2026-11-30最新安排，以下仍待完成，不作为成员2本轮执行结果：成员1自动化存储过程及证据推送；成员4使用34名正常老人重新执行04/14并交付结果；五模块固定最终main；最终独立整合库全链路验收；全组局部E-R图、复杂SQL、执行计划和数据字典汇总。成员1的53202待确认事项及成员5修复后的整合复验须随统一验收跟踪，不据231项通过宣称全组最终验收完成。

### 成员2个人收尾

个人课程设计报告与答辩材料、最终验收证据整理、最终Git提交及PR状态确认。PR #7已合并，PR #8本次复核仍Open；未获用户同意不push、合并远程PR或修改远程main。不擅自创建全组统一课程设计报告。

## 7. 证据及Git交付

最终证据见 [证据索引](evidence/2026-11-30/main-integration/README.md)：日志、JUnit、各轮命令/退出码、源码哈希、逐表元数据、PR状态、部署对象匹配结果及失败原因。本轮中间文件仅在 C:/Users/65770/Documents/Codex/work/m2-main-20261130-01/；输出报告副本在当前聊天outputs/m2-main-20261130-01/。没有源资料缓存、预览或重复绘图。

本次Markdown更新仅调整阶段状态、待确认事项及分工，未改写已有测试日志/证据；旧outputs报告副本按其形成时点保留，现行结论以本文件为准。

建议审查后的提交说明：`feat(member2): verify rectification history across Python and SQL`。此前最终修改留在工作区；本次按用户授权已建立本地功能/证据提交93c888c，文档与交接说明独立提交，不push。保护提交与本地merge不重写；具体本地提交号以最终审查报告和git log为准。最终git状态和diff检查记录见当前聊天 `outputs/m2-main-20261130-01/Git状态.txt`。已有.pytest_cache未清理，测试通过no:cacheprovider及显式仓库外basetemp避免写入该缓存。

## 8. 53202原命令与错误证据补充（待成员1核实）

原工作目录为仓库根目录；原部署启动命令如下，仅供追溯，不能作为本次只读检查命令重跑：

```powershell
python -B -X utf8 "C:\Users\65770\Documents\Codex\work\m2-main-20261130-01\run.py"
```

调用链为run.py第13行D.main() → deploy.py第53行run(prefix+p, ...) → deploy.py第27行cur.execute(batch)。原脚本在pytest启动前停于B1预检；该部署入口包含建库/导入，本次Markdown更新没有执行。

原会话错误为：

```text
pyodbc.ProgrammingError: ('42000', '[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]结构或完整性基线不符合B1/B2脚本要求。 (53202) (SQLExecDirectW)')
```

原deployment.log只记录成功步骤，未持久化异常正文。不能声称已存在完整原stderr日志或原始ERROR_PROCEDURE/ERROR_LINE记录。随后同一判断的只读复现取得53202、上述消息、ERROR_PROCEDURE=NULL、ERROR_LINE=13、ERROR_STATE=1、ERROR_SEVERITY=16；这些新取得字段与历史原日志分开记录。

实际执行副本为 `C:/Users/65770/Documents/Codex/work/m2-main-20261130-01/24_03_B1执行前只读预检.sql`，仅替换目标库名；源/副本哈希及执行路径保存在原versions.json。成员2只读诊断的独立命令和原始结果保存在 `C:/Users/65770/Documents/Codex/work/m1-53202-readonly-20261130-01/diagnose.py`、`diagnostic.json`、`readonly-guard.sql`。没有为本次文档更新重跑或改写这些文件。

成员1仍需确认预检适用的全库版本与数据阶段、上述只读技术观察以及最终处理方案；当前不将其标记为已解决或成员1代码缺陷。

## 9. 最终交付审查与本地提交准备（2026-11-30）

此次只读核对全部待交付文件和既有证据，无数据库连接、无测试重跑、无Python或SQL业务改动。JUnit证实231全量与222基线的用例集合差恰为新增9项，最终源码原执行哈希及设计材料核对一致。原日志/JUnit及原SHA256SUMS保持不变，首轮9个setup错误保留，不伪造全程无失败。

53202提供[可转发说明](2026-11-30_53202_handoff.md)及[本地证据补充索引](evidence/2026-11-30/main-integration/HANDOFF_README.md)。仍等待成员1及整合负责人确认，不修改预检、不认定成员1DDL已证实有缺陷。

当前分支已承载v2图、636f745文档保护提交及c5e62c2 main同步，适合继续保存成员2交付；不切换、不变基、不重复提交历史内容。PR #8本次公开页面复核仍Open。获准推送后需将PR说明与扩大的Python/文档交付范围对应；此次不修改远程PR。

本地提交分为“Python轻量查询/联合测试/证据”（93c888c，29文件）和“成员2文档/53202交接说明”（独立文档提交，具体编号以git log为准）两部分。仅本轮证据目录增加.gitattributes禁用文本换行转换，避免core.autocrlf影响校验；不改全局设置。不提交缓存、仓库外临时脚本/SQL副本、数据库备份、DPAPI凭据或无关成员文件；现有日志的不同测试轮次和格式均为必要证据，不删除。

最终交付审查再次确认：本地原16份文档保护提交636f745仍为祖先，后续阶段性更新随独立文档提交保存；没有重复提交保护提交中的原有差异。最终提交流水与完整文件清单保存于当前聊天outputs/m2-delivery-review-20261130-01/。所有提交只在本地，功能分支正常推送在技术上可行，仍需用户明确同意后才执行；全组最终验收不因本地提交完成而完成。

## 10. e708bc9收尾范围与验证边界（2026-11-30）

本次安全同步保留26aac72、93c888c、636f745等全部原有本地提交、231项Python验收及全部历史证据；成员5SQL仅随远程main合并引入原修复，成员2没有编辑任何SQL。本次文档提交仅更新成员2相关现行状态及复验待办。PR状态沿用原记录，未在本次重新查询；未push、未合并远程PR、未新增业务功能、未连接数据库。最终本地提交号与Git状态见本次聊天交付。

收尾静态验证：git diff --check通过；原SHA256SUMS.txt的21条及HANDOFF_SHA256SUMS.txt的26条分别全部匹配（清单有重叠，不累计为测试数）。相对26aac72，member2/evidence及Python源码/测试无差异；成员1/3/4/5目录与本次origin/main一致。原有本地提交及e708bc9均为当前HEAD祖先。
