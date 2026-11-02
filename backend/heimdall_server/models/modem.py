from datetime import datetime
from typing import Any

from sqlalchemy import JSON, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from heimdall_server.models.base import Base, CreatedAtMixin

JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


class LabModem(CreatedAtMixin, Base):
    """Модем аудитории в справочнике. Сервер сам опрашивает его по веб-интерфейсу.

    Модем узнаётся по серийному номеру, а не по адресу: студент в лабораторной может поменять
    IP-адреса модема. SN запоминается при первом успешном опросе, и если по адресу начинает
    отвечать другой модем, его данные не принимаются.
    """

    __tablename__ = "lab_modems"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(60), unique=True)
    # Адрес веб-интерфейса без схемы: «10.0.1.191» или «127.0.0.1:18101».
    address: Mapped[str] = mapped_column(String(255), unique=True)
    serial_number: Mapped[str | None] = mapped_column(String(20))
    model: Mapped[str | None] = mapped_column(String(40))
    software_version: Mapped[str | None] = mapped_column(String(40))

    # Последний удачный снимок (heimdall_server.uhp.models.UhpStatus / UhpConfig).
    status: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE)
    status_at: Mapped[datetime | None]
    config: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE)
    config_at: Mapped[datetime | None]
    # Состояние прочитано, а настройки нет (модем не успел отдать страницу) — почему.
    config_error: Mapped[str | None] = mapped_column(Text)

    last_error: Mapped[str | None] = mapped_column(Text)
    last_error_at: Mapped[datetime | None]
    # Ошибка — «по адресу отвечает другой модем»: адрес жив, но модем не тот.
    wrong_device: Mapped[bool] = mapped_column(default=False, server_default="false")
