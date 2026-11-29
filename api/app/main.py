from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse

from app.routers.classifications import router as classifications_router
from app.validation_errors import translate_validation_errors

app = FastAPI(
    title="API de Dump-IoT",
    description="API para recibir capturas de las máquinas y obtener inferencias visuales.",
    version="0.1.0",
)
app.include_router(classifications_router, prefix="/api/v1")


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
