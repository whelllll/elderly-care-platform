"""M4 健康监测与应急响应 HTTP Router。

认证与权限三层分工：
1. 注册层：公共 RouterProvider(require_auth=True) → 无/坏令牌 401；
2. 路由层：require(actor, "monitor_device:read" 等) → 403；
3. SQL 层：predicate(table_name, columns, actor) 做行级 DataScope。

写操作复用 Member4DAO 与既有存储过程 sp_raise_emergency /
sp_accept_emergency / sp_close_emergency，不重复实现状态机。
"""
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select

from ...dependencies import CurrentPrincipal, RequestSession
from ...pagination import PageParams, PageResult
from ...responses import success
from persistence_python.member4_dao import Member4DAO
from persistence_python.permissions.data_scope import predicate
from persistence_python.permissions.guards import require

router = APIRouter()
MAX_INT = 2147483647
EventId = Annotated[int, Path(gt=0, le=MAX_INT)]
ElderId = Annotated[int, Path(gt=0, le=MAX_INT)]

TRIGGER_SOURCES = ("设备告警", "家属呼叫", "主动上报")
EVENT_LEVELS = ("一般", "重要", "紧急")
INDICATOR_TYPES = ("收缩压", "舒张压", "心率", "血氧", "跌倒告警")
DATA_SOURCES = ("设备自动上传", "人工录入")
EVENT_STATUSES = ("待响应", "处置中", "已闭环", "已误报")
DEVICE_STATUSES = ("正常", "故障", "报废")


def _tables():
    from persistence_python.models import TABLE_MODELS
    return (TABLE_MODELS["monitor_device"].__table__,
            TABLE_MODELS["vital_sign"].__table__,
            TABLE_MODELS["emergency_event"].__table__,
            TABLE_MODELS["elder_profile"].__table__,
            TABLE_MODELS["sys_user"].__table__)


def _error422():
    raise HTTPException(422)


def _event_status_conflict():
    raise HTTPException(409)


class DeviceListParams(PageParams):
    """设备筛选参数；extra=forbid，未声明字段 422。"""
    status: Literal["正常", "故障", "报废"] | None = None
    active_only: bool | None = None


class VitalListParams(PageParams):
    indicator_type: Literal["收缩压", "舒张压", "心率", "血氧", "跌倒告警"] | None = None
    is_abnormal: bool | None = None
    from_time: datetime | None = None
    to_time: datetime | None = None


class EventListParams(PageParams):
    event_status: Literal["待响应", "处置中", "已闭环", "已误报"] | None = None
    event_level: Literal["一般", "重要", "紧急"] | None = None


class AllEventListParams(EventListParams):
    """全量事件查询：可选按老人过滤，DataScope 仍由 predicate 强制。"""
    elder_id: int | None = Field(default=None, gt=0, le=MAX_INT)


class EventCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    elder_id: int = Field(gt=0, le=MAX_INT)
    trigger_source: Literal["设备告警", "家属呼叫", "主动上报"]
    event_level: Literal["一般", "重要", "紧急"]
    happen_time: datetime


class EventCloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    arrive_time: datetime
    dispose_result: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class VitalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: int = Field(gt=0, le=MAX_INT)
    collect_time: datetime
    indicator_type: Literal["收缩压", "舒张压", "心率", "血氧", "跌倒告警"]
    indicator_value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    data_source: Literal["设备自动上传", "人工录入"]


def _rows(session, stmt):
    return [dict(row) for row in session.execute(stmt).mappings().all()]


def _page_result(items, total, params):
    return PageResult[dict](items=items, total=int(total or 0), page=params.page, page_size=params.page_size)


# ---------------------------------------------------------------- 设备
@router.get("/elders/{elder_id}/devices")
def list_devices(request: Request, elder_id: ElderId,
                 params: Annotated[DeviceListParams, Query()],
                 session: RequestSession, actor: CurrentPrincipal):
    require(actor, "monitor_device:read")
    dev, _, _, elder, _ = _tables()
    c, e = dev.c, elder.c
    filters = [predicate("monitor_device", c, actor), c.elder_id == elder_id]
    if params.status is not None:
        filters.append(c.device_status == params.status)
    if params.active_only is True:
        filters.append(c.unbind_time.is_(None))
    total = session.scalar(select(func.count()).select_from(dev).where(*filters))
    stmt = (select(c.device_id, c.elder_id, c.device_type, c.install_position,
                   c.bind_time, c.unbind_time, c.device_status, c.device_sn,
                   c.created_at, c.updated_at, e.elder_name)
            .select_from(dev.join(elder, dev.c.elder_id == elder.c.elder_id))
            .where(*filters)
            .order_by(c.bind_time.desc(), c.device_id.desc())
            .offset((params.page - 1) * params.page_size).limit(params.page_size))
    return success(request, _page_result(_rows(session, stmt), total, params))


# ---------------------------------------------------------------- 体征
@router.get("/elders/{elder_id}/vitals")
def list_vitals(request: Request, elder_id: ElderId,
                params: Annotated[VitalListParams, Query()],
                session: RequestSession, actor: CurrentPrincipal):
    require(actor, "vital_sign:read")
    _, vt, _, elder, _ = _tables()
    c, e = vt.c, elder.c
    filters = [predicate("vital_sign", c, actor), c.elder_id == elder_id]
    if params.indicator_type is not None:
        filters.append(c.indicator_type == params.indicator_type)
    if params.is_abnormal is not None:
        filters.append(c.is_abnormal == params.is_abnormal)
    if params.from_time is not None:
        filters.append(c.collect_time >= params.from_time)
    if params.to_time is not None:
        filters.append(c.collect_time <= params.to_time)
    if params.from_time and params.to_time and params.from_time > params.to_time:
        _error422()
    total = session.scalar(select(func.count()).select_from(vt).where(*filters))
    stmt = (select(c.vital_id, c.device_id, c.elder_id, c.collect_time, c.indicator_type,
                   c.indicator_value, c.is_abnormal, c.data_source, c.created_at, e.elder_name)
            .select_from(vt.join(elder, c.elder_id == elder.c.elder_id))
            .where(*filters)
            .order_by(c.collect_time.desc(), c.vital_id.desc())
            .offset((params.page - 1) * params.page_size).limit(params.page_size))
    return success(request, _page_result(_rows(session, stmt), total, params))


# ---------------------------------------------------------------- 事件
@router.get("/elders/{elder_id}/events")
def list_events(request: Request, elder_id: ElderId,
                params: Annotated[EventListParams, Query()],
                session: RequestSession, actor: CurrentPrincipal):
    require(actor, "emergency_event:read")
    _, _, ev, elder, users = _tables()
    c, e, u = ev.c, elder.c, users.c
    filters = [predicate("emergency_event", c, actor), c.elder_id == elder_id]
    if params.event_status is not None:
        filters.append(c.event_status == params.event_status)
    if params.event_level is not None:
        filters.append(c.event_level == params.event_level)
    total = session.scalar(select(func.count()).select_from(ev).where(*filters))
    stmt = (select(c.event_id, c.elder_id, c.trigger_source, c.event_level, c.happen_time,
                   c.response_deadline, c.responder_id, c.arrive_time, c.event_status,
                   c.dispose_result, c.close_time, c.created_at, c.updated_at,
                   e.elder_name, u.real_name.label("responder_name"))
            .select_from(ev.join(elder, c.elder_id == elder.c.elder_id)
                         .outerjoin(users, c.responder_id == users.c.user_id))
            .where(*filters)
            .order_by(c.happen_time.desc(), c.event_id.desc())
            .offset((params.page - 1) * params.page_size).limit(params.page_size))
    return success(request, _page_result(_rows(session, stmt), total, params))


@router.get("/events")
def list_all_events(request: Request,
                    params: Annotated[AllEventListParams, Query()],
                    session: RequestSession, actor: CurrentPrincipal):
    """跨老人事件列表。

    老人/家属、护理员、社区管理员等只看 predicate 允许范围内的数据；
    ``elder_id`` 只是可选过滤条件，不构成权限绕过。
    """
    require(actor, "emergency_event:read")
    _, _, ev, elder, users = _tables()
    c, e, u = ev.c, elder.c, users.c
    filters = [predicate("emergency_event", c, actor)]
    if params.elder_id is not None:
        filters.append(c.elder_id == params.elder_id)
    if params.event_status is not None:
        filters.append(c.event_status == params.event_status)
    if params.event_level is not None:
        filters.append(c.event_level == params.event_level)
    total = session.scalar(select(func.count()).select_from(ev).where(*filters))
    stmt = (select(c.event_id, c.elder_id, c.trigger_source, c.event_level, c.happen_time,
                   c.response_deadline, c.responder_id, c.arrive_time, c.event_status,
                   c.dispose_result, c.close_time, c.created_at, c.updated_at,
                   e.elder_name, u.real_name.label("responder_name"))
            .select_from(ev.join(elder, c.elder_id == elder.c.elder_id)
                         .outerjoin(users, c.responder_id == users.c.user_id))
            .where(*filters)
            .order_by(c.happen_time.desc(), c.event_id.desc())
            .offset((params.page - 1) * params.page_size).limit(params.page_size))
    return success(request, _page_result(_rows(session, stmt), total, params))


@router.get("/events/{event_id}")
def event_detail(request: Request, event_id: EventId,
                 session: RequestSession, actor: CurrentPrincipal):
    require(actor, "emergency_event:read")
    dao = Member4DAO()
    # 复用 required：不存在/范围外统一 403，不泄露对象存在性。
    dao.emergencies.required(session, event_id, actor)
    _, _, ev, elder, users = _tables()
    c, e, u = ev.c, elder.c, users.c
    stmt = (select(c.event_id, c.elder_id, c.trigger_source, c.event_level, c.happen_time,
                   c.response_deadline, c.responder_id, c.arrive_time, c.event_status,
                   c.dispose_result, c.close_time, c.created_at, c.updated_at,
                   e.elder_name, u.real_name.label("responder_name"))
            .select_from(ev.join(elder, c.elder_id == elder.c.elder_id)
                         .outerjoin(users, c.responder_id == users.c.user_id))
            .where(c.event_id == event_id, predicate("emergency_event", c, actor)))
    row = session.execute(stmt).mappings().one_or_none()
    if row is None:
        raise HTTPException(404)
    return success(request, dict(row))


@router.post("/events", status_code=201)
def raise_event(request: Request, payload: EventCreateRequest,
                session: RequestSession, actor: CurrentPrincipal):
    require(actor, "emergency:raise")
    try:
        event_id = Member4DAO().raise_emergency(
            session, actor, elder_id=payload.elder_id,
            trigger_source=payload.trigger_source, event_level=payload.event_level,
            happen_time=payload.happen_time)
    except ValueError:
        _error422()
    return success(request, {"event_id": event_id}, message="事件已登记")


@router.post("/events/{event_id}/accept")
def accept_event(request: Request, event_id: EventId,
                 session: RequestSession, actor: CurrentPrincipal):
    require(actor, "emergency:accept")
    dao = Member4DAO()
    obj = dao.emergencies.required(session, event_id, actor)
    if obj.event_status != "待响应":
        _event_status_conflict()
    try:
        dao.accept_emergency(session, actor, event_id)
    except ValueError:
        _error422()
    return success(request, {"event_id": event_id, "event_status": "处置中"}, message="已接单")


@router.post("/events/{event_id}/close")
def close_event(request: Request, event_id: EventId, payload: EventCloseRequest,
                session: RequestSession, actor: CurrentPrincipal):
    require(actor, "emergency:close")
    dao = Member4DAO()
    obj = dao.emergencies.required(session, event_id, actor)
    if obj.event_status != "处置中":
        _event_status_conflict()
    if payload.arrive_time < obj.happen_time:
        _error422()
    try:
        dao.close_emergency(session, actor, event_id,
                            arrive_time=payload.arrive_time,
                            dispose_result=payload.dispose_result)
    except ValueError:
        _error422()
    return success(request, {"event_id": event_id, "event_status": "已闭环"}, message="事件已闭环")


# ---------------------------------------------------------------- 体征写入（P1）
@router.post("/elders/{elder_id}/vitals", status_code=201)
def create_vital(request: Request, elder_id: ElderId, payload: VitalCreateRequest,
                 session: RequestSession, actor: CurrentPrincipal):
    require(actor, "vital_sign:write")
    try:
        obj = Member4DAO().record_vital(
            session, actor, device_id=payload.device_id, elder_id=elder_id,
            collect_time=payload.collect_time, indicator_type=payload.indicator_type,
            indicator_value=payload.indicator_value, data_source=payload.data_source)
    except ValueError:
        _error422()
    return success(request, {"vital_id": obj.vital_id}, message="体征已录入")
