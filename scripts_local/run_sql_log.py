# -*- coding: utf-8 -*-
# 成员5 01-07 执行日志采集（对应组长验收证据要求：实例/库名、commit、完整执行日志）
# 用法: python -X utf8 run_sql_log.py <db> <file> [file ...]  > 日志.txt
import sys
import subprocess
import pyodbc
from run_sql import load_batches

def get_commit():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=r"c:\work\elderly-care-platform",
            shell=True).decode().strip()
    except Exception:
        return "unknown"

def drain(cur, name=""):
    """逐结果集打印消息与行，并在 nextset 过程中让延迟报错浮出。"""
    while True:
        for msg in getattr(cur, "messages", []):
            text = str(msg)
            if "PASS" in text.upper() or "FAIL" in text.upper() or "SKIP" in text.upper() or "PRINT" in text.upper():
                print("  ", text)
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

def main():
    db = sys.argv[1]
    files = sys.argv[2:]
    ver = pyodbc.connect(
        "DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;DATABASE=master;"
        "Trusted_Connection=yes;TrustServerCertificate=yes", timeout=10).cursor()
    ver.execute("SELECT @@SERVERNAME, @@VERSION")
    server, version = ver.fetchone()
    ver.connection.close()

    print(f"# 实例: {server}")
    print(f"# 版本: {version.splitlines()[0]}")
    print(f"# 数据库: {db}")
    print(f"# commit: {get_commit()}")
    print("=" * 60)

    cn = pyodbc.connect(
        "DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
        f"DATABASE={db};Trusted_Connection=yes;TrustServerCertificate=yes", timeout=15)
    cn.autocommit = True
    cur = cn.cursor()

    for path in files:
        name = path.split("\\")[-1].split("/")[-1]
        print(f"\n########## {name} ##########")
        batches = load_batches(path)
        for i, b in enumerate(batches, 1):
            try:
                cur.execute(b)
                drain(cur, name)
            except pyodbc.Error as e:
                print(f"[FAIL] batch {i}: {e}")
                try:
                    drain(cur, name)
                except Exception:
                    pass
                sys.exit(2)
        print(f"[OK] {name} 完成")

if __name__ == "__main__":
    main()
