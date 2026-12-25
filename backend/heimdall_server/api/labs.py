from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from heimdall_server.api.common import teacher_required
from heimdall_server.api.deps import AppSettings, DbSession
from heimdall_server.config import Settings
from heimdall_server.disciplines import Discipline
from heimdall_server.models import (
    FrequencyPlan,
    Grade,
    Group,
    LabLaunch,
    LabModem,
    LabObservation,
    LabPair,
    LabPairModem,
    LabParticipant,
    PracticeLesson,
    Student,
)
from heimdall_server.schemas.labs import (
    AdmissionTestOut,
    FrequencyPlanCreate,
    FrequencyPlanCreated,
    FrequencyPlanOut,
    FrequencyPlanUpdate,
    LabCatalogEntryOut,
    LabCatalogItem,
    LabGradesIn,
    LabHintModeIn,
    LabLaunchCreate,
    LabLaunchOut,
    LabLayoutPairOut,
    LabLinkSettings,
    LabMemberOut,
    LabModemLayoutOut,
    LabModemPairIn,
    LabModemSlotIn,
    LabPairModemOut,
    LabPairOut,
    LabStudentOut,
    RadioStationStatus,
    RadioTransmission,
    Rm2PlanOut,
    Rm3PlanOut,
    UhpDeviceStatus,
)
from heimdall_server.services.admission import admission_tests, admitted_students
from heimdall_server.services.frequency_plans import (
    DEFAULT_PLAN,
    Plans,
    all_plans,
    parse_assignment,
    plan_edited,
    plans_of,
    with_plans,
)
from heimdall_server.services.hint_modes import hint_mode_of
from heimdall_server.services.lab_catalog import LAB_CATALOG, LABS_BY_KEY
from heimdall_server.services.lab_progress import (
    MODEM_LAB_KEYS,
    current_sequence,
    evaluate_pairs,
    grade_comment,
    launch_link,
    launch_solo,
    members_todo,
    suggested_grade,
)
from heimdall_server.services.lab_stages import (
    STATUS_EVENT_TYPES,
    StageInputs,
    is_fresh,
    pair_stage,
)
from heimdall_server.services.modem_groups import ModemEntry, suggest_groups
from heimdall_server.services.modem_poller import modem_base_url, modem_state
from heimdall_server.services.r448tn_progress import PairAssignment, pair_assignment
from heimdall_server.services.rm2_progress import ROLES as RM2_ROLES
from heimdall_server.services.rm2_progress import TOPOLOGY as RM2_TOPOLOGY
from heimdall_server.services.rm2_progress import (
    Rm2Assignment,
    group_assignment,
    seating_error,
)
from heimdall_server.services.rm3_progress import ROLES as RM3_ROLES
from heimdall_server.services.rm3_progress import TOPOLOGY as RM3_TOPOLOGY
from heimdall_server.services.rm3_progress import Rm3Assignment
from heimdall_server.services.rm3_progress import group_assignment as rm3_group_assignment
from heimdall_server.services.rm3_progress import seating_error as rm3_seating_error
from heimdall_server.services.scpc_progress import Link, PairProgress
from heimdall_server.services.students import by_full_name
from heimdall_server.uhp.models import UhpStatus

router = APIRouter(prefix="/labs", tags=["Рабочие места"], dependencies=teacher_required)


def _link_out(link: Link) -> LabLinkSettings:
    return LabLinkSettings(medium=link.medium, translation_khz=link.translation_khz)


def _pair_assignment(pair: LabPair, topology: str | None) -> PairAssignment | None:
    """Задание пары РМ № 1; у остальных занятий такого плана нет."""
    if topology != "r448tn" or pair.frequency_plan is None:
        return None
    return pair_assignment(pair.assignment)


def _rm2_assignment(pair: LabPair, topology: str | None) -> Rm2Assignment | None:
    """Задание группы РМ № 2; у остальных занятий его нет."""
    if topology != RM2_TOPOLOGY:
        return None
    return group_assignment(pair.assignment)


def _rm3_assignment(pair: LabPair, topology: str | None) -> Rm3Assignment | None:
    """Задание группы РМ № 3; у остальных занятий его нет. Группы, запущенные до хранения задания,
    идут по плану № 1 — эталону, по которому их и проверяли."""
    if topology != RM3_TOPOLOGY:
        return None
    return rm3_group_assignment(pair.assignment)


def _plan_edited(pair: LabPair, topology: str | None, plans: Plans) -> bool:
    """Преподаватель менял значения частотного плана пары."""
    assignment = (
        _rm2_assignment(pair, topology)
        or _rm3_assignment(pair, topology)
        or _pair_assignment(pair, topology)
    )
    return plan_edited(plans, pair.frequency_plan, assignment)


def _plans_out[Out: BaseModel](plans: Plans, out: type[Out]) -> list[Out]:
    return [
        out.model_validate({**values.model_dump(), "number": number})
        for number, values in plans.items()
    ]


def _plan_topology(lab_key: str) -> str:
    lab = LABS_BY_KEY.get(lab_key)
    if lab is None or not with_plans(lab.topology):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "У этого РМ нет частотных планов")
    return lab.topology  # type: ignore[return-value]


def _plan_values(topology: str, values: dict[str, Any]) -> dict[str, Any]:
    """Значения плана, проверенные по топологии РМ, как они хранятся в базе."""
    try:
        return parse_assignment(topology, values).model_dump(mode="json")
    except ValidationError as error:
        messages = "; ".join(
            str(item["msg"]).removeprefix("Value error, ") for item in error.errors()
        )
        raise HTTPException(status.HTTP_400_BAD_REQUEST, messages) from error


async def _custom_plan(db: DbSession, lab_key: str, number: int) -> FrequencyPlan:
    topology = _plan_topology(lab_key)
    if number == DEFAULT_PLAN:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "План № 1 по умолчанию менять нельзя")
    plan = await db.scalar(
        select(FrequencyPlan).where(
            FrequencyPlan.topology == topology, FrequencyPlan.number == number
        )
    )
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Частотный план не найден")
    return plan


@router.post(
    "/frequency-plans", response_model=FrequencyPlanCreated, status_code=status.HTTP_201_CREATED
)
async def create_frequency_plan(body: FrequencyPlanCreate, db: DbSession) -> FrequencyPlanCreated:
    """Новый частотный план РМ: следующий номер после последнего."""
    topology = _plan_topology(body.lab_key)
    values = _plan_values(topology, body.assignment)
    last = await db.scalar(
        select(func.max(FrequencyPlan.number)).where(FrequencyPlan.topology == topology)
    )
    number = max(last or DEFAULT_PLAN, DEFAULT_PLAN) + 1
    db.add(FrequencyPlan(topology=topology, number=number, assignment=values))
    await db.commit()
    return FrequencyPlanCreated(number=number)


@router.put("/frequency-plans/{lab_key}/{number}", status_code=status.HTTP_204_NO_CONTENT)
async def update_frequency_plan(
    lab_key: str, number: int, body: FrequencyPlanUpdate, db: DbSession
) -> Response:
    """Новые значения плана. Уже запущенные РМ не меняются: их задание хранится целиком."""
    plan = await _custom_plan(db, lab_key, number)
    plan.assignment = _plan_values(plan.topology, body.assignment)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/frequency-plans/{lab_key}/{number}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_frequency_plan(lab_key: str, number: int, db: DbSession) -> Response:
    plan = await _custom_plan(db, lab_key, number)
    await db.execute(delete(FrequencyPlan).where(FrequencyPlan.id == plan.id))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/catalog", response_model=list[LabCatalogEntryOut])
async def list_labs(
    db: DbSession, discipline: Discipline | None = None
) -> list[LabCatalogEntryOut]:
    entries = []
    plans = await all_plans(db)
    for lab in LAB_CATALOG:
        if discipline is not None and lab.discipline != discipline:
            continue
        tests = [
            AdmissionTestOut(id=test.id, title=test.title, status=test.status)  # type: ignore[arg-type]
            for test in await admission_tests(db, lab.key)
        ]
        rule = MODEM_ROLES.get(lab.topology or "")
        own = plans.get(lab.topology or "", {})
        entries.append(
            LabCatalogEntryOut(
                **lab.model_dump(),
                admission_tests=tests,
                frequency_plans=_plans_out(own, FrequencyPlanOut)
                if lab.topology == "r448tn"
                else [],
                rm2_plans=_plans_out(own, Rm2PlanOut) if lab.topology == RM2_TOPOLOGY else [],
                rm3_plans=_plans_out(own, Rm3PlanOut) if lab.topology == RM3_TOPOLOGY else [],
                modem_roles=rule[0] if rule else [],  # type: ignore[arg-type]
            )
        )
    return entries


@router.get("/groups/{group_id}/students", response_model=list[LabStudentOut])
async def list_group_students(
    group_id: int, db: DbSession, lab_key: str | None = None, lesson_id: int | None = None
) -> list[LabStudentOut]:
    """Студенты группы; с `lab_key` — ещё и сдан ли каждым тест-допуск к занятию.

    С `lesson_id` допуском считается и тест этого РМ, сданный на практическом занятии.
    """
    if await db.get(Group, group_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Группа не найдена")
    students = list(
        await db.scalars(
            select(Student).where(Student.group_id == group_id).order_by(*by_full_name())
        )
    )
    admitted: set[int] | None = None
    if lab_key is not None and await admission_tests(db, lab_key):
        lesson = await db.get(PracticeLesson, lesson_id) if lesson_id is not None else None
        admitted = await admitted_students(
            db, lab_key, (student.id for student in students), lesson
        )
    return [
        LabStudentOut(
            id=student.id,
            full_name=student.full_name,
            admitted=None if admitted is None else student.id in admitted,
        )
        for student in students
    ]


async def _check_admission(
    db: DbSession,
    lab: LabCatalogItem,
    student_ids: list[int],
    lesson: PracticeLesson | None = None,
) -> None:
    """На занятие назначают только студентов, сдавших тест-допуск (если он есть)."""
    tests = await admission_tests(db, lab.key)
    if not tests:
        return
    missing = set(student_ids) - await admitted_students(db, lab.key, student_ids, lesson)
    if not missing:
        return
    names = sorted(
        student.short_name
        for student in await db.scalars(select(Student).where(Student.id.in_(missing)))
    )
    titles = ", ".join(f"«{test.title}»" for test in tests)
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        f"Не сдан тест-допуск {titles}: {', '.join(names)}. "
        "К занятию допускаются студенты с оценкой 3 и выше.",
    )


def _pair_modems(pair: LabPair, settings: Settings, now: datetime) -> list[LabPairModemOut]:
    return [
        LabPairModemOut(
            position=slot.position,
            modem_id=slot.modem_id,
            title=slot.modem_title,
            address=slot.modem.address if slot.modem else None,
            web_url=modem_base_url(slot.modem.address) if slot.modem else None,
            state=modem_state(slot.modem, settings, now) if slot.modem else "unknown",
            student_id=slot.student_id,
            student_name=slot.student.full_name if slot.student else None,
            role=slot.role,  # type: ignore[arg-type]
            status=(
                UhpStatus.model_validate(slot.modem.status)
                if slot.modem and slot.modem.status
                else None
            ),
            device_name=slot.device_name,
        )
        for slot in sorted(pair.modems, key=lambda item: item.position)
    ]


async def _load_launch(db: DbSession, launch_id: int, settings: Settings) -> LabLaunchOut:
    launch = await db.scalar(
        select(LabLaunch)
        .options(
            selectinload(LabLaunch.group),
            selectinload(LabLaunch.pairs)
            .selectinload(LabPair.members)
            .selectinload(LabParticipant.student),
            selectinload(LabLaunch.pairs)
            .selectinload(LabPair.modems)
            .selectinload(LabPairModem.modem),
            selectinload(LabLaunch.pairs)
            .selectinload(LabPair.modems)
            .selectinload(LabPairModem.student),
        )
        .where(LabLaunch.id == launch_id)
    )
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск РМ не найден")
    counts = await db.execute(
        select(LabObservation.pair_id, func.count(LabObservation.id))
        .join(LabPair, LabPair.id == LabObservation.pair_id)
        .where(LabPair.launch_id == launch_id)
        .group_by(LabObservation.pair_id)
    )
    observations = dict(counts.all())

    # Последнее событие состояния каждого студента. Передачи сюда не входят.
    latest_statuses = (
        select(
            LabObservation.student_id.label("student_id"),
            LabObservation.payload.label("payload"),
            func.row_number()
            .over(
                partition_by=LabObservation.student_id,
                order_by=(LabObservation.created_at.desc(), LabObservation.id.desc()),
            )
            .label("position"),
            LabObservation.event_type.label("event_type"),
        )
        .join(LabPair, LabPair.id == LabObservation.pair_id)
        .where(
            LabPair.launch_id == launch_id,
            LabObservation.event_type.in_(sorted(STATUS_EVENT_TYPES)),
        )
        .subquery()
    )
    status_rows = await db.execute(
        select(
            latest_statuses.c.student_id,
            latest_statuses.c.payload,
            latest_statuses.c.event_type,
        ).where(latest_statuses.c.position == 1)
    )
    device_statuses: dict[int, UhpDeviceStatus | RadioStationStatus] = {}
    for student_id, payload, event_type in status_rows:
        if event_type == "uhp_status":
            device_statuses[student_id] = UhpDeviceStatus.model_validate(payload)
        elif event_type == "radio_state":
            device_statuses[student_id] = RadioStationStatus.model_validate(payload)

    # Последняя передача каждой пары.
    transmissions = (
        select(
            LabObservation.pair_id.label("pair_id"),
            LabObservation.payload.label("payload"),
            LabObservation.created_at.label("created_at"),
            func.row_number()
            .over(
                partition_by=LabObservation.pair_id,
                order_by=(LabObservation.created_at.desc(), LabObservation.id.desc()),
            )
            .label("position"),
        )
        .join(LabPair, LabPair.id == LabObservation.pair_id)
        .where(LabPair.launch_id == launch_id, LabObservation.event_type == "radio_tx")
        .subquery()
    )
    transmission_rows = await db.execute(
        select(
            transmissions.c.pair_id,
            transmissions.c.payload,
            transmissions.c.created_at,
        ).where(transmissions.c.position == 1)
    )
    last_transmissions = {
        pair_id: (created_at, RadioTransmission.model_validate(payload))
        for pair_id, payload, created_at in transmission_rows
    }

    now = datetime.now(UTC)
    lab = LABS_BY_KEY.get(launch.lab_key)
    if lab is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Это РМ больше не поддерживается")
    plans = await plans_of(db, lab.topology)
    inputs = StageInputs(
        device_statuses=device_statuses,
        last_transmissions=last_transmissions,
        now=now,
    )
    with_modems = lab.setup == "modems"
    grades = dict(
        (
            await db.execute(
                select(Grade.student_id, Grade.value).where(
                    Grade.source_type == "lab", Grade.source_id == launch.id
                )
            )
        ).all()
    )

    def pair_status(pair: LabPair) -> str:
        if pair.status == "completed" or (with_modems and pair.completed_at is not None):
            return "completed"
        if launch.status != "active":
            return "waiting"
        if with_modems:
            # Пара «на связи», когда сервер видит хотя бы один её модем.
            online = any(
                slot.modem is not None and modem_state(slot.modem, settings, now) == "online"
                for slot in pair.modems
            )
            return "monitoring" if online else "waiting"
        fresh = any(is_fresh(member.last_seen_at, now) for member in pair.members)
        return "monitoring" if fresh else "waiting"

    todo_by_pair = {
        pair.id: members_todo(pair, lab.topology) if with_modems else {} for pair in launch.pairs
    }

    return LabLaunchOut(
        id=launch.id,
        lab_key=launch.lab_key,  # type: ignore[arg-type]
        lab_title=lab.title,
        discipline=launch.discipline,  # type: ignore[arg-type]
        group_id=launch.group_id,
        group_name=launch.group.name,
        status=launch.status,  # type: ignore[arg-type]
        started_at=launch.started_at,
        ended_at=launch.ended_at,
        setup=lab.setup,
        solo=launch_solo(launch),
        link=_link_out(launch_link(launch)) if with_modems else None,
        hint_mode=hint_mode_of(launch.hint_mode),
        lesson_id=launch.lesson_id,
        lesson_round=launch.lesson_round,
        pairs=[
            LabPairOut(
                id=pair.id,
                position=pair.position,
                status=pair_status(pair),  # type: ignore[arg-type]
                stage=pair.stage if with_modems else pair_stage(launch.discipline, pair, inputs),
                last_report_at=pair.last_report_at,
                observation_count=observations.get(pair.id, 0),
                frequency_plan=pair.frequency_plan,
                assignment=_pair_assignment(pair, lab.topology),
                rm2_assignment=_rm2_assignment(pair, lab.topology),
                rm3_assignment=_rm3_assignment(pair, lab.topology),
                plan_edited=_plan_edited(pair, lab.topology, plans),
                members=[
                    LabMemberOut(
                        student_id=member.student_id,
                        full_name=member.student.full_name,
                        last_seen_at=member.last_seen_at,
                        is_online=launch.status == "active" and is_fresh(member.last_seen_at, now),
                        device_status=device_statuses.get(member.student_id),
                        grade=grades.get(member.student_id),
                        progress_percent=member.progress_percent,
                        best_percent=member.best_percent,
                        suggested_grade=(
                            suggested_grade(member.best_percent) if with_modems else None
                        ),
                        todo=todo_by_pair[pair.id].get(member.student_id, []),
                    )
                    for member in sorted(pair.members, key=lambda item: item.student_id)
                ],
                modems=_pair_modems(pair, settings, now) if with_modems else [],
                progress_percent=pair.progress_percent,
                best_percent=pair.best_percent,
                start_percent=pair.start_percent,
                completed_at=pair.completed_at,
                progress=PairProgress.model_validate(pair.progress) if pair.progress else None,
                suggested_grade=suggested_grade(pair.best_percent) if with_modems else None,
            )
            for pair in sorted(launch.pairs, key=lambda item: item.position)
        ],
    )


async def _check_students(db: DbSession, group: Group, student_ids: list[int]) -> None:
    """Студенты из выбранной группы и не заняты в другой идущей лабораторной."""
    found = list(
        await db.scalars(
            select(Student.id)
            .where(Student.id.in_(student_ids), Student.group_id == group.id)
            .order_by(Student.id)
            .with_for_update()
        )
    )
    if len(found) != len(set(student_ids)):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Все участники пар должны быть студентами выбранной группы",
        )
    active_student = await db.scalar(
        select(LabParticipant.id)
        .join(LabPair, LabPair.id == LabParticipant.pair_id)
        .join(LabLaunch, LabLaunch.id == LabPair.launch_id)
        .where(
            LabParticipant.student_id.in_(student_ids),
            LabLaunch.status == "active",
        )
        .limit(1)
    )
    if active_student is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Один из выбранных студентов уже работает на другом идущем РМ",
        )


def _student_pairs(body: LabLaunchCreate, team_size: int) -> list[LabPair]:
    if not body.pairs:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Сформируйте пары студентов")
    if any(len(pair.student_ids) != team_size for pair in body.pairs):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Для этого занятия в каждой паре должно быть участников: {team_size}",
        )
    return [
        LabPair(
            position=position,
            status="waiting",
            stage="waiting_for_client",
            last_report_at=None,
            members=[
                LabParticipant(student_id=student_id, last_seen_at=None)
                for student_id in pair.student_ids
            ],
        )
        for position, pair in enumerate(body.pairs, start=1)
    ]


# Роли модемов в паре по топологии, по местам в паре: какие должны быть в каждой паре и что сказать,
# если не те. Кабинет берёт их из каталога (modem_roles).
MODEM_ROLES: dict[str, tuple[list[str], str]] = {
    "dama": (
        ["hub", "station"],
        "В каждой паре DAMA один модем — центр (DAMA hub), другой — станция",
    ),
    "r448tn": (
        ["station1", "station2"],
        "В каждой паре РМ № 1 один модем — станция № 1, другой — станция № 2",
    ),
    RM2_TOPOLOGY: (
        [role.key for role in RM2_ROLES],
        "В группе РМ № 2 у каждого модема своя роль: "
        + ", ".join(role.title for role in RM2_ROLES),
    ),
    RM3_TOPOLOGY: (
        [role.key for role in RM3_ROLES],
        "В группе РМ № 3 у каждого модема своя роль: "
        + ", ".join(role.title for role in RM3_ROLES),
    ),
}


async def _modem_pairs(db: DbSession, body: LabLaunchCreate, lab: LabCatalogItem) -> list[LabPair]:
    if not body.modem_pairs:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Соедините студентов с модемами и модемы в пары"
        )
    if not body.solo and any(len(pair.modems) != lab.team_size for pair in body.modem_pairs):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Для этого занятия в каждой паре должно быть модемов: {lab.team_size}",
        )
    # Роли выбирает преподаватель только там, где они есть; у остальных топологий они не хранятся.
    rule = MODEM_ROLES.get(lab.topology or "")
    with_roles = rule is not None
    if body.solo:
        slot = body.modem_pairs[0].modems[0]
        if rule is None or slot.role not in rule[0]:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Выберите роль модема для этого РМ")
    elif rule is not None and any(
        sorted(str(slot.role) for slot in pair.modems) != sorted(rule[0])
        for pair in body.modem_pairs
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, rule[1])
    modem_ids = [slot.modem_id for pair in body.modem_pairs for slot in pair.modems]
    modems = {
        modem.id: modem
        for modem in await db.scalars(
            select(LabModem)
            .where(LabModem.id.in_(modem_ids))
            .order_by(LabModem.id)
            .with_for_update()
        )
    }
    if len(modems) != len(modem_ids):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Модем не найден в справочнике")
    busy = await db.scalar(
        select(LabPairModem.modem_title)
        .join(LabPair, LabPair.id == LabPairModem.pair_id)
        .join(LabLaunch, LabLaunch.id == LabPair.launch_id)
        .where(LabPairModem.modem_id.in_(modem_ids), LabLaunch.status == "active")
        .limit(1)
    )
    if busy is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Модем «{busy}» уже занят на другом идущем РМ"
        )
    seating_rule = {RM2_TOPOLOGY: seating_error, RM3_TOPOLOGY: rm3_seating_error}.get(
        lab.topology or ""
    )
    if seating_rule is not None and not body.solo:
        for pair in body.modem_pairs:
            error = seating_rule({slot.role: slot.student_id for slot in pair.modems})
            if error:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, error)
    # РМ № 1–3: план № 1 по умолчанию на каждом рабочем месте, остальные — созданные преподавателем.
    plans = await plans_of(db, lab.topology)
    for pair in body.modem_pairs:
        if plans and (pair.frequency_plan or DEFAULT_PLAN) not in plans:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, f"Частотного плана № {pair.frequency_plan} нет"
            )

    def plan_of(pair: LabModemPairIn) -> int | None:
        return (pair.frequency_plan or DEFAULT_PLAN) if plans else None

    def assignment_of(pair: LabModemPairIn) -> dict[str, Any] | None:
        """Хранится целиком: задание запуска не меняется, даже если потом поменяется план."""
        plan = plan_of(pair)
        if plan is None:
            return None
        edited = {
            RM2_TOPOLOGY: pair.rm2_assignment,
            RM3_TOPOLOGY: pair.rm3_assignment,
        }.get(lab.topology or "", pair.assignment)
        return (edited or plans[plan]).model_dump(mode="json")

    return [
        LabPair(
            position=position,
            frequency_plan=plan_of(pair),
            assignment=assignment_of(pair),
            status="waiting",
            stage="profile",
            last_report_at=None,
            members=[
                LabParticipant(student_id=student_id, last_seen_at=None)
                for student_id in pair.student_ids
            ],
            modems=[
                LabPairModem(
                    position=slot_position,
                    modem=modems[slot.modem_id],
                    modem_title=modems[slot.modem_id].title,
                    student_id=slot.student_id,
                    role=slot.role if with_roles else None,
                    baseline_sequence=current_sequence(modems[slot.modem_id]),
                )
                for slot_position, slot in enumerate(pair.modems, start=1)
            ],
        )
        for position, pair in enumerate(body.modem_pairs, start=1)
    ]


async def _check_lesson(
    db: DbSession, body: LabLaunchCreate, student_ids: list[int]
) -> PracticeLesson:
    """Запуск РМ в составе ПРЗ: идущий ПРЗ этой группы, РМ из него и обучающиеся текущей смены."""
    lesson = await db.get(PracticeLesson, body.lesson_id, with_for_update=True)
    if lesson is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Практическое занятие не найдено")
    if lesson.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Практическое занятие уже завершено")
    if lesson.group_id != body.group_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Практическое занятие запланировано для другой группы"
        )
    if body.lab_key not in lesson.lab_keys:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Этого РМ нет в практическом занятии")
    seated = set(lesson.rounds[-1].get(body.lab_key, []))
    if not set(student_ids) <= seated:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "В этой смене на РМ сидят другие обучающиеся: поправьте рассадку в практическом "
            "занятии",
        )
    running = await db.scalar(
        select(LabLaunch.id).where(
            LabLaunch.lesson_id == lesson.id,
            LabLaunch.lesson_round == lesson.current_round,
            LabLaunch.lab_key == body.lab_key,
            LabLaunch.status == "active",
        )
    )
    if running is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Это РМ в текущей смене уже запущено")
    return lesson


@router.post("/launches", response_model=LabLaunchOut, status_code=status.HTTP_201_CREATED)
async def start_lab(body: LabLaunchCreate, db: DbSession, settings: AppSettings) -> LabLaunchOut:
    lab = LABS_BY_KEY.get(body.lab_key)
    if lab is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рабочее место не найдено")
    if lab.integration_status == "planned":
        raise HTTPException(status.HTTP_409_CONFLICT, f"{lab.title}: занятие пока в разработке")
    group = await db.get(Group, body.group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Группа не найдена")

    with_modems = lab.setup == "modems"
    if body.solo and (
        not with_modems or lab.topology not in ("r448tn", RM2_TOPOLOGY, RM3_TOPOLOGY)
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Одиночная практика доступна для РМ № 1–3")
    if with_modems:
        pairs = await _modem_pairs(db, body, lab)
        student_ids = [student_id for pair in body.modem_pairs for student_id in pair.student_ids]
    else:
        pairs = _student_pairs(body, lab.team_size)
        student_ids = [student_id for pair in body.pairs for student_id in pair.student_ids]
    await _check_students(db, group, student_ids)
    lesson = await _check_lesson(db, body, student_ids) if body.lesson_id is not None else None
    if not body.allow_without_admission:
        await _check_admission(db, lab, student_ids, lesson)

    now = datetime.now(UTC)
    if with_modems:
        # Первый расчёт сразу по последним снимкам модемов, не дожидаясь круга опроса.
        link = Link(medium=body.link.medium, translation_khz=body.link.translation_khz)
        all_modems = list(await db.scalars(select(LabModem)))
        evaluate_pairs(pairs, link, all_modems, settings, now, lab.topology, solo=body.solo)
        for pair in pairs:
            # Больше 0 — модемы остались настроенными после прошлой группы.
            pair.start_percent = pair.progress_percent
    launch = LabLaunch(
        lab_key=body.lab_key,
        discipline=lab.discipline,
        group_id=group.id,
        status="active",
        started_at=now,
        ended_at=None,
        settings={**body.link.model_dump(), "solo": body.solo} if with_modems else None,
        hint_mode=body.hint_mode,
        lesson_id=lesson.id if lesson else None,
        lesson_round=lesson.current_round if lesson else None,
        pairs=pairs,
    )
    db.add(launch)
    await db.flush()
    await db.commit()
    return await _load_launch(db, launch.id, settings)


@router.get("/modem-groups", response_model=list[list[int]])
async def classroom_modem_groups(lab_key: str, db: DbSession) -> list[list[int]]:
    """Модемы справочника, собранные по рабочим местам аудитории в пары или группы занятия: id
    модемов каждой группы по местам ролей. Модемы точка-точка (РМ № 1) — только парами."""
    lab = LABS_BY_KEY.get(lab_key)
    if lab is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Рабочее место не найдено")
    modems = await db.execute(select(LabModem.id, LabModem.title).order_by(LabModem.id))
    rule = MODEM_ROLES.get(lab.topology or "")
    return suggest_groups(
        [ModemEntry(id=modem_id, title=title) for modem_id, title in modems],
        lab.team_size,
        rule[0] if rule else [],
    )


@router.get("/modem-layout", response_model=LabModemLayoutOut)
async def last_modem_layout(
    group_id: int, db: DbSession, lab_key: str | None = None
) -> LabModemLayoutOut:
    """Раскладка последнего запуска с модемами: пары модемов и, для той же группы, студенты.

    Раскладка переносится между занятиями с одним размером пары: группа РМ № 2 не подходит для
    РМ № 1, и наоборот. У групп ещё и роли свои, поэтому раскладка РМ № 2 не подходит РМ № 3. Без
    `lab_key` — раскладка пар из двух модемов.
    """
    lab = LABS_BY_KEY.get(lab_key) if lab_key else None
    size = lab.team_size if lab else 2
    lab_keys = [
        key
        for key in MODEM_LAB_KEYS
        if LABS_BY_KEY[key].team_size == size
        and (size == 2 or lab is None or LABS_BY_KEY[key].topology == lab.topology)
    ]
    launch = await db.scalar(
        select(LabLaunch)
        .options(selectinload(LabLaunch.pairs).selectinload(LabPair.modems))
        .where(
            LabLaunch.lab_key.in_(lab_keys),
            LabLaunch.settings["solo"].as_boolean().is_not(True),
        )
        .order_by(
            (LabLaunch.group_id == group_id).desc(),
            LabLaunch.started_at.desc(),
            LabLaunch.id.desc(),
        )
        .limit(1)
    )
    if launch is None:
        return LabModemLayoutOut(
            source_launch_id=None, same_group=False, link=LabLinkSettings(), pairs=[]
        )
    same_group = launch.group_id == group_id
    source_topology = LABS_BY_KEY[launch.lab_key].topology
    pairs = []
    for pair in sorted(launch.pairs, key=lambda item: item.position):
        slots = [
            LabModemSlotIn(
                modem_id=slot.modem_id,
                student_id=slot.student_id if same_group else None,
                role=slot.role,  # type: ignore[arg-type]
            )
            for slot in sorted(pair.modems, key=lambda item: item.position)
            if slot.modem_id is not None
        ]
        if len({slot.modem_id for slot in slots}) == len(slots) == size:
            pairs.append(
                LabLayoutPairOut(
                    modems=slots,
                    frequency_plan=pair.frequency_plan,
                    assignment=_pair_assignment(pair, source_topology),
                    rm2_assignment=_rm2_assignment(pair, source_topology),
                    rm3_assignment=_rm3_assignment(pair, source_topology),
                )
            )
    return LabModemLayoutOut(
        source_launch_id=launch.id,
        same_group=same_group,
        link=_link_out(launch_link(launch)),
        pairs=pairs,
    )


@router.get("/launches", response_model=list[LabLaunchOut])
async def list_launches(
    db: DbSession, settings: AppSettings, discipline: Discipline | None = None
) -> list[LabLaunchOut]:
    query = (
        select(LabLaunch.id).order_by(LabLaunch.created_at.desc(), LabLaunch.id.desc()).limit(100)
    )
    if discipline is not None:
        query = query.where(LabLaunch.discipline == discipline)
    launch_ids = list(await db.scalars(query))
    return [await _load_launch(db, launch_id, settings) for launch_id in launch_ids]


@router.get("/launches/{launch_id}", response_model=LabLaunchOut)
async def get_launch(launch_id: int, db: DbSession, settings: AppSettings) -> LabLaunchOut:
    return await _load_launch(db, launch_id, settings)


@router.post("/launches/{launch_id}/close", response_model=LabLaunchOut)
async def close_launch(launch_id: int, db: DbSession, settings: AppSettings) -> LabLaunchOut:
    launch = await db.get(LabLaunch, launch_id)
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск РМ не найден")
    if launch.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Запуск уже завершён")
    launch.status = "completed"
    launch.ended_at = datetime.now(UTC)
    await db.commit()
    return await _load_launch(db, launch_id, settings)


@router.post("/launches/{launch_id}/mode", response_model=LabLaunchOut)
async def change_hint_mode(
    launch_id: int, body: LabHintModeIn, db: DbSession, settings: AppSettings
) -> LabLaunchOut:
    """Сменить режим подсказок на ходу: обучающийся увидит его при следующем опросе задания."""
    launch = await db.get(LabLaunch, launch_id)
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск РМ не найден")
    if launch.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Запуск уже завершён")
    launch.hint_mode = body.hint_mode
    await db.commit()
    return await _load_launch(db, launch_id, settings)


@router.post("/launches/{launch_id}/grades", response_model=LabLaunchOut)
async def grade_launch(
    launch_id: int, body: LabGradesIn, db: DbSession, settings: AppSettings
) -> LabLaunchOut:
    """Записать оценки участникам запуска в журнал. Повторно — заменить прежние."""
    launch = await db.scalar(
        select(LabLaunch)
        .options(selectinload(LabLaunch.pairs).selectinload(LabPair.members))
        .where(LabLaunch.id == launch_id)
    )
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск РМ не найден")
    pair_of = {member.student_id: pair for pair in launch.pairs for member in pair.members}
    member_of = {member.student_id: member for pair in launch.pairs for member in pair.members}
    if any(item.student_id not in pair_of for item in body.grades):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Оценку можно поставить только участникам этого занятия",
        )
    lab = LABS_BY_KEY.get(launch.lab_key)
    title = lab.title if lab else "Рабочее место"
    existing = {
        grade.student_id: grade
        for grade in await db.scalars(
            select(Grade).where(Grade.source_type == "lab", Grade.source_id == launch.id)
        )
    }
    for item in body.grades:
        pair = pair_of[item.student_id]
        comment = (
            grade_comment(pair, launch.started_at, member_of[item.student_id])
            if lab and lab.setup == "modems"
            else None
        )
        grade = existing.get(item.student_id)
        if grade is None:
            db.add(
                Grade(
                    student_id=item.student_id,
                    value=item.value,
                    source_type="lab",
                    source_id=launch.id,
                    title=title,
                    comment=comment,
                )
            )
        else:
            grade.value = item.value
            grade.title = title
            grade.comment = comment
    await db.commit()
    return await _load_launch(db, launch_id, settings)
