"""从正式 DDL 生成结构快照。只读源码，不连接数据库。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SOURCES = [
    ("M1", "member1/01_member1_tables.sql", "member1/02_member1_cross_module_foreign_keys.sql"),
    ("M2", "member2/01_member2_tables.sql", "member2/02_member2_foreign_keys.sql"),
    ("M3", "member3/sql/01_M3_CreateTables.sql", "member3/sql/02_M3_CrossModuleFK.sql"),
    ("M4", "member4/01_schema.sql", "member4/09_sys_user.sql", "member4/11_sys_user_caregiver_fk.sql"),
    ("M5", "member5/01_member5_tables.sql", "member5/02_member5_foreign_keys.sql"),
]
BASE = "b759385"
TOKEN = re.compile(r"'(?:''|[^'])*'|[(),]")
ID = r"[\w]+"
FK = re.compile(rf"CONSTRAINT\s+({ID})\s+FOREIGN KEY\s*\(([^)]+)\)\s*REFERENCES\s+dbo\.({ID})\s*\(([^)]+)\)", re.I)
KEY = re.compile(r"(PRIMARY KEY|UNIQUE)\s*(?:(?:NON)?CLUSTERED\s*)?\(([^)]+)\)", re.I)
MODULE_TABLE_NAMES = (
    "养老服务机构 老人档案 能力评估 照护计划 计划服务明细 服务项目 服务订单 派单记录 "
    "护工 资质 排班 签到及工时 监测设备 体征记录 应急事件 用户账号 "
    "补贴政策 补贴申报 补贴明细 审核历史 质量抽查 整改记录 整改复查历史"
).split()
MEANINGS = dict(part.split("=", 1) for part in """
org_name=机构名称 contact_person=机构联系人 contact_phone=机构联系电话 org_address=机构地址 service_area=服务区域
org_status=机构状态 remark=业务备注 elder_name=老人姓名 id_card_no=身份证号码 birth_date=出生日期 address=详细住址
community_name=所属社区 guardian_name=监护人姓名 guardian_phone=监护人电话 is_living_alone=是否独居 is_disabled=是否残疾
is_low_income=是否低收入 archive_status=档案状态 scale_type=评估量表 score=评分 ability_level=能力等级
assessor_name=评估人姓名 assessment_date=评估日期 valid_until=评估有效截止日 service_package_name=照护方案名称
service_frequency=服务频次 start_date=计划开始日期 end_date=计划结束日期 plan_status=计划状态
service_name=服务项目名称 service_type=项目类别 price=服务单价 duration=项目标准时长 description=项目说明 status=项目上下架状态
charge_unit=计费单位 is_subsidizable=可否纳入补贴 order_time=下单时间 appointment_time=预约时刻 order_status=订单状态
total_amount=订单总金额 duration_minutes=订单时长分钟数 service_address=上门地址 service_latitude=服务点纬度
service_longitude=服务点经度 allowed_radius_m=签到允许半径米数 order_channel=下单渠道 confirm_status=确认状态
dispatch_time=派单时间 accept_time=接单时间 dispatch_status=派单状态 reassign_reason=改派原因 service_record=服务记录
caregiver_name=护工姓名 phone=联系电话 employment_status=在岗状态 certificate_no=证件编号 certificate_type=资质类型
qualification_level=资质等级 valid_from=资质生效日期 valid_to=资质到期日期 certificate_status=资质状态
start_time=班次起始时刻 end_time=班次结束时刻 max_orders=可承接订单上限 schedule_status=班次状态
check_in_time=签到时间 check_out_time=签退时间 check_in_location=签到位置 check_out_location=签退位置 fence_result=围栏校验结果
effective_minutes=有效工时分钟数 review_status=工时审核状态 review_note=工时审核意见
device_type=监测设备类型 install_position=设备安装位置 bind_time=设备绑定时间 unbind_time=设备解绑时间 device_status=设备状态
device_sn=设备序列号 created_at=记录创建时间 updated_at=记录更新时间 collect_time=指标采集时间 indicator_type=体征指标类型
indicator_value=体征指标读数 is_abnormal=体征异常标记 data_source=监测数据来源 trigger_source=应急触发来源
event_level=应急事件级别 happen_time=事件发生时间 response_deadline=响应截止时间 arrive_time=到场时间 event_status=事件状态
dispose_result=处置结果 close_time=事件关闭时间 username=登录账号 password_hash=密码哈希 password_salt=密码盐 real_name=实名
email=电子邮箱 role_code=角色编码 user_status=账号状态 login_fail_count=连续登录失败次数 lock_until=锁定截止时间
last_login_time=最近成功登录时间 pwd_update_time=密码更新时间
policy_name=政策名称 district_code=政策辖区编码 target_category=补贴对象类别 care_level=政策适用照护等级 subsidy_mode=补贴方式
subsidy_standard=补贴标准 subsidy_ratio=补贴比例 per_capita_limit=人均补贴上限 settle_cycle=结算周期
effective_date=政策生效日 expire_date=政策到期日 doc_no=政策文号 policy_status=政策状态 create_time=创建时间
application_amount=申报金额 self_pay_amount=个人自付金额 order_count=计入订单数 total_hours=汇总有效工时
apply_type=申报类型 audit_status=审批状态 audit_finish_time=审核完成时刻 pay_status=拨付状态 pay_time=拨付时间
pay_voucher_no=拨付凭证编号 create_by=创建人留痕 service_amount=服务金额 subsidy_amount=核算补贴金额
valid_hours=核验有效小时数 verify_result=明细核验结果 audit_node=审核节点 auditor_org=审核单位
audit_action=审核动作 audit_opinion=审核意见 before_status=流转前状态 after_status=流转后状态 audit_time=审核操作时刻
attach_url=附件地址 client_ip=操作来源IP object_type=抽查对象类型 inspect_method=抽查方式 inspect_source=抽查来源
inspect_time=抽查时间 inspector_org=抽查人员所属单位 score_level=评分换算等级 authenticity=真实性判定 problem_tags=问题标签
inspect_result=抽查结果 rectify_flag=是否要求整改 rectify_deadline=整改截止日 inspect_status=抽查状态
rectify_scope=整改对象范围 problem_desc=问题描述 rectify_requirement=整改要求 rectify_status=整改状态
submit_time=整改提交时间 review_time=复查时间 review_result=复查结论 restrict_flag=服务接单限制标记
release_time=解除限制时刻 review_seq=复查轮次 logged_at=留痕落库时间
""".split())


def sql_source(path):
    sql = (ROOT / path).read_text(encoding="utf-8-sig")
    # 保留字符串内的标点，移除行注释和标识符方括号。
    return re.sub(r"\[([A-Za-z_]\w*)\]", r"\1", re.sub(r"--[^\n]*|/\*.*?\*/", "", sql, flags=re.S))


def declarations(sql, start):
    level, parts = 1, []
    for token in TOKEN.finditer(sql, start):
        level += (token[0] == "(") - (token[0] == ")")
        if level == 0 or (level == 1 and token[0] == ","):
            parts.append(" ".join(sql[start:token.start()].split()))
            start = token.end()
        if level == 0:
            return parts
    raise ValueError("未闭合的 CREATE TABLE")


def main():
    tables, aliases = {}, {}

    def link(name, child, cols, parent, keys):
        edge = child, cols.strip(), parent, keys.strip()
        aliases.setdefault(edge, set()).add(name)

    for module, *sources in SOURCES:
        for path in sources:
            source = sql_source(path)
            if "/01_" in path or path.endswith("/09_sys_user.sql"):
                for m in re.finditer(rf"CREATE TABLE dbo\.({ID})\s*\(", source, re.I):
                    name = m[1]
                    parts = declarations(source, m.end())
                    columns, pk, unique = {}, set(), []
                    for part in parts:
                        col, _, rest = part.partition(" ")
                        if col.upper() not in ("CONSTRAINT", "PRIMARY", "FOREIGN", "UNIQUE", "CHECK"):
                            columns[col] = rest
                            if re.search(r"PRIMARY KEY", rest, re.I):
                                pk.add(col)
                        else:
                            k = KEY.search(part)
                            if k:
                                fields = tuple(c.strip() for c in k[2].split(","))
                                if k[1].upper() == "PRIMARY KEY":
                                    pk.update(fields)
                                else:
                                    unique.append(fields)
                        for fk in FK.finditer(part):
                            link(fk[1], name, fk[2], fk[3], fk[4])
                    tables[name] = module, path, columns, pk, unique
            for alter in re.finditer(rf"ALTER TABLE dbo\.({ID})\s+(?:WITH CHECK\s+)?ADD\s+", source, re.I):
                fk = FK.match(source, alter.end())
                if fk:
                    link(fk[1], alter[1], fk[2], fk[3], fk[4])
            for match in re.finditer(r"\(\s*N'(FK_\w+)'\s*,\s*N'(\w+)'\s*,\s*N'(\w+)'\s*,\s*N'(\w+)'\s*,\s*N'(\w+)'\s*\)", source, re.I):
                link(*match.groups())
            if module == "M5" and "@work_table" in source:
                for match in re.finditer(r"\(\s*N'(FK_\w+)'\s*,\s*N'(\w+)'\s*,\s*N'(\w+)'\s*,\s*@work_table\s*,\s*@work_col\s*\)", source, re.I):
                    link(*match.groups(), "work_record", "work_id")

    names = dict(zip(tables, MODULE_TABLE_NAMES, strict=True))
    for child, col, parent, key in aliases:
        assert col in tables[child][2] and key in tables[parent][2], (child, col, parent, key)
    col_count = sum(len(table[2]) for table in tables.values())
    intro = f"结构来源为整合基准 `{BASE}` 的正式 DDL，共 {len(tables)} 张表、{col_count} 个字段、{len(aliases)} 条去重后的逻辑外键。"
    output = ["# 全组数据字典", "", intro, "同一字段对可能由两份跨模块脚本以不同约束名声明。实际已部署约束以数据库目录为准。", ""]
    graph = ["# 全局 ER 图", "", intro, "图中仅展开主键和外键。复合唯一键与字段定义见《全组数据字典》。", "", "```mermaid", "erDiagram"]
    for table, (module, path, columns, pk, unique) in tables.items():
        output.extend([f"## {module} · {names[table]} · `{table}`", "", f"来源 `{path}`。", "",
                       "| 字段 | 含义 | DDL 定义 |", "| --- | --- | --- |"])
        graph.append(f"    {table} {{")
        for col, ddl in columns.items():
            refs = [(parent, key) for (child, fk, parent, key) in aliases if child == table and fk == col]
            label = MEANINGS.get(col)
            if not label and refs:
                label = "关联" + "／".join(names[parent] for parent, _ in refs)
            if not label and col in pk:
                label = names[table] + "主键"
            if not label:
                raise ValueError(f"缺少字段释义 {table}.{col}")
            marks = ", ".join(flag for flag, yes in (("PK", col in pk), ("FK", bool(refs))) if yes)
            output.append(f"| `{col}` | {label}{'（' + marks + '）' if marks else ''} | `{ddl.replace('|', '&#124;')}` |")
            if marks:
                graph.append(f"        {ddl.split()[0]} {col} {marks}")
        graph.append("    }")
        if unique:
            output.extend(["", "唯一约束 " + "、".join("`" + ", ".join(columns) + "`" for columns in unique) + "。"])
        output.append("")
    output.extend(["## 外键关系", "", "| 子表字段 | 父表字段 | DDL 约束名 |", "| --- | --- | --- |"])
    for edge, names_for_edge in sorted(aliases.items()):
        child, col, parent, key = edge
        output.append(f"| `{child}.{col}` | `{parent}.{key}` | {', '.join(sorted(names_for_edge))} |")
        _, _, columns, pk, unique = tables[child]
        optional = not re.search(r"NOT NULL|PRIMARY KEY", columns[col], re.I)
        single = (col,) in unique or pk == {col}
        graph.append(f'    {parent} {"|o" if optional else "||"}..{"o|" if single else "o{"} {child} : "{col}"')
    graph.append("```")
    for name, content in (("全组数据字典.md", output), ("全局ER图.md", graph)):
        (OUT / name).write_text("\n".join(content) + "\n", encoding="utf-8")
    print(f"tables={len(tables)} columns={col_count} logical_fks={len(aliases)}")


if __name__ == "__main__":
    main()
