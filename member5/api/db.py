# -*- coding: utf-8 -*-
"""M5 数据访问层：连接独立测试库（复用现有数据库资产，不重复建 DAO 规范）。

成员2 统一后端规范（连接池/鉴权/响应封装）确定后，本文件的连接部分并入公共模块；
查询语句保持不变——全部基于 member5 既有视图与表，无旁路写入。
"""
import os
import pyodbc

# 独立测试库：默认 ElderCareIntegration；可用环境变量覆盖
#   ELDERCARE_DB_SERVER / ELDERCARE_DB_NAME（正式 Data 库禁用，见 README 约定）
_CONN_STR = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    f"SERVER={os.environ.get('ELDERCARE_DB_SERVER', 'localhost')};"
    f"DATABASE={os.environ.get('ELDERCARE_DB_NAME', 'ElderCareIntegration')};"
    "Trusted_Connection=yes;TrustServerCertificate=yes;"
)


def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    with pyodbc.connect(_CONN_STR, timeout=10) as cn:
        cur = cn.cursor()
        cur.execute(sql, *params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
