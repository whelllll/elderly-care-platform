"""M2 参数模型与 DTO 序列化（无数据库）。"""
from datetime import datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from backend.modules.m2 import serializers
from backend.modules.m2.read_adapter import ORDER_LIST_LABELS
from backend.modules.m2.schemas import ORDER_STATUSES, OrderListParams


# ---------------------------------------------------------------- 参数模型
def test_defaults():
    params = OrderListParams()
    assert (params.page, params.page_size, params.order_status) == (1, 20, None)


@pytest.mark.parametrize("status", ORDER_STATUSES)
def test_all_six_order_statuses_are_accepted(status):
    assert OrderListParams(order_status=status).order_status == status


def test_work_review_status_is_not_an_order_status():
    # "待审核" 是工时状态，不属于订单状态。
    with pytest.raises(ValidationError):
        OrderListParams(order_status="待审核")


@pytest.mark.parametrize("query", [
    {"keyword": "张"}, {"org_id": 21}, {"order_status": "待审核"},
    {"page": 0}, {"page_size": 0}, {"page_size": 201}, {"page": True}])
def test_unsupported_or_invalid_params_are_rejected(query):
    # extra="forbid"：keyword / org_id 不在第一阶段范围（F-06），必须被拒绝而不是忽略。
    with pytest.raises(ValidationError):
        OrderListParams(**query)


def test_page_size_upper_bound():
    assert OrderListParams(page_size=200).page_size == 200


# ---------------------------------------------------------------- 金额/小数
@pytest.mark.parametrize("value,expected", [
    (Decimal("68.00"), "68.00"),
    (Decimal("120.5"), "120.50"),
    (Decimal("0"), "0.00"),
    (68, "68.00"),
])
def test_money_always_has_two_decimals(value, expected):
    # jsonable_encoder 会把 Decimal("68.00") 变成 68.0；必须显式转字符串。
    assert serializers.money(value) == expected


def test_money_null_stays_null():
    assert serializers.money(None) is None


@pytest.mark.parametrize("value,expected", [
    (Decimal("39.9000000"), "39.9000000"),
    (Decimal("-116.4000000"), "-116.4000000"),
])
def test_decimal_text_preserves_scale(value, expected):
    assert serializers.decimal_text(value) == expected


def test_decimal_text_null_stays_null():
    assert serializers.decimal_text(None) is None


# ---------------------------------------------------------------- 列表 DTO
def _row(**overrides):
    base = {
        "order_id": 201, "elder_id": 301, "elder_name": "张秀兰",
        "service_id": 101, "service_name": "助餐服务",
        "order_time": datetime(2030, 1, 1, 9, 0), "appointment_time": datetime(2030, 1, 5, 9, 0),
        "order_status": "待派单", "total_amount": Decimal("68.00"), "remark": None,
        "duration_minutes": 60, "service_address": "示例社区-1号楼",
        "service_latitude": None, "service_longitude": None, "allowed_radius_m": None,
        "order_channel": "社区代下单", "confirm_status": "未确认",
    }
    base.update(overrides)
    return base


def test_list_dto_has_exactly_the_whitelist_in_order():
    dto = serializers.list_item(_row())
    assert tuple(dto) == ORDER_LIST_LABELS
    assert len(dto) == 17


def test_list_dto_formats_amount_and_coordinates():
    dto = serializers.list_item(_row(total_amount=Decimal("120.5"),
                                     service_latitude=Decimal("39.9000000"),
                                     service_longitude=Decimal("116.4000000")))
    assert dto["total_amount"] == "120.50"
    assert dto["service_latitude"] == "39.9000000"
    assert dto["service_longitude"] == "116.4000000"


def test_list_dto_does_not_leak_internal_columns():
    dto = serializers.list_item(_row())
    for forbidden in ("password_hash", "password_salt", "auth_version", "caregiver_id", "org_id"):
        assert forbidden not in dto


# ---------------------------------------------------------------- 详情 DTO
def _view_row():
    return {
        "order_id": 201, "elder_id": 301, "service_id": 101,
        "service_name": "助餐服务", "service_type": "助餐",
        "order_time": datetime(2030, 1, 1, 9, 0), "appointment_time": datetime(2030, 1, 5, 9, 0),
        "duration_minutes": 60, "service_end": datetime(2030, 1, 5, 10, 0),
        "order_status": "待派单", "total_amount": Decimal("68.00"),
        "service_address": "示例社区-1号楼", "order_channel": "社区代下单",
        "confirm_status": "未确认", "charge_unit": "次", "is_subsidizable": True,
        "service_latitude": None, "service_longitude": None, "allowed_radius_m": None,
    }


def test_detail_dto_is_19_plus_2():
    dto = serializers.detail(_view_row(), {"elder_name": "张秀兰", "remark": "示例订单备注"})
    assert len(dto) == 21
    assert dto["elder_name"] == "张秀兰"
    assert dto["remark"] == "示例订单备注"
    assert dto["total_amount"] == "68.00"
    # service_end 是预约推导值，不是真实签退时间；字段本身按视图原样返回。
    assert dto["service_end"] == datetime(2030, 1, 5, 10, 0)


def test_detail_dto_tolerates_missing_supplement():
    dto = serializers.detail(_view_row(), None)
    assert dto["elder_name"] is None and dto["remark"] is None


def test_detail_dto_does_not_leak_internal_columns():
    dto = serializers.detail(_view_row(), {"elder_name": "x", "remark": None})
    for forbidden in ("password_hash", "password_salt", "auth_version", "caregiver_name", "org_name"):
        assert forbidden not in dto
