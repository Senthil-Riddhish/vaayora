"""FastAPI application factory: settings, logging, CORS, security headers, errors, routers."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import aqi, chat, geo, health, impact, internal, me, members, plans
from app.auth import TokenVerifier
from app.config import Settings, get_settings
from app.crypto import HealthCipher
from app.db.actions import ActionRepo
from app.db.cache import Cache, MemoryCache, PostgresCache
from app.db.chat import ChatRepo
from app.db.family import FamilyRepo
from app.db.maintenance import MaintenanceRepo
from app.db.pool import create_pool
from app.db.stories import StoryRepo
from app.errors import register_error_handlers
from app.llm import config as llm_config
from app.llm.gateway import Gateway
from app.llm.quota import QuotaTracker
from app.logging import configure_logging
from app.orchestrator.service import ChatService
from app.ratelimit import RateLimiter
from app.security import SecurityHeadersMiddleware
from app.services.air import AirService
from app.services.chat_history import ChatHistoryService
from app.services.family import FamilyService
from app.services.plans import PlanService
from app.services.stories import StoryService

logger = logging.getLogger(__name__)

USER_AGENT = f"Vaayora/{__version__} (air-quality assistant)"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared clients once; a missing/unreachable DB only disables the cache."""
    settings: Settings = app.state.settings
    pool = None
    try:
        pool = await create_pool(settings)
    except (OSError, TimeoutError, Exception) as exc:
        logger.warning("database unavailable, cache disabled: %s", type(exc).__name__)
    cache: Cache = PostgresCache(pool) if pool is not None else MemoryCache()
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
        key = settings.openaq_api_key.get_secret_value() if settings.openaq_api_key else None
        app.state.air_service = AirService(client=client, cache=cache, openaq_key=key)
        app.state.token_verifier = TokenVerifier(settings.supabase_url, client)
        health_key = settings.health_data_encryption_key
        service_key = settings.supabase_service_role_key
        cipher = HealthCipher(health_key.get_secret_value() if health_key else None)
        app.state.family_service = FamilyService(
            repo=FamilyRepo(pool),
            cipher=cipher,
            client=client,
            supabase_url=settings.supabase_url,
            service_key=service_key.get_secret_value() if service_key else None,
        )
        app.state.plan_service = PlanService(
            family=app.state.family_service,
            air=app.state.air_service,
            actions=ActionRepo(pool),
        )
        llm = llm_config.load()
        keys = {
            name: secret.get_secret_value() if (secret := getattr(settings, name)) else None
            for name in llm_config.KEY_SETTINGS
        }
        gateway = Gateway(llm, keys, client, QuotaTracker(llm, pool))
        app.state.chat_service = ChatService(
            air=app.state.air_service,
            family=app.state.family_service,
            gateway=gateway,
        )
        app.state.story_service = StoryService(
            plans=app.state.plan_service,
            gateway=gateway,
            repo=StoryRepo(pool),
            cipher=cipher,
        )
        app.state.maintenance = MaintenanceRepo(pool)
        app.state.chat_history = ChatHistoryService(
            repo=ChatRepo(pool), cipher=cipher, family=app.state.family_service
        )
        if pool is not None:
            try:
                await app.state.chat_history.purge_expired()  # chats nobody came back for
                await app.state.story_service.purge_expired()  # plan stories, same rule
            except Exception as exc:  # start-up must never fail on a clean-up
                logger.warning("chat clean-up at start-up skipped: %s", type(exc).__name__)
        try:
            yield
        finally:
            if pool is not None:
                await pool.close()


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
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.limiters = {
        "aqi": RateLimiter(limit=60, window_s=60),
        "aqi_map": RateLimiter(limit=10, window_s=60),  # per IP; each new map is 25+ calls
        "geo": RateLimiter(limit=30, window_s=60),
        "calc": RateLimiter(limit=60, window_s=60),
        "chat_guest": RateLimiter(limit=10, window_s=3600),  # per IP
        "chat_user": RateLimiter(limit=30, window_s=3600),  # per signed-in user
        "me": RateLimiter(limit=120, window_s=60),  # per signed-in user
        "story": RateLimiter(limit=120, window_s=3600),  # per user; AI calls capped per day
        "auth": RateLimiter(limit=240, window_s=60),  # per IP, before token checks
    }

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
    app.include_router(geo.router)
    app.include_router(aqi.router)
    app.include_router(me.router)
    app.include_router(members.router)
    app.include_router(plans.router)
    app.include_router(impact.router)
    app.include_router(chat.router)
    app.include_router(internal.router)
    return app


app = create_app()
