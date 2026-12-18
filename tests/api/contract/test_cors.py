"""B0 并行项：CORS 接线。

覆盖：来源白名单、预检、方法与请求头白名单、Bearer 请求、未授权来源拿不到允许头、
不通配、预检不触发鉴权、配置变更真实生效。
"""
from contextlib import contextmanager

import pytest
from fastapi import APIRouter, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import CurrentPrincipal, get_runtime
from backend.registry import RouterProvider
from backend.responses import success
from backend.runtime import Runtime
from persistence_python.errors import AuthenticationError
from persistence_python.permissions.types import Principal

ALLOWED = "http://localhost:8090"
ALLOWED_ALT = "http://127.0.0.1:8090"
OTHER = "http://evil.example.com"
PREFLIGHT_HEADERS = {"Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "authorization,content-type"}


class StubSession:
    closed = False


class StubDatabase:
    def __init__(self):
        self.closed = False

    @contextmanager
    def session(self):
        yield StubSession()

    def close(self):
        self.closed = True


class StubSessions:
    def login(self, username, password):
        raise AuthenticationError("stub 不实现登录")

    def resolve(self, session, token):
        if token != "good-token":
            raise AuthenticationError("登录会话已失效。")
        return Principal(7, "u", "COMMUNITY_ADMIN", org_id=21)

    def logout(self, token):
        return None


def _app(*, origins=(ALLOWED,), methods=None, headers=None):
    runtime = Runtime(StubDatabase(), StubSessions())
    router = APIRouter()

    @router.get("/ok")
    def ok(request: Request):
        return success(request, {"ok": True})

    @router.get("/guarded")
    def guarded(request: Request, actor: CurrentPrincipal):
        return success(request, {"user_id": actor.user_id})

    kwargs = {"cors_origins": tuple(origins)}
    if methods is not None:
        kwargs["cors_allow_methods"] = tuple(methods)
    if headers is not None:
        kwargs["cors_allow_headers"] = tuple(headers)

    app = create_app(Settings(profile="test", enabled_modules=("probe",), **kwargs),
                     runtime_factory=lambda: runtime,
                     router_providers=(RouterProvider("probe", router, "/probe", require_auth=False),))
    app.dependency_overrides[get_runtime] = lambda: runtime
    return app


def _client(app):
    return TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------- 未配置
def test_without_cors_origins_no_cors_headers_are_emitted():
    with _client(_app(origins=())) as client:
        response = client.get("/api/probe/ok", headers={"Origin": ALLOWED})
        assert response.status_code == 200
        assert "access-control-allow-origin" not in response.headers


def test_without_cors_origins_preflight_is_not_handled():
    with _client(_app(origins=())) as client:
        response = client.options("/api/probe/ok", headers={"Origin": ALLOWED, **PREFLIGHT_HEADERS})
        assert "access-control-allow-origin" not in response.headers


# ---------------------------------------------------------------- 简单请求
def test_allowed_origin_gets_exact_acao(demo=None):
    with _client(_app()) as client:
        response = client.get("/api/probe/ok", headers={"Origin": ALLOWED})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert "origin" in response.headers["vary"].lower()


def test_disallowed_origin_gets_no_allow_origin_header():
    with _client(_app()) as client:
        response = client.get("/api/probe/ok", headers={"Origin": OTHER})
    # 请求本身照常处理（200），但浏览器会因为缺少 ACAO 而拒绝把响应交给页面。
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_multiple_allowed_origins_are_supported():
    with _client(_app(origins=(ALLOWED, ALLOWED_ALT))) as client:
        first = client.get("/api/probe/ok", headers={"Origin": ALLOWED})
        second = client.get("/api/probe/ok", headers={"Origin": ALLOWED_ALT})
    assert first.headers["access-control-allow-origin"] == ALLOWED
    assert second.headers["access-control-allow-origin"] == ALLOWED_ALT


# ---------------------------------------------------------------- 预检
def test_preflight_from_allowed_origin_succeeds_without_authentication():
    with _client(_app()) as client:
        response = client.options("/api/probe/guarded",
                                  headers={"Origin": ALLOWED, **PREFLIGHT_HEADERS})
    # 预检在路由与鉴权之前完成：不能是 401。
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "authorization" in response.headers["access-control-allow-headers"].lower()
    assert response.headers["access-control-max-age"] == "600"


def test_preflight_from_disallowed_origin_is_rejected():
    with _client(_app()) as client:
        response = client.options("/api/probe/guarded",
                                  headers={"Origin": OTHER, **PREFLIGHT_HEADERS})
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_preflight_with_disallowed_method_is_rejected():
    with _client(_app()) as client:
        response = client.options("/api/probe/guarded", headers={
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "authorization"})
    # 来源合法但方法不在白名单：Starlette 回 400。安全边界是"来源"，
    # 来源已通过，因此这里仍会带 ACAO；浏览器因 400 而拒绝。
    assert response.status_code == 400


def test_preflight_with_disallowed_header_is_rejected():
    with _client(_app()) as client:
        response = client.options("/api/probe/guarded", headers={
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-custom-header"})
    assert response.status_code == 400


# ---------------------------------------------------------------- Bearer 交互
def test_bearer_request_works_from_allowed_origin():
    with _client(_app()) as client:
        response = client.get("/api/probe/guarded",
                              headers={"Origin": ALLOWED, "Authorization": "Bearer good-token"})
    assert response.status_code == 200
    assert response.json()["data"]["user_id"] == 7
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_bearer_request_from_disallowed_origin_is_still_authenticated_but_not_shared():
    with _client(_app()) as client:
        response = client.get("/api/probe/guarded",
                              headers={"Origin": OTHER, "Authorization": "Bearer good-token"})
    # 服务端照常鉴权与返回；跨源可见性由浏览器依据缺失的 ACAO 决定。
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_credentials_mode_is_not_advertised():
    # 用 Authorization 头而非 Cookie，因此不应出现 allow-credentials。
    with _client(_app()) as client:
        response = client.get("/api/probe/ok", headers={"Origin": ALLOWED})
    assert "access-control-allow-credentials" not in response.headers


def test_request_id_is_exposed_to_allowed_origin():
    with _client(_app()) as client:
        response = client.get("/api/probe/ok", headers={"Origin": ALLOWED})
    assert "x-request-id" in response.headers["access-control-expose-headers"].lower()


# ---------------------------------------------------------------- 配置生效
def test_custom_methods_and_headers_are_respected():
    with _client(_app(methods=("GET",), headers=("Authorization",))) as client:
        ok = client.options("/api/probe/guarded", headers={
            "Origin": ALLOWED, "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization"})
        bad_method = client.options("/api/probe/guarded", headers={
            "Origin": ALLOWED, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization"})
        # 注意：content-type 属 CORS 安全列表头，无论 allow_headers 是否列出都会放行，
        # 因此这里用非安全列表头来验证白名单确实生效。
        bad_header = client.options("/api/probe/guarded", headers={
            "Origin": ALLOWED, "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-custom-header"})
    assert ok.status_code == 200
    assert bad_method.status_code == 400
    assert bad_header.status_code == 400


# ---------------------------------------------------------------- 配置层拒绝通配
@pytest.mark.parametrize("kwargs", [
    {"cors_origins": ("*",)},
    {"cors_allow_methods": ("*",)},
    {"cors_allow_headers": ("*",)},
    {"cors_allow_methods": ("TRACE",)},
    {"cors_allow_headers": ("X Custom",)},
])
def test_wildcard_and_unknown_values_are_rejected_by_config(kwargs):
    with pytest.raises(ValidationError):
        Settings(**kwargs)


def test_cors_settings_are_read_from_environment(monkeypatch):
    monkeypatch.setenv("ELDERCARE_CORS_ORIGINS", ALLOWED)
    monkeypatch.setenv("ELDERCARE_CORS_ALLOW_METHODS", "GET,POST,OPTIONS")
    monkeypatch.setenv("ELDERCARE_CORS_ALLOW_HEADERS", "Authorization,Content-Type")
    settings = Settings.from_env()
    assert settings.cors_origins == (ALLOWED,)
    assert settings.cors_allow_methods == ("GET", "POST", "OPTIONS")
    assert settings.cors_allow_headers == ("Authorization", "Content-Type")


def test_patch_preflight():
    with _client(_app()) as client:
        response = client.options("/api/probe/guarded", headers={
            "Origin": ALLOWED, "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "authorization,content-type"})
    assert response.status_code == 200
    assert "PATCH" in response.headers["access-control-allow-methods"]
