# -*- coding: utf-8 -*-
# 本地整合库批量执行脚本（中间调试用，不属交付物）
# 用法: python -X utf8 run_sql.py <db_name> <sql_file1> [sql_file2 ...]
import sys
import pyodbc

def load_batches(path):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    # 按独立的 GO 行分批（大小写不敏感、允许缩进）
    batches, buf = [], []
    for line in text.splitlines():
        if line.strip().upper() == "GO":
            if buf:
                batches.append("\n".join(buf))
                buf = []
        else:
            buf.append(line)
    if buf:
        batches.append("\n".join(buf))
    return [b for b in batches if b.strip()]

def main():
    db, files = sys.argv[1], sys.argv[2:]
    conn_str = ("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;"
                f"DATABASE={db};Trusted_Connection=yes;TrustServerCertificate=yes")
    cn = pyodbc.connect(conn_str, timeout=15)
    cn.autocommit = True
    cur = cn.cursor()

    for path in files:
        name = path.split("\\")[-1].split("/")[-1]
        try:
            batches = load_batches(path)
            for i, b in enumerate(batches, 1):
                try:
                    cur.execute(b)
                    # 排空结果集/消息，让批量中后段语句的延迟报错浮出
                    while cur.nextset():
                        pass
                except pyodbc.Error as e:
                    print(f"[FAIL] {name} batch {i}: {e}")
                    print("---- batch ----")
                    print(b[:800])
                    sys.exit(2)
            n = cur.execute("SELECT @@ROWCOUNT").fetchone()  # noop touch
            print(f"[OK]   {name} ({len(batches)} batches)")
        except FileNotFoundError:
            print(f"[MISS] {path} not found")
            sys.exit(3)
    cn.close()
    print("ALL DONE")

if __name__ == "__main__":
    main()
