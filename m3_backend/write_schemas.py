"""HTTP-only write models. No identity/time/fence input is accepted."""
from .schemas import Model, Area

class CheckBody(Model):
    # Null is not approved for the current strict business CheckRequest.
    location: Area
from datetime import datetime
from pydantic import field_validator
from .http_schemas import LOCAL
from .schemas import ScheduleCreate, SchedulePatch

class ScheduleTimeInput:
    @field_validator('start_time','end_time',mode='before',check_fields=False)
    @classmethod
    def to_business_time(cls,value):
        if not isinstance(value,(str,datetime)):
            raise ValueError('需要带偏移ISO时间')
        value=datetime.fromisoformat(value) if isinstance(value,str) else value
        if value.tzinfo is None or value.microsecond:
            raise ValueError('需要带偏移的秒级时间')
        try:
            return value.astimezone(LOCAL).replace(tzinfo=None)
        except (ValueError,OverflowError):
            raise ValueError('时间超出支持范围') from None

class ScheduleCreateBody(ScheduleTimeInput, ScheduleCreate):
    pass

class SchedulePatchBody(ScheduleTimeInput, SchedulePatch):
    pass
