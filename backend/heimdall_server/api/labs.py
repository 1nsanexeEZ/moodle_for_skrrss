from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from heimdall_server.api.common import teacher_required
from heimdall_server.api.deps import DbSession
from heimdall_server.disciplines import Discipline
from heimdall_server.models import (
    Group,
    LabLaunch,
    LabObservation,
    LabPair,
    LabParticipant,
    Student,
)
from heimdall_server.schemas.labs import (
    LabCatalogItem,
    LabLaunchCreate,
    LabLaunchOut,
    LabMemberOut,
    LabPairOut,
    LabStudentOut,
    RadioStationStatus,
    RadioTransmission,
    UhpDeviceStatus,
)
from heimdall_server.services.lab_catalog import LAB_CATALOG, LABS_BY_KEY
from heimdall_server.services.lab_stages import (
    STATUS_EVENT_TYPES,
    StageInputs,
    is_fresh,
    pair_stage,
)
from heimdall_server.services.students import by_full_name

router = APIRouter(prefix="/labs", tags=["Лабораторные"], dependencies=teacher_required)


@router.get("/catalog", response_model=list[LabCatalogItem])
async def list_labs(discipline: Discipline | None = None) -> list[LabCatalogItem]:
    return [lab for lab in LAB_CATALOG if discipline is None or lab.discipline == discipline]


@router.get("/groups/{group_id}/students", response_model=list[LabStudentOut])
async def list_group_students(group_id: int, db: DbSession) -> list[LabStudentOut]:
    if await db.get(Group, group_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Группа не найдена")
    students = await db.scalars(
        select(Student).where(Student.group_id == group_id).order_by(*by_full_name())
    )
    return [LabStudentOut(id=student.id, full_name=student.full_name) for student in students]


async def _load_launch(db: DbSession, launch_id: int) -> LabLaunchOut:
    launch = await db.scalar(
        select(LabLaunch)
        .options(
            selectinload(LabLaunch.group),
            selectinload(LabLaunch.pairs)
            .selectinload(LabPair.members)
            .selectinload(LabParticipant.student),
        )
        .where(LabLaunch.id == launch_id)
    )
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск лабораторной не найден")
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
        raise HTTPException(status.HTTP_409_CONFLICT, "Лабораторная больше не поддерживается")
    inputs = StageInputs(
        device_statuses=device_statuses,
        last_transmissions=last_transmissions,
        now=now,
    )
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
        pairs=[
            LabPairOut(
                id=pair.id,
                position=pair.position,
                status=(
                    "completed"
                    if pair.status == "completed"
                    else "monitoring"
                    if any(
                        launch.status == "active" and is_fresh(member.last_seen_at, now)
                        for member in pair.members
                    )
                    else "waiting"
                ),
                stage=pair_stage(launch.discipline, pair, inputs),
                last_report_at=pair.last_report_at,
                observation_count=observations.get(pair.id, 0),
                members=[
                    LabMemberOut(
                        student_id=member.student_id,
                        full_name=member.student.full_name,
                        last_seen_at=member.last_seen_at,
                        is_online=launch.status == "active" and is_fresh(member.last_seen_at, now),
                        device_status=device_statuses.get(member.student_id),
                    )
                    for member in sorted(pair.members, key=lambda item: item.student_id)
                ],
            )
            for pair in sorted(launch.pairs, key=lambda item: item.position)
        ],
    )


@router.post("/launches", response_model=LabLaunchOut, status_code=status.HTTP_201_CREATED)
async def start_lab(body: LabLaunchCreate, db: DbSession) -> LabLaunchOut:
    lab = LABS_BY_KEY.get(body.lab_key)
    if lab is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Лабораторная не найдена")
    if any(len(pair.student_ids) != lab.team_size for pair in body.pairs):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Для этой лабораторной в каждой паре должно быть участников: {lab.team_size}",
        )
    group = await db.get(Group, body.group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Группа не найдена")

    requested_ids = [student_id for pair in body.pairs for student_id in pair.student_ids]
    students = list(
        await db.scalars(
            select(Student).where(Student.id.in_(requested_ids), Student.group_id == group.id)
        )
    )
    if len(students) != len(requested_ids):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Все участники пар должны быть студентами выбранной группы",
        )
    active_student = await db.scalar(
        select(LabParticipant.id)
        .join(LabPair, LabPair.id == LabParticipant.pair_id)
        .join(LabLaunch, LabLaunch.id == LabPair.launch_id)
        .where(
            LabParticipant.student_id.in_(requested_ids),
            LabLaunch.status == "active",
        )
        .limit(1)
    )
    if active_student is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Один из выбранных студентов уже участвует в активной лабораторной",
        )

    now = datetime.now(UTC)
    launch = LabLaunch(
        lab_key=body.lab_key,
        discipline=lab.discipline,
        group_id=group.id,
        status="active",
        started_at=now,
        ended_at=None,
        pairs=[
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
        ],
    )
    db.add(launch)
    await db.flush()
    await db.commit()
    return await _load_launch(db, launch.id)


@router.get("/launches", response_model=list[LabLaunchOut])
async def list_launches(db: DbSession, discipline: Discipline | None = None) -> list[LabLaunchOut]:
    query = (
        select(LabLaunch.id).order_by(LabLaunch.created_at.desc(), LabLaunch.id.desc()).limit(100)
    )
    if discipline is not None:
        query = query.where(LabLaunch.discipline == discipline)
    launch_ids = list(await db.scalars(query))
    return [await _load_launch(db, launch_id) for launch_id in launch_ids]


@router.get("/launches/{launch_id}", response_model=LabLaunchOut)
async def get_launch(launch_id: int, db: DbSession) -> LabLaunchOut:
    return await _load_launch(db, launch_id)


@router.post("/launches/{launch_id}/close", response_model=LabLaunchOut)
async def close_launch(launch_id: int, db: DbSession) -> LabLaunchOut:
    launch = await db.get(LabLaunch, launch_id)
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск лабораторной не найден")
    if launch.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Запуск уже завершён")
    launch.status = "completed"
    launch.ended_at = datetime.now(UTC)
    await db.commit()
    return await _load_launch(db, launch_id)
