from fastapi import FastAPI

from enterprise_flow_ai_api.api.v1.auth import router as auth_router
from enterprise_flow_ai_api.api.v1.quality import router as quality_router
from enterprise_flow_ai_api.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description=(
        "Enterprise workflow and decision intelligence platform "
        "for manufacturing operations."
    ),
    version=settings.app_version,
)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(quality_router, prefix=settings.api_v1_prefix)



@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Return the API service health status."""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }
