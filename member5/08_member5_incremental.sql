-- =============================================================
-- 成员5 补贴核算与质量监管  |  08 统一测试库增量数据方案（2026-12-17 修订版）
-- 用途：在「已有老人档案、可补贴服务项目、已完成订单、审核通过工时」的统一
--       测试库上，按需增量生成 M5 七张表数据，并保证以下七张表分别 ≥20 条：
--       subsidy_policy / subsidy_application / subsidy_application_item /
--       subsidy_audit_log / quality_inspection / rectification /
--       rectification_review_log。
-- 确认口径（组长 2026-12-17）：
--   合成测试服务项目 ID=21（标准时长 1 分钟、10 元/次）；补贴对象=普通；
--   无特殊能力等级要求（care_level=NULL）；补贴比例 80%（每单 10 元 → 补贴 8 元、
--   自付 2 元）；结算周期=月。
-- 依赖（全部读取现有数据，不硬编码主键，不写其他模块业务表）：
--   elder_profile、service_item(service_id/price/charge_unit/is_subsidizable/status)、
--   service_order(order_id/elder_id/service_id/total_amount/order_status/confirm_status)、
--   dispatch_record(dispatch_id/order_id/caregiver_id)、
--   work_record(work_id/dispatch_id/review_status='通过'/effective_minutes>0)、
--   caregiver(caregiver_id/org_id)、service_org、sys_user(username)。
-- 幂等：政策按 doc_no 唯一键；申报按 (elder,policy,cycle) 复用；明细按 order_id 唯一；
--       审核/拨付仅处理 remark='M5:inc:v1:app' 的未定级申报（处理后置 staged）；
--       抽查/整改/留痕按 remark 标记。所有标记统一 M5:inc:v1:*，可按标记逆序清理。
-- 安全：默认 @Execute=0 只做依赖预检与可生成数量报告（不写库）；写入在单一事务内，
--       提交前校验七张表增量条数均 ≥ @MinPerTable，不足则整体回滚并报错（52306）。
-- =============================================================
SET NOCOUNT ON;
SET XACT_ABORT ON;

-- ===================== 可调参数 =====================
DECLARE @Execute         BIT           = 0;          -- 0=只预检不写入；1=执行增量写入
DECLARE @Cycle           CHAR(7)       = '2026-11';  -- 目标结算周期 yyyy-mm
DECLARE @ServiceItemId   INT           = 21;         -- 组长确认的合成测试服务项目（1 分钟 / 10 元一次）
DECLARE @PolicyCount     INT           = 20;         -- 服务项目 21 的政策条数（保证 subsidy_policy ≥20）
DECLARE @MaxApps         INT           = 20;         -- 最多生成多少个不同老人的申报（≤20 组）
DECLARE @SubsidyRatio    DECIMAL(5,4)  = 0.8000;     -- 80%：10 元/次 → 补贴 8 元、自付 2 元
DECLARE @PerCapitaLimit  DECIMAL(10,2) = NULL;       -- 确认口径未设人均限额
DECLARE @SupCount        INT           = 20;         -- 抽查/整改/复查留痕组数（保证三表各 ≥20）
DECLARE @MinPerTable     INT           = 20;         -- 七张表增量条数最低要求（不足整体回滚）
DECLARE @PolicyDocPrefix NVARCHAR(20)  = N'M5-INC-';
DECLARE @IncludeSupervision BIT        = 1;          -- 是否生成抽查+整改闭环样例
DECLARE @ItemMark        NVARCHAR(60)  = N'M5:inc:v1:item';
DECLARE @AppMark         NVARCHAR(60)  = N'M5:inc:v1:app';
DECLARE @AppStagedMark   NVARCHAR(60)  = N'M5:inc:v1:app:staged';
DECLARE @InspMark        NVARCHAR(60)  = N'M5:inc:v1:insp';
DECLARE @RectMark        NVARCHAR(60)  = N'M5:inc:v1:rect';

-- ===================== 0. 结构/账号/服务项目预检（不写库） =====================
IF OBJECT_ID(N'dbo.subsidy_policy', N'U') IS NULL
   OR OBJECT_ID(N'dbo.subsidy_application', N'U') IS NULL
   OR OBJECT_ID(N'dbo.subsidy_application_item', N'U') IS NULL
   OR OBJECT_ID(N'dbo.subsidy_audit_log', N'U') IS NULL
   OR OBJECT_ID(N'dbo.quality_inspection', N'U') IS NULL
   OR OBJECT_ID(N'dbo.rectification', N'U') IS NULL
   OR OBJECT_ID(N'dbo.rectification_review_log', N'U') IS NULL
    THROW 52300, N'M5 表结构未就绪：请先在统一测试库执行 01/02/05/06（仅结构，不含 03 数据）。', 1;

IF OBJECT_ID(N'dbo.service_item', N'U') IS NULL OR OBJECT_ID(N'dbo.service_order', N'U') IS NULL
   OR OBJECT_ID(N'dbo.elder_profile', N'U') IS NULL OR OBJECT_ID(N'dbo.work_record', N'U') IS NULL
   OR OBJECT_ID(N'dbo.dispatch_record', N'U') IS NULL OR OBJECT_ID(N'dbo.caregiver', N'U') IS NULL
   OR OBJECT_ID(N'dbo.service_org', N'U') IS NULL OR OBJECT_ID(N'dbo.sys_user', N'U') IS NULL
    THROW 52302, N'依赖的跨模块表缺失（service_item/service_order/elder_profile/work_record/dispatch_record/caregiver/service_org/sys_user）。', 1;

DECLARE @cycle_start DATE = TRY_CONVERT(DATE, @Cycle + N'-01');
IF @cycle_start IS NULL OR LEN(@Cycle) <> 7
    THROW 52303, N'@Cycle 格式应为 yyyy-mm。', 1;
DECLARE @cycle_end DATE = EOMONTH(@cycle_start);

DECLARE @u_comm INT, @u_street INT, @u_civil INT;
SELECT TOP (1) @u_comm = user_id FROM dbo.sys_user WHERE username IN (N'comm_admin', N'comm_supervisor') ORDER BY user_id;
SELECT TOP (1) @u_street = user_id FROM dbo.sys_user WHERE username IN (N'street_sup', N'street_supervisor') ORDER BY user_id;
SELECT TOP (1) @u_civil = user_id FROM dbo.sys_user WHERE username IN (N'civil_sup', N'civil_supervisor') ORDER BY user_id;
IF @u_comm IS NULL OR @u_street IS NULL OR @u_civil IS NULL
    THROW 52304, N'sys_user 缺少审核账号：需要 COMMUNITY_ADMIN / STREET_SUPERVISOR / CIVIL_SUPERVISOR 各至少 1 个。', 1;

DECLARE @si_price DECIMAL(10,2), @si_unit NVARCHAR(10), @si_dur INT;
SELECT @si_price = price, @si_unit = charge_unit, @si_dur = duration
FROM dbo.service_item
WHERE service_id = @ServiceItemId AND status = N'上架' AND is_subsidizable = 1 AND charge_unit IN (N'次', N'小时') AND duration > 0;
IF @si_price IS NULL
    THROW 52305, N'确认的合成测试服务项目（@ServiceItemId）不存在或未满足：上架、可补贴、charge_unit∈{次,小时}、duration>0。请先由组长导入服务项目 21 后重试。', 1;

-- ===================== 1. 依赖扫描：已完成订单 + 审核通过工时 =====================
IF OBJECT_ID(N'tempdb..#approved_work') IS NOT NULL DROP TABLE #approved_work;
CREATE TABLE #approved_work (order_id INT, work_id INT, effective_minutes INT, wrn INT);

;WITH aw AS (
    SELECT d.order_id, w.work_id, w.effective_minutes,
           ROW_NUMBER() OVER (PARTITION BY d.order_id ORDER BY w.work_id) AS wrn
    FROM dbo.work_record AS w
    JOIN dbo.dispatch_record AS d ON d.dispatch_id = w.dispatch_id
    WHERE w.review_status = N'通过'
      AND w.effective_minutes IS NOT NULL AND w.effective_minutes > 0
)
INSERT #approved_work (order_id, work_id, effective_minutes, wrn)
SELECT order_id, work_id, effective_minutes, wrn FROM aw WHERE wrn = 1;

DECLARE @eligible_total INT = (
    SELECT COUNT(*)
    FROM dbo.service_order AS o
    JOIN dbo.service_item AS si ON si.service_id = o.service_id
    JOIN #approved_work AS aw ON aw.order_id = o.order_id
    WHERE o.order_status = N'已完成' AND o.confirm_status = N'已确认'
      AND si.is_subsidizable = 1 AND si.status = N'上架'
      AND si.charge_unit IN (N'次', N'小时')
);

IF @eligible_total = 0
    THROW 52301, N'未找到“已完成+已确认订单 + 审核通过且有有效分钟的工时”组合。请先由成员2/3 准备订单、派单、工时数据后再执行本增量脚本。', 1;

-- 选不同老人各 1 单（优先确认的服务项目 21；订单未被既有明细引用；
-- 老人同周期同项目无任何既有申报，避免 52114/52115 冲突并保证重跑幂等）
IF OBJECT_ID(N'tempdb..#picks') IS NOT NULL DROP TABLE #picks;
CREATE TABLE #picks (rn INT IDENTITY(1,1), elder_id INT, order_id INT, work_id INT,
                     service_id INT, order_amount DECIMAL(10,2), effective_minutes INT);

;WITH cand AS (
    SELECT o.elder_id, o.order_id, o.service_id, o.total_amount,
           aw.work_id, aw.effective_minutes,
           ROW_NUMBER() OVER (PARTITION BY o.elder_id
                              ORDER BY CASE WHEN o.service_id = @ServiceItemId THEN 0 ELSE 1 END, o.order_id) AS ern
    FROM dbo.service_order AS o
    JOIN dbo.service_item AS si ON si.service_id = o.service_id
    JOIN #approved_work AS aw ON aw.order_id = o.order_id
    WHERE o.order_status = N'已完成' AND o.confirm_status = N'已确认'
      AND si.is_subsidizable = 1 AND si.status = N'上架'
      AND si.charge_unit IN (N'次', N'小时')
      AND NOT EXISTS (SELECT 1 FROM dbo.subsidy_application_item AS i WHERE i.order_id = o.order_id)
      AND NOT EXISTS (
          SELECT 1 FROM dbo.subsidy_application AS a
          JOIN dbo.subsidy_policy AS p ON p.policy_id = a.policy_id
          WHERE a.elder_id = o.elder_id AND a.settle_cycle = @Cycle
            AND p.service_item_id = o.service_id)
)
INSERT #picks (elder_id, order_id, work_id, service_id, order_amount, effective_minutes)
SELECT elder_id, order_id, work_id, service_id, total_amount, effective_minutes
FROM cand WHERE ern = 1
ORDER BY CASE WHEN service_id = @ServiceItemId THEN 0 ELSE 1 END, elder_id
OFFSET 0 ROWS FETCH NEXT @MaxApps ROWS ONLY;

DECLARE @pick_cnt INT = (SELECT COUNT(*) FROM #picks);
PRINT N'依赖扫描：可申报组合(订单+已审工时)=' + CAST(@eligible_total AS NVARCHAR(10))
    + N'；本次可新增申报组=' + CAST(@pick_cnt AS NVARCHAR(10))
    + N'（周期 ' + @Cycle + N'，上限 ' + CAST(@MaxApps AS NVARCHAR(10)) + N'）';

IF @Execute = 0
BEGIN
    PRINT N'当前 @Execute=0：仅预检，不写入任何数据。预检通过后将 @Execute 置 1 再执行。';
    PRINT N'计划生成：政策 ' + CAST(@PolicyCount AS NVARCHAR(10)) + N' 条（服务项目 ' + CAST(@ServiceItemId AS NVARCHAR(10))
        + N'）+ 其他项目各 1 条；申报/明细各 ' + CAST(@pick_cnt AS NVARCHAR(10)) + N' 条；抽查/整改/留痕各 ' + CAST(@SupCount AS NVARCHAR(10)) + N' 条（上限）。';
    SELECT p.rn, p.elder_id, e.elder_name, p.order_id, p.service_id, si.service_name,
           p.order_amount, p.work_id, p.effective_minutes,
           ROUND(CONVERT(DECIMAL(10,4), p.effective_minutes) / 60.0, 2) AS valid_hours
    FROM #picks AS p
    LEFT JOIN dbo.elder_profile AS e ON e.elder_id = p.elder_id
    LEFT JOIN dbo.service_item AS si ON si.service_id = p.service_id
    ORDER BY p.rn;
    RETURN;
END;

-- ===================== 2. 增量写入（单一事务，提交前校验七表 ≥20） =====================
BEGIN TRY
    BEGIN TRAN;

    -- 2.1 政策：服务项目 21 生成 20 条“普通/无能力等级/按比例 80%/月”的有效测试政策
    --     （第 01 条即组长确认口径：服务项目 21、10 元/次、补贴 80%、每单补贴 8 元自付 2 元；
    --      其余 19 条为同一项目不同文号的有效测试政策版本，用于满足每表 ≥20 条）
    DECLARE @seq INT = 1, @doc NVARCHAR(50), @remark NVARCHAR(200), @pname NVARCHAR(100);
    WHILE @seq <= @PolicyCount
    BEGIN
        SET @doc = @PolicyDocPrefix + REPLACE(@Cycle, N'-', N'') + N'-' + CAST(@ServiceItemId AS NVARCHAR(10))
                   + N'-' + RIGHT(N'00' + CAST(@seq AS NVARCHAR(10)), 2);
        SET @remark = N'M5:inc:v1:policy:' + @Cycle + N':' + CAST(@ServiceItemId AS NVARCHAR(10))
                      + N':' + RIGHT(N'00' + CAST(@seq AS NVARCHAR(10)), 2);
        SET @pname = N'M5增量测试政策-' + @Cycle + N'-项目' + CAST(@ServiceItemId AS NVARCHAR(10))
                     + N'-' + RIGHT(N'00' + CAST(@seq AS NVARCHAR(10)), 2);
        IF NOT EXISTS (SELECT 1 FROM dbo.subsidy_policy WHERE doc_no = @doc)
            INSERT dbo.subsidy_policy
                (policy_name, district_code, target_category, service_item_id, care_level,
                 subsidy_mode, subsidy_standard, subsidy_ratio, per_capita_limit,
                 settle_cycle, effective_date, expire_date, doc_no, policy_status, remark)
            VALUES
                (@pname, N'110108', N'普通', @ServiceItemId, NULL,
                 N'按比例', CASE WHEN ISNULL(@si_price, 0) > 0 THEN @si_price ELSE 10.00 END,
                 @SubsidyRatio, @PerCapitaLimit,
                 N'月', @cycle_start, DATEADD(DAY, 180, @cycle_end), @doc, N'生效', @remark);
        SET @seq += 1;
    END;

    -- 若本次选中的订单含其他服务项目，按项目各补 1 条政策，保证订单服务项目与政策匹配
    DECLARE @other_sid INT, @other_price DECIMAL(10,2), @other_doc NVARCHAR(50);
    DECLARE cur_other CURSOR LOCAL FAST_FORWARD FOR
        SELECT DISTINCT service_id FROM #picks WHERE service_id <> @ServiceItemId ORDER BY service_id;
    OPEN cur_other; FETCH NEXT FROM cur_other INTO @other_sid;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        SELECT @other_price = price FROM dbo.service_item WHERE service_id = @other_sid;
        SET @other_doc = @PolicyDocPrefix + REPLACE(@Cycle, N'-', N'') + N'-' + CAST(@other_sid AS NVARCHAR(10)) + N'-01';
        IF NOT EXISTS (SELECT 1 FROM dbo.subsidy_policy WHERE doc_no = @other_doc)
            INSERT dbo.subsidy_policy
                (policy_name, district_code, target_category, service_item_id, care_level,
                 subsidy_mode, subsidy_standard, subsidy_ratio, per_capita_limit,
                 settle_cycle, effective_date, expire_date, doc_no, policy_status, remark)
            VALUES
                (N'M5增量测试政策-' + @Cycle + N'-项目' + CAST(@other_sid AS NVARCHAR(10)) + N'-01',
                 N'110108', N'普通', @other_sid, NULL,
                 N'按比例', CASE WHEN ISNULL(@other_price, 0) > 0 THEN @other_price ELSE 10.00 END,
                 @SubsidyRatio, @PerCapitaLimit,
                 N'月', @cycle_start, DATEADD(DAY, 180, @cycle_end), @other_doc, N'生效',
                 N'M5:inc:v1:policy:' + @Cycle + N':' + CAST(@other_sid AS NVARCHAR(10)) + N':01');
        FETCH NEXT FROM cur_other INTO @other_sid;
    END;
    CLOSE cur_other; DEALLOCATE cur_other;

    -- 2.2 申报（走正式过程）+ 明细（含有效工时）+ 回写汇总
    DECLARE @rn INT = 1, @elder INT, @order INT, @work INT, @srv INT, @amount DECIMAL(10,2),
            @effmin INT, @app INT, @pid INT, @subsidy DECIMAL(10,2), @selfpay DECIMAL(10,2),
            @hours DECIMAL(6,2), @seq2 INT;
    WHILE @rn <= @pick_cnt
    BEGIN
        SELECT @elder = elder_id, @order = order_id, @work = work_id, @srv = service_id,
               @amount = order_amount, @effmin = effective_minutes
        FROM #picks WHERE rn = @rn;

        IF @srv = @ServiceItemId
        BEGIN
            SET @seq2 = ((@rn - 1) % @PolicyCount) + 1;
            SET @doc = @PolicyDocPrefix + REPLACE(@Cycle, N'-', N'') + N'-' + CAST(@ServiceItemId AS NVARCHAR(10))
                       + N'-' + RIGHT(N'00' + CAST(@seq2 AS NVARCHAR(10)), 2);
        END
        ELSE
            SET @doc = @PolicyDocPrefix + REPLACE(@Cycle, N'-', N'') + N'-' + CAST(@srv AS NVARCHAR(10)) + N'-01';
        SELECT @pid = policy_id FROM dbo.subsidy_policy WHERE doc_no = @doc;

        -- SELECT 无匹配行时变量保持旧值，必须先置 NULL，否则会复用上一轮的申报单
        SET @app = NULL;
        SELECT @app = application_id FROM dbo.subsidy_application
        WHERE elder_id = @elder AND policy_id = @pid AND settle_cycle = @Cycle;

        IF @app IS NULL
        BEGIN
            EXEC dbo.usp_M5_CreateApplication
                @elder_id = @elder, @policy_id = @pid, @settle_cycle = @Cycle,
                @create_by = N'comm_admin', @application_id = @app OUTPUT;
            UPDATE dbo.subsidy_application SET remark = @AppMark WHERE application_id = @app;
        END;

        IF NOT EXISTS (SELECT 1 FROM dbo.subsidy_application_item WHERE order_id = @order)
        BEGIN
            SET @subsidy = ROUND(@amount * @SubsidyRatio, 2);
            SET @selfpay = @amount - @subsidy;
            SET @hours = ROUND(CONVERT(DECIMAL(10,4), @effmin) / 60.0, 2);
            INSERT dbo.subsidy_application_item
                (application_id, order_id, work_id, service_amount, subsidy_amount,
                 self_pay_amount, valid_hours, verify_result, remark)
            VALUES
                (@app, @order, @work, @amount, @subsidy, @selfpay, @hours, N'通过', @ItemMark);
            EXEC dbo.usp_M5_RefreshTotals @application_id = @app;
        END;

        SET @rn += 1;
    END;

    -- 2.3 审核/拨付状态分布（仅处理本次标记且仍为待社区初审的申报；处理完统一置 staged）
    --     20 张时：5 已拨付(2 日志/张=10)、3 审核通过未拨付(2×3=6)、3 街道复审中(1×3=3)、
    --     3 街道复审驳回(2×3=6)、6 待社区初审；审核日志合计 25 条 ≥20。
    IF OBJECT_ID(N'tempdb..#apps') IS NOT NULL DROP TABLE #apps;
    CREATE TABLE #apps (rn INT IDENTITY(1,1), application_id INT);
    INSERT #apps (application_id)
    SELECT application_id FROM dbo.subsidy_application
    WHERE remark = @AppMark AND audit_status = N'待社区初审'
    ORDER BY application_id;

    DECLARE @n_apps INT = (SELECT COUNT(*) FROM #apps), @k INT = 1, @cur_app INT, @after NVARCHAR(12);
    WHILE @k <= @n_apps
    BEGIN
        SELECT @cur_app = application_id FROM #apps WHERE rn = @k;
        SET @after = CASE
            WHEN @k <= 5 THEN N'审核通过'      -- 已拨付
            WHEN @k <= 8 THEN N'审核通过'      -- 未拨付（供拨付成功路径）
            WHEN @k <= 11 THEN N'街道复审中'
            WHEN @k <= 14 THEN N'审核驳回'     -- 街道复审驳回（两级日志）
            ELSE N'待社区初审' END;

        IF @after IN (N'街道复审中', N'审核通过', N'审核驳回')
        BEGIN
            EXEC dbo.usp_M5_AuditAdvance @application_id = @cur_app,
                @before_status = N'待社区初审', @after_status = N'街道复审中',
                @audit_node = N'社区初审', @audit_action = N'通过',
                @auditor_id = @u_comm, @auditor_org = N'社区审核单位',
                @audit_opinion = N'增量联调：社区初审通过';
        END;
        IF @after = N'审核通过'
            EXEC dbo.usp_M5_AuditAdvance @application_id = @cur_app,
                @before_status = N'街道复审中', @after_status = N'审核通过',
                @audit_node = N'街道复审', @audit_action = N'通过',
                @auditor_id = @u_street, @auditor_org = N'街道审核单位',
                @audit_opinion = N'增量联调：街道复审通过';
        ELSE IF @after = N'审核驳回'
            EXEC dbo.usp_M5_AuditAdvance @application_id = @cur_app,
                @before_status = N'街道复审中', @after_status = N'审核驳回',
                @audit_node = N'街道复审', @audit_action = N'驳回',
                @auditor_id = @u_street, @auditor_org = N'街道审核单位',
                @audit_opinion = N'增量联调：街道复审驳回，材料不齐需补正';

        IF @after = N'审核通过' AND @k <= 5
            UPDATE dbo.subsidy_application
               SET pay_status = N'已拨付', pay_time = SYSDATETIME(),
                   pay_voucher_no = CONCAT(N'M5-INC-PAY-', REPLACE(@Cycle, N'-', N''), N'-', application_id)
             WHERE application_id = @cur_app AND pay_status <> N'已拨付';

        SET @k += 1;
    END;

    -- 全部本次申报置 staged（包括保留待社区初审的），重跑不再流转
    UPDATE dbo.subsidy_application
       SET remark = @AppStagedMark
     WHERE remark = @AppMark;

    -- 2.4 质量监管：20 组“抽查→整改→提交→复查通过”闭环（自动写复查留痕，复查后解除限制）
    --     奇数序号：订单对象 → 机构级整改；偶数序号：护工对象 → 护工级整改。
    IF @IncludeSupervision = 1
    BEGIN
        IF OBJECT_ID(N'tempdb..#sup') IS NOT NULL DROP TABLE #sup;
        CREATE TABLE #sup (rn INT IDENTITY(1,1), order_id INT, caregiver_id INT, org_id INT);
        ;WITH d AS (
            SELECT o.order_id, dp.caregiver_id, c.org_id,
                   ROW_NUMBER() OVER (PARTITION BY o.order_id ORDER BY dp.dispatch_id) AS drn
            FROM dbo.service_order AS o
            JOIN dbo.service_item AS si ON si.service_id = o.service_id
            JOIN dbo.dispatch_record AS dp ON dp.order_id = o.order_id
            JOIN dbo.caregiver AS c ON c.caregiver_id = dp.caregiver_id
            WHERE o.order_status = N'已完成' AND o.confirm_status = N'已确认'
              AND si.is_subsidizable = 1 AND si.status = N'上架'
        )
        INSERT #sup (order_id, caregiver_id, org_id)
        SELECT TOP (@SupCount) order_id, caregiver_id, org_id
        FROM d WHERE drn = 1
        ORDER BY order_id;

        DECLARE @sup_n INT = (SELECT COUNT(*) FROM #sup), @s INT = 1;
        DECLARE @sorder INT, @scg INT, @sorg INT, @smark NVARCHAR(80), @srmark NVARCHAR(80),
                @sinsp INT, @srid INT, @dl_bad DATE = DATEADD(DAY, 7, CAST(SYSDATETIME() AS DATE)),
                @stype NVARCHAR(6), @s_cg_arg INT, @s_org_arg INT, @sinsp_method NVARCHAR(10),
                @sinsp_source NVARCHAR(10), @sscore DECIMAL(4,1);
        WHILE @s <= @sup_n
        BEGIN
            SELECT @sorder = order_id, @scg = caregiver_id, @sorg = org_id FROM #sup WHERE rn = @s;
            SET @smark  = @InspMark + N':' + @Cycle + N':' + RIGHT(N'00' + CAST(@s AS NVARCHAR(10)), 2);
            SET @srmark = @RectMark + N':' + @Cycle + N':' + RIGHT(N'00' + CAST(@s AS NVARCHAR(10)), 2);
            SET @stype  = CASE WHEN @s % 2 = 1 THEN N'订单' ELSE N'护工' END;
            SET @sinsp_method = CASE @s % 3 WHEN 1 THEN N'电话回访' WHEN 2 THEN N'上门核查' ELSE N'系统稽核' END;
            SET @sinsp_source = CASE @s % 3 WHEN 1 THEN N'系统随机' WHEN 2 THEN N'投诉转办' ELSE N'专项整治' END;
            SET @sscore = CAST(55 + (@s % 15) AS DECIMAL(4,1));

            -- 同上：先置 NULL，避免 SELECT 无匹配行时沿用上一轮抽查单
            SET @sinsp = NULL;
            SELECT @sinsp = inspection_id FROM dbo.quality_inspection WHERE remark = @smark;
            IF @sinsp IS NULL
            BEGIN
                INSERT dbo.quality_inspection
                    (object_type, order_id, caregiver_id, inspect_method, inspect_source, inspect_time,
                     inspector_id, inspector_org, score, authenticity, problem_tags, inspect_result,
                     rectify_flag, rectify_deadline, inspect_status, remark)
                VALUES
                    (@stype,
                     CASE WHEN @stype = N'订单' THEN @sorder ELSE NULL END,
                     CASE WHEN @stype = N'护工' THEN @scg ELSE NULL END,
                     @sinsp_method, @sinsp_source, SYSDATETIME(),
                     @u_civil, N'民政监管单位', @sscore, N'部分真实', N'服务记录不完整', N'不合格',
                     'Y', @dl_bad, N'已完成', @smark);
                SET @sinsp = SCOPE_IDENTITY();
            END;

            IF NOT EXISTS (SELECT 1 FROM dbo.rectification WHERE remark = @srmark)
            BEGIN
                IF @stype = N'订单'
                BEGIN
                    SET @s_cg_arg = NULL; SET @s_org_arg = @sorg;
                END
                ELSE
                BEGIN
                    SET @s_cg_arg = @scg; SET @s_org_arg = @sorg;
                END;
                EXEC dbo.usp_M5_CreateRectification
                    @inspection_id = @sinsp, @caregiver_id = @s_cg_arg, @org_id = @s_org_arg,
                    @problem_desc = N'增量联调：抽查发现服务记录不完整',
                    @requirement = N'补全服务记录并提交复查',
                    @deadline = @dl_bad, @rectify_id = @srid OUTPUT;
                EXEC dbo.usp_M5_SubmitRectification @rectify_id = @srid,
                    @submit_note = N'增量联调：已补全服务记录';
                EXEC dbo.usp_M5_ReviewRectification @rectify_id = @srid,
                    @reviewer_id = @u_street, @review_result = N'通过',
                    @remark = N'增量联调：复查通过并解除限制';
                -- 复查过程会回写 remark，这里在闭环后补回幂等标记
                UPDATE dbo.rectification SET remark = @srmark WHERE rectify_id = @srid;
            END;

            SET @s += 1;
        END;
    END;

    -- 2.5 提交前校验：七张表本次增量条数均须 ≥ @MinPerTable，否则整体回滚并报错
    DECLARE @c_pol INT, @c_app INT, @c_item INT, @c_log INT, @c_insp INT, @c_rect INT, @c_rlog INT,
            @shortfall NVARCHAR(2048) = N'';
    SELECT @c_pol  = COUNT(*) FROM dbo.subsidy_policy WHERE remark LIKE N'M5:inc:v1:policy:%';
    SELECT @c_app  = COUNT(*) FROM dbo.subsidy_application WHERE remark LIKE N'M5:inc:v1:app%';
    SELECT @c_item = COUNT(*) FROM dbo.subsidy_application_item WHERE remark = @ItemMark;
    SELECT @c_log  = COUNT(*) FROM dbo.subsidy_audit_log
                     WHERE application_id IN (SELECT application_id FROM dbo.subsidy_application WHERE remark LIKE N'M5:inc:v1:app%');
    SELECT @c_insp = COUNT(*) FROM dbo.quality_inspection WHERE remark LIKE N'M5:inc:v1:insp:%';
    SELECT @c_rect = COUNT(*) FROM dbo.rectification WHERE remark LIKE N'M5:inc:v1:rect:%';
    SELECT @c_rlog = COUNT(*) FROM dbo.rectification_review_log
                     WHERE rectify_id IN (SELECT rectify_id FROM dbo.rectification WHERE remark LIKE N'M5:inc:v1:rect:%');

    IF @c_pol  < @MinPerTable SET @shortfall += N'subsidy_policy=' + CAST(@c_pol AS NVARCHAR(10)) + N' ';
    IF @c_app  < @MinPerTable SET @shortfall += N'subsidy_application=' + CAST(@c_app AS NVARCHAR(10)) + N' ';
    IF @c_item < @MinPerTable SET @shortfall += N'subsidy_application_item=' + CAST(@c_item AS NVARCHAR(10)) + N' ';
    IF @c_log  < @MinPerTable SET @shortfall += N'subsidy_audit_log=' + CAST(@c_log AS NVARCHAR(10)) + N' ';
    IF @c_insp < @MinPerTable SET @shortfall += N'quality_inspection=' + CAST(@c_insp AS NVARCHAR(10)) + N' ';
    IF @c_rect < @MinPerTable SET @shortfall += N'rectification=' + CAST(@c_rect AS NVARCHAR(10)) + N' ';
    IF @c_rlog < @MinPerTable SET @shortfall += N'rectification_review_log=' + CAST(@c_rlog AS NVARCHAR(10)) + N' ';
    IF LEN(@shortfall) > 0
    BEGIN
        DECLARE @emsg NVARCHAR(2048) = N'增量数据未达每表 ≥' + CAST(@MinPerTable AS NVARCHAR(10)) + N' 要求，已整体回滚：' + @shortfall
            + N'。请确认统一库已具备足够的已完成订单+审核通过工时（≥20 组）及可派单护工后重试。';
        THROW 52306, @emsg, 1;
    END;

    COMMIT;

    -- ===================== 3. 结果核对 =====================
    PRINT N'增量写入完成（标记：M5:inc:v1:*），七表增量条数均 ≥ ' + CAST(@MinPerTable AS NVARCHAR(10)) + N'。核对：';
    SELECT N'subsidy_policy' AS item, @c_pol AS cnt
    UNION ALL SELECT N'subsidy_application', @c_app
    UNION ALL SELECT N'subsidy_application_item', @c_item
    UNION ALL SELECT N'subsidy_audit_log', @c_log
    UNION ALL SELECT N'quality_inspection', @c_insp
    UNION ALL SELECT N'rectification', @c_rect
    UNION ALL SELECT N'rectification_review_log', @c_rlog;

    SELECT a.audit_status, a.pay_status, COUNT(*) AS cnt
    FROM dbo.subsidy_application AS a
    WHERE a.remark LIKE N'M5:inc:v1:app%'
    GROUP BY a.audit_status, a.pay_status
    ORDER BY a.audit_status, a.pay_status;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK;
    THROW;
END CATCH;
GO
