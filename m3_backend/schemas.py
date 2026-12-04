from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Id = Annotated[int, Field(strict=True, gt=0, le=2147483647)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Area = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Level = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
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
    page_size: Literal[10, 20, 50] = 10

class CaregiverQuery(PageQuery):
    keyword: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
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
