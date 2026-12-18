"""M5 只读 SQL 构造（纯函数，不在内部执行查询；执行由 Router 在会话内完成）。

与 M2 read_adapter 同一约定：
* **视图不在 ORM 反射清单**（models/member5.py 只反射 6 张业务表），用 SQLAlchemy
  ``table()`` Core 通配声明——``vw_M5_ApplicationProgress`` 由 DB 视图承担 JOIN，
  这里只声明 WHERE/ORDER/分页需要的列；
* **列表与 COUNT 必须使用同一份 ``_where()``**（M2 total 越权问题的正解形状）；
* 数据范围一律 ``predicate(table_name, columns, actor)`` 下推 SQL，不自行新增规则：
  - ``subsidy_application``：区域/管理角色全量，ORG_MANAGER 经明细→派单子查询；
  - ``rectification``：CAREGIVER 本人 + 机构兜底，ORG_MANAGER 按 org_id。
"""
from sqlalchemy import func, select, table, column

from persistence_python.permissions.data_scope import predicate

#: 申报列表投影（26 列）= vw_M5_ApplicationProgress 全列（与契约 §一.1 一致）。
APPLICATION_LABELS: tuple[str, ...] = (
    "application_id", "settle_cycle", "elder_id", "elder_name", "community_name",
    "policy_id", "policy_name", "target_category", "subsidy_mode", "subsidy_ratio",
    "order_count", "item_count", "abnormal_count", "total_hours",
    "application_amount", "self_pay_amount", "audit_status", "current_auditor_id",
    "audit_finish_time", "pay_status", "pay_time", "pay_voucher_no",
    "create_by", "create_time", "audit_days", "progress_stage",
)


def application_view():
    """vw_M5_ApplicationProgress 的 Core 通配表对象。"""
    return table("vw_M5_ApplicationProgress",
                 *(column(label) for label in APPLICATION_LABELS), schema="dbo")


def _applications_where(view, actor, *, settle_cycle, audit_status, pay_status, keyword):
    """申报列表与 COUNT 的唯一 WHERE 来源（数据范围 + 筛选）。"""
    conditions = [predicate("subsidy_application", view.c, actor)]
    if settle_cycle is not None:
        conditions.append(view.c.settle_cycle == settle_cycle)
    if audit_status is not None:
        conditions.append(view.c.audit_status == audit_status)
    if pay_status is not None:
        conditions.append(view.c.pay_status == pay_status)
    if keyword:
        pattern = f"%{keyword}%"
        fuzzy = view.c.elder_name.like(pattern) | view.c.policy_name.like(pattern)
        if keyword.isdigit():
            # keyword 含数字时兼作单号精确匹配（老人名模糊 OR 单号等值）
            conditions.append(fuzzy | (view.c.application_id == int(keyword)))
        else:
            conditions.append(fuzzy)
    return conditions


def build_applications_stmt(view, actor, *, page: int, page_size: int,
                            settle_cycle=None, audit_status=None, pay_status=None,
                            keyword=None):
    """申报列表分页查询（ORDER BY 周期倒序 + 单号，与 pyodbc 早期口径一致）。"""
    return (select(*getattr(view, "c"))
            .where(*_applications_where(view, actor, settle_cycle=settle_cycle,
                                        audit_status=audit_status, pay_status=pay_status,
                                        keyword=keyword))
            .order_by(view.c.settle_cycle.desc(), view.c.application_id)
            .offset((page - 1) * page_size)
            .limit(page_size))


def build_applications_count_stmt(view, actor, *, settle_cycle=None, audit_status=None,
                                  pay_status=None, keyword=None):
    """总数查询：与列表完全相同的 WHERE，单表计数。"""
    return (select(func.count())
            .select_from(view)
            .where(*_applications_where(view, actor, settle_cycle=settle_cycle,
                                        audit_status=audit_status, pay_status=pay_status,
                                        keyword=keyword)))


#: 整改列表投影（含 reviewer 姓名 JOIN）。
RECTIFICATION_LABELS: tuple[str, ...] = (
    "rectify_id", "inspection_id", "caregiver_id", "org_id", "rectify_scope",
    "problem_desc", "rectify_requirement", "rectify_deadline", "rectify_status",
    "submit_time", "review_time", "reviewer_id", "review_result",
    "restrict_flag", "release_time", "remark",
)


def rectification_table():
    return table("rectification", *(column(label) for label in RECTIFICATION_LABELS),
                 schema="dbo")


def sys_user_table():
    return table("sys_user", column("user_id"), column("real_name"), schema="dbo")


def build_rectifications_stmt(rect, users, actor, *, page: int, page_size: int,
                              rectify_status=None, rectify_scope=None,
                              restrict_flag=None, org_id=None, caregiver_id=None):
    """整改列表（LEFT JOIN sys_user 补 reviewer 姓名；数据范围按 rectification 规则）。"""
    conditions = _rectifications_where(rect, actor, rectify_status=rectify_status,
                                       rectify_scope=rectify_scope,
                                       restrict_flag=restrict_flag,
                                       org_id=org_id, caregiver_id=caregiver_id)
    return (select(*(getattr(rect, "c")), users.c.real_name.label("reviewer_name"))
            .select_from(rect.outerjoin(users, users.c.user_id == rect.c.reviewer_id))
            .where(*conditions)
            .order_by(rect.c.rectify_id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size))


def build_open_rectification_count_stmt(rect, actor, inspection_id: int):
    """同一抽查单未完结整改单计数（与 usp_M5_CreateRectification 52156 同口径，含 DataScope）。"""
    return (select(func.count())
            .select_from(rect)
            .where(predicate("rectification", rect.c, actor),
                   rect.c.inspection_id == inspection_id,
                   rect.c.rectify_status != "复查通过"))


def build_rectifications_count_stmt(rect, actor, *, rectify_status=None, rectify_scope=None,
                                    restrict_flag=None, org_id=None, caregiver_id=None):
    return (select(func.count())
            .select_from(rect)
            .where(*_rectifications_where(rect, actor, rectify_status=rectify_status,
                                          rectify_scope=rectify_scope,
                                          restrict_flag=restrict_flag,
                                          org_id=org_id, caregiver_id=caregiver_id)))


def _rectifications_where(rect, actor, *, rectify_status, rectify_scope, restrict_flag,
                          org_id, caregiver_id):
    conditions = [predicate("rectification", rect.c, actor)]
    if rectify_status is not None:
        conditions.append(rect.c.rectify_status == rectify_status)
    if rectify_scope is not None:
        conditions.append(rect.c.rectify_scope == rectify_scope)
    if restrict_flag is not None:
        conditions.append(rect.c.restrict_flag == restrict_flag)
    if org_id is not None:
        conditions.append(rect.c.org_id == org_id)
    if caregiver_id is not None:
        conditions.append(rect.c.caregiver_id == caregiver_id)
    return conditions


#: 复查留痕（rectification_review_log 不在 ORM 反射清单，用 Core 通配）。
REVIEW_LOG_LABELS: tuple[str, ...] = (
    "review_log_id", "rectify_id", "review_seq", "review_result",
    "review_time", "reviewer_id", "remark",
)


def review_log_table():
    return table("rectification_review_log",
                 *(column(label) for label in REVIEW_LOG_LABELS), schema="dbo")


def build_review_logs_stmt(logs, users, rectify_id: int):
    """留痕按 review_seq 递增；基数 1:0..N，未复查单返回空列表是正常态。"""
    return (select(*(getattr(logs, "c")), users.c.real_name.label("reviewer_name"))
            .select_from(logs.outerjoin(users, users.c.user_id == logs.c.reviewer_id))
            .where(logs.c.rectify_id == rectify_id)
            .order_by(logs.c.review_seq))


# ---------------------------------------------------------------- 质量抽查（quality_inspection）

#: 抽查列表投影（score_level 为计算列，随表直接返回）。
INSPECTION_LABELS: tuple[str, ...] = (
    "inspection_id", "object_type", "order_id", "caregiver_id", "inspect_method",
    "inspect_source", "inspect_time", "inspector_id", "inspector_org", "score",
    "score_level", "authenticity", "problem_tags", "inspect_result", "rectify_flag",
    "rectify_deadline", "inspect_status", "remark",
)


def inspection_table():
    return table("quality_inspection", *(column(label) for label in INSPECTION_LABELS),
                 schema="dbo")


def _inspections_where(insp, actor, *, object_type, inspect_result, inspect_method, keyword):
    """抽查列表与 COUNT 的唯一 WHERE 来源（DataScope + 筛选）。"""
    conditions = [predicate("quality_inspection", insp.c, actor)]
    if object_type is not None:
        conditions.append(insp.c.object_type == object_type)
    if inspect_result is not None:
        conditions.append(insp.c.inspect_result == inspect_result)
    if inspect_method is not None:
        conditions.append(insp.c.inspect_method == inspect_method)
    if keyword:
        pattern = f"%{keyword}%"
        fuzzy = insp.c.problem_tags.like(pattern) | insp.c.remark.like(pattern)
        if keyword.isdigit():
            conditions.append(fuzzy | (insp.c.inspection_id == int(keyword)))
        else:
            conditions.append(fuzzy)
    return conditions


def build_inspections_stmt(insp, users, actor, *, page: int, page_size: int,
                           object_type=None, inspect_result=None, inspect_method=None,
                           keyword=None):
    """抽查列表分页（LEFT JOIN sys_user 补抽查人姓名；按抽查时间倒序）。"""
    return (select(*(getattr(insp, "c")), users.c.real_name.label("inspector_name"))
            .select_from(insp.outerjoin(users, users.c.user_id == insp.c.inspector_id))
            .where(*_inspections_where(insp, actor, object_type=object_type,
                                       inspect_result=inspect_result,
                                       inspect_method=inspect_method, keyword=keyword))
            .order_by(insp.c.inspect_time.desc(), insp.c.inspection_id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size))


def build_inspections_count_stmt(insp, actor, *, object_type=None, inspect_result=None,
                                 inspect_method=None, keyword=None):
    """抽查总数：与列表完全相同的 WHERE。"""
    return (select(func.count())
            .select_from(insp)
            .where(*_inspections_where(insp, actor, object_type=object_type,
                                       inspect_result=inspect_result,
                                       inspect_method=inspect_method, keyword=keyword)))


def build_inspection_detail_stmt(insp, users, inspection_id: int):
    """单条抽查详情（调用方已用 DAO 完成归属校验）。"""
    return (select(*(getattr(insp, "c")), users.c.real_name.label("inspector_name"))
            .select_from(insp.outerjoin(users, users.c.user_id == insp.c.inspector_id))
            .where(insp.c.inspection_id == inspection_id))


# ---------------------------------------------------------------- 受控冲突预检
# （成员2 第三阶段审查：预检必须带 DataScope 谓词——范围外对象查不到，
#  由 DAO 归属校验统一报不存在/无权，杜绝 409 差异造成越权对象探测。）

def _item_table():
    return table("subsidy_application_item", column("item_id"), column("order_id"),
                 column("application_id"), schema="dbo")


def build_dup_application_stmt(actor, *, elder_id: int, policy_id: int, settle_cycle: str):
    """同老人·同政策·同周期已存在申报（且在 actor 数据范围内）→ 409。"""
    t = table("subsidy_application", column("application_id"), column("elder_id"),
              column("policy_id"), column("settle_cycle"), schema="dbo")
    return (select(func.count()).select_from(t)
            .where(predicate("subsidy_application", t.c, actor),
                   t.c.elder_id == elder_id, t.c.policy_id == policy_id,
                   t.c.settle_cycle == settle_cycle))


def build_order_referenced_stmt(actor, *, order_id: int):
    """订单已关联补贴明细（且明细在 actor 数据范围内）→ 409（UNIQUE(order_id)）。"""
    t = _item_table()
    return (select(func.count()).select_from(t)
            .where(predicate("subsidy_application_item", t.c, actor),
                   t.c.order_id == order_id))


def build_dup_service_stmt(actor, *, application_id: int, order_id: int):
    """同申报周期内同服务项目已申报（且明细在 actor 数据范围内）→ 409（52114 语义）。"""
    t = _item_table()
    o = table("service_order", column("order_id"), column("service_id"), schema="dbo")
    service = (select(o.c.service_id).where(o.c.order_id == order_id).scalar_subquery())
    return (select(func.count())
            .select_from(t.join(o, o.c.order_id == t.c.order_id))
            .where(predicate("subsidy_application_item", t.c, actor),
                   t.c.application_id == application_id, o.c.service_id == service))


#: 限制看板（M2 派单复用）。
ORG_BLOCK_LABELS: tuple[str, ...] = (
    "org_id", "blocked_count", "earliest_deadline", "latest_deadline",
    "latest_problem", "first_rectify_id",
)
ORG_BLOCK_LABELS_FULL = ORG_BLOCK_LABELS + ("org_name",)
CAREGIVER_BLOCK_LABELS: tuple[str, ...] = (
    "caregiver_id", "org_id", "block_level", "blocked_count",
    "earliest_deadline", "latest_deadline", "latest_problem", "first_rectify_id",
)
CAREGIVER_BLOCK_LABELS_FULL = CAREGIVER_BLOCK_LABELS + ("caregiver_name", "org_name")


def org_blocked_tables():
    view = table("vw_M5_OrgBlocked", *(column(l) for l in ORG_BLOCK_LABELS), schema="dbo")
    orgs = table("service_org", column("org_id"), column("org_name"), schema="dbo")
    return view, orgs


def caregiver_blocked_tables():
    view = table("vw_M5_CaregiverBlocked",
                 *(column(l) for l in CAREGIVER_BLOCK_LABELS), schema="dbo")
    cgs = table("caregiver", column("caregiver_id"), column("caregiver_name"), schema="dbo")
    orgs = table("service_org", column("org_id"), column("org_name"), schema="dbo")
    return view, cgs, orgs
