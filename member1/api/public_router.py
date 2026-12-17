"""M1 公共后端接入：以成员2的 9797052 为核对基准。

不创建连接、SessionStore 或事务；不在本模块注册全局异常处理器。
由公共 module_index 的维护者注册 provider；旧 app.py 仅用于历史独立测试。
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import Field
from sqlalchemy.exc import IntegrityError

from backend.dependencies import CurrentPrincipal, RequestSession
from backend.pagination import PageParams, PageResult
from backend.registry import RouterProvider
from backend.responses import success
from persistence_python.permissions import require
from .schemas import AssessmentFields, ElderCreate, ElderUpdate
from .service import ElderService


class ElderListParams(PageParams):
    """分页和业务筛选必须放在同一个模型，避免 extra=forbid 误拒。"""
    keyword: str = Field(default="", max_length=50)
    status: Literal["正常", "迁出", "注销"] | None = None
    community_name: str = Field(default="", max_length=50)


def get_elder_service():
    # 构造 DAO 不连接数据库；表反射仍由公共 Runtime 的初始化负责。
    return ElderService()


Service = Annotated[ElderService, Depends(get_elder_service)]
ElderId = Annotated[int, Path(gt=0, le=2147483647)]
AssessmentId = Annotated[int, Path(gt=0, le=2147483647)]
router = APIRouter()


@router.get("/elders")
def list_elders(request: Request, params: Annotated[ElderListParams, Query()],
                session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "elder_profile:read")
    result = service.list(session, actor, page=params.page, page_size=params.page_size,
                          keyword=params.keyword.strip(), status=params.status,
                          community_name=params.community_name.strip())
    # 业务层先脱敏并转为白名单 dict；success 在会话关闭前完成日期等物化。
    return success(request, PageResult[dict](**result))


@router.get("/elders/{elder_id}")
def elder_detail(request: Request, elder_id: ElderId,
                 session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "elder_profile:read")
    # required() 将不存在和越权合并为 403，不扩大档案数据范围。
    return success(request, service.detail(session, actor, elder_id))


@router.get("/elders/{elder_id}/assessments")
def assessments(request: Request, elder_id: ElderId, params: Annotated[PageParams, Query()],
                session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "elder_profile:read")
    require(actor, "ability_assessment:read")
    return success(request, PageResult[dict](**service.related(
        session, actor, elder_id, "assessments", params.page, params.page_size)))


@router.get("/elders/{elder_id}/care-plans")
def care_plans(request: Request, elder_id: ElderId, params: Annotated[PageParams, Query()],
               session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "elder_profile:read")
    require(actor, "care_plan:read")
    return success(request, PageResult[dict](**service.related(
        session, actor, elder_id, "care-plans", params.page, params.page_size)))


@router.post("/elders", status_code=201)
def create_elder(request: Request, data: ElderCreate,
                 session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "elder_profile:write")
    try:
        return success(request, service.create(session, actor, data))
    except IntegrityError:
        # 抛异常让公共工作单元回滚；公共处理器只输出固定 CONFLICT 文案。
        raise HTTPException(409) from None


@router.put("/elders/{elder_id}")
def update_elder(request: Request, elder_id: ElderId, data: ElderUpdate,
                 session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "elder_profile:write")
    try:
        return success(request, service.update(session, actor, elder_id, data))
    except IntegrityError:
        raise HTTPException(409) from None


@router.delete("/elders/{elder_id}")
def delete_elder(request: Request, elder_id: ElderId, session: RequestSession,
                 actor: CurrentPrincipal, service: Service):
    require(actor, "elder_profile:write")
    try:
        # 保留 FK 的 NO ACTION，已有业务关联时拒绝整笔删除。
        return success(request, service.delete(session, actor, elder_id))
    except IntegrityError:
        raise HTTPException(409) from None


@router.post("/elders/{elder_id}/assessments", status_code=201)
def create_assessment(request: Request, elder_id: ElderId, data: AssessmentFields,
                      session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "ability_assessment:write")
    return success(request, service.create_assessment(session, actor, elder_id, data))


@router.put("/elders/{elder_id}/assessments/{assessment_id}")
def update_assessment(request: Request, elder_id: ElderId, assessment_id: AssessmentId,
                      data: AssessmentFields, session: RequestSession,
                      actor: CurrentPrincipal, service: Service):
    require(actor, "ability_assessment:write")
    return success(request, service.update_assessment(session, actor, elder_id, assessment_id, data))


@router.delete("/elders/{elder_id}/assessments/{assessment_id}")
def delete_assessment(request: Request, elder_id: ElderId, assessment_id: AssessmentId,
                      session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, "ability_assessment:write")
    return success(request, service.delete_assessment(session, actor, elder_id, assessment_id))


# 前缀由公共注册层拼接成 /api/m1；保留默认 require_auth=True。
provider = RouterProvider("m1", router, "/m1")
