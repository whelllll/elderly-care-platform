"""M2 列表/详情 SQL 结构测试（stub 表，不连数据库）。

DeferredReflection 未反射前真实表列数为 0；用同构 stub 表验证投影白名单、
LEFT JOIN、COUNT 与列表 WHERE 一致性、DataScope 位置及详情补充字段面。
"""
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
        Column("service_latitude", Numeric(10, 7)),
        Column("service_longitude", Numeric(10, 7)),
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


def test_list_projects_exactly_the_whitelist():
    stmt, _ = _list_and_count()
    selected = [column.name for column in stmt.selected_columns]
    assert tuple(selected) == read_adapter.ORDER_LIST_LABELS
    assert len(selected) == 17


def test_list_uses_left_joins_so_display_fields_cannot_drop_rows():
    sql = _sql(_list_and_count()[0])
    assert "LEFT OUTER JOIN elder_profile" in sql
    assert "LEFT OUTER JOIN service_item" in sql
    assert "elder_profile.elder_id = service_order.elder_id" in sql
    assert "service_item.service_id = service_order.service_id" in sql


def test_list_orders_by_primary_key_and_applies_offset_limit():
    sql = _sql(_list_and_count(page=3, page_size=5)[0])
    assert "ORDER BY service_order.order_id" in sql
    assert "LIMIT 5 OFFSET 10" in sql


def test_count_is_single_table_and_has_no_paging():
    sql = _sql(_list_and_count()[1])
    assert "count(*)" in sql.lower()
    assert "JOIN" not in sql
    assert "LIMIT" not in sql and "OFFSET" not in sql and "ORDER BY" not in sql


def test_count_and_list_share_the_identical_where_clause():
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


def test_data_scope_predicate_is_applied_to_both_statements(monkeypatch):
    sentinel = lambda table, columns, actor: columns.order_id.in_([1, 2])  # noqa: E731
    monkeypatch.setattr(read_adapter, "predicate", sentinel)
    for sql in (_sql(_list_and_count()[0]), _sql(_list_and_count()[1])):
        assert "service_order.order_id IN (1, 2)" in sql


def test_list_where_uses_the_authenticated_actor_not_a_fixed_scope(monkeypatch):
    """列表/COUNT 必须把当前 Principal 交给 predicate；不得写死某个角色范围。"""
    seen = []

    def spy(table_name, columns, actor):
        seen.append((table_name, actor.role_code))
        from sqlalchemy import true
        return true()

    monkeypatch.setattr(read_adapter, "predicate", spy)
    for role in ("ELDER", "CAREGIVER", "ORG_MANAGER"):
        actor = Principal(1, "u", role, elder_id=1, caregiver_id=1, org_id=1)
        _list_and_count(actor=actor)
    assert seen == [("service_order", role) for role in
                    ("ELDER", "ELDER", "CAREGIVER", "CAREGIVER",
                     "ORG_MANAGER", "ORG_MANAGER")]


def test_detail_supplement_only_adds_elder_name_and_remark():
    order_t, elder_t, _ = _tables()
    stmt = read_adapter.build_detail_supplement_stmt(order_t, elder_t, 201)
    selected = [column.name for column in stmt.selected_columns]
    assert tuple(selected) == read_adapter.DETAIL_SUPPLEMENT_LABELS
    sql = _sql(stmt)
    assert "WHERE service_order.order_id = 201" in sql
    assert "LEFT OUTER JOIN elder_profile" in sql
    # 历史订单只补充姓名与备注，不读取老人档案其它列。
    assert "elder_profile.elder_name" in sql
    assert "phone" not in sql and "id_card" not in sql and "address" not in sql
