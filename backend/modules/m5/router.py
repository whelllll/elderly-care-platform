"""M5 补贴与质量管理 · 路由（查询 + 写入）。

分层与 M2 Router 完全同构（认证与权限的三层分工，都不新造）：
1. 注册层兜底：``RouterProvider(require_auth=True)`` → 无/坏令牌先 401；
2. 路由层 RBAC：``require(actor, ...)``，动作词与 permissions/roles.py 一致；
3. SQL 层 DataScope：``read_adapter`` 内 ``predicate(...)`` 行级下推。

写入接口是 ``Member5DAO`` 的薄层：库层校验（52160/52161/52162/52177 等）都在
``usp_M5_*`` 存储过程内，Router 不重复也不绕过。错误响应遵循公共 B0 策略：
状态码与业务码分离，detail 不透传（SQL 冲突细节不出网）。

真实联调边界（组长 2026-12-05）：替身/测试通过不等于真实接入完成；写入接口的
验收以独立测试库实际调用存储过程的证据为准。
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy import text as sqlalchemy_text

from ...dependencies import CurrentPrincipal, RequestSession
from ...pagination import PageParams, PageResult
from ...responses import success
from . import read_adapter as ra
from persistence_python.member5_dao import Member5DAO
from persistence_python.permissions.guards import require

router = APIRouter()


def get_m5_dao() -> Member5DAO:
    """M5 DAO 无状态（事务由 RequestSession 管理），每请求新建实例即可。"""
    return Member5DAO()


M5Dao = Annotated[Member5DAO, Depends(get_m5_dao)]


def _conflict_if(condition: bool, message: str):
    """业务冲突以受控字段表达（409 CONFLICT），不依赖数据库异常文本。"""
    if condition:
        raise HTTPException(409)  # 文案由公共 errors.py HTTP_STATUS_POLICY 统一给出


def _rows(request: Request, stmt, session) -> list[dict]:
    return [dict(row) for row in session.execute(stmt).mappings()]


# ---------------------------------------------------------------- 一、补贴申报（查询）

class ApplicationListParams(PageParams):
    """申报列表筛选（继承 PageParams：extra=forbid，未声明字段 422）。"""

    settle_cycle: str | None = Field(default=None, max_length=7, pattern=r"^\d{4}-\d{2}$")
    audit_status: str | None = Field(default=None, max_length=10)
    pay_status: Literal["未拨付", "已拨付"] | None = None
    keyword: str | None = Field(default=None, max_length=50)


@router.get("/subsidy/applications")
def list_applications(request: Request,
                      params: Annotated[ApplicationListParams, Query()],
                      session: RequestSession,
                      actor: CurrentPrincipal):
    require(actor, "subsidy_application:read")
    view = ra.application_view()
    where_kwargs = dict(settle_cycle=params.settle_cycle, audit_status=params.audit_status,
                        pay_status=params.pay_status, keyword=params.keyword)
    total = session.execute(
        ra.build_applications_count_stmt(view, actor, **where_kwargs)).scalar_one()
    items = _rows(request, ra.build_applications_stmt(
        view, actor, page=params.page, page_size=params.page_size, **where_kwargs), session)
    return success(request, PageResult[dict](
        items=items, total=total, page=params.page, page_size=params.page_size))


@router.get("/subsidy/applications/{application_id}")
def application_detail(request: Request,
                       application_id: Annotated[int, Path(gt=0, le=2147483647)],
                       session: RequestSession,
                       actor: CurrentPrincipal,
                       dao: M5Dao):
    require(actor, "subsidy_application:read")
    # DAO 内做归属校验（不存在与范围外统一拒绝，避免存在性泄露）。
    return success(request, dict(dao.application_progress(session, actor, application_id)))


@router.get("/subsidy/applications/{application_id}/items")
def application_items(request: Request,
                      application_id: Annotated[int, Path(gt=0, le=2147483647)],
                      session: RequestSession,
                      actor: CurrentPrincipal,
                      dao: M5Dao):
    require(actor, "subsidy_application_item:read")
    items = dao.subsidy_trace(session, actor, application_id)
    return success(request, {"items": [dict(row) for row in items], "total": len(items)})


# ---------------------------------------------------------------- 一、补贴申报（写入）

class ApplicationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    elder_id: int = Field(gt=0)
    policy_id: int = Field(gt=0)
    settle_cycle: str = Field(max_length=7, pattern=r"^\d{4}-\d{2}$")


@router.post("/subsidy/applications")
def create_application(request: Request,
                       payload: ApplicationCreateRequest,
                       session: RequestSession,
                       actor: CurrentPrincipal,
                       dao: M5Dao):
    require(actor, "subsidy:create")
    # 受控预检：UQ_M5_app_once（同老人·同政策·同周期）唯一冲突 → 409，不落库层异常
    _conflict_if(
        session.execute(
            sqlalchemy_text("SELECT 1 FROM dbo.subsidy_application "
                            "WHERE elder_id = :e AND policy_id = :p AND settle_cycle = :c")
            .bindparams(e=payload.elder_id, p=payload.policy_id,
                        c=payload.settle_cycle)).first() is not None,
        "重复申报")
    application_id = dao.create_application(
        session, actor, elder_id=payload.elder_id, policy_id=payload.policy_id,
        settle_cycle=payload.settle_cycle)
    return success(request, {"application_id": application_id}, message="申报创建成功")


class ItemAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: int = Field(gt=0)
    subsidy_amount: float = Field(ge=0)
    self_pay_amount: float = Field(default=0, ge=0)
    work_id: int | None = Field(default=None, gt=0)


@router.post("/subsidy/applications/{application_id}/items")
def add_application_item(request: Request,
                         application_id: Annotated[int, Path(gt=0, le=2147483647)],
                         payload: ItemAddRequest,
                         session: RequestSession,
                         actor: CurrentPrincipal,
                         dao: M5Dao):
    require(actor, "subsidy:details")
    # 受控预检（UNIQUE(order_id) 与 52114 同项目语义），冲突以 409 表达：
    # ①同一订单全局只能关联一条补贴明细；②同申报周期内同服务项目不可重复。
    _conflict_if(
        session.execute(
            sqlalchemy_text("SELECT 1 FROM dbo.subsidy_application_item WHERE order_id = :o")
            .bindparams(o=payload.order_id)).first() is not None,
        "订单已关联明细")
    _conflict_if(
        session.execute(
            sqlalchemy_text("""SELECT 1 FROM dbo.subsidy_application_item AS i
                               JOIN dbo.service_order AS o ON o.order_id = i.order_id
                               JOIN dbo.subsidy_application AS a ON a.application_id = i.application_id
                               WHERE i.application_id = :aid
                                 AND o.service_id = (SELECT service_id FROM dbo.service_order
                                                     WHERE order_id = :oid)""")
            .bindparams(aid=application_id, oid=payload.order_id)).first() is not None,
        "同项目已申报")
    dao.add_item(session, actor, application_id, order_id=payload.order_id,
                 subsidy_amount=payload.subsidy_amount,
                 self_pay_amount=payload.self_pay_amount, work_id=payload.work_id)
    return success(request, {"application_id": application_id}, message="明细已登记")


class AuditAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignee_id: int = Field(gt=0)


@router.post("/subsidy/applications/{application_id}/assign-auditor")
def assign_auditor(request: Request,
                   application_id: Annotated[int, Path(gt=0, le=2147483647)],
                   payload: AuditAssignRequest,
                   session: RequestSession,
                   actor: CurrentPrincipal,
                   dao: M5Dao):
    require(actor, "subsidy:assign")
    dao.assign_auditor(session, actor, application_id, payload.assignee_id)
    return success(request, {"application_id": application_id}, message="已指派审核人")


class AuditActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["通过", "驳回", "退回补正"]
    opinion: str | None = Field(default=None, max_length=200)


@router.post("/subsidy/applications/{application_id}/audit")
def audit_application(request: Request,
                      application_id: Annotated[int, Path(gt=0, le=2147483647)],
                      payload: AuditActionRequest,
                      session: RequestSession,
                      actor: CurrentPrincipal,
                      dao: M5Dao):
    # 初审/复审节点由 DAO 内 audit_stage 校验，RBAC 只拦角色。
    require(actor, "subsidy:audit")
    dao.audit(session, actor, application_id, action=payload.action, opinion=payload.opinion)
    return success(request, {"application_id": application_id}, message="审核完成")


class PaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voucher_no: str = Field(max_length=30)


@router.post("/subsidy/applications/{application_id}/payment")
def pay_application(request: Request,
                    application_id: Annotated[int, Path(gt=0, le=2147483647)],
                    payload: PaymentRequest,
                    session: RequestSession,
                    actor: CurrentPrincipal,
                    dao: M5Dao):
    require(actor, "subsidy:pay")
    dao.pay(session, actor, application_id, payload.voucher_no)
    return success(request, {"application_id": application_id}, message="拨付已登记")


# ---------------------------------------------------------------- 二、质量监管（查询）

class RectificationListParams(PageParams):
    rectify_status: str | None = Field(default=None, max_length=10)
    rectify_scope: Literal["护工", "机构"] | None = None
    restrict_flag: Literal["Y", "N"] | None = None
    org_id: int | None = Field(default=None, gt=0)
    caregiver_id: int | None = Field(default=None, gt=0)


@router.get("/quality/rectifications")
def list_rectifications(request: Request,
                        params: Annotated[RectificationListParams, Query()],
                        session: RequestSession,
                        actor: CurrentPrincipal):
    require(actor, "rectification:read")
    rect, users = ra.rectification_table(), ra.sys_user_table()
    where_kwargs = dict(rectify_status=params.rectify_status,
                        rectify_scope=params.rectify_scope,
                        restrict_flag=params.restrict_flag,
                        org_id=params.org_id, caregiver_id=params.caregiver_id)
    total = session.execute(
        ra.build_rectifications_count_stmt(rect, actor, **where_kwargs)).scalar_one()
    items = _rows(request, ra.build_rectifications_stmt(
        rect, users, actor, page=params.page, page_size=params.page_size,
        **where_kwargs), session)
    return success(request, PageResult[dict](
        items=items, total=total, page=params.page, page_size=params.page_size))


@router.get("/quality/rectifications/{rectify_id}/logs")
def rectification_logs(request: Request,
                       rectify_id: Annotated[int, Path(gt=0, le=2147483647)],
                       session: RequestSession,
                       actor: CurrentPrincipal):
    require(actor, "rectification:read")
    logs, users = ra.review_log_table(), ra.sys_user_table()
    items = _rows(request, ra.build_review_logs_stmt(logs, users, rectify_id), session)
    return success(request, {"items": items, "total": len(items)})


# ---------------------------------------------------------------- 二、质量监管（写入）

class RectificationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inspection_id: int = Field(gt=0)
    org_id: int = Field(gt=0)
    caregiver_id: int | None = Field(default=None, gt=0)
    rectify_scope: Literal["护工", "机构"]
    problem_desc: str = Field(min_length=1, max_length=200)
    rectify_requirement: str = Field(min_length=1, max_length=200)
    rectify_deadline: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    restrict_flag: Literal["Y", "N"] = "N"


@router.post("/quality/rectifications")
def create_rectification(request: Request,
                         payload: RectificationCreateRequest,
                         session: RequestSession,
                         actor: CurrentPrincipal,
                         dao: M5Dao):
    require(actor, "rectification:create")
    rectify_id = dao.create_rectification(
        session, actor, inspection_id=payload.inspection_id, org_id=payload.org_id,
        caregiver_id=payload.caregiver_id, rectify_scope=payload.rectify_scope,
        problem_desc=payload.problem_desc,
        rectify_requirement=payload.rectify_requirement,
        rectify_deadline=payload.rectify_deadline, restrict_flag=payload.restrict_flag)
    return success(request, {"rectify_id": rectify_id}, message="整改单已创建")


class RectificationSubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    submit_note: str | None = Field(default=None, max_length=200)


@router.post("/quality/rectifications/{rectify_id}/submit")
def submit_rectification(request: Request,
                         rectify_id: Annotated[int, Path(gt=0, le=2147483647)],
                         payload: RectificationSubmitRequest,
                         session: RequestSession,
                         actor: CurrentPrincipal,
                         dao: M5Dao):
    require(actor, "rectification:submit")
    dao.submit_rectification(session, actor, rectify_id, payload.submit_note)
    return success(request, {"rectify_id": rectify_id}, message="整改已提交")


class RectificationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_result: Literal["通过", "不通过", "部分通过"]
    remark: str | None = Field(default=None, max_length=200)


@router.post("/quality/rectifications/{rectify_id}/review")
def review_rectification(request: Request,
                         rectify_id: Annotated[int, Path(gt=0, le=2147483647)],
                         payload: RectificationReviewRequest,
                         session: RequestSession,
                         actor: CurrentPrincipal,
                         dao: M5Dao):
    # 复查仅允许「待复查」（52162）、结论唯一写入路径=存储过程（旁路直改 52177），
    # 语义校验全部在库层，路由不重复。
    require(actor, "rectification:review")
    dao.review_rectification(session, actor, rectify_id,
                             review_result=payload.review_result, remark=payload.remark)
    return success(request, {"rectify_id": rectify_id}, message="复查结论已登记")


# ---------------------------------------------------------------- 三、限制看板（查询）

@router.get("/quality/blocks")
def list_blocks(request: Request,
                session: RequestSession,
                actor: CurrentPrincipal):
    require(actor, "rectification:read")
    view, orgs = ra.org_blocked_tables()
    org_blocked = _rows(request, select_org_blocked(view, orgs), session)
    cview, cgs, orgs2 = ra.caregiver_blocked_tables()
    caregiver_blocked = _rows(request, select_caregiver_blocked(cview, cgs, orgs2), session)
    return success(request, {"org_blocked": org_blocked,
                             "caregiver_blocked": caregiver_blocked})


def select_org_blocked(view, orgs):
    return (select(*(getattr(view, "c")), orgs.c.org_name)
            .select_from(view.outerjoin(orgs, orgs.c.org_id == view.c.org_id))
            .order_by(view.c.org_id))


def select_caregiver_blocked(view, cgs, orgs):
    return (select(*(getattr(view, "c")), cgs.c.caregiver_name, orgs.c.org_name)
            .select_from(view
                         .outerjoin(cgs, cgs.c.caregiver_id == view.c.caregiver_id)
                         .outerjoin(orgs, orgs.c.org_id == view.c.org_id))
            .order_by(view.c.caregiver_id))
