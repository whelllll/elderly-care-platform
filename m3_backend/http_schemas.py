"""HTTP parsing only; strict business schemas remain unchanged."""
from typing import Annotated
from pydantic import Field
from backend.pagination import PageParams
from .schemas import Employment, Name, Area

HttpId = Annotated[int, Field(gt=0, le=2147483647)]

class CaregiverParams(PageParams):
    keyword: Area | None = None
    org_id: HttpId | None = None
    service_area: Area | None = None
    employment_status: Employment | None = None
