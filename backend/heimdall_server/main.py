from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from heimdall_server import AUTHORS, __version__
from heimdall_server.api import api_router
from heimdall_server.config import Settings, get_settings
from heimdall_server.db import create_engine, create_sessionmaker, resolve_database_url
from heimdall_server.discovery import start_discovery
from heimdall_server.services.modem_poller import ModemPoller
from heimdall_server.services.rate_limit import FailureRateLimiter

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

DESCRIPTION = f"""
API платформы **Heimdall**: тесты, лабораторные работы и журнал оценок.

Авторы: {", ".join(AUTHORS)}.
"""


def _origin_allowed(origin: str, request: Request, settings: Settings) -> bool:
    if origin in settings.trusted_origins:
        return True
    return urlsplit(origin).netloc == request.headers.get("host")


def _mount_web(app: FastAPI, web_dir: Path) -> None:
    """Раздача собранного React-кабинета; все неизвестные пути отдают index.html (SPA)."""
    root = web_dir.resolve()
    index = root / "index.html"
    if (root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Не найдено")
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def create_app(settings: Settings | None = None, database_url: str | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_engine(database_url or resolve_database_url(settings))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        discovery = (
            await start_discovery(settings.public_port or settings.port, settings.discovery_port)
            if settings.discovery_enabled
            else None
        )
        poller: ModemPoller = app.state.modem_poller
        if settings.uhp_poll_enabled:
            poller.start()
        yield
        await poller.stop()
        if discovery is not None:
            discovery.close()
        await engine.dispose()

    app = FastAPI(
        title="Heimdall API",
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
    app.state.modem_poller = ModemPoller(app.state.sessionmaker, settings)
    app.state.login_limiter = FailureRateLimiter(max_failures=5, window_seconds=300)
    app.state.student_login_limiter = FailureRateLimiter(max_failures=5, window_seconds=300)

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
    if (settings.web_dir / "index.html").is_file():
        _mount_web(app, settings.web_dir)
    return app
