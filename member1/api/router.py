"""成员2挂载create_router(open_context)；默认拒绝访问，无隐式连接或Mock身份。"""
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal
from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from persistence_python.errors import AccessDenied, AuthenticationError
from .schemas import ElderCreate, ElderUpdate
from .service import ElderService


@dataclass(frozen=True)
class RequestContext:
    session: object
    actor: object


@contextmanager
def unavailable(request):
    raise HTTPException(503, detail={"code": "M1_NOT_CONFIGURED", "message": "公共鉴权和数据库工作单元尚未接入", "details": None})
    yield


def create_router(open_context=unavailable, service=None):
    """open_context(request)必须返回contextmanager：服务端身份+事务，正常退出提交，异常回滚。"""
    api = APIRouter(prefix="/api/m1/elders", tags=["M1老人档案"])
    service = service or ElderService()

    def invoke(request, operation):
        try:
            # 在退出工作单元（提交成功）后返回，提交失败不能先发送成功响应。
            with open_context(request) as ctx:
                result = operation(ctx.session, ctx.actor)
            return {"code": "SUCCESS", "message": "成功", "data": result}
        except (AccessDenied, AuthenticationError) as exc:
            raise HTTPException(exc.status_code, detail={"code": "AUTHENTICATION_REQUIRED" if exc.status_code == 401 else "ACCESS_DENIED", "message": str(exc), "details": None}) from exc
        except IntegrityError as exc:
            raise HTTPException(409, detail={"code": "DATA_CONFLICT", "message": "身份证重复或数据不满足数据库约束", "details": None}) from exc
        except SQLAlchemyError as exc:
            raise HTTPException(503, detail={"code": "DATABASE_UNAVAILABLE", "message": "数据库暂不可用，请联系维护人员", "details": None}) from exc

    @api.get("")
    def elders(request: Request, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200), keyword: str = Query("", max_length=50), status: Literal["正常", "迁出", "注销"] | None = None, community_name: str = Query("", max_length=50)):
        return invoke(request, lambda s, a: service.list(s, a, page=page, page_size=page_size, keyword=keyword.strip(), status=status, community_name=community_name.strip()))

    @api.get("/{elder_id}")
    def detail(request: Request, elder_id: int):
        if elder_id < 1:
            raise HTTPException(422, detail="elder_id必须为正整数")
        return invoke(request, lambda s, a: service.detail(s, a, elder_id))

    def related(request, elder_id, kind, page, page_size):
        if elder_id < 1:
            raise HTTPException(422, detail="elder_id必须为正整数")
        return invoke(request, lambda s, a: service.related(s, a, elder_id, kind, page, page_size))

    @api.get("/{elder_id}/assessments")
    def assessments(request: Request, elder_id: int, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200)):
        return related(request, elder_id, "assessments", page, page_size)

    @api.get("/{elder_id}/care-plans")
    def care_plans(request: Request, elder_id: int, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200)):
        return related(request, elder_id, "care-plans", page, page_size)

    @api.post("", status_code=201)
    def create(request: Request, data: ElderCreate):
        return invoke(request, lambda s, a: service.create(s, a, data))

    @api.put("/{elder_id}")
    def update(request: Request, elder_id: int, data: ElderUpdate):
        if elder_id < 1:
            raise HTTPException(422, detail="elder_id必须为正整数")
        return invoke(request, lambda s, a: service.update(s, a, elder_id, data))

    return api
