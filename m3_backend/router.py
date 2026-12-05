"""M3 read-only routes. Registration is owned by the public application."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query, Request, HTTPException
from backend.dependencies import RequestSession, CurrentPrincipal
from backend.responses import success
from persistence_python.permissions import require
from .http_schemas import CaregiverParams
from .service import M3Service, BusinessError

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

@router.get('/caregivers')
def caregivers(request: Request, params: Annotated[CaregiverParams, Query()],
               session: RequestSession, actor: CurrentPrincipal, service: Service):
    require(actor, 'caregiver:read')
    return success(request, invoke(service, session, actor, 'caregiver', 'list', params.model_dump()))
