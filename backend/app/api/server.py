"""FastAPI app factory."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.config import ALLOWED_ORIGINS, APP_TITLE, APP_VERSION
from app.api.errors import register_exception_handlers
from app.api.lifespan import lifespan
from app.api.ratelimit import limiter
from app.api.routers import alerts, chat, duplicates, health, quarantine, scans, scheduler, startup


def create_app(allowed_origins=ALLOWED_ORIGINS):
    app = FastAPI(title=APP_TITLE, version=APP_VERSION, lifespan=lifespan)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(scans.router)
    app.include_router(quarantine.router)
    app.include_router(duplicates.router)
    app.include_router(scheduler.router)
    app.include_router(startup.router)
    app.include_router(alerts.router)
    app.include_router(chat.router)
    return app


app = create_app()
