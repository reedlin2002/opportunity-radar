from __future__ import annotations

import json
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from radar import db
from radar.api import agent, insights, signals, system, tracking
from radar.config import get_settings
from radar.jobs import scheduler


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"time": datetime.now(UTC).isoformat(), "level": record.levelname, "logger": record.name,
                   "message": record.getMessage()}
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    settings = get_settings()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if settings.log_json else
                         logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(settings.log_level)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def create_app(agent_only: bool | None = None) -> FastAPI:
    """The full API, or with `agent_only` (RADAR_AGENT_ONLY) just the read-only Agent API and a health check."""
    settings = get_settings()
    agent_only = settings.agent_only if agent_only is None else agent_only

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if not agent_only:  # an agent-only deployment may use a read-only database role
            with db.session_scope() as session:
                scheduler.sync_catalog(session)
        if settings.embedded_worker and not agent_only:
            from radar.jobs.worker import start_background_worker

            worker = start_background_worker(settings.worker_poll_seconds)
            yield
            worker.stop_event.set()
        else:
            yield

    app = FastAPI(title="Radar API", version=settings.version, lifespan=lifespan,
                  description="AI Opportunity Radar: evidence-backed market intelligence.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(ValueError)
    async def value_error(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    app.state.agent_limiter = agent.RateLimiter()
    app.include_router(agent.router, prefix="/api")
    if agent_only:
        @app.get("/api/health")
        def agent_health() -> dict[str, str]:
            with db.session_scope() as session:
                session.execute(text("SELECT 1"))
            return {"status": "ok", "mode": "agent-only", "version": settings.version}

        return app
    for router in (system.router, signals.router, insights.router, tracking.router):
        app.include_router(router, prefix="/api")
    return app


configure_logging()
app = create_app()
