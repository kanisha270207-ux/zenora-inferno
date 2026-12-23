"""ZENORA INFERNO API."""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException

from app.api import auth, blazewatch, data, insight, science, team
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.migrate import upgrade
from app.database.session import SessionLocal
from app.services import starter

settings = get_settings()
configure_logging(settings.log_level)
log = logging.getLogger("zenora.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_migrate:
        starter.install()
        upgrade()
        configure_logging(settings.log_level)
        starter.ensure()
    log.info("Sign-in mode: %s", settings.auth_mode)
    if settings.firebase_auth_emulator_host:
        log.warning("Using the Firebase Auth emulator. Tokens are unsigned: local testing only.")
    yield


app = FastAPI(
    title="ZENORA INFERNO API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    description="Wildfire research and decision-support simulation. Educational use only; not an operational fire forecasting service. Sign in through the web app first: requests use its session cookie. Changes also need the header `X-Zenora-Client: web`.",
)


def problem(status: int, code: str, message: str, headers=None):
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers=headers)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    d = exc.detail if isinstance(exc.detail, dict) else {"code": "http_error", "message": str(exc.detail)}
    return problem(exc.status_code, d["code"], d["message"], exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    first = exc.errors()[0]
    where = " ".join(str(p) for p in first["loc"][1:] if not isinstance(p, int)).replace("_", " ")
    message = first["msg"].removeprefix("Value error, ")
    return problem(422, "invalid_input", f"{where}: {message}" if where else message)


@app.middleware("http")
async def guard(request: Request, call_next):
    started, rid = time.perf_counter(), uuid.uuid4().hex[:12]
    unsafe = request.method not in ("GET", "HEAD", "OPTIONS")
    origin = request.headers.get("origin", "").rstrip("/")
    same_host = origin.split("://")[-1] == request.headers.get("host", "")
    if (
        unsafe
        and request.url.path.startswith("/api/")
        and (
            request.headers.get("x-zenora-client") != "web"
            or (origin and not same_host and origin not in settings.origins)
        )
    ):
        response = problem(403, "cross_site_request", "This request did not come from the ZENORA INFERNO app.")
    else:
        try:
            response = await call_next(request)
        except Exception:
            log.exception("Unhandled error", extra={"fields": {"request_id": rid, "path": request.url.path}})
            response = problem(
                500, "server_error", f"Something went wrong on the server. Quote {rid} when reporting it."
            )
    h = response.headers
    h["X-Request-ID"], h["X-Content-Type-Options"], h["X-Frame-Options"], h["Referrer-Policy"] = (
        rid,
        "nosniff",
        "DENY",
        "strict-origin-when-cross-origin",
    )
    if request.url.path.startswith("/api/"):
        h.setdefault("Cache-Control", "no-store")
    if settings.production:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    log.info(
        "request",
        extra={
            "fields": {
                "request_id": rid,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000, 1),
            }
        },
    )
    return response


app.add_middleware(GZipMiddleware, minimum_size=2000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Zenora-Client"],
)

for r in (auth.router, team.router, data.router, science.router, insight.router, blazewatch.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/api/health", tags=["Health"])
def health():
    try:
        with SessionLocal() as db:
            db.execute(text("select 1"))
        database = "ok"
    except Exception:
        log.exception("Database check failed")
        database = "unavailable"
    body = {
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "sign_in": settings.auth_mode,
        "data": starter.state["data"],
    }
    return JSONResponse(body, 200 if database == "ok" else 503)


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    """Serves the built web app, so one process can run everything."""
    if path.startswith("api/"):
        return problem(404, "not_found", "No such endpoint.")
    dist = settings.frontend_dist.resolve()
    file = (dist / path).resolve()
    if path and file.is_relative_to(dist) and file.is_file():
        return FileResponse(
            file,
            headers={"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else None,
        )
    index = dist / "index.html"
    if not index.is_file():
        return problem(
            404,
            "not_built",
            "The web app has not been built. Run npm run build in frontend, or use the Vite dev server.",
        )
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
