# 成员5 第三轮审计验收证据（组长《第三轮全面审计结果同步》成员5 部分）

- 源码 commit：70c5bea4331e1019b449ea9b09ce9e27f4274915（main，父提交 c24881e，
  已推入 origin/main 并经 merge-base 祖先校验）
- 执行环境：SQL Server 2022 (RTM) 16.0.1000.6 / 实例 PC-20250525BWKB /
  Windows 认证 / ODBC Driver 18 + pyodbc
- 测试库（均独立，正式 Data 库零写入）：
  - ElderCareIntegration（rebuild_db.py 全新重建整合库）
  - Codex_Persistence_T12（pytest 专用隔离库）

## 材料清单

| 文件 | 内容 | 结论 |
|---|---|---|
| 成员5_T1-T15完整测试日志_70c5bea.txt | 结构验收 + T1–T15 逐项 + 汇总（专项提取） | PASS 15 / FAIL 0 / SKIP 0 |
| 成员5_pytest回归日志_70c5bea.txt | pytest 隔离库逐用例 verbose 输出 | 222 passed in 85.97s |
| 成员5_关联验收脚本_订单工时申报_70c5bea.sql | 订单→工时→申报 只读核对（段0–段3） | 工具，无写入 |
| 成员5_关联验收预跑_70c5bea.txt | 关联验收脚本在演示环境的预跑输出 | 段2 结构核对 4 项全 PASS |
| 成员5_索引恢复实测_70c5bea.txt | 组长要求③：删索引→重跑01→恢复 | PASS（0→1） |
| 成员5_实际测试库信息_70c5bea.txt | 实例/库/连接串/重建顺序/证据对应关系 | — |
| 成员5_第三轮材料交付说明_70c5bea.txt | 链路说明 + 工时三场景申报口径 + 执行条件 | — |

## 关联验收口径（与组长「11 通过 / 3 驳回 / 6 待审核，不强行完成」一致）

- 工时通过（11 条）→ 必须申报且 verify_result=通过，valid_hours 与
  effective_minutes 勾稽、金额勾稽 subsidy+self_pay<=service_amount
- 工时驳回（3 条）/ 待审核（6 条）→ 未申报即 PASS；已申报则不得按「通过」计入
- 无工时 → 明细若存在必为「工时缺失」（TR_M5_Item_Guard 规则3 自动标记）

## 正式关联验收前置（待组内完成）

成员2 PR #8 合并（20 条专用订单映射）→ 成员3 CHECKIN 工时（11/3/6，
含围栏场景）→ 全新独立整合测试库结构部署 → 执行关联验收脚本 → 五模块全链路。
预跑日志显示：当前演示环境 work_record=0，20 条明细全部被自动标记「工时缺失」，
自动标记链路经真实数据实证；演示数据不替代真实业务链验收。
