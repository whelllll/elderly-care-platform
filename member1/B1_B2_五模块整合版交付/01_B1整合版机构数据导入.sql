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
-- 最新五模块对象/列/约束清单：允许增加表和列，不用全库固定总数判定。
DECLARE @Cols TABLE(t sysname,c sysname,typ sysname,n int,s int,nullable bit,ident bit);
INSERT @Cols VALUES
(N'service_org',N'org_id',N'int',0,0,0,1),
(N'service_org',N'org_name',N'nvarchar',100,0,0,0),
(N'service_org',N'contact_person',N'nvarchar',50,0,0,0),
(N'service_org',N'contact_phone',N'varchar',20,0,0,0),
(N'service_org',N'org_address',N'nvarchar',200,0,0,0),
(N'service_org',N'service_area',N'nvarchar',200,0,0,0),
(N'service_org',N'org_status',N'nvarchar',10,0,0,0),
(N'service_org',N'remark',N'nvarchar',200,0,1,0),
(N'elder_profile',N'elder_id',N'int',0,0,0,1),
(N'elder_profile',N'elder_name',N'nvarchar',50,0,0,0),
(N'elder_profile',N'id_card_no',N'char',18,0,0,0),
(N'elder_profile',N'birth_date',N'date',0,0,0,0),
(N'elder_profile',N'address',N'nvarchar',200,0,0,0),
(N'elder_profile',N'community_name',N'nvarchar',50,0,0,0),
(N'elder_profile',N'guardian_name',N'nvarchar',50,0,1,0),
(N'elder_profile',N'guardian_phone',N'varchar',20,0,1,0),
(N'elder_profile',N'is_living_alone',N'bit',0,0,0,0),
(N'elder_profile',N'is_disabled',N'bit',0,0,0,0),
(N'elder_profile',N'is_low_income',N'bit',0,0,0,0),
(N'elder_profile',N'archive_status',N'nvarchar',10,0,0,0),
(N'ability_assessment',N'assessment_id',N'int',0,0,0,1),
(N'ability_assessment',N'elder_id',N'int',0,0,0,0),
(N'ability_assessment',N'scale_type',N'nvarchar',30,0,0,0),
(N'ability_assessment',N'score',N'decimal',6,2,0,0),
(N'ability_assessment',N'ability_level',N'nvarchar',20,0,0,0),
(N'ability_assessment',N'assessor_name',N'nvarchar',50,0,0,0),
(N'ability_assessment',N'assessment_date',N'date',0,0,0,0),
(N'ability_assessment',N'valid_until',N'date',0,0,0,0),
(N'care_plan',N'plan_id',N'int',0,0,0,1),
(N'care_plan',N'elder_id',N'int',0,0,0,0),
(N'care_plan',N'service_package_name',N'nvarchar',100,0,0,0),
(N'care_plan',N'service_frequency',N'nvarchar',50,0,0,0),
(N'care_plan',N'start_date',N'date',0,0,0,0),
(N'care_plan',N'end_date',N'date',0,0,0,0),
(N'care_plan',N'responsible_caregiver_id',N'int',0,0,1,0),
(N'care_plan',N'plan_status',N'nvarchar',10,0,0,0),
(N'care_plan_item',N'plan_item_id',N'int',0,0,0,1),
(N'care_plan_item',N'plan_id',N'int',0,0,0,0),
(N'care_plan_item',N'service_id',N'int',0,0,0,0),
(N'service_item',N'service_id',N'int',0,0,0,1),
(N'service_item',N'service_name',N'nvarchar',50,0,0,0),
(N'service_item',N'service_type',N'nvarchar',30,0,0,0),
(N'service_item',N'price',N'decimal',10,2,0,0),
(N'service_item',N'duration',N'int',0,0,0,0),
(N'service_item',N'description',N'nvarchar',255,0,1,0),
(N'service_item',N'status',N'nvarchar',10,0,0,0),
(N'service_item',N'charge_unit',N'nvarchar',10,0,0,0),
(N'service_item',N'is_subsidizable',N'bit',0,0,0,0),
(N'service_order',N'order_id',N'int',0,0,0,1),
(N'service_order',N'elder_id',N'int',0,0,0,0),
(N'service_order',N'service_id',N'int',0,0,0,0),
(N'service_order',N'order_time',N'datetime2',0,0,0,0),
(N'service_order',N'appointment_time',N'datetime2',0,0,0,0),
(N'service_order',N'order_status',N'nvarchar',20,0,0,0),
(N'service_order',N'total_amount',N'decimal',10,2,0,0),
(N'service_order',N'remark',N'nvarchar',255,0,1,0),
(N'service_order',N'duration_minutes',N'int',0,0,0,0),
(N'service_order',N'service_address',N'nvarchar',200,0,0,0),
(N'service_order',N'service_latitude',N'decimal',10,7,1,0),
(N'service_order',N'service_longitude',N'decimal',10,7,1,0),
(N'service_order',N'allowed_radius_m',N'int',0,0,1,0),
(N'service_order',N'order_channel',N'nvarchar',20,0,0,0),
(N'service_order',N'confirm_status',N'nvarchar',10,0,0,0),
(N'dispatch_record',N'dispatch_id',N'int',0,0,0,1),
(N'dispatch_record',N'order_id',N'int',0,0,0,0),
(N'dispatch_record',N'caregiver_id',N'int',0,0,0,0),
(N'dispatch_record',N'dispatch_time',N'datetime2',0,0,0,0),
(N'dispatch_record',N'accept_time',N'datetime2',0,0,1,0),
(N'dispatch_record',N'dispatch_status',N'nvarchar',20,0,0,0),
(N'dispatch_record',N'remark',N'nvarchar',255,0,1,0),
(N'dispatch_record',N'schedule_id',N'int',0,0,0,0),
(N'dispatch_record',N'reassign_reason',N'nvarchar',200,0,1,0),
(N'dispatch_record',N'service_record',N'nvarchar',500,0,1,0),
(N'caregiver',N'caregiver_id',N'int',0,0,0,1),
(N'caregiver',N'caregiver_name',N'nvarchar',50,0,0,0),
(N'caregiver',N'org_id',N'int',0,0,0,0),
(N'caregiver',N'phone',N'varchar',20,0,0,0),
(N'caregiver',N'service_area',N'nvarchar',200,0,0,0),
(N'caregiver',N'employment_status',N'nvarchar',10,0,0,0),
(N'caregiver_certificate',N'certificate_id',N'int',0,0,0,1),
(N'caregiver_certificate',N'caregiver_id',N'int',0,0,0,0),
(N'caregiver_certificate',N'certificate_no',N'nvarchar',50,0,0,0),
(N'caregiver_certificate',N'certificate_type',N'nvarchar',50,0,0,0),
(N'caregiver_certificate',N'service_id',N'int',0,0,0,0),
(N'caregiver_certificate',N'qualification_level',N'nvarchar',30,0,0,0),
(N'caregiver_certificate',N'valid_from',N'date',0,0,0,0),
(N'caregiver_certificate',N'valid_to',N'date',0,0,0,0),
(N'caregiver_certificate',N'certificate_status',N'nvarchar',10,0,0,0),
(N'caregiver_schedule',N'schedule_id',N'int',0,0,0,1),
(N'caregiver_schedule',N'caregiver_id',N'int',0,0,0,0),
(N'caregiver_schedule',N'start_time',N'datetime2',0,0,0,0),
(N'caregiver_schedule',N'end_time',N'datetime2',0,0,0,0),
(N'caregiver_schedule',N'max_orders',N'int',0,0,0,0),
(N'caregiver_schedule',N'schedule_status',N'nvarchar',10,0,0,0),
(N'work_record',N'work_id',N'int',0,0,0,1),
(N'work_record',N'schedule_id',N'int',0,0,0,0),
(N'work_record',N'dispatch_id',N'int',0,0,0,0),
(N'work_record',N'check_in_time',N'datetime2',0,0,0,0),
(N'work_record',N'check_out_time',N'datetime2',0,0,1,0),
(N'work_record',N'check_in_location',N'nvarchar',200,0,1,0),
(N'work_record',N'check_out_location',N'nvarchar',200,0,1,0),
(N'work_record',N'fence_result',N'nvarchar',10,0,0,0),
(N'work_record',N'effective_minutes',N'int',0,0,1,0),
(N'work_record',N'review_status',N'nvarchar',10,0,0,0),
(N'work_record',N'review_note',N'nvarchar',255,0,1,0),
(N'sys_user',N'user_id',N'int',0,0,0,1),
(N'sys_user',N'username',N'nvarchar',50,0,0,0),
(N'sys_user',N'password_hash',N'varchar',256,0,0,0),
(N'sys_user',N'password_salt',N'varchar',64,0,0,0),
(N'sys_user',N'real_name',N'nvarchar',50,0,0,0),
(N'sys_user',N'phone',N'varchar',20,0,1,0),
(N'sys_user',N'email',N'varchar',100,0,1,0),
(N'sys_user',N'role_code',N'nvarchar',30,0,0,0),
(N'sys_user',N'org_id',N'int',0,0,1,0),
(N'sys_user',N'elder_id',N'int',0,0,1,0),
(N'sys_user',N'caregiver_id',N'int',0,0,1,0),
(N'sys_user',N'user_status',N'nvarchar',10,0,0,0),
(N'sys_user',N'login_fail_count',N'int',0,0,0,0),
(N'sys_user',N'lock_until',N'datetime2',0,0,1,0),
(N'sys_user',N'last_login_time',N'datetime2',0,0,1,0),
(N'sys_user',N'pwd_update_time',N'datetime2',0,0,1,0),
(N'sys_user',N'created_at',N'datetime2',0,0,0,0),
(N'sys_user',N'updated_at',N'datetime2',0,0,0,0),
(N'monitor_device',N'device_id',N'int',0,0,0,1),
(N'monitor_device',N'elder_id',N'int',0,0,0,0),
(N'monitor_device',N'device_type',N'nvarchar',20,0,0,0),
(N'monitor_device',N'install_position',N'nvarchar',100,0,1,0),
(N'monitor_device',N'bind_time',N'datetime2',0,0,0,0),
(N'monitor_device',N'unbind_time',N'datetime2',0,0,1,0),
(N'monitor_device',N'device_status',N'nvarchar',10,0,0,0),
(N'monitor_device',N'device_sn',N'nvarchar',50,0,0,0),
(N'monitor_device',N'created_at',N'datetime2',0,0,0,0),
(N'monitor_device',N'updated_at',N'datetime2',0,0,0,0),
(N'vital_sign',N'vital_id',N'int',0,0,0,1),
(N'vital_sign',N'device_id',N'int',0,0,0,0),
(N'vital_sign',N'elder_id',N'int',0,0,0,0),
(N'vital_sign',N'collect_time',N'datetime2',0,0,0,0),
(N'vital_sign',N'indicator_type',N'nvarchar',20,0,0,0),
(N'vital_sign',N'indicator_value',N'nvarchar',30,0,0,0),
(N'vital_sign',N'is_abnormal',N'bit',0,0,0,0),
(N'vital_sign',N'data_source',N'nvarchar',20,0,0,0),
(N'vital_sign',N'created_at',N'datetime2',0,0,0,0),
(N'emergency_event',N'event_id',N'int',0,0,0,1),
(N'emergency_event',N'elder_id',N'int',0,0,0,0),
(N'emergency_event',N'trigger_source',N'nvarchar',20,0,0,0),
(N'emergency_event',N'event_level',N'nvarchar',10,0,0,0),
(N'emergency_event',N'happen_time',N'datetime2',0,0,0,0),
(N'emergency_event',N'response_deadline',N'datetime2',0,0,0,0),
(N'emergency_event',N'responder_id',N'int',0,0,1,0),
(N'emergency_event',N'arrive_time',N'datetime2',0,0,1,0),
(N'emergency_event',N'event_status',N'nvarchar',10,0,0,0),
(N'emergency_event',N'dispose_result',N'nvarchar',255,0,1,0),
(N'emergency_event',N'close_time',N'datetime2',0,0,1,0),
(N'emergency_event',N'created_at',N'datetime2',0,0,0,0),
(N'emergency_event',N'updated_at',N'datetime2',0,0,0,0),
(N'subsidy_policy',N'policy_id',N'int',0,0,0,1),
(N'subsidy_policy',N'policy_name',N'nvarchar',100,0,0,0),
(N'subsidy_policy',N'district_code',N'nvarchar',12,0,0,0),
(N'subsidy_policy',N'target_category',N'nvarchar',10,0,0,0),
(N'subsidy_policy',N'service_item_id',N'int',0,0,0,0),
(N'subsidy_policy',N'care_level',N'nvarchar',10,0,1,0),
(N'subsidy_policy',N'subsidy_mode',N'nvarchar',10,0,0,0),
(N'subsidy_policy',N'subsidy_standard',N'decimal',10,2,0,0),
(N'subsidy_policy',N'subsidy_ratio',N'decimal',5,4,1,0),
(N'subsidy_policy',N'per_capita_limit',N'decimal',10,2,1,0),
(N'subsidy_policy',N'settle_cycle',N'char',6,0,0,0),
(N'subsidy_policy',N'effective_date',N'date',0,0,0,0),
(N'subsidy_policy',N'expire_date',N'date',0,0,1,0),
(N'subsidy_policy',N'doc_no',N'nvarchar',50,0,1,0),
(N'subsidy_policy',N'policy_status',N'nvarchar',8,0,0,0),
(N'subsidy_policy',N'create_time',N'datetime2',0,0,0,0),
(N'subsidy_policy',N'remark',N'nvarchar',200,0,1,0),
(N'subsidy_application',N'application_id',N'int',0,0,0,1),
(N'subsidy_application',N'elder_id',N'int',0,0,0,0),
(N'subsidy_application',N'policy_id',N'int',0,0,0,0),
(N'subsidy_application',N'settle_cycle',N'char',7,0,0,0),
(N'subsidy_application',N'application_amount',N'decimal',10,2,0,0),
(N'subsidy_application',N'self_pay_amount',N'decimal',10,2,0,0),
(N'subsidy_application',N'order_count',N'int',0,0,0,0),
(N'subsidy_application',N'total_hours',N'decimal',8,2,0,0),
(N'subsidy_application',N'apply_type',N'nvarchar',8,0,0,0),
(N'subsidy_application',N'audit_status',N'nvarchar',12,0,0,0),
(N'subsidy_application',N'current_auditor_id',N'int',0,0,1,0),
(N'subsidy_application',N'audit_finish_time',N'datetime2',0,0,1,0),
(N'subsidy_application',N'pay_status',N'nvarchar',8,0,0,0),
(N'subsidy_application',N'pay_time',N'datetime2',0,0,1,0),
(N'subsidy_application',N'pay_voucher_no',N'nvarchar',40,0,1,0),
(N'subsidy_application',N'create_by',N'nvarchar',20,0,0,0),
(N'subsidy_application',N'create_time',N'datetime2',0,0,0,0),
(N'subsidy_application',N'remark',N'nvarchar',200,0,1,0),
(N'subsidy_application_item',N'item_id',N'int',0,0,0,1),
(N'subsidy_application_item',N'application_id',N'int',0,0,0,0),
(N'subsidy_application_item',N'order_id',N'int',0,0,0,0),
(N'subsidy_application_item',N'work_id',N'int',0,0,1,0),
(N'subsidy_application_item',N'service_amount',N'decimal',10,2,0,0),
(N'subsidy_application_item',N'subsidy_amount',N'decimal',10,2,0,0),
(N'subsidy_application_item',N'self_pay_amount',N'decimal',10,2,0,0),
(N'subsidy_application_item',N'valid_hours',N'decimal',6,2,1,0),
(N'subsidy_application_item',N'verify_result',N'nvarchar',8,0,0,0),
(N'subsidy_application_item',N'remark',N'nvarchar',200,0,1,0),
(N'subsidy_audit_log',N'audit_id',N'int',0,0,0,1),
(N'subsidy_audit_log',N'application_id',N'int',0,0,0,0),
(N'subsidy_audit_log',N'audit_node',N'nvarchar',10,0,0,0),
(N'subsidy_audit_log',N'auditor_id',N'int',0,0,0,0),
(N'subsidy_audit_log',N'auditor_org',N'nvarchar',60,0,0,0),
(N'subsidy_audit_log',N'audit_action',N'nvarchar',10,0,0,0),
(N'subsidy_audit_log',N'audit_opinion',N'nvarchar',200,0,1,0),
(N'subsidy_audit_log',N'before_status',N'nvarchar',12,0,1,0),
(N'subsidy_audit_log',N'after_status',N'nvarchar',12,0,0,0),
(N'subsidy_audit_log',N'audit_time',N'datetime2',0,0,0,0),
(N'subsidy_audit_log',N'attach_url',N'nvarchar',200,0,1,0),
(N'subsidy_audit_log',N'client_ip',N'varchar',45,0,1,0),
(N'quality_inspection',N'inspection_id',N'int',0,0,0,1),
(N'quality_inspection',N'object_type',N'nvarchar',6,0,0,0),
(N'quality_inspection',N'order_id',N'int',0,0,1,0),
(N'quality_inspection',N'caregiver_id',N'int',0,0,1,0),
(N'quality_inspection',N'inspect_method',N'nvarchar',10,0,0,0),
(N'quality_inspection',N'inspect_source',N'nvarchar',10,0,1,0),
(N'quality_inspection',N'inspect_time',N'datetime2',0,0,0,0),
(N'quality_inspection',N'inspector_id',N'int',0,0,0,0),
(N'quality_inspection',N'inspector_org',N'nvarchar',60,0,0,0),
(N'quality_inspection',N'score',N'decimal',4,1,1,0),
(N'quality_inspection',N'authenticity',N'nvarchar',8,0,1,0),
(N'quality_inspection',N'problem_tags',N'nvarchar',100,0,1,0),
(N'quality_inspection',N'inspect_result',N'nvarchar',8,0,0,0),
(N'quality_inspection',N'rectify_flag',N'char',1,0,0,0),
(N'quality_inspection',N'rectify_deadline',N'date',0,0,1,0),
(N'quality_inspection',N'inspect_status',N'nvarchar',8,0,0,0),
(N'quality_inspection',N'remark',N'nvarchar',200,0,1,0),
(N'rectification',N'rectify_id',N'int',0,0,0,1),
(N'rectification',N'inspection_id',N'int',0,0,0,0),
(N'rectification',N'caregiver_id',N'int',0,0,1,0),
(N'rectification',N'org_id',N'int',0,0,0,0),
(N'rectification',N'rectify_scope',N'nvarchar',4,0,0,0),
(N'rectification',N'problem_desc',N'nvarchar',200,0,0,0),
(N'rectification',N'rectify_requirement',N'nvarchar',200,0,0,0),
(N'rectification',N'rectify_deadline',N'date',0,0,0,0),
(N'rectification',N'rectify_status',N'nvarchar',10,0,0,0),
(N'rectification',N'submit_time',N'datetime2',0,0,1,0),
(N'rectification',N'review_time',N'datetime2',0,0,1,0),
(N'rectification',N'reviewer_id',N'int',0,0,1,0),
(N'rectification',N'review_result',N'nvarchar',8,0,1,0),
(N'rectification',N'restrict_flag',N'char',1,0,0,0),
(N'rectification',N'release_time',N'datetime2',0,0,1,0),
(N'rectification',N'remark',N'nvarchar',200,0,1,0),
(N'rectification_review_log',N'review_log_id',N'int',0,0,0,1),
(N'rectification_review_log',N'rectify_id',N'int',0,0,0,0),
(N'rectification_review_log',N'review_seq',N'int',0,0,0,0),
(N'rectification_review_log',N'review_result',N'nvarchar',6,0,0,0),
(N'rectification_review_log',N'reviewer_id',N'int',0,0,1,0),
(N'rectification_review_log',N'review_time',N'datetime2',0,0,0,0),
(N'rectification_review_log',N'remark',N'nvarchar',200,0,1,0),
(N'rectification_review_log',N'logged_at',N'datetime2',0,0,0,0);
IF EXISTS(SELECT 1 FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N'dbo.'+v.t,N'U') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N'nvarchar',N'varchar',N'char') AND c.max_length<>v.n*CASE WHEN v.typ=N'nvarchar' THEN 2 ELSE 1 END)
 OR (v.typ=N'decimal' AND (c.precision<>v.n OR c.scale<>v.s)))
BEGIN
 SELECT v.*,c.max_length,c.precision,c.scale FROM @Cols v LEFT JOIN sys.columns c
 ON c.object_id=OBJECT_ID(N'dbo.'+v.t,N'U') AND c.name=v.c
 WHERE c.column_id IS NULL OR TYPE_NAME(c.system_type_id)<>v.typ OR c.is_nullable<>v.nullable OR c.is_identity<>v.ident
 OR (v.typ IN(N'nvarchar',N'varchar',N'char') AND c.max_length<>v.n*CASE WHEN v.typ=N'nvarchar' THEN 2 ELSE 1 END)
 OR (v.typ=N'decimal' AND (c.precision<>v.n OR c.scale<>v.s));
 THROW 53001,N'最新DDL列缺失或类型不符；不得用模拟父表替代正式DDL。',1;
END;
DECLARE @Checks TABLE(t sysname,n sysname);
INSERT @Checks VALUES
(N'ability_assessment',N'CK_ability_assessment_level'),
(N'ability_assessment',N'CK_ability_assessment_scale_type'),
(N'ability_assessment',N'CK_ability_assessment_score'),
(N'ability_assessment',N'CK_ability_assessment_valid_date'),
(N'care_plan',N'CK_care_plan_date'),
(N'care_plan',N'CK_care_plan_status'),
(N'caregiver',N'CK_M3_caregiver_employment_status_enum'),
(N'caregiver_certificate',N'CK_M3_caregiver_certificate_certificate_status_enum'),
(N'caregiver_certificate',N'CK_M3_caregiver_certificate_valid_dates'),
(N'caregiver_schedule',N'CK_M3_caregiver_schedule_positive_capacity'),
(N'caregiver_schedule',N'CK_M3_caregiver_schedule_schedule_status_enum'),
(N'caregiver_schedule',N'CK_M3_caregiver_schedule_time_range'),
(N'dispatch_record',N'CK_M2_dispatch_accept'),
(N'dispatch_record',N'CK_M2_dispatch_status'),
(N'elder_profile',N'CK_elder_profile_archive_status'),
(N'elder_profile',N'CK_elder_profile_is_disabled'),
(N'elder_profile',N'CK_elder_profile_is_living_alone'),
(N'elder_profile',N'CK_elder_profile_is_low_income'),
(N'emergency_event',N'CK_emergency_event_closed'),
(N'emergency_event',N'CK_emergency_event_deadline'),
(N'emergency_event',N'CK_emergency_event_level'),
(N'emergency_event',N'CK_emergency_event_misreport'),
(N'emergency_event',N'CK_emergency_event_responder'),
(N'emergency_event',N'CK_emergency_event_source'),
(N'emergency_event',N'CK_emergency_event_status'),
(N'emergency_event',N'CK_emergency_event_time'),
(N'monitor_device',N'CK_monitor_device_retired'),
(N'monitor_device',N'CK_monitor_device_status'),
(N'monitor_device',N'CK_monitor_device_type'),
(N'monitor_device',N'CK_monitor_device_unbind'),
(N'quality_inspection',N'CK_M5_insp_auth'),
(N'quality_inspection',N'CK_M5_insp_deadline'),
(N'quality_inspection',N'CK_M5_insp_method'),
(N'quality_inspection',N'CK_M5_insp_object'),
(N'quality_inspection',N'CK_M5_insp_object_exclusive'),
(N'quality_inspection',N'CK_M5_insp_rectify'),
(N'quality_inspection',N'CK_M5_insp_result'),
(N'quality_inspection',N'CK_M5_insp_score'),
(N'quality_inspection',N'CK_M5_insp_source'),
(N'quality_inspection',N'CK_M5_insp_status'),
(N'rectification',N'CK_M5_rect_pass'),
(N'rectification',N'CK_M5_rect_release'),
(N'rectification',N'CK_M5_rect_restrict'),
(N'rectification',N'CK_M5_rect_result'),
(N'rectification',N'CK_M5_rect_scope'),
(N'rectification',N'CK_M5_rect_scope_target'),
(N'rectification',N'CK_M5_rect_status'),
(N'rectification',N'CK_M5_rect_submit'),
(N'rectification_review_log',N'CK_M5_rlog_result'),
(N'rectification_review_log',N'CK_M5_rlog_seq'),
(N'service_item',N'CK_M2_item_charge_unit'),
(N'service_item',N'CK_M2_item_duration'),
(N'service_item',N'CK_M2_item_price'),
(N'service_item',N'CK_M2_item_status'),
(N'service_item',N'CK_M2_item_type'),
(N'service_order',N'CK_M2_order_address'),
(N'service_order',N'CK_M2_order_amount'),
(N'service_order',N'CK_M2_order_channel'),
(N'service_order',N'CK_M2_order_complete_confirm'),
(N'service_order',N'CK_M2_order_confirm'),
(N'service_order',N'CK_M2_order_duration'),
(N'service_order',N'CK_M2_order_fence'),
(N'service_order',N'CK_M2_order_status'),
(N'service_order',N'CK_M2_order_time'),
(N'service_org',N'CK_service_org_org_status'),
(N'subsidy_application',N'CK_M5_app_amount'),
(N'subsidy_application',N'CK_M5_app_audit'),
(N'subsidy_application',N'CK_M5_app_audit_time'),
(N'subsidy_application',N'CK_M5_app_cycle'),
(N'subsidy_application',N'CK_M5_app_hours'),
(N'subsidy_application',N'CK_M5_app_ordercnt'),
(N'subsidy_application',N'CK_M5_app_pay'),
(N'subsidy_application',N'CK_M5_app_pay_time'),
(N'subsidy_application',N'CK_M5_app_selfpay'),
(N'subsidy_application',N'CK_M5_app_type'),
(N'subsidy_application_item',N'CK_M5_item_hours'),
(N'subsidy_application_item',N'CK_M5_item_reconcile'),
(N'subsidy_application_item',N'CK_M5_item_selfpay'),
(N'subsidy_application_item',N'CK_M5_item_service'),
(N'subsidy_application_item',N'CK_M5_item_subsidy'),
(N'subsidy_application_item',N'CK_M5_item_verify'),
(N'subsidy_audit_log',N'CK_M5_audit_action'),
(N'subsidy_audit_log',N'CK_M5_audit_node'),
(N'subsidy_audit_log',N'CK_M5_audit_opinion'),
(N'subsidy_audit_log',N'CK_M5_audit_status'),
(N'subsidy_policy',N'CK_M5_policy_care_level'),
(N'subsidy_policy',N'CK_M5_policy_cycle'),
(N'subsidy_policy',N'CK_M5_policy_date'),
(N'subsidy_policy',N'CK_M5_policy_limit'),
(N'subsidy_policy',N'CK_M5_policy_mode'),
(N'subsidy_policy',N'CK_M5_policy_no_ratio'),
(N'subsidy_policy',N'CK_M5_policy_ratio'),
(N'subsidy_policy',N'CK_M5_policy_ratio_required'),
(N'subsidy_policy',N'CK_M5_policy_standard'),
(N'subsidy_policy',N'CK_M5_policy_status'),
(N'subsidy_policy',N'CK_M5_policy_target'),
(N'sys_user',N'CK_user_fail_count'),
(N'sys_user',N'CK_user_lock'),
(N'sys_user',N'CK_user_role'),
(N'sys_user',N'CK_user_role_identity'),
(N'sys_user',N'CK_user_status'),
(N'vital_sign',N'CK_vital_sign_fall'),
(N'vital_sign',N'CK_vital_sign_source'),
(N'vital_sign',N'CK_vital_sign_type'),
(N'vital_sign',N'CK_vital_sign_value'),
(N'work_record',N'CK_M3_work_record_abnormal_note'),
(N'work_record',N'CK_M3_work_record_checkout'),
(N'work_record',N'CK_M3_work_record_checkout_location'),
(N'work_record',N'CK_M3_work_record_fence_result_enum'),
(N'work_record',N'CK_M3_work_record_minutes'),
(N'work_record',N'CK_M3_work_record_review_ready'),
(N'work_record',N'CK_M3_work_record_review_status_enum');
IF EXISTS(SELECT 1 FROM @Checks v WHERE NOT EXISTS(SELECT 1 FROM sys.check_constraints c
 WHERE c.parent_object_id=OBJECT_ID(N'dbo.'+v.t) AND c.name=v.n AND c.is_disabled=0 AND c.is_not_trusted=0))
 THROW 53001,N'最新CHECK约束缺失、禁用或不可信。',1;
IF EXISTS(SELECT 1 FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1)
 OR EXISTS(SELECT 1 FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1)
 THROW 53001,N'存在禁用或不可信约束，先由负责成员处理。',1;
-- 关键外键按表和列语义验证，不依赖跨模块同义外键的名称。
DECLARE @FK TABLE(ct sysname,cc sysname,pt sysname,pc sysname);
INSERT @FK VALUES
(N'ability_assessment',N'elder_id',N'elder_profile',N'elder_id'),
(N'care_plan',N'elder_id',N'elder_profile',N'elder_id'),
(N'care_plan',N'responsible_caregiver_id',N'caregiver',N'caregiver_id'),
(N'care_plan_item',N'plan_id',N'care_plan',N'plan_id'),
(N'care_plan_item',N'service_id',N'service_item',N'service_id'),
(N'caregiver',N'org_id',N'service_org',N'org_id'),
(N'caregiver_certificate',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'caregiver_certificate',N'service_id',N'service_item',N'service_id'),
(N'caregiver_schedule',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'work_record',N'dispatch_id',N'dispatch_record',N'dispatch_id'),
(N'dispatch_record',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'dispatch_record',N'schedule_id',N'caregiver_schedule',N'schedule_id'),
(N'service_order',N'elder_id',N'elder_profile',N'elder_id'),
(N'service_order',N'service_id',N'service_item',N'service_id'),
(N'rectification_review_log',N'rectify_id',N'rectification',N'rectify_id'),
(N'rectification_review_log',N'reviewer_id',N'sys_user',N'user_id');
INSERT @FK VALUES
(N'ability_assessment',N'elder_id',N'elder_profile',N'elder_id'),
(N'care_plan',N'elder_id',N'elder_profile',N'elder_id'),
(N'care_plan_item',N'plan_id',N'care_plan',N'plan_id'),
(N'caregiver_certificate',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'caregiver_schedule',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'dispatch_record',N'order_id',N'service_order',N'order_id'),
(N'emergency_event',N'elder_id',N'elder_profile',N'elder_id'),
(N'emergency_event',N'responder_id',N'sys_user',N'user_id'),
(N'monitor_device',N'elder_id',N'elder_profile',N'elder_id'),
(N'quality_inspection',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'quality_inspection',N'inspector_id',N'sys_user',N'user_id'),
(N'quality_inspection',N'order_id',N'service_order',N'order_id'),
(N'rectification',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'rectification',N'inspection_id',N'quality_inspection',N'inspection_id'),
(N'rectification',N'org_id',N'service_org',N'org_id'),
(N'rectification',N'reviewer_id',N'sys_user',N'user_id'),
(N'rectification_review_log',N'rectify_id',N'rectification',N'rectify_id'),
(N'rectification_review_log',N'reviewer_id',N'sys_user',N'user_id'),
(N'service_order',N'service_id',N'service_item',N'service_id'),
(N'subsidy_application',N'current_auditor_id',N'sys_user',N'user_id'),
(N'subsidy_application',N'elder_id',N'elder_profile',N'elder_id'),
(N'subsidy_application',N'policy_id',N'subsidy_policy',N'policy_id'),
(N'subsidy_application_item',N'application_id',N'subsidy_application',N'application_id'),
(N'subsidy_application_item',N'order_id',N'service_order',N'order_id'),
(N'subsidy_application_item',N'work_id',N'work_record',N'work_id'),
(N'subsidy_audit_log',N'application_id',N'subsidy_application',N'application_id'),
(N'subsidy_audit_log',N'auditor_id',N'sys_user',N'user_id'),
(N'subsidy_policy',N'service_item_id',N'service_item',N'service_id'),
(N'sys_user',N'caregiver_id',N'caregiver',N'caregiver_id'),
(N'sys_user',N'elder_id',N'elder_profile',N'elder_id'),
(N'sys_user',N'org_id',N'service_org',N'org_id'),
(N'vital_sign',N'device_id',N'monitor_device',N'device_id'),
(N'vital_sign',N'elder_id',N'elder_profile',N'elder_id'),
(N'work_record',N'schedule_id',N'caregiver_schedule',N'schedule_id');
IF EXISTS(SELECT 1 FROM @FK v WHERE NOT EXISTS(
 SELECT 1 FROM sys.foreign_keys f JOIN sys.foreign_key_columns k ON k.constraint_object_id=f.object_id
 WHERE f.parent_object_id=OBJECT_ID(N'dbo.'+v.ct) AND f.referenced_object_id=OBJECT_ID(N'dbo.'+v.pt)
 AND COL_NAME(k.parent_object_id,k.parent_column_id)=v.cc AND COL_NAME(k.referenced_object_id,k.referenced_column_id)=v.pc
 AND f.is_disabled=0 AND f.is_not_trusted=0 AND f.delete_referential_action=0
 AND (SELECT COUNT(*) FROM sys.foreign_key_columns q WHERE q.constraint_object_id=f.object_id)=1))
 THROW 53001,N'关键跨模块/内部外键缺失或不可信；先完成结构部署。',1;
IF NOT EXISTS(SELECT 1 FROM sys.triggers WHERE parent_id=OBJECT_ID(N'dbo.caregiver_schedule') AND name=N'TR_M3_Schedule_NoOverlap' AND is_disabled=0)
 THROW 53001,N'请先部署M3的08排班不重叠触发器。',1;

DECLARE @Keys TABLE(t sysname,n sysname);
INSERT @Keys VALUES
(N'ability_assessment',N'PK_ability_assessment'),
(N'care_plan',N'PK_care_plan'),
(N'care_plan_item',N'PK_care_plan_item'),
(N'care_plan_item',N'UQ_care_plan_item_plan_service'),
(N'caregiver',N'PK_M3_caregiver'),
(N'caregiver_certificate',N'PK_M3_caregiver_certificate'),
(N'caregiver_certificate',N'UQ_M3_certificate_caregiver_no'),
(N'caregiver_schedule',N'PK_M3_caregiver_schedule'),
(N'dispatch_record',N'PK_M2_dispatch_record'),
(N'elder_profile',N'PK_elder_profile'),
(N'elder_profile',N'UQ_elder_profile_id_card_no'),
(N'emergency_event',N'PK_emergency_event'),
(N'monitor_device',N'PK_monitor_device'),
(N'monitor_device',N'UQ_monitor_device_sn_bind'),
(N'quality_inspection',N'PK_M5_quality_inspection'),
(N'rectification',N'PK_M5_rectification'),
(N'rectification_review_log',N'PK_M5_rect_review_log'),
(N'rectification_review_log',N'UQ_M5_rlog_rect_seq'),
(N'service_item',N'PK_M2_service_item'),
(N'service_item',N'UQ_M2_item_name_type'),
(N'service_order',N'PK_M2_service_order'),
(N'service_org',N'PK_service_org'),
(N'service_org',N'UQ_service_org_name_address'),
(N'subsidy_application',N'PK_M5_subsidy_application'),
(N'subsidy_application',N'UQ_M5_app_once'),
(N'subsidy_application_item',N'PK_M5_subsidy_application_item'),
(N'subsidy_application_item',N'UQ_M5_item_order'),
(N'subsidy_audit_log',N'PK_M5_subsidy_audit_log'),
(N'subsidy_policy',N'PK_M5_subsidy_policy'),
(N'sys_user',N'PK_sys_user'),
(N'sys_user',N'UQ_user_username'),
(N'vital_sign',N'PK_vital_sign'),
(N'work_record',N'PK_M3_work_record'),
(N'work_record',N'UQ_M3_work_dispatch');
IF EXISTS(SELECT 1 FROM @Keys v WHERE NOT EXISTS(SELECT 1 FROM sys.key_constraints k JOIN sys.indexes i
 ON i.object_id=k.parent_object_id AND i.index_id=k.unique_index_id
 WHERE k.parent_object_id=OBJECT_ID(N'dbo.'+v.t) AND k.name=v.n AND i.is_disabled=0))
 THROW 53001,N'正式DDL主键或唯一约束缺失。',1;
IF ISNULL(COLUMNPROPERTY(OBJECT_ID(N'dbo.quality_inspection'),N'score_level','IsComputed'),0)<>1
 THROW 53001,N'M5评分等级计算列不符。',1;
IF EXISTS(SELECT 1 FROM sys.extended_properties WHERE class=0 AND name IN(N'M2_fixture_v1',N'M2_fixture_v3',N'M2_fixture_m5_contract'))
 THROW 53001,N'禁止在M2模拟夹具库整合。',1;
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
    N'M3T2030联调机构'
        + RIGHT('00' + CONVERT(VARCHAR(2), n), 2),

    N'合成联系人',

    '00000000000',

    N'阳光社区联调路'
        + RIGHT('00' + CONVERT(VARCHAR(2), n), 2)
        + N'号',

    N'阳光社区',

    N'正常',

    N'第二批合成机构；非真实机构'

FROM N;

BEGIN TRY
 IF @AllowWrite=1
 BEGIN
  BEGIN TRANSACTION;
  DECLARE @lr int,@locked bigint;
  EXEC @lr=sys.sp_getapplock @Resource=N'M1.B1B2.Integration',@LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
  IF @lr<0 THROW 53002,N'未获得导入锁。',1;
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
 THROW 53111,N'机构业务键存在重复，拒绝写入。',1;
IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address
 WHERE o.org_status<>n.org_status OR o.service_area<>n.service_area OR o.contact_person<>n.contact_person
 OR o.contact_phone<>n.contact_phone OR ISNULL(o.remark,N'')<>ISNULL(n.remark,N''))
 THROW 53111,N'本批已有机构内容冲突，不覆盖。',1;

 IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address)
  THROW 53110,N'B1批次已有数据，拒绝重复或部分续写；本次新增0。',1;
 IF (SELECT COUNT(*) FROM dbo.service_org)<>5 THROW 53112,N'B1规定基线为5家机构；不同基线先人工核对。',1;
 IF @AllowWrite=0 BEGIN SELECT N'B1只读预检通过' AS result,15 AS planned_insert; RETURN; END;
 INSERT dbo.service_org(org_name,contact_person,contact_phone,org_address,service_area,org_status,remark)
 SELECT org_name,contact_person,contact_phone,org_address,service_area,org_status,remark FROM @NewOrgs;
 IF @@ROWCOUNT<>15 OR (SELECT COUNT(*) FROM dbo.service_org)<>20 THROW 53113,N'B1新增或总数不符。',1;
IF EXISTS(SELECT n.org_name,n.org_address FROM @NewOrgs n JOIN dbo.service_org o
 ON o.org_name=n.org_name AND o.org_address=n.org_address GROUP BY n.org_name,n.org_address HAVING COUNT(*)<>1)
 THROW 53111,N'机构业务键存在重复，拒绝写入。',1;
IF EXISTS(SELECT 1 FROM @NewOrgs n JOIN dbo.service_org o ON o.org_name=n.org_name AND o.org_address=n.org_address
 WHERE o.org_status<>n.org_status OR o.service_area<>n.service_area OR o.contact_person<>n.contact_person
 OR o.contact_phone<>n.contact_phone OR ISNULL(o.remark,N'')<>ISNULL(n.remark,N''))
 THROW 53111,N'本批已有机构内容冲突，不覆盖。',1;
 IF @RollbackProbe=1 THROW 53990,N'真实导入脚本COMMIT前故障注入。',1;
 COMMIT TRANSACTION;
 SELECT N'写入完成；请运行03核验' AS result;
END TRY
BEGIN CATCH
 IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
 THROW;
END CATCH;
