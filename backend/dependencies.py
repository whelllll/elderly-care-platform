"""Native FastAPI adapters over existing persistence interfaces."""
from typing import Annotated, Any

from fastapi import Depends, Request

from persistence_python.errors import AuthenticationError
from persistence_python.permissions.guards import require
from persistence_python.permissions.types import Principal
from .errors import ResourceUnavailable
from .runtime import Runtime


def get_runtime(request: Request) -> Runtime:
    runtime = request.app.state.runtime
    if runtime is None or not runtime.initialized or runtime.closed:
        raise ResourceUnavailable()
    return runtime


def extract_token(request: Request) -> str:
    # Development candidate only. Opaque SessionStore token, never a JWT payload.
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AuthenticationError()
    return token.strip()


def get_session(runtime: Annotated[Runtime, Depends(get_runtime)]):
    # Database.session already owns begin/commit/rollback/close. Do not repeat them.
    with runtime.database.session() as session:
        yield session


RequestSession = Annotated[Any, Depends(get_session, scope="function")]


def get_principal(token: Annotated[str, Depends(extract_token)], session: RequestSession,
                  runtime: Annotated[Runtime, Depends(get_runtime)]) -> Principal:
    return runtime.sessions.resolve(session, token)


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def require_action(action: str):
    def authorized(actor: CurrentPrincipal) -> Principal:
        require(actor, action)
        return actor
    return authorized
