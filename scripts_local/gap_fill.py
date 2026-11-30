# -*- coding: utf-8 -*-
# 整合缺口补齐：成员2 20条专用订单（整合路径 @AllowIntegrationSeed=1）+ B3 只读核对
import pyodbc
from pathlib import Path

R = Path(r"c:\work\elderly-care-platform")
c = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
                   "DATABASE=ElderCareIntegration;Trusted_Connection=yes;TrustServerCertificate=yes", timeout=15)
c.autocommit = False
cur = c.cursor()

def q1(sql):
    cur.execute(sql)
    return cur.fetchone()

# 1. 定位 M2 服务项目
svc = q1("SELECT service_id FROM dbo.service_item WHERE description = N'M2:v1:item:01'")[0]
print("ServiceID =", svc)

# 2. 老人（正常状态）
elder = q1("SELECT TOP 1 elder_id FROM dbo.elder_profile WHERE archive_status = N'正常' ORDER BY elder_id")[0]
print("ElderID =", elder)

# 3. 护工候选：在岗 / 服务区域无'-' / 无M5限制 / 有该项目有效证书 / 有未来开放班次
cur.execute("""
SELECT TOP 3 c.caregiver_id, c.service_area, s.start_time, s.end_time
FROM dbo.caregiver c
JOIN dbo.caregiver_schedule s ON s.caregiver_id = c.caregiver_id
WHERE c.employment_status = N'在岗'
  AND CHARINDEX(N'-', c.service_area) = 0
  AND s.schedule_status = N'开放'
  AND s.start_time > DATEADD(DAY, 1, SYSDATETIME())
  AND NOT EXISTS (SELECT 1 FROM dbo.vw_M5_CaregiverBlocked b WHERE b.caregiver_id = c.caregiver_id)
  AND EXISTS (SELECT 1 FROM dbo.caregiver_certificate cert
              WHERE cert.caregiver_id = c.caregiver_id AND cert.service_id = ?
                AND cert.certificate_status = N'有效' AND cert.valid_to >= s.start_time)
ORDER BY s.start_time""", svc)
rows = cur.fetchall()
if not rows:
    raise SystemExit("无可用护工候选")
cg, area, shift_start, shift_end = rows[0]
print(f"CaregiverID = {cg}（服务区域 {area}，班次 {shift_start} ~ {shift_end}）")

# 4. 预约时间：班次开始后 1 小时（未来、落在开放班次内）
when = (shift_start.replace(tzinfo=None))
when_str = when.strftime("%Y-%m-%dT%H:%M:%S")
print("AppointmentTime =", when_str)

# 5. 参数化执行 member2/03（内存替换，不改仓库文件）
sql = (R / "member2/03_member2_test_data.sql").read_text(encoding="utf-8-sig")
sql = sql.replace("DECLARE @AllowIntegrationSeed BIT = 0,",
                  "DECLARE @AllowIntegrationSeed BIT = 1,", 1)
sql = sql.replace("@ElderID INT = NULL, @CaregiverID INT = NULL, @ServiceID INT = NULL,",
                  f"@ElderID INT = {elder}, @CaregiverID INT = {cg}, @ServiceID INT = {svc},", 1)
sql = sql.replace("@AppointmentTime DATETIME2(0) = NULL;",
                  f"@AppointmentTime DATETIME2(0) = '{when_str}';", 1)

cur.execute(sql)
if cur.description:
    print("脚本返回:", cur.fetchall())
c.commit()
print("member2/03 执行成功")

# 6. 结果核验
cur.execute("SELECT COUNT(*) FROM dbo.service_order WHERE remark LIKE N'M2:v1:order:%'")
print("M2 标记订单数 =", cur.fetchone()[0])
cur.execute("SELECT COUNT(*) FROM dbo.dispatch_record WHERE remark LIKE N'M2:v1:dispatch:%'")
print("M2 标记派单数 =", cur.fetchone()[0])
cur.execute("""SELECT order_status, COUNT(*) FROM dbo.service_order
               WHERE remark LIKE N'M2:v1:order:%' GROUP BY order_status""")
print("订单状态分布:", cur.fetchall())

# 7. B3 只读核对（28 账号角色契约）
cur.execute("SELECT COUNT(*) FROM dbo.sys_user")
print("sys_user 总数 =", cur.fetchone()[0])
cur.execute("SELECT role_code, COUNT(*) FROM dbo.sys_user GROUP BY role_code ORDER BY role_code")
for r in cur.fetchall():
    print("  ", r)
