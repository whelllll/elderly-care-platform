import logging

import pytest
from fastapi.testclient import TestClient
from persistence_python.permissions.types import Principal
from backend.config import ResponseCodes


@pytest.mark.parametrize("header", [{}, {"Authorization": "Basic secret"},
                                   {"Authorization": "Bearer "}])
def test_missing_or_invalid_scheme_is_401_without_business_or_session(harness, header):
    client, db, store, *_ = harness
    response = client.get("/api/probe/ok", headers=header)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"
    assert db.events == []
    assert store.resolved == []


def test_expired_token_rolls_back_and_closes(harness):
    client, db, *_ = harness
    response = client.get("/api/probe/ok", headers={"Authorization": "Bearer expired"})
    assert response.status_code == 401
    assert db.events == ["open", "resolve", "rollback", "close"]


def test_server_identity_ignores_forged_client_identity(harness, auth):
    client, db, store, *_ = harness
    response = client.get("/api/probe/ok?user_id=999&role_code=SYS_ADMIN&org_id=888",
                          headers={**auth, "X-Role-Code": "SYS_ADMIN"})
    assert response.status_code == 200
    assert response.json()["data"] == {"user_id": 7, "role_code": "COMMUNITY_ADMIN"}
    assert store.resolved[0][0] is db.session_objects[0]
    assert db.events == ["open", "resolve", "route", "commit", "close"]
    assert db.session_objects[0].closed


def test_original_rbac_denies_before_route(harness, auth):
    client, db, *_ = harness
    response = client.get("/api/probe/denied", headers=auth)
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"
    assert db.events == ["open", "resolve", "rollback", "close"]


def test_original_identity_binding_check_is_retained(harness, auth):
    client, db, store, *_ = harness
    store.actor = Principal(9, "unbound", "ELDER")
    response = client.get("/api/probe/denied", headers=auth)
    assert response.status_code == 403
    assert "denied_route_should_not_run" not in db.events


def test_unknown_program_error_is_500_not_422_and_rolls_back(harness, auth):
    client, db, *_ = harness
    response = client.get("/api/probe/error", headers=auth)
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "SECRET" not in response.text
    assert db.events == ["open", "resolve", "rollback", "close"]


def test_unknown_sql_error_and_parameters_are_not_exposed(harness, auth, caplog):
    response = harness[0].get("/api/probe/sql-error", headers=auth)
    assert response.status_code == 500
    assert "SECRET" not in response.text
    assert "SECRET" not in "\n".join(r.getMessage() for r in caplog.records)
    assert harness[1].events == ["open", "resolve", "rollback", "close"]


def test_unavailable_resource_has_uniform_503_without_opening_session(harness, auth):
    from backend.dependencies import get_runtime
    from backend.errors import ResourceUnavailable
    client, db, _, app, _ = harness
    def unavailable(): raise ResourceUnavailable("SECRET_CONFIG")
    app.dependency_overrides[get_runtime] = unavailable
    response = client.get("/api/probe/ok", headers=auth)
    assert response.status_code == 503
    assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"
    assert "SECRET" not in response.text
    assert db.events == []


def test_commit_failure_cannot_return_success(harness, auth):
    client, db, *_ = harness
    db.commit_fails = True
    response = client.get("/api/probe/ok", headers=auth)
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "SECRET" not in response.text
    assert db.events == ["open", "resolve", "route", "commit", "rollback", "close"]


def test_response_validation_fails_before_commit(harness, auth):
    client, db, *_ = harness
    response = client.get("/api/probe/invalid-response", headers=auth)
    assert response.status_code == 500
    assert "SECRET" not in response.text
    assert db.events == ["open", "resolve", "rollback", "close"]


def test_materialized_dto_survives_closed_session(harness, auth):
    client, db, *_ = harness
    response = client.get("/api/probe/materialized", headers=auth)
    assert db.session_objects[0].closed
    assert response.status_code == 200
    assert response.json()["data"] == {"value": 42}
    assert db.events.count("commit") == 1


@pytest.mark.parametrize("path,method,expected", [
    ("/nonexistent", "get", 404), ("/health/live", "post", 405),
    ("/api/probe/http-error", "get", 409),
    ("/api/probe/page?page=0", "get", 422),
    ("/api/probe/page?org_ids=SECRET_ADDRESS", "get", 422)])
def test_uniform_error_envelope(harness, auth, path, method, expected):
    response = getattr(harness[0], method)(path, headers=auth)
    assert response.status_code == expected
    assert set(response.json()) == {"code", "message", "details"}
    assert isinstance(response.json()["code"], str)
    assert "SECRET" not in response.text
    assert response.headers["x-request-id"]


def test_page_model_in_http_uses_candidate_envelope(harness, auth):
    response = harness[0].get("/api/probe/page?page=2&page_size=5", headers=auth)
    assert response.status_code == 200
    assert response.json()["data"] == {"items": [], "total": 20, "page": 2, "page_size": 5}


def test_candidate_code_policy_can_change_without_route_edits(harness, auth):
    client, _, _, app, _ = harness
    app.state.settings = app.state.settings.model_copy(update={
        "codes": ResponseCodes(success="CANDIDATE_OK")})
    assert client.get("/api/probe/ok", headers=auth).json()["code"] == "CANDIDATE_OK"


def test_overrides_are_restorable(harness, auth):
    client, db, _, app, _ = harness
    from backend.dependencies import get_principal
    app.dependency_overrides[get_principal] = lambda: Principal(99, "override", "SYS_ADMIN")
    assert client.get("/api/probe/identity", headers=auth).json()["data"]["user_id"] == 99
    app.dependency_overrides.pop(get_principal)
    assert client.get("/api/probe/identity", headers=auth).json()["data"]["user_id"] == 7


def test_logs_only_metadata_and_never_sensitive_payload(harness, auth, caplog):
    client, *_ = harness
    with caplog.at_level(logging.INFO, logger="eldercare.api"):
        response = client.get("/api/probe/records/SECRET_ELDER_NAME?address=SECRET_ADDRESS",
                              headers={**auth, "Cookie": "SECRET_COOKIE", "X-Request-ID": "SECRET_ID"})
        client.get("/api/probe/error", headers=auth)
        client.get("/api/probe/http-error", headers=auth)
        client.get("/SECRET_UNKNOWN_ADDRESS", headers=auth)
    own_records = [r for r in caplog.records if r.name.startswith("eldercare.api")]
    text = "\n".join(r.getMessage() for r in own_records)
    assert "SECRET" not in text
    assert "opaque-test-token" not in text
    assert "/api/probe/records/{record_id}" in text
    assert "<unmatched>" in text
    assert "duration_ms=" in text and "status=500" in text
    assert len(response.headers["x-request-id"]) == 32
