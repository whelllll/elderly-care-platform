"""P0.5b 修复的质量回归：**可操作错误不得被泛化，未知错误必须脱敏**。

背景：`app.py` 与 `runtime_factory.build_runtime` 都用 `except Exception` 兜底生成
固定脱敏文案。如果这个兜底连"装配层已经产出的脱敏错误"一起吃掉，就会出现：

* `uvicorn --workers 4` → 提示"请检查数据库"（真正原因是 worker 数）；
* 缺 `ELDERCARE_DATABASE_URL` → 提示"请检查服务端配置"（真正原因是没配环境变量）。

本文件固定住"保留具体 / 泛化未知"这条边界。
"""
import os
from pathlib import Path
import subprocess
import sys
import traceback

import pytest
from fastapi.testclient import TestClient

from backend import runtime_factory as rf
from backend.app import create_app
from backend.config import Settings
from backend.runtime import Runtime, RuntimeConfigurationError

SECRET = "SYNTHETIC_PASSWORD_DO_NOT_LOG"
ROOT = Path(__file__).resolve().parents[3]


class StubDatabase:
    def __init__(self, *, fail_initialize=False):
        self.fail_initialize = fail_initialize
        self.close_calls = 0

    def initialize(self, **kwargs):
        if self.fail_initialize:
            raise RuntimeError(SECRET)

    def session(self):
        raise AssertionError("startup 阶段不应开会话")

    def close(self):
        self.close_calls += 1


def _redacted(exc) -> bool:
    rendered = "".join(traceback.format_exception(exc))
    return (SECRET not in rendered and exc.__cause__ is None
            and exc.__suppress_context__ is True)


def _child(*args, extra_env=None):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("ELDERCARE_") and key != "WEB_CONCURRENCY"}
    env.update(ELDERCARE_API_PROFILE="server", PYTHONDONTWRITEBYTECODE="1",
               PYTHONIOENCODING="utf-8")
    env.update(extra_env or {})
    return subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=20)


# ---------------------------------------------------------------- 保留具体错误
def test_single_worker_rejection_survives_the_lifespan_boundary(monkeypatch):
    # 走真实 build_runtime：WEB_CONCURRENCY=2 在读取 URL 之前就被拒。
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    monkeypatch.delenv(rf.DATABASE_URL_ENV, raising=False)
    app = create_app(Settings(profile="server"))
    with pytest.raises(RuntimeConfigurationError) as caught:
        with TestClient(app):
            pass
    message = str(caught.value)
    assert "WEB_CONCURRENCY=1" in message
    # 不能被泛化成"请检查服务端配置",否则真正原因（并发数）就丢了。
    assert "请检查服务端配置" not in message
    assert rf.DATABASE_URL_ENV not in message


def test_missing_database_url_message_names_the_variable(monkeypatch):
    # 缺配置时说清缺哪个变量，比"请检查服务端配置"有用得多。
    monkeypatch.delenv(rf.DATABASE_URL_ENV, raising=False)
    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    app = create_app(Settings(profile="server"))
    with pytest.raises(RuntimeConfigurationError) as caught:
        with TestClient(app):
            pass
    assert rf.DATABASE_URL_ENV in str(caught.value)
    # 该错误在无活动异常上下文时抛出：__context__ 为空即无可泄露的链条。
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_unimplemented_module_error_is_not_flattened(monkeypatch):
    monkeypatch.setattr("backend.module_index.available_providers", lambda: {})
    with pytest.raises(RuntimeConfigurationError, match="尚无路由实现"):
        create_app(Settings(profile="server", enabled_modules=("m4",)))


# ---------------------------------------------------------------- 泛化未知错误
def test_unknown_initializer_error_is_still_redacted(monkeypatch):
    database = StubDatabase(fail_initialize=True)
    runtime = Runtime(database, object(), initializer=database.initialize)
    monkeypatch.setattr(rf, "build_runtime", lambda settings: runtime)
    app = create_app(Settings(profile="server"))
    with pytest.raises(RuntimeConfigurationError) as caught:
        with TestClient(app):
            pass
    assert "server Runtime 启动失败" in str(caught.value)
    assert _redacted(caught.value)
    assert database.close_calls == 1


def test_unknown_factory_error_is_redacted(monkeypatch):
    def boom(settings):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(rf, "build_runtime", boom)
    app = create_app(Settings(profile="server"))
    with pytest.raises(RuntimeConfigurationError) as caught:
        with TestClient(app):
            pass
    assert _redacted(caught.value)
    assert app.state.runtime is None


# ---------------------------------------------------------------- 真实进程
def test_real_uvicorn_reports_worker_rejection_not_database_hint():
    # WEB_CONCURRENCY=2 → 装配层在读取 URL 之前拒绝；stderr 必须说明是并发问题。
    result = _child("-m", "uvicorn", "backend.app:create_app", "--factory",
                    "--no-access-log", "--port", "0", "--workers", "1",
                    extra_env={"WEB_CONCURRENCY": "2",
                               rf.DATABASE_URL_ENV: f"mssql+pyodbc://u:{SECRET}@h/BusinessDb"})
    assert result.returncode == 3
    combined = result.stdout + result.stderr
    assert "WEB_CONCURRENCY=1" in combined
    assert SECRET not in combined
    assert "invalid literal" not in combined


def test_real_uvicorn_keeps_missing_url_message(monkeypatch):
    result = _child("-m", "uvicorn", "backend.app:create_app", "--factory",
                    "--no-access-log", "--port", "0", "--workers", "1")
    assert result.returncode == 3
    combined = result.stdout + result.stderr
    assert rf.DATABASE_URL_ENV in combined
    assert "RuntimeConfigurationError" in combined
