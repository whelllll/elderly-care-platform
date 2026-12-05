"""P0.5b：server profile 的启动、失败与模块启用语义。

真实 ``build_runtime`` 会建 engine，因此这里的装配用例一律替换为替身；
"缺 URL / 未知模块" 这类**必须失败**的用例走真实路径（它们在建 engine 之前就抛错）。
"""
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

import backend.runtime_factory as rf
from backend.app import create_app
from backend.config import Settings
from backend.module_index import available_providers
from backend.runtime import Runtime, RuntimeConfigurationError


class StubSession:
    closed = False


class StubDatabase:
    def __init__(self, *, fail_initialize=False):
        self.fail_initialize = fail_initialize
        self.events = []
        self.closed = False

    def initialize(self, **kwargs):
        self.events.append("initialize")
        if self.fail_initialize:
            raise RuntimeError("database unreachable")

    @contextmanager
    def session(self):
        self.events.append("open")
        try:
            yield StubSession()
            self.events.append("commit")
        except Exception:
            self.events.append("rollback")
            raise
        finally:
            self.events.append("close")

    def close(self):
        self.events.append("close_resource")
        self.closed = True


def _runtime(*, fail_initialize=False):
    database = StubDatabase(fail_initialize=fail_initialize)
    # 与真实 build_runtime 一致：连接/反射发生在 Runtime.start() -> initializer。
    return Runtime(database, sessions=object(), initializer=database.initialize)


def test_server_profile_rejects_injected_runtime():
    # 与 test 档位对称：真实档位不允许注入，避免生产环境出现认证旁路。
    with pytest.raises(ValueError, match="test profile"):
        create_app(Settings(profile="server"), runtime_factory=lambda: _runtime())


def test_server_profile_assembles_runtime_and_reports_ready(monkeypatch):
    runtime = _runtime()
    monkeypatch.setattr(rf, "build_runtime", lambda settings: runtime)

    app = create_app(Settings(profile="server"))
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["data"]["ready"] is True
        assert ready.json()["data"]["profile"] == "server"
        assert runtime.initialized is True

    assert runtime.closed is True
    assert runtime.database.events == ["initialize", "close_resource"]


def test_server_startup_failure_is_not_swallowed(monkeypatch):
    runtime = _runtime(fail_initialize=True)
    monkeypatch.setattr(rf, "build_runtime", lambda settings: runtime)

    app = create_app(Settings(profile="server"))
    with pytest.raises(RuntimeConfigurationError, match="server Runtime 启动失败"):
        with TestClient(app):
            pass
    # 启动失败后 app 不得残留"半初始化"的 runtime。
    assert app.state.runtime is None
    assert runtime.database.closed is True


def test_server_profile_without_database_url_fails_at_startup(monkeypatch):
    # 走真实 build_runtime：缺 URL 必须让进程起不来，绝不降级为 bootstrap。
    monkeypatch.delenv(rf.DATABASE_URL_ENV, raising=False)
    app = create_app(Settings(profile="server"))
    with pytest.raises(RuntimeConfigurationError, match=rf.DATABASE_URL_ENV):
        with TestClient(app):
            pass


def test_server_profile_rejects_unimplemented_module_before_start():
    # 配置里启用 m3（成员3 的模块，本仓库未实现）：必须在 create_app 阶段报错，不能静默 404。
    with pytest.raises(RuntimeConfigurationError, match="尚无路由实现"):
        create_app(Settings(profile="server", enabled_modules=("m3",)))


def test_module_index_registers_only_implemented_modules():
    # 诚实性守卫：只有已实现且有测试覆盖的模块才能登记。
    index = available_providers()
    assert "common" in index and "m2" in index
    # m1 / m3 / m4 / m5 属其他成员，本仓库未实现，不得登记。
    for absent in ("m1", "m3", "m4", "m5"):
        assert absent not in index
    # common 含匿名端点（login），因此不得给它加注册层兜底认证；
    # m2 全部需要认证，必须保留兜底（默认 True）。
    assert index["common"].require_auth is False
    assert index["m2"].require_auth is True


def test_bootstrap_profile_is_unchanged():
    with TestClient(create_app()) as client:
        assert client.get("/health/live").status_code == 200
        ready = client.get("/health/ready")
        assert ready.status_code == 503
        assert ready.json()["details"] == {
            "ready": False, "profile": "bootstrap", "injected_resources_initialized": False}
        assert client.get("/api/m2/orders").status_code == 404


def test_test_profile_still_never_claims_real_readiness(monkeypatch):
    runtime = _runtime()
    app = create_app(Settings(profile="test"), runtime_factory=lambda: runtime)
    with TestClient(app) as client:
        ready = client.get("/health/ready")
        assert ready.status_code == 503
        # 替身初始化成功也不能伪装成真实就绪。
        assert ready.json()["details"]["injected_resources_initialized"] is True
        assert ready.json()["details"]["ready"] is False


def test_server_enabled_module_with_declared_provider_is_mounted(monkeypatch):
    # 用替身 build_runtime + 显式 provider 证明"模块启用"这条通路是通的。
    from fastapi import APIRouter
    from backend.registry import RouterProvider
    from backend.responses import success

    runtime = _runtime()
    monkeypatch.setattr(rf, "build_runtime", lambda settings: runtime)
    router = APIRouter()

    @router.get("/ping")
    def ping():
        return {"pong": True}

    app = create_app(Settings(profile="server", enabled_modules=("probe",)),
                     router_providers=(RouterProvider("probe", router, "/probe", require_auth=False),))
    with TestClient(app) as client:
        assert client.get("/api/probe/ping").json() == {"pong": True}
