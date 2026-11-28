from fastapi import FastAPI

from app.config import get_settings
from app.routers import health


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="TaskFlow API",
        docs_url=None if settings.is_azure else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_azure else "/openapi.json",
    )

    app.include_router(health.router, prefix="/api")
    return app


app = create_app()
