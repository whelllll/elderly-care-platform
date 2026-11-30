"""Python调用正式M5过程与留痕查询；复用独立库及M2跨模块夹具。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pyodbc
import pytest
from sqlalchemy import text

from .errors import AccessDenied
from .member2_dao import Member2DAO
from .member5_dao import Member5DAO
from .test_audit_tasks import committed_env, wait_for_block
from .test_business import create_order, create_rectification, dispatch_order


def pending_rectification(database, f, organization):
    with database.session() as session:
        oid = create_order(session, f)
        did = dispatch_order(session, f, oid)
        rid = create_rectification(session, f, oid, organization=organization)
    return oid, did, rid


@pytest.mark.parametrize("organization", [False, True], ids=["caregiver", "organization"])
def test_python_three_reviews_history_and_accept_recovery(database, committed_env, organization):
    f, dao, orders = committed_env, Member5DAO(), Member2DAO()
    oid, did, rid = pending_rectification(database, f, organization)
    manager, reviewer = f["actors"]["ORG_MANAGER"], f["actors"]["STREET_SUPERVISOR"]
    with database.session() as session:
        assert dao.rectification_history(session, manager, rid) == []
        blocked = orders.blocked_scope(session, f["actors"]["COMMUNITY_ADMIN"], f["caregivers"][0].caregiver_id)
        assert blocked["caregiver"] and bool(blocked["org"]) == organization
    with pytest.raises(pyodbc.Error, match="51121"):
        with database.session() as session:
            orders.accept_order(session, f["actors"]["CAREGIVER"], oid, did)
    previous = []
    results = ["不通过", "不通过", "通过"]
    for seq, result in enumerate(results, 1):
        with database.session() as session:
            assert dao.submit_rectification(session, manager, rid, f"Python第{seq}轮提交") == "待复查"
            assert [dict(r) for r in dao.rectification_history(session, manager, rid)] == previous
            assert dao.review_rectification(session, reviewer, rid, result, f"Python第{seq}轮复查") == (
                "N" if result == "通过" else "Y")
        # 新会话读取真实提交结果，避免ORM身份缓存或未提交数据冒充留痕。
        with database.session() as session:
            history = [dict(r) for r in dao.rectification_history(session, manager, rid)]
            assert history[:-1] == previous
            assert [r["review_seq"] for r in history] == list(range(1, seq + 1))
            assert [r["review_result"] for r in history] == results[:seq]
            assert len({r["review_log_id"] for r in history}) == seq
            assert all(r["rectify_id"] == rid and r["reviewer_id"] == reviewer.user_id
                       and r["review_time"] is not None and r["logged_at"] is not None for r in history)
            latest = dao.rectifications.required(session, rid, manager)
            assert latest.review_result == result
            assert latest.rectify_status == ("复查通过" if seq == 3 else "复查不通过")
            assert latest.restrict_flag == ("N" if seq == 3 else "Y")
            previous = history
    with database.session() as session:
        assert not orders.blocked_scope(session, f["actors"]["COMMUNITY_ADMIN"], f["caregivers"][0].caregiver_id)["caregiver"]
        orders.accept_order(session, f["actors"]["CAREGIVER"], oid, did)
        assert orders.orders.required(session, oid, f["actors"]["COMMUNITY_ADMIN"]).order_status == "待服务"


@pytest.mark.parametrize("organization", [False, True], ids=["caregiver", "organization"])
def test_python_review_rollback_removes_history_and_restores_latest(database, committed_env, organization):
    f, dao = committed_env, Member5DAO()
    _, _, rid = pending_rectification(database, f, organization)
    manager, reviewer = f["actors"]["ORG_MANAGER"], f["actors"]["STREET_SUPERVISOR"]
    with database.session() as session:
        dao.submit_rectification(session, manager, rid)
    writer = database.session_factory()
    try:
        dao.review_rectification(writer, reviewer, rid, "不通过", "应随事务回滚")
        assert len(dao.rectification_history(writer, manager, rid)) == 1
        writer.rollback()
    finally:
        writer.close()
    with database.session() as session:
        row = dao.rectifications.required(session, rid, manager)
        assert (row.rectify_status, row.review_result, row.restrict_flag) == ("待复查", None, "Y")
        assert dao.rectification_history(session, manager, rid) == []
        dao.review_rectification(session, reviewer, rid, "通过", "回滚后重试")
    with database.session() as session:
        rows = dao.rectification_history(session, manager, rid)
        assert [(r["review_seq"], r["review_result"]) for r in rows] == [(1, "通过")]


@pytest.mark.parametrize("commit_writer", [True, False], ids=["commit", "rollback"])
def test_concurrent_python_reviews_keep_one_history_sequence(database, committed_env, commit_writer):
    f, dao = committed_env, Member5DAO()
    _, _, rid = pending_rectification(database, f, True)
    manager, reviewer = f["actors"]["ORG_MANAGER"], f["actors"]["STREET_SUPERVISOR"]
    with database.session() as session:
        dao.submit_rectification(session, manager, rid)
    writer, ready, info = database.session_factory(), Event(), {}

    def second_review():
        with database.session() as session:
            session.execute(text("SET LOCK_TIMEOUT 10000"))
            info["spid"] = session.scalar(text("SELECT @@SPID"))
            ready.set()
            try:
                dao.review_rectification(session, reviewer, rid, "通过")
            except ValueError as error:
                assert "必须先提交整改" in str(error)
                return "stale"
            return "reviewed"

    try:
        blocker = writer.scalar(text("SELECT @@SPID"))
        dao.review_rectification(writer, reviewer, rid, "不通过")
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(second_review)
            try:
                wait_for_block(database, blocker, info, ready)
                assert info["spid"] != blocker
            finally:
                writer.commit() if commit_writer else writer.rollback()
            assert future.result(timeout=15) == ("stale" if commit_writer else "reviewed")
        with database.session() as session:
            rows = dao.rectification_history(session, manager, rid)
            expected = "不通过" if commit_writer else "通过"
            assert [(r["review_seq"], r["review_result"]) for r in rows] == [(1, expected)]
            row = dao.rectifications.required(session, rid, manager)
            assert row.review_result == expected and row.restrict_flag == ("Y" if commit_writer else "N")
    finally:
        writer.rollback()
        writer.close()


@pytest.mark.parametrize("role", ["ELDER", "FAMILY"])
def test_history_does_not_expand_read_permissions(session, fixture, role):
    oid = create_order(session, fixture)
    rid = create_rectification(session, fixture, oid, organization=True)
    with pytest.raises(AccessDenied):
        Member5DAO().rectification_history(session, fixture["actors"][role], rid)


def test_history_rejects_other_organization_and_missing_record(session, fixture):
    oid = create_order(session, fixture)
    rid = create_rectification(session, fixture, oid, organization=True)
    actor = fixture["actors"]["ORG_MANAGER"]
    other = replace(actor, org_id=fixture["orgs"][1].org_id)
    for principal, pk in [(other, rid), (actor, 2147483647)]:
        with pytest.raises(AccessDenied):
            Member5DAO().rectification_history(session, principal, pk)
