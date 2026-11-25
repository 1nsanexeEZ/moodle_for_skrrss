# Правила для агентов

## После любой работы — релиз до конца

Работа агента в этом репозитории считается законченной только после всех шагов ниже, без отдельного
вопроса пользователю:

1. **Проверки.** `ruff check` и `ruff format --check` в `backend/`. Тесты бэкенда (`pytest`) —
   на отдельном PostgreSQL, не на рабочей базе `heimdall-db-1`: тесты делают TRUNCATE всех таблиц.
   Красные проверки — не идти дальше, а чинить.
2. **Версия.** Поднять patch-версию платформы во всех местах сразу: `backend/heimdall_server/__init__.py`
   (`__version__` и `RELEASE_DATE`), `backend/pyproject.toml`, строка своего пакета в `backend/uv.lock`,
   `student-app/app/config.py` (`APP_VERSION`, `RELEASE_DATE`), `student-app/pyproject.toml`,
   `student-app/uv.lock`, `teacher-web/package.json`, `teacher-web/package-lock.json`,
   `teacher-web/src/lib/authors.ts`, строка версии в `release/README.md` (что нового). `uv lock` не
   запускать — меняется только строка version.
3. **Кабинет.** `npm run build` в `teacher-web/` — `dist` входит в exe сервера и в Docker-образ.
4. **Образ стенда.** Пересобрать Docker-образ сервера и перезапустить стенд:
   `docker build --network host` с прокси `http://127.0.0.1:2080` (build-arg `HTTP_PROXY`/`HTTPS_PROXY`)
   `-t heimdall-server:local .`, затем `docker compose up -d --no-build`. Проверить
   `http://localhost/api/health`.
5. **exe.** Пересобрать `release/HeimdallServer.exe` и `release/HeimdallStudent.exe` под Wine в образе
   `heimdall-winebuild:prepared` (сервер — `C:\py314`, приложение обучающегося — `C:\py312`;
   PostgreSQL для сборки берётся из `pgsql.zip` внутри текущего `HeimdallServer.exe`). Проверить, что в
   новых exe нужная версия и нужные изменения.
6. **GitHub.** Закоммитить изменения и exe в `main` (работа в ветке — слить в `main`) и отправить
   `main` в `origin`. До сборки exe сделать `git fetch` и слить новые коммиты `origin/main`: иначе
   push не пройдёт, а exe окажутся без чужих правок. Тег `vX.Y.Z` новой версии ставить и отправлять
   только после успешного push `main` — опубликованный тег не переставлять.

В конце коротко сообщить: новую версию, что проверено, что не проверено (запуск exe на настоящей
Windows 10 под Wine не проверить).
