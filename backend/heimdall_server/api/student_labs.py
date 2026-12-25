from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response, status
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
    Material,
)
from heimdall_server.schemas.labs import (
    LabCatalogItem,
    LabCommandModemOut,
    LabCommandOut,
    LabComputerOut,
    LabObservationIn,
    LabSeatIn,
    LabSeatOut,
)
from heimdall_server.schemas.materials import StudentMaterialOut
from heimdall_server.services.frequency_plans import plan_edited, plans_of
from heimdall_server.services.hint_modes import apply_hint_mode, hint_mode_of, shows_progress
from heimdall_server.services.lab_catalog import LABS_BY_KEY
from heimdall_server.services.lab_progress import launch_link, launch_solo
from heimdall_server.services.lab_seats import (
    Device,
    bind_device,
    choose_seat,
    device_from_headers,
    seat_of,
    station_seats,
)
from heimdall_server.services.lab_tasks import TaskModem, build_solo_task, build_task
from heimdall_server.services.modem_poller import modem_base_url
from heimdall_server.services.r448tn_progress import pair_assignment
from heimdall_server.services.rm2_progress import TOPOLOGY as RM2_TOPOLOGY
from heimdall_server.services.rm2_progress import group_assignment
from heimdall_server.services.rm3_progress import TOPOLOGY as RM3_TOPOLOGY
from heimdall_server.services.rm3_progress import group_assignment as rm3_group_assignment
from heimdall_server.services.rm3_progress import roles_of as rm3_roles_of

router = APIRouter(prefix="/student/labs", tags=["Приложение студента: рабочие места"])

# Задание в лабораторной с модемами за пару не меняется, но опрос держит студента «на связи»:
# свежим считается контакт не старше 15 секунд.
MODEM_TASK_POLL_SECONDS = 10


DeviceIdHeader = Annotated[str | None, Header(alias="X-Heimdall-Device-Id")]
DeviceNameHeader = Annotated[str | None, Header(alias="X-Heimdall-Device-Name")]

TOO_MANY_COMPUTERS = (
    "Компьютеров больше, чем станций: свободного места для этого компьютера нет. "
    "Выберите ниже модем, за которым работаете: компьютер, занимавший его, освободит место."
)


async def _slots(db: DbSession, pair_id: int, lock: bool = False) -> list[LabPairModem]:
    """Модемы пары по порядку. С `lock` — под блокировкой пары: два компьютера, зашедшие вместе, не
    получат одну станцию. Блокировку снимает коммит запроса."""
    if lock:
        await db.execute(select(LabPair.id).where(LabPair.id == pair_id).with_for_update())
    return list(
        await db.scalars(
            select(LabPairModem)
            .options(selectinload(LabPairModem.modem), selectinload(LabPairModem.student))
            .where(LabPairModem.pair_id == pair_id)
            .order_by(LabPairModem.position)
            .execution_options(populate_existing=True)
        )
    )


def _computer_out(
    slots: list[LabPairModem], seats: list[LabPairModem], current: LabPairModem | None
) -> LabComputerOut:
    numbers = {
        slot.position: role.station_number
        for slot, role in zip(slots, rm3_roles_of([s.role for s in slots]), strict=True)
    }

    def url(slot: LabPairModem) -> str | None:
        return modem_base_url(slot.modem.address) if slot.modem else None

    return LabComputerOut(
        pc_number=numbers[current.position] if current else None,
        modem_position=current.position if current else None,
        modem_title=current.modem_title if current else None,
        web_url=url(current) if current else None,
        message=None if current else TOO_MANY_COMPUTERS,
        seats=[
            LabSeatOut(
                position=slot.position,
                pc_number=numbers[slot.position],
                title=slot.modem_title,
                web_url=url(slot),
                role=slot.role,  # type: ignore[arg-type]
                is_current=slot is current,
                device_name=slot.device_name,
            )
            for slot in seats
        ],
    )


async def _modem_task(
    db: DbSession,
    launch: LabLaunch,
    lab: LabCatalogItem,
    participant: LabParticipant,
    device: Device | None = None,
    chosen_position: int | None = None,
) -> LabCommandOut:
    """Задание в лабораторной с модемами: модемы пары, что настроить на своём и процент пары.

    На РМ № 3 с известным компьютером обучающийся со станциями видит задание только этого
    компьютера.
    """
    pair, student_id = participant.pair, participant.student_id
    slots = await _slots(db, pair.id)
    solo = launch_solo(launch)
    # Модем без студента ведёт напарник, а в такой паре студент один — значит, он сам.
    yours = [slot.student_id in (student_id, None) for slot in slots]

    computer: LabComputerOut | None = None
    task_yours = yours
    if lab.topology == RM3_TOPOLOGY and device is not None and not solo:
        seats = station_seats(slots, student_id)
        if seats and (chosen_position is not None or seat_of(seats, device) is None):
            slots = await _slots(db, pair.id, lock=True)
            seats = station_seats(slots, student_id)
        if seats and chosen_position is not None:
            target = next((slot for slot in seats if slot.position == chosen_position), None)
            if target is None:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "Этот модем не входит в ваши станции"
                )
            choose_seat(seats, device, target)
        if seats:
            current = bind_device(seats, device)
            computer = _computer_out(slots, seats, current)
            task_yours = [slot is current for slot in slots]

    modems = [
        LabCommandModemOut(
            title=slot.modem_title,
            web_url=modem_base_url(slot.modem.address) if slot.modem else None,
            student_name=slot.student.full_name if slot.student else None,
            is_yours=is_yours,
            role=slot.role,  # type: ignore[arg-type]
        )
        for slot, is_yours in zip(slots, yours, strict=True)
    ]
    assignment = (
        group_assignment(pair.assignment)
        if lab.topology == RM2_TOPOLOGY
        else rm3_group_assignment(pair.assignment)
        if lab.topology == RM3_TOPOLOGY
        else pair_assignment(pair.assignment)
    )
    task_modems = [
        TaskModem(
            title=slot.modem_title,
            role=slot.role,
            is_yours=is_yours,
            serial_number=slot.modem.serial_number if slot.modem else None,
            address=slot.modem.address if slot.modem else None,
        )
        for slot, is_yours in zip(slots, task_yours, strict=True)
    ]
    task = (
        build_solo_task(lab.topology, task_modems[0], pair.frequency_plan, assignment)
        if solo
        else build_task(
            lab.topology,
            pair.position,
            task_modems,
            launch_link(launch),
            pair.frequency_plan,
            assignment,
            plan_edited(await plans_of(db, lab.topology), pair.frequency_plan, assignment),
        )
    )
    progress = pair.progress or {}
    # Контроль: ни процента, ни этапа, ни «пара выполнила» — по ним можно подбирать настройку.
    with_progress = shows_progress(launch.hint_mode)
    return LabCommandOut(
        launch_id=launch.id,
        lab_key=launch.lab_key,  # type: ignore[arg-type]
        lab_title=lab.title,
        discipline=launch.discipline,  # type: ignore[arg-type]
        pair_id=pair.id,
        pair_position=pair.position,
        pair_status="completed" if pair.completed_at and with_progress else "monitoring",
        action=lab.command_action,
        next_poll_after_seconds=MODEM_TASK_POLL_SECONDS,
        modems=modems,
        task=apply_hint_mode(task, launch.hint_mode),
        progress_percent=pair.progress_percent if with_progress else 0,
        my_progress_percent=participant.progress_percent if with_progress else 0,
        stage_title=progress.get("stage_title") if with_progress else None,
        computer=computer,
        hint_mode=hint_mode_of(launch.hint_mode),
        materials=[
            StudentMaterialOut.model_validate(material)
            for material in await db.scalars(
                select(Material)
                .where(Material.lab_key == launch.lab_key)
                .order_by(Material.created_at, Material.id)
            )
        ],
    )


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
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вы не назначены на это РМ")
    launch = await db.get(LabLaunch, launch_id)
    if launch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запуск РМ не найден")
    return launch, participant


async def _active_participant(db: DbSession, student_id: int) -> LabParticipant | None:
    return await db.scalar(
        select(LabParticipant)
        .options(selectinload(LabParticipant.pair))
        .join(LabPair, LabPair.id == LabParticipant.pair_id)
        .join(LabLaunch, LabLaunch.id == LabPair.launch_id)
        .where(LabParticipant.student_id == student_id, LabLaunch.status == "active")
        .order_by(LabLaunch.started_at.desc())
        .limit(1)
    )


@router.get(
    "/command",
    response_model=LabCommandOut,
    responses={204: {"description": "Нет активной команды"}},
)
async def next_command(
    session: CurrentStudentSession,
    db: DbSession,
    device_id: DeviceIdHeader = None,
    device_name: DeviceNameHeader = None,
) -> LabCommandOut | Response:
    participant = await _active_participant(db, session.student_id)
    if participant is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    launch = await db.get(LabLaunch, participant.pair.launch_id)
    if launch is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Запуск РМ не найден")
    lab = LABS_BY_KEY.get(launch.lab_key)
    if lab is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Это РМ больше не поддерживается")
    if lab.setup == "modems":
        # Модемы опрашивает сервер, а студент настраивает свой модем в браузере: в задании —
        # модемы пары, что настроить и процент. Выполненная пара видит задание до конца
        # запуска. Опрос заодно отмечает присутствие.
        participant.last_seen_at = datetime.now(UTC)
        device = device_from_headers(device_id, device_name)
        command = await _modem_task(db, launch, lab, participant, device)
        await db.commit()
        return command
    if participant.pair.status == "completed":
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    participant.last_seen_at = datetime.now(UTC)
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


@router.post("/seat", response_model=LabCommandOut)
async def choose_computer_seat(
    body: LabSeatIn,
    session: CurrentStudentSession,
    db: DbSession,
    device_id: DeviceIdHeader = None,
    device_name: DeviceNameHeader = None,
) -> LabCommandOut:
    """Компьютер берётся за другую станцию обучающегося. Занята — компьютеры меняются местами."""
    device = device_from_headers(device_id, device_name)
    if device is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Приложение не определило компьютер")
    participant = await _active_participant(db, session.student_id)
    if participant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Нет идущего РМ")
    launch = await db.get(LabLaunch, participant.pair.launch_id)
    lab = LABS_BY_KEY.get(launch.lab_key) if launch else None
    if launch is None or lab is None or lab.topology != RM3_TOPOLOGY or launch_solo(launch):
        raise HTTPException(status.HTTP_409_CONFLICT, "На этом занятии место не выбирают")
    participant.last_seen_at = datetime.now(UTC)
    command = await _modem_task(db, launch, lab, participant, device, body.position)
    if command.computer is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "У вас один модем: выбирать место не нужно")
    await db.commit()
    return command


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
        raise HTTPException(status.HTTP_409_CONFLICT, "РМ уже завершено")
    if participant.pair.status == "completed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Пара уже завершила занятие")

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
