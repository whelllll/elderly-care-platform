"""M2 订单 HTTP 请求模型。

只做协议层校验；跨表业务规则（老人/项目可见性、项目上架、社区匹配、
状态机、并发、M5 限制）仍由 Service 的受控预检与存储过程裁决。
"""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ...pagination import PageParams

OrderChannel = Literal["电话", "家属端", "社区代下单"]
OrderStatus = Literal["待派单", "待接单", "待服务", "服务中", "已完成", "已取消"]
ORDER_STATUSES: tuple[str, ...] = ("待派单", "待接单", "待服务", "服务中", "已完成", "已取消")


class ServiceItemParams(PageParams):
    status: Literal["上架", "下架"] = "上架"


class OrderListParams(PageParams):
    """列表查询参数：分页 + 状态。

    ``PageParams`` 带 ``extra="forbid"``，筛选字段必须并入本模型；``keyword`` /
    ``org_id`` 不在第一阶段范围（F-06），未声明即 422。
    """

    order_status: OrderStatus | None = None


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    elder_id: int = Field(gt=0, le=2147483647)
    service_id: int = Field(gt=0, le=2147483647)
    appointment_time: datetime
    service_address: str = Field(min_length=3, max_length=200)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90,
                                     max_digits=10, decimal_places=7)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180,
                                      max_digits=10, decimal_places=7)
    radius_m: int | None = Field(default=None, gt=0)
    remark: str | None = Field(default=None, max_length=255)
    order_channel: OrderChannel = "电话"

    @field_validator("appointment_time")
    @classmethod
    def local_seconds(cls, value: datetime) -> datetime:
        # usp_M2_CreateOrder 接收 DATETIME2(0)，且 SQL 以 SYSDATETIME 比较；
        # 带时区或微秒的值会在 Python/SQL 边界产生不同含义，直接拒绝。
        if value.tzinfo is not None or value.microsecond:
            raise ValueError("预约时间必须是不带时区、精确到秒的当地时间。")
        return value

    @field_validator("service_address")
    @classmethod
    def address_shape(cls, value: str) -> str:
        community, sep, detail = value.partition("-")
        if not sep or not community.strip() or community != community.strip() or not detail.strip():
            raise ValueError("服务地址须为社区名称-详细地址，社区首尾不能有空格。")
        return value

    @model_validator(mode="after")
    def fence_all_or_none(self):
        values = (self.latitude, self.longitude, self.radius_m)
        if any(value is not None for value in values) and not all(value is not None for value in values):
            raise ValueError("围栏经纬度及半径必须同时填写。")
        return self


class DispatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caregiver_id: int = Field(gt=0, le=2147483647)
    reason: str | None = Field(default=None, max_length=255)


class CancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls, value):
        if value is not None and not value.strip():
            raise ValueError("原因不可为空白")
        return value


class DispatchChangeRequest(CancelRequest):
    dispatch_id: int = Field(strict=True, gt=0, le=2147483647)


class ReassignRequest(DispatchChangeRequest):
    caregiver_id: int = Field(strict=True, gt=0, le=2147483647)
    reason: str = Field(min_length=1, max_length=200)


class AcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dispatch_id: int = Field(gt=0, le=2147483647)


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dispatch_id: int = Field(gt=0, le=2147483647)


class CompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dispatch_id: int = Field(gt=0, le=2147483647)
    confirmed: bool
    service_record: str = Field(min_length=1, max_length=500)

    @field_validator("service_record")
    @classmethod
    def record_not_blank(cls, value: str) -> str:
        # SQL 使用 NULLIF(TRIM(@ServiceRecord), N'')；HTTP 层提前拒绝纯空白。
        if not value.strip():
            raise ValueError("完成订单前必须填写实际服务记录。")
        return value
