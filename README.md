# Heimdall

Платформа для занятий по **радиосвязи**: тесты без списывания, лабораторные с автоматической проверкой и журнал оценок. Работает в локальной сети аудитории.

> **Почему Heimdall.** Хеймдалль — страж богов в скандинавской мифологии. Он слышит, как растёт трава (приём), трубит в рог Гьяллархорн, который слышно во всех девяти мирах (передача), видит всё днём и ночью (контроль на тестах) и, по «Песни о Риге», учил людей рунам (учёба). Логотип — руна ᚺ («H» старшего футарка) с антенной и радиоволнами.

**Авторы:** Piminov M.A. 333gr · Parshikov R.E. 333gr · Ostrikov V.A. 333gr

## Состав

| Компонент | Технологии | Статус |
|---|---|---|
| Сервер (`backend/`) | FastAPI, PostgreSQL, SQLAlchemy, Alembic | вход, группы, студенты, оценки |
| Веб-кабинет преподавателя (`teacher-web/`) | React, TypeScript, Vite, Tailwind | группы, студенты, оценки |
| Приложение студента (`student-app/`) | PySide6 (Qt for Python) | тесты, оценки, дисциплины СКРРСС и СКРС (станция — заготовка); Windows |
| Старая версия Easy2 (`legacy/`) | customtkinter, Flask | архив |

План разработки и принятые решения: [docs/PLAN.md](docs/PLAN.md).

## Как это выглядит

<img src="docs/logo.svg" width="64" alt="Логотип Heimdall" />

| Heimdall Server (программа преподавателя) | Вход в кабинет |
|---|---|
| ![Heimdall Server](docs/screenshots/launcher.png) | ![Вход](docs/screenshots/login.jpg) |

| Главная | Группа: студенты и скрытые коды (тёмная тема) |
|---|---|
| ![Главная](docs/screenshots/dashboard.jpg) | ![Группа](docs/screenshots/group.jpg) |

| О платформе: почему Heimdall | Карточки с кодами для печати |
|---|---|
| ![О платформе](docs/screenshots/about.jpg) | ![Печать кодов](docs/screenshots/print-codes.jpg) |

## Готовые программы

Сервер преподавателя и приложение курсанта одним exe каждое — в папке [release](release/README.md):
скопировать на компьютер и запустить, ничего не устанавливая.

## Запуск на занятии (Docker)

Нужен только Docker Desktop. Из папки проекта:

```bash
docker compose up -d
```

или двойной щелчок по `start-heimdall.bat`: он сам запустит Docker Desktop, поднимет сервер, откроет
кабинет и покажет адреса для студентов. Кабинет — http://localhost, студенты подключаются к адресу
компьютера преподавателя на порт 80 (кнопка «Найти автоматически» находит его сама). Образ
пересобирается при каждом запуске, после перезагрузки сервер поднимается сам вместе с Docker Desktop.

Чтобы к серверу подключались с других компьютеров, один раз разрешите входящие подключения в
брандмауэре Windows (PowerShell от имени администратора):

```powershell
New-NetFirewallRule -DisplayName "Heimdall Server (TCP 80)" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow -Profile Any
New-NetFirewallRule -DisplayName "Heimdall discovery (UDP 41333)" -Direction Inbound -Protocol UDP -LocalPort 41333 -Action Allow -Profile Any
```

## Быстрый старт (разработка)

Нужны Python 3.12+ с [uv](https://docs.astral.sh/uv/), Node.js 22+ и установленный PostgreSQL. Свой кластер БД сервер поднимает сам.

```bash
cd teacher-web && npm install && npm run build
cd ../backend && uv sync && uv run heimdall-server gui
```

Откроется окно «Heimdall Server», а кабинет — в браузере. Для разработки фронтенда с горячей перезагрузкой вместо `gui` запустите `uv run heimdall-server run`, а в `teacher-web` — `npm run dev`:

```bash
cd teacher-web && npm install && npm run dev
```

Тогда кабинет будет на http://localhost:5173. Демо-вход описан в [backend/README.md](backend/README.md).

## Как ведём разработку

- `main` — стабильная ветка.
- Каждая новая фича делается в своей ветке (`feature/...`, `fix/...`, `chore/...`).
- В `main` изменения попадают через Pull Request с описанием.
