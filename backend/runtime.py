"""Shared resource container for explicit test resources and server initialization."""
from dataclasses import dataclass
from typing import Callable, ContextManager, Protocol, Any

from persistence_python.permissions.types import Principal


class RuntimeConfigurationError(RuntimeError):
    """真实资源装配失败。

    用于启动期配置/装配失败，以及资源关闭失败；不包含底层异常或凭据。
    启动边界将底层异常转换为固定脱敏错误并抑制原异常链；错误仍向外传播，绝不降级。
    """


class DatabaseResource(Protocol):
    def session(self) -> ContextManager[Any]: ...
    def close(self) -> None: ...


class SessionResolver(Protocol):
    """现有 SessionStore 的结构接口，不是替代实现。

    ``resolve`` 供认证依赖使用；``login``/``logout`` 供公共认证路由使用（P0.5b 接线）。
    三者都必须落在同一个 SessionStore 实例上——本层不缓存、不派生、不另存任何凭证。
    """

    def login(self, username: str, password: str) -> str: ...
    def resolve(self, session: Any, token: str) -> Principal: ...
    def logout(self, token: str) -> None: ...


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
