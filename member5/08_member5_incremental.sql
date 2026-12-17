-- =============================================================
-- 成员5 补贴核算与质量监管  |  08 统一测试库增量数据方案（2026-12-17）
-- 用途：在「已有老人档案、可补贴服务项目、已完成订单、审核通过工时」的统一
--       测试库上，按需增量生成 M5 的补贴政策、申报、明细、审核日志、拨付与
--       质量抽查/整改数据；不执行 03 全量初始化脚本，不写入其他模块业务表。
-- 依赖（全部为读取现有数据，不硬编码主键）：
--   elder_profile(elder_id/community_name)、service_item(service_id/price/charge_unit/
--   is_subsidizable/status)、service_order(order_id/elder_id/service_id/total_amount/
--   order_status='已完成'/confirm_status='已确认')、dispatch_record(dispatch_id/order_id/
--   caregiver_id)、work_record(work_id/dispatch_id/review_status='通过'/effective_minutes>0)、
--   caregiver(caregiver_id/org_id)、service_org(org_id)、sys_user(username/real_name/org_id)。
-- 幂等：政策按 doc_no 唯一键；申报按 (elder,policy,cycle) 复用；明细按 order_id 唯一；
--       审核/拨付仅处理 remark='M5:inc:v1:app' 的未定级申报；抽查/整改按 remark 标记。
-- 说明：本脚本默认 @Execute=0 仅做依赖预检与可生成数量报告（不写库）；
--       确认预检通过后改 @Execute=1 再执行。暂时不要在统一测试库直接运行 03 全量脚本。
-- =============================================================
SET NOCOUNT ON;
SET XACT_ABORT ON;

-- ===================== 可调参数 =====================
DECLARE @Execute        BIT           = 0;          -- 0=只预检不写入；1=执行增量写入
DECLARE @Cycle          CHAR(7)       = '2026-11';  -- 目标结算周期 yyyy-mm
DECLARE @MaxApps        INT           = 20;         -- 最多生成多少个不同老人的申报（上限 20）
DECLARE @SubsidyRatio   DECIMAL(5,4)  = 0.8000;     -- 按比例补贴口径（0<ratio<=1）
DECLARE @PerCapitaLimit DECIMAL(10,2) = 500.00;
DECLARE @PolicyDocPrefix NVARCHAR(20) = N'M5-INC-';
DECLARE @IncludeSupervision BIT       = 1;          -- 是否生成 1 组抽查+整改闭环样例
DECLARE @ItemMark       NVARCHAR(60)  = N'M5:inc:v1:item';
DECLARE @AppMark        NVARCHAR(60)  = N'M5:inc:v1:app';
DECLARE @AppStagedMark  NVARCHAR(60)  = N'M5:inc:v1:app:staged';
DECLARE @InspMark       NVARCHAR(60)  = N'M5:inc:v1:insp';
DECLARE @RectMark       NVARCHAR(60)  = N'M5:inc:v1:rect';

-- ===================== 0. 结构/账号预检（不写库） =====================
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

-- 选 20 组不同老人（每个老人 1 单；订单未被既有明细引用；老人同周期同项目无有效申报）
IF OBJECT_ID(N'tempdb..#picks') IS NOT NULL DROP TABLE #picks;
CREATE TABLE #picks (rn INT IDENTITY(1,1), elder_id INT, order_id INT, work_id INT,
                     service_id INT, order_amount DECIMAL(10,2), effective_minutes INT);

;WITH cand AS (
    SELECT o.elder_id, o.order_id, o.service_id, o.total_amount,
           aw.work_id, aw.effective_minutes,
           ROW_NUMBER() OVER (PARTITION BY o.elder_id ORDER BY o.order_id) AS ern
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
            AND p.service_item_id = o.service_id AND a.audit_status <> N'审核驳回')
)
INSERT #picks (elder_id, order_id, work_id, service_id, order_amount, effective_minutes)
SELECT elder_id, order_id, work_id, service_id, total_amount, effective_minutes
FROM cand WHERE ern = 1
ORDER BY elder_id
OFFSET 0 ROWS FETCH NEXT @MaxApps ROWS ONLY;

DECLARE @pick_cnt INT = (SELECT COUNT(*) FROM #picks);
PRINT N'依赖扫描：可申报组合(订单+已审工时)=' + CAST(@eligible_total AS NVARCHAR(10))
    + N'；本次可新增申报组=' + CAST(@pick_cnt AS NVARCHAR(10))
    + N'（周期 ' + @Cycle + N'，上限 ' + CAST(@MaxApps AS NVARCHAR(10)) + N'）';

IF @Execute = 0
BEGIN
    PRINT N'当前 @Execute=0：仅预检，不写入任何数据。预检通过后将 @Execute 置 1 再执行。';
    SELECT p.rn, p.elder_id, e.elder_name, p.order_id, o.service_id, si.service_name,
           p.order_amount, p.work_id, p.effective_minutes,
           ROUND(CONVERT(DECIMAL(10,4), p.effective_minutes) / 60.0, 2) AS valid_hours
    FROM #picks AS p
    LEFT JOIN dbo.elder_profile AS e ON e.elder_id = p.elder_id
    LEFT JOIN dbo.service_order AS o ON o.order_id = p.order_id
    LEFT JOIN dbo.service_item AS si ON si.service_id = p.service_id
    ORDER BY p.rn;
    RETURN;
END;

-- ===================== 2. 增量写入（单一事务） =====================
BEGIN TRY
    BEGIN TRAN;

    -- 2.1 为本次涉及的服务项目各建一条“普通对象、无能力等级要求”的有效政策
    --     charge_unit=次/小时 均可采用“按比例”（CK_M5_policy_no_ratio 要求非按比例时 ratio 为 NULL）
    DECLARE @sid INT, @price DECIMAL(10,2), @doc NVARCHAR(50), @pid INT, @eff DATE, @exp DATE;
    DECLARE cur_srv CURSOR LOCAL FAST_FORWARD FOR SELECT DISTINCT service_id FROM #picks ORDER BY service_id;
    OPEN cur_srv; FETCH NEXT FROM cur_srv INTO @sid;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        SELECT @price = price FROM dbo.service_item WHERE service_id = @sid;
        SET @doc = @PolicyDocPrefix + REPLACE(@Cycle, N'-', N'') + N'-' + CAST(@sid AS NVARCHAR(10));
        IF NOT EXISTS (SELECT 1 FROM dbo.subsidy_policy WHERE doc_no = @doc)
        BEGIN
            INSERT dbo.subsidy_policy
                (policy_name, district_code, target_category, service_item_id, care_level,
                 subsidy_mode, subsidy_standard, subsidy_ratio, per_capita_limit,
                 settle_cycle, effective_date, expire_date, doc_no, policy_status, remark)
            VALUES
                (N'M5增量政策-' + @Cycle + N'-项目' + CAST(@sid AS NVARCHAR(10)),
                 N'110108', N'普通', @sid, NULL,
                 N'按比例', CASE WHEN ISNULL(@price, 0) > 0 THEN @price ELSE 1.00 END,
                 @SubsidyRatio, @PerCapitaLimit,
                 N'月', @cycle_start, DATEADD(DAY, 180, @cycle_end), @doc, N'生效',
                 N'M5:inc:v1:policy:' + @Cycle + N':' + CAST(@sid AS NVARCHAR(10)));
        END;
        FETCH NEXT FROM cur_srv INTO @sid;
    END;
    CLOSE cur_srv; DEALLOCATE cur_srv;

    -- 2.2 逐组创建申报（走正式过程）与明细（含有效工时），再回写汇总
    DECLARE @rn INT = 1, @elder INT, @order INT, @work INT, @srv INT, @amount DECIMAL(10,2),
            @effmin INT, @app INT, @subsidy DECIMAL(10,2), @selfpay DECIMAL(10,2), @hours DECIMAL(6,2);
    WHILE @rn <= @pick_cnt
    BEGIN
        SELECT @elder = elder_id, @order = order_id, @work = work_id, @srv = service_id,
               @amount = order_amount, @effmin = effective_minutes
        FROM #picks WHERE rn = @rn;

        SELECT @doc = @PolicyDocPrefix + REPLACE(@Cycle, N'-', N'') + N'-' + CAST(@srv AS NVARCHAR(10));
        SELECT @pid = policy_id FROM dbo.subsidy_policy WHERE doc_no = @doc;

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

    -- 2.3 审核/拨付状态分布（仅处理本次标记且仍为待社区初审的申报，可重复执行不重复流转）
    --     目标：5 已拨付、3 审核通过未拨付（供拨付成功路径）、3 街道复审中、
    --           3 审核驳回、其余保持待社区初审。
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
            WHEN @k <= 8 THEN N'审核通过'      -- 未拨付
            WHEN @k <= 11 THEN N'街道复审中'
            WHEN @k <= 14 THEN N'审核驳回'
            ELSE N'待社区初审' END;

        IF @after = N'审核驳回'
        BEGIN
            EXEC dbo.usp_M5_AuditAdvance @application_id = @cur_app,
                @before_status = N'待社区初审', @after_status = N'审核驳回',
                @audit_node = N'社区初审', @audit_action = N'驳回',
                @auditor_id = @u_comm, @auditor_org = N'社区审核单位',
                @audit_opinion = N'增量联调：申报材料不齐，驳回补正';
        END
        ELSE IF @after IN (N'街道复审中', N'审核通过')
        BEGIN
            EXEC dbo.usp_M5_AuditAdvance @application_id = @cur_app,
                @before_status = N'待社区初审', @after_status = N'街道复审中',
                @audit_node = N'社区初审', @audit_action = N'通过',
                @auditor_id = @u_comm, @auditor_org = N'社区审核单位',
                @audit_opinion = N'增量联调：社区初审通过';
            IF @after = N'审核通过'
                EXEC dbo.usp_M5_AuditAdvance @application_id = @cur_app,
                    @before_status = N'街道复审中', @after_status = N'审核通过',
                    @audit_node = N'街道复审', @audit_action = N'通过',
                    @auditor_id = @u_street, @auditor_org = N'街道审核单位',
                    @audit_opinion = N'增量联调：街道复审通过';
        END;

        IF @after = N'审核通过' AND @k <= 5
            UPDATE dbo.subsidy_application
               SET pay_status = N'已拨付', pay_time = SYSDATETIME(),
                   pay_voucher_no = CONCAT(N'M5-INC-PAY-', REPLACE(@Cycle, N'-', N''), N'-', application_id)
             WHERE application_id = @cur_app AND pay_status <> N'已拨付';

        SET @k += 1;
    END;

    -- 已定级申报改为 staged 标记，后续重跑不再流转
    UPDATE dbo.subsidy_application
       SET remark = @AppStagedMark
     WHERE remark = @AppMark
       AND audit_status <> N'待社区初审';

    -- 2.4 质量监管样例（可选）：1 条合格抽查 + 1 组“不合格抽查→整改→提交→复查通过”闭环
    --     闭环后 restrict_flag='N'，不会给统一测试库遗留受限机构/护工。
    IF @IncludeSupervision = 1
    BEGIN
        DECLARE @sup_order INT, @sup_cg INT, @sup_org INT;
        SELECT TOP (1) @sup_order = p.order_id, @sup_cg = d.caregiver_id, @sup_org = c.org_id
        FROM #picks AS p
        JOIN dbo.dispatch_record AS d ON d.order_id = p.order_id
        JOIN dbo.caregiver AS c ON c.caregiver_id = d.caregiver_id
        ORDER BY p.rn;

        IF @sup_order IS NOT NULL
        BEGIN
            -- 合格抽查（订单对象，无需整改）
            IF NOT EXISTS (SELECT 1 FROM dbo.quality_inspection WHERE remark = @InspMark + N':ok')
                INSERT dbo.quality_inspection
                    (object_type, order_id, inspect_method, inspect_source, inspect_time,
                     inspector_id, inspector_org, score, authenticity, inspect_result,
                     rectify_flag, inspect_status, remark)
                VALUES
                    (N'订单', @sup_order, N'电话回访', N'系统随机', SYSDATETIME(),
                     @u_civil, N'民政监管单位', 92.0, N'真实', N'合格', 'N', N'已完成', @InspMark + N':ok');

            -- 不合格抽查（护工对象，需整改）
            DECLARE @bad_insp INT, @dl_bad DATE = DATEADD(DAY, 7, CAST(SYSDATETIME() AS DATE));
            SELECT @bad_insp = inspection_id FROM dbo.quality_inspection WHERE remark = @InspMark + N':bad';
            IF @bad_insp IS NULL
            BEGIN
                INSERT dbo.quality_inspection
                    (object_type, caregiver_id, inspect_method, inspect_source, inspect_time,
                     inspector_id, inspector_org, score, authenticity, problem_tags,
                     inspect_result, rectify_flag, rectify_deadline, inspect_status, remark)
                VALUES
                    (N'护工', @sup_cg, N'上门核查', N'投诉转办', SYSDATETIME(),
                     @u_civil, N'民政监管单位', 62.0, N'部分真实', N'服务记录不完整',
                     N'不合格', 'Y', @dl_bad, N'已完成', @InspMark + N':bad');
                SET @bad_insp = SCOPE_IDENTITY();
            END;

            IF NOT EXISTS (SELECT 1 FROM dbo.rectification WHERE remark = @RectMark)
            BEGIN
                DECLARE @rid INT, @dl DATE = DATEADD(DAY, 7, CAST(SYSDATETIME() AS DATE));
                EXEC dbo.usp_M5_CreateRectification
                    @inspection_id = @bad_insp, @caregiver_id = @sup_cg, @org_id = @sup_org,
                    @problem_desc = N'增量联调：抽查发现服务记录不完整',
                    @requirement = N'补全服务记录并提交复查',
                    @deadline = @dl,
                    @rectify_id = @rid OUTPUT;
                UPDATE dbo.rectification SET remark = @RectMark WHERE rectify_id = @rid;
                EXEC dbo.usp_M5_SubmitRectification @rectify_id = @rid,
                    @submit_note = N'增量联调：已补全服务记录';
                EXEC dbo.usp_M5_ReviewRectification @rectify_id = @rid,
                    @reviewer_id = @u_street, @review_result = N'通过',
                    @remark = N'增量联调：复查通过并解除限制';
                -- 复查过程会回写 remark，这里在闭环后补回幂等标记
                UPDATE dbo.rectification SET remark = @RectMark WHERE rectify_id = @rid;
            END;
        END;
    END;

    COMMIT;

    -- ===================== 3. 结果核对 =====================
    PRINT N'增量写入完成（标记：M5:inc:v1:*）。核对：';
    SELECT N'subsidy_policy' AS item, COUNT(*) AS cnt FROM dbo.subsidy_policy WHERE remark LIKE N'M5:inc:v1:policy:%'
    UNION ALL SELECT N'subsidy_application', COUNT(*) FROM dbo.subsidy_application WHERE remark LIKE N'M5:inc:v1:app%'
    UNION ALL SELECT N'subsidy_application_item', COUNT(*) FROM dbo.subsidy_application_item WHERE remark = @ItemMark
    UNION ALL SELECT N'quality_inspection', COUNT(*) FROM dbo.quality_inspection WHERE remark LIKE N'M5:inc:v1:insp%'
    UNION ALL SELECT N'rectification', COUNT(*) FROM dbo.rectification WHERE remark = @RectMark;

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
