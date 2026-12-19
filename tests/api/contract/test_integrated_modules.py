"""Exercise actual server-profile registration with offline resources."""
from contextlib import contextmanager

from fastapi.testclient import TestClient
import pytest

from backend.app import create_app
from backend.config import Settings
from backend.runtime import Runtime
import backend.runtime_factory as runtime_factory


@pytest.fixture
def integrated_client(monkeypatch):
    class Database:
        @contextmanager
        def session(self):
            yield object()

        def close(self):
            pass

    runtime = Runtime(Database(), sessions=object())
    monkeypatch.setattr(runtime_factory, "build_runtime", lambda settings: runtime)
    app = create_app(Settings(profile="server", enabled_modules=(
        "common", "m1", "m2", "m3", "m4", "m5")))
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.mark.parametrize("path", [
    "/api/common/me", "/api/m1/elders", "/api/m2/orders",
    "/api/m3/caregivers", "/api/m5/subsidy/applications",
])
def test_registered_business_routes_require_authentication(integrated_client, path):
    response = integrated_client.get(path)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"


def test_openapi_includes_all_delivered_modules(integrated_client):
    paths = integrated_client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/api/common/login"]
    assert "put" in paths["/api/m1/elders/{elder_id}"]
    assert "post" in paths["/api/m2/orders/{order_id}/complete"]
    assert "get" in paths["/api/m3/work-records"]
    assert "post" in paths["/api/m5/quality/rectifications/{rectify_id}/review"]
    assert {(method, path) for path, operations in paths.items()
            if path.startswith("/api/m4/") for method in operations} == set(M4_ROUTES)


M4_ROUTES = [
    ("get", "/api/m4/elders/{elder_id}/devices"),
    ("get", "/api/m4/elders/{elder_id}/vitals"),
    ("get", "/api/m4/elders/{elder_id}/events"),
    ("get", "/api/m4/events"),
    ("get", "/api/m4/events/{event_id}"),
    ("post", "/api/m4/events"),
    ("post", "/api/m4/events/{event_id}/accept"),
    ("post", "/api/m4/events/{event_id}/close"),
    ("post", "/api/m4/elders/{elder_id}/vitals"),
]


@pytest.mark.parametrize("method,path", M4_ROUTES)
def test_m4_requires_authentication(integrated_client, method, path):
    response = integrated_client.request(method, path.format(elder_id=1, event_id=1))
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"


def test_configured_cors_accepts_m1_edit(integrated_client, monkeypatch):
    # Real deployments opt in to precise origins and PUT; no wildcard is added.
    app = create_app(Settings(cors_origins=("http://127.0.0.1:8090",),
                              cors_allow_methods=("GET", "POST", "PUT", "OPTIONS")))
    with TestClient(app) as client:
        response = client.options("/api/m1/elders/1", headers={
            "Origin": "http://127.0.0.1:8090",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        })
    assert response.status_code == 200
    assert "PUT" in response.headers["access-control-allow-methods"]
