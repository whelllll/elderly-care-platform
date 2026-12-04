"""可选的公共持久层接入示例；不会在导入或创建适配器时连接数据库。"""
from contextlib import contextmanager
from fastapi import HTTPException
from sqlalchemy import text
from persistence_python.errors import AuthenticationError
from .router import RequestContext


def make_context(database, sessions, *, expected_database, allow_write=False):
    """复用成员2的Database与SessionStore实例；不另建登录接口或凭据。"""
    if not expected_database.startswith(("M1_Integration_Test_", "Codex_Persistence_")) or "data" in expected_database.lower():
        raise ValueError("本轮适配器仅接受明确指定的独立测试库")

    @contextmanager
    def open_context(request):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise AuthenticationError("需要有效登录会话")
        if request.method not in ("GET", "HEAD", "OPTIONS") and not allow_write:
            raise HTTPException(403, detail={"code": "WRITE_DISABLED", "message": "测试库写入尚未授权", "details": None})
        with database.session() as session:
            if session.scalar(text("SELECT DB_NAME()")) != expected_database:
                raise HTTPException(503, detail={"code": "DATABASE_MISMATCH", "message": "当前数据库与指定测试库不一致", "details": None})
            actor = sessions.resolve(session, token.strip())
            yield RequestContext(session, actor)
    return open_context
