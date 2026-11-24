"""Допуск, сданный на практическом занятии, виден при запуске РМ из этого занятия."""

from fastapi import FastAPI
from httpx import AsyncClient

from tests.test_labs import _make_group, _student_headers
from tests.test_lessons import RMS

QUIZ = {
    "title": "Допуск к РМ № 2",
    "description": "",
    "time_limit_sec": 600,
    "shuffle_questions": False,
    "shuffle_options": False,
    "show_result_to_student": True,
    "thresholds": {"five": 90, "four": 75, "three": 60},
    "lab_key": "rm2",
    "status": "published",
    "questions": [
        {
            "type": "single",
            "text": "Сколько модемов в группе РМ № 2?",
            "points": 1,
            "options": [
                {"text": "Четыре", "is_correct": True},
                {"text": "Два", "is_correct": False},
            ],
        }
    ],
}


async def test_passed_lesson_admission_is_seen_by_lab_setup(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient
) -> None:
    group_id, students = await _make_group(app, 6)
    created = await teacher_client.post("/api/tests", json=QUIZ)
    assert created.status_code == 201, created.text
    assert created.json()["lab_key"] == "rm2"
    seating = {
        "r448tn-c-band": [students[0]["id"], students[1]["id"]],
        "rm2": [students[2]["id"], students[3]["id"]],
        "rm3": [students[4]["id"], students[5]["id"]],
    }
    response = await teacher_client.post(
        "/api/lessons",
        json={"group_id": group_id, "hint_mode": "training", "lab_keys": RMS, "seating": seating},
    )
    assert response.status_code == 201, response.text
    lesson = response.json()
    response = await teacher_client.post(f"/api/lessons/{lesson['id']}/tests", json={})
    assert response.status_code == 200, response.text
    session_id = response.json()["rounds"][0]["rms"][1]["test_session"]["id"]

    headers = await _student_headers(client, students[2])
    attempt = (
        await client.post(f"/api/student/sessions/{session_id}/attempt", headers=headers)
    ).json()
    question = attempt["questions"][0]
    correct = next(o["id"] for o in question["options"] if o["text"] == "Четыре")
    answered = await client.put(
        f"/api/student/attempts/{attempt['attempt_id']}/answers/{question['id']}",
        json={"selected_option_ids": [correct]},
        headers=headers,
    )
    assert answered.status_code == 200, answered.text
    submitted = await client.post(
        f"/api/student/attempts/{attempt['attempt_id']}/submit", headers=headers
    )
    assert submitted.json()["grade"] == 5, submitted.text

    lesson = (await teacher_client.get(f"/api/lessons/{lesson['id']}")).json()
    assert lesson["rounds"][0]["rms"][1]["students"][0]["admitted"] is True

    roster = (
        await teacher_client.get(f"/api/labs/groups/{group_id}/students", params={"lab_key": "rm2"})
    ).json()
    admitted = {s["id"]: s["admitted"] for s in roster}
    assert admitted[students[2]["id"]] is True
    assert admitted[students[3]["id"]] is False


async def test_lesson_test_counts_even_if_admission_moved_to_another_test(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient
) -> None:
    """Занятие писало старый допуск, а допуском РМ стал другой: сданный на занятии тоже засчитан."""
    group_id, students = await _make_group(app, 6)
    old = await teacher_client.post("/api/tests", json={**QUIZ, "lab_key": None})
    new = await teacher_client.post("/api/tests", json={**QUIZ, "title": "Новый допуск"})
    assert old.status_code == 201 and new.status_code == 201
    seating = {
        "r448tn-c-band": [students[0]["id"]],
        "rm2": [students[2]["id"], students[3]["id"]],
        "rm3": [students[4]["id"]],
    }
    lesson = (
        await teacher_client.post(
            "/api/lessons",
            json={
                "group_id": group_id,
                "hint_mode": "training",
                "lab_keys": RMS,
                "seating": seating,
                "test_ids": {"rm2": old.json()["id"]},
            },
        )
    ).json()
    started = await teacher_client.post(f"/api/lessons/{lesson['id']}/tests", json={})
    session_id = started.json()["rounds"][0]["rms"][1]["test_session"]["id"]
    headers = await _student_headers(client, students[2])
    attempt = (
        await client.post(f"/api/student/sessions/{session_id}/attempt", headers=headers)
    ).json()
    question = attempt["questions"][0]
    correct = next(o["id"] for o in question["options"] if o["text"] == "Четыре")
    await client.put(
        f"/api/student/attempts/{attempt['attempt_id']}/answers/{question['id']}",
        json={"selected_option_ids": [correct]},
        headers=headers,
    )
    await client.post(f"/api/student/attempts/{attempt['attempt_id']}/submit", headers=headers)

    url = f"/api/labs/groups/{group_id}/students"
    plain = (await teacher_client.get(url, params={"lab_key": "rm2"})).json()
    assert {s["id"]: s["admitted"] for s in plain}[students[2]["id"]] is False
    in_lesson = (
        await teacher_client.get(url, params={"lab_key": "rm2", "lesson_id": lesson["id"]})
    ).json()
    admitted = {s["id"]: s["admitted"] for s in in_lesson}
    assert admitted[students[2]["id"]] is True
    assert admitted[students[3]["id"]] is False
