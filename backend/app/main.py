from fastapi import FastAPI

from app.config import get_settings
from app.routers import attachments, auth, comments, health, projects, tasks, users
from app.spa import mount_spa


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="TaskFlow API",
        docs_url=None if settings.is_azure else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_azure else "/openapi.json",
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    app.include_router(projects.router, prefix="/api")
    app.include_router(tasks.router, prefix="/api")
    app.include_router(comments.router, prefix="/api")
    app.include_router(attachments.router, prefix="/api")
    # Must come last: catch-all route for the React app
    mount_spa(app)
    return app


app = create_app()
