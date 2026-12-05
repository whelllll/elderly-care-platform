# rectification:create 权限审查（未开放权限）

日期：2026-12-05，以静态源码审查为主；未修改roles.py、业务代码、其他成员分支，未连接数据库。

| 对象 | 实际SHA |
|---|---|
| 公共后端审查基线 | `37187f2f400bd34c4c78614c9de03b4031856b71` |
| M5远端feature/member5-subsidy-pages | `0492213cf7e6eb9bad353c358e47916aaf955ac3` |
| 两版本roles.py Git blob | `2397a92b1573dc22b3f3fbc9192204ad24c01acd` |

已重新ls-remote核验远端；roles.py、guards.py、data_scope.py、member5_dao.py在两版本间无差异。

## 结论与明确证据

BUSINESS["rectification:create"]确实为空集，全部八角色（包括SYS_ADMIN）拒绝。但这是现有实现与测试明确维护的策略，不能直接当遗漏开放。

- `permissions/roles.py:46`：空集。
- `permissions/guards.py:16-24`：业务动作授权失败后，create不会落入表级write授权，最终拒绝。
- `test_member2_delivery.py:29-43`：民政业务动作只允许account:password，遍历全部BUSINESS校验。
- 同文件`:54-75`：街道/民政DAO创建整改明确在数据库访问前拒绝403。
- `test_business.py:38`明确注明：“方案A未授权监管账号创建整改；隔离夹具使用正式过程准备限制，不能伪造角色授权。”

独立库“整改创建成功”需区分HTTP/DAO与直接调用正式SQL过程/夹具，后者不能证明业务权限已获批准。

## 角色×相关权限

✓仅表示合法身份绑定下RBAC允许，仍须范围与业务检查。

| 角色 | quality_inspection:read | quality_inspection:write | rectification:read | rectification:create | rectification:submit | rectification:review |
|---|---|---|---|---|---|---|
| COMMUNITY_ADMIN | ✓ | — | ✓ | — | — | — |
| ELDER | — | — | — | — | — | — |
| FAMILY | — | — | — | — | — | — |
| CAREGIVER | — | — | ✓ | — | — | — |
| ORG_MANAGER | ✓ | — | ✓ | — | ✓ | — |
| STREET_SUPERVISOR | ✓ | — | ✓ | — | — | ✓ |
| CIVIL_SUPERVISOR | ✓ | ✓ | ✓ | — | — | — |
| SYS_ADMIN | ✓ | — | ✓ | — | — | — |

依据roles.py:5-50、guards.py:5-24。SYS_ADMIN读取特权不等于业务写授权。CIVIL_SUPERVISOR有STAFF_READ+公共读取（21类）、仅quality_inspection表写、仅account:password业务动作；无派单、补贴审核/拨付、整改创建/提交/复查。

quality_inspection:write仅授予民政，不能推导其拥有rectification:create。`base_dao.py:10-12,70-73`将抽查/整改列为受控表，普通CRUD写入口不可代替业务入口。

## 业务关系与依赖

| 位置（persistence_python前缀，除注明者） | 事实 |
|---|---|
| member5_dao.py:48-66 | 创建抽查要求quality_inspection:write，检查对象并用actor.user_id留痕 |
| member5_dao.py:176-187 | 创建整改独立要求rectification:create，检查抽查、机构、护工后调用过程 |
| M5 head backend/modules/m5/router.py:283-295 | HTTP创建整改也先require该动作 |
| member5/06_member5_procedures.sql:329-332,353-376 | 机构/护工整改，抽查存在、匹配及重复检查 |
| 同SQL:394-398 | 创建“待整改”且restrict_flag=Y的记录 |
| member2/06_member2_procedures.sql:199-205,255-256 | 派单与接单受整改限制影响 |
| order_batch.py:89-90 | 批次派单读取限制视图 |
| backend/modules/common.py动作目录/permissions_of | 放权后me.permissions动态增加该动作 |

未发现M1/M2/M3直接调用rectification:create；M2依赖其限制效果，因此授权具有跨模块业务影响。

## 授权建议与扩大风险

可向组长提出“仅CIVIL_SUPERVISOR创建、机构提交、街道复查”的候选，但这是新增能力，当前不修改。

重要范围风险：roles.py:4将民政列入REGIONAL_ROLES，data_scope.py:40-43对其predicate直接true()；create_rectification未要求inspection.inspector_id==actor.user_id，SQL过程也不接收当前用户来做Python角色授权。因此只加一个角色将允许在现行方案A全量机构/抽查范围内创建整改，不能宣称仅本人抽查或本行政区域。机构级整改还会影响整家机构接新单。

DAO只对部分护工/机构/护工抽查做一致性检查；机构级从订单抽查生成整改时，目标机构与订单的完整绑定依据仍需明确，不能只相信请求org_id。

## 关联阻塞：M5 Router与DAO参数不匹配

实际M5 head `0492213` 的router.py:290-295传rectify_scope、rectify_requirement、rectify_deadline、restrict_flag；DAO member5_dao.py:176-177只接受problem_desc、requirement、deadline等，不接受上述四参数。

当前403掩盖该路径；若仅开放角色，后续会发生参数TypeError，不能完成HTTP创建验收。建议由成员5按批准契约对齐参数；范围/限制标志遵循服务端与SQL规则，不因请求字段存在而开放控制。本轮未修改。它阻塞M5创建整改HTTP验收，不要求公共PR混入M5业务修复；不可绕过require解决。

## 测试覆盖及本轮实际结果

| 文件 | 当前覆盖 |
|---|---|
| test_member2_delivery.py:29-51 | 监管全部BUSINESS、STAFF_READ、表写矩阵 |
| 同文件54-75 | 两监管角色五类DAO入口（含整改）在数据库访问前拒绝 |
| test_security.py:45-58,61-71 | 民政派单/其他表写/复查拒绝，民政抽查写与街道复查允许 |
| tests/api/contract/test_common_auth.py动作目录测试 | 包含动作，不代表允许角色 |
| test_business.py:28-44 | 正式过程隔离夹具；显式声明未授权监管创建 |

本轮额外运行器在内存中将pyodbc.connect、sqlalchemy.create_engine、Engine.connect/raw_connection、Database.initialize均置为拒绝，未请求数据库fixture，然后pytest.main执行与下列选择等价的参数：

```powershell
python -B -m pytest persistence_python/test_member2_delivery.py -q -p no:cacheprovider -k "complete_supervisor_action_matrix or denied_dao_entries_return_http_403_before_database" --basetemp="C:/Users/65770/Documents/Codex/work/public-backend-closeout-20261205/m5-review/pytest"
```

**12 passed,16 deselected in 0.64s**。日志：`C:/Users/65770/Documents/Codex/work/public-backend-closeout-20261205/m5-review/rbac-existing-denials.log`。仅证明当前拒绝与前置检查，不证明建议新授权、HTTP、SQL或统一库验收。

批准后测试：八角色允许/拒绝矩阵；401/403在DB前拦截；me仅增加批准动作；本人/他人抽查、同/跨机构、订单/护工抽查、机构/护工级范围；Router→DAO形状；服务端推导org/范围/限制；重复并发、事务审计回滚；真实M5→M2限制效果另做独立库验收。

## 需组长明确回答

1. 是否仅授权CIVIL_SUPERVISOR创建，还是保持空集并由其他流程生成？
2. 可处理其他民政账号的抽查，还是仅本人？
3. 是否批准方案A全量机构范围？如需行政范围，依据是什么？
4. 机构级整改能否从订单抽查创建，目标机构是否由订单/派单在服务端推导？
5. 是否保持民政创建、机构提交、街道复查分工，不赋予民政提交/复查？
6. 创建是否立即限制接新单（当前SQL固定Y）？前端restrict_flag是否移除或禁止控制？

## 完整READ/WRITE矩阵

P=service_item、subsidy_policy。L=elder_profile、ability_assessment、care_plan、care_plan_item、service_order、dispatch_record、monitor_device、vital_sign、emergency_event、subsidy_application、subsidy_application_item。T=L加service_org、caregiver、caregiver_certificate、caregiver_schedule、work_record、quality_inspection、rectification、subsidy_audit_log。

| 角色 | READ（含P） | WRITE |
|---|---|---|
| COMMUNITY_ADMIN | T∪P | elder_profile、ability_assessment、care_plan、care_plan_item、service_item、monitor_device、vital_sign |
| ELDER/FAMILY | L∪P | 无 |
| CAREGIVER | P加elder_profile、care_plan、care_plan_item、service_order、dispatch_record、caregiver、caregiver_certificate、caregiver_schedule、work_record、emergency_event、monitor_device、vital_sign、rectification | vital_sign |
| ORG_MANAGER | T∪P | caregiver、caregiver_certificate、caregiver_schedule |
| STREET_SUPERVISOR | T∪P | 无 |
| CIVIL_SUPERVISOR | T∪P | quality_inspection |
| SYS_ADMIN | require允许resource:read，DAO仍限已知模型 | sys_user |

个人/机构身份必须有合法绑定。READ不替代DataScope。

## 全部27项BUSINESS矩阵（按允许角色列出，未列角色均拒绝）

| 动作 | 允许角色 |
|---|---|
| order:create | COMMUNITY_ADMIN, ELDER, FAMILY |
| order:dispatch / order:reassign / order:withdraw | COMMUNITY_ADMIN |
| order:accept / order:reject / order:start | CAREGIVER |
| order:complete | COMMUNITY_ADMIN, CAREGIVER |
| order:cancel | COMMUNITY_ADMIN, ELDER, FAMILY |
| work:checkin / work:checkout | CAREGIVER |
| work:review | ORG_MANAGER |
| emergency:raise | COMMUNITY_ADMIN, ELDER, FAMILY, CAREGIVER |
| emergency:accept / emergency:close | COMMUNITY_ADMIN, CAREGIVER, ORG_MANAGER |
| subsidy:create / subsidy:details | COMMUNITY_ADMIN |
| subsidy:audit / subsidy:assign | COMMUNITY_ADMIN, STREET_SUPERVISOR |
| subsidy:community_audit | COMMUNITY_ADMIN |
| subsidy:street_audit | STREET_SUPERVISOR |
| subsidy:pay | 无 |
| rectification:create | 无 |
| rectification:submit | ORG_MANAGER |
| rectification:review | STREET_SUPERVISOR |
| account:manage | SYS_ADMIN |
| account:password | 全部八角色 |

本审查新增业务代码提交：无。建议尚未实施；仅将报告提交到公共功能分支。
