import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse

from app.routers.auth import router as auth_router
from app.routers.anonymous_machine_sessions import router as anonymous_machine_sessions_router
from app.routers.categories import router as categories_router
from app.routers.classifications import router as classifications_router
from app.routers.history import router as history_router
from app.routers.machine_history import router as machine_history_router
from app.routers.machine_sessions import router as machine_sessions_router
from app.routers.pending_classifications import router as pending_classifications_router
from app.routers.recycling import router as recycling_router
from app.routers.rewards import router as rewards_router
from app.routers.sessions import router as sessions_router
from app.routers.users import router as users_router
from app.services.pending_classification_service import pending_classification_store
from app.validation_errors import translate_validation_errors
from app.vision.cabin import build_cabin_detector_from_env
from app.vision.provider import (
    UltralyticsVisionProvider,
    UnavailableVisionProvider,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    model_path = os.getenv("VISION_MODEL_PATH")
    if model_path:
        app.state.vision_provider = UltralyticsVisionProvider(Path(model_path))
    else:
        app.state.vision_provider = UnavailableVisionProvider()
    app.state.cabin_detector = build_cabin_detector_from_env()

    async def purge_expired_pending_objects() -> None:
        while True:
            await asyncio.sleep(5)
            pending_classification_store.purge_expired()

    cleanup_task = asyncio.create_task(purge_expired_pending_objects())
    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="API de Dump-IoT",
    description="API para recibir capturas de las máquinas y obtener inferencias visuales.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(classifications_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(anonymous_machine_sessions_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(categories_router, prefix="/api/v1")
app.include_router(sessions_router, prefix="/api/v1")
app.include_router(recycling_router, prefix="/api/v1")
app.include_router(history_router, prefix="/api/v1")
app.include_router(rewards_router, prefix="/api/v1")
app.include_router(machine_history_router, prefix="/api/v1")
app.include_router(machine_sessions_router, prefix="/api/v1")
app.include_router(pending_classifications_router, prefix="/api/v1")


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "INVALID_REQUEST",
                "message": "La solicitud no cumple el formato requerido.",
                "errors": translate_validation_errors(exc.errors()),
                "path": request.url.path,
            }
        },
    )


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs", status_code=307)


@app.get("/health", tags=["salud"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
