"""ПРЗ: план пары из нескольких РМ, тестирование по РМ, запуски РМ и смены мест.

Запуск РМ из ПРЗ создаётся обычной ручкой /labs/launches с `lesson_id`: схема модемов у каждого РМ
своя и собирается на странице схемы. Здесь — план, тесты, смены и сводка оценок.
"""

from collections.abc import Iterable
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from heimdall_server.api.common import teacher_required
from heimdall_server.api.deps import DbSession
from heimdall_server.models import (
    Attempt,
    Grade,
    Group,
    LabLaunch,
    LabPair,
    LabParticipant,
    PracticeLesson,
    Question,
    Student,
    Test,
    TestSession,
)
from heimdall_server.schemas.lessons import (
    LessonBrief,
    LessonCreate,
    LessonLaunchOut,
    LessonOut,
    LessonRmOut,
    LessonRoundOut,
    LessonRoundRmOut,
    LessonSeatOut,
    LessonStudentOut,
    LessonTestSessionOut,
    LessonTestsIn,
    LessonUpdate,
)
from heimdall_server.services.admission import FINISHED_STATUSES, PASSING_GRADE, admission_tests
from heimdall_server.services.attempts import close_test_session
from heimdall_server.services.hint_modes import hint_mode_of
from heimdall_server.services.lab_catalog import LABS_BY_KEY
from heimdall_server.services.lab_progress import suggested_grade
from heimdall_server.services.lessons import normalized, rotate, seating_error, short_title
from heimdall_server.services.students import by_full_name

router = APIRouter(prefix="/lessons", tags=["Практические занятия"], dependencies=teacher_required)

LESSON_NOT_FOUND = "Практическое занятие не найдено"
# Попытка с оценкой: сдана, вышло время или аннулирована (оценка 2).
DONE_STATUSES = (*FINISHED_STATUSES, "annulled")


def _title(lab_key: str) -> str:
    lab = LABS_BY_KEY.get(lab_key)
    return lab.title if lab else lab_key


async def _get_lesson(db: DbSession, lesson_id: int, *, lock: bool = False) -> PracticeLesson:
    lesson = await db.get(PracticeLesson, lesson_id, with_for_update=lock)
    if lesson is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LESSON_NOT_FOUND)
    return lesson


def _require_active(lesson: PracticeLesson) -> None:
    if lesson.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Практическое занятие уже завершено")


async def _check_seating(
    db: DbSession, group_id: int, seating: dict[str, list[int]], lab_keys: list[str]
) -> None:
    if error := seating_error(seating, lab_keys):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, error)
    ids = {student_id for ids in seating.values() for student_id in ids}
    found = await db.scalar(
        select(func.count(Student.id)).where(Student.id.in_(ids), Student.group_id == group_id)
    )
    if found != len(ids):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Рассаживать можно только обучающихся группы этого занятия"
        )


async def _check_tests(db: DbSession, test_ids: dict[str, int], lab_keys: list[str]) -> None:
    if set(test_ids) - set(lab_keys):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Тест назначен РМ, которого нет в практическом занятии"
        )
    if not test_ids:
        return
    found = await db.scalar(select(func.count(Test.id)).where(Test.id.in_(set(test_ids.values()))))
    if found != len(set(test_ids.values())):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Тест не найден")


async def _load(db: DbSession, lesson_id: int) -> LessonOut:
    lesson = await db.scalar(
        select(PracticeLesson)
        .options(selectinload(PracticeLesson.group))
        .where(PracticeLesson.id == lesson_id)
    )
    if lesson is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LESSON_NOT_FOUND)
    students = list(
        await db.scalars(
            select(Student).where(Student.group_id == lesson.group_id).order_by(*by_full_name())
        )
    )
    names = {student.id: student.full_name for student in students}
    tests = {
        test.id: test
        for test in await db.scalars(select(Test).where(Test.id.in_(set(lesson.test_ids.values()))))
    }

    sessions = list(
        await db.scalars(
            select(TestSession).where(TestSession.lesson_id == lesson.id).order_by(TestSession.id)
        )
    )
    attempts = {
        (attempt.session_id, attempt.student_id): attempt
        for attempt in await db.scalars(
            select(Attempt).where(Attempt.session_id.in_([session.id for session in sessions]))
        )
    }
    launches = list(
        await db.scalars(
            select(LabLaunch).where(LabLaunch.lesson_id == lesson.id).order_by(LabLaunch.id)
        )
    )
    # Последний запуск РМ в смене: если преподаватель перезапускал, показываем свежий.
    launch_of = {(launch.lesson_round, launch.lab_key): launch for launch in launches}
    launch_ids = [launch.id for launch in launches]
    lab_grades = {
        (grade.source_id, grade.student_id): grade.value
        for grade in await db.scalars(
            select(Grade).where(Grade.source_type == "lab", Grade.source_id.in_(launch_ids))
        )
    }
    best = {
        (launch_id, student_id): percent
        for launch_id, student_id, percent in await db.execute(
            select(LabPair.launch_id, LabParticipant.student_id, LabParticipant.best_percent)
            .join(LabPair, LabPair.id == LabParticipant.pair_id)
            .where(LabPair.launch_id.in_(launch_ids))
        )
    }

    def test_session(number: int, lab_key: str, seated: list[int]) -> TestSession | None:
        test_id = lesson.test_ids.get(lab_key)
        candidates = [
            session
            for session in sessions
            if session.lesson_round == number
            and session.test_id == test_id
            and set(session.student_ids or []) & set(seated)
        ]
        return candidates[-1] if candidates else None

    rounds = []
    for number, seating in enumerate(lesson.rounds, start=1):
        rms = []
        for lab_key in lesson.lab_keys:
            seated = list(seating.get(lab_key, []))
            session = test_session(number, lab_key, seated)
            launch = launch_of.get((number, lab_key))
            seats = []
            for student_id in seated:
                attempt = attempts.get((session.id, student_id)) if session else None
                finished = attempt is not None and attempt.status in DONE_STATUSES
                percent = best.get((launch.id, student_id)) if launch else None
                seats.append(
                    LessonSeatOut(
                        student_id=student_id,
                        full_name=names.get(student_id, "Обучающийся удалён"),
                        test_grade=attempt.grade if finished and attempt else None,
                        test_status=attempt.status if attempt else None,
                        admitted=(
                            (attempt.grade or 0) >= PASSING_GRADE if finished and attempt else None
                        ),
                        lab_grade=lab_grades.get((launch.id, student_id)) if launch else None,
                        suggested_grade=suggested_grade(percent) if percent is not None else None,
                        best_percent=percent,
                    )
                )
            rms.append(
                LessonRoundRmOut(
                    lab_key=lab_key,  # type: ignore[arg-type]
                    students=seats,
                    test_session=(
                        LessonTestSessionOut(
                            id=session.id,
                            status=session.status,  # type: ignore[arg-type]
                            finished=sum(seat.test_grade is not None for seat in seats),
                            total=len(session.student_ids or []),
                        )
                        if session
                        else None
                    ),
                    launch=(
                        LessonLaunchOut(
                            id=launch.id,
                            status=launch.status,  # type: ignore[arg-type]
                            hint_mode=hint_mode_of(launch.hint_mode),
                        )
                        if launch
                        else None
                    ),
                )
            )
        rounds.append(LessonRoundOut(number=number, rms=rms))

    return LessonOut(
        id=lesson.id,
        group_id=lesson.group_id,
        group_name=lesson.group.name,
        status=lesson.status,  # type: ignore[arg-type]
        hint_mode=hint_mode_of(lesson.hint_mode),
        started_at=lesson.started_at,
        ended_at=lesson.ended_at,
        current_round=lesson.current_round,
        rms=[
            LessonRmOut(
                lab_key=lab_key,  # type: ignore[arg-type]
                title=_title(lab_key),
                short_title=short_title(_title(lab_key)),
                test_id=lesson.test_ids.get(lab_key),
                test_title=(
                    tests[lesson.test_ids[lab_key]].title
                    if lesson.test_ids.get(lab_key) in tests
                    else None
                ),
            )
            for lab_key in lesson.lab_keys
        ],
        rounds=rounds,
        group_students=[
            LessonStudentOut(id=student.id, full_name=student.full_name) for student in students
        ],
    )


@router.get("", response_model=list[LessonBrief])
async def list_lessons(db: DbSession) -> list[LessonBrief]:
    lessons = await db.scalars(
        select(PracticeLesson)
        .options(selectinload(PracticeLesson.group))
        .order_by(PracticeLesson.started_at.desc(), PracticeLesson.id.desc())
        .limit(100)
    )
    return [
        LessonBrief(
            id=lesson.id,
            group_id=lesson.group_id,
            group_name=lesson.group.name,
            status=lesson.status,  # type: ignore[arg-type]
            hint_mode=hint_mode_of(lesson.hint_mode),
            started_at=lesson.started_at,
            ended_at=lesson.ended_at,
            current_round=lesson.current_round,
            rm_titles=[short_title(_title(key)) for key in lesson.lab_keys],
            student_count=len({sid for ids in lesson.rounds[0].values() for sid in ids}),
        )
        for lesson in lessons
    ]


async def _admission_test_ids(db: DbSession, lab_keys: list[str]) -> dict[str, int]:
    """Тест-допуск каждого РМ: опубликованный, если есть. Перед РМ обучающийся пишет его допуск."""
    result = {}
    for key in lab_keys:
        tests = await admission_tests(db, key)
        test = next((t for t in tests if t.status == "published"), tests[0] if tests else None)
        if test is not None:
            result[key] = test.id
    return result


@router.post("", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def create_lesson(body: LessonCreate, db: DbSession) -> LessonOut:
    if await db.get(Group, body.group_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Группа не найдена")
    lab_keys: list[str] = list(body.lab_keys)
    for key in lab_keys:
        lab = LABS_BY_KEY.get(key)
        if lab is None or lab.integration_status == "planned":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "РМ нельзя запустить")
    seating: dict[str, list[int]] = dict(body.seating)  # type: ignore[arg-type]
    test_ids: dict[str, int] = (
        dict(body.test_ids)  # type: ignore[arg-type]
        if body.test_ids is not None
        else await _admission_test_ids(db, lab_keys)
    )
    await _check_seating(db, body.group_id, seating, lab_keys)
    await _check_tests(db, test_ids, lab_keys)
    lesson = PracticeLesson(
        group_id=body.group_id,
        status="active",
        hint_mode=body.hint_mode,
        lab_keys=lab_keys,
        test_ids=test_ids,
        rounds=[normalized(seating, lab_keys)],
        started_at=datetime.now(UTC),
        ended_at=None,
    )
    db.add(lesson)
    await db.commit()
    return await _load(db, lesson.id)


@router.get("/{lesson_id}", response_model=LessonOut)
async def get_lesson(lesson_id: int, db: DbSession) -> LessonOut:
    return await _load(db, lesson_id)


async def _round_started(db: DbSession, lesson: PracticeLesson) -> bool:
    """В текущей смене уже запускали тест или РМ."""
    for model in (TestSession, LabLaunch):
        found = await db.scalar(
            select(model.id)
            .where(model.lesson_id == lesson.id, model.lesson_round == lesson.current_round)
            .limit(1)
        )
        if found is not None:
            return True
    return False


@router.patch("/{lesson_id}", response_model=LessonOut)
async def update_lesson(lesson_id: int, body: LessonUpdate, db: DbSession) -> LessonOut:
    lesson = await _get_lesson(db, lesson_id, lock=True)
    _require_active(lesson)
    if body.hint_mode is not None:
        lesson.hint_mode = body.hint_mode
    if body.test_ids is not None:
        test_ids: dict[str, int] = dict(body.test_ids)  # type: ignore[arg-type]
        await _check_tests(db, test_ids, lesson.lab_keys)
        lesson.test_ids = test_ids
    if body.seating is not None:
        if await _round_started(db, lesson):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "В этой смене уже запускали тест или РМ: рассадку можно поменять в следующей",
            )
        seating: dict[str, list[int]] = dict(body.seating)  # type: ignore[arg-type]
        await _check_seating(db, lesson.group_id, seating, lesson.lab_keys)
        lesson.rounds = [*lesson.rounds[:-1], normalized(seating, lesson.lab_keys)]
    await db.commit()
    return await _load(db, lesson_id)


@router.post("/{lesson_id}/tests", response_model=LessonOut)
async def start_tests(lesson_id: int, body: LessonTestsIn, db: DbSession) -> LessonOut:
    """Тестирование по РМ: каждому обучающемуся — тест его РМ в текущей смене.

    РМ, где тест этой смены уже запущен, пропускаются: повторное нажатие ничего не дублирует.
    """
    lesson = await _get_lesson(db, lesson_id, lock=True)
    _require_active(lesson)
    seating = lesson.rounds[-1]
    wanted = list(body.lab_keys) or list(lesson.lab_keys)
    started = {
        (session.test_id, student_id)
        for session in await db.scalars(
            select(TestSession).where(
                TestSession.lesson_id == lesson.id,
                TestSession.lesson_round == lesson.current_round,
            )
        )
        for student_id in session.student_ids or []
    }
    created = 0
    for lab_key in lesson.lab_keys:
        test_id = lesson.test_ids.get(lab_key)
        students = seating.get(lab_key, [])
        if lab_key not in wanted or test_id is None or not students:
            continue
        if any((test_id, student_id) in started for student_id in students):
            continue
        test = await db.get(Test, test_id)
        if test is None or test.status != "published":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Тест по {short_title(_title(lab_key))} не опубликован",
            )
        if not await db.scalar(select(func.count()).where(Question.test_id == test.id)):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"В тесте по {short_title(_title(lab_key))} нет вопросов",
            )
        db.add(
            TestSession(
                test_id=test_id,
                group_id=lesson.group_id,
                status="open",
                starts_at=datetime.now(UTC),
                student_ids=list(students),
                lesson_id=lesson.id,
                lesson_round=lesson.current_round,
            )
        )
        created += 1
    if not created:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Тестирование этой смены уже запущено или тесты по РМ не выбраны",
        )
    await db.commit()
    return await _load(db, lesson_id)


async def _close_round(db: DbSession, lesson: PracticeLesson, rounds: Iterable[int]) -> None:
    """Завершить идущие тесты и РМ смен: незаконченные попытки получают оценку."""
    numbers = list(rounds)
    sessions = await db.scalars(
        select(TestSession)
        .options(selectinload(TestSession.test))
        .where(
            TestSession.lesson_id == lesson.id,
            TestSession.lesson_round.in_(numbers),
            TestSession.status == "open",
        )
    )
    for session in sessions:
        await close_test_session(db, session, session.test)
    now = datetime.now(UTC)
    launches = await db.scalars(
        select(LabLaunch).where(
            LabLaunch.lesson_id == lesson.id,
            LabLaunch.lesson_round.in_(numbers),
            LabLaunch.status == "active",
        )
    )
    for launch in launches:
        launch.status = "completed"
        launch.ended_at = now


@router.post("/{lesson_id}/rotate", response_model=LessonOut)
async def next_round(lesson_id: int, db: DbSession) -> LessonOut:
    """Следующая смена: идущие тесты и РМ текущей смены завершаются, обучающиеся пересаживаются на
    следующее РМ по кругу. Оценки за прошлую смену можно ставить и после."""
    lesson = await _get_lesson(db, lesson_id, lock=True)
    _require_active(lesson)
    await _close_round(db, lesson, [lesson.current_round])
    lesson.rounds = [*lesson.rounds, rotate(lesson.rounds[-1], lesson.lab_keys)]
    await db.commit()
    return await _load(db, lesson_id)


@router.post("/{lesson_id}/close", response_model=LessonOut)
async def close_lesson(lesson_id: int, db: DbSession) -> LessonOut:
    lesson = await _get_lesson(db, lesson_id, lock=True)
    _require_active(lesson)
    await _close_round(db, lesson, range(1, lesson.current_round + 1))
    lesson.status = "completed"
    lesson.ended_at = datetime.now(UTC)
    await db.commit()
    return await _load(db, lesson_id)


@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(lesson_id: int, db: DbSession) -> None:
    """Удалить план ПРЗ. Тесты и запуски РМ с оценками остаются, только без ссылки на ПРЗ."""
    lesson = await _get_lesson(db, lesson_id, lock=True)
    if lesson.status == "active":
        await _close_round(db, lesson, range(1, lesson.current_round + 1))
    await db.delete(lesson)
    await db.commit()
