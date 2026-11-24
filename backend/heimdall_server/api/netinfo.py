"""Вкладка «Сеть обучающихся»: приложение присылает адрес, маску и шлюз, кабинет показывает таблицу.

Приложение обучающегося после входа раз в минуту отправляет адаптеры своего компьютера. На сервере
хранится последний снимок каждого компьютера. Колонка «РМ» считается по идущим занятиям: место за
модемом, занятое этим компьютером (РМ № 3), иначе пара или группа, где обучающийся участник.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from heimdall_server.api.common import teacher_required
from heimdall_server.api.deps import DbSession
from heimdall_server.api.student_app import CurrentStudentSession
from heimdall_server.api.student_labs import DeviceIdHeader, DeviceNameHeader
from heimdall_server.models import LabLaunch, LabPair, Student, StudentNetInfo
from heimdall_server.schemas.netinfo import NetAdapter, NetInfoIn, NetInfoOut, NetInfoRowOut
from heimdall_server.services.lab_catalog import LABS_BY_KEY
from heimdall_server.services.lab_seats import device_from_headers

student_router = APIRouter(prefix="/student/netinfo", tags=["Приложение студента: сеть"])
router = APIRouter(prefix="/netinfo", tags=["Сеть обучающихся"], dependencies=teacher_required)

# Снимки старше этого во вкладке не показываются: компьютер выключен или обучающийся вышел.
FRESH_FOR = timedelta(minutes=10)


@student_router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def report_netinfo(
    body: NetInfoIn,
    session: CurrentStudentSession,
    db: DbSession,
    device_id: DeviceIdHeader = None,
    device_name: DeviceNameHeader = None,
) -> None:
    """Адаптеры компьютера обучающегося: снимок этого компьютера перезаписывается."""
    device = device_from_headers(device_id, device_name)
    # Без ID компьютера (старое приложение) строка одна на обучающегося.
    key = device.id if device else f"student-{session.student_id}"
    values = {
        "device_name": device.name if device else None,
        "student_id": session.student_id,
        "adapters": [adapter.model_dump() for adapter in body.adapters],
        "reported_at": datetime.now(UTC),
    }
    await db.execute(
        insert(StudentNetInfo)
        .values(device_id=key, **values)
        .on_conflict_do_update(index_elements=[StudentNetInfo.device_id], set_=values)
    )
    await db.commit()


@dataclass(frozen=True)
class _Workplace:
    title: str
    launch_id: int


def _lab_name(lab_key: str) -> str:
    """«РМ № 3» из «РМ № 3. Звезда»; у занятий без номера РМ — название целиком."""
    lab = LABS_BY_KEY.get(lab_key)
    if lab is None:
        return lab_key
    return lab.title.split(".")[0] if lab.title.startswith("РМ") else lab.title


async def _workplaces(
    db: DbSession,
) -> tuple[dict[str, _Workplace], dict[int, _Workplace]]:
    """Места на идущих занятиях: по ID компьютера (занятый модем) и по обучающемуся (пара)."""
    launches = await db.scalars(
        select(LabLaunch)
        .options(
            selectinload(LabLaunch.pairs).selectinload(LabPair.members),
            selectinload(LabLaunch.pairs).selectinload(LabPair.modems),
        )
        .where(LabLaunch.status == "active", LabLaunch.lab_key.in_(list(LABS_BY_KEY)))
        .order_by(LabLaunch.started_at, LabLaunch.id)
    )
    by_device: dict[str, _Workplace] = {}
    by_student: dict[int, _Workplace] = {}
    for launch in launches:
        name = _lab_name(launch.lab_key)
        unit = "группа" if LABS_BY_KEY[launch.lab_key].team_size > 2 else "пара"
        for pair in sorted(launch.pairs, key=lambda p: p.position):
            place = f"{name}, {unit} {pair.position}"
            for modem in pair.modems:
                if modem.device_id:
                    by_device.setdefault(
                        modem.device_id, _Workplace(f"{place}, {modem.modem_title}", launch.id)
                    )
            students = [m.student_id for m in pair.members] + [
                m.student_id for m in pair.modems if m.student_id is not None
            ]
            for student_id in students:
                by_student.setdefault(student_id, _Workplace(place, launch.id))
    return by_device, by_student


@router.get("", response_model=NetInfoOut)
async def list_netinfo(db: DbSession) -> NetInfoOut:
    """Компьютеры обучающихся, приславшие сеть за последние 10 минут, с местом на занятии."""
    now = datetime.now(UTC)
    snapshots = list(
        await db.scalars(
            select(StudentNetInfo)
            .options(selectinload(StudentNetInfo.student).selectinload(Student.group))
            .where(StudentNetInfo.reported_at > now - FRESH_FOR)
        )
    )
    by_device, by_student = await _workplaces(db)
    rows = []
    for snapshot in snapshots:
        place = by_device.get(snapshot.device_id) or by_student.get(snapshot.student_id)
        student = snapshot.student
        rows.append(
            NetInfoRowOut(
                device_id=snapshot.device_id,
                device_name=snapshot.device_name,
                student_id=student.id,
                full_name=student.full_name,
                group_name=student.group.name,
                workplace=place.title if place else None,
                launch_id=place.launch_id if place else None,
                adapters=[NetAdapter.model_validate(item) for item in snapshot.adapters],
                reported_at=snapshot.reported_at,
            )
        )
    # Сначала обучающиеся на занятиях по порядку мест, затем остальные по группе и ФИО.
    rows.sort(
        key=lambda row: (
            row.workplace is None,
            row.workplace or "",
            row.group_name,
            row.full_name,
            row.device_name or "",
        )
    )
    return NetInfoOut(now=now, rows=rows)
