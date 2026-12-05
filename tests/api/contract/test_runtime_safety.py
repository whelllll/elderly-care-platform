"""安全回归：真实 URL 解析/真实 Uvicorn 进程；资源失败路径使用替身，绝不连接数据库。"""
import os
from pathlib import Path
import subprocess
import sys
import traceback
from unittest.mock import Mock

import pytest

from backend import runtime_factory as rf
from backend.app import create_app
from backend.config import Settings
from backend.runtime import Runtime, RuntimeConfigurationError
from backend.server import ensure_single_worker, main
from fastapi.testclient import TestClient


SECRET = "SYNTHETIC_PASSWORD_DO_NOT_LOG"
BAD_URL = f"mssql+pyodbc://user:prefix@segment:{SECRET}@localhost/BusinessDb"
ROOT = Path(__file__).resolve().parents[3]


def _child(*args, extra_env=None):
    # 不让宿主的真实连接串/档位/模块/会话设置进入子进程。
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("ELDERCARE_") and key != "WEB_CONCURRENCY"}
    env.update(ELDERCARE_API_PROFILE="server", PYTHONDONTWRITEBYTECODE="1",
               PYTHONIOENCODING="utf-8")
    env.update(extra_env or {})
    return subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=20)


def _assert_redacted(exc):
    rendered = "".join(traceback.format_exception(exc))
    assert SECRET not in rendered
    assert exc.__cause__ is None
    assert exc.__suppress_context__ is True


def test_real_database_url_parser_failure_is_redacted(monkeypatch):
    # 不替换 Database/make_url；错误发生在 create_engine 之前，受 forbid_database 保护。
    monkeypatch.setenv(rf.DATABASE_URL_ENV, BAD_URL)
    with pytest.raises(RuntimeConfigurationError, match="资源装配失败") as caught:
        rf.build_runtime(Settings(profile="server"))
    # 确认触发的是真实解析缺陷，而不是连接禁止夹具的 AssertionError 被边界捕获。
    assert isinstance(caught.value.__context__, ValueError)
    assert SECRET in str(caught.value.__context__)
    _assert_redacted(caught.value)


@pytest.mark.parametrize("stage", ["Database", "LoginService", "SessionStore"])
@pytest.mark.parametrize("close_fails", [False, True])
def test_factory_failure_closes_created_database_and_redacts(monkeypatch, stage, close_fails):
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "mssql+pyodbc://synthetic/BusinessDb")
    database = Mock()
    if close_fails:
        database.close.side_effect = RuntimeError(SECRET)
    monkeypatch.setattr(rf, "Database", Mock(return_value=database))
    monkeypatch.setattr(rf, "LoginService", Mock(return_value=object()))
    monkeypatch.setattr(rf, "SessionStore", Mock(return_value=object()))
    getattr(rf, stage).side_effect = RuntimeError(SECRET)
    with pytest.raises(RuntimeConfigurationError) as caught:
        rf.build_runtime(Settings(profile="server"))
    _assert_redacted(caught.value)
    assert database.close.call_count == (0 if stage == "Database" else 1)


def test_invalid_organization_file_precedes_database_construction(monkeypatch):
    monkeypatch.setenv(rf.DATABASE_URL_ENV, "mssql+pyodbc://synthetic/BusinessDb")
    database = Mock()
    monkeypatch.setattr(rf, "Database", database)
    monkeypatch.setattr(Path, "read_text", Mock(side_effect=OSError(SECRET)))
    with pytest.raises(RuntimeConfigurationError) as caught:
        rf.build_runtime(Settings(profile="server", organization_names_file=SECRET))
    database.assert_not_called()
    _assert_redacted(caught.value)


@pytest.mark.parametrize("stage", ["initialize", "close"])
def test_lifespan_errors_are_redacted_and_runtime_cleared(monkeypatch, stage):
    database = Mock()
    getattr(database, stage).side_effect = RuntimeError(SECRET)
    runtime = Runtime(database, object(), initializer=database.initialize)
    monkeypatch.setattr(rf, "build_runtime", lambda settings: runtime)
    app = create_app(Settings(profile="server"))
    with pytest.raises(RuntimeConfigurationError) as caught:
        with TestClient(app):
            pass
    _assert_redacted(caught.value)
    database.close.assert_called_once()
    assert app.state.runtime is None
    assert runtime.closed


@pytest.mark.parametrize("entry", ["uvicorn", "backend.server"])
def test_real_process_url_failure_exits_without_credentials_in_stderr(entry):
    args = ["-m", entry]
    if entry == "uvicorn":
        args += ["backend.app:create_app", "--factory", "--no-access-log"]
    result = _child(*args, "--port", "0", "--workers", "1",
                    extra_env={rf.DATABASE_URL_ENV: BAD_URL})
    assert result.returncode == 3
    assert "Application startup failed. Exiting." in result.stderr
    assert "RuntimeConfigurationError" in result.stderr
    assert SECRET not in result.stdout + result.stderr
    assert "invalid literal" not in result.stderr


@pytest.mark.parametrize("stage", ["initialize", "close"])
def test_real_uvicorn_stderr_redacts_resource_errors(stage):
    # 真实 Uvicorn，替身 Database；初始化失败时同时让清理失败，覆盖异常覆盖分支。
    script = f'''
from unittest.mock import Mock
import uvicorn
import backend.runtime_factory as rf
from backend.runtime import Runtime
database = Mock()
database.initialize.side_effect = RuntimeError({SECRET!r})
if {stage!r} == "close":
    database.close.side_effect = RuntimeError({SECRET!r})
rf.build_runtime = lambda settings: Runtime(database, object(), initializer=database.initialize)
uvicorn.run("backend.app:create_app", factory=True, port=0, workers=1, access_log=False)
'''
    result = _child("-c", script)
    assert result.returncode == 3
    assert "Application startup failed. Exiting." in result.stderr
    assert SECRET not in result.stdout + result.stderr


def test_launcher_rejects_multiple_workers_before_uvicorn_import():
    result = _child("-m", "backend.server", "--workers", "2")
    assert result.returncode == 2
    assert "invalid choice" in result.stderr
    assert "Started server process" not in result.stderr


def test_launcher_rejects_web_concurrency():
    result = _child("-m", "backend.server", extra_env={"WEB_CONCURRENCY": "2"})
    assert result.returncode == 2
    assert "WEB_CONCURRENCY=1" in result.stderr
    assert "Started server process" not in result.stderr


def test_actual_spawned_worker_is_rejected_before_database_access():
    # 与 Uvicorn 相同的 spawn 路径；目标函数遇护栏即退出，不读取 URL/不建引擎。
    script = '''
import multiprocessing
from backend.runtime_factory import build_runtime
from backend.config import Settings
if __name__ == "__main__":
    child = multiprocessing.get_context("spawn").Process(
        target=build_runtime, args=(Settings(profile="server"),))
    child.start()
    child.join(10)
    if child.is_alive():
        child.terminate()
        child.join()
        raise SystemExit(99)
    raise SystemExit(child.exitcode)
'''
    result = _child("-c", script)
    assert result.returncode == 1
    assert "单 Worker 主进程" in result.stderr
    assert "ELDERCARE_DATABASE_URL" not in result.stderr


def test_launcher_pins_single_worker_and_lifespan(monkeypatch):
    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    run = Mock()
    monkeypatch.setattr("uvicorn.run", run)
    main(["--port", "8000"])
    run.assert_called_once_with("backend.app:create_app", factory=True, host="127.0.0.1",
                                port=8000, workers=1, reload=False, lifespan="on", access_log=False)


def test_worker_guard_accepts_main_process(monkeypatch):
    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    ensure_single_worker()
