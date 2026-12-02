import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.db.client import InMemorySessionStore, SessionStore, SupabaseSessionStore
from app.utils.logging import configure_logging
from app.ws.voice import router as voice_router

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    session_store: SessionStore | None = None,
) -> FastAPI:
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        if session_store is not None:
            app.state.session_store = session_store
        elif app_settings.supabase_url and app_settings.supabase_key:
            app.state.session_store = SupabaseSessionStore(
                app_settings.supabase_url,
                app_settings.supabase_key,
            )
        elif app_settings.voice_mode == "mock":
            app.state.session_store = InMemorySessionStore()
            logger.warning("Mock voice mode is using non-durable in-memory session storage")
        else:
            raise RuntimeError("Supabase credentials are required outside mock mode")
        app.state.settings = app_settings
        try:
            yield
        finally:
            await app.state.session_store.close()

    app = FastAPI(title=app_settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(voice_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "mode": app_settings.voice_mode}

    return app


app = create_app()
