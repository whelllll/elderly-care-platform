from datetime import date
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
