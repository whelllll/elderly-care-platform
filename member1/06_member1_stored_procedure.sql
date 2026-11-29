/*
社区居家养老智慧服务平台
成员1：存储过程创建与测试脚本（最终整理版）

本文件包含两个存储过程：
1. dbo.usp_GetElderCareOverview
   查询指定老人的基本档案、最新能力评估、照护计划统计及计划服务明细
2. dbo.usp_AutoUpdateCarePlanStatus
   按照照护计划起止日期，自动更新“待生效 / 生效”计划状态

业务自动化规则：
- 待生效 + 开始日期已到 + 结束日期未到：更新为“生效”
- 待生效 + 结束日期已过：更新为“已结束”
- 生效 + 结束日期已过：更新为“已结束”
- 暂停、已取消、已结束：保持原状态

安全设计：
- 自动化存储过程默认 @Execute=0，只预览，不写入
- 只有明确传入 @Execute=1 才执行更新
- 文件末尾的重复执行测试在事务中执行，最后 ROLLBACK
*/

GO

/*========================================================
一、老人照护信息综合查询存储过程
========================================================*/
CREATE OR ALTER PROCEDURE dbo.usp_GetElderCareOverview
    @elder_id INT
AS
BEGIN
    SET NOCOUNT ON;

    -- 1. 检查输入的老人编号
    IF @elder_id IS NULL
       OR @elder_id <= 0
       OR NOT EXISTS
       (
           SELECT 1
           FROM dbo.elder_profile
           WHERE elder_id = @elder_id
       )
    BEGIN
        THROW 51001, N'未找到该老人档案，请检查老人编号。', 1;
    END;

    -- 2. 查询老人档案、最新能力评估及照护计划统计
    SELECT
        e.elder_id AS 老人编号,
        e.elder_name AS 老人姓名,
        e.id_card_no AS 身份证号,
        e.community_name AS 所属社区,
        e.address AS 居住地址,
        e.archive_status AS 档案状态,
        a.scale_type AS 最新评估量表,
        a.score AS 最新评估得分,
        a.ability_level AS 最新能力等级,
        a.assessment_date AS 最近评估日期,
        a.valid_until AS 评估有效期至,
        CASE
            WHEN a.assessment_id IS NULL THEN N'未评估'
            WHEN a.valid_until < CONVERT(date, GETDATE()) THEN N'已过期'
            ELSE N'有效'
        END AS 评估状态,
        ISNULL(p.total_plan_count, 0) AS 照护计划总数,
        ISNULL(p.active_plan_count, 0) AS 生效计划数,
        ISNULL(p.paused_plan_count, 0) AS 暂停计划数,
        ISNULL(p.pending_plan_count, 0) AS 待生效计划数,
        ISNULL(p.ended_plan_count, 0) AS 已结束计划数,
        ISNULL(p.cancelled_plan_count, 0) AS 已取消计划数
    FROM dbo.elder_profile AS e
    OUTER APPLY
    (
        -- 获取该老人最近一次能力评估
        SELECT TOP (1)
            aa.assessment_id,
            aa.scale_type,
            aa.score,
            aa.ability_level,
            aa.assessment_date,
            aa.valid_until
        FROM dbo.ability_assessment AS aa
        WHERE aa.elder_id = e.elder_id
        ORDER BY aa.assessment_date DESC, aa.assessment_id DESC
    ) AS a
    OUTER APPLY
    (
        -- 统计该老人不同状态的照护计划数量
        SELECT
            COUNT(*) AS total_plan_count,
            SUM(CASE WHEN cp.plan_status = N'生效' THEN 1 ELSE 0 END) AS active_plan_count,
            SUM(CASE WHEN cp.plan_status = N'暂停' THEN 1 ELSE 0 END) AS paused_plan_count,
            SUM(CASE WHEN cp.plan_status = N'待生效' THEN 1 ELSE 0 END) AS pending_plan_count,
            SUM(CASE WHEN cp.plan_status = N'已结束' THEN 1 ELSE 0 END) AS ended_plan_count,
            SUM(CASE WHEN cp.plan_status = N'已取消' THEN 1 ELSE 0 END) AS cancelled_plan_count
        FROM dbo.care_plan AS cp
        WHERE cp.elder_id = e.elder_id
    ) AS p
    WHERE e.elder_id = @elder_id;

    -- 3. 查询该老人的照护计划及其服务明细
    -- 使用 LEFT JOIN，确保没有服务明细的计划也能显示
    SELECT
        p.plan_id AS 计划编号,
        p.service_package_name AS 服务套餐名称,
        p.service_frequency AS 服务频次,
        p.start_date AS 开始日期,
        p.end_date AS 结束日期,
        p.responsible_caregiver_id AS 责任护工编号,
        p.plan_status AS 计划状态,
        i.plan_item_id AS 计划明细编号,
        i.service_id AS 服务项目编号
    FROM dbo.care_plan AS p
    LEFT JOIN dbo.care_plan_item AS i
        ON i.plan_id = p.plan_id
    WHERE p.elder_id = @elder_id
    ORDER BY p.start_date DESC, p.plan_id DESC, i.plan_item_id;
END;
GO


/*========================================================
二、照护计划状态自动维护存储过程
========================================================*/
CREATE OR ALTER PROCEDURE dbo.usp_AutoUpdateCarePlanStatus
    @AsOfDate DATE = NULL,
    @Execute BIT = 0,
    @AffectedRows INT = NULL OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    -- 默认使用当前日期
    IF @AsOfDate IS NULL
        SET @AsOfDate = CONVERT(date, GETDATE());

    -- 默认安全模式为只预览
    IF @Execute IS NULL
        SET @Execute = 0;

    -- 检查依赖表是否存在
    IF OBJECT_ID(N'dbo.care_plan', N'U') IS NULL
        THROW 51011, N'缺少 dbo.care_plan 表，请先创建成员1数据表。', 1;

    IF OBJECT_ID(N'dbo.elder_profile', N'U') IS NULL
        THROW 51012, N'缺少 dbo.elder_profile 表，请先创建老人档案表。', 1;

    SET @AffectedRows = 0;

    /*
      只处理以下两类记录：
      A. 待生效且开始日期已经到达：
         若结束日期未到，则更新为“生效”；
         若结束日期已过，则直接更新为“已结束”。
      B. 生效且结束日期已经过去：
         更新为“已结束”。

      暂停、已取消、已结束的计划不会被本过程修改。
    */

    -- 只预览模式：显示预计变化，不执行 UPDATE
    IF @Execute = 0
    BEGIN
        SELECT
            p.plan_id AS 计划编号,
            p.elder_id AS 老人编号,
            e.elder_name AS 老人姓名,
            p.service_package_name AS 服务套餐名称,
            p.start_date AS 开始日期,
            p.end_date AS 结束日期,
            p.plan_status AS 当前状态,
            CASE
                WHEN p.end_date < @AsOfDate THEN N'已结束'
                ELSE N'生效'
            END AS 预计更新状态
        FROM dbo.care_plan AS p
        INNER JOIN dbo.elder_profile AS e
            ON e.elder_id = p.elder_id
        WHERE
            (p.plan_status = N'待生效' AND p.start_date <= @AsOfDate)
            OR
            (p.plan_status = N'生效' AND p.end_date < @AsOfDate)
        ORDER BY p.start_date, p.plan_id;

        SELECT @AffectedRows = COUNT(*)
        FROM dbo.care_plan AS p
        WHERE
            (p.plan_status = N'待生效' AND p.start_date <= @AsOfDate)
            OR
            (p.plan_status = N'生效' AND p.end_date < @AsOfDate);

        SELECT
            N'只读预览完成，未修改数据' AS 执行结果,
            @AsOfDate AS 业务判断日期,
            @AffectedRows AS 预计更新计划数量;

        RETURN;
    END;

    -- 执行模式：实际更新符合条件的照护计划
    DECLARE @ChangedPlans TABLE
    (
        plan_id INT NOT NULL,
        elder_id INT NOT NULL,
        old_status NVARCHAR(10) NOT NULL,
        new_status NVARCHAR(10) NOT NULL
    );

    UPDATE p
    SET plan_status =
        CASE
            WHEN p.end_date < @AsOfDate THEN N'已结束'
            ELSE N'生效'
        END
    OUTPUT
        inserted.plan_id,
        inserted.elder_id,
        deleted.plan_status,
        inserted.plan_status
    INTO @ChangedPlans
    (
        plan_id,
        elder_id,
        old_status,
        new_status
    )
    FROM dbo.care_plan AS p
    WHERE
        (p.plan_status = N'待生效' AND p.start_date <= @AsOfDate)
        OR
        (p.plan_status = N'生效' AND p.end_date < @AsOfDate);

    -- 记录本次实际更新数量
    SET @AffectedRows = @@ROWCOUNT;

    -- 输出本次发生变化的计划
    SELECT
        c.plan_id AS 计划编号,
        c.elder_id AS 老人编号,
        e.elder_name AS 老人姓名,
        c.old_status AS 更新前状态,
        c.new_status AS 更新后状态
    FROM @ChangedPlans AS c
    INNER JOIN dbo.elder_profile AS e
        ON e.elder_id = c.elder_id
    ORDER BY c.plan_id;

    SELECT
        N'自动更新执行完成' AS 执行结果,
        @AsOfDate AS 业务判断日期,
        @AffectedRows AS 本次实际更新数量;
END;
GO


/*========================================================
三、存储过程创建结果检查
========================================================*/
SELECT
    name AS 存储过程名称,
    create_date AS 创建时间,
    modify_date AS 修改时间
FROM sys.procedures
WHERE schema_id = SCHEMA_ID(N'dbo')
  AND name IN
  (
      N'usp_GetElderCareOverview',
      N'usp_AutoUpdateCarePlanStatus'
  )
ORDER BY name;
GO


/*========================================================
四、查询型存储过程测试
========================================================*/
DECLARE @TestElderID INT;

-- 自动选择一位已存在的老人作为查询测试对象
SELECT @TestElderID = MIN(elder_id)
FROM dbo.elder_profile;

IF @TestElderID IS NOT NULL
BEGIN
    EXEC dbo.usp_GetElderCareOverview
        @elder_id = @TestElderID;
END
ELSE
BEGIN
    PRINT N'当前老人档案表没有数据，跳过查询型存储过程测试。';
END;
GO


/*========================================================
五、自动化存储过程只读预览测试
========================================================*/
DECLARE @Today DATE = CONVERT(date, GETDATE());
DECLARE @PreviewRows INT = 0;

-- 默认只预览，不修改照护计划
EXEC dbo.usp_AutoUpdateCarePlanStatus
    @AsOfDate = @Today,
    @Execute = 0,
    @AffectedRows = @PreviewRows OUTPUT;

SELECT
    N'只读预览测试' AS 测试项目,
    @PreviewRows AS 预计更新数量,
    N'只读模式，不应产生数据修改' AS 测试说明;
GO


/*========================================================
六、自动化存储过程重复执行与事务回滚测试
========================================================
测试日期使用 2030-02-01：
用于覆盖B1/B2测试数据中2030-01月份的照护计划。
本测试在事务中临时执行两次，最后回滚。
因此不会把测试状态永久写入数据库。
*/
DECLARE @BeforeStatus TABLE
(
    plan_id INT PRIMARY KEY,
    plan_status NVARCHAR(10) NOT NULL
);

INSERT INTO @BeforeStatus(plan_id, plan_status)
SELECT plan_id, plan_status
FROM dbo.care_plan;

DECLARE @FirstAffected INT = 0;
DECLARE @SecondAffected INT = 0;

BEGIN TRY
    BEGIN TRANSACTION;

    -- 第一次执行：符合日期条件的计划应发生状态变化
    EXEC dbo.usp_AutoUpdateCarePlanStatus
        @AsOfDate = '2030-02-01',
        @Execute = 1,
        @AffectedRows = @FirstAffected OUTPUT;

    -- 第二次使用相同日期执行：第一次已处理的记录不应再次变化
    EXEC dbo.usp_AutoUpdateCarePlanStatus
        @AsOfDate = '2030-02-01',
        @Execute = 1,
        @AffectedRows = @SecondAffected OUTPUT;

    -- 回滚整个测试事务，恢复执行前的计划状态
    ROLLBACK TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;

    THROW;
END CATCH;

-- 验证第二次执行没有重复更新
IF @SecondAffected <> 0
    THROW 51021, N'重复执行测试失败：第二次执行仍然更新了计划。', 1;

-- 验证测试事务回滚后，原有计划状态全部恢复
IF EXISTS
(
    SELECT 1
    FROM @BeforeStatus AS b
    LEFT JOIN dbo.care_plan AS p
        ON p.plan_id = b.plan_id
    WHERE p.plan_id IS NULL
       OR p.plan_status <> b.plan_status
)
    THROW 51022, N'事务回滚测试失败：检测到照护计划状态未恢复。', 1;

SELECT
    N'自动化存储过程重复执行与事务回滚测试通过' AS 测试结果,
    @FirstAffected AS 第一次执行更新数量,
    @SecondAffected AS 第二次执行更新数量,
    N'测试事务已回滚，数据库原有计划状态已恢复' AS 回滚检查结果;
GO


/*
========================================================
附：交付说明
========================================================
1. 本文件替换原来的 06_member1_stored_procedure.sql。
2. 原 usp_GetElderCareOverview 查询功能予以保留，并补充 care_plan_item 明细查询。
3. 新增 usp_AutoUpdateCarePlanStatus，用于按照护计划日期自动维护计划状态。
4. 自动化存储过程默认只读预览；确认后才可传入 @Execute=1 执行。
5. 文件末尾的测试会在事务中临时执行并回滚，不会永久修改已有计划状态。
6. 如果后续需要定时自动运行，可由项目部署环境配置 SQL Server Agent 作业或由业务系统定时调用；本文件不擅自创建定时作业。
7. 本文件不修改表结构，不新增字段，不删除或重置任何业务数据。
========================================================
*/