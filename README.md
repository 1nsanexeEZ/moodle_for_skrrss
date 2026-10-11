# Easy2

Платформа для тестирования студентов и проведения лабораторных работ, что-то вроде Moodle для одной аудитории.

**Авторы:** Piminov M.A. 333gr · Parshikov R.E. 333gr

## Состав

| Компонент | Технологии | Статус |
|---|---|---|
| Сервер (`backend/`) | FastAPI, PostgreSQL, SQLAlchemy, Alembic | в работе |
| Веб-кабинет преподавателя (`teacher-web/`) | React, TypeScript, Vite, Tailwind | в работе |
| Приложение студента (`student-app/`) | PySide6 (Qt for Python), античит под Windows | планируется |
| Старая версия (`legacy/`) | customtkinter, Flask | архив |

План разработки и принятые решения: [docs/PLAN.md](docs/PLAN.md).

## Как ведём разработку

- `main` — стабильная ветка.
- Каждая новая фича делается в своей ветке (`feature/...`, `fix/...`, `chore/...`).
- В `main` изменения попадают через Pull Request с описанием.
