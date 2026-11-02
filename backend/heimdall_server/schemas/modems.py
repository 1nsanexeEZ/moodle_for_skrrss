import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, StringConstraints

from heimdall_server.uhp.models import UhpConfig, UhpStatus

_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_ADDRESS = re.compile(rf"^{_LABEL}(?:\.{_LABEL})*(?::(\d{{1,5}}))?$")


def normalize_address(value: str) -> str:
    """«http://10.0.1.191/» → «10.0.1.191». Только хост и порт: путь и схему задаёт клиент."""
    address = value.strip().lower()
    address = re.sub(r"^https?://", "", address).rstrip("/")
    match = _ADDRESS.match(address)
    if match is None:
        raise ValueError("Укажите IP-адрес или имя модема, например 10.0.1.191 или 10.0.1.191:8080")
    if match.group(1) is not None and not 1 <= int(match.group(1)) <= 65535:
        raise ValueError("Порт должен быть от 1 до 65535")
    return address


ModemTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
ModemAddress = Annotated[str, StringConstraints(max_length=255), AfterValidator(normalize_address)]


class LabModemIn(BaseModel):
    title: ModemTitle
    address: ModemAddress


class LabModemUpdate(BaseModel):
    title: ModemTitle | None = None
    address: ModemAddress | None = None
    # Модем заменили другим: забыть SN, следующий опрос запомнит новый.
    forget_serial: bool = False


ModemState = Literal["unknown", "online", "offline", "wrong_device"]


class LabModemOut(BaseModel):
    id: int
    title: str
    address: str
    web_url: str
    serial_number: str | None
    model: str | None
    software_version: str | None
    # unknown — ещё не опрашивался или данные устарели; offline — последний опрос с ошибкой;
    # wrong_device — по адресу отвечает модем с другим SN.
    state: ModemState
    last_error: str | None
    last_error_at: datetime | None
    status_at: datetime | None
    config_at: datetime | None
    # Модем на связи, но настройки на последнем опросе не прочитались.
    config_error: str | None
    status: UhpStatus | None
    config: UhpConfig | None
