"""Вкладка «Сеть обучающихся»: адрес, маска и шлюз компьютеров, на которых вошли обучающиеся."""

import ipaddress
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

MAX_ADAPTERS = 16


def _ipv4(value: str) -> str:
    try:
        return str(ipaddress.IPv4Address(value.strip()))
    except ValueError as error:
        raise ValueError(f"Неверный IPv4-адрес: {value}") from error


class NetAdapter(BaseModel):
    adapter: Annotated[str, Field(max_length=100)]  # имя подключения Windows: «Ethernet 2»
    address: str
    mask: str | None = None
    gateway: str | None = None

    @field_validator("adapter")
    @classmethod
    def _printable(cls, value: str) -> str:
        return "".join(ch for ch in value if ch.isprintable()).strip()

    @field_validator("address")
    @classmethod
    def _address(cls, value: str) -> str:
        return _ipv4(value)

    @field_validator("gateway")
    @classmethod
    def _gateway(cls, value: str | None) -> str | None:
        return _ipv4(value) if value else None

    @field_validator("mask")
    @classmethod
    def _mask(cls, value: str | None) -> str | None:
        if not value:
            return None
        try:
            return str(ipaddress.IPv4Network(f"0.0.0.0/{value.strip()}").netmask)
        except ValueError as error:
            raise ValueError(f"Неверная маска: {value}") from error


class NetInfoIn(BaseModel):
    adapters: Annotated[list[NetAdapter], Field(max_length=MAX_ADAPTERS)]


class NetInfoRowOut(BaseModel):
    device_id: str
    device_name: str | None
    student_id: int
    full_name: str
    group_name: str
    # «РМ № 3, группа 1, UHP-103»; None — обучающийся не на идущем практическом занятии.
    workplace: str | None
    launch_id: int | None
    adapters: list[NetAdapter]
    reported_at: datetime


class NetInfoOut(BaseModel):
    now: datetime
    rows: list[NetInfoRowOut]
