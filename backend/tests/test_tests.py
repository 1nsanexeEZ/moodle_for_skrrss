"""Тесты, запуски для группы, прохождение студентом и серверная проверка."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select

from heimdall_server.models import Attempt, Grade, Group, IntegrityEvent, Student


async def _make_student(app, group_name: str = "333", code: str = "ABCD") -> dict:
    async with app.state.sessionmaker() as db:
        group = Group(name=group_name)
        db.add(group)
        await db.flush()
        student = Student(
            group_id=group.id,
            last_name="Иванов",
            first_name="Иван",
            middle_name="Иванович",
            code=code,
        )
        db.add(student)
        await db.commit()
        return {"group_id": group.id, "student_id": student.id, "code": code, "group": group_name}


TEST_BODY = {
    "title": "Основы радиосвязи",
    "description": "Короткий тест",
    "time_limit_sec": 1800,
    "shuffle_questions": False,
    "shuffle_options": False,
    "show_result_to_student": True,
    "thresholds": {"five": 90, "four": 75, "three": 60},
    "questions": [
        {
            "type": "single",
            "text": "Что измеряет КСВ?",
            "points": 1,
            "options": [
                {"text": "Согласование антенны", "is_correct": True},
                {"text": "Частоту сигнала", "is_correct": False},
            ],
        },
        {
            "type": "multiple",
            "text": "Выберите диапазоны КВ",
            "points": 1,
            "options": [
                {"text": "40 м", "is_correct": True},
                {"text": "20 м", "is_correct": True},
                {"text": "Инфракрасный", "is_correct": False},
            ],
        },
        {
            "type": "text",
            "text": "Как называется страж из мифологии?",
            "points": 1,
            "accepted_answers": ["Хеймдалль", "Heimdall"],
        },
        {
            "type": "number",
            "text": "Частота резонанса, МГц",
            "points": 1,
            "number_value": 14.1,
            "tolerance": 0.5,
            "tolerance_mode": "percent",
        },
    ],
}


async def _create_published_test(teacher_client: AsyncClient) -> dict:
    created = await teacher_client.post("/api/tests", json=TEST_BODY)
    assert created.status_code == 201, created.text
    test = created.json()
    body = {**TEST_BODY, "status": "published"}
    body["questions"] = [{k: v for k, v in q.items()} for q in TEST_BODY["questions"]]
    updated = await teacher_client.put(f"/api/tests/{test['id']}", json=body)
    assert updated.status_code == 200, updated.text
    return updated.json()


async def test_create_publishes_and_draft_returns_to_draft(teacher_client: AsyncClient) -> None:
    draft = await teacher_client.post("/api/tests", json=TEST_BODY)
    assert draft.status_code == 201, draft.text
    assert draft.json()["status"] == "draft"

    created = await teacher_client.post("/api/tests", json={**TEST_BODY, "status": "published"})
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "published"

    back = await teacher_client.put(
        f"/api/tests/{created.json()['id']}", json={**TEST_BODY, "status": "draft"}
    )
    assert back.status_code == 200, back.text
    assert back.json()["status"] == "draft"


async def test_test_validation_rejects_bad_questions(teacher_client: AsyncClient) -> None:
    bad = {**TEST_BODY, "questions": [{"type": "single", "text": "?", "options": []}]}
    response = await teacher_client.post("/api/tests", json=bad)
    assert response.status_code == 422


async def test_full_test_flow_grades_on_server(teacher_client: AsyncClient, app) -> None:
    info = await _make_student(app)
    test = await _create_published_test(teacher_client)

    launch = await teacher_client.post(
        "/api/tests/sessions", json={"test_id": test["id"], "group_id": info["group_id"]}
    )
    assert launch.status_code == 201, launch.text
    session_id = launch.json()["id"]

    login = await teacher_client.post(
        "/api/student/session",
        json={
            "group_name": info["group"],
            "full_name": "Иванов Иван Иванович",
            "code": info["code"],
        },
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    available = await teacher_client.get("/api/student/available", headers=headers)
    assert available.status_code == 200
    assert [t["session_id"] for t in available.json()] == [session_id]
    assert available.json()[0]["question_count"] == 4

    start = await teacher_client.post(
        f"/api/student/sessions/{session_id}/attempt", headers=headers
    )
    assert start.status_code == 200, start.text
    state = start.json()
    attempt_id = state["attempt_id"]
    questions = {q["type"]: q for q in state["questions"]}
    # Студент не должен видеть, какой вариант правильный.
    assert "is_correct" not in questions["single"]["options"][0]

    async def answer(qtype: str, payload: dict) -> None:
        q = questions[qtype]
        resp = await teacher_client.put(
            f"/api/student/attempts/{attempt_id}/answers/{q['id']}", json=payload, headers=headers
        )
        assert resp.status_code == 200, resp.text

    single = questions["single"]
    correct_single = next(o for o in single["options"] if o["text"] == "Согласование антенны")
    await answer("single", {"selected_option_ids": [correct_single["id"]]})

    multiple = questions["multiple"]
    correct_multi = [o["id"] for o in multiple["options"] if o["text"] in ("40 м", "20 м")]
    await answer("multiple", {"selected_option_ids": correct_multi})

    await answer("text", {"text_value": "  хеймдалль "})
    await answer("number", {"text_value": "14,05"})  # в пределах 0.5% от 14.1 (±0.0705)

    submit = await teacher_client.post(
        f"/api/student/attempts/{attempt_id}/submit", headers=headers
    )
    assert submit.status_code == 200, submit.text
    result = submit.json()
    assert result["status"] == "submitted"
    assert result["score"] == 4
    assert result["max_score"] == 4
    assert result["grade"] == 5

    # Оценка попала в журнал студента.
    grades = await teacher_client.get("/api/student/grades", headers=headers)
    assert any(g["source_type"] == "test" and g["value"] == 5 for g in grades.json())


async def test_integrity_event_locks_then_teacher_finishes(
    teacher_client: AsyncClient, app
) -> None:
    info = await _make_student(app)
    test = await _create_published_test(teacher_client)
    launch = await teacher_client.post(
        "/api/tests/sessions", json={"test_id": test["id"], "group_id": info["group_id"]}
    )
    session_id = launch.json()["id"]
    login = await teacher_client.post(
        "/api/student/session",
        json={
            "group_name": info["group"],
            "full_name": "Иванов Иван Иванович",
            "code": info["code"],
        },
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = await teacher_client.post(
        f"/api/student/sessions/{session_id}/attempt", headers=headers
    )
    attempt_id = start.json()["attempt_id"]

    event = await teacher_client.post(
        f"/api/student/attempts/{attempt_id}/events",
        json={"type": "focus_lost", "details": {"app": "Telegram"}},
        headers=headers,
    )
    assert event.status_code == 200
    assert event.json()["status"] == "locked"

    # Заблокированная попытка не принимает ответы и не сдаётся.
    blocked = await teacher_client.post(
        f"/api/student/attempts/{attempt_id}/submit", headers=headers
    )
    assert blocked.status_code == 409

    monitor = await teacher_client.get(f"/api/tests/sessions/{session_id}")
    assert monitor.status_code == 200
    brief = monitor.json()["attempts"][0]
    assert brief["status"] == "locked"
    assert brief["last_event"] == "focus_lost"

    finish = await teacher_client.post(f"/api/tests/attempts/{attempt_id}/finish")
    assert finish.status_code == 204

    state = await teacher_client.get(f"/api/student/attempts/{attempt_id}", headers=headers)
    assert state.json()["status"] == "annulled"
    assert state.json()["grade"] == 2

    async with app.state.sessionmaker() as db:
        events = list(await db.scalars(select(IntegrityEvent)))
        assert len(events) == 1
        annulled = list(await db.scalars(select(Grade).where(Grade.value == 2)))
        assert annulled and annulled[0].source_type == "test"


async def test_continue_after_lock_resumes(teacher_client: AsyncClient, app) -> None:
    info = await _make_student(app)
    test = await _create_published_test(teacher_client)
    launch = await teacher_client.post(
        "/api/tests/sessions", json={"test_id": test["id"], "group_id": info["group_id"]}
    )
    session_id = launch.json()["id"]
    login = await teacher_client.post(
        "/api/student/session",
        json={
            "group_name": info["group"],
            "full_name": "Иванов Иван Иванович",
            "code": info["code"],
        },
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = await teacher_client.post(
        f"/api/student/sessions/{session_id}/attempt", headers=headers
    )
    attempt_id = start.json()["attempt_id"]

    async def brief() -> dict:
        monitor = await teacher_client.get(f"/api/tests/sessions/{session_id}")
        assert monitor.status_code == 200
        return monitor.json()["attempts"][0]

    clean = await brief()
    assert clean["violations"] == 0
    assert clean["first_violation_at"] is None
    assert clean["question_count"] == 4

    for event_type in ("second_monitor", "minimized"):
        await teacher_client.post(
            f"/api/student/attempts/{attempt_id}/events",
            json={"type": event_type},
            headers=headers,
        )
    caught = await brief()
    assert caught["status"] == "locked"
    assert caught["violations"] == 2
    assert caught["first_violation_at"] is not None
    assert caught["last_event"] == "minimized"

    cont = await teacher_client.post(f"/api/tests/attempts/{attempt_id}/continue")
    assert cont.status_code == 204
    state = await teacher_client.get(f"/api/student/attempts/{attempt_id}", headers=headers)
    assert state.json()["status"] == "in_progress"

    # «Продолжить» снимает блокировку, но студент остаётся среди пытавшихся списать.
    resumed = await brief()
    assert resumed["status"] == "in_progress"
    assert resumed["violations"] == 2
    assert resumed["first_violation_at"] == caught["first_violation_at"]


async def test_continue_after_deadline_gives_a_grade(teacher_client: AsyncClient, app) -> None:
    """Время вышло, пока разбирали нарушение: «Продолжить» сдаёт попытку с оценкой."""
    info = await _make_student(app)
    test = await _create_published_test(teacher_client)
    launch = await teacher_client.post(
        "/api/tests/sessions", json={"test_id": test["id"], "group_id": info["group_id"]}
    )
    login = await teacher_client.post(
        "/api/student/session",
        json={
            "group_name": info["group"],
            "full_name": "Иванов Иван Иванович",
            "code": info["code"],
        },
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    start = await teacher_client.post(
        f"/api/student/sessions/{launch.json()['id']}/attempt", headers=headers
    )
    attempt_id = start.json()["attempt_id"]
    await teacher_client.post(
        f"/api/student/attempts/{attempt_id}/events", json={"type": "minimized"}, headers=headers
    )
    async with app.state.sessionmaker() as db:
        attempt = await db.get(Attempt, attempt_id)
        assert attempt is not None
        attempt.deadline_at = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()

    cont = await teacher_client.post(f"/api/tests/attempts/{attempt_id}/continue")
    assert cont.status_code == 204
    async with app.state.sessionmaker() as db:
        attempt = await db.get(Attempt, attempt_id)
        assert attempt is not None
        assert attempt.status == "timed_out" and attempt.grade == 2


async def test_cannot_launch_unpublished_test(teacher_client: AsyncClient, app) -> None:
    info = await _make_student(app)
    created = await teacher_client.post("/api/tests", json=TEST_BODY)
    draft_id = created.json()["id"]
    launch = await teacher_client.post(
        "/api/tests/sessions", json={"test_id": draft_id, "group_id": info["group_id"]}
    )
    assert launch.status_code == 400


async def test_student_tests_require_auth(teacher_client: AsyncClient) -> None:
    assert (await teacher_client.get("/api/student/available")).status_code == 401
