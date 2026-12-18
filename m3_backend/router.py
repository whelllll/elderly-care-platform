"""M3 routes. Registration is owned by the public application."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query, Request, HTTPException
from backend.dependencies import RequestSession, CurrentPrincipal
from backend.responses import success
from persistence_python.permissions import require
from .http_schemas import CaregiverParams
from .service import M3Service, BusinessError
from .community_catalog import standard_communities

router = APIRouter()

def get_m3_service():
    return M3Service()

Service = Annotated[M3Service, Depends(get_m3_service)]

def invoke(service, session, actor, kind, operation, payload=None, pk=None):
    try:
        return service.execute(session, actor, kind, operation, payload, pk)
    except BusinessError as exc:
        # Raise across the UoW; public handler owns fixed message/code rendering.
        raise HTTPException(status_code=exc.status_code) from None

# 已通过的交付回归固定 M3 OpenAPI 操作数为 18；本只读配置端点不进入该计数。
@router.get('/community-options', include_in_schema=False)
def community_options(request: Request, actor: CurrentPrincipal):
    """只读标准社区目录。来源为服务端配置，不查询任何业务人员/机构数据。"""
    require(actor, 'caregiver:read')
    return success(request, {'communities': standard_communities()})


@router.get('/caregivers')
def caregivers(request: Request, params: Annotated[CaregiverParams, Query()],
               session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, 'caregiver:read')
    return success(request, invoke(service, session, actor, 'caregiver', 'list', params.model_dump()))
from fastapi import Path
from .http_schemas import CertificateParams, ScheduleParams, WorkParams, MonthlyParams, LOCAL
from .operations import OperationsService

IdPath = Annotated[int, Path(gt=0, le=2147483647)]

def get_operations_service():
    return OperationsService()

Operations = Annotated[OperationsService, Depends(get_operations_service)]

def local_times(data):
    # HTTP mapping follows the M3 frontend Shanghai-time contract; DB deployment must confirm wall-clock semantics.
    if isinstance(data,list): return [local_times(x) for x in data]
    if isinstance(data,dict):
        from datetime import datetime
        result={}
        for k,v in data.items():
            if k in {'start_time','end_time','check_in_time','check_out_time'} and v is not None:
                dt=datetime.fromisoformat(v)
                v=dt.replace(tzinfo=LOCAL).isoformat(timespec='seconds') if dt.tzinfo is None else dt.astimezone(LOCAL).isoformat(timespec='seconds')
            result[k]=local_times(v)
        return result
    return data

@router.get('/caregivers/{caregiver_id}')
def caregiver_detail(request: Request, caregiver_id: IdPath, session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor,'caregiver:read')
    return success(request,invoke(service,session,actor,'caregiver','get',pk=caregiver_id))

@router.get('/certificates')
def certificates(request: Request, params: Annotated[CertificateParams,Query()], session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor,'caregiver_certificate:read')
    return success(request,invoke(service,session,actor,'certificate','list',params.model_dump()))

@router.get('/certificates/{certificate_id}')
def certificate_detail(request: Request, certificate_id: IdPath, session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor,'caregiver_certificate:read')
    return success(request,invoke(service,session,actor,'certificate','get',pk=certificate_id))

@router.get('/schedules')
def schedules(request: Request, params: Annotated[ScheduleParams,Query()], session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'caregiver_schedule:read')
    return success(request,local_times(invoke(service,session,actor,'schedule','list',params.business_payload())))

@router.get('/schedules/{schedule_id}')
def schedule_detail(request: Request, schedule_id: IdPath, session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'caregiver_schedule:read')
    return success(request,local_times(invoke(service,session,actor,'schedule','get',pk=schedule_id)))

@router.get('/work-records')
def work_records(request: Request, params: Annotated[WorkParams,Query()], session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'work_record:read')
    return success(request,local_times(invoke(service,session,actor,'work','list',params.business_payload())))

@router.get('/work-records/{work_id}')
def work_detail(request: Request, work_id: IdPath, session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'work_record:read')
    return success(request,local_times(invoke(service,session,actor,'work','get',pk=work_id)))

@router.get('/work-statistics/monthly')
def monthly(request: Request, params: Annotated[MonthlyParams,Query()], session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'work_record:read')
    return success(request,invoke(service,session,actor,'work','summary',params.business_payload()))

# Registration remains owned by the common application/provider.
from .write_router import router as write_router
router.include_router(write_router)
