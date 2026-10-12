from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from heimdall_server.config import Settings
from heimdall_server.embedded_pg import EmbeddedPostgres


def resolve_database_url(settings: Settings) -> str:
    """URL из настроек или URL встроенного PostgreSQL (кластер поднимается при необходимости)."""
    if settings.database_url:
        return settings.database_url
    pg = EmbeddedPostgres(settings.pg_data_dir, settings.pg_port, settings.pg_bin_dir)
    return pg.start()


def create_engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True)


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
