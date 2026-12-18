from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class ElderFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    elder_name: str = Field(min_length=1, max_length=50)
    birth_date: date
    address: str = Field(min_length=1, max_length=200)
    community_name: str = Field(min_length=1, max_length=50)
    guardian_name: str | None = Field(default=None, max_length=50)
    guardian_phone: str | None = Field(default=None, max_length=20)
    is_living_alone: bool = False
    is_disabled: bool = False
    is_low_income: bool = False

    @model_validator(mode="after")
    def valid_birth(self):
        if self.birth_date > date.today():
            raise ValueError("出生日期不能晚于今天")
        return self


class ElderCreate(ElderFields):
    id_card_no: str = Field(pattern=r"^[0-9]{17}[0-9Xx]$")


class ElderUpdate(ElderFields):
    """完整编辑基本资料；不允许修改身份证、档案状态或主键。"""


class AssessmentFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    scale_type: Literal["ADL", "简易智能状态"]
    score: Decimal = Field(ge=0, max_digits=6, decimal_places=2)
    ability_level: Literal["能力完好", "轻度失能", "中度失能", "重度失能"]
    assessor_name: str = Field(min_length=1, max_length=50)
    assessment_date: date
    valid_until: date

    @model_validator(mode="after")
    def valid_dates(self):
        if self.valid_until < self.assessment_date:
            raise ValueError("有效截止日不能早于评估日")
        return self
