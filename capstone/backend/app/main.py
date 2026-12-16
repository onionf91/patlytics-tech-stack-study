import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import analyses, catalog
from app.config import get_settings
from app.db import repo
from app.db.engine import get_sessionmaker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # An analysis runs inside its request. If the process stopped or the client
    # went away mid-run, the row is still 'running'; nothing will finish it now.
    # This assumes a single API instance.
    async with get_sessionmaker()() as session:
        stale = await repo.fail_running_analyses(session)
        await session.commit()
    if stale:
        logger.warning("marked %d interrupted analyses as failed", stale)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Patent infringement checker", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.include_router(catalog.router)
    app.include_router(analyses.router)

    @app.get("/health", tags=["ops"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
