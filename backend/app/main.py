"""ApplyFlow FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.dependencies import require_user
from app.api.routes import (
    admin,
    analytics,
    applications,
    auth,
    automation,
    cron,
    jobs,
    matches,
    notifications,
    profile,
    resumes,
    sources,
)
from app.api.routes import (
    settings as settings_routes,
)
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import BodySizeLimitMiddleware, CSRFMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from app.database.session import get_engine, session_scope

logger = get_logger(__name__)
API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    configure_logging(s.LOG_LEVEL, s.LOG_JSON)
    s.ensure_storage()
    if s.AUTO_MIGRATE:
        from app.database.migrate import upgrade_head

        upgrade_head(keep_app_logging=True)
    from app.services.auth_service import ensure_admins
    from app.services.job_discovery import ensure_default_sources, recover_stale_runs

    with session_scope() as db:
        ensure_default_sources(db)
        recover_stale_runs(db)
        ensure_admins(db)
    scheduler = None
    if s.SCHEDULER_ENABLED:
        from app.automation.scheduler import create_scheduler

        scheduler = create_scheduler()
        scheduler.start()
    if s.APP_ENV != "production" and not s.frontend_is_local:
        logger.warning(
            "APP_ENV is not 'production' but FRONTEND_URL is public: set APP_ENV=production for a public deployment",
            extra={"frontend_url": s.FRONTEND_URL},
        )
    logger.info("ApplyFlow started", extra={"env": s.APP_ENV, "ai_provider": s.AI_PROVIDER, "scheduler": s.SCHEDULER_ENABLED})
    app.state.ready = True
    try:
        yield
    finally:
        if scheduler:
            scheduler.shutdown(wait=False)
        app.state.ready = False


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title=s.APP_NAME,
        version="1.0.0",
        description="AI-assisted job discovery, matching, application preparation and tracking.",
        lifespan=lifespan,
        docs_url="/docs" if s.dev_conveniences else None,
        redoc_url=None,
    )
    app.state.ready = False
    register_exception_handlers(app)
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware, per_minute=s.RATE_LIMIT_PER_MINUTE)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=s.MAX_REQUEST_SIZE_MB * 1024 * 1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID", "X-Requested-With", "Authorization"],
        expose_headers=["Content-Disposition", "X-Request-ID"],
    )
    # Public: sign-up/sign-in and the external scheduler hook. Admin routes check the role themselves.
    for module in (auth, cron, admin):
        app.include_router(module.router, prefix=API_PREFIX)
    # Everything else needs a signed-in user and only ever sees that user's data.
    signed_in = [Depends(require_user)]
    for module in (profile, resumes, sources, jobs, matches, applications, automation, analytics, notifications, settings_routes):
        app.include_router(module.router, prefix=API_PREFIX, dependencies=signed_in)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, Any]:
        return {"status": "ok", "app": s.APP_NAME, "env": s.APP_ENV}

    @app.get("/ready", tags=["health"])
    def ready() -> Any:
        from fastapi.responses import JSONResponse

        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
                version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar() if s.AUTO_MIGRATE else None
        except Exception:  # noqa: BLE001
            return JSONResponse(status_code=503, content={"status": "unavailable", "database": "error"})
        return {"status": "ready" if app.state.ready else "starting", "database": "ok", "migration": version}

    for path in ("/api/v1/health", "/api/v1/ready"):
        app.add_api_route(path, health if path.endswith("health") else ready, include_in_schema=False)
    return app


app = create_app()
