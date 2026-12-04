"""Explicit providers only: no scanning, fake modules, or swallowed imports."""
from dataclasses import dataclass
from collections.abc import Sequence

from fastapi import APIRouter, Depends, FastAPI, Request

from .config import Settings
from .dependencies import get_principal


@dataclass(frozen=True)
class RouterProvider:
    name: str
    router: APIRouter
    prefix: str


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
        app.include_router(provider.router, prefix=prefix, tags=[name],
                           dependencies=[Depends(_template_marker(prefix)), Depends(get_principal)])
