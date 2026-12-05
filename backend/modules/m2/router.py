"""M2 只读路由：GET /orders、GET /orders/{order_id}。

认证与权限的三层分工（都不新造）：

1. 注册层兜底：``RouterProvider(require_auth=True)`` 给每条路由加 ``get_principal``
   → 无/坏令牌在**开会话之前**就 401;
2. 路由层 RBAC：``require(actor, "service_order:read")`` → 403;
3. SQL 层 DataScope：``read_adapter.build_where`` 里的 ``predicate(...)`` → 行级范围。
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from ...dependencies import CurrentPrincipal, RequestSession
from ...pagination import PageResult
from ...responses import success
from .repository import get_order_repository
from .schemas import OrderListParams
from persistence_python.permissions.guards import require

router = APIRouter()

Repository = Annotated[object, Depends(get_order_repository)]


@router.get("/orders")
def list_orders(request: Request,
                params: Annotated[OrderListParams, Query()],
                session: RequestSession,
                actor: CurrentPrincipal,
                repository: Repository):
    require(actor, "service_order:read")
    items, total = repository.list_page(session, actor, params)
    # 响应在会话关闭前由 success() 物化，不返回懒加载对象。
    return success(request, PageResult[dict](
        items=items, total=total, page=params.page, page_size=params.page_size))


@router.get("/orders/{order_id}")
def order_detail(request: Request,
                 order_id: Annotated[int, Path(gt=0, le=2147483647)],
                 session: RequestSession,
                 actor: CurrentPrincipal,
                 repository: Repository):
    # 注意：路径校验用 FastAPI 的 Path(gt=0)，不用 positive_id()——
    # 后者抛普通 ValueError，会被映射成 500 而不是 422。
    require(actor, "service_order:read")
    return success(request, repository.detail(session, actor, order_id))
