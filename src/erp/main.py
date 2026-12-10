import logging
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException

from erp.core.config import get_settings
from erp.core.db import SessionLocal
from erp.core.errors import DomainError
from erp.http.api import router as api_router
from erp.http.presentation import templates
from erp.http.web import router as web_router

log = logging.getLogger(__name__)


def create_app():
    get_settings()
    app = FastAPI(
        title="Enterprise ERP & Membership Ecosystem",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        description="Tenant-isolated initial functional release. Payments are simulated. Monetary values are integer USD cents.",
    )
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
    # Specific self-service/card API routes precede the generic resource read routes.
    app.include_router(web_router)
    app.include_router(api_router)

    @app.get("/docs", include_in_schema=False)
    def api_docs(request: Request):
        return templates.TemplateResponse(request=request, name="docs.html", context={})

    @app.middleware("http")
    async def headers(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
        )
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request, status, code, message, fields=None):
        if request.url.path.startswith("/api/") or request.url.path in {"/health", "/ready"}:
            return JSONResponse(
                status_code=status,
                content={
                    "error": {
                        "code": code,
                        "message": message,
                        "fields": fields or [],
                        "request_id": getattr(request.state, "request_id", None),
                    }
                },
            )
        if code == "unauthenticated":
            return RedirectResponse("/login", status_code=303)
        if code == "select_organization":
            return RedirectResponse("/organizations", status_code=303)
        return templates.TemplateResponse(
            request=request,
            name="error.html",
            context={
                "title": "Unable to complete this operation",
                "message": message,
                "code": code,
                "status": status,
                "fields": fields or [],
            },
            status_code=status,
        )

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        fields = [{"field": ".".join(map(str, x["loc"])), "message": x["msg"]} for x in exc.errors()]
        return error_response(request, 422, "validation", "Check the submitted values.", fields)

    @app.exception_handler(IntegrityError)
    async def integrity_error(request, exc):
        return error_response(
            request,
            409,
            "data_conflict",
            "The operation conflicts with an existing record or a database invariant.",
        )

    @app.exception_handler(OperationalError)
    async def database_error(request, exc):
        log.exception("Database operation failed")
        return error_response(
            request, 503, "database_unavailable", "The database is unavailable. Please try again."
        )

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error_response(request, exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected_error(request, exc):
        log.exception("Unhandled request failure")
        return error_response(
            request,
            500,
            "internal_error",
            "An unexpected error occurred. Reference the request ID when reporting this issue.",
        )

    @app.get("/health", tags=["Operations"])
    def health():
        return {"status": "ok", "version": "0.1.0"}

    @app.get("/ready", tags=["Operations"])
    def ready():
        with SessionLocal() as db:
            db.execute(text("SELECT version_num FROM alembic_version"))
        return {"status": "ready"}

    return app


app = create_app()
