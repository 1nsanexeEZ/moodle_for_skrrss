from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from heimdall_server.api.common import get_or_404, teacher_required
from heimdall_server.api.deps import AppSettings, DbSession
from heimdall_server.config import Settings
from heimdall_server.models import LabModem
from heimdall_server.schemas.modems import LabModemIn, LabModemOut, LabModemUpdate, ModemState
from heimdall_server.services.modem_poller import ModemPoller, is_failing, modem_base_url
from heimdall_server.uhp.models import UhpConfig, UhpStatus

router = APIRouter(prefix="/labs/modems", tags=["Модемы"], dependencies=teacher_required)

NOT_FOUND = "Модем не найден"


def _stale_after(settings: Settings) -> timedelta:
    # Три пропущенных опроса подряд — данные уже не «сейчас».
    return timedelta(seconds=max(20.0, settings.uhp_status_interval_s * 3))


def _state(modem: LabModem, settings: Settings, now: datetime) -> ModemState:
    if is_failing(modem):
        return "wrong_device" if modem.wrong_device else "offline"
    if modem.status_at is not None and now - modem.status_at <= _stale_after(settings):
        return "online"
    return "unknown"


def modem_out(modem: LabModem, settings: Settings) -> LabModemOut:
    return LabModemOut(
        id=modem.id,
        title=modem.title,
        address=modem.address,
        web_url=modem_base_url(modem.address),
        serial_number=modem.serial_number,
        model=modem.model,
        software_version=modem.software_version,
        state=_state(modem, settings, datetime.now(UTC)),
        last_error=modem.last_error if is_failing(modem) else None,
        last_error_at=modem.last_error_at,
        status_at=modem.status_at,
        config_at=modem.config_at,
        status=UhpStatus.model_validate(modem.status) if modem.status else None,
        config=UhpConfig.model_validate(modem.config) if modem.config else None,
    )


async def _commit_unique(db: DbSession) -> None:
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Модем с таким названием или адресом уже есть"
        ) from None


@router.get("", response_model=list[LabModemOut])
async def list_modems(db: DbSession, settings: AppSettings) -> list[LabModemOut]:
    modems = await db.scalars(select(LabModem).order_by(LabModem.id))
    return [modem_out(modem, settings) for modem in modems]


@router.post("", response_model=LabModemOut, status_code=status.HTTP_201_CREATED)
async def create_modem(body: LabModemIn, db: DbSession, settings: AppSettings) -> LabModemOut:
    modem = LabModem(title=body.title, address=body.address)
    db.add(modem)
    await _commit_unique(db)
    return modem_out(modem, settings)


@router.get("/{modem_id}", response_model=LabModemOut)
async def get_modem(modem_id: int, db: DbSession, settings: AppSettings) -> LabModemOut:
    return modem_out(await get_or_404(db, LabModem, modem_id, NOT_FOUND), settings)


@router.patch("/{modem_id}", response_model=LabModemOut)
async def update_modem(
    modem_id: int, body: LabModemUpdate, db: DbSession, settings: AppSettings
) -> LabModemOut:
    modem = await get_or_404(db, LabModem, modem_id, NOT_FOUND)
    if body.title is not None:
        modem.title = body.title
    if body.address is not None and body.address != modem.address:
        # SN остаётся: по новому адресу проверим, что это тот же модем.
        modem.address = body.address
        modem.last_error = None
        modem.last_error_at = None
        modem.wrong_device = False
    if body.forget_serial:
        modem.serial_number = None
        modem.wrong_device = False
        modem.last_error = None
        modem.last_error_at = None
    await _commit_unique(db)
    return modem_out(modem, settings)


@router.delete("/{modem_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_modem(modem_id: int, db: DbSession) -> Response:
    await db.delete(await get_or_404(db, LabModem, modem_id, NOT_FOUND))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{modem_id}/check", response_model=LabModemOut)
async def check_modem(
    modem_id: int, request: Request, db: DbSession, settings: AppSettings
) -> LabModemOut:
    """Опросить модем прямо сейчас, не дожидаясь фонового опроса."""
    await get_or_404(db, LabModem, modem_id, NOT_FOUND)
    poller: ModemPoller = request.app.state.modem_poller
    await poller.refresh(modem_id, with_config=True)
    db.expire_all()
    return modem_out(await get_or_404(db, LabModem, modem_id, NOT_FOUND), settings)
