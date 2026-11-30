# elderly-care-platform

社区居家养老智慧服务平台数据库课程设计（SQL Server 2022，`dbo` 架构）。

## 模块状态

| 成员 | 模块 | 表 / 字段 | 仓库状态 |
|---|---|---|---|
| 成员1 | 老人档案与能力评估 | 5 表 / 39 字段（含公共 `service_org`） | SQL、数据字典、测试数据已提交 |
| 成员2 | 服务下单与派单 | 3 表 / 34 字段 | 核心业务及后端已阶段性交付，PR #7已合并；v2图PR #8待合并，等待成员5方案甲及全组最终整合验收 |
| 成员3 | 护工与排班管理 | 4 表 / 32 字段 | 已合并 main |
| 成员4 | 健康监测与应急响应 + 公共账号表 | M4 3 表 / 32 字段；`sys_user` 1 表 / 18 字段 | SQL、Markdown 文档、测试数据已提交 |
| 成员5 | 补贴核算与质量监管 | 6 表 / 90 字段 | SQL 01–07 已提交，待整合 |

## 成员2当前交付（2026-11-29）

核心业务代码及后端功能已完成阶段性交付，合并后冒烟测试通过，等待成员5方案甲交付及全组最终整合验收。

收尾提交`c2ad78612870f67d8e500404023bdc71840f614e`已随[PR #7](https://github.com/whelllll/elderly-care-platform/pull/7)合并。此次fetch核对的最新origin/main为`2574ad25c39f9e5dec7b083ee5d26b8b55fd759d`，同时也是PR #7合并后冒烟基线；这是2026-11-29核对结果，不是永久固定的最终整合版本。

合并前独立库验收为SQL 53通过、Python全量222通过；合并后新执行冒烟为SQL 8通过、Python 32通过，均0失败、0跳过。ACCEPT 6项、并发14项属于合并前全量子集，阶段与子集均不重复累计。本轮仅同步文档，不连接数据库或重跑测试；上述测试写入均在独立库，未连接或写入正式Data库。

成员2 ACCEPT已检查机构及护工个人整改限制，受限禁止接新单，已接订单允许完成，保留共同事务与锁机制。[v2局部E-R图](member2/成员2ER图最终版-v2.drawio.png)已补齐5个订单属性，提交`3320d7d5635b57f2cb6f78dc11adb48ee4e31862`；[PR #8](https://github.com/whelllll/elderly-care-platform/pull/8)本次核对仍open、未合并，不能表述为已进入main。PNG保留内嵌draw.io编辑模型，不以缺少独立.drawio文件作为阻塞，历史v1保留。

完整阶段、材料及证据路径见[成员2验收报告](member2/2026-11-29_member2_final_acceptance.md)，剩余任务以[成员2待办清单](member2/待办事项与联调材料清单.md)为准。尚无全组统一最终设计文档，本轮只归档成员2材料，不创建整份课程设计报告。

## 公共共享表分工

| 公共表 | 作用 | 负责人 | 当前状态 |
|---|---|---|---|
| `elder_profile` | 老人基本档案 | 成员1 | 已有 DDL |
| `service_org` | 养老服务机构信息 | 成员1 | 已有 DDL |
| `service_item` | 服务项目目录 | 成员2 | 已有 DDL |
| `sys_user` | 公共用户账号及人员身份 | 成员4 | 正式 DDL + 基础/补充账号脚本 |

其他模块使用公共表时只引用主键，不再各自建用户表、机构表或服务项目表。

## 整合执行顺序

1. **成员1**：`member1/01_member1_tables.sql` → `03_member1_test_data.sql`
2. **成员2**：先`member2/01_member2_tables.sql` → `03_member2_service_items.sql`；待成员3正式表和成员5整改接口就绪后，再按[成员2分阶段流程](member2/README.md#路径-b-小组整合测试)部署外键、过程、视图及显式配置的订单样例，不能按模块列表先执行依赖未就绪的完整03。
3. **成员3**：四表（已合并 main），按 `member3/sql/README.md` 执行
4. **成员4**：
   - `member4/09_sys_user.sql`
   - `member4/10_sys_user_test_data.sql`
   - `member4/12_sys_user_business_accounts.sql`（护工/老人/家属/机构/审核补充账号）
   - `member4/01_schema.sql`
   - `member4/02_views_procedures.sql`
   - `member4/04_test_data.sql`
   - `member4/03_queries.sql`
   - 如果 `09` 执行时 `caregiver` 还不存在：`member4/11_sys_user_caregiver_fk.sql`
5. **成员5**：`member5/01`–`07`，并完成跨模块外键联调

成员4 的详细说明见 [`member4/README.md`](member4/README.md)，账号与角色见 [`member4/09-公共账号与人员身份.md`](member4/09-公共账号与人员身份.md)。

以上为模块入口索引；完整部署应先满足跨模块依赖。B3的28账号场景按成员4`13_b3_accounts_28.sql`执行，替代10/12而不叠加；凭据及登录验证见[Python说明](persistence_python/README.md)。

## 已知缺口

- 成员2与现有成员5接口已完成阶段性联调；后续仍需等待成员5方案甲`rectification_review_log`及T14，完成Python兼容后在新的独立整合库最终验收。
- `sys_user.caregiver_id → caregiver(caregiver_id)` 外键在 `09` 建表时自动补；如果当时 `caregiver` 不存在，再由 `member4/11_sys_user_caregiver_fk.sql` 补。
- `service_org` 目前是养老服务机构表；街道/民政账号暂不强制 `org_id`，辖区范围后续由机构表扩展或应用层配置。
- 成员3 的整合报告是合并前的历史记录，其中“缺 sys_user”已由 `member4/09_sys_user.sql` 解决。
- 所有SQL需在独立测试库按依赖顺序执行；成员2实际执行计划、JUnit及SQL日志已入库，路径见成员2验收报告，其他成员独立材料由各自核对。
