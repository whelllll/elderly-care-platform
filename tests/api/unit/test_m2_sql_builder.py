"""M2 SQL 结构测试（stub 表，不连数据库）。

为什么必须用 stub 表：``DeferredReflection`` 未反射前真实表 **列数为 0**,
任何引用 ``c.order_id`` 的语句都构造不出来。用同构的 stub 表可以验证**结构**：
投影白名单、JOIN 类型、COUNT 与列表的 WHERE 是否逐字一致。

这些测试**不能**证明真实执行结果（行数、去重、性能），那需要真实库。
"""
from datetime import datetime

import pytest
from sqlalchemy import Column, DateTime, Integer, MetaData, Numeric, String, Table

from backend.modules.m2 import read_adapter
from persistence_python.permissions.types import Principal

ADMIN = Principal(1, "admin", "COMMUNITY_ADMIN", org_id=1)


def _tables():
    meta = MetaData()
    order_t = Table(
        "service_order", meta,
        Column("order_id", Integer, primary_key=True),
        Column("elder_id", Integer), Column("service_id", Integer),
        Column("order_time", DateTime), Column("appointment_time", DateTime),
        Column("order_status", String(20)), Column("total_amount", Numeric(10, 2)),
        Column("remark", String(255)), Column("duration_minutes", Integer),
        Column("service_address", String(200)),
        Column("service_latitude", Numeric(10, 7)), Column("service_longitude", Numeric(10, 7)),
        Column("allowed_radius_m", Integer), Column("order_channel", String(20)),
        Column("confirm_status", String(10)),
    )
    elder_t = Table("elder_profile", meta,
                    Column("elder_id", Integer, primary_key=True),
                    Column("elder_name", String(50)))
    item_t = Table("service_item", meta,
                   Column("service_id", Integer, primary_key=True),
                   Column("service_name", String(50)))
    return order_t, elder_t, item_t


def _sql(stmt) -> str:
    return str(stmt.compile(compile_kwargs={"literal_binds": True}))


def _where(sql: str) -> str:
    body = sql.split("WHERE", 1)[1]
    for tail in (" ORDER BY", " LIMIT", " OFFSET"):
        body = body.split(tail)[0]
    return " ".join(body.split())


def _list_and_count(actor=ADMIN, status=None, page=2, page_size=10):
    order_t, elder_t, item_t = _tables()
    return (read_adapter.build_list_stmt(order_t, elder_t, item_t, actor,
                                         page=page, page_size=page_size, status=status),
            read_adapter.build_count_stmt(order_t, actor, status=status))


# ---------------------------------------------------------------- 列表结构
def test_list_projects_exactly_the_whitelist():
    stmt, _ = _list_and_count()
    selected = [column.name for column in stmt.selected_columns]
    assert tuple(selected) == read_adapter.ORDER_LIST_LABELS
    assert len(selected) == 17


def test_list_uses_left_joins_so_display_fields_cannot_drop_rows():
    stmt, _ = _list_and_count()
    sql = _sql(stmt)
    # INNER JOIN 会让"老人档案不可见"的订单整行消失，直接影响 total 与 items 一致。
    assert "LEFT OUTER JOIN elder_profile" in sql
    assert "LEFT OUTER JOIN service_item" in sql
    assert "JOIN elder_profile ON" in sql and "elder_profile.elder_id = service_order.elder_id" in sql
    assert "service_item.service_id = service_order.service_id" in sql


def test_list_orders_by_primary_key_and_applies_offset_limit():
    stmt, _ = _list_and_count(page=3, page_size=5)
    sql = _sql(stmt)
    assert "ORDER BY service_order.order_id" in sql
    assert "LIMIT 5 OFFSET 10" in sql


# ---------------------------------------------------------------- COUNT 结构
def test_count_is_single_table_and_has_no_paging():
    _, stmt = _list_and_count()
    sql = _sql(stmt)
    assert "count(*)" in sql.lower()
    assert "JOIN" not in sql
    assert "LIMIT" not in sql and "OFFSET" not in sql and "ORDER BY" not in sql


def test_count_and_list_share_the_identical_where_clause():
    """核心不变量：total 与列表必须同范围、同筛选。

    任何人给列表加筛选却忘了给 COUNT 加，这里立刻失败。
    """
    for status in (None, "待派单", "已完成"):
        list_stmt, count_stmt = _list_and_count(status=status)
        assert _where(_sql(list_stmt)) == _where(_sql(count_stmt)), status


def test_status_filter_is_present_in_both_statements():
    list_stmt, count_stmt = _list_and_count(status="待服务")
    for sql in (_sql(list_stmt), _sql(count_stmt)):
        assert "service_order.order_status = '待服务'" in sql


def test_no_status_filter_means_no_status_condition():
    list_stmt, count_stmt = _list_and_count(status=None)
    for sql in (_sql(list_stmt), _sql(count_stmt)):
        assert "order_status =" not in sql


# ---------------------------------------------------------------- DataScope 位置
def test_data_scope_predicate_is_applied_to_both_statements(monkeypatch):
    """把 predicate 换成哨兵表达式，确认它被同时放进列表与 COUNT 的 WHERE。

    真实 predicate 对 COMMUNITY_ADMIN 返回 true()（无列引用），因此单独看不出来；
    换成哨兵才能证明"位置正确"。
    """
    sentinel = lambda table, columns, actor: columns.order_id.in_([1, 2])   # noqa: E731
    monkeypatch.setattr(read_adapter, "predicate", sentinel)

    list_stmt, count_stmt = _list_and_count()
    for sql in (_sql(list_stmt), _sql(count_stmt)):
        assert "service_order.order_id IN (1, 2)" in sql


def test_predicate_is_consulted_with_the_order_table():
    calls = []
    original = read_adapter.predicate

    def spy(table_name, columns, actor):
        calls.append(table_name)
        return original(table_name, columns, actor)

    read_adapter.predicate = spy
    try:
        _list_and_count(status="已完成")
    finally:
        read_adapter.predicate = original
    # 列表 + COUNT 各调用一次，且都针对 service_order。
    assert calls == ["service_order", "service_order"]


# ---------------------------------------------------------------- 详情补充
def test_detail_supplement_only_adds_the_two_missing_columns():
    order_t, elder_t, _ = _tables()
    stmt = read_adapter.build_detail_supplement_stmt(order_t, elder_t, 201)
    selected = [column.name for column in stmt.selected_columns]
    assert tuple(selected) == read_adapter.DETAIL_SUPPLEMENT_LABELS
    sql = _sql(stmt)
    assert "WHERE service_order.order_id = 201" in sql
    assert "LEFT OUTER JOIN elder_profile" in sql
