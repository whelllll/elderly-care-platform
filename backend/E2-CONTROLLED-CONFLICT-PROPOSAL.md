# E2-A 公共受控冲突载体：待确认与已完成准备

> **2026-12-05 后续状态：组长已确认 E2-A 四条口径，本分支已实现 `backend/conflicts.py`、公共 handler、`CONFLICT-NAMING.md` 与 `tests/api/contract/test_business_conflict.py`（53 项）。本文件保留原始提案与待确认历史；E2-B 仍未实现。**
>
> 已确认：三字段 `reason_code`/`resource_type`/`resource_id`；M1–M5 模块前缀、各模块维护原因码、不建中央枚举；`resource_id` 由业务模块先做 DataScope 后披露；无安全原因时 `details={}`。仍待确认：具体业务原因码/资源目录、披露角色、非法内部构造回退细节、E2-B 逐操作映射。

对照代码SHA：`37187f2f400bd34c4c78614c9de03b4031856b71`。原始审查时未找到组长对生产原因码、资源类型及ID披露规则的最终批准；以下内容保留当时的“未应用”记录，当前实现状态以上方后续状态为准。

## 已完成但不作为生效契约的准备

- 独立BusinessConflict原型，不继承HTTPException或ValueError；构造器不接受自由message或任意details。
- 建议字段reason_code/resource_type/resource_id；无明确原因details={}。
- 严格拒绝未知字段、隐式类型转换、bool/float/string ID、非正或超SQL INT的ID、未批准原因/资源组合。
- 原型由可信模块装配不可变Policy；没有生产枚举，只在测试中使用TEST_CONFLICT/test_resource合成值。可见资源集合必须由模块在RBAC/DataScope检查后构造，不能来自请求JSON。
- 公共handler只序列化校验后的字段，不识别M2/M5业务、不查数据库；普通HTTPException(409)继续丢弃detail。
- 返回时重新校验，返回新dict，不读取异常args、SQL、原始异常、表名、约束名、连接信息。
- ID白名单不替代原因本身的存在性保护；模块必须先确认调用者有权得知冲突。

原型与可应用补丁保存在本聊天最终交付目录 `outputs/public-backend-closeout-20261205/` 的 `e2-proposal/` 与 `E2-A-unapproved.patch`，不提交生产分支、不推送未经批准的业务契约。

## 本轮实际验证

`git apply --check <E2-A-unapproved.patch>`通过，仅检查，不应用。

将公共backend/tests/persistence_python复制到任务专属work目录后，仅在隔离副本覆盖原型，执行：

```powershell
python -m pytest tests/api/contract/test_business_conflict.py tests/api/contract/test_error_codes.py -q -p no:cacheprovider --basetemp=<任务work目录>/e2-tests
```

结果：**51 passed，1 warning**。包括22项原型/白名单/ID范围/披露/事务/普通409脱敏测试及29项既有错误码回归。没有生产业务枚举、真实SQL Server或真实DataScope验证。这51项不计入公共分支全量292项；隔离副本使用的是本轮新增4项数据库异常测试之前的错误码文件。

公共分支另实际新增4项合成pyodbc/SQLAlchemy 2601/2627异常测试，保持未分类错误500且响应/日志脱敏，**不是实施自动数据库映射**。

## 明确待组长确认

1. 是否最终采用reason_code/resource_type/resource_id？原因缺失时是否要求完整details={}，资源字段如何组合/省略？
2. 各模块允许的原因码、业务资源别名及组合目录是什么？不得把物理表/约束名作为资源类型。
3. 哪些角色、对象范围与场景允许获知具体原因或资源ID？不可见资源是否继续统一403且不附冲突信息？
4. ID是否统一SQL INT正整数，是否允许其他标识类型？
5. 是否采用模块在授权后提供可信披露Policy的机制，还是其他可审查机制？原型Policy不是已经冻结的公共API。
6. 非法内部构造如何回退：建议脱敏500，不把程序错误当客户端422；是否接受？

确认后才可将补丁移入公共分支，补齐真实业务枚举、角色×范围、恶意变异与配置业务码等测试，再专项及全量复验并复审。当前PR继续Draft；E4/E5和其他审查不因此停工。
