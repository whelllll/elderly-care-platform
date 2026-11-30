# -*- coding: utf-8 -*-
# 成员5 执行计划分析：对代表性 SQL 采集估算执行计划（SHOWPLAN_XML）+ STATISTICS IO/TIME
import pyodbc, re
from pathlib import Path

OUT = Path(r"c:\work\shujuku\成员5_执行计划分析_44a2d78.txt")

conn = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
                      "DATABASE=ElderCareIntegration;Trusted_Connection=yes;TrustServerCertificate=yes", timeout=15)

QUERIES = [
    ("Q1 成员2接单限制检查（视图精确过滤）",
     "SELECT caregiver_id, org_id, block_level FROM dbo.vw_M5_CaregiverBlocked WHERE caregiver_id = 1"),
    ("Q2 机构级限制名单（视图全量）",
     "SELECT org_id, caregiver_id, block_level FROM dbo.vw_M5_CaregiverBlocked WHERE block_level LIKE N'%机构%'"),
    ("Q3 申报进度视图（按申报单）",
     "SELECT * FROM dbo.vw_M5_ApplicationProgress WHERE application_id = 1"),
    ("Q4 补贴追踪视图（按申报单）",
     "SELECT * FROM dbo.vw_M5_SubsidyTrace WHERE application_id = 1"),
    ("Q5 整改锁前/锁后重读（UPDLOCK 行锁）",
     "SELECT rectify_status FROM dbo.rectification WITH (UPDLOCK, ROWLOCK) WHERE rectify_id = 1"),
    ("Q6 多轮复查历史（主表 JOIN 留痕表）",
     "SELECT r.rectify_id, r.rectify_status, l.review_seq, l.review_result, l.review_time "
     "FROM dbo.rectification r JOIN dbo.rectification_review_log l ON l.rectify_id = r.rectify_id "
     "WHERE r.rectify_id = 1 ORDER BY l.review_seq"),
    ("Q7 订单抽查定位（过滤索引）",
     "SELECT inspection_id, inspect_result FROM dbo.quality_inspection WHERE order_id = 1"),
    ("Q8 限制中的护工计数（触发器同款条件）",
     "SELECT COUNT(*) FROM dbo.rectification WHERE restrict_flag = 'Y' "
     "AND rectify_scope = N'机构级' AND org_id = 1"),
]

def plan_summary(xml):
    ops = re.findall(r'PhysicalOp="([A-Za-z ]+?)"', xml)
    idx = [m for m in re.findall(r'Index="(?:\[dbo\]\.)?\[?(\w+)\]?"', xml) if not m.isdigit()]
    pred = len(re.findall(r'Predicate', xml))
    est = re.findall(r'EstimateRows="([\d.e+]+)"', xml)
    return ops, idx, pred, est

lines = ["# 成员5 执行计划分析（commit 44a2d78，库 ElderCareIntegration）", ""]
for name, sql in QUERIES:
    cur = conn.cursor()
    # 估算执行计划（SHOWPLAN_XML：语句不实际执行）
    try:
        cur.execute("SET SHOWPLAN_XML ON")
        cur.execute(sql)
        xml = ""
        while cur.description is None and cur.nextset():
            pass
        if cur.description:
            rows = cur.fetchall()
            if rows:
                xml = rows[0][0]
        cur.execute("SET SHOWPLAN_XML OFF")
        conn.commit()
        ops, idx, pred, est = plan_summary(xml)
        top = " -> ".join(reversed(ops)) if ops else "N/A"
        lines.append(f"## {name}")
        lines.append(f"- 计划算子链（叶→根）: {top}")
        lines.append(f"- 涉及索引: {', '.join(sorted(set(idx))) if idx else '（无索引引用）'}")
        lines.append(f"- 谓词/过滤节点数: {pred}，根估算行数: {est[-1] if est else 'N/A'}")
    except Exception as e:
        lines.append(f"## {name}\n- 计划采集失败: {e}")
        try:
            cur.execute("SET SHOWPLAN_XML OFF"); conn.commit()
        except Exception:
            pass
    # 实际执行 + IO/TIME 统计（统计设置与查询同批，消息才能随结果集返回）
    try:
        cur2 = conn.cursor()
        cur2.execute("SET STATISTICS IO ON; SET STATISTICS TIME ON;\n" + sql)
        while cur2.nextset():
            pass
        stats = [m[1] for m in cur2.messages if isinstance(m, tuple) and len(m) >= 2]
        conn.commit()
        if stats:
            pairs = []
            for s in stats:
                tables = re.findall(r"表 '([^']+)'", s)
                nums = re.findall(r"逻辑读取数 (\d+)", s)
                pairs += [f"{t}={n}" for t, n in zip(tables, nums)]
            cpu = re.findall(r"CPU 时间 = (\d+) 毫秒", " ".join(stats))
            elap = re.findall(r"占用时间 = (\d+) 毫秒", " ".join(stats))
            if pairs:
                lines.append(f"- 实际执行: 逻辑读 [{', '.join(pairs)}]，"
                             f"CPU {cpu[-1] if cpu else '0'} ms，耗时 {elap[-1] if elap else '0'} ms")
    except Exception as e:
        lines.append(f"- 实际执行统计失败: {e}")
    lines.append("")

OUT.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
