import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    admin,
    ai,
    auth,
    clinics,
    connections,
    exports,
    guardian,
    insights,
    journals,
    me,
    moods,
    notifications,
    sharing,
    support,
    therapist,
    voice,
)
from app.core.config import settings

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
    description="Mental health companion and therapist platform (MVP).",
    docs_url="/api/docs" if settings.environment != "production" else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.environment != "production" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)")
    if request.url.path.startswith(settings.api_prefix):
        response.headers.setdefault("Cache-Control", "no-store")
    if settings.environment == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err.get("loc", []) if p not in ("body", "query", "path"))
        msg = str(err.get("msg", "Invalid value")).removeprefix("Value error, ")
        errors.append({"field": loc, "message": msg})
    message = errors[0]["message"] if errors else "Invalid request."
    return JSONResponse(
        status_code=422,
        content={"detail": {"code": "validation_error", "message": message, "errors": errors}},
    )


for module in (
    auth,
    me,
    journals,
    moods,
    sharing,
    voice,
    insights,
    ai,
    connections,
    therapist,
    guardian,
    clinics,
    admin,
    support,
    exports,
    notifications,
):
    app.include_router(module.router, prefix=settings.api_prefix)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}
