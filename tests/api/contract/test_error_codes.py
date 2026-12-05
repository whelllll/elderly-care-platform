"""B0：公共错误码规范。

约定：
* 业务码是字符串，且只在 ``backend/config.py`` 的 ``ResponseCodes`` 定义一处；
* HTTP 状态码表达协议语义，业务码表达可判断的原因，两者分离；
* 成功 ``code/message/data``,错误 ``code/message/details``;
* 不再出现 ``HTTP_ERROR`` 这种"什么都往里倒"的兜底业务码。
"""
import pytest
from fastapi.testclient import TestClient

from backend.config import ResponseCodes, Settings
from backend.errors import FALLBACK_4XX, FALLBACK_5XX, HTTP_STATUS_POLICY, ResourceUnavailable, policy_for

AUTH = {"Authorization": "Bearer opaque-test-token"}

# 任务书要求的 6 个业务错误码 + 既有成功码，以及 500 兜底码。
EXPECTED_CODES = {
    "SUCCESS",
    "AUTHENTICATION_REQUIRED",
    "ACCESS_DENIED",
    "VALIDATION_ERROR",
    "NOT_FOUND",
    "CONFLICT",
    "DEPENDENCY_UNAVAILABLE",
    "INTERNAL_ERROR",
}


# ---------------------------------------------------------------- 码表本身
def test_codes_are_strings_and_centralized():
    values = ResponseCodes().model_dump().values()
    assert all(isinstance(value, str) for value in values)
    assert set(values) == EXPECTED_CODES


def test_http_error_code_no_longer_exists():
    # 明确的回归守卫：曾经的 HTTP_ERROR 兜底码必须彻底消失。
    assert "HTTP_ERROR" not in ResponseCodes().model_dump().values()


def test_status_policy_covers_the_required_statuses():
    for status in (401, 403, 404, 409, 422, 503):
        assert status in HTTP_STATUS_POLICY, status


def test_policy_separates_status_from_business_code():
    assert HTTP_STATUS_POLICY[401][0] == "authentication"
    assert HTTP_STATUS_POLICY[403][0] == "access_denied"
    assert HTTP_STATUS_POLICY[404][0] == "not_found"
    assert HTTP_STATUS_POLICY[409][0] == "conflict"
    assert HTTP_STATUS_POLICY[422][0] == "validation"
    assert HTTP_STATUS_POLICY[503][0] == "dependency_unavailable"


@pytest.mark.parametrize("status,expected_category", [
    (418, "validation"), (499, "validation"),
    (505, "internal"), (599, "internal")])
def test_unmapped_statuses_fall_back_by_class(status, expected_category):
    category, message = policy_for(status)
    assert category == expected_category
    assert message == (FALLBACK_4XX if status < 500 else FALLBACK_5XX)[1]


def test_policy_messages_are_fixed_strings():
    # 固定文案：不得包含任何格式化占位，避免把异常内容拼进来。
    for category, message in HTTP_STATUS_POLICY.values():
        assert isinstance(message, str) and message
        assert "{" not in message and "%" not in message


# ---------------------------------------------------------------- 成功
def test_success_envelope(harness):
    client, *_ = harness
    response = client.get("/api/probe/ok", headers=AUTH)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"code", "message", "data"}
    assert body["code"] == "SUCCESS"


# ---------------------------------------------------------------- 401 / 403
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic x"},
                                    {"Authorization": "Bearer "},
                                    {"Authorization": "Bearer expired"}])
def test_401_authentication_required(harness, headers):
    client, *_ = harness
    response = client.get("/api/probe/ok", headers=headers)
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "AUTHENTICATION_REQUIRED"
    assert set(body) == {"code", "message", "details"}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_403_access_denied(harness):
    client, *_ = harness
    response = client.get("/api/probe/denied", headers=AUTH)
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


# ---------------------------------------------------------------- 404 / 405 / 409
def test_404_not_found(harness):
    client, *_ = harness
    response = client.get("/SECRET_UNKNOWN_ADDRESS")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "NOT_FOUND"
    assert set(body) == {"code", "message", "details"}
    # 不回显请求路径。
    assert "SECRET_UNKNOWN_ADDRESS" not in response.text


def test_405_method_not_allowed_maps_to_validation(harness):
    # 405 没有独立业务码，按"请求形式不被接受"归 VALIDATION_ERROR。
    client, *_ = harness
    response = client.post("/health/live")
    assert response.status_code == 405
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_409_conflict(harness):
    client, *_ = harness
    response = client.get("/api/probe/http-error", headers=AUTH)
    assert response.status_code == 409
    assert response.json()["code"] == "CONFLICT"


def test_conflict_does_not_leak_exception_detail(harness):
    # harness 的 /http-error 故意把 SECRET_SQL_CONNECTION 放进 detail。
    client, *_ = harness
    response = client.get("/api/probe/http-error", headers=AUTH)
    assert "SECRET" not in response.text


# ---------------------------------------------------------------- 422
@pytest.mark.parametrize("query", ["page=0", "page_size=201", "page=true", "org_ids=SECRET_ADDRESS"])
def test_422_validation_error_keeps_only_error_count(harness, query):
    client, *_ = harness
    response = client.get("/api/probe/page?" + query, headers=AUTH)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert set(body) == {"code", "message", "details"}
    # 明细只给条数：Pydantic 的 input/msg 可能含请求体原值。
    assert set(body["details"]) == {"error_count"}
    assert body["details"]["error_count"] >= 1
    assert "SECRET" not in response.text


# ---------------------------------------------------------------- 503
def test_503_dependency_unavailable(harness):
    from backend.dependencies import get_runtime

    client, _, _, app, _ = harness

    def unavailable():
        raise ResourceUnavailable("SECRET_CONFIG")

    app.dependency_overrides[get_runtime] = unavailable
    response = client.get("/api/probe/ok", headers=AUTH)
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "DEPENDENCY_UNAVAILABLE"
    assert "SECRET" not in response.text
    assert body["details"] == {"ready": False}


# ---------------------------------------------------------------- 500
def test_unknown_exception_is_redacted_internal_error(harness):
    client, *_ = harness
    response = client.get("/api/probe/error", headers=AUTH)
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert set(body) == {"code", "message", "details"}
    for leaked in ("SECRET_PASSWORD", "SECRET_SQL", "SELECT", "SECRET_ADDRESS", "Traceback"):
        assert leaked not in response.text


def test_database_error_is_redacted_internal_error(harness):
    client, *_ = harness
    response = client.get("/api/probe/sql-error", headers=AUTH)
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    for leaked in ("SECRET_DRIVER", "SECRET_SQL", "SECRET_PASSWORD", "SECRET_DATABASE_URL"):
        assert leaked not in response.text


@pytest.mark.parametrize("native_code", [2601, 2627])
@pytest.mark.parametrize("wrapped", [False, True], ids=["pyodbc", "sqlalchemy"])
def test_unclassified_integrity_error_stays_redacted_500(harness, caplog, native_code, wrapped):
    import logging
    import pyodbc
    from sqlalchemy.exc import IntegrityError
    from backend.dependencies import RequestSession

    client, database, _, app, _ = harness
    diagnostic = f"SECRET_TABLE SECRET_CONSTRAINT SECRET_CONNECTION ({native_code})"

    @app.get("/unclassified-integrity-error")
    def failure(session: RequestSession):
        native = pyodbc.IntegrityError("23000", diagnostic)
        if wrapped:
            raise IntegrityError("INSERT SECRET_SQL", {"password": "SECRET_PASSWORD"}, native)
        raise native

    with caplog.at_level(logging.INFO, logger="eldercare.api"):
        response = client.get("/unclassified-integrity-error")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert response.json()["details"] == {}
    assert response.headers["x-request-id"]
    assert database.events == ["open", "rollback", "close"]
    assert "SECRET" not in response.text
    assert "SECRET" not in caplog.text


# ---------------------------------------------------------------- 全局一致性
def test_no_endpoint_ever_returns_http_error_code(harness):
    client, *_ = harness
    probes = [
        ("get", "/api/probe/ok", AUTH),
        ("get", "/api/probe/ok", {}),
        ("get", "/api/probe/denied", AUTH),
        ("get", "/api/probe/page?page=0", AUTH),
        ("get", "/api/probe/http-error", AUTH),
        ("get", "/api/probe/error", AUTH),
        ("get", "/api/probe/sql-error", AUTH),
        ("get", "/SECRET_UNKNOWN_ADDRESS", {}),
        ("post", "/health/live", AUTH),
    ]
    for method, path, headers in probes:
        response = getattr(client, method)(path, headers=headers)
        body = response.json()
        assert body["code"] != "HTTP_ERROR", (method, path)
        assert isinstance(body["code"], str)


def test_error_envelope_shape_is_uniform_across_statuses(harness):
    client, *_ = harness
    probes = [("/api/probe/ok", {}), ("/api/probe/denied", AUTH),
              ("/api/probe/page?page=0", AUTH), ("/api/probe/http-error", AUTH),
              ("/SECRET_UNKNOWN_ADDRESS", {}), ("/api/probe/error", AUTH)]
    for path, headers in probes:
        response = client.get(path, headers=headers)
        if response.status_code >= 400:
            assert set(response.json()) == {"code", "message", "details"}, path
            assert response.headers["x-request-id"], path


def test_codes_can_be_overridden_without_touching_routes(harness):
    # 码表集中在 Settings.codes，替换后路由无需改动。
    client, _, _, app, _ = harness
    app.state.settings = app.state.settings.model_copy(
        update={"codes": ResponseCodes(success="OK", conflict="STATE_CONFLICT")})
    assert client.get("/api/probe/ok", headers=AUTH).json()["code"] == "OK"
    assert client.get("/api/probe/http-error", headers=AUTH).json()["code"] == "STATE_CONFLICT"
