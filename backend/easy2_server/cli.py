import argparse
import asyncio
import getpass
import json
import os
import socket
import sys
from pathlib import Path

from easy2_server import AUTHORS, __version__
from easy2_server.config import get_settings
from easy2_server.db import resolve_database_url


def lan_addresses() -> list[str]:
    """IP-адреса компьютера в локальной сети. Первым идёт адрес основного интерфейса."""
    primary: str | None = None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            primary = s.getsockname()[0]
        except OSError:
            pass
    others: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            others.add(str(info[4][0]))
    except OSError:
        pass
    usable = sorted(a for a in others if not a.startswith(("127.", "169.254.")) and a != primary)
    return ([primary] if primary and not primary.startswith("127.") else []) + usable


def _banner(port: int) -> None:
    print("=" * 60)
    print(f"  Easy2 Server {__version__}")
    print(f"  Авторы: {', '.join(AUTHORS)}")
    print(f"  Кабинет преподавателя: http://localhost:{port}")
    addresses = lan_addresses()
    if addresses:
        print(f"  Адрес для студентов:   http://{addresses[0]}:{port}")
    if len(addresses) > 1:
        print(f"  Другие сети:           {', '.join(addresses[1:])}")
    print("=" * 60)


def cmd_run(args: argparse.Namespace) -> None:
    import uvicorn

    from easy2_server.migrate import run_migrations

    settings = get_settings()
    url = resolve_database_url(settings)
    run_migrations(url)
    # Воркеры uvicorn (в т.ч. перезапускаемые при --reload) получат URL через окружение.
    os.environ["EASY2_DATABASE_URL"] = url
    get_settings.cache_clear()

    port = args.port or settings.port
    _banner(port)
    uvicorn.run(
        "easy2_server.main:create_app",
        factory=True,
        host=args.host or settings.host,
        port=port,
        reload=args.reload,
        reload_dirs=[os.path.dirname(__file__)] if args.reload else None,
    )


def cmd_migrate(_: argparse.Namespace) -> None:
    from easy2_server.migrate import run_migrations

    run_migrations(resolve_database_url(get_settings()))
    print("Миграции применены")


def cmd_db(args: argparse.Namespace) -> None:
    from easy2_server.embedded_pg import EmbeddedPostgres

    settings = get_settings()
    if settings.database_url:
        sys.exit("Используется внешняя БД (EASY2_DATABASE_URL), встроенный PostgreSQL отключён")
    pg = EmbeddedPostgres(settings.pg_data_dir, settings.pg_port, settings.pg_bin_dir)
    if args.action == "start":
        pg.start()
        print(f"PostgreSQL запущен на 127.0.0.1:{settings.pg_port}")
    elif args.action == "stop":
        pg.stop()
        print("PostgreSQL остановлен")
    elif args.action == "status":
        print("запущен" if pg.is_running() else "остановлен")
    elif args.action == "url":
        print(pg.start())


def cmd_reset_password(_: argparse.Namespace) -> None:
    from sqlalchemy import delete, select

    from easy2_server.db import create_engine, create_sessionmaker
    from easy2_server.models import Teacher, TeacherSession
    from easy2_server.security import hash_password

    password = getpass.getpass("Новый пароль преподавателя (не менее 8 символов): ")
    if len(password) < 8:
        sys.exit("Пароль слишком короткий")
    if getpass.getpass("Повторите пароль: ") != password:
        sys.exit("Пароли не совпадают")

    async def reset() -> str | None:
        engine = create_engine(resolve_database_url(get_settings()))
        try:
            async with create_sessionmaker(engine)() as db:
                teacher = await db.scalar(select(Teacher))
                if teacher is None:
                    return None
                teacher.password_hash = hash_password(password)
                await db.execute(delete(TeacherSession))
                await db.commit()
                return teacher.login
        finally:
            await engine.dispose()

    login = asyncio.run(reset())
    if login is None:
        sys.exit("Аккаунт преподавателя ещё не создан — откройте кабинет и пройдите настройку")
    print(f"Пароль для «{login}» изменён, все сессии завершены")


def cmd_seed_demo(_: argparse.Namespace) -> None:
    from easy2_server.db import create_engine, create_sessionmaker
    from easy2_server.demo import seed_demo
    from easy2_server.migrate import run_migrations

    url = resolve_database_url(get_settings())
    run_migrations(url)

    async def seed() -> str:
        engine = create_engine(url)
        try:
            async with create_sessionmaker(engine)() as db:
                return await seed_demo(db)
        finally:
            await engine.dispose()

    print(f"Демо-данные: {asyncio.run(seed())}")


def cmd_openapi(args: argparse.Namespace) -> None:
    """Схема OpenAPI без подключения к БД — для генерации типов фронтенда."""
    from easy2_server.main import create_app

    app = create_app(database_url="postgresql+asyncpg://openapi@127.0.0.1/openapi")
    schema = json.dumps(app.openapi(), ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(schema, encoding="utf-8")
    else:
        print(schema)


def main() -> None:
    parser = argparse.ArgumentParser(prog="easy2-server", description="Сервер Easy2")
    parser.add_argument("--version", action="version", version=f"Easy2 Server {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Запустить сервер")
    run.add_argument("--host")
    run.add_argument("--port", type=int)
    run.add_argument("--reload", action="store_true", help="Перезапуск при изменении кода")
    run.set_defaults(func=cmd_run)

    sub.add_parser("migrate", help="Применить миграции БД").set_defaults(func=cmd_migrate)

    db = sub.add_parser("db", help="Встроенный PostgreSQL")
    db.add_argument("action", choices=["start", "stop", "status", "url"])
    db.set_defaults(func=cmd_db)

    sub.add_parser("reset-password", help="Сбросить пароль преподавателя").set_defaults(
        func=cmd_reset_password
    )

    sub.add_parser("seed-demo", help="Заполнить БД демо-данными").set_defaults(func=cmd_seed_demo)

    openapi = sub.add_parser("openapi", help="Вывести схему OpenAPI")
    openapi.add_argument("-o", "--output", help="Файл для сохранения")
    openapi.set_defaults(func=cmd_openapi)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
