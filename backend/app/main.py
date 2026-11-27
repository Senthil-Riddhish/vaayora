"""FastAPI application factory: settings, logging, CORS, security headers, errors, routers."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import health
from app.config import Settings, get_settings
from app.errors import register_error_handlers
from app.logging import configure_logging
from app.security import SecurityHeadersMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.secret_values())

    is_prod = settings.app_env == "production"
    app = FastAPI(
        title="Vaayora API",
        version=__version__,
        docs_url=None if is_prod else "/docs",
        redoc_url=None,
        openapi_url=None if is_prod else "/openapi.json",
    )

    app.add_middleware(SecurityHeadersMiddleware, hsts=is_prod)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Accept-Language"],
        max_age=600,
    )
    register_error_handlers(app)
    app.include_router(health.router)
    return app


app = create_app()
