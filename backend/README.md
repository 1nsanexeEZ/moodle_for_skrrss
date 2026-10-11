# Heimdall — сервер

FastAPI + PostgreSQL. Авторы: Piminov M.A. 333gr, Parshikov R.E. 333gr.

## Программа преподавателя (лаунчер)

```bash
uv run heimdall-server gui
```

Окно «Heimdall Server» делает всё, что нужно на паре:
1. поднимает встроенный PostgreSQL и применяет миграции;
2. запускает сервер (если порт 8000 занят, берёт следующий свободный);
3. сам открывает кабинет в браузере;
4. показывает адрес для студентов, выбирая сеть аудитории, а не VPN или виртуальные адаптеры;
5. отвечает приложениям студентов на UDP-автопоиск (порт 41333).

Крестик сворачивает окно в трей, сервер при этом продолжает работать. Кнопка «Остановить сервер и выйти» останавливает и API, и БД. Повторный запуск программы показывает уже открытое окно, второй сервер не поднимается. Журнал пишется в `<папка данных>/logs/server.log`.

## Запуск для разработки

Нужны [uv](https://docs.astral.sh/uv/) и установленный PostgreSQL. Сервер сам находит его бинарники в `C:\Program Files\PostgreSQL\*\bin` (или в папке из `HEIMDALL_PG_BIN_DIR`), поднимает собственный кластер в `backend/.data/pgdata` на порту 25432 и применяет миграции.

```bash
uv sync
uv run heimdall-server run --reload
```

API: http://localhost:8000/api, документация: http://localhost:8000/api/docs.

Чтобы работать с внешней БД вместо встроенной, задайте `HEIMDALL_DATABASE_URL` (см. `.env.example`).

## Команды

| Команда | Что делает |
|---|---|
| `uv run heimdall-server gui` | Окно сервера для преподавателя (лаунчер) |
| `uv run heimdall-server run [--reload]` | БД + миграции + API в консоли |
| `uv run heimdall-server migrate` | Только применить миграции |
| `uv run heimdall-server db start\|stop\|status\|url` | Управление встроенным PostgreSQL |
| `uv run heimdall-server reset-password` | Сбросить пароль преподавателя |
| `uv run heimdall-server seed-demo` | Демо-данные: группы 333 и 334 со студентами и оценками |
| `uv run heimdall-server openapi -o file.json` | Схема OpenAPI (для генерации типов фронтенда) |
| `uv run alembic revision --autogenerate -m "..."` | Новая миграция |
| `uv run pytest` | Тесты (поднимают временный PostgreSQL) |
| `uv run ruff check . && uv run ruff format .` | Линтер и форматирование |

## Демо-данные

`uv run heimdall-server seed-demo` добавляет группы 333 и 334 со студентами и оценками. Если аккаунта преподавателя ещё нет, команда создаёт демо-аккаунт: логин `demo`, пароль `demo-pass-123`. Только для разработки: на рабочем компьютере преподавателя аккаунт создаётся через кабинет при первом запуске.

## Кабинет преподавателя

Если собран `teacher-web` (`npm run build` → `teacher-web/dist`), сервер сам раздаёт кабинет на http://localhost:8000. При разработке фронтенда запускайте `npm run dev` в `teacher-web`: Vite проксирует `/api` на этот сервер.
