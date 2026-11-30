# -*- coding: utf-8 -*-
# 创建 pytest 专用测试库（Codex_Persistence_ 前缀，隔离用，用后可删）
import pyodbc

c = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
                   "DATABASE=master;Trusted_Connection=yes;TrustServerCertificate=yes", timeout=15)
c.autocommit = True
cur = c.cursor()
name = "Codex_Persistence_T12"
cur.execute(f"IF DB_ID(N'{name}') IS NOT NULL ALTER DATABASE {name} SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
cur.execute(f"IF DB_ID(N'{name}') IS NOT NULL DROP DATABASE {name}")
cur.execute(f"CREATE DATABASE {name}")
print("test DB ready:", name)
