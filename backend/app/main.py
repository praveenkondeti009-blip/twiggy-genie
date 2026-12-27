"""Twiggy Genie FastAPI application entrypoint."""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import settings
from app.db.session import check_database_connection
from app.guardrails import GuardrailViolation
from app.mcp.server import create_mcp_app, get_session_manager
from app.services.simulation import run_simulation_loop


async def _keepalive_loop(stop_event: asyncio.Event) -> None:
    """Ping the database periodically so idle compute (e.g. Neon) stays warm.

    A serverless database suspends after a few idle minutes; without this the
    first catalog request after an idle period pays a multi-second cold-start.
    """
    interval = max(settings.db_keepalive_interval_seconds, 30)
    while not stop_event.is_set():
        try:
            await asyncio.to_thread(check_database_connection)
        except Exception:  # noqa: BLE001 - a keepalive must never crash the app
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue


def create_app() -> FastAPI:
    """Application factory."""
    # Build the Streamable HTTP MCP app; this instantiates its session manager,
    # which the application lifespan starts below. Mounted at the root as a
    # catch-all so the MCP endpoint is served at exactly ``/mcp`` (the inner
    # route path is ``settings.mcp_streamable_path``).
    mcp_app = create_mcp_app()
    session_manager = get_session_manager()

    @contextlib.asynccontextmanager
    async def lifespan(_application: FastAPI):
        """Run the order simulator and the MCP session manager for the app's life."""
        task: asyncio.Task | None = None
        keepalive_task: asyncio.Task | None = None
        if settings.order_simulation_enabled:
            stop_event = asyncio.Event()
            task = asyncio.create_task(run_simulation_loop(stop_event))
        if settings.db_keepalive_enabled:
            keepalive_stop = asyncio.Event()
            keepalive_task = asyncio.create_task(_keepalive_loop(keepalive_stop))
        try:
            async with session_manager.run():
                yield
        finally:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            if keepalive_task is not None:
                keepalive_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await keepalive_task

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        description="AI-powered food ordering over MCP (AccioJob India AI Open).",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(GuardrailViolation)
    async def _guardrail_handler(_request: Request, exc: GuardrailViolation) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.as_detail())

    application.include_router(api_router, prefix=settings.api_prefix)

    @application.get("/", tags=["root"], summary="Service metadata")
    def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": f"{settings.api_prefix}/health",
            "mcp": settings.mcp_streamable_path,
            "eval_token": f"{settings.api_prefix}/eval/token",
        }

    # Mount the MCP Streamable HTTP app. Registered last so the FastAPI routes
    # above match first; everything else falls through to the MCP sub-app, which
    # serves the endpoint at ``/mcp``.
    application.mount("/", mcp_app)

    return application


app = create_app()
