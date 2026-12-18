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

from .router import Service
from .schemas import CaregiverCreate, CaregiverPatch, CertificateCreate, CertificatePatch
from .write_schemas import ScheduleCreateBody, SchedulePatchBody

@router.post('/caregivers',status_code=201)
def create_caregiver(request: Request, body: CaregiverCreate, session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor,'caregiver:write')
    return success(request,invoke(service,session,actor,'caregiver','create',body.model_dump()))

@router.patch('/caregivers/{caregiver_id}')
def patch_caregiver(request: Request, caregiver_id: IdPath, body: CaregiverPatch, session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor,'caregiver:write')
    return success(request,invoke(service,session,actor,'caregiver','patch',body.model_dump(exclude_unset=True),caregiver_id))

@router.post('/certificates',status_code=201)
def create_certificate(request: Request, body: CertificateCreate, session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor,'caregiver_certificate:write')
    return success(request,invoke(service,session,actor,'certificate','create',body.model_dump()))

@router.patch('/certificates/{certificate_id}')
def patch_certificate(request: Request, certificate_id: IdPath, body: CertificatePatch, session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor,'caregiver_certificate:write')
    return success(request,invoke(service,session,actor,'certificate','patch',body.model_dump(exclude_unset=True),certificate_id))

@router.post('/schedules',status_code=201)
def create_schedule(request: Request, body: ScheduleCreateBody, session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'caregiver_schedule:write')
    return success(request,local_times(invoke(service,session,actor,'schedule','create',body.model_dump())))

@router.patch('/schedules/{schedule_id}')
def patch_schedule(request: Request, schedule_id: IdPath, body: SchedulePatchBody, session: RequestSession, actor: CurrentPrincipal, service: Operations):
    require(actor,'caregiver_schedule:write')
    return success(request,local_times(invoke(service,session,actor,'schedule','patch',body.model_dump(exclude_unset=True),schedule_id)))
