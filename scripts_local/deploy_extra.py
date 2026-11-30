# -*- coding: utf-8 -*-
# 向指定库补充部署脚本（pytest 专用库补成员1/2 视图与过程）
import sys
import pyodbc
from run_sql import load_batches

DB = sys.argv[1] if len(sys.argv) > 1 else "Codex_Persistence_T12"
FILES = [
    r"c:\work\elderly-care-platform\member1\06_member1_stored_procedure.sql",
    r"c:\work\elderly-care-platform\member2\05_member2_views.sql",
]

c = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
                   f"DATABASE={DB};Trusted_Connection=yes;TrustServerCertificate=yes", timeout=15)
c.autocommit = True
cur = c.cursor()
for p in FILES:
    print("deploy:", p)
    for batch in load_batches(p):
        cur.execute(batch)
        if cur.description:
            cur.fetchall()
        cur.messages.clear()
print("done")
