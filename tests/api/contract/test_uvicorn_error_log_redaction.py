"""真实 Uvicorn：未处理异常必须返回脱敏 500，且 stderr 不记录原始异常/SQL/参数。

TestClient 的 ``raise_server_exceptions=False`` 会隐藏 Starlette
``ServerErrorMiddleware`` 在响应后 re-raise 的行为，因此本文件使用真实子进程，
覆盖普通异常、SQLAlchemy 包装异常、pyodbc 驱动异常三类。
"""
import http.client
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
SECRETS = ("SECRET_PLAIN", "SECRET_SQL", "SECRET_PASSWORD", "SECRET_DRIVER",
           "SECRET_QUERY", "SECRET_CONNECTION", "SECRET_BACKGROUND", "SECRET_STREAM")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_ready(port: int, process: subprocess.Popen, timeout: float = 20.0):
    deadline = time.monotonic() + timeout
    url = f"http://127.0.0.1:{port}/health/live"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        try:
            with urllib.request.urlopen(url, timeout=0.5) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.1)
    stdout, stderr = process.communicate(timeout=5)
    raise AssertionError(f"uvicorn did not start\nstdout={stdout}\nstderr={stderr}")


def _get(port: int, path: str):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
            return response.status, dict(response.headers), response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode("utf-8")


def _stream_request(port: int, path: str):
    """返回 (status, headers, read_error, body)；允许流式中断。"""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        status, headers = response.status, dict(response.getheaders())
        try:
            body = response.read().decode("utf-8")
            return status, headers, None, body
        except Exception as exc:  # 传输被截断是预期失败，不是测试失败
            return status, headers, exc, ""
    finally:
        conn.close()


def test_real_uvicorn_does_not_log_original_unhandled_exception(tmp_path):
    port = _free_port()
    script = tmp_path / "uvicorn_probe.py"
    script.write_text(
        """
import sys
from contextlib import contextmanager

import pyodbc
import uvicorn
from fastapi import APIRouter, Response
from sqlalchemy.exc import StatementError
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

from backend.app import create_app
from backend.config import Settings
from backend.registry import RouterProvider
from backend.runtime import Runtime


class StubDatabase:
    @contextmanager
    def session(self):
        yield object()

    def close(self):
        pass


class StubSessions:
    def resolve(self, session, token):
        raise AssertionError("probe routes do not authenticate")

    def login(self, username, password):
        raise AssertionError("not used")

    def logout(self, token):
        raise AssertionError("not used")


router = APIRouter()


@router.get("/plain")
def plain():
    raise RuntimeError("SECRET_PLAIN /srv/private/path SELECT * FROM users")


@router.get("/sqlalchemy")
def sqlalchemy_error():
    raise StatementError(
        "SECRET_DRIVER",
        "INSERT INTO users (password) VALUES ('SECRET_PASSWORD')",
        {"password": "SECRET_PASSWORD"},
        RuntimeError("SECRET_CONNECTION"),
    )


@router.get("/driver")
def driver_error():
    raise pyodbc.Error("HY000", "SECRET_DRIVER SECRET_SQL SECRET_CONNECTION")


@router.get("/background")
def background_error():
    def fail():
        raise RuntimeError("SECRET_BACKGROUND /srv/private SELECT * FROM users")

    return Response("ok", background=BackgroundTask(fail))


async def broken_stream():
    yield b"first"
    raise RuntimeError("SECRET_STREAM /srv/private SELECT * FROM users")


@router.get("/stream")
def stream_error():
    return StreamingResponse(broken_stream(), media_type="text/plain")


app = create_app(
    Settings(profile="test", enabled_modules=("probe",)),
    runtime_factory=lambda: Runtime(StubDatabase(), StubSessions()),
    router_providers=(RouterProvider("probe", router, "/probe", require_auth=False),),
)
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="info",
            access_log=False)
""",
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    process = subprocess.Popen(
        [sys.executable, "-B", str(script), str(port)],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        _wait_ready(port, process)
        results = []
        for path in ("/api/probe/plain?token=SECRET_QUERY",
                     "/api/probe/sqlalchemy",
                     "/api/probe/driver"):
            status, headers, body = _get(port, path)
            results.append((status, headers, body))
        bg_status, bg_headers, bg_body = _get(port, "/api/probe/background")
        stream_status, stream_headers, stream_error, stream_body = _stream_request(
            port, "/api/probe/stream")
    finally:
        process.terminate()
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate(timeout=5)

    def _rid(headers):
        return next((value for name, value in headers.items()
                     if name.lower() == "x-request-id"), None)

    request_ids = []
    for status, headers, body in results:
        assert status == 500
        assert '"code":"INTERNAL_ERROR"' in body.replace(" ", "")
        rid = _rid(headers)
        assert rid
        request_ids.append(rid)
        assert "SECRET" not in body

    # 响应完整发送后的 BackgroundTask 异常：不能再发 500，只留固定分类日志。
    assert bg_status == 200 and bg_body == "ok"
    bg_rid = _rid(bg_headers)
    assert bg_rid
    assert re.search(rf"request_id={re.escape(bg_rid)} category=internal", stderr)

    # 流式响应首段之后异常：客户端看到截断/传输失败，服务端只留固定分类日志。
    assert stream_status == 200
    stream_rid = _rid(stream_headers)
    assert stream_rid
    assert stream_error is not None or stream_body == "first"
    assert re.search(rf"request_id={re.escape(stream_rid)} category=internal", stderr)
    assert "response stream failed" in stderr

    for rid, category in zip(request_ids, ("internal", "database_error", "database_driver")):
        assert re.search(rf"request_id={re.escape(rid)} category={category}", stderr), category
    for secret in SECRETS:
        assert secret not in stdout + stderr
