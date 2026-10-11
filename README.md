# Easy2

Платформа для тестирования студентов и проведения лабораторных работ, что-то вроде Moodle для одной аудитории.

**Авторы:** Piminov M.A. 333gr · Parshikov R.E. 333gr

## Состав

| Компонент | Технологии | Статус |
|---|---|---|
| Сервер (`backend/`) | FastAPI, PostgreSQL, SQLAlchemy, Alembic | планируется |
| Веб-кабинет преподавателя (`teacher-web/`) | React, TypeScript, Vite, Tailwind, shadcn/ui | планируется |
| Приложение студента (`student-app/`) | PySide6 (Qt for Python), античит под Windows | планируется |
| Старая версия (`Исходный код + сборка/`) | customtkinter, Flask | работает, будет перенесена в `legacy/` |

План разработки: [docs/PLAN.md](docs/PLAN.md).

## Как ведём разработку

- `main` — стабильная ветка.
- Каждая новая фича делается в своей ветке (`feature/...`, `fix/...`, `chore/...`).
- В `main` изменения попадают через Pull Request с описанием.
