"""Injected resources. A1 has no real database initializer or login endpoints."""
from dataclasses import dataclass
from typing import Callable, ContextManager, Protocol, Any

from persistence_python.permissions.types import Principal


class DatabaseResource(Protocol):
    def session(self) -> ContextManager[Any]: ...
    def close(self) -> None: ...


class SessionResolver(Protocol):
    def resolve(self, session: Any, token: str) -> Principal: ...


@dataclass
class Runtime:
    """Database.session / SessionStore.resolve structural interfaces, not replacements."""
    database: DatabaseResource
    sessions: SessionResolver
    initializer: Callable[[], None] | None = None
    initialized: bool = False
    closed: bool = False

    def start(self):
        if self.initializer is not None:
            self.initializer()
        self.initialized = True

    def close(self):
        if not self.closed:
            self.closed = True
            self.initialized = False
            self.database.close()
