# -*- coding: utf-8 -*-
"""从统一库导出脱敏数据快照（JSON / mock-data.js / XLSX）给成员4离线演示。
运行：.venv-m3-fastapi/Scripts/python.exe 生成脚本.py
脱敏：剔除 sys_user 密码哈希/盐；身份证、手机号、邮箱、IP 打码。
"""
import json, re, datetime, decimal, pathlib
import pyodbc

HERE = pathlib.Path(__file__).resolve().parent
import os
# 机器名不硬编码，重跑时设置环境变量 ELDERCARE_SQL_SERVER 为本机实例名
_CONN_SERVER = os.environ.get('ELDERCARE_SQL_SERVER', r'localhost\SQLEXPRESS')
CONN = (r'DRIVER={ODBC Driver 18 for SQL Server};'
        r'SERVER=' + _CONN_SERVER + ';'
        r'DATABASE=M1_Integration_Test_ElderCare;'
        r'Trusted_Connection=yes;Encrypt=no;')
SRC = 'M1_Integration_Test_ElderCare'
EXPORT_DATE = '2026-12-19'

# 完全不导出的敏感列
DROP_COLS = {'sys_user': {'password_hash', 'password_salt'}}


def mask(v, kind):
    if v is None:
        return None
    s = str(v)
    if kind == 'idcard':
        return s[:6] + '********' + s[-4:] if len(s) >= 10 else '****'
    if kind == 'phone':
        return s[:3] + '****' + s[-4:] if len(s) >= 7 else '****'
    if kind == 'email':
        m = re.match(r'^(.)(.*)(@.*)$', s)
        return (m.group(1) + '***' + m.group(3)) if m else '***'
    if kind == 'ip':
        return re.sub(r'\d+', '*', s, count=3) if s and s != '' else s
    return s


MASK_RULES = {
    'id_card_no': 'idcard',
    'phone': 'phone', 'guardian_phone': 'phone', 'contact_phone': 'phone',
    'email': 'email', 'client_ip': 'ip',
}


def norm(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat(sep=' ') if isinstance(v, datetime.datetime) else v.isoformat()
    if isinstance(v, (bytes, bytearray)):
        return '<binary>'
    return v


def main():
    cn = pyodbc.connect(CONN, timeout=15)
    cur = cn.cursor()
    cur.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
                "WHERE TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
    tabs = [r[0] for r in cur.fetchall()]

    data = {
        'meta': {
            'source_database': SRC,
            'export_date': EXPORT_DATE,
            'note': '虚构联调测试数据，展示名称保留，敏感字段已脱敏；不含任何账号密码。',
            'desensitized': ['sys_user.password_hash', 'sys_user.password_salt',
                             'id_card_no', 'phone/guardian_phone/contact_phone', 'email', 'client_ip'],
        },
        'tables': {},
    }
    for t in tabs:
        cur.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                    "WHERE TABLE_NAME=? ORDER BY ORDINAL_POSITION", t)
        cols = [r[0] for r in cur.fetchall()]
        keep = [c for c in cols if c not in DROP_COLS.get(t, set())]
        cur.execute('SELECT ' + ','.join('[' + c + ']' for c in keep) + ' FROM [' + t + ']')
        rows = []
        for r in cur.fetchall():
            d = {}
            for c, v in zip(keep, r):
                d[c] = mask(norm(v), MASK_RULES[c]) if c in MASK_RULES else norm(v)
            rows.append(d)
        data['tables'][t] = {'row_count': len(rows), 'columns': keep, 'rows': rows}
    cn.close()

    # 关键口径（按真实库统计，供成员4改原型数字）
    n = lambda t: data['tables'][t]['row_count']
    data['kpi'] = {
        '老人档案': n('elder_profile'),
        '护工': n('caregiver'),
        '服务订单': n('service_order'),
        '派单记录': n('dispatch_record'),
        '工时记录': n('work_record'),
        '健康设备': n('monitor_device'),
        '体征记录': n('vital_sign'),
        '应急事件': n('emergency_event'),
        '补贴申报': n('subsidy_application'),
        '质量抽查': n('quality_inspection'),
        '整改单': n('rectification'),
        '服务机构': n('service_org'),
        '服务项目': n('service_item'),
        '总行数': sum(v['row_count'] for v in data['tables'].values()),
        '表数量': len(tabs),
    }

    # 1) JSON
    jpath = HERE / '统一库数据快照_脱敏_20261219.json'
    jpath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    # 2) mock-data.js —— 静态原型加一行 script 即可用 window.YANGLAO_SNAPSHOT
    jspath = HERE / 'mock-data.js'
    jspath.write_text(
        '/* 统一库脱敏数据快照 2026-12-19；window.YANGLAO_SNAPSHOT.tables.<表名>.rows */\n'
        'window.YANGLAO_SNAPSHOT = ' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n',
        encoding='utf-8')

    # 3) XLSX
    try:
        import openpyxl
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        # 概览 sheet
        ws = wb.create_sheet('概览')
        ws.append(['统一库脱敏数据快照', EXPORT_DATE])
        ws.append(['来源库', SRC])
        ws.append(['说明', data['meta']['note']])
        ws.append([])
        ws.append(['业务口径', '行数'])
        for k, v in data['kpi'].items():
            ws.append([k, v])
        ws.append([])
        ws.append(['表名', '行数', '字段数'])
        for t, obj in data['tables'].items():
            ws.append([t, obj['row_count'], len(obj['columns'])])
        for t, obj in data['tables'].items():
            ws = wb.create_sheet(t[:31])
            ws.append(obj['columns'])
            for row in obj['rows']:
                ws.append([row.get(c) for c in obj['columns']])
        xpath = HERE / '统一库数据快照_脱敏_20261219.xlsx'
        wb.save(xpath)
        print('XLSX', xpath.name, 'OK')
    except Exception as e:
        print('XLSX SKIP:', repr(e))

    print('JSON', jpath.name, jpath.stat().st_size)
    print('JS  ', jspath.name, jspath.stat().st_size)
    print('KPI ', json.dumps(data['kpi'], ensure_ascii=False))


if __name__ == '__main__':
    main()
