"""Health routes. They have no `/api/v1` prefix and need no token."""

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.schemas.health import Health, Readiness
from app.services.health_service import check_readiness

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health() -> Health:
    """The process is up. Does not check dependencies."""
    return Health()


@router.get("/live")
async def live() -> Health:
    """Container liveness probe. Performs no I/O."""
    return Health()


@router.get("/ready", responses={503: {"model": Readiness}})
async def ready(response: Response) -> Readiness:
    """Return 200 when every dependency is usable, otherwise 503."""
    readiness = await check_readiness(get_settings())
    if readiness.status == "degraded":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return readiness
