import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    if settings.auto_create_tables:
        # Convenience for local SQLite development. Docker/PostgreSQL uses `alembic upgrade head`.
        from app.db.base import Base
        from app.db.session import engine
        from app import models  # noqa: F401  (registers the tables)

        Base.metadata.create_all(engine)
    if settings.jwt_secret_key == "change-me-in-env" and settings.environment == "production":
        raise RuntimeError("JWT_SECRET_KEY must be set in production")
    logger.info("Started (llm_provider=%s, embedding_provider=%s)", settings.llm_provider,
                settings.embedding_provider)
    yield


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Multi-tenant knowledge assistant combining RAG, an LLM and System 1 decision models.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,  # auth uses a bearer header, not cookies
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_exception_handlers(app)
    app.include_router(router)
    return app


app = create_app()
