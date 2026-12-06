"""M3 write boundary; E2-specific conflicts remain behind existing invoke()."""
from fastapi import APIRouter, Request
from backend.dependencies import RequestSession, CurrentPrincipal
from backend.responses import success
from persistence_python.permissions import require
from .router import IdPath, Operations, invoke, local_times
from .schemas import ReviewRequest
from .write_schemas import CheckBody

router = APIRouter()

@router.post('/dispatches/{dispatch_id}/check-in')
def check_in(request: Request, dispatch_id: IdPath, body: CheckBody,
             session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'work:checkin')
    return success(request,local_times(invoke(service,session,actor,'work','check_in',dict(dispatch_id=dispatch_id,**body.model_dump()))))

@router.post('/dispatches/{dispatch_id}/check-out')
def check_out(request: Request, dispatch_id: IdPath, body: CheckBody,
              session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'work:checkout')
    return success(request,local_times(invoke(service,session,actor,'work','check_out',dict(dispatch_id=dispatch_id,**body.model_dump()))))

@router.post('/work-records/{work_id}/review')
def review(request: Request, work_id: IdPath, body: ReviewRequest,
           session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'work:review')
    return success(request,local_times(invoke(service,session,actor,'work','review',body.model_dump(),work_id)))
