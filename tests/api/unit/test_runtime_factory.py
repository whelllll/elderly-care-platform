"""P0.5b：runtime_factory 的配置校验与装配形状。

全部为**无数据库**测试：真实 ``Database`` 只在"校验必然失败"的用例里出现
（在 ``create_engine`` 之前就抛错），装配用例一律替换为替身。
文件读取用 monkeypatch 打桩，不依赖真实临时目录。
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.config import Settings
from backend.runtime import Runtime, RuntimeConfigurationError
from backend import runtime_factory as rf

ORG_PATH = r"C:\cfg\orgs.json"


def _server(**kwargs):
    return Settings(profile="server", **kwargs)


# ---------------------------------------------------------------- 连接串校验
def test_missing_database_url_fails_before_any_engine(monkeypatch):
    monkeypatch.delenv(rf.DATABASE_URL_ENV, raising=False)
    with pytest.raises(RuntimeConfigurationError, match=rf.DATABASE_URL_ENV):
        rf.database_url()


@pytest.mark.parametrize("value", ["", "   ", "\t"])
def test_blank_database_url_is_treated_as_missing(monkeypatch, value):
    monkeypatch.setenv(rf.DATABASE_URL_ENV, value)
    with pytest.raises(RuntimeConfigurationError):
        rf.database_url()


def test_database_url_is_stripped(monkeypatch):
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "  mssql+pyodbc://u:p@h/Data  ")
    assert rf.database_url() == "mssql+pyodbc://u:p@h/Data"


def test_build_runtime_rejects_non_server_profile():
    with pytest.raises(RuntimeConfigurationError, match="server profile"):
        rf.build_runtime(Settings(profile="test"))


def test_wrong_driver_is_rejected_explicitly(monkeypatch):
    # Database 在 create_engine 之前就校验驱动，因此不会触达真实连接。
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "sqlite:///tmp/whatever.db")
    with pytest.raises(RuntimeConfigurationError, match="资源装配失败") as caught:
        rf.build_runtime(_server())
    assert isinstance(caught.value.__context__, ValueError)
    assert "mssql+pyodbc" in str(caught.value.__context__)


def test_system_database_is_rejected_explicitly(monkeypatch):
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "mssql+pyodbc://sa:pwd@localhost:1433/master")
    with pytest.raises(RuntimeConfigurationError, match="资源装配失败") as caught:
        rf.build_runtime(_server())
    assert isinstance(caught.value.__context__, ValueError)
    assert "系统数据库" in str(caught.value.__context__)


# ---------------------------------------------------------------- 组织名配置
def test_organization_names_absent_means_empty_mapping():
    assert rf.load_organization_names(_server()) == {}


def test_organization_names_missing_file_fails_at_startup(monkeypatch):
    def boom(self, encoding=None):
        raise OSError("file not found")
    monkeypatch.setattr(Path, "read_text", boom)
    with pytest.raises(RuntimeConfigurationError, match="无法读取"):
        rf.load_organization_names(_server(organization_names_file=ORG_PATH))


def test_organization_names_invalid_json_fails_at_startup(monkeypatch):
    monkeypatch.setattr(Path, "read_text", lambda self, encoding=None: "{not json")
    with pytest.raises(RuntimeConfigurationError, match="合法 JSON"):
        rf.load_organization_names(_server(organization_names_file=ORG_PATH))


@pytest.mark.parametrize("payload", ['[]', '"text"', '{"a": 1}', '{"a": null}', '{"a": "b", "c": 2}'])
def test_organization_names_wrong_shape_fails_at_startup(monkeypatch, payload):
    monkeypatch.setattr(Path, "read_text", lambda self, encoding=None: payload)
    with pytest.raises(RuntimeConfigurationError, match="字符串映射"):
        rf.load_organization_names(_server(organization_names_file=ORG_PATH))


def test_organization_names_valid_mapping(monkeypatch):
    payload = json.dumps({"comm_admin": "阳光社区"}, ensure_ascii=False)
    monkeypatch.setattr(Path, "read_text", lambda self, encoding=None: payload)
    assert rf.load_organization_names(_server(organization_names_file=ORG_PATH)) == {
        "comm_admin": "阳光社区"}


# ---------------------------------------------------------------- 装配形状
class FakeDatabase:
    def __init__(self, url):
        self.url = url
        self.closed = False
        self.sessions_opened = 0
        self.initialize_calls = 0

    def initialize(self, **kwargs):
        self.initialize_calls += 1

    def session(self):
        self.sessions_opened += 1
        raise AssertionError("装配阶段不应开会话")

    def close(self):
        self.closed = True


def test_build_runtime_wires_real_components_without_connecting(monkeypatch):
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "mssql+pyodbc://u:p@h/Data")
    created = {}

    def fake_database(url):
        created["url"] = url
        return FakeDatabase(url)

    class FakeLogin:
        def __init__(self, database, organization_names=None):
            created["login_database"] = database
            created["org_names"] = organization_names

    class FakeStore:
        def __init__(self, login_service, ttl_seconds=None, max_lifetime_seconds=None):
            created["store_login"] = login_service
            created["ttl"] = ttl_seconds
            created["max"] = max_lifetime_seconds

    monkeypatch.setattr(rf, "Database", fake_database)
    monkeypatch.setattr(rf, "LoginService", FakeLogin)
    monkeypatch.setattr(rf, "SessionStore", FakeStore)

    settings = _server(session_idle_seconds=600, session_max_seconds=3600)
    runtime = rf.build_runtime(settings)

    assert isinstance(runtime, Runtime)
    assert created["url"] == "mssql+pyodbc://u:p@h/Data"
    assert created["org_names"] == {}
    assert created["ttl"] == 600 and created["max"] == 3600
    # LoginService 必须拿到同一个 Database 实例，否则 LoginService.login 会另开库。
    assert created["login_database"] is runtime.database
    # initializer 必须是 database.initialize —— 连接与反射只发生在 Runtime.start()。
    assert runtime.initializer == runtime.database.initialize
    assert runtime.database.sessions_opened == 0
    assert runtime.database.initialize_calls == 0
    assert runtime.initialized is False


def test_build_runtime_passes_organization_names(monkeypatch):
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "mssql+pyodbc://u:p@h/Data")
    monkeypatch.setattr(Path, "read_text",
                        lambda self, encoding=None: json.dumps({"admin": "某社区"}))
    seen = {}

    class FakeLogin:
        def __init__(self, database, organization_names=None):
            seen.update(organization_names or {})

    monkeypatch.setattr(rf, "Database", lambda url: FakeDatabase(url))
    monkeypatch.setattr(rf, "LoginService", FakeLogin)
    monkeypatch.setattr(rf, "SessionStore", lambda *a, **k: SimpleNamespace())
    rf.build_runtime(_server(organization_names_file=ORG_PATH))
    assert seen == {"admin": "某社区"}


def test_initializer_failure_propagates_and_closes(monkeypatch):
    # 启动失败必须原样抛出，不得被吞掉或降级。
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "mssql+pyodbc://u:p@h/Data")
    events = []

    class DB(FakeDatabase):
        def initialize(self, **kwargs):
            events.append("initialize")
            raise RuntimeError("connection failed: host unreachable")

        def close(self):
            events.append("close")
            super().close()

    monkeypatch.setattr(rf, "Database", lambda url: DB(url))
    monkeypatch.setattr(rf, "LoginService", lambda *a, **k: object())
    monkeypatch.setattr(rf, "SessionStore", lambda *a, **k: object())

    runtime = rf.build_runtime(_server())
    with pytest.raises(RuntimeError, match="host unreachable"):
        runtime.start()
    runtime.close()
    assert events == ["initialize", "close"]
    assert runtime.closed is True
