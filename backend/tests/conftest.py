"""Тесты работают с настоящим PostgreSQL.

Если задан HEIMDALL_TEST_DATABASE_URL (например, в CI), используется он. Иначе поднимается
временный встроенный кластер в tmp-папке и удаляется после тестов.
"""

import os
import socket
from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from heimdall_server.config import Settings
from heimdall_server.embedded_pg import EmbeddedPostgres
from heimdall_server.main import create_app
from heimdall_server.migrate import run_migrations
from heimdall_server.models import Base
from heimdall_server.services.rate_limit import FailureRateLimiter

TEACHER = {"login": "teacher", "full_name": "Иванов Иван Иванович", "password": "secret-pass"}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def database_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    if url := os.environ.get("HEIMDALL_TEST_DATABASE_URL"):
        run_migrations(url)
        yield url
        return
    pg = EmbeddedPostgres(tmp_path_factory.mktemp("pg") / "pgdata", port=_free_port())
    url = pg.start()
    run_migrations(url)
    yield url
    pg.stop()


@pytest.fixture(scope="session")
def app(database_url: str, tmp_path_factory: pytest.TempPathFactory) -> FastAPI:
    settings = Settings(database_url=database_url, data_dir=tmp_path_factory.mktemp("data"))
    return create_app(settings)


async def truncate_all(app: FastAPI) -> None:
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with app.state.engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
async def _clean_state(app: FastAPI) -> AsyncIterator[None]:
    # Миграции заносят демо-данные — каждый тест начинает с пустой БД.
    await truncate_all(app)
    app.state.login_limiter = FailureRateLimiter(max_failures=5, window_seconds=300)
    app.state.student_login_limiter = FailureRateLimiter(max_failures=5, window_seconds=300)
    yield
    await truncate_all(app)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield c


@pytest.fixture
async def teacher_client(client: AsyncClient) -> AsyncClient:
    """Клиент с созданным и залогиненным преподавателем."""
    response = await client.post("/api/auth/register", json=TEACHER)
    assert response.status_code == 201, response.text
    return client
