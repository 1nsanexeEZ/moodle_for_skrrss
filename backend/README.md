# Easy2 — сервер

FastAPI + PostgreSQL. Авторы: Piminov M.A. 333gr, Parshikov R.E. 333gr.

## Запуск для разработки

Нужны [uv](https://docs.astral.sh/uv/) и установленный PostgreSQL. Сервер сам находит его бинарники в `C:\Program Files\PostgreSQL\*\bin` (или в папке из `EASY2_PG_BIN_DIR`), поднимает собственный кластер в `backend/.data/pgdata` на порту 25432 и применяет миграции.

```bash
uv sync
uv run easy2-server run --reload
```

API: http://localhost:8000/api, документация: http://localhost:8000/api/docs.

Чтобы работать с внешней БД вместо встроенной, задайте `EASY2_DATABASE_URL` (см. `.env.example`).

## Команды

| Команда | Что делает |
|---|---|
| `uv run easy2-server run [--reload]` | БД + миграции + API |
| `uv run easy2-server migrate` | Только применить миграции |
| `uv run easy2-server db start\|stop\|status\|url` | Управление встроенным PostgreSQL |
| `uv run easy2-server reset-password` | Сбросить пароль преподавателя |
| `uv run alembic revision --autogenerate -m "..."` | Новая миграция |
| `uv run pytest` | Тесты (поднимают временный PostgreSQL) |
| `uv run ruff check . && uv run ruff format .` | Линтер и форматирование |
