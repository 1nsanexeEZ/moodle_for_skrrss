# Easy2

Платформа для тестирования студентов и проведения лабораторных работ, что-то вроде Moodle для одной аудитории.

**Авторы:** Piminov M.A. 333gr · Parshikov R.E. 333gr

## Состав

| Компонент | Технологии | Статус |
|---|---|---|
| Сервер (`backend/`) | FastAPI, PostgreSQL, SQLAlchemy, Alembic | вход, группы, студенты, оценки |
| Веб-кабинет преподавателя (`teacher-web/`) | React, TypeScript, Vite, Tailwind | группы, студенты, оценки |
| Приложение студента (`student-app/`) | PySide6 (Qt for Python), античит под Windows | планируется |
| Старая версия (`legacy/`) | customtkinter, Flask | архив |

План разработки и принятые решения: [docs/PLAN.md](docs/PLAN.md).

## Быстрый старт (разработка)

Нужны Python 3.12+ с [uv](https://docs.astral.sh/uv/), Node.js 22+ и установленный PostgreSQL. Свой кластер БД сервер поднимает сам.

```bash
cd backend && uv sync && uv run easy2-server seed-demo && uv run easy2-server run
```

```bash
cd teacher-web && npm install && npm run dev
```

Кабинет откроется на http://localhost:5173, демо-вход описан в [backend/README.md](backend/README.md).

## Как ведём разработку

- `main` — стабильная ветка.
- Каждая новая фича делается в своей ветке (`feature/...`, `fix/...`, `chore/...`).
- В `main` изменения попадают через Pull Request с описанием.
