# -*- coding: utf-8 -*-
# 本地环境连通性自检脚本（中间调试用，不属交付物）
import pyodbc

CONN = ("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;DATABASE=master;"
        "Trusted_Connection=yes;TrustServerCertificate=yes")

cn = pyodbc.connect(CONN, timeout=10)
cur = cn.cursor()
cur.execute("SELECT @@VERSION")
print(cur.fetchone()[0].split("\n")[0])

cur.execute("SELECT name FROM sys.databases WHERE name = N'ElderCareIntegration'")
if cur.fetchone() is None:
    cn.autocommit = True
    cur.execute("CREATE DATABASE ElderCareIntegration")
    cn.commit()
    print("DB ElderCareIntegration created")
else:
    print("DB ElderCareIntegration already exists")
cn.close()
