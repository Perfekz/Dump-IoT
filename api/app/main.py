from fastapi import FastAPI
from fastapi.responses import RedirectResponse

app = FastAPI(title="Dump-IoT API", version="0.1.0")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs", status_code=307)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
