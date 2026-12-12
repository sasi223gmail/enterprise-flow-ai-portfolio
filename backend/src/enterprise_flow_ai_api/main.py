from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from enterprise_flow_ai_api.api.v1.auth import router as auth_router
from enterprise_flow_ai_api.api.v1.customer_quality import (
    router as customer_quality_router,
)
from enterprise_flow_ai_api.api.v1.quality import router as quality_router
from enterprise_flow_ai_api.api.v1.quality_assistant import (
    router as quality_assistant_router,
)
from enterprise_flow_ai_api.core.config import get_settings
from enterprise_flow_ai_api.db.session import get_db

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
app.include_router(customer_quality_router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Return the API service liveness status."""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@app.get("/health/ready", tags=["Health"])
def readiness_check(
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    """Verify that the API can execute a query against PostgreSQL."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        ) from None

    return {
        "status": "ready",
        "database": "available",
    }
