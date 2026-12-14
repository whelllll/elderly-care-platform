"""M2 订单列表、详情、创建与主生命周期 HTTP 路由。

认证与权限三层分工：
1. 注册层：``RouterProvider(require_auth=True)`` → 无/坏令牌先 401；
2. 路由层：``require(actor, "order:*")`` → 403；
3. 服务层：DAO 的 ``BaseDAO.required`` / ``predicate`` 做 DataScope，越权与不存在
   统一 ``AccessDenied``(403)，不产生 404/403 差异。

错误语义（E2-A/B 边界）：
* 已完成权限/范围校验后的已知状态冲突 → ``BusinessConflict``(409)；
* 输入/跨字段校验失败 → 422；
* 未知数据库异常仍由公共 handler 脱敏 500，不按 SQL 错误号全局映射。
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from ...dependencies import CurrentPrincipal, RequestSession
from ...pagination import PageResult
from ...responses import success
from persistence_python.permissions.guards import require
from .repository import get_order_repository
from .schemas import (AcceptRequest, CancelRequest, CompleteRequest, DispatchChangeRequest,
                      DispatchRequest, OrderCreateRequest, OrderListParams, ReassignRequest,
                      ServiceItemParams, StartRequest)
from .service import M2OrderService

router = APIRouter()


def get_order_service() -> M2OrderService:
    return M2OrderService()


OrderService = Annotated[M2OrderService, Depends(get_order_service)]
Repository = Annotated[object, Depends(get_order_repository)]
OrderId = Annotated[int, Path(gt=0, le=2147483647)]


@router.get("/service-items")
def list_service_items(request: Request, params: Annotated[ServiceItemParams, Query()],
                       session: RequestSession, actor: CurrentPrincipal, repository: Repository):
    require(actor, "service_item:read")
    items, total = repository.service_items(session, actor, params)
    return success(request, PageResult[dict](
        items=items, total=total, page=params.page, page_size=params.page_size))


@router.get("/orders")
def list_orders(request: Request,
                params: Annotated[OrderListParams, Query()],
                session: RequestSession,
                actor: CurrentPrincipal,
                repository: Repository):
    require(actor, "service_order:read")
    items, total = repository.list_page(session, actor, params)
    return success(request, PageResult[dict](
        items=items, total=total, page=params.page, page_size=params.page_size))


@router.get("/orders/{order_id}")
def order_detail(request: Request,
                 order_id: OrderId,
                 session: RequestSession,
                 actor: CurrentPrincipal,
                 repository: Repository):
    # 不存在与越权统一由 orders.required() → AccessDenied(403)，不新增 404 枚举面。
    require(actor, "service_order:read")
    return success(request, repository.detail(session, actor, order_id))


def _execute(call):
    """Map input errors to 422; preserve controlled conflicts for the common handler."""
    try:
        return call()
    except ValueError:
        raise HTTPException(422) from None


@router.post("/orders", status_code=201)
def create_order(request: Request,
                 payload: OrderCreateRequest,
                 session: RequestSession,
                 actor: CurrentPrincipal,
                 service: OrderService):
    require(actor, "order:create")
    order_id = _execute(lambda: service.create_order(
        session, actor, elder_id=payload.elder_id, service_id=payload.service_id,
        appointment_time=payload.appointment_time, service_address=payload.service_address,
        latitude=payload.latitude, longitude=payload.longitude, radius_m=payload.radius_m,
        remark=payload.remark, order_channel=payload.order_channel))
    return success(request, {"order_id": order_id}, message="订单创建成功")


@router.post("/orders/{order_id}/dispatch")
def dispatch_order(request: Request,
                   order_id: OrderId,
                   payload: DispatchRequest,
                   session: RequestSession,
                   actor: CurrentPrincipal,
                   service: OrderService):
    require(actor, "order:dispatch")
    dispatch_id = _execute(lambda: service.dispatch(
        session, actor, order_id, payload.caregiver_id, reason=payload.reason))
    return success(request, {"order_id": order_id, "dispatch_id": dispatch_id},
                   message="派单成功")


def _change(request, session, actor, service, order_id, action, payload, message):
    require(actor, "order:" + action.lower())
    result = _execute(lambda: service.change_assignment(
        session, actor, order_id, action, **payload.model_dump()))
    data = {"order_id": order_id}
    if action != "CANCEL":
        data["dispatch_id"] = result
    return success(request, data, message=message)


@router.post("/orders/{order_id}/reassign")
def reassign_order(request: Request, order_id: OrderId, payload: ReassignRequest,
                   session: RequestSession, actor: CurrentPrincipal, service: OrderService):
    return _change(request, session, actor, service, order_id, "REASSIGN", payload, "改派成功")


@router.post("/orders/{order_id}/reject")
def reject_order(request: Request, order_id: OrderId, payload: DispatchChangeRequest,
                 session: RequestSession, actor: CurrentPrincipal, service: OrderService):
    return _change(request, session, actor, service, order_id, "REJECT", payload, "已拒单")


@router.post("/orders/{order_id}/withdraw")
def withdraw_order(request: Request, order_id: OrderId, payload: DispatchChangeRequest,
                   session: RequestSession, actor: CurrentPrincipal, service: OrderService):
    return _change(request, session, actor, service, order_id, "WITHDRAW", payload, "派单已撤回")


@router.post("/orders/{order_id}/cancel")
def cancel_order(request: Request, order_id: OrderId, payload: CancelRequest,
                 session: RequestSession, actor: CurrentPrincipal, service: OrderService):
    return _change(request, session, actor, service, order_id, "CANCEL", payload, "订单已取消")


@router.post("/orders/{order_id}/accept")
def accept_order(request: Request,
                 order_id: OrderId,
                 payload: AcceptRequest,
                 session: RequestSession,
                 actor: CurrentPrincipal,
                 service: OrderService):
    require(actor, "order:accept")
    dispatch_id = _execute(lambda: service.accept(
        session, actor, order_id, payload.dispatch_id))
    return success(request, {"order_id": order_id, "dispatch_id": dispatch_id},
                   message="接单成功")


@router.post("/orders/{order_id}/start")
def start_order(request: Request,
                order_id: OrderId,
                payload: StartRequest,
                session: RequestSession,
                actor: CurrentPrincipal,
                service: OrderService):
    require(actor, "order:start")
    dispatch_id = _execute(lambda: service.start(
        session, actor, order_id, payload.dispatch_id))
    return success(request, {"order_id": order_id, "dispatch_id": dispatch_id},
                   message="服务已开始")


@router.post("/orders/{order_id}/complete")
def complete_order(request: Request,
                   order_id: OrderId,
                   payload: CompleteRequest,
                   session: RequestSession,
                   actor: CurrentPrincipal,
                   service: OrderService):
    require(actor, "order:complete")
    dispatch_id = _execute(lambda: service.complete(
        session, actor, order_id, payload.dispatch_id,
        confirmed=payload.confirmed, service_record=payload.service_record))
    return success(request, {"order_id": order_id, "dispatch_id": dispatch_id},
                   message="订单已完成")
