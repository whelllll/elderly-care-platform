"""C2: RouterProvider.require_auth 的两种模式及"关掉兜底不等于放行"。"""
import logging
from contextlib import contextmanager
from dataclasses import dataclass, field

from fastapi import APIRouter, Request
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import CurrentPrincipal, get_runtime
from backend.registry import RouterProvider
from backend.responses import success
from backend.runtime import Runtime
from persistence_python.errors import AuthenticationError
from persistence_python.permissions.types import Principal

AUTH = {"Authorization": "Bearer good-token"}


@dataclass
class StubSession:
    closed: bool = False


class StubDatabase:
    def __init__(self):
        self.closed = False
        self.events: list[str] = []

    @contextmanager
    def session(self):
        session = StubSession()
        self.events.append("open")
        try:
            yield session
            self.events.append("commit")
        except Exception:
            self.events.append("rollback")
            raise
        finally:
            session.closed = True
            self.events.append("close")

    def close(self):
        self.closed = True


@dataclass
class StubSessions:
    actor: Principal = field(
        default_factory=lambda: Principal(7, "server-user", "COMMUNITY_ADMIN", org_id=21))

    def login(self, username, password):
        raise AuthenticationError("stub 不实现登录")

    def resolve(self, session, token):
        if token != "good-token":
            raise AuthenticationError("登录会话已失效。")
        return self.actor

    def logout(self, token):
        return None


def _app(*, require_auth: bool):
    runtime = Runtime(StubDatabase(), StubSessions())
    router = APIRouter()

    @router.get("/open")
    def open_route(request: Request):
        return success(request, {"ok": True})

    @router.get("/guarded")
    def guarded(request: Request, actor: CurrentPrincipal):
        return success(request, {"user_id": actor.user_id})

    app = create_app(Settings(profile="test", enabled_modules=("probe",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(RouterProvider("probe", router, "/probe", require_auth),))
    app.dependency_overrides[get_runtime] = lambda: runtime
    return app, runtime


def test_default_require_auth_protects_every_route():
    app, _ = _app(require_auth=True)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/probe/open").status_code == 401
        assert client.get("/api/probe/guarded").status_code == 401
        ok = client.get("/api/probe/open", headers=AUTH)
        assert ok.status_code == 200 and ok.json()["data"] == {"ok": True}


def test_require_auth_false_allows_anonymous_route():
    app, _ = _app(require_auth=False)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/probe/open").status_code == 200


def test_require_auth_false_does_not_bypass_per_route_protection():
    # 关掉注册层兜底只意味着"这条路由自己决定",不意味着"任何人都能过"。
    app, _ = _app(require_auth=False)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/probe/guarded").status_code == 401
        ok = client.get("/api/probe/guarded", headers=AUTH)
        assert ok.status_code == 200 and ok.json()["data"]["user_id"] == 7


def test_require_auth_false_still_rejects_bad_token():
    app, _ = _app(require_auth=False)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/probe/guarded", headers={"Authorization": "Bearer wrong"})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_session_still_opens_and_closes_with_relaxed_auth():
    app, runtime = _app(require_auth=False)
    with TestClient(app, raise_server_exceptions=False) as client:
        client.get("/api/probe/guarded", headers=AUTH)
    assert runtime.database.events == ["open", "commit", "close"]


def test_route_template_marker_applies_in_both_modes(caplog):
    # 日志脱敏依赖该标记，两种模式都必须写入可信路由模板而不是原始 URL。
    for require_auth in (True, False):
        app, _ = _app(require_auth=require_auth)
        with caplog.at_level(logging.INFO, logger="eldercare.api.access"):
            with TestClient(app, raise_server_exceptions=False) as client:
                client.get("/api/probe/guarded?secret=leaked", headers=AUTH)
        assert "route=/api/probe/guarded" in caplog.text
        assert "secret=leaked" not in caplog.text
