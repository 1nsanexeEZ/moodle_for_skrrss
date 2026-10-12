# Heimdall — студент

Простой прототип клиентского приложения для студентов под текущий backend Heimdall.

## Что умеет

- подключается к серверу по URL вида `http://localhost:8000`;
- читает список групп через `/api/groups`;
- читает список студентов группы через `/api/groups/{group_id}/students`;
- проверяет код доступа студента с полем `code` из backend;
- показывает карточку студента и его оценки через `/api/students/{student_id}/grades`.

## Запуск

```bash
cd student-app
../backend/.venv/Scripts/python.exe main.py
```

## Демо

Сначала запустите backend:

```bash
cd backend
.venv\Scripts\python.exe -m uvicorn heimdall_server.main:app --reload
```

Или используйте CLI проекта:

```bash
cd backend
.venv\Scripts\python.exe -m heimdall_server.cli run --reload
```

Затем в приложении выберите группу и студента, введите код из списка и войдите.

## Ограничения

Это быстрый демонстрационный прототип, не полноценное студенческое приложение с тестами и античитом. Он служит для показа, как клиент будет работать с текущим backend.
