# -*- coding: utf-8 -*-
"""M5 补贴与质量管理 · 基础查询接口（只读）。

对应 frontend/docs/m5-接口契约.md §一/§二 的查询部分（路由前缀 /api/m5/ 按组长
2026-12-04 公共后端规范；成功响应统一 code/message/data，错误 code/message/details）：
  GET /api/m5/subsidy/applications               申报列表   ← vw_M5_ApplicationProgress
  GET /api/m5/subsidy/applications/{id}          申报详情   ← vw_M5_ApplicationProgress
  GET /api/m5/subsidy/applications/{id}/items    申报明细   ← vw_M5_SubsidyTrace
  GET /api/m5/quality/rectifications             整改列表   ← dbo.rectification
  GET /api/m5/quality/rectifications/{id}/logs   复查留痕   ← dbo.rectification_review_log
  GET /api/m5/quality/blocks                     限制看板   ← vw_M5_OrgBlocked + vw_M5_CaregiverBlocked

写入接口（新建申报/审核流转/整改提交复查）在成员2 统一鉴权与事务规范就绪后接入，
必须走 usp_M5_* 存储过程（52162/52177 等校验在过程内），禁止旁路直改表。
本模块为独立测试库只读查询；正式 Data 库禁用。
"""
from fastapi import APIRouter, HTTPException, Query

try:  # 并入公共工程（包导入）与独立自测（顶层模块）双兼容
    from .db import fetch_all
except ImportError:
    from db import fetch_all

router = APIRouter(prefix="/api/m5", tags=["M5-补贴与质量"])

PAGE_MAX = 200


def ok(data):
    """成功响应统一包装：code/message/data（组长 2026-12-04 公共后端规范）。"""
    return {"code": 0, "message": "ok", "data": data}


def fail(status: int, code: int, message: str, details=None):
    """错误响应统一结构：code/message/details。"""
    raise HTTPException(status, detail={"code": code, "message": message, "details": details or {}})


def _page(page: int, page_size: int) -> tuple[int, int]:
    if page < 1 or page_size < 1 or page_size > PAGE_MAX:
        fail(422, 422, "分页参数非法", {"page": page, "page_size": page_size})
    return page, page_size


# ---------- 一、补贴申报 ----------

@router.get("/subsidy/applications")
def list_applications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1),
    settle_cycle: str | None = None,
    audit_status: str | None = None,
    pay_status: str | None = None,
    progress_stage: str | None = None,
    keyword: str | None = None,
):
    """申报列表（vw_M5_ApplicationProgress 口径）。分页统一 page/page_size，返回 total。"""
    _page(page, page_size)
    where, params = ["1=1"], []

    def add(cond: str, val):
        where.append(cond)
        params.append(val)

    if settle_cycle:
        add("settle_cycle = ?", settle_cycle)
    if audit_status:
        add("audit_status = ?", audit_status)
    if pay_status:
        add("pay_status = ?", pay_status)
    if progress_stage:
        add("progress_stage = ?", progress_stage)
    if keyword:
        kw = f"%{keyword}%"
        where.append("(elder_name LIKE ? OR CONVERT(NVARCHAR(20), application_id) LIKE ? OR policy_name LIKE ?)")
        params.extend([kw, kw, kw])
    cond = " AND ".join(where)

    total = fetch_all(f"SELECT COUNT(*) AS total FROM vw_M5_ApplicationProgress WHERE {cond}", tuple(params))[0]["total"]
    offset = (page - 1) * page_size
    items = fetch_all(
        f"""SELECT application_id, settle_cycle, elder_id, elder_name, community_name,
                   policy_id, policy_name, target_category, subsidy_mode, subsidy_ratio,
                   order_count, item_count, abnormal_count, total_hours,
                   application_amount, self_pay_amount, audit_status, current_auditor_id,
                   audit_finish_time, pay_status, pay_time, pay_voucher_no,
                   create_by, create_time, audit_days, progress_stage
            FROM vw_M5_ApplicationProgress
            WHERE {cond}
            ORDER BY settle_cycle DESC, application_id
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY""",
        (*params, offset, page_size))
    return ok({"items": items, "total": total, "page": page, "page_size": page_size})


@router.get("/subsidy/applications/{application_id}")
def get_application(application_id: int):
    """申报详情主表。"""
    rows = fetch_all(
        """SELECT application_id, settle_cycle, elder_id, elder_name, community_name,
                  policy_id, policy_name, target_category, subsidy_mode, subsidy_ratio,
                  order_count, item_count, abnormal_count, total_hours,
                  application_amount, self_pay_amount, audit_status, current_auditor_id,
                  audit_finish_time, pay_status, pay_time, pay_voucher_no,
                  create_by, create_time, audit_days, progress_stage
           FROM vw_M5_ApplicationProgress WHERE application_id = ?""",
        (application_id,))
    if not rows:
        fail(404, 404, "申报单不存在", {"application_id": application_id})
    return ok(rows[0])


@router.get("/subsidy/applications/{application_id}/items")
def list_application_items(application_id: int):
    """申报明细追溯（vw_M5_SubsidyTrace 口径：订单→工时→补贴，含 trace_result/reconcile_gap）。"""
    if not fetch_all("SELECT 1 AS ok FROM subsidy_application WHERE application_id = ?",
                     (application_id,)):
        fail(404, 404, "申报单不存在", {"application_id": application_id})
    items = fetch_all(
        """SELECT item_id, application_id, settle_cycle, elder_id, order_id,
                  service_id, service_name, charge_unit, is_subsidizable,
                  order_status, confirm_status, order_amount, service_amount,
                  subsidy_amount, self_pay_amount, work_id, valid_hours, verify_result,
                  policy_name, subsidy_mode, subsidy_standard, subsidy_ratio,
                  trace_result, reconcile_gap, actual_ratio
           FROM vw_M5_SubsidyTrace WHERE application_id = ? ORDER BY item_id""",
        (application_id,))
    return ok({"items": items, "total": len(items)})


# ---------- 二、质量监管 ----------

@router.get("/quality/rectifications")
def list_rectifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1),
    rectify_status: str | None = None,
    rectify_scope: str | None = None,
    restrict_flag: str | None = None,
    org_id: int | None = None,
    caregiver_id: int | None = None,
    keyword: str | None = None,
):
    """整改列表（含 reviewer 姓名 JOIN sys_user；留痕轮数子查询）。"""
    _page(page, page_size)
    where, params = ["1=1"], []

    def add(cond: str, val):
        where.append(cond)
        params.append(val)

    if rectify_status:
        add("r.rectify_status = ?", rectify_status)
    if rectify_scope:
        add("r.rectify_scope = ?", rectify_scope)
    if restrict_flag:
        add("r.restrict_flag = ?", restrict_flag)
    if org_id:
        add("r.org_id = ?", org_id)
    if caregiver_id:
        add("r.caregiver_id = ?", caregiver_id)
    if keyword:
        kw = f"%{keyword}%"
        where.append("(r.problem_desc LIKE ? OR r.rectify_requirement LIKE ?)")
        params.extend([kw, kw])
    cond = " AND ".join(where)

    base = ("""FROM dbo.rectification AS r
               LEFT JOIN dbo.sys_user AS u ON u.user_id = r.reviewer_id
               LEFT JOIN dbo.caregiver AS c ON c.caregiver_id = r.caregiver_id
               LEFT JOIN dbo.service_org AS g ON g.org_id = r.org_id""")
    total = fetch_all(f"SELECT COUNT(*) AS total {base} WHERE {cond}", tuple(params))[0]["total"]
    offset = (page - 1) * page_size
    items = fetch_all(
        f"""SELECT r.rectify_id, r.inspection_id, r.caregiver_id, r.org_id,
                   r.rectify_scope, r.problem_desc, r.rectify_requirement,
                   r.rectify_deadline, r.rectify_status, r.submit_time,
                   r.review_time, r.reviewer_id, u.real_name AS reviewer_name,
                   r.review_result, r.restrict_flag, r.release_time, r.remark,
                   c.caregiver_name, g.org_name,
                   (SELECT COUNT(*) FROM dbo.rectification_review_log AS lg
                     WHERE lg.rectify_id = r.rectify_id) AS review_count
            {base} WHERE {cond}
            ORDER BY r.rectify_id DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY""",
        (*params, offset, page_size))
    return ok({"items": items, "total": total, "page": page, "page_size": page_size})


@router.get("/quality/rectifications/{rectify_id}/logs")
def list_rectification_logs(rectify_id: int):
    """复查留痕（基数 1:0..N，未复查单返回空数组是正常态；review_seq 递增）。"""
    if not fetch_all("SELECT 1 AS ok FROM dbo.rectification WHERE rectify_id = ?", (rectify_id,)):
        fail(404, 404, "整改单不存在", {"rectify_id": rectify_id})
    logs = fetch_all(
        """SELECT lg.review_log_id AS log_id, lg.rectify_id, lg.review_seq, lg.review_result,
                  lg.review_time, lg.reviewer_id, u.real_name AS reviewer_name,
                  lg.remark AS review_remark
           FROM dbo.rectification_review_log AS lg
           LEFT JOIN dbo.sys_user AS u ON u.user_id = lg.reviewer_id
           WHERE lg.rectify_id = ? ORDER BY lg.review_seq""",
        (rectify_id,))
    return ok({"items": logs, "total": len(logs)})


@router.get("/quality/blocks")
def list_blocks():
    """限制看板：机构级 + 护工级（M2 派单模块可直接引用本接口做前置校验）。"""
    org_blocked = fetch_all(
        """SELECT b.org_id, g.org_name, b.blocked_count,
                  b.earliest_deadline, b.latest_deadline, b.latest_problem,
                  b.first_rectify_id
           FROM vw_M5_OrgBlocked AS b
           LEFT JOIN dbo.service_org AS g ON g.org_id = b.org_id
           ORDER BY b.org_id""")
    caregiver_blocked = fetch_all(
        """SELECT b.caregiver_id, c.caregiver_name, b.org_id, g.org_name,
                  b.block_level, b.blocked_count,
                  b.earliest_deadline, b.latest_deadline, b.latest_problem,
                  b.first_rectify_id
           FROM vw_M5_CaregiverBlocked AS b
           LEFT JOIN dbo.caregiver AS c ON c.caregiver_id = b.caregiver_id
           LEFT JOIN dbo.service_org AS g ON g.org_id = b.org_id
           ORDER BY b.caregiver_id""")
    return ok({"org_blocked": org_blocked, "caregiver_blocked": caregiver_blocked})
