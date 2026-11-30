/* SSMS普通查询模式：先用数据库下拉框选择已新建的独立测试库。
只修改以下参数；不要只选中后半段执行。NULL目标默认拒绝；不自动切库/建库。
仅接受 M1_Integration_Test_ 前缀的专用库；名称中含Data/Prod/正式也拒绝。
名称和确认文本是防误操作边界，不能技术证明该库无正式数据，操作者须核实实例。
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
DECLARE @TargetDatabase sysname = NULL;
DECLARE @AllowWrite bit = 0;
DECLARE @ConfirmIndependentTest nvarchar(100) = N'';
-- 仅04测试器启用：导入完成核验后、COMMIT前抛错，走真实CATCH路径。
DECLARE @RollbackProbe bit = 0;
IF @TargetDatabase IS NULL OR DB_NAME() <> @TargetDatabase
 OR DB_ID()<=4 OR LEFT(@TargetDatabase,20)<>N'M1_Integration_Test_'
 OR @TargetDatabase LIKE N'%Data%' OR @TargetDatabase LIKE N'%Prod%'
 OR @TargetDatabase LIKE N'%正式%'
 THROW 53000,N'请明确指定并选择 M1_Integration_Test_ 前缀的独立测试库，禁止正式Data库。',1;
IF @@TRANCOUNT<>0 THROW 53000,N'禁止外层事务；请使用无未提交事务的专用查询窗口。',1;
IF @AllowWrite IS NULL THROW 53000,N'AllowWrite不得为空。',1;
IF @AllowWrite=1 AND ISNULL(@ConfirmIndependentTest,N'')<>N'我确认这是独立测试库并授权本脚本写入'
 THROW 53000,N'写入必须同时设置确认文本与AllowWrite。',1;

-- 默认只读；还需双授权才能调用带写入权限的真实脚本或模拟插入。
-- REPEAT：完成B1/B2后；ACTUAL_B1：B1之前；ACTUAL_B2：B1之后B2之前。
-- SIMULATE：独立模拟事务，仅说明模拟故障回滚，不等于导入脚本异常覆盖。
DECLARE @Mode varchar(20)='REPEAT';
IF @AllowWrite=0 BEGIN SELECT N'测试未运行；默认只读。授权后按README选择阶段与模式。' AS result; RETURN; END;
IF @Mode NOT IN('REPEAT','ACTUAL_B1','ACTUAL_B2','SIMULATE') THROW 53400,N'未知测试模式。',1;
DECLARE @B1 nvarchar(max)=
CAST(N'' AS nvarchar(max))+N'/* SSMS普通查询模式：先用数据库下拉框选择已新建的独立测试库。
只修改以下参数；不要只选中后半段执行。NULL目标默认拒绝；不自动切库/建库。
仅接受 M1_Integration_Test_ 前缀的专用库；名称中含Data/Prod/正式也拒绝。
名称和确认文本是防误操作边界，不能技术证明该库无正式数据，操作者须核实实例。
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
DECLARE @TargetDatabase sysname = NULL;
DECLARE @AllowWrite bit = 0;
DECLARE @ConfirmIndependentTest nvarchar(100) = N'''';
-- 仅04测试器启用：导入完成核验后、COMMIT前抛错，走真实CATCH路径。
DECLARE @RollbackProbe bit = 0;
IF @TargetDatabase IS NULL OR DB_NAME() <> @TargetDatabase
 OR DB_ID()<=4 OR LEFT(@TargetDatabase,20)<>N''M1_Integration_Test_''
 OR @TargetDatabase LIKE N''%Data%'' OR @TargetDatabase LIKE N''%Prod%''
 OR @TargetDatabase LIKE N''%正式%''
 THROW 53000,N''请明确指定并选择 M1_Integration_Test_ 前缀的独立测试库，禁止正式Data库。'',1;
IF @@TRANCOUNT<>0 THROW 53000,N''禁止外层事务；请使用无未提交事务的专用查询窗口。'',1;
IF @AllowWrite IS NULL THROW 53000,N''AllowWrite不得为空。'',1;
IF @AllowWrite=1 AND ISNULL(@ConfirmIndependentTest,N'''')<>N''我确认这是独立测试库并授权本脚本写入''
 THROW 53000,N''写入必须同时设置确认文本与AllowWrite。'',1;
-- 最新五模块对象/列/约束清单：允许增加表和列，不用全库固定总数判定。
DECLARE @Cols TABLE(t sysname,c sysname,typ sysname,n int,s int,nullable bit,ident bit);
INSERT @Cols VALUES
(N''service_org'',N''org_id'',N''int'',0,0,0,1),
(N''service_org'',N''org_name'',N''nvarchar'',100,0,0,0),
(N''service_org'',N''contact_person'',N''nvarchar'',50,0,0,0),
(N''service_org'',N''contact_phone'',N''varchar'',20,0,0,0),
(N''service_org'',N''org_address'',N''nvarchar'',200,0,0,0),
(N''service_org'',N''service_area'',N''nvarchar'',200,0,0,0),
(N''service_org'',N''org_status'',N''nvarchar'',10,0,0,0),
(N''service_org'',N''remark'',N''nvarchar'',200,0,1,0),
(N''elder_profile'',N''elder_id'',N''int'',0,0,0,1),
(N''elder_profile'',N''elder_name'',N''nvarchar'',50,0,0,0),
(N''elder_profile'',N''id_card_no'',N''char'',18,0,0,0),
(N''elder_profile'',N''birth_date'',N''date'',0,0,0,0),
(N''elder_profile'',N''address'',N''nvarchar'',200,0,0,0),
(N''elder_profile'',N''community_name'',N''nvarchar'',50,0,0,0),
(N''elder_profile'',N''guardian_name'',N''nvarchar'',50,0,1,0),
(N''elder_profile'',N''guardian_phone'',N''varchar'',20,0,1,0),
(N''elder_profile'',N''is_living_alone'',N''bit'',0,0,0,0),
(N''elder_profile'',N''is_disabled'',N''bit'',0,0,0,0),
(N''elder_profile'',N''is_low_income'',N''bit'',0,0,0,0),
(N''elder_profile'',N''archive_status'',N''nvarchar'',10,0,0,0),
(N''ability_assessment'',N''assessment_id'',N''int'',0,0,0,1),
(N''ability_assessment'',N''elder_id'',N''int'',0,0,0,0),
(N''ability_assessment'',N''scale_type'',N''nvarchar'',30,0,0,0),
(N''ability_assessment'',N''score'',N''decimal'',6,2,0,0),
(N''ability_assessment'',N''ability_level'',N''nvarchar'',20,0,0,0),
(N''ability_assessment'',N''assessor_name'',N''nvarchar'',50,0,0,0),
(N''ability_assessment'',N''assessment_date'',N''date'',0,0,0,0),
(N''ability_assessment'',N''valid_until'',N''date'',0,0,0,0),
(N''care_plan'',N''plan_id'',N''int'',0,0,0,1),
(N''care_plan'',N''elder_id'',N''int'',0,0,0,0),
(N''care_plan'',N''service_package_name'',N''nvarchar'',100,0,0,0),
(N''care_plan'',N''service_frequency'',N''nvarchar'',50,0,0,0),
(N''care_p'+
N'lan'',N''start_date'',N''date'',0,0,0,0),
(N''care_plan'',N''end_date'',N''date'',0,0,0,0),
(N''care_plan'',N''responsible_caregiver_id'',N''int'',0,0,1,0),
(N''care_plan'',N''plan_status'',N''nvarchar'',10,0,0,0),
(N''care_plan_item'',N''plan_item_id'',N''int'',0,0,0,1),
(N''care_plan_item'',N''plan_id'',N''int'',0,0,0,0),
(N''care_plan_item'',N''service_id'',N''int'',0,0,0,0),
(N''service_item'',N''service_id'',N''int'',0,0,0,1),
(N''service_item'',N''service_name'',N''nvarchar'',50,0,0,0),
(N''service_item'',N''service_type'',N''nvarchar'',30,0,0,0),
(N''service_item'',N''price'',N''decimal'',10,2,0,0),
(N''service_item'',N''duration'',N''int'',0,0,0,0),
(N''service_item'',N''description'',N''nvarchar'',255,0,1,0),
(N''service_item'',N''status'',N''nvarchar'',10,0,0,0),
(N''service_item'',N''charge_unit'',N''nvarchar'',10,0,0,0),
(N''service_item'',N''is_subsidizable'',N''bit'',0,0,0,0),
(N''service_order'',N''order_id'',N''int'',0,0,0,1),
(N''service_order'',N''elder_id'',N''int'',0,0,0,0),
(N''service_order'',N''service_id'',N''int'',0,0,0,0),
(N''service_order'',N''order_time'',N''datetime2'',0,0,0,0),
(N''service_order'',N''appointment_time'',N''datetime2'',0,0,0,0),
(N''service_order'',N''order_status'',N''nvarchar'',20,0,0,0),
(N''service_order'',N''total_amount'',N''decimal'',10,2,0,0),
(N''service_order'',N''remark'',N''nvarchar'',255,0,1,0),
(N''service_order'',N''duration_minutes'',N''int'',0,0,0,0),
(N''service_order'',N''service_address'',N''nvarchar'',200,0,0,0),
(N''service_order'',N''service_latitude'',N''decimal'',10,7,1,0),
(N''service_order'',N''service_longitude'',N''decimal'',10,7,1,0),
(N''service_order'',N''allowed_radius_m'',N''int'',0,0,1,0),
(N''service_order'',N''order_channel'',N''nvarchar'',20,0,0,0),
(N''service_order'',N''confirm_status'',N''nvarchar'',10,0,0,0),
(N''dispatch_record'',N''dispatch_id'',N''int'',0,0,0,1),
(N''dispatch_record'',N''order_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''caregiver_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''dispatch_time'',N''datetime2'',0,0,0,0),
(N''dispatch_record'',N''accept_time'',N''datetime2'',0,0,1,0),
(N''dispatch_record'',N''dispatch_status'',N''nvarchar'',20,0,0,0),
(N''dispatch_record'',N''remark'',N''nvarchar'',255,0,1,0),
(N''dispatch_record'',N''schedule_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''reassign_reason'',N''nvarchar'',200,0,1,0),
(N''dispatch_record'',N''service_record'',N''nvarchar'',500,0,1,0),
(N''caregiver'',N''caregiver_id'',N''int'',0,0,0,1),
(N''caregiver'',N''caregiver_name'',N''nvarchar'',50,0,0,0),
(N''caregiver'',N''org_id'',N''int'',0,0,0,0),
(N''caregiver'',N''phone'',N''varchar'',20,0,0,0),
(N''caregiver'',N''service_area'',N''nvarchar'',200,0,0,0),
(N''caregiver'',N''employment_status'',N''nvarchar'',10,0,0,0),
(N''caregiver_certificate'',N''certificate_id'',N''int'',0,0,0,1),
(N''caregiver_certificate'',N''caregiver_id'',N''int'',0,0,0,0),
(N''caregiver_certificate'',N''certificate_no'',N''nvarchar'',50,0,0,0),
(N''caregiver_certificate'',N''certificate_type'',N''nvarchar'',50,0,0,0),
(N''caregiver_certificate'',N''service_id'',N''int'',0,0,0,0),
(N''caregiver_certificate'',N''qualification_level'',N''nvarchar'',30,0,0,0),
(N''caregiver_certificate'',N''valid_from'',N''date'',0,0,0,0),
(N''caregiver_certificate'',N''valid_to'',N''date'',0,0,'+
N'0,0),
(N''caregiver_certificate'',N''certificate_status'',N''nvarchar'',10,0,0,0),
(N''caregiver_schedule'',N''schedule_id'',N''int'',0,0,0,1),
(N''caregiver_schedule'',N''caregiver_id'',N''int'',0,0,0,0),
(N''caregiver_schedule'',N''start_time'',N''datetime2'',0,0,0,0),
(N''caregiver_schedule'',N''end_time'',N''datetime2'',0,0,0,0),
(N''caregiver_schedule'',N''max_orders'',N''int'',0,0,0,0),
(N''caregiver_schedule'',N''schedule_status'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''work_id'',N''int'',0,0,0,1),
(N''work_record'',N''schedule_id'',N''int'',0,0,0,0),
(N''work_record'',N''dispatch_id'',N''int'',0,0,0,0),
(N''work_record'',N''check_in_time'',N''datetime2'',0,0,0,0),
(N''work_record'',N''check_out_time'',N''datetime2'',0,0,1,0),
(N''work_record'',N''check_in_location'',N''nvarchar'',200,0,1,0),
(N''work_record'',N''check_out_location'',N''nvarchar'',200,0,1,0),
(N''work_record'',N''fence_result'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''effective_minutes'',N''int'',0,0,1,0),
(N''work_record'',N''review_status'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''review_note'',N''nvarchar'',255,0,1,0),
(N''sys_user'',N''user_id'',N''int'',0,0,0,1),
(N''sys_user'',N''username'',N''nvarchar'',50,0,0,0),
(N''sys_user'',N''password_hash'',N''varchar'',256,0,0,0),
(N''sys_user'',N''password_salt'',N''varchar'',64,0,0,0),
(N''sys_user'',N''real_name'',N''nvarchar'',50,0,0,0),
(N''sys_user'',N''phone'',N''varchar'',20,0,1,0),
(N''sys_user'',N''email'',N''varchar'',100,0,1,0),
(N''sys_user'',N''role_code'',N''nvarchar'',30,0,0,0),
(N''sys_user'',N''org_id'',N''int'',0,0,1,0),
(N''sys_user'',N''elder_id'',N''int'',0,0,1,0),
(N''sys_user'',N''caregiver_id'',N''int'',0,0,1,0),
(N''sys_user'',N''user_status'',N''nvarchar'',10,0,0,0),
(N''sys_user'',N''login_fail_count'',N''int'',0,0,0,0),
(N''sys_user'',N''lock_until'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''last_login_time'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''pwd_update_time'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''created_at'',N''datetime2'',0,0,0,0),
(N''sys_user'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''device_id'',N''int'',0,0,0,1),
(N''monitor_device'',N''elder_id'',N''int'',0,0,0,0),
(N''monitor_device'',N''device_type'',N''nvarchar'',20,0,0,0),
(N''monitor_device'',N''install_position'',N''nvarchar'',100,0,1,0),
(N''monitor_device'',N''bind_time'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''unbind_time'',N''datetime2'',0,0,1,0),
(N''monitor_device'',N''device_status'',N''nvarchar'',10,0,0,0),
(N''monitor_device'',N''device_sn'',N''nvarchar'',50,0,0,0),
(N''monitor_device'',N''created_at'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''vital_sign'',N''vital_id'',N''int'',0,0,0,1),
(N''vital_sign'',N''device_id'',N''int'',0,0,0,0),
(N''vital_sign'',N''elder_id'',N''int'',0,0,0,0),
(N''vital_sign'',N''collect_time'',N''datetime2'',0,0,0,0),
(N''vital_sign'',N''indicator_type'',N''nvarchar'',20,0,0,0),
(N''vital_sign'',N''indicator_value'',N''nvarchar'',30,0,0,0),
(N''vital_sign'',N''is_abnormal'',N''bit'',0,0,0,0),
(N''vital_sign'',N''data_source'',N''nvarchar'',20,0,0,0),
(N''vital_sign'',N''created_at'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''event_id'',N''int'',0,0,0,1),
(N''emergency_event'',N''elder_id'',N''int'',0,0,0,0),
(N''e'+
N'mergency_event'',N''trigger_source'',N''nvarchar'',20,0,0,0),
(N''emergency_event'',N''event_level'',N''nvarchar'',10,0,0,0),
(N''emergency_event'',N''happen_time'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''response_deadline'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''responder_id'',N''int'',0,0,1,0),
(N''emergency_event'',N''arrive_time'',N''datetime2'',0,0,1,0),
(N''emergency_event'',N''event_status'',N''nvarchar'',10,0,0,0),
(N''emergency_event'',N''dispose_result'',N''nvarchar'',255,0,1,0),
(N''emergency_event'',N''close_time'',N''datetime2'',0,0,1,0),
(N''emergency_event'',N''created_at'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''subsidy_policy'',N''policy_id'',N''int'',0,0,0,1),
(N''subsidy_policy'',N''policy_name'',N''nvarchar'',100,0,0,0),
(N''subsidy_policy'',N''district_code'',N''nvarchar'',12,0,0,0),
(N''subsidy_policy'',N''target_category'',N''nvarchar'',10,0,0,0),
(N''subsidy_policy'',N''service_item_id'',N''int'',0,0,0,0),
(N''subsidy_policy'',N''care_level'',N''nvarchar'',10,0,1,0),
(N''subsidy_policy'',N''subsidy_mode'',N''nvarchar'',10,0,0,0),
(N''subsidy_policy'',N''subsidy_standard'',N''decimal'',10,2,0,0),
(N''subsidy_policy'',N''subsidy_ratio'',N''decimal'',5,4,1,0),
(N''subsidy_policy'',N''per_capita_limit'',N''decimal'',10,2,1,0),
(N''subsidy_policy'',N''settle_cycle'',N''char'',6,0,0,0),
(N''subsidy_policy'',N''effective_date'',N''date'',0,0,0,0),
(N''subsidy_policy'',N''expire_date'',N''date'',0,0,1,0),
(N''subsidy_policy'',N''doc_no'',N''nvarchar'',50,0,1,0),
(N''subsidy_policy'',N''policy_status'',N''nvarchar'',8,0,0,0),
(N''subsidy_policy'',N''create_time'',N''datetime2'',0,0,0,0),
(N''subsidy_policy'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_application'',N''application_id'',N''int'',0,0,0,1),
(N''subsidy_application'',N''elder_id'',N''int'',0,0,0,0),
(N''subsidy_application'',N''policy_id'',N''int'',0,0,0,0),
(N''subsidy_application'',N''settle_cycle'',N''char'',7,0,0,0),
(N''subsidy_application'',N''application_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application'',N''self_pay_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application'',N''order_count'',N''int'',0,0,0,0),
(N''subsidy_application'',N''total_hours'',N''decimal'',8,2,0,0),
(N''subsidy_application'',N''apply_type'',N''nvarchar'',8,0,0,0),
(N''subsidy_application'',N''audit_status'',N''nvarchar'',12,0,0,0),
(N''subsidy_application'',N''current_auditor_id'',N''int'',0,0,1,0),
(N''subsidy_application'',N''audit_finish_time'',N''datetime2'',0,0,1,0),
(N''subsidy_application'',N''pay_status'',N''nvarchar'',8,0,0,0),
(N''subsidy_application'',N''pay_time'',N''datetime2'',0,0,1,0),
(N''subsidy_application'',N''pay_voucher_no'',N''nvarchar'',40,0,1,0),
(N''subsidy_application'',N''create_by'',N''nvarchar'',20,0,0,0),
(N''subsidy_application'',N''create_time'',N''datetime2'',0,0,0,0),
(N''subsidy_application'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_application_item'',N''item_id'',N''int'',0,0,0,1),
(N''subsidy_application_item'',N''application_id'',N''int'',0,0,0,0),
(N''subsidy_application_item'',N''order_id'',N''int'',0,0,0,0),
(N''subsidy_application_item'',N''work_id'',N''int'',0,0,1,0),
(N''subsidy_application_item'',N''service_amount'',N''decimal'',10,2,0,0),
(N''subsid'+
N'y_application_item'',N''subsidy_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application_item'',N''self_pay_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application_item'',N''valid_hours'',N''decimal'',6,2,1,0),
(N''subsidy_application_item'',N''verify_result'',N''nvarchar'',8,0,0,0),
(N''subsidy_application_item'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''audit_id'',N''int'',0,0,0,1),
(N''subsidy_audit_log'',N''application_id'',N''int'',0,0,0,0),
(N''subsidy_audit_log'',N''audit_node'',N''nvarchar'',10,0,0,0),
(N''subsidy_audit_log'',N''auditor_id'',N''int'',0,0,0,0),
(N''subsidy_audit_log'',N''auditor_org'',N''nvarchar'',60,0,0,0),
(N''subsidy_audit_log'',N''audit_action'',N''nvarchar'',10,0,0,0),
(N''subsidy_audit_log'',N''audit_opinion'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''before_status'',N''nvarchar'',12,0,1,0),
(N''subsidy_audit_log'',N''after_status'',N''nvarchar'',12,0,0,0),
(N''subsidy_audit_log'',N''audit_time'',N''datetime2'',0,0,0,0),
(N''subsidy_audit_log'',N''attach_url'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''client_ip'',N''varchar'',45,0,1,0),
(N''quality_inspection'',N''inspection_id'',N''int'',0,0,0,1),
(N''quality_inspection'',N''object_type'',N''nvarchar'',6,0,0,0),
(N''quality_inspection'',N''order_id'',N''int'',0,0,1,0),
(N''quality_inspection'',N''caregiver_id'',N''int'',0,0,1,0),
(N''quality_inspection'',N''inspect_method'',N''nvarchar'',10,0,0,0),
(N''quality_inspection'',N''inspect_source'',N''nvarchar'',10,0,1,0),
(N''quality_inspection'',N''inspect_time'',N''datetime2'',0,0,0,0),
(N''quality_inspection'',N''inspector_id'',N''int'',0,0,0,0),
(N''quality_inspection'',N''inspector_org'',N''nvarchar'',60,0,0,0),
(N''quality_inspection'',N''score'',N''decimal'',4,1,1,0),
(N''quality_inspection'',N''authenticity'',N''nvarchar'',8,0,1,0),
(N''quality_inspection'',N''problem_tags'',N''nvarchar'',100,0,1,0),
(N''quality_inspection'',N''inspect_result'',N''nvarchar'',8,0,0,0),
(N''quality_inspection'',N''rectify_flag'',N''char'',1,0,0,0),
(N''quality_inspection'',N''rectify_deadline'',N''date'',0,0,1,0),
(N''quality_inspection'',N''inspect_status'',N''nvarchar'',8,0,0,0),
(N''quality_inspection'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification'',N''rectify_id'',N''int'',0,0,0,1),
(N''rectification'',N''inspection_id'',N''int'',0,0,0,0),
(N''rectification'',N''caregiver_id'',N''int'',0,0,1,0),
(N''rectification'',N''org_id'',N''int'',0,0,0,0),
(N''rectification'',N''rectify_scope'',N''nvarchar'',4,0,0,0),
(N''rectification'',N''problem_desc'',N''nvarchar'',200,0,0,0),
(N''rectification'',N''rectify_requirement'',N''nvarchar'',200,0,0,0),
(N''rectification'',N''rectify_deadline'',N''date'',0,0,0,0),
(N''rectification'',N''rectify_status'',N''nvarchar'',10,0,0,0),
(N''rectification'',N''submit_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''review_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''reviewer_id'',N''int'',0,0,1,0),
(N''rectification'',N''review_result'',N''nvarchar'',8,0,1,0),
(N''rectification'',N''restrict_flag'',N''char'',1,0,0,0),
(N''rectification'',N''release_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification_review_log'',N''review_log_id'',N''int'',0,0,0,1),
(N''rectification_review'+
N'_log'',N''rectify_id'',N''int'',0,0,0,0),
(N''rectification_review_log'',N''review_seq'',N''int'',0,0,0,0),
(N''rectification_review_log'',N''review_result'',N''nvarchar'',6,0,0,0),
(N''rectification_review_log'',N''reviewer_id'',N''int'',0,0,1,0),
(N''rectification_review_log'',N''review_time'',N''datetime2'',0,0,0,0),
(N''rectification_review_log'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification_review_log'',N''logged_at'',N''datetime2'',0,0,0,0);
IF EXISTS(SELECT 1 FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N''dbo.''+v.t,N''U'') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N''nvarchar'',N''varchar'',N''char'') AND c.max_length<>v.n*CASE WHEN v.typ=N''nvarchar'' THEN 2 ELSE 1 END)
 OR (v.typ=N''decimal'' AND (c.precision<>v.n OR c.scale<>v.s)))
BEGIN
 SELECT v.*,c.max_length,c.precision,c.scale FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N''dbo.''+v.t,N''U'') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N''nvarchar'',N''varchar'',N''char'') AND c.max_length<>v.n*CASE WHEN v.typ=N''nvarchar'' THEN 2 ELSE 1 END)
 OR (v.typ=N''decimal'' AND (c.precision<>v.n OR c.scale<>v.s));
 THROW 53001,N''最新DDL列缺失或类型不符；不得用模拟父表替代正式DDL。'',1;
END;
DECLARE @Checks TABLE(t sysname,n sysname);
INSERT @Checks VALUES
(N''ability_assessment'',N''CK_ability_assessment_level''),
(N''ability_assessment'',N''CK_ability_assessment_scale_type''),
(N''ability_assessment'',N''CK_ability_assessment_score''),
(N''ability_assessment'',N''CK_ability_assessment_valid_date''),
(N''care_plan'',N''CK_care_plan_date''),
(N''care_plan'',N''CK_care_plan_status''),
(N''caregiver'',N''CK_M3_caregiver_employment_status_enum''),
(N''caregiver_certificate'',N''CK_M3_caregiver_certificate_certificate_status_enum''),
(N''caregiver_certificate'',N''CK_M3_caregiver_certificate_valid_dates''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_positive_capacity''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_schedule_status_enum''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_time_range''),
(N''dispatch_record'',N''CK_M2_dispatch_accept''),
(N''dispatch_record'',N''CK_M2_dispatch_status''),
(N''elder_profile'',N''CK_elder_profile_archive_status''),
(N''elder_profile'',N''CK_elder_profile_is_disabled''),
(N''elder_profile'',N''CK_elder_profile_is_living_alone''),
(N''elder_profile'',N''CK_elder_profile_is_low_income''),
(N''emergency_event'',N''CK_emergency_event_closed''),
(N''emergency_event'',N''CK_emergency_event_deadline''),
(N''emergency_event'',N''CK_emergency_event_level''),
(N''emergency_event'',N''CK_emergency_event_misreport''),
(N''emergency_event'',N''CK_emergency_event_responder''),
(N''emergency_event'',N''CK_emergency_event_source''),
(N''emergency_event'',N''CK_emergency_event_status''),
(N''emergency_event'',N''CK_emergency_event_time''),
(N''monitor_device'',N''CK_monitor_device_retired''),
(N''monitor_device'',N''CK_monitor_device_status''),
(N''monitor_device'',N''CK_monitor_device_type''),
'+
N'(N''monitor_device'',N''CK_monitor_device_unbind''),
(N''quality_inspection'',N''CK_M5_insp_auth''),
(N''quality_inspection'',N''CK_M5_insp_deadline''),
(N''quality_inspection'',N''CK_M5_insp_method''),
(N''quality_inspection'',N''CK_M5_insp_object''),
(N''quality_inspection'',N''CK_M5_insp_object_exclusive''),
(N''quality_inspection'',N''CK_M5_insp_rectify''),
(N''quality_inspection'',N''CK_M5_insp_result''),
(N''quality_inspection'',N''CK_M5_insp_score''),
(N''quality_inspection'',N''CK_M5_insp_source''),
(N''quality_inspection'',N''CK_M5_insp_status''),
(N''rectification'',N''CK_M5_rect_pass''),
(N''rectification'',N''CK_M5_rect_release''),
(N''rectification'',N''CK_M5_rect_restrict''),
(N''rectification'',N''CK_M5_rect_result''),
(N''rectification'',N''CK_M5_rect_scope''),
(N''rectification'',N''CK_M5_rect_scope_target''),
(N''rectification'',N''CK_M5_rect_status''),
(N''rectification'',N''CK_M5_rect_submit''),
(N''rectification_review_log'',N''CK_M5_rlog_result''),
(N''rectification_review_log'',N''CK_M5_rlog_seq''),
(N''service_item'',N''CK_M2_item_charge_unit''),
(N''service_item'',N''CK_M2_item_duration''),
(N''service_item'',N''CK_M2_item_price''),
(N''service_item'',N''CK_M2_item_status''),
(N''service_item'',N''CK_M2_item_type''),
(N''service_order'',N''CK_M2_order_address''),
(N''service_order'',N''CK_M2_order_amount''),
(N''service_order'',N''CK_M2_order_channel''),
(N''service_order'',N''CK_M2_order_complete_confirm''),
(N''service_order'',N''CK_M2_order_confirm''),
(N''service_order'',N''CK_M2_order_duration''),
(N''service_order'',N''CK_M2_order_fence''),
(N''service_order'',N''CK_M2_order_status''),
(N''service_order'',N''CK_M2_order_time''),
(N''service_org'',N''CK_service_org_org_status''),
(N''subsidy_application'',N''CK_M5_app_amount''),
(N''subsidy_application'',N''CK_M5_app_audit''),
(N''subsidy_application'',N''CK_M5_app_audit_time''),
(N''subsidy_application'',N''CK_M5_app_cycle''),
(N''subsidy_application'',N''CK_M5_app_hours''),
(N''subsidy_application'',N''CK_M5_app_ordercnt''),
(N''subsidy_application'',N''CK_M5_app_pay''),
(N''subsidy_application'',N''CK_M5_app_pay_time''),
(N''subsidy_application'',N''CK_M5_app_selfpay''),
(N''subsidy_application'',N''CK_M5_app_type''),
(N''subsidy_application_item'',N''CK_M5_item_hours''),
(N''subsidy_application_item'',N''CK_M5_item_reconcile''),
(N''subsidy_application_item'',N''CK_M5_item_selfpay''),
(N''subsidy_application_item'',N''CK_M5_item_service''),
(N''subsidy_application_item'',N''CK_M5_item_subsidy''),
(N''subsidy_application_item'',N''CK_M5_item_verify''),
(N''subsidy_audit_log'',N''CK_M5_audit_action''),
(N''subsidy_audit_log'',N''CK_M5_audit_node''),
(N''subsidy_audit_log'',N''CK_M5_audit_opinion''),
(N''subsidy_audit_log'',N''CK_M5_audit_status''),
(N''subsidy_policy'',N''CK_M5_policy_care_level''),
(N''subsidy_policy'',N''CK_M5_policy_cycle''),
(N''subsidy_policy'',N''CK_M5_policy_date''),
(N''subsidy_policy'',N''CK_M5_policy_limit''),
(N''subsidy_policy'',N''CK_M5_policy_mode''),
(N''subsidy_policy'',N''CK_M5_policy_no_ratio''),
(N''subsidy_policy'',N''CK_M5_policy_ratio''),
(N''subsidy_policy'',N''CK_M5_policy_ratio_required''),
(N''subsidy_policy'',N''CK_M5_policy_standard''),
(N''subsidy_policy'',N''CK_M5_policy_statu'+
N's''),
(N''subsidy_policy'',N''CK_M5_policy_target''),
(N''sys_user'',N''CK_user_fail_count''),
(N''sys_user'',N''CK_user_lock''),
(N''sys_user'',N''CK_user_role''),
(N''sys_user'',N''CK_user_role_identity''),
(N''sys_user'',N''CK_user_status''),
(N''vital_sign'',N''CK_vital_sign_fall''),
(N''vital_sign'',N''CK_vital_sign_source''),
(N''vital_sign'',N''CK_vital_sign_type''),
(N''vital_sign'',N''CK_vital_sign_value''),
(N''work_record'',N''CK_M3_work_record_abnormal_note''),
(N''work_record'',N''CK_M3_work_record_checkout''),
(N''work_record'',N''CK_M3_work_record_checkout_location''),
(N''work_record'',N''CK_M3_work_record_fence_result_enum''),
(N''work_record'',N''CK_M3_work_record_minutes''),
(N''work_record'',N''CK_M3_work_record_review_ready''),
(N''work_record'',N''CK_M3_work_record_review_status_enum'');
IF EXISTS(SELECT 1 FROM @Checks v WHERE NOT EXISTS(SELECT 1 FROM sys.check_constraints c
 WHERE c.parent_object_id=OBJECT_ID(N''dbo.''+v.t) AND c.name=v.n AND c.is_disabled=0 AND c.is_not_trusted=0))
 THROW 53001,N''最新CHECK约束缺失、禁用或不可信。'',1;
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
 OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
 THROW 53001,N''存在禁用或不可信约束，先由负责成员处理。'',1;
-- 关键外键按表和列语义验证，不依赖跨模块同义外键的名称。
DECLARE @FK TABLE(ct sysname,cc sysname,pt sysname,pc sysname);
INSERT @FK VALUES
(N''ability_assessment'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''responsible_caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''care_plan_item'',N''plan_id'',N''care_plan'',N''plan_id''),
(N''care_plan_item'',N''service_id'',N''service_item'',N''service_id''),
(N''caregiver'',N''org_id'',N''service_org'',N''org_id''),
(N''caregiver_certificate'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''caregiver_certificate'',N''service_id'',N''service_item'',N''service_id''),
(N''caregiver_schedule'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''work_record'',N''dispatch_id'',N''dispatch_record'',N''dispatch_id''),
(N''dispatch_record'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''dispatch_record'',N''schedule_id'',N''caregiver_schedule'',N''schedule_id''),
(N''service_order'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''service_order'',N''service_id'',N''service_item'',N''service_id''),
(N''rectification_review_log'',N''rectify_id'',N''rectification'',N''rectify_id''),
(N''rectification_review_log'',N''reviewer_id'',N''sys_user'',N''user_id'');
INSERT @FK VALUES
(N''ability_assessment'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan_item'',N''plan_id'',N''care_plan'',N''plan_id''),
(N''caregiver_certificate'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''caregiver_schedule'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''dispatch_record'',N''order_id'',N''service_order'',N''order_id''),
(N''emergency_event'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''emergency_event'',N''responder_id'',N''sys_user'',N''user_id''),
(N''monitor_device'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''quality_inspection'',N''caregiver_id'''+
N',N''caregiver'',N''caregiver_id''),
(N''quality_inspection'',N''inspector_id'',N''sys_user'',N''user_id''),
(N''quality_inspection'',N''order_id'',N''service_order'',N''order_id''),
(N''rectification'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''rectification'',N''inspection_id'',N''quality_inspection'',N''inspection_id''),
(N''rectification'',N''org_id'',N''service_org'',N''org_id''),
(N''rectification'',N''reviewer_id'',N''sys_user'',N''user_id''),
(N''rectification_review_log'',N''rectify_id'',N''rectification'',N''rectify_id''),
(N''rectification_review_log'',N''reviewer_id'',N''sys_user'',N''user_id''),
(N''service_order'',N''service_id'',N''service_item'',N''service_id''),
(N''subsidy_application'',N''current_auditor_id'',N''sys_user'',N''user_id''),
(N''subsidy_application'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''subsidy_application'',N''policy_id'',N''subsidy_policy'',N''policy_id''),
(N''subsidy_application_item'',N''application_id'',N''subsidy_application'',N''application_id''),
(N''subsidy_application_item'',N''order_id'',N''service_order'',N''order_id''),
(N''subsidy_application_item'',N''work_id'',N''work_record'',N''work_id''),
(N''subsidy_audit_log'',N''application_id'',N''subsidy_application'',N''application_id''),
(N''subsidy_audit_log'',N''auditor_id'',N''sys_user'',N''user_id''),
(N''subsidy_policy'',N''service_item_id'',N''service_item'',N''service_id''),
(N''sys_user'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''sys_user'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''sys_user'',N''org_id'',N''service_org'',N''org_id''),
(N''vital_sign'',N''device_id'',N''monitor_device'',N''device_id''),
(N''vital_sign'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''work_record'',N''schedule_id'',N''caregiver_schedule'',N''schedule_id'');
IF EXISTS(SELECT 1 FROM @FK v WHERE NOT EXISTS(
 SELECT 1 FROM sys.foreign_keys f JOIN sys.foreign_key_columns k ON k.constraint_object_id=f.object_id
 WHERE f.parent_object_id=OBJECT_ID(N''dbo.''+v.ct) AND f.referenced_object_id=OBJECT_ID(N''dbo.''+v.pt)
 AND COL_NAME(k.parent_object_id,k.parent_column_id)=v.cc AND COL_NAME(k.referenced_object_id,k.referenced_column_id)=v.pc
 AND f.is_disabled=0 AND f.is_not_trusted=0 AND f.delete_referential_action=0
 AND (SELECT COUNT(*) FROM sys.foreign_key_columns q WHERE q.constraint_object_id=f.object_id)=1))
 THROW 53001,N''关键跨模块/内部外键缺失或不可信；先完成结构部署。'',1;
IF NOT EXISTS(SELECT 1 FROM sys.triggers WHERE parent_id=OBJECT_ID(N''dbo.caregiver_schedule'') AND name=N''TR_M3_Schedule_NoOverlap'' AND is_disabled=0)
 THROW 53001,N''请先部署M3的08排班不重叠触发器。'',1;

DECLARE @Keys TABLE(t sysname,n sysname);
INSERT @Keys VALUES
(N''ability_assessment'',N''PK_ability_assessment''),
(N''care_plan'',N''PK_care_plan''),
(N''care_plan_item'',N''PK_care_plan_item''),
(N''care_plan_item'',N''UQ_care_plan_item_plan_service''),
(N''caregiver'',N''PK_M3_caregiver''),
(N''caregiver_certificate'',N''PK_M3_caregiver_certificate''),
(N''caregiver_certificate'',N''UQ_M3_certificate_caregiver_no''),
(N''caregiver_schedule'',N''PK_M3_caregiver_schedule''),
(N''dispatch_record'',N''PK_M2_dispatch_record''),
(N''elder_profile'',N''PK_elder_profile''),
(N''elder_profile'',N''UQ_elder_profile_id_card_'+
N'no''),
(N''emergency_event'',N''PK_emergency_event''),
(N''monitor_device'',N''PK_monitor_device''),
(N''monitor_device'',N''UQ_monitor_device_sn_bind''),
(N''quality_inspection'',N''PK_M5_quality_inspection''),
(N''rectification'',N''PK_M5_rectification''),
(N''rectification_review_log'',N''PK_M5_rect_review_log''),
(N''rectification_review_log'',N''UQ_M5_rlog_rect_seq''),
(N''service_item'',N''PK_M2_service_item''),
(N''service_item'',N''UQ_M2_item_name_type''),
(N''service_order'',N''PK_M2_service_order''),
(N''service_org'',N''PK_service_org''),
(N''service_org'',N''UQ_service_org_name_address''),
(N''subsidy_application'',N''PK_M5_subsidy_application''),
(N''subsidy_application'',N''UQ_M5_app_once''),
(N''subsidy_application_item'',N''PK_M5_subsidy_application_item''),
(N''subsidy_application_item'',N''UQ_M5_item_order''),
(N''subsidy_audit_log'',N''PK_M5_subsidy_audit_log''),
(N''subsidy_policy'',N''PK_M5_subsidy_policy''),
(N''sys_user'',N''PK_sys_user''),
(N''sys_user'',N''UQ_user_username''),
(N''vital_sign'',N''PK_vital_sign''),
(N''work_record'',N''PK_M3_work_record''),
(N''work_record'',N''UQ_M3_work_dispatch'');
IF EXISTS(SELECT 1 FROM @Keys v WHERE NOT EXISTS(SELECT 1 FROM sys.key_constraints k JOIN sys.indexes i
 ON i.object_id=k.parent_object_id AND i.index_id=k.unique_index_id
 WHERE k.parent_object_id=OBJECT_ID(N''dbo.''+v.t) AND k.name=v.n AND i.is_disabled=0))
 THROW 53001,N''正式DDL主键或唯一约束缺失。'',1;
IF ISNULL(COLUMNPROPERTY(OBJECT_ID(N''dbo.quality_inspection''),N''score_level'',''IsComputed''),0)<>1
 THROW 53001,N''M5评分等级计算列不符。'',1;
IF EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name IN(N''M2_fixture_v1'',N''M2_fixture_v3'',N''M2_fixture_m5_contract''))
 THROW 53001,N''禁止在M2模拟夹具库整合。'',1;
DECLARE @NewOrgs TABLE
(
    org_name NVARCHAR(100) NOT NULL,
    contact_person NVARCHAR(50) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL,
    org_address NVARCHAR(200) NOT NULL,
    service_area NVARCHAR(200) NOT NULL,
    org_status NVARCHAR(10) NOT NULL,
    remark NVARCHAR(200) NULL,
    PRIMARY KEY (org_name, org_address)
);

;WITH N AS
(
    SELECT n
    FROM
    (
        VALUES
        (1),(2),(3),(4),(5),
        (6),(7),(8),(9),(10),
        (11),(12),(13),(14),(15)
    ) AS V(n)
)
INSERT INTO @NewOrgs
(
    org_name,
    contact_person,
    contact_phone,
    org_address,
    service_area,
    org_status,
    remark
)
SELECT
    N''M3T2030联调机构''
        + RIGHT(''00'' + CONVERT(VARCHAR(2), n), 2),

    N''合成联系人'',

    ''00000000000'',

    N''阳光社区联调路''
        + RIGHT(''00'' + CONVERT(VARCHAR(2), n), 2)
        + N''号'',

    N''阳光社区'',

    N''正常'',

    N''第二批合成机构；非真实机构''

FROM N;

BEGIN TRY
 IF @AllowWrite=1
 BEGIN
  BEGIN TRANSACTION;
  DECLARE @lr int,@locked bigint;
  EXEC @lr=sys.sp_getapplock @Resource=N''M1.B1B2.Integration'',@LockMode=N''Exclusive'',@LockOwner=N''Transaction'',@LockTimeout=10000;
  IF @lr<0 THROW 53002,N''未获得导入锁。'',1;
  -- 专用静止测试库：表锁保护计数及业务键，直至提交/回滚；不要并发跑其他模块。
  SELECT @locked=COUNT_BIG(*) FROM dbo.service_org WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.elder_profile WITH(TABLOCKX,HOLDLOCK);
  SELECT @'+
N'locked=COUNT_BIG(*) FROM dbo.ability_assessment WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.care_plan WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.care_plan_item WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.service_item WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.caregiver WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.caregiver_schedule WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.caregiver_certificate WITH(TABLOCKX,HOLDLOCK);
 END;
IF EXISTS(SELECT n.org_name,n.org_address FROM @NewOrgs n JOIN dbo.service_org o
 ON o.org_name=n.org_name AND o.org_address=n.org_address GROUP BY n.org_name,n.org_address HAVING COUNT(*)<>1)
 THROW 53111,N''机构业务键存在重复，拒绝写入。'',1;
IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address
 WHERE o.org_status<>n.org_status OR o.service_area<>n.service_area OR o.contact_person<>n.contact_person
 OR o.contact_phone<>n.contact_phone OR ISNULL(o.remark,N'''')<>ISNULL(n.remark,N''''))
 THROW 53111,N''本批已有机构内容冲突，不覆盖。'',1;

 IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address)
  THROW 53110,N''B1批次已有数据，拒绝重复或部分续写；本次新增0。'',1;
 IF (SELECT COUNT(*) FROM dbo.service_org)<>5 THROW 53112,N''B1规定基线为5家机构；不同基线先人工核对。'',1;
 IF @AllowWrite=0 BEGIN SELECT N''B1只读预检通过'' AS result,15 AS planned_insert; RETURN; END;
 INSERT dbo.service_org(org_name,contact_person,contact_phone,org_address,service_area,org_status,remark)
 SELECT org_name,contact_person,contact_phone,org_address,service_area,org_status,remark FROM @NewOrgs;
 IF @@ROWCOUNT<>15 OR (SELECT COUNT(*) FROM dbo.service_org)<>20 THROW 53113,N''B1新增或总数不符。'',1;
IF EXISTS(SELECT n.org_name,n.org_address FROM @NewOrgs n JOIN dbo.service_org o
 ON o.org_name=n.org_name AND o.org_address=n.org_address GROUP BY n.org_name,n.org_address HAVING COUNT(*)<>1)
 THROW 53111,N''机构业务键存在重复，拒绝写入。'',1;
IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address
 WHERE o.org_status<>n.org_status OR o.service_area<>n.service_area OR o.contact_person<>n.contact_person
 OR o.contact_phone<>n.contact_phone OR ISNULL(o.remark,N'''')<>ISNULL(n.remark,N''''))
 THROW 53111,N''本批已有机构内容冲突，不覆盖。'',1;
 IF @RollbackProbe=1 THROW 53990,N''真实导入脚本COMMIT前故障注入。'',1;
 COMMIT TRANSACTION;
 SELECT N''写入完成；请运行03核验'' AS result;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
 THROW;
END CATCH;
';
DECLARE @B2 nvarchar(max)=
CAST(N'' AS nvarchar(max))+N'/* SSMS普通查询模式：先用数据库下拉框选择已新建的独立测试库。
只修改以下参数；不要只选中后半段执行。NULL目标默认拒绝；不自动切库/建库。
仅接受 M1_Integration_Test_ 前缀的专用库；名称中含Data/Prod/正式也拒绝。
名称和确认文本是防误操作边界，不能技术证明该库无正式数据，操作者须核实实例。
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
DECLARE @TargetDatabase sysname = NULL;
DECLARE @AllowWrite bit = 0;
DECLARE @ConfirmIndependentTest nvarchar(100) = N'''';
-- 仅04测试器启用：导入完成核验后、COMMIT前抛错，走真实CATCH路径。
DECLARE @RollbackProbe bit = 0;
IF @TargetDatabase IS NULL OR DB_NAME() <> @TargetDatabase
 OR DB_ID()<=4 OR LEFT(@TargetDatabase,20)<>N''M1_Integration_Test_''
 OR @TargetDatabase LIKE N''%Data%'' OR @TargetDatabase LIKE N''%Prod%''
 OR @TargetDatabase LIKE N''%正式%''
 THROW 53000,N''请明确指定并选择 M1_Integration_Test_ 前缀的独立测试库，禁止正式Data库。'',1;
IF @@TRANCOUNT<>0 THROW 53000,N''禁止外层事务；请使用无未提交事务的专用查询窗口。'',1;
IF @AllowWrite IS NULL THROW 53000,N''AllowWrite不得为空。'',1;
IF @AllowWrite=1 AND ISNULL(@ConfirmIndependentTest,N'''')<>N''我确认这是独立测试库并授权本脚本写入''
 THROW 53000,N''写入必须同时设置确认文本与AllowWrite。'',1;
-- 最新五模块对象/列/约束清单：允许增加表和列，不用全库固定总数判定。
DECLARE @Cols TABLE(t sysname,c sysname,typ sysname,n int,s int,nullable bit,ident bit);
INSERT @Cols VALUES
(N''service_org'',N''org_id'',N''int'',0,0,0,1),
(N''service_org'',N''org_name'',N''nvarchar'',100,0,0,0),
(N''service_org'',N''contact_person'',N''nvarchar'',50,0,0,0),
(N''service_org'',N''contact_phone'',N''varchar'',20,0,0,0),
(N''service_org'',N''org_address'',N''nvarchar'',200,0,0,0),
(N''service_org'',N''service_area'',N''nvarchar'',200,0,0,0),
(N''service_org'',N''org_status'',N''nvarchar'',10,0,0,0),
(N''service_org'',N''remark'',N''nvarchar'',200,0,1,0),
(N''elder_profile'',N''elder_id'',N''int'',0,0,0,1),
(N''elder_profile'',N''elder_name'',N''nvarchar'',50,0,0,0),
(N''elder_profile'',N''id_card_no'',N''char'',18,0,0,0),
(N''elder_profile'',N''birth_date'',N''date'',0,0,0,0),
(N''elder_profile'',N''address'',N''nvarchar'',200,0,0,0),
(N''elder_profile'',N''community_name'',N''nvarchar'',50,0,0,0),
(N''elder_profile'',N''guardian_name'',N''nvarchar'',50,0,1,0),
(N''elder_profile'',N''guardian_phone'',N''varchar'',20,0,1,0),
(N''elder_profile'',N''is_living_alone'',N''bit'',0,0,0,0),
(N''elder_profile'',N''is_disabled'',N''bit'',0,0,0,0),
(N''elder_profile'',N''is_low_income'',N''bit'',0,0,0,0),
(N''elder_profile'',N''archive_status'',N''nvarchar'',10,0,0,0),
(N''ability_assessment'',N''assessment_id'',N''int'',0,0,0,1),
(N''ability_assessment'',N''elder_id'',N''int'',0,0,0,0),
(N''ability_assessment'',N''scale_type'',N''nvarchar'',30,0,0,0),
(N''ability_assessment'',N''score'',N''decimal'',6,2,0,0),
(N''ability_assessment'',N''ability_level'',N''nvarchar'',20,0,0,0),
(N''ability_assessment'',N''assessor_name'',N''nvarchar'',50,0,0,0),
(N''ability_assessment'',N''assessment_date'',N''date'',0,0,0,0),
(N''ability_assessment'',N''valid_until'',N''date'',0,0,0,0),
(N''care_plan'',N''plan_id'',N''int'',0,0,0,1),
(N''care_plan'',N''elder_id'',N''int'',0,0,0,0),
(N''care_plan'',N''service_package_name'',N''nvarchar'',100,0,0,0),
(N''care_plan'',N''service_frequency'',N''nvarchar'',50,0,0,0),
(N''care_p'+
N'lan'',N''start_date'',N''date'',0,0,0,0),
(N''care_plan'',N''end_date'',N''date'',0,0,0,0),
(N''care_plan'',N''responsible_caregiver_id'',N''int'',0,0,1,0),
(N''care_plan'',N''plan_status'',N''nvarchar'',10,0,0,0),
(N''care_plan_item'',N''plan_item_id'',N''int'',0,0,0,1),
(N''care_plan_item'',N''plan_id'',N''int'',0,0,0,0),
(N''care_plan_item'',N''service_id'',N''int'',0,0,0,0),
(N''service_item'',N''service_id'',N''int'',0,0,0,1),
(N''service_item'',N''service_name'',N''nvarchar'',50,0,0,0),
(N''service_item'',N''service_type'',N''nvarchar'',30,0,0,0),
(N''service_item'',N''price'',N''decimal'',10,2,0,0),
(N''service_item'',N''duration'',N''int'',0,0,0,0),
(N''service_item'',N''description'',N''nvarchar'',255,0,1,0),
(N''service_item'',N''status'',N''nvarchar'',10,0,0,0),
(N''service_item'',N''charge_unit'',N''nvarchar'',10,0,0,0),
(N''service_item'',N''is_subsidizable'',N''bit'',0,0,0,0),
(N''service_order'',N''order_id'',N''int'',0,0,0,1),
(N''service_order'',N''elder_id'',N''int'',0,0,0,0),
(N''service_order'',N''service_id'',N''int'',0,0,0,0),
(N''service_order'',N''order_time'',N''datetime2'',0,0,0,0),
(N''service_order'',N''appointment_time'',N''datetime2'',0,0,0,0),
(N''service_order'',N''order_status'',N''nvarchar'',20,0,0,0),
(N''service_order'',N''total_amount'',N''decimal'',10,2,0,0),
(N''service_order'',N''remark'',N''nvarchar'',255,0,1,0),
(N''service_order'',N''duration_minutes'',N''int'',0,0,0,0),
(N''service_order'',N''service_address'',N''nvarchar'',200,0,0,0),
(N''service_order'',N''service_latitude'',N''decimal'',10,7,1,0),
(N''service_order'',N''service_longitude'',N''decimal'',10,7,1,0),
(N''service_order'',N''allowed_radius_m'',N''int'',0,0,1,0),
(N''service_order'',N''order_channel'',N''nvarchar'',20,0,0,0),
(N''service_order'',N''confirm_status'',N''nvarchar'',10,0,0,0),
(N''dispatch_record'',N''dispatch_id'',N''int'',0,0,0,1),
(N''dispatch_record'',N''order_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''caregiver_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''dispatch_time'',N''datetime2'',0,0,0,0),
(N''dispatch_record'',N''accept_time'',N''datetime2'',0,0,1,0),
(N''dispatch_record'',N''dispatch_status'',N''nvarchar'',20,0,0,0),
(N''dispatch_record'',N''remark'',N''nvarchar'',255,0,1,0),
(N''dispatch_record'',N''schedule_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''reassign_reason'',N''nvarchar'',200,0,1,0),
(N''dispatch_record'',N''service_record'',N''nvarchar'',500,0,1,0),
(N''caregiver'',N''caregiver_id'',N''int'',0,0,0,1),
(N''caregiver'',N''caregiver_name'',N''nvarchar'',50,0,0,0),
(N''caregiver'',N''org_id'',N''int'',0,0,0,0),
(N''caregiver'',N''phone'',N''varchar'',20,0,0,0),
(N''caregiver'',N''service_area'',N''nvarchar'',200,0,0,0),
(N''caregiver'',N''employment_status'',N''nvarchar'',10,0,0,0),
(N''caregiver_certificate'',N''certificate_id'',N''int'',0,0,0,1),
(N''caregiver_certificate'',N''caregiver_id'',N''int'',0,0,0,0),
(N''caregiver_certificate'',N''certificate_no'',N''nvarchar'',50,0,0,0),
(N''caregiver_certificate'',N''certificate_type'',N''nvarchar'',50,0,0,0),
(N''caregiver_certificate'',N''service_id'',N''int'',0,0,0,0),
(N''caregiver_certificate'',N''qualification_level'',N''nvarchar'',30,0,0,0),
(N''caregiver_certificate'',N''valid_from'',N''date'',0,0,0,0),
(N''caregiver_certificate'',N''valid_to'',N''date'',0,0,'+
N'0,0),
(N''caregiver_certificate'',N''certificate_status'',N''nvarchar'',10,0,0,0),
(N''caregiver_schedule'',N''schedule_id'',N''int'',0,0,0,1),
(N''caregiver_schedule'',N''caregiver_id'',N''int'',0,0,0,0),
(N''caregiver_schedule'',N''start_time'',N''datetime2'',0,0,0,0),
(N''caregiver_schedule'',N''end_time'',N''datetime2'',0,0,0,0),
(N''caregiver_schedule'',N''max_orders'',N''int'',0,0,0,0),
(N''caregiver_schedule'',N''schedule_status'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''work_id'',N''int'',0,0,0,1),
(N''work_record'',N''schedule_id'',N''int'',0,0,0,0),
(N''work_record'',N''dispatch_id'',N''int'',0,0,0,0),
(N''work_record'',N''check_in_time'',N''datetime2'',0,0,0,0),
(N''work_record'',N''check_out_time'',N''datetime2'',0,0,1,0),
(N''work_record'',N''check_in_location'',N''nvarchar'',200,0,1,0),
(N''work_record'',N''check_out_location'',N''nvarchar'',200,0,1,0),
(N''work_record'',N''fence_result'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''effective_minutes'',N''int'',0,0,1,0),
(N''work_record'',N''review_status'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''review_note'',N''nvarchar'',255,0,1,0),
(N''sys_user'',N''user_id'',N''int'',0,0,0,1),
(N''sys_user'',N''username'',N''nvarchar'',50,0,0,0),
(N''sys_user'',N''password_hash'',N''varchar'',256,0,0,0),
(N''sys_user'',N''password_salt'',N''varchar'',64,0,0,0),
(N''sys_user'',N''real_name'',N''nvarchar'',50,0,0,0),
(N''sys_user'',N''phone'',N''varchar'',20,0,1,0),
(N''sys_user'',N''email'',N''varchar'',100,0,1,0),
(N''sys_user'',N''role_code'',N''nvarchar'',30,0,0,0),
(N''sys_user'',N''org_id'',N''int'',0,0,1,0),
(N''sys_user'',N''elder_id'',N''int'',0,0,1,0),
(N''sys_user'',N''caregiver_id'',N''int'',0,0,1,0),
(N''sys_user'',N''user_status'',N''nvarchar'',10,0,0,0),
(N''sys_user'',N''login_fail_count'',N''int'',0,0,0,0),
(N''sys_user'',N''lock_until'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''last_login_time'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''pwd_update_time'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''created_at'',N''datetime2'',0,0,0,0),
(N''sys_user'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''device_id'',N''int'',0,0,0,1),
(N''monitor_device'',N''elder_id'',N''int'',0,0,0,0),
(N''monitor_device'',N''device_type'',N''nvarchar'',20,0,0,0),
(N''monitor_device'',N''install_position'',N''nvarchar'',100,0,1,0),
(N''monitor_device'',N''bind_time'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''unbind_time'',N''datetime2'',0,0,1,0),
(N''monitor_device'',N''device_status'',N''nvarchar'',10,0,0,0),
(N''monitor_device'',N''device_sn'',N''nvarchar'',50,0,0,0),
(N''monitor_device'',N''created_at'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''vital_sign'',N''vital_id'',N''int'',0,0,0,1),
(N''vital_sign'',N''device_id'',N''int'',0,0,0,0),
(N''vital_sign'',N''elder_id'',N''int'',0,0,0,0),
(N''vital_sign'',N''collect_time'',N''datetime2'',0,0,0,0),
(N''vital_sign'',N''indicator_type'',N''nvarchar'',20,0,0,0),
(N''vital_sign'',N''indicator_value'',N''nvarchar'',30,0,0,0),
(N''vital_sign'',N''is_abnormal'',N''bit'',0,0,0,0),
(N''vital_sign'',N''data_source'',N''nvarchar'',20,0,0,0),
(N''vital_sign'',N''created_at'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''event_id'',N''int'',0,0,0,1),
(N''emergency_event'',N''elder_id'',N''int'',0,0,0,0),
(N''e'+
N'mergency_event'',N''trigger_source'',N''nvarchar'',20,0,0,0),
(N''emergency_event'',N''event_level'',N''nvarchar'',10,0,0,0),
(N''emergency_event'',N''happen_time'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''response_deadline'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''responder_id'',N''int'',0,0,1,0),
(N''emergency_event'',N''arrive_time'',N''datetime2'',0,0,1,0),
(N''emergency_event'',N''event_status'',N''nvarchar'',10,0,0,0),
(N''emergency_event'',N''dispose_result'',N''nvarchar'',255,0,1,0),
(N''emergency_event'',N''close_time'',N''datetime2'',0,0,1,0),
(N''emergency_event'',N''created_at'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''subsidy_policy'',N''policy_id'',N''int'',0,0,0,1),
(N''subsidy_policy'',N''policy_name'',N''nvarchar'',100,0,0,0),
(N''subsidy_policy'',N''district_code'',N''nvarchar'',12,0,0,0),
(N''subsidy_policy'',N''target_category'',N''nvarchar'',10,0,0,0),
(N''subsidy_policy'',N''service_item_id'',N''int'',0,0,0,0),
(N''subsidy_policy'',N''care_level'',N''nvarchar'',10,0,1,0),
(N''subsidy_policy'',N''subsidy_mode'',N''nvarchar'',10,0,0,0),
(N''subsidy_policy'',N''subsidy_standard'',N''decimal'',10,2,0,0),
(N''subsidy_policy'',N''subsidy_ratio'',N''decimal'',5,4,1,0),
(N''subsidy_policy'',N''per_capita_limit'',N''decimal'',10,2,1,0),
(N''subsidy_policy'',N''settle_cycle'',N''char'',6,0,0,0),
(N''subsidy_policy'',N''effective_date'',N''date'',0,0,0,0),
(N''subsidy_policy'',N''expire_date'',N''date'',0,0,1,0),
(N''subsidy_policy'',N''doc_no'',N''nvarchar'',50,0,1,0),
(N''subsidy_policy'',N''policy_status'',N''nvarchar'',8,0,0,0),
(N''subsidy_policy'',N''create_time'',N''datetime2'',0,0,0,0),
(N''subsidy_policy'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_application'',N''application_id'',N''int'',0,0,0,1),
(N''subsidy_application'',N''elder_id'',N''int'',0,0,0,0),
(N''subsidy_application'',N''policy_id'',N''int'',0,0,0,0),
(N''subsidy_application'',N''settle_cycle'',N''char'',7,0,0,0),
(N''subsidy_application'',N''application_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application'',N''self_pay_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application'',N''order_count'',N''int'',0,0,0,0),
(N''subsidy_application'',N''total_hours'',N''decimal'',8,2,0,0),
(N''subsidy_application'',N''apply_type'',N''nvarchar'',8,0,0,0),
(N''subsidy_application'',N''audit_status'',N''nvarchar'',12,0,0,0),
(N''subsidy_application'',N''current_auditor_id'',N''int'',0,0,1,0),
(N''subsidy_application'',N''audit_finish_time'',N''datetime2'',0,0,1,0),
(N''subsidy_application'',N''pay_status'',N''nvarchar'',8,0,0,0),
(N''subsidy_application'',N''pay_time'',N''datetime2'',0,0,1,0),
(N''subsidy_application'',N''pay_voucher_no'',N''nvarchar'',40,0,1,0),
(N''subsidy_application'',N''create_by'',N''nvarchar'',20,0,0,0),
(N''subsidy_application'',N''create_time'',N''datetime2'',0,0,0,0),
(N''subsidy_application'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_application_item'',N''item_id'',N''int'',0,0,0,1),
(N''subsidy_application_item'',N''application_id'',N''int'',0,0,0,0),
(N''subsidy_application_item'',N''order_id'',N''int'',0,0,0,0),
(N''subsidy_application_item'',N''work_id'',N''int'',0,0,1,0),
(N''subsidy_application_item'',N''service_amount'',N''decimal'',10,2,0,0),
(N''subsid'+
N'y_application_item'',N''subsidy_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application_item'',N''self_pay_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application_item'',N''valid_hours'',N''decimal'',6,2,1,0),
(N''subsidy_application_item'',N''verify_result'',N''nvarchar'',8,0,0,0),
(N''subsidy_application_item'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''audit_id'',N''int'',0,0,0,1),
(N''subsidy_audit_log'',N''application_id'',N''int'',0,0,0,0),
(N''subsidy_audit_log'',N''audit_node'',N''nvarchar'',10,0,0,0),
(N''subsidy_audit_log'',N''auditor_id'',N''int'',0,0,0,0),
(N''subsidy_audit_log'',N''auditor_org'',N''nvarchar'',60,0,0,0),
(N''subsidy_audit_log'',N''audit_action'',N''nvarchar'',10,0,0,0),
(N''subsidy_audit_log'',N''audit_opinion'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''before_status'',N''nvarchar'',12,0,1,0),
(N''subsidy_audit_log'',N''after_status'',N''nvarchar'',12,0,0,0),
(N''subsidy_audit_log'',N''audit_time'',N''datetime2'',0,0,0,0),
(N''subsidy_audit_log'',N''attach_url'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''client_ip'',N''varchar'',45,0,1,0),
(N''quality_inspection'',N''inspection_id'',N''int'',0,0,0,1),
(N''quality_inspection'',N''object_type'',N''nvarchar'',6,0,0,0),
(N''quality_inspection'',N''order_id'',N''int'',0,0,1,0),
(N''quality_inspection'',N''caregiver_id'',N''int'',0,0,1,0),
(N''quality_inspection'',N''inspect_method'',N''nvarchar'',10,0,0,0),
(N''quality_inspection'',N''inspect_source'',N''nvarchar'',10,0,1,0),
(N''quality_inspection'',N''inspect_time'',N''datetime2'',0,0,0,0),
(N''quality_inspection'',N''inspector_id'',N''int'',0,0,0,0),
(N''quality_inspection'',N''inspector_org'',N''nvarchar'',60,0,0,0),
(N''quality_inspection'',N''score'',N''decimal'',4,1,1,0),
(N''quality_inspection'',N''authenticity'',N''nvarchar'',8,0,1,0),
(N''quality_inspection'',N''problem_tags'',N''nvarchar'',100,0,1,0),
(N''quality_inspection'',N''inspect_result'',N''nvarchar'',8,0,0,0),
(N''quality_inspection'',N''rectify_flag'',N''char'',1,0,0,0),
(N''quality_inspection'',N''rectify_deadline'',N''date'',0,0,1,0),
(N''quality_inspection'',N''inspect_status'',N''nvarchar'',8,0,0,0),
(N''quality_inspection'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification'',N''rectify_id'',N''int'',0,0,0,1),
(N''rectification'',N''inspection_id'',N''int'',0,0,0,0),
(N''rectification'',N''caregiver_id'',N''int'',0,0,1,0),
(N''rectification'',N''org_id'',N''int'',0,0,0,0),
(N''rectification'',N''rectify_scope'',N''nvarchar'',4,0,0,0),
(N''rectification'',N''problem_desc'',N''nvarchar'',200,0,0,0),
(N''rectification'',N''rectify_requirement'',N''nvarchar'',200,0,0,0),
(N''rectification'',N''rectify_deadline'',N''date'',0,0,0,0),
(N''rectification'',N''rectify_status'',N''nvarchar'',10,0,0,0),
(N''rectification'',N''submit_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''review_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''reviewer_id'',N''int'',0,0,1,0),
(N''rectification'',N''review_result'',N''nvarchar'',8,0,1,0),
(N''rectification'',N''restrict_flag'',N''char'',1,0,0,0),
(N''rectification'',N''release_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification_review_log'',N''review_log_id'',N''int'',0,0,0,1),
(N''rectification_review'+
N'_log'',N''rectify_id'',N''int'',0,0,0,0),
(N''rectification_review_log'',N''review_seq'',N''int'',0,0,0,0),
(N''rectification_review_log'',N''review_result'',N''nvarchar'',6,0,0,0),
(N''rectification_review_log'',N''reviewer_id'',N''int'',0,0,1,0),
(N''rectification_review_log'',N''review_time'',N''datetime2'',0,0,0,0),
(N''rectification_review_log'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification_review_log'',N''logged_at'',N''datetime2'',0,0,0,0);
IF EXISTS(SELECT 1 FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N''dbo.''+v.t,N''U'') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N''nvarchar'',N''varchar'',N''char'') AND c.max_length<>v.n*CASE WHEN v.typ=N''nvarchar'' THEN 2 ELSE 1 END)
 OR (v.typ=N''decimal'' AND (c.precision<>v.n OR c.scale<>v.s)))
BEGIN
 SELECT v.*,c.max_length,c.precision,c.scale FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N''dbo.''+v.t,N''U'') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N''nvarchar'',N''varchar'',N''char'') AND c.max_length<>v.n*CASE WHEN v.typ=N''nvarchar'' THEN 2 ELSE 1 END)
 OR (v.typ=N''decimal'' AND (c.precision<>v.n OR c.scale<>v.s));
 THROW 53001,N''最新DDL列缺失或类型不符；不得用模拟父表替代正式DDL。'',1;
END;
DECLARE @Checks TABLE(t sysname,n sysname);
INSERT @Checks VALUES
(N''ability_assessment'',N''CK_ability_assessment_level''),
(N''ability_assessment'',N''CK_ability_assessment_scale_type''),
(N''ability_assessment'',N''CK_ability_assessment_score''),
(N''ability_assessment'',N''CK_ability_assessment_valid_date''),
(N''care_plan'',N''CK_care_plan_date''),
(N''care_plan'',N''CK_care_plan_status''),
(N''caregiver'',N''CK_M3_caregiver_employment_status_enum''),
(N''caregiver_certificate'',N''CK_M3_caregiver_certificate_certificate_status_enum''),
(N''caregiver_certificate'',N''CK_M3_caregiver_certificate_valid_dates''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_positive_capacity''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_schedule_status_enum''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_time_range''),
(N''dispatch_record'',N''CK_M2_dispatch_accept''),
(N''dispatch_record'',N''CK_M2_dispatch_status''),
(N''elder_profile'',N''CK_elder_profile_archive_status''),
(N''elder_profile'',N''CK_elder_profile_is_disabled''),
(N''elder_profile'',N''CK_elder_profile_is_living_alone''),
(N''elder_profile'',N''CK_elder_profile_is_low_income''),
(N''emergency_event'',N''CK_emergency_event_closed''),
(N''emergency_event'',N''CK_emergency_event_deadline''),
(N''emergency_event'',N''CK_emergency_event_level''),
(N''emergency_event'',N''CK_emergency_event_misreport''),
(N''emergency_event'',N''CK_emergency_event_responder''),
(N''emergency_event'',N''CK_emergency_event_source''),
(N''emergency_event'',N''CK_emergency_event_status''),
(N''emergency_event'',N''CK_emergency_event_time''),
(N''monitor_device'',N''CK_monitor_device_retired''),
(N''monitor_device'',N''CK_monitor_device_status''),
(N''monitor_device'',N''CK_monitor_device_type''),
'+
N'(N''monitor_device'',N''CK_monitor_device_unbind''),
(N''quality_inspection'',N''CK_M5_insp_auth''),
(N''quality_inspection'',N''CK_M5_insp_deadline''),
(N''quality_inspection'',N''CK_M5_insp_method''),
(N''quality_inspection'',N''CK_M5_insp_object''),
(N''quality_inspection'',N''CK_M5_insp_object_exclusive''),
(N''quality_inspection'',N''CK_M5_insp_rectify''),
(N''quality_inspection'',N''CK_M5_insp_result''),
(N''quality_inspection'',N''CK_M5_insp_score''),
(N''quality_inspection'',N''CK_M5_insp_source''),
(N''quality_inspection'',N''CK_M5_insp_status''),
(N''rectification'',N''CK_M5_rect_pass''),
(N''rectification'',N''CK_M5_rect_release''),
(N''rectification'',N''CK_M5_rect_restrict''),
(N''rectification'',N''CK_M5_rect_result''),
(N''rectification'',N''CK_M5_rect_scope''),
(N''rectification'',N''CK_M5_rect_scope_target''),
(N''rectification'',N''CK_M5_rect_status''),
(N''rectification'',N''CK_M5_rect_submit''),
(N''rectification_review_log'',N''CK_M5_rlog_result''),
(N''rectification_review_log'',N''CK_M5_rlog_seq''),
(N''service_item'',N''CK_M2_item_charge_unit''),
(N''service_item'',N''CK_M2_item_duration''),
(N''service_item'',N''CK_M2_item_price''),
(N''service_item'',N''CK_M2_item_status''),
(N''service_item'',N''CK_M2_item_type''),
(N''service_order'',N''CK_M2_order_address''),
(N''service_order'',N''CK_M2_order_amount''),
(N''service_order'',N''CK_M2_order_channel''),
(N''service_order'',N''CK_M2_order_complete_confirm''),
(N''service_order'',N''CK_M2_order_confirm''),
(N''service_order'',N''CK_M2_order_duration''),
(N''service_order'',N''CK_M2_order_fence''),
(N''service_order'',N''CK_M2_order_status''),
(N''service_order'',N''CK_M2_order_time''),
(N''service_org'',N''CK_service_org_org_status''),
(N''subsidy_application'',N''CK_M5_app_amount''),
(N''subsidy_application'',N''CK_M5_app_audit''),
(N''subsidy_application'',N''CK_M5_app_audit_time''),
(N''subsidy_application'',N''CK_M5_app_cycle''),
(N''subsidy_application'',N''CK_M5_app_hours''),
(N''subsidy_application'',N''CK_M5_app_ordercnt''),
(N''subsidy_application'',N''CK_M5_app_pay''),
(N''subsidy_application'',N''CK_M5_app_pay_time''),
(N''subsidy_application'',N''CK_M5_app_selfpay''),
(N''subsidy_application'',N''CK_M5_app_type''),
(N''subsidy_application_item'',N''CK_M5_item_hours''),
(N''subsidy_application_item'',N''CK_M5_item_reconcile''),
(N''subsidy_application_item'',N''CK_M5_item_selfpay''),
(N''subsidy_application_item'',N''CK_M5_item_service''),
(N''subsidy_application_item'',N''CK_M5_item_subsidy''),
(N''subsidy_application_item'',N''CK_M5_item_verify''),
(N''subsidy_audit_log'',N''CK_M5_audit_action''),
(N''subsidy_audit_log'',N''CK_M5_audit_node''),
(N''subsidy_audit_log'',N''CK_M5_audit_opinion''),
(N''subsidy_audit_log'',N''CK_M5_audit_status''),
(N''subsidy_policy'',N''CK_M5_policy_care_level''),
(N''subsidy_policy'',N''CK_M5_policy_cycle''),
(N''subsidy_policy'',N''CK_M5_policy_date''),
(N''subsidy_policy'',N''CK_M5_policy_limit''),
(N''subsidy_policy'',N''CK_M5_policy_mode''),
(N''subsidy_policy'',N''CK_M5_policy_no_ratio''),
(N''subsidy_policy'',N''CK_M5_policy_ratio''),
(N''subsidy_policy'',N''CK_M5_policy_ratio_required''),
(N''subsidy_policy'',N''CK_M5_policy_standard''),
(N''subsidy_policy'',N''CK_M5_policy_statu'+
N's''),
(N''subsidy_policy'',N''CK_M5_policy_target''),
(N''sys_user'',N''CK_user_fail_count''),
(N''sys_user'',N''CK_user_lock''),
(N''sys_user'',N''CK_user_role''),
(N''sys_user'',N''CK_user_role_identity''),
(N''sys_user'',N''CK_user_status''),
(N''vital_sign'',N''CK_vital_sign_fall''),
(N''vital_sign'',N''CK_vital_sign_source''),
(N''vital_sign'',N''CK_vital_sign_type''),
(N''vital_sign'',N''CK_vital_sign_value''),
(N''work_record'',N''CK_M3_work_record_abnormal_note''),
(N''work_record'',N''CK_M3_work_record_checkout''),
(N''work_record'',N''CK_M3_work_record_checkout_location''),
(N''work_record'',N''CK_M3_work_record_fence_result_enum''),
(N''work_record'',N''CK_M3_work_record_minutes''),
(N''work_record'',N''CK_M3_work_record_review_ready''),
(N''work_record'',N''CK_M3_work_record_review_status_enum'');
IF EXISTS(SELECT 1 FROM @Checks v WHERE NOT EXISTS(SELECT 1 FROM sys.check_constraints c
 WHERE c.parent_object_id=OBJECT_ID(N''dbo.''+v.t) AND c.name=v.n AND c.is_disabled=0 AND c.is_not_trusted=0))
 THROW 53001,N''最新CHECK约束缺失、禁用或不可信。'',1;
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
 OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
 THROW 53001,N''存在禁用或不可信约束，先由负责成员处理。'',1;
-- 关键外键按表和列语义验证，不依赖跨模块同义外键的名称。
DECLARE @FK TABLE(ct sysname,cc sysname,pt sysname,pc sysname);
INSERT @FK VALUES
(N''ability_assessment'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''responsible_caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''care_plan_item'',N''plan_id'',N''care_plan'',N''plan_id''),
(N''care_plan_item'',N''service_id'',N''service_item'',N''service_id''),
(N''caregiver'',N''org_id'',N''service_org'',N''org_id''),
(N''caregiver_certificate'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''caregiver_certificate'',N''service_id'',N''service_item'',N''service_id''),
(N''caregiver_schedule'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''work_record'',N''dispatch_id'',N''dispatch_record'',N''dispatch_id''),
(N''dispatch_record'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''dispatch_record'',N''schedule_id'',N''caregiver_schedule'',N''schedule_id''),
(N''service_order'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''service_order'',N''service_id'',N''service_item'',N''service_id''),
(N''rectification_review_log'',N''rectify_id'',N''rectification'',N''rectify_id''),
(N''rectification_review_log'',N''reviewer_id'',N''sys_user'',N''user_id'');
INSERT @FK VALUES
(N''ability_assessment'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan_item'',N''plan_id'',N''care_plan'',N''plan_id''),
(N''caregiver_certificate'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''caregiver_schedule'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''dispatch_record'',N''order_id'',N''service_order'',N''order_id''),
(N''emergency_event'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''emergency_event'',N''responder_id'',N''sys_user'',N''user_id''),
(N''monitor_device'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''quality_inspection'',N''caregiver_id'''+
N',N''caregiver'',N''caregiver_id''),
(N''quality_inspection'',N''inspector_id'',N''sys_user'',N''user_id''),
(N''quality_inspection'',N''order_id'',N''service_order'',N''order_id''),
(N''rectification'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''rectification'',N''inspection_id'',N''quality_inspection'',N''inspection_id''),
(N''rectification'',N''org_id'',N''service_org'',N''org_id''),
(N''rectification'',N''reviewer_id'',N''sys_user'',N''user_id''),
(N''rectification_review_log'',N''rectify_id'',N''rectification'',N''rectify_id''),
(N''rectification_review_log'',N''reviewer_id'',N''sys_user'',N''user_id''),
(N''service_order'',N''service_id'',N''service_item'',N''service_id''),
(N''subsidy_application'',N''current_auditor_id'',N''sys_user'',N''user_id''),
(N''subsidy_application'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''subsidy_application'',N''policy_id'',N''subsidy_policy'',N''policy_id''),
(N''subsidy_application_item'',N''application_id'',N''subsidy_application'',N''application_id''),
(N''subsidy_application_item'',N''order_id'',N''service_order'',N''order_id''),
(N''subsidy_application_item'',N''work_id'',N''work_record'',N''work_id''),
(N''subsidy_audit_log'',N''application_id'',N''subsidy_application'',N''application_id''),
(N''subsidy_audit_log'',N''auditor_id'',N''sys_user'',N''user_id''),
(N''subsidy_policy'',N''service_item_id'',N''service_item'',N''service_id''),
(N''sys_user'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''sys_user'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''sys_user'',N''org_id'',N''service_org'',N''org_id''),
(N''vital_sign'',N''device_id'',N''monitor_device'',N''device_id''),
(N''vital_sign'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''work_record'',N''schedule_id'',N''caregiver_schedule'',N''schedule_id'');
IF EXISTS(SELECT 1 FROM @FK v WHERE NOT EXISTS(
 SELECT 1 FROM sys.foreign_keys f JOIN sys.foreign_key_columns k ON k.constraint_object_id=f.object_id
 WHERE f.parent_object_id=OBJECT_ID(N''dbo.''+v.ct) AND f.referenced_object_id=OBJECT_ID(N''dbo.''+v.pt)
 AND COL_NAME(k.parent_object_id,k.parent_column_id)=v.cc AND COL_NAME(k.referenced_object_id,k.referenced_column_id)=v.pc
 AND f.is_disabled=0 AND f.is_not_trusted=0 AND f.delete_referential_action=0
 AND (SELECT COUNT(*) FROM sys.foreign_key_columns q WHERE q.constraint_object_id=f.object_id)=1))
 THROW 53001,N''关键跨模块/内部外键缺失或不可信；先完成结构部署。'',1;
IF NOT EXISTS(SELECT 1 FROM sys.triggers WHERE parent_id=OBJECT_ID(N''dbo.caregiver_schedule'') AND name=N''TR_M3_Schedule_NoOverlap'' AND is_disabled=0)
 THROW 53001,N''请先部署M3的08排班不重叠触发器。'',1;

DECLARE @Keys TABLE(t sysname,n sysname);
INSERT @Keys VALUES
(N''ability_assessment'',N''PK_ability_assessment''),
(N''care_plan'',N''PK_care_plan''),
(N''care_plan_item'',N''PK_care_plan_item''),
(N''care_plan_item'',N''UQ_care_plan_item_plan_service''),
(N''caregiver'',N''PK_M3_caregiver''),
(N''caregiver_certificate'',N''PK_M3_caregiver_certificate''),
(N''caregiver_certificate'',N''UQ_M3_certificate_caregiver_no''),
(N''caregiver_schedule'',N''PK_M3_caregiver_schedule''),
(N''dispatch_record'',N''PK_M2_dispatch_record''),
(N''elder_profile'',N''PK_elder_profile''),
(N''elder_profile'',N''UQ_elder_profile_id_card_'+
N'no''),
(N''emergency_event'',N''PK_emergency_event''),
(N''monitor_device'',N''PK_monitor_device''),
(N''monitor_device'',N''UQ_monitor_device_sn_bind''),
(N''quality_inspection'',N''PK_M5_quality_inspection''),
(N''rectification'',N''PK_M5_rectification''),
(N''rectification_review_log'',N''PK_M5_rect_review_log''),
(N''rectification_review_log'',N''UQ_M5_rlog_rect_seq''),
(N''service_item'',N''PK_M2_service_item''),
(N''service_item'',N''UQ_M2_item_name_type''),
(N''service_order'',N''PK_M2_service_order''),
(N''service_org'',N''PK_service_org''),
(N''service_org'',N''UQ_service_org_name_address''),
(N''subsidy_application'',N''PK_M5_subsidy_application''),
(N''subsidy_application'',N''UQ_M5_app_once''),
(N''subsidy_application_item'',N''PK_M5_subsidy_application_item''),
(N''subsidy_application_item'',N''UQ_M5_item_order''),
(N''subsidy_audit_log'',N''PK_M5_subsidy_audit_log''),
(N''subsidy_policy'',N''PK_M5_subsidy_policy''),
(N''sys_user'',N''PK_sys_user''),
(N''sys_user'',N''UQ_user_username''),
(N''vital_sign'',N''PK_vital_sign''),
(N''work_record'',N''PK_M3_work_record''),
(N''work_record'',N''UQ_M3_work_dispatch'');
IF EXISTS(SELECT 1 FROM @Keys v WHERE NOT EXISTS(SELECT 1 FROM sys.key_constraints k JOIN sys.indexes i
 ON i.object_id=k.parent_object_id AND i.index_id=k.unique_index_id
 WHERE k.parent_object_id=OBJECT_ID(N''dbo.''+v.t) AND k.name=v.n AND i.is_disabled=0))
 THROW 53001,N''正式DDL主键或唯一约束缺失。'',1;
IF ISNULL(COLUMNPROPERTY(OBJECT_ID(N''dbo.quality_inspection''),N''score_level'',''IsComputed''),0)<>1
 THROW 53001,N''M5评分等级计算列不符。'',1;
IF EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name IN(N''M2_fixture_v1'',N''M2_fixture_v3'',N''M2_fixture_m5_contract''))
 THROW 53001,N''禁止在M2模拟夹具库整合。'',1;
DECLARE @NewOrgs TABLE
(
    org_name NVARCHAR(100) NOT NULL,
    contact_person NVARCHAR(50) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL,
    org_address NVARCHAR(200) NOT NULL,
    service_area NVARCHAR(200) NOT NULL,
    org_status NVARCHAR(10) NOT NULL,
    remark NVARCHAR(200) NULL,
    PRIMARY KEY (org_name, org_address)
);

;WITH N AS
(
    SELECT n
    FROM
    (
        VALUES
        (1),(2),(3),(4),(5),
        (6),(7),(8),(9),(10),
        (11),(12),(13),(14),(15)
    ) AS V(n)
)
INSERT INTO @NewOrgs
(
    org_name,
    contact_person,
    contact_phone,
    org_address,
    service_area,
    org_status,
    remark
)
SELECT
    N''M3T2030联调机构''
        + RIGHT(''00'' + CONVERT(VARCHAR(2), n), 2),

    N''合成联系人'',

    ''00000000000'',

    N''阳光社区联调路''
        + RIGHT(''00'' + CONVERT(VARCHAR(2), n), 2)
        + N''号'',

    N''阳光社区'',

    N''正常'',

    N''第二批合成机构；非真实机构''

FROM N;

DECLARE @Cohort TABLE
(
    seq INT PRIMARY KEY,
    elder_name NVARCHAR(50),
    id_card_no CHAR(18) UNIQUE,
    birth_date DATE,
    is_new BIT
);

INSERT INTO @Cohort VALUES
(1,NULL,''11010119420617016X'',NULL,0),
(2,NULL,''11010119430602001X'',NULL,0),
(3,NULL,''11010119500612011X'',NULL,0),
(4,NULL,''11010119580607006X'',NULL,0),
(5,N''M3T2030阳光老人01'',''110101194101027014'',''1941-01-02'',1),
(6,N''M3T2030阳光老人02'',''110101194201037025'',''1942-01-03'',1),
(7,N''M3T2030阳光老人03'','+
N'''110101194301047036'',''1943-01-04'',1),
(8,N''M3T2030阳光老人04'',''110101194401057047'',''1944-01-05'',1),
(9,N''M3T2030阳光老人05'',''110101194501067058'',''1945-01-06'',1),
(10,N''M3T2030阳光老人06'',''110101194601077069'',''1946-01-07'',1),
(11,N''M3T2030阳光老人07'',''11010119470108707X'',''1947-01-08'',1),
(12,N''M3T2030阳光老人08'',''110101194801097080'',''1948-01-09'',1),
(13,N''M3T2030阳光老人09'',''110101194901107098'',''1949-01-10'',1),
(14,N''M3T2030阳光老人10'',''110101195001117105'',''1950-01-11'',1),
(15,N''M3T2030阳光老人11'',''110101195101127116'',''1951-01-12'',1),
(16,N''M3T2030阳光老人12'',''110101195201137127'',''1952-01-13'',1),
(17,N''M3T2030阳光老人13'',''110101195301147138'',''1953-01-14'',1),
(18,N''M3T2030阳光老人14'',''110101195401157149'',''1954-01-15'',1),
(19,N''M3T2030阳光老人15'',''11010119550116715X'',''1955-01-16'',1),
(20,N''M3T2030阳光老人16'',''110101195601177160'',''1956-01-17'',1);

BEGIN TRY
 IF @AllowWrite=1
 BEGIN
  BEGIN TRANSACTION;
  DECLARE @lr int,@locked bigint;
  EXEC @lr=sys.sp_getapplock @Resource=N''M1.B1B2.Integration'',@LockMode=N''Exclusive'',@LockOwner=N''Transaction'',@LockTimeout=10000;
  IF @lr<0 THROW 53002,N''未获得导入锁。'',1;
  -- 专用静止测试库：表锁保护计数及业务键，直至提交/回滚；不要并发跑其他模块。
  SELECT @locked=COUNT_BIG(*) FROM dbo.service_org WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.elder_profile WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.ability_assessment WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.care_plan WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.care_plan_item WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.service_item WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.caregiver WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.caregiver_schedule WITH(TABLOCKX,HOLDLOCK);
  SELECT @locked=COUNT_BIG(*) FROM dbo.caregiver_certificate WITH(TABLOCKX,HOLDLOCK);
 END;
IF EXISTS(SELECT n.org_name,n.org_address FROM @NewOrgs n JOIN dbo.service_org o
 ON o.org_name=n.org_name AND o.org_address=n.org_address GROUP BY n.org_name,n.org_address HAVING COUNT(*)<>1)
 THROW 53111,N''机构业务键存在重复，拒绝写入。'',1;
IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address
 WHERE o.org_status<>n.org_status OR o.service_area<>n.service_area OR o.contact_person<>n.contact_person
 OR o.contact_phone<>n.contact_phone OR ISNULL(o.remark,N'''')<>ISNULL(n.remark,N''''))
 THROW 53111,N''本批已有机构内容冲突，不覆盖。'',1;
-- 原始20位老人按身份证业务键核对；包含18正常、1注销、1迁出。
DECLARE @Base TABLE(id char(18) PRIMARY KEY,st nvarchar(10));
INSERT @Base SELECT CONCAT(''110101'',1940+(n*3)%23,''06'',RIGHT(CONCAT(''0'',(n%27)+1),2),RIGHT(CONCAT(''00'',n),3),''X''),
 CASE WHEN n=20 THEN N''迁出'' WHEN n=19 THEN N''注销'' ELSE N''正常'' END
 FROM (VALUES(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),(12),(13),(14),(15),(16),(17),(18),(19),(20))v(n);
IF EXISTS(SELECT 1 FROM @Base b WHERE NOT EXISTS(SELECT 1 FROM dbo.elder_profile e WHERE e.id_card_no=b.id AND e.archive_status=b.st))
 THROW 53201,N''原20位老人业务键/状态与正式M1种子不一致，不能通过修改其他模块数据凑数。'',1;

 IF EXISTS(SELECT 1 FROM @Cohor'+
N't h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no WHERE h.is_new=1)
 OR EXISTS(SELECT 1 FROM dbo.care_plan WHERE service_package_name LIKE N''M3T2030照护方案-%'')
 OR EXISTS(SELECT 1 FROM dbo.ability_assessment WHERE assessment_date=''20291215'' AND assessor_name=N''合成评估员'')
 THROW 53210,N''B2批次已有数据，拒绝重复或部分续写；本次新增0。'',1;
 IF (SELECT COUNT(*) FROM dbo.elder_profile)<>20 OR (SELECT COUNT(*) FROM dbo.elder_profile WHERE archive_status=N''正常'')<>18
 THROW 53201,N''B2需要20老人/18正常的原始基线。'',1;
 IF (SELECT COUNT(*) FROM dbo.service_org o JOIN @NewOrgs n ON o.org_name=n.org_name AND o.org_address=n.org_address)<>15
 THROW 53201,N''请先完成B1。'',1;
 IF EXISTS(SELECT 1 FROM @Cohort h JOIN dbo.elder_profile e ON e.elder_name=h.elder_name WHERE h.is_new=1)
 THROW 53201,N''新增老人姓名已被其他档案使用。'',1;
 IF CONVERT(date,SYSDATETIME())>=''20300101'' THROW 53204,N''本批待生效计划仅适用于2030-01-01之前的测试时钟。'',1;
-- M2正式项目唯一业务键，属性同时符合当前种子。
DECLARE @ServiceID int,@OrgID int;
IF (SELECT COUNT(*) FROM dbo.service_item WHERE service_name=N''M2测试-上门做饭'' AND service_type=N''助餐'')<>1
 THROW 53202,N''M2服务名称+类型必须唯一命中。'',1;
SELECT @ServiceID=service_id FROM dbo.service_item WHERE service_name=N''M2测试-上门做饭'' AND service_type=N''助餐''
 AND duration=60 AND charge_unit=N''次'' AND status=N''上架'' AND is_subsidizable=1 AND description=N''M2:v1:item:03'';
IF @ServiceID IS NULL THROW 53202,N''M2项目属性与当前种子不一致。'',1;
IF (SELECT COUNT(*) FROM dbo.service_org WHERE org_name=N''阳光社区养老服务中心'' AND org_address=N''阳光社区服务街道1号'')<>1
 THROW 53202,N''基准机构名称+地址必须唯一命中。'',1;
SELECT @OrgID=org_id FROM dbo.service_org WHERE org_name=N''阳光社区养老服务中心'' AND org_address=N''阳光社区服务街道1号''
 AND org_status=N''正常'' AND service_area=N''阳光社区'';
IF @OrgID IS NULL THROW 53202,N''基准机构状态或服务区域不符。'',1;
DECLARE @Map TABLE(seq int PRIMARY KEY,caregiver_id int UNIQUE,schedule_id int UNIQUE);
-- 姓名+机构是本测试批约定的业务键；不能MIN任取多个匹配。
IF EXISTS(SELECT h.seq FROM @Cohort h JOIN dbo.caregiver c
 ON c.caregiver_name=N''M3T2030护工''+RIGHT(''00''+CONVERT(varchar(2),h.seq),2) AND c.org_id=@OrgID
 GROUP BY h.seq HAVING COUNT(*)<>1) THROW 53203,N''M3护工业务键重复。'',1;
INSERT @Map
SELECT h.seq,c.caregiver_id,s.schedule_id FROM @Cohort h JOIN dbo.caregiver c
 ON c.caregiver_name=N''M3T2030护工''+RIGHT(''00''+CONVERT(varchar(2),h.seq),2) AND c.org_id=@OrgID
 AND c.employment_status=N''在岗'' AND c.service_area=N''阳光社区''
 JOIN dbo.caregiver_schedule s ON s.caregiver_id=c.caregiver_id AND s.schedule_status=N''开放'' AND s.max_orders>0
 AND s.start_time=DATEADD(hour,8,CONVERT(datetime2(0),DATEADD(day,h.seq-1,CONVERT(date,''20300105''))))
 AND s.end_time=DATEADD(hour,12,CONVERT(datetime2(0),DATEADD(day,h.seq-1,CONVERT(date,''20300105''))))
 WHERE EXISTS(SELECT 1 FROM dbo.caregiver_certificate x WHERE x.caregiver_id=c.caregiver_id
 AND x.service_id=@ServiceID AND x.certificate_status=N''有效'' AND x.valid_from<=''20300101'' AND x.valid_to>=''20300131'');
IF (SELECT COUNT(*) FROM @Map)<>20 THROW 53203,N''需要20组唯一护工/开放班次/覆盖计划全期的有效资质，请先完成M3 BASE。'',1;
IF EXISTS(SELECT 1 FROM @Cohort h WHERE h.is_new=0 AND NOT EXISTS(SELECT 1 FROM dbo.elder_profile e
 WHERE e.id_card_no=h.id_'+
N'card_no AND e.archive_status=N''正常'' AND e.community_name=N''阳光社区''))
 THROW 53203,N''原有4位老人不属于正常阳光社区老人。'',1;

 -- 对本批20位老人检查与现有待生效/生效计划的闭区间重叠。
 IF EXISTS(SELECT 1 FROM dbo.care_plan p JOIN dbo.elder_profile e ON e.elder_id=p.elder_id
 JOIN @Cohort h ON h.id_card_no=e.id_card_no
 WHERE p.plan_status IN(N''待生效'',N''生效'') AND p.start_date<=''20300131'' AND p.end_date>=''20300101'')
 THROW 53205,N''本批老人已有重叠有效计划。'',1;
 DECLARE @BeforeA bigint=(SELECT COUNT_BIG(*) FROM dbo.ability_assessment),
 @BeforeP bigint=(SELECT COUNT_BIG(*) FROM dbo.care_plan),@BeforeI bigint=(SELECT COUNT_BIG(*) FROM dbo.care_plan_item);
 SELECT @BeforeA AS 原评估,@BeforeP AS 原计划,@BeforeI AS 原明细,20 AS 各表计划增量;
 IF @AllowWrite=0 BEGIN SELECT N''B2只读预检通过'' AS result,16 AS 计划新增老人; RETURN; END;
    -- 1. 新增16位老人
    INSERT INTO dbo.elder_profile
    (
        elder_name,
        id_card_no,
        birth_date,
        address,
        community_name,
        guardian_name,
        guardian_phone,
        is_living_alone,
        is_disabled,
        is_low_income,
        archive_status
    )
    SELECT
        elder_name,
        id_card_no,
        birth_date,
        N''阳光社区-合成联调住宅''+CONVERT(NVARCHAR(3),seq),
        N''阳光社区'',
        N''合成监护人'',
        ''00000000000'',
        0,0,0,
        N''正常''
    FROM @Cohort
    WHERE is_new=1;

    IF @@ROWCOUNT<>16
        THROW 53008,N''新增老人数量不是16，回滚。'',1;


 INSERT dbo.ability_assessment(elder_id,scale_type,score,ability_level,assessor_name,assessment_date,valid_until)
 SELECT e.elder_id,N''ADL'',90,N''能力完好'',N''合成评估员'',''20291215'',''20301214''
 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no;
 IF @@ROWCOUNT<>20 THROW 53206,N''评估新增不为20。'',1;
 INSERT dbo.care_plan(elder_id,service_package_name,service_frequency,start_date,end_date,responsible_caregiver_id,plan_status)
 SELECT e.elder_id,N''M3T2030照护方案-''+RIGHT(''00''+CONVERT(varchar(2),h.seq),2),N''每月1次'',''20300101'',''20300131'',m.caregiver_id,N''待生效''
 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no JOIN @Map m ON m.seq=h.seq;
 IF @@ROWCOUNT<>20 THROW 53206,N''计划新增不为20。'',1;
 INSERT dbo.care_plan_item(plan_id,service_id)
 SELECT p.plan_id,@ServiceID FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no
 JOIN dbo.care_plan p ON p.elder_id=e.elder_id AND p.service_package_name=N''M3T2030照护方案-''+RIGHT(''00''+CONVERT(varchar(2),h.seq),2)
 AND p.start_date=''20300101'';
 IF @@ROWCOUNT<>20 THROW 53206,N''明细新增不为20。'',1;
 IF (SELECT COUNT_BIG(*) FROM dbo.ability_assessment)<>@BeforeA+20
 OR (SELECT COUNT_BIG(*) FROM dbo.care_plan)<>@BeforeP+20 OR (SELECT COUNT_BIG(*) FROM dbo.care_plan_item)<>@BeforeI+20
 OR (SELECT COUNT(*) FROM dbo.elder_profile)<>36 OR (SELECT COUNT(*) FROM dbo.elder_profile WHERE archive_status=N''正常'')<>34
 OR EXISTS(SELECT 1 FROM @Base b WHERE NOT EXISTS(SELECT 1 FROM dbo.elder_profile e WHERE e.id_card_no=b.id AND e.archive_status=b.st))
 THROW 53207,N''增量/老人总数/原状态核验失败。'',1;
DECLARE @Result TABLE(项目 nvarchar(100),实际 bigint,预期 bigint);
INSERT @Result
SELECT N''机构总数'',COUNT_BIG(*'+
N'),20 FROM dbo.service_org UNION ALL
SELECT N''本批机构'',COUNT_BIG(*),15 FROM dbo.service_org o JOIN @NewOrgs n ON o.org_name=n.org_name AND o.org_address=n.org_address UNION ALL
SELECT N''老人总数'',COUNT_BIG(*),36 FROM dbo.elder_profile UNION ALL
SELECT N''正常老人'',COUNT_BIG(*),34 FROM dbo.elder_profile WHERE archive_status=N''正常'' UNION ALL
SELECT N''本批正常老人'',COUNT_BIG(*),20 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no AND e.archive_status=N''正常'' AND e.community_name=N''阳光社区'' UNION ALL
SELECT N''本批完整评估'',COUNT_BIG(*),20 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no JOIN dbo.ability_assessment a ON a.elder_id=e.elder_id
 WHERE a.scale_type=N''ADL'' AND a.score=90 AND a.ability_level=N''能力完好'' AND a.assessor_name=N''合成评估员'' AND a.assessment_date=''20291215'' AND a.valid_until=''20301214'' UNION ALL
SELECT N''本批完整计划'',COUNT_BIG(*),20 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no JOIN @Map m ON m.seq=h.seq
 JOIN dbo.care_plan p ON p.elder_id=e.elder_id AND p.service_package_name=N''M3T2030照护方案-''+RIGHT(''00''+CONVERT(varchar(2),h.seq),2)
 WHERE p.start_date=''20300101'' AND p.end_date=''20300131'' AND p.plan_status=N''待生效'' AND p.service_frequency=N''每月1次'' AND p.responsible_caregiver_id=m.caregiver_id UNION ALL
SELECT N''本批明细'',COUNT_BIG(*),20 FROM dbo.care_plan_item i JOIN dbo.care_plan p ON p.plan_id=i.plan_id
 WHERE p.service_package_name LIKE N''M3T2030照护方案-%'' AND i.service_id=@ServiceID;
SELECT *,CASE WHEN 实际=预期 THEN N''PASS'' ELSE N''FAIL'' END AS result FROM @Result;
IF EXISTS(SELECT 1 FROM @Result WHERE 实际<>预期) THROW 53300,N''导入后数量或关联核验失败。'',1;
IF EXISTS(SELECT 1 FROM dbo.care_plan p JOIN dbo.care_plan q ON p.elder_id=q.elder_id AND p.plan_id<q.plan_id
 JOIN dbo.elder_profile e ON e.elder_id=p.elder_id JOIN @Cohort h ON h.id_card_no=e.id_card_no
 WHERE p.plan_status IN(N''待生效'',N''生效'') AND q.plan_status IN(N''待生效'',N''生效'') AND p.start_date<=q.end_date AND q.start_date<=p.end_date)
 THROW 53301,N''本批老人存在重叠计划。'',1;

 IF @RollbackProbe=1 THROW 53990,N''真实导入脚本COMMIT前故障注入。'',1;
 COMMIT TRANSACTION;
 SELECT N''写入完成；请运行03核验'' AS result;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
 THROW;
END CATCH;
';
DECLARE @Post nvarchar(max)=
CAST(N'' AS nvarchar(max))+N'/* SSMS普通查询模式：先用数据库下拉框选择已新建的独立测试库。
只修改以下参数；不要只选中后半段执行。NULL目标默认拒绝；不自动切库/建库。
仅接受 M1_Integration_Test_ 前缀的专用库；名称中含Data/Prod/正式也拒绝。
名称和确认文本是防误操作边界，不能技术证明该库无正式数据，操作者须核实实例。
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
DECLARE @TargetDatabase sysname = NULL;
DECLARE @AllowWrite bit = 0;
DECLARE @ConfirmIndependentTest nvarchar(100) = N'''';
-- 仅04测试器启用：导入完成核验后、COMMIT前抛错，走真实CATCH路径。
DECLARE @RollbackProbe bit = 0;
IF @TargetDatabase IS NULL OR DB_NAME() <> @TargetDatabase
 OR DB_ID()<=4 OR LEFT(@TargetDatabase,20)<>N''M1_Integration_Test_''
 OR @TargetDatabase LIKE N''%Data%'' OR @TargetDatabase LIKE N''%Prod%''
 OR @TargetDatabase LIKE N''%正式%''
 THROW 53000,N''请明确指定并选择 M1_Integration_Test_ 前缀的独立测试库，禁止正式Data库。'',1;
IF @@TRANCOUNT<>0 THROW 53000,N''禁止外层事务；请使用无未提交事务的专用查询窗口。'',1;
IF @AllowWrite IS NULL THROW 53000,N''AllowWrite不得为空。'',1;
IF @AllowWrite=1 AND ISNULL(@ConfirmIndependentTest,N'''')<>N''我确认这是独立测试库并授权本脚本写入''
 THROW 53000,N''写入必须同时设置确认文本与AllowWrite。'',1;
-- 最新五模块对象/列/约束清单：允许增加表和列，不用全库固定总数判定。
DECLARE @Cols TABLE(t sysname,c sysname,typ sysname,n int,s int,nullable bit,ident bit);
INSERT @Cols VALUES
(N''service_org'',N''org_id'',N''int'',0,0,0,1),
(N''service_org'',N''org_name'',N''nvarchar'',100,0,0,0),
(N''service_org'',N''contact_person'',N''nvarchar'',50,0,0,0),
(N''service_org'',N''contact_phone'',N''varchar'',20,0,0,0),
(N''service_org'',N''org_address'',N''nvarchar'',200,0,0,0),
(N''service_org'',N''service_area'',N''nvarchar'',200,0,0,0),
(N''service_org'',N''org_status'',N''nvarchar'',10,0,0,0),
(N''service_org'',N''remark'',N''nvarchar'',200,0,1,0),
(N''elder_profile'',N''elder_id'',N''int'',0,0,0,1),
(N''elder_profile'',N''elder_name'',N''nvarchar'',50,0,0,0),
(N''elder_profile'',N''id_card_no'',N''char'',18,0,0,0),
(N''elder_profile'',N''birth_date'',N''date'',0,0,0,0),
(N''elder_profile'',N''address'',N''nvarchar'',200,0,0,0),
(N''elder_profile'',N''community_name'',N''nvarchar'',50,0,0,0),
(N''elder_profile'',N''guardian_name'',N''nvarchar'',50,0,1,0),
(N''elder_profile'',N''guardian_phone'',N''varchar'',20,0,1,0),
(N''elder_profile'',N''is_living_alone'',N''bit'',0,0,0,0),
(N''elder_profile'',N''is_disabled'',N''bit'',0,0,0,0),
(N''elder_profile'',N''is_low_income'',N''bit'',0,0,0,0),
(N''elder_profile'',N''archive_status'',N''nvarchar'',10,0,0,0),
(N''ability_assessment'',N''assessment_id'',N''int'',0,0,0,1),
(N''ability_assessment'',N''elder_id'',N''int'',0,0,0,0),
(N''ability_assessment'',N''scale_type'',N''nvarchar'',30,0,0,0),
(N''ability_assessment'',N''score'',N''decimal'',6,2,0,0),
(N''ability_assessment'',N''ability_level'',N''nvarchar'',20,0,0,0),
(N''ability_assessment'',N''assessor_name'',N''nvarchar'',50,0,0,0),
(N''ability_assessment'',N''assessment_date'',N''date'',0,0,0,0),
(N''ability_assessment'',N''valid_until'',N''date'',0,0,0,0),
(N''care_plan'',N''plan_id'',N''int'',0,0,0,1),
(N''care_plan'',N''elder_id'',N''int'',0,0,0,0),
(N''care_plan'',N''service_package_name'',N''nvarchar'',100,0,0,0),
(N''care_plan'',N''service_frequency'',N''nvarchar'',50,0,0,0),
(N''care_p'+
N'lan'',N''start_date'',N''date'',0,0,0,0),
(N''care_plan'',N''end_date'',N''date'',0,0,0,0),
(N''care_plan'',N''responsible_caregiver_id'',N''int'',0,0,1,0),
(N''care_plan'',N''plan_status'',N''nvarchar'',10,0,0,0),
(N''care_plan_item'',N''plan_item_id'',N''int'',0,0,0,1),
(N''care_plan_item'',N''plan_id'',N''int'',0,0,0,0),
(N''care_plan_item'',N''service_id'',N''int'',0,0,0,0),
(N''service_item'',N''service_id'',N''int'',0,0,0,1),
(N''service_item'',N''service_name'',N''nvarchar'',50,0,0,0),
(N''service_item'',N''service_type'',N''nvarchar'',30,0,0,0),
(N''service_item'',N''price'',N''decimal'',10,2,0,0),
(N''service_item'',N''duration'',N''int'',0,0,0,0),
(N''service_item'',N''description'',N''nvarchar'',255,0,1,0),
(N''service_item'',N''status'',N''nvarchar'',10,0,0,0),
(N''service_item'',N''charge_unit'',N''nvarchar'',10,0,0,0),
(N''service_item'',N''is_subsidizable'',N''bit'',0,0,0,0),
(N''service_order'',N''order_id'',N''int'',0,0,0,1),
(N''service_order'',N''elder_id'',N''int'',0,0,0,0),
(N''service_order'',N''service_id'',N''int'',0,0,0,0),
(N''service_order'',N''order_time'',N''datetime2'',0,0,0,0),
(N''service_order'',N''appointment_time'',N''datetime2'',0,0,0,0),
(N''service_order'',N''order_status'',N''nvarchar'',20,0,0,0),
(N''service_order'',N''total_amount'',N''decimal'',10,2,0,0),
(N''service_order'',N''remark'',N''nvarchar'',255,0,1,0),
(N''service_order'',N''duration_minutes'',N''int'',0,0,0,0),
(N''service_order'',N''service_address'',N''nvarchar'',200,0,0,0),
(N''service_order'',N''service_latitude'',N''decimal'',10,7,1,0),
(N''service_order'',N''service_longitude'',N''decimal'',10,7,1,0),
(N''service_order'',N''allowed_radius_m'',N''int'',0,0,1,0),
(N''service_order'',N''order_channel'',N''nvarchar'',20,0,0,0),
(N''service_order'',N''confirm_status'',N''nvarchar'',10,0,0,0),
(N''dispatch_record'',N''dispatch_id'',N''int'',0,0,0,1),
(N''dispatch_record'',N''order_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''caregiver_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''dispatch_time'',N''datetime2'',0,0,0,0),
(N''dispatch_record'',N''accept_time'',N''datetime2'',0,0,1,0),
(N''dispatch_record'',N''dispatch_status'',N''nvarchar'',20,0,0,0),
(N''dispatch_record'',N''remark'',N''nvarchar'',255,0,1,0),
(N''dispatch_record'',N''schedule_id'',N''int'',0,0,0,0),
(N''dispatch_record'',N''reassign_reason'',N''nvarchar'',200,0,1,0),
(N''dispatch_record'',N''service_record'',N''nvarchar'',500,0,1,0),
(N''caregiver'',N''caregiver_id'',N''int'',0,0,0,1),
(N''caregiver'',N''caregiver_name'',N''nvarchar'',50,0,0,0),
(N''caregiver'',N''org_id'',N''int'',0,0,0,0),
(N''caregiver'',N''phone'',N''varchar'',20,0,0,0),
(N''caregiver'',N''service_area'',N''nvarchar'',200,0,0,0),
(N''caregiver'',N''employment_status'',N''nvarchar'',10,0,0,0),
(N''caregiver_certificate'',N''certificate_id'',N''int'',0,0,0,1),
(N''caregiver_certificate'',N''caregiver_id'',N''int'',0,0,0,0),
(N''caregiver_certificate'',N''certificate_no'',N''nvarchar'',50,0,0,0),
(N''caregiver_certificate'',N''certificate_type'',N''nvarchar'',50,0,0,0),
(N''caregiver_certificate'',N''service_id'',N''int'',0,0,0,0),
(N''caregiver_certificate'',N''qualification_level'',N''nvarchar'',30,0,0,0),
(N''caregiver_certificate'',N''valid_from'',N''date'',0,0,0,0),
(N''caregiver_certificate'',N''valid_to'',N''date'',0,0,'+
N'0,0),
(N''caregiver_certificate'',N''certificate_status'',N''nvarchar'',10,0,0,0),
(N''caregiver_schedule'',N''schedule_id'',N''int'',0,0,0,1),
(N''caregiver_schedule'',N''caregiver_id'',N''int'',0,0,0,0),
(N''caregiver_schedule'',N''start_time'',N''datetime2'',0,0,0,0),
(N''caregiver_schedule'',N''end_time'',N''datetime2'',0,0,0,0),
(N''caregiver_schedule'',N''max_orders'',N''int'',0,0,0,0),
(N''caregiver_schedule'',N''schedule_status'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''work_id'',N''int'',0,0,0,1),
(N''work_record'',N''schedule_id'',N''int'',0,0,0,0),
(N''work_record'',N''dispatch_id'',N''int'',0,0,0,0),
(N''work_record'',N''check_in_time'',N''datetime2'',0,0,0,0),
(N''work_record'',N''check_out_time'',N''datetime2'',0,0,1,0),
(N''work_record'',N''check_in_location'',N''nvarchar'',200,0,1,0),
(N''work_record'',N''check_out_location'',N''nvarchar'',200,0,1,0),
(N''work_record'',N''fence_result'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''effective_minutes'',N''int'',0,0,1,0),
(N''work_record'',N''review_status'',N''nvarchar'',10,0,0,0),
(N''work_record'',N''review_note'',N''nvarchar'',255,0,1,0),
(N''sys_user'',N''user_id'',N''int'',0,0,0,1),
(N''sys_user'',N''username'',N''nvarchar'',50,0,0,0),
(N''sys_user'',N''password_hash'',N''varchar'',256,0,0,0),
(N''sys_user'',N''password_salt'',N''varchar'',64,0,0,0),
(N''sys_user'',N''real_name'',N''nvarchar'',50,0,0,0),
(N''sys_user'',N''phone'',N''varchar'',20,0,1,0),
(N''sys_user'',N''email'',N''varchar'',100,0,1,0),
(N''sys_user'',N''role_code'',N''nvarchar'',30,0,0,0),
(N''sys_user'',N''org_id'',N''int'',0,0,1,0),
(N''sys_user'',N''elder_id'',N''int'',0,0,1,0),
(N''sys_user'',N''caregiver_id'',N''int'',0,0,1,0),
(N''sys_user'',N''user_status'',N''nvarchar'',10,0,0,0),
(N''sys_user'',N''login_fail_count'',N''int'',0,0,0,0),
(N''sys_user'',N''lock_until'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''last_login_time'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''pwd_update_time'',N''datetime2'',0,0,1,0),
(N''sys_user'',N''created_at'',N''datetime2'',0,0,0,0),
(N''sys_user'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''device_id'',N''int'',0,0,0,1),
(N''monitor_device'',N''elder_id'',N''int'',0,0,0,0),
(N''monitor_device'',N''device_type'',N''nvarchar'',20,0,0,0),
(N''monitor_device'',N''install_position'',N''nvarchar'',100,0,1,0),
(N''monitor_device'',N''bind_time'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''unbind_time'',N''datetime2'',0,0,1,0),
(N''monitor_device'',N''device_status'',N''nvarchar'',10,0,0,0),
(N''monitor_device'',N''device_sn'',N''nvarchar'',50,0,0,0),
(N''monitor_device'',N''created_at'',N''datetime2'',0,0,0,0),
(N''monitor_device'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''vital_sign'',N''vital_id'',N''int'',0,0,0,1),
(N''vital_sign'',N''device_id'',N''int'',0,0,0,0),
(N''vital_sign'',N''elder_id'',N''int'',0,0,0,0),
(N''vital_sign'',N''collect_time'',N''datetime2'',0,0,0,0),
(N''vital_sign'',N''indicator_type'',N''nvarchar'',20,0,0,0),
(N''vital_sign'',N''indicator_value'',N''nvarchar'',30,0,0,0),
(N''vital_sign'',N''is_abnormal'',N''bit'',0,0,0,0),
(N''vital_sign'',N''data_source'',N''nvarchar'',20,0,0,0),
(N''vital_sign'',N''created_at'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''event_id'',N''int'',0,0,0,1),
(N''emergency_event'',N''elder_id'',N''int'',0,0,0,0),
(N''e'+
N'mergency_event'',N''trigger_source'',N''nvarchar'',20,0,0,0),
(N''emergency_event'',N''event_level'',N''nvarchar'',10,0,0,0),
(N''emergency_event'',N''happen_time'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''response_deadline'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''responder_id'',N''int'',0,0,1,0),
(N''emergency_event'',N''arrive_time'',N''datetime2'',0,0,1,0),
(N''emergency_event'',N''event_status'',N''nvarchar'',10,0,0,0),
(N''emergency_event'',N''dispose_result'',N''nvarchar'',255,0,1,0),
(N''emergency_event'',N''close_time'',N''datetime2'',0,0,1,0),
(N''emergency_event'',N''created_at'',N''datetime2'',0,0,0,0),
(N''emergency_event'',N''updated_at'',N''datetime2'',0,0,0,0),
(N''subsidy_policy'',N''policy_id'',N''int'',0,0,0,1),
(N''subsidy_policy'',N''policy_name'',N''nvarchar'',100,0,0,0),
(N''subsidy_policy'',N''district_code'',N''nvarchar'',12,0,0,0),
(N''subsidy_policy'',N''target_category'',N''nvarchar'',10,0,0,0),
(N''subsidy_policy'',N''service_item_id'',N''int'',0,0,0,0),
(N''subsidy_policy'',N''care_level'',N''nvarchar'',10,0,1,0),
(N''subsidy_policy'',N''subsidy_mode'',N''nvarchar'',10,0,0,0),
(N''subsidy_policy'',N''subsidy_standard'',N''decimal'',10,2,0,0),
(N''subsidy_policy'',N''subsidy_ratio'',N''decimal'',5,4,1,0),
(N''subsidy_policy'',N''per_capita_limit'',N''decimal'',10,2,1,0),
(N''subsidy_policy'',N''settle_cycle'',N''char'',6,0,0,0),
(N''subsidy_policy'',N''effective_date'',N''date'',0,0,0,0),
(N''subsidy_policy'',N''expire_date'',N''date'',0,0,1,0),
(N''subsidy_policy'',N''doc_no'',N''nvarchar'',50,0,1,0),
(N''subsidy_policy'',N''policy_status'',N''nvarchar'',8,0,0,0),
(N''subsidy_policy'',N''create_time'',N''datetime2'',0,0,0,0),
(N''subsidy_policy'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_application'',N''application_id'',N''int'',0,0,0,1),
(N''subsidy_application'',N''elder_id'',N''int'',0,0,0,0),
(N''subsidy_application'',N''policy_id'',N''int'',0,0,0,0),
(N''subsidy_application'',N''settle_cycle'',N''char'',7,0,0,0),
(N''subsidy_application'',N''application_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application'',N''self_pay_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application'',N''order_count'',N''int'',0,0,0,0),
(N''subsidy_application'',N''total_hours'',N''decimal'',8,2,0,0),
(N''subsidy_application'',N''apply_type'',N''nvarchar'',8,0,0,0),
(N''subsidy_application'',N''audit_status'',N''nvarchar'',12,0,0,0),
(N''subsidy_application'',N''current_auditor_id'',N''int'',0,0,1,0),
(N''subsidy_application'',N''audit_finish_time'',N''datetime2'',0,0,1,0),
(N''subsidy_application'',N''pay_status'',N''nvarchar'',8,0,0,0),
(N''subsidy_application'',N''pay_time'',N''datetime2'',0,0,1,0),
(N''subsidy_application'',N''pay_voucher_no'',N''nvarchar'',40,0,1,0),
(N''subsidy_application'',N''create_by'',N''nvarchar'',20,0,0,0),
(N''subsidy_application'',N''create_time'',N''datetime2'',0,0,0,0),
(N''subsidy_application'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_application_item'',N''item_id'',N''int'',0,0,0,1),
(N''subsidy_application_item'',N''application_id'',N''int'',0,0,0,0),
(N''subsidy_application_item'',N''order_id'',N''int'',0,0,0,0),
(N''subsidy_application_item'',N''work_id'',N''int'',0,0,1,0),
(N''subsidy_application_item'',N''service_amount'',N''decimal'',10,2,0,0),
(N''subsid'+
N'y_application_item'',N''subsidy_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application_item'',N''self_pay_amount'',N''decimal'',10,2,0,0),
(N''subsidy_application_item'',N''valid_hours'',N''decimal'',6,2,1,0),
(N''subsidy_application_item'',N''verify_result'',N''nvarchar'',8,0,0,0),
(N''subsidy_application_item'',N''remark'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''audit_id'',N''int'',0,0,0,1),
(N''subsidy_audit_log'',N''application_id'',N''int'',0,0,0,0),
(N''subsidy_audit_log'',N''audit_node'',N''nvarchar'',10,0,0,0),
(N''subsidy_audit_log'',N''auditor_id'',N''int'',0,0,0,0),
(N''subsidy_audit_log'',N''auditor_org'',N''nvarchar'',60,0,0,0),
(N''subsidy_audit_log'',N''audit_action'',N''nvarchar'',10,0,0,0),
(N''subsidy_audit_log'',N''audit_opinion'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''before_status'',N''nvarchar'',12,0,1,0),
(N''subsidy_audit_log'',N''after_status'',N''nvarchar'',12,0,0,0),
(N''subsidy_audit_log'',N''audit_time'',N''datetime2'',0,0,0,0),
(N''subsidy_audit_log'',N''attach_url'',N''nvarchar'',200,0,1,0),
(N''subsidy_audit_log'',N''client_ip'',N''varchar'',45,0,1,0),
(N''quality_inspection'',N''inspection_id'',N''int'',0,0,0,1),
(N''quality_inspection'',N''object_type'',N''nvarchar'',6,0,0,0),
(N''quality_inspection'',N''order_id'',N''int'',0,0,1,0),
(N''quality_inspection'',N''caregiver_id'',N''int'',0,0,1,0),
(N''quality_inspection'',N''inspect_method'',N''nvarchar'',10,0,0,0),
(N''quality_inspection'',N''inspect_source'',N''nvarchar'',10,0,1,0),
(N''quality_inspection'',N''inspect_time'',N''datetime2'',0,0,0,0),
(N''quality_inspection'',N''inspector_id'',N''int'',0,0,0,0),
(N''quality_inspection'',N''inspector_org'',N''nvarchar'',60,0,0,0),
(N''quality_inspection'',N''score'',N''decimal'',4,1,1,0),
(N''quality_inspection'',N''authenticity'',N''nvarchar'',8,0,1,0),
(N''quality_inspection'',N''problem_tags'',N''nvarchar'',100,0,1,0),
(N''quality_inspection'',N''inspect_result'',N''nvarchar'',8,0,0,0),
(N''quality_inspection'',N''rectify_flag'',N''char'',1,0,0,0),
(N''quality_inspection'',N''rectify_deadline'',N''date'',0,0,1,0),
(N''quality_inspection'',N''inspect_status'',N''nvarchar'',8,0,0,0),
(N''quality_inspection'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification'',N''rectify_id'',N''int'',0,0,0,1),
(N''rectification'',N''inspection_id'',N''int'',0,0,0,0),
(N''rectification'',N''caregiver_id'',N''int'',0,0,1,0),
(N''rectification'',N''org_id'',N''int'',0,0,0,0),
(N''rectification'',N''rectify_scope'',N''nvarchar'',4,0,0,0),
(N''rectification'',N''problem_desc'',N''nvarchar'',200,0,0,0),
(N''rectification'',N''rectify_requirement'',N''nvarchar'',200,0,0,0),
(N''rectification'',N''rectify_deadline'',N''date'',0,0,0,0),
(N''rectification'',N''rectify_status'',N''nvarchar'',10,0,0,0),
(N''rectification'',N''submit_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''review_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''reviewer_id'',N''int'',0,0,1,0),
(N''rectification'',N''review_result'',N''nvarchar'',8,0,1,0),
(N''rectification'',N''restrict_flag'',N''char'',1,0,0,0),
(N''rectification'',N''release_time'',N''datetime2'',0,0,1,0),
(N''rectification'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification_review_log'',N''review_log_id'',N''int'',0,0,0,1),
(N''rectification_review'+
N'_log'',N''rectify_id'',N''int'',0,0,0,0),
(N''rectification_review_log'',N''review_seq'',N''int'',0,0,0,0),
(N''rectification_review_log'',N''review_result'',N''nvarchar'',6,0,0,0),
(N''rectification_review_log'',N''reviewer_id'',N''int'',0,0,1,0),
(N''rectification_review_log'',N''review_time'',N''datetime2'',0,0,0,0),
(N''rectification_review_log'',N''remark'',N''nvarchar'',200,0,1,0),
(N''rectification_review_log'',N''logged_at'',N''datetime2'',0,0,0,0);
IF EXISTS(SELECT 1 FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N''dbo.''+v.t,N''U'') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N''nvarchar'',N''varchar'',N''char'') AND c.max_length<>v.n*CASE WHEN v.typ=N''nvarchar'' THEN 2 ELSE 1 END)
 OR (v.typ=N''decimal'' AND (c.precision<>v.n OR c.scale<>v.s)))
BEGIN
 SELECT v.*,c.max_length,c.precision,c.scale FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N''dbo.''+v.t,N''U'') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N''nvarchar'',N''varchar'',N''char'') AND c.max_length<>v.n*CASE WHEN v.typ=N''nvarchar'' THEN 2 ELSE 1 END)
 OR (v.typ=N''decimal'' AND (c.precision<>v.n OR c.scale<>v.s));
 THROW 53001,N''最新DDL列缺失或类型不符；不得用模拟父表替代正式DDL。'',1;
END;
DECLARE @Checks TABLE(t sysname,n sysname);
INSERT @Checks VALUES
(N''ability_assessment'',N''CK_ability_assessment_level''),
(N''ability_assessment'',N''CK_ability_assessment_scale_type''),
(N''ability_assessment'',N''CK_ability_assessment_score''),
(N''ability_assessment'',N''CK_ability_assessment_valid_date''),
(N''care_plan'',N''CK_care_plan_date''),
(N''care_plan'',N''CK_care_plan_status''),
(N''caregiver'',N''CK_M3_caregiver_employment_status_enum''),
(N''caregiver_certificate'',N''CK_M3_caregiver_certificate_certificate_status_enum''),
(N''caregiver_certificate'',N''CK_M3_caregiver_certificate_valid_dates''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_positive_capacity''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_schedule_status_enum''),
(N''caregiver_schedule'',N''CK_M3_caregiver_schedule_time_range''),
(N''dispatch_record'',N''CK_M2_dispatch_accept''),
(N''dispatch_record'',N''CK_M2_dispatch_status''),
(N''elder_profile'',N''CK_elder_profile_archive_status''),
(N''elder_profile'',N''CK_elder_profile_is_disabled''),
(N''elder_profile'',N''CK_elder_profile_is_living_alone''),
(N''elder_profile'',N''CK_elder_profile_is_low_income''),
(N''emergency_event'',N''CK_emergency_event_closed''),
(N''emergency_event'',N''CK_emergency_event_deadline''),
(N''emergency_event'',N''CK_emergency_event_level''),
(N''emergency_event'',N''CK_emergency_event_misreport''),
(N''emergency_event'',N''CK_emergency_event_responder''),
(N''emergency_event'',N''CK_emergency_event_source''),
(N''emergency_event'',N''CK_emergency_event_status''),
(N''emergency_event'',N''CK_emergency_event_time''),
(N''monitor_device'',N''CK_monitor_device_retired''),
(N''monitor_device'',N''CK_monitor_device_status''),
(N''monitor_device'',N''CK_monitor_device_type''),
'+
N'(N''monitor_device'',N''CK_monitor_device_unbind''),
(N''quality_inspection'',N''CK_M5_insp_auth''),
(N''quality_inspection'',N''CK_M5_insp_deadline''),
(N''quality_inspection'',N''CK_M5_insp_method''),
(N''quality_inspection'',N''CK_M5_insp_object''),
(N''quality_inspection'',N''CK_M5_insp_object_exclusive''),
(N''quality_inspection'',N''CK_M5_insp_rectify''),
(N''quality_inspection'',N''CK_M5_insp_result''),
(N''quality_inspection'',N''CK_M5_insp_score''),
(N''quality_inspection'',N''CK_M5_insp_source''),
(N''quality_inspection'',N''CK_M5_insp_status''),
(N''rectification'',N''CK_M5_rect_pass''),
(N''rectification'',N''CK_M5_rect_release''),
(N''rectification'',N''CK_M5_rect_restrict''),
(N''rectification'',N''CK_M5_rect_result''),
(N''rectification'',N''CK_M5_rect_scope''),
(N''rectification'',N''CK_M5_rect_scope_target''),
(N''rectification'',N''CK_M5_rect_status''),
(N''rectification'',N''CK_M5_rect_submit''),
(N''rectification_review_log'',N''CK_M5_rlog_result''),
(N''rectification_review_log'',N''CK_M5_rlog_seq''),
(N''service_item'',N''CK_M2_item_charge_unit''),
(N''service_item'',N''CK_M2_item_duration''),
(N''service_item'',N''CK_M2_item_price''),
(N''service_item'',N''CK_M2_item_status''),
(N''service_item'',N''CK_M2_item_type''),
(N''service_order'',N''CK_M2_order_address''),
(N''service_order'',N''CK_M2_order_amount''),
(N''service_order'',N''CK_M2_order_channel''),
(N''service_order'',N''CK_M2_order_complete_confirm''),
(N''service_order'',N''CK_M2_order_confirm''),
(N''service_order'',N''CK_M2_order_duration''),
(N''service_order'',N''CK_M2_order_fence''),
(N''service_order'',N''CK_M2_order_status''),
(N''service_order'',N''CK_M2_order_time''),
(N''service_org'',N''CK_service_org_org_status''),
(N''subsidy_application'',N''CK_M5_app_amount''),
(N''subsidy_application'',N''CK_M5_app_audit''),
(N''subsidy_application'',N''CK_M5_app_audit_time''),
(N''subsidy_application'',N''CK_M5_app_cycle''),
(N''subsidy_application'',N''CK_M5_app_hours''),
(N''subsidy_application'',N''CK_M5_app_ordercnt''),
(N''subsidy_application'',N''CK_M5_app_pay''),
(N''subsidy_application'',N''CK_M5_app_pay_time''),
(N''subsidy_application'',N''CK_M5_app_selfpay''),
(N''subsidy_application'',N''CK_M5_app_type''),
(N''subsidy_application_item'',N''CK_M5_item_hours''),
(N''subsidy_application_item'',N''CK_M5_item_reconcile''),
(N''subsidy_application_item'',N''CK_M5_item_selfpay''),
(N''subsidy_application_item'',N''CK_M5_item_service''),
(N''subsidy_application_item'',N''CK_M5_item_subsidy''),
(N''subsidy_application_item'',N''CK_M5_item_verify''),
(N''subsidy_audit_log'',N''CK_M5_audit_action''),
(N''subsidy_audit_log'',N''CK_M5_audit_node''),
(N''subsidy_audit_log'',N''CK_M5_audit_opinion''),
(N''subsidy_audit_log'',N''CK_M5_audit_status''),
(N''subsidy_policy'',N''CK_M5_policy_care_level''),
(N''subsidy_policy'',N''CK_M5_policy_cycle''),
(N''subsidy_policy'',N''CK_M5_policy_date''),
(N''subsidy_policy'',N''CK_M5_policy_limit''),
(N''subsidy_policy'',N''CK_M5_policy_mode''),
(N''subsidy_policy'',N''CK_M5_policy_no_ratio''),
(N''subsidy_policy'',N''CK_M5_policy_ratio''),
(N''subsidy_policy'',N''CK_M5_policy_ratio_required''),
(N''subsidy_policy'',N''CK_M5_policy_standard''),
(N''subsidy_policy'',N''CK_M5_policy_statu'+
N's''),
(N''subsidy_policy'',N''CK_M5_policy_target''),
(N''sys_user'',N''CK_user_fail_count''),
(N''sys_user'',N''CK_user_lock''),
(N''sys_user'',N''CK_user_role''),
(N''sys_user'',N''CK_user_role_identity''),
(N''sys_user'',N''CK_user_status''),
(N''vital_sign'',N''CK_vital_sign_fall''),
(N''vital_sign'',N''CK_vital_sign_source''),
(N''vital_sign'',N''CK_vital_sign_type''),
(N''vital_sign'',N''CK_vital_sign_value''),
(N''work_record'',N''CK_M3_work_record_abnormal_note''),
(N''work_record'',N''CK_M3_work_record_checkout''),
(N''work_record'',N''CK_M3_work_record_checkout_location''),
(N''work_record'',N''CK_M3_work_record_fence_result_enum''),
(N''work_record'',N''CK_M3_work_record_minutes''),
(N''work_record'',N''CK_M3_work_record_review_ready''),
(N''work_record'',N''CK_M3_work_record_review_status_enum'');
IF EXISTS(SELECT 1 FROM @Checks v WHERE NOT EXISTS(SELECT 1 FROM sys.check_constraints c
 WHERE c.parent_object_id=OBJECT_ID(N''dbo.''+v.t) AND c.name=v.n AND c.is_disabled=0 AND c.is_not_trusted=0))
 THROW 53001,N''最新CHECK约束缺失、禁用或不可信。'',1;
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
 OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
 THROW 53001,N''存在禁用或不可信约束，先由负责成员处理。'',1;
-- 关键外键按表和列语义验证，不依赖跨模块同义外键的名称。
DECLARE @FK TABLE(ct sysname,cc sysname,pt sysname,pc sysname);
INSERT @FK VALUES
(N''ability_assessment'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''responsible_caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''care_plan_item'',N''plan_id'',N''care_plan'',N''plan_id''),
(N''care_plan_item'',N''service_id'',N''service_item'',N''service_id''),
(N''caregiver'',N''org_id'',N''service_org'',N''org_id''),
(N''caregiver_certificate'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''caregiver_certificate'',N''service_id'',N''service_item'',N''service_id''),
(N''caregiver_schedule'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''work_record'',N''dispatch_id'',N''dispatch_record'',N''dispatch_id''),
(N''dispatch_record'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''dispatch_record'',N''schedule_id'',N''caregiver_schedule'',N''schedule_id''),
(N''service_order'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''service_order'',N''service_id'',N''service_item'',N''service_id''),
(N''rectification_review_log'',N''rectify_id'',N''rectification'',N''rectify_id''),
(N''rectification_review_log'',N''reviewer_id'',N''sys_user'',N''user_id'');
INSERT @FK VALUES
(N''ability_assessment'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''care_plan_item'',N''plan_id'',N''care_plan'',N''plan_id''),
(N''caregiver_certificate'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''caregiver_schedule'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''dispatch_record'',N''order_id'',N''service_order'',N''order_id''),
(N''emergency_event'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''emergency_event'',N''responder_id'',N''sys_user'',N''user_id''),
(N''monitor_device'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''quality_inspection'',N''caregiver_id'''+
N',N''caregiver'',N''caregiver_id''),
(N''quality_inspection'',N''inspector_id'',N''sys_user'',N''user_id''),
(N''quality_inspection'',N''order_id'',N''service_order'',N''order_id''),
(N''rectification'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''rectification'',N''inspection_id'',N''quality_inspection'',N''inspection_id''),
(N''rectification'',N''org_id'',N''service_org'',N''org_id''),
(N''rectification'',N''reviewer_id'',N''sys_user'',N''user_id''),
(N''rectification_review_log'',N''rectify_id'',N''rectification'',N''rectify_id''),
(N''rectification_review_log'',N''reviewer_id'',N''sys_user'',N''user_id''),
(N''service_order'',N''service_id'',N''service_item'',N''service_id''),
(N''subsidy_application'',N''current_auditor_id'',N''sys_user'',N''user_id''),
(N''subsidy_application'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''subsidy_application'',N''policy_id'',N''subsidy_policy'',N''policy_id''),
(N''subsidy_application_item'',N''application_id'',N''subsidy_application'',N''application_id''),
(N''subsidy_application_item'',N''order_id'',N''service_order'',N''order_id''),
(N''subsidy_application_item'',N''work_id'',N''work_record'',N''work_id''),
(N''subsidy_audit_log'',N''application_id'',N''subsidy_application'',N''application_id''),
(N''subsidy_audit_log'',N''auditor_id'',N''sys_user'',N''user_id''),
(N''subsidy_policy'',N''service_item_id'',N''service_item'',N''service_id''),
(N''sys_user'',N''caregiver_id'',N''caregiver'',N''caregiver_id''),
(N''sys_user'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''sys_user'',N''org_id'',N''service_org'',N''org_id''),
(N''vital_sign'',N''device_id'',N''monitor_device'',N''device_id''),
(N''vital_sign'',N''elder_id'',N''elder_profile'',N''elder_id''),
(N''work_record'',N''schedule_id'',N''caregiver_schedule'',N''schedule_id'');
IF EXISTS(SELECT 1 FROM @FK v WHERE NOT EXISTS(
 SELECT 1 FROM sys.foreign_keys f JOIN sys.foreign_key_columns k ON k.constraint_object_id=f.object_id
 WHERE f.parent_object_id=OBJECT_ID(N''dbo.''+v.ct) AND f.referenced_object_id=OBJECT_ID(N''dbo.''+v.pt)
 AND COL_NAME(k.parent_object_id,k.parent_column_id)=v.cc AND COL_NAME(k.referenced_object_id,k.referenced_column_id)=v.pc
 AND f.is_disabled=0 AND f.is_not_trusted=0 AND f.delete_referential_action=0
 AND (SELECT COUNT(*) FROM sys.foreign_key_columns q WHERE q.constraint_object_id=f.object_id)=1))
 THROW 53001,N''关键跨模块/内部外键缺失或不可信；先完成结构部署。'',1;
IF NOT EXISTS(SELECT 1 FROM sys.triggers WHERE parent_id=OBJECT_ID(N''dbo.caregiver_schedule'') AND name=N''TR_M3_Schedule_NoOverlap'' AND is_disabled=0)
 THROW 53001,N''请先部署M3的08排班不重叠触发器。'',1;

DECLARE @Keys TABLE(t sysname,n sysname);
INSERT @Keys VALUES
(N''ability_assessment'',N''PK_ability_assessment''),
(N''care_plan'',N''PK_care_plan''),
(N''care_plan_item'',N''PK_care_plan_item''),
(N''care_plan_item'',N''UQ_care_plan_item_plan_service''),
(N''caregiver'',N''PK_M3_caregiver''),
(N''caregiver_certificate'',N''PK_M3_caregiver_certificate''),
(N''caregiver_certificate'',N''UQ_M3_certificate_caregiver_no''),
(N''caregiver_schedule'',N''PK_M3_caregiver_schedule''),
(N''dispatch_record'',N''PK_M2_dispatch_record''),
(N''elder_profile'',N''PK_elder_profile''),
(N''elder_profile'',N''UQ_elder_profile_id_card_'+
N'no''),
(N''emergency_event'',N''PK_emergency_event''),
(N''monitor_device'',N''PK_monitor_device''),
(N''monitor_device'',N''UQ_monitor_device_sn_bind''),
(N''quality_inspection'',N''PK_M5_quality_inspection''),
(N''rectification'',N''PK_M5_rectification''),
(N''rectification_review_log'',N''PK_M5_rect_review_log''),
(N''rectification_review_log'',N''UQ_M5_rlog_rect_seq''),
(N''service_item'',N''PK_M2_service_item''),
(N''service_item'',N''UQ_M2_item_name_type''),
(N''service_order'',N''PK_M2_service_order''),
(N''service_org'',N''PK_service_org''),
(N''service_org'',N''UQ_service_org_name_address''),
(N''subsidy_application'',N''PK_M5_subsidy_application''),
(N''subsidy_application'',N''UQ_M5_app_once''),
(N''subsidy_application_item'',N''PK_M5_subsidy_application_item''),
(N''subsidy_application_item'',N''UQ_M5_item_order''),
(N''subsidy_audit_log'',N''PK_M5_subsidy_audit_log''),
(N''subsidy_policy'',N''PK_M5_subsidy_policy''),
(N''sys_user'',N''PK_sys_user''),
(N''sys_user'',N''UQ_user_username''),
(N''vital_sign'',N''PK_vital_sign''),
(N''work_record'',N''PK_M3_work_record''),
(N''work_record'',N''UQ_M3_work_dispatch'');
IF EXISTS(SELECT 1 FROM @Keys v WHERE NOT EXISTS(SELECT 1 FROM sys.key_constraints k JOIN sys.indexes i
 ON i.object_id=k.parent_object_id AND i.index_id=k.unique_index_id
 WHERE k.parent_object_id=OBJECT_ID(N''dbo.''+v.t) AND k.name=v.n AND i.is_disabled=0))
 THROW 53001,N''正式DDL主键或唯一约束缺失。'',1;
IF ISNULL(COLUMNPROPERTY(OBJECT_ID(N''dbo.quality_inspection''),N''score_level'',''IsComputed''),0)<>1
 THROW 53001,N''M5评分等级计算列不符。'',1;
IF EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name IN(N''M2_fixture_v1'',N''M2_fixture_v3'',N''M2_fixture_m5_contract''))
 THROW 53001,N''禁止在M2模拟夹具库整合。'',1;
DECLARE @NewOrgs TABLE
(
    org_name NVARCHAR(100) NOT NULL,
    contact_person NVARCHAR(50) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL,
    org_address NVARCHAR(200) NOT NULL,
    service_area NVARCHAR(200) NOT NULL,
    org_status NVARCHAR(10) NOT NULL,
    remark NVARCHAR(200) NULL,
    PRIMARY KEY (org_name, org_address)
);

;WITH N AS
(
    SELECT n
    FROM
    (
        VALUES
        (1),(2),(3),(4),(5),
        (6),(7),(8),(9),(10),
        (11),(12),(13),(14),(15)
    ) AS V(n)
)
INSERT INTO @NewOrgs
(
    org_name,
    contact_person,
    contact_phone,
    org_address,
    service_area,
    org_status,
    remark
)
SELECT
    N''M3T2030联调机构''
        + RIGHT(''00'' + CONVERT(VARCHAR(2), n), 2),

    N''合成联系人'',

    ''00000000000'',

    N''阳光社区联调路''
        + RIGHT(''00'' + CONVERT(VARCHAR(2), n), 2)
        + N''号'',

    N''阳光社区'',

    N''正常'',

    N''第二批合成机构；非真实机构''

FROM N;

DECLARE @Cohort TABLE
(
    seq INT PRIMARY KEY,
    elder_name NVARCHAR(50),
    id_card_no CHAR(18) UNIQUE,
    birth_date DATE,
    is_new BIT
);

INSERT INTO @Cohort VALUES
(1,NULL,''11010119420617016X'',NULL,0),
(2,NULL,''11010119430602001X'',NULL,0),
(3,NULL,''11010119500612011X'',NULL,0),
(4,NULL,''11010119580607006X'',NULL,0),
(5,N''M3T2030阳光老人01'',''110101194101027014'',''1941-01-02'',1),
(6,N''M3T2030阳光老人02'',''110101194201037025'',''1942-01-03'',1),
(7,N''M3T2030阳光老人03'','+
N'''110101194301047036'',''1943-01-04'',1),
(8,N''M3T2030阳光老人04'',''110101194401057047'',''1944-01-05'',1),
(9,N''M3T2030阳光老人05'',''110101194501067058'',''1945-01-06'',1),
(10,N''M3T2030阳光老人06'',''110101194601077069'',''1946-01-07'',1),
(11,N''M3T2030阳光老人07'',''11010119470108707X'',''1947-01-08'',1),
(12,N''M3T2030阳光老人08'',''110101194801097080'',''1948-01-09'',1),
(13,N''M3T2030阳光老人09'',''110101194901107098'',''1949-01-10'',1),
(14,N''M3T2030阳光老人10'',''110101195001117105'',''1950-01-11'',1),
(15,N''M3T2030阳光老人11'',''110101195101127116'',''1951-01-12'',1),
(16,N''M3T2030阳光老人12'',''110101195201137127'',''1952-01-13'',1),
(17,N''M3T2030阳光老人13'',''110101195301147138'',''1953-01-14'',1),
(18,N''M3T2030阳光老人14'',''110101195401157149'',''1954-01-15'',1),
(19,N''M3T2030阳光老人15'',''11010119550116715X'',''1955-01-16'',1),
(20,N''M3T2030阳光老人16'',''110101195601177160'',''1956-01-17'',1);

IF EXISTS(SELECT n.org_name,n.org_address FROM @NewOrgs n JOIN dbo.service_org o
 ON o.org_name=n.org_name AND o.org_address=n.org_address GROUP BY n.org_name,n.org_address HAVING COUNT(*)<>1)
 THROW 53111,N''机构业务键存在重复，拒绝写入。'',1;
IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address
 WHERE o.org_status<>n.org_status OR o.service_area<>n.service_area OR o.contact_person<>n.contact_person
 OR o.contact_phone<>n.contact_phone OR ISNULL(o.remark,N'''')<>ISNULL(n.remark,N''''))
 THROW 53111,N''本批已有机构内容冲突，不覆盖。'',1;
-- 原始20位老人按身份证业务键核对；包含18正常、1注销、1迁出。
DECLARE @Base TABLE(id char(18) PRIMARY KEY,st nvarchar(10));
INSERT @Base SELECT CONCAT(''110101'',1940+(n*3)%23,''06'',RIGHT(CONCAT(''0'',(n%27)+1),2),RIGHT(CONCAT(''00'',n),3),''X''),
 CASE WHEN n=20 THEN N''迁出'' WHEN n=19 THEN N''注销'' ELSE N''正常'' END
 FROM (VALUES(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),(12),(13),(14),(15),(16),(17),(18),(19),(20))v(n);
IF EXISTS(SELECT 1 FROM @Base b WHERE NOT EXISTS(SELECT 1 FROM dbo.elder_profile e WHERE e.id_card_no=b.id AND e.archive_status=b.st))
 THROW 53201,N''原20位老人业务键/状态与正式M1种子不一致，不能通过修改其他模块数据凑数。'',1;
-- M2正式项目唯一业务键，属性同时符合当前种子。
DECLARE @ServiceID int,@OrgID int;
IF (SELECT COUNT(*) FROM dbo.service_item WHERE service_name=N''M2测试-上门做饭'' AND service_type=N''助餐'')<>1
 THROW 53202,N''M2服务名称+类型必须唯一命中。'',1;
SELECT @ServiceID=service_id FROM dbo.service_item WHERE service_name=N''M2测试-上门做饭'' AND service_type=N''助餐''
 AND duration=60 AND charge_unit=N''次'' AND status=N''上架'' AND is_subsidizable=1 AND description=N''M2:v1:item:03'';
IF @ServiceID IS NULL THROW 53202,N''M2项目属性与当前种子不一致。'',1;
IF (SELECT COUNT(*) FROM dbo.service_org WHERE org_name=N''阳光社区养老服务中心'' AND org_address=N''阳光社区服务街道1号'')<>1
 THROW 53202,N''基准机构名称+地址必须唯一命中。'',1;
SELECT @OrgID=org_id FROM dbo.service_org WHERE org_name=N''阳光社区养老服务中心'' AND org_address=N''阳光社区服务街道1号''
 AND org_status=N''正常'' AND service_area=N''阳光社区'';
IF @OrgID IS NULL THROW 53202,N''基准机构状态或服务区域不符。'',1;
DECLARE @Map TABLE(seq int PRIMARY KEY,caregiver_id int UNIQUE,schedule_id int UNIQUE);
-- 姓名+机构是本测试批约定的业务键；不能MIN任取多个匹配。
IF EXISTS(SELECT h.seq FROM @Cohort h JOIN dbo.caregiver c
 ON c.caregiver_name=N''M3T2030护工''+RIGHT(''00''+CONVERT(varc'+
N'har(2),h.seq),2) AND c.org_id=@OrgID
 GROUP BY h.seq HAVING COUNT(*)<>1) THROW 53203,N''M3护工业务键重复。'',1;
INSERT @Map
SELECT h.seq,c.caregiver_id,s.schedule_id FROM @Cohort h JOIN dbo.caregiver c
 ON c.caregiver_name=N''M3T2030护工''+RIGHT(''00''+CONVERT(varchar(2),h.seq),2) AND c.org_id=@OrgID
 AND c.employment_status=N''在岗'' AND c.service_area=N''阳光社区''
 JOIN dbo.caregiver_schedule s ON s.caregiver_id=c.caregiver_id AND s.schedule_status=N''开放'' AND s.max_orders>0
 AND s.start_time=DATEADD(hour,8,CONVERT(datetime2(0),DATEADD(day,h.seq-1,CONVERT(date,''20300105''))))
 AND s.end_time=DATEADD(hour,12,CONVERT(datetime2(0),DATEADD(day,h.seq-1,CONVERT(date,''20300105''))))
 WHERE EXISTS(SELECT 1 FROM dbo.caregiver_certificate x WHERE x.caregiver_id=c.caregiver_id
 AND x.service_id=@ServiceID AND x.certificate_status=N''有效'' AND x.valid_from<=''20300101'' AND x.valid_to>=''20300131'');
IF (SELECT COUNT(*) FROM @Map)<>20 THROW 53203,N''需要20组唯一护工/开放班次/覆盖计划全期的有效资质，请先完成M3 BASE。'',1;
IF EXISTS(SELECT 1 FROM @Cohort h WHERE h.is_new=0 AND NOT EXISTS(SELECT 1 FROM dbo.elder_profile e
 WHERE e.id_card_no=h.id_card_no AND e.archive_status=N''正常'' AND e.community_name=N''阳光社区''))
 THROW 53203,N''原有4位老人不属于正常阳光社区老人。'',1;

DECLARE @Result TABLE(项目 nvarchar(100),实际 bigint,预期 bigint);
INSERT @Result
SELECT N''机构总数'',COUNT_BIG(*),20 FROM dbo.service_org UNION ALL
SELECT N''本批机构'',COUNT_BIG(*),15 FROM dbo.service_org o JOIN @NewOrgs n ON o.org_name=n.org_name AND o.org_address=n.org_address UNION ALL
SELECT N''老人总数'',COUNT_BIG(*),36 FROM dbo.elder_profile UNION ALL
SELECT N''正常老人'',COUNT_BIG(*),34 FROM dbo.elder_profile WHERE archive_status=N''正常'' UNION ALL
SELECT N''本批正常老人'',COUNT_BIG(*),20 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no AND e.archive_status=N''正常'' AND e.community_name=N''阳光社区'' UNION ALL
SELECT N''本批完整评估'',COUNT_BIG(*),20 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no JOIN dbo.ability_assessment a ON a.elder_id=e.elder_id
 WHERE a.scale_type=N''ADL'' AND a.score=90 AND a.ability_level=N''能力完好'' AND a.assessor_name=N''合成评估员'' AND a.assessment_date=''20291215'' AND a.valid_until=''20301214'' UNION ALL
SELECT N''本批完整计划'',COUNT_BIG(*),20 FROM @Cohort h JOIN dbo.elder_profile e ON e.id_card_no=h.id_card_no JOIN @Map m ON m.seq=h.seq
 JOIN dbo.care_plan p ON p.elder_id=e.elder_id AND p.service_package_name=N''M3T2030照护方案-''+RIGHT(''00''+CONVERT(varchar(2),h.seq),2)
 WHERE p.start_date=''20300101'' AND p.end_date=''20300131'' AND p.plan_status=N''待生效'' AND p.service_frequency=N''每月1次'' AND p.responsible_caregiver_id=m.caregiver_id UNION ALL
SELECT N''本批明细'',COUNT_BIG(*),20 FROM dbo.care_plan_item i JOIN dbo.care_plan p ON p.plan_id=i.plan_id
 WHERE p.service_package_name LIKE N''M3T2030照护方案-%'' AND i.service_id=@ServiceID;
SELECT *,CASE WHEN 实际=预期 THEN N''PASS'' ELSE N''FAIL'' END AS result FROM @Result;
IF EXISTS(SELECT 1 FROM @Result WHERE 实际<>预期) THROW 53300,N''导入后数量或关联核验失败。'',1;
IF EXISTS(SELECT 1 FROM dbo.care_plan p JOIN dbo.care_plan q ON p.elder_id=q.elder_id AND p.plan_id<q.plan_id
 JOIN'+
N' dbo.elder_profile e ON e.elder_id=p.elder_id JOIN @Cohort h ON h.id_card_no=e.id_card_no
 WHERE p.plan_status IN(N''待生效'',N''生效'') AND q.plan_status IN(N''待生效'',N''生效'') AND p.start_date<=q.end_date AND q.start_date<=p.end_date)
 THROW 53301,N''本批老人存在重叠计划。'',1;
SELECT t.name,COUNT(c.column_id) AS columns FROM sys.tables t JOIN sys.columns c ON c.object_id=t.object_id
 WHERE t.schema_id=SCHEMA_ID(N''dbo'') GROUP BY t.name ORDER BY t.name;
SELECT name,is_disabled,is_not_trusted FROM sys.foreign_keys ORDER BY name;
SELECT OBJECT_NAME(parent_object_id) AS table_name,name,definition,is_disabled,is_not_trusted
 FROM sys.check_constraints ORDER BY table_name,name;
SELECT name,OBJECT_NAME(parent_id) AS parent_table,is_disabled FROM sys.triggers WHERE parent_class=1;
SELECT N''机构'' AS 项目,COUNT_BIG(*) AS 实际数量 FROM dbo.service_org
UNION ALL SELECT N''老人'',COUNT_BIG(*) FROM dbo.elder_profile
UNION ALL SELECT N''正常老人'',COUNT_BIG(*) FROM dbo.elder_profile WHERE archive_status=N''正常''
UNION ALL SELECT N''评估'',COUNT_BIG(*) FROM dbo.ability_assessment
UNION ALL SELECT N''计划'',COUNT_BIG(*) FROM dbo.care_plan
UNION ALL SELECT N''明细'',COUNT_BIG(*) FROM dbo.care_plan_item;
';
IF @Mode='REPEAT'
BEGIN
 SET @Post=REPLACE(@Post,N'DECLARE @TargetDatabase sysname = NULL;',N'DECLARE @TargetDatabase sysname = N'''+REPLACE(@TargetDatabase,N'''',N'''''')+N''';');
 EXEC sys.sp_executesql @Post;
END;
DECLARE @Before nvarchar(max),@After nvarchar(max);
SELECT @Before=(SELECT * FROM dbo.service_org ORDER BY org_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.elder_profile ORDER BY elder_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.ability_assessment ORDER BY assessment_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.care_plan ORDER BY plan_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.care_plan_item ORDER BY plan_item_id FOR JSON PATH,INCLUDE_NULL_VALUES);
IF @Mode='SIMULATE'
BEGIN
 BEGIN TRY
  BEGIN TRANSACTION;
  INSERT dbo.service_org(org_name,contact_person,contact_phone,org_address,service_area,org_status,remark)
  VALUES(N'M1回滚模拟-'+CONVERT(nvarchar(36),NEWID()),N'模拟联系人','00000000000',N'模拟故障地址',N'阳光社区',N'正常',N'独立故障模拟');
  THROW 53991,N'独立模拟故障；不是原始脚本完整异常覆盖。',1;
 END TRY
 BEGIN CATCH
  IF XACT_STATE()<>0 ROLLBACK;
  IF ERROR_NUMBER()<>53991 THROW;
 END CATCH;
END
ELSE
BEGIN
 DECLARE @n int=1,@sql nvarchar(max),@ExpectedError int;
 WHILE @n<=CASE WHEN @Mode='REPEAT' THEN 2 ELSE 1 END
 BEGIN
  SET @sql=CASE WHEN @Mode='ACTUAL_B2' OR (@Mode='REPEAT' AND @n=2) THEN @B2 ELSE @B1 END;
  SET @sql=REPLACE(@sql,N'DECLARE @TargetDatabase sysname = NULL;',N'DECLARE @TargetDatabase sysname = N'''+REPLACE(@TargetDatabase,N'''',N'''''')+N''';');
  SET @sql=REPLACE(@sql,N'DECLARE @AllowWrite bit = 0;',N'DECLARE @AllowWrite bit = 1;');
  SET @sql=REPLACE(@sql,N'DECLARE @ConfirmIndependentTest nvarchar(100) = N'''';',N'DECLARE @ConfirmIndependentTest nvarchar(100) = N''我确认这是独立测试库并授权本脚本写入'';');
  IF @Mode<>'REPEAT' SET @sql=REPLACE(@sql,N'DECLARE @RollbackProbe bit = 0;',N'DECLARE @RollbackProbe bit = 1;');
  SET @ExpectedError=CASE WHEN @Mode<>'REPEAT' THEN 53990 WHEN @n=1 THEN 53110 ELSE 53210 END;
  DECLARE @Caught bit=0;
  BEGIN TRY EXEC sys.sp_executesql @sql; END TRY
  BEGIN CATCH
   IF ERROR_NUMBER()<>@ExpectedError THROW;
   SET @Caught=1;
   SELECT @Mode AS 测试模式,@n AS 序号,ERROR_NUMBER() AS 实际错误号,ERROR_MESSAGE() AS 实际消息;
  END CATCH;
  IF @Caught=0 THROW 53401,N'未捕获预期异常，测试失败。',1;
  SET @n+=1;
 END;
END;
SELECT @After=(SELECT * FROM dbo.service_org ORDER BY org_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.elder_profile ORDER BY elder_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.ability_assessment ORDER BY assessment_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.care_plan ORDER BY plan_id FOR JSON PATH,INCLUDE_NULL_VALUES)+(SELECT * FROM dbo.care_plan_item ORDER BY plan_item_id FOR JSON PATH,INCLUDE_NULL_VALUES);
IF @@TRANCOUNT<>0 OR XACT_STATE()<>0 THROW 53402,N'事务未清理。',1;
IF @Before COLLATE Latin1_General_100_BIN2<>@After COLLATE Latin1_General_100_BIN2
 OR DATALENGTH(@Before)<>DATALENGTH(@After) THROW 53403,N'五张M1表全行快照发生变化。',1;
SELECT @Mode AS mode,N'PASS：捕获预期异常，M1五表全行快照一致，事务已结束' AS result;
-- 真实脚本测试仅覆盖COMMIT前注入→CATCH→ROLLBACK路径，不覆盖每条语句失败/断连/死锁/权限等。
-- 身份序列在回滚后可能留空号，SQL Server正常行为；从不重置序列。
