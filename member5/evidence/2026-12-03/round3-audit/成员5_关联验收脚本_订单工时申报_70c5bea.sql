-- =============================================================
-- 成员5 关联验收脚本：真实订单 → 审核工时 → 补贴申报（commit 70c5bea 配套）
-- 组长第三轮要求：提供真实订单、审核工时与补贴申报之间的关联验收材料
--
-- 用法：在全新独立整合测试库（结构部署 + 统一数据导入完成后）整批执行；
--       输出两段结果集与汇总打印，作为关联验收日志。
-- 口径（与组长特别说明一致）：
--   20 条专用订单对应工时场景 = 11 通过 / 3 驳回 / 6 待审核，不要求全部强行完成：
--   ① 工时「通过」   → 申报明细必须存在且 verify_result = N'通过'，
--                        valid_hours = ROUND(effective_minutes/60, 2)，
--                        金额勾稽 subsidy + self_pay <= service_amount；
--   ② 工时「驳回」   → 不得以「通过」计入申报：明细不存在（未申报，允许），
--                        或已存在时 verify_result <> N'通过'（如 N'待核'）；
--   ③ 工时「待审核」 → 同②，明细不存在或 verify_result <> N'通过'；
--   ④ 无工时记录     → 明细若存在，verify_result 必为 N'工时缺失'
--                        （TR_M5_Item_Guard 规则3 自动标记，T3 已验收）；
--   ⑤ 申报主表汇总 = usp_M5_RefreshTotals 勾稽目标：
--                        order_count / total_hours / application_amount / self_pay_amount
--                        = 明细逐项汇总；
--   ⑥ 一个工时只能进入一条申报明细（UQ filtered index），存量违规必须为 0；
--   ⑦ 可补贴资格：service_item.is_subsidizable = 0 的订单不得出现在明细
--                        （触发器 52101 拦截，存量违规必须为 0）。
-- 本脚本只读，不做任何写入；正式 Data 库禁用。
-- =============================================================
SET NOCOUNT ON;
SET XACT_ABORT OFF;

PRINT N'==== 段0 环境就绪度（真实链路数据是否已导入） ====';

SELECT N'service_order 总数'            AS 指标, COUNT(*) AS 数值 FROM dbo.service_order
UNION ALL SELECT N'可补贴订单（项目 is_subsidizable=1）',
           COUNT(*) FROM dbo.service_order o JOIN dbo.service_item si ON si.service_id = o.service_id
           WHERE si.is_subsidizable = 1
UNION ALL SELECT N'work_record 总数（成员3 签到工时）', COUNT(*) FROM dbo.work_record
UNION ALL SELECT N'  工时 review_status=通过',
           COUNT(*) FROM dbo.work_record WHERE review_status = N'通过'
UNION ALL SELECT N'  工时 review_status=驳回',
           COUNT(*) FROM dbo.work_record WHERE review_status = N'驳回'
UNION ALL SELECT N'  工时 review_status=待审核',
           COUNT(*) FROM dbo.work_record WHERE review_status = N'待审核'
UNION ALL SELECT N'subsidy_application_item 明细数', COUNT(*) FROM dbo.subsidy_application_item
UNION ALL SELECT N'  明细 verify_result=通过',
           COUNT(*) FROM dbo.subsidy_application_item WHERE verify_result = N'通过'
UNION ALL SELECT N'  明细 verify_result=待核',
           COUNT(*) FROM dbo.subsidy_application_item WHERE verify_result = N'待核'
UNION ALL SELECT N'  明细 verify_result=工时缺失',
           COUNT(*) FROM dbo.subsidy_application_item WHERE verify_result = N'工时缺失';

IF NOT EXISTS (SELECT 1 FROM dbo.work_record)
    PRINT N'[提示] work_record 为空：真实工时链路数据尚未导入（当前为 M5 演示数据环境）。'
        + N' 段1 逐单核对此时只能覆盖「无工时」分支；正式关联验收须在'
        + N' 成员2 专用订单 + 成员3 CHECKIN 工时（11通过/3驳回/6待审核）导入后执行，'
        + N' 演示数据不能替代真实业务链验收。';

PRINT N'==== 段1 逐单核对（订单 → 工时 → 申报明细） ====';

SELECT o.order_id                                   AS 订单号,
       ISNULL(wr.review_status, N'（无工时）')      AS 工时审核状态,
       ISNULL(CAST(wr.effective_minutes AS NVARCHAR(10)), N'-') AS 有效分钟,
       ISNULL(CAST(sai.item_id AS NVARCHAR(10)), N'未申报')     AS 明细编号,
       ISNULL(sai.verify_result, N'-')              AS 明细核验结论,
       CASE
         WHEN wr.work_id IS NULL AND sai.item_id IS NULL
              THEN N'PASS 未申报（允许）'
         WHEN wr.work_id IS NULL AND sai.verify_result = N'工时缺失'
              THEN N'PASS 工时缺失已自动标记'
         WHEN wr.work_id IS NULL
              THEN N'FAIL 无工时但结论非「工时缺失」'
         WHEN wr.review_status = N'通过'
              AND sai.item_id IS NOT NULL
              AND sai.verify_result = N'通过'
              AND sai.valid_hours = ROUND(CONVERT(DECIMAL(10,4), wr.effective_minutes) / 60.0, 2)
              AND sai.subsidy_amount + sai.self_pay_amount <= sai.service_amount
              THEN N'PASS 链路一致（工时通过→申报通过，时长/金额勾稽无误）'
         WHEN wr.review_status = N'通过' AND sai.item_id IS NULL
              THEN N'FAIL 工时已通过但订单未申报（11条通过工时应完成申报）'
         WHEN wr.review_status = N'通过'
              THEN N'FAIL 工时已通过但明细结论非「通过」或勾稽不符'
         WHEN wr.review_status IN (N'驳回', N'待审核') AND sai.item_id IS NULL
              THEN N'PASS 未申报（符合「不强行完成」口径）'
         WHEN wr.review_status IN (N'驳回', N'待审核') AND sai.verify_result <> N'通过'
              THEN N'PASS 已申报且未按「通过」计入（verify_result='
                   + sai.verify_result + N'）'
         WHEN wr.review_status IN (N'驳回', N'待审核')
              THEN N'FAIL 驳回/待审核工时被按「通过」计入申报'
         ELSE N'FAIL 未知组合，请人工核查'
       END                                          AS 核对结论
FROM dbo.service_order AS o
JOIN dbo.service_item  AS si ON si.service_id = o.service_id
LEFT JOIN dbo.work_record AS wr ON wr.dispatch_id IN (
        SELECT d.dispatch_id FROM dbo.dispatch_record AS d WHERE d.order_id = o.order_id)
LEFT JOIN dbo.subsidy_application_item AS sai ON sai.order_id = o.order_id
WHERE si.is_subsidizable = 1
ORDER BY o.order_id;

PRINT N'==== 段2 结构性核对（唯一性 / 资格 / 主表勾稽） ====';

-- ⑥ 一工时一明细
SELECT N'⑥ 工时重复计入申报明细' AS 检查项,
       CASE WHEN COUNT(*) = 0 THEN N'PASS（0 条违规）'
            ELSE N'FAIL（' + CAST(COUNT(*) AS NVARCHAR(10)) + N' 条违规）' END AS 结论
FROM dbo.subsidy_application_item
WHERE work_id IN (SELECT work_id FROM dbo.subsidy_application_item
                  WHERE work_id IS NOT NULL
                  GROUP BY work_id HAVING COUNT(*) > 1);

-- ⑦ 可补贴资格存量违规
SELECT N'⑦ 不可补贴项目进入申报明细' AS 检查项,
       CASE WHEN COUNT(*) = 0 THEN N'PASS（0 条违规）'
            ELSE N'FAIL（' + CAST(COUNT(*) AS NVARCHAR(10)) + N' 条违规）' END AS 结论
FROM dbo.subsidy_application_item n
JOIN dbo.service_order o ON o.order_id = n.order_id
JOIN dbo.service_item si ON si.service_id = o.service_id
WHERE si.is_subsidizable = 0;

-- ⑤ 申报主表 = 明细汇总（RefreshTotals 口径对账）
SELECT N'⑤ 申报主表汇总与明细勾稽' AS 检查项,
       CASE WHEN COUNT(*) = 0 THEN N'PASS（全部申报单勾稽一致）'
            ELSE N'FAIL（' + CAST(COUNT(*) AS NVARCHAR(10)) + N' 张申报单不一致）' END AS 结论
FROM dbo.subsidy_application a
LEFT JOIN (
    SELECT application_id, COUNT(*) AS cnt,
           SUM(ISNULL(valid_hours, 0)) AS hours,
           SUM(subsidy_amount) AS subsidy,
           SUM(self_pay_amount) AS selfpay
    FROM dbo.subsidy_application_item
    GROUP BY application_id
) s ON s.application_id = a.application_id
WHERE ISNULL(a.order_count, 0)        <> ISNULL(s.cnt, 0)
   OR ISNULL(a.total_hours, 0)        <> ISNULL(s.hours, 0)
   OR ISNULL(a.application_amount, 0) <> ISNULL(s.subsidy, 0)
   OR ISNULL(a.self_pay_amount, 0)    <> ISNULL(s.selfpay, 0);

-- 金额勾稽存量违规（CHECK 约束在库应不可能出现，列出以证明）
SELECT N'④ 存量明细金额勾稽违规（subsidy+self_pay>service_amount）' AS 检查项,
       CASE WHEN COUNT(*) = 0 THEN N'PASS（0 条违规）'
            ELSE N'FAIL（' + CAST(COUNT(*) AS NVARCHAR(10)) + N' 条违规）' END AS 结论
FROM dbo.subsidy_application_item
WHERE subsidy_amount + self_pay_amount > service_amount;

-- ①—③ 场景覆盖统计（与组长口径 11/3/6 对照）
PRINT N'==== 段3 场景覆盖统计（对照组长口径：11 通过 / 3 驳回 / 6 待审核） ====';
SELECT wr.review_status                                    AS 工时审核状态,
       COUNT(DISTINCT wr.work_id)                          AS 工时数,
       COUNT(DISTINCT sai.order_id)                        AS 已申报订单数,
       SUM(CASE WHEN sai.item_id IS NOT NULL AND sai.verify_result = N'通过'
                THEN 1 ELSE 0 END)                         AS [按「通过」计入数]
FROM (SELECT DISTINCT dispatch_id, work_id, review_status, effective_minutes
      FROM dbo.work_record) wr
LEFT JOIN dbo.dispatch_record d ON d.dispatch_id = wr.dispatch_id
LEFT JOIN dbo.subsidy_application_item sai ON sai.order_id = d.order_id
GROUP BY wr.review_status;

PRINT N'==== 关联验收脚本执行完毕（只读，无写入） ====';
GO
