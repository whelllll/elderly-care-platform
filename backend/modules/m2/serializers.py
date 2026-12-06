"""行 → DTO，并执行订单字段可见性策略。

字段白名单：
* 列表：``ORDER_LIST_LABELS`` 17 列；
* 详情：视图 19 列 + ``elder_name`` + ``remark`` = 21 列。

敏感字段：
* 详细地址、经纬度、围栏半径、订单备注只在“具有实际服务关系”的角色下返回；
* 老人本人/家属、护工、机构负责人、社区管理员 → 可见；
* 街道/民政/系统管理员 → 返回 ``None``（字段保留，前端按 null 降级）。
* ``elder_name`` 仍是订单展示必需字段；除此之外不读取老人档案其它列。

``DECIMAL`` 显式转字符串，避免 ``jsonable_encoder`` 丢失尾零或改变类型。
"""
from decimal import Decimal

from .read_adapter import ORDER_LIST_LABELS

#: 具有实际服务关系、需要详细地址/坐标/备注才能履约或管理的角色。
SERVICE_RELATION_ROLES = frozenset({
    "ELDER", "FAMILY", "CAREGIVER", "ORG_MANAGER", "COMMUNITY_ADMIN",
})

FORBIDDEN_FIELDS = frozenset({"password_hash", "password_salt", "auth_version"})
SENSITIVE_ORDER_FIELDS = ("service_address", "service_latitude", "service_longitude",
                          "allowed_radius_m", "remark")


def can_view_sensitive(actor) -> bool:
    """按角色判断订单敏感字段可见性；不代替 DataScope。"""
    return getattr(actor, "role_code", None) in SERVICE_RELATION_ROLES


def money(value) -> str | None:
    if value is None:
        return None
    return f"{Decimal(value):.2f}"


def decimal_text(value) -> str | None:
    if value is None:
        return None
    return format(Decimal(value), "f")


def _mask(dto: dict) -> dict:
    for name in SENSITIVE_ORDER_FIELDS:
        if name in dto:
            dto[name] = None
    return dto


def list_item(row, *, reveal_sensitive: bool = True) -> dict:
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
    return dto if reveal_sensitive else _mask(dto)


def detail(view_row, supplement_row, *, reveal_sensitive: bool = True) -> dict:
    """视图 19 列 + elder_name + remark = 21 字段。

    ``service_end`` 是预约预计结束时间，不是真实签退时间。
    """
    dto = {key: view_row[key] for key in view_row.keys()}
    dto["total_amount"] = money(dto.get("total_amount"))
    dto["service_latitude"] = decimal_text(dto.get("service_latitude"))
    dto["service_longitude"] = decimal_text(dto.get("service_longitude"))
    dto["elder_name"] = supplement_row["elder_name"] if supplement_row else None
    dto["remark"] = supplement_row["remark"] if supplement_row else None
    assert not (FORBIDDEN_FIELDS & set(dto)), "DTO 含敏感字段"
    return dto if reveal_sensitive else _mask(dto)
