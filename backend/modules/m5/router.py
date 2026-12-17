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
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import false, select

from ...dependencies import CurrentPrincipal, RequestSession
from ...pagination import PageParams, PageResult
from ...responses import success
from . import read_adapter as ra
from persistence_python.member5_dao import Member5DAO
from persistence_python.permissions.guards import require
from persistence_python.permissions.roles import REGIONAL_ROLES

router = APIRouter()


def get_m5_dao() -> Member5DAO:
    """M5 DAO 无状态（事务由 RequestSession 管理），每请求新建实例即可。"""
    return Member5DAO()


M5Dao = Annotated[Member5DAO, Depends(get_m5_dao)]


def _conflict_if(condition: bool, message: str):
    """业务冲突以受控字段表达（409 CONFLICT），不依赖数据库异常文本。

    顺序约束（成员2 第三阶段审查意见）：预检查询必须已包含 DataScope 谓词，
    且必须在 RBAC（require）之后执行——范围外对象查不到（不返回 409），
    由 DAO 的归属校验统一报不存在/无权，避免通过 409 差异探测对象存在性。
    """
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
    # 先完成 DataScope（老人/政策可见），再做重复冲突查询；否则 409/201 的差异会
    # 成为范围外对象存在性探针。数据库 UQ_M5_app_once 仍是最终一致性保障。
    dao.require_application_create_scope(session, actor, elder_id=payload.elder_id,
                                         policy_id=payload.policy_id)
    # 受控预检：UQ_M5_app_once（同老人·同政策·同周期）唯一冲突 → 409，不落库层异常
    _conflict_if(
        session.execute(ra.build_dup_application_stmt(
            actor, elder_id=payload.elder_id, policy_id=payload.policy_id,
            settle_cycle=payload.settle_cycle)).scalar_one() > 0,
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
    # 先锁定申报单并校验订单 DataScope，再做重复冲突预检；范围外一律 403，
    # 不因“订单是否已关联/是否同项目”返回不同状态码。
    dao.require_item_create_scope(session, actor, application_id, order_id=payload.order_id)
    # 受控预检（UNIQUE(order_id) 与 52114 同项目语义），冲突以 409 表达：
    # ①同一订单全局只能关联一条补贴明细；②同申报周期内同服务项目不可重复。
    _conflict_if(
        session.execute(ra.build_order_referenced_stmt(
            actor, order_id=payload.order_id)).scalar_one() > 0,
        "订单已关联明细")
    _conflict_if(
        session.execute(ra.build_dup_service_stmt(
            actor, application_id=application_id, order_id=payload.order_id)).scalar_one() > 0,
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

    @model_validator(mode="after")
    def _require_opinion_on_reject(self):
        # 与 DAO audit()「驳回必须填写意见」同口径，避免 ValueError 落成 500。
        if self.action == "驳回" and not (self.opinion and self.opinion.strip()):
            raise ValueError("驳回必须填写意见。")
        return self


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

    voucher_no: str = Field(min_length=1, max_length=30)


@router.post("/subsidy/applications/{application_id}/payment")
def pay_application(request: Request,
                    application_id: Annotated[int, Path(gt=0, le=2147483647)],
                    payload: PaymentRequest,
                    session: RequestSession,
                    actor: CurrentPrincipal,
                    dao: M5Dao):
    require(actor, "subsidy:pay")
    # 受控状态预检（DAO 内同样校验）：非法状态 → 409 而非 500。
    obj = dao.applications.required(session, application_id, actor)
    _conflict_if(obj.audit_status != "审核通过" or obj.pay_status == "已拨付",
                 "仅审核通过且未拨付的申报单可拨付")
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
                       actor: CurrentPrincipal,
                       dao: M5Dao):
    require(actor, "rectification:read")
    # 留痕是整改单的子资源：必须先按主键做 DataScope，否则可凭 rectify_id
    # 枚举其他机构/护工的复查历史。
    dao.require_rectification_scope(session, actor, rectify_id)
    logs, users = ra.review_log_table(), ra.sys_user_table()
    items = _rows(request, ra.build_review_logs_stmt(logs, users, rectify_id), session)
    return success(request, {"items": items, "total": len(items)})


# ---------------------------------------------------------------- 二、质量抽查（查询 + 写入）

class InspectionListParams(PageParams):
    object_type: Literal["订单", "护工"] | None = None
    inspect_result: Literal["合格", "基本合格", "不合格"] | None = None
    inspect_method: Literal["电话回访", "上门核查", "系统稽核"] | None = None
    keyword: str | None = Field(default=None, max_length=50)


@router.get("/quality/inspections")
def list_inspections(request: Request,
                     params: Annotated[InspectionListParams, Query()],
                     session: RequestSession,
                     actor: CurrentPrincipal):
    require(actor, "quality_inspection:read")
    insp, users = ra.inspection_table(), ra.sys_user_table()
    where_kwargs = dict(object_type=params.object_type,
                        inspect_result=params.inspect_result,
                        inspect_method=params.inspect_method, keyword=params.keyword)
    total = session.execute(
        ra.build_inspections_count_stmt(insp, actor, **where_kwargs)).scalar_one()
    items = _rows(request, ra.build_inspections_stmt(
        insp, users, actor, page=params.page, page_size=params.page_size,
        **where_kwargs), session)
    return success(request, PageResult[dict](
        items=items, total=total, page=params.page, page_size=params.page_size))


@router.get("/quality/inspections/{inspection_id}")
def inspection_detail(request: Request,
                      inspection_id: Annotated[int, Path(gt=0, le=2147483647)],
                      session: RequestSession,
                      actor: CurrentPrincipal,
                      dao: M5Dao):
    require(actor, "quality_inspection:read")
    # 归属校验走 DAO（不存在与范围外统一拒绝，避免存在性泄露）。
    dao.inspections.required(session, inspection_id, actor)
    insp, users = ra.inspection_table(), ra.sys_user_table()
    rows = _rows(request, ra.build_inspection_detail_stmt(insp, users, inspection_id), session)
    return success(request, rows[0] if rows else {})


class InspectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    object_type: Literal["订单", "护工"]
    order_id: int | None = Field(default=None, gt=0)
    caregiver_id: int | None = Field(default=None, gt=0)
    inspect_method: Literal["电话回访", "上门核查", "系统稽核"]
    inspect_source: Literal["系统随机", "投诉转办", "专项整治"] | None = None
    inspect_result: Literal["合格", "基本合格", "不合格"]
    score: float | None = Field(default=None, ge=0, le=100)
    authenticity: Literal["真实", "部分真实", "不真实"] | None = None
    problem_tags: str | None = Field(default=None, max_length=100)
    rectify_flag: Literal["Y", "N"] = "N"
    rectify_deadline: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    inspect_status: Literal["待核查", "已完成", "已作废"] = "已完成"
    remark: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _check_target(self):
        # 与 CK_M5_insp_object_exclusive / CK_M5_insp_deadline 同口径的前置校验，
        # 避免把数据库 CHECK 冲突当 500 抛给前端。
        if self.object_type == "订单":
            if self.order_id is None or self.caregiver_id is not None:
                raise ValueError("object_type=订单 时必须且只能提供 order_id。")
        elif self.caregiver_id is None or self.order_id is not None:
            raise ValueError("object_type=护工 时必须且只能提供 caregiver_id。")
        if self.rectify_flag == "Y" and not self.rectify_deadline:
            raise ValueError("rectify_flag=Y 时必须提供 rectify_deadline。")
        return self


@router.post("/quality/inspections")
def create_inspection(request: Request,
                      payload: InspectionCreateRequest,
                      session: RequestSession,
                      actor: CurrentPrincipal,
                      dao: M5Dao):
    # quality_inspection:write 仅授予 CIVIL_SUPERVISOR（roles.py），抽查对象归属由 DAO 校验。
    require(actor, "quality_inspection:write")
    inspection_id = dao.create_inspection(
        session, actor, object_type=payload.object_type,
        order_id=payload.order_id, caregiver_id=payload.caregiver_id,
        inspect_method=payload.inspect_method, inspect_source=payload.inspect_source,
        inspect_result=payload.inspect_result, score=payload.score,
        authenticity=payload.authenticity, problem_tags=payload.problem_tags,
        rectify_flag=payload.rectify_flag, rectify_deadline=payload.rectify_deadline,
        inspect_status=payload.inspect_status, remark=payload.remark)
    return success(request, {"inspection_id": inspection_id}, message="抽查记录已登记")


# ---------------------------------------------------------------- 二、质量监管（写入）

class RectificationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inspection_id: int = Field(gt=0)
    org_id: int = Field(gt=0)
    caregiver_id: int | None = Field(default=None, gt=0)
    problem_desc: str = Field(min_length=1, max_length=200)
    requirement: str = Field(min_length=1, max_length=200)
    deadline: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/quality/rectifications")
def create_rectification(request: Request,
                         payload: RectificationCreateRequest,
                         session: RequestSession,
                         actor: CurrentPrincipal,
                         dao: M5Dao):
    # rectify_scope 由稽核单对象类型推导（DAO/存储过程），restrict_flag 由库层
    # 逻辑管理——Router 不传，与 Member5DAO.create_rectification 签名严格对齐。
    # 授权口径（组长 2026-12-17 统一确认）：rectification:create 授予 CIVIL_SUPERVISOR。
    require(actor, "rectification:create")
    # 受控预检：归属不匹配、同抽查单已有未完结整改（存储过程 52155/52156）→ 409 而非 500。
    inspection, caregiver = dao.require_rectification_create_scope(
        session, actor, inspection_id=payload.inspection_id, org_id=payload.org_id,
        caregiver_id=payload.caregiver_id)
    if caregiver is not None:
        _conflict_if(
            caregiver.org_id != payload.org_id
            or (inspection.caregiver_id is not None and inspection.caregiver_id != payload.caregiver_id),
            "整改护工、机构或抽查对象不匹配")
    _conflict_if(
        session.execute(ra.build_open_rectification_count_stmt(
            ra.rectification_table(), actor, payload.inspection_id)).scalar_one() > 0,
        "该抽查单已存在未完结的整改单")
    rectify_id = dao.create_rectification(
        session, actor, inspection_id=payload.inspection_id, org_id=payload.org_id,
        caregiver_id=payload.caregiver_id, problem_desc=payload.problem_desc,
        requirement=payload.requirement, deadline=payload.deadline)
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
    # 受控状态预检：归属校验 + 仅 待整改/整改中/逾期未改/复查不通过 可提交（与 ⑧ 同口径），
    # 非法状态返回 409，避免 DAO ValueError 落成 500。并发下仍由 ⑧ 内 UPDLOCK 重读兜底。
    obj = dao.rectifications.required(session, rectify_id, actor)
    _conflict_if(obj.rectify_status not in ("待整改", "整改中", "逾期未改", "复查不通过"),
                 "当前状态不允许提交整改")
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
    # 语义校验全部在库层，路由不重复；这里只做受控状态预检（非待复查 → 409 而非 500）。
    require(actor, "rectification:review")
    obj = dao.rectifications.required(session, rectify_id, actor)
    _conflict_if(obj.rectify_status != "待复查" or obj.submit_time is None,
                 "复查仅允许待复查状态")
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
    org_blocked = _rows(request, select_org_blocked(view, orgs, actor), session)
    cview, cgs, orgs2 = ra.caregiver_blocked_tables()
    caregiver_blocked = _rows(request, select_caregiver_blocked(cview, cgs, orgs2, actor), session)
    return success(request, {"org_blocked": org_blocked,
                             "caregiver_blocked": caregiver_blocked})


def _blocked_scope(view, actor, *, caregiver_column=None):
    """限制看板的 DataScope：区域/管理角色全量，机构看本机构，护工看本人。

    视图本身不做权限过滤（M2 派单直接查视图判限制），因此 HTTP 看板必须在
    SQL 层补上与 ``predicate("rectification", ...)`` 相同的范围口径，不能
    把全量机构/护工的限制原因暴露给机构负责人或护工本人。
    """
    if actor.role_code == "SYS_ADMIN" or actor.role_code in REGIONAL_ROLES:
        return None
    if actor.role_code == "ORG_MANAGER":
        return view.c.org_id == actor.org_id if actor.org_id else false()
    if (actor.role_code == "CAREGIVER" and caregiver_column is not None
            and actor.caregiver_id):
        return caregiver_column == actor.caregiver_id
    # 护工看板用 caregiver_id 收敛；机构级限制已由 vw_M5_CaregiverBlocked 展开到本人。
    # 机构看板对护工返回空集，避免暴露其他机构。
    return false()


def select_org_blocked(view, orgs, actor):
    stmt = (select(*(getattr(view, "c")), orgs.c.org_name)
            .select_from(view.outerjoin(orgs, orgs.c.org_id == view.c.org_id))
            .order_by(view.c.org_id))
    scope = _blocked_scope(view, actor)
    return stmt if scope is None else stmt.where(scope)


def select_caregiver_blocked(view, cgs, orgs, actor):
    stmt = (select(*(getattr(view, "c")), cgs.c.caregiver_name, orgs.c.org_name)
            .select_from(view
                         .outerjoin(cgs, cgs.c.caregiver_id == view.c.caregiver_id)
                         .outerjoin(orgs, orgs.c.org_id == view.c.org_id))
            .order_by(view.c.caregiver_id))
    scope = _blocked_scope(view, actor, caregiver_column=view.c.caregiver_id)
    return stmt if scope is None else stmt.where(scope)
