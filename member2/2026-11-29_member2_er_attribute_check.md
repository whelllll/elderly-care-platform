# 成员2局部E-R图字段核对

## 当前结果：v2已补齐

最新版为[成员2ER图最终版-v2.drawio.png](成员2ER图最终版-v2.drawio.png)，提交`3320d7d5635b57f2cb6f78dc11adb48ee4e31862`。2026-11-29实际核对[PR #8](https://github.com/whelllll/elderly-care-platform/pull/8)仍open、未合并；已成功提交并推送，不等于已进入main。

PNG完整性、视觉及内嵌模型均已核对，五个订单属性全部存在，原有实体关系及基数不变。文件内嵌真实`mxfile/mxGraphModel` draw.io编辑模型；没有独立.drawio文件，但保留编辑信息，不伪造源文件，也不再将独立源文件缺失列为阻塞。

## v1差异及v2对应位置（保留核对依据）

原v1文件保留为历史。下表记录v1曾缺少的属性及v2已补齐的位置，对照`成员2数据字典.docx`和`01_member2_tables.sql`的`dbo.service_order`定义；并非当前v2仍缺字段。

| 字段 | 既有类型/空值 | v2对应位置 |
|---|---|---|
| `duration_minutes` | INT，非空，>0 | 连接到“服务订单”实体，标签“订单服务时长快照（分钟）”；建议放在“预约服务时间”旁，区别于服务项目的预计时长 |
| `service_address` | NVARCHAR(200)，非空 | 连接到“服务订单”实体，标签“本次服务地址”；建议放在预约信息一侧 |
| `service_latitude` | DECIMAL(10,7)，可空 | 连接到“服务订单”实体，标签“服务地点纬度”；与经度/半径成组排列 |
| `service_longitude` | DECIMAL(10,7)，可空 | 连接到“服务订单”实体，标签“服务地点经度”；紧邻纬度 |
| `allowed_radius_m` | INT，可空 | 连接到“服务订单”实体，标签“允许签到半径（米）”；紧邻经纬度 |

SQL位置：`01_member2_tables.sql`中`CREATE TABLE dbo.service_order`的`remark`之后、`order_channel`之前。Word位置：数据字典“2. 服务订单表”字段列表。三个围栏字段必须同时为空或同时非空，并满足既有范围约束。

此前“只找到v1 PNG、须等待可编辑源文件补图”属于更新前记录，已被本次v2及其内嵌模型验证替代。成员3的drawio文件属于成员3，不作修改。五项均为数据库既有字段，本次图片更新未新增字段或改变表结构；成员2独立设计材料归档不等于全组统一最终设计报告完成。
