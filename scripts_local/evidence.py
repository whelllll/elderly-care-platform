# -*- coding: utf-8 -*-
# 验收证据采集：空闲订单清单（T2/T3 预留）、订单总量、受限护工视图（中间调试用）
import pyodbc

cn = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
                    "DATABASE=ElderCareIntegration;Trusted_Connection=yes;TrustServerCertificate=yes", timeout=15)
cn.autocommit = True
cur = cn.cursor()

def show(sql, title):
    print(f"### {title}")
    cur.execute(sql)
    cols = [d[0] for d in cur.description]
    print(" | ".join(cols))
    for row in cur.fetchall():
        print(" | ".join("" if v is None else str(v) for v in row))
    print()

show("SELECT order_id, remark AS business_mark, order_status, total_amount FROM dbo.service_order "
     "ORDER BY order_id OFFSET 20 ROWS", "T2/T3 预留空闲订单（未被任何申报明细占用）")
show("SELECT COUNT(*) AS total_orders FROM dbo.service_order", "订单总量")
show("SELECT COUNT(*) AS spare_orders FROM dbo.service_order o "
     "WHERE NOT EXISTS (SELECT 1 FROM dbo.subsidy_application_item i WHERE i.order_id = o.order_id)", "空闲订单数")
show("SELECT COUNT(*) AS blocked FROM dbo.vw_M5_CaregiverBlocked", "当前受限护工数（测试后）")
show("SELECT COUNT(*) AS rect_open FROM dbo.rectification WHERE restrict_flag='Y'", "限制仍开启的整改数")
