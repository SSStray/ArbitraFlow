import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.api.routes import router
from app.config import Settings
from app.infra.redis_bus import CoordinationUnavailable
from app.mcp.server import MCPMount, create_mcp_server
from app.workflows.service import DisputeOrchestrationService
from app.workflows.state_machine import Conflict


def create_app(settings=None):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        service = DisputeOrchestrationService(settings)
        app.state.service = service
        stop = asyncio.Event()

        async def periodic(job, interval):
            while not stop.is_set():
                try:
                    await asyncio.to_thread(job)
                except Exception as exc:  # noqa: BLE001 - keep periodic jobs alive after a failure
                    logging.getLogger(__name__).warning(
                        "%s failed (%s)", job.__name__, type(exc).__name__
                    )
                try:
                    await asyncio.wait_for(stop.wait(), timeout=interval)
                except TimeoutError:
                    continue

        workers = [asyncio.create_task(periodic(service.freeze_expired, 30))]
        if settings.rabbitmq_url:
            workers.append(asyncio.create_task(periodic(service.relay.relay_once, 2)))
        try:
            server = create_mcp_server(service)
            app.state.mcp_http = server.streamable_http_app()
            async with server.session_manager.run():
                yield
        finally:
            stop.set()
            await asyncio.gather(*workers)
            service.close()

    app = FastAPI(title="DisputeFlow", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    mcp = MCPMount()
    app.add_route("/mcp", mcp)
    app.mount("/mcp", mcp)

    def register(exc, status, message):
        async def handler(request, error):
            return JSONResponse({"detail": message or str(error)}, status_code=status)

        app.add_exception_handler(exc, handler)

    register(Conflict, 409, None)
    register(CoordinationUnavailable, 503, "case lock unavailable")
    register(StaleDataError, 409, "stale write")
    register(IntegrityError, 409, "conflicting write")
    register(PermissionError, 403, "scope denied")
    register(LookupError, 404, "case not found")
    register(KeyError, 422, "missing field")
    for err in (RequestValidationError, ValidationError, ValueError):
        register(err, 422, "invalid input")

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/") or not (dist / "index.html").exists():
            raise HTTPException(404)
        asset = (dist / path).resolve()
        return FileResponse(
            asset
            if asset.is_relative_to(dist) and asset.is_file()
            else dist / "index.html"
        )

    return app


app = create_app()
