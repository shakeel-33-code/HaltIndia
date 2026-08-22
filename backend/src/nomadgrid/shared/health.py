from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from nomadgrid.shared.database import check_database

router = APIRouter(tags=["health"])


class LivenessResponse(BaseModel):
    status: str


class ReadinessResponse(BaseModel):
    status: str
    database: str
    postgis: str | None = None


@router.get("/health/live", response_model=LivenessResponse, operation_id="getLiveness")
async def liveness() -> LivenessResponse:
    return LivenessResponse(status="ok")


@router.get("/health/ready", response_model=ReadinessResponse, operation_id="getReadiness")
async def readiness(request: Request) -> ReadinessResponse | JSONResponse:
    try:
        version = await check_database(request.app.state.db_engine)
    except Exception:
        request_id = getattr(request.state, "request_id", "unknown")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "not_ready",
                "database": "unavailable",
                "postgis": None,
                "request_id": request_id,
            },
        )
    return ReadinessResponse(status="ready", database="ok", postgis=version)
