"""Explicit providers only: no scanning, fake modules, or swallowed imports."""
from dataclasses import dataclass
from collections.abc import Sequence

from fastapi import APIRouter, Depends, FastAPI, Request

from .config import Settings
from .dependencies import get_principal


@dataclass(frozen=True)
class RouterProvider:
    """一个模块的路由包及其挂载前缀。

    ``require_auth`` 默认 True：注册层给该模块每条路由加 ``get_principal`` 兜底认证。
    仅当模块内**部分**路由必须匿名可访问时（例如 /api/common/login）才置 False；
    置 False 不等于放行——保护仍需由路由自身依赖（CurrentPrincipal / extract_token）提供，
    tests/api/contract/test_registry_auth.py 与公共路由白名单测试共同守住这一点。
    """

    name: str
    router: APIRouter
    prefix: str
    require_auth: bool = True


def _template_marker(prefix: str):
    def mark(request: Request):
        # FastAPI may restore the local router scope before outer middleware exits.
        # Record only trusted route metadata while its effective scope is available.
        path = getattr(request.scope.get("route"), "path", "<unmatched>")
        request.state.log_route_template = path if path.startswith(prefix + "/") else prefix + path
    return mark


def register_modules(app: FastAPI, settings: Settings, providers: Sequence[RouterProvider]):
    by_name = {provider.name: provider for provider in providers}
    if len(by_name) != len(providers):
        raise ValueError("Duplicate router provider")
    for name in settings.enabled_modules:
        if name not in by_name:
            raise ValueError("Enabled router provider is not supplied")
        provider = by_name[name]
        if not provider.prefix.startswith("/") or provider.prefix.endswith("/"):
            raise ValueError("Invalid module prefix")
        prefix = settings.api_prefix + provider.prefix
        dependencies = [Depends(_template_marker(prefix))]
        if provider.require_auth:
            dependencies.append(Depends(get_principal))
        app.include_router(provider.router, prefix=prefix, tags=[name],
                           dependencies=dependencies)
