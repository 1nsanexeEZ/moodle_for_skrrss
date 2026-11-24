"""Какой это компьютер: нужно на РМ № 3, где обучающийся настраивает станции с трёх компьютеров.

ID стабилен между запусками приложения. В аудитории компьютеры часто разлиты с одного образа и у них
одинаковый machineUniqueId, поэтому к нему добавляется имя компьютера. Если система ID не отдаёт,
используется UUID, сохранённый в настройках приложения.
"""

from __future__ import annotations

import hashlib
import uuid

from PySide6.QtCore import QSettings, QSysInfo

from app.config import APP_NAME

_SETTINGS_KEY = "device/id"


def _stored_id() -> str:
    settings = QSettings(APP_NAME, "StudentApp")
    stored = settings.value(_SETTINGS_KEY)
    if isinstance(stored, str) and stored:
        return stored
    created = uuid.uuid4().hex
    settings.setValue(_SETTINGS_KEY, created)
    return created


def device_identity() -> tuple[str, str]:
    """(ID, имя) этого компьютера."""
    name = QSysInfo.machineHostName()
    machine = bytes(QSysInfo.machineUniqueId().data()).decode("ascii", "replace").strip()
    if not machine:
        return _stored_id(), name
    return hashlib.sha256(f"{machine}|{name}".encode()).hexdigest()[:32], name
