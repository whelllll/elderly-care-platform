/* 在独立测试库运行。仅 SELECT。记录实际结果和执行计划 XML。 */
SET NOCOUNT ON;
DECLARE @TargetDatabase sysname = N'M1_Integration_Test_ElderCare';
IF DB_NAME() <> @TargetDatabase OR DB_NAME() NOT LIKE N'M1[_]Integration[_]Test[_]%'
    THROW 53400, N'当前查询窗口不是本次指定的独立测试库。', 1;

-- B2 计划在 2030 年。对比优化时两种写法必须使用同一日期、同一数据快照。
DECLARE @AsOf date = '2030-01-15';
DECLARE @CapturePlan bit = 0; -- 有 SHOWPLAN 权限且需要实测时改为 1

IF @CapturePlan = 1
BEGIN
    SET STATISTICS IO ON;
    SET STATISTICS TIME ON;
    SET STATISTICS XML ON;
END;

/* 对比写法：先对有效评估排序，再连接计划、项目和责任护工。 */
;WITH RankedAssessment AS (
    SELECT a.assessment_id, a.elder_id, a.ability_level, a.assessment_date,
           ROW_NUMBER() OVER (
                PARTITION BY a.elder_id ORDER BY a.assessment_date DESC, a.assessment_id DESC
           ) AS rn
    FROM dbo.ability_assessment AS a
    WHERE a.assessment_date <= @AsOf AND a.valid_until >= @AsOf
)
SELECT e.elder_id, a.assessment_id, a.ability_level, a.assessment_date,
       p.plan_id, p.plan_status, pi.plan_item_id, s.service_name, c.caregiver_id
FROM dbo.elder_profile AS e
JOIN dbo.care_plan AS p ON p.elder_id = e.elder_id
JOIN dbo.care_plan_item AS pi ON pi.plan_id = p.plan_id
JOIN dbo.service_item AS s ON s.service_id = pi.service_id
LEFT JOIN dbo.caregiver AS c ON c.caregiver_id = p.responsible_caregiver_id
LEFT JOIN RankedAssessment AS a ON a.elder_id = e.elder_id AND a.rn = 1
WHERE e.archive_status = N'正常' AND p.plan_status IN (N'待生效', N'生效')
  AND p.start_date <= @AsOf AND p.end_date >= @AsOf
ORDER BY e.elder_id, p.plan_id, pi.plan_item_id;

/* 候选写法：按老人取一条有效评估，利用现有评估的老人、日期索引。 */
SELECT e.elder_id, a.assessment_id, a.ability_level, a.assessment_date,
       p.plan_id, p.plan_status, pi.plan_item_id, s.service_name, c.caregiver_id
FROM dbo.elder_profile AS e
JOIN dbo.care_plan AS p ON p.elder_id = e.elder_id
JOIN dbo.care_plan_item AS pi ON pi.plan_id = p.plan_id
JOIN dbo.service_item AS s ON s.service_id = pi.service_id
LEFT JOIN dbo.caregiver AS c ON c.caregiver_id = p.responsible_caregiver_id
OUTER APPLY (
    SELECT TOP (1) a.assessment_id, a.ability_level, a.assessment_date
    FROM dbo.ability_assessment AS a
    WHERE a.elder_id = e.elder_id AND a.assessment_date <= @AsOf AND a.valid_until >= @AsOf
    ORDER BY a.assessment_date DESC, a.assessment_id DESC
) AS a
WHERE e.archive_status = N'正常' AND p.plan_status IN (N'待生效', N'生效')
  AND p.start_date <= @AsOf AND p.end_date >= @AsOf
ORDER BY e.elder_id, p.plan_id, pi.plan_item_id;

IF @CapturePlan = 1
BEGIN
    SET STATISTICS XML OFF;
    SET STATISTICS TIME OFF;
    SET STATISTICS IO OFF;
END;
