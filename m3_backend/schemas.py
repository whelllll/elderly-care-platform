from datetime import date
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

Id = Annotated[int, Field(strict=True, gt=0, le=2147483647)]
def capacity(limit):
    def validate(value):
        if len(value.encode('utf-16-le')) // 2 > limit:
            raise ValueError('超出数据库UTF-16容量')
        return value
    return AfterValidator(validate)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50), capacity(50)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Area = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), capacity(200)]
Level = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30), capacity(30)]
Employment = Literal['在岗', '停用', '离职']
Status = Literal['有效', '暂停', '吊销']

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', from_attributes=True)

class CaregiverCreate(Model):
    caregiver_name: Name
    org_id: Id
    phone: Phone
    service_area: Area
    employment_status: Employment = '在岗'

class CaregiverPatch(Model):
    caregiver_name: Name | None = None
    org_id: Id | None = None
    phone: Phone | None = None
    service_area: Area | None = None
    employment_status: Employment | None = None

    @model_validator(mode='after')
    def submitted(self):
        if not self.model_fields_set or any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError('提交至少一个非空字段')
        return self

class CertificateCreate(Model):
    caregiver_id: Id
    certificate_no: Name
    certificate_type: Name
    service_id: Id
    qualification_level: Level
    valid_from: date
    valid_to: date
    certificate_status: Status = '有效'

    @model_validator(mode='after')
    def dates(self):
        if self.valid_to < self.valid_from:
            raise ValueError('有效期结束日期不得早于开始日期')
        return self

class CertificatePatch(Model):
    caregiver_id: Id | None = None
    certificate_no: Name | None = None
    certificate_type: Name | None = None
    service_id: Id | None = None
    qualification_level: Level | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    certificate_status: Status | None = None

    @model_validator(mode='after')
    def submitted(self):
        if not self.model_fields_set or any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError('提交至少一个非空字段')
        return self

class CaregiverOut(CaregiverCreate):
    caregiver_id: Id
    org_name: str | None = None

class CertificateOut(CertificateCreate):
    certificate_id: Id
    caregiver_name: str | None = None
    service_name: str | None = None

class PageQuery(Model):
    page: Annotated[int, Field(strict=True, ge=1)] = 1
    page_size: Annotated[int, Field(strict=True, ge=1, le=200)] = 20

class CaregiverQuery(PageQuery):
    keyword: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200), capacity(200)] | None = None
    org_id: Id | None = None
    service_area: Area | None = None
    employment_status: Employment | None = None

class CertificateQuery(PageQuery):
    caregiver_id: Id | None = None
    certificate_no: Name | None = None
    service_id: Id | None = None
    certificate_status: Status | None = None

class CaregiverPage(Model):
    items: list[CaregiverOut]
    total: int
    page: int
    page_size: int

class CertificatePage(Model):
    items: list[CertificateOut]
    total: int
    page: int
    page_size: int
from datetime import datetime
from pydantic import field_validator

class ScheduleCreate(Model):
    caregiver_id: Id
    start_time: datetime
    end_time: datetime
    max_orders: Id
    schedule_status: Literal['开放', '关闭', '取消'] = '开放'

    @field_validator('start_time', 'end_time')
    @classmethod
    def local_seconds(cls, v):
        if v.tzinfo is not None or v.microsecond:
            raise ValueError('使用当地秒级时间')
        return v

    @model_validator(mode='after')
    def range(self):
        if self.end_time <= self.start_time:
            raise ValueError('结束必须晚于开始')
        return self

class SchedulePatch(Model):
    caregiver_id: Id | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    max_orders: Id | None = None
    schedule_status: Literal['开放', '关闭', '取消'] | None = None

    @model_validator(mode='after')
    def fields(self):
        if not self.model_fields_set or any(getattr(self,k) is None for k in self.model_fields_set):
            raise ValueError('提交非空字段')
        return self

class ScheduleQuery(PageQuery):
    org_id: Id | None = None
    caregiver_id: Id | None = None
    schedule_status: Literal['开放', '关闭', '取消'] | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None

    @model_validator(mode='after')
    def range(self):
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError('区间须同时提交')
        for v in (self.start_time,self.end_time):
            if v is not None and (v.tzinfo is not None or v.microsecond):
                raise ValueError('使用当地秒级时间')
        if self.start_time and self.end_time <= self.start_time:
            raise ValueError('区间不合法')
        return self

class WorkQuery(ScheduleQuery):
    # Work date interval is based on check-in time.
    schedule_status: None = None
    dispatch_id: Id | None = None
    schedule_id: Id | None = None
    review_status: Literal['待审核', '通过', '驳回'] | None = None
    fence_result: Literal['待校验', '通过', '未通过'] | None = None

class CheckRequest(Model):
    dispatch_id: Id
    location: Area

class ReviewRequest(Model):
    approved: Annotated[bool, Field(strict=True)]
    effective_minutes: Annotated[int, Field(strict=True, ge=0, le=2147483647)] | None = None
    note: Annotated[str, StringConstraints(max_length=255), capacity(255)] | None = None

    @model_validator(mode='after')
    def minutes(self):
        if self.approved != (self.effective_minutes is not None):
            raise ValueError('通过须有认可分钟，驳回不得提交分钟')
        return self

class MonthQuery(Model):
    year: Annotated[int, Field(strict=True, ge=1, le=9998)]
    month: Annotated[int, Field(strict=True, ge=1, le=12)]
    caregiver_id: Id | None = None

class ScheduleOut(ScheduleCreate):
    schedule_id: Id
    assigned_order_count: int | None = None
    accepted_orders: int
    remaining_capacity: int
    has_dispatches: bool

class WorkOut(Model):
    work_id: Id
    schedule_id: Id
    dispatch_id: Id
    order_id: Id
    check_in_time: datetime
    check_out_time: datetime | None
    check_in_location: str | None
    check_out_location: str | None
    fence_result: Literal['待校验','通过','未通过']
    review_status: Literal['待审核','通过','驳回']
    effective_minutes: int | None
    review_note: str | None
