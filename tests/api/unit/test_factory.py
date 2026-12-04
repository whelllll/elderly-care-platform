import os
from pathlib import Path
import subprocess
import sys

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app import create_app
from backend.config import ResponseCodes, Settings
from backend.registry import RouterProvider
from backend.runtime import Runtime
from backend.pagination import PageParams, PageResult


def test_import_and_factory_do_not_connect_or_read_database_url():
    code = '''
import sqlalchemy, pyodbc
def forbidden(*a, **k): raise AssertionError("unexpected database access")
sqlalchemy.create_engine = forbidden
pyodbc.connect = forbidden
from backend.app import create_app
from fastapi.testclient import TestClient
with TestClient(create_app()) as client:
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 503
'''
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "ELDERCARE_DATABASE_URL": "mssql+pyodbc://SECRET/Data"}
    env.pop("ELDERCARE_API_PROFILE", None)
    result = subprocess.run([sys.executable, "-B", "-c", code],
                            cwd=Path(__file__).resolve().parents[3], env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_lifespan_releases_successful_resources(harness):
    client, db, sessions, app, runtime = harness
    assert runtime.initialized
    assert not db.closed
    # Closing TestClient's context in harness performs this same lifecycle;
    # separate client below explicitly asserts the post-shutdown state.
    events = []
    class DB:
        def close(self): events.append("close")
    resource = Runtime(DB(), object(), initializer=lambda: events.append("start"))
    other = create_app(Settings(profile="test"), runtime_factory=lambda: resource)
    with TestClient(other):
        assert events == ["start"]
    assert events == ["start", "close"]
    assert not resource.initialized and resource.closed


def test_partial_initialization_is_cleaned_up():
    events = []
    class DB:
        def close(self): events.append("close")
    def fail():
        events.append("allocated")
        raise RuntimeError("initialization failed")
    resource = Runtime(DB(), object(), initializer=fail)
    app = create_app(Settings(profile="test"), runtime_factory=lambda: resource)
    with pytest.raises(RuntimeError, match="initialization failed"):
        with TestClient(app):
            pass
    assert events == ["allocated", "close"]
    assert app.state.runtime is None


def test_missing_required_resources_fails_startup():
    provider = RouterProvider("probe", APIRouter(), "/probe")
    app = create_app(Settings(enabled_modules=("probe",)), router_providers=(provider,))
    with pytest.raises(ValueError, match="require explicit test resources"):
        with TestClient(app):
            pass


def test_default_health_never_claims_database_ready():
    with TestClient(create_app()) as client:
        assert client.get("/health/live").json()["data"] == {"live": True}
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json()["details"]["ready"] is False
        assert client.get("/api/m2/orders").status_code == 404
        assert client.post("/api/login", json={}).status_code == 404


def test_test_resources_are_not_reported_as_real_readiness(harness):
    response = harness[0].get("/health/ready")
    assert response.status_code == 503
    assert response.json()["details"]["injected_resources_initialized"] is True
    assert response.json()["details"]["ready"] is False


def test_inactive_provider_is_not_registered():
    router = APIRouter()
    @router.get("/hidden")
    def hidden(): return {}
    app = create_app(router_providers=(RouterProvider("not-enabled", router, "/unused"),))
    with TestClient(app) as client:
        assert client.get("/api/unused/hidden").status_code == 404


def test_missing_enabled_provider_fails_explicitly():
    with pytest.raises(ValueError, match="not supplied"):
        create_app(Settings(enabled_modules=("m3",)))


def test_duplicate_provider_is_rejected():
    provider = RouterProvider("x", APIRouter(), "/x")
    with pytest.raises(ValueError, match="Duplicate"):
        create_app(router_providers=(provider, provider))


def test_injected_resources_require_explicit_test_profile():
    with pytest.raises(ValueError, match="test profile"):
        create_app(runtime_factory=lambda: None)


@pytest.mark.parametrize("prefix", ["api", "/api/", "/api?secret", "/api x"])
def test_prefix_validation(prefix):
    with pytest.raises(ValidationError): Settings(api_prefix=prefix)


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 201}, {"org_ids": [99]},
                                   {"page": True}, {"page_size": False}])
def test_page_parameters_reject_out_of_contract_values(params):
    with pytest.raises(ValidationError): PageParams(**params)


def test_page_defaults_and_dao_size_mapping():
    assert PageParams().dao_kwargs() == {"page": 1, "size": 20}
    assert PageParams(page=3, page_size=200).dao_kwargs() == {"page": 3, "size": 200}
    assert PageResult[int](items=[], total=100, page=2, page_size=20).total == 100


def test_candidate_codes_are_centralized_and_strictly_strings():
    assert all(isinstance(v, str) for v in ResponseCodes().model_dump().values())
    with pytest.raises(ValidationError): ResponseCodes(success=0)
