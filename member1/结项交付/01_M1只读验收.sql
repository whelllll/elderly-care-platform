/* SSMS 普通查询模式。确认 SSMS 已选中组长发布的独立测试库后整文件执行。 */
SET NOCOUNT ON;
DECLARE @TargetDatabase sysname = N'M1_Integration_Test_ElderCare';
IF DB_NAME() <> @TargetDatabase OR DB_NAME() NOT LIKE N'M1[_]Integration[_]Test[_]%'
    THROW 53400, N'当前查询窗口不是本次指定的独立测试库。', 1;

SELECT CONVERT(nvarchar(128), SERVERPROPERTY('ServerName')) AS instance_name,
       DB_NAME() AS database_name, SYSDATETIME() AS checked_at,
       CONVERT(nvarchar(128), SERVERPROPERTY('ProductVersion')) AS engine_version;

WITH Counts AS (
    SELECT N'elder_profile' AS table_name, COUNT_BIG(*) AS row_count FROM dbo.elder_profile
    UNION ALL SELECT N'ability_assessment', COUNT_BIG(*) FROM dbo.ability_assessment
    UNION ALL SELECT N'care_plan', COUNT_BIG(*) FROM dbo.care_plan
    UNION ALL SELECT N'care_plan_item', COUNT_BIG(*) FROM dbo.care_plan_item
    UNION ALL SELECT N'service_org', COUNT_BIG(*) FROM dbo.service_org
)
SELECT table_name, row_count, CASE WHEN row_count >= 20 THEN N'达标' ELSE N'待补齐' END AS rows_check
FROM Counts ORDER BY table_name;

-- 按当前业务状态留档，便于区分 B1/B2 验收快照与后续授权联调增量。
SELECT archive_status, COUNT_BIG(*) AS row_count
FROM dbo.elder_profile GROUP BY archive_status ORDER BY archive_status;

SELECT COUNT_BIG(*) AS b3_account_count FROM dbo.sys_user;

-- 实际结构与 DDL 快照核对，保留 FK 受信任状态和删除行为。
SELECT s.name AS schema_name, t.name AS table_name, COUNT(c.column_id) AS field_count
FROM sys.tables AS t JOIN sys.schemas AS s ON t.schema_id = s.schema_id
JOIN sys.columns AS c ON c.object_id = t.object_id
WHERE s.name = N'dbo' AND t.is_ms_shipped = 0
GROUP BY s.name, t.name ORDER BY t.name;

SELECT fk.name AS foreign_key_name, OBJECT_NAME(fk.parent_object_id) AS child_table,
       COL_NAME(fc.parent_object_id, fc.parent_column_id) AS child_column,
       OBJECT_NAME(fk.referenced_object_id) AS parent_table,
       COL_NAME(fc.referenced_object_id, fc.referenced_column_id) AS parent_column,
       fk.is_disabled, fk.is_not_trusted, fk.delete_referential_action_desc
FROM sys.foreign_keys AS fk JOIN sys.foreign_key_columns AS fc ON fc.constraint_object_id = fk.object_id
WHERE SCHEMA_NAME(fk.schema_id) = N'dbo'
ORDER BY child_table, foreign_key_name, fc.constraint_column_id;
