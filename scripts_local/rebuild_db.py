# -*- coding: utf-8 -*-
# 全新整合库重建 + 全链路执行日志采集（对应组长验收证据要求）
# 用法: python -X utf8 rebuild_db.py [目标库名] > 执行日志.txt
import sys
import pyodbc
from run_sql import load_batches
from run_sql_log import get_commit

DB = sys.argv[1] if len(sys.argv) > 1 else "ElderCareIntegration"
R = r"c:\work\elderly-care-platform"

def conn(db):
    return pyodbc.connect(
        "DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
        f"DATABASE={db};Trusted_Connection=yes;TrustServerCertificate=yes", timeout=15)

# 1. 重建数据库
admin = conn("master")
admin.autocommit = True
cur = admin.cursor()
try:
    cur.execute(f"IF DB_ID(N'{DB}') IS NOT NULL ALTER DATABASE {DB} SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
    cur.execute(f"IF DB_ID(N'{DB}') IS NOT NULL DROP DATABASE {DB}")
    cur.execute(f"CREATE DATABASE {DB}")
    print(f"[SETUP] 数据库 {DB} 已重建")
except pyodbc.Error as e:
    print(f"[SETUP][FAIL] {e}")
    sys.exit(1)
admin.close()

# 2. 全链路脚本（整合顺序）
ORDER = [
    ("成员1", [R + r"\member1\01_member1_tables.sql",
              R + r"\member1\03_member1_test_data.sql"]),
    ("成员3", [R + r"\member3\sql\01_M3_CreateTables.sql"]),
    ("成员2", [R + r"\member2\01_member2_tables.sql"]),
    ("成员3", [R + r"\member3\sql\02_M3_CrossModuleFK.sql",
              R + r"\member3\sql\03_M3_Indexes.sql",
              R + r"\member3\sql\08_M3_ScheduleNoOverlap.sql",
              R + r"\member3\sql\11_M3_Views.sql"]),
    ("成员2", [R + r"\member2\02_member2_foreign_keys.sql",
              R + r"\member2\06_member2_procedures.sql",
              R + r"\member2\03_member2_service_items.sql"]),
    ("成员1", [R + r"\member1\02_member1_cross_module_foreign_keys.sql"]),
    ("成员4", [R + r"\member4\09_sys_user.sql",
              R + r"\member4\10_sys_user_test_data.sql",
              R + r"\member4\12_sys_user_business_accounts.sql",
              R + r"\member4\01_schema.sql",
              R + r"\member4\02_views_procedures.sql",
              R + r"\member4\03_queries.sql"]),
]

# 成员3 BASE 种子（服务项目业务键此时从整合库动态取，不写死）
# 必须在成员5 03/07 之前：护工、排班数据就绪后补贴/整改测试才能完整覆盖
def run_m3_base(cur):
    print(f"\n########## 成员3 | 05_M3_TestData-v2.sql (BASE, @AllowWrite=1) ##########")
    cur.execute("SELECT TOP 1 service_name, service_type FROM service_item "
                "WHERE is_subsidizable=1 AND status=N'上架' AND service_type=N'家政' ORDER BY service_id")
    svc_name, svc_type = cur.fetchone()
    print(f"# 服务项目业务键: {svc_name} / {svc_type}")
    m3_text = M3_BASE_TEXT.replace(
        "@ServiceName nvarchar(50)=NULL,@ServiceType nvarchar(30)=NULL",
        f"@ServiceName nvarchar(50)=N'{svc_name}',@ServiceType nvarchar(30)=N'{svc_type}'")
    cur.execute(m3_text)
    drain(cur)
    print("[OK] 05_M3_TestData-v2.sql (BASE)")

M3_BASE = R + r"\member3\sql\05_M3_TestData-v2.sql"
with open(M3_BASE, encoding="utf-8-sig") as f:
    M3_BASE_TEXT = f.read().replace("DECLARE @AllowWrite bit=0", "DECLARE @AllowWrite bit=1")

ORDER.append(("成员5", [R + r"\member5\01_member5_tables.sql",
              R + r"\member5\02_member5_foreign_keys.sql",
              R + r"\member5\06_member5_procedures.sql",
              R + r"\member5\05_member5_views.sql",
              R + r"\member5\03_member5_test_data.sql",
              R + r"\member5\04_member5_queries.sql",
              R + r"\member5\07_member5_tests.sql"]))

def drain(cur):
    while True:
        for msg in getattr(cur, "messages", []):
            text = str(msg)
            if "PASS" in text.upper() or "FAIL" in text.upper() or "SKIP" in text.upper() or "PRINT" in text.upper() or "提示" in text:
                print("   msg:", text)
        try:
            cur.messages.clear()
        except Exception:
            pass
        if cur.description is not None:
            cols = [d[0] for d in cur.description]
            print("   " + " | ".join(cols))
            for row in cur.fetchall():
                print("   " + " | ".join("" if v is None else str(v) for v in row))
        if not cur.nextset():
            break

ver = conn("master").cursor()
ver.execute("SELECT @@SERVERNAME, @@VERSION")
server, version = ver.fetchone()
print(f"# 实例: {server}")
print(f"# 版本: {version.splitlines()[0]}")
print(f"# 数据库: {DB}")
print(f"# commit: {get_commit()}")
print(f"# 整合缺口: 成员2 03_member2_test_data.sql（需专用订单参数）、成员4 04_test_data.sql（老人档案<20条）本轮未执行")
print("=" * 70)

cn = conn(DB); cn.autocommit = True; cur = cn.cursor()
fail = False
for module, files in ORDER:
    if module == "成员5":
        run_m3_base(cur)  # 护工/排班数据先于成员5测试数据
    for path in files:
        name = path.split("\\")[-1]
        print(f"\n########## {module} | {name} ##########")
        try:
            for b in load_batches(path):
                cur.execute(b)
                drain(cur)
            print(f"[OK] {name}")
        except pyodbc.Error as e:
            print(f"[FAIL] {name}: {e}")
            try:
                drain(cur)
            except Exception:
                pass
            fail = True
            sys.exit(2)

cn.close()
print("\n[ALL DONE] 全链路执行完成")
