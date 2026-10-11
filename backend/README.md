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
| `uv run easy2-server seed-demo` | Демо-данные: группы 333 и 334 со студентами и оценками |
| `uv run easy2-server openapi -o file.json` | Схема OpenAPI (для генерации типов фронтенда) |
| `uv run alembic revision --autogenerate -m "..."` | Новая миграция |
| `uv run pytest` | Тесты (поднимают временный PostgreSQL) |
| `uv run ruff check . && uv run ruff format .` | Линтер и форматирование |

## Демо-данные

`uv run easy2-server seed-demo` добавляет группы 333 и 334 со студентами и оценками. Если аккаунта преподавателя ещё нет, команда создаёт демо-аккаунт: логин `demo`, пароль `demo-pass-123`. Только для разработки: на рабочем компьютере преподавателя аккаунт создаётся через кабинет при первом запуске.

## Кабинет преподавателя

Если собран `teacher-web` (`npm run build` → `teacher-web/dist`), сервер сам раздаёт кабинет на http://localhost:8000. При разработке фронтенда запускайте `npm run dev` в `teacher-web`: Vite проксирует `/api` на этот сервер.
