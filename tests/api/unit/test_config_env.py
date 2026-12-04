"""C1: 配置字段与环境变量解析。默认值必须保证既有行为零变化。"""
import pytest
from pydantic import ValidationError

from backend.config import MODULE_NAMES, Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("ELDERCARE_API_PROFILE", "ELDERCARE_API_PREFIX", "ELDERCARE_ENABLED_MODULES",
                 "ELDERCARE_CORS_ORIGINS", "ELDERCARE_SESSION_IDLE_SECONDS",
                 "ELDERCARE_SESSION_MAX_SECONDS"):
        monkeypatch.delenv(name, raising=False)


def test_defaults_match_a1_behaviour():
    settings = Settings.from_env()
    assert settings.profile == "bootstrap"
    assert settings.api_prefix == "/api"
    assert settings.enabled_modules == ()
    assert settings.cors_origins == ()
    assert settings.session_idle_seconds == 1800
    assert settings.session_max_seconds == 28800


def test_no_database_url_or_b3_profile_is_read(monkeypatch):
    monkeypatch.setenv("ELDERCARE_DATABASE_URL", "mssql+pyodbc://SECRET/Data")
    monkeypatch.setenv("ELDERCARE_PROFILE", "B3")
    settings = Settings.from_env()
    dumped = settings.model_dump()
    # 两个变量都不得进入配置对象：前者是凭据，后者是 B3 审计开关，均与 HTTP 档位无关。
    assert not any("database" in key or "B3" in key.upper() for key in dumped)
    assert "mssql" not in repr(dumped)


def test_enabled_modules_parsing_strips_and_drops_empty_segments(monkeypatch):
    monkeypatch.setenv("ELDERCARE_ENABLED_MODULES", " m1, m2 ,,m3, ")
    assert Settings.from_env().enabled_modules == ("m1", "m2", "m3")


def test_empty_module_list_means_no_modules(monkeypatch):
    monkeypatch.setenv("ELDERCARE_ENABLED_MODULES", "   ,  ,")
    assert Settings.from_env().enabled_modules == ()


def test_unknown_module_name_is_rejected_at_env_boundary(monkeypatch):
    monkeypatch.setenv("ELDERCARE_ENABLED_MODULES", "m1,m9")
    with pytest.raises(ValueError, match="未知模块名"):
        Settings.from_env()


def test_module_whitelist_does_not_apply_to_explicit_construction():
    # 测试替身（"probe"）必须仍可显式构造，否则既有 harness 会失效。
    assert "probe" not in MODULE_NAMES
    assert Settings(enabled_modules=("probe",)).enabled_modules == ("probe",)


def test_duplicate_module_is_rejected():
    with pytest.raises(ValidationError, match="Duplicate module"):
        Settings(enabled_modules=("m1", "m1"))


@pytest.mark.parametrize("origin", ["http://localhost:8090", "http://127.0.0.1:8090",
                                    "https://elder.example.com", "http://localhost:8090/"])
def test_valid_cors_origins(origin):
    assert Settings(cors_origins=(origin,)).cors_origins == (origin,)


@pytest.mark.parametrize("origin", ["*", "http://*", "localhost:8090", "http://localhost:8090/app",
                                    "http://localhost:8090?x=1", "ftp://localhost:8090",
                                    "http://user:pass@localhost:8090"])
def test_invalid_cors_origins(origin):
    with pytest.raises(ValidationError):
        Settings(cors_origins=(origin,))


def test_duplicate_cors_origin_is_rejected():
    with pytest.raises(ValidationError, match="Duplicate CORS origin"):
        Settings(cors_origins=("http://localhost:8090", "http://localhost:8090"))


def test_cors_origins_parsed_from_env(monkeypatch):
    monkeypatch.setenv("ELDERCARE_CORS_ORIGINS", "http://localhost:8090, http://127.0.0.1:8090")
    assert Settings.from_env().cors_origins == ("http://localhost:8090", "http://127.0.0.1:8090")


@pytest.mark.parametrize("value", [0, -1, 1801, "1800"])
def test_idle_seconds_bounds(value):
    with pytest.raises(ValidationError):
        Settings(session_idle_seconds=value)


@pytest.mark.parametrize("value", [0, -1, 28801, "28800"])
def test_max_seconds_bounds(value):
    with pytest.raises(ValidationError):
        Settings(session_max_seconds=value)


def test_absolute_lifetime_must_not_be_shorter_than_idle():
    with pytest.raises(ValidationError, match="不得短于空闲期限"):
        Settings(session_idle_seconds=1800, session_max_seconds=600)


def test_session_values_parsed_from_env(monkeypatch):
    monkeypatch.setenv("ELDERCARE_SESSION_IDLE_SECONDS", "600")
    monkeypatch.setenv("ELDERCARE_SESSION_MAX_SECONDS", "3600")
    settings = Settings.from_env()
    assert (settings.session_idle_seconds, settings.session_max_seconds) == (600, 3600)


@pytest.mark.parametrize("name", ["ELDERCARE_SESSION_IDLE_SECONDS", "ELDERCARE_SESSION_MAX_SECONDS"])
def test_non_numeric_session_env_is_rejected(monkeypatch, name):
    monkeypatch.setenv(name, "abc")
    with pytest.raises(ValueError, match="必须是非负整数"):
        Settings.from_env()


def test_server_profile_is_accepted_but_still_needs_explicit_env(monkeypatch):
    # P0.5b：server 档位已引入；缺 ELDERCARE_DATABASE_URL 时的失败由 runtime_factory
    # 在启动期以 RuntimeConfigurationError 抛出，不在配置解析阶段静默兜底。
    monkeypatch.setenv("ELDERCARE_API_PROFILE", "server")
    assert Settings.from_env().profile == "server"


def test_unknown_profile_is_still_rejected(monkeypatch):
    monkeypatch.setenv("ELDERCARE_API_PROFILE", "production")
    with pytest.raises(ValidationError):
        Settings.from_env()


def test_organization_names_file_from_env(monkeypatch):
    monkeypatch.setenv("ELDERCARE_ORGANIZATION_NAMES_FILE", r"C:\cfg\orgs.json")
    assert Settings.from_env().organization_names_file == r"C:\cfg\orgs.json"


def test_blank_organization_names_file_becomes_none(monkeypatch):
    monkeypatch.setenv("ELDERCARE_ORGANIZATION_NAMES_FILE", "   ")
    assert Settings.from_env().organization_names_file is None
