"""行 → DTO。

两个必须显式处理的类型：

* ``DECIMAL`` → 字符串。``jsonable_encoder`` 会把 ``Decimal("68.00")`` 变成 ``68.0``,
  既丢尾零又改变类型；契约要求 ``"68.00"``（字符串）。
* 经纬度 ``DECIMAL(10,7)`` → 字符串，用 ``format(value, "f")`` 保留库里的标度，
  不引入科学计数法。
"""
from decimal import Decimal

from .read_adapter import ORDER_LIST_LABELS

#: 不允许出现在 DTO 里的列（防止有人"顺手"把整行返回）。
FORBIDDEN_FIELDS = frozenset({"password_hash", "password_salt", "auth_version"})


def money(value) -> str | None:
    """金额 → 两位小数字符串。"""
    if value is None:
        return None
    return f"{Decimal(value):.2f}"


def decimal_text(value) -> str | None:
    """经纬度等定点小数 → 字符串（保留标度）。"""
    if value is None:
        return None
    return format(Decimal(value), "f")


def list_item(row) -> dict:
    """列表单行 → 17 字段 DTO（白名单 + 固定顺序）。"""
    dto = {
        "order_id": row["order_id"],
        "elder_id": row["elder_id"],
        "elder_name": row["elder_name"],
        "service_id": row["service_id"],
        "service_name": row["service_name"],
        "order_time": row["order_time"],
        "appointment_time": row["appointment_time"],
        "order_status": row["order_status"],
        "total_amount": money(row["total_amount"]),
        "remark": row["remark"],
        "duration_minutes": row["duration_minutes"],
        "service_address": row["service_address"],
        "service_latitude": decimal_text(row["service_latitude"]),
        "service_longitude": decimal_text(row["service_longitude"]),
        "allowed_radius_m": row["allowed_radius_m"],
        "order_channel": row["order_channel"],
        "confirm_status": row["confirm_status"],
    }
    assert tuple(dto) == ORDER_LIST_LABELS, "DTO 字段与投影白名单不一致"
    assert not (FORBIDDEN_FIELDS & set(dto)), "DTO 含敏感字段"
    return dto


def detail(view_row, supplement_row) -> dict:
    """视图 19 列 + elder_name + remark = 21 字段。

    ``service_end`` 是 ``appointment_time + duration_minutes`` 推导出的**预约预计结束时间**,
    不是 M3 的真实签退时间，不得当作工时依据。
    """
    dto = {key: view_row[key] for key in view_row.keys()}
    dto["total_amount"] = money(dto.get("total_amount"))
    dto["service_latitude"] = decimal_text(dto.get("service_latitude"))
    dto["service_longitude"] = decimal_text(dto.get("service_longitude"))
    dto["elder_name"] = supplement_row["elder_name"] if supplement_row else None
    dto["remark"] = supplement_row["remark"] if supplement_row else None
    assert not (FORBIDDEN_FIELDS & set(dto)), "DTO 含敏感字段"
    return dto
