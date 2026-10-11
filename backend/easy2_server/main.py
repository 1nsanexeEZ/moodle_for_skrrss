from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from easy2_server import AUTHORS, __version__
from easy2_server.api import api_router
from easy2_server.config import Settings, get_settings
from easy2_server.db import create_engine, create_sessionmaker, resolve_database_url
from easy2_server.services.rate_limit import FailureRateLimiter

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

DESCRIPTION = f"""
API платформы **Easy2**: тесты, лабораторные работы и журнал оценок.

Авторы: {", ".join(AUTHORS)}.
"""


def _origin_allowed(origin: str, request: Request, settings: Settings) -> bool:
    if origin in settings.trusted_origins:
        return True
    return urlsplit(origin).netloc == request.headers.get("host")


def create_app(settings: Settings | None = None, database_url: str | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_engine(database_url or resolve_database_url(settings))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(
        title="Easy2 API",
        version=__version__,
        description=DESCRIPTION,
        contact={"name": " & ".join(AUTHORS)},
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = create_sessionmaker(engine)
    app.state.login_limiter = FailureRateLimiter(max_failures=5, window_seconds=300)

    @app.middleware("http")
    async def origin_guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Защита cookie-сессии от CSRF: изменяющие запросы только со своего origin."""
        origin = request.headers.get("origin")
        if (
            origin
            and request.method in _UNSAFE_METHODS
            and request.url.path.startswith("/api/")
            and not request.url.path.startswith("/api/student/")
            and not _origin_allowed(origin, request, settings)
        ):
            return JSONResponse({"detail": "Запрос с чужого источника отклонён"}, status_code=403)
        return await call_next(request)

    app.include_router(api_router, prefix="/api")
    return app
