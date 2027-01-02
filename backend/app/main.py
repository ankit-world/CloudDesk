"""FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.core.config import get_settings
from app.core.database import close_database, create_tables
from app.core.logging import setup_logging
from app.core.redis import close_redis
from app.middleware.request_id import REQUEST_ID_HEADER, RequestIdMiddleware
from app.services.seed_service import bootstrap_demo_data


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        await create_tables()
        await bootstrap_demo_data()
        yield
    finally:
        await close_redis()
        await close_database()


def create_app() -> FastAPI:
    setup_logging()
    settings = get_settings()
    app = FastAPI(title="CloudDesk Support API", lifespan=lifespan)

    # The last middleware added is the outermost, so requests reach CORS first.
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
    )

    app.include_router(health.router)
    return app


app = create_app()
