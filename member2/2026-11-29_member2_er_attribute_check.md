# 成员2局部E-R图字段核对

> 2026-11-30现行状态：成员5方案甲已进入 main 3775089；成员5反馈 Python 222 passed。成员2本轮在新独立库完成基线 Python 222项、成员2 SQL 8项、成员5 SQL T1—T14 14项验证，均0失败、0跳过；新增9项 Python 历史查询与跨模块联合测试通过。最终全量231项通过（含新增9项），0失败/错误/跳过，70.25秒，详见11月30日报告。具备进入全组最终整合验收的成员2阶段条件，全组最终验收尚未完成。 PR #7已合并，PR #8仍Open。详细版本、测试来源、失败记录和剩余任务见[本轮报告](2026-11-30_member2_main_integration.md)。下文旧日期结果按历史保留，不能当作本轮执行。

`rectification.review_result` 保存最新复查结论；`rectification_review_log` 保存历次历史，按 `rectify_id, review_seq` 排序。成员5 Q6 已验证唯一索引 Seek，无需额外索引。现有 ACCEPT、派单、整改限制及统一事务/锁机制保留；机构及个人受限禁止接新单，已接订单允许完成。本轮按组长最新安排新增 Python 联合测试及轻量只读 `Member5DAO.rectification_history`，复用主表权限与范围校验；不新增 ORM 模型或重复复查逻辑。SQL T14 已交付并通过，旧“等待方案甲/T14交付”不再是现行待办。


## 当前结果：v2已补齐

最新版为[成员2ER图最终版-v2.drawio.png](成员2ER图最终版-v2.drawio.png)，提交`3320d7d5635b57f2cb6f78dc11adb48ee4e31862`。2026-11-29实际核对[PR #8](https://github.com/whelllll/elderly-care-platform/pull/8)仍open、未合并；已成功提交并推送，不等于已进入main。

PNG完整性、视觉及内嵌模型均已核对，五个订单属性全部存在，原有实体关系及基数不变。文件内嵌真实`mxfile/mxGraphModel` draw.io编辑模型；没有独立.drawio文件，但保留编辑信息，不伪造源文件，也不再将独立源文件缺失列为阻塞。

## v1差异及v2对应位置（保留核对依据）

原v1文件保留为历史。下表记录v1曾缺少的属性及v2已补齐的位置，对照`成员2数据字典.docx`和`01_member2_tables.sql`的`dbo.service_order`定义；并非当前v2仍缺字段。

| 字段 | 既有类型/空值 | v2对应位置 |
|---|---|---|
| `duration_minutes` | INT，非空，>0 | 连接到“服务订单”实体，实际标签“服务时长”，对应订单时长快照（分钟） |
| `service_address` | NVARCHAR(200)，非空 | 连接到“服务订单”实体，实际标签“服务地址” |
| `service_latitude` | DECIMAL(10,7)，可空 | 连接到“服务订单”实体，实际标签“服务纬度” |
| `service_longitude` | DECIMAL(10,7)，可空 | 连接到“服务订单”实体，实际标签“服务经度” |
| `allowed_radius_m` | INT，可空 | 连接到“服务订单”实体，实际标签“允许服务半径”，单位米见数据字典 |

SQL位置：`01_member2_tables.sql`中`CREATE TABLE dbo.service_order`的`remark`之后、`order_channel`之前。Word位置：数据字典“2. 服务订单表”字段列表。三个围栏字段必须同时为空或同时非空，并满足既有范围约束。

此前“只找到v1 PNG、须等待可编辑源文件补图”属于更新前记录，已被本次v2及其内嵌模型验证替代。成员3的drawio文件属于成员3，不作修改。五项均为数据库既有字段，本次图片更新未新增字段或改变表结构；成员2独立设计材料归档不等于全组统一最终设计报告完成。
