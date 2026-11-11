"""Борда идущих практических занятий: прогресс всех активных запусков одним запросом.

Кабинет опрашивает её на странице «Практические занятия» так же часто, как страницу занятия, —
вместо отдельного запроса на каждое идущее занятие. Состояние пар считается тем же кодом, что и на
странице занятия (labs._load_launch), здесь оно только сжимается.
"""

from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select

from heimdall_server.api.common import teacher_required
from heimdall_server.api.deps import AppSettings, DbSession
from heimdall_server.api.labs import _load_launch
from heimdall_server.disciplines import Discipline
from heimdall_server.models import LabLaunch, LabModem, Student
from heimdall_server.schemas.lab_board import (
    LabBoardLaunchOut,
    LabBoardMemberOut,
    LabBoardModemOut,
    LabBoardOut,
    LabBoardPairOut,
    LabBoardStageOut,
)
from heimdall_server.schemas.labs import LabLaunchOut, LabPairModemOut, LabPairOut
from heimdall_server.services.lab_catalog import LABS_BY_KEY

router = APIRouter(prefix="/labs", tags=["Практические занятия"], dependencies=teacher_required)


def _is_jammed(pair: LabPairOut) -> bool:
    """На общей среде частоту приёма пары занимает чужая несущая (пункты free_* этапа частот)."""
    if pair.progress is None:
        return False
    return any(
        item.key.startswith("free_") and item.ok is False
        for stage in pair.progress.stages
        for item in stage.items
    )


def _modem_error(modem: LabPairModemOut, modem_errors: dict[int, str | None]) -> str | None:
    """Почему модем не на связи — текст последней ошибки опроса."""
    if modem.modem_id is None:
        return "модем удалён из справочника"
    if modem.state == "online":
        return None
    return modem_errors.get(modem.modem_id)


def _board_launch(
    launch: LabLaunchOut, short_names: dict[int, str], modem_errors: dict[int, str | None]
) -> LabBoardLaunchOut:
    def name(student_id: int | None, full_name: str | None) -> str | None:
        if student_id is None:
            return None
        return short_names.get(student_id, full_name)

    pairs = []
    for pair in launch.pairs:
        progress = pair.progress
        pairs.append(
            LabBoardPairOut(
                id=pair.id,
                position=pair.position,
                status=pair.status,
                stage=pair.stage,
                stage_title=progress.stage_title if progress else None,
                stages=[
                    LabBoardStageOut(
                        key=stage.key, title=stage.title, passed=stage.passed, total=stage.total
                    )
                    for stage in (progress.stages if progress else [])
                ],
                percent=pair.progress_percent,
                best_percent=pair.best_percent,
                start_percent=pair.start_percent,
                completed_at=pair.completed_at,
                link_state=progress.link_state if progress else None,
                jammed=_is_jammed(pair),
                frequency_plan=pair.frequency_plan,
                members=[
                    LabBoardMemberOut(
                        student_id=member.student_id,
                        short_name=name(member.student_id, member.full_name) or "",
                        is_online=member.is_online,
                        progress_percent=member.progress_percent,
                    )
                    for member in pair.members
                ],
                modems=[
                    LabBoardModemOut(
                        position=modem.position,
                        title=modem.title,
                        role=modem.role,
                        state=modem.state,
                        student_name=name(modem.student_id, modem.student_name),
                        device_name=modem.device_name,
                        error=_modem_error(modem, modem_errors),
                    )
                    for modem in pair.modems
                ],
            )
        )
    return LabBoardLaunchOut(
        id=launch.id,
        lab_key=launch.lab_key,
        lab_title=launch.lab_title,
        discipline=launch.discipline,
        group_name=launch.group_name,
        started_at=launch.started_at,
        setup=launch.setup,
        pairs=pairs,
    )


@router.get("/board", response_model=LabBoardOut)
async def labs_board(
    db: DbSession, settings: AppSettings, discipline: Discipline | None = None
) -> LabBoardOut:
    """Все идущие практические занятия: группы, кто за каким модемом, процент и этап каждой пары.

    Без `discipline` — занятия всех дисциплин: преподаватель видит всё, что идёт в аудитории.
    """
    query = (
        select(LabLaunch.id)
        .where(LabLaunch.status == "active", LabLaunch.lab_key.in_(list(LABS_BY_KEY)))
        .order_by(LabLaunch.started_at, LabLaunch.id)
    )
    if discipline is not None:
        query = query.where(LabLaunch.discipline == discipline)
    launch_ids = list(await db.scalars(query))
    launches = [await _load_launch(db, launch_id, settings) for launch_id in launch_ids]

    student_ids = {
        student_id
        for launch in launches
        for pair in launch.pairs
        for student_id in [
            *(member.student_id for member in pair.members),
            *(modem.student_id for modem in pair.modems if modem.student_id is not None),
        ]
    }
    modem_ids = {
        modem.modem_id
        for launch in launches
        for pair in launch.pairs
        for modem in pair.modems
        if modem.modem_id is not None
    }
    short_names = (
        {
            student.id: student.short_name
            for student in await db.scalars(select(Student).where(Student.id.in_(student_ids)))
        }
        if student_ids
        else {}
    )
    modem_errors: dict[int, str | None] = (
        dict(
            (
                await db.execute(
                    select(LabModem.id, LabModem.last_error).where(LabModem.id.in_(modem_ids))
                )
            ).all()
        )
        if modem_ids
        else {}
    )
    return LabBoardOut(
        now=datetime.now(UTC),
        launches=[_board_launch(launch, short_names, modem_errors) for launch in launches],
    )
