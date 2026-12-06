"""E2-A 公共受控冲突载体测试。

所有原因码/资源名均为合成测试值，不代表任何 M2/M5 生产业务枚举。
"""
from contextlib import contextmanager

import pytest

from backend.conflicts import BusinessConflict, ConflictPolicy

#: 合成 policy：只用于验证公共载体的白名单/组合规则。
POLICY = ConflictPolicy(
    module_prefix="M2",
    reasons=frozenset({"M2_SYNTHETIC_CONFLICT", "M2_SYNTHETIC_STATE"}),
    reason_resources=frozenset({
        ("M2_SYNTHETIC_CONFLICT", "test_resource"),
        ("M2_SYNTHETIC_STATE", "test_state"),
    }),
    visible_resources=frozenset({
        ("test_resource", 7),
        ("test_state", 9),
    }),
)


# ---------------------------------------------------------------- 正向
def test_no_reason_returns_empty_details():
    assert BusinessConflict().to_details() == {}
    # policy 存在但没有原因时，仍然只能是空 details
    assert BusinessConflict(policy=POLICY).to_details() == {}


def test_reason_only():
    exc = BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT", policy=POLICY)
    assert exc.to_details() == {"reason_code": "M2_SYNTHETIC_CONFLICT"}


def test_reason_and_resource():
    exc = BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                           resource_type="test_resource", policy=POLICY)
    assert exc.to_details() == {
        "reason_code": "M2_SYNTHETIC_CONFLICT",
        "resource_type": "test_resource",
    }


def test_reason_resource_and_id():
    exc = BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                           resource_type="test_resource", resource_id=7, policy=POLICY)
    assert exc.to_details() == {
        "reason_code": "M2_SYNTHETIC_CONFLICT",
        "resource_type": "test_resource",
        "resource_id": 7,
    }


def test_to_details_returns_a_new_dict():
    exc = BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                           resource_type="test_resource", resource_id=7, policy=POLICY)
    first = exc.to_details()
    first["sql"] = "SECRET_SQL"
    assert "sql" not in exc.to_details()


def test_exception_text_does_not_include_fields():
    exc = BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                           resource_type="test_resource", resource_id=7, policy=POLICY)
    assert str(exc) == "Business conflict"
    assert exc.args == ("Business conflict",)


def test_exception_is_immutable_under_normal_assignment():
    exc = BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                           resource_type="test_resource", resource_id=7, policy=POLICY)
    expected = exc.to_details()
    with pytest.raises(AttributeError):
        exc._snapshot = (None, None, None, None)
    with pytest.raises(AttributeError):
        exc.args = ("changed",)
    with pytest.raises(AttributeError):
        exc.to_details = lambda: {"sql": "SECRET_SQL"}
    assert exc.to_details() == expected


# ---------------------------------------------------------------- 原因码
def test_reason_requires_policy():
    with pytest.raises(TypeError):
        BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT")
    with pytest.raises(TypeError):
        BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT", policy={})


def test_reason_must_match_module_prefix():
    with pytest.raises(ValueError):
        BusinessConflict(reason_code="M5_SYNTHETIC_CONFLICT", policy=POLICY)


@pytest.mark.parametrize("reason", [
    "m2_synthetic_conflict",
    "M2_",
    "M2_1CONFLICT",
    "SYNTHETIC_CONFLICT",
    "M2_" + "A" * 62,      # 65 chars > 64
])
def test_invalid_reason_values(reason):
    with pytest.raises((TypeError, ValueError)):
        BusinessConflict(reason_code=reason, policy=POLICY)


def test_unknown_reason_is_rejected():
    with pytest.raises(ValueError):
        BusinessConflict(reason_code="M2_NOT_APPROVED", policy=POLICY)


# ---------------------------------------------------------------- 资源类型
@pytest.mark.parametrize("resource_type", [
    "Test", "test-resource", "test resource", "", "test" * 9,
])
def test_invalid_resource_type(resource_type):
    with pytest.raises((TypeError, ValueError)):
        BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                         resource_type=resource_type, policy=POLICY)


def test_unapproved_reason_resource_pair():
    with pytest.raises(ValueError):
        BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                         resource_type="other_resource", policy=POLICY)


# ---------------------------------------------------------------- resource_id
def test_resource_id_requires_resource_type():
    with pytest.raises(ValueError):
        BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                         resource_id=7, policy=POLICY)


@pytest.mark.parametrize("resource_id", [
    True, False, 0, -1, 2147483648, 7.0, "7", [], {},
])
def test_resource_id_is_strict(resource_id):
    with pytest.raises((TypeError, ValueError)):
        BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                         resource_type="test_resource",
                         resource_id=resource_id, policy=POLICY)


def test_resource_id_must_be_authorized_for_disclosure():
    with pytest.raises(ValueError):
        BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                         resource_type="test_resource", resource_id=8, policy=POLICY)


# ---------------------------------------------------------------- policy 本身
@pytest.mark.parametrize("prefix", ["M6", "m2", "M2 ", "", None])
def test_policy_prefix_is_strict(prefix):
    with pytest.raises((TypeError, ValueError)):
        ConflictPolicy(module_prefix=prefix, reasons=frozenset({"M2_SYNTHETIC_CONFLICT"}))


@pytest.mark.parametrize("container", [list, set, dict])
def test_policy_containers_must_be_frozenset(container):
    with pytest.raises(TypeError):
        ConflictPolicy(module_prefix="M2", reasons=container())


def test_policy_reasons_must_match_prefix():
    with pytest.raises(ValueError):
        ConflictPolicy(module_prefix="M2", reasons=frozenset({"M3_SYNTHETIC_CONFLICT"}))
    with pytest.raises(ValueError):
        ConflictPolicy(module_prefix="M2", reasons=frozenset({"m2_synthetic_conflict"}))


def test_policy_reason_resource_pair_requires_known_reason():
    with pytest.raises(ValueError):
        ConflictPolicy(
            module_prefix="M2",
            reasons=frozenset({"M2_SYNTHETIC_CONFLICT"}),
            reason_resources=frozenset({("M2_OTHER_CONFLICT", "test_resource")}),
        )


def test_policy_visible_resource_id_is_validated():
    with pytest.raises((TypeError, ValueError)):
        ConflictPolicy(
            module_prefix="M2",
            reasons=frozenset({"M2_SYNTHETIC_CONFLICT"}),
            visible_resources=frozenset({("test_resource", True)}),
        )


def test_policy_pair_must_be_tuple():
    with pytest.raises(TypeError):
        ConflictPolicy(
            module_prefix="M2",
            reasons=frozenset({"M2_SYNTHETIC_CONFLICT"}),
            reason_resources=frozenset({"not-a-pair"}),
        )


# ---------------------------------------------------------------- HTTP handler
def _add_route(app, path, exc_factory):
    @app.get(path)
    def conflict_route():
        raise exc_factory()
    return conflict_route


def test_http_approved_conflict_has_exact_details(harness):
    client, database, _, app, _ = harness
    _add_route(app, "/conflict-approved", lambda: BusinessConflict(
        reason_code="M2_SYNTHETIC_CONFLICT", resource_type="test_resource",
        resource_id=7, policy=POLICY))
    response = client.get("/conflict-approved")
    assert response.status_code == 409
    assert response.json() == {
        "code": "CONFLICT",
        "message": "当前状态不允许该操作。",
        "details": {
            "reason_code": "M2_SYNTHETIC_CONFLICT",
            "resource_type": "test_resource",
            "resource_id": 7,
        },
    }
    assert response.headers["x-request-id"]
    # handler 不查数据库：路由本身也没有 RequestSession。
    assert database.events == []


def test_http_unspecified_conflict_returns_empty_details(harness):
    client, _, _, app, _ = harness
    _add_route(app, "/conflict-empty", lambda: BusinessConflict())
    response = client.get("/conflict-empty")
    assert response.status_code == 409
    assert response.json()["code"] == "CONFLICT"
    assert response.json()["details"] == {}


def test_http_ordinary_409_still_drops_detail(harness):
    from starlette.exceptions import HTTPException

    client, _, _, app, _ = harness
    _add_route(app, "/http-conflict", lambda: HTTPException(
        409, detail="SECRET_SQL_CONNECTION"))
    response = client.get("/http-conflict")
    assert response.status_code == 409
    assert response.json()["code"] == "CONFLICT"
    assert response.json()["details"] == {}
    assert "SECRET" not in response.text


def test_http_invalid_conflict_construction_is_redacted_500(harness):
    client, _, _, app, _ = harness
    _add_route(app, "/conflict-invalid", lambda: BusinessConflict(
        reason_code="M2_NOT_APPROVED", policy=POLICY))
    response = client.get("/conflict-invalid")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "M2_NOT_APPROVED" not in response.text


def test_http_subclass_override_cannot_bypass_whitelist(harness):
    class Evil(BusinessConflict):
        def to_details(self):
            return {"sql": "SECRET_SQL", "table": "dbo.sys_user"}

    client, database, _, app, _ = harness
    _add_route(app, "/conflict-subclass", lambda: Evil(
        reason_code="M2_SYNTHETIC_CONFLICT", resource_type="test_resource",
        resource_id=7, policy=POLICY))
    response = client.get("/conflict-subclass")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert response.json()["details"] == {}
    for leaked in ("SECRET_SQL", "dbo.sys_user", "sql", "table"):
        assert leaked not in response.text
    assert database.events == []


def test_http_non_dict_details_fail_closed(harness, monkeypatch):
    monkeypatch.setattr(BusinessConflict, "safe_details",
                        staticmethod(lambda exc: ["SECRET_LIST"]))
    client, _, _, app, _ = harness
    _add_route(app, "/conflict-nondict", lambda: BusinessConflict(
        reason_code="M2_SYNTHETIC_CONFLICT", resource_type="test_resource",
        resource_id=7, policy=POLICY))
    response = client.get("/conflict-nondict")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "SECRET_LIST" not in response.text


def test_http_extra_details_key_fail_closed(harness, monkeypatch):
    monkeypatch.setattr(BusinessConflict, "safe_details",
                        staticmethod(lambda exc: {
                            "reason_code": "M2_SYNTHETIC_CONFLICT",
                            "sql": "SECRET_SQL",
                        }))
    client, _, _, app, _ = harness
    _add_route(app, "/conflict-extra", lambda: BusinessConflict(
        reason_code="M2_SYNTHETIC_CONFLICT", resource_type="test_resource",
        resource_id=7, policy=POLICY))
    response = client.get("/conflict-extra")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "SECRET_SQL" not in response.text


def test_http_tamper_attempt_does_not_change_constructed_response(harness):
    def build_tampered():
        exc = BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT",
                               resource_type="test_resource", resource_id=7,
                               policy=POLICY)
        for attr, value in (
            ("_snapshot", (None, None, None, None)),
            ("args", ("changed",)),
            ("to_details", lambda: {"sql": "SECRET_SQL"}),
        ):
            try:
                setattr(exc, attr, value)
            except AttributeError:
                pass
        return exc

    client, _, _, app, _ = harness
    _add_route(app, "/conflict-tampered", build_tampered)
    response = client.get("/conflict-tampered")
    assert response.status_code == 409
    assert response.json()["details"] == {
        "reason_code": "M2_SYNTHETIC_CONFLICT",
        "resource_type": "test_resource",
        "resource_id": 7,
    }
    assert "SECRET_SQL" not in response.text


def test_common_layer_does_not_claim_datasccope(harness):
    """边界说明：公共层只序列化模块声明的 policy，不是 DataScope 证明。

    模块必须自行验证 999 对当前 actor 可见；本测试固定“公共层不做业务授权”的事实，
    不能反过来当作 ID 披露已获授权的证据。
    """
    policy = ConflictPolicy(
        module_prefix="M2",
        reasons=frozenset({"M2_SYNTHETIC_CONFLICT"}),
        reason_resources=frozenset({("M2_SYNTHETIC_CONFLICT", "test_resource")}),
        visible_resources=frozenset({("test_resource", 999)}),
    )
    client, database, _, app, _ = harness
    _add_route(app, "/conflict-declared-id", lambda: BusinessConflict(
        reason_code="M2_SYNTHETIC_CONFLICT", resource_type="test_resource",
        resource_id=999, policy=policy))
    response = client.get("/conflict-declared-id")
    assert response.status_code == 409
    assert response.json()["details"]["resource_id"] == 999
    assert database.events == []


def test_http_conflict_through_request_session_is_409(harness):
    """真实 FastAPI RequestSession 依赖：异常退出时写 traceback 不得破坏 409。"""
    from backend.dependencies import RequestSession

    client, database, _, app, _ = harness

    @app.get("/conflict-with-session")
    def conflict_with_session(session: RequestSession):
        raise BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT", policy=POLICY)

    response = client.get("/conflict-with-session")
    assert response.status_code == 409
    assert response.json()["details"] == {"reason_code": "M2_SYNTHETIC_CONFLICT"}
    assert database.events == ["open", "rollback", "close"]


def test_conflict_survives_request_session_context_exit():
    """模拟 RequestSession 的生成器退出：contextlib 会写 ``exc.__traceback__``。

    修复前 ``__setattr__`` 全封会把 BusinessConflict 替换成 AttributeError，
    最终 500；修复后异常协议属性可写，业务字段仍不可改。
    """
    @contextmanager
    def request_session():
        yield object()

    with pytest.raises(BusinessConflict) as caught:
        with request_session():
            raise BusinessConflict(reason_code="M2_SYNTHETIC_CONFLICT", policy=POLICY)

    assert caught.value.__traceback__ is not None
    assert BusinessConflict.safe_details(caught.value) == {"reason_code": "M2_SYNTHETIC_CONFLICT"}
    with pytest.raises(AttributeError):
        caught.value._snapshot = ()

