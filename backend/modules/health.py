from fastapi import APIRouter, Request

from ..responses import success, error

router = APIRouter()


@router.get("/health/live")
def live(request: Request):
    return success(request, {"live": True})


@router.get("/health/ready")
def ready(request: Request):
    # A1 bootstrap and injected test resources are never real database readiness.
    runtime = request.app.state.runtime
    return error(request, 503, "unavailable", "真实资源尚未验证就绪。", {
        "ready": False, "profile": request.app.state.settings.profile,
        "injected_resources_initialized": bool(runtime and runtime.initialized and not runtime.closed)})
