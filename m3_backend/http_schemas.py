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
from datetime import datetime, timezone, timedelta
from typing import Literal
from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from .schemas import Status, Level

LOCAL = timezone(timedelta(hours=8))

class CertificateParams(PageParams):
    caregiver_id: HttpId | None = None
    certificate_no: Name | None = None
    service_id: HttpId | None = None
    certificate_status: Status | None = None

class DateRangeParams(PageParams):
    date_from: datetime | None = None
    date_to: datetime | None = None

    @field_validator('date_from','date_to')
    @classmethod
    def offset_required(cls,v):
        if v is not None and (v.tzinfo is None or v.microsecond):
            raise ValueError('需要带偏移的秒级ISO时间')
        return v

    @model_validator(mode='after')
    def interval(self):
        if (self.date_from is None) != (self.date_to is None):
            raise ValueError('须同时提供区间首尾')
        if self.date_from and self.date_to <= self.date_from:
            raise ValueError('时间区间无效')
        return self

    def business_payload(self):
        data=self.model_dump(exclude={'date_from','date_to'})
        if self.date_from is not None:
            data.update(start_time=self.date_from.astimezone(LOCAL).replace(tzinfo=None),end_time=self.date_to.astimezone(LOCAL).replace(tzinfo=None))
        return data

class ScheduleParams(DateRangeParams):
    caregiver_id: HttpId | None = None
    org_id: HttpId | None = None
    schedule_status: Literal['开放','关闭','取消'] | None = None

class WorkParams(DateRangeParams):
    caregiver_id: HttpId | None = None
    review_status: Literal['待审核','通过','驳回'] | None = None
    fence_result: Literal['待校验','通过','未通过'] | None = None

class MonthlyParams(BaseModel):
    model_config=ConfigDict(extra='forbid')
    month: str
    caregiver_id: HttpId | None = None

    @field_validator('month')
    @classmethod
    def month_format(cls,v):
        import re
        if not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])',v) or not 1<=int(v[:4])<=9998:
            raise ValueError('月份须为YYYY-MM')
        return v

    def business_payload(self):
        return dict(year=int(self.month[:4]),month=int(self.month[5:]),caregiver_id=self.caregiver_id)
