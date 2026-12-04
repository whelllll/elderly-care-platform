"""A1 test doubles only. Every real SQL Server connection path is forbidden."""
from contextlib import contextmanager
from dataclasses import dataclass

import pyodbc
import pytest
import sqlalchemy
from sqlalchemy.engine import Engine
from fastapi import APIRouter, Depends, Query, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel
from typing import Annotated

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import RequestSession, CurrentPrincipal, get_runtime, require_action
from backend.pagination import PageParams, PageResult
from backend.registry import RouterProvider
from backend.responses import success
from backend.runtime import Runtime
from persistence_python.db import Database
from persistence_python.errors import AuthenticationError
from persistence_python.permissions.types import Principal


@pytest.fixture(autouse=True)
def forbid_database(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("A1 tests forbid all real database initialization/connections")
    monkeypatch.setattr(sqlalchemy, "create_engine", forbidden)
    monkeypatch.setattr(pyodbc, "connect", forbidden)
    monkeypatch.setattr(Engine, "connect", forbidden)
    monkeypatch.setattr(Engine, "raw_connection", forbidden)
    monkeypatch.setattr(Database, "initialize", forbidden)


@dataclass
class FakeSession:
    closed: bool = False


class FakeDatabase:
    def __init__(self):
        self.events = []
        self.session_objects = []
        self.commit_fails = False
        self.closed = False

    @contextmanager
    def session(self):
        session = FakeSession()
        self.session_objects.append(session)
        self.events.append("open")
        try:
            yield session
            self.events.append("commit")
            if self.commit_fails:
                raise RuntimeError("SECRET_COMMIT_DATABASE_URL")
        except Exception:
            self.events.append("rollback")
            raise
        finally:
            session.closed = True
            self.events.append("close")

    def close(self):
        self.closed = True
        self.events.append("resource_close")


class FakeSessions:
    def __init__(self, database):
        self.database = database
        self.actor = Principal(7, "server-user", "COMMUNITY_ADMIN", org_id=21)
        self.resolved = []

    def resolve(self, session, token):
        self.resolved.append((session, token))
        self.database.events.append("resolve")
        if token != "opaque-test-token":
            raise AuthenticationError("SECRET_TOKEN")
        return self.actor


class Item(BaseModel):
    value: int


class Envelope(BaseModel):
    code: str
    message: str
    data: Item


@pytest.fixture
def harness():
    database = FakeDatabase()
    sessions = FakeSessions(database)
    runtime = Runtime(database, sessions)
    router = APIRouter()

    @router.get("/ok")
    def ok(request: Request, session: RequestSession, actor: CurrentPrincipal):
        assert sessions.resolved[-1][0] is session
        assert not session.closed
        database.events.append("route")
        return success(request, {"user_id": actor.user_id, "role_code": actor.role_code})

    @router.get("/denied")
    def denied(request: Request, actor=Depends(require_action("account:manage"))):
        database.events.append("denied_route_should_not_run")
        return success(request, {})

    @router.get("/identity")
    def identity(request: Request, actor: CurrentPrincipal):
        return success(request, {"user_id": actor.user_id})

    @router.get("/error")
    def failure(session: RequestSession):
        raise ValueError("SECRET_PASSWORD SECRET_SQL SELECT SECRET_ADDRESS")

    @router.get("/invalid-response", response_model=Envelope)
    def invalid_response(request: Request, session: RequestSession):
        return success(request, {"value": "SECRET_INVALID_RESPONSE"})

    @router.get("/sql-error")
    def sql_error(session: RequestSession):
        from sqlalchemy.exc import StatementError
        raise StatementError("SECRET_DRIVER", "SELECT SECRET_SQL", {"pwd": "SECRET_PASSWORD"},
                             RuntimeError("SECRET_DATABASE_URL"))

    @router.get("/materialized", response_model=Envelope)
    def materialized(request: Request, session: RequestSession):
        class Entity:
            @property
            def value(self):
                assert not session.closed, "Lazy access after Session.close"
                return 42
        dto = Item(value=Entity().value)
        return success(request, dto)

    @router.get("/page")
    def page(request: Request, params: Annotated[PageParams, Query()]):
        return success(request, PageResult[int](items=[], total=20, **params.model_dump()))

    @router.get("/http-error")
    def http_error(session: RequestSession):
        from starlette.exceptions import HTTPException
        raise HTTPException(409, detail="SECRET_SQL_CONNECTION")

    @router.get("/records/{record_id}")
    def records(record_id: str, request: Request):
        return success(request, {})

    app = create_app(Settings(profile="test", enabled_modules=("probe",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(RouterProvider("probe", router, "/probe"),))
    # FastAPI override is explicit, scoped, and always restored after the test.
    app.dependency_overrides[get_runtime] = lambda: runtime
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, database, sessions, app, runtime
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def auth():
    return {"Authorization": "Bearer opaque-test-token"}
