from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from heimdall_server.api.deps import DbSession
from heimdall_server.api.student_app import CurrentStudentSession
from heimdall_server.models import (
    LabLaunch,
    LabObservation,
    LabPair,
    LabPairModem,
    LabParticipant,
)
from heimdall_server.schemas.labs import LabCommandModemOut, LabCommandOut, LabObservationIn
from heimdall_server.services.lab_catalog import LABS_BY_KEY
from heimdall_server.services.modem_poller import modem_base_url

router = APIRouter(prefix="/student/labs", tags=["Приложение студента: лабораторные"])

# Задание в лабораторной с модемами за пару не меняется, но опрос держит студента «на связи»:
# свежим считается контакт не старше 15 секунд.
MODEM_TASK_POLL_SECONDS = 10


async def _pair_modems(db: DbSession, pair_id: int, student_id: int) -> list[LabCommandModemOut]:
    slots = await db.scalars(
        select(LabPairModem)
        .options(selectinload(LabPairModem.modem), selectinload(LabPairModem.student))
        .where(LabPairModem.pair_id == pair_id)
        .order_by(LabPairModem.position)
    )
    return [
        LabCommandModemOut(
            title=slot.modem_title,
            web_url=modem_base_url(slot.modem.address) if slot.modem else None,
            student_name=slot.student.full_name if slot.student else None,
            # Модем без студента ведёт напарник, а в такой паре студент один — значит, он сам.
            is_yours=slot.student_id in (student_id, None),
            role=slot.role,  # type: ignore[arg-type]
        )
        for slot in slots
    ]


async def _participant_for_launch(
    db: DbSession, launch_id: int, student_id: int
) -> tuple[LabLaunch, LabParticipant]:
    participant = await db.scalar(
        select(LabParticipant)
        .options(
            selectinload(LabParticipant.pair),
            selectinload(LabParticipant.student),
        )
        .join(LabPair, LabPair.id == LabParticipant.pair_id)
        .where(LabPair.launch_id == launch_id, LabParticipant.student_id == student_id)
    )
    if participant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вы не назначены на эту лабораторную")
    launch = await db.get(LabLaunch, launch_id)
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск лабораторной не найден")
    return launch, participant


@router.get(
    "/command",
    response_model=LabCommandOut,
    responses={204: {"description": "Нет активной команды"}},
)
async def next_command(session: CurrentStudentSession, db: DbSession) -> LabCommandOut | Response:
    participant = await db.scalar(
        select(LabParticipant)
        .options(selectinload(LabParticipant.pair))
        .join(LabPair, LabPair.id == LabParticipant.pair_id)
        .join(LabLaunch, LabLaunch.id == LabPair.launch_id)
        .where(
            LabParticipant.student_id == session.student_id,
            LabLaunch.status == "active",
            LabPair.status != "completed",
        )
        .order_by(LabLaunch.started_at.desc())
        .limit(1)
    )
    if participant is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    launch = await db.get(LabLaunch, participant.pair.launch_id)
    if launch is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Запуск лабораторной не найден")
    lab = LABS_BY_KEY.get(launch.lab_key)
    if lab is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Лабораторная больше не поддерживается")
    now = datetime.now(UTC)
    participant.last_seen_at = now
    if lab.setup == "modems":
        # Модемы опрашивает сервер, а студент настраивает свой модем в браузере: в задании —
        # модемы пары и адреса их веб-интерфейсов. Опрос заодно отмечает присутствие.
        modems = await _pair_modems(db, participant.pair_id, session.student_id)
        await db.commit()
        return LabCommandOut(
            launch_id=launch.id,
            lab_key=launch.lab_key,  # type: ignore[arg-type]
            lab_title=lab.title,
            discipline=launch.discipline,  # type: ignore[arg-type]
            pair_id=participant.pair_id,
            pair_position=participant.pair.position,
            pair_status="completed" if participant.pair.completed_at else "monitoring",
            action=lab.command_action,
            next_poll_after_seconds=MODEM_TASK_POLL_SECONDS,
            modems=modems,
        )
    if participant.pair.status == "waiting":
        participant.pair.status = "monitoring"
        participant.pair.stage = "client_connected"
    await db.commit()
    return LabCommandOut(
        launch_id=launch.id,
        lab_key=launch.lab_key,  # type: ignore[arg-type]
        lab_title=lab.title,
        discipline=launch.discipline,  # type: ignore[arg-type]
        pair_id=participant.pair_id,
        pair_position=participant.pair.position,
        pair_status=participant.pair.status,  # type: ignore[arg-type]
        action=lab.command_action,
    )


@router.post(
    "/launches/{launch_id}/observations",
    status_code=status.HTTP_202_ACCEPTED,
)
async def report_observation(
    launch_id: int,
    body: LabObservationIn,
    session: CurrentStudentSession,
    db: DbSession,
) -> dict[str, str]:
    launch, participant = await _participant_for_launch(db, launch_id, session.student_id)
    if launch.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Лабораторная уже завершена")
    if participant.pair.status == "completed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Пара уже завершила лабораторную")

    now = datetime.now(UTC)
    db.add(
        LabObservation(
            pair_id=participant.pair_id,
            student_id=session.student_id,
            event_type=body.event_type,
            payload=body.payload,
        )
    )
    participant.last_seen_at = now
    participant.pair.last_report_at = now
    if participant.pair.status == "waiting":
        participant.pair.status = "monitoring"
    participant.pair.stage = "observation_received"
    await db.commit()
    return {"status": "accepted"}
